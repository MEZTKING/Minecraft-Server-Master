package mcsm.link;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Shared montage export organizer ({@code %LOCALAPPDATA%\mcsm\export_config.json}) used by both
 * in-game {@code mcsm-link} and the MCSM desktop app so every exported clip goes into one
 * organized folder with clean sequential numbering ({@code 01_Intro.mp4}, {@code 02_Fight.mp4}, ...)
 * and identical quality/audio settings.
 */
public final class ExportHelper {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();
    private static final Pattern LEADING_NUM = Pattern.compile("^(\\d{1,3})[_\\-\\s]+.*");
    private static final Pattern DATE_PREFIX = Pattern.compile("^\\d{4}[-.]\\d{2}[-.]\\d{2}(?:[T _-]+\\d{2}[.:-]\\d{2}(?:[.:-]\\d{2})?)?\\s*[—\\-–]*\\s*");
    private static final Pattern COPY_SUFFIX = Pattern.compile("\\s*\\((?:mcsm[^)]*|copy[^)]*|highlights?)\\)\\s*$", Pattern.CASE_INSENSITIVE);

    public static final class Config {
        public String active_folder = "";
        public String active_project = "2025 Montage Clips";
        public List<String> recent_folders = new ArrayList<>();
        public int width = 1920;
        public int height = 1080;
        public int fps = 60;
        public int bitrate_mbps = 45;
        public boolean record_audio = true;
        public boolean stereo_audio = true;
        public boolean no_gui = false;
        public boolean ssaa = false;
        public boolean reset_rng = false;
        public boolean auto_number = true;
        public boolean auto_handoff_song = true;
        public boolean auto_mark_exported = true;
        public boolean auto_enable_music_tracks = true;
        public boolean timelapse_safe_music = true;
        public float timelapse_game_vol = 0.0f;
        public boolean normalize_game_sfx = true; // dynamically normalize Minecraft SFX (footsteps/jukebox/explosions) independently of music
        public float normal_game_vol = 0.65f;     // balanced Minecraft SFX level on normal (non-timelapse) exports (0..1.5)
        public boolean auto_level_new_songs = true; // automatically match newly imported songs to auto_level_target_db
        public double auto_level_target_db = -18.0; // -24 (BG), -18 (Balanced), -14 (Loud)
        public boolean youtube_master_lufs = true;  // 2-pass linear FFmpeg loudnorm (-14 LUFS / -1.5 dBTP) YouTube master lock
        public double measured_export_fps_1080p = 0.0; // auto-calibrated real export render speed normalized to 1080p (0 = uncalibrated)
        public String christmas_chests = "off"; // "off" (normal wood chests), "auto" (PC date Dec 24-26), "on" (force xmas)
        public boolean anti_gap_cuts = true;     // auto warmup frames on camera cuts/jumps + Fully Blocking chunks during export
        public boolean prewarm_chunks_live = true; // keep Nearby/Blocking chunk builds + jump pre-warm active during replay editing
        public boolean sync_jukebox = true;      // pause/resume/scrub Minecraft jukebox & world sounds with Flashback playback
        public int cut_warmup_frames = 10;       // extra warmup frames rendered ONLY on cut/jump frames (0..30)
        public int export_dummy_frames = 0;      // optional base dummy frames on every normal frame (0..12)

        public void normalize() {
            if (active_folder == null || active_folder.isBlank()) {
                active_folder = defaultVideosDir().resolve("2025 Montage Clips").toString();
            }
            if (active_project == null || active_project.isBlank()) {
                Path p = safePath(active_folder);
                active_project = (p != null && p.getFileName() != null)
                        ? p.getFileName().toString() : "2025 Montage Clips";
            }
            if (recent_folders == null) recent_folders = new ArrayList<>();
            if (width < 320 || width > 7680) width = 1920;
            if (height < 240 || height > 4320) height = 1080;
            if (fps < 15 || fps > 240) fps = 60;
            if (bitrate_mbps < 5 || bitrate_mbps > 250) bitrate_mbps = 45;
            if (cut_warmup_frames < 0 || cut_warmup_frames > 30) cut_warmup_frames = 10;
            if (export_dummy_frames < 0 || export_dummy_frames > 12) export_dummy_frames = 0;
            if (timelapse_game_vol < 0.0f || timelapse_game_vol > 2.0f) timelapse_game_vol = 0.0f;
            if (normal_game_vol < 0.0f || normal_game_vol > 2.0f) normal_game_vol = 0.65f;
            if (auto_level_target_db < -32.0 || auto_level_target_db > -8.0) auto_level_target_db = -18.0;
            if (measured_export_fps_1080p < 0.0 || measured_export_fps_1080p > 5000.0) measured_export_fps_1080p = 0.0;
            if (christmas_chests == null) christmas_chests = "off";
            String xc = christmas_chests.trim().toLowerCase(Locale.ROOT);
            if (!"off".equals(xc) && !"auto".equals(xc) && !"on".equals(xc)) xc = "off";
            christmas_chests = xc;
        }
    }

    public static final class ClipFile {
        public final String name;
        public final Path path;
        public final long sizeBytes;
        public final int number; // -1 if unnumbered

        public ClipFile(String name, Path path, long sizeBytes, int number) {
            this.name = name;
            this.path = path;
            this.sizeBytes = sizeBytes;
            this.number = number;
        }
    }

    public static final class FolderPreset {
        public final String label;
        public final String folderPath;

        public FolderPreset(String label, String folderPath) {
            this.label = label;
            this.folderPath = folderPath;
        }
    }

    public static final class SequencedReplay {
        public final int seqOrder;
        public final String uuid;
        public final String name;
        public final String status;

        public SequencedReplay(int seqOrder, String uuid, String name, String status) {
            this.seqOrder = seqOrder;
            this.uuid = uuid;
            this.name = name;
            this.status = status;
        }
    }

    private static volatile List<SequencedReplay> cachedSeqList = List.of();
    private static volatile long lastSeqScanMs = 0L;
    private static volatile String cachedSeqDir = "";

    private static volatile Config cachedConfig = null;
    private static volatile long cachedConfigMtime = -1L;
    private static volatile long lastConfigPollMs = 0L;

    private static volatile String cachedScanFolder = "";
    private static volatile List<ClipFile> cachedClips = List.of();
    private static volatile long lastScanMs = 0L;

    private static volatile List<FolderPreset> cachedPresets = null;
    private static volatile long lastPresetsPollMs = 0L;

    private static volatile String cachedFreeFolder = "";
    private static volatile long cachedFreeBytes = -1L;
    private static volatile long lastFreePollMs = 0L;

    /** Cached free disk space (bytes) on the drive holding {@code folderPath} (polls at most every 5s). */
    public static long cachedFreeSpaceBytes(String folderPath) {
        String key = folderPath == null ? "" : folderPath.trim();
        long now = System.currentTimeMillis();
        if (cachedFreeBytes >= 0L && key.equals(cachedFreeFolder) && now - lastFreePollMs < 5000L) {
            return cachedFreeBytes;
        }
        lastFreePollMs = now;
        cachedFreeFolder = key;
        try {
            Path p = safePath(key);
            if (p == null) p = defaultVideosDir();
            Path cur = p;
            while (cur != null && !Files.exists(cur)) {
                cur = cur.getParent();
            }
            if (cur != null) {
                cachedFreeBytes = Files.getFileStore(cur).getUsableSpace();
                return cachedFreeBytes;
            }
        } catch (Throwable ignored) {}
        cachedFreeBytes = -1L;
        return -1L;
    }

    private ExportHelper() {}

    public static Path mcsmDataDir() {
        String local = System.getenv("LOCALAPPDATA");
        if (local != null && !local.isBlank()) {
            return Path.of(local, "mcsm");
        }
        String xdg = System.getenv("XDG_DATA_HOME");
        if (xdg != null && !xdg.isBlank()) {
            return Path.of(xdg, "mcsm");
        }
        return Path.of(System.getProperty("user.home", "."), ".local", "share", "mcsm");
    }

    public static Path configPath() {
        return mcsmDataDir().resolve("export_config.json");
    }

    public static Path defaultVideosDir() {
        String userProfile = System.getenv("USERPROFILE");
        Path home = (userProfile != null && !userProfile.isBlank())
                ? Path.of(userProfile)
                : Path.of(System.getProperty("user.home", "."));
        Path videos = home.resolve("Videos");
        return Files.isDirectory(videos) ? videos : home;
    }

    public static Path safePath(String raw) {
        if (raw == null || raw.isBlank()) return null;
        try {
            return Path.of(raw.trim());
        } catch (Throwable ignored) {
            return null;
        }
    }

    /** Cached read of {@code export_config.json} (checks disk at most once per second). */
    public static Config loadConfig() {
        long now = System.currentTimeMillis();
        if (cachedConfig != null && now - lastConfigPollMs < 1000L) {
            return cachedConfig;
        }
        lastConfigPollMs = now;
        try {
            Path p = configPath();
            if (Files.isRegularFile(p)) {
                long mt = Files.getLastModifiedTime(p).toMillis();
                if (mt == cachedConfigMtime && cachedConfig != null) return cachedConfig;
                Config loaded = GSON.fromJson(Files.readString(p, StandardCharsets.UTF_8), Config.class);
                if (loaded != null) {
                    loaded.normalize();
                    cachedConfig = loaded;
                    cachedConfigMtime = mt;
                    return cachedConfig;
                }
            }
        } catch (Throwable ignored) {}
        if (cachedConfig == null) {
            Config fresh = new Config();
            fresh.normalize();
            cachedConfig = fresh;
        }
        return cachedConfig;
    }

    public static void saveConfig(Config cfg) {
        if (cfg == null) return;
        cfg.normalize();
        if (cfg.active_folder != null && !cfg.active_folder.isBlank()) {
            List<String> rec = new ArrayList<>();
            rec.add(cfg.active_folder);
            for (String f : cfg.recent_folders) {
                if (f != null && !f.isBlank() && !f.equalsIgnoreCase(cfg.active_folder) && rec.size() < 8) {
                    rec.add(f);
                }
            }
            cfg.recent_folders = rec;
        }
        try {
            Path dst = configPath();
            Files.createDirectories(dst.getParent());
            Path tmp = dst.resolveSibling(dst.getFileName().toString() + ".part");
            Files.writeString(tmp, GSON.toJson(cfg), StandardCharsets.UTF_8);
            try {
                Files.move(tmp, dst, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            } catch (Throwable ignored) {
                Files.move(tmp, dst, StandardCopyOption.REPLACE_EXISTING);
            }
            cachedConfig = cfg;
            cachedConfigMtime = Files.getLastModifiedTime(dst).toMillis();
            lastConfigPollMs = System.currentTimeMillis();
        } catch (Throwable ignored) {
            cachedConfig = cfg;
        }
    }

    public static void setActiveFolder(Config cfg, String folderPath, String label) {
        if (cfg == null || folderPath == null || folderPath.isBlank()) return;
        cfg.active_folder = folderPath.trim();
        if (label != null && !label.isBlank()) {
            cfg.active_project = label.trim();
        } else {
            Path p = safePath(cfg.active_folder);
            cfg.active_project = (p != null && p.getFileName() != null)
                    ? p.getFileName().toString() : cfg.active_folder;
        }
        saveConfig(cfg);
        invalidateFolderCache();
    }

    /** Returns 1-click folder presets: 2025/2026 Montage Clips + any MCSM Montage projects + recent folders. */
    public static List<FolderPreset> folderPresets(Config cfg) {
        long now = System.currentTimeMillis();
        if (cachedPresets != null && now - lastPresetsPollMs < 3000L) {
            return cachedPresets;
        }
        lastPresetsPollMs = now;
        Map<String, FolderPreset> byPath = new LinkedHashMap<>();
        Path vids = defaultVideosDir();

        // Standard year montage folders first
        addPreset(byPath, "2025 Montage Clips", vids.resolve("2025 Montage Clips").toString());
        addPreset(byPath, "2026 Montage Clips", vids.resolve("2026 Montage Clips").toString());

        // Scan %LOCALAPPDATA%\mcsm\montages\*.json for any additional user montage projects
        Path mdir = mcsmDataDir().resolve("montages");
        if (Files.isDirectory(mdir)) {
            try (var stream = Files.list(mdir)) {
                stream.filter(p -> p.getFileName().toString().toLowerCase(Locale.ROOT).endsWith(".json"))
                        .sorted()
                        .forEach(p -> {
                            try {
                                String raw = Files.readString(p, StandardCharsets.UTF_8);
                                Map<?, ?> obj = GSON.fromJson(raw, Map.class);
                                if (obj != null && obj.get("name") instanceof String nm && !nm.isBlank()) {
                                    String clean = nm.trim();
                                    String folderName = clean.toLowerCase(Locale.ROOT).endsWith("clips")
                                            ? clean : (clean + " Clips");
                                    addPreset(byPath, folderName, vids.resolve(folderName).toString());
                                }
                            } catch (Throwable ignored) {}
                        });
            } catch (Throwable ignored) {}
        }

        if (cfg != null && cfg.recent_folders != null) {
            for (String f : cfg.recent_folders) {
                Path fp = safePath(f);
                if (fp != null) {
                    String lbl = fp.getFileName() != null ? fp.getFileName().toString() : fp.toString();
                    addPreset(byPath, lbl, fp.toString());
                }
            }
        }
        cachedPresets = new ArrayList<>(byPath.values());
        return cachedPresets;
    }

    private static void addPreset(Map<String, FolderPreset> map, String label, String folderPath) {
        String key = folderPath.toLowerCase(Locale.ROOT).replace('/', '\\').replaceAll("\\\\+$", "");
        map.putIfAbsent(key, new FolderPreset(label, folderPath));
    }

    public static void invalidateFolderCache() {
        lastScanMs = 0L;
        cachedPresets = null;
        lastSeqScanMs = 0L;
    }

    public static void invalidateSequenceCache() {
        lastSeqScanMs = 0L;
    }

    /** Lists all replays in {@code flashbackDir/mcsm/*.json} with a saved {@code seq_order > 0}, sorted in order. */
    public static List<SequencedReplay> listSequencedReplays(Path flashbackDir) {
        if (flashbackDir == null) return List.of();
        Path mcsmDir = flashbackDir.resolve("mcsm");
        String dirKey = mcsmDir.toAbsolutePath().toString();
        long now = System.currentTimeMillis();
        if (dirKey.equalsIgnoreCase(cachedSeqDir) && now - lastSeqScanMs < 1500L) {
            return cachedSeqList;
        }
        cachedSeqDir = dirKey;
        lastSeqScanMs = now;
        if (!Files.isDirectory(mcsmDir)) {
            cachedSeqList = List.of();
            return cachedSeqList;
        }
        List<SequencedReplay> out = new ArrayList<>();
        try (var stream = Files.list(mcsmDir)) {
            stream.filter(Files::isRegularFile).forEach(p -> {
                String fn = p.getFileName().toString();
                String low = fn.toLowerCase(Locale.ROOT);
                if (!low.endsWith(".json") || low.equals("registry.json")
                        || low.equals("auto_open.json") || low.equals("auto_export.json")) {
                    return;
                }
                try {
                    String raw = Files.readString(p, StandardCharsets.UTF_8);
                    if (!raw.contains("\"seq_order\"")) return;
                    SidecarData.PanelDoc d = GSON.fromJson(raw, SidecarData.PanelDoc.class);
                    if (d != null && d.seq_order > 0) {
                        String uid = (d.replay != null && !d.replay.isBlank())
                                ? d.replay : fn.substring(0, fn.length() - 5);
                        String nm = (d.name != null && !d.name.isBlank()) ? d.name : uid;
                        String st = d.status != null ? d.status.trim() : "";
                        out.add(new SequencedReplay(d.seq_order, uid, nm, st));
                    }
                } catch (Throwable ignored) {}
            });
        } catch (Throwable ignored) {}
        out.sort(Comparator
                .comparingInt((SequencedReplay r) -> r.seqOrder)
                .thenComparing(r -> r.name.toLowerCase(Locale.ROOT)));
        cachedSeqList = out;
        return cachedSeqList;
    }

    /** Returns the next free sequence slot across both saved sidecars and exported clips in {@code activeFolder}. */
    public static int nextFreeSequenceNumber(Path flashbackDir, String activeFolder) {
        int maxNum = 0;
        for (SequencedReplay r : listSequencedReplays(flashbackDir)) {
            if (r.seqOrder > maxNum) maxNum = r.seqOrder;
        }
        for (ClipFile c : listClipsInFolder(activeFolder)) {
            if (c.number > maxNum) maxNum = c.number;
        }
        return Math.min(999, maxNum + 1);
    }

    /** Lists video clips already in {@code folderPath} in natural order (cached 1.5s). */
    public static List<ClipFile> listClipsInFolder(String folderPath) {
        if (folderPath == null || folderPath.isBlank()) return List.of();
        long now = System.currentTimeMillis();
        if (folderPath.equalsIgnoreCase(cachedScanFolder) && now - lastScanMs < 1500L) {
            return cachedClips;
        }
        cachedScanFolder = folderPath;
        lastScanMs = now;
        Path dir = safePath(folderPath);
        if (dir == null || !Files.isDirectory(dir)) {
            cachedClips = List.of();
            return cachedClips;
        }
        List<ClipFile> out = new ArrayList<>();
        try (var stream = Files.list(dir)) {
            stream.filter(Files::isRegularFile).forEach(p -> {
                String fn = p.getFileName().toString();
                String low = fn.toLowerCase(Locale.ROOT);
                if (!(low.endsWith(".mp4") || low.endsWith(".mov") || low.endsWith(".mkv") || low.endsWith(".webm"))) {
                    return;
                }
                long sz = 0L;
                try { sz = Files.size(p); } catch (Throwable ignored) {}
                int num = parseLeadingNumber(fn);
                out.add(new ClipFile(fn, p, sz, num));
            });
        } catch (Throwable ignored) {}
        out.sort(Comparator
                .comparingInt((ClipFile c) -> c.number >= 0 ? c.number : Integer.MAX_VALUE)
                .thenComparing(c -> c.name.toLowerCase(Locale.ROOT)));
        cachedClips = out;
        return cachedClips;
    }

    public static int parseLeadingNumber(String filename) {
        if (filename == null) return -1;
        Matcher m = LEADING_NUM.matcher(filename.trim());
        if (m.matches()) {
            try { return Integer.parseInt(m.group(1)); } catch (NumberFormatException ignored) {}
        }
        return -1;
    }

    /** Returns the next unused sequential clip number (e.g. {@code 01_Intro.mp4} exists -> returns {@code 2}). */
    public static int nextFreeNumber(String folderPath) {
        int maxNum = 0;
        for (ClipFile c : listClipsInFolder(folderPath)) {
            if (c.number > maxNum) maxNum = c.number;
        }
        return maxNum + 1;
    }

    /** Suggests a clean short clip slug from the replay's note or title (e.g. "Intro", "FirstMirror_dies"). */
    public static String suggestClipSlug(SidecarData.PanelDoc doc, String replayName) {
        String raw = "";
        if (doc != null && doc.note != null && !doc.note.isBlank()) {
            raw = doc.note.trim();
        }
        if (raw.isEmpty() || raw.length() > 48) {
            raw = (doc != null && doc.name != null && !doc.name.isBlank())
                    ? doc.name : (replayName == null ? "" : replayName);
        }
        if (raw == null) raw = "";
        raw = DATE_PREFIX.matcher(raw.trim()).replaceFirst("");
        raw = COPY_SUFFIX.matcher(raw.trim()).replaceFirst("");
        // Drop trailing "(PlayerName)" if there's already descriptive text before it
        int paren = raw.indexOf(" (");
        if (paren > 4) raw = raw.substring(0, paren);
        String slug = sanitizeClipSlug(raw);
        if (slug.isEmpty()) slug = "Clip";
        if (slug.length() > 36) slug = slug.substring(0, 36).replaceAll("_+$", "");
        return slug.isEmpty() ? "Clip" : slug;
    }

    /** Strips Windows-illegal filename characters and turns spaces into clean underscores. */
    public static String sanitizeClipSlug(String raw) {
        if (raw == null) return "";
        String s = raw.trim();
        // Strip accidental .mp4 suffix
        if (s.toLowerCase(Locale.ROOT).endsWith(".mp4")) {
            s = s.substring(0, s.length() - 4).trim();
        }
        // Replace illegal Windows characters and punctuation runs with underscores
        s = s.replaceAll("[<>:\"/\\\\|?*\\x00-\\x1F]+", "_");
        s = s.replaceAll("[\\s]+", "_");
        s = s.replaceAll("_+", "_");
        s = s.replaceAll("^[._\\-]+|[._\\-]+$", "");
        return s;
    }

    /** Builds the final {@code .mp4} filename (e.g. {@code 02_FirstMirror_dies.mp4}). */
    public static String buildFilename(boolean autoNumber, int clipNumber, String slug) {
        String clean = sanitizeClipSlug(slug);
        if (clean.isEmpty()) clean = "Clip";
        if (autoNumber) {
            int n = Math.max(1, Math.min(999, clipNumber));
            // Avoid double prefix if user typed "02_Fight" into the clip name box
            if (LEADING_NUM.matcher(clean).matches()) {
                return clean + ".mp4";
            }
            return String.format(Locale.ROOT, "%02d_%s.mp4", n, clean);
        }
        return clean + ".mp4";
    }

    public static Path buildOutputPath(Config cfg, int clipNumber, String slug) {
        Path dir = safePath(cfg != null ? cfg.active_folder : "");
        if (dir == null) dir = defaultVideosDir().resolve("2025 Montage Clips");
        String fn = buildFilename(cfg == null || cfg.auto_number, clipNumber, slug);
        return dir.resolve(fn);
    }

    public static String formatBytes(long bytes) {
        if (bytes < 1024L) return bytes + " B";
        if (bytes < 1024L * 1024L) return String.format(Locale.ROOT, "%.1f KB", bytes / 1024.0);
        if (bytes < 1024L * 1024L * 1024L) return String.format(Locale.ROOT, "%.1f MB", bytes / (1024.0 * 1024.0));
        return String.format(Locale.ROOT, "%.2f GB", bytes / (1024.0 * 1024.0 * 1024.0));
    }

    public static String formatTime(double sec) {
        if (sec < 0) sec = 0;
        int whole = (int) Math.floor(sec);
        int mins = whole / 60;
        double rem = sec - mins * 60;
        return String.format(Locale.ROOT, "%d:%04.1f", mins, rem);
    }

    /** Opens {@code folderPath} in Windows Explorer (creating it first if missing), non-blocking. */
    public static String openFolderInExplorer(String folderPath) {
        Path dir = safePath(folderPath);
        if (dir == null) return "Invalid folder path";
        try {
            Files.createDirectories(dir);
            String os = System.getProperty("os.name", "").toLowerCase(Locale.ROOT);
            if (os.contains("win")) {
                new ProcessBuilder("explorer.exe", dir.toAbsolutePath().toString()).start();
            } else if (os.contains("mac")) {
                new ProcessBuilder("open", dir.toAbsolutePath().toString()).start();
            } else {
                new ProcessBuilder("xdg-open", dir.toAbsolutePath().toString()).start();
            }
            return "";
        } catch (Throwable t) {
            return "Could not open folder: " + t.getMessage();
        }
    }
}
