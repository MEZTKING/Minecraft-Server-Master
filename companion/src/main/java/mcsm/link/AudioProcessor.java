package mcsm.link;

import javax.sound.sampled.AudioFileFormat;
import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioInputStream;
import javax.sound.sampled.AudioSystem;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Full pure-Java 16-bit PCM audio editing engine for Flashback's native AUDIO timeline track.
 *
 * <p>Supports: trim start (offset), trim end (clip length), loop, split at playhead, speed (0.5x-2.0x),
 * reverse, volume (0-250%), stereo pan, fade-in &amp; fade-out (smooth/linear/exp curves), volume ducking
 * zones, 3-band EQ (bass/mid/treble), muffled low-pass filter, stereo reverb, and peak normalization +
 * soft limiting. Output WAVs load straight onto Flashback's timeline (live waveform + baked into export).
 */
public final class AudioProcessor {
    private static final AtomicInteger SEQ = new AtomicInteger(1);

    private AudioProcessor() {}

    /**
     * Imports any audio file (MP3/WAV/OGG/FLAC/M4A/AAC/OPUS) directly inside Flashback:
     * converts to 16-bit PCM WAV via ffmpeg if needed, detects BPM &amp; first beat, and builds the beat grid.
     */
    public static SidecarData.MusicConfig importSongFile(Path chosenFile, Path audioDir) throws Exception {
        if (chosenFile == null || !Files.isRegularFile(chosenFile)) {
            throw new IOException("Song file not found");
        }
        Files.createDirectories(audioDir);
        Path wavPath = ensurePcmWav(chosenFile, audioDir);

        double durationSec = 0.0;
        double bpm = 120.0;
        double firstBeat = 0.0;
        double srcRmsDb = -16.0;
        double srcPeakDb = -1.0;
        try (AudioInputStream raw = AudioSystem.getAudioInputStream(wavPath.toFile())) {
            AudioFormat base = raw.getFormat();
            AudioFormat pcmFmt = new AudioFormat(AudioFormat.Encoding.PCM_SIGNED, base.getSampleRate(),
                    16, base.getChannels(), base.getChannels() * 2, base.getSampleRate(), false);
            try (AudioInputStream dec = AudioSystem.getAudioInputStream(pcmFmt, raw)) {
                byte[] bytes = dec.readAllBytes();
                int ch = Math.max(1, pcmFmt.getChannels());
                float sr = pcmFmt.getSampleRate();
                int frames = bytes.length / (ch * 2);
                durationSec = frames / (double) Math.max(1f, sr);
                double[] detected = detectTempoSimple(bytes, ch, sr);
                bpm = detected[0];
                firstBeat = detected[1];
                double[] ld = measurePcmRmsPeak(bytes, ch);
                srcRmsDb = ld[0];
                srcPeakDb = ld[1];
            }
        }

        SidecarData.MusicConfig cfg = new SidecarData.MusicConfig();
        cfg.file = chosenFile.toAbsolutePath().toString();
        cfg.wav = wavPath.toAbsolutePath().toString();
        cfg.timeline_file = cfg.wav;
        cfg.name = chosenFile.getFileName().toString();
        cfg.bpm = Math.round(bpm * 100.0) / 100.0;
        cfg.first_beat = Math.round(firstBeat * 1000.0) / 1000.0;
        cfg.beats_per_bar = 4;
        cfg.start = 0.0;
        cfg.offset = 0.0;
        cfg.duration = Math.round(durationSec * 1000.0) / 1000.0;
        // Start newly added songs at a comfortable montage level (~55% on perceptual bar = ~0.22 gain / -13 dB)
        // instead of ear-blasting full-scale 0 dBFS mastered loudness.
        cfg.volume = 0.22;
        cfg.measured_rms_db = srcRmsDb;
        cfg.measured_peak_db = srcPeakDb;
        cfg.added_at = java.time.Instant.now().truncatedTo(java.time.temporal.ChronoUnit.SECONDS).toString();
        rebuildBeats(cfg);
        return cfg;
    }

    public static void rebuildBeats(SidecarData.MusicConfig cfg) {
        cfg.normalizeFields();
        cfg.beats.clear();
        double bpm = Math.max(30.0, Math.min(300.0, cfg.bpm));
        double period = 60.0 / bpm;
        double dur = cfg.duration != null && cfg.duration > 0 ? cfg.duration : 300.0;
        int bpb = Math.max(1, cfg.beats_per_bar);
        int k = -(int) Math.floor(cfg.first_beat / period);
        while (cfg.beats.size() < 2000) {
            double songT = cfg.first_beat + k * period;
            if (songT > dur + 1e-6) break;
            double vidT = cfg.start + (songT - cfg.offset);
            if (songT >= -1e-6 && vidT >= cfg.start - 1e-6) {
                SidecarData.BeatItem b = new SidecarData.BeatItem();
                b.sec = Math.round(vidT * 1000.0) / 1000.0;
                b.tick = (int) Math.round(vidT * 20.0);
                b.beat = k;
                b.bar = Math.floorDiv(k, bpb) + 1;
                b.is_bar = Math.floorMod(k, bpb) == 0;
                cfg.beats.add(b);
            }
            k++;
        }
    }

    private static Path ensurePcmWav(Path src, Path audioDir) throws Exception {
        try (AudioInputStream test = AudioSystem.getAudioInputStream(src.toFile())) {
            AudioFormat f = test.getFormat();
            if (f.getEncoding() == AudioFormat.Encoding.PCM_SIGNED && f.getSampleSizeInBits() == 16) {
                return src.toAbsolutePath();
            }
        } catch (Throwable ignored) {}

        String ffmpeg = findFfmpeg();
        if (ffmpeg == null) {
            throw new IOException("ffmpeg not found on PATH (needed to convert MP3/OGG/FLAC; WAV works directly)");
        }
        String key = Integer.toHexString((src.toAbsolutePath() + "|" + Files.size(src)).hashCode());
        Path dst = audioDir.resolve("song-" + key + ".wav");
        if (!Files.isRegularFile(dst)) {
            Path part = audioDir.resolve("song-" + key + ".part.wav");
            Process p = new ProcessBuilder(ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", src.toAbsolutePath().toString(), "-ac", "2", "-ar", "44100", "-sample_fmt", "s16",
                    part.toAbsolutePath().toString()).redirectErrorStream(true).start();
            String err = new String(p.getInputStream().readAllBytes());
            int code = p.waitFor();
            if (code != 0 || !Files.isRegularFile(part)) {
                Files.deleteIfExists(part);
                throw new IOException("ffmpeg failed: " + err.trim());
            }
            Files.move(part, dst, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }
        return dst;
    }

    private static volatile String cachedFfmpeg;
    private static volatile boolean ffmpegChecked;

    static String findFfmpeg() {
        if (ffmpegChecked) return cachedFfmpeg;
        String home = System.getProperty("user.home", "");
        String[] candidates = {
                "ffmpeg",
                home + File.separator + "ffmpeg" + File.separator + "bin" + File.separator + "ffmpeg.exe",
                "C:\\ffmpeg\\bin\\ffmpeg.exe",
                "C:\\Program Files\\ffmpeg\\bin\\ffmpeg.exe"
        };
        for (String c : candidates) {
            try {
                if (c.equals("ffmpeg") || new File(c).isFile()) {
                    Process p = new ProcessBuilder(c, "-version").redirectErrorStream(true).start();
                    p.getInputStream().readAllBytes();
                    if (p.waitFor() == 0) {
                        cachedFfmpeg = c;
                        ffmpegChecked = true;
                        return c;
                    }
                }
            } catch (Throwable ignored) {}
        }
        ffmpegChecked = true;
        return null;
    }

    /** Lightweight onset-envelope + comb-filter BPM detector (same approach as mcsm.music). */
    private static double[] detectTempoSimple(byte[] pcm, int ch, float sr) {
        int hop = Math.max(1, (int) (sr * 0.023f)); // ~23ms frames
        int frameBytes = ch * 2;
        int totalFrames = pcm.length / frameBytes;
        int n = Math.min(totalFrames / hop, 6000); // first ~2.3 minutes
        if (n < 120) return new double[]{120.0, 0.0};

        double[] env = new double[n];
        double prevE = 0.0;
        for (int f = 0; f < n; f++) {
            double sum = 0.0;
            int base = f * hop;
            for (int i = 0; i < hop; i++) {
                int off = (base + i) * frameBytes;
                double s = readShort(pcm, off) / 32768.0;
                sum += s * s;
            }
            double e = Math.log10(sum / hop + 1e-10);
            env[f] = f == 0 ? 0.0 : Math.max(0.0, e - prevE);
            prevE = e;
        }

        double fps = sr / (double) hop;
        double bestBpm = 120.0, bestScore = -1.0;
        for (double bpm = 70.0; bpm <= 185.0; bpm += 1.0) {
            double lag = 60.0 * fps / bpm;
            int ilag = (int) Math.round(lag);
            double acc = 0.0;
            for (int i = 0; i + ilag < n; i++) acc += env[i] * env[i + ilag];
            double weight = Math.exp(-0.5 * Math.pow(Math.log(bpm / 120.0) / 0.45, 2));
            double sc = acc * weight;
            if (sc > bestScore) { bestScore = sc; bestBpm = bpm; }
        }
        double period = 60.0 * fps / bestBpm;
        double bestPhase = 0.0, bestPhaseScore = -1.0;
        for (int p = 0; p < (int) period; p++) {
            double acc = 0.0;
            int cnt = 0;
            for (double pos = p; pos < n - 1; pos += period) {
                acc += env[(int) pos];
                cnt++;
            }
            double sc = acc / Math.max(1, cnt);
            if (sc > bestPhaseScore) { bestPhaseScore = sc; bestPhase = p; }
        }
        return new double[]{bestBpm, bestPhase / fps};
    }

    public static boolean needsProcessing(SidecarData.MusicConfig m) {
        if (m == null) return false;
        m.normalizeFields();
        return Math.abs(m.volume - 1.0) > 0.005
                || Math.abs(m.pan) > 0.01
                || m.fade_in > 0.005
                || m.fade_out > 0.005
                || m.offset > 0.005
                || m.clip_length > 0.005
                || Math.abs(m.bass) > 0.05
                || Math.abs(m.mid) > 0.05
                || Math.abs(m.treble) > 0.05
                || Math.abs(m.speed - 1.0) > 0.005
                || m.reverse
                || m.loop
                || !"off".equals(m.muffle)
                || m.reverb > 0.005
                || m.normalize
                || m.smooth_dynamics
                || !m.ducks.isEmpty();
    }

    /** Renders the full edited clip WAV into {@code audioDir} and cleans up older single-clip mixes. */
    public static Path renderProcessedWav(SidecarData.MusicConfig m, Path audioDir, String replayUuid) throws Exception {
        return renderRange(m, audioDir, replayUuid, -1.0, -1.0, "mix", true);
    }

    /**
     * Splits the edited clip into two WAV files at {@code splitClipSec} seconds from the clip's start:
     * {@code [part1Path, part2Path]} (with a short anti-click micro-fade at the cut).
     */
    public static Path[] renderSplitWavs(SidecarData.MusicConfig m, Path audioDir, String replayUuid,
                                         double splitClipSec) throws Exception {
        if (splitClipSec <= 0.05) throw new IOException("Playhead is too close to the start of the clip to split");
        Path p1 = renderRange(m, audioDir, replayUuid, 0.0, splitClipSec, "splitA", false);
        Path p2 = renderRange(m, audioDir, replayUuid, splitClipSec, -1.0, "splitB", false);
        return new Path[]{p1, p2};
    }

    private static Path renderRange(SidecarData.MusicConfig m, Path audioDir, String replayUuid,
                                    double subStartSec, double subEndSec, String tag, boolean cleanupOld) throws Exception {
        m.normalizeFields();
        String srcPath = m.playablePath();
        if (srcPath == null || srcPath.isEmpty()) throw new IOException("No source WAV configured");
        File src = new File(srcPath);
        if (!src.isFile()) throw new IOException("Source audio not found: " + srcPath);

        if (subStartSec < 0 && subEndSec < 0 && !needsProcessing(m)) {
            return src.toPath();
        }

        byte[] rawBytes;
        AudioFormat pcmFmt;
        try (AudioInputStream raw = AudioSystem.getAudioInputStream(src)) {
            AudioFormat base = raw.getFormat();
            int outCh = Math.max(2, base.getChannels()); // stereo so pan & stereo reverb always work cleanly
            pcmFmt = new AudioFormat(
                    AudioFormat.Encoding.PCM_SIGNED,
                    base.getSampleRate(),
                    16,
                    base.getChannels(),
                    base.getChannels() * 2,
                    base.getSampleRate(),
                    false
            );
            try (AudioInputStream decoded = AudioSystem.getAudioInputStream(pcmFmt, raw)) {
                rawBytes = decoded.readAllBytes();
            }
            if (base.getChannels() == 1 && outCh == 2) {
                // Keep pcmFmt matching decoded channels; we'll upmix to stereo float array below
            }
        }

        int srcChannels = Math.max(1, pcmFmt.getChannels());
        float sampleRate = pcmFmt.getSampleRate();
        int srcFrameBytes = srcChannels * 2;
        int totalFrames = rawBytes.length / srcFrameBytes;

        int startFrame = Math.max(0, Math.min(totalFrames, (int) Math.round(Math.max(0.0, m.offset) * sampleRate)));
        int availFrames = totalFrames - startFrame;
        if (availFrames <= 0) throw new IOException("Skip Intro is past the end of the song");

        // Unpack source slice to stereo float[2][N]
        int baseLen = (m.clip_length > 0.01 && !m.loop)
                ? Math.min(availFrames, Math.max(1, (int) Math.round(m.clip_length * sampleRate * m.speed)))
                : availFrames;
        float[][] ch = new float[2][baseLen];
        for (int i = 0; i < baseLen; i++) {
            int off = (startFrame + i) * srcFrameBytes;
            float l = readShort(rawBytes, off) / 32768.0f;
            float r = srcChannels >= 2 ? (readShort(rawBytes, off + 2) / 32768.0f) : l;
            ch[0][i] = l;
            ch[1][i] = r;
        }

        // Reverse
        if (m.reverse) {
            for (int c = 0; c < 2; c++) {
                float[] b = ch[c];
                for (int i = 0, j = b.length - 1; i < j; i++, j--) {
                    float tmp = b[i]; b[i] = b[j]; b[j] = tmp;
                }
            }
        }

        // Speed (resampling 0.5x .. 2.0x)
        if (Math.abs(m.speed - 1.0) > 0.005) {
            double spd = Math.max(0.5, Math.min(2.0, m.speed));
            int newLen = Math.max(1, (int) Math.round(ch[0].length / spd));
            float[][] res = new float[2][newLen];
            for (int c = 0; c < 2; c++) {
                float[] in = ch[c], out = res[c];
                int maxIdx = in.length - 1;
                for (int i = 0; i < newLen; i++) {
                    double pos = i * spd;
                    int idx = Math.min(maxIdx, (int) pos);
                    int nxt = Math.min(maxIdx, idx + 1);
                    float frac = (float) (pos - idx);
                    out[i] = in[idx] * (1.0f - frac) + in[nxt] * frac;
                }
            }
            ch = res;
        }

        // Loop (repeat cleanly up to clip_length if set, else 2x)
        if (m.loop) {
            int targetFrames = m.clip_length > 0.01
                    ? Math.max(1, (int) Math.round(m.clip_length * sampleRate))
                    : ch[0].length * 2;
            float[][] looped = new float[2][targetFrames];
            int srcLen = ch[0].length;
            for (int c = 0; c < 2; c++) {
                float[] in = ch[c], out = looped[c];
                for (int i = 0; i < targetFrames; i++) out[i] = in[i % srcLen];
            }
            ch = looped;
        } else if (m.clip_length > 0.01) {
            int targetFrames = Math.min(ch[0].length, Math.max(1, (int) Math.round(m.clip_length * sampleRate)));
            if (targetFrames < ch[0].length) {
                float[][] trimmed = new float[2][targetFrames];
                System.arraycopy(ch[0], 0, trimmed[0], 0, targetFrames);
                System.arraycopy(ch[1], 0, trimmed[1], 0, targetFrames);
                ch = trimmed;
            }
        }

        int outFrames = ch[0].length;

        // 3-band EQ
        if (Math.abs(m.bass) > 0.05) {
            for (int c = 0; c < 2; c++) Biquad.lowShelf(sampleRate, 120.0, m.bass).process(ch[c]);
        }
        if (Math.abs(m.mid) > 0.05) {
            for (int c = 0; c < 2; c++) Biquad.peaking(sampleRate, 1000.0, 1.0, m.mid).process(ch[c]);
        }
        if (Math.abs(m.treble) > 0.05) {
            for (int c = 0; c < 2; c++) Biquad.highShelf(sampleRate, 4000.0, m.treble).process(ch[c]);
        }

        // Muffled / Underwater low-pass filter
        if ("light".equals(m.muffle)) {
            for (int c = 0; c < 2; c++) Biquad.lowPass(sampleRate, 2600.0, 0.707).process(ch[c]);
        } else if ("heavy".equals(m.muffle)) {
            for (int c = 0; c < 2; c++) {
                Biquad.lowPass(sampleRate, 850.0, 0.707).process(ch[c]);
                Biquad.lowPass(sampleRate, 850.0, 0.707).process(ch[c]);
            }
        }

        // Stereo Schroeder reverb
        if (m.reverb > 0.005) {
            applyStereoReverb(ch, sampleRate, (float) Math.min(1.0, m.reverb));
        }

        // Optional Smooth Dynamics (gentle 2.5:1 stereo-linked broadcast leveller: lifts quiet intros & tames huge drops)
        if (m.smooth_dynamics) {
            applySmoothDynamics(ch, sampleRate);
        }

        // Measure pre-volume source RMS & Peak dBFS so MCSM Desktop & In-Game Equaliser know true loudness
        {
            double sSum = 0.0;
            float sPk = 0.0001f;
            int step = Math.max(1, outFrames / 200000);
            long cnt = 0L;
            for (int c = 0; c < 2; c++) {
                float[] buf = ch[c];
                for (int i = 0; i < outFrames; i += step) {
                    float v = buf[i];
                    float a = Math.abs(v);
                    if (a > sPk) sPk = a;
                    sSum += (double) v * (double) v;
                    cnt++;
                }
            }
            if (cnt > 0) {
                double rms = Math.sqrt(sSum / cnt);
                m.measured_rms_db = Math.round(Math.max(-80.0, 20.0 * Math.log10(Math.max(rms, 1e-4))) * 10.0) / 10.0;
                m.measured_peak_db = Math.round(Math.max(-80.0, 20.0 * Math.log10(Math.max(sPk, 1e-4))) * 10.0) / 10.0;
            }
        }

        // Optional normalization
        float normGain = 1.0f;
        if (m.normalize) {
            float peak = 0.0001f;
            for (int c = 0; c < 2; c++) {
                float[] buf = ch[c];
                for (int i = 0; i < outFrames; i++) {
                    float a = Math.abs(buf[i]);
                    if (a > peak) peak = a;
                }
            }
            normGain = Math.min(4.0f, 0.92f / peak);
        }

        // Volume, stereo pan, fade-in/out curves, and ducking zones
        float baseGain = (float) Math.max(0.0, Math.min(3.0, m.volume)) * normGain;
        float pan = (float) Math.max(-1.0, Math.min(1.0, m.pan));
        float gainL = baseGain * (pan > 0 ? (1.0f - pan) : 1.0f);
        float gainR = baseGain * (pan < 0 ? (1.0f + pan) : 1.0f);

        int fadeInFrames = Math.min(outFrames, (int) Math.round(Math.max(0.0, m.fade_in) * sampleRate));
        int fadeOutFrames = Math.min(outFrames, (int) Math.round(Math.max(0.0, m.fade_out) * sampleRate));
        List<SidecarData.DuckRegion> ducks = m.ducks;
        boolean hasDucks = ducks != null && !ducks.isEmpty();

        for (int i = 0; i < outFrames; i++) {
            float env = 1.0f;
            if (fadeInFrames > 0 && i < fadeInFrames) {
                env *= fadeShape(i / (float) fadeInFrames, m.fade_curve);
            }
            if (fadeOutFrames > 0 && i >= outFrames - fadeOutFrames) {
                env *= fadeShape((outFrames - 1 - i) / (float) fadeOutFrames, m.fade_curve);
            }
            if (hasDucks) {
                double sec = i / (double) sampleRate;
                env *= duckGainAt(ducks, sec);
            }
            ch[0][i] = softLimit(ch[0][i] * gainL * env);
            ch[1][i] = softLimit(ch[1][i] * gainR * env);
        }

        // Optional sub-range extraction (used for Split at playhead)
        int sliceA = subStartSec >= 0 ? Math.max(0, Math.min(outFrames, (int) Math.round(subStartSec * sampleRate))) : 0;
        int sliceB = subEndSec >= 0 ? Math.max(sliceA, Math.min(outFrames, (int) Math.round(subEndSec * sampleRate))) : outFrames;
        int finalFrames = sliceB - sliceA;
        if (finalFrames <= 0) throw new IOException("Split point is outside the clip's duration");

        // Tiny 10ms anti-click micro-fade at split edge
        int clickFade = Math.min(finalFrames / 4, Math.max(1, (int) (sampleRate * 0.01f)));
        byte[] outBytes = new byte[finalFrames * 4];
        for (int i = 0; i < finalFrames; i++) {
            float edge = 1.0f;
            if (subStartSec > 0 && i < clickFade) edge *= i / (float) clickFade;
            if (subEndSec > 0 && i >= finalFrames - clickFade) edge *= (finalFrames - 1 - i) / (float) clickFade;
            int sL = Math.max(-32768, Math.min(32767, Math.round(ch[0][sliceA + i] * edge * 32767.0f)));
            int sR = Math.max(-32768, Math.min(32767, Math.round(ch[1][sliceA + i] * edge * 32767.0f)));
            int o = i * 4;
            outBytes[o] = (byte) (sL & 0xFF);
            outBytes[o + 1] = (byte) ((sL >> 8) & 0xFF);
            outBytes[o + 2] = (byte) (sR & 0xFF);
            outBytes[o + 3] = (byte) ((sR >> 8) & 0xFF);
        }

        AudioFormat stereoFmt = new AudioFormat(AudioFormat.Encoding.PCM_SIGNED, sampleRate, 16, 2, 4, sampleRate, false);
        Files.createDirectories(audioDir);
        String safeId = (replayUuid == null || replayUuid.isEmpty()) ? "replay" : replayUuid.replaceAll("[^a-zA-Z0-9_-]", "");
        String prefix = tag + "-" + safeId + "-";
        Path outPath = audioDir.resolve(prefix + SEQ.getAndIncrement() + ".wav");
        try (AudioInputStream ais = new AudioInputStream(new ByteArrayInputStream(outBytes), stereoFmt, finalFrames)) {
            AudioSystem.write(ais, AudioFileFormat.Type.WAVE, outPath.toFile());
        }

        if (cleanupOld) {
            // Keep the newest 16 mixes per clip so instant True Undo/Redo always finds previous WAVs on disk
            try (var stream = Files.list(audioDir)) {
                List<Path> matches = stream
                        .filter(p -> p.getFileName().toString().startsWith(prefix))
                        .sorted((a, b) -> {
                            try {
                                return Long.compare(Files.getLastModifiedTime(b).toMillis(), Files.getLastModifiedTime(a).toMillis());
                            } catch (IOException e) {
                                return 0;
                            }
                        })
                        .toList();
                for (int i = 16; i < matches.size(); i++) {
                    try { Files.deleteIfExists(matches.get(i)); } catch (IOException ignored) {}
                }
            } catch (IOException ignored) {}
        }

        return outPath;
    }

    private static short readShort(byte[] b, int off) {
        return (short) ((b[off + 1] << 8) | (b[off] & 0xFF));
    }

    private static float fadeShape(float t, String curve) {
        t = Math.max(0.0f, Math.min(1.0f, t));
        return switch (curve) {
            case "linear" -> t;
            case "exp" -> t * t * t;
            default -> 0.5f - 0.5f * (float) Math.cos(Math.PI * t);
        };
    }

    private static float duckGainAt(List<SidecarData.DuckRegion> ducks, double sec) {
        float g = 1.0f;
        for (SidecarData.DuckRegion d : ducks) {
            if (d.end_sec <= d.start_sec) continue;
            double ramp = Math.max(0.02, d.ramp_sec);
            double a0 = d.start_sec - ramp, b1 = d.end_sec + ramp;
            if (sec < a0 || sec > b1) continue;
            float target = (float) Math.max(0.0, Math.min(1.0, d.volume));
            float factor;
            if (sec < d.start_sec) {
                float p = (float) ((sec - a0) / ramp);
                factor = 1.0f - (1.0f - target) * (0.5f - 0.5f * (float) Math.cos(Math.PI * p));
            } else if (sec > d.end_sec) {
                float p = (float) ((b1 - sec) / ramp);
                factor = 1.0f - (1.0f - target) * (0.5f - 0.5f * (float) Math.cos(Math.PI * p));
            } else {
                factor = target;
            }
            if (factor < g) g = factor;
        }
        return g;
    }

    private static float softLimit(float v) {
        if (v > 0.92f) return 0.92f + 0.08f * (float) Math.tanh((v - 0.92f) / 0.08f);
        if (v < -0.92f) return -0.92f + 0.08f * (float) Math.tanh((v + 0.92f) / 0.08f);
        return v;
    }

    /** Lightweight stereo Schroeder comb+allpass reverb (gives lush room/hall space). */
    private static void applyStereoReverb(float[][] ch, float fs, float wet) {
        float scale = fs / 44100.0f;
        int[][] combDelays = {
                {(int) (1116 * scale), (int) (1188 * scale), (int) (1277 * scale), (int) (1356 * scale)},
                {(int) (1139 * scale), (int) (1211 * scale), (int) (1300 * scale), (int) (1379 * scale)}
        };
        float fb = 0.72f + 0.14f * wet;
        float damp = 0.25f;
        int n = ch[0].length;
        for (int c = 0; c < 2; c++) {
            float[] dry = ch[c];
            float[] acc = new float[n];
            for (int dLen : combDelays[c]) {
                int len = Math.max(8, dLen);
                float[] buf = new float[len];
                int idx = 0;
                float lp = 0f;
                for (int i = 0; i < n; i++) {
                    float y = buf[idx];
                    lp = y * (1f - damp) + lp * damp;
                    buf[idx] = dry[i] * 0.25f + lp * fb;
                    acc[i] += y;
                    if (++idx >= len) idx = 0;
                }
            }
            float dryMix = 1.0f - 0.35f * wet;
            float wetMix = 0.55f * wet;
            for (int i = 0; i < n; i++) {
                dry[i] = dry[i] * dryMix + acc[i] * wetMix;
            }
        }
    }

    /** Standard RBJ Audio EQ Cookbook biquad filter. */
    private static final class Biquad {
        private final double b0, b1, b2, a1, a2;

        private Biquad(double b0, double b1, double b2, double a0, double a1, double a2) {
            this.b0 = b0 / a0; this.b1 = b1 / a0; this.b2 = b2 / a0;
            this.a1 = a1 / a0; this.a2 = a2 / a0;
        }

        static Biquad lowShelf(double fs, double f0, double dbGain) {
            double A = Math.pow(10.0, dbGain / 40.0);
            double w0 = 2.0 * Math.PI * f0 / fs, cos = Math.cos(w0), sin = Math.sin(w0);
            double twoSqrtA = 2.0 * Math.sqrt(A) * (sin / Math.sqrt(2.0));
            return new Biquad(A * ((A + 1) - (A - 1) * cos + twoSqrtA), 2 * A * ((A - 1) - (A + 1) * cos),
                    A * ((A + 1) - (A - 1) * cos - twoSqrtA), (A + 1) + (A - 1) * cos + twoSqrtA,
                    -2 * ((A - 1) + (A + 1) * cos), (A + 1) + (A - 1) * cos - twoSqrtA);
        }

        static Biquad highShelf(double fs, double f0, double dbGain) {
            double A = Math.pow(10.0, dbGain / 40.0);
            double w0 = 2.0 * Math.PI * f0 / fs, cos = Math.cos(w0), sin = Math.sin(w0);
            double twoSqrtA = 2.0 * Math.sqrt(A) * (sin / Math.sqrt(2.0));
            return new Biquad(A * ((A + 1) + (A - 1) * cos + twoSqrtA), -2 * A * ((A - 1) + (A + 1) * cos),
                    A * ((A + 1) + (A - 1) * cos - twoSqrtA), (A + 1) - (A - 1) * cos + twoSqrtA,
                    2 * ((A - 1) - (A + 1) * cos), (A + 1) - (A - 1) * cos - twoSqrtA);
        }

        static Biquad peaking(double fs, double f0, double q, double dbGain) {
            double A = Math.pow(10.0, dbGain / 40.0);
            double w0 = 2.0 * Math.PI * f0 / fs, cos = Math.cos(w0), sin = Math.sin(w0);
            double alpha = sin / (2.0 * q);
            return new Biquad(1 + alpha * A, -2 * cos, 1 - alpha * A, 1 + alpha / A, -2 * cos, 1 - alpha / A);
        }

        static Biquad lowPass(double fs, double f0, double q) {
            double w0 = 2.0 * Math.PI * f0 / fs, cos = Math.cos(w0), sin = Math.sin(w0);
            double alpha = sin / (2.0 * q);
            return new Biquad((1 - cos) / 2.0, 1 - cos, (1 - cos) / 2.0, 1 + alpha, -2 * cos, 1 - alpha);
        }

        void process(float[] buf) {
            double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
            for (int i = 0; i < buf.length; i++) {
                double x0 = buf[i];
                double y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
                x2 = x1; x1 = x0; y2 = y1; y1 = y0;
                buf[i] = (float) y0;
            }
        }
    }

    // --- Live Loudness Metering & Equalisation --------------------------------------------------------

    public static final class LoudnessProfile {
        public final double srcRmsDb;
        public final double srcPeakDb;
        public final float[] envDb;      // source RMS dBFS every envStepSec seconds
        public final double envStepSec;
        public final double clipDurSec;

        public LoudnessProfile(double srcRmsDb, double srcPeakDb, float[] envDb, double envStepSec, double clipDurSec) {
            this.srcRmsDb = srcRmsDb;
            this.srcPeakDb = srcPeakDb;
            this.envDb = envDb;
            this.envStepSec = envStepSec;
            this.clipDurSec = clipDurSec;
        }
    }

    private static final Map<String, LoudnessProfile> LOUDNESS_CACHE = new ConcurrentHashMap<>();
    private static final Set<String> LOUDNESS_IN_FLIGHT = ConcurrentHashMap.newKeySet();
    private static final ExecutorService LOUDNESS_EXEC = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-loudness");
        t.setDaemon(true);
        return t;
    });

    private static double[] measurePcmRmsPeak(byte[] pcm, int ch) {
        int totalSamples = pcm.length / 2;
        if (totalSamples <= 0) return new double[]{-60.0, -60.0};
        int step = Math.max(1, totalSamples / 300000);
        double sumSq = 0.0;
        int peak = 0;
        long cnt = 0L;
        for (int i = 0; i < totalSamples; i += step) {
            int s = readShort(pcm, i * 2);
            int a = Math.abs(s);
            if (a > peak) peak = a;
            double f = s / 32768.0;
            sumSq += f * f;
            cnt++;
        }
        double rms = Math.sqrt(sumSq / Math.max(1L, cnt));
        double pk = peak / 32768.0;
        double rmsDb = Math.round(Math.max(-80.0, 20.0 * Math.log10(Math.max(rms, 1e-4))) * 10.0) / 10.0;
        double pkDb = Math.round(Math.max(-80.0, 20.0 * Math.log10(Math.max(pk, 1e-4))) * 10.0) / 10.0;
        return new double[]{rmsDb, pkDb};
    }

    /**
     * Non-blocking cached loudness & 100ms VU envelope analyzer for a song segment.
     * Returns immediately with cached profile, or schedules a fast background read on first call.
     */
    /** Synchronous loudness measurement (for background worker threads); shares cache with async meter. */
    public static LoudnessProfile measureLoudnessSync(SidecarData.MusicConfig m) {
        if (m == null) return null;
        String srcPath = m.playablePath();
        if (srcPath == null || srcPath.isBlank()) return null;
        long offQ = Math.round(Math.max(0.0, m.offset) * 10.0);
        long lenQ = Math.round(Math.max(0.0, m.clip_length) * 10.0);
        long spdQ = Math.round(Math.max(0.5, m.speed) * 20.0);
        String key = srcPath + "|" + offQ + "|" + lenQ + "|" + spdQ;
        LoudnessProfile cached = LOUDNESS_CACHE.get(key);
        if (cached != null) return cached;
        LoudnessProfile p = computeLoudnessProfile(Path.of(srcPath),
                Math.max(0.0, m.offset), Math.max(0.0, m.clip_length), Math.max(0.5, m.speed));
        if (p != null) {
            LOUDNESS_CACHE.put(key, p);
        }
        return p;
    }

    public static LoudnessProfile getOrMeasureLoudnessAsync(SidecarData.MusicConfig m) {
        if (m == null) return null;
        String srcPath = m.playablePath();
        if (srcPath == null || srcPath.isBlank()) return null;
        long offQ = Math.round(Math.max(0.0, m.offset) * 10.0);
        long lenQ = Math.round(Math.max(0.0, m.clip_length) * 10.0);
        long spdQ = Math.round(Math.max(0.5, m.speed) * 20.0);
        String key = srcPath + "|" + offQ + "|" + lenQ + "|" + spdQ;
        LoudnessProfile cached = LOUDNESS_CACHE.get(key);
        if (cached != null) return cached;
        if (LOUDNESS_IN_FLIGHT.add(key)) {
            final double fOff = Math.max(0.0, m.offset);
            final double fLen = Math.max(0.0, m.clip_length);
            final double fSpd = Math.max(0.5, m.speed);
            LOUDNESS_EXEC.submit(() -> {
                try {
                    LoudnessProfile p = computeLoudnessProfile(Path.of(srcPath), fOff, fLen, fSpd);
                    if (p != null) {
                        LOUDNESS_CACHE.put(key, p);
                        if (m.measured_rms_db == null) m.measured_rms_db = p.srcRmsDb;
                        if (m.measured_peak_db == null) m.measured_peak_db = p.srcPeakDb;
                    }
                } catch (Throwable ignored) {
                } finally {
                    LOUDNESS_IN_FLIGHT.remove(key);
                }
            });
        }
        return null;
    }

    private static LoudnessProfile computeLoudnessProfile(Path wavPath, double offsetSec, double clipLenSec, double speed) {
        if (wavPath == null || !Files.isRegularFile(wavPath)) return null;
        try (AudioInputStream raw = AudioSystem.getAudioInputStream(wavPath.toFile())) {
            AudioFormat base = raw.getFormat();
            AudioFormat pcmFmt = new AudioFormat(AudioFormat.Encoding.PCM_SIGNED, base.getSampleRate(),
                    16, base.getChannels(), base.getChannels() * 2, base.getSampleRate(), false);
            byte[] bytes;
            try (AudioInputStream dec = AudioSystem.getAudioInputStream(pcmFmt, raw)) {
                bytes = dec.readAllBytes();
            }
            int ch = Math.max(1, pcmFmt.getChannels());
            float sr = Math.max(1f, pcmFmt.getSampleRate());
            int frameBytes = ch * 2;
            int totalFrames = bytes.length / frameBytes;
            int startFrame = Math.max(0, Math.min(totalFrames, (int) Math.round(offsetSec * sr)));
            int avail = totalFrames - startFrame;
            if (avail <= 0) return null;
            int segFrames = clipLenSec > 0.05
                    ? Math.min(avail, Math.max(1, (int) Math.round(clipLenSec * sr * speed)))
                    : avail;

            double stepSec = 0.1; // 100ms bins for smooth live VU metering
            int binFrames = Math.max(1, (int) Math.round(stepSec * sr * speed));
            int nBins = Math.max(1, (segFrames + binFrames - 1) / binFrames);
            float[] envDb = new float[nBins];
            double totalSumSq = 0.0;
            long totalCnt = 0L;
            int globalPeak = 0;

            for (int b = 0; b < nBins; b++) {
                int f0 = startFrame + b * binFrames;
                int f1 = Math.min(startFrame + segFrames, f0 + binFrames);
                int stride = Math.max(1, (f1 - f0) / 160);
                double binSq = 0.0;
                int binCnt = 0;
                for (int f = f0; f < f1; f += stride) {
                    int off = f * frameBytes;
                    int sL = readShort(bytes, off);
                    int sR = ch >= 2 ? readShort(bytes, off + 2) : sL;
                    int a = Math.max(Math.abs(sL), Math.abs(sR));
                    if (a > globalPeak) globalPeak = a;
                    double l = sL / 32768.0, r = sR / 32768.0;
                    double e = 0.5 * (l * l + r * r);
                    binSq += e;
                    totalSumSq += e;
                    binCnt++;
                    totalCnt++;
                }
                double bRms = Math.sqrt(binSq / Math.max(1, binCnt));
                envDb[b] = (float) Math.max(-80.0, 20.0 * Math.log10(Math.max(bRms, 1e-4)));
            }
            double srcRms = Math.sqrt(totalSumSq / Math.max(1L, totalCnt));
            double srcPk = globalPeak / 32768.0;
            double srcRmsDb = Math.round(Math.max(-80.0, 20.0 * Math.log10(Math.max(srcRms, 1e-4))) * 10.0) / 10.0;
            double srcPkDb = Math.round(Math.max(-80.0, 20.0 * Math.log10(Math.max(srcPk, 1e-4))) * 10.0) / 10.0;
            double clipDur = segFrames / (sr * speed);
            return new LoudnessProfile(srcRmsDb, srcPkDb, envDb, stepSec, clipDur);
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * Computes live output loudness at {@code clipRelSec}, average output dBFS, and peak output dBFS
     * accounting for volume, peak normalize, fade-in/out, and ducking regions.
     */
    public static double[] effectiveLoudness(LoudnessProfile p, SidecarData.MusicConfig m, double clipRelSec) {
        if (p == null || m == null || m.volume <= 0.0005) {
            return new double[]{-80.0, -80.0, -80.0};
        }
        double normDb = 0.0;
        if (m.normalize && p.srcPeakDb > -60.0) {
            normDb = Math.min(12.0, (20.0 * Math.log10(0.92)) - p.srcPeakDb);
        }
        double gainDb = 20.0 * Math.log10(Math.max(1e-4, m.volume)) + normDb;
        double avgDb = Math.max(-80.0, Math.min(0.0, p.srcRmsDb + gainDb));
        double peakDb = Math.max(-80.0, Math.min(0.0, p.srcPeakDb + gainDb));

        double liveDb = -80.0;
        if (p.envDb != null && p.envDb.length > 0 && clipRelSec >= 0.0) {
            double t = m.loop && p.clipDurSec > 0.1 ? (clipRelSec % p.clipDurSec) : clipRelSec;
            int bin = (int) Math.floor(t / Math.max(0.01, p.envStepSec));
            if (bin >= 0 && bin < p.envDb.length) {
                float env = 1.0f;
                if (m.fade_in > 0.01 && clipRelSec < m.fade_in) {
                    env *= fadeShape((float) (clipRelSec / m.fade_in), m.fade_curve);
                }
                if (m.fade_out > 0.01 && p.clipDurSec > 0.1 && clipRelSec > p.clipDurSec - m.fade_out) {
                    env *= fadeShape((float) Math.max(0.0, (p.clipDurSec - clipRelSec) / m.fade_out), m.fade_curve);
                }
                if (m.ducks != null && !m.ducks.isEmpty()) {
                    env *= duckGainAt(m.ducks, clipRelSec);
                }
                double envDb = env <= 1e-4f ? -80.0 : (20.0 * Math.log10(env));
                liveDb = Math.max(-80.0, Math.min(0.0, p.envDb[bin] + gainDb + envDb));
            }
        }
        return new double[]{liveDb, avgDb, peakDb};
    }

    /**
     * Gentle stereo-linked broadcast dynamics leveller (2.5:1 ratio, 45ms attack / 320ms release,
     * silence gate at -48 dBFS). Smoothly lifts whisper-quiet intros (up to +7.5 dB) and tames sudden
     * loud spikes while preserving musical punch and zero background noise on silent passages.
     */
    private static void applySmoothDynamics(float[][] ch, float sampleRate) {
        int n = ch[0].length;
        if (n < 64) return;
        float sr = Math.max(8000f, sampleRate);
        double atkCoef = Math.exp(-1.0 / (0.045 * sr));
        double relCoef = Math.exp(-1.0 / (0.320 * sr));
        double gainSmoothCoef = Math.exp(-1.0 / (0.025 * sr));
        double envSq = 1e-6;
        double curGain = 1.0;

        float[] L = ch[0];
        float[] R = ch[1];
        for (int i = 0; i < n; i++) {
            double l = L[i];
            double r = R[i];
            double power = 0.5 * (l * l + r * r);
            double coef = power > envSq ? atkCoef : relCoef;
            envSq = coef * envSq + (1.0 - coef) * power;
            double rms = Math.sqrt(envSq);
            double db = 20.0 * Math.log10(Math.max(rms, 1e-5));

            double targetGainDb;
            if (db < -48.0) {
                // Below silence gate: fade gain smoothly back toward 0 dB so quiet tails stay clean
                targetGainDb = 0.0;
            } else {
                // Gentle 2.5:1 pull toward -18 dBFS (slope = 0.6) clamped to [-7.5 dB .. +7.5 dB]
                double diff = -18.0 - db;
                targetGainDb = Math.max(-7.5, Math.min(7.5, diff * 0.60));
            }
            double targetGain = Math.pow(10.0, targetGainDb / 20.0);
            curGain = gainSmoothCoef * curGain + (1.0 - gainSmoothCoef) * targetGain;
            L[i] = softLimit((float) (l * curGain));
            R[i] = softLimit((float) (r * curGain));
        }
    }

    /**
     * Automatically turns on {@code m.normalize} when a song is naturally so quiet that matching
     * {@code targetRmsDb} would otherwise exceed 100% volume (unlocking up to +12 dB of clean boost).
     */
    public static void enableAutoNormalizeIfNeeded(LoudnessProfile p, SidecarData.MusicConfig m, double targetRmsDb) {
        if (p == null || m == null) return;
        if (!m.normalize && (targetRmsDb - p.srcRmsDb) > 0.2 && p.srcPeakDb < -1.2) {
            m.normalize = true;
        }
    }

    /** Computes exact linear volume gain so output RMS hits {@code targetRmsDb} without clipping above -1 dBFS. */
    public static double recommendedGainForTarget(LoudnessProfile p, SidecarData.MusicConfig m, double targetRmsDb) {
        if (p == null) return 0.22;
        double normDb = 0.0;
        if (m != null && m.normalize && p.srcPeakDb > -60.0) {
            normDb = Math.min(12.0, (20.0 * Math.log10(0.92)) - p.srcPeakDb);
        }
        double baseRms = p.srcRmsDb + normDb;
        double basePeak = p.srcPeakDb + normDb;
        double neededDb = targetRmsDb - baseRms;
        if (basePeak + neededDb > -1.0) {
            neededDb = -1.0 - basePeak;
        }
        double gain = Math.pow(10.0, neededDb / 20.0);
        return Math.round(Math.max(0.01, Math.min(1.0, gain)) * 10000.0) / 10000.0;
    }

    /** A song clip to mux at pure 1.0x real-time speed onto an exported MP4 (immune to timelapses/speedups). */
    public static final class RealTimeTrack {
        public final Path wavPath;
        public final double delaySec;      // real output-video timestamp where this track begins (>= 0)
        public final double trimStartSec;  // real seconds to skip from start of wav if it began before export In

        public RealTimeTrack(Path wavPath, double delaySec, double trimStartSec) {
            this.wavPath = wavPath;
            this.delaySec = Math.max(0.0, delaySec);
            this.trimStartSec = Math.max(0.0, trimStartSec);
        }
    }

    /**
     * Losslessly muxes one or more already-processed 1.0x MCSM WAV tracks onto an exported Flashback MP4
     * using {@code -c:v copy} (zero video re-encoding) so music plays at untouched 1.0x pitch and tempo
     * straight through any number of timelapses or speed changes in the same video.
     *
     * @return {@code ""} on success, or an error description on failure.
     */
    /** Dynamic normalization filter chain for Minecraft Game SFX (ignores silence < -40 dB, lifts footsteps/jukebox, tames explosions). */
    private static String gameSfxFilterChain(float gameAudioVolume, boolean normalizeGameSfx) {
        float vol = Math.max(0.0f, Math.min(2.0f, gameAudioVolume));
        if (normalizeGameSfx) {
            return String.format(java.util.Locale.ROOT,
                    "[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                            + "highpass=f=35,dynaudnorm=f=200:g=15:p=0.72:m=5.0:r=0.5:t=0.01,volume=%.3f[ga];",
                    vol);
        }
        return String.format(java.util.Locale.ROOT,
                "[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,volume=%.3f[ga];",
                vol);
    }

    public static String muxRealTimeMusicOntoMp4(Path mp4Path, List<RealTimeTrack> tracks, float gameAudioVolume) {
        return muxRealTimeMusicOntoMp4(mp4Path, tracks, gameAudioVolume, true);
    }

    public static String muxRealTimeMusicOntoMp4(Path mp4Path, List<RealTimeTrack> tracks,
                                                 float gameAudioVolume, boolean normalizeGameSfx) {
        if (mp4Path == null || !Files.isRegularFile(mp4Path)) return "Exported MP4 not found";
        List<RealTimeTrack> valid = new java.util.ArrayList<>();
        if (tracks != null) {
            for (RealTimeTrack rt : tracks) {
                if (rt != null && rt.wavPath != null && Files.isRegularFile(rt.wavPath)) {
                    valid.add(rt);
                }
            }
        }
        if (valid.isEmpty()) return "";
        String ffmpeg = findFfmpeg();
        if (ffmpeg == null) return "ffmpeg not found for 1x timelapse-safe music mux";

        // Check if source MP4 actually has an audio stream (only needed if keeping game audio)
        boolean includeGame = gameAudioVolume > 0.005f && mp4HasAudioStream(ffmpeg, mp4Path);

        Path tmpOut = mp4Path.resolveSibling(mp4Path.getFileName().toString() + ".1xmusic.mp4");
        try {
            List<String> cmd = new java.util.ArrayList<>();
            cmd.add(ffmpeg);
            cmd.add("-hide_banner");
            cmd.add("-loglevel"); cmd.add("error");
            cmd.add("-y");
            cmd.add("-i"); cmd.add(mp4Path.toAbsolutePath().toString());
            for (RealTimeTrack rt : valid) {
                cmd.add("-i"); cmd.add(rt.wavPath.toAbsolutePath().toString());
            }

            StringBuilder fc = new StringBuilder();
            List<String> mixLabels = new java.util.ArrayList<>();
            if (includeGame) {
                fc.append(gameSfxFilterChain(gameAudioVolume, normalizeGameSfx));
                mixLabels.add("[ga]");
            }
            for (int i = 0; i < valid.size(); i++) {
                RealTimeTrack rt = valid.get(i);
                int inIdx = i + 1;
                String lbl = "[m" + i + "]";
                StringBuilder chain = new StringBuilder();
                chain.append("[").append(inIdx).append(":a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo");
                if (rt.trimStartSec > 0.01) {
                    chain.append(String.format(java.util.Locale.ROOT, ",atrim=start=%.3f,asetpts=PTS-STARTPTS", rt.trimStartSec));
                }
                if (rt.delaySec > 0.01) {
                    long ms = Math.round(rt.delaySec * 1000.0);
                    chain.append(",adelay=").append(ms).append("|").append(ms);
                }
                chain.append(",apad").append(lbl).append(";");
                fc.append(chain);
                mixLabels.add(lbl);
            }

            String finalAudioLabel;
            if (mixLabels.size() == 1) {
                finalAudioLabel = mixLabels.get(0);
                // Strip trailing semicolon for single-chain filtergraph
                if (fc.length() > 0 && fc.charAt(fc.length() - 1) == ';') {
                    fc.setLength(fc.length() - 1);
                }
            } else {
                for (String ml : mixLabels) fc.append(ml);
                fc.append("amix=inputs=").append(mixLabels.size())
                        .append(":duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.97[aout]");
                finalAudioLabel = "[aout]";
            }

            cmd.add("-filter_complex"); cmd.add(fc.toString());
            cmd.add("-map"); cmd.add("0:v:0");
            cmd.add("-map"); cmd.add(finalAudioLabel);
            cmd.add("-c:v"); cmd.add("copy");
            cmd.add("-c:a"); cmd.add("aac");
            cmd.add("-b:a"); cmd.add("320k");
            cmd.add("-ar"); cmd.add("48000");
            cmd.add("-ac"); cmd.add("2");
            cmd.add("-movflags"); cmd.add("+faststart");
            cmd.add("-shortest");
            cmd.add(tmpOut.toAbsolutePath().toString());

            ProcessBuilder pb = new ProcessBuilder(cmd);
            pb.redirectErrorStream(true);
            Process proc = pb.start();
            String errOut = new String(proc.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            int code = proc.waitFor();
            if (code != 0 || !Files.isRegularFile(tmpOut) || Files.size(tmpOut) < 4096L) {
                try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
                return "1x music mux failed (ffmpeg " + code + "): " + errOut.trim();
            }
            try {
                Files.move(tmpOut, mp4Path, java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } catch (Throwable ignored) {
                Files.move(tmpOut, mp4Path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }
            return "";
        } catch (Throwable t) {
            try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
            return "1x music mux error: " + t.getMessage();
        }
    }

    /**
     * Losslessly concatenates Flashback-rendered kept segment MP4s (zero video re-encoding) and
     * optionally mixes untouched 1.0x {@link RealTimeTrack} music straight across every cut.
     *
     * @return {@code ""} on success, or an error description on failure.
     */
    /** Normalizes pure Minecraft game audio in an exported MP4 (lossless video copy, 320k AAC). */
    public static String normalizeMp4GameAudio(Path mp4Path, float gameAudioVolume) {
        if (mp4Path == null || !Files.isRegularFile(mp4Path)) return "Exported MP4 not found";
        String ffmpeg = findFfmpeg();
        if (ffmpeg == null) return "ffmpeg not found for game audio normalization";
        if (!mp4HasAudioStream(ffmpeg, mp4Path)) return "";

        Path tmpOut = mp4Path.resolveSibling(mp4Path.getFileName().toString() + ".norm.mp4");
        try {
            float vol = Math.max(0.0f, Math.min(2.0f, gameAudioVolume));
            String af = String.format(java.util.Locale.ROOT,
                    "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                            + "highpass=f=35,dynaudnorm=f=200:g=15:p=0.72:m=5.0:r=0.5:t=0.01,"
                            + "volume=%.3f,alimiter=limit=0.97",
                    vol);
            ProcessBuilder pb = new ProcessBuilder(
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", mp4Path.toAbsolutePath().toString(),
                    "-map", "0:v:0", "-map", "0:a:0",
                    "-c:v", "copy",
                    "-af", af,
                    "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart",
                    tmpOut.toAbsolutePath().toString()
            );
            pb.redirectErrorStream(true);
            Process proc = pb.start();
            String errOut = new String(proc.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            int code = proc.waitFor();
            if (code != 0 || !Files.isRegularFile(tmpOut) || Files.size(tmpOut) < 4096L) {
                try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
                return "Game SFX normalize failed (" + code + "): " + errOut.trim();
            }
            try {
                Files.move(tmpOut, mp4Path, java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } catch (Throwable ignored) {
                Files.move(tmpOut, mp4Path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }
            return "";
        } catch (Throwable t) {
            try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
            return "Game SFX normalize error: " + t.getMessage();
        }
    }

    public static String concatSegmentsAndMuxMusic(List<Path> segmentMp4s, Path finalOutPath,
                                                   List<RealTimeTrack> tracks, float gameAudioVolume,
                                                   boolean recordAudio) {
        return concatSegmentsAndMuxMusic(segmentMp4s, finalOutPath, tracks, gameAudioVolume, recordAudio, true);
    }

    public static String concatSegmentsAndMuxMusic(List<Path> segmentMp4s, Path finalOutPath,
                                                   List<RealTimeTrack> tracks, float gameAudioVolume,
                                                   boolean recordAudio, boolean normalizeGameSfx) {
        if (segmentMp4s == null || segmentMp4s.isEmpty() || finalOutPath == null) {
            return "No rendered segments to stitch";
        }
        String ffmpeg = findFfmpeg();
        if (ffmpeg == null) return "ffmpeg not found for Smart Cut Export stitching";

        List<RealTimeTrack> validTracks = new java.util.ArrayList<>();
        if (tracks != null) {
            for (RealTimeTrack rt : tracks) {
                if (rt != null && rt.wavPath != null && Files.isRegularFile(rt.wavPath)) {
                    validTracks.add(rt);
                }
            }
        }

        Path parent = finalOutPath.getParent();
        try {
            if (parent != null) Files.createDirectories(parent);
        } catch (Throwable ignored) {}

        Path listFile = segmentMp4s.get(0).resolveSibling("concat_list.txt");
        Path tmpOut = finalOutPath.resolveSibling(finalOutPath.getFileName().toString() + ".cutstitch.mp4");
        try {
            StringBuilder sb = new StringBuilder();
            for (Path seg : segmentMp4s) {
                String p = seg.toAbsolutePath().toString().replace("\\", "/").replace("'", "'\\''");
                sb.append("file '").append(p).append("'\n");
            }
            Files.writeString(listFile, sb.toString(), java.nio.charset.StandardCharsets.UTF_8);

            List<String> cmd = new java.util.ArrayList<>();
            cmd.add(ffmpeg);
            cmd.add("-hide_banner");
            cmd.add("-loglevel"); cmd.add("error");
            cmd.add("-y");
            cmd.add("-f"); cmd.add("concat");
            cmd.add("-safe"); cmd.add("0");
            cmd.add("-i"); cmd.add(listFile.toAbsolutePath().toString());

            if (validTracks.isEmpty()) {
                boolean hasAud = recordAudio && mp4HasAudioStream(ffmpeg, segmentMp4s.get(0));
                if (hasAud && normalizeGameSfx) {
                    float vol = Math.max(0.0f, Math.min(2.0f, gameAudioVolume));
                    String af = String.format(java.util.Locale.ROOT,
                            "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                                    + "highpass=f=35,dynaudnorm=f=200:g=15:p=0.72:m=5.0:r=0.5:t=0.01,"
                                    + "volume=%.3f,alimiter=limit=0.97", vol);
                    cmd.add("-map"); cmd.add("0:v:0");
                    cmd.add("-map"); cmd.add("0:a:0");
                    cmd.add("-c:v"); cmd.add("copy");
                    cmd.add("-af"); cmd.add(af);
                    cmd.add("-c:a"); cmd.add("aac");
                    cmd.add("-b:a"); cmd.add("320k");
                    cmd.add("-ar"); cmd.add("48000");
                    cmd.add("-ac"); cmd.add("2");
                    cmd.add("-movflags"); cmd.add("+faststart");
                    cmd.add(tmpOut.toAbsolutePath().toString());
                } else {
                    // Pure lossless stitch (video + Flashback audio copied directly)
                    cmd.add("-c"); cmd.add("copy");
                    cmd.add("-movflags"); cmd.add("+faststart");
                    cmd.add(tmpOut.toAbsolutePath().toString());
                }
            } else {
                for (RealTimeTrack rt : validTracks) {
                    cmd.add("-i"); cmd.add(rt.wavPath.toAbsolutePath().toString());
                }
                boolean includeGame = recordAudio && gameAudioVolume > 0.005f
                        && mp4HasAudioStream(ffmpeg, segmentMp4s.get(0));

                StringBuilder fc = new StringBuilder();
                List<String> mixLabels = new java.util.ArrayList<>();
                if (includeGame) {
                    fc.append(gameSfxFilterChain(gameAudioVolume, normalizeGameSfx));
                    mixLabels.add("[ga]");
                }
                for (int i = 0; i < validTracks.size(); i++) {
                    RealTimeTrack rt = validTracks.get(i);
                    int inIdx = i + 1;
                    String lbl = "[m" + i + "]";
                    StringBuilder chain = new StringBuilder();
                    chain.append("[").append(inIdx).append(":a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo");
                    if (rt.trimStartSec > 0.01) {
                        chain.append(String.format(java.util.Locale.ROOT, ",atrim=start=%.3f,asetpts=PTS-STARTPTS", rt.trimStartSec));
                    }
                    if (rt.delaySec > 0.01) {
                        long ms = Math.round(rt.delaySec * 1000.0);
                        chain.append(",adelay=").append(ms).append("|").append(ms);
                    }
                    chain.append(",apad").append(lbl).append(";");
                    fc.append(chain);
                    mixLabels.add(lbl);
                }

                String finalAudioLabel;
                if (mixLabels.size() == 1) {
                    finalAudioLabel = mixLabels.get(0);
                    if (fc.length() > 0 && fc.charAt(fc.length() - 1) == ';') {
                        fc.setLength(fc.length() - 1);
                    }
                } else {
                    for (String ml : mixLabels) fc.append(ml);
                    fc.append("amix=inputs=").append(mixLabels.size())
                            .append(":duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.97[aout]");
                    finalAudioLabel = "[aout]";
                }

                cmd.add("-filter_complex"); cmd.add(fc.toString());
                cmd.add("-map"); cmd.add("0:v:0");
                cmd.add("-map"); cmd.add(finalAudioLabel);
                cmd.add("-c:v"); cmd.add("copy");
                cmd.add("-c:a"); cmd.add("aac");
                cmd.add("-b:a"); cmd.add("320k");
                cmd.add("-ar"); cmd.add("48000");
                cmd.add("-ac"); cmd.add("2");
                cmd.add("-movflags"); cmd.add("+faststart");
                cmd.add("-shortest");
                cmd.add(tmpOut.toAbsolutePath().toString());
            }

            ProcessBuilder pb = new ProcessBuilder(cmd);
            pb.redirectErrorStream(true);
            Process proc = pb.start();
            String errOut = new String(proc.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            int code = proc.waitFor();
            if (code != 0 || !Files.isRegularFile(tmpOut) || Files.size(tmpOut) < 4096L) {
                try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
                return "ffmpeg stitch failed (" + code + "): " + errOut.trim();
            }
            try {
                Files.move(tmpOut, finalOutPath, java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } catch (Throwable ignored) {
                Files.move(tmpOut, finalOutPath, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }
            return "";
        } catch (Throwable t) {
            try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
            return "Smart Cut stitch error: " + t.getMessage();
        } finally {
            try { Files.deleteIfExists(listFile); } catch (Throwable ignored) {}
        }
    }

    /**
     * True 2-pass linear YouTube loudness mastering ({@code -14.0 LUFS / -1.5 dBTP}, {@code linear=true})
     * with lossless video copy ({@code -c:v copy}) and 320 kbps AAC. Preserves your exact internal
     * dynamic balance (zero pumping on quiet scenes) while matching YouTube's exact playback target!
     */
    public static String masterYouTubeLufs(Path mp4Path) {
        if (mp4Path == null || !Files.isRegularFile(mp4Path)) return "Exported MP4 not found";
        String ffmpeg = findFfmpeg();
        if (ffmpeg == null) return "ffmpeg not found for YouTube -14 LUFS mastering";
        if (!mp4HasAudioStream(ffmpeg, mp4Path)) return "";

        Path tmpOut = mp4Path.resolveSibling(mp4Path.getFileName().toString() + ".yt14lufs.mp4");
        try {
            // Pass 1: measure true integrated LUFS, LRA, true peak, threshold & offset
            ProcessBuilder p1 = new ProcessBuilder(
                    ffmpeg, "-hide_banner", "-y",
                    "-i", mp4Path.toAbsolutePath().toString(),
                    "-vn",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                    "-f", "null", "-"
            );
            p1.redirectErrorStream(true);
            Process proc1 = p1.start();
            String log1 = new String(proc1.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            int code1 = proc1.waitFor();
            if (code1 != 0) return "YouTube LUFS pass 1 failed (" + code1 + ")";

            String mI = extractJsonVal(log1, "input_i");
            String mTp = extractJsonVal(log1, "input_tp");
            String mLra = extractJsonVal(log1, "input_lra");
            String mThr = extractJsonVal(log1, "input_thresh");
            String mOff = extractJsonVal(log1, "target_offset");
            if (mI == null || mTp == null || mLra == null || mThr == null || mOff == null) {
                return ""; // skip silently if audio couldn't be measured
            }
            double inI;
            try {
                inI = Double.parseDouble(mI);
            } catch (NumberFormatException nfe) {
                return ""; // e.g. "-inf" (completely silent clip)
            }
            if (!Double.isFinite(inI) || inI < -60.0) return ""; // silent clip — leave untouched
            // Already within 0.6 LU of -14.0 LUFS and true peak <= -1.0 dBTP? Skip unnecessary re-encode!
            try {
                double inTp = Double.parseDouble(mTp);
                if (Math.abs(inI - (-14.0)) <= 0.6 && inTp <= -1.0) return "";
            } catch (Throwable ignored) {}

            // Pass 2: linear transparent gain + true-peak limiter to exact -14.0 LUFS / -1.5 dBTP
            String af2 = String.format(java.util.Locale.ROOT,
                    "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true",
                    mI, mTp, mLra, mThr, mOff);
            ProcessBuilder p2 = new ProcessBuilder(
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", mp4Path.toAbsolutePath().toString(),
                    "-map", "0:v:0", "-map", "0:a:0",
                    "-c:v", "copy",
                    "-af", af2,
                    "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart",
                    tmpOut.toAbsolutePath().toString()
            );
            p2.redirectErrorStream(true);
            Process proc2 = p2.start();
            String err2 = new String(proc2.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            int code2 = proc2.waitFor();
            if (code2 != 0 || !Files.isRegularFile(tmpOut) || Files.size(tmpOut) < 4096L) {
                try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
                return "YouTube LUFS pass 2 failed (" + code2 + "): " + err2.trim();
            }
            try {
                Files.move(tmpOut, mp4Path, java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } catch (Throwable ignored) {
                Files.move(tmpOut, mp4Path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }
            return "";
        } catch (Throwable t) {
            try { Files.deleteIfExists(tmpOut); } catch (Throwable ignored) {}
            return "YouTube LUFS master error: " + t.getMessage();
        }
    }

    private static String extractJsonVal(String text, String key) {
        if (text == null) return null;
        String needle = "\"" + key + "\"";
        int idx = text.lastIndexOf(needle);
        if (idx < 0) return null;
        int colon = text.indexOf(':', idx + needle.length());
        if (colon < 0) return null;
        int q1 = text.indexOf('"', colon + 1);
        if (q1 < 0) return null;
        int q2 = text.indexOf('"', q1 + 1);
        if (q2 <= q1) return null;
        return text.substring(q1 + 1, q2).trim();
    }

    private static boolean mp4HasAudioStream(String ffmpeg, Path mp4Path) {
        try {
            ProcessBuilder pb = new ProcessBuilder(ffmpeg, "-hide_banner", "-i", mp4Path.toAbsolutePath().toString());
            pb.redirectErrorStream(true);
            Process p = pb.start();
            String info = new String(p.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            p.waitFor();
            return info.contains("Audio:");
        } catch (Throwable ignored) {
            return false;
        }
    }
}
