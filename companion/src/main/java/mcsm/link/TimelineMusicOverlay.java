package mcsm.link;

import java.io.File;
import java.io.RandomAccessFile;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Draws real 1.0x exported music spans (accurately mapped through every Flashback timelapse and
 * normal-speed section), beat drop markers, and a compact live Minecraft Day badge onto Flashback's
 * native {@code TimelineWindow}.
 *
 * <p><b>Lock-safety:</b> Flashback's {@code TimelineWindow} holds a non-reentrant {@code StampedLock}
 * on {@code EditorState} while rendering. Therefore {@link #refreshSnapshot()} computes all song spans
 * and day info <em>outside</em> {@code TimelineWindow} (at {@code WindowType.renderAll() TAIL}), and
 * {@link #render(Object)} only reads the lock-free {@link CachedOverlay} snapshot + ImGui draw calls.
 */
public final class TimelineMusicOverlay {
    private static volatile boolean enabled = true;
    private static volatile boolean reflInit = false;
    private static volatile boolean reflOk = false;

    // Flashback TimelineWindow static fields (pure floats/ints — zero EditorState locks!)
    private static Field fX, fY, fWidth, fHeight;
    private static Field fTimelineOffset, fMinTicks, fAvailableTicks, fTimelineWidth;
    private static Field fTimestampHeight, fMiddleY, fZoomBarHeight;

    // Shaded ImDrawList methods
    private static Method mPushClipRect;
    private static Method mPopClipRect;
    private static Method mAddRectFilled;
    private static Method mAddRect;
    private static Method mAddLine;
    private static Method mAddTriangleFilled;
    private static Method mAddText;

    // Cached file duration lookup (path -> seconds) so we never do disk I/O per frame
    private static final Map<String, Double> DURATION_CACHE = new ConcurrentHashMap<>();

    // Lock-free precomputed snapshot refreshed outside TimelineWindow's StampedLock
    private static volatile CachedOverlay cached = null;
    private static volatile long lastRefreshMs = 0L;

    private static final class CachedBar {
        final int startTick;
        final int endTick;
        final int dropTick;     // < 0 if none
        final int expCutTick;   // < 0 if not clipped by Export Out
        final String label;
        final String shortName;
        final int colorIdx;
        final boolean live1x;

        CachedBar(int startTick, int endTick, int dropTick, int expCutTick,
                  String label, String shortName, int colorIdx, boolean live1x) {
            this.startTick = startTick;
            this.endTick = endTick;
            this.dropTick = dropTick;
            this.expCutTick = expCutTick;
            this.label = label;
            this.shortName = shortName;
            this.colorIdx = colorIdx;
            this.live1x = live1x;
        }
    }

    private static final class CachedCut {
        final int startTick;
        final int endTick;
        final boolean enabled;
        final String label;

        CachedCut(int startTick, int endTick, boolean enabled, String label) {
            this.startTick = startTick;
            this.endTick = endTick;
            this.enabled = enabled;
            this.label = label;
        }
    }

    private static final class CachedOverlay {
        final String dayTxt;
        final int dayAccentCol;
        final List<CachedBar> bars;
        final List<CachedCut> cuts;
        final int pendingCutInTick;

        CachedOverlay(String dayTxt, int dayAccentCol, List<CachedBar> bars,
                      List<CachedCut> cuts, int pendingCutInTick) {
            this.dayTxt = dayTxt;
            this.dayAccentCol = dayAccentCol;
            this.bars = bars;
            this.cuts = cuts;
            this.pendingCutInTick = pendingCutInTick;
        }
    }

    // Sleek dark-tinted pill fills + vibrant borders (ImDrawList uses ABGR: 0xAABBGGRR)
    private static final int[] PILL_BG_COLS = {
            0xEB172B1F, // deep emerald slate
            0xEB172433, // deep amber-slate
            0xEB2A1A2E, // deep plum slate
            0xEB2A2416, // deep teal-slate
    };
    private static final int[] EDGE_COLS = {
            0xFF66EE44, // bright emerald
            0xFF45BBFF, // bright amber-gold
            0xFFFF77CC, // bright violet-pink
            0xFFFFCC44, // bright cyan-gold
    };
    private static final int[] GUIDE_COLS = {
            0x6666EE44,
            0x6645BBFF,
            0x66FF77CC,
            0x66FFCC44,
    };

    private TimelineMusicOverlay() {}

    public static boolean isEnabled() { return enabled; }
    public static void setEnabled(boolean on) { enabled = on; }

    /**
     * Refreshes the lock-free overlay snapshot. MUST be called outside {@code TimelineWindow.render()}
     * (e.g. from {@code WindowType.renderAll() TAIL}) so {@code EditorState.sceneLock} is never held.
     */
    public static void refreshSnapshot() {
        if (!enabled) {
            cached = null;
            return;
        }
        long now = System.currentTimeMillis();
        if (cached != null && now - lastRefreshMs < 180L) return;
        lastRefreshMs = now;
        try {
            if (!FlashbackBridge.isReplayOpen() || FlashbackBridge.isExporting()) {
                cached = null;
                return;
            }
            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();

            // 1) Compact Minecraft Day badge
            String dayTxt = null;
            int dayAccent = 0xFF44CCFF;
            FlashbackBridge.MinecraftDayInfo dayInfo = FlashbackBridge.currentMinecraftDayInfo();
            if (dayInfo != null) {
                int dayOffset = (doc != null && doc.day_counter != null) ? doc.day_counter.day_offset : 0;
                long shownDay = Math.max(0L, dayInfo.day + dayOffset);
                dayTxt = String.format(Locale.ROOT, "Day %d  %02d:%02d", shownDay, dayInfo.hour, dayInfo.minute);
                dayAccent = dayInfo.isNight ? 0xFFEEAA66 : (dayInfo.isDawnOrDusk ? 0xFF5599FF : 0xFF44CCFF);
            }

            // 2) Real 1.0x exported music span bar(s)
            List<CachedBar> bars;
            if (doc == null || doc.songs == null || doc.songs.isEmpty()) {
                bars = Collections.emptyList();
            } else {
                bars = new ArrayList<>(doc.songs.size());
                int totalTicks = Math.max(1, FlashbackBridge.totalTicks());
                int[] expRange = FlashbackBridge.exportRange();
                boolean hasExpRange = FlashbackBridge.hasExplicitExportRange()
                        && expRange != null && expRange.length >= 2 && expRange[1] > expRange[0];
                boolean live1x = McsmPanel.isLive1xPreviewOn();
                List<SidecarData.CutSpan> docCuts = doc.cuts;
                double maxReplayVidSec = CutManager.cutAdjustedVideoSeconds(docCuts, totalTicks);

                int idx = 0;
                for (int i = 0; i < doc.songs.size(); i++) {
                    SidecarData.MusicConfig s = doc.songs.get(i);
                    if (s == null) continue;
                    String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
                    int[] ticks = FlashbackBridge.getAudioTicksForTrack(tr);
                    int startTick;
                    if (ticks != null && ticks.length > 0) {
                        startTick = ticks[0];
                    } else if (s.start > 0.001) {
                        startTick = CutManager.tickForCutAdjustedVideoSeconds(docCuts, s.start);
                    } else {
                        startTick = hasExpRange ? expRange[0] : 0;
                    }

                    double startVidSec = CutManager.cutAdjustedVideoSeconds(docCuts, startTick);
                    double realDurSec = resolvePlayableDurationSec(s);
                    if (realDurSec <= 0.1) continue;

                    double endVidSec = startVidSec + realDurSec;
                    boolean clippedByReplayEnd = endVidSec > maxReplayVidSec + 0.05;
                    int endTick = clippedByReplayEnd
                            ? totalTicks
                            : Math.min(totalTicks, CutManager.tickForCutAdjustedVideoSeconds(docCuts, endVidSec));
                    if (endTick <= startTick) endTick = Math.min(totalTicks, startTick + 1);

                    int expCutTick = (hasExpRange && expRange[1] > startTick && expRange[1] < endTick)
                            ? expRange[1]
                            : -1;

                    int dropTick = -1;
                    double dropSrcSec = lookupDropSec(s);
                    if (dropSrcSec > s.offset + 0.2) {
                        double sp = (s.speed >= 0.5 && s.speed <= 2.0) ? s.speed : 1.0;
                        double dropRelSec = (dropSrcSec - s.offset) / sp;
                        if (dropRelSec > 0.1 && dropRelSec < realDurSec - 0.1) {
                            dropTick = CutManager.tickForCutAdjustedVideoSeconds(docCuts, startVidSec + dropRelSec);
                        }
                    }

                    String rawName = (s.name != null && !s.name.isBlank()) ? s.name : tr;
                    rawName = rawName.replaceAll("\\.[^.]+$", "").trim();
                    if (rawName.length() > 30) rawName = rawName.substring(0, 29) + "...";
                    double endSongSec = s.offset + realDurSec * ((s.speed >= 0.5 && s.speed <= 2.0) ? s.speed : 1.0);
                    String rangeTxt = fmtMinSec(s.offset) + "->" + fmtMinSec(endSongSec);
                    String prefix = live1x ? "[1x] " : "[REAL MUSIC] ";
                    String fullLabel = prefix + rawName + "  (" + rangeTxt + " | " + fmtMinSec(realDurSec) + " real)";
                    bars.add(new CachedBar(startTick, endTick, dropTick, expCutTick, fullLabel, rawName, idx, live1x));
                    idx++;
                }
            }

            // 3) MCSM Cut List shaded overlays (zero extra Flashback tracks!)
            List<CachedCut> cachedCuts = Collections.emptyList();
            if (doc != null && doc.cuts != null && !doc.cuts.isEmpty()) {
                cachedCuts = new ArrayList<>(doc.cuts.size());
                for (int ci = 0; ci < doc.cuts.size(); ci++) {
                    SidecarData.CutSpan cs = doc.cuts.get(ci);
                    if (cs == null || cs.end_tick <= cs.start_tick) continue;
                    double remSec = Math.max(0.0,
                            FlashbackBridge.videoSecondsAt(cs.end_tick) - FlashbackBridge.videoSecondsAt(cs.start_tick));
                    String lbl = (cs.enabled ? "[CUT -" : "[OFF -") + fmtMinSec(remSec) + "]";
                    cachedCuts.add(new CachedCut(cs.start_tick, cs.end_tick, cs.enabled, lbl));
                }
            }
            int pendingCutIn = McsmPanel.getPendingCutInTick();
            cached = new CachedOverlay(dayTxt, dayAccent, bars, cachedCuts, pendingCutIn);
        } catch (Throwable ignored) {}
    }

    private static boolean ensureRefl(Object drawList) {
        if (reflInit) return reflOk;
        synchronized (TimelineMusicOverlay.class) {
            if (reflInit) return reflOk;
            reflInit = true;
            try {
                Class<?> tw = Class.forName("com.moulberry.flashback.editor.ui.windows.TimelineWindow");
                fX = getStaticField(tw, "x");
                fY = getStaticField(tw, "y");
                fWidth = getStaticField(tw, "width");
                fHeight = getStaticField(tw, "height");
                fTimelineOffset = getStaticField(tw, "timelineOffset");
                fMinTicks = getStaticField(tw, "minTicks");
                fAvailableTicks = getStaticField(tw, "availableTicks");
                fTimelineWidth = getStaticField(tw, "timelineWidth");
                fTimestampHeight = getStaticField(tw, "timestampHeight");
                fMiddleY = getStaticField(tw, "middleY");
                fZoomBarHeight = getStaticField(tw, "zoomBarHeight");

                Class<?> dl = drawList.getClass();
                mPushClipRect = dl.getMethod("pushClipRect", float.class, float.class, float.class, float.class, boolean.class);
                mPopClipRect = dl.getMethod("popClipRect");
                mAddRectFilled = dl.getMethod("addRectFilled", float.class, float.class, float.class, float.class, int.class);
                mAddRect = dl.getMethod("addRect", float.class, float.class, float.class, float.class, int.class);
                mAddLine = dl.getMethod("addLine", float.class, float.class, float.class, float.class, int.class, float.class);
                mAddTriangleFilled = dl.getMethod("addTriangleFilled", float.class, float.class, float.class, float.class, float.class, float.class, int.class);
                mAddText = dl.getMethod("addText", float.class, float.class, int.class, String.class);

                reflOk = fX != null && fY != null && fTimelineOffset != null && fMinTicks != null
                        && fAvailableTicks != null && fTimelineWidth != null && fMiddleY != null;
            } catch (Throwable ignored) {
                reflOk = false;
            }
            return reflOk;
        }
    }

    private static Field getStaticField(Class<?> cls, String name) {
        try {
            Field f = cls.getDeclaredField(name);
            f.setAccessible(true);
            return f;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * Pure lock-free draw pass called inside {@code TimelineWindow}. Never touches {@code EditorState}.
     */
    public static void render(Object drawList) {
        if (!enabled || drawList == null) return;
        CachedOverlay snap = cached;
        if (snap == null) return;
        try {
            if (!ensureRefl(drawList)) return;

            float wx = fX.getFloat(null);
            float wy = fY.getFloat(null);
            float wh = fHeight != null ? fHeight.getFloat(null) : 140f;
            int tlOff = fTimelineOffset.getInt(null);
            int minT = fMinTicks.getInt(null);
            float availT = fAvailableTicks.getFloat(null);
            float tlW = fTimelineWidth.getFloat(null);
            int tsH = fTimestampHeight != null ? fTimestampHeight.getInt(null) : 18;
            int midY = fMiddleY.getInt(null);
            int zbH = fZoomBarHeight != null ? fZoomBarHeight.getInt(null) : 16;

            if (availT <= 0.5f || tlW <= 20f) return;

            // 1) Compact live Minecraft Day badge in the top-left header (left of the tick ruler)
            if (snap.dayTxt != null && tlOff >= 92) {
                float bx1 = wx + 6f;
                float by1 = wy + Math.max(2f, tsH - 14f);
                float bx2 = Math.min(wx + tlOff - 6f, bx1 + Math.max(82f, snap.dayTxt.length() * 6.5f + 12f));
                float by2 = by1 + 15f;
                mAddRectFilled.invoke(drawList, bx1, by1, bx2, by2, 0xD41C1610);
                mAddRectFilled.invoke(drawList, bx1, by1, bx1 + 2.5f, by2, snap.dayAccentCol);
                mAddRect.invoke(drawList, bx1, by1, bx2, by2, 0x66FFFFFF);
                mAddText.invoke(drawList, bx1 + 6f, by1 + 1f, 0xFFF5F8FF, snap.dayTxt);
            }

            if (snap.bars.isEmpty() && snap.cuts.isEmpty() && snap.pendingCutInTick < 0) return;

            float clipLeft = wx + tlOff;
            float clipRight = wx + tlOff + tlW;
            float tracksTop = wy + midY;
            float tracksBottom = Math.max(tracksTop + 18f, wy + wh - zbH);

            // Dock real-music bar(s) cleanly at the BOTTOM of the timeline track canvas (right above
            // the zoom scrollbar) and paint translucent crimson [CUT] overlays across the track canvas!
            mPushClipRect.invoke(drawList, clipLeft, tracksTop, clipRight, tracksBottom, true);
            try {
                // 2a) Red [CUT] zones (drawn underneath the bottom music bar)
                for (CachedCut c : snap.cuts) {
                    float cx1 = wx + tlOff + ((c.startTick - minT) / availT) * tlW;
                    float cx2 = wx + tlOff + ((c.endTick - minT) / availT) * tlW;
                    if (cx2 < clipLeft - 2f || cx1 > clipRight + 2f) continue;
                    float visX1 = Math.max(clipLeft, cx1);
                    float visX2 = Math.min(clipRight, Math.max(cx1 + 3f, cx2));

                    int fillCol = c.enabled ? 0x3E2222EE : 0x26666677;
                    int edgeCol = c.enabled ? 0xDD4444FF : 0x88888899;
                    int tagBg = c.enabled ? 0xE61E1438 : 0xCC24262E;
                    int tagTxt = c.enabled ? 0xFFCCCCFF : 0xFFBBBBCC;

                    mAddRectFilled.invoke(drawList, visX1, tracksTop, visX2, tracksBottom, fillCol);
                    // Crisp top stripe + start/end boundary lines
                    mAddRectFilled.invoke(drawList, visX1, tracksTop, visX2, tracksTop + 2.5f, edgeCol);
                    if (cx1 >= clipLeft && cx1 <= clipRight) {
                        mAddLine.invoke(drawList, cx1, tracksTop, cx1, tracksBottom, edgeCol, 1.8f);
                    }
                    if (cx2 >= clipLeft && cx2 <= clipRight) {
                        mAddLine.invoke(drawList, cx2, tracksTop, cx2, tracksBottom, edgeCol, 1.8f);
                    }
                    // Compact [CUT -M:SS] badge at top of cut zone
                    float availPx = visX2 - visX1;
                    if (availPx >= 36f) {
                        float tagW = Math.min(availPx - 2f, c.label.length() * 6.3f + 8f);
                        mAddRectFilled.invoke(drawList, visX1 + 1f, tracksTop + 3f, visX1 + 1f + tagW, tracksTop + 16f, tagBg);
                        if (availPx >= 46f) {
                            mAddText.invoke(drawList, visX1 + 4f, tracksTop + 3.5f, tagTxt, c.label);
                        }
                    }
                }

                // 2b) Pending Cut Start marker (after pressing I, before pressing O)
                if (snap.pendingCutInTick >= 0) {
                    float px = wx + tlOff + ((snap.pendingCutInTick - minT) / availT) * tlW;
                    if (px >= clipLeft && px <= clipRight) {
                        mAddLine.invoke(drawList, px, tracksTop, px, tracksBottom, 0xFF3388FF, 2.2f);
                        mAddRectFilled.invoke(drawList, px + 2f, tracksTop + 3f, px + 54f, tracksTop + 16f, 0xE6142038);
                        mAddText.invoke(drawList, px + 5f, tracksTop + 3.5f, 0xFF66BBFF, "CUT IN");
                    }
                }

                // 2c) Real 1.0x exported music bar(s) docked at the bottom
                float barH = 15f;
                for (int i = 0; i < snap.bars.size(); i++) {
                    CachedBar b = snap.bars.get(i);
                    float x1 = wx + tlOff + ((b.startTick - minT) / availT) * tlW;
                    float x2 = wx + tlOff + ((b.endTick - minT) / availT) * tlW;
                    if (x2 < clipLeft - 2f || x1 > clipRight + 2f) continue;

                    int ci = b.colorIdx % PILL_BG_COLS.length;
                    int bgCol = b.live1x ? 0xEB2E2412 : PILL_BG_COLS[ci];
                    int edgeCol = b.live1x ? 0xFF55DDFF : EDGE_COLS[ci];
                    int guideCol = b.live1x ? 0x6655DDFF : GUIDE_COLS[ci];

                    float by2 = tracksBottom - 3f - i * (barH + 2f);
                    float by1 = by2 - barH;
                    if (by1 < tracksTop + 2f) break;

                    float visX1 = Math.max(clipLeft, x1);
                    float visX2 = Math.min(clipRight, Math.max(x1 + 6f, x2));

                    // Crisp dark pill + bright left/top accent border (zero ruler ticks cutting through!)
                    mAddRectFilled.invoke(drawList, visX1, by1, visX2, by2, bgCol);
                    mAddRect.invoke(drawList, visX1, by1, visX2, by2, edgeCol);
                    mAddRectFilled.invoke(drawList, visX1, by1, visX2, by1 + 2.0f, edgeCol);

                    // Subtle vertical START & END guide lines rising cleanly across the track area
                    if (x1 >= clipLeft && x1 <= clipRight) {
                        mAddLine.invoke(drawList, x1, tracksTop, x1, by1, guideCol, 1.25f);
                        mAddRectFilled.invoke(drawList, x1, by1, x1 + 3.0f, by2, edgeCol);
                    }
                    if (x2 >= clipLeft && x2 <= clipRight) {
                        mAddLine.invoke(drawList, x2, tracksTop, x2, by1, guideCol, 1.25f);
                        mAddRectFilled.invoke(drawList, x2 - 2.5f, by1, x2, by2, edgeCol);
                    }

                    // Export Out cutoff marker if export ends before the song finishes
                    if (b.expCutTick > 0) {
                        float ex = wx + tlOff + ((b.expCutTick - minT) / availT) * tlW;
                        if (ex >= clipLeft && ex <= clipRight) {
                            mAddLine.invoke(drawList, ex, by1, ex, by2, 0xFF4455FF, 2.5f);
                        }
                    }

                    // Beat Drop gold guide + triangle marker
                    if (b.dropTick > 0) {
                        float dx = wx + tlOff + ((b.dropTick - minT) / availT) * tlW;
                        if (dx >= clipLeft && dx <= clipRight) {
                            mAddLine.invoke(drawList, dx, tracksTop, dx, by1, 0x7722DDFF, 1.5f);
                            mAddTriangleFilled.invoke(drawList,
                                    dx, by1 - 1f,
                                    dx - 4.5f, by1 + 5.5f,
                                    dx + 4.5f, by1 + 5.5f,
                                    0xFF22DDFF);
                        }
                    }

                    // Crisp label clamped inside visible pill
                    float availPx = visX2 - visX1 - 10f;
                    if (availPx >= 24f) {
                        int maxChars = Math.max(4, (int) (availPx / 6.3f));
                        String shown = b.label.length() > maxChars
                                ? (maxChars > 10 ? b.label.substring(0, maxChars - 2) + ".." : b.shortName.substring(0, Math.min(b.shortName.length(), maxChars)))
                                : b.label;
                        mAddText.invoke(drawList, visX1 + 6f, by1 + 2f, 0xFFF4FAFF, shown);
                    }
                }
            } finally {
                mPopClipRect.invoke(drawList);
            }
        } catch (Throwable ignored) {}
    }

    private static double resolvePlayableDurationSec(SidecarData.MusicConfig s) {
        if (s == null) return 0.0;
        double sp = (s.speed >= 0.5 && s.speed <= 2.0) ? s.speed : 1.0;
        if (s.clip_length > 0.1) {
            return s.clip_length / sp;
        }
        if (s.timeline_file != null && !s.timeline_file.isBlank()) {
            double tlDur = cachedFileDuration(s.timeline_file);
            if (tlDur > 0.1) return tlDur;
        }
        if (s.until != null && s.until > s.start + 0.1) {
            return s.until - s.start;
        }
        double totalSrc = (s.duration != null && s.duration > 0.1) ? s.duration : 0.0;
        if (totalSrc <= 0.1 && s.wav != null && !s.wav.isBlank()) {
            totalSrc = cachedFileDuration(s.wav);
        }
        if (totalSrc <= 0.1 && s.file != null && !s.file.isBlank()) {
            totalSrc = cachedFileDuration(s.file);
        }
        if (totalSrc <= 0.1) return 60.0;
        double rem = Math.max(0.5, totalSrc - Math.max(0.0, s.offset));
        return rem / sp;
    }

    private static double cachedFileDuration(String path) {
        if (path == null || path.isBlank()) return 0.0;
        Double cachedDur = DURATION_CACHE.get(path);
        if (cachedDur != null) return cachedDur;
        double dur = readWavDurationFast(path);
        if (dur <= 0.0) {
            try {
                double libDur = MusicLibrary.getDurationSec(path);
                if (libDur > 0.1) dur = libDur;
            } catch (Throwable ignored) {}
        }
        DURATION_CACHE.put(path, dur);
        return dur;
    }

    private static double lookupDropSec(SidecarData.MusicConfig s) {
        if (s == null || s.file == null || s.file.isBlank()) return 0.0;
        try {
            double d = MusicLibrary.getDropSec(s.file);
            if (d > 0.5) return d;
        } catch (Throwable ignored) {}
        return 0.0;
    }

    private static double readWavDurationFast(String path) {
        File f = new File(path);
        if (!f.isFile() || !path.toLowerCase(Locale.ROOT).endsWith(".wav")) return 0.0;
        try (RandomAccessFile raf = new RandomAccessFile(f, "r")) {
            if (raf.length() < 44) return 0.0;
            byte[] hdr = new byte[12];
            raf.readFully(hdr);
            if (hdr[0] != 'R' || hdr[1] != 'I' || hdr[2] != 'F' || hdr[3] != 'F') return 0.0;
            int byteRate = 0;
            long dataBytes = 0;
            long pos = 12;
            long len = raf.length();
            byte[] ch = new byte[8];
            while (pos + 8 <= len) {
                raf.seek(pos);
                raf.readFully(ch);
                String id = new String(ch, 0, 4);
                long sz = (ch[4] & 0xFFL) | ((ch[5] & 0xFFL) << 8) | ((ch[6] & 0xFFL) << 16) | ((ch[7] & 0xFFL) << 24);
                if ("fmt ".equals(id) && sz >= 16) {
                    byte[] fmt = new byte[16];
                    raf.readFully(fmt);
                    byteRate = (fmt[8] & 0xFF) | ((fmt[9] & 0xFF) << 8) | ((fmt[10] & 0xFF) << 16) | ((fmt[11] & 0xFF) << 24);
                } else if ("data".equals(id)) {
                    dataBytes = sz;
                    break;
                }
                pos += 8 + sz + (sz & 1L);
            }
            if (byteRate > 0 && dataBytes > 0) {
                return (double) dataBytes / (double) byteRate;
            }
        } catch (Throwable ignored) {}
        return 0.0;
    }

    public static void invalidateDurationCache(String path) {
        if (path != null) DURATION_CACHE.remove(path);
        lastRefreshMs = 0L;
    }

    private static String fmtMinSec(double sec) {
        int s = Math.max(0, (int) Math.round(sec));
        return String.format(Locale.ROOT, "%d:%02d", s / 60, s % 60);
    }
}
