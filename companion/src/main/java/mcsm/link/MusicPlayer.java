package mcsm.link;

import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioInputStream;
import javax.sound.sampled.AudioSystem;
import javax.sound.sampled.Clip;
import javax.sound.sampled.FloatControl;
import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Plays the sidecar music track inside Flashback synced to <b>export video time</b>
 * (not raw replay ticks), so music never speeds up or warps during Flashback timelapses.
 */
public final class MusicPlayer {
    private static final ExecutorService LOADER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-music-loader");
        t.setDaemon(true);
        return t;
    });

    private static volatile boolean audioSupported = true;
    // Default OFF so adding audio to Flashback's timeline never causes double playback
    private static volatile boolean enabled = false;
    private static volatile float volumeOverride = -1.0f; // < 0 means use sidecar music.volume
    private static final java.util.concurrent.atomic.AtomicInteger LOAD_GEN = new java.util.concurrent.atomic.AtomicInteger(0);

    private static String loadedPath = "";
    private static volatile String statusText = "";
    private static volatile boolean loading = false;
    private static Clip clip;
    private static double clipDurationSec = 0.0;
    private static long lastSeekNanos = 0L;
    private static double lastVideoSec = -1.0;
    private static long lastProgressNanos = 0L;

    private MusicPlayer() {}

    public static boolean isAudioSupported() {
        return audioSupported;
    }

    public static boolean isEnabled() {
        return enabled;
    }

    public static void setEnabled(boolean on) {
        enabled = on;
        if (!on) pauseClip();
    }

    public static float getVolume(SidecarData.MusicConfig cfg) {
        if (volumeOverride >= 0.0f) return volumeOverride;
        return cfg == null ? 1.0f : (float) Math.max(0.0, Math.min(2.0, cfg.volume));
    }

    public static void setVolume(float v) {
        volumeOverride = Math.max(0.0f, Math.min(2.0f, v));
        applyGain(volumeOverride);
    }

    public static String getStatusText() {
        return statusText;
    }

    public static synchronized void stopAndUnload() {
        LOAD_GEN.incrementAndGet();
        loadedPath = "";
        statusText = "";
        if (clip != null) {
            try {
                clip.stop();
                clip.flush();
                clip.close();
            } catch (Throwable ignored) {}
            clip = null;
        }
        clipDurationSec = 0.0;
    }

    private static synchronized void pauseClip() {
        if (clip != null && clip.isRunning()) {
            try {
                clip.stop();
            } catch (Throwable ignored) {}
        }
    }

    private static synchronized void applyGain(float linear) {
        if (clip == null) return;
        try {
            if (clip.isControlSupported(FloatControl.Type.MASTER_GAIN)) {
                FloatControl gain = (FloatControl) clip.getControl(FloatControl.Type.MASTER_GAIN);
                float db = linear <= 0.001f ? gain.getMinimum() : (float) (20.0 * Math.log10(linear));
                db = Math.max(gain.getMinimum(), Math.min(gain.getMaximum(), db));
                gain.setValue(db);
            }
        } catch (Throwable ignored) {}
    }

    private static void ensureLoaded(String path) {
        if (path == null || path.isEmpty()) {
            if (!loadedPath.isEmpty()) stopAndUnload();
            return;
        }
        if (path.equals(loadedPath) || loading) return;
        final File f = new File(path);
        if (!f.isFile()) {
            loadedPath = path;
            statusText = "Audio file not found: " + f.getName();
            return;
        }
        final int gen = LOAD_GEN.incrementAndGet();
        loading = true;
        loadedPath = path;
        statusText = "Loading audio...";
        LOADER.execute(() -> {
            Clip opened = null;
            try (AudioInputStream raw = AudioSystem.getAudioInputStream(f)) {
                AudioFormat base = raw.getFormat();
                AudioFormat pcm = new AudioFormat(
                        AudioFormat.Encoding.PCM_SIGNED,
                        base.getSampleRate(),
                        16,
                        base.getChannels(),
                        base.getChannels() * 2,
                        base.getSampleRate(),
                        false
                );
                try (AudioInputStream decoded = AudioSystem.getAudioInputStream(pcm, raw)) {
                    opened = AudioSystem.getClip();
                    opened.open(decoded);
                }
                double dur = opened.getMicrosecondLength() / 1_000_000.0;
                synchronized (MusicPlayer.class) {
                    if (gen != LOAD_GEN.get() || !enabled) {
                        try { opened.close(); } catch (Throwable ignored) {}
                        return;
                    }
                    if (clip != null) {
                        try { clip.stop(); clip.close(); } catch (Throwable ignored) {}
                    }
                    clip = opened;
                    clipDurationSec = dur;
                    statusText = "Ready (" + String.format("%.1fs", dur) + ")";
                    if (volumeOverride >= 0.0f) applyGain(volumeOverride);
                }
            } catch (Throwable t) {
                if (opened != null) {
                    try { opened.close(); } catch (Throwable ignored) {}
                }
                synchronized (MusicPlayer.class) {
                    statusText = "Needs WAV (set song via mcsm flashback-panel music): " + t.getClass().getSimpleName();
                }
            } finally {
                loading = false;
            }
        });
    }

    /** Called once per UI frame from McsmPanel. Keeps music locked to Flashback's export-video clock. */
    public static void update(SidecarData.MusicConfig cfg, boolean paused, boolean exporting, double videoSec) {
        if (cfg == null || !enabled) {
            if (!loadedPath.isEmpty() || clip != null) stopAndUnload();
            return;
        }
        ensureLoaded(cfg.playablePath());
        synchronized (MusicPlayer.class) {
            if (clip == null || !clip.isOpen()) return;
            long now = System.nanoTime();
            if (!enabled || paused || exporting) {
                if (clip.isRunning()) clip.stop();
                lastVideoSec = videoSec;
                lastProgressNanos = now;
                return;
            }
            if (cfg.until != null && videoSec >= cfg.until) {
                if (clip.isRunning()) clip.stop();
                return;
            }
            double songSec = (videoSec - cfg.start) + cfg.offset;
            if (songSec < 0.0 || (clipDurationSec > 0.0 && songSec >= clipDurationSec - 0.05)) {
                if (clip.isRunning()) clip.stop();
                lastVideoSec = videoSec;
                lastProgressNanos = now;
                return;
            }

            // Detect user scrub/jump vs normal forward playback vs chunk-load stall
            double dv = lastVideoSec >= 0.0 ? (videoSec - lastVideoSec) : 0.0;
            boolean jumped = lastVideoSec >= 0.0 && (dv < -0.05 || dv > 0.60);
            if (Math.abs(dv) > 0.001) {
                lastProgressNanos = now;
            }
            lastVideoSec = videoSec;

            // If Flashback stalls while loading a chunk (> 0.4s without tick advance), pause smoothly
            if (clip.isRunning() && now - lastProgressNanos > 400_000_000L) {
                clip.stop();
                return;
            }

            applyGain(getVolume(cfg));
            long targetUs = Math.max(0L, Math.min(clip.getMicrosecondLength() - 1000L, (long) (songSec * 1_000_000.0)));
            long curUs = clip.getMicrosecondPosition();
            long driftUs = Math.abs(targetUs - curUs);

            if (!clip.isRunning()) {
                // Only start once playback is actively advancing (or immediately on start/jump)
                clip.setMicrosecondPosition(targetUs);
                clip.start();
                lastSeekNanos = now;
            } else if (jumped || (driftUs > 500_000L && now - lastSeekNanos > 800_000_000L)) {
                // Windows DirectSound glitches if seeking while running: stop -> flush -> seek -> start
                clip.stop();
                clip.flush();
                clip.setMicrosecondPosition(targetUs);
                clip.start();
                lastSeekNanos = now;
            }
        }
    }

    /**
     * Plays a pre-rendered MCSM {@code timeline_file} WAV (which already has offset, volume, EQ,
     * fades &amp; ducks baked in) locked to Flashback's exact post-timelapse {@code videoSec} clock so
     * you hear 100% what your exported MP4 will sound like straight through every timelapse!
     */
    public static void updateRealTimePreview(String wavPath, double songStartVideoSec,
                                             boolean paused, boolean exporting, double videoSec) {
        if (wavPath == null || wavPath.isEmpty() || exporting) {
            if (clip != null && clip.isRunning()) pauseClip();
            return;
        }
        enabled = true;
        ensureLoaded(wavPath);
        synchronized (MusicPlayer.class) {
            if (clip == null || !clip.isOpen()) return;
            long now = System.nanoTime();
            if (paused) {
                if (clip.isRunning()) clip.stop();
                lastVideoSec = videoSec;
                lastProgressNanos = now;
                return;
            }
            double songSec = videoSec - songStartVideoSec;
            if (songSec < 0.0 || (clipDurationSec > 0.0 && songSec >= clipDurationSec - 0.05)) {
                if (clip.isRunning()) clip.stop();
                lastVideoSec = videoSec;
                lastProgressNanos = now;
                return;
            }
            double dv = lastVideoSec >= 0.0 ? (videoSec - lastVideoSec) : 0.0;
            boolean jumped = lastVideoSec >= 0.0 && (dv < -0.05 || dv > 0.65);
            if (Math.abs(dv) > 0.001) {
                lastProgressNanos = now;
            }
            lastVideoSec = videoSec;
            if (clip.isRunning() && now - lastProgressNanos > 450_000_000L) {
                clip.stop();
                return;
            }
            applyGain(1.0f); // timeline_file already has exact MCSM volume, EQ, fades & ducks baked in!
            long targetUs = Math.max(0L, Math.min(clip.getMicrosecondLength() - 1000L, (long) (songSec * 1_000_000.0)));
            long curUs = clip.getMicrosecondPosition();
            long driftUs = Math.abs(targetUs - curUs);
            if (!clip.isRunning()) {
                clip.setMicrosecondPosition(targetUs);
                clip.start();
                lastSeekNanos = now;
            } else if (jumped || (driftUs > 450_000L && now - lastSeekNanos > 750_000_000L)) {
                clip.stop();
                clip.flush();
                clip.setMicrosecondPosition(targetUs);
                clip.start();
                lastSeekNanos = now;
            }
        }
    }
}
