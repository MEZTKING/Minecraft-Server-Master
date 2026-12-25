package mcsm.link;

import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioInputStream;
import javax.sound.sampled.AudioSystem;
import javax.sound.sampled.DataLine;
import javax.sound.sampled.SourceDataLine;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Plays the sidecar music track inside Flashback synced to <b>export video time</b>
 * (not raw replay ticks), so music never speeds up or warps during Flashback timelapses.
 *
 * <p>Uses an always-warm, low-latency {@link SourceDataLine} PCM streaming thread that feeds
 * silence whenever paused or before song start, so hitting Play at the start of a song outputs
 * sample #0 immediately with <b>zero Windows DirectSound wake-up cut-off</b>.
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
    private static final AtomicInteger LOAD_GEN = new AtomicInteger(0);

    private static volatile String loadedPath = "";
    private static volatile String statusText = "";
    private static volatile boolean loading = false;

    // Decoded 16-bit signed little-endian PCM buffer for instant, zero-glitch seeking & 0ms start
    private static byte[] pcmData = null;
    private static AudioFormat pcmFormat = null;
    private static int bytesPerFrame = 4;
    private static double bytesPerSec = 176400.0;
    private static double clipDurationSec = 0.0;

    // Live playback state driven by UI frame updates and read by the dedicated audio output thread
    private static volatile boolean activePlay = false;
    private static volatile float currentGain = 1.0f;
    private static volatile int readBytePos = 0;
    private static volatile int pendingSeekByte = -1;
    private static volatile boolean flushLineNow = false;

    // Sync tracking (accessed under MusicPlayer.class lock)
    private static long lastSeekNanos = 0L;
    private static long playStartNanos = 0L;
    private static double lastVideoSec = -1.0;
    private static double lastSongSec = -999.0;
    private static long lastProgressNanos = 0L;

    // Always-warm audio output worker while a track is loaded
    private static volatile Thread outThread = null;
    private static volatile boolean outStopRequested = false;

    private MusicPlayer() {}

    public static boolean isAudioSupported() {
        return audioSupported;
    }

    public static boolean isEnabled() {
        return enabled;
    }

    public static void setEnabled(boolean on) {
        enabled = on;
        if (!on) pauseStream();
    }

    public static float getVolume(SidecarData.MusicConfig cfg) {
        if (volumeOverride >= 0.0f) return volumeOverride;
        return cfg == null ? 1.0f : (float) Math.max(0.0, Math.min(2.0, cfg.volume));
    }

    public static void setVolume(float v) {
        volumeOverride = Math.max(0.0f, Math.min(2.0f, v));
        currentGain = volumeOverride;
    }

    public static String getStatusText() {
        return statusText;
    }

    /** Pre-loads and primes the audio output device immediately (e.g. when clicking Preview 1x Music). */
    public static void preload(String wavPath) {
        if (wavPath == null || wavPath.isEmpty()) return;
        enabled = true;
        ensureLoaded(wavPath);
    }

    public static synchronized void stopAndUnload() {
        LOAD_GEN.incrementAndGet();
        activePlay = false;
        outStopRequested = true;
        Thread t = outThread;
        outThread = null;
        if (t != null) t.interrupt();
        loadedPath = "";
        statusText = "";
        pcmData = null;
        pcmFormat = null;
        clipDurationSec = 0.0;
        readBytePos = 0;
        pendingSeekByte = -1;
        lastVideoSec = -1.0;
        lastSongSec = -999.0;
    }

    private static synchronized void pauseStream() {
        if (activePlay) {
            activePlay = false;
            flushLineNow = true;
        }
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
            try (AudioInputStream raw = AudioSystem.getAudioInputStream(f)) {
                AudioFormat base = raw.getFormat();
                int ch = Math.max(1, Math.min(2, base.getChannels()));
                float sr = base.getSampleRate() > 0 ? base.getSampleRate() : 44100.0f;
                AudioFormat pcm = new AudioFormat(
                        AudioFormat.Encoding.PCM_SIGNED,
                        sr,
                        16,
                        ch,
                        ch * 2,
                        sr,
                        false
                );
                byte[] bytes;
                try (AudioInputStream decoded = AudioSystem.getAudioInputStream(pcm, raw)) {
                    ByteArrayOutputStream bos = new ByteArrayOutputStream(Math.max(65536, (int) Math.min(f.length(), 48 * 1024 * 1024)));
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = decoded.read(buf)) >= 0) {
                        if (gen != LOAD_GEN.get()) return;
                        if (n > 0) bos.write(buf, 0, n);
                    }
                    bytes = bos.toByteArray();
                }
                int bpf = pcm.getFrameSize();
                int alignedLen = (bytes.length / bpf) * bpf;
                if (alignedLen != bytes.length) bytes = Arrays.copyOf(bytes, alignedLen);
                double bps = pcm.getSampleRate() * bpf;
                double dur = bps > 0 ? (bytes.length / bps) : 0.0;

                synchronized (MusicPlayer.class) {
                    if (gen != LOAD_GEN.get() || !enabled) return;
                    // Stop any previous output thread cleanly before replacing format/buffer
                    outStopRequested = true;
                    Thread prev = outThread;
                    outThread = null;
                    if (prev != null) prev.interrupt();

                    pcmData = bytes;
                    pcmFormat = pcm;
                    bytesPerFrame = bpf;
                    bytesPerSec = bps;
                    clipDurationSec = dur;
                    readBytePos = 0;
                    pendingSeekByte = -1;
                    activePlay = false;
                    statusText = "Ready (" + String.format("%.1fs", dur) + ")";
                    if (volumeOverride >= 0.0f) currentGain = volumeOverride;
                    startOutputWorker(gen, pcm);
                }
            } catch (Throwable t) {
                synchronized (MusicPlayer.class) {
                    statusText = "Needs WAV (set song via mcsm flashback-panel music): " + t.getClass().getSimpleName();
                }
            } finally {
                loading = false;
            }
        });
    }

    /**
     * Keeps a low-latency {@link SourceDataLine} continuously open and primed with silence while paused
     * so the instant playback enters the song, sample #0 hits the speakers with 0ms cut-off.
     */
    private static void startOutputWorker(final int gen, final AudioFormat fmt) {
        outStopRequested = false;
        Thread t = new Thread(() -> {
            SourceDataLine line = null;
            try {
                DataLine.Info info = new DataLine.Info(SourceDataLine.class, fmt);
                line = (SourceDataLine) AudioSystem.getLine(info);
                int bpf = Math.max(2, fmt.getFrameSize());
                int sr = Math.max(8000, Math.round(fmt.getSampleRate()));
                // ~40ms hardware buffer, 10ms write chunks -> instant start & tight seek responsiveness!
                int chunkFrames = Math.max(128, sr / 100);
                int chunkBytes = chunkFrames * bpf;
                int bufBytes = chunkBytes * 4;
                line.open(fmt, bufBytes);
                line.start();

                byte[] silence = new byte[chunkBytes];
                byte[] outBuf = new byte[chunkBytes];

                while (!outStopRequested && gen == LOAD_GEN.get()) {
                    if (flushLineNow) {
                        flushLineNow = false;
                        line.flush();
                    }
                    int seekTo = pendingSeekByte;
                    if (seekTo >= 0) {
                        pendingSeekByte = -1;
                        readBytePos = seekTo;
                        line.flush();
                    }
                    byte[] data = pcmData;
                    if (!activePlay || data == null || data.length == 0) {
                        // Keep audio hardware warm and awake with zero-amplitude silence
                        line.write(silence, 0, silence.length);
                        continue;
                    }
                    int pos = readBytePos;
                    if (pos < 0) pos = 0;
                    if (pos >= data.length) {
                        line.write(silence, 0, silence.length);
                        continue;
                    }
                    int rem = data.length - pos;
                    int toCopy = Math.min(chunkBytes, rem);
                    toCopy = (toCopy / bpf) * bpf;
                    if (toCopy <= 0) {
                        line.write(silence, 0, silence.length);
                        continue;
                    }
                    float g = currentGain;
                    if (Math.abs(g - 1.0f) < 0.005f) {
                        line.write(data, pos, toCopy);
                    } else {
                        for (int i = 0; i < toCopy; i += 2) {
                            int lo = data[pos + i] & 0xFF;
                            int hi = data[pos + i + 1];
                            int sample = (hi << 8) | lo;
                            int scaled = Math.round(sample * g);
                            if (scaled > 32767) scaled = 32767;
                            else if (scaled < -32768) scaled = -32768;
                            outBuf[i] = (byte) (scaled & 0xFF);
                            outBuf[i + 1] = (byte) ((scaled >> 8) & 0xFF);
                        }
                        line.write(outBuf, 0, toCopy);
                    }
                    readBytePos = pos + toCopy;
                }
            } catch (Throwable ignored) {
                audioSupported = false;
            } finally {
                if (line != null) {
                    try { line.stop(); } catch (Throwable ignored) {}
                    try { line.flush(); } catch (Throwable ignored) {}
                    try { line.close(); } catch (Throwable ignored) {}
                }
            }
        }, "mcsm-music-out");
        t.setDaemon(true);
        t.setPriority(Thread.MAX_PRIORITY - 1);
        outThread = t;
        t.start();
    }

    private static int secToAlignedByte(double sec, int dataLen) {
        if (sec <= 0.0 || dataLen <= 0 || bytesPerSec <= 0.0) return 0;
        long raw = Math.round(sec * bytesPerSec);
        int bpf = Math.max(2, bytesPerFrame);
        long aligned = (raw / bpf) * bpf;
        int maxValid = Math.max(0, dataLen - bpf);
        return (int) Math.max(0L, Math.min(maxValid, aligned));
    }

    /** Called once per UI frame from McsmPanel. Keeps music locked to Flashback's export-video clock. */
    public static void update(SidecarData.MusicConfig cfg, boolean paused, boolean exporting, double videoSec) {
        if (cfg == null || !enabled) {
            if (!loadedPath.isEmpty() || pcmData != null) stopAndUnload();
            return;
        }
        ensureLoaded(cfg.playablePath());
        double songSec = (videoSec - cfg.start) + cfg.offset;
        boolean pastUntil = cfg.until != null && videoSec >= cfg.until;
        syncPlayback(paused || exporting || pastUntil, songSec, videoSec, getVolume(cfg));
    }

    /**
     * Plays a pre-rendered MCSM {@code timeline_file} WAV (which already has offset, volume, EQ,
     * fades &amp; ducks baked in) locked to Flashback's exact post-timelapse {@code videoSec} clock so
     * you hear 100% what your exported MP4 will sound like straight through every timelapse!
     */
    public static void updateRealTimePreview(String wavPath, double songStartVideoSec,
                                             boolean paused, boolean exporting, double videoSec) {
        if (wavPath == null || wavPath.isEmpty() || exporting) {
            pauseStream();
            return;
        }
        enabled = true;
        ensureLoaded(wavPath);
        double songSec = videoSec - songStartVideoSec;
        // timeline_file already has exact MCSM volume, EQ, fades & ducks baked in!
        syncPlayback(paused, songSec, videoSec, 1.0f);
    }

    private static synchronized void syncPlayback(boolean shouldPause, double songSec, double videoSec, float gain) {
        byte[] data = pcmData;
        if (data == null || data.length == 0 || !enabled) return;
        long now = System.nanoTime();
        if (shouldPause) {
            pauseStream();
            lastVideoSec = videoSec;
            lastSongSec = songSec;
            lastProgressNanos = now;
            return;
        }
        if (songSec < 0.0 || (clipDurationSec > 0.0 && songSec >= clipDurationSec - 0.04)) {
            pauseStream();
            lastVideoSec = videoSec;
            lastSongSec = songSec;
            lastProgressNanos = now;
            return;
        }

        // Detect user scrub/jump vs normal forward playback vs chunk-load stall
        double dv = lastVideoSec >= 0.0 ? (videoSec - lastVideoSec) : 0.0;
        boolean jumped = lastVideoSec >= 0.0 && (dv < -0.05 || dv > 0.65);
        if (Math.abs(dv) > 0.001) {
            lastProgressNanos = now;
        }
        double prevSongSec = lastSongSec;
        lastVideoSec = videoSec;
        lastSongSec = songSec;

        // If Flashback stalls while loading a chunk (> 0.45s without tick advance), pause smoothly
        if (activePlay && now - lastProgressNanos > 450_000_000L) {
            pauseStream();
            return;
        }

        currentGain = gain;

        if (!activePlay) {
            // Fresh start! If entering right at the beginning of the track (within 0.18s of 0.0 or
            // crossing from <0 into >=0), snap cleanly to 0.000s so the intro is NEVER clipped!
            double startSec = (songSec <= 0.18 || (prevSongSec < 0.0 && songSec <= 0.35)) ? 0.0 : songSec;
            int targetByte = secToAlignedByte(startSec, data.length);
            readBytePos = targetByte;
            pendingSeekByte = targetByte;
            activePlay = true;
            playStartNanos = now;
            lastSeekNanos = now;
        } else {
            double actualSec = bytesPerSec > 0 ? (readBytePos / bytesPerSec) : songSec;
            double driftSec = Math.abs(songSec - actualSec);
            // 1.0s startup grace window prevents any re-seek hiccup right at the start of the song
            boolean pastStartupGrace = (now - playStartNanos) > 1_000_000_000L;
            if (jumped || (pastStartupGrace && driftSec > 0.40 && (now - lastSeekNanos) > 800_000_000L)) {
                int targetByte = secToAlignedByte(songSec, data.length);
                pendingSeekByte = targetByte;
                lastSeekNanos = now;
            }
        }
    }
}
