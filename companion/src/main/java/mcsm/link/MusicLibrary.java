package mcsm.link;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioSystem;
import javax.sound.sampled.DataLine;
import javax.sound.sampled.FloatControl;
import javax.sound.sampled.SourceDataLine;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Reads MCSM Desktop's indexed local music library ({@code %APPDATA%\mcsm\music_index.json},
 * {@code music_copyright.json}, and {@code music_prefs.json}) so creators can browse, filter,
 * sort, audition, favorite, and 1-click attach all available music right inside Flashback's
 * floating MCSM panel — matching the desktop Pick / Suggest Music workflow.
 */
public final class MusicLibrary {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();
    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-music-lib");
        t.setDaemon(true);
        return t;
    });
    private static final ExecutorService PREVIEW_WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "mcsm-music-preview");
        t.setDaemon(true);
        return t;
    });

    public static final String[] VIBE_IDS = {"epic", "hype", "emotional", "adventure", "tense", "chill", "chaotic"};
    public static final String[] VIBE_LABELS = {"Epic", "Hype", "Emotional", "Adventure", "Tense", "Chill", "Chaotic"};

    public static final class Track {
        public String path = "";
        public String normPath = "";
        public String baseLower = "";
        public String title = "";
        public String artist = "";
        public String category = "Other";
        public String folder = "";
        public double durationSec = 0.0;
        public double bpm = 0.0;
        public double dropSec = 0.0;
        public boolean customDrop = false;
        public double instrumental = 0.0;
        public String topVibe = "adventure";
        public Map<String, Double> vibes = new HashMap<>();
        public String ytStatus = "";       // "", "safe", "claimed", "region_blocked", "blocked"
        public String ytNote = "";         // e.g. "Japan, Russia"
        public boolean favorite = false;
        public String searchBlob = "";

        public double vibeScore(String vibeId) {
            if (vibeId == null || vibeId.isEmpty() || "all".equals(vibeId)) {
                double best = 50.0;
                for (double v : vibes.values()) if (v > best) best = v;
                return best;
            }
            return vibes.getOrDefault(vibeId, 0.0);
        }

        public double matchScore(String vibeId) {
            double sc = vibeScore(vibeId);
            if (favorite) sc += 10.0;
            if ("safe".equals(ytStatus)) sc += 6.0;
            else if ("claimed".equals(ytStatus)) sc += 1.0;
            else if ("region_blocked".equals(ytStatus)) sc -= 5.0;
            else if ("blocked".equals(ytStatus)) sc -= 40.0;
            return Math.max(0.0, Math.min(99.0, sc));
        }

        public int ytSortRank() {
            return switch (ytStatus) {
                case "safe" -> 0;
                case "claimed" -> 1;
                case "region_blocked" -> 2;
                case "" -> 3;
                case "blocked" -> 4;
                default -> 3;
            };
        }

        public String ytShortTag() {
            return switch (ytStatus) {
                case "safe" -> "[SAFE]";
                case "claimed" -> "[OK]";
                case "region_blocked" -> "[REG]";
                case "blocked" -> "[BLK]";
                default -> "[--]";
            };
        }
    }

    private static volatile boolean loadAttempted = false;
    private static volatile boolean loading = false;
    private static volatile String statusMsg = "";
    private static volatile List<Track> allTracks = Collections.emptyList();
    private static volatile List<String> categories = Collections.singletonList("All");
    private static volatile Set<String> hiddenCategories = Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());
    private static volatile int revision = 0;

    // Full-song streaming audition preview state (zero-latency SourceDataLine + seek)
    private static final AtomicInteger PREVIEW_GEN = new AtomicInteger(0);
    private static volatile SourceDataLine previewLine = null;
    private static volatile Process previewProc = null;
    private static volatile Track previewCurrentTrack = null;
    private static volatile String previewTrackPath = "";
    private static volatile String previewStatus = "";
    private static volatile boolean previewBusy = false;
    private static volatile boolean previewPlaying = false;
    private static volatile double previewStartSec = 0.0;
    private static volatile double previewDurationSec = 0.0;
    private static volatile long previewBytesWritten = 0L;
    private static volatile float previewVolumePct = 30.0f;

    private MusicLibrary() {}

    public static Path appDataMcsmDir() {
        String appdata = System.getenv("APPDATA");
        if (appdata != null && !appdata.isBlank()) {
            return Path.of(appdata, "mcsm");
        }
        return Path.of(System.getProperty("user.home", "."), ".config", "mcsm");
    }

    public static void ensureLoadedAsync() {
        if (loadAttempted || loading) return;
        reloadAsync();
    }

    public static void reloadAsync() {
        if (loading) return;
        loadAttempted = true;
        loading = true;
        statusMsg = "Loading MCSM music library...";
        WORKER.submit(() -> {
            try {
                loadFromDisk();
            } catch (Throwable t) {
                statusMsg = "Could not load music index: " + t.getMessage();
            } finally {
                loading = false;
            }
        });
    }

    public static boolean isLoading() { return loading; }
    public static String getStatusMsg() { return statusMsg; }
    public static int getRevision() { return revision; }
    public static int getTotalCount() { return allTracks.size(); }
    public static List<String> getCategories() { return categories; }

    public static boolean isCategoryHidden(String cat) {
        return cat != null && !cat.isBlank() && hiddenCategories.contains(cat.trim().toLowerCase(Locale.ROOT));
    }

    public static int getHiddenCategoryCount() {
        return hiddenCategories.size();
    }

    public static void toggleCategoryHidden(String cat) {
        if (cat == null || cat.isBlank() || "All".equalsIgnoreCase(cat.trim())) return;
        String key = cat.trim().toLowerCase(Locale.ROOT);
        if (!hiddenCategories.remove(key)) {
            hiddenCategories.add(key);
        }
        revision++;
        saveHiddenCategoriesAsync();
    }

    public static void clearHiddenCategories() {
        if (hiddenCategories.isEmpty()) return;
        hiddenCategories.clear();
        revision++;
        saveHiddenCategoriesAsync();
    }

    private static void saveHiddenCategoriesAsync() {
        final List<String> snapshot = new ArrayList<>(hiddenCategories);
        Collections.sort(snapshot);
        WORKER.submit(() -> {
            try {
                Path dir = appDataMcsmDir();
                Files.createDirectories(dir);
                Path prefsPath = dir.resolve("music_prefs.json");
                JsonObject root = new JsonObject();
                if (Files.isRegularFile(prefsPath)) {
                    try {
                        root = JsonParser.parseString(Files.readString(prefsPath, StandardCharsets.UTF_8)).getAsJsonObject();
                    } catch (Throwable ignored) {}
                }
                JsonArray arr = new JsonArray();
                for (String c : snapshot) arr.add(c);
                root.add("hidden_categories", arr);
                Path tmp = prefsPath.resolveSibling("music_prefs.json.part");
                Files.writeString(tmp, GSON.toJson(root), StandardCharsets.UTF_8);
                Files.move(tmp, prefsPath, StandardCopyOption.REPLACE_EXISTING);
            } catch (Throwable ignored) {}
        });
    }

    private static String normPathKey(String p) {
        if (p == null) return "";
        String s = p.trim();
        if (s.isEmpty()) return "";
        try {
            s = Path.of(s).toAbsolutePath().normalize().toString();
        } catch (Throwable ignored) {}
        return s.replace('/', '\\').toLowerCase(Locale.ROOT);
    }

    private static boolean isPathInsideFolder(String normTrackPath, String normFolder) {
        if (normTrackPath.isEmpty() || normFolder.isEmpty()) return false;
        String f = normFolder.endsWith("\\") ? normFolder : (normFolder + "\\");
        return normTrackPath.equals(normFolder) || normTrackPath.startsWith(f);
    }

    private static void loadFromDisk() throws Exception {
        Path dir = appDataMcsmDir();
        Path idxPath = dir.resolve("music_index.json");
        if (!Files.isRegularFile(idxPath)) {
            allTracks = Collections.emptyList();
            categories = Collections.singletonList("All");
            statusMsg = "No music index yet — open MCSM Desktop -> Suggest Music / Copyright Test to scan your music folder once.";
            revision++;
            return;
        }

        // 1. Load preferences (favorites, ignored_folders, custom_drops, preview_volume_pct)
        Set<String> favKeys = new HashSet<>();
        List<String> ignoredFolders = new ArrayList<>();
        Map<String, Double> customDrops = new HashMap<>();
        Path prefsPath = dir.resolve("music_prefs.json");
        if (Files.isRegularFile(prefsPath)) {
            try {
                JsonObject po = JsonParser.parseString(Files.readString(prefsPath, StandardCharsets.UTF_8)).getAsJsonObject();
                if (po.has("favorites") && po.get("favorites").isJsonArray()) {
                    for (JsonElement el : po.getAsJsonArray("favorites")) {
                        if (el.isJsonPrimitive()) favKeys.add(normPathKey(el.getAsString()));
                    }
                }
                if (po.has("ignored_folders") && po.get("ignored_folders").isJsonArray()) {
                    for (JsonElement el : po.getAsJsonArray("ignored_folders")) {
                        if (el.isJsonPrimitive()) {
                            String nf = normPathKey(el.getAsString());
                            if (!nf.isEmpty()) ignoredFolders.add(nf);
                        }
                    }
                }
                if (po.has("custom_drops") && po.get("custom_drops").isJsonObject()) {
                    for (Map.Entry<String, JsonElement> ce : po.getAsJsonObject("custom_drops").entrySet()) {
                        if (ce.getValue().isJsonPrimitive()) {
                            try {
                                customDrops.put(normPathKey(ce.getKey()), Math.max(0.0, ce.getValue().getAsDouble()));
                            } catch (Throwable ignored) {}
                        }
                    }
                }
                if (po.has("preview_volume_pct") && po.get("preview_volume_pct").isJsonPrimitive()) {
                    previewVolumePct = Math.max(0.0f, Math.min(100.0f, po.get("preview_volume_pct").getAsFloat()));
                }
                if (po.has("hidden_categories") && po.get("hidden_categories").isJsonArray()) {
                    Set<String> hc = Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());
                    for (JsonElement el : po.getAsJsonArray("hidden_categories")) {
                        if (el.isJsonPrimitive()) {
                            String v = el.getAsString().trim().toLowerCase(Locale.ROOT);
                            if (!v.isEmpty() && !"all".equals(v)) hc.add(v);
                        }
                    }
                    hiddenCategories = hc;
                }
            } catch (Throwable ignored) {}
        }

        // 2. Load copyright statuses + ignored tracks
        Map<String, String[]> cpyMap = new HashMap<>(); // key -> [status, note]
        Set<String> ignoredTracks = new HashSet<>();
        Path cpyPath = dir.resolve("music_copyright.json");
        if (Files.isRegularFile(cpyPath)) {
            try {
                JsonObject co = JsonParser.parseString(Files.readString(cpyPath, StandardCharsets.UTF_8)).getAsJsonObject();
                if (co.has("statuses") && co.get("statuses").isJsonObject()) {
                    for (Map.Entry<String, JsonElement> e : co.getAsJsonObject("statuses").entrySet()) {
                        if (!e.getValue().isJsonObject()) continue;
                        JsonObject rec = e.getValue().getAsJsonObject();
                        String st = rec.has("status") && !rec.get("status").isJsonNull() ? rec.get("status").getAsString() : "";
                        String note = rec.has("note") && !rec.get("note").isJsonNull() ? rec.get("note").getAsString() : "";
                        cpyMap.put(e.getKey().toLowerCase(Locale.ROOT).replace('/', '\\'), new String[]{st, note});
                    }
                }
                if (co.has("ignored") && co.get("ignored").isJsonArray()) {
                    for (JsonElement el : co.getAsJsonArray("ignored")) {
                        if (el.isJsonPrimitive()) ignoredTracks.add(normPathKey(el.getAsString()));
                    }
                }
            } catch (Throwable ignored) {}
        }

        // 3. Load music_index.json
        JsonObject root = JsonParser.parseString(Files.readString(idxPath, StandardCharsets.UTF_8)).getAsJsonObject();
        JsonObject tracksObj = root.has("tracks") && root.get("tracks").isJsonObject()
                ? root.getAsJsonObject("tracks") : new JsonObject();

        List<Track> loaded = new ArrayList<>();
        TreeSet<String> catSet = new TreeSet<>(String.CASE_INSENSITIVE_ORDER);

        for (Map.Entry<String, JsonElement> e : tracksObj.entrySet()) {
            if (!e.getValue().isJsonObject()) continue;
            JsonObject o = e.getValue().getAsJsonObject();
            String path = str(o, "path");
            if (path.isEmpty()) continue;
            String np = normPathKey(path);
            if (ignoredTracks.contains(np)) continue;
            if (np.contains("\\_organized")) continue;
            boolean inIgnoredDir = false;
            for (String f : ignoredFolders) {
                if (isPathInsideFolder(np, f)) { inIgnoredDir = true; break; }
            }
            if (inIgnoredDir) continue;
            if (!new File(path).isFile()) continue;

            Track tr = new Track();
            tr.path = path;
            tr.normPath = np;
            File fObj = new File(path);
            tr.baseLower = fObj.getName().toLowerCase(Locale.ROOT);
            File parent = fObj.getParentFile();
            tr.folder = parent != null ? parent.getName() : "";
            tr.title = str(o, "title");
            if (tr.title.isEmpty()) tr.title = fObj.getName().replaceAll("\\.[^.]+$", "");
            tr.artist = str(o, "artist");
            tr.category = str(o, "category");
            if (tr.category.isEmpty()) tr.category = tr.folder.isEmpty() ? "Other" : tr.folder;
            tr.durationSec = dbl(o, "duration_sec", 0.0);
            tr.bpm = dbl(o, "bpm", 0.0);
            Double cdVal = customDrops.get(np);
            if (cdVal == null) cdVal = customDrops.get(tr.baseLower);
            if (cdVal != null) {
                tr.dropSec = cdVal;
                tr.customDrop = true;
            } else {
                tr.dropSec = dbl(o, "drop_sec", 0.0);
                tr.customDrop = false;
            }
            tr.instrumental = dbl(o, "instrumental", 0.0);
            tr.topVibe = str(o, "top_vibe").toLowerCase(Locale.ROOT);
            if (tr.topVibe.isEmpty()) tr.topVibe = "adventure";

            if (o.has("vibes") && o.get("vibes").isJsonObject()) {
                for (Map.Entry<String, JsonElement> ve : o.getAsJsonObject("vibes").entrySet()) {
                    if (ve.getValue().isJsonPrimitive()) {
                        try { tr.vibes.put(ve.getKey().toLowerCase(Locale.ROOT), ve.getValue().getAsDouble()); } catch (Throwable ignored) {}
                    }
                }
            }

            String[] cInfo = cpyMap.get(np);
            if (cInfo == null) cInfo = cpyMap.get(tr.baseLower);
            if (cInfo != null) {
                tr.ytStatus = cInfo[0] == null ? "" : cInfo[0];
                tr.ytNote = cInfo[1] == null ? "" : cInfo[1];
            }
            tr.favorite = favKeys.contains(np);
            tr.searchBlob = (tr.title + " " + tr.artist + " " + tr.category + " " + tr.folder + " " + tr.baseLower + " " + tr.topVibe)
                    .toLowerCase(Locale.ROOT);
            loaded.add(tr);
            catSet.add(tr.category);
        }

        List<String> cats = new ArrayList<>();
        cats.add("All");
        cats.addAll(catSet);

        allTracks = loaded;
        categories = cats;
        statusMsg = "Loaded " + loaded.size() + " available songs";
        revision++;
    }

    private static String str(JsonObject o, String key) {
        return (o.has(key) && !o.get(key).isJsonNull()) ? o.get(key).getAsString().trim() : "";
    }

    private static double dbl(JsonObject o, String key, double def) {
        if (!o.has(key) || o.get(key).isJsonNull()) return def;
        try { return o.get(key).getAsDouble(); } catch (Throwable ignored) { return def; }
    }

    /** Auto-detects the best cinematic scene vibe for the currently open Flashback replay. */
    public static String detectSceneVibe(SidecarData.PanelDoc doc) {
        if (doc == null) return "adventure";
        StringBuilder sb = new StringBuilder();
        if (doc.name != null) sb.append(doc.name).append(' ');
        if (doc.note != null) sb.append(doc.note).append(' ');
        if (doc.moments != null) {
            for (int i = 0; i < Math.min(8, doc.moments.size()); i++) {
                if (doc.moments.get(i).title != null) sb.append(doc.moments.get(i).title).append(' ');
            }
        }
        String low = sb.toString().toLowerCase(Locale.ROOT);
        if (containsAny(low, "dragon", "wither", "fortress", "boss", "warden", "raid", "pvp", "fight", "battle", "chase")) return "epic";
        if (containsAny(low, "died", "dies", "death", "drowned", "farewell", "ending", "outro", "sad", "lost", "memorial")) return "emotional";
        if (containsAny(low, "chat", "chaos", "funny", "meme", "troll", "fail", "creeper", "boom", "fell")) return "chaotic";
        if (containsAny(low, "first", "diamond", "100 hours", "elytra", "netherite", "advancement", "win", "clutch")) return "hype";
        if (containsAny(low, "sunset", "pan", "peaceful", "base", "build", "house", "cozy", "farm", "pet", "chill")) return "chill";
        if (containsAny(low, "deep dark", "ancient city", "cave", "night", "scary", "skeleton", "spooky", "enderman")) return "tense";
        return "adventure";
    }

    private static boolean containsAny(String text, String... words) {
        for (String w : words) if (text.contains(w)) return true;
        return false;
    }

    public static String vibeDisplayName(String vibeId) {
        for (int i = 0; i < VIBE_IDS.length; i++) {
            if (VIBE_IDS[i].equals(vibeId)) return VIBE_LABELS[i];
        }
        return "Adventure";
    }

    /** Filter & sort all loaded tracks according to the Pick / Suggest controls. */
    public static List<Track> query(
            String search,
            String vibeMode,     // "all", "auto", or one of VIBE_IDS
            String autoVibe,
            String category,     // "All" or category name
            String ytFilter,     // "hide_blocked", "safe_only", "safe_claimed", "all"
            boolean favOnly,
            boolean instOnly,
            boolean unusedOnly,
            Set<String> usedInReplay,
            String sortMode,     // "match", "title", "vibe", "youtube", "bpm", "length", "category"
            boolean sortAsc
    ) {
        List<Track> src = allTracks;
        if (src.isEmpty()) return Collections.emptyList();

        String effVibe = "auto".equals(vibeMode) ? autoVibe : vibeMode;
        String[] terms = (search == null || search.isBlank())
                ? new String[0]
                : search.trim().toLowerCase(Locale.ROOT).split("\\s+");

        List<Track> out = new ArrayList<>(Math.min(src.size(), 256));
        for (Track t : src) {
            if (favOnly && !t.favorite) continue;
            if (instOnly && t.instrumental < 0.55) continue;
            if (unusedOnly && usedInReplay != null && (usedInReplay.contains(t.normPath) || usedInReplay.contains(t.baseLower))) continue;
            if (category != null && !category.isEmpty() && !"All".equalsIgnoreCase(category)) {
                if (!t.category.equalsIgnoreCase(category)) continue;
            } else if (!hiddenCategories.isEmpty()) {
                if (hiddenCategories.contains(t.category.toLowerCase(Locale.ROOT))) continue;
            }

            if ("safe_only".equals(ytFilter) && !"safe".equals(t.ytStatus)) continue;
            else if ("safe_claimed".equals(ytFilter) && !("safe".equals(t.ytStatus) || "claimed".equals(t.ytStatus))) continue;
            else if ("hide_blocked".equals(ytFilter) && "blocked".equals(t.ytStatus)) continue;

            if (terms.length > 0) {
                boolean ok = true;
                for (String term : terms) {
                    if (!t.searchBlob.contains(term)) { ok = false; break; }
                }
                if (!ok) continue;
            }
            out.add(t);
        }

        Comparator<Track> cmp = switch (sortMode == null ? "match" : sortMode) {
            case "title" -> Comparator.comparing(t -> t.title.toLowerCase(Locale.ROOT));
            case "vibe" -> Comparator.comparing((Track t) -> t.topVibe)
                    .thenComparing(Comparator.comparingDouble((Track t) -> t.matchScore(effVibe)).reversed());
            case "youtube" -> Comparator.comparingInt(Track::ytSortRank)
                    .thenComparing(t -> t.title.toLowerCase(Locale.ROOT));
            case "bpm" -> Comparator.comparingDouble((Track t) -> t.bpm).reversed()
                    .thenComparing(t -> t.title.toLowerCase(Locale.ROOT));
            case "length" -> Comparator.comparingDouble((Track t) -> t.durationSec).reversed()
                    .thenComparing(t -> t.title.toLowerCase(Locale.ROOT));
            case "category" -> Comparator.comparing((Track t) -> t.category.toLowerCase(Locale.ROOT))
                    .thenComparing(t -> t.title.toLowerCase(Locale.ROOT));
            default -> Comparator.comparingDouble((Track t) -> t.matchScore(effVibe)).reversed()
                    .thenComparing(t -> t.title.toLowerCase(Locale.ROOT));
        };
        if (sortAsc && ("match".equals(sortMode) || "bpm".equals(sortMode) || "length".equals(sortMode))) {
            cmp = cmp.reversed();
        } else if (!sortAsc && ("title".equals(sortMode) || "vibe".equals(sortMode) || "youtube".equals(sortMode) || "category".equals(sortMode))) {
            cmp = cmp.reversed();
        }
        out.sort(cmp);
        return out;
    }

    /** Look up effective drop timestamp (custom or auto-detected) for any local track path. */
    public static double getDropSec(String trackPath) {
        if (trackPath == null || trackPath.isBlank()) return 0.0;
        String np = normPathKey(trackPath);
        String base = new File(trackPath).getName().toLowerCase(Locale.ROOT);
        for (Track t : allTracks) {
            if (np.equals(t.normPath) || base.equals(t.baseLower)) return t.dropSec;
        }
        return 0.0;
    }

    /** Look up cached track duration (seconds) for any local track path. */
    public static double getDurationSec(String trackPath) {
        if (trackPath == null || trackPath.isBlank()) return 0.0;
        String np = normPathKey(trackPath);
        String base = new File(trackPath).getName().toLowerCase(Locale.ROOT);
        for (Track t : allTracks) {
            if (np.equals(t.normPath) || base.equals(t.baseLower)) return t.durationSec;
        }
        return 0.0;
    }

    /** Save a user-picked custom drop timestamp (seconds) into {@code %APPDATA%\mcsm\music_prefs.json}. */
    public static void setCustomDrop(String trackPath, double dropSec) {
        if (trackPath == null || trackPath.isBlank()) return;
        final String key = normPathKey(trackPath);
        final String base = new File(trackPath).getName().toLowerCase(Locale.ROOT);
        final double val = Math.round(Math.max(0.0, dropSec) * 100.0) / 100.0;
        for (Track t : allTracks) {
            if (key.equals(t.normPath) || base.equals(t.baseLower)) {
                t.dropSec = val;
                t.customDrop = true;
            }
        }
        revision++;
        WORKER.submit(() -> {
            try {
                Path prefsPath = appDataMcsmDir().resolve("music_prefs.json");
                Files.createDirectories(prefsPath.getParent());
                JsonObject root = Files.isRegularFile(prefsPath)
                        ? JsonParser.parseString(Files.readString(prefsPath, StandardCharsets.UTF_8)).getAsJsonObject()
                        : new JsonObject();
                JsonObject cd = root.has("custom_drops") && root.get("custom_drops").isJsonObject()
                        ? root.getAsJsonObject("custom_drops") : new JsonObject();
                cd.addProperty(key, val);
                root.add("custom_drops", cd);
                Path tmp = prefsPath.resolveSibling("music_prefs.json.part");
                Files.writeString(tmp, GSON.toJson(root), StandardCharsets.UTF_8);
                Files.move(tmp, prefsPath, StandardCopyOption.REPLACE_EXISTING);
            } catch (Throwable ignored) {}
        });
    }

    /** Toggle favorite star on a track and persist to {@code %APPDATA%\mcsm\music_prefs.json}. */
    public static void toggleFavorite(Track tr) {
        if (tr == null) return;
        tr.favorite = !tr.favorite;
        revision++;
        final String key = tr.normPath;
        final boolean isFav = tr.favorite;
        WORKER.submit(() -> {
            try {
                Path prefsPath = appDataMcsmDir().resolve("music_prefs.json");
                Files.createDirectories(prefsPath.getParent());
                JsonObject root = Files.isRegularFile(prefsPath)
                        ? JsonParser.parseString(Files.readString(prefsPath, StandardCharsets.UTF_8)).getAsJsonObject()
                        : new JsonObject();
                JsonArray arr = root.has("favorites") && root.get("favorites").isJsonArray()
                        ? root.getAsJsonArray("favorites") : new JsonArray();
                Set<String> set = new HashSet<>();
                for (JsonElement el : arr) if (el.isJsonPrimitive()) set.add(normPathKey(el.getAsString()));
                if (isFav) set.add(key);
                else set.remove(key);
                JsonArray next = new JsonArray();
                List<String> sorted = new ArrayList<>(set);
                Collections.sort(sorted);
                for (String s : sorted) next.add(s);
                root.add("favorites", next);
                Path tmp = prefsPath.resolveSibling("music_prefs.json.part");
                Files.writeString(tmp, GSON.toJson(root), StandardCharsets.UTF_8);
                Files.move(tmp, prefsPath, StandardCopyOption.REPLACE_EXISTING);
            } catch (Throwable ignored) {}
        });
    }

    // -----------------------------------------------------------------------
    // Full-Song Streaming In-Game Audition Preview Player (Start, Drop & Seek)
    // -----------------------------------------------------------------------

    public static float getPreviewVolumePct() { return previewVolumePct; }

    public static void setPreviewVolumePct(float pct) {
        previewVolumePct = Math.max(0.0f, Math.min(100.0f, pct));
        applyPreviewGain(previewLine, previewVolumePct);
    }

    public static boolean isPreviewPlaying() {
        return previewBusy || previewPlaying;
    }

    public static Track getPreviewCurrentTrack() { return previewCurrentTrack; }
    public static String getPreviewTrackPath() { return previewTrackPath; }
    public static String getPreviewStatus() { return previewStatus; }
    public static double getPreviewDurationSec() { return previewDurationSec; }

    public static double getPreviewPositionSec() {
        double pos = previewStartSec + (previewBytesWritten / (44100.0 * 4.0));
        if (previewDurationSec > 0.5) return Math.min(previewDurationSec, Math.max(0.0, pos));
        return Math.max(0.0, pos);
    }

    private static float pctToDb(float pct) {
        if (pct <= 0.5f) return -80.0f;
        return -42.0f + (pct / 100.0f) * 42.0f; // matches Desktop MCSM perceptual curve (-42 dB -> 0 dB)
    }

    private static void applyPreviewGain(SourceDataLine line, float pct) {
        if (line == null) return;
        try {
            if (line.isControlSupported(FloatControl.Type.MASTER_GAIN)) {
                FloatControl g = (FloatControl) line.getControl(FloatControl.Type.MASTER_GAIN);
                float db = pct <= 0.5f ? g.getMinimum() : Math.max(g.getMinimum(), Math.min(g.getMaximum(), pctToDb(pct)));
                g.setValue(db);
            }
        } catch (Throwable ignored) {}
    }

    public static void stopPreview() {
        PREVIEW_GEN.incrementAndGet();
        previewBusy = false;
        previewPlaying = false;
        previewCurrentTrack = null;
        previewTrackPath = "";
        previewStatus = "";
        previewStartSec = 0.0;
        previewDurationSec = 0.0;
        previewBytesWritten = 0L;
        Process p = previewProc;
        previewProc = null;
        if (p != null) {
            try { p.destroyForcibly(); } catch (Throwable ignored) {}
        }
        SourceDataLine line = previewLine;
        previewLine = null;
        if (line != null) {
            try { line.stop(); line.flush(); line.close(); } catch (Throwable ignored) {}
        }
    }

    public static void previewTrack(Track tr, boolean fromDrop) {
        if (tr == null || tr.path.isEmpty()) return;
        double startSec = (fromDrop && tr.dropSec > 4.0) ? Math.max(0.0, tr.dropSec - 2.0) : 0.0;
        previewTrackAt(tr, startSec, fromDrop && startSec > 0.0 ? " (Drop)" : "");
    }

    public static void seekPreview(double targetSec) {
        Track tr = previewCurrentTrack;
        if (tr == null || tr.path.isEmpty()) return;
        double clamped = Math.max(0.0, tr.durationSec > 1.0 ? Math.min(tr.durationSec - 0.5, targetSec) : targetSec);
        previewTrackAt(tr, clamped, "");
    }

    public static void previewTrackAt(Track tr, double startSec, String tag) {
        if (tr == null || tr.path.isEmpty()) return;
        stopPreview();
        final int gen = PREVIEW_GEN.incrementAndGet();
        final double ss = Math.max(0.0, startSec);
        previewBusy = true;
        previewPlaying = false;
        previewCurrentTrack = tr;
        previewTrackPath = tr.path;
        previewStartSec = ss;
        previewDurationSec = Math.max(0.0, tr.durationSec);
        previewBytesWritten = 0L;
        previewStatus = "Starting: " + tr.title + (tag == null ? "" : tag) + "...";

        PREVIEW_WORKER.submit(() -> {
            SourceDataLine line = null;
            Process proc = null;
            try {
                String ffmpeg = AudioProcessor.findFfmpeg();
                if (ffmpeg == null) {
                    if (gen == PREVIEW_GEN.get()) {
                        previewStatus = "ffmpeg not found for preview";
                        previewBusy = false;
                    }
                    return;
                }
                List<String> cmd = new ArrayList<>();
                cmd.add(ffmpeg);
                cmd.add("-hide_banner");
                cmd.add("-loglevel"); cmd.add("error");
                if (ss > 0.05) {
                    cmd.add("-ss"); cmd.add(String.format(Locale.ROOT, "%.2f", ss));
                }
                cmd.add("-i"); cmd.add(tr.path);
                cmd.add("-vn");
                cmd.add("-ac"); cmd.add("2");
                cmd.add("-ar"); cmd.add("44100");
                cmd.add("-acodec"); cmd.add("pcm_s16le");
                cmd.add("-f"); cmd.add("s16le");
                cmd.add("pipe:1");

                ProcessBuilder pb = new ProcessBuilder(cmd);
                pb.redirectError(ProcessBuilder.Redirect.DISCARD);
                proc = pb.start();
                previewProc = proc;

                AudioFormat pcm = new AudioFormat(44100.0f, 16, 2, true, false);
                DataLine.Info info = new DataLine.Info(SourceDataLine.class, pcm);
                line = (SourceDataLine) AudioSystem.getLine(info);
                line.open(pcm, 32768);
                if (gen != PREVIEW_GEN.get()) {
                    line.close();
                    proc.destroyForcibly();
                    return;
                }
                applyPreviewGain(line, previewVolumePct);
                line.start();
                previewLine = line;
                previewBusy = false;
                previewPlaying = true;
                previewStatus = "Playing: " + tr.title + (tag == null ? "" : tag);

                byte[] buf = new byte[8192];
                int carry = 0;
                var in = proc.getInputStream();
                while (gen == PREVIEW_GEN.get()) {
                    int n = in.read(buf, carry, buf.length - carry);
                    if (n < 0) break;
                    int total = carry + n;
                    int aligned = (total / 4) * 4;
                    if (aligned > 0) {
                        int written = line.write(buf, 0, aligned);
                        previewBytesWritten += written;
                    }
                    carry = total - aligned;
                    if (carry > 0 && aligned > 0) {
                        System.arraycopy(buf, aligned, buf, 0, carry);
                    }
                }
                if (gen == PREVIEW_GEN.get()) {
                    line.drain();
                }
            } catch (Throwable t) {
                if (gen == PREVIEW_GEN.get()) {
                    previewStatus = "Preview failed: " + t.getMessage();
                }
            } finally {
                if (proc != null) {
                    try { proc.destroyForcibly(); } catch (Throwable ignored) {}
                }
                if (line != null) {
                    try { line.stop(); line.flush(); line.close(); } catch (Throwable ignored) {}
                }
                if (gen == PREVIEW_GEN.get()) {
                    previewProc = null;
                    previewLine = null;
                    previewBusy = false;
                    previewPlaying = false;
                    previewCurrentTrack = null;
                    previewTrackPath = "";
                    if (previewStatus.startsWith("Playing:") || previewStatus.startsWith("Starting:")) {
                        previewStatus = "";
                    }
                }
            }
        });
    }
}
