package mcsm.link;

import net.minecraft.client.Minecraft;
import net.minecraft.client.PrioritizeChunkUpdates;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;
import org.lwjgl.glfw.GLFW;
import org.lwjgl.glfw.GLFWVidMode;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Automates gap-free chunk rendering during Flashback video exports:
 * <ol>
 *   <li>Temporarily switches Minecraft's {@code PrioritizeChunkUpdates} to {@code NEARBY} (Fully Blocking)
 *       and disables chunk fade-in animation (MC 26.1+) for the duration of the export, restoring both cleanly on finish.</li>
 *   <li>Watches every exported frame right after {@code EditorState.applyKeyframes(...)}; whenever the camera
 *       teleports (&gt; 8 blocks), snaps rotation (&gt; 35&deg;), or jumps across a timelapse (&gt; 25 ticks),
 *       injects extra warmup dummy frames ONLY on that cut frame so occlusion culling, chunks, lighting, and shaders
 *       load completely with zero visible world gaps and zero slowdown on smooth frames.</li>
 * </ol>
 */
public final class ExportCutWarmup {
    private static boolean hasPrev = false;
    private static double prevX, prevY, prevZ;
    private static float prevYaw, prevPitch;
    private static double prevTick = -1.0;

    private static boolean activeAntiGap = true;
    private static int activeCutWarmup = 10;
    private static int activeBaseDummy = 0;

    private static PrioritizeChunkUpdates savedPrioritize = null;
    private static Object savedFadeOpt = null;
    private static Double savedFadeVal = null;

    // Live editor chunk pre-warming state (active while editing a replay when enabled)
    private static boolean livePrewarmApplied = false;
    private static PrioritizeChunkUpdates liveSavedPrioritize = null;
    private static Object liveSavedFadeOpt = null;
    private static Double liveSavedFadeVal = null;
    private static int liveLastTick = -1;
    private static int livePumpFramesLeft = 0;

    private static volatile int[] cachedNativeRes = null;

    // Universal Timelapse-Safe 1.0x Music export state (covers ALL export paths!)
    private static final ExecutorService MUX_WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-1x-mux");
        t.setDaemon(true);
        return t;
    });
    private static Object jobSettingsEditorState = null;
    private static List<String> jobMutedSettingsTracks = Collections.emptyList();
    private static List<String> jobMutedLiveTracks = Collections.emptyList();
    private static List<AudioProcessor.RealTimeTrack> jobRealTimeTracks = Collections.emptyList();
    private static Path jobOutputPath = null;
    private static float jobTimelapseGameVol = 0.0f;
    private static boolean jobNormalizeGameSfx = true;
    private static boolean jobNormalizeOnly = false;
    private static boolean jobYoutubeMasterLufs = true;

    // Real export speed telemetry (auto-calibrates future pre-export time estimates!)
    private static long calStartWallMs = 0L;
    private static double calEstFrames = 0.0;
    private static int calWidth = 1920;
    private static int calHeight = 1080;
    private static boolean calSsaa = false;
    private static int calDummyFrames = 0;

    private ExportCutWarmup() {}

    /**
     * Called at {@code ExportJob.run()} HEAD for every export (native Flashback dialog, Export Queue,
     * MCSM in-game Export, and MCSM Desktop Export). Mutes MCSM timeline audio tracks when timelapses
     * or speed changes exist so Flashback never chipmunks the music, and prepares exact 1.0x mux tracks.
     */
    public static void onExportJobStart(Object exportJob) {
        jobSettingsEditorState = null;
        jobMutedSettingsTracks = Collections.emptyList();
        jobMutedLiveTracks = Collections.emptyList();
        jobRealTimeTracks = Collections.emptyList();
        jobOutputPath = null;
        jobTimelapseGameVol = 0.0f;
        jobNormalizeGameSfx = true;
        jobNormalizeOnly = false;
        jobYoutubeMasterLufs = false;
        calStartWallMs = 0L;
        calEstFrames = 0.0;

        try {
            Object settings = readSettings(exportJob);
            if (settings == null) return;
            // Capture speed calibration metrics for ALL exports (including Smart Cut segments!)
            try {
                int sTick = invokeInt(settings, "startTick", 0);
                int eTick = invokeInt(settings, "endTick", -1);
                int fpsVal = invokeInt(settings, "framerate", 60);
                int wVal = invokeInt(settings, "width", 1920);
                int hVal = invokeInt(settings, "height", 1080);
                boolean ssaaVal = invokeBool(settings, "ssaa", false);
                if (eTick > sTick && fpsVal > 0) {
                    double durSec = Math.max(0.0,
                            FlashbackBridge.videoSecondsAt(eTick) - FlashbackBridge.videoSecondsAt(sTick));
                    calStartWallMs = System.currentTimeMillis();
                    calEstFrames = durSec * fpsVal;
                    calWidth = Math.max(320, wVal);
                    calHeight = Math.max(240, hVal);
                    calSsaa = ssaaVal;
                    calDummyFrames = ExportHelper.loadConfig().export_dummy_frames;
                }
            } catch (Throwable ignored) {}

            // When CutManager's Smart Multi-Segment Export is running, it renders kept segments cleanly
            // and runs ONE lossless concat + 1x music mux at the end — skip per-segment muxing here!
            if (CutManager.isSmartExportActive()) return;
            boolean recordAudio = invokeBool(settings, "recordAudio", true);
            Path outPath = invokePath(settings, "output");
            int startTick = invokeInt(settings, "startTick", 0);
            int endTick = invokeInt(settings, "endTick", -1);
            Object es = invokeObj(settings, "editorState");

            ExportHelper.Config cfg = ExportHelper.loadConfig();
            if (!recordAudio || outPath == null) return;

            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            boolean hasSongs = doc != null && doc.songs != null && !doc.songs.isEmpty();
            boolean hasTl = (es != null && FlashbackBridge.hasTimelapseOrSpeedKeyframesOnState(es))
                    || FlashbackBridge.hasTimelapseOrSpeedKeyframes();

            boolean want1xTimelapseMux = hasTl && cfg.timelapse_safe_music && hasSongs;
            boolean wantIndependentNormMux = cfg.normalize_game_sfx && hasSongs;
            if (!want1xTimelapseMux && !wantIndependentNormMux) {
                if (cfg.normalize_game_sfx || cfg.youtube_master_lufs) {
                    // Pure Minecraft audio clip (no MCSM songs) or standalone YouTube -14 LUFS master lock
                    jobOutputPath = outPath;
                    jobTimelapseGameVol = hasTl ? cfg.timelapse_game_vol : cfg.normal_game_vol;
                    jobNormalizeGameSfx = cfg.normalize_game_sfx;
                    jobNormalizeOnly = cfg.normalize_game_sfx;
                    jobYoutubeMasterLufs = cfg.youtube_master_lufs;
                }
                return;
            }

            double expStartVidSec = FlashbackBridge.videoSecondsAt(startTick);
            double expEndVidSec = endTick > startTick ? FlashbackBridge.videoSecondsAt(endTick) : Double.POSITIVE_INFINITY;
            List<String> trackNames = new ArrayList<>();
            List<AudioProcessor.RealTimeTrack> built = new ArrayList<>();
            for (SidecarData.MusicConfig s : doc.songs) {
                if (s == null) continue;
                String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
                trackNames.add(tr);
                String wavStr = (s.timeline_file != null && !s.timeline_file.isBlank()) ? s.timeline_file
                        : ((s.wav != null && !s.wav.isBlank()) ? s.wav : s.file);
                if (wavStr == null || wavStr.isBlank()) continue;
                Path wp = Path.of(wavStr);
                if (!Files.isRegularFile(wp)) continue;
                int[] ticks = FlashbackBridge.getAudioTicksForTrack(tr);
                int sTick = (ticks != null && ticks.length > 0) ? ticks[0] : startTick;
                double songVidSec = FlashbackBridge.videoSecondsAt(sTick);
                // Skip songs that start completely after Export Out
                if (songVidSec >= expEndVidSec - 0.02) continue;
                // Skip songs that already ended completely before Export In (important for multi-song test exports!)
                double knownDur = (s.clip_length > 0.1)
                        ? (s.clip_length / Math.max(0.5, s.speed))
                        : ((s.duration != null && s.duration > 0.1) ? Math.max(0.5, (s.duration - Math.max(0.0, s.offset)) / Math.max(0.5, s.speed)) : 0.0);
                if (knownDur > 0.1 && (songVidSec + knownDur) <= expStartVidSec + 0.05) continue;
                double delaySec = Math.max(0.0, songVidSec - expStartVidSec);
                double trimSec = Math.max(0.0, expStartVidSec - songVidSec);
                built.add(new AudioProcessor.RealTimeTrack(wp, delaySec, trimSec));
            }
            if (!built.isEmpty()) {
                jobSettingsEditorState = es;
                if (es != null) {
                    jobMutedSettingsTracks = FlashbackBridge.setAudioTracksEnabledOnState(es, trackNames, false);
                }
                jobMutedLiveTracks = FlashbackBridge.setAudioTracksEnabled(trackNames, false);
                FlashbackBridge.stopFlashbackAudio();
                jobRealTimeTracks = built;
                jobOutputPath = outPath;
                jobTimelapseGameVol = hasTl ? cfg.timelapse_game_vol : cfg.normal_game_vol;
                jobNormalizeGameSfx = cfg.normalize_game_sfx;
                jobNormalizeOnly = false;
                jobYoutubeMasterLufs = cfg.youtube_master_lufs;
            } else if (cfg.normalize_game_sfx || cfg.youtube_master_lufs) {
                jobOutputPath = outPath;
                jobTimelapseGameVol = hasTl ? cfg.timelapse_game_vol : cfg.normal_game_vol;
                jobNormalizeGameSfx = cfg.normalize_game_sfx;
                jobNormalizeOnly = cfg.normalize_game_sfx;
                jobYoutubeMasterLufs = cfg.youtube_master_lufs;
            }
        } catch (Throwable ignored) {}
    }

    /**
     * Called at {@code ExportJob.run()} RETURN once Flashback has finished writing and closing the MP4.
     * Restores muted timeline tracks and losslessly muxes untouched 1.0x music + normalized Game SFX.
     */
    public static void onExportJobFinish(Object exportJob) {
        final Object es = jobSettingsEditorState;
        final List<String> mutedS = jobMutedSettingsTracks;
        final List<String> mutedL = jobMutedLiveTracks;
        final List<AudioProcessor.RealTimeTrack> rt = jobRealTimeTracks;
        final Path outPath = jobOutputPath;
        final float gameVol = jobTimelapseGameVol;
        final boolean normSfx = jobNormalizeGameSfx;
        final boolean normOnly = jobNormalizeOnly;
        final boolean ytMaster = jobYoutubeMasterLufs;

        // Auto-calibrate real 1080p-equivalent export render speed from this completed export!
        if (calStartWallMs > 0L && calEstFrames >= 60.0) {
            double wallSec = (System.currentTimeMillis() - calStartWallMs) / 1000.0;
            if (wallSec >= 2.0) {
                double rawFps = calEstFrames / wallSec;
                double pxScale = ((double) calWidth * (double) calHeight) / (1920.0 * 1080.0);
                double ssaaScale = calSsaa ? 3.2 : 1.0;
                double dummyScale = 1.0 + Math.max(0, calDummyFrames);
                double norm1080Fps = rawFps * Math.pow(Math.max(0.25, pxScale), 0.72) * ssaaScale * dummyScale;
                if (norm1080Fps >= 3.0 && norm1080Fps <= 2000.0) {
                    try {
                        ExportHelper.Config c = ExportHelper.loadConfig();
                        c.measured_export_fps_1080p = (c.measured_export_fps_1080p > 1.0)
                                ? (c.measured_export_fps_1080p * 0.6 + norm1080Fps * 0.4)
                                : norm1080Fps;
                        ExportHelper.saveConfig(c);
                    } catch (Throwable ignored) {}
                }
            }
        }
        calStartWallMs = 0L;
        calEstFrames = 0.0;

        jobSettingsEditorState = null;
        jobMutedSettingsTracks = Collections.emptyList();
        jobMutedLiveTracks = Collections.emptyList();
        jobRealTimeTracks = Collections.emptyList();
        jobOutputPath = null;
        jobNormalizeOnly = false;
        jobYoutubeMasterLufs = false;

        try {
            if (es != null && !mutedS.isEmpty()) {
                FlashbackBridge.setAudioTracksEnabledOnState(es, mutedS, true);
            }
            if (!mutedL.isEmpty()) {
                FlashbackBridge.setAudioTracksEnabled(mutedL, true);
            }
        } catch (Throwable ignored) {}

        if (outPath == null || (rt.isEmpty() && !normOnly && !ytMaster)) return;

        MUX_WORKER.execute(() -> {
            try {
                // Brief settle so Windows/FFmpeg fully flushes & closes the finished MP4 handle
                for (int i = 0; i < 12; i++) {
                    if (Files.isRegularFile(outPath) && Files.size(outPath) >= 4096L) break;
                    Thread.sleep(150L);
                }
                if (!Files.isRegularFile(outPath) || Files.size(outPath) < 4096L) return;
                Thread.sleep(200L);
                String err = "";
                if (!rt.isEmpty()) {
                    err = AudioProcessor.muxRealTimeMusicOntoMp4(outPath, rt, gameVol, normSfx);
                } else if (normOnly) {
                    err = AudioProcessor.normalizeMp4GameAudio(outPath, gameVol);
                }
                if (err.isEmpty() && ytMaster) {
                    err = AudioProcessor.masterYouTubeLufs(outPath);
                }
                if (err.isEmpty()) {
                    String tag = ytMaster ? " (-14 LUFS YouTube Master!)" : "!";
                    McsmPanel.postExportToast("Audio balanced & finalized on " + outPath.getFileName() + tag, false);
                } else {
                    McsmPanel.postExportToast("Post-export audio warning: " + err, true);
                }
            } catch (Throwable t) {
                McsmPanel.postExportToast("Post-export audio error: " + t.getMessage(), true);
            }
        });
    }

    private static Object readSettings(Object exportJob) {
        if (exportJob == null) return null;
        try {
            Method m = exportJob.getClass().getMethod("getSettings");
            return m.invoke(exportJob);
        } catch (Throwable ignored) {}
        try {
            Field f = exportJob.getClass().getDeclaredField("settings");
            f.setAccessible(true);
            return f.get(exportJob);
        } catch (Throwable ignored) {}
        return null;
    }

    private static Object invokeObj(Object target, String name) {
        try { return target.getClass().getMethod(name).invoke(target); } catch (Throwable ignored) { return null; }
    }

    private static boolean invokeBool(Object target, String name, boolean def) {
        Object v = invokeObj(target, name);
        return v instanceof Boolean b ? b : def;
    }

    private static int invokeInt(Object target, String name, int def) {
        Object v = invokeObj(target, name);
        return v instanceof Number n ? n.intValue() : def;
    }

    private static Path invokePath(Object target, String name) {
        Object v = invokeObj(target, name);
        return v instanceof Path p ? p : null;
    }

    /** Detects the user's primary display native resolution (e.g. 2560x1440, 3440x1440, 3840x2160). */
    public static int[] detectNativeResolution() {
        int[] c = cachedNativeRes;
        if (c != null) return c;
        int w = 0, h = 0;
        try {
            long mon = GLFW.glfwGetPrimaryMonitor();
            if (mon != 0L) {
                GLFWVidMode vm = GLFW.glfwGetVideoMode(mon);
                if (vm != null && vm.width() >= 640 && vm.height() >= 360) {
                    w = vm.width();
                    h = vm.height();
                }
            }
        } catch (Throwable ignored) {}
        if (w <= 0 || h <= 0) {
            try {
                Minecraft mc = Minecraft.getInstance();
                if (mc != null && mc.getWindow() != null) {
                    w = mc.getWindow().getScreenWidth();
                    h = mc.getWindow().getScreenHeight();
                }
            } catch (Throwable ignored) {}
        }
        if (w < 640 || h < 360) {
            w = 1920;
            h = 1080;
        }
        // Ensure even dimensions for H.264 yuv420p compatibility
        w = (w / 2) * 2;
        h = (h / 2) * 2;
        int[] res = new int[]{w, h};
        cachedNativeRes = res;
        return res;
    }

    /** Recommends a crisp H.264 bitrate (Mbps) matched to pixel count for Minecraft + shaders. */
    public static int recommendedBitrateFor(int width, int height) {
        long px = (long) Math.max(1, width) * (long) Math.max(1, height);
        if (px <= 1920L * 1080L + 100_000L) return 45;
        if (px <= 2560L * 1440L + 200_000L) return 65;
        if (px <= 3440L * 1440L + 300_000L) return 75;
        return 90;
    }

    /**
     * Keeps chunk builds responsive during live Flashback editing when enabled:
     * switches {@code PrioritizeChunkUpdates} to {@code NEARBY} (Fully Blocking), disables MC 26.1+
     * chunk fade-in, and pumps extra section uploads right after scrubbing/skipping/jumping.
     * Restores the user's original graphics settings cleanly when toggled OFF or leaving the replay.
     */
    public static void tickLiveChunkPrewarm(boolean enabled) {
        boolean inReplay = FlashbackBridge.isReplayOpen() && !FlashbackBridge.isExporting();
        if (!enabled || !inReplay) {
            if (livePrewarmApplied && !FlashbackBridge.isExporting()) {
                restoreLiveChunkSettings();
            }
            liveLastTick = -1;
            livePumpFramesLeft = 0;
            return;
        }
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc == null) return;
            if (!livePrewarmApplied && mc.options != null) {
                liveSavedPrioritize = mc.options.prioritizeChunkUpdates().get();
                if (liveSavedPrioritize != PrioritizeChunkUpdates.NEARBY) {
                    mc.options.prioritizeChunkUpdates().set(PrioritizeChunkUpdates.NEARBY);
                }
                try {
                    Method mFade = mc.options.getClass().getMethod("chunkSectionFadeInTime");
                    Object opt = mFade.invoke(mc.options);
                    if (opt != null) {
                        Method mGet = opt.getClass().getMethod("get");
                        Method mSet = opt.getClass().getMethod("set", Object.class);
                        Object cur = mGet.invoke(opt);
                        if (cur instanceof Double d && d > 0.0) {
                            liveSavedFadeOpt = opt;
                            liveSavedFadeVal = d;
                            mSet.invoke(opt, 0.0d);
                        }
                    }
                } catch (Throwable ignored) {}
                livePrewarmApplied = true;
                livePumpFramesLeft = 8; // warm immediately on replay open!
            }
            int curTick = FlashbackBridge.currentTick();
            if (liveLastTick >= 0 && Math.abs(curTick - liveLastTick) > 20) {
                // Scrubbed / jumped / crossed a Skip cut -> pump extra chunk uploads immediately!
                livePumpFramesLeft = Math.max(livePumpFramesLeft, 6);
            }
            liveLastTick = curTick;
            if (livePumpFramesLeft > 0) {
                livePumpFramesLeft--;
                pumpChunkUploads(mc, 3);
            }
        } catch (Throwable ignored) {}
    }

    /** Immediately forces pending chunk meshes around the camera to compile and upload to GPU. */
    public static void warmChunksNow() {
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc == null || mc.levelRenderer == null) return;
            try { mc.levelRenderer.needsUpdate(); } catch (Throwable ignored) {}
            pumpChunkUploads(mc, 10);
            livePumpFramesLeft = 6;
        } catch (Throwable ignored) {}
    }

    private static void pumpChunkUploads(Minecraft mc, int passes) {
        if (mc == null || mc.levelRenderer == null) return;
        try {
            Object dispatcher = mc.levelRenderer.getSectionRenderDispatcher();
            if (dispatcher == null) return;
            Method mUpload = null;
            for (String nm : new String[]{"uploadAllPendingUploads", "method_3627"}) {
                try {
                    mUpload = dispatcher.getClass().getMethod(nm);
                    break;
                } catch (Throwable ignored) {}
            }
            if (mUpload != null) {
                for (int i = 0; i < passes; i++) {
                    mUpload.invoke(dispatcher);
                }
            }
        } catch (Throwable ignored) {}
    }

    private static void restoreLiveChunkSettings() {
        livePrewarmApplied = false;
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc != null && mc.options != null && liveSavedPrioritize != null) {
                mc.options.prioritizeChunkUpdates().set(liveSavedPrioritize);
            }
            if (liveSavedFadeOpt != null && liveSavedFadeVal != null) {
                Method mSet = liveSavedFadeOpt.getClass().getMethod("set", Object.class);
                mSet.invoke(liveSavedFadeOpt, liveSavedFadeVal);
            }
        } catch (Throwable ignored) {
        } finally {
            liveSavedPrioritize = null;
            liveSavedFadeOpt = null;
            liveSavedFadeVal = null;
        }
    }

    public static void onExportStart() {
        hasPrev = false;
        prevTick = -1.0;
        savedPrioritize = null;
        savedFadeOpt = null;
        savedFadeVal = null;

        ExportHelper.Config cfg = ExportHelper.loadConfig();
        activeAntiGap = cfg.anti_gap_cuts;
        activeCutWarmup = Math.max(0, Math.min(30, cfg.cut_warmup_frames));
        activeBaseDummy = Math.max(0, Math.min(12, cfg.export_dummy_frames));

        if (!activeAntiGap) return;

        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc != null && mc.options != null) {
                savedPrioritize = mc.options.prioritizeChunkUpdates().get();
                if (savedPrioritize != PrioritizeChunkUpdates.NEARBY) {
                    mc.options.prioritizeChunkUpdates().set(PrioritizeChunkUpdates.NEARBY);
                }
                // MC 26.1+: disable chunk fade-in transition during export so newly loaded chunks appear solid immediately
                try {
                    Method mFade = mc.options.getClass().getMethod("chunkSectionFadeInTime");
                    Object opt = mFade.invoke(mc.options);
                    if (opt != null) {
                        Method mGet = opt.getClass().getMethod("get");
                        Method mSet = opt.getClass().getMethod("set", Object.class);
                        Object cur = mGet.invoke(opt);
                        if (cur instanceof Double d && d > 0.0) {
                            savedFadeOpt = opt;
                            savedFadeVal = d;
                            mSet.invoke(opt, 0.0d);
                        }
                    }
                } catch (Throwable ignored) {}
            }
        } catch (Throwable ignored) {}
    }

    public static void onExportEnd() {
        hasPrev = false;
        prevTick = -1.0;
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc != null && mc.options != null && savedPrioritize != null) {
                mc.options.prioritizeChunkUpdates().set(savedPrioritize);
            }
        } catch (Throwable ignored) {}
        savedPrioritize = null;
        if (savedFadeOpt != null && savedFadeVal != null) {
            try {
                Method mSet = savedFadeOpt.getClass().getMethod("set", Object.class);
                mSet.invoke(savedFadeOpt, savedFadeVal);
            } catch (Throwable ignored) {}
        }
        savedFadeOpt = null;
        savedFadeVal = null;
    }

    /**
     * Called right after Flashback applies keyframes for the current export frame and immediately
     * before Flashback reads {@code extraDummyFrames} to run warmup passes.
     */
    public static int computeDummyFramesForCurrentFrame(double tickDouble) {
        if (!activeAntiGap) {
            return activeBaseDummy;
        }
        boolean isCut = false;
        try {
            Minecraft mc = Minecraft.getInstance();
            Entity cam = (mc != null)
                    ? (mc.getCameraEntity() != null ? mc.getCameraEntity() : mc.player)
                    : null;
            if (cam != null) {
                Vec3 pos = cam.position();
                float yaw = cam.getYRot();
                float pitch = cam.getXRot();
                if (!hasPrev) {
                    hasPrev = true;
                    isCut = true;
                } else {
                    double dx = pos.x - prevX;
                    double dy = pos.y - prevY;
                    double dz = pos.z - prevZ;
                    double distSq = dx * dx + dy * dy + dz * dz;
                    float dyaw = Math.abs(wrapDegrees(yaw - prevYaw));
                    float dpitch = Math.abs(pitch - prevPitch);
                    double dtick = prevTick >= 0.0 ? Math.abs(tickDouble - prevTick) : 0.0;
                    if (distSq > 64.0 /* > 8 blocks */ || dyaw > 35.0f || dpitch > 30.0f || dtick > 25.0) {
                        isCut = true;
                    }
                }
                prevX = pos.x;
                prevY = pos.y;
                prevZ = pos.z;
                prevYaw = yaw;
                prevPitch = pitch;
            }
        } catch (Throwable ignored) {}
        prevTick = tickDouble;

        if (isCut && activeCutWarmup > 0) {
            return Math.max(activeBaseDummy, activeCutWarmup);
        }
        return activeBaseDummy;
    }

    private static float wrapDegrees(float deg) {
        float d = deg % 360.0f;
        if (d >= 180.0f) d -= 360.0f;
        if (d < -180.0f) d += 360.0f;
        return d;
    }
}
