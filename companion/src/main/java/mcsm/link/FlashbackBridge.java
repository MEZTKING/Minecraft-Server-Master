package mcsm.link;

import net.fabricmc.loader.api.FabricLoader;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * Cached reflection bridge to Flashback internals.
 *
 * <p>All classes, fields and methods are resolved once and cached so per-frame calls do zero
 * reflection lookups. Missing or renamed Flashback members degrade gracefully without crashing.
 */
public final class FlashbackBridge {
    private static volatile boolean resolved;
    private static boolean available;

    private static Method mGetReplayServer;
    private static Method mGetDataDirectory;
    private static Field fExportJob;

    private static Method mEditorStateCurrent;
    private static Method mGetExportStartAndEnd;
    private static Field fRealTimeMapping;
    private static Method mUpdateRealTimeMappings;
    private static Method mRealTimeGet;
    private static Method mAcquireRead;
    private static Method mAcquireWrite;
    private static Method mRelease;
    private static Method mGetCurrentScene;
    private static Method mMarkDirty;
    private static Field fSceneTracks;
    private static Field fTrackType;
    private static Field fTrackKeyframes;
    private static Field fTrackEnabled;
    private static Field fTrackCustomName;
    private static java.lang.reflect.Constructor<?> ctorAudioKeyframe;
    private static java.lang.reflect.Constructor<?> ctorKeyframeTrack;
    private static Method mAudioKfType;
    private static Method mKeyframeTypeId;
    private static Method mAudioStopAll;
    private static Method mAudioInvalidateBuffers;
    private static Method mOpenFileDialog;
    private static Method mGetMouseLookVector;
    private static Method mIsMovingCamera;
    private static Field fIsFrameHovered;

    private static Method mGetMetadata;
    private static Method mGetReplayTick;
    private static Method mGetPartialReplayTick;
    private static Method mGetTotalReplayTicks;
    private static Method mGoToReplayTick;
    private static Field fReplayPaused;
    private static Field fReplayUuid;
    private static Field fReplayName;

    private static Method mExportIsRunning;
    private static Method mExportTickDouble;

    private FlashbackBridge() {}

    public static void ensureResolved() {
        if (resolved) return;
        synchronized (FlashbackBridge.class) {
            if (resolved) return;
            try {
                Class<?> fb = Class.forName("com.moulberry.flashback.Flashback");
                mGetReplayServer = fb.getMethod("getReplayServer");
                try {
                    mGetDataDirectory = fb.getMethod("getDataDirectory");
                } catch (NoSuchMethodException ignored) {}
                try {
                    fExportJob = fb.getField("EXPORT_JOB");
                } catch (NoSuchFieldException ignored) {}

                Class<?> rs = Class.forName("com.moulberry.flashback.playback.ReplayServer");
                mGetMetadata = rs.getMethod("getMetadata");
                mGetReplayTick = rs.getMethod("getReplayTick");
                try {
                    mGetPartialReplayTick = rs.getMethod("getPartialReplayTick");
                } catch (NoSuchMethodException ignored) {}
                mGetTotalReplayTicks = rs.getMethod("getTotalReplayTicks");
                mGoToReplayTick = rs.getMethod("goToReplayTick", int.class);
                fReplayPaused = rs.getField("replayPaused");

                Class<?> meta = Class.forName("com.moulberry.flashback.record.FlashbackMeta");
                fReplayUuid = meta.getField("replayIdentifier");
                fReplayName = meta.getField("name");

                try {
                    Class<?> esm = Class.forName("com.moulberry.flashback.state.EditorStateManager");
                    mEditorStateCurrent = esm.getMethod("getCurrent");
                    Class<?> es = Class.forName("com.moulberry.flashback.state.EditorState");
                    mGetExportStartAndEnd = es.getMethod("getExportStartAndEnd");
                    try {
                        fRealTimeMapping = es.getDeclaredField("realTimeMapping");
                        fRealTimeMapping.setAccessible(true);
                        mUpdateRealTimeMappings = es.getDeclaredMethod("updateRealtimeMappingsIfNeeded");
                        mUpdateRealTimeMappings.setAccessible(true);
                        Class<?> rtm = Class.forName("com.moulberry.flashback.state.RealTimeMapping");
                        mRealTimeGet = rtm.getMethod("getRealTime", float.class);
                    } catch (Throwable ignored) {}
                    try {
                        mAcquireRead = es.getMethod("acquireRead");
                        mAcquireWrite = es.getMethod("acquireWrite");
                        mRelease = es.getMethod("release", long.class);
                        mGetCurrentScene = es.getMethod("getCurrentScene", long.class);
                        mMarkDirty = es.getMethod("markDirty");
                        Class<?> sceneCls = Class.forName("com.moulberry.flashback.state.EditorScene");
                        fSceneTracks = sceneCls.getField("keyframeTracks");
                        Class<?> ktCls = Class.forName("com.moulberry.flashback.state.KeyframeTrack");
                        Class<?> kTypeCls = Class.forName("com.moulberry.flashback.keyframe.KeyframeType");
                        fTrackType = ktCls.getField("keyframeType");
                        fTrackKeyframes = ktCls.getField("keyframesByTick");
                        fTrackEnabled = ktCls.getField("enabled");
                        fTrackCustomName = ktCls.getField("customName");
                        ctorKeyframeTrack = ktCls.getConstructor(kTypeCls);
                        mKeyframeTypeId = kTypeCls.getMethod("id");
                        Class<?> akfCls = Class.forName("com.moulberry.flashback.keyframe.impl.AudioKeyframe");
                        ctorAudioKeyframe = akfCls.getConstructor(Path.class);
                        mAudioKfType = akfCls.getMethod("keyframeType");
                        try {
                            Class<?> fam = Class.forName("com.moulberry.flashback.sound.FlashbackAudioManager");
                            mAudioStopAll = fam.getMethod("stopAll");
                            mAudioInvalidateBuffers = fam.getMethod("invalidateLoadedBuffers");
                        } catch (Throwable ignored) {}
                        try {
                            Class<?> afd = Class.forName("com.moulberry.flashback.exporting.AsyncFileDialogs");
                            mOpenFileDialog = afd.getMethod("openFileDialog", String.class, String.class, String[].class);
                        } catch (Throwable ignored) {}
                        try {
                            Class<?> rui = Class.forName("com.moulberry.flashback.editor.ui.ReplayUI");
                            mGetMouseLookVector = rui.getMethod("getMouseLookVector");
                            mIsMovingCamera = rui.getMethod("isMovingCamera");
                            fIsFrameHovered = rui.getDeclaredField("isFrameHovered");
                            fIsFrameHovered.setAccessible(true);
                        } catch (Throwable ignored) {}
                    } catch (Throwable ignored) {}
                } catch (Throwable ignored) {}

                try {
                    Class<?> ej = Class.forName("com.moulberry.flashback.exporting.ExportJob");
                    mExportIsRunning = ej.getMethod("isRunning");
                    mExportTickDouble = ej.getMethod("getCurrentTickDouble");
                } catch (Throwable ignored) {}

                available = true;
            } catch (Throwable ignored) {
                available = false;
            } finally {
                resolved = true;
            }
        }
    }

    public static boolean isAvailable() {
        ensureResolved();
        return available;
    }

    public static boolean hasRealTimeMapping() {
        ensureResolved();
        return mRealTimeGet != null && fRealTimeMapping != null;
    }

    public static Object replayServer() {
        ensureResolved();
        if (!available) return null;
        try {
            return mGetReplayServer.invoke(null);
        } catch (Throwable ignored) {
            return null;
        }
    }

    public static Object editorState() {
        ensureResolved();
        if (mEditorStateCurrent == null) return null;
        try {
            return mEditorStateCurrent.invoke(null);
        } catch (Throwable ignored) {
            return null;
        }
    }

    public static boolean isReplayOpen() {
        return replayServer() != null;
    }

    public static String currentReplayUuid() {
        Object rs = replayServer();
        if (rs == null) return null;
        try {
            Object meta = mGetMetadata.invoke(rs);
            Object id = meta == null ? null : fReplayUuid.get(meta);
            return id == null ? null : String.valueOf(id);
        } catch (Throwable ignored) {
            return null;
        }
    }

    public static String currentReplayName() {
        Object rs = replayServer();
        if (rs == null) return "";
        try {
            Object meta = mGetMetadata.invoke(rs);
            Object name = meta == null ? null : fReplayName.get(meta);
            return name == null ? "" : String.valueOf(name);
        } catch (Throwable ignored) {
            return "";
        }
    }

    public static int currentTick() {
        Object rs = replayServer();
        if (rs == null) return 0;
        try {
            return (int) mGetReplayTick.invoke(rs);
        } catch (Throwable ignored) {
            return 0;
        }
    }

    public static double partialTick() {
        Object rs = replayServer();
        if (rs == null) return 0.0;
        try {
            if (mGetPartialReplayTick != null) {
                return (double) mGetPartialReplayTick.invoke(rs);
            }
            return (int) mGetReplayTick.invoke(rs);
        } catch (Throwable ignored) {
            return 0.0;
        }
    }

    public static int totalTicks() {
        Object rs = replayServer();
        if (rs == null) return 0;
        try {
            return (int) mGetTotalReplayTicks.invoke(rs);
        } catch (Throwable ignored) {
            return 0;
        }
    }

    public static boolean isPaused() {
        Object rs = replayServer();
        if (rs == null) return true;
        try {
            return fReplayPaused.getBoolean(rs);
        } catch (Throwable ignored) {
            return true;
        }
    }

    public static void setPaused(boolean paused) {
        Object rs = replayServer();
        if (rs == null) return;
        try {
            fReplayPaused.setBoolean(rs, paused);
        } catch (Throwable ignored) {}
    }

    public static boolean goToTick(int tick) {
        Object rs = replayServer();
        if (rs == null) return false;
        try {
            int clamped = Math.max(0, Math.min(tick, Math.max(0, totalTicks())));
            mGoToReplayTick.invoke(rs, clamped);
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static boolean isExporting() {
        ensureResolved();
        if (fExportJob == null || mExportIsRunning == null) return false;
        try {
            Object job = fExportJob.get(null);
            return job != null && (boolean) mExportIsRunning.invoke(job);
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static double activeTickDouble() {
        if (isExporting() && mExportTickDouble != null) {
            try {
                Object job = fExportJob.get(null);
                if (job != null) return (double) mExportTickDouble.invoke(job);
            } catch (Throwable ignored) {}
        }
        return partialTick();
    }

    public static int[] exportRange() {
        Object es = editorState();
        if (es != null && mGetExportStartAndEnd != null) {
            try {
                Object se = mGetExportStartAndEnd.invoke(es);
                if (se != null) {
                    int a = (int) se.getClass().getMethod("start").invoke(se);
                    int b = (int) se.getClass().getMethod("end").invoke(se);
                    if (b > a) return new int[]{a, b};
                }
            } catch (Throwable ignored) {}
        }
        return new int[]{0, Math.max(1, totalTicks())};
    }

    /**
     * Converts a replay tick to real export-video seconds (0 at export start), using Flashback's
     * own {@code RealTimeMapping} so timelapse speed-ups are accounted for automatically.
     */
    public static double videoSecondsAt(double tick) {
        int[] range = exportRange();
        Object es = editorState();
        if (es != null && fRealTimeMapping != null && mRealTimeGet != null) {
            try {
                if (mUpdateRealTimeMappings != null) mUpdateRealTimeMappings.invoke(es);
                Object rtm = fRealTimeMapping.get(es);
                if (rtm != null) {
                    float t0 = (float) mRealTimeGet.invoke(rtm, (float) range[0]);
                    float tNow = (float) mRealTimeGet.invoke(rtm, (float) tick);
                    // RealTimeMapping.getRealTime returns real-time ticks (20 per second), not seconds
                    return Math.max(0.0, (double) (tNow - t0) / 20.0);
                }
            } catch (Throwable ignored) {}
        }
        return Math.max(0.0, (tick - range[0]) / 20.0);
    }

    /** Binary-searches the replay tick whose export-video time matches {@code videoSec}. */
    public static int tickForVideoSeconds(double videoSec) {
        int[] range = exportRange();
        int lo = range[0], hi = Math.max(lo, range[1]);
        if (videoSec <= 0.0) return lo;
        if (videoSec >= videoSecondsAt(hi)) return hi;
        for (int i = 0; i < 24 && hi - lo > 1; i++) {
            int mid = (lo + hi) >>> 1;
            if (videoSecondsAt(mid) < videoSec) lo = mid;
            else hi = mid;
        }
        return Math.abs(videoSecondsAt(lo) - videoSec) <= Math.abs(videoSecondsAt(hi) - videoSec) ? lo : hi;
    }

    public static Path flashbackDataDir() {
        ensureResolved();
        if (mGetDataDirectory != null) {
            try {
                Object p = mGetDataDirectory.invoke(null);
                if (p instanceof Path path) return path;
            } catch (Throwable ignored) {}
        }
        return FabricLoader.getInstance().getGameDir().resolve("flashback");
    }

    public static Path mcsmDir() {
        return flashbackDataDir().resolve("mcsm");
    }

    public static Path sidecarPath(String replayUuid) {
        return mcsmDir().resolve(replayUuid + ".json");
    }

    public static boolean isRegisteredCopy(String replayUuid) {
        if (replayUuid == null || replayUuid.isEmpty()) return false;
        try {
            Path reg = mcsmDir().resolve("registry.json");
            if (!Files.isRegularFile(reg)) return false;
            String raw = Files.readString(reg);
            return raw.contains("\"" + replayUuid + "\"");
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static boolean isTimelineAudioSupported() {
        ensureResolved();
        return mAcquireWrite != null && ctorAudioKeyframe != null && ctorKeyframeTrack != null;
    }

    /** True if the active Flashback scene has at least one enabled AUDIO track with a keyframe. */
    @SuppressWarnings("unchecked")
    public static boolean hasTimelineAudio() {
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null) return false;
        Object es = editorState();
        if (es == null) return false;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return false;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return false;
            for (Object tr : tracks) {
                if (!fTrackEnabled.getBoolean(tr)) continue;
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id)) {
                    java.util.Map<?, ?> kfs = (java.util.Map<?, ?>) fTrackKeyframes.get(tr);
                    if (kfs != null && !kfs.isEmpty()) return true;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return false;
    }

    /** 3D unit look direction from the camera through the user's current mouse cursor in Flashback's viewport. */
    public static net.minecraft.world.phys.Vec3 mouseLookVector() {
        ensureResolved();
        if (mGetMouseLookVector != null) {
            try {
                Object v = mGetMouseLookVector.invoke(null);
                if (v instanceof net.minecraft.world.phys.Vec3 vec) return vec;
            } catch (Throwable ignored) {}
        }
        return null;
    }

    public static boolean isViewportHovered() {
        ensureResolved();
        if (fIsFrameHovered != null) {
            try { return fIsFrameHovered.getBoolean(null); } catch (Throwable ignored) {}
        }
        return false;
    }

    public static boolean isMovingCamera() {
        ensureResolved();
        if (mIsMovingCamera != null) {
            try { return (boolean) mIsMovingCamera.invoke(null); } catch (Throwable ignored) {}
        }
        return false;
    }

    /** Opens Flashback's native non-blocking Windows/OS file picker for audio files. */
    @SuppressWarnings("unchecked")
    public static java.util.concurrent.CompletableFuture<String> openAudioFileDialog(String initialDir) {
        ensureResolved();
        if (mOpenFileDialog != null) {
            try {
                String dir = (initialDir == null || initialDir.isEmpty())
                        ? System.getProperty("user.home", "") : initialDir;
                String[] exts = {"mp3", "wav", "ogg", "flac", "m4a", "aac", "opus"};
                return (java.util.concurrent.CompletableFuture<String>) mOpenFileDialog.invoke(null, dir, "Audio files", exts);
            } catch (Throwable ignored) {}
        }
        return java.util.concurrent.CompletableFuture.completedFuture(null);
    }

    /** Opens Flashback's native non-blocking Windows/OS file picker for lyrics (.lrc / .srt / .txt). */
    @SuppressWarnings("unchecked")
    public static java.util.concurrent.CompletableFuture<String> openLyricsFileDialog(String initialDir) {
        ensureResolved();
        if (mOpenFileDialog != null) {
            try {
                String dir = (initialDir == null || initialDir.isEmpty())
                        ? System.getProperty("user.home", "") : initialDir;
                String[] exts = {"lrc", "srt", "txt"};
                return (java.util.concurrent.CompletableFuture<String>) mOpenFileDialog.invoke(null, dir, "Lyrics files (.lrc, .srt, .txt)", exts);
            } catch (Throwable ignored) {}
        }
        return java.util.concurrent.CompletableFuture.completedFuture(null);
    }

    /**
     * Samples Flashback's active {@code CAMERA} keyframe track at {@code tick}, returning
     * {@code [x, y, z, yaw, pitch]} (linearly interpolated with shortest-angle yaw), or {@code null}
     * if the active scene has no camera keyframes.
     */
    @SuppressWarnings("unchecked")
    public static double[] sampleCameraAtTick(int tick) {
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null || fTrackType == null || fTrackKeyframes == null) return null;
        Object es = editorState();
        if (es == null) return null;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return null;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            java.util.TreeMap<Integer, double[]> pts = new java.util.TreeMap<>();
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!"camera".equalsIgnoreCase(id)) continue;
                if (fTrackEnabled != null && !fTrackEnabled.getBoolean(tr)) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.isEmpty()) continue;
                for (var e : kfs.entrySet()) {
                    Object kf = e.getValue();
                    if (kf == null) continue;
                    try {
                        Class<?> cls = kf.getClass();
                        Object pos = cls.getField("position").get(kf);
                        double x = pos.getClass().getField("x").getDouble(pos);
                        double y = pos.getClass().getField("y").getDouble(pos);
                        double z = pos.getClass().getField("z").getDouble(pos);
                        float yaw = cls.getField("yaw").getFloat(kf);
                        float pitch = cls.getField("pitch").getFloat(kf);
                        pts.put(e.getKey(), new double[]{x, y, z, yaw, pitch});
                    } catch (Throwable ignored) {}
                }
                if (!pts.isEmpty()) break;
            }
            if (pts.isEmpty()) return null;
            var floor = pts.floorEntry(tick);
            var ceil = pts.ceilingEntry(tick);
            if (floor == null) return ceil.getValue().clone();
            if (ceil == null || floor.getKey().equals(ceil.getKey())) return floor.getValue().clone();
            double t = (tick - floor.getKey()) / (double) (ceil.getKey() - floor.getKey());
            // Smoothstep easing approximates Flashback's smooth camera curves nicely
            double s = t * t * (3.0 - 2.0 * t);
            double[] a = floor.getValue(), b = ceil.getValue();
            double dyaw = ((b[3] - a[3] + 540.0) % 360.0) - 180.0;
            return new double[]{
                    a[0] + (b[0] - a[0]) * s,
                    a[1] + (b[1] - a[1]) * s,
                    a[2] + (b[2] - a[2]) * s,
                    a[3] + dyaw * s,
                    a[4] + (b[4] - a[4]) * s
            };
        } catch (Throwable ignored) {
            return null;
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    public static void stopFlashbackAudio() {
        ensureResolved();
        if (mAudioStopAll != null) {
            try { mAudioStopAll.invoke(null); } catch (Throwable ignored) {}
        }
    }

    public static void invalidateFlashbackAudioBuffers() {
        ensureResolved();
        if (mAudioInvalidateBuffers != null) {
            try { mAudioInvalidateBuffers.invoke(null); } catch (Throwable ignored) {}
        }
    }

    /** True if the active Flashback scene has a named enabled AUDIO track with at least one keyframe. */
    @SuppressWarnings("unchecked")
    public static boolean hasAudioTrack(String trackName) {
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null || trackName == null) return false;
        Object es = editorState();
        if (es == null) return false;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return false;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return false;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id) && trackName.equals(fTrackCustomName.get(tr))) {
                    java.util.Map<?, ?> kfs = (java.util.Map<?, ?>) fTrackKeyframes.get(tr);
                    if (kfs != null && !kfs.isEmpty()) return true;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return false;
    }

    /**
     * Adds or moves an {@code AudioKeyframe} onto a named Flashback AUDIO track (e.g. {@code "mcsm: Song 2"})
     * so each song gets its own independent draggable track on Flashback's timeline.
     */
    public static String putAudioOnTimeline(String audioPath, int tick, boolean replaceMcsm) {
        return putAudioOnTrack("mcsm music", audioPath, tick, replaceMcsm);
    }

    @SuppressWarnings("unchecked")
    public static String putAudioOnTrack(String trackName, String audioPath, int tick, boolean replaceTrack) {
        ensureResolved();
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        stopFlashbackAudio();
        if (trackName == null || trackName.isEmpty()) trackName = "mcsm music";
        if (!isTimelineAudioSupported()) return "Timeline audio API not available in this Flashback version";
        if (audioPath == null || audioPath.isEmpty() || !Files.isRegularFile(Path.of(audioPath))) {
            return "Audio file not found: " + audioPath;
        }
        Object es = editorState();
        if (es == null) return "No Flashback editor state open";
        long stamp = 0L;
        try {
            Object audioKf = ctorAudioKeyframe.newInstance(Path.of(audioPath));
            Object audioType = mAudioKfType.invoke(audioKf);
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            Object targetTrack = null;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                String cname = String.valueOf(fTrackCustomName.get(tr));
                if ("audio".equalsIgnoreCase(id) && trackName.equals(cname)) {
                    targetTrack = tr;
                    break;
                }
            }
            if (targetTrack == null) {
                targetTrack = ctorKeyframeTrack.newInstance(audioType);
                fTrackCustomName.set(targetTrack, trackName);
                fTrackEnabled.setBoolean(targetTrack, true);
                tracks.add(targetTrack);
            }
            java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(targetTrack);
            if (replaceTrack) kfs.clear();
            int clamped = Math.max(0, Math.min(tick, Math.max(0, totalTicks())));
            kfs.put(clamped, audioKf);
            fTrackEnabled.setBoolean(targetTrack, true);
            mMarkDirty.invoke(es);
            return "";
        } catch (Throwable t) {
            return "Failed to add audio track: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /**
     * Replaces the audio file on every existing keyframe of {@code trackName} while keeping the exact
     * tick(s) where you dragged the clip on Flashback's timeline.
     */
    public static String updateMcsmAudioPathOnTimeline(String audioPath) {
        return updateAudioPathOnTrack("mcsm music", audioPath);
    }

    @SuppressWarnings("unchecked")
    public static String updateAudioPathOnTrack(String trackName, String audioPath) {
        ensureResolved();
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        stopFlashbackAudio();
        invalidateFlashbackAudioBuffers();
        if (trackName == null || trackName.isEmpty()) trackName = "mcsm music";
        if (!isTimelineAudioSupported()) return "Timeline audio API not available";
        if (audioPath == null || audioPath.isEmpty() || !Files.isRegularFile(Path.of(audioPath))) {
            return "Audio file not found: " + audioPath;
        }
        Object es = editorState();
        if (es == null) return "No Flashback editor state open";
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            Object targetTrack = null;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id) && trackName.equals(fTrackCustomName.get(tr))) {
                    targetTrack = tr;
                    break;
                }
            }
            if (targetTrack == null) return "";
            java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(targetTrack);
            if (kfs == null || kfs.isEmpty()) return "";
            Integer[] ticks = kfs.keySet().toArray(new Integer[0]);
            for (int tk : ticks) {
                kfs.put(tk, ctorAudioKeyframe.newInstance(Path.of(audioPath)));
            }
            mMarkDirty.invoke(es);
            invalidateFlashbackAudioBuffers();
            return "";
        } catch (Throwable t) {
            return "Failed to update track: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /** Returns the sorted start ticks currently placed on {@code trackName}. */
    public static int[] getMcsmAudioTicks() { return getAudioTicksForTrack("mcsm music"); }

    @SuppressWarnings("unchecked")
    public static int[] getAudioTicksForTrack(String trackName) {
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null || trackName == null) return new int[0];
        Object es = editorState();
        if (es == null) return new int[0];
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return new int[0];
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id) && trackName.equals(fTrackCustomName.get(tr))) {
                    java.util.Map<Integer, ?> kfs = (java.util.Map<Integer, ?>) fTrackKeyframes.get(tr);
                    if (kfs == null || kfs.isEmpty()) return new int[0];
                    int[] out = new int[kfs.size()];
                    int i = 0;
                    for (Integer k : kfs.keySet()) out[i++] = k;
                    java.util.Arrays.sort(out);
                    return out;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return new int[0];
    }

    /** Shifts every clip on {@code trackName} by {@code deltaTicks}. */
    public static String nudgeMcsmAudio(int deltaTicks) { return nudgeAudioTrack("mcsm music", deltaTicks); }

    @SuppressWarnings("unchecked")
    public static String nudgeAudioTrack(String trackName, int deltaTicks) {
        ensureResolved();
        if (!isTimelineAudioSupported()) return "Timeline audio API not available";
        stopFlashbackAudio();
        Object es = editorState();
        if (es == null) return "No editor state open";
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id) && trackName.equals(fTrackCustomName.get(tr))) {
                    java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                    if (kfs == null || kfs.isEmpty()) return "No clip on track";
                    int maxT = Math.max(0, totalTicks());
                    java.util.TreeMap<Integer, Object> moved = new java.util.TreeMap<>();
                    for (var e : kfs.entrySet()) {
                        moved.put(Math.max(0, Math.min(maxT, e.getKey() + deltaTicks)), e.getValue());
                    }
                    kfs.clear();
                    kfs.putAll(moved);
                    mMarkDirty.invoke(es);
                    return "";
                }
            }
            return "Track '" + trackName + "' not on timeline yet";
        } catch (Throwable t) {
            return "Nudge failed: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    public static final class KeyframeTriggerResult {
        public final String error;
        public final boolean inserted;
        public final Object popup;
        public final int tick;
        public final String typeSimpleName;

        KeyframeTriggerResult(String error, boolean inserted, Object popup, int tick, String typeSimpleName) {
            this.error = error;
            this.inserted = inserted;
            this.popup = popup;
            this.tick = tick;
            this.typeSimpleName = typeSimpleName;
        }
    }

    /**
     * Triggers creation of any Flashback keyframe type at the current playhead tick.
     * Direct types (Camera, first Timelapse) are inserted immediately; interactive types
     * (Orbit, Track Entity, Shake, FOV, Speed, Time of Day, Freeze, 2nd+ Timelapse) return
     * Flashback's native {@code KeyframeCreatePopup} to be rendered cleanly in ImGui.
     * Works identically on Flashback 0.39.x (MC 1.21.5–1.21.11) and 0.40+ (MC 26.1+).
     */
    @SuppressWarnings("unchecked")
    public static KeyframeTriggerResult triggerKeyframeAtPlayhead(String typeSimpleName) {
        ensureResolved();
        Object es = editorState();
        if (es == null) return new KeyframeTriggerResult("No replay open", false, null, 0, typeSimpleName);
        if (mAcquireWrite == null || mRelease == null || mGetCurrentScene == null
                || fSceneTracks == null || fTrackType == null || ctorKeyframeTrack == null) {
            return new KeyframeTriggerResult("Flashback scene API unavailable", false, null, 0, typeSimpleName);
        }
        int tick = currentTick();
        try {
            Class<?> typeCls = Class.forName("com.moulberry.flashback.keyframe.types." + typeSimpleName);
            Object typeInst = typeCls.getField("INSTANCE").get(null);
            Object direct = typeCls.getMethod("createDirect").invoke(typeInst);
            if (direct != null) {
                String err = insertKeyframeOnTrack(typeSimpleName, tick, direct);
                return new KeyframeTriggerResult(err, err.isEmpty(), null, tick, typeSimpleName);
            }
            // Mirror Flashback's TimelineWindow: first Timelapse keyframe drops tick 0 directly
            if ("TimelapseKeyframeType".equals(typeSimpleName) && isTrackEmptyForType(es, typeInst)) {
                Class<?> tlCls = Class.forName("com.moulberry.flashback.keyframe.impl.TimelapseKeyframe");
                Object tlKf = tlCls.getConstructor(int.class).newInstance(0);
                String err = insertKeyframeOnTrack(typeSimpleName, tick, tlKf);
                return new KeyframeTriggerResult(err, err.isEmpty(), null, tick, typeSimpleName);
            }
            Object popup = typeCls.getMethod("createPopup").invoke(typeInst);
            if (popup != null) {
                return new KeyframeTriggerResult("", false, popup, tick, typeSimpleName);
            }
            return new KeyframeTriggerResult("Keyframe type '" + typeSimpleName + "' cannot be created directly", false, null, tick, typeSimpleName);
        } catch (Throwable t) {
            Throwable c = t.getCause() != null ? t.getCause() : t;
            return new KeyframeTriggerResult("Keyframe failed: " + c.getMessage(), false, null, tick, typeSimpleName);
        }
    }

    @SuppressWarnings("unchecked")
    private static boolean isTrackEmptyForType(Object es, Object typeInst) {
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return true;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            for (Object tr : tracks) {
                if (fTrackType.get(tr) == typeInst) {
                    java.util.Map<?, ?> kfs = (java.util.Map<?, ?>) fTrackKeyframes.get(tr);
                    return kfs == null || kfs.isEmpty();
                }
            }
            return true;
        } catch (Throwable ignored) {
            return true;
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /**
     * Inserts a constructed Flashback {@code Keyframe} onto the matching track (auto-creating
     * the track if none exists yet), registering it with Flashback's Undo/Redo history.
     */
    @SuppressWarnings("unchecked")
    public static String insertKeyframeOnTrack(String typeSimpleName, int tick, Object keyframe) {
        ensureResolved();
        Object es = editorState();
        if (es == null) return "No replay open";
        long stamp = 0L;
        try {
            Class<?> typeCls = Class.forName("com.moulberry.flashback.keyframe.types." + typeSimpleName);
            Object typeInst = typeCls.getField("INSTANCE").get(null);
            Class<?> kfBaseCls = Class.forName("com.moulberry.flashback.keyframe.Keyframe");

            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active Flashback scene";

            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            int chosenIdx = -1;
            int fallbackIdx = -1;
            for (int i = 0; i < tracks.size(); i++) {
                Object tr = tracks.get(i);
                if (fTrackType.get(tr) == typeInst) {
                    if (fTrackEnabled == null || fTrackEnabled.getBoolean(tr)) {
                        chosenIdx = i;
                        break;
                    }
                    if (fallbackIdx < 0) fallbackIdx = i;
                }
            }
            if (chosenIdx < 0) chosenIdx = fallbackIdx;
            if (chosenIdx < 0) {
                Object newTrack = ctorKeyframeTrack.newInstance(typeInst);
                tracks.add(newTrack);
                chosenIdx = tracks.size() - 1;
            }
            Method setKf = scene.getClass().getMethod("setKeyframe", int.class, int.class, kfBaseCls);
            setKf.invoke(scene, chosenIdx, tick, keyframe);
            if (mMarkDirty != null) mMarkDirty.invoke(es);
            return "";
        } catch (Throwable t) {
            Throwable c = t.getCause() != null ? t.getCause() : t;
            return "Keyframe insert failed: " + c.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    public static String addCameraKeyframeAtPlayhead() {
        return triggerKeyframeAtPlayhead("CameraKeyframeType").error;
    }

    public static final class AudioClipInfo {
        public final String trackName;
        public final int startTick;
        public final String path;

        AudioClipInfo(String trackName, int startTick, String path) {
            this.trackName = trackName;
            this.startTick = startTick;
            this.path = path;
        }
    }

    /** Finds the track name and start tick for a specific Flashback {@code AudioKeyframe} instance. */
    @SuppressWarnings("unchecked")
    public static AudioClipInfo findAudioClipInfo(Object audioKeyframe) {
        ensureResolved();
        if (audioKeyframe == null) return null;
        String kfPath = "";
        try {
            Object p = audioKeyframe.getClass().getField("path").get(audioKeyframe);
            if (p != null) kfPath = p.toString();
        } catch (Throwable ignored) {}
        Object es = editorState();
        if (es == null || mAcquireRead == null || mRelease == null || mGetCurrentScene == null) {
            return new AudioClipInfo("", currentTick(), kfPath);
        }
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return new AudioClipInfo("", currentTick(), kfPath);
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            AudioClipInfo byPathFallback = null;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!"audio".equalsIgnoreCase(id)) continue;
                String trName = String.valueOf(fTrackCustomName.get(tr) == null ? "" : fTrackCustomName.get(tr));
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs == null) continue;
                for (var e : kfs.entrySet()) {
                    if (e.getValue() == audioKeyframe) {
                        return new AudioClipInfo(trName, e.getKey(), kfPath);
                    }
                    if (byPathFallback == null && !kfPath.isEmpty() && e.getValue() != null) {
                        try {
                            Object p2 = e.getValue().getClass().getField("path").get(e.getValue());
                            if (p2 != null && kfPath.equalsIgnoreCase(p2.toString())) {
                                byPathFallback = new AudioClipInfo(trName, e.getKey(), kfPath);
                            }
                        } catch (Throwable ignored) {}
                    }
                }
            }
            if (byPathFallback != null) return byPathFallback;
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return new AudioClipInfo("", currentTick(), kfPath);
    }

    /** Moves an audio track so its first clip starts at {@code targetTick} (preserving relative spacing). */
    public static String moveAudioTrackToTick(String trackName, int targetTick) {
        int[] ticks = getAudioTicksForTrack(trackName);
        if (ticks.length == 0) return "Track not on timeline";
        return nudgeAudioTrack(trackName, targetTick - ticks[0]);
    }

    /** Snapshots every MCSM audio track on the active Flashback scene ({@code trackName -> {tick -> wavPath}}). */
    @SuppressWarnings("unchecked")
    public static java.util.Map<String, java.util.Map<Integer, String>> snapshotMcsmAudioTracks() {
        java.util.Map<String, java.util.Map<Integer, String>> snap = new java.util.LinkedHashMap<>();
        ensureResolved();
        if (!isTimelineAudioSupported()) return snap;
        Object es = editorState();
        if (es == null) return snap;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return snap;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!"audio".equalsIgnoreCase(id)) continue;
                Object cn = fTrackCustomName.get(tr);
                String name = cn == null ? "" : cn.toString();
                if (!name.startsWith("mcsm")) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                java.util.TreeMap<Integer, String> clips = new java.util.TreeMap<>();
                if (kfs != null) {
                    for (var e : kfs.entrySet()) {
                        try {
                            Object p = e.getValue().getClass().getField("path").get(e.getValue());
                            if (p != null) clips.put(e.getKey(), p.toString());
                        } catch (Throwable ignored) {}
                    }
                }
                snap.put(name, clips);
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return snap;
    }

    /** Restores MCSM audio tracks on Flashback's timeline from a snapshot (used by True Undo/Redo). */
    @SuppressWarnings("unchecked")
    public static void restoreMcsmAudioTracks(java.util.Map<String, java.util.Map<Integer, String>> snap) {
        if (snap == null) return;
        ensureResolved();
        if (!isTimelineAudioSupported()) return;
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        stopFlashbackAudio();
        invalidateFlashbackAudioBuffers();
        Object es = editorState();
        if (es == null) return;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            // Remove all existing mcsm audio tracks first so deleted/reordered tracks match the snapshot exactly
            tracks.removeIf(tr -> {
                try {
                    Object kt = fTrackType.get(tr);
                    String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                    Object cn = fTrackCustomName.get(tr);
                    return "audio".equalsIgnoreCase(id) && cn != null && cn.toString().startsWith("mcsm");
                } catch (Throwable ignored) {
                    return false;
                }
            });
            for (var entry : snap.entrySet()) {
                String trackName = entry.getKey();
                java.util.Map<Integer, String> clips = entry.getValue();
                if (clips == null || clips.isEmpty()) continue;
                Object firstKf = null;
                java.util.TreeMap<Integer, Object> built = new java.util.TreeMap<>();
                for (var ce : clips.entrySet()) {
                    Path wp = Path.of(ce.getValue());
                    if (!Files.exists(wp)) continue;
                    Object kf = ctorAudioKeyframe.newInstance(wp);
                    if (firstKf == null) firstKf = kf;
                    built.put(ce.getKey(), kf);
                }
                if (firstKf == null) continue;
                Object tr = ctorKeyframeTrack.newInstance(mAudioKfType.invoke(firstKf));
                fTrackCustomName.set(tr, trackName);
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                kfs.clear();
                kfs.putAll(built);
                fTrackEnabled.setBoolean(tr, true);
                tracks.add(tr);
            }
            mMarkDirty.invoke(es);
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
            invalidateFlashbackAudioBuffers();
        }
    }

    /** Replaces {@code trackName} with multiple (tick -> audioPath) clips (used for Split at playhead). */
    public static String replaceMcsmTrackClips(java.util.Map<Integer, String> clips) {
        return replaceTrackClips("mcsm music", clips);
    }

    @SuppressWarnings("unchecked")
    public static String replaceTrackClips(String trackName, java.util.Map<Integer, String> clips) {
        ensureResolved();
        MusicPlayer.setEnabled(false);
        MusicPlayer.stopAndUnload();
        stopFlashbackAudio();
        invalidateFlashbackAudioBuffers();
        if (trackName == null || trackName.isEmpty()) trackName = "mcsm music";
        if (!isTimelineAudioSupported()) return "Timeline audio API not available";
        Object es = editorState();
        if (es == null) return "No editor state open";
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            Object targetTrack = null;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id) && trackName.equals(fTrackCustomName.get(tr))) {
                    targetTrack = tr;
                    break;
                }
            }
            Object firstKf = null;
            java.util.TreeMap<Integer, Object> built = new java.util.TreeMap<>();
            int maxT = Math.max(0, totalTicks());
            for (var e : clips.entrySet()) {
                Object kf = ctorAudioKeyframe.newInstance(Path.of(e.getValue()));
                if (firstKf == null) firstKf = kf;
                built.put(Math.max(0, Math.min(maxT, e.getKey())), kf);
            }
            if (firstKf == null) return "No clips to write";
            if (targetTrack == null) {
                targetTrack = ctorKeyframeTrack.newInstance(mAudioKfType.invoke(firstKf));
                fTrackCustomName.set(targetTrack, trackName);
                tracks.add(targetTrack);
            }
            java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(targetTrack);
            kfs.clear();
            kfs.putAll(built);
            fTrackEnabled.setBoolean(targetTrack, true);
            mMarkDirty.invoke(es);
            return "";
        } catch (Throwable t) {
            return "Split failed: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /** Removes {@code trackName} from Flashback's current scene timeline. */
    public static boolean removeMcsmAudioFromTimeline() { return removeAudioTrack("mcsm music"); }

    @SuppressWarnings("unchecked")
    public static boolean removeAudioTrack(String trackName) {
        ensureResolved();
        if (!isTimelineAudioSupported() || trackName == null) return false;
        Object es = editorState();
        if (es == null) return false;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return false;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            boolean removed = tracks.removeIf(tr -> {
                try {
                    Object kt = fTrackType.get(tr);
                    String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                    return "audio".equalsIgnoreCase(id) && trackName.equals(fTrackCustomName.get(tr));
                } catch (Throwable ignored) {
                    return false;
                }
            });
            if (removed) mMarkDirty.invoke(es);
            return removed;
        } catch (Throwable ignored) {
            return false;
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    public static String capabilitiesSummary() {
        ensureResolved();
        return "UI: " + (ImGuiBridge.isReady() ? "ok" : "off")
                + " | Seek: " + (available ? "ok" : "off")
                + " | ExportTime: " + (hasRealTimeMapping() ? "ok" : "fallback")
                + " | Audio: " + (MusicPlayer.isAudioSupported() ? "ok" : "off");
    }
}
