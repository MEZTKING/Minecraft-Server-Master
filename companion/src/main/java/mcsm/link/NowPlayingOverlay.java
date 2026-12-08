package mcsm.link;

import com.mojang.blaze3d.vertex.PoseStack;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;

import java.lang.reflect.Method;
import java.util.List;

/**
 * Renders a sleek optional "Now Playing" music card on the side of the screen during both
 * live Flashback editing and Flashback video export.
 *
 * <p>Version-agnostic across MC 1.21.5–1.21.11 ({@code GuiGraphics}) and MC 26.1+
 * ({@code GuiGraphicsExtractor}) via cached reflection for {@code fill}, {@code drawString}/{@code text},
 * and {@code pose} scaling.
 */
public final class NowPlayingOverlay {
    private static volatile boolean methodsResolved = false;
    private static Method mFill = null;
    private static Method mDrawString = null;
    private static Method mPose = null;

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

            // Optional start delay after song begins
            double elapsed = active.elapsedSec - cfg.start_delay_sec;
            if (elapsed < 0.0) return;

            double showSec = cfg.duration_sec; // 0 = always while playing
            double animIn = cfg.anim_in_sec;
            double animOut = cfg.anim_out_sec;
            double alpha = 1.0;
            double slide = 1.0; // 0 = off-screen, 1 = resting position

            if (!"none".equals(cfg.anim_style)) {
                if (elapsed < animIn) {
                    double t = elapsed / animIn;
                    slide = "slide".equals(cfg.anim_style) ? (1.0 - Math.pow(1.0 - t, 3.0)) : 1.0;
                    alpha = Math.min(1.0, t * 1.35);
                }
                if (showSec > 0.1) {
                    if (elapsed > showSec) return;
                    double rem = showSec - elapsed;
                    if (rem < animOut) {
                        double t = Math.max(0.0, rem / animOut);
                        slide = "slide".equals(cfg.anim_style) ? Math.pow(t, 2.0) : 1.0;
                        alpha = t;
                    }
                }
            } else if (showSec > 0.1 && elapsed > showSec) {
                return;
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

            float scale = (float) Math.max(0.5, Math.min(2.5, cfg.scale));
            String header = cfg.header_text == null ? "" : cfg.header_text.trim();
            String title = cfg.bold_title ? ("\u00A7l" + active.title) : active.title;
            String artist = cfg.show_artist ? active.artist : "";

            int eqW = cfg.show_eq ? 18 : 0;
            int padX = Math.max(4, cfg.padding);
            int padY = Math.max(4, cfg.padding - 2);
            int accentW = Math.max(0, cfg.stripe_width);
            int maxTextW = Math.max(60, (int) ((screenW - 24) / scale) - accentW - padX * 2 - eqW);
            int textW = Math.min(maxTextW, Math.max(
                    font.width(title),
                    Math.max(artist.isEmpty() ? 0 : font.width(artist), header.isEmpty() ? 0 : font.width(header))
            ));
            int cardW = accentW + padX + eqW + textW + padX;
            int lineH = 11;
            int lines = (header.isEmpty() ? 0 : 1) + 1 + (artist.isEmpty() ? 0 : 1);
            int progH = cfg.show_progress ? 4 : 0;
            int cardH = padY * 2 + lines * lineH + progH;

            int scaledW = Math.round(cardW * scale);
            int scaledH = Math.round(cardH * scale);

            int marginX = 14;
            int marginY = 16;
            boolean onRight = cfg.position.contains("right");

            int targetX = (onRight ? (screenW - scaledW - marginX) : marginX) + cfg.offset_x;
            int targetY;
            if (cfg.position.startsWith("top")) {
                targetY = marginY;
            } else if (cfg.position.startsWith("bottom")) {
                targetY = screenH - scaledH - marginY;
            } else {
                targetY = (screenH - scaledH) / 2;
            }
            targetY += cfg.offset_y;

            int slideOffset = (int) Math.round((1.0 - slide) * (scaledW + marginX + 16));
            int drawX = onRight ? (targetX + slideOffset) : (targetX - slideOffset);
            int drawY = targetY;

            int accentRgb = parseHexRgb(cfg.accent_colour, 0xFFCC44);
            int bgRgb = parseHexRgb(cfg.bg_colour, 0x10131A);
            int titleRgb = parseHexRgb(cfg.title_colour, 0xFFFFFF);
            int artistRgb = parseHexRgb(cfg.artist_colour, 0xB8C2D4);

            int aFull = clampByte((int) Math.round(alpha * 255.0));
            double baseBgOp = "minimal".equals(cfg.style) ? (cfg.bg_opacity * 0.55) : cfg.bg_opacity;
            int bgAlpha = clampByte((int) Math.round(alpha * baseBgOp * 255.0));

            int bgCol = (bgAlpha << 24) | bgRgb;
            int accentCol = (aFull << 24) | accentRgb;
            int borderCol = (clampByte((int) Math.round(alpha * ("neon".equals(cfg.style) ? 230.0 : 90.0))) << 24)
                    | ("neon".equals(cfg.style) ? accentRgb : 0xFFFFFF);

            // Apply scale + translation around (drawX, drawY) so we draw cleanly in local [0..cardW, 0..cardH]
            Object poseObj = pushPoseScaled(guiGraphics, drawX, drawY, scale);
            int ox = (poseObj != null) ? 0 : drawX;
            int oy = (poseObj != null) ? 0 : drawY;
            try {
                if (bgAlpha > 1) {
                    fill(guiGraphics, ox, oy, ox + cardW, oy + cardH, bgCol);
                }
                if ("neon".equals(cfg.style)) {
                    fill(guiGraphics, ox, oy, ox + cardW, oy + 1, borderCol);
                    fill(guiGraphics, ox, oy + cardH - 1, ox + cardW, oy + cardH, borderCol);
                    fill(guiGraphics, ox, oy, ox + 1, oy + cardH, borderCol);
                    fill(guiGraphics, ox + cardW - 1, oy, ox + cardW, oy + cardH, borderCol);
                } else if (!"minimal".equals(cfg.style) && bgAlpha > 10) {
                    fill(guiGraphics, ox, oy, ox + cardW, oy + 1, borderCol);
                    fill(guiGraphics, ox, oy + cardH - 1, ox + cardW, oy + cardH, borderCol);
                }

                // Side accent stripe
                if (accentW > 0) {
                    if (onRight) {
                        fill(guiGraphics, ox + cardW - accentW, oy, ox + cardW, oy + cardH, accentCol);
                    } else {
                        fill(guiGraphics, ox, oy, ox + accentW, oy + cardH, accentCol);
                    }
                }

                int contentX = ox + (onRight ? padX : (accentW + padX));

                // Animated equalizer bars
                if (cfg.show_eq) {
                    int barBaseY = oy + cardH - padY - progH - 1;
                    int maxBarH = Math.max(10, cardH - padY * 2 - progH - 4);
                    double t = active.elapsedSec;
                    for (int b = 0; b < 3; b++) {
                        double wave = 0.5 + 0.5 * Math.sin(t * (6.2 + b * 2.1) + b * 1.7);
                        double wave2 = 0.5 + 0.5 * Math.cos(t * (3.7 + b * 1.4) + b * 0.9);
                        int bh = Math.max(3, (int) Math.round((0.22 + 0.78 * wave * wave2) * maxBarH));
                        int bx = contentX + b * 5;
                        fill(guiGraphics, bx, barBaseY - bh, bx + 3, barBaseY, accentCol);
                    }
                    contentX += eqW;
                }

                int headerCol = (clampByte((int) Math.round(alpha * 225.0)) << 24) | accentRgb;
                int titleCol = (aFull << 24) | titleRgb;
                int artistCol = (clampByte((int) Math.round(alpha * 215.0)) << 24) | artistRgb;

                int ty = oy + padY;
                if (!header.isEmpty()) {
                    drawText(guiGraphics, font, trimToWidth(font, header, maxTextW), contentX, ty, headerCol, cfg.text_shadow);
                    ty += lineH;
                }
                drawText(guiGraphics, font, trimToWidth(font, title, maxTextW), contentX, ty, titleCol, cfg.text_shadow);
                if (!artist.isEmpty()) {
                    ty += lineH;
                    drawText(guiGraphics, font, trimToWidth(font, artist, maxTextW), contentX, ty, artistCol, cfg.text_shadow);
                }

                // Optional bottom progress bar showing progress through this clip/song
                if (cfg.show_progress) {
                    int px1 = ox + (onRight ? padX : (accentW + padX));
                    int px2 = ox + cardW - (onRight ? (accentW + padX) : padX);
                    int py = oy + cardH - padY;
                    int trackCol = (clampByte((int) Math.round(alpha * 75.0)) << 24) | 0xFFFFFF;
                    fill(guiGraphics, px1, py, px2, py + 2, trackCol);
                    double frac = active.totalDurSec > 0.1 ? Math.max(0.0, Math.min(1.0, active.elapsedSec / active.totalDurSec)) : 0.0;
                    int fillX = px1 + (int) Math.round((px2 - px1) * frac);
                    if (fillX > px1) {
                        fill(guiGraphics, px1, py, fillX, py + 2, accentCol);
                    }
                }
            } finally {
                if (poseObj != null) popPose(poseObj);
            }
        } catch (Throwable ignored) {}
    }

    private static Object pushPoseScaled(Object guiGraphics, int x, int y, float scale) {
        if (mPose == null) return null;
        try {
            Object pose = mPose.invoke(guiGraphics);
            if (pose == null) return null;
            if (pose instanceof PoseStack ps) {
                ps.pushPose();
                ps.translate(x, y, 0.0f);
                ps.scale(scale, scale, 1.0f);
                return ps;
            }
            // MC 1.21.10+ & 26.1+: org.joml.Matrix3x2fStack
            Class<?> c = pose.getClass();
            c.getMethod("pushMatrix").invoke(pose);
            c.getMethod("translate", float.class, float.class).invoke(pose, (float) x, (float) y);
            c.getMethod("scale", float.class, float.class).invoke(pose, scale, scale);
            return pose;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void popPose(Object pose) {
        try {
            if (pose instanceof PoseStack ps) {
                ps.popPose();
            } else {
                pose.getClass().getMethod("popMatrix").invoke(pose);
            }
        } catch (Throwable ignored) {}
    }

    private static final class ActiveSong {
        final String title;
        final String artist;
        final double elapsedSec;
        final double totalDurSec;

        ActiveSong(String title, String artist, double elapsedSec, double totalDurSec) {
            this.title = title;
            this.artist = artist;
            this.elapsedSec = elapsedSec;
            this.totalDurSec = totalDurSec;
        }
    }

    private static ActiveSong findActiveSong(SidecarData.PanelDoc doc) {
        SidecarData.NowPlayingConfig cfg = doc.now_playing;
        List<SidecarData.MusicConfig> songs = doc.songs;
        if (songs == null || songs.isEmpty()) {
            if (!cfg.custom_title.isEmpty()) {
                return new ActiveSong(cfg.custom_title, cfg.custom_artist,
                        Math.max(0.0, FlashbackBridge.videoSecondsAt(FlashbackBridge.activeTickDouble())), 60.0);
            }
            return null;
        }
        double curTick = FlashbackBridge.activeTickDouble();
        SidecarData.MusicConfig best = null;
        double bestElapsed = -1.0;
        double bestMaxDur = 60.0;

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
            if (best == null || elapsed < bestElapsed) {
                best = s;
                bestElapsed = Math.max(0.0, elapsed);
                bestMaxDur = maxDur;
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
        return new ActiveSong(title, artist == null ? "" : artist.trim(), bestElapsed, bestMaxDur);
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
            for (String name : new String[]{"fill", "method_25294"}) {
                try {
                    mFill = cls.getMethod(name, int.class, int.class, int.class, int.class, int.class);
                    break;
                } catch (NoSuchMethodException ignored) {}
            }
            for (String name : new String[]{"text", "drawString", "method_51433"}) {
                try {
                    mDrawString = cls.getMethod(name, Font.class, String.class, int.class, int.class, int.class, boolean.class);
                    break;
                } catch (NoSuchMethodException ignored) {}
            }
            for (String name : new String[]{"pose", "method_51448"}) {
                try {
                    mPose = cls.getMethod(name);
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
