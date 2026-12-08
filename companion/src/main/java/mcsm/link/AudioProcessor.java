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

    private static String findFfmpeg() {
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
                    if (p.waitFor() == 0) return c;
                }
            } catch (Throwable ignored) {}
        }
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
}
