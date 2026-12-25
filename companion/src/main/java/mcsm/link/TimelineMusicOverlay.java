package mcsm.link;

import java.io.File;
import java.io.RandomAccessFile;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Draws real 1.0x exported music spans (accurately mapped through every Flashback timelapse and
 * normal-speed section via {@link FlashbackBridge#tickForVideoSeconds(double)}), beat drop ticks,
 * and a compact live Minecraft Day badge directly onto Flashback's native {@code TimelineWindow}.
 */
public final class TimelineMusicOverlay {
    private static volatile boolean enabled = true;
    private static volatile boolean reflInit = false;
    private static volatile boolean reflOk = false;

    // Flashback TimelineWindow static fields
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

    // Distinct ABGR colour palettes for stacked songs (ImDrawList uses ABGR: 0xAABBGGRR)
    private static final int[] FILL_COLS = {
            0xB855B82E, // emerald green
            0xB83399EE, // warm amber/gold
            0xB8DD66AA, // vivid violet
            0xB8CC9933, // cyan-teal
    };
    private static final int[] EDGE_COLS = {
            0xFF70EE45,
            0xFF45BBFF,
            0xFFFF88CC,
            0xFFFFCC44,
    };
    private static final int[] GUIDE_COLS = {
            0x4470EE45,
            0x4445BBFF,
            0x44FF88CC,
            0x44FFCC44,
    };

    private TimelineMusicOverlay() {}

    public static boolean isEnabled() { return enabled; }
    public static void setEnabled(boolean on) { enabled = on; }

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

    public static void render(Object drawList) {
        if (!enabled || drawList == null) return;
        try {
            if (!FlashbackBridge.isReplayOpen() || FlashbackBridge.isExporting()) return;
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

            // 1) Compact live Minecraft Day badge in the top-left of the timeline header (left of the tick ruler)
            FlashbackBridge.MinecraftDayInfo dayInfo = FlashbackBridge.currentMinecraftDayInfo();
            if (dayInfo != null && tlOff >= 92) {
                SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
                int dayOffset = (doc != null && doc.day_counter != null) ? doc.day_counter.day_offset : 0;
                long shownDay = Math.max(0L, dayInfo.day + dayOffset);
                String dayTxt = String.format(Locale.ROOT, "Day %d  %02d:%02d", shownDay, dayInfo.hour, dayInfo.minute);
                float bx1 = wx + 6f;
                float by1 = wy + Math.max(2f, tsH - 14f);
                float bx2 = Math.min(wx + tlOff - 6f, bx1 + Math.max(82f, dayTxt.length() * 6.5f + 12f));
                float by2 = by1 + 15f;
                int bgCol = 0xCC1E1810; // dark warm slate (ABGR)
                int accentCol = dayInfo.isNight ? 0xFFEEAA66 : (dayInfo.isDawnOrDusk ? 0xFF5599FF : 0xFF44CCFF);
                mAddRectFilled.invoke(drawList, bx1, by1, bx2, by2, bgCol);
                mAddRectFilled.invoke(drawList, bx1, by1, bx1 + 2.5f, by2, accentCol);
                mAddRect.invoke(drawList, bx1, by1, bx2, by2, 0x66FFFFFF);
                mAddText.invoke(drawList, bx1 + 6f, by1 + 1f, 0xFFF5F8FF, dayTxt);
            }

            // 2) Draw real 1.0x exported music span bar(s) directly along the timeline ruler & tracks
            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            if (doc == null || doc.songs == null || doc.songs.isEmpty()) return;

            float clipLeft = wx + tlOff;
            float clipRight = wx + tlOff + tlW;
            float tracksTop = wy + midY;
            float tracksBottom = Math.max(tracksTop + 12f, wy + wh - zbH);

            int totalTicks = Math.max(1, FlashbackBridge.totalTicks());
            int[] expRange = FlashbackBridge.exportRange();
            boolean hasExpRange = FlashbackBridge.hasExplicitExportRange() && expRange != null && expRange.length >= 2 && expRange[1] > expRange[0];
            boolean live1x = McsmPanel.isLive1xPreviewOn();

            mPushClipRect.invoke(drawList, clipLeft, wy, clipRight, tracksBottom, true);
            try {
                float barH = 13f;
                int drawnIdx = 0;
                for (int i = 0; i < doc.songs.size(); i++) {
                    SidecarData.MusicConfig s = doc.songs.get(i);
                    if (s == null) continue;
                    String tr = (s.track_name == null || s.track_name.isEmpty()) ? "mcsm music" : s.track_name;
                    int[] ticks = FlashbackBridge.getAudioTicksForTrack(tr);
                    int startTick;
                    if (ticks != null && ticks.length > 0) {
                        startTick = ticks[0];
                    } else if (s.start > 0.001) {
                        startTick = FlashbackBridge.tickForVideoSeconds(s.start);
                    } else {
                        startTick = hasExpRange ? expRange[0] : 0;
                    }

                    double startVidSec = FlashbackBridge.videoSecondsAt(startTick);
                    double realDurSec = resolvePlayableDurationSec(s);
                    if (realDurSec <= 0.1) continue;

                    double endVidSec = startVidSec + realDurSec;
                    double maxReplayVidSec = FlashbackBridge.videoSecondsAt(totalTicks);
                    boolean clippedByReplayEnd = endVidSec > maxReplayVidSec + 0.05;
                    int endTick = clippedByReplayEnd
                            ? totalTicks
                            : Math.min(totalTicks, FlashbackBridge.tickForVideoSeconds(endVidSec));
                    if (endTick <= startTick) endTick = Math.min(totalTicks, startTick + 1);

                    float x1 = wx + tlOff + ((startTick - minT) / availT) * tlW;
                    float x2 = wx + tlOff + ((endTick - minT) / availT) * tlW;
                    if (x2 < clipLeft - 2f || x1 > clipRight + 2f) {
                        drawnIdx++;
                        continue;
                    }

                    int ci = drawnIdx % FILL_COLS.length;
                    int fillCol = live1x ? 0xCC44AAEE : FILL_COLS[ci]; // bright gold-orange when 1x Live Preview is active
                    int edgeCol = live1x ? 0xFF55DDFF : EDGE_COLS[ci];
                    int guideCol = live1x ? 0x5555DDFF : GUIDE_COLS[ci];

                    // Place Song #1 cleanly right along the bottom of the ruler band; stack extra songs directly beneath
                    float by1 = Math.max(wy + tsH, tracksTop - barH - 1f) + drawnIdx * (barH + 1f);
                    float by2 = by1 + barH;

                    float visX1 = Math.max(clipLeft, x1);
                    float visX2 = Math.min(clipRight, Math.max(x1 + 4f, x2));

                    // Subtle translucent span tint down over the timeline tracks (very gentle so keyframes stay crisp)
                    mAddRectFilled.invoke(drawList, visX1, tracksTop, visX2, tracksBottom, (fillCol & 0x00FFFFFF) | 0x16000000);

                    // Main Real-Music ribbon bar
                    mAddRectFilled.invoke(drawList, visX1, by1, visX2, by2, fillCol);
                    mAddRect.invoke(drawList, visX1, by1, visX2, by2, edgeCol);

                    // Crisp vertical START line + play triangle
                    if (x1 >= clipLeft && x1 <= clipRight) {
                        mAddLine.invoke(drawList, x1, by1, x1, tracksBottom, guideCol, 1.5f);
                        mAddRectFilled.invoke(drawList, x1, by1, x1 + 2.5f, by2, edgeCol);
                    }
                    // Crisp vertical END line
                    if (x2 >= clipLeft && x2 <= clipRight) {
                        mAddLine.invoke(drawList, x2, by1, x2, tracksBottom, guideCol, 1.5f);
                        mAddRectFilled.invoke(drawList, x2 - 2.0f, by1, x2, by2, edgeCol);
                    }

                    // If Export Out cuts the song before it finishes, draw a clear red-orange cutoff marker
                    if (hasExpRange && expRange[1] > startTick && expRange[1] < endTick) {
                        float ex = wx + tlOff + ((expRange[1] - minT) / availT) * tlW;
                        if (ex >= clipLeft && ex <= clipRight) {
                            mAddLine.invoke(drawList, ex, by1, ex, by2, 0xFF4455FF, 2.5f);
                        }
                    }

                    // Optional Beat Drop diamond marker inside the real-music bar!
                    double dropSrcSec = lookupDropSec(s);
                    if (dropSrcSec > s.offset + 0.2) {
                        double sp = (s.speed >= 0.5 && s.speed <= 2.0) ? s.speed : 1.0;
                        double dropRelSec = (dropSrcSec - s.offset) / sp;
                        if (dropRelSec > 0.1 && dropRelSec < realDurSec - 0.1) {
                            int dropTick = FlashbackBridge.tickForVideoSeconds(startVidSec + dropRelSec);
                            float dx = wx + tlOff + ((dropTick - minT) / availT) * tlW;
                            if (dx >= clipLeft && dx <= clipRight) {
                                mAddLine.invoke(drawList, dx, by1, dx, tracksBottom, 0x6633DDFF, 1.5f);
                                mAddTriangleFilled.invoke(drawList,
                                        dx, by1 - 1f,
                                        dx - 4f, by1 + 5f,
                                        dx + 4f, by1 + 5f,
                                        0xFF22DDFF); // bright gold-yellow in ABGR
                            }
                        }
                    }

                    // Build concise, informative label clamped inside the visible bar
                    String rawName = (s.name != null && !s.name.isBlank()) ? s.name : tr;
                    rawName = rawName.replaceAll("\\.[^.]+$", "").trim();
                    if (rawName.length() > 26) rawName = rawName.substring(0, 25) + "...";
                    double endSongSec = s.offset + realDurSec * ((s.speed >= 0.5 && s.speed <= 2.0) ? s.speed : 1.0);
                    String rangeTxt = fmtMinSec(s.offset) + "->" + fmtMinSec(endSongSec);
                    String prefix = live1x ? "[1x MUSIC] " : "[REAL MUSIC] ";
                    String fullLabel = prefix + rawName + "  (" + rangeTxt + " · " + fmtMinSec(realDurSec) + " real)";
                    float availPx = visX2 - visX1 - 8f;
                    if (availPx >= 24f) {
                        int maxChars = Math.max(4, (int) (availPx / 6.3f));
                        String shown = fullLabel.length() > maxChars
                                ? (maxChars > 10 ? fullLabel.substring(0, maxChars - 2) + ".." : rawName.substring(0, Math.min(rawName.length(), maxChars)))
                                : fullLabel;
                        mAddText.invoke(drawList, visX1 + 5f, by1 + 0.5f, 0xFFFFFFFF, shown);
                    }
                    drawnIdx++;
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
        // Check rendered timeline WAV duration first (most exact since offset/speed/clip are already baked in!)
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
        if (totalSrc <= 0.1) return 60.0; // safe fallback if unprobed
        double rem = Math.max(0.5, totalSrc - Math.max(0.0, s.offset));
        return rem / sp;
    }

    private static double cachedFileDuration(String path) {
        if (path == null || path.isBlank()) return 0.0;
        Double cached = DURATION_CACHE.get(path);
        if (cached != null) return cached;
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

    /** Reads standard PCM WAV header in <0.1ms (zero external process, safe on render thread once per file). */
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
    }

    private static String fmtMinSec(double sec) {
        int s = Math.max(0, (int) Math.round(sec));
        return String.format(Locale.ROOT, "%d:%02d", s / 60, s % 60);
    }
}
