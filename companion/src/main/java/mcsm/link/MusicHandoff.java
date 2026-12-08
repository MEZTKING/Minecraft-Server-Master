package mcsm.link;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

/**
 * Cross-instance song continuation handoff stored in {@code %LOCALAPPDATA%\mcsm\music_handoff.json}.
 *
 * <p>When you split or end a song on Clip 1 (in any Minecraft version), MCSM writes the exact
 * continuation timestamp ({@code next_offset_sec}) plus volume, EQ, speed, and lyrics here.
 * Opening Clip 2 (even in a different Minecraft version!) lets you click <b>+ Continue song</b>
 * to pick up at the exact sample where Clip 1 ended.
 */
public final class MusicHandoff {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();

    public static final class Payload {
        public String file = "";
        public String name = "";
        public double next_offset_sec = 0.0;
        public double volume = 0.22;
        public double speed = 1.0;
        public double pan = 0.0;
        public double bass = 0.0;
        public double mid = 0.0;
        public double treble = 0.0;
        public double reverb = 0.0;
        public String muffle = "off";
        public boolean normalize = false;
        public String fade_curve = "smooth";
        public double bpm = 120.0;
        public double first_beat = 0.0;
        public int beats_per_bar = 4;
        public Double duration = null;
        public List<SidecarData.LyricLine> lyrics = new ArrayList<>();
        public String lyric_source = "";
        public double lyric_offset = 0.0;
        public String from_replay = "";
        public String from_replay_uuid = "";
        public String saved_at = "";
    }

    private static volatile Payload cached = null;
    private static volatile long cachedMtime = -1L;
    private static volatile long lastPollMs = 0L;

    private MusicHandoff() {}

    public static Path handoffPath() {
        String local = System.getenv("LOCALAPPDATA");
        if (local != null && !local.isBlank()) {
            return Path.of(local, "mcsm", "music_handoff.json");
        }
        String xdg = System.getenv("XDG_DATA_HOME");
        if (xdg != null && !xdg.isBlank()) {
            return Path.of(xdg, "mcsm", "music_handoff.json");
        }
        return Path.of(System.getProperty("user.home", "."), ".local", "share", "mcsm", "music_handoff.json");
    }

    public static Payload save(SidecarData.MusicConfig m, double nextOffsetSec, String fromReplay) {
        return save(m, nextOffsetSec, fromReplay, WorldCaptionManager.getActiveReplayUuid());
    }

    public static Payload save(SidecarData.MusicConfig m, double nextOffsetSec, String fromReplay, String fromReplayUuid) {
        if (m == null || m.file == null || m.file.isBlank()) return null;
        Payload p = new Payload();
        p.file = m.file;
        p.name = m.name != null ? m.name : Path.of(m.file).getFileName().toString();
        p.next_offset_sec = Math.max(0.0, Math.round(nextOffsetSec * 100.0) / 100.0);
        p.volume = m.volume;
        p.speed = m.speed;
        p.pan = m.pan;
        p.bass = m.bass;
        p.mid = m.mid;
        p.treble = m.treble;
        p.reverb = m.reverb;
        p.muffle = m.muffle != null ? m.muffle : "off";
        p.normalize = m.normalize;
        p.fade_curve = m.fade_curve != null ? m.fade_curve : "smooth";
        p.bpm = m.bpm;
        p.first_beat = m.first_beat;
        p.beats_per_bar = m.beats_per_bar;
        p.duration = m.duration;
        if (m.lyrics != null && !m.lyrics.isEmpty()) {
            p.lyrics = new ArrayList<>(m.lyrics);
        }
        p.lyric_source = m.lyric_source != null ? m.lyric_source : "";
        p.lyric_offset = m.lyric_offset;
        p.from_replay = fromReplay != null ? fromReplay : "";
        p.from_replay_uuid = fromReplayUuid != null ? fromReplayUuid : "";
        p.saved_at = Instant.now().toString();
        try {
            Path dst = handoffPath();
            Files.createDirectories(dst.getParent());
            Path tmp = dst.resolveSibling(dst.getFileName().toString() + ".part");
            Files.writeString(tmp, GSON.toJson(p), StandardCharsets.UTF_8);
            Files.move(tmp, dst, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            cached = p;
            cachedMtime = Files.getLastModifiedTime(dst).toMillis();
        } catch (Throwable t) {
            try {
                Path dst = handoffPath();
                Files.createDirectories(dst.getParent());
                Files.writeString(dst, GSON.toJson(p), StandardCharsets.UTF_8);
                cached = p;
            } catch (Throwable ignored) {}
        }
        return p;
    }

    /** Cached read (polls filesystem at most once per second so ImGui rendering has zero I/O lag). */
    public static Payload loadCached() {
        long now = System.currentTimeMillis();
        if (now - lastPollMs < 1000L) return cached;
        lastPollMs = now;
        try {
            Path p = handoffPath();
            if (!Files.isRegularFile(p)) {
                cached = null;
                cachedMtime = -1L;
                return null;
            }
            long mt = Files.getLastModifiedTime(p).toMillis();
            if (mt == cachedMtime && cached != null) return cached;
            Payload loaded = GSON.fromJson(Files.readString(p, StandardCharsets.UTF_8), Payload.class);
            if (loaded == null || loaded.file == null || loaded.file.isBlank() || !Files.isRegularFile(Path.of(loaded.file))) {
                cached = null;
            } else {
                if (loaded.lyrics == null) loaded.lyrics = new ArrayList<>();
                cached = loaded;
            }
            cachedMtime = mt;
        } catch (Throwable ignored) {}
        return cached;
    }
}
