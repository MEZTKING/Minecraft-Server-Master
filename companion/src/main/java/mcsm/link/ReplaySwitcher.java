package mcsm.link;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * Indexes all Flashback {@code .zip} replays in the current instance on a background thread so
 * {@link McsmPanel} can provide instant in-game {@code < Prev Rec / Next Rec >}, full replay
 * switching without leaving Flashback, and {@code Switch POV @ Same Timestamp} when another
 * player's recording overlaps the current playhead time.
 */
public final class ReplaySwitcher {
    private static final Pattern DT_DASH = Pattern.compile("(\\d{4})-(\\d{2})-(\\d{2})--(\\d{2})-(\\d{2})-(\\d{2})");
    private static final Pattern DT_SPACE = Pattern.compile("(\\d{4})-(\\d{2})-(\\d{2})[\\s_]+(\\d{2})[.:](\\d{2})(?:[.:](\\d{2}))?");
    private static final Pattern PAREN_PLAYER = Pattern.compile("\\(([A-Za-z0-9_]{3,16})\\)");

    public static final class ReplayEntry {
        public final Path path;
        public final String fileName;
        public final String uuid;
        public final String name;
        public final String player;
        public final int totalTicks;
        public final long startEpochMs;
        public final long endEpochMs;

        ReplayEntry(Path path, String fileName, String uuid, String name, String player,
                    int totalTicks, long startEpochMs) {
            this.path = path;
            this.fileName = fileName;
            this.uuid = uuid;
            this.name = name;
            this.player = player;
            this.totalTicks = Math.max(1, totalTicks);
            this.startEpochMs = startEpochMs;
            this.endEpochMs = startEpochMs > 0 ? (startEpochMs + this.totalTicks * 50L) : 0L;
        }
    }

    public static final class PovMatch {
        public final ReplayEntry entry;
        public final int targetTick;
        public final String label;

        PovMatch(ReplayEntry entry, int targetTick, String label) {
            this.entry = entry;
            this.targetTick = targetTick;
            this.label = label;
        }
    }

    private static volatile List<ReplayEntry> entries = Collections.emptyList();
    private static volatile long lastScanMs = 0L;
    private static volatile boolean scanning = false;

    private ReplaySwitcher() {}

    public static void ensureIndexed(boolean force) {
        long now = System.currentTimeMillis();
        if (scanning) return;
        if (!force && !entries.isEmpty() && now - lastScanMs < 15_000L) return;
        scanning = true;
        Thread t = new Thread(() -> {
            try {
                Path fbDir = FlashbackBridge.flashbackDataDir();
                if (fbDir == null) return;
                Path rdir = fbDir.resolve("replays");
                if (!Files.isDirectory(rdir)) return;
                List<ReplayEntry> found = new ArrayList<>();
                try (DirectoryStream<Path> ds = Files.newDirectoryStream(rdir, "*.zip")) {
                    for (Path p : ds) {
                        if (!Files.isRegularFile(p)) continue;
                        ReplayEntry e = inspectZip(p);
                        if (e != null) found.add(e);
                    }
                }
                found.sort(Comparator
                        .comparingLong((ReplayEntry e) -> e.startEpochMs > 0 ? e.startEpochMs : Long.MAX_VALUE)
                        .thenComparing(e -> e.fileName.toLowerCase(Locale.ROOT)));
                entries = Collections.unmodifiableList(found);
                lastScanMs = System.currentTimeMillis();
            } catch (Throwable ignored) {
            } finally {
                scanning = false;
            }
        }, "mcsm-replay-switcher-scan");
        t.setDaemon(true);
        t.start();
    }

    public static List<ReplayEntry> all() {
        ensureIndexed(false);
        return entries;
    }

    public static ReplayEntry currentEntry() {
        String curUid = FlashbackBridge.currentReplayUuid();
        String curName = FlashbackBridge.currentReplayName();
        List<ReplayEntry> list = all();
        if (curUid != null && !curUid.isBlank()) {
            for (ReplayEntry e : list) {
                if (curUid.equalsIgnoreCase(e.uuid)) return e;
            }
        }
        if (curName != null && !curName.isBlank()) {
            for (ReplayEntry e : list) {
                if (curName.equalsIgnoreCase(e.name) || curName.equalsIgnoreCase(e.fileName.replaceAll("\\.zip$", ""))) {
                    return e;
                }
            }
        }
        return null;
    }

    public static ReplayEntry adjacent(int delta) {
        List<ReplayEntry> list = all();
        if (list.size() < 2) return null;
        ReplayEntry cur = currentEntry();
        if (cur == null) return delta < 0 ? list.get(list.size() - 1) : list.get(0);
        int idx = -1;
        for (int i = 0; i < list.size(); i++) {
            if (list.get(i).path.equals(cur.path)) {
                idx = i;
                break;
            }
        }
        if (idx < 0) return null;
        int nextIdx = idx + (delta < 0 ? -1 : 1);
        if (nextIdx < 0 || nextIdx >= list.size()) return null;
        return list.get(nextIdx);
    }

    /**
     * Returns other recordings in this Flashback instance whose real-world time span overlaps the
     * currently open recording at {@code currentTick}, along with the exact matching tick to jump to.
     */
    public static List<PovMatch> overlappingPovs(int currentTick) {
        ReplayEntry cur = currentEntry();
        if (cur == null || cur.startEpochMs <= 0L) return Collections.emptyList();
        long curRealMs = cur.startEpochMs + Math.max(0, currentTick) * 50L;
        String curPlLow = cur.player != null ? cur.player.trim().toLowerCase(Locale.ROOT) : "";
        java.util.Set<String> seenPlayers = new java.util.HashSet<>();
        if (!curPlLow.isEmpty()) seenPlayers.add(curPlLow);
        List<PovMatch> out = new ArrayList<>();
        for (ReplayEntry e : all()) {
            if (e.path.equals(cur.path)) continue;
            if (cur.uuid != null && !cur.uuid.isBlank() && cur.uuid.equalsIgnoreCase(e.uuid)) continue;
            if (e.startEpochMs <= 0L || e.endEpochMs <= e.startEpochMs) continue;
            if (curRealMs >= e.startEpochMs && curRealMs <= e.endEpochMs) {
                String plLow = e.player != null ? e.player.trim().toLowerCase(Locale.ROOT) : "";
                if (!plLow.isEmpty() && !seenPlayers.add(plLow)) continue; // skip duplicate watch copies of same POV!
                int targetTick = (int) Math.max(0L, Math.min(e.totalTicks - 1L, (curRealMs - e.startEpochMs) / 50L));
                String who = !e.player.isEmpty() ? e.player : shortLabel(e.name, 16);
                out.add(new PovMatch(e, targetTick, who));
            }
        }
        return out;
    }

    public static void switchTo(ReplayEntry target, int seekTick) {
        if (target == null || !Files.exists(target.path)) return;
        McsmLink.switchReplayInGame(target.path, seekTick);
    }

    public static String shortLabel(String s, int maxLen) {
        if (s == null) return "";
        String t = s.trim();
        return t.length() <= maxLen ? t : (t.substring(0, Math.max(1, maxLen - 2)) + "..");
    }

    private static ReplayEntry inspectZip(Path zipPath) {
        try (ZipFile zf = new ZipFile(zipPath.toFile())) {
            ZipEntry ze = zf.getEntry("metadata.json");
            if (ze == null) return null;
            String raw = new String(zf.getInputStream(ze).readAllBytes(), StandardCharsets.UTF_8);
            JsonObject meta = JsonParser.parseString(raw).getAsJsonObject();
            String uuid = str(meta, "uuid");
            String fn = zipPath.getFileName().toString();
            String name = str(meta, "name");
            if (name.isEmpty()) name = fn.replaceAll("\\.zip$", "");
            int totalTicks = meta.has("total_ticks") ? meta.get("total_ticks").getAsInt() : 1;

            String player = str(meta, "mcsm_source_player");
            if (player.isEmpty()) {
                Matcher pm = PAREN_PLAYER.matcher(name);
                while (pm.find()) {
                    String g = pm.group(1);
                    if (!g.equalsIgnoreCase("watch") && !g.equalsIgnoreCase("copy")) {
                        player = g;
                    }
                }
            }

            long startMs = 0L;
            if (meta.has("mcsm_start_epoch_ms") && !meta.get("mcsm_start_epoch_ms").isJsonNull()) {
                startMs = meta.get("mcsm_start_epoch_ms").getAsLong();
            }
            if (startMs <= 0L) {
                ZipEntry mcprZe = zf.getEntry("mcpr_metaData.json");
                if (mcprZe != null) {
                    try {
                        String mraw = new String(zf.getInputStream(mcprZe).readAllBytes(), StandardCharsets.UTF_8);
                        JsonObject mobj = JsonParser.parseString(mraw).getAsJsonObject();
                        if (mobj.has("date") && !mobj.get("date").isJsonNull()) {
                            startMs = mobj.get("date").getAsLong();
                        }
                    } catch (Throwable ignored) {}
                }
            }
            if (startMs <= 0L) {
                startMs = parseEpochFromText(fn);
            }
            if (startMs <= 0L) {
                startMs = parseEpochFromText(name);
            }
            return new ReplayEntry(zipPath, fn, uuid, name, player, totalTicks, startMs);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static long parseEpochFromText(String text) {
        if (text == null || text.isEmpty()) return 0L;
        try {
            Matcher m = DT_DASH.matcher(text);
            if (m.find()) {
                LocalDateTime ldt = LocalDateTime.of(
                        Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)), Integer.parseInt(m.group(3)),
                        Integer.parseInt(m.group(4)), Integer.parseInt(m.group(5)), Integer.parseInt(m.group(6)));
                return ldt.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli();
            }
            Matcher m2 = DT_SPACE.matcher(text);
            if (m2.find()) {
                int sec = m2.group(6) != null ? Integer.parseInt(m2.group(6)) : 0;
                LocalDateTime ldt = LocalDateTime.of(
                        Integer.parseInt(m2.group(1)), Integer.parseInt(m2.group(2)), Integer.parseInt(m2.group(3)),
                        Integer.parseInt(m2.group(4)), Integer.parseInt(m2.group(5)), sec);
                return ldt.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli();
            }
        } catch (Throwable ignored) {}
        return 0L;
    }

    private static String str(JsonObject o, String k) {
        if (o == null || !o.has(k) || o.get(k).isJsonNull()) return "";
        try { return o.get(k).getAsString().trim(); } catch (Throwable ignored) { return ""; }
    }
}
