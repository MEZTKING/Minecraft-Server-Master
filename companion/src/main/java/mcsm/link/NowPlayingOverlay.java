package mcsm.link;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;

import java.lang.reflect.Method;
import java.util.List;
import java.util.Locale;

/**
 * Renders a sleek optional "Now Playing" music card on the side of the screen during both
 * live Flashback editing and Flashback video export.
 *
 * <p>Version-agnostic across MC 1.21.5–1.21.11 ({@code GuiGraphics}) and MC 26.1+
 * ({@code GuiGraphicsExtractor}) via cached reflection for {@code fill} and {@code drawString}/{@code text}.
 */
public final class NowPlayingOverlay {
    private static volatile boolean methodsResolved = false;
    private static Method mFill = null;
    private static Method mDrawString = null;

    private NowPlayingOverlay() {}

    public static void render(Object guiGraphics) {
        if (guiGraphics == null) return;
        try {
            if (!FlashbackBridge.isReplayOpen()) return;
            SidecarData.PanelDoc doc = WorldCaptionManager.getDoc();
            if (doc == null || doc.now_playing == null || !doc.now_playing.enabled) return;

            SidecarData.NowPlayingConfig cfg = doc.now_playing;
            cfg.normalize();
            doc.normalize();

            ActiveSong active = findActiveSong(doc);
            if (active == null) return;

            // Compute fade / slide animation based on elapsed seconds since this song started
            double elapsed = Math.max(0.0, active.elapsedSec);
            double showSec = cfg.duration_sec; // 0 = always while playing
            double animIn = 0.55;
            double animOut = 0.65;
            double alpha = 1.0;
            double slide = 1.0; // 0 = off-screen, 1 = resting position

            if (elapsed < animIn) {
                double t = elapsed / animIn;
                slide = 1.0 - Math.pow(1.0 - t, 3.0);
                alpha = Math.min(1.0, t * 1.4);
            }
            if (showSec > 0.1) {
                if (elapsed > showSec) return;
                double rem = showSec - elapsed;
                if (rem < animOut) {
                    double t = Math.max(0.0, rem / animOut);
                    slide = Math.pow(t, 2.0);
                    alpha = t;
                }
            }
            if (alpha <= 0.02) return;

            resolveMethods(guiGraphics.getClass());
            if (mFill == null || mDrawString == null) return;

            Minecraft mc = Minecraft.getInstance();
            Font font = mc.font;
            if (font == null) return;

            int screenW = mc.getWindow().getGuiScaledWidth();
            int screenH = mc.getWindow().getGuiScaledHeight();
            if (screenW <= 0 || screenH <= 0) return;

            String title = active.title;
            String artist = active.artist;
            String header = "NOW PLAYING";

            int eqW = cfg.show_eq ? 18 : 0;
            int padX = 10;
            int padY = 7;
            int accentW = 3;
            int textW = Math.max(
                    font.width(title),
                    Math.max(artist.isEmpty() ? 0 : font.width(artist), font.width(header))
            );
            int cardW = Math.min(screenW - 24, accentW + padX + eqW + textW + padX);
            int lineH = 11;
            int lines = artist.isEmpty() ? 2 : 3;
            int cardH = padY * 2 + lines * lineH;

            int marginX = 14;
            int marginY = 16;
            boolean onRight = cfg.position.contains("right");

            int targetX = onRight ? (screenW - cardW - marginX) : marginX;
            int targetY;
            if (cfg.position.startsWith("top")) {
                targetY = marginY;
            } else if (cfg.position.startsWith("bottom")) {
                targetY = screenH - cardH - marginY;
            } else {
                // Mid-left / Mid-right ("left" / "right")
                targetY = (screenH - cardH) / 2;
            }

            // Smooth slide-in from the nearest horizontal edge
            int slideOffset = (int) Math.round((1.0 - slide) * (cardW + marginX + 12));
            int x = onRight ? (targetX + slideOffset) : (targetX - slideOffset);
            int y = targetY;

            int accentRgb = parseHexRgb(cfg.accent_colour, 0xFFCC44);
            int aFull = clampByte((int) Math.round(alpha * 255.0));
            int bgAlpha = "minimal".equals(cfg.style)
                    ? clampByte((int) Math.round(alpha * 105.0))
                    : clampByte((int) Math.round(alpha * 195.0));

            int bgCol = (bgAlpha << 24) | 0x10131A;
            int accentCol = (aFull << 24) | accentRgb;
            int borderCol = (clampByte((int) Math.round(alpha * ("neon".equals(cfg.style) ? 230.0 : 90.0))) << 24)
                    | ("neon".equals(cfg.style) ? accentRgb : 0xFFFFFF);

            // Background card + border
            fill(guiGraphics, x, y, x + cardW, y + cardH, bgCol);
            if ("neon".equals(cfg.style)) {
                fill(guiGraphics, x, y, x + cardW, y + 1, borderCol);
                fill(guiGraphics, x, y + cardH - 1, x + cardW, y + cardH, borderCol);
                fill(guiGraphics, x, y, x + 1, y + cardH, borderCol);
                fill(guiGraphics, x + cardW - 1, y, x + cardW, y + cardH, borderCol);
            } else if (!"minimal".equals(cfg.style)) {
                fill(guiGraphics, x, y, x + cardW, y + 1, borderCol);
                fill(guiGraphics, x, y + cardH - 1, x + cardW, y + cardH, borderCol);
            }

            // Side accent stripe (outer edge)
            if (onRight) {
                fill(guiGraphics, x + cardW - accentW, y, x + cardW, y + cardH, accentCol);
            } else {
                fill(guiGraphics, x, y, x + accentW, y + cardH, accentCol);
            }

            int contentX = x + (onRight ? padX : (accentW + padX));

            // Animated equalizer bars (synced to video elapsed time so export is buttery smooth!)
            if (cfg.show_eq) {
                int barBaseY = y + cardH - padY - 1;
                int maxBarH = Math.max(10, cardH - padY * 2 - 4);
                double t = elapsed;
                for (int b = 0; b < 3; b++) {
                    double wave = 0.5 + 0.5 * Math.sin(t * (6.2 + b * 2.1) + b * 1.7);
                    double wave2 = 0.5 + 0.5 * Math.cos(t * (3.7 + b * 1.4) + b * 0.9);
                    int bh = Math.max(3, (int) Math.round((0.22 + 0.78 * wave * wave2) * maxBarH));
                    int bx = contentX + b * 5;
                    fill(guiGraphics, bx, barBaseY - bh, bx + 3, barBaseY, accentCol);
                }
                contentX += eqW;
            }

            // Text lines
            int headerCol = (clampByte((int) Math.round(alpha * 220.0)) << 24) | accentRgb;
            int titleCol = (aFull << 24) | 0xFFFFFF;
            int artistCol = (clampByte((int) Math.round(alpha * 205.0)) << 24) | 0xB8C2D4;

            int ty = y + padY;
            drawText(guiGraphics, font, header, contentX, ty, headerCol, true);
            ty += lineH;
            drawText(guiGraphics, font, trimToWidth(font, title, cardW - eqW - padX * 2 - accentW), contentX, ty, titleCol, true);
            if (!artist.isEmpty()) {
                ty += lineH;
                drawText(guiGraphics, font, trimToWidth(font, artist, cardW - eqW - padX * 2 - accentW), contentX, ty, artistCol, false);
            }
        } catch (Throwable ignored) {}
    }

    private static final class ActiveSong {
        final String title;
        final String artist;
        final double elapsedSec;

        ActiveSong(String title, String artist, double elapsedSec) {
            this.title = title;
            this.artist = artist;
            this.elapsedSec = elapsedSec;
        }
    }

    private static ActiveSong findActiveSong(SidecarData.PanelDoc doc) {
        SidecarData.NowPlayingConfig cfg = doc.now_playing;
        List<SidecarData.MusicConfig> songs = doc.songs;
        if (songs == null || songs.isEmpty()) {
            // Allow custom text even with no song attached
            if (!cfg.custom_title.isEmpty()) {
                return new ActiveSong(cfg.custom_title, cfg.custom_artist, Math.max(0.0, FlashbackBridge.videoSecondsAt(FlashbackBridge.activeTickDouble())));
            }
            return null;
        }
        double curTick = FlashbackBridge.activeTickDouble();
        SidecarData.MusicConfig best = null;
        double bestElapsed = -1.0;

        for (SidecarData.MusicConfig s : songs) {
            s.normalizeFields();
            int[] ticks = FlashbackBridge.getAudioTicksForTrack(s.track_name);
            int startTick = ticks.length > 0 ? ticks[0] : FlashbackBridge.tickForVideoSeconds(s.start);
            double elapsed = (curTick - startTick) / 20.0;
            if (elapsed < -0.05) continue;
            double maxDur = s.clip_length > 0.05
                    ? s.clip_length
                    : (s.duration != null && s.duration > 0 ? Math.max(1.0, (s.duration - s.offset) / Math.max(0.5, s.speed)) : 9999.0);
            if (!s.loop && elapsed > maxDur + 0.5) continue;
            // Pick the most recently started active song
            if (best == null || elapsed < bestElapsed) {
                best = s;
                bestElapsed = Math.max(0.0, elapsed);
            }
        }
        if (best == null) return null;

        String title = cfg.custom_title;
        String artist = cfg.custom_artist;
        if (title == null || title.isBlank()) {
            String clean = LyricsService.cleanSongQuery(best.name);
            String[] parts = clean.split("\\s+[-–—]\\s+", 2);
            if (parts.length == 2) {
                artist = (artist == null || artist.isBlank()) ? parts[0].trim() : artist;
                title = parts[1].trim();
            } else {
                title = clean.isEmpty() ? best.name : clean;
            }
        }
        return new ActiveSong(title, artist == null ? "" : artist.trim(), bestElapsed);
    }

    private static String trimToWidth(Font font, String s, int maxW) {
        if (s == null || maxW <= 20) return s == null ? "" : s;
        if (font.width(s) <= maxW) return s;
        String out = s;
        while (out.length() > 3 && font.width(out + "...") > maxW) {
            out = out.substring(0, out.length() - 1);
        }
        return out + "...";
    }

    private static void resolveMethods(Class<?> cls) {
        if (methodsResolved) return;
        synchronized (NowPlayingOverlay.class) {
            if (methodsResolved) return;
            methodsResolved = true;
            // fill(int, int, int, int, int) -> "fill" (26.1+ & dev) or "method_25294" (1.21.x Intermediary)
            for (String name : new String[]{"fill", "method_25294"}) {
                try {
                    mFill = cls.getMethod(name, int.class, int.class, int.class, int.class, int.class);
                    break;
                } catch (NoSuchMethodException ignored) {}
            }
            // text / drawString(Font, String, int, int, int, boolean)
            for (String name : new String[]{"text", "drawString", "method_51433"}) {
                try {
                    mDrawString = cls.getMethod(name, Font.class, String.class, int.class, int.class, int.class, boolean.class);
                    break;
                } catch (NoSuchMethodException ignored) {}
            }
        }
    }

    private static void fill(Object gg, int x1, int y1, int x2, int y2, int color) {
        try {
            mFill.invoke(gg, x1, y1, x2, y2, color);
        } catch (Throwable ignored) {}
    }

    private static void drawText(Object gg, Font font, String text, int x, int y, int color, boolean shadow) {
        try {
            mDrawString.invoke(gg, font, text, x, y, color, shadow);
        } catch (Throwable ignored) {}
    }

    private static int parseHexRgb(String hex, int def) {
        if (hex == null) return def;
        String s = hex.trim();
        if (s.startsWith("#")) s = s.substring(1);
        try {
            return Integer.parseInt(s, 16) & 0xFFFFFF;
        } catch (NumberFormatException ignored) {
            return def;
        }
    }

    private static int clampByte(int v) {
        return Math.max(0, Math.min(255, v));
    }
}
