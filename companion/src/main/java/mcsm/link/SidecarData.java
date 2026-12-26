package mcsm.link;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * Pure-Java data model, atomic JSON persistence, and animation maths for {@code flashback/mcsm/<uuid>.json}.
 *
 * <p>Kept completely free of Minecraft classes so it is easy to reason about and test independently.
 */
public final class SidecarData {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();

    private SidecarData() {}

    public static final class PanelDoc {
        public int version = 2;
        public String replay = "";
        public String name = "";
        public String file = "";
        public boolean copy = false;
        public String made = "";
        public String status = "";
        public String note = "";
        public int seq_order = 0;
        public String exported_file = "";
        public List<EventItem> events = new ArrayList<>();
        public List<MomentItem> moments = new ArrayList<>();
        public List<MarkerItem> markers = new ArrayList<>();
        public List<CutSpan> cuts = new ArrayList<>();
        public MusicConfig music = null;
        public List<MusicConfig> songs = new ArrayList<>();
        public List<String> groups = new ArrayList<>();
        public List<CaptionItem> captions = new ArrayList<>();
        public NowPlayingConfig now_playing = new NowPlayingConfig();
        public DayCounterConfig day_counter = new DayCounterConfig();
        public PendingAreaTimelapse pending_area_timelapse = null;

        public void normalize() {
            if (status == null) status = "";
            if (note == null) note = "";
            if (seq_order < 0) seq_order = 0;
            if (seq_order > 999) seq_order = 999;
            if (exported_file == null) exported_file = "";
            if (now_playing == null) now_playing = new NowPlayingConfig();
            now_playing.normalize();
            if (day_counter == null) day_counter = new DayCounterConfig();
            day_counter.normalize();
            if (events == null) events = new ArrayList<>();
            if (moments == null) moments = new ArrayList<>();
            if (markers == null) markers = new ArrayList<>();
            for (MarkerItem mk : markers) {
                if (mk != null) mk.normalize();
            }
            markers.removeIf(mk -> mk == null);
            markers.sort(java.util.Comparator.comparingInt(mk -> mk.tick));
            if (cuts == null) cuts = new ArrayList<>();
            for (CutSpan cs : cuts) {
                if (cs != null) cs.normalize();
            }
            cuts.removeIf(cs -> cs == null || cs.end_tick <= cs.start_tick);
            cuts.sort(java.util.Comparator.comparingInt(cs -> cs.start_tick));
            if (captions == null) captions = new ArrayList<>();
            if (songs == null) songs = new ArrayList<>();
            if (groups == null) groups = new ArrayList<>();
            List<String> cleanGroups = new ArrayList<>();
            java.util.Set<String> seenGroups = new java.util.HashSet<>();
            for (String g : groups) {
                if (g == null) continue;
                String t = g.trim();
                if (!t.isEmpty() && seenGroups.add(t.toLowerCase(java.util.Locale.ROOT))) {
                    cleanGroups.add(t);
                }
            }
            for (CaptionItem c : captions) {
                c.normalize();
                if (!c.group.isEmpty() && seenGroups.add(c.group.toLowerCase(java.util.Locale.ROOT))) {
                    cleanGroups.add(c.group);
                }
            }
            groups = cleanGroups;
            if (songs.isEmpty() && music != null) {
                if (music.track_name == null || music.track_name.isEmpty()) music.track_name = "mcsm music";
                songs.add(music);
            }
            for (int i = 0; i < songs.size(); i++) {
                MusicConfig s = songs.get(i);
                s.normalizeFields();
                if (s.id == null || s.id.isEmpty()) s.id = UUID.randomUUID().toString().substring(0, 8);
                if (s.track_name == null || s.track_name.isEmpty()) {
                    s.track_name = i == 0 ? "mcsm music" : makeTrackName(s.name, s.id);
                }
            }
            music = songs.isEmpty() ? null : songs.get(0);
        }

        public static String makeTrackName(String songName, String id) {
            String base = songName == null ? "song" : songName.replaceAll("\\.[^.]+$", "").trim();
            if (base.length() > 18) base = base.substring(0, 18).trim();
            if (base.isEmpty()) base = id == null ? "song" : id;
            return "mcsm: " + base;
        }
    }

    public static final class NowPlayingConfig {
        public boolean enabled = false;
        public String position = "left";      // left, right, top-left, top-right, bottom-left, bottom-right
        public String style = "card";         // card, minimal, neon
        public double duration_sec = 7.0;     // 0 = always while song plays; >0 = slide in & fade out after N sec
        public String accent_colour = "#FFCC44";
        public boolean show_eq = true;
        public String custom_title = "";
        public String custom_artist = "";

        // Optional advanced adjustments ("More adjustments" drawer)
        public double scale = 1.0;            // 0.5 .. 2.0
        public int offset_x = 0;              // -250 .. +250 px
        public int offset_y = 0;              // -250 .. +250 px
        public double bg_opacity = 0.76;      // 0.0 (transparent) .. 1.0 (solid)
        public String bg_colour = "#10131A";
        public String title_colour = "#FFFFFF";
        public String artist_colour = "#B8C2D4";
        public String header_text = "NOW PLAYING"; // blank hides header line
        public boolean show_artist = true;
        public boolean show_progress = false;
        public int stripe_width = 3;          // 0 .. 8 px
        public int padding = 9;               // 4 .. 20 px
        public boolean bold_title = false;
        public boolean text_shadow = true;
        public double start_delay_sec = 0.0;  // delay before appearing after song starts
        public String anim_style = "slide";   // slide, fade, none
        public double anim_in_sec = 0.55;
        public double anim_out_sec = 0.65;

        public void normalize() {
            if (position == null || position.isBlank()) position = "left";
            if (style == null || style.isBlank()) style = "card";
            if (accent_colour == null || accent_colour.isBlank()) accent_colour = "#FFCC44";
            if (bg_colour == null || bg_colour.isBlank()) bg_colour = "#10131A";
            if (title_colour == null || title_colour.isBlank()) title_colour = "#FFFFFF";
            if (artist_colour == null || artist_colour.isBlank()) artist_colour = "#B8C2D4";
            if (header_text == null) header_text = "NOW PLAYING";
            if (custom_title == null) custom_title = "";
            if (custom_artist == null) custom_artist = "";
            if (anim_style == null || anim_style.isBlank()) anim_style = "slide";
            if (duration_sec < 0.0) duration_sec = 0.0;
            if (scale < 0.5 || scale > 2.5) scale = 1.0;
            if (bg_opacity < 0.0 || bg_opacity > 1.0) bg_opacity = 0.76;
            if (stripe_width < 0) stripe_width = 0;
            if (stripe_width > 12) stripe_width = 12;
            if (padding < 3 || padding > 24) padding = 9;
            if (start_delay_sec < 0.0) start_delay_sec = 0.0;
            if (anim_in_sec < 0.05 || anim_in_sec > 5.0) anim_in_sec = 0.55;
            if (anim_out_sec < 0.05 || anim_out_sec > 5.0) anim_out_sec = 0.65;
        }

        public void resetDefaults() {
            boolean wasEnabled = this.enabled;
            this.position = "left";
            this.style = "card";
            this.duration_sec = 7.0;
            this.accent_colour = "#FFCC44";
            this.show_eq = true;
            this.custom_title = "";
            this.custom_artist = "";
            this.scale = 1.0;
            this.offset_x = 0;
            this.offset_y = 0;
            this.bg_opacity = 0.76;
            this.bg_colour = "#10131A";
            this.title_colour = "#FFFFFF";
            this.artist_colour = "#B8C2D4";
            this.header_text = "NOW PLAYING";
            this.show_artist = true;
            this.show_progress = false;
            this.stripe_width = 3;
            this.padding = 9;
            this.bold_title = false;
            this.text_shadow = true;
            this.start_delay_sec = 0.0;
            this.anim_style = "slide";
            this.anim_in_sec = 0.55;
            this.anim_out_sec = 0.65;
            this.enabled = wasEnabled;
        }
    }

    public static final class DayCounterConfig {
        public boolean enabled = false;
        public String position = "top-left";  // top-left, top-right, top-center, bottom-left, bottom-right
        public String style = "card";         // card, minimal, cinematic
        public boolean show_time = true;      // show 07:30 · Morning alongside Day N
        public boolean show_icon = true;      // draw pixel sun / sunset / moon badge
        public boolean preview_only = false;  // if true, visible while editing but hidden in exported MP4
        public String prefix = "DAY ";        // e.g. "DAY ", "Day ", "SERVER DAY "
        public int day_offset = 0;            // e.g. +1 if you want Day 0 to show as Day 1
        public double scale = 1.0;            // 0.5 .. 2.5
        public int offset_x = 0;
        public int offset_y = 0;
        public String accent_colour = "#FFCC44";
        public double bg_opacity = 0.74;

        public void normalize() {
            if (position == null || position.isBlank()) position = "top-left";
            if (style == null || style.isBlank()) style = "card";
            if (prefix == null) prefix = "DAY ";
            if (accent_colour == null || accent_colour.isBlank()) accent_colour = "#FFCC44";
            if (scale < 0.5 || scale > 2.5) scale = 1.0;
            if (bg_opacity < 0.0 || bg_opacity > 1.0) bg_opacity = 0.74;
        }

        public void resetDefaults() {
            boolean wasEnabled = this.enabled;
            this.position = "top-left";
            this.style = "card";
            this.show_time = true;
            this.show_icon = true;
            this.preview_only = false;
            this.prefix = "DAY ";
            this.day_offset = 0;
            this.scale = 1.0;
            this.offset_x = 0;
            this.offset_y = 0;
            this.accent_colour = "#FFCC44";
            this.bg_opacity = 0.74;
            this.enabled = wasEnabled;
        }
    }

    public static final String[] MARKER_CATEGORIES = {
            "Highlight", "Funny", "Build", "Fight", "Story", "Music", "Cut / Skip", "Note"
    };
    public static final String[] MARKER_COLOURS = {
            "#FFCC33", "#55EE66", "#33CCFF", "#FF4444", "#BB66FF", "#FF8833", "#99A3B2", "#F0F4FF"
    };

    public static String markerColourForCategory(String cat) {
        if (cat != null) {
            for (int i = 0; i < MARKER_CATEGORIES.length; i++) {
                if (MARKER_CATEGORIES[i].equalsIgnoreCase(cat.trim())) {
                    return MARKER_COLOURS[i];
                }
            }
        }
        return MARKER_COLOURS[0];
    }

    public static final class AreaTimelapseSpan {
        public int start_tick = 0;
        public int end_tick = 0;
        public double output_sec = 15.0;
        public double soft_sec = 1.2;
    }

    public static final class PendingAreaTimelapse {
        public double center_x = 0.0;
        public double center_y = 70.0;
        public double center_z = 0.0;
        public double radius = 55.0;
        public double cam_height = 28.0;
        public double cam_dist = 34.0;
        public String cam_mode = "fixed"; // fixed, pan, none
        public boolean use_exact_cam = false;
        public double cam_x = 0.0;
        public double cam_y = 100.0;
        public double cam_z = 0.0;
        public float cam_yaw = 0.0f;
        public float cam_pitch = 25.0f;
        public double cam_azimuth_deg = 45.0;
        public double pan_arc_deg = 35.0;
        public List<AreaTimelapseSpan> spans = new ArrayList<>();
    }

    public static final class CutSpan {
        public String id = "";
        public int start_tick = 0;
        public int end_tick = 0;
        public boolean enabled = true;
        public String label = "";

        public void normalize() {
            if (id == null || id.isBlank()) id = UUID.randomUUID().toString().substring(0, 8);
            if (start_tick < 0) start_tick = 0;
            if (end_tick < start_tick) {
                int tmp = start_tick;
                start_tick = end_tick;
                end_tick = tmp;
            }
            if (label == null) label = "";
        }
    }

    public static final class MarkerItem {
        public String id = "";
        public int tick = 0;
        public String title = "";
        public String category = "Highlight";
        public String colour = "#FFCC33";
        public String note = "";
        public double x = 0.0;
        public double y = 0.0;
        public double z = 0.0;
        public boolean has_pos = false;
        public String created = "";

        public void normalize() {
            if (id == null || id.isBlank()) id = UUID.randomUUID().toString().substring(0, 8);
            if (tick < 0) tick = 0;
            if (title == null) title = "";
            if (category == null || category.isBlank()) category = "Highlight";
            if (colour == null || colour.isBlank()) colour = markerColourForCategory(category);
            if (note == null) note = "";
            if (created == null) created = "";
        }
    }

    public static final class EventItem {
        public int tick;
        public String kind = "";
        public String player = "";
        public String text = "";
    }

    public static final class MomentItem {
        public int tick;
        public int end_tick;
        public String title = "";
        public double score;
        public String mood = "";
        public List<String> tags = new ArrayList<>();
    }

    public static final class BeatItem {
        public double sec;
        public int tick;
        public int beat;
        public int bar;
        public boolean is_bar;
    }

    public static final class DuckRegion {
        public double start_sec = 0.0;   // seconds into the audio clip
        public double end_sec = 4.0;
        public double volume = 0.25;     // dipped volume multiplier (0..1)
        public double ramp_sec = 0.4;    // smooth transition ramp
    }

    public static final class LyricLine {
        public double start_sec = 0.0;
        public double end_sec = 0.0;
        public String text = "";
    }

    public static final class MusicConfig {
        public String id = "";
        public String track_name = "";
        public String file = "";
        public String wav = "";
        public String timeline_file = "";
        public String name = "";
        public double bpm = 120.0;
        public double first_beat = 0.0;
        public int beats_per_bar = 4;
        public double start = 0.0;
        public double offset = 0.0;
        public double clip_length = 0.0;  // 0 = full song
        public Double until = null;
        public Double duration = null;
        public double volume = 1.0;
        public double pan = 0.0;          // -1.0 (left) .. 0.0 (center) .. +1.0 (right)
        public double fade_in = 0.0;
        public double fade_out = 0.0;
        public String fade_curve = "smooth"; // smooth, linear, exp
        public double bass = 0.0;
        public double mid = 0.0;
        public double treble = 0.0;
        public double speed = 1.0;        // 0.5 .. 2.0
        public boolean reverse = false;
        public boolean loop = false;
        public String muffle = "off";     // off, light, heavy
        public double reverb = 0.0;       // 0.0 .. 1.0
        public boolean normalize = false;
        public boolean smooth_dynamics = false; // gentle 2.5:1 soft leveller (lifts quiet intros & tames huge loud spikes)
        public Double measured_rms_db = null;
        public Double measured_peak_db = null;
        public String added_at = "";
        public double last_split_sec = -1.0; // remembered non-destructive split/cut point in song seconds
        public int last_split_tick = -1;     // remembered timeline tick of last split/cut
        public String continued_from = "";      // replay name this song continuation came from
        public String continued_from_uuid = ""; // replay UUID this song continuation came from
        public double lyric_offset = 0.0; // fine-tune synced lyrics earlier/later in seconds
        public String lyric_source = "";
        public List<LyricLine> lyrics = new ArrayList<>();
        public List<DuckRegion> ducks = new ArrayList<>();
        public List<BeatItem> beats = new ArrayList<>();

        public void normalizeFields() {
            if (beats == null) beats = new ArrayList<>();
            if (ducks == null) ducks = new ArrayList<>();
            if (lyrics == null) lyrics = new ArrayList<>();
            if (lyric_source == null) lyric_source = "";
            if (continued_from == null) continued_from = "";
            if (continued_from_uuid == null) continued_from_uuid = "";
            if (fade_curve == null || fade_curve.isEmpty()) fade_curve = "smooth";
            if (muffle == null || muffle.isEmpty()) muffle = "off";
            if (speed < 0.5 || speed > 2.0) speed = 1.0;
            if (pan < -1.0) pan = -1.0;
            if (pan > 1.0) pan = 1.0;
            if (reverb < 0.0) reverb = 0.0;
            if (reverb > 1.0) reverb = 1.0;
        }

        public String playablePath() {
            if (wav != null && !wav.isEmpty()) return wav;
            return file == null ? "" : file;
        }
    }

    public static final class CaptionItem {
        public String id = "";
        public String group = "";
        /** Optional link to the MusicConfig.id that generated this 3D lyric line (for 1-click re-sync / clear). */
        public String song_id = "";
        /** Original song timestamp (seconds) of this lyric line, when generated from song lyrics. */
        public double song_sec = -1.0;
        public double song_end_sec = -1.0;
        public String text = "New caption";
        public double x = 0.0;
        public double y = 70.0;
        public double z = 0.0;
        public float yaw = 0.0f;
        public float pitch = 0.0f;
        public float roll = 0.0f;
        /** "fixed" (default: stays put in 3D world like a sign), "vertical", or "center". */
        public String facing = "fixed";
        /** If true, 3D caption renders cleanly in front of ALL blocks (Minecraft TextDisplay FLAG_SEE_THROUGH). */
        public boolean see_through = false;
        /** If true, renders as a crisp 2D screen-locked overlay (never clipped by blocks; positioned by screen_x/screen_y). */
        public boolean screen_mode = false;
        public float screen_x = 0.5f;       // 0.0 (left) .. 0.5 (center) .. 1.0 (right)
        public float screen_y = 0.5f;       // 0.0 (top)  .. 0.5 (center) .. 1.0 (bottom)
        public float size = 3.0f;
        public float scale_x = 1.0f;        // 0.2 .. 25.0 horizontal stretch multiplier (great for long wall/hallway banners!)
        public int letter_spacing = 0;      // 0 .. 12 extra spaces between characters to spread text cleanly along walls
        public String colour = "#FFFFFF";
        public String colour2 = "";         // optional 2nd colour for left-to-right gradient
        public boolean bold = false;
        public boolean italic = false;
        public boolean underline = false;
        public boolean strikethrough = false;
        public boolean outline = false;     // crisp border behind text
        public String outline_colour = "#000000";
        public float depth = 0.0f;          // 0.0 .. 0.40 true 3D extruded thickness
        public boolean halo = false;        // soft glow halo behind letters
        public String align = "center";     // center, left, right
        public boolean shadow = true;
        public boolean glow = true;
        public int background = 0;
        public float opacity = 1.0f;
        public int start_tick = 0;
        public int end_tick = -1;           // -1 = until end of recording
        /** Optional link to another caption's id so this caption follows it automatically. */
        public String after_id = "";
        /** "end" (start after parent ends) or "start" (start after parent starts, for staggered multi-line reveals). */
        public String after_mode = "end";
        /** Gap in seconds after parent's end/start (negative = overlap). */
        public float after_gap = 0.3f;
        /** Duration in seconds when linked (<= 0 keeps explicit end_tick / Until End). */
        public float duration_sec = 0.0f;
        /** Entrance: none, fade, pop, rise, drop, slide-left, slide-right, slam, bounce, flip, spin-in, zoom, typewriter, words, letters-fade, glitch-in */
        public String anim = "fade";
        /** Continuous motion while visible: none, float, pulse, sway, shake, rainbow */
        public String idle = "none";
        /** Exit: fade, shrink, drop, rise, slide-left, slide-right, flip-out, glitch-out */
        public String exit = "fade";
        public float anim_sec = 0.5f;
        public float fade_out_sec = 0.4f;

        public void normalize() {
            if (id == null || id.isEmpty()) id = UUID.randomUUID().toString().substring(0, 8);
            group = group == null ? "" : group.trim();
            song_id = song_id == null ? "" : song_id.trim();
            if (text == null) text = "";
            if (facing == null || (!facing.equals("fixed") && !facing.equals("vertical") && !facing.equals("center"))) {
                facing = "fixed";
            }
            if (colour == null || colour.isEmpty()) colour = "#FFFFFF";
            if (colour2 == null) colour2 = "";
            if (outline_colour == null || outline_colour.isEmpty()) outline_colour = "#000000";
            if (align == null || (!align.equals("center") && !align.equals("left") && !align.equals("right"))) align = "center";
            if (anim == null || anim.isEmpty()) anim = "fade";
            if (idle == null || idle.isEmpty()) idle = "none";
            if (exit == null || exit.isEmpty()) exit = "fade";
            if (screen_x < 0.02f) screen_x = 0.02f;
            if (screen_x > 0.98f) screen_x = 0.98f;
            if (screen_y < 0.02f) screen_y = 0.02f;
            if (screen_y > 0.98f) screen_y = 0.98f;
            if (size < 0.05f) size = 0.05f;
            if (size > 30.0f) size = 30.0f;
            if (scale_x <= 0.01f) scale_x = 1.0f;
            if (scale_x < 0.2f) scale_x = 0.2f;
            if (scale_x > 25.0f) scale_x = 25.0f;
            if (letter_spacing < 0) letter_spacing = 0;
            if (letter_spacing > 12) letter_spacing = 12;
            if (depth < 0.0f) depth = 0.0f;
            if (depth > 0.5f) depth = 0.5f;
            if (opacity < 0.0f) opacity = 0.0f;
            if (opacity > 1.0f) opacity = 1.0f;
            if (anim_sec < 0.0f) anim_sec = 0.0f;
            if (fade_out_sec < 0.0f) fade_out_sec = 0.0f;
            if (after_id == null) after_id = "";
            if (after_mode == null || (!after_mode.equals("end") && !after_mode.equals("start"))) after_mode = "end";
            if (duration_sec < 0.0f) duration_sec = 0.0f;
        }

        public static int parseRgb(String col, int fallback) {
            if (col == null || col.isBlank()) return fallback;
            String s = col.trim();
            if (s.startsWith("#") && s.length() == 7) {
                try {
                    return Integer.parseInt(s.substring(1), 16) & 0xFFFFFF;
                } catch (NumberFormatException ignored) {}
            }
            return switch (s.toLowerCase()) {
                case "black" -> 0x000000;
                case "dark_blue" -> 0x0000AA;
                case "dark_green" -> 0x00AA00;
                case "dark_aqua" -> 0x00AAAA;
                case "dark_red" -> 0xAA0000;
                case "dark_purple" -> 0xAA00AA;
                case "gold" -> 0xFFAA00;
                case "gray" -> 0xAAAAAA;
                case "dark_gray" -> 0x555555;
                case "blue" -> 0x5555FF;
                case "green" -> 0x55FF55;
                case "aqua" -> 0x55FFFF;
                case "red" -> 0xFF5555;
                case "light_purple" -> 0xFF55FF;
                case "yellow" -> 0xFFFF55;
                case "white" -> 0xFFFFFF;
                default -> fallback;
            };
        }

        public int rgbInt() { return parseRgb(colour, 0xFFFFFF); }
        public int rgb2Int() { return parseRgb(colour2, rgbInt()); }
        public int outlineRgbInt() { return parseRgb(outline_colour, 0x000000); }

        public static float[] toFloats(int rgb) {
            return new float[]{((rgb >> 16) & 0xFF) / 255.0f, ((rgb >> 8) & 0xFF) / 255.0f, (rgb & 0xFF) / 255.0f};
        }

        public static String fromFloats(float[] rgb) {
            int r = Math.max(0, Math.min(255, Math.round(rgb[0] * 255.0f)));
            int g = Math.max(0, Math.min(255, Math.round(rgb[1] * 255.0f)));
            int b = Math.max(0, Math.min(255, Math.round(rgb[2] * 255.0f)));
            return String.format("#%02X%02X%02X", r, g, b);
        }

        public float[] rgbFloats() { return toFloats(rgbInt()); }
        public void setRgbFloats(float[] rgb) { this.colour = fromFloats(rgb); }
        public float[] rgb2Floats() { return toFloats(rgb2Int()); }
        public void setRgb2Floats(float[] rgb) { this.colour2 = fromFloats(rgb); }
        public float[] outlineRgbFloats() { return toFloats(outlineRgbInt()); }
        public void setOutlineRgbFloats(float[] rgb) { this.outline_colour = fromFloats(rgb); }

        public CaptionItem deepCopy(String newId) {
            CaptionItem copy = GSON.fromJson(GSON.toJson(this), CaptionItem.class);
            copy.id = newId;
            return copy;
        }
    }

    public static final class EvalResult {
        public final boolean visible;
        public final float opacity;
        public final float scaleMul;
        public final float offsetX;
        public final float offsetY;
        public final float offsetZ;
        public final float extraPitchDeg;
        public final float extraYawDeg;
        public final float extraRollDeg;
        /** 0..1 progress for kinetic character/word reveals (1 = fully revealed). */
        public final float revealProgress;
        /** true when glitch scramble characters should be shown on unrevealed letters. */
        public final boolean glitchActive;
        /** Continuous phase in seconds for rainbow/wave idle animations. */
        public final float idleTime;

        public EvalResult(boolean visible, float opacity, float scaleMul, float offsetX, float offsetY, float offsetZ,
                          float extraPitchDeg, float extraYawDeg, float extraRollDeg,
                          float revealProgress, boolean glitchActive, float idleTime) {
            this.visible = visible;
            this.opacity = opacity;
            this.scaleMul = scaleMul;
            this.offsetX = offsetX;
            this.offsetY = offsetY;
            this.offsetZ = offsetZ;
            this.extraPitchDeg = extraPitchDeg;
            this.extraYawDeg = extraYawDeg;
            this.extraRollDeg = extraRollDeg;
            this.revealProgress = revealProgress;
            this.glitchActive = glitchActive;
            this.idleTime = idleTime;
        }
    }

    /**
     * Evaluates visibility, entrance animation, idle motion, and exit animation for one caption.
     *
     * <p>When {@code forceLivePreview} is true (paused in editor with this caption selected), the caption
     * stays visible at full opacity so live edits are seen immediately without scrubbing or reloading.
     */
    public static EvalResult evaluateCaption(CaptionItem c, double currentTick, double videoSec,
                                             double startSec, double endSec) {
        return evaluateCaption(c, currentTick, videoSec, startSec, endSec, false, -1.0);
    }

    public static EvalResult evaluateCaption(CaptionItem c, double currentTick, double videoSec,
                                             double startSec, double endSec,
                                             boolean forceLivePreview, double animPreviewElapsedSec) {
        c.normalize();
        if (c.text == null || c.text.isBlank()) {
            return new EvalResult(false, 0, 1, 0, 0, 0, 0, 0, 0, 1, false, 0);
        }

        // Wall-clock animation preview mode (triggered by "Preview anim" button while paused!)
        if (animPreviewElapsedSec >= 0.0) {
            double fakeDur = Math.max(c.anim_sec + c.fade_out_sec + 1.2, 2.2);
            return evalAtRelative(c, animPreviewElapsedSec, fakeDur - animPreviewElapsedSec, true);
        }

        // Live real-time editing while paused & selected: always visible at full look!
        if (forceLivePreview) {
            return new EvalResult(true, Math.max(0.05f, c.opacity), 1.0f, 0, 0, 0, 0, 0, 0, 1.0f, false, 0f);
        }

        if (currentTick < c.start_tick - 0.001) return new EvalResult(false, 0, 1, 0, 0, 0, 0, 0, 0, 0, false, 0);
        if (c.end_tick >= 0 && currentTick > c.end_tick + 0.001) return new EvalResult(false, 0, 1, 0, 0, 0, 0, 0, 0, 0, false, 0);

        double sinceStart = Math.max(0.0, videoSec - startSec);
        double untilEnd = c.end_tick >= 0 ? Math.max(0.0, endSec - videoSec) : Double.POSITIVE_INFINITY;
        return evalAtRelative(c, sinceStart, untilEnd, c.end_tick >= 0);
    }

    private static EvalResult evalAtRelative(CaptionItem c, double sinceStart, double untilEnd, boolean hasEnd) {
        float alpha = c.opacity;
        float scale = 1.0f;
        float ox = 0.0f, oy = 0.0f, oz = 0.0f;
        float ep = 0.0f, ey = 0.0f, er = 0.0f;
        float reveal = 1.0f;
        boolean glitch = false;

        // 1) Entrance animation
        float inDur = c.anim_sec;
        if (inDur > 0.001f && sinceStart < inDur) {
            float p = (float) Math.max(0.0, Math.min(1.0, sinceStart / inDur));
            float easeOut = 1.0f - (1.0f - p) * (1.0f - p) * (1.0f - p);
            float backOut = 1.0f + 2.70158f * (float) Math.pow(p - 1.0f, 3) + 1.70158f * (float) Math.pow(p - 1.0f, 2);
            switch (c.anim) {
                case "fade" -> alpha *= easeOut;
                case "pop" -> {
                    scale = Math.max(0.02f, backOut);
                    alpha *= Math.min(1.0f, p * 3.0f);
                }
                case "rise" -> {
                    oy = -(1.0f - easeOut) * c.size * 0.75f;
                    alpha *= easeOut;
                }
                case "drop" -> {
                    oy = (1.0f - easeOut) * c.size * 0.75f;
                    alpha *= easeOut;
                }
                case "slide-left" -> {
                    ox = (1.0f - easeOut) * c.size * 1.4f;
                    alpha *= easeOut;
                }
                case "slide-right" -> {
                    ox = -(1.0f - easeOut) * c.size * 1.4f;
                    alpha *= easeOut;
                }
                case "slam" -> {
                    if (p < 0.72f) {
                        float sp = p / 0.72f;
                        scale = 1.0f + (1.0f - sp * sp * sp) * 2.0f;
                        alpha *= Math.min(1.0f, sp * 3.5f);
                    } else {
                        float sp = (p - 0.72f) / 0.28f;
                        float shk = (float) (Math.sin(sp * Math.PI * 6.0) * (1.0 - sp) * c.size * 0.08);
                        ox += shk;
                        oy += shk * 0.6f;
                    }
                }
                case "bounce" -> {
                    float drop = (float) (Math.exp(-5.0 * p) * Math.cos(10.0 * p));
                    oy = Math.abs(drop) * c.size * 0.95f;
                    alpha *= Math.min(1.0f, p * 4.0f);
                }
                case "flip" -> {
                    ep = -90.0f * (1.0f - easeOut);
                    alpha *= easeOut;
                }
                case "spin-in" -> {
                    ey = 180.0f * (1.0f - easeOut);
                    scale = 0.2f + 0.8f * easeOut;
                    alpha *= easeOut;
                }
                case "zoom" -> {
                    scale = 0.05f + 0.95f * easeOut;
                    oz = -(1.0f - easeOut) * c.size * 2.2f;
                    alpha *= easeOut;
                }
                case "typewriter", "words", "letters-fade" -> {
                    reveal = p;
                }
                case "glitch-in" -> {
                    reveal = p;
                    glitch = true;
                    ox = (float) (Math.sin(p * 85.0) * (1.0 - p) * c.size * 0.06);
                }
                default -> {}
            }
        }

        // 2) Continuous idle motion
        float tIdle = (float) sinceStart;
        switch (c.idle) {
            case "float" -> oy += (float) Math.sin(tIdle * 2.2) * c.size * 0.08f;
            case "pulse" -> scale *= 1.0f + (float) Math.sin(tIdle * 3.5) * 0.06f;
            case "sway" -> er += (float) Math.sin(tIdle * 1.8) * 4.5f;
            case "shake" -> {
                ox += (float) Math.sin(tIdle * 47.0) * c.size * 0.025f;
                oy += (float) Math.cos(tIdle * 53.0) * c.size * 0.025f;
            }
            default -> {}
        }

        // 3) Exit animation
        if (hasEnd && c.fade_out_sec > 0.001f && untilEnd < c.fade_out_sec) {
            float p = (float) Math.max(0.0, Math.min(1.0, untilEnd / c.fade_out_sec)); // 1 -> 0 as leaving
            float leave = 1.0f - p;
            float easeIn = leave * leave;
            switch (c.exit) {
                case "none" -> {}
                case "shrink" -> { scale *= Math.max(0.02f, p); alpha *= p; }
                case "drop" -> { oy -= easeIn * c.size * 0.8f; alpha *= p; }
                case "rise" -> { oy += easeIn * c.size * 0.8f; alpha *= p; }
                case "slide-left" -> { ox -= easeIn * c.size * 1.4f; alpha *= p; }
                case "slide-right" -> { ox += easeIn * c.size * 1.4f; alpha *= p; }
                case "flip-out" -> { ep += 90.0f * easeIn; alpha *= p; }
                case "glitch-out" -> { reveal = p; glitch = true; alpha *= Math.min(1.0f, p * 2.0f); }
                default -> alpha *= p;
            }
        }

        if (alpha <= 0.02f) return new EvalResult(false, 0, scale, ox, oy, oz, ep, ey, er, reveal, glitch, tIdle);
        return new EvalResult(true, Math.max(0.0f, Math.min(1.0f, alpha)), scale, ox, oy, oz, ep, ey, er, reveal, glitch, tIdle);
    }

    /**
     * Resolves linked caption chains (propagating {@code start_tick} / {@code end_tick} from parent to child,
     * with cycle detection). Moving a parent caption automatically moves every caption chained after it.
     */
    public static void resolveCaptionLinks(List<CaptionItem> caps) {
        if (caps == null || caps.isEmpty()) return;
        java.util.Map<String, CaptionItem> byId = new java.util.HashMap<>();
        for (CaptionItem c : caps) {
            c.normalize();
            byId.put(c.id, c);
        }
        java.util.Set<String> resolved = new java.util.HashSet<>();
        java.util.Set<String> visiting = new java.util.HashSet<>();
        for (CaptionItem c : caps) {
            resolveOne(c, byId, resolved, visiting);
        }
    }

    private static void resolveOne(CaptionItem c, java.util.Map<String, CaptionItem> byId,
                                   java.util.Set<String> resolved, java.util.Set<String> visiting) {
        if (resolved.contains(c.id)) return;
        if (c.after_id == null || c.after_id.isEmpty() || c.after_id.equals(c.id)) {
            if (c.duration_sec > 0.01f) {
                c.end_tick = c.start_tick + Math.max(1, Math.round(c.duration_sec * 20.0f));
            }
            resolved.add(c.id);
            return;
        }
        CaptionItem parent = byId.get(c.after_id);
        if (parent == null || visiting.contains(c.id)) {
            // Broken link or cycle -> unlink cleanly so nothing hangs
            c.after_id = "";
            resolved.add(c.id);
            return;
        }
        visiting.add(c.id);
        resolveOne(parent, byId, resolved, visiting);
        visiting.remove(c.id);

        int prevLen = c.duration_sec > 0.01f
                ? Math.max(1, Math.round(c.duration_sec * 20.0f))
                : (c.end_tick >= 0 ? Math.max(1, c.end_tick - c.start_tick) : -1);

        int anchorTick;
        if ("start".equals(c.after_mode)) {
            anchorTick = parent.start_tick;
        } else {
            anchorTick = parent.end_tick >= 0 ? parent.end_tick : (parent.start_tick + 100);
        }
        int newStart = Math.max(0, anchorTick + Math.round(c.after_gap * 20.0f));
        c.start_tick = newStart;
        if (prevLen > 0) {
            c.end_tick = newStart + prevLen;
        } else if (c.end_tick >= 0 && c.end_tick <= newStart) {
            c.end_tick = newStart + 100;
        }
        resolved.add(c.id);
    }

    /** Returns the root caption id of the chain containing {@code captionId}. */
    public static String chainRootId(List<CaptionItem> caps, String captionId) {
        if (caps == null || captionId == null || captionId.isEmpty()) return captionId;
        java.util.Map<String, CaptionItem> byId = new java.util.HashMap<>();
        for (CaptionItem c : caps) byId.put(c.id, c);
        String cur = captionId;
        java.util.Set<String> seen = new java.util.HashSet<>();
        while (cur != null && !cur.isEmpty() && seen.add(cur)) {
            CaptionItem item = byId.get(cur);
            if (item == null || item.after_id == null || item.after_id.isEmpty() || !byId.containsKey(item.after_id)) {
                return cur;
            }
            cur = item.after_id;
        }
        return captionId;
    }

    /** True if {@code candidateId} is in the same linked chain as {@code rootId}. */
    public static boolean inChain(List<CaptionItem> caps, String candidateId, String rootId) {
        if (rootId == null || rootId.isEmpty()) return false;
        return rootId.equals(chainRootId(caps, candidateId));
    }

    public static String toJson(PanelDoc doc) {
        return GSON.toJson(doc);
    }

    public static PanelDoc fromJson(String raw) {
        PanelDoc d = GSON.fromJson(raw, PanelDoc.class);
        if (d != null) d.normalize();
        return d;
    }

    public static PanelDoc load(Path path, String replayUuid, String replayName) {
        if (Files.isRegularFile(path)) {
            try {
                String raw = Files.readString(path, StandardCharsets.UTF_8);
                PanelDoc doc = GSON.fromJson(raw, PanelDoc.class);
                if (doc != null) {
                    doc.normalize();
                    if (doc.replay == null || doc.replay.isEmpty()) doc.replay = replayUuid;
                    if (doc.name == null || doc.name.isEmpty()) doc.name = replayName;
                    return doc;
                }
            } catch (Throwable ignored) {}
        }
        PanelDoc empty = new PanelDoc();
        empty.replay = replayUuid == null ? "" : replayUuid;
        empty.name = replayName == null ? "" : replayName;
        return empty;
    }

    public static void saveAtomic(Path path, PanelDoc doc) throws IOException {
        doc.version = 2;
        doc.normalize();
        Files.createDirectories(path.getParent());
        Path part = path.resolveSibling(path.getFileName().toString() + ".part");
        Files.writeString(part, GSON.toJson(doc), StandardCharsets.UTF_8);
        try {
            Files.move(part, path, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException e) {
            Files.move(part, path, StandardCopyOption.REPLACE_EXISTING);
        }
    }
}
