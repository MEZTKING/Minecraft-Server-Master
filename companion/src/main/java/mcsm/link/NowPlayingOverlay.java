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
            if (doc == null) return;
            doc.normalize();

            // 1) Render any On-Screen (2D) captions (always visible in preview & export, never clipped by blocks!)
            renderScreenCaptions(guiGraphics, doc);

            // 1b) Render optional Minecraft Day Counter HUD (live preview & optionally export!)
            renderDayCounterOverlay(guiGraphics, doc);

            // 2) Render optional Now Playing music overlay
            if (doc.now_playing == null || !doc.now_playing.enabled) return;

            SidecarData.NowPlayingConfig cfg = doc.now_playing;
            cfg.normalize();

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

    /** Renders every active {@code screen_mode == true} caption cleanly on the 2D screen (never clipped by blocks). */
    private static void renderScreenCaptions(Object guiGraphics, SidecarData.PanelDoc doc) {
        if (!WorldCaptionManager.isShowCaptions() || doc.captions == null || doc.captions.isEmpty()) return;
        boolean hasScreenCap = false;
        for (SidecarData.CaptionItem c : doc.captions) {
            if (c.screen_mode) { hasScreenCap = true; break; }
        }
        if (!hasScreenCap) return;

        resolveMethods(guiGraphics.getClass());
        if (mFill == null || mDrawString == null) return;

        Minecraft mc = Minecraft.getInstance();
        Font font = mc.font;
        if (font == null) return;
        int screenW = mc.getWindow().getGuiScaledWidth();
        int screenH = mc.getWindow().getGuiScaledHeight();
        if (screenW <= 0 || screenH <= 0) return;

        boolean exporting = FlashbackBridge.isExporting();
        boolean paused = !exporting && FlashbackBridge.isPaused();
        double tick = FlashbackBridge.activeTickDouble();
        double videoSec = FlashbackBridge.videoSecondsAt(tick);

        SidecarData.resolveCaptionLinks(doc.captions);
        String selId = WorldCaptionManager.getSelectedCaptionId();
        String animPrevId = WorldCaptionManager.getAnimPreviewCaptionId();
        String chainRoot = WorldCaptionManager.getChainPreviewRootId();
        long animStartNanos = WorldCaptionManager.getAnimPreviewStartNanos();
        boolean chainPreviewActive = paused && chainRoot != null && !chainRoot.isEmpty() && animStartNanos > 0L;

        for (SidecarData.CaptionItem c : doc.captions) {
            if (!c.screen_mode) continue;
            c.normalize();
            SidecarData.EvalResult ev;
            if (chainPreviewActive && SidecarData.inChain(doc.captions, c.id, chainRoot)) {
                int rootMin = Integer.MAX_VALUE;
                for (SidecarData.CaptionItem c0 : doc.captions) {
                    if (SidecarData.inChain(doc.captions, c0.id, chainRoot) && c0.start_tick < rootMin) {
                        rootMin = c0.start_tick;
                    }
                }
                double elapsed = (System.nanoTime() - animStartNanos) / 1_000_000_000.0;
                double cStartSec = (c.start_tick - rootMin) / 20.0;
                double cEndSec = c.end_tick >= 0 ? ((c.end_tick - rootMin) / 20.0) : Double.POSITIVE_INFINITY;
                ev = SidecarData.evaluateCaption(c, rootMin + elapsed * 20.0, elapsed, cStartSec, cEndSec, false, -1.0);
            } else {
                double startSec = FlashbackBridge.videoSecondsAt(c.start_tick);
                double endSec = c.end_tick >= 0 ? FlashbackBridge.videoSecondsAt(c.end_tick) : Double.POSITIVE_INFINITY;
                double prevElapsed = -1.0;
                if (paused && c.id.equals(animPrevId) && animStartNanos > 0L) {
                    prevElapsed = (System.nanoTime() - animStartNanos) / 1_000_000_000.0;
                }
                boolean forceLive = paused && c.id.equals(selId) && prevElapsed < 0;
                ev = SidecarData.evaluateCaption(c, tick, videoSec, startSec, endSec, forceLive, prevElapsed);
            }
            if (!ev.visible || ev.opacity <= 0.02f) continue;

            String visibleText = applyKineticReveal(c.text, c.anim, ev.revealProgress, ev.glitchActive);
            if (visibleText.isEmpty()) continue;

            String fmtPrefix = (c.bold ? "\u00A7l" : "")
                    + (c.italic ? "\u00A7o" : "")
                    + (c.underline ? "\u00A7n" : "")
                    + (c.strikethrough ? "\u00A7m" : "");
            String[] lines = visibleText.split("\\r?\\n", -1);
            int maxW = 0;
            for (String ln : lines) {
                int w = font.width(fmtPrefix + ln);
                if (w > maxW) maxW = w;
            }
            int lineH = 11;
            int totalH = Math.max(lineH, lines.length * lineH);
            float scale = Math.max(0.3f, Math.min(8.0f, c.size * ev.scaleMul));

            int anchorX = (int) Math.round(screenW * c.screen_x + ev.offsetX * 28.0);
            int anchorY = (int) Math.round(screenH * c.screen_y - ev.offsetY * 28.0);
            int drawX = anchorX - Math.round(maxW * scale * 0.5f);
            int drawY = anchorY - Math.round(totalH * scale * 0.5f);

            int alpha = clampByte(Math.round(ev.opacity * 255.0f));
            int rgb = "rainbow".equals(c.idle) ? rainbowRgb(ev.idleTime) : c.rgbInt();
            int textCol = (alpha << 24) | (rgb & 0xFFFFFF);

            Object poseObj = pushPoseScaled(guiGraphics, drawX, drawY, scale);
            int ox = (poseObj != null) ? 0 : drawX;
            int oy = (poseObj != null) ? 0 : drawY;
            try {
                if (c.background != 0) {
                    int bgA = clampByte(Math.round(((c.background >>> 24) & 0xFF) * ev.opacity));
                    int bgCol = (bgA << 24) | (c.background & 0xFFFFFF);
                    fill(guiGraphics, ox - 5, oy - 3, ox + maxW + 5, oy + totalH + 2, bgCol);
                }
                int outCol = (alpha << 24) | (c.outlineRgbInt() & 0xFFFFFF);
                for (int li = 0; li < lines.length; li++) {
                    String styled = fmtPrefix + lines[li];
                    int lw = font.width(styled);
                    int lx = ox;
                    if ("center".equals(c.align)) lx = ox + (maxW - lw) / 2;
                    else if ("right".equals(c.align)) lx = ox + (maxW - lw);
                    int ly = oy + li * lineH;
                    if (c.outline) {
                        drawText(guiGraphics, font, styled, lx - 1, ly, outCol, false);
                        drawText(guiGraphics, font, styled, lx + 1, ly, outCol, false);
                        drawText(guiGraphics, font, styled, lx, ly - 1, outCol, false);
                        drawText(guiGraphics, font, styled, lx, ly + 1, outCol, false);
                    }
                    drawText(guiGraphics, font, styled, lx, ly, textCol, c.shadow);
                }
            } finally {
                if (poseObj != null) popPose(poseObj);
            }
        }
    }

    private static String applyKineticReveal(String text, String anim, float progress, boolean glitch) {
        if (text == null || text.isEmpty() || progress >= 0.999f) return text == null ? "" : text;
        if ("words".equals(anim)) {
            String[] words = text.split(" ");
            int keep = Math.max(1, (int) Math.ceil(words.length * progress));
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < Math.min(words.length, keep); i++) {
                if (i > 0) sb.append(' ');
                sb.append(words[i]);
            }
            return sb.toString();
        }
        int keep = Math.max(0, Math.min(text.length(), (int) Math.ceil(text.length() * progress)));
        if (!glitch) return text.substring(0, keep);
        StringBuilder sb = new StringBuilder(text.substring(0, keep));
        String pool = "#%&@$*+=-";
        for (int i = keep; i < Math.min(text.length(), keep + 3); i++) {
            sb.append(pool.charAt((i * 7 + (int) (progress * 31)) % pool.length()));
        }
        return sb.toString();
    }

    private static int rainbowRgb(float t) {
        float h = (t * 0.35f) % 1.0f;
        if (h < 0) h += 1.0f;
        return java.awt.Color.HSBtoRGB(h, 0.85f, 1.0f) & 0xFFFFFF;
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
            double elapsed = FlashbackBridge.realSecondsBetween(startTick, curTick);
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

    /** Renders a sleek visual Minecraft Day Counter HUD in live Flashback preview (and export unless preview_only). */
    private static void renderDayCounterOverlay(Object guiGraphics, SidecarData.PanelDoc doc) {
        if (doc == null || doc.day_counter == null || !doc.day_counter.enabled) return;
        SidecarData.DayCounterConfig cfg = doc.day_counter;
        cfg.normalize();
        if (cfg.preview_only && FlashbackBridge.isExporting()) return;

        FlashbackBridge.MinecraftDayInfo info = FlashbackBridge.currentMinecraftDayInfo();
        if (info == null) return;

        resolveMethods(guiGraphics.getClass());
        if (mFill == null || mDrawString == null) return;

        Minecraft mc = Minecraft.getInstance();
        Font font = mc.font;
        if (font == null) return;
        int screenW = mc.getWindow().getGuiScaledWidth();
        int screenH = mc.getWindow().getGuiScaledHeight();
        if (screenW <= 0 || screenH <= 0) return;

        long shownDay = Math.max(0L, info.day + cfg.day_offset);
        String mainTxt = "\u00A7l" + (cfg.prefix == null ? "DAY " : cfg.prefix) + shownDay;
        String subTxt = cfg.show_time
                ? String.format(java.util.Locale.ROOT, "%02d:%02d  \u00B7  %s", info.hour, info.minute, info.phase)
                : "";

        float scale = (float) Math.max(0.5, Math.min(2.5, cfg.scale));
        int iconW = cfg.show_icon ? 15 : 0;
        int padX = "cinematic".equals(cfg.style) ? 6 : 9;
        int padY = "cinematic".equals(cfg.style) ? 4 : 6;
        int accentW = "card".equals(cfg.style) ? 3 : 0;
        int textW = Math.max(font.width(mainTxt), subTxt.isEmpty() ? 0 : font.width(subTxt));
        int lineH = 11;
        int lines = subTxt.isEmpty() ? 1 : 2;
        int cardW = accentW + padX + iconW + textW + padX;
        int cardH = padY * 2 + lines * lineH;

        int scaledW = Math.round(cardW * scale);
        int scaledH = Math.round(cardH * scale);
        int marginX = 14;
        int marginY = 14;

        int drawX;
        if ("top-center".equals(cfg.position)) {
            drawX = (screenW - scaledW) / 2;
        } else if (cfg.position.contains("right")) {
            drawX = screenW - scaledW - marginX;
        } else {
            drawX = marginX;
        }
        int drawY = cfg.position.startsWith("bottom") ? (screenH - scaledH - marginY) : marginY;
        drawX += cfg.offset_x;
        drawY += cfg.offset_y;

        int accentRgb = parseHexRgb(cfg.accent_colour, 0xFFCC44);
        int phaseRgb = info.isNight ? 0x88BBFF : (info.isDawnOrDusk ? 0xFF8855 : accentRgb);
        int bgAlpha = "cinematic".equals(cfg.style) ? 0
                : clampByte((int) Math.round(("minimal".equals(cfg.style) ? cfg.bg_opacity * 0.55 : cfg.bg_opacity) * 255.0));
        int bgCol = (bgAlpha << 24) | 0x10131A;
        int accentCol = 0xFF000000 | phaseRgb;

        Object poseObj = pushPoseScaled(guiGraphics, drawX, drawY, scale);
        int ox = (poseObj != null) ? 0 : drawX;
        int oy = (poseObj != null) ? 0 : drawY;
        try {
            if (bgAlpha > 2) {
                fill(guiGraphics, ox, oy, ox + cardW, oy + cardH, bgCol);
                if ("card".equals(cfg.style)) {
                    fill(guiGraphics, ox, oy, ox + cardW, oy + 1, 0x55FFFFFF);
                    fill(guiGraphics, ox, oy + cardH - 1, ox + cardW, oy + cardH, 0x55FFFFFF);
                }
            }
            if (accentW > 0) {
                if (cfg.position.contains("right")) {
                    fill(guiGraphics, ox + cardW - accentW, oy, ox + cardW, oy + cardH, accentCol);
                } else {
                    fill(guiGraphics, ox, oy, ox + accentW, oy + cardH, accentCol);
                }
            }

            int cx = ox + (cfg.position.contains("right") ? padX : (accentW + padX));
            if (cfg.show_icon) {
                int iy = oy + (cardH - 9) / 2;
                if (info.isNight) {
                    // Crisp pixel crescent moon
                    fill(guiGraphics, cx + 2, iy + 1, cx + 9, iy + 8, 0xFF99CCFF);
                    fill(guiGraphics, cx + 5, iy + 2, cx + 9, iy + 6, bgAlpha > 10 ? bgCol : 0xCC10131A);
                    fill(guiGraphics, cx + 1, iy + 2, cx + 3, iy + 7, 0xFFCCE6FF);
                } else if (info.isDawnOrDusk) {
                    // Warm horizon sunset icon
                    fill(guiGraphics, cx + 2, iy + 2, cx + 9, iy + 6, 0xFFFF8844);
                    fill(guiGraphics, cx + 4, iy + 1, cx + 7, iy + 2, 0xFFFFBB55);
                    fill(guiGraphics, cx + 0, iy + 6, cx + 11, iy + 8, 0xFFFFCC66);
                } else {
                    // Crisp golden sun icon
                    fill(guiGraphics, cx + 2, iy + 2, cx + 9, iy + 8, 0xFFFFDD44);
                    fill(guiGraphics, cx + 4, iy + 0, cx + 7, iy + 2, 0xFFFFEE88);
                    fill(guiGraphics, cx + 4, iy + 8, cx + 7, iy + 10, 0xFFFFEE88);
                    fill(guiGraphics, cx + 0, iy + 4, cx + 2, iy + 6, 0xFFFFEE88);
                    fill(guiGraphics, cx + 9, iy + 4, cx + 11, iy + 6, 0xFFFFEE88);
                }
                cx += iconW;
            }

            int ty = oy + padY;
            drawText(guiGraphics, font, mainTxt, cx, ty, 0xFFFFFFFF, true);
            if (!subTxt.isEmpty()) {
                ty += lineH;
                drawText(guiGraphics, font, subTxt, cx, ty, 0xFFD0DAE8, true);
            }
        } finally {
            if (poseObj != null) popPose(poseObj);
        }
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
