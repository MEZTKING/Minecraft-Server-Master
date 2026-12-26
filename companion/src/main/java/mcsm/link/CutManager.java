package mcsm.link;

import net.minecraft.client.Minecraft;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * True zero-track MCSM Cut List engine:
 * <ul>
 *   <li>Computes post-cut output video time (combining both Flashback timelapses AND MCSM cuts)
 *       so 1x live music preview plays seamlessly across every cut with 0.0 ms drift.</li>
 *   <li>Auto-jumps the live Flashback playhead across cut regions during playback (including F1 mode!)
 *       with zero fast-forward blur.</li>
 *   <li>Drives <b>Smart Multi-Segment Export</b>: tells Flashback to render ONLY the kept segments
 *       (skipping cut footage completely to save GPU time), then losslessly concatenates them with
 *       FFmpeg and muxes untouched 1.0x music across every cut in one pass.</li>
 * </ul>
 */
public final class CutManager {
    private static long lastAutoSkipMs = 0L;

    // Smart Multi-Segment Export state machine
    private static final ExecutorService CONCAT_WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-cut-concat");
        t.setDaemon(true);
        return t;
    });

    private static volatile SmartExportSession activeSession = null;
    private static volatile String smartStatus = "";
    private static volatile boolean smartStatusError = false;

    private static final class SmartExportSession {
        final SidecarData.PanelDoc doc;
        final ExportHelper.Config cfg;
        final Path finalOutPath;
        final Path tempDir;
        final List<int[]> segments;
        final List<Path> segFiles;
        final List<AudioProcessor.RealTimeTrack> rtTracks;
        final List<String> mutedTracks;
        final boolean markSidecar;
        final boolean recordAudio;
        final float gameVol;
        final boolean normalizeGameSfx;
        final boolean youtubeMasterLufs;
        int currentSegIdx = 0;
        boolean sawRunning = false;
        boolean muxing = false;
        boolean cancelled = false;
        long segStartedAtMs = 0L;

        SmartExportSession(SidecarData.PanelDoc doc, ExportHelper.Config cfg, Path finalOutPath,
                           Path tempDir, List<int[]> segments, List<Path> segFiles,
                           List<AudioProcessor.RealTimeTrack> rtTracks, List<String> mutedTracks,
                           boolean markSidecar, boolean recordAudio, float gameVol,
                           boolean normalizeGameSfx, boolean youtubeMasterLufs) {
            this.doc = doc;
            this.cfg = cfg;
            this.finalOutPath = finalOutPath;
            this.tempDir = tempDir;
            this.segments = segments;
            this.segFiles = segFiles;
            this.rtTracks = rtTracks;
            this.mutedTracks = mutedTracks;
            this.markSidecar = markSidecar;
            this.recordAudio = recordAudio;
            this.gameVol = gameVol;
            this.normalizeGameSfx = normalizeGameSfx;
            this.youtubeMasterLufs = youtubeMasterLufs;
        }
    }

    private CutManager() {}

    public static boolean isSmartExportActive() {
        return activeSession != null;
    }

    public static String getSmartExportStatus() {
        return smartStatus;
    }

    public static boolean isSmartExportError() {
        return smartStatusError;
    }

    /** Returns sorted, non-overlapping merged {@code [startTick, endTick]} intervals of enabled cuts. */
    public static List<int[]> mergedEnabledCuts(List<SidecarData.CutSpan> cuts) {
        if (cuts == null || cuts.isEmpty()) return Collections.emptyList();
        List<int[]> raw = new ArrayList<>();
        for (SidecarData.CutSpan c : cuts) {
            if (c != null && c.enabled && c.end_tick > c.start_tick + 2) {
                raw.add(new int[]{Math.max(0, c.start_tick), c.end_tick});
            }
        }
        if (raw.isEmpty()) return Collections.emptyList();
        raw.sort(Comparator.comparingInt(a -> a[0]));
        List<int[]> merged = new ArrayList<>(raw.size());
        int[] cur = raw.get(0);
        for (int i = 1; i < raw.size(); i++) {
            int[] nxt = raw.get(i);
            if (nxt[0] <= cur[1] + 2) {
                cur[1] = Math.max(cur[1], nxt[1]);
            } else {
                merged.add(cur);
                cur = nxt;
            }
        }
        merged.add(cur);
        return merged;
    }

    public static boolean hasActiveCuts(SidecarData.PanelDoc doc) {
        return doc != null && !mergedEnabledCuts(doc.cuts).isEmpty();
    }

    public static boolean hasActiveCutsInRange(SidecarData.PanelDoc doc, int startTick, int endTick) {
        if (doc == null || endTick <= startTick) return false;
        for (int[] c : mergedEnabledCuts(doc.cuts)) {
            if (c[1] > startTick + 2 && c[0] < endTick - 2) return true;
        }
        return false;
    }

    /** Subtracts all enabled cuts from {@code [startTick, endTick]} and returns kept segments. */
    public static List<int[]> keptSegments(List<SidecarData.CutSpan> cuts, int startTick, int endTick) {
        if (endTick <= startTick) return Collections.emptyList();
        List<int[]> merged = mergedEnabledCuts(cuts);
        if (merged.isEmpty()) return List.of(new int[]{startTick, endTick});

        List<int[]> kept = new ArrayList<>();
        int cursor = startTick;
        for (int[] c : merged) {
            if (c[1] <= cursor) continue;
            if (c[0] >= endTick) break;
            if (c[0] > cursor + 2) {
                kept.add(new int[]{cursor, Math.min(c[0], endTick)});
            }
            cursor = Math.max(cursor, Math.min(c[1], endTick));
        }
        if (endTick > cursor + 2) {
            kept.add(new int[]{cursor, endTick});
        }
        return kept;
    }

    /**
     * Exact post-timelapse AND post-cut output video second for {@code rawTick}.
     * Falls back seamlessly to {@link FlashbackBridge#videoSecondsAt(double)} when no cuts exist.
     */
    public static double cutAdjustedVideoSeconds(List<SidecarData.CutSpan> cuts, double rawTick) {
        double rawSec = FlashbackBridge.videoSecondsAt(rawTick);
        List<int[]> merged = mergedEnabledCuts(cuts);
        if (merged.isEmpty()) return rawSec;

        double removed = 0.0;
        for (int[] c : merged) {
            if (rawTick <= c[0]) break;
            double s = FlashbackBridge.videoSecondsAt(c[0]);
            if (rawTick >= c[1]) {
                double e = FlashbackBridge.videoSecondsAt(c[1]);
                removed += Math.max(0.0, e - s);
            } else {
                removed += Math.max(0.0, rawSec - s);
                break;
            }
        }
        return Math.max(0.0, rawSec - removed);
    }

    /**
     * Inverse of {@link #cutAdjustedVideoSeconds(List, double)}: finds the replay tick where
     * {@code targetPostCutSec} lands in the final post-cut output video (accurate to 1 tick).
     */
    public static int tickForCutAdjustedVideoSeconds(List<SidecarData.CutSpan> cuts, double targetPostCutSec) {
        List<int[]> merged = mergedEnabledCuts(cuts);
        if (merged.isEmpty()) return FlashbackBridge.tickForVideoSeconds(targetPostCutSec);
        int total = Math.max(1, FlashbackBridge.totalTicks());
        if (targetPostCutSec <= 0.0) return 0;
        double maxSec = cutAdjustedVideoSeconds(cuts, total);
        if (targetPostCutSec >= maxSec) return total;

        int lo = 0, hi = total;
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if (cutAdjustedVideoSeconds(cuts, mid) < targetPostCutSec) {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        // If landing strictly inside a cut, snap forward to its end tick so markers sit on visible footage
        for (int[] c : merged) {
            if (lo > c[0] && lo < c[1]) return c[1];
        }
        return lo;
    }

    /** Total output seconds removed by enabled cuts inside {@code [startTick, endTick]}. */
    public static double totalRemovedSec(List<SidecarData.CutSpan> cuts, int startTick, int endTick) {
        if (endTick <= startTick) return 0.0;
        double rawDur = Math.max(0.0, FlashbackBridge.videoSecondsAt(endTick) - FlashbackBridge.videoSecondsAt(startTick));
        double keptDur = Math.max(0.0, cutAdjustedVideoSeconds(cuts, endTick) - cutAdjustedVideoSeconds(cuts, startTick));
        return Math.max(0.0, rawDur - keptDur);
    }

    /**
     * During live playback (including F1 mode!), instantly auto-jumps over any enabled Cut region
     * so playback flows cleanly across cuts without fast-forward blur.
     */
    public static void tickLiveAutoSkip(SidecarData.PanelDoc doc) {
        if (doc == null || FlashbackBridge.isPaused() || FlashbackBridge.isExporting() || activeSession != null) {
            return;
        }
        List<int[]> merged = mergedEnabledCuts(doc.cuts);
        if (merged.isEmpty()) return;

        long now = System.currentTimeMillis();
        if (now - lastAutoSkipMs < 180L) return;

        int curTick = FlashbackBridge.currentTick();
        for (int[] c : merged) {
            if (curTick >= c[0] && curTick < c[1] - 2) {
                lastAutoSkipMs = now;
                FlashbackBridge.goToTick(c[1]);
                try {
                    ExportHelper.Config cfg = ExportHelper.loadConfig();
                    if (cfg != null && cfg.prewarm_chunks_live) {
                        ExportCutWarmup.warmChunksNow();
                    }
                } catch (Throwable ignored) {}
                return;
            }
        }
    }

    /**
     * Starts a Smart Multi-Segment Export: renders ONLY the kept segments (skipping all cut regions
     * completely), then losslessly concatenates them and muxes pure 1.0x music across every cut.
     */
    public static String startSmartExport(SidecarData.PanelDoc doc, ExportHelper.Config cfg,
                                          Path outPath, int startTick, int endTick, boolean markSidecar) {
        if (activeSession != null) {
            return "A Smart Cut Export is already running!";
        }
        List<int[]> segs = keptSegments(doc.cuts, startTick, endTick);
        if (segs.isEmpty()) {
            return "All footage in the export range is cut out! Disable or adjust a cut first.";
        }

        // Build exact post-cut 1.0x music tracks (if songs exist and audio recording is ON)
        List<String> trackNames = new ArrayList<>();
        List<AudioProcessor.RealTimeTrack> rtTracks = new ArrayList<>();
        if (cfg.record_audio && doc.songs != null && !doc.songs.isEmpty()) {
            double expStartPostCut = cutAdjustedVideoSeconds(doc.cuts, startTick);
            double expEndPostCut = cutAdjustedVideoSeconds(doc.cuts, endTick);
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
                double songPostCut = cutAdjustedVideoSeconds(doc.cuts, sTick);
                if (songPostCut >= expEndPostCut - 0.02) continue;
                double knownDur = (s.clip_length > 0.1)
                        ? (s.clip_length / Math.max(0.5, s.speed))
                        : ((s.duration != null && s.duration > 0.1)
                           ? Math.max(0.5, (s.duration - Math.max(0.0, s.offset)) / Math.max(0.5, s.speed))
                           : 0.0);
                if (knownDur > 0.1 && (songPostCut + knownDur) <= expStartPostCut + 0.05) continue;
                double delaySec = Math.max(0.0, songPostCut - expStartPostCut);
                double trimSec = Math.max(0.0, expStartPostCut - songPostCut);
                rtTracks.add(new AudioProcessor.RealTimeTrack(wp, delaySec, trimSec));
            }
        }

        Path parent = outPath.getParent();
        if (parent == null) parent = ExportHelper.defaultVideosDir();
        Path tempDir = parent.resolve(".mcsm_cuts_" + System.currentTimeMillis());
        try {
            Files.createDirectories(tempDir);
        } catch (Throwable t) {
            return "Failed creating temp segment folder: " + t.getMessage();
        }

        List<Path> segFiles = new ArrayList<>(segs.size());
        for (int i = 0; i < segs.size(); i++) {
            segFiles.add(tempDir.resolve(String.format(Locale.ROOT, "seg_%03d.mp4", i)));
        }

        // Mute MCSM music tracks on Flashback's timeline during segment renders so we mux pure 1.0x once at the end!
        List<String> muted = Collections.emptyList();
        if (!rtTracks.isEmpty() && !trackNames.isEmpty()) {
            muted = FlashbackBridge.setAudioTracksEnabled(trackNames, false);
            FlashbackBridge.stopFlashbackAudio();
        }

        boolean hasTl = FlashbackBridge.hasTimelapseOrSpeedKeyframes();
        float gameVol = hasTl ? cfg.timelapse_game_vol : cfg.normal_game_vol;

        SmartExportSession sess = new SmartExportSession(
                doc, cfg, outPath, tempDir, segs, segFiles, rtTracks, muted,
                markSidecar, cfg.record_audio, gameVol, cfg.normalize_game_sfx,
                cfg.record_audio && cfg.youtube_master_lufs);
        activeSession = sess;

        String err = launchSegment(sess, 0);
        if (!err.isEmpty()) {
            cleanupSession(sess, true);
            smartStatusError = true;
            smartStatus = err;
            return err;
        }
        return "";
    }

    private static String launchSegment(SmartExportSession sess, int idx) {
        sess.currentSegIdx = idx;
        sess.sawRunning = false;
        sess.segStartedAtMs = System.currentTimeMillis();
        int[] seg = sess.segments.get(idx);
        Path segPath = sess.segFiles.get(idx);
        String jobName = String.format(Locale.ROOT, "%s [Part %d/%d]",
                sess.finalOutPath.getFileName().toString().replaceAll("\\.mp4$", ""),
                idx + 1, sess.segments.size());
        smartStatusError = false;
        smartStatus = String.format(Locale.ROOT, "Smart Cut Export: rendering segment %d/%d (%s -> %s)...",
                idx + 1, sess.segments.size(), fmtTick(seg[0]), fmtTick(seg[1]));
        McsmPanel.postExportToast(smartStatus, false);

        return FlashbackBridge.startDirectExport(
                jobName, segPath,
                sess.cfg.width, sess.cfg.height,
                seg[0], seg[1],
                sess.cfg.fps, sess.cfg.bitrate_mbps,
                sess.recordAudio, sess.cfg.stereo_audio,
                sess.cfg.no_gui, sess.cfg.ssaa, sess.cfg.reset_rng);
    }

    /** Polled each frame from {@link McsmPanel#tickBackgroundServices()}. */
    public static void pollSmartExport() {
        SmartExportSession sess = activeSession;
        if (sess == null || sess.muxing) return;

        if (sess.cancelled) {
            cleanupSession(sess, true);
            smartStatusError = true;
            smartStatus = "Smart Cut Export cancelled.";
            McsmPanel.postExportToast(smartStatus, true);
            return;
        }

        boolean exporting = FlashbackBridge.isExporting();
        if (exporting) {
            sess.sawRunning = true;
            return;
        }

        // Give Flashback a short moment to spin up EXPORT_JOB after startDirectExport()
        if (!sess.sawRunning) {
            if (System.currentTimeMillis() - sess.segStartedAtMs < 2500L) return;
        }

        // Current segment finished (or was cancelled by user inside Flashback's progress dialog)
        Path finishedSeg = sess.segFiles.get(sess.currentSegIdx);
        boolean ok = false;
        try {
            ok = Files.isRegularFile(finishedSeg) && Files.size(finishedSeg) >= 4096L;
        } catch (Throwable ignored) {}

        if (!ok) {
            cleanupSession(sess, true);
            smartStatusError = true;
            smartStatus = "Smart Cut Export stopped (segment " + (sess.currentSegIdx + 1) + " did not complete).";
            McsmPanel.postExportToast(smartStatus, true);
            return;
        }

        int nextIdx = sess.currentSegIdx + 1;
        if (nextIdx < sess.segments.size()) {
            String err = launchSegment(sess, nextIdx);
            if (!err.isEmpty()) {
                cleanupSession(sess, true);
                smartStatusError = true;
                smartStatus = "Smart Cut Export failed on segment " + (nextIdx + 1) + ": " + err;
                McsmPanel.postExportToast(smartStatus, true);
            }
            return;
        }

        // All segments rendered! Losslessly concat + mux 1.0x music on background thread!
        sess.muxing = true;
        smartStatusError = false;
        smartStatus = String.format(Locale.ROOT, "Stitching %d cut-free segments + 1x music into %s...",
                sess.segFiles.size(), sess.finalOutPath.getFileName());
        McsmPanel.postExportToast(smartStatus, false);

        CONCAT_WORKER.execute(() -> {
            try {
                // Brief settle for final MP4 handle release on Windows
                Thread.sleep(250L);
                String err = AudioProcessor.concatSegmentsAndMuxMusic(
                        sess.segFiles, sess.finalOutPath, sess.rtTracks,
                        sess.gameVol, sess.recordAudio, sess.normalizeGameSfx);
                if (err.isEmpty() && sess.youtubeMasterLufs) {
                    err = AudioProcessor.masterYouTubeLufs(sess.finalOutPath);
                }
                final String finalErr = err;
                Minecraft.getInstance().execute(() -> {
                    cleanupSession(sess, true);
                    if (finalErr.isEmpty()) {
                        if (sess.markSidecar && sess.doc != null) {
                            sess.doc.status = "Exported";
                            sess.doc.exported_file = sess.finalOutPath.toString();
                            WorldCaptionManager.saveNow();
                        }
                        ExportHelper.invalidateFolderCache();
                        smartStatusError = false;
                        smartStatus = "Smart Cut Export complete: " + sess.finalOutPath.getFileName()
                                + " (" + sess.segments.size() + " segments, 0 flash frames!)";
                        McsmPanel.postExportToast(smartStatus, false);
                    } else {
                        smartStatusError = true;
                        smartStatus = "Smart Cut stitch failed: " + finalErr;
                        McsmPanel.postExportToast(smartStatus, true);
                    }
                });
            } catch (Throwable t) {
                Minecraft.getInstance().execute(() -> {
                    cleanupSession(sess, true);
                    smartStatusError = true;
                    smartStatus = "Smart Cut stitch error: " + t.getMessage();
                    McsmPanel.postExportToast(smartStatus, true);
                });
            }
        });
    }

    public static void cancelSmartExport() {
        SmartExportSession sess = activeSession;
        if (sess != null) {
            sess.cancelled = true;
        }
    }

    private static void cleanupSession(SmartExportSession sess, boolean deleteTemp) {
        if (activeSession == sess) activeSession = null;
        try {
            if (sess.mutedTracks != null && !sess.mutedTracks.isEmpty()) {
                FlashbackBridge.setAudioTracksEnabled(sess.mutedTracks, true);
            }
        } catch (Throwable ignored) {}
        if (deleteTemp && sess.tempDir != null) {
            try {
                if (Files.isDirectory(sess.tempDir)) {
                    try (var st = Files.list(sess.tempDir)) {
                        for (Path p : st.toList()) {
                            try { Files.deleteIfExists(p); } catch (Throwable ignored) {}
                        }
                    }
                    Files.deleteIfExists(sess.tempDir);
                }
            } catch (Throwable ignored) {}
        }
    }

    private static String fmtTick(int tick) {
        int sec = Math.max(0, (int) Math.round(tick / 20.0));
        return String.format(Locale.ROOT, "%d:%02d", sec / 60, sec % 60);
    }
}
