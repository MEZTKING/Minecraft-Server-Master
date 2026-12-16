package mcsm.link;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.network.chat.Style;
import net.minecraft.network.chat.TextColor;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Displays live MCSM edit details (status, note, keyframes, export range, song + exact part /
 * continuation, captions, and exported {@code .mp4}) directly inside Flashback's
 * {@code SelectReplayScreen}:
 * <ol>
 *   <li>Inline coloured summary appended onto Line 3 of every row ({@code ReplaySummary.getInfo()}).</li>
 *   <li>Multi-line hover breakdown appended to {@code ReplaySummary.getHoverInfo()}.</li>
 *   <li>Sleek right-side <b>MCSM Edit Details</b> card for the selected replay when screen space permits.</li>
 * </ol>
 *
 * <p>All disk reads are cached per UUID (refreshed at most every 2 seconds) so screen rendering stays
 * completely smooth across MC 1.21.5–26.2.
 */
public final class ReplayDetailsOverlay {
    private static final long CACHE_TTL_MS = 2000L;
    private static final Map<String, CachedInfo> CACHE = new ConcurrentHashMap<>();

    // Cached reflection for SelectReplayScreen + ReplaySummary + GuiGraphics/GuiGraphicsExtractor
    private static volatile boolean screenReflInit = false;
    private static Field fScreenList = null;
    private static Method mListGetEntry = null;
    private static Field fEntrySummary = null;
    private static Method mSummaryGetMeta = null;
    private static Method mSummaryGetId = null;
    private static Field fMetaUuid = null;

    private static volatile boolean gfxReflInit = false;
    private static Method mFill = null;
    private static Method mDrawString = null;

    private static final class CachedInfo {
        final long fetchedAtMs;
        final ReplayEditInfo info;

        CachedInfo(long fetchedAtMs, ReplayEditInfo info) {
            this.fetchedAtMs = fetchedAtMs;
            this.info = info;
        }
    }

    public static final class ReplayEditInfo {
        public boolean isCopy = false;
        public int seqOrder = 0;
        public String status = "";
        public String note = "";
        public String exportedFile = "";
        public int captions = 0;
        public int events = 0;
        public int totalKeyframes = 0;
        public int cameraKeyframes = 0;
        public String keyframesSummary = "";
        public int exportStartTick = -1;
        public int exportEndTick = -1;
        public String exportShort = "";
        public String exportRange = "";
        public String songName = "";
        public String songPart = "";
        public String songFull = "";
        public String loudnessLabel = "";
        public boolean isContinued = false;
        public String continuedFrom = "";

        public boolean hasAnything() {
            return seqOrder > 0 || !status.isEmpty() || !note.isEmpty() || !exportedFile.isEmpty()
                    || totalKeyframes > 0 || !songName.isEmpty() || captions > 0
                    || exportEndTick > exportStartTick;
        }
    }

    private ReplayDetailsOverlay() {}

    /** Appends a concise coloured MCSM edit summary right onto Flashback's Line 3 ("Duration: 10m"). */
    public static Component decorateInfoLine(Object replaySummary, Component baseInfo) {
        if (replaySummary == null || baseInfo == null) return baseInfo;
        try {
            String uuid = extractReplayUuid(replaySummary);
            if (uuid == null || uuid.isEmpty()) return baseInfo;
            ReplayEditInfo info = getCachedInfo(uuid);
            if (info == null || !info.hasAnything()) return baseInfo;

            MutableComponent out = baseInfo.copy();
            out.append(styled("  |  ", 0x6E7681));

            boolean added = false;
            if (info.seqOrder > 0) {
                out.append(styled(String.format(Locale.ROOT, "#%02d", info.seqOrder), 0xFFCC44));
                added = true;
            }
            if (!info.status.isEmpty()) {
                if (added) out.append(styled(" ", 0x6E7681));
                int stCol = ("Exported".equalsIgnoreCase(info.status) || "Done".equalsIgnoreCase(info.status))
                        ? 0x55FF88 : 0xFFCC44;
                out.append(styled("[" + info.status + "]", stCol));
                added = true;
            }
            if (info.cameraKeyframes > 0) {
                if (added) out.append(styled(" · ", 0x6E7681));
                out.append(styled(info.cameraKeyframes + " Cam", 0x77DDFF));
                added = true;
            } else if (info.totalKeyframes > 0) {
                if (added) out.append(styled(" · ", 0x6E7681));
                out.append(styled(info.totalKeyframes + " KF", 0x77DDFF));
                added = true;
            }
            if (!info.exportShort.isEmpty()) {
                if (added) out.append(styled(" · ", 0x6E7681));
                out.append(styled("Exp " + info.exportShort, 0xB8C2D4));
                added = true;
            }
            if (!info.songName.isEmpty()) {
                if (added) out.append(styled(" · ", 0x6E7681));
                String sShort = shortSongTitle(info.songName, 18);
                String prefix = info.isContinued ? "\u21AA " : "";
                String seg = info.songPart.isEmpty() ? "" : (" [" + info.songPart + "]");
                out.append(styled(prefix + sShort + seg, 0xFFD966));
                added = true;
            }
            if (!info.note.isEmpty()) {
                if (added) out.append(styled(" · ", 0x6E7681));
                String n = info.note.replace('\n', ' ').trim();
                if (n.length() > 22) n = n.substring(0, 21) + "...";
                out.append(styled("\"" + n + "\"", 0xFFE8A3));
            }
            return out;
        } catch (Throwable ignored) {
            return baseInfo;
        }
    }

    /** Appends multi-line MCSM edit details onto Flashback's row hover tooltip. */
    public static Component decorateHoverInfo(Object replaySummary, Component baseHover) {
        if (replaySummary == null) return baseHover;
        try {
            String uuid = extractReplayUuid(replaySummary);
            if (uuid == null || uuid.isEmpty()) return baseHover;
            ReplayEditInfo info = getCachedInfo(uuid);
            if (info == null || !info.hasAnything()) return baseHover;

            MutableComponent out = baseHover != null ? baseHover.copy().append(Component.literal("\n")) : Component.empty();
            out.append(styled("MCSM Edit Details:", 0x77DDFF));
            if (info.seqOrder > 0) {
                out.append(styled(String.format(Locale.ROOT, "\nSequence: #%02d", info.seqOrder), 0xFFCC44));
            }
            if (!info.status.isEmpty()) {
                out.append(styled("\nStatus: " + info.status + (info.isCopy ? " (Safe Copy)" : ""), 0x55FF88));
            } else if (info.isCopy) {
                out.append(styled("\nSafe Copy (original untouched)", 0x55FF88));
            }
            if (!info.keyframesSummary.isEmpty()) {
                out.append(styled("\nKeyframes: " + info.keyframesSummary, 0xD8E2F0));
            }
            if (!info.exportRange.isEmpty()) {
                out.append(styled("\nExport: " + info.exportRange, 0xD8E2F0));
            }
            if (!info.songFull.isEmpty()) {
                String ld = info.loudnessLabel.isEmpty() ? "" : (" (" + info.loudnessLabel + ")");
                out.append(styled("\nSong: " + info.songFull + ld, 0xFFD966));
            }
            if (!info.continuedFrom.isEmpty()) {
                out.append(styled("\nContinued from: " + shortReplayName(info.continuedFrom, 34), 0x88DDFF));
            }
            if (info.captions > 0) {
                out.append(styled("\nCaptions: " + info.captions, 0xD8E2F0));
            }
            if (!info.exportedFile.isEmpty()) {
                out.append(styled("\nExported: " + info.exportedFile, 0x55FF88));
            }
            if (!info.note.isEmpty()) {
                out.append(styled("\nNote: " + info.note.replace('\n', ' ').trim(), 0xFFE8A3));
            }
            return out;
        } catch (Throwable ignored) {
            return baseHover;
        }
    }

    /** Draws a sleek non-overlapping MCSM Edit Details card on the right side of Flashback's SelectReplayScreen. */
    public static void renderSelectReplayCard(Object screen, Object guiGraphics) {
        if (screen == null || guiGraphics == null) return;
        try {
            if (!"com.moulberry.flashback.screen.select_replay.SelectReplayScreen".equals(screen.getClass().getName())) {
                return;
            }
            Object summary = getSelectedSummary(screen);
            if (summary == null) return;
            String uuid = extractReplayUuid(summary);
            if (uuid == null || uuid.isEmpty()) return;
            ReplayEditInfo info = getCachedInfo(uuid);
            if (info == null) return;

            Minecraft mc = Minecraft.getInstance();
            Font font = mc.font;
            if (font == null) return;
            int screenW = mc.getWindow().getGuiScaledWidth();
            int screenH = mc.getWindow().getGuiScaledHeight();

            // Flashback's replay list is centered (~270px wide); only render side card when open space exists
            int listRight = (screenW / 2) + 142;
            int rightSpace = screenW - listRight - 8;
            if (rightSpace < 130) return;

            resolveGfxMethods(guiGraphics.getClass());
            if (mFill == null || mDrawString == null) return;

            int cardW = Math.min(220, rightSpace - 4);
            int pad = 7;
            int maxW = cardW - pad * 2 - 4;

            List<CardLine> lines = new ArrayList<>();
            lines.add(new CardLine("MCSM EDIT DETAILS", 0xFF77DDFF));
            String badge = info.isCopy ? "SAFE COPY" : "ORIGINAL (read-only)";
            int badgeCol = info.isCopy ? 0xFF55FF88 : 0xFFFF9955;
            if (info.seqOrder > 0) {
                badge = String.format(Locale.ROOT, "#%02d  ", info.seqOrder) + badge;
            }
            if (!info.status.isEmpty()) {
                badge += "  [" + info.status + "]";
            }
            lines.add(new CardLine(badge, badgeCol));

            if (!info.hasAnything()) {
                lines.add(new CardLine("No edits yet", 0xFF9AA5B4));
            } else {
                if (!info.keyframesSummary.isEmpty()) {
                    addWrapped(lines, font, "Keyframes: " + info.keyframesSummary, maxW, 0xFFDCE6F2);
                }
                if (!info.exportRange.isEmpty()) {
                    addWrapped(lines, font, "Export: " + info.exportRange, maxW, 0xFFDCE6F2);
                }
                if (!info.songFull.isEmpty()) {
                    String prefix = info.isContinued ? "\u21AA " : "";
                    String ld = info.loudnessLabel.isEmpty() ? "" : (" (" + info.loudnessLabel + ")");
                    addWrapped(lines, font, "Song: " + prefix + info.songFull + ld, maxW, 0xFFFFD966);
                }
                if (!info.continuedFrom.isEmpty()) {
                    addWrapped(lines, font, "From: " + shortReplayName(info.continuedFrom, 32), maxW, 0xFF88DDFF);
                }
                if (info.captions > 0 || info.events > 0) {
                    lines.add(new CardLine("Captions: " + info.captions + "  |  Events: " + info.events, 0xFFB8C4D4));
                }
                if (!info.exportedFile.isEmpty()) {
                    addWrapped(lines, font, "Exported: " + info.exportedFile, maxW, 0xFF55FF88);
                }
                if (!info.note.isEmpty()) {
                    addWrapped(lines, font, "Note: " + info.note.replace('\n', ' ').trim(), maxW, 0xFFFFE8A3);
                }
            }

            int lineH = 10;
            int cardH = pad * 2 + lines.size() * lineH;
            int x = listRight + 4;
            int y = Math.max(38, Math.min(screenH - cardH - 58, 56));

            // Translucent glass background + accent stripe + subtle border
            fill(guiGraphics, x, y, x + cardW, y + cardH, 0xCC10141E);
            fill(guiGraphics, x, y, x + 3, y + cardH, info.isCopy ? 0xFF55FF88 : 0xFFFFCC44);
            fill(guiGraphics, x, y, x + cardW, y + 1, 0x55FFFFFF);
            fill(guiGraphics, x, y + cardH - 1, x + cardW, y + cardH, 0x55FFFFFF);

            int ty = y + pad;
            for (CardLine cl : lines) {
                drawText(guiGraphics, font, cl.text, x + pad + 3, ty, cl.argb);
                ty += lineH;
            }
        } catch (Throwable ignored) {}
    }

    private record CardLine(String text, int argb) {}

    private static void addWrapped(List<CardLine> out, Font font, String text, int maxW, int argb) {
        if (text == null || text.isEmpty()) return;
        String[] words = text.split("\\s+");
        StringBuilder cur = new StringBuilder();
        for (String w : words) {
            if (cur.length() == 0) {
                cur.append(trimToWidth(font, w, maxW));
            } else if (font.width(cur + " " + w) <= maxW) {
                cur.append(' ').append(w);
            } else {
                out.add(new CardLine(cur.toString(), argb));
                cur.setLength(0);
                cur.append(trimToWidth(font, w, maxW));
            }
        }
        if (cur.length() > 0) {
            out.add(new CardLine(cur.toString(), argb));
        }
    }

    private static String trimToWidth(Font font, String s, int maxW) {
        if (font.width(s) <= maxW) return s;
        String t = s;
        while (t.length() > 3 && font.width(t + "...") > maxW) {
            t = t.substring(0, t.length() - 1);
        }
        return t + "...";
    }

    private static MutableComponent styled(String text, int rgb) {
        return Component.literal(text).setStyle(Style.EMPTY.withColor(TextColor.fromRgb(rgb)));
    }

    private static ReplayEditInfo getCachedInfo(String uuid) {
        long now = System.currentTimeMillis();
        CachedInfo c = CACHE.get(uuid);
        if (c != null && now - c.fetchedAtMs < CACHE_TTL_MS) {
            return c.info;
        }
        ReplayEditInfo loaded = loadFromDisk(uuid);
        CACHE.put(uuid, new CachedInfo(now, loaded));
        return loaded;
    }

    private static ReplayEditInfo loadFromDisk(String uuid) {
        ReplayEditInfo info = new ReplayEditInfo();
        Path fbDir = FlashbackBridge.flashbackDataDir();
        info.isCopy = FlashbackBridge.isRegisteredCopy(uuid);

        // 1. Read MCSM sidecar (<flashback>/mcsm/<uuid>.json)
        Path sidecar = fbDir.resolve("mcsm").resolve(uuid + ".json");
        SidecarData.MusicConfig primarySong = null;
        if (Files.isRegularFile(sidecar)) {
            try {
                SidecarData.PanelDoc doc = SidecarData.load(sidecar, uuid, "");
                if (doc != null) {
                    doc.normalize();
                    if (doc.copy) info.isCopy = true;
                    info.seqOrder = Math.max(0, doc.seq_order);
                    info.status = doc.status != null ? doc.status.trim() : "";
                    info.note = doc.note != null ? doc.note.trim() : "";
                    if (doc.exported_file != null && !doc.exported_file.isBlank()) {
                        Path ep = ExportHelper.safePath(doc.exported_file);
                        info.exportedFile = (ep != null && ep.getFileName() != null)
                                ? ep.getFileName().toString() : doc.exported_file;
                    }
                    info.captions = doc.captions != null ? doc.captions.size() : 0;
                    info.events = doc.events != null ? doc.events.size() : 0;
                    if (doc.songs != null && !doc.songs.isEmpty()) {
                        primarySong = doc.songs.get(0);
                    } else if (doc.music != null) {
                        primarySong = doc.music;
                    }
                }
            } catch (Throwable ignored) {}
        }

        // 2. Read Flashback editor_states/<uuid>.json (keyframes, export range, audio start tick)
        int audioStartTick = -1;
        Path edPath = fbDir.resolve("editor_states").resolve(uuid + ".json");
        if (Files.isRegularFile(edPath)) {
            try {
                JsonObject root = JsonParser.parseString(Files.readString(edPath, StandardCharsets.UTF_8)).getAsJsonObject();
                JsonArray scenes = root.has("scenes") && root.get("scenes").isJsonArray()
                        ? root.getAsJsonArray("scenes") : null;
                if (scenes != null && !scenes.isEmpty()) {
                    int idx = root.has("sceneIndex") ? root.get("sceneIndex").getAsInt() : 0;
                    if (idx < 0 || idx >= scenes.size()) idx = 0;
                    JsonObject sc = scenes.get(idx).getAsJsonObject();
                    if (sc.has("exportStartTicks") && sc.has("exportEndTicks")) {
                        int es = sc.get("exportStartTicks").getAsInt();
                        int ee = sc.get("exportEndTicks").getAsInt();
                        if (es >= 0 && ee > es) {
                            info.exportStartTick = es;
                            info.exportEndTick = ee;
                            double sec = (ee - es) / 20.0;
                            info.exportShort = fmtTicks(ee - es);
                            info.exportRange = String.format(Locale.ROOT, "%s -> %s (%.1fs)", fmtTicks(es), fmtTicks(ee), sec);
                        }
                    }
                    if (sc.has("keyframeTracks") && sc.get("keyframeTracks").isJsonArray()) {
                        Map<String, Integer> counts = new LinkedHashMap<>();
                        for (JsonElement el : sc.getAsJsonArray("keyframeTracks")) {
                            if (!el.isJsonObject()) continue;
                            JsonObject tr = el.getAsJsonObject();
                            String kt = tr.has("keyframeType") ? tr.get("keyframeType").getAsString().toUpperCase(Locale.ROOT) : "OTHER";
                            if (!tr.has("keyframesByTick") || !tr.get("keyframesByTick").isJsonObject()) continue;
                            JsonObject kfs = tr.getAsJsonObject("keyframesByTick");
                            int n = kfs.size();
                            if (n <= 0) continue;
                            info.totalKeyframes += n;
                            if (kt.contains("CAMERA") || kt.equals("TRACK_ENTITY")) info.cameraKeyframes += n;
                            counts.merge(prettyKf(kt), n, Integer::sum);
                            if ("AUDIO".equals(kt)) {
                                for (String tk : kfs.keySet()) {
                                    try {
                                        int t = Integer.parseInt(tk);
                                        if (audioStartTick < 0 || t < audioStartTick) audioStartTick = t;
                                    } catch (NumberFormatException ignored) {}
                                }
                            }
                        }
                        if (!counts.isEmpty()) {
                            StringBuilder sb = new StringBuilder();
                            int shown = 0;
                            for (var e : counts.entrySet()) {
                                if (shown++ > 0) sb.append(", ");
                                sb.append(e.getKey()).append(" x").append(e.getValue());
                                if (shown >= 3) break;
                            }
                            info.keyframesSummary = sb.toString();
                        }
                    }
                }
            } catch (Throwable ignored) {}
        }

        // 3. Format Song & exact segment + continuation
        if (primarySong != null && ((primarySong.name != null && !primarySong.name.isBlank())
                || (primarySong.file != null && !primarySong.file.isBlank()))) {
            info.songName = (primarySong.name != null && !primarySong.name.isBlank())
                    ? primarySong.name
                    : Path.of(primarySong.file).getFileName().toString();
            double off = Math.max(0.0, primarySong.offset);
            double spd = Math.max(0.5, primarySong.speed);
            double endSec = -1.0;
            if (primarySong.clip_length > 0.05) {
                endSec = off + primarySong.clip_length * spd;
            } else if (audioStartTick >= 0 && info.exportEndTick > audioStartTick) {
                endSec = off + ((info.exportEndTick - audioStartTick) / 20.0) * spd;
            } else if (info.exportEndTick > info.exportStartTick && info.exportStartTick >= 0) {
                endSec = off + ((info.exportEndTick - info.exportStartTick) / 20.0) * spd;
            } else if (primarySong.duration != null && primarySong.duration > 0) {
                endSec = primarySong.duration;
            }
            if (endSec > 0 && primarySong.duration != null && primarySong.duration > 0 && endSec > primarySong.duration) {
                endSec = primarySong.duration;
            }
            info.continuedFrom = primarySong.continued_from != null ? primarySong.continued_from.trim() : "";
            info.isContinued = !info.continuedFrom.isEmpty() || off > 0.05;
            info.songPart = endSec >= off
                    ? (fmtSongSec(off) + "->" + fmtSongSec(endSec))
                    : ("@" + fmtSongSec(off));
            String durStr = (primarySong.duration != null && primarySong.duration > 0)
                    ? (" / " + fmtSongSec(primarySong.duration)) : "";
            info.songFull = shortSongTitle(info.songName, 26) + " [" + info.songPart + durStr + "]";
            if (primarySong.volume <= 0.0005) {
                info.loudnessLabel = "Muted";
            } else if (primarySong.measured_rms_db != null) {
                double normDb = 0.0;
                if (primarySong.normalize && primarySong.measured_peak_db != null && primarySong.measured_peak_db > -60.0) {
                    normDb = Math.min(12.0, (20.0 * Math.log10(0.92)) - primarySong.measured_peak_db);
                }
                double outDb = primarySong.measured_rms_db + normDb + 20.0 * Math.log10(primarySong.volume);
                info.loudnessLabel = String.format(Locale.ROOT, "%.0f dB", outDb);
            } else {
                long pct = Math.round(Math.pow(Math.max(0.0, Math.min(1.0, primarySong.volume)), 1.0 / 2.5) * 100.0);
                info.loudnessLabel = pct + "%";
            }
        }

        return info;
    }

    private static String prettyKf(String raw) {
        return switch (raw) {
            case "CAMERA" -> "Camera";
            case "CAMERA_ORBIT" -> "Orbit";
            case "TRACK_ENTITY" -> "Track";
            case "CAMERA_SHAKE" -> "Shake";
            case "FOV" -> "FOV";
            case "SPEED", "TICKRATE" -> "Speed";
            case "TIMELAPSE" -> "Timelapse";
            case "TIME_OF_DAY" -> "Time";
            case "FREEZE" -> "Freeze";
            case "AUDIO" -> "Audio";
            default -> raw.substring(0, 1) + raw.substring(1).toLowerCase(Locale.ROOT);
        };
    }

    private static String fmtTicks(int ticks) {
        int totalSec = Math.max(0, ticks / 20);
        return String.format(Locale.ROOT, "%02d:%02d", totalSec / 60, totalSec % 60);
    }

    private static String fmtSongSec(double sec) {
        if (sec < 0) return "?";
        int mins = (int) Math.floor(sec / 60.0);
        double rem = sec - mins * 60.0;
        if (Math.abs(rem - Math.round(rem)) < 0.05) {
            return String.format(Locale.ROOT, "%d:%02d", mins, (int) Math.round(rem));
        }
        return String.format(Locale.ROOT, "%d:%04.1f", mins, rem);
    }

    private static String shortSongTitle(String raw, int maxLen) {
        if (raw == null) return "";
        String s = raw.replaceAll("\\.[^.]+$", "").replaceAll("^\\d{1,3}\\s*(?:[-.]\\s*)?", "").trim();
        if (s.contains(" - ")) {
            String[] parts = s.split(" - ", 2);
            if (parts[1].trim().length() >= 3) s = parts[1].trim();
        }
        return s.length() > maxLen ? s.substring(0, maxLen - 1) + "..." : s;
    }

    private static String shortReplayName(String raw, int maxLen) {
        if (raw == null) return "";
        String s = raw.replaceAll("^\\d{4}[-.]\\d{2}[-.]\\d{2}(?:[T _-]+\\d{2}[.:_-]\\d{2})?\\s*[—\\-–]*\\s*", "").trim();
        if (s.isEmpty()) s = raw.trim();
        return s.length() > maxLen ? s.substring(0, maxLen - 1) + "..." : s;
    }

    private static String extractReplayUuid(Object summary) {
        ensureScreenRefl(null, summary);
        try {
            if (mSummaryGetMeta != null && fMetaUuid != null) {
                Object meta = mSummaryGetMeta.invoke(summary);
                if (meta != null) {
                    Object id = fMetaUuid.get(meta);
                    if (id != null) return String.valueOf(id);
                }
            }
            if (mSummaryGetId != null) {
                Object id = mSummaryGetId.invoke(summary);
                if (id != null) return String.valueOf(id);
            }
        } catch (Throwable ignored) {}
        return null;
    }

    private static Object getSelectedSummary(Object screen) {
        ensureScreenRefl(screen, null);
        try {
            if (fScreenList == null || mListGetEntry == null || fEntrySummary == null) return null;
            Object list = fScreenList.get(screen);
            if (list == null) return null;
            Object entry = mListGetEntry.invoke(list);
            if (entry == null) return null;
            return fEntrySummary.get(entry);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void ensureScreenRefl(Object screen, Object summary) {
        if (screenReflInit && (screen == null || fScreenList != null) && (summary == null || mSummaryGetMeta != null)) {
            return;
        }
        try {
            if (screen != null && fScreenList == null) {
                fScreenList = screen.getClass().getDeclaredField("list");
                fScreenList.setAccessible(true);
                Class<?> listCls = fScreenList.getType();
                mListGetEntry = listCls.getMethod("getReplayListEntry");
                Class<?> entryCls = mListGetEntry.getReturnType();
                fEntrySummary = entryCls.getDeclaredField("summary");
                fEntrySummary.setAccessible(true);
            }
            if (summary != null && mSummaryGetMeta == null) {
                Class<?> sumCls = summary.getClass();
                mSummaryGetMeta = sumCls.getMethod("getReplayMetadata");
                mSummaryGetId = sumCls.getMethod("getReplayId");
                Class<?> metaCls = mSummaryGetMeta.getReturnType();
                fMetaUuid = metaCls.getField("replayIdentifier");
            }
            if (fScreenList != null && mSummaryGetMeta != null) screenReflInit = true;
        } catch (Throwable ignored) {}
    }

    private static void resolveGfxMethods(Class<?> gfxClass) {
        if (gfxReflInit) return;
        synchronized (ReplayDetailsOverlay.class) {
            if (gfxReflInit) return;
            for (String n : new String[]{"fill", "method_25294"}) {
                try {
                    mFill = gfxClass.getMethod(n, int.class, int.class, int.class, int.class, int.class);
                    break;
                } catch (NoSuchMethodException ignored) {}
            }
            for (String n : new String[]{"drawString", "text", "method_51433"}) {
                try {
                    mDrawString = gfxClass.getMethod(n, Font.class, String.class, int.class, int.class, int.class, boolean.class);
                    break;
                } catch (NoSuchMethodException ignored) {}
            }
            gfxReflInit = true;
        }
    }

    private static void fill(Object gfx, int x1, int y1, int x2, int y2, int argb) {
        try { mFill.invoke(gfx, x1, y1, x2, y2, argb); } catch (Throwable ignored) {}
    }

    private static void drawText(Object gfx, Font font, String text, int x, int y, int argb) {
        try { mDrawString.invoke(gfx, font, text, x, y, argb, true); } catch (Throwable ignored) {}
    }
}
