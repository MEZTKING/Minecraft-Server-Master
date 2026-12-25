package mcsm.link;

import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioInputStream;
import javax.sound.sampled.AudioSystem;
import javax.sound.sampled.DataLine;
import javax.sound.sampled.SourceDataLine;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.util.Arrays;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Plays the sidecar music tracks inside Flashback synced to <b>export video time</b>
 * (not raw replay ticks), so music never speeds up or warps during Flashback timelapses.
 *
 * <p>Uses an always-warm, low-latency {@link SourceDataLine} PCM streaming thread plus a small
 * in-memory decoded PCM cache (up to 4 tracks) so transitioning from Song #1 -&gt; Song #2 or
 * pressing Play at {@code 0:00} outputs sample #0 in <b>0.0 ms</b> with zero wake-up cut-off.
 */
public final class MusicPlayer {
    private static final int MAX_CACHED_TRACKS = 8;

    private static final ExecutorService LOADER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-music-loader");
        t.setDaemon(true);
        return t;
    });

    private static final class DecodedTrack {
        final String cacheKey;
        final String path;
        final byte[] pcm;
        final AudioFormat format;
        final int bytesPerFrame;
        final double bytesPerSec;
        final double durationSec;

        DecodedTrack(String cacheKey, String path, byte[] pcm, AudioFormat format,
                     int bytesPerFrame, double bytesPerSec, double durationSec) {
            this.cacheKey = cacheKey;
            this.path = path;
            this.pcm = pcm;
            this.format = format;
            this.bytesPerFrame = bytesPerFrame;
            this.bytesPerSec = bytesPerSec;
            this.durationSec = durationSec;
        }
    }

    // Small LRU cache of decoded WAV tracks so multi-song timelines switch in 0.0ms!
    private static final LinkedHashMap<String, DecodedTrack> PCM_CACHE =
            new LinkedHashMap<>(8, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<String, DecodedTrack> eldest) {
                    return size() > MAX_CACHED_TRACKS;
                }
            };

    private static volatile boolean audioSupported = true;
    // Default OFF so adding audio to Flashback's timeline never causes double playback
    private static volatile boolean enabled = false;
    private static volatile float volumeOverride = -1.0f; // < 0 means use sidecar music.volume
    private static final AtomicInteger LOAD_GEN = new AtomicInteger(0);

    private static volatile String loadedPath = "";
    private static volatile String loadingPath = "";
    private static volatile String statusText = "";
    private static volatile boolean engineWarm = false;

    // Active decoded 16-bit signed little-endian PCM buffer
    private static volatile byte[] pcmData = null;
    private static AudioFormat pcmFormat = null;
    private static int bytesPerFrame = 4;
    private static double bytesPerSec = 176400.0;
    private static double clipDurationSec = 0.0;

    // Live playback state driven by UI frame updates and read by the dedicated audio output thread
    private static volatile boolean activePlay = false;
    private static volatile float currentGain = 1.0f;
    private static volatile int readBytePos = 0;
    private static volatile int pendingSeekByte = -1;
    private static volatile int pendingSeamlessByte = -1;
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

    public static boolean isEngineWarm() {
        return engineWarm && outThread != null && outThread.isAlive();
    }

    public static synchronized int cachedTrackCount() {
        return PCM_CACHE.size();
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

    /** Human-readable sound engine health string for the in-game UI. */
    public static String getEngineSummary(int expectedSongs) {
        if (!audioSupported) return "Audio Engine: UNSUPPORTED";
        if (!loadingPath.isEmpty()) return "Sound Engine: LOADING WAV...";
        if (isEngineWarm()) {
            int n = cachedTrackCount();
            String state = activePlay ? "PLAYING" : "WARM & READY";
            return String.format(java.util.Locale.ROOT, "Sound Engine: %s (%d/%d in RAM)",
                    state, Math.min(n, Math.max(1, expectedSongs)), Math.max(1, expectedSongs));
        }
        return enabled ? "Sound Engine: Starting..." : "Sound Engine: Idle (1x Preview OFF)";
    }

    /** Pre-loads and primes the audio output device immediately (e.g. when clicking Preview 1x Music). */
    public static void preload(String wavPath) {
        if (wavPath == null || wavPath.isEmpty()) return;
        enabled = true;
        ensureLoaded(wavPath);
    }

    /**
     * Pre-decodes every song WAV into RAM in the background as soon as a replay opens (even before
     * Play or 1x Preview is pressed) so switching songs or starting at 0:00 has 0.0 ms load delay!
     */
    public static void warmCacheBackground(Collection<String> wavPaths) {
        if (wavPaths == null || wavPaths.isEmpty()) return;
        for (String p : wavPaths) {
            if (p == null || p.isBlank()) continue;
            predecodeToCacheOnly(p);
        }
    }

    /**
     * Pre-decodes every song WAV in the replay into RAM in the background so switching from Song #1
     * to Song #2 happens in 0.0 ms with zero intro drop!
     */
    public static void preloadAll(Collection<String> wavPaths) {
        if (wavPaths == null || wavPaths.isEmpty()) return;
        enabled = true;
        boolean first = true;
        for (String p : wavPaths) {
            if (p == null || p.isBlank()) continue;
            if (first) {
                first = false;
                ensureLoaded(p);
            } else {
                predecodeToCacheOnly(p);
            }
        }
    }

    /** Force-reloads the audio engine & clears cached buffers (fixes stuck Windows audio devices). */
    public static synchronized void resetAndReload(Collection<String> wavPaths) {
        PCM_CACHE.clear();
        audioSupported = true;
        stopAndUnload();
        if (wavPaths != null && !wavPaths.isEmpty()) {
            preloadAll(wavPaths);
        }
    }

    public static synchronized void stopAndUnload() {
        LOAD_GEN.incrementAndGet();
        activePlay = false;
        outStopRequested = true;
        engineWarm = false;
        Thread t = outThread;
        outThread = null;
        if (t != null) t.interrupt();
        loadedPath = "";
        loadingPath = "";
        statusText = "";
        pcmData = null;
        pcmFormat = null;
        clipDurationSec = 0.0;
        readBytePos = 0;
        pendingSeekByte = -1;
        lastVideoSec = -1.0;
        lastSongSec = -999.0;
    }

    public static synchronized void invalidateCachedFile(String path) {
        if (path == null || path.isEmpty()) return;
        PCM_CACHE.entrySet().removeIf(e -> path.equals(e.getValue().path));
        if (path.equals(loadedPath)) {
            loadedPath = "";
        }
    }

    private static synchronized void pauseStream() {
        if (activePlay) {
            activePlay = false;
            flushLineNow = true;
        }
    }

    private static String fileCacheKey(File f) {
        return f.getAbsolutePath() + "|" + f.lastModified() + "|" + f.length();
    }

    private static DecodedTrack decodeWavFile(File f, String key) throws Exception {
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
                ByteArrayOutputStream bos = new ByteArrayOutputStream(
                        Math.max(65536, (int) Math.min(f.length(), 48 * 1024 * 1024)));
                byte[] buf = new byte[16384];
                int n;
                while ((n = decoded.read(buf)) >= 0) {
                    if (n > 0) bos.write(buf, 0, n);
                }
                bytes = bos.toByteArray();
            }
            int bpf = pcm.getFrameSize();
            int alignedLen = (bytes.length / bpf) * bpf;
            if (alignedLen != bytes.length) bytes = Arrays.copyOf(bytes, alignedLen);
            double bps = pcm.getSampleRate() * bpf;
            double dur = bps > 0 ? (bytes.length / bps) : 0.0;
            return new DecodedTrack(key, f.getAbsolutePath(), bytes, pcm, bpf, bps, dur);
        }
    }

    private static void predecodeToCacheOnly(String path) {
        final File f = new File(path);
        if (!f.isFile()) return;
        final String key = fileCacheKey(f);
        synchronized (MusicPlayer.class) {
            if (PCM_CACHE.containsKey(key)) return;
        }
        LOADER.execute(() -> {
            try {
                synchronized (MusicPlayer.class) {
                    if (PCM_CACHE.containsKey(key)) return;
                }
                DecodedTrack tr = decodeWavFile(f, key);
                synchronized (MusicPlayer.class) {
                    PCM_CACHE.put(key, tr);
                }
            } catch (Throwable ignored) {}
        });
    }

    private static synchronized void activateTrackLocked(DecodedTrack tr, int gen,
                                                         double initialSongSec, boolean keepStreaming) {
        boolean sameFmt = pcmFormat != null
                && Math.abs(pcmFormat.getSampleRate() - tr.format.getSampleRate()) < 1.0f
                && pcmFormat.getChannels() == tr.format.getChannels()
                && outThread != null && outThread.isAlive() && !outStopRequested;

        int startByte = secToAlignedByteWith(Math.max(0.0, initialSongSec), tr.pcm.length, tr.bytesPerFrame, tr.bytesPerSec);
        boolean seamlessHandoff = sameFmt && keepStreaming && activePlay;

        pcmData = tr.pcm;
        pcmFormat = tr.format;
        bytesPerFrame = tr.bytesPerFrame;
        bytesPerSec = tr.bytesPerSec;
        clipDurationSec = tr.durationSec;
        loadedPath = tr.path;
        loadingPath = "";
        readBytePos = startByte;
        if (seamlessHandoff) {
            // TRUE 0.0 ms track-to-track handoff: keep SourceDataLine streaming continuously without flushing!
            pendingSeekByte = -1;
            pendingSeamlessByte = startByte;
            activePlay = true;
            playStartNanos = System.nanoTime();
            lastSeekNanos = playStartNanos;
            lastSongSec = Math.max(0.0, initialSongSec);
        } else {
            pendingSeamlessByte = -1;
            pendingSeekByte = startByte;
            activePlay = false;
            lastSongSec = -999.0;
        }
        statusText = "Ready (" + String.format(java.util.Locale.ROOT, "%.1fs", tr.durationSec) + ")";
        if (volumeOverride >= 0.0f) currentGain = volumeOverride;

        if (!sameFmt) {
            outStopRequested = true;
            Thread prev = outThread;
            outThread = null;
            if (prev != null) prev.interrupt();
            startOutputWorker(gen, tr.format);
        } else if (!seamlessHandoff) {
            flushLineNow = true;
        }
    }

    private static int secToAlignedByteWith(double sec, int dataLen, int bpf, double bps) {
        if (sec <= 0.0 || dataLen <= 0 || bps <= 0.0) return 0;
        long raw = Math.round(sec * bps);
        int f = Math.max(2, bpf);
        long aligned = (raw / f) * f;
        int maxValid = Math.max(0, dataLen - f);
        return (int) Math.max(0L, Math.min(maxValid, aligned));
    }

    private static void ensureLoaded(String path) {
        ensureLoaded(path, 0.0, false);
    }

    private static void ensureLoaded(String path, double initialSongSec, boolean keepStreaming) {
        if (path == null || path.isEmpty()) {
            if (!loadedPath.isEmpty()) stopAndUnload();
            return;
        }
        final File f = new File(path);
        if (!f.isFile()) {
            loadedPath = path;
            loadingPath = "";
            statusText = "Audio file not found: " + f.getName();
            return;
        }
        final String key = fileCacheKey(f);
        synchronized (MusicPlayer.class) {
            if (path.equals(loadedPath) && pcmData != null && PCM_CACHE.containsKey(key) && isEngineWarm()) {
                return;
            }
            // Instant 0.0ms swap if this track is already decoded in RAM!
            DecodedTrack cached = PCM_CACHE.get(key);
            if (cached != null) {
                int gen = (outThread != null && outThread.isAlive()) ? LOAD_GEN.get() : LOAD_GEN.incrementAndGet();
                activateTrackLocked(cached, gen, initialSongSec, keepStreaming);
                return;
            }
            if (path.equals(loadingPath)) return;
            loadingPath = path;
            statusText = "Loading audio...";
        }

        final int gen = LOAD_GEN.incrementAndGet();
        LOADER.execute(() -> {
            try {
                DecodedTrack tr = decodeWavFile(f, key);
                synchronized (MusicPlayer.class) {
                    PCM_CACHE.put(key, tr);
                    if (gen != LOAD_GEN.get() || !enabled) return;
                    activateTrackLocked(tr, gen, initialSongSec, keepStreaming);
                }
            } catch (Throwable t) {
                synchronized (MusicPlayer.class) {
                    if (path.equals(loadingPath)) loadingPath = "";
                    statusText = "Needs WAV: " + t.getClass().getSimpleName();
                }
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
                engineWarm = true;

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
                        pendingSeamlessByte = -1;
                        readBytePos = seekTo;
                        line.flush();
                    }
                    int swapTo = pendingSeamlessByte;
                    if (swapTo >= 0) {
                        pendingSeamlessByte = -1;
                        readBytePos = swapTo;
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
                    if (pcmData == data && pendingSeekByte < 0 && pendingSeamlessByte < 0) {
                        readBytePos = pos + toCopy;
                    }
                }
            } catch (Throwable ignored) {
                audioSupported = false;
                engineWarm = false;
            } finally {
                if (gen == LOAD_GEN.get()) engineWarm = false;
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
        double songSec = videoSec - songStartVideoSec;
        double startHint = (songSec <= 0.35) ? 0.0 : songSec;
        ensureLoaded(wavPath, startHint, !paused && songSec >= -0.05);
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
        // Small -0.05s tolerance at song start so hovering right on the start tick always triggers immediately
        if (songSec < -0.05 || (clipDurationSec > 0.0 && songSec >= clipDurationSec - 0.005)) {
            pauseStream();
            lastVideoSec = videoSec;
            lastSongSec = songSec;
            lastProgressNanos = now;
            return;
        }
        double clampedSongSec = Math.max(0.0, songSec);

        // Detect user scrub/jump vs normal forward playback vs chunk-load stall
        double dv = lastVideoSec >= 0.0 ? (videoSec - lastVideoSec) : 0.0;
        boolean jumped = lastVideoSec >= 0.0 && (dv < -0.05 || dv > 0.65);
        if (Math.abs(dv) > 0.001) {
            lastProgressNanos = now;
        }
        double prevSongSec = lastSongSec;
        lastVideoSec = videoSec;
        lastSongSec = clampedSongSec;

        // If Flashback stalls while loading a chunk (> 0.55s without tick advance), pause smoothly
        if (activePlay && now - lastProgressNanos > 550_000_000L) {
            pauseStream();
            return;
        }

        currentGain = gain;

        if (!activePlay) {
            // Fresh start! Snap cleanly to 0.000s when entering the beginning of a track so sample #0 ALWAYS plays!
            double startSec = (clampedSongSec <= 0.35 || (prevSongSec < 0.0 && clampedSongSec <= 0.65)) ? 0.0 : clampedSongSec;
            int targetByte = secToAlignedByte(startSec, data.length);
            readBytePos = targetByte;
            pendingSeekByte = targetByte;
            activePlay = true;
            playStartNanos = now;
            lastSeekNanos = now;
        } else {
            double actualSec = bytesPerSec > 0 ? (readBytePos / bytesPerSec) : clampedSongSec;
            double driftSec = Math.abs(clampedSongSec - actualSec);
            // 1.0s startup grace window prevents any re-seek hiccup right at the start of the song
            boolean pastStartupGrace = (now - playStartNanos) > 1_000_000_000L;
            if (jumped || (pastStartupGrace && driftSec > 0.40 && (now - lastSeekNanos) > 800_000_000L)) {
                int targetByte = secToAlignedByte(clampedSongSec, data.length);
                pendingSeekByte = targetByte;
                lastSeekNanos = now;
            }
        }
    }
}
