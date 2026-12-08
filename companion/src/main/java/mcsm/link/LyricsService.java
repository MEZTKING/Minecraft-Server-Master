package mcsm.link;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Pure-Java synced lyrics helper:
 * <ul>
 *   <li>Auto-fetches synced LRC lyrics from the free public LRCLIB catalog ({@code lrclib.net}).</li>
 *   <li>Parses standard {@code .lrc} and {@code .srt} subtitle files (including multi-timestamp LRC lines and {@code [offset:ms]}).</li>
 *   <li>Cleans YouTube/download song filenames into clean search queries automatically.</li>
 * </ul>
 */
public final class LyricsService {
    private static final Gson GSON = new Gson();
    private static final HttpClient HTTP = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(8))
            .followRedirects(HttpClient.Redirect.NORMAL)
            .build();

    private static final Pattern LRC_TIME = Pattern.compile("\\[(\\d{1,3}):(\\d{2})(?:[.:](\\d{1,3}))?]");
    private static final Pattern LRC_OFFSET = Pattern.compile("\\[offset\\s*:\\s*([+-]?\\d+)]", Pattern.CASE_INSENSITIVE);
    private static final Pattern SRT_TIME = Pattern.compile(
            "(\\d{1,2}):(\\d{2}):(\\d{2})[,.](\\d{1,3})\\s*-->\\s*(\\d{1,2}):(\\d{2}):(\\d{2})[,.](\\d{1,3})");

    private LyricsService() {}

    public static final class Candidate {
        public String trackName = "";
        public String artistName = "";
        public String albumName = "";
        public double duration = 0.0;
        public String syncedLyrics = "";
        public String plainLyrics = "";
        public double firstTimestampSec = -1.0;
        public double lastTimestampSec = -1.0;

        public boolean hasSynced() {
            return syncedLyrics != null && !syncedLyrics.isBlank();
        }

        public String displayLabel() {
            int mins = (int) (duration / 60.0);
            int secs = (int) Math.round(duration % 60.0);
            String dur = duration > 0 ? String.format("%d:%02d", mins, secs) : "";
            String firstTag = "";
            if (hasSynced() && firstTimestampSec >= 0.0) {
                int fm = (int) (firstTimestampSec / 60.0);
                int fs = (int) Math.round(firstTimestampSec % 60.0);
                if (fs == 60) { fm++; fs = 0; }
                firstTag = String.format("1st %d:%02d", fm, fs);
            }
            String meta = "";
            if (!dur.isEmpty() && !firstTag.isEmpty()) meta = " (" + dur + ", " + firstTag + ")";
            else if (!dur.isEmpty()) meta = " (" + dur + ")";
            else if (!firstTag.isEmpty()) meta = " (" + firstTag + ")";
            String tag = hasSynced() ? "[Synced]" : "[Plain]";
            String artist = (artistName != null && !artistName.isEmpty()) ? (" - " + artistName) : "";
            return (tag + " " + trackName + artist + meta).trim();
        }
    }

    /** Turns a filename like {@code "02 Breaking Benjamin - Blow Me Away.flac"} into {@code "Breaking Benjamin - Blow Me Away"}. */
    public static String cleanSongQuery(String filename) {
        if (filename == null) return "";
        String s = filename.trim();
        int slash = Math.max(s.lastIndexOf('/'), s.lastIndexOf('\\'));
        if (slash >= 0) s = s.substring(slash + 1);
        int dot = s.lastIndexOf('.');
        if (dot > 0) s = s.substring(0, dot);
        // Strip leading track/disc numbers ("02 ", "02 - ", "43. ", "1-04 ")
        s = s.replaceAll("^\\s*(?:\\d{1,2}[-.]\\d{1,3}|\\d{1,3})(?:\\s*[-._)]\\s*|\\s+)", "");
        // Strip YouTube IDs in brackets [xxxx] and common noise tags in parentheses
        s = s.replaceAll("\\[[^\\]]*]", " ");
        s = s.replaceAll("(?i)\\((?:official|lyric|lyrics|audio|video|music video|hd|4k|hq|visualizer|full|ost|mv|remaster[^)]*|feat\\.[^)]*)\\)", " ");
        s = s.replace('_', ' ');
        s = s.replaceAll("\\s{2,}", " ").trim();
        return s;
    }

    /**
     * Multi-strategy LRCLIB search: automatically tries artist+track split, full cleaned query,
     * title-only after dash, and title without parentheses, then ranks synced matches by closest
     * duration to {@code audioDurationSec}.
     */
    public static List<Candidate> smartSearch(String rawQuery, double audioDurationSec) throws IOException, InterruptedException {
        String clean = cleanSongQuery(rawQuery);
        if (clean.isEmpty()) clean = rawQuery == null ? "" : rawQuery.trim();
        if (clean.isEmpty()) return new ArrayList<>();

        List<Candidate> out = new ArrayList<>();
        // 1) If "Artist - Track", try structured artist_name + track_name first!
        String[] split = clean.split("\\s+[-–—]\\s+", 2);
        if (split.length == 2) {
            String artist = split[0].trim();
            String track = split[1].trim();
            if (!artist.isEmpty() && !track.isEmpty()) {
                out = queryLrclibParams("artist_name=" + enc(artist) + "&track_name=" + enc(track));
                if (out.isEmpty()) {
                    String trackNoParens = track.replaceAll("\\([^)]*\\)", " ").replaceAll("\\s{2,}", " ").trim();
                    if (!trackNoParens.isEmpty() && !trackNoParens.equals(track)) {
                        out = queryLrclibParams("artist_name=" + enc(artist) + "&track_name=" + enc(trackNoParens));
                    }
                }
            }
        }
        // 2) Full cleaned query
        if (out.isEmpty()) {
            out = queryLrclibParams("q=" + enc(clean));
        }
        // 3) Just the track title after " - " (great for "Baldur's Gate 3 OST - The Power (Credits Song)")
        if (out.isEmpty() && split.length == 2) {
            String track = split[1].trim();
            if (!track.isEmpty()) {
                out = queryLrclibParams("q=" + enc(track));
                if (out.isEmpty()) {
                    String trackNoParens = track.replaceAll("\\([^)]*\\)", " ").replaceAll("\\s{2,}", " ").trim();
                    if (!trackNoParens.isEmpty() && !trackNoParens.equals(track)) {
                        out = queryLrclibParams("q=" + enc(trackNoParens));
                    }
                }
            }
        }
        // 4) Strip any remaining parentheses from full query
        if (out.isEmpty()) {
            String noParens = clean.replaceAll("\\([^)]*\\)", " ").replaceAll("\\s{2,}", " ").trim();
            if (!noParens.isEmpty() && !noParens.equals(clean)) {
                out = queryLrclibParams("q=" + enc(noParens));
            }
        }

        // Compute first/last lyric timestamps for every synced candidate
        for (Candidate c : out) {
            populateTimestampBounds(c);
        }

        // Smart consensus + duration + end-fit ranking:
        // LRCLIB sometimes has a mis-tagged upload whose duration matches (e.g. 205s) while its timestamps
        // come from a shorter radio edit (e.g. 189s, starting 16s early!). Counting how many same-duration
        // candidates agree on firstTimestampSec (±2s) cleanly rejects mis-tagged outliers!
        final double durTarget = audioDurationSec;
        java.util.IdentityHashMap<Candidate, Double> scores = new java.util.IdentityHashMap<>();
        for (Candidate c : out) {
            double score = 0.0;
            if (c.hasSynced()) score += 1000.0;
            double durDiff = (durTarget > 5.0 && c.duration > 5.0) ? Math.abs(c.duration - durTarget) : 999.0;
            boolean durClose = durDiff <= 4.0;
            if (durTarget > 5.0 && c.duration > 5.0) {
                if (durClose) score += 200.0 - durDiff * 4.0;
                else score += Math.max(0.0, 120.0 - durDiff * 3.0);
            }
            if (c.hasSynced() && c.firstTimestampSec >= 0.0) {
                int peers = 0;
                for (Candidate other : out) {
                    if (other == c || !other.hasSynced() || other.firstTimestampSec < 0.0) continue;
                    boolean otherClose = durTarget <= 5.0 || other.duration <= 5.0
                            || Math.abs(other.duration - durTarget) <= 4.5;
                    if (durClose && !otherClose) continue;
                    if (Math.abs(other.firstTimestampSec - c.firstTimestampSec) <= 2.0) peers++;
                }
                // Strongly reward timing consensus among matching-duration synced entries
                score += Math.min(peers, 12) * 18.0;

                // Penalize LRC files that end suspiciously early compared to audioDurationSec
                // (e.g. a 189s edit ending at 3:01 on a 3:25 track -> 24s trailing dead air vs ~8s)
                if (durTarget > 30.0 && c.lastTimestampSec > 10.0) {
                    double tailGap = durTarget - c.lastTimestampSec;
                    if (tailGap < -4.0) {
                        score -= 40.0; // lyrics run past the end of the audio!
                    } else if (tailGap > 22.0) {
                        score -= Math.min(35.0, (tailGap - 22.0) * 1.5);
                    }
                }
            }
            scores.put(c, score);
        }

        out.sort((a, b) -> Double.compare(scores.getOrDefault(b, 0.0), scores.getOrDefault(a, 0.0)));

        // Deduplicate near-identical timing variants so the picker shows distinct choices instead of 5 copies
        List<Candidate> dedup = new ArrayList<>();
        java.util.Set<String> seen = new java.util.HashSet<>();
        for (Candidate c : out) {
            int durBucket = (int) Math.round(c.duration);
            int firstBucket = c.firstTimestampSec >= 0.0 ? (int) Math.round(c.firstTimestampSec / 1.5) : -1;
            String key = (c.hasSynced() ? "S|" : "P|")
                    + c.trackName.toLowerCase(java.util.Locale.ROOT).trim() + "|"
                    + c.artistName.toLowerCase(java.util.Locale.ROOT).trim() + "|"
                    + durBucket + "|" + firstBucket;
            if (seen.add(key)) dedup.add(c);
        }
        return dedup;
    }

    private static void populateTimestampBounds(Candidate c) {
        if (c == null || !c.hasSynced()) return;
        List<SidecarData.LyricLine> parsed = parseLrc(c.syncedLyrics);
        if (!parsed.isEmpty()) {
            c.firstTimestampSec = parsed.get(0).start_sec;
            c.lastTimestampSec = parsed.get(parsed.size() - 1).start_sec;
        }
    }

    /** Queries LRCLIB public search API and returns candidates sorted with synced lyrics first. */
    public static List<Candidate> searchLrclib(String query) throws IOException, InterruptedException {
        return smartSearch(query, 0.0);
    }

    private static String enc(String s) {
        return URLEncoder.encode(s.trim(), StandardCharsets.UTF_8);
    }

    private static List<Candidate> queryLrclibParams(String queryParams) throws IOException, InterruptedException {
        List<Candidate> out = new ArrayList<>();
        URI uri = URI.create("https://lrclib.net/api/search?" + queryParams);
        HttpRequest req = HttpRequest.newBuilder(uri)
                .timeout(Duration.ofSeconds(10))
                .header("User-Agent", "mcsm-link/" + McsmLink.VERSION + " (Minecraft Server Master)")
                .header("Accept", "application/json")
                .GET()
                .build();
        HttpResponse<String> resp = HTTP.send(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        if (resp.statusCode() < 200 || resp.statusCode() >= 300) {
            throw new IOException("LRCLIB returned HTTP " + resp.statusCode());
        }
        JsonElement root = GSON.fromJson(resp.body(), JsonElement.class);
        if (root == null || !root.isJsonArray()) return out;
        JsonArray arr = root.getAsJsonArray();
        for (JsonElement el : arr) {
            if (!el.isJsonObject()) continue;
            JsonObject o = el.getAsJsonObject();
            Candidate c = new Candidate();
            c.trackName = strField(o, "trackName");
            c.artistName = strField(o, "artistName");
            c.albumName = strField(o, "albumName");
            if (o.has("duration") && o.get("duration").isJsonPrimitive()) {
                try { c.duration = o.get("duration").getAsDouble(); } catch (Throwable ignored) {}
            }
            c.syncedLyrics = strField(o, "syncedLyrics");
            c.plainLyrics = strField(o, "plainLyrics");
            if (!c.trackName.isEmpty() && (c.hasSynced() || !c.plainLyrics.isBlank())) {
                out.add(c);
            }
        }
        return out;
    }

    private static String strField(JsonObject o, String key) {
        if (!o.has(key) || o.get(key).isJsonNull()) return "";
        try { return o.get(key).getAsString(); } catch (Throwable ignored) { return ""; }
    }

    /** Looks for a matching {@code <song>.lrc} or {@code <song>.srt} right next to the audio file. */
    public static Path findAdjacentLyricsFile(String audioFilePath) {
        if (audioFilePath == null || audioFilePath.isBlank()) return null;
        try {
            Path p = Path.of(audioFilePath);
            String name = p.getFileName().toString();
            int dot = name.lastIndexOf('.');
            String stem = dot > 0 ? name.substring(0, dot) : name;
            Path lrc = p.resolveSibling(stem + ".lrc");
            if (Files.isRegularFile(lrc)) return lrc;
            Path srt = p.resolveSibling(stem + ".srt");
            if (Files.isRegularFile(srt)) return srt;
        } catch (Throwable ignored) {}
        return null;
    }

    /** Loads and parses a local {@code .lrc}, {@code .srt}, or plain-text lyrics file. */
    public static List<SidecarData.LyricLine> loadLocalFile(Path file, double fallbackDurationSec) throws IOException {
        String raw = Files.readString(file, StandardCharsets.UTF_8);
        if (raw.startsWith("\uFEFF")) raw = raw.substring(1); // strip UTF-8 BOM
        String lower = file.getFileName().toString().toLowerCase();
        if (lower.endsWith(".srt") || SRT_TIME.matcher(raw).find()) {
            List<SidecarData.LyricLine> srt = parseSrt(raw);
            if (!srt.isEmpty()) return srt;
        }
        List<SidecarData.LyricLine> lrc = parseLrc(raw);
        if (!lrc.isEmpty()) return lrc;
        return parsePlainTextEvenly(raw, fallbackDurationSec);
    }

    /** Parses standard LRC synced lyrics (supports multiple timestamps per line and {@code [offset:ms]}). */
    public static List<SidecarData.LyricLine> parseLrc(String lrcText) {
        List<SidecarData.LyricLine> lines = new ArrayList<>();
        if (lrcText == null || lrcText.isBlank()) return lines;
        double offsetSec = 0.0;
        for (String rawLine : lrcText.split("\\r?\\n")) {
            Matcher om = LRC_OFFSET.matcher(rawLine);
            if (om.find()) {
                try { offsetSec = Integer.parseInt(om.group(1)) / 1000.0; } catch (NumberFormatException ignored) {}
                continue;
            }
            Matcher tm = LRC_TIME.matcher(rawLine);
            List<Double> times = new ArrayList<>();
            int lastEnd = 0;
            while (tm.find()) {
                int min = Integer.parseInt(tm.group(1));
                int sec = Integer.parseInt(tm.group(2));
                String frac = tm.group(3);
                double f = 0.0;
                if (frac != null && !frac.isEmpty()) {
                    if (frac.length() == 1) f = Integer.parseInt(frac) / 10.0;
                    else if (frac.length() == 2) f = Integer.parseInt(frac) / 100.0;
                    else f = Integer.parseInt(frac.substring(0, 3)) / 1000.0;
                }
                double t = Math.max(0.0, min * 60.0 + sec + f - offsetSec);
                times.add(t);
                lastEnd = tm.end();
            }
            if (times.isEmpty()) continue;
            // Remove any inline enhanced-LRC word tags like <00:12.34>
            String lyric = rawLine.substring(lastEnd).replaceAll("<\\d{1,3}:\\d{2}(?:[.:]\\d{1,3})?>", "").trim();
            for (double t : times) {
                SidecarData.LyricLine ll = new SidecarData.LyricLine();
                ll.start_sec = Math.round(t * 1000.0) / 1000.0;
                ll.end_sec = -1.0;
                ll.text = lyric;
                lines.add(ll);
            }
        }
        lines.sort(Comparator.comparingDouble(a -> a.start_sec));

        // Compute clean end_sec from next timestamp (instrumental gaps with empty text act as clean stop markers!)
        List<SidecarData.LyricLine> cleaned = new ArrayList<>();
        for (int i = 0; i < lines.size(); i++) {
            SidecarData.LyricLine cur = lines.get(i);
            if (cur.text.isEmpty()) continue;
            double nextStart = (i + 1 < lines.size()) ? lines.get(i + 1).start_sec : (cur.start_sec + 4.5);
            double maxEnd = cur.start_sec + 7.5;
            cur.end_sec = Math.round(Math.max(cur.start_sec + 0.6, Math.min(nextStart, maxEnd)) * 1000.0) / 1000.0;
            cleaned.add(cur);
        }
        return cleaned;
    }

    /** Parses standard SubRip ({@code .srt}) subtitles. */
    public static List<SidecarData.LyricLine> parseSrt(String srtText) {
        List<SidecarData.LyricLine> out = new ArrayList<>();
        if (srtText == null || srtText.isBlank()) return out;
        String[] blocks = srtText.trim().split("\\r?\\n\\s*\\r?\\n");
        for (String block : blocks) {
            String[] rows = block.split("\\r?\\n");
            int timeRow = -1;
            Matcher m = null;
            for (int i = 0; i < rows.length; i++) {
                Matcher cand = SRT_TIME.matcher(rows[i]);
                if (cand.find()) {
                    timeRow = i;
                    m = cand;
                    break;
                }
            }
            if (timeRow < 0 || m == null) continue;
            double s = toSec(m.group(1), m.group(2), m.group(3), m.group(4));
            double e = toSec(m.group(5), m.group(6), m.group(7), m.group(8));
            StringBuilder sb = new StringBuilder();
            for (int i = timeRow + 1; i < rows.length; i++) {
                String clean = rows[i].replaceAll("<[^>]+>", "").trim();
                if (!clean.isEmpty()) {
                    if (sb.length() > 0) sb.append('\n');
                    sb.append(clean);
                }
            }
            String txt = sb.toString().trim();
            if (txt.isEmpty()) continue;
            SidecarData.LyricLine ll = new SidecarData.LyricLine();
            ll.start_sec = Math.round(s * 1000.0) / 1000.0;
            ll.end_sec = Math.round(Math.max(s + 0.5, e) * 1000.0) / 1000.0;
            ll.text = txt;
            out.add(ll);
        }
        out.sort(Comparator.comparingDouble(a -> a.start_sec));
        return out;
    }

    /** Fallback for plain un-timed lyrics: spaces non-empty lines evenly across the song duration. */
    public static List<SidecarData.LyricLine> parsePlainTextEvenly(String plainText, double durationSec) {
        List<String> raw = new ArrayList<>();
        if (plainText != null) {
            for (String line : plainText.split("\\r?\\n")) {
                String t = line.trim();
                if (!t.isEmpty() && !t.startsWith("[")) raw.add(t);
            }
        }
        List<SidecarData.LyricLine> out = new ArrayList<>();
        if (raw.isEmpty()) return out;
        double dur = durationSec > 5.0 ? durationSec : (raw.size() * 3.5);
        double step = Math.max(1.2, (dur * 0.90) / raw.size());
        double t = Math.min(2.0, dur * 0.05);
        for (String line : raw) {
            SidecarData.LyricLine ll = new SidecarData.LyricLine();
            ll.start_sec = Math.round(t * 100.0) / 100.0;
            ll.end_sec = Math.round((t + Math.min(step - 0.1, 4.5)) * 100.0) / 100.0;
            ll.text = line;
            out.add(ll);
            t += step;
        }
        return out;
    }

    private static double toSec(String hh, String mm, String ss, String ms) {
        double frac = ms.length() == 1 ? Integer.parseInt(ms) / 10.0
                : (ms.length() == 2 ? Integer.parseInt(ms) / 100.0
                : Integer.parseInt(ms.substring(0, 3)) / 1000.0);
        return Integer.parseInt(hh) * 3600.0 + Integer.parseInt(mm) * 60.0 + Integer.parseInt(ss) + frac;
    }
}
