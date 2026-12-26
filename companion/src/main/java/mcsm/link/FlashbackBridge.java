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
    private static Field fEditorModCount;
    private static Field fLastRealTimeMappingModCount;
    private static Method mCurrentScene;
    private static Method mUpdateRealTimeMappings;
    private static java.lang.reflect.Constructor<?> ctorRealTimeMapping;
    private static Method mRealTimeAddMapping;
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
    private static Method mTrackCreateChange;
    private static java.lang.reflect.Constructor<?> ctorAudioKeyframe;
    private static java.lang.reflect.Constructor<?> ctorTimelapseKeyframe;
    private static Field fTimelapseTicks;
    private static Object timelapseKfTypeInstance;
    private static java.lang.reflect.Constructor<?> ctorTickrateKeyframe;
    private static Field fTickrateField;
    private static Object speedKfTypeInstance;
    private static Object interpEaseInOut;
    private static Object interpLinear;
    private static Object interpHold;
    private static Class<?> cKeyframeChangeTickrate;
    private static Method mChangeTickrateValue;
    private static Method mKeyframeTypeChangeType;
    private static Method mKeyframeTypeNeverApplyLast;
    private static java.lang.reflect.Constructor<?> ctorKeyframeTrack;
    private static Method mAudioKfType;
    private static Method mKeyframeTypeId;
    private static Method mAudioStopAll;
    private static Method mAudioInvalidateBuffers;
    private static Method mOpenFileDialog;
    private static Method mOpenFolderDialog;
    private static Method mGetMouseLookVector;
    private static Method mIsMovingCamera;
    private static Field fIsFrameHovered;

    // Export reflection handles (works across Flashback 0.39.x, 0.40.x, and 0.43.x+)
    private static Method mFlashbackGetConfig;
    private static Method mEditorStateCopy;
    private static Method mSetExportTicks;
    private static Method mGetFirstAndLastTicksInTracks;
    private static Class<?> cExportSettings;
    private static Class<?> cVideoContainer;
    private static Class<?> cVideoCodec;
    private static Class<?> cAudioCodec;
    private static Class<?> cExportProjection;
    private static java.lang.reflect.Constructor<?> ctorExportJob;
    private static Field fQueuedJobs;
    private static Field fExportSequenceCount;
    private static Method mGetSelectedEncoderForCodec;
    private static Method mStartExportWindowOpen;
    private static Field fStartExportWindowBitrate;
    private static Field fStartExportWindowStartEnd;

    private static Method mGetMetadata;
    private static Method mGetReplayTick;
    private static Method mGetPartialReplayTick;
    private static Method mGetTotalReplayTicks;
    private static Method mGoToReplayTick;
    private static Field fReplayPaused;
    private static Field fReplayUuid;
    private static Field fReplayName;
    private static Field fReplayMarkers;
    private static java.lang.reflect.Constructor<?> ctorReplayMarker;
    private static java.lang.reflect.Constructor<?> ctorMarkerPosition;
    private static volatile String cachedNativeMarkersUuid = null;
    private static final java.util.TreeMap<Integer, Object> cachedNativeMarkers = new java.util.TreeMap<>();

    private static Method mExportIsRunning;
    private static Method mExportTickDouble;
    private static Method mExportGetSettings;
    private static Method mExportStartTick;
    private static Method mExportOutput;
    private static Field fExportProgressCount;
    private static Field fExportProgressOutOf;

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
                try {
                    mFlashbackGetConfig = fb.getMethod("getConfig");
                } catch (NoSuchMethodException ignored) {}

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
                    fReplayMarkers = meta.getField("replayMarkers");
                    Class<?> rmCls = Class.forName("com.moulberry.flashback.record.ReplayMarker");
                    Class<?> mpCls = Class.forName("com.moulberry.flashback.record.ReplayMarker$MarkerPosition");
                    ctorMarkerPosition = mpCls.getConstructor(org.joml.Vector3f.class, String.class);
                    ctorReplayMarker = rmCls.getConstructor(int.class, mpCls, String.class);
                } catch (Throwable ignored) {}

                try {
                    Class<?> esm = Class.forName("com.moulberry.flashback.state.EditorStateManager");
                    mEditorStateCurrent = esm.getMethod("getCurrent");
                    Class<?> es = Class.forName("com.moulberry.flashback.state.EditorState");
                    mGetExportStartAndEnd = es.getMethod("getExportStartAndEnd");
                    try { mEditorStateCopy = es.getMethod("copy"); } catch (Throwable ignored) {}
                    try { mSetExportTicks = es.getMethod("setExportTicks", int.class, int.class, int.class); } catch (Throwable ignored) {}
                    try { mGetFirstAndLastTicksInTracks = es.getMethod("getFirstAndLastTicksInTracks"); } catch (Throwable ignored) {}
                    try {
                        fRealTimeMapping = es.getDeclaredField("realTimeMapping");
                        fRealTimeMapping.setAccessible(true);
                        fEditorModCount = es.getField("modCount");
                        fLastRealTimeMappingModCount = es.getDeclaredField("lastRealTimeMappingModCount");
                        fLastRealTimeMappingModCount.setAccessible(true);
                        mCurrentScene = es.getDeclaredMethod("currentScene");
                        mCurrentScene.setAccessible(true);
                        mUpdateRealTimeMappings = es.getDeclaredMethod("updateRealtimeMappingsIfNeeded");
                        mUpdateRealTimeMappings.setAccessible(true);
                        Class<?> rtm = Class.forName("com.moulberry.flashback.state.RealTimeMapping");
                        ctorRealTimeMapping = rtm.getConstructor();
                        mRealTimeAddMapping = rtm.getMethod("addMapping", int.class, float.class);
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
                        try {
                            Class<?> rtmCls = Class.forName("com.moulberry.flashback.state.RealTimeMapping");
                            mTrackCreateChange = ktCls.getMethod("createKeyframeChange", float.class, rtmCls);
                            mKeyframeTypeChangeType = kTypeCls.getMethod("keyframeChangeType");
                            mKeyframeTypeNeverApplyLast = kTypeCls.getMethod("neverApplyLastKeyframe");
                            cKeyframeChangeTickrate = Class.forName("com.moulberry.flashback.keyframe.change.KeyframeChangeTickrate");
                            mChangeTickrateValue = cKeyframeChangeTickrate.getMethod("tickrate");
                        } catch (Throwable ignored) {}
                        Class<?> akfCls = Class.forName("com.moulberry.flashback.keyframe.impl.AudioKeyframe");
                        ctorAudioKeyframe = akfCls.getConstructor(Path.class);
                        mAudioKfType = akfCls.getMethod("keyframeType");
                        try {
                            Class<?> tkfCls = Class.forName("com.moulberry.flashback.keyframe.impl.TimelapseKeyframe");
                            ctorTimelapseKeyframe = tkfCls.getConstructor(int.class);
                            fTimelapseTicks = tkfCls.getField("ticks");
                            Class<?> ttCls = Class.forName("com.moulberry.flashback.keyframe.types.TimelapseKeyframeType");
                            timelapseKfTypeInstance = ttCls.getField("INSTANCE").get(null);
                        } catch (Throwable ignored) {}
                        try {
                            Class<?> skfCls = Class.forName("com.moulberry.flashback.keyframe.impl.TickrateKeyframe");
                            Class<?> interpCls = Class.forName("com.moulberry.flashback.keyframe.interpolation.InterpolationType");
                            ctorTickrateKeyframe = skfCls.getConstructor(float.class, interpCls);
                            fTickrateField = skfCls.getDeclaredField("tickrate");
                            fTickrateField.setAccessible(true);
                            Class<?> stCls = Class.forName("com.moulberry.flashback.keyframe.types.SpeedKeyframeType");
                            speedKfTypeInstance = stCls.getField("INSTANCE").get(null);
                            interpEaseInOut = interpCls.getField("EASE_IN_OUT").get(null);
                            interpLinear = interpCls.getField("LINEAR").get(null);
                            interpHold = interpCls.getField("HOLD").get(null);
                        } catch (Throwable ignored) {}
                        try {
                            Class<?> fam = Class.forName("com.moulberry.flashback.sound.FlashbackAudioManager");
                            mAudioStopAll = fam.getMethod("stopAll");
                            mAudioInvalidateBuffers = fam.getMethod("invalidateLoadedBuffers");
                        } catch (Throwable ignored) {}
                        try {
                            Class<?> afd = Class.forName("com.moulberry.flashback.exporting.AsyncFileDialogs");
                            mOpenFileDialog = afd.getMethod("openFileDialog", String.class, String.class, String[].class);
                            try {
                                mOpenFolderDialog = afd.getMethod("openFolderDialog", String.class);
                            } catch (Throwable ignored) {}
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
                    try { mExportGetSettings = ej.getMethod("getSettings"); } catch (Throwable ignored) {}
                    try { fExportProgressCount = ej.getField("progressCount"); } catch (Throwable ignored) {}
                    try { fExportProgressOutOf = ej.getField("progressOutOf"); } catch (Throwable ignored) {}
                    cExportSettings = Class.forName("com.moulberry.flashback.exporting.ExportSettings");
                    try { mExportStartTick = cExportSettings.getMethod("startTick"); } catch (Throwable ignored) {}
                    try { mExportOutput = cExportSettings.getMethod("output"); } catch (Throwable ignored) {}
                    ctorExportJob = ej.getConstructor(cExportSettings);
                    cVideoContainer = Class.forName("com.moulberry.flashback.combo_options.VideoContainer");
                    cVideoCodec = Class.forName("com.moulberry.flashback.combo_options.VideoCodec");
                    cAudioCodec = Class.forName("com.moulberry.flashback.combo_options.AudioCodec");
                    try {
                        cExportProjection = Class.forName("com.moulberry.flashback.combo_options.ExportProjection");
                    } catch (Throwable ignored) {}
                    try {
                        Class<?> ejq = Class.forName("com.moulberry.flashback.exporting.ExportJobQueue");
                        fQueuedJobs = ejq.getField("queuedJobs");
                    } catch (Throwable ignored) {}
                    try {
                        Class<?> utils = Class.forName("com.moulberry.flashback.Utils");
                        fExportSequenceCount = utils.getField("exportSequenceCount");
                    } catch (Throwable ignored) {}
                    try {
                        Class<?> sew = Class.forName("com.moulberry.flashback.editor.ui.windows.StartExportWindow");
                        mStartExportWindowOpen = sew.getMethod("open");
                        Class<?> cfgCls = Class.forName("com.moulberry.flashback.configuration.FlashbackConfigV1");
                        mGetSelectedEncoderForCodec = sew.getDeclaredMethod("getSelectedEncoderForCodec", cfgCls, cVideoCodec);
                        mGetSelectedEncoderForCodec.setAccessible(true);
                        fStartExportWindowBitrate = sew.getDeclaredField("bitrate");
                        fStartExportWindowBitrate.setAccessible(true);
                        fStartExportWindowStartEnd = sew.getDeclaredField("startEndTick");
                        fStartExportWindowStartEnd.setAccessible(true);
                    } catch (Throwable ignored) {}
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

    /**
     * Returns the current absolute replay tick (with fractional sub-tick precision).
     *
     * <p>CRITICAL: During Flashback video export, {@code ExportJob.getCurrentTickDouble()} is
     * <em>relative</em> to {@code ExportSettings.startTick()} (0 .. endTick - startTick), whereas
     * captions, songs, and Flashback keyframes use absolute replay ticks. Adding {@code startTick()}
     * matches {@code ExportJob.doExport}'s own {@code settings.startTick() + currentTickDouble}.
     */
    public static double activeTickDouble() {
        if (isExporting() && mExportTickDouble != null) {
            try {
                Object job = fExportJob.get(null);
                if (job != null) {
                    double rel = (double) mExportTickDouble.invoke(job);
                    int startTick = 0;
                    if (mExportGetSettings != null && mExportStartTick != null) {
                        Object settings = mExportGetSettings.invoke(job);
                        if (settings != null) {
                            startTick = (int) mExportStartTick.invoke(settings);
                        }
                    } else {
                        startTick = exportRange()[0];
                    }
                    return startTick + rel;
                }
            } catch (Throwable ignored) {}
        }
        return partialTick();
    }

    /**
     * Signed real-video seconds elapsed between {@code fromTick} and {@code toTick}, using
     * Flashback's {@code RealTimeMapping} when available (accounts for timelapses & speed keyframes).
     */
    public static double realSecondsBetween(double fromTick, double toTick) {
        Object es = editorState();
        if (es != null && fRealTimeMapping != null && mRealTimeGet != null) {
            try {
                if (mUpdateRealTimeMappings != null) mUpdateRealTimeMappings.invoke(es);
                Object rtm = fRealTimeMapping.get(es);
                if (rtm != null) {
                    float t0 = (float) mRealTimeGet.invoke(rtm, (float) fromTick);
                    float t1 = (float) mRealTimeGet.invoke(rtm, (float) toTick);
                    return (double) (t1 - t0) / 20.0;
                }
            } catch (Throwable ignored) {}
        }
        return (toTick - fromTick) / 20.0;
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

    /** Binary-searches the replay tick whose export-video time matches {@code videoSec} (single lock/mapping refresh). */
    public static int tickForVideoSeconds(double videoSec) {
        int[] range = exportRange();
        int lo = range[0], hi = Math.max(lo, range[1]);
        if (videoSec <= 0.0) return lo;
        Object es = editorState();
        if (es != null && fRealTimeMapping != null && mRealTimeGet != null) {
            try {
                if (mUpdateRealTimeMappings != null) mUpdateRealTimeMappings.invoke(es);
                Object rtm = fRealTimeMapping.get(es);
                if (rtm != null) {
                    float t0 = (float) mRealTimeGet.invoke(rtm, (float) lo);
                    double hiSec = Math.max(0.0, ((float) mRealTimeGet.invoke(rtm, (float) hi) - t0) / 20.0);
                    if (videoSec >= hiSec) return hi;
                    for (int i = 0; i < 24 && hi - lo > 1; i++) {
                        int mid = (lo + hi) >>> 1;
                        double midSec = Math.max(0.0, ((float) mRealTimeGet.invoke(rtm, (float) mid) - t0) / 20.0);
                        if (midSec < videoSec) lo = mid;
                        else hi = mid;
                    }
                    double loSec = Math.max(0.0, ((float) mRealTimeGet.invoke(rtm, (float) lo) - t0) / 20.0);
                    double hiSec2 = Math.max(0.0, ((float) mRealTimeGet.invoke(rtm, (float) hi) - t0) / 20.0);
                    return Math.abs(loSec - videoSec) <= Math.abs(hiSec2 - videoSec) ? lo : hi;
                }
            } catch (Throwable ignored) {}
        }
        int linear = lo + (int) Math.round(videoSec * 20.0);
        return Math.max(lo, Math.min(hi, linear));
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
    /** Locates the on-disk {@code .zip} file of the currently open replay by sidecar file hint or UUID scan. */
    public static Path findReplayZipForUuid(String uuid, String fileHint) {
        Path replaysDir = flashbackDataDir().resolve("replays");
        if (!Files.isDirectory(replaysDir)) return null;
        if (fileHint != null && !fileHint.isBlank()) {
            Path direct = replaysDir.resolve(fileHint);
            if (Files.isRegularFile(direct)) return direct;
        }
        if (uuid == null || uuid.isBlank()) return null;
        try (var stream = Files.list(replaysDir)) {
            for (Path p : stream.toList()) {
                if (!Files.isRegularFile(p) || !p.getFileName().toString().toLowerCase(java.util.Locale.ROOT).endsWith(".zip")) {
                    continue;
                }
                try (java.util.zip.ZipFile zf = new java.util.zip.ZipFile(p.toFile())) {
                    java.util.zip.ZipEntry ze = zf.getEntry("metadata.json");
                    if (ze == null) continue;
                    String txt = new String(zf.getInputStream(ze).readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
                    if (txt.contains(uuid)) return p;
                } catch (Throwable ignored) {}
            }
        } catch (Throwable ignored) {}
        return null;
    }

    /** Inserts a native Flashback {@code CameraKeyframe} at an exact 3D position + yaw/pitch. */
    public static String insertCameraKeyframeAt(int tick, double x, double y, double z, float yaw, float pitch) {
        try {
            Class<?> camCls = Class.forName("com.moulberry.flashback.keyframe.impl.CameraKeyframe");
            Class<?> vecCls = Class.forName("org.joml.Vector3d");
            Object vec = vecCls.getConstructor(double.class, double.class, double.class).newInstance(x, y, z);
            Object kf = camCls.getConstructor(vecCls, float.class, float.class, float.class)
                    .newInstance(vec, yaw, pitch, 0.0f);
            return insertKeyframeOnTrack("CameraKeyframeType", Math.max(0, tick), kf);
        } catch (Throwable t) {
            return "Could not add camera keyframe: " + t.getMessage();
        }
    }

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

    /**
     * Triggers creation of any Flashback keyframe type at an explicit replay {@code tick}
     * (seeking playhead there first so both direct inserts and native popups land cleanly on that tick).
     */
    public static KeyframeTriggerResult triggerKeyframeAtTick(String typeSimpleName, int tick) {
        int clamped = Math.max(0, Math.min(tick, Math.max(0, totalTicks())));
        goToTick(clamped);
        return triggerKeyframeAtPlayhead(typeSimpleName);
    }

    public static final class KeyframeSyncResult {
        public final int moved;
        public final int tracksTouched;
        public final String message;

        KeyframeSyncResult(int moved, int tracksTouched, String message) {
            this.moved = moved;
            this.tracksTouched = tracksTouched;
            this.message = message;
        }
    }

    private static volatile java.util.List<java.util.Map<Integer, Object>> lastKfSyncSnapshot = null;

    public static boolean hasKeyframeSyncUndo() {
        return lastKfSyncSnapshot != null;
    }

    private static boolean matchesTrackFilter(String trackId, String filter) {
        if (trackId == null) return false;
        String id = trackId.toLowerCase(java.util.Locale.ROOT);
        if ("audio".equals(id)) return false; // never shift audio tracks when syncing visual keyframes
        if (filter == null || filter.isBlank() || "all".equalsIgnoreCase(filter)) return true;
        String f = filter.toLowerCase(java.util.Locale.ROOT);
        if ("speed".equals(f)) return "speed".equals(id) || "tickrate".equals(id);
        return id.equals(f);
    }

    /** Returns sorted ticks of all existing keyframes matching {@code typeFilter} ("all", "camera", "fov", etc.). */
    @SuppressWarnings("unchecked")
    public static int[] getKeyframeTicksForType(String typeFilter) {
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null || fTrackType == null || fTrackKeyframes == null) {
            return new int[0];
        }
        Object es = editorState();
        if (es == null) return new int[0];
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return new int[0];
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            java.util.TreeSet<Integer> ticks = new java.util.TreeSet<>();
            for (Object tr : tracks) {
                if (fTrackEnabled != null && !fTrackEnabled.getBoolean(tr)) continue;
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!matchesTrackFilter(id, typeFilter)) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs != null) ticks.addAll(kfs.keySet());
            }
            int[] out = new int[ticks.size()];
            int i = 0;
            for (Integer t : ticks) out[i++] = t;
            return out;
        } catch (Throwable ignored) {
            return new int[0];
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    @SuppressWarnings("unchecked")
    private static void saveKeyframeSnapshotLocked(java.util.List<Object> tracks) throws Exception {
        java.util.List<java.util.Map<Integer, Object>> snap = new java.util.ArrayList<>(tracks.size());
        for (Object tr : tracks) {
            java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
            snap.add(kfs == null ? new java.util.TreeMap<>() : new java.util.TreeMap<>(kfs));
        }
        lastKfSyncSnapshot = snap;
    }

    /** Restores the exact keyframe ticks from before the last lyric-sync operation. */
    @SuppressWarnings("unchecked")
    public static String undoLastKeyframeSync() {
        java.util.List<java.util.Map<Integer, Object>> snap = lastKfSyncSnapshot;
        if (snap == null) return "Nothing to undo";
        ensureResolved();
        Object es = editorState();
        if (es == null || mAcquireWrite == null || mRelease == null) return "No replay open";
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            int n = Math.min(tracks.size(), snap.size());
            for (int i = 0; i < n; i++) {
                Object tr = tracks.get(i);
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if ("audio".equalsIgnoreCase(id)) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs != null) {
                    kfs.clear();
                    kfs.putAll(snap.get(i));
                }
            }
            if (mMarkDirty != null) mMarkDirty.invoke(es);
            lastKfSyncSnapshot = null;
            return "";
        } catch (Throwable t) {
            return "Undo failed: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /**
     * Snaps existing keyframes on matching enabled tracks to the nearest tick in {@code targetTicks}
     * within {@code maxDistTicks}, avoiding collisions so no keyframe is ever overwritten.
     */
    @SuppressWarnings("unchecked")
    public static KeyframeSyncResult snapKeyframesToTicks(String typeFilter, int[] targetTicks, int maxDistTicks) {
        ensureResolved();
        if (targetTicks == null || targetTicks.length == 0) {
            return new KeyframeSyncResult(0, 0, "No in-clip lyric timestamps to snap to.");
        }
        Object es = editorState();
        if (es == null || mAcquireWrite == null || mRelease == null) {
            return new KeyframeSyncResult(0, 0, "No replay open.");
        }
        int maxT = Math.max(0, totalTicks());
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return new KeyframeSyncResult(0, 0, "No active scene.");
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            saveKeyframeSnapshotLocked(tracks);
            int moved = 0;
            int touched = 0;
            for (Object tr : tracks) {
                if (fTrackEnabled != null && !fTrackEnabled.getBoolean(tr)) continue;
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!matchesTrackFilter(id, typeFilter)) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.isEmpty()) continue;

                java.util.TreeMap<Integer, Object> sorted = new java.util.TreeMap<>(kfs);
                java.util.TreeMap<Integer, Object> next = new java.util.TreeMap<>();
                java.util.Set<Integer> claimed = new java.util.HashSet<>();
                boolean trackChanged = false;
                for (var e : sorted.entrySet()) {
                    int origTick = e.getKey();
                    int bestTick = origTick;
                    int bestDist = maxDistTicks + 1;
                    for (int cand : targetTicks) {
                        int cClamped = Math.max(0, Math.min(maxT, cand));
                        if (claimed.contains(cClamped)) continue;
                        int d = Math.abs(cClamped - origTick);
                        if (d < bestDist) {
                            bestDist = d;
                            bestTick = cClamped;
                        }
                    }
                    // Never overwrite an existing keyframe if target tick is already occupied
                    while (next.containsKey(bestTick) && bestTick < maxT) bestTick++;
                    next.put(bestTick, e.getValue());
                    if (bestTick != origTick) {
                        claimed.add(bestTick);
                        moved++;
                        trackChanged = true;
                    }
                }
                if (trackChanged) {
                    kfs.clear();
                    kfs.putAll(next);
                    touched++;
                }
            }
            if (touched > 0 && mMarkDirty != null) mMarkDirty.invoke(es);
            if (moved == 0) lastKfSyncSnapshot = null;
            return new KeyframeSyncResult(moved, touched,
                    moved > 0
                            ? ("Snapped " + moved + " keyframe(s) across " + touched + " track(s) to lyrics!")
                            : "No keyframes were within ±" + String.format(java.util.Locale.ROOT, "%.1fs", maxDistTicks / 20.0) + " of a lyric line.");
        } catch (Throwable t) {
            return new KeyframeSyncResult(0, 0, "Snap failed: " + t.getMessage());
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /**
     * Maps existing keyframes 1-to-1 in chronological order onto {@code targetTicks}
     * (KF #1 -> Lyric #1, KF #2 -> Lyric #2, ...). Any extra keyframes beyond the lyric count stay put.
     */
    @SuppressWarnings("unchecked")
    public static KeyframeSyncResult matchKeyframesOneToOne(String typeFilter, int[] targetTicks) {
        ensureResolved();
        if (targetTicks == null || targetTicks.length == 0) {
            return new KeyframeSyncResult(0, 0, "No in-clip lyric lines to match.");
        }
        Object es = editorState();
        if (es == null || mAcquireWrite == null || mRelease == null) {
            return new KeyframeSyncResult(0, 0, "No replay open.");
        }
        int maxT = Math.max(0, totalTicks());
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return new KeyframeSyncResult(0, 0, "No active scene.");
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            saveKeyframeSnapshotLocked(tracks);
            int moved = 0;
            int touched = 0;
            for (Object tr : tracks) {
                if (fTrackEnabled != null && !fTrackEnabled.getBoolean(tr)) continue;
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!matchesTrackFilter(id, typeFilter)) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.isEmpty()) continue;

                java.util.List<java.util.Map.Entry<Integer, Object>> list =
                        new java.util.ArrayList<>(new java.util.TreeMap<>(kfs).entrySet());
                java.util.TreeMap<Integer, Object> next = new java.util.TreeMap<>();
                boolean trackChanged = false;
                for (int i = 0; i < list.size(); i++) {
                    int origTick = list.get(i).getKey();
                    int destTick = i < targetTicks.length
                            ? Math.max(0, Math.min(maxT, targetTicks[i]))
                            : origTick;
                    while (next.containsKey(destTick) && destTick < maxT) destTick++;
                    next.put(destTick, list.get(i).getValue());
                    if (destTick != origTick) {
                        moved++;
                        trackChanged = true;
                    }
                }
                if (trackChanged) {
                    kfs.clear();
                    kfs.putAll(next);
                    touched++;
                }
            }
            if (touched > 0 && mMarkDirty != null) mMarkDirty.invoke(es);
            if (moved == 0) lastKfSyncSnapshot = null;
            return new KeyframeSyncResult(moved, touched,
                    moved > 0
                            ? ("Matched " + moved + " keyframe(s) 1:1 onto lyrics across " + touched + " track(s)!")
                            : "Keyframes are already aligned with those lyrics (or no keyframes on selected track).");
        } catch (Throwable t) {
            return new KeyframeSyncResult(0, 0, "Match failed: " + t.getMessage());
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
    }

    /** Pulls the single closest keyframe on matching track(s) onto {@code targetTick}. */
    @SuppressWarnings("unchecked")
    public static KeyframeSyncResult pullNearestKeyframeToTick(String typeFilter, int targetTick) {
        ensureResolved();
        Object es = editorState();
        if (es == null || mAcquireWrite == null || mRelease == null) {
            return new KeyframeSyncResult(0, 0, "No replay open.");
        }
        int maxT = Math.max(0, totalTicks());
        int destTick = Math.max(0, Math.min(maxT, targetTick));
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return new KeyframeSyncResult(0, 0, "No active scene.");
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            Object bestTrack = null;
            int bestOrig = -1;
            int bestDist = Integer.MAX_VALUE;
            for (Object tr : tracks) {
                if (fTrackEnabled != null && !fTrackEnabled.getBoolean(tr)) continue;
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!matchesTrackFilter(id, typeFilter)) continue;
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.isEmpty()) continue;
                for (Integer tk : kfs.keySet()) {
                    int d = Math.abs(tk - destTick);
                    if (d < bestDist) {
                        bestDist = d;
                        bestOrig = tk;
                        bestTrack = tr;
                    }
                }
            }
            if (bestTrack == null || bestOrig < 0) {
                return new KeyframeSyncResult(0, 0, "No keyframes found on the selected track yet (use +KF to add one!).");
            }
            if (bestOrig == destTick) {
                return new KeyframeSyncResult(0, 0, "Closest keyframe is already synced on this exact lyric tick!");
            }
            saveKeyframeSnapshotLocked(tracks);
            java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(bestTrack);
            if (kfs.containsKey(destTick)) {
                lastKfSyncSnapshot = null;
                return new KeyframeSyncResult(0, 0, "A keyframe already exists at that lyric tick.");
            }
            Object kf = kfs.remove(bestOrig);
            kfs.put(destTick, kf);
            if (mMarkDirty != null) mMarkDirty.invoke(es);
            return new KeyframeSyncResult(1, 1,
                    String.format(java.util.Locale.ROOT, "Pulled nearest keyframe (tick %d -> %d) onto lyric!", bestOrig, destTick));
        } catch (Throwable t) {
            return new KeyframeSyncResult(0, 0, "Pull failed: " + t.getMessage());
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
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

    /** Opens Flashback's native non-blocking Windows/OS folder picker. */
    @SuppressWarnings("unchecked")
    public static java.util.concurrent.CompletableFuture<String> openFolderDialog(String initialDir) {
        ensureResolved();
        if (mOpenFolderDialog != null) {
            try {
                String dir = (initialDir == null || initialDir.isEmpty())
                        ? System.getProperty("user.home", "") : initialDir;
                return (java.util.concurrent.CompletableFuture<String>) mOpenFolderDialog.invoke(null, dir);
            } catch (Throwable ignored) {}
        }
        return java.util.concurrent.CompletableFuture.completedFuture(null);
    }

    /** True only when the user has explicitly set Export In/Out on Flashback's timeline. */
    public static boolean hasExplicitExportRange() {
        Object es = editorState();
        if (es == null || mGetExportStartAndEnd == null) return false;
        try {
            Object se = mGetExportStartAndEnd.invoke(es);
            if (se == null) return false;
            int a = (int) se.getClass().getMethod("start").invoke(se);
            int b = (int) se.getClass().getMethod("end").invoke(se);
            return a >= 0 && b > a;
        } catch (Throwable ignored) {
            return false;
        }
    }

    /** Sets Flashback's Export In/Out ticks (pass -1 to leave either side unchanged). */
    public static boolean setExportRange(int startTick, int endTick) {
        ensureResolved();
        Object es = editorState();
        if (es == null || mSetExportTicks == null) return false;
        try {
            int maxT = Math.max(1, totalTicks());
            mSetExportTicks.invoke(es, startTick, endTick, maxT);
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }

    /** Returns {@code [firstTick, lastTick]} across all Flashback keyframe tracks, or {@code null} if empty. */
    public static int[] keyframeTickBounds() {
        ensureResolved();
        Object es = editorState();
        if (es == null || mGetFirstAndLastTicksInTracks == null) return null;
        try {
            Object se = mGetFirstAndLastTicksInTracks.invoke(es);
            if (se == null) return null;
            int a = (int) se.getClass().getMethod("start").invoke(se);
            int b = (int) se.getClass().getMethod("end").invoke(se);
            if (a >= 0 && b > a) return new int[]{a, b};
        } catch (Throwable ignored) {}
        return null;
    }

    public static final class SceneStats {
        public int cameraKeyframes;
        public int totalKeyframes;
        public int enabledAudioTracks;
        public int disabledAudioTracks;
        public int audioKeyframes;
    }

    /** Inspects the active Flashback scene's keyframe & audio tracks for preflight checks. */
    @SuppressWarnings("unchecked")
    public static SceneStats inspectSceneStats() {
        SceneStats st = new SceneStats();
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null) return st;
        Object es = editorState();
        if (es == null) return st;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return st;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return st;
            for (Object tr : tracks) {
                boolean enabled = fTrackEnabled.getBoolean(tr);
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt)).toLowerCase(java.util.Locale.ROOT);
                java.util.Map<?, ?> kfs = (java.util.Map<?, ?>) fTrackKeyframes.get(tr);
                int n = kfs == null ? 0 : kfs.size();
                if (enabled) st.totalKeyframes += n;
                if ("audio".equals(id)) {
                    if (enabled && n > 0) {
                        st.enabledAudioTracks++;
                        st.audioKeyframes += n;
                    } else if (!enabled && n > 0) {
                        st.disabledAudioTracks++;
                    }
                } else if (enabled && (id.contains("camera") || id.equals("track_entity"))) {
                    st.cameraKeyframes += n;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return st;
    }

    public static int exportQueueCount() {
        ensureResolved();
        if (fQueuedJobs == null) return 0;
        try {
            Object list = fQueuedJobs.get(null);
            if (list instanceof java.util.Collection<?> c) return c.size();
        } catch (Throwable ignored) {}
        return 0;
    }

    public static boolean isDirectExportSupported() {
        ensureResolved();
        return cExportSettings != null && ctorExportJob != null && fExportJob != null
                && mEditorStateCopy != null && cVideoContainer != null && cVideoCodec != null;
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private static Object enumVal(Class<?> enumCls, String name) {
        if (enumCls == null || !enumCls.isEnum()) return null;
        try {
            return Enum.valueOf((Class<? extends Enum>) enumCls, name);
        } catch (Throwable ignored) {
            Object[] vals = enumCls.getEnumConstants();
            return (vals != null && vals.length > 0) ? vals[0] : null;
        }
    }

    private static void setFieldIfPresent(Object obj, String fieldName, Object value) {
        if (obj == null) return;
        try {
            Field f = obj.getClass().getField(fieldName);
            f.set(obj, value);
        } catch (Throwable ignored) {}
    }

    /** Returns {@code [doneFrames, totalFrames]} while an export is running, or {@code [0, 0]}. */
    public static int[] exportProgress() {
        ensureResolved();
        if (fExportJob == null || fExportProgressCount == null || fExportProgressOutOf == null) return new int[]{0, 0};
        try {
            Object job = fExportJob.get(null);
            if (job == null) return new int[]{0, 0};
            return new int[]{fExportProgressCount.getInt(job), fExportProgressOutOf.getInt(job)};
        } catch (Throwable ignored) {
            return new int[]{0, 0};
        }
    }

    /** Returns the active export's output file path, or {@code ""} if not exporting. */
    public static String exportOutputPath() {
        ensureResolved();
        if (fExportJob == null || mExportGetSettings == null || mExportOutput == null) return "";
        try {
            Object job = fExportJob.get(null);
            if (job == null) return "";
            Object settings = mExportGetSettings.invoke(job);
            Object p = settings == null ? null : mExportOutput.invoke(settings);
            return p == null ? "" : p.toString();
        } catch (Throwable ignored) {
            return "";
        }
    }

    /**
     * Syncs our verified montage export settings + folder into Flashback's own {@code FlashbackConfigV1}
     * and {@code StartExportWindow} so even Flashback's built-in dialog opens pre-filled correctly.
     */
    public static void syncFlashbackExportDefaults(int width, int height, int fps, int bitrateMbps,
                                                   boolean recordAudio, boolean stereoAudio,
                                                   boolean noGui, boolean ssaa, boolean resetRng,
                                                   String folderPath, int startTick, int endTick) {
        syncFlashbackExportDefaults(width, height, fps, bitrateMbps, false, "MP4", "H264", "AAC",
                recordAudio, stereoAudio, noGui, ssaa, resetRng, folderPath, startTick, endTick);
    }

    public static void syncFlashbackExportDefaults(int width, int height, int fps, int bitrateMbps,
                                                   boolean useMaxBitrate, String containerName,
                                                   String codecName, String audioCodecName,
                                                   boolean recordAudio, boolean stereoAudio,
                                                   boolean noGui, boolean ssaa, boolean resetRng,
                                                   String folderPath, int startTick, int endTick) {
        ensureResolved();
        String ctn = (containerName == null || containerName.isBlank()) ? "MP4" : containerName.trim().toUpperCase(java.util.Locale.ROOT);
        String cdc = (codecName == null || codecName.isBlank()) ? "H264" : codecName.trim().toUpperCase(java.util.Locale.ROOT);
        String acdc = (audioCodecName == null || audioCodecName.isBlank()) ? "AAC" : audioCodecName.trim().toUpperCase(java.util.Locale.ROOT);
        try {
            Object cfg = mFlashbackGetConfig != null ? mFlashbackGetConfig.invoke(null) : null;
            if (cfg != null) {
                Field fIE = cfg.getClass().getField("internalExport");
                Object ie = fIE.get(cfg);
                if (ie != null) {
                    try {
                        int[] res = (int[]) ie.getClass().getField("resolution").get(ie);
                        if (res != null && res.length >= 2) {
                            res[0] = width;
                            res[1] = height;
                        }
                    } catch (Throwable ignored) {}
                    try {
                        float[] fr = (float[]) ie.getClass().getField("framerate").get(ie);
                        if (fr != null && fr.length >= 1) fr[0] = (float) fps;
                    } catch (Throwable ignored) {}
                    setFieldIfPresent(ie, "resetRng", resetRng);
                    setFieldIfPresent(ie, "ssaa", ssaa);
                    setFieldIfPresent(ie, "noGui", noGui);
                    setFieldIfPresent(ie, "depthMap", false);
                    setFieldIfPresent(ie, "transparentBackground", false);
                    setFieldIfPresent(ie, "useMaximumBitrate", useMaxBitrate);
                    setFieldIfPresent(ie, "recordAudio", recordAudio);
                    setFieldIfPresent(ie, "stereoAudio", stereoAudio);
                    setFieldIfPresent(ie, "container", enumVal(cVideoContainer, ctn));
                    setFieldIfPresent(ie, "videoCodec", enumVal(cVideoCodec, cdc));
                    setFieldIfPresent(ie, "audioCodec", enumVal(cAudioCodec, acdc));
                    if (cExportProjection != null) {
                        setFieldIfPresent(ie, "projection", enumVal(cExportProjection, "PERSPECTIVE"));
                    }
                    if (folderPath != null && !folderPath.isBlank()) {
                        setFieldIfPresent(ie, "defaultExportPath", folderPath);
                    }
                }
                try {
                    cfg.getClass().getMethod("delayedSaveToDefaultFolder").invoke(cfg);
                } catch (Throwable ignored) {}
            }
            if (fStartExportWindowBitrate != null) {
                Object imBitrate = fStartExportWindowBitrate.get(null);
                if (imBitrate != null) ImGuiBridge.setImString(imBitrate, bitrateMbps + "m");
            }
            if (fStartExportWindowStartEnd != null && startTick >= 0 && endTick > startTick) {
                int[] se = (int[]) fStartExportWindowStartEnd.get(null);
                if (se != null && se.length >= 2) {
                    se[0] = startTick;
                    se[1] = endTick;
                }
            }
        } catch (Throwable ignored) {}
    }

    /** Opens Flashback's native StartExportWindow (pre-filled after calling {@link #syncFlashbackExportDefaults}). */
    public static boolean openNativeExportWindow() {
        ensureResolved();
        if (mStartExportWindowOpen == null) return false;
        try {
            mStartExportWindowOpen.invoke(null);
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }

    private static String resolveVideoEncoder(Object cfg, Object videoCodec) {
        try {
            if (mGetSelectedEncoderForCodec != null && cfg != null && videoCodec != null) {
                Object enc = mGetSelectedEncoderForCodec.invoke(null, cfg, videoCodec);
                if (enc instanceof String s && !s.isBlank()) return s;
            }
        } catch (Throwable ignored) {}
        try {
            if (videoCodec != null) {
                Object arr = videoCodec.getClass().getMethod("getEncoders").invoke(videoCodec);
                if (arr instanceof String[] encs && encs.length > 0 && encs[0] != null && !encs[0].isBlank()) {
                    return encs[0];
                }
            }
        } catch (Throwable ignored) {}
        return null;
    }

    /**
     * Constructs a Flashback {@code ExportSettings} record dynamically by matching {@code RecordComponent}
     * names, making it 100% compatible across Flashback 0.39.x (1.21.5/1.21.10/1.21.11), 0.40.x (26.1.2),
     * and 0.43.x+ (26.2+). Returns the built {@code ExportSettings} or throws a clear diagnostic message.
     */
    private static Object buildExportSettings(String jobName, Path outputPath,
                                              int width, int height, int startTick, int endTick,
                                              int fps, int bitrateMbps, boolean useMaxBitrate,
                                              String containerName, String codecName, String audioCodecName,
                                              boolean recordAudio, boolean stereoAudio,
                                              boolean noGui, boolean ssaa, boolean resetRng) throws Exception {
        if (!isDirectExportSupported()) {
            throw new IllegalStateException("Flashback export API not available in this build");
        }
        Object es = editorState();
        if (es == null) throw new IllegalStateException("No replay is currently open in Flashback");
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
        if (mc == null || mc.player == null) {
            throw new IllegalStateException("Camera/player is not ready yet");
        }

        int maxT = Math.max(1, totalTicks());
        int sTick = Math.max(0, Math.min(startTick, maxT));
        int eTick = Math.max(sTick, Math.min(endTick, maxT));
        if (eTick <= sTick) {
            throw new IllegalStateException("Export end tick must be after start tick (" + sTick + ".." + eTick + ")");
        }

        Path parent = outputPath.getParent();
        if (parent != null) Files.createDirectories(parent);

        String ctn = (containerName == null || containerName.isBlank()) ? "MP4" : containerName.trim().toUpperCase(java.util.Locale.ROOT);
        String cdc = (codecName == null || codecName.isBlank()) ? "H264" : codecName.trim().toUpperCase(java.util.Locale.ROOT);
        String acdc = (audioCodecName == null || audioCodecName.isBlank()) ? "AAC" : audioCodecName.trim().toUpperCase(java.util.Locale.ROOT);

        Object cfg = mFlashbackGetConfig != null ? mFlashbackGetConfig.invoke(null) : null;
        Object esCopy = mEditorStateCopy.invoke(es);
        Object containerObj = enumVal(cVideoContainer, ctn);
        Object codecObj = enumVal(cVideoCodec, cdc);
        Object audioObj = recordAudio ? enumVal(cAudioCodec, acdc) : null;
        String encoder = resolveVideoEncoder(cfg, codecObj);
        if (encoder == null || encoder.isBlank()) {
            throw new IllegalStateException("No working " + cdc + " video encoder was found on this PC");
        }
        Object proj = cExportProjection != null ? enumVal(cExportProjection, "PERSPECTIVE") : null;
        int finalBitrate = useMaxBitrate ? 0 : (Math.max(1, bitrateMbps) * 1_000_000);

        java.lang.reflect.RecordComponent[] comps = cExportSettings.getRecordComponents();
        if (comps == null || comps.length == 0) {
            throw new IllegalStateException("Unexpected ExportSettings layout (not a record)");
        }
        Class<?>[] paramTypes = new Class<?>[comps.length];
        Object[] args = new Object[comps.length];
        for (int i = 0; i < comps.length; i++) {
            Class<?> t = comps[i].getType();
            String n = comps[i].getName();
            paramTypes[i] = t;
            args[i] = switch (n) {
                case "name" -> jobName;
                case "editorState" -> esCopy;
                case "initialCameraPosition" -> mc.player.position();
                case "initialCameraYaw" -> mc.player.getYRot();
                case "initialCameraPitch" -> mc.player.getXRot();
                case "resolutionX" -> width;
                case "resolutionY" -> height;
                case "startTick" -> sTick;
                case "endTick" -> eTick;
                case "projection" -> proj;
                case "orthographicZoom" -> 1.0f;
                case "framerate" -> (double) Math.max(1, fps);
                case "resetRng" -> resetRng;
                case "depthMap" -> false;
                case "container" -> containerObj;
                case "codec" -> codecObj;
                case "encoder" -> encoder;
                case "bitrate" -> finalBitrate;
                case "transparent" -> false;
                case "ssaa" -> ssaa;
                case "noGui" -> noGui;
                case "recordAudio" -> recordAudio;
                case "stereoAudio" -> stereoAudio;
                case "audioCodec" -> audioObj;
                case "output" -> outputPath;
                case "pngSequenceFormat" -> "%04d";
                default -> {
                    System.err.println("[mcsm-link] ExportSettings has unexpected component '" + n + "' (" + t.getSimpleName() + "), using safe default");
                    if (t == boolean.class) yield false;
                    if (t == int.class) yield 0;
                    if (t == float.class) yield 0.0f;
                    if (t == double.class) yield 0.0;
                    if (t == long.class) yield 0L;
                    if (t == String.class) yield "";
                    if (t.isEnum()) {
                        Object[] vs = t.getEnumConstants();
                        yield (vs != null && vs.length > 0) ? vs[0] : null;
                    }
                    yield null;
                }
            };
        }

        java.lang.reflect.Constructor<?> ctor = cExportSettings.getDeclaredConstructor(paramTypes);
        ctor.setAccessible(true);
        return ctor.newInstance(args);
    }

    /**
     * Starts a Flashback {@code ExportJob} directly to {@code outputPath} (skipping the OS Save As dialog).
     * Returns {@code ""} on success, or an error message if export could not be started.
     */
    public static String startDirectExport(String jobName, Path outputPath,
                                           int width, int height, int startTick, int endTick,
                                           int fps, int bitrateMbps,
                                           boolean recordAudio, boolean stereoAudio,
                                           boolean noGui, boolean ssaa, boolean resetRng) {
        return startDirectExport(jobName, outputPath, width, height, startTick, endTick,
                fps, bitrateMbps, false, "MP4", "H264", "AAC",
                recordAudio, stereoAudio, noGui, ssaa, resetRng);
    }

    public static String startDirectExport(String jobName, Path outputPath,
                                           int width, int height, int startTick, int endTick,
                                           int fps, int bitrateMbps, boolean useMaxBitrate,
                                           String containerName, String codecName, String audioCodecName,
                                           boolean recordAudio, boolean stereoAudio,
                                           boolean noGui, boolean ssaa, boolean resetRng) {
        ensureResolved();
        if (isExporting()) return "An export is already running!";
        try {
            if (!noGui) {
                net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
                if (mc != null && mc.options != null && mc.options.hideGui) {
                    mc.options.hideGui = false;
                }
            }
            syncFlashbackExportDefaults(width, height, fps, bitrateMbps, useMaxBitrate,
                    containerName, codecName, audioCodecName,
                    recordAudio, stereoAudio, noGui, ssaa, resetRng,
                    outputPath.getParent() != null ? outputPath.getParent().toString() : "",
                    startTick, endTick);
            Object settings = buildExportSettings(jobName, outputPath, width, height, startTick, endTick,
                    fps, bitrateMbps, useMaxBitrate, containerName, codecName, audioCodecName,
                    recordAudio, stereoAudio, noGui, ssaa, resetRng);
            if (fExportSequenceCount != null) {
                try {
                    fExportSequenceCount.setInt(null, fExportSequenceCount.getInt(null) + 1);
                } catch (Throwable ignored) {}
            }
            Object job = ctorExportJob.newInstance(settings);
            fExportJob.set(null, job);
            return "";
        } catch (Throwable t) {
            Throwable cause = t.getCause() != null ? t.getCause() : t;
            return "Export failed to start: " + (cause.getMessage() != null ? cause.getMessage() : cause.getClass().getSimpleName());
        }
    }

    /**
     * Adds a verified export job straight into Flashback's {@code ExportJobQueue}.
     * Returns {@code ""} on success, or an error message on failure.
     */
    public static String enqueueDirectExport(String jobName, Path outputPath,
                                             int width, int height, int startTick, int endTick,
                                             int fps, int bitrateMbps,
                                             boolean recordAudio, boolean stereoAudio,
                                             boolean noGui, boolean ssaa, boolean resetRng) {
        return enqueueDirectExport(jobName, outputPath, width, height, startTick, endTick,
                fps, bitrateMbps, false, "MP4", "H264", "AAC",
                recordAudio, stereoAudio, noGui, ssaa, resetRng);
    }

    @SuppressWarnings("unchecked")
    public static String enqueueDirectExport(String jobName, Path outputPath,
                                             int width, int height, int startTick, int endTick,
                                             int fps, int bitrateMbps, boolean useMaxBitrate,
                                             String containerName, String codecName, String audioCodecName,
                                             boolean recordAudio, boolean stereoAudio,
                                             boolean noGui, boolean ssaa, boolean resetRng) {
        ensureResolved();
        if (fQueuedJobs == null) return "Flashback export queue is not available";
        try {
            syncFlashbackExportDefaults(width, height, fps, bitrateMbps, useMaxBitrate,
                    containerName, codecName, audioCodecName,
                    recordAudio, stereoAudio, noGui, ssaa, resetRng,
                    outputPath.getParent() != null ? outputPath.getParent().toString() : "",
                    startTick, endTick);
            Object settings = buildExportSettings(jobName, outputPath, width, height, startTick, endTick,
                    fps, bitrateMbps, useMaxBitrate, containerName, codecName, audioCodecName,
                    recordAudio, stereoAudio, noGui, ssaa, resetRng);
            if (fExportSequenceCount != null) {
                try {
                    fExportSequenceCount.setInt(null, fExportSequenceCount.getInt(null) + 1);
                } catch (Throwable ignored) {}
            }
            java.util.List<Object> q = (java.util.List<Object>) fQueuedJobs.get(null);
            q.add(settings);
            return "";
        } catch (Throwable t) {
            Throwable cause = t.getCause() != null ? t.getCause() : t;
            return "Add to queue failed: " + (cause.getMessage() != null ? cause.getMessage() : cause.getClass().getSimpleName());
        }
    }

    /** Current EditorState modification counter (changes whenever any track or keyframe is edited). */
    public static int editorModCount() {
        ensureResolved();
        if (fEditorModCount == null) return 0;
        Object es = editorState();
        if (es == null) return 0;
        try {
            return fEditorModCount.getInt(es);
        } catch (Throwable ignored) {
            return 0;
        }
    }

    private static final class TickrateTrackInfo {
        final Object track;
        final java.util.TreeMap<Integer, Object> kfs;
        final boolean isTimelapse;
        final boolean neverApplyLast;
        final int lastKey;
        final float lastTickrate;

        TickrateTrackInfo(Object track, java.util.TreeMap<Integer, Object> kfs,
                          boolean isTimelapse, boolean neverApplyLast, int lastKey, float lastTickrate) {
            this.track = track;
            this.kfs = kfs;
            this.isTimelapse = isTimelapse;
            this.neverApplyLast = neverApplyLast;
            this.lastKey = lastKey;
            this.lastTickrate = lastTickrate;
        }
    }

    /**
     * Replacement for Flashback's {@code EditorState.calculateRealtimeMappings()} called from
     * {@code FlashbackRealTimeMappingFixMixin} while {@code sceneLock.writeLock()} is already held.
     *
     * <p>Fixes Flashback's gap bug where normal-speed footage between two {@code TIMELAPSE} tracks
     * stayed stuck at the first timelapse's speed factor instead of resetting to {@code 1.0x}, and
     * runs multi-pass convergence for smooth {@code SPEED} ramps (Soft Start / Soft End) so
     * {@code RealTimeMapping} matches {@code ExportJob} timing accurately.
     */
    @SuppressWarnings("unchecked")
    public static boolean calculateRealtimeMappingsFixed(Object es) {
        ensureResolved();
        if (es == null || fEditorModCount == null || fLastRealTimeMappingModCount == null
                || fRealTimeMapping == null || mCurrentScene == null || ctorRealTimeMapping == null
                || mRealTimeAddMapping == null || fSceneTracks == null || fTrackEnabled == null
                || fTrackKeyframes == null || fTrackType == null || mTrackCreateChange == null
                || mKeyframeTypeChangeType == null || mKeyframeTypeNeverApplyLast == null
                || cKeyframeChangeTickrate == null || mChangeTickrateValue == null) {
            return false;
        }
        try {
            int mc = fEditorModCount.getInt(es);
            fLastRealTimeMappingModCount.setInt(es, mc);
            Object emptyRtm = ctorRealTimeMapping.newInstance();
            fRealTimeMapping.set(es, emptyRtm);

            Object scene = mCurrentScene.invoke(es);
            if (scene == null) return true;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null || tracks.isEmpty()) return true;

            java.util.List<TickrateTrackInfo> active = new java.util.ArrayList<>();
            java.util.TreeSet<Integer> evalSet = new java.util.TreeSet<>();
            boolean hasSpeedRamp = false;

            for (Object tr : tracks) {
                if (!fTrackEnabled.getBoolean(tr)) continue;
                Object rawKfs = fTrackKeyframes.get(tr);
                if (!(rawKfs instanceof java.util.TreeMap<?, ?> tm) || tm.isEmpty()) continue;
                java.util.TreeMap<Integer, Object> kfs = (java.util.TreeMap<Integer, Object>) tm;
                Object kt = fTrackType.get(tr);
                if (kt == null) continue;
                Class<?> chType = (Class<?>) mKeyframeTypeChangeType.invoke(kt);
                if (chType == null || !cKeyframeChangeTickrate.isAssignableFrom(chType)) continue;
                String id = String.valueOf(mKeyframeTypeId.invoke(kt));
                boolean isTl = "timelapse".equalsIgnoreCase(id);
                boolean neverLast = (boolean) mKeyframeTypeNeverApplyLast.invoke(kt);
                int lastKey = kfs.lastKey();
                float lastTr = 20.0f;
                if (!neverLast && fTickrateField != null) {
                    try {
                        Object lastKf = kfs.get(lastKey);
                        if (lastKf != null) lastTr = Math.max(0.001f, fTickrateField.getFloat(lastKf));
                    } catch (Throwable ignored) {}
                }
                active.add(new TickrateTrackInfo(tr, kfs, isTl, neverLast, lastKey, lastTr));

                java.util.List<java.util.Map.Entry<Integer, Object>> entries = new java.util.ArrayList<>(kfs.entrySet());
                for (int i = 0; i < entries.size(); i++) {
                    int k = entries.get(i).getKey();
                    evalSet.add(k);
                    evalSet.add(k + 1);
                    if (!isTl && fTickrateField != null && i + 1 < entries.size()) {
                        int kNext = entries.get(i + 1).getKey();
                        try {
                            float rA = fTickrateField.getFloat(entries.get(i).getValue());
                            float rB = fTickrateField.getFloat(entries.get(i + 1).getValue());
                            if (Math.abs(rA - rB) > 0.01f && kNext > k) {
                                hasSpeedRamp = true;
                                int step = Math.max(1, (kNext - k) / 160);
                                for (int t = k; t < kNext; t += step) evalSet.add(t);
                            }
                        } catch (Throwable ignored) {}
                    }
                }
            }
            if (active.isEmpty() || evalSet.isEmpty()) return true;

            int[] evalTicks = new int[evalSet.size()];
            int idx = 0;
            for (Integer t : evalSet) evalTicks[idx++] = t;

            Object rtm = buildRealTimeMappingPass(active, evalTicks, null);
            if (hasSpeedRamp) {
                // Fixed-point convergence so SPEED keyframe real-time interpolation matches ExportJob exactly
                rtm = buildRealTimeMappingPass(active, evalTicks, rtm);
                rtm = buildRealTimeMappingPass(active, evalTicks, rtm);
            }
            fRealTimeMapping.set(es, rtm);
            return true;
        } catch (Throwable t) {
            System.err.println("[mcsm-link] calculateRealtimeMappingsFixed fallback: " + t.getMessage());
            return false;
        }
    }

    private static Object buildRealTimeMappingPass(java.util.List<TickrateTrackInfo> tracks,
                                                   int[] evalTicks, Object refMapping) throws Exception {
        Object rtm = ctorRealTimeMapping.newInstance();
        float lastSpeed = Float.NaN;
        for (int t : evalTicks) {
            float speed = evaluateEffectiveSpeed(tracks, t, refMapping != null ? refMapping : rtm);
            if (Float.isNaN(lastSpeed) || Math.abs(speed - lastSpeed) > 1e-4f) {
                mRealTimeAddMapping.invoke(rtm, t, speed);
                lastSpeed = speed;
            }
        }
        return rtm;
    }

    private static float evaluateEffectiveSpeed(java.util.List<TickrateTrackInfo> tracks,
                                                int tick, Object rtmForInterp) throws Exception {
        TickrateTrackInfo bestLast = null;
        for (TickrateTrackInfo te : tracks) {
            Object ch = mTrackCreateChange.invoke(te.track, (float) tick, rtmForInterp);
            if (ch != null && cKeyframeChangeTickrate.isInstance(ch)) {
                float tr = (float) mChangeTickrateValue.invoke(ch);
                return Math.max(0.001f, tr) / 20.0f;
            }
            if (!te.neverApplyLast && te.lastKey <= tick) {
                if (bestLast == null || te.lastKey > bestLast.lastKey) {
                    bestLast = te;
                }
            }
        }
        if (bestLast != null) {
            return Math.max(0.001f, bestLast.lastTickrate) / 20.0f;
        }
        // Normal 1.0x speed in every gap between timelapses, before the first, and after the last!
        return 1.0f;
    }

    public static final class TimelapseSpan {
        public final int trackIndex;
        public final String trackName;
        public final int startTick;
        public final int endTick;
        public final int outputTicks;
        public final double outputSec;
        public final double replaySec;
        public final double speedFactor;
        public final double peakSpeedFactor;
        public final boolean isSoft;
        public final String styleNote;

        public TimelapseSpan(int trackIndex, String trackName, int startTick, int endTick, int outputTicks) {
            this(trackIndex, trackName, startTick, endTick, outputTicks, 0.0, false, "");
        }

        public TimelapseSpan(int trackIndex, String trackName, int startTick, int endTick,
                             int outputTicks, double peakSpeedFactor, boolean isSoft, String styleNote) {
            this.trackIndex = trackIndex;
            this.trackName = trackName;
            this.startTick = startTick;
            this.endTick = endTick;
            this.outputTicks = outputTicks;
            this.outputSec = outputTicks / 20.0;
            this.replaySec = Math.max(0.05, (endTick - startTick) / 20.0);
            this.speedFactor = this.outputSec > 0.01 ? (this.replaySec / this.outputSec) : 1.0;
            this.peakSpeedFactor = peakSpeedFactor > 0.01 ? peakSpeedFactor : this.speedFactor;
            this.isSoft = isSoft;
            this.styleNote = styleNote == null ? "" : styleNote;
        }
    }

    /** Lists every active Timelapse span (both instant TIMELAPSE tracks and Soft Start/End SPEED tracks). */
    @SuppressWarnings("unchecked")
    public static java.util.List<TimelapseSpan> listTimelapses() {
        ensureResolved();
        java.util.List<TimelapseSpan> out = new java.util.ArrayList<>();
        if (mAcquireRead == null || fSceneTracks == null) return out;
        Object es = editorState();
        if (es == null) return out;
        // Refresh RealTimeMapping BEFORE taking readLock (StampedLock is not re-entrant!)
        if (mUpdateRealTimeMappings != null) {
            try { mUpdateRealTimeMappings.invoke(es); } catch (Throwable ignored) {}
        }
        Object rtm = null;
        if (fRealTimeMapping != null) {
            try { rtm = fRealTimeMapping.get(es); } catch (Throwable ignored) {}
        }
        long stamp = 0L;
        try {
            stamp = (long) mAcquireRead.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return out;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return out;
            for (int ti = 0; ti < tracks.size(); ti++) {
                Object tr = tracks.get(ti);
                if (!fTrackEnabled.getBoolean(tr)) continue;
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.size() < 2) continue;
                String cname = fTrackCustomName.get(tr) == null ? "" : String.valueOf(fTrackCustomName.get(tr));
                if ("timelapse".equalsIgnoreCase(id) && fTimelapseTicks != null) {
                    java.util.List<java.util.Map.Entry<Integer, Object>> entries = new java.util.ArrayList<>(kfs.entrySet());
                    entries.sort(java.util.Map.Entry.comparingByKey());
                    for (int j = 0; j + 1 < entries.size(); j++) {
                        int sT = entries.get(j).getKey();
                        int eT = entries.get(j + 1).getKey();
                        int v1 = fTimelapseTicks.getInt(entries.get(j).getValue());
                        int v2 = fTimelapseTicks.getInt(entries.get(j + 1).getValue());
                        int outT = v2 - v1;
                        if (eT > sT && outT > 0) {
                            out.add(new TimelapseSpan(ti, cname, sT, eT, outT));
                        }
                    }
                } else if ("speed".equalsIgnoreCase(id) && fTickrateField != null
                        && cname.toLowerCase(java.util.Locale.ROOT).startsWith("timelapse")) {
                    java.util.List<java.util.Map.Entry<Integer, Object>> entries = new java.util.ArrayList<>(kfs.entrySet());
                    entries.sort(java.util.Map.Entry.comparingByKey());
                    int sT = entries.get(0).getKey();
                    int eT = entries.get(entries.size() - 1).getKey();
                    if (eT <= sT) continue;
                    double peak = 1.0;
                    for (var e : entries) {
                        double spd = Math.max(0.001, fTickrateField.getFloat(e.getValue()) / 20.0);
                        if (spd > peak) peak = spd;
                    }
                    double realSec = (eT - sT) / 20.0;
                    if (rtm != null && mRealTimeGet != null) {
                        try {
                            float rt0 = (float) mRealTimeGet.invoke(rtm, (float) sT);
                            float rt1 = (float) mRealTimeGet.invoke(rtm, (float) eT);
                            if (rt1 > rt0) realSec = (rt1 - rt0) / 20.0;
                        } catch (Throwable ignored) {}
                    }
                    int outT = Math.max(1, (int) Math.round(realSec * 20.0));
                    String note = "Soft";
                    int pIdx = cname.indexOf("Soft");
                    if (pIdx >= 0) {
                        int closeIdx = cname.indexOf(')', pIdx);
                        note = closeIdx > pIdx ? cname.substring(pIdx, closeIdx) : cname.substring(pIdx);
                    }
                    out.add(new TimelapseSpan(ti, cname, sT, eT, outT, peak, true, note));
                }
            }
            out.sort(java.util.Comparator.comparingInt(s -> s.startTick));
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return out;
    }

    /** True if the active scene contains any enabled Timelapse span or Speed (tickrate) keyframes. */
    public static boolean hasTimelapseOrSpeedKeyframes() {
        return hasTimelapseOrSpeedKeyframesOnState(editorState());
    }

    /** True if the given {@code EditorState} contains any enabled TIMELAPSE (even 1-keyframe) or SPEED track. */
    @SuppressWarnings("unchecked")
    public static boolean hasTimelapseOrSpeedKeyframesOnState(Object es) {
        ensureResolved();
        if (mAcquireRead == null || fSceneTracks == null || es == null) return false;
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
                java.util.Map<?, ?> kfs = (java.util.Map<?, ?>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.isEmpty()) continue;
                if ("timelapse".equalsIgnoreCase(id) || "speed".equalsIgnoreCase(id)) return true;
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return false;
    }

    /** Adds an instant (linear) independent Timelapse span. */
    public static String addTimelapseSpan(int startTick, int endTick, double outputSec) {
        return addTimelapseSpan(startTick, endTick, outputSec, 0.0, 0.0);
    }

    /**
     * Adds an instant Skip / Jump Cut span (1 output tick = 0.05s jump!) that skips straight over
     * a boring section WITHOUT fast-forward timelapse blur, while keeping 1.0x music unbroken and
     * letting {@link ExportCutWarmup} pre-warm chunks on the cut frame.
     */
    @SuppressWarnings("unchecked")
    public static String addSkipCutSpan(int startTick, int endTick) {
        ensureResolved();
        if (mAcquireWrite == null || ctorKeyframeTrack == null
                || ctorTimelapseKeyframe == null || timelapseKfTypeInstance == null) {
            return "Skip Cut API not available in this Flashback version";
        }
        if (endTick <= startTick + 10) {
            return "Skip End must be after Skip Start (at least 0.5s apart)";
        }
        java.util.List<TimelapseSpan> existing = listTimelapses();
        for (TimelapseSpan ex : existing) {
            if (startTick < ex.endTick && startTick >= ex.endTick - 10 && endTick > ex.endTick) {
                startTick = ex.endTick;
            }
            if (endTick > ex.startTick && endTick <= ex.startTick + 10 && startTick < ex.startTick) {
                endTick = ex.startTick;
            }
        }
        for (TimelapseSpan ex : existing) {
            if (startTick < ex.endTick && endTick > ex.startTick) {
                return "Overlaps an existing timelapse/skip! Move Start/End outside existing spans.";
            }
        }
        Object es = editorState();
        if (es == null) return "No Flashback editor state open";

        int skipCount = 1;
        for (TimelapseSpan ex : existing) {
            if (ex.outputTicks <= 2) skipCount++;
        }
        int sSec = Math.max(0, (int) Math.round((endTick - startTick) / 20.0));
        String skipLbl = String.format(java.util.Locale.ROOT, "Skip #%d (-%d:%02d)", skipCount, sSec / 60, sSec % 60);

        long stamp = 0L;
        try {
            Object kfStart = ctorTimelapseKeyframe.newInstance(0);
            Object kfEnd = ctorTimelapseKeyframe.newInstance(1); // 1 tick = instant jump cut!
            Object tr = ctorKeyframeTrack.newInstance(timelapseKfTypeInstance);
            fTrackCustomName.set(tr, skipLbl);
            fTrackEnabled.setBoolean(tr, true);
            java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
            kfs.put(Math.max(0, startTick), kfStart);
            kfs.put(Math.max(startTick + 10, endTick), kfEnd);

            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            tracks.add(tr);
            mMarkDirty.invoke(es);
        } catch (Throwable t) {
            return "Failed to add skip cut: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        if (mUpdateRealTimeMappings != null) {
            try { mUpdateRealTimeMappings.invoke(es); } catch (Throwable ignored) {}
        }
        TimelineMusicOverlay.invalidateDurationCache(null);
        return "";
    }

    /**
     * Adds an independent Timelapse span on its own Flashback track (either instant {@code TIMELAPSE}
     * or smooth cubic {@code EASE_IN_OUT} {@code SPEED} ramp when {@code softStartSec > 0} or
     * {@code softEndSec > 0}), hitting {@code outputSec} accurately while letting normal 1.0x
     * footage resume cleanly before, between, and after multiple timelapses.
     */
    @SuppressWarnings("unchecked")
    public static String addTimelapseSpan(int startTick, int endTick, double outputSec,
                                          double softStartSec, double softEndSec) {
        ensureResolved();
        if (mAcquireWrite == null || ctorKeyframeTrack == null) {
            return "Timelapse API not available in this Flashback version";
        }
        boolean wantSoft = (softStartSec > 0.05 || softEndSec > 0.05)
                && ctorTickrateKeyframe != null && speedKfTypeInstance != null && interpEaseInOut != null;
        if (!wantSoft && (ctorTimelapseKeyframe == null || timelapseKfTypeInstance == null)) {
            return "Timelapse API not available in this Flashback version";
        }
        if (endTick <= startTick + 10) {
            return "Timelapse End must be after Timelapse Start (at least 0.5s apart)";
        }
        if (outputSec < 0.5 || outputSec > 3600.0) {
            return "Target timelapse duration must be between 0.5s and 3600s";
        }
        // Smart auto-snap if within 0.5s of an adjacent timelapse boundary (makes back-to-back effortless!)
        java.util.List<TimelapseSpan> existing = listTimelapses();
        for (TimelapseSpan ex : existing) {
            if (startTick < ex.endTick && startTick >= ex.endTick - 10 && endTick > ex.endTick) {
                startTick = ex.endTick;
            }
            if (endTick > ex.startTick && endTick <= ex.startTick + 10 && startTick < ex.startTick) {
                endTick = ex.startTick;
            }
        }
        if (endTick <= startTick + 10) {
            return "Timelapse End must be after Timelapse Start (at least 0.5s apart)";
        }
        for (TimelapseSpan ex : existing) {
            if (startTick < ex.endTick && endTick > ex.startTick) {
                return "Overlaps an existing timelapse! Move Start/End outside existing spans.";
            }
        }

        Object es = editorState();
        if (es == null) return "No Flashback editor state open";
        int idxNum = existing.size() + 1;
        String durLabel = (Math.abs(outputSec - Math.rint(outputSec)) < 0.05)
                ? String.format(java.util.Locale.ROOT, "%.0fs", outputSec)
                : String.format(java.util.Locale.ROOT, "%.1fs", outputSec);

        long stamp = 0L;
        try {
            Object tr;
            if (!wantSoft) {
                int outTicks = Math.max(10, (int) Math.round(outputSec * 20.0));
                Object kfStart = ctorTimelapseKeyframe.newInstance(0);
                Object kfEnd = ctorTimelapseKeyframe.newInstance(outTicks);
                String tName = String.format(java.util.Locale.ROOT, "Timelapse #%d (%s)", idxNum, durLabel);
                tr = ctorKeyframeTrack.newInstance(timelapseKfTypeInstance);
                fTrackCustomName.set(tr, tName);
                fTrackEnabled.setBoolean(tr, true);
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);
                kfs.put(Math.max(0, startTick), kfStart);
                kfs.put(Math.max(startTick + 10, endTick), kfEnd);
            } else {
                tr = buildSoftTimelapseTrack(startTick, endTick, outputSec, softStartSec, softEndSec, idxNum, durLabel);
            }

            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            tracks.add(tr);
            mMarkDirty.invoke(es);
        } catch (Throwable t) {
            return "Failed to add timelapse: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        // IMPORTANT: call AFTER releasing the non-reentrant StampedLock write lock!
        if (mUpdateRealTimeMappings != null) {
            try { mUpdateRealTimeMappings.invoke(es); } catch (Throwable ignored) {}
        }
        return "";
    }

    /**
     * Builds a smooth native Flashback {@code SPEED} track with cubic {@code EASE_IN_OUT} ramps
     * from {@code 1.0x -> S_peak -> 1.0x} whose exact real-time integral equals {@code outputSec}.
     */
    @SuppressWarnings("unchecked")
    private static Object buildSoftTimelapseTrack(int startTick, int endTick, double outputSec,
                                                  double softStartSec, double softEndSec,
                                                  int idxNum, String durLabel) throws Exception {
        double vIn = Math.max(0.0, softStartSec);
        double vOut = Math.max(0.0, softEndSec);
        double maxRampSum = outputSec * 0.90;
        if (vIn + vOut > maxRampSum && (vIn + vOut) > 0.001) {
            double scale = maxRampSum / (vIn + vOut);
            vIn *= scale;
            vOut *= scale;
        }
        double replaySec = (endTick - startTick) / 20.0;
        double vHalf = 0.5 * (vIn + vOut);
        double denom = Math.max(0.05, outputSec - vHalf);
        // Closed-form exact peak speed for symmetric cubic ease-in-out in real video time:
        // integral(1 + (S - 1)*ease(u), 0..1) = (1 + S) / 2
        double sPeak = (replaySec - vHalf) / denom;
        if (sPeak < 0.05) sPeak = Math.max(0.05, replaySec / Math.max(0.1, outputSec));
        sPeak = Math.min(500.0, sPeak);

        int spanTicks = endTick - startTick;
        int dIn = (vIn > 0.05) ? Math.max(2, (int) Math.round(20.0 * vIn * 0.5 * (1.0 + sPeak))) : 0;
        int dOut = (vOut > 0.05) ? Math.max(2, (int) Math.round(20.0 * vOut * 0.5 * (1.0 + sPeak))) : 0;
        if (dIn + dOut > spanTicks - 2) {
            double tot = Math.max(1.0, dIn + dOut);
            dIn = (vIn > 0.05) ? Math.max(1, (int) Math.round((spanTicks - 2) * (dIn / tot))) : 0;
            dOut = (vOut > 0.05) ? Math.max(1, (spanTicks - 2) - dIn) : 0;
        }

        String softTag;
        if (vIn > 0.05 && vOut > 0.05) {
            softTag = Math.abs(vIn - vOut) < 0.05
                    ? String.format(java.util.Locale.ROOT, "Soft %.1fs", vIn)
                    : String.format(java.util.Locale.ROOT, "Soft %.1fs/%.1fs", vIn, vOut);
        } else if (vIn > 0.05) {
            softTag = String.format(java.util.Locale.ROOT, "Soft In %.1fs", vIn);
        } else {
            softTag = String.format(java.util.Locale.ROOT, "Soft Out %.1fs", vOut);
        }
        String tName = String.format(java.util.Locale.ROOT, "Timelapse #%d (%s, %s)", idxNum, durLabel, softTag);
        Object tr = ctorKeyframeTrack.newInstance(speedKfTypeInstance);
        fTrackCustomName.set(tr, tName);
        fTrackEnabled.setBoolean(tr, true);
        java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(tr);

        float peakRate = (float) Math.max(0.1, sPeak * 20.0);
        int tStart = Math.max(0, startTick);
        int tEnd = Math.max(tStart + 4, endTick);

        if (dIn > 0 && dOut > 0) {
            int tIn = Math.min(tEnd - 2, tStart + dIn);
            int tOut = Math.max(tIn, tEnd - dOut);
            kfs.put(tStart, ctorTickrateKeyframe.newInstance(20.0f, interpEaseInOut));
            kfs.put(tIn, ctorTickrateKeyframe.newInstance(peakRate, interpEaseInOut));
            if (tOut > tIn + 1) {
                kfs.put(tOut, ctorTickrateKeyframe.newInstance(peakRate, interpEaseInOut));
            }
            kfs.put(tEnd, ctorTickrateKeyframe.newInstance(20.0f, interpEaseInOut));
        } else if (dIn > 0) {
            // Soft start only, clean instant return to 1.0x at tEnd
            int tIn = Math.min(tEnd - 2, tStart + dIn);
            kfs.put(tStart, ctorTickrateKeyframe.newInstance(20.0f, interpEaseInOut));
            kfs.put(tIn, ctorTickrateKeyframe.newInstance(peakRate, interpEaseInOut));
            if (tEnd - 1 > tIn) {
                kfs.put(tEnd - 1, ctorTickrateKeyframe.newInstance(peakRate, interpHold != null ? interpHold : interpLinear));
            }
            kfs.put(tEnd, ctorTickrateKeyframe.newInstance(20.0f, interpLinear != null ? interpLinear : interpEaseInOut));
        } else {
            // Instant jump to peak at tStart, soft ease-out back to 1.0x at tEnd
            int tOut = Math.max(tStart + 1, tEnd - dOut);
            kfs.put(tStart, ctorTickrateKeyframe.newInstance(peakRate, interpEaseInOut));
            if (tOut > tStart + 1) {
                kfs.put(tOut, ctorTickrateKeyframe.newInstance(peakRate, interpEaseInOut));
            }
            kfs.put(tEnd, ctorTickrateKeyframe.newInstance(20.0f, interpEaseInOut));
        }
        return tr;
    }

    /** Converts an existing Timelapse track in-place between Hard (instant) and Soft Start/End! */
    public static String convertTimelapseSoftness(TimelapseSpan sp, double softStartSec, double softEndSec) {
        if (sp == null) return "Invalid timelapse";
        return updateTimelapseSpan(sp, sp.startTick, sp.endTick, Math.max(0.5, sp.outputSec), softStartSec, softEndSec);
    }

    /**
     * Updates an existing Timelapse track in-place at {@code sp.trackIndex} with a new output length
     * (and optionally new start/end ticks or softness) without losing its track position.
     */
    @SuppressWarnings("unchecked")
    public static String updateTimelapseSpan(TimelapseSpan sp, int newStartTick, int newEndTick,
                                             double newOutputSec, double softStartSec, double softEndSec) {
        ensureResolved();
        if (sp == null) return "Invalid timelapse";
        if (mAcquireWrite == null || ctorKeyframeTrack == null) {
            return "Timelapse API not available in this Flashback version";
        }
        boolean wantSoft = (softStartSec > 0.05 || softEndSec > 0.05)
                && ctorTickrateKeyframe != null && speedKfTypeInstance != null && interpEaseInOut != null;
        if (!wantSoft && (ctorTimelapseKeyframe == null || timelapseKfTypeInstance == null)) {
            return "Timelapse API not available in this Flashback version";
        }
        if (newEndTick <= newStartTick + 10) {
            return "Timelapse End must be after Timelapse Start (at least 0.5s apart)";
        }
        if (newOutputSec < 0.5 || newOutputSec > 3600.0) {
            return "Target timelapse duration must be between 0.5s and 3600s";
        }
        java.util.List<TimelapseSpan> existing = listTimelapses();
        for (TimelapseSpan ex : existing) {
            if (ex.trackIndex == sp.trackIndex) continue;
            if (newStartTick < ex.endTick && newStartTick >= ex.endTick - 10 && newEndTick > ex.endTick) {
                newStartTick = ex.endTick;
            }
            if (newEndTick > ex.startTick && newEndTick <= ex.startTick + 10 && newStartTick < ex.startTick) {
                newEndTick = ex.startTick;
            }
        }
        for (TimelapseSpan ex : existing) {
            if (ex.trackIndex == sp.trackIndex) continue;
            if (newStartTick < ex.endTick && newEndTick > ex.startTick) {
                return "Overlaps another timelapse! Adjust Start/End outside other spans.";
            }
        }

        Object es = editorState();
        if (es == null) return "No Flashback editor state open";

        // Preserve existing "#N" label index if present, otherwise use 1-based position
        int idxNum = 1;
        for (int i = 0; i < existing.size(); i++) {
            if (existing.get(i).trackIndex == sp.trackIndex) {
                idxNum = i + 1;
                break;
            }
        }
        String durLabel = (Math.abs(newOutputSec - Math.rint(newOutputSec)) < 0.05)
                ? String.format(java.util.Locale.ROOT, "%.0fs", newOutputSec)
                : String.format(java.util.Locale.ROOT, "%.1fs", newOutputSec);

        long stamp = 0L;
        try {
            Object newTr;
            if (!wantSoft) {
                int outTicks = Math.max(10, (int) Math.round(newOutputSec * 20.0));
                Object kfStart = ctorTimelapseKeyframe.newInstance(0);
                Object kfEnd = ctorTimelapseKeyframe.newInstance(outTicks);
                String tName = String.format(java.util.Locale.ROOT, "Timelapse #%d (%s)", idxNum, durLabel);
                newTr = ctorKeyframeTrack.newInstance(timelapseKfTypeInstance);
                fTrackCustomName.set(newTr, tName);
                fTrackEnabled.setBoolean(newTr, true);
                java.util.Map<Integer, Object> kfs = (java.util.Map<Integer, Object>) fTrackKeyframes.get(newTr);
                kfs.put(Math.max(0, newStartTick), kfStart);
                kfs.put(Math.max(newStartTick + 10, newEndTick), kfEnd);
            } else {
                newTr = buildSoftTimelapseTrack(newStartTick, newEndTick, newOutputSec, softStartSec, softEndSec, idxNum, durLabel);
            }

            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return "No active scene";
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null || sp.trackIndex < 0 || sp.trackIndex >= tracks.size()) {
                return "Timelapse track no longer exists";
            }
            tracks.set(sp.trackIndex, newTr);
            mMarkDirty.invoke(es);
        } catch (Throwable t) {
            return "Failed to update timelapse: " + t.getMessage();
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        if (mUpdateRealTimeMappings != null) {
            try { mUpdateRealTimeMappings.invoke(es); } catch (Throwable ignored) {}
        }
        TimelineMusicOverlay.invalidateDurationCache(null);
        return "";
    }

    /** Deletes a single Timelapse track (instant TIMELAPSE or soft SPEED) by its scene track index. */
    @SuppressWarnings("unchecked")
    public static boolean removeTimelapseTrack(int trackIndex) {
        ensureResolved();
        if (mAcquireWrite == null || fSceneTracks == null) return false;
        Object es = editorState();
        if (es == null) return false;
        long stamp = 0L;
        boolean removed = false;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return false;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null || trackIndex < 0 || trackIndex >= tracks.size()) return false;
            Object tr = tracks.get(trackIndex);
            Object kt = fTrackType.get(tr);
            String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
            if (!"timelapse".equalsIgnoreCase(id) && !"speed".equalsIgnoreCase(id)) return false;
            tracks.remove(trackIndex);
            mMarkDirty.invoke(es);
            removed = true;
        } catch (Throwable ignored) {
            return false;
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        if (removed && mUpdateRealTimeMappings != null) {
            try { mUpdateRealTimeMappings.invoke(es); } catch (Throwable ignored) {}
        }
        return removed;
    }

    /** Removes all TIMELAPSE tracks and MCSM Soft Timelapse SPEED tracks from the active scene. */
    @SuppressWarnings("unchecked")
    public static int clearAllTimelapses() {
        ensureResolved();
        if (mAcquireWrite == null || fSceneTracks == null) return 0;
        Object es = editorState();
        if (es == null) return 0;
        long stamp = 0L;
        int removed = 0;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return 0;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return 0;
            for (int i = tracks.size() - 1; i >= 0; i--) {
                Object tr = tracks.get(i);
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                String cname = fTrackCustomName.get(tr) == null ? "" : String.valueOf(fTrackCustomName.get(tr));
                if ("timelapse".equalsIgnoreCase(id)
                        || ("speed".equalsIgnoreCase(id) && cname.toLowerCase(java.util.Locale.ROOT).startsWith("timelapse"))) {
                    tracks.remove(i);
                    removed++;
                }
            }
            if (removed > 0) {
                mMarkDirty.invoke(es);
            }
        } catch (Throwable ignored) {
            return 0;
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        if (removed > 0 && mUpdateRealTimeMappings != null) {
            try { mUpdateRealTimeMappings.invoke(es); } catch (Throwable ignored) {}
        }
        return removed;
    }

    /**
     * Enables or disables every Flashback {@code AUDIO} track (that has at least one keyframe) on
     * the active scene, returning how many tracks changed state.
     */
    @SuppressWarnings("unchecked")
    public static int setAllAudioTracksEnabled(boolean enabled) {
        ensureResolved();
        if (mAcquireWrite == null || fSceneTracks == null) return 0;
        Object es = editorState();
        if (es == null) return 0;
        int changed = 0;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return 0;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return 0;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!"audio".equalsIgnoreCase(id)) continue;
                java.util.Map<?, ?> kfs = (java.util.Map<?, ?>) fTrackKeyframes.get(tr);
                if (kfs == null || kfs.isEmpty()) continue;
                boolean cur = fTrackEnabled.getBoolean(tr);
                if (cur != enabled) {
                    fTrackEnabled.setBoolean(tr, enabled);
                    changed++;
                }
            }
            if (changed > 0) {
                mMarkDirty.invoke(es);
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return changed;
    }

    /**
     * Temporarily enables or disables named AUDIO tracks on Flashback's timeline (used by
     * Timelapse-Safe 1x Music Export so Flashback renders clean video without sped-up music).
     */
    public static java.util.List<String> setAudioTracksEnabled(java.util.Collection<String> trackNames, boolean enabled) {
        return setAudioTracksEnabledOnState(editorState(), trackNames, enabled);
    }

    /** Temporarily enables or disables named AUDIO tracks on a specific {@code EditorState} (e.g. {@code ExportSettings.editorState()}). */
    @SuppressWarnings("unchecked")
    public static java.util.List<String> setAudioTracksEnabledOnState(Object es, java.util.Collection<String> trackNames, boolean enabled) {
        ensureResolved();
        java.util.List<String> touched = new java.util.ArrayList<>();
        if (mAcquireWrite == null || fSceneTracks == null || es == null || trackNames == null || trackNames.isEmpty()) return touched;
        long stamp = 0L;
        try {
            stamp = (long) mAcquireWrite.invoke(es);
            Object scene = mGetCurrentScene.invoke(es, stamp);
            if (scene == null) return touched;
            java.util.List<Object> tracks = (java.util.List<Object>) fSceneTracks.get(scene);
            if (tracks == null) return touched;
            for (Object tr : tracks) {
                Object kt = fTrackType.get(tr);
                String id = kt == null ? "" : String.valueOf(mKeyframeTypeId.invoke(kt));
                if (!"audio".equalsIgnoreCase(id)) continue;
                String cname = fTrackCustomName.get(tr) == null ? "" : String.valueOf(fTrackCustomName.get(tr));
                if (trackNames.contains(cname)) {
                    boolean cur = fTrackEnabled.getBoolean(tr);
                    if (cur != enabled) {
                        fTrackEnabled.setBoolean(tr, enabled);
                        touched.add(cname);
                    }
                }
            }
            if (!touched.isEmpty()) {
                mMarkDirty.invoke(es);
            }
        } catch (Throwable ignored) {
        } finally {
            if (stamp != 0L) {
                try { mRelease.invoke(es, stamp); } catch (Throwable ignored) {}
            }
        }
        return touched;
    }

    /** Binary-searches Flashback's RealTimeMapping to find which replay tick corresponds to {@code targetVideoSec}. */
    public static int tickAtVideoSeconds(double targetVideoSec) {
        int lo = 0;
        int hi = Math.max(0, totalTicks());
        if (hi <= 0 || targetVideoSec <= 0.0) return 0;
        if (targetVideoSec >= videoSecondsAt(hi)) return hi;
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if (videoSecondsAt(mid) < targetVideoSec) lo = mid + 1;
            else hi = mid;
        }
        return lo;
    }

    /**
     * Mirrors MCSM timeline markers straight onto Flashback's native timeline ruler
     * ({@code FlashbackMeta.replayMarkers}) as coloured clickable dots with hover descriptions,
     * while preserving any original native markers baked inside the replay zip.
     */
    @SuppressWarnings("unchecked")
    public static void syncReplayMarkers(String replayUuid, java.util.List<SidecarData.MarkerItem> markers) {
        ensureResolved();
        if (fReplayMarkers == null || ctorReplayMarker == null || replayUuid == null || replayUuid.isEmpty()) return;
        Object rs = replayServer();
        if (rs == null) return;
        try {
            Object meta = mGetMetadata.invoke(rs);
            if (meta == null) return;
            java.util.TreeMap<Integer, Object> map = (java.util.TreeMap<Integer, Object>) fReplayMarkers.get(meta);
            if (map == null) {
                map = new java.util.TreeMap<>();
                fReplayMarkers.set(meta, map);
            }
            // Snapshot original native Flashback markers once per replay so we never lose them
            if (!replayUuid.equals(cachedNativeMarkersUuid)) {
                cachedNativeMarkersUuid = replayUuid;
                cachedNativeMarkers.clear();
                cachedNativeMarkers.putAll(map);
            }
            map.clear();
            map.putAll(cachedNativeMarkers);
            if (markers == null || markers.isEmpty()) return;

            String dimId = "minecraft:overworld";
            try {
                net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
                if (mc != null && mc.level != null && mc.level.dimension() != null) {
                    String rawDim = String.valueOf(mc.level.dimension());
                    int slash = rawDim.lastIndexOf('/');
                    if (slash >= 0 && rawDim.endsWith("]")) {
                        dimId = rawDim.substring(slash + 1, rawDim.length() - 1).trim();
                    }
                }
            } catch (Throwable ignored) {}

            for (SidecarData.MarkerItem mk : markers) {
                if (mk == null) continue;
                int argb = parseMarkerArgb(mk.colour);
                Object posObj = null;
                if (mk.has_pos && ctorMarkerPosition != null) {
                    posObj = ctorMarkerPosition.newInstance(
                            new org.joml.Vector3f((float) mk.x, (float) mk.y, (float) mk.z), dimId);
                }
                String desc = "[" + (mk.category == null || mk.category.isBlank() ? "Marker" : mk.category) + "] "
                        + (mk.title == null || mk.title.isBlank() ? "Timeline Marker" : mk.title.trim());
                if (mk.note != null && !mk.note.isBlank()) {
                    desc = desc + " — " + mk.note.trim();
                }
                int t = Math.max(0, mk.tick);
                // Avoid colliding on the exact same tick as an existing marker
                while (map.containsKey(t) && cachedNativeMarkers.containsKey(t)) {
                    t++;
                }
                map.put(t, ctorReplayMarker.newInstance(argb, posObj, desc));
            }
        } catch (Throwable ignored) {}
    }

    private static int parseMarkerArgb(String hex) {
        if (hex == null) return 0xFFFFCC33;
        String s = hex.trim();
        if (s.startsWith("#")) s = s.substring(1);
        try {
            if (s.length() == 6) return 0xFF000000 | Integer.parseInt(s, 16);
            if (s.length() == 8) return (int) Long.parseLong(s, 16);
        } catch (Throwable ignored) {}
        return 0xFFFFCC33;
    }

    public static final class MinecraftDayInfo {
        public final long rawDayTime;
        public final long day;
        public final int timeOfDayTicks;
        public final int hour;
        public final int minute;
        public final String phase;
        public final boolean isNight;
        public final boolean isDawnOrDusk;

        public MinecraftDayInfo(long rawDayTime) {
            this.rawDayTime = Math.max(0L, rawDayTime);
            this.day = Math.floorDiv(this.rawDayTime, 24000L);
            this.timeOfDayTicks = (int) Math.floorMod(this.rawDayTime, 24000L);
            this.hour = (int) (((this.timeOfDayTicks / 1000L) + 6L) % 24L);
            this.minute = (int) ((this.timeOfDayTicks % 1000L) * 60L / 1000L);
            if (timeOfDayTicks < 1000) {
                this.phase = "Sunrise";
                this.isNight = false;
                this.isDawnOrDusk = true;
            } else if (timeOfDayTicks < 6000) {
                this.phase = "Morning";
                this.isNight = false;
                this.isDawnOrDusk = false;
            } else if (timeOfDayTicks < 11500) {
                this.phase = "Afternoon";
                this.isNight = false;
                this.isDawnOrDusk = false;
            } else if (timeOfDayTicks < 13500) {
                this.phase = "Sunset";
                this.isNight = false;
                this.isDawnOrDusk = true;
            } else if (timeOfDayTicks < 22500) {
                this.phase = "Night";
                this.isNight = true;
                this.isDawnOrDusk = false;
            } else {
                this.phase = "Dawn";
                this.isNight = false;
                this.isDawnOrDusk = true;
            }
        }
    }

    private static volatile boolean dayTimeReflInit = false;
    private static Method mLevelDayTime = null;

    /**
     * Reads the active replay world's current Minecraft Day &amp; time-of-day across all MC versions
     * (1.21.5–1.21.11 {@code Level.getDayTime / method_8532} and 26.1+ {@code getOverworldClockTime}).
     */
    public static MinecraftDayInfo currentMinecraftDayInfo() {
        try {
            net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.getInstance();
            if (mc == null || mc.level == null) return null;
            Object lvl = mc.level;
            if (!dayTimeReflInit) {
                synchronized (FlashbackBridge.class) {
                    if (!dayTimeReflInit) {
                        Class<?> cls = lvl.getClass();
                        for (String name : new String[]{"getOverworldClockTime", "getDefaultClockTime", "getDayTime", "method_8532"}) {
                            try {
                                Method m = cls.getMethod(name);
                                if (m.getReturnType() == long.class) {
                                    mLevelDayTime = m;
                                    break;
                                }
                            } catch (NoSuchMethodException ignored) {}
                        }
                        dayTimeReflInit = true;
                    }
                }
            }
            if (mLevelDayTime != null) {
                long raw = (Long) mLevelDayTime.invoke(lvl);
                return new MinecraftDayInfo(raw);
            }
        } catch (Throwable ignored) {}
        return null;
    }

    public static String capabilitiesSummary() {
        ensureResolved();
        return "UI: " + (ImGuiBridge.isReady() ? "ok" : "off")
                + " | Seek: " + (available ? "ok" : "off")
                + " | ExportTime: " + (hasRealTimeMapping() ? "ok" : "fallback")
                + " | Audio: " + (MusicPlayer.isAudioSupported() ? "ok" : "off");
    }
}
