package mcsm.link;

import net.minecraft.client.Minecraft;
import net.minecraft.sounds.SoundSource;

import java.lang.reflect.Method;

/**
 * Keeps Minecraft's in-world Jukebox discs (and ambient world sounds) synchronized with Flashback's
 * replay Play / Pause / Scrub controls across MC 1.21.5 – 26.1+:
 * <ul>
 *   <li>When Flashback pauses, pauses Minecraft's sound engine so jukebox discs freeze on the exact beat.</li>
 *   <li>When Flashback resumes, resumes the sound engine right on that beat.</li>
 *   <li>When the user scrubs or jumps (&gt; 25 ticks), stops stale {@link SoundSource#RECORDS} jukebox
 *       streams so an old disc never plays out-of-sync in another scene.</li>
 * </ul>
 */
public final class ReplaySoundSync {
    private static boolean wePausedSound = false;
    private static boolean lastPaused = false;
    private static boolean hadReplay = false;
    private static int lastTick = -1;

    private static boolean reflInit = false;
    private static Method mPauseAllExcept = null;
    private static Method mPauseZeroArg = null;
    private static Method mResume = null;
    private static Method mStopBySource = null;

    private ReplaySoundSync() {}

    public static void tick(boolean enabled) {
        boolean inReplay = FlashbackBridge.isReplayOpen() && !FlashbackBridge.isExporting();
        if (!enabled || !inReplay) {
            if (wePausedSound) {
                resumeSound();
            }
            hadReplay = false;
            lastTick = -1;
            return;
        }

        boolean pausedNow = FlashbackBridge.isPaused();
        int curTick = FlashbackBridge.currentTick();

        if (!hadReplay) {
            hadReplay = true;
            lastPaused = pausedNow;
            lastTick = curTick;
            if (pausedNow) {
                pauseWorldSound();
            }
            return;
        }

        // 1) Scrub / jump detection -> stop any stale Jukebox (RECORDS) stream from the old timestamp
        if (lastTick >= 0 && Math.abs(curTick - lastTick) > 25) {
            stopJukeboxRecords();
        }
        lastTick = curTick;

        // 2) Play <-> Pause transition -> freeze/resume Jukebox & world sound cleanly in sync!
        if (pausedNow != lastPaused) {
            lastPaused = pausedNow;
            if (pausedNow) {
                pauseWorldSound();
            } else {
                resumeSound();
            }
        }
    }

    public static void stopJukeboxRecords() {
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc == null) return;
            Object sm = mc.getSoundManager();
            if (sm == null) return;
            ensureRefl(sm);
            if (mStopBySource != null) {
                mStopBySource.invoke(sm, null, SoundSource.RECORDS);
            }
        } catch (Throwable ignored) {}
    }

    private static void pauseWorldSound() {
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc == null) return;
            Object sm = mc.getSoundManager();
            if (sm == null) return;
            ensureRefl(sm);
            if (mPauseAllExcept != null) {
                // MC 26.1+: pause everything (including Jukebox RECORDS) except UI clicks
                mPauseAllExcept.invoke(sm, (Object) new SoundSource[]{});
                wePausedSound = true;
            } else if (mPauseZeroArg != null) {
                // MC 1.21.5 – 1.21.11: SoundManager.pause()
                mPauseZeroArg.invoke(sm);
                wePausedSound = true;
            }
        } catch (Throwable ignored) {}
    }

    private static void resumeSound() {
        wePausedSound = false;
        try {
            Minecraft mc = Minecraft.getInstance();
            if (mc == null) return;
            Object sm = mc.getSoundManager();
            if (sm == null) return;
            ensureRefl(sm);
            if (mResume != null) {
                mResume.invoke(sm);
            }
        } catch (Throwable ignored) {}
    }

    private static void ensureRefl(Object soundManager) {
        if (reflInit) return;
        reflInit = true;
        Class<?> cls = soundManager.getClass();
        for (Method m : cls.getMethods()) {
            String n = m.getName();
            Class<?>[] pt = m.getParameterTypes();
            if (pt.length == 1 && pt[0] == SoundSource[].class
                    && (n.equals("pauseAllExcept") || n.startsWith("method_"))) {
                mPauseAllExcept = m;
            } else if (pt.length == 0 && (n.equals("pause") || n.equals("method_4879"))) {
                mPauseZeroArg = m;
            } else if (pt.length == 0 && (n.equals("resume") || n.equals("method_4880"))) {
                mResume = m;
            } else if (pt.length == 2 && pt[1] == SoundSource.class
                    && (n.equals("stop") || n.equals("method_4875"))) {
                mStopBySource = m;
            }
        }
    }
}
