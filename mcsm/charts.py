"""High-DPI anti-aliased real graphical charts for MCSM (2x supersampled Pillow).

Replaces raw monospace/ASCII readouts and blocky Tkinter canvas primitives with smooth,
publication-grade charts (area curves, horizontal bar charts, donut charts, year-separated
timelines, and top-down architectural camera radars) supporting both Dark and Light themes.
"""

from __future__ import annotations

import math
import os
from typing import Any

from PIL import Image, ImageDraw, ImageFont

_MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTH_DOY = (1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335)

VER_PALETTE: dict[str, tuple[str, str]] = {
    "1.21.5": ("#f59e0b", "#784c0a"),
    "1.21.10": ("#14b8a6", "#115e59"),
    "1.21.11": ("#3b82f6", "#1e3a8a"),
    "26.1.2": ("#a855f7", "#581c87"),
    "26.2": ("#10b981", "#065f46"),
    "26.3": ("#ec4899", "#831843"),
}

PLAYER_PALETTE = [
    "#38bdf8", "#a855f7", "#f59e0b", "#10b981", "#f43f5e",
    "#06b6d4", "#84cc16", "#fb923c", "#e879f9", "#60a5fa",
]

_FONT_CACHE: dict[tuple[int, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _font(size_px: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (max(8, int(size_px)), bool(bold))
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"]
    )
    for fn in candidates:
        fp = os.path.join(win_fonts, fn)
        if os.path.isfile(fp):
            try:
                f = ImageFont.truetype(fp, key[0])
                _FONT_CACHE[key] = f
                return f
            except OSError:
                pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _hex_rgba(hex_col: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_col.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), max(0, min(255, int(alpha)))


def _theme(dark: bool) -> dict[str, str]:
    if dark:
        return {
            "bg": "#0d1117",
            "card": "#131922",
            "card_border": "#263040",
            "grid": "#1f2937",
            "fg": "#e6edf3",
            "muted": "#8b949e",
            "axis": "#6e7681",
            "pill_bg": "#1c2431",
        }
    return {
        "bg": "#f8fafc",
        "card": "#ffffff",
        "card_border": "#dbe3ee",
        "grid": "#e5edf6",
        "fg": "#0f172a",
        "muted": "#475569",
        "axis": "#64748b",
        "pill_bg": "#eef2f7",
    }


def _ver_col(mv: str, active: bool = True) -> str:
    hi, lo = VER_PALETTE.get(str(mv), ("#60a5fa", "#1e3a5f"))
    return hi if active else lo


def _smooth_points(pts: list[tuple[float, float]], steps: int = 6) -> list[tuple[float, float]]:
    """Catmull-Rom smooth interpolation for clean curved area/line graphs."""
    if len(pts) < 3:
        return pts
    out: list[tuple[float, float]] = []
    n = len(pts)
    for i in range(n - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(n - 1, i + 2)]
        for s in range(steps):
            t = s / float(steps)
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-1])
    return out


# ── 1. High-DPI Architectural Top-Down Camera Radar ─────────────────────────

def render_camera_radar(
    width: int,
    height: int,
    build: dict[str, Any],
    cam_pose: tuple[float, float, float, float, float],
    *,
    dark: bool = True,
    terrain_bg: Image.Image | None = None,
    terrain_half_span: float | None = None,
) -> Image.Image:
    """Render a crisp 2x-supersampled top-down camera radar (with real Minecraft aerial map background!)."""
    S = 2
    W, H = max(200, int(width)) * S, max(180, int(height)) * S
    img = Image.new("RGBA", (W, H), _hex_rgba("#0c1322" if dark else "#111827"))

    mx, my = W / 2.0, H / 2.0
    rad = max(15.0, float(build.get("radius", 65.0)))
    cam_x, cam_y, cam_z, yaw, pitch = cam_pose
    dx = cam_x - float(build.get("center_x", 0.0))
    dz = cam_z - float(build.get("center_z", 0.0))
    dist = math.hypot(dx, dz)
    max_world = max(rad * 1.38, dist * 1.28, 88.0)
    scale = (min(W, H) * 0.42) / max_world

    # Composite real Minecraft world aerial terrain map aligned 1-to-1 to world coordinates!
    if terrain_bg is not None and terrain_half_span and terrain_half_span > 0:
        try:
            map_px = max(32, int(round(terrain_half_span * 2.0 * scale)))
            scaled_map = terrain_bg.convert("RGBA").resize((map_px, map_px), Image.Resampling.LANCZOS)
            ox = int(round(mx - map_px / 2.0))
            oy = int(round(my - map_px / 2.0))
            img.paste(scaled_map, (ox, oy), scaled_map)
            # Soft dark scrim so bright camera FOV & footprint ring remain crystal clear
            scrim = Image.new("RGBA", (W, H), (8, 13, 24, 92))
            img = Image.alpha_composite(img, scrim)
        except Exception:
            pass

    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle radial background glow when no map is loaded yet
    if terrain_bg is None:
        for step in range(5, 0, -1):
            rr = (min(W, H) * 0.46) * (step / 5.0)
            draw.ellipse((mx - rr, my - rr, mx + rr, my + rr), fill=_hex_rgba("#16233b", 22))

    # Concentric distance grid rings (25%, 50%, 75%, 100%)
    for frac in (0.33, 0.66, 1.0):
        rr = max_world * frac * scale
        draw.ellipse((mx - rr, my - rr, mx + rr, my + rr), outline=_hex_rgba("#273549", 210), width=S)
    # Crosshair axes
    pad = 22 * S
    draw.line((mx, pad, mx, H - pad), fill=_hex_rgba("#243244", 190), width=S)
    draw.line((pad, my, W - pad, my), fill=_hex_rgba("#243244", 190), width=S)

    # Compass labels (clean Segoe UI)
    f_comp = _font(10 * S, bold=True)
    for lbl, tx, ty in (("N", mx, 11 * S), ("S", mx, H - 11 * S), ("W", 12 * S, my), ("E", W - 12 * S, my)):
        draw.text((tx, ty), lbl, fill=_hex_rgba("#94a3b8"), font=f_comp, anchor="mm")

    # Build footprint ring (warm amber glow + crisp ring)
    br = rad * scale
    draw.ellipse((mx - br, my - br, mx + br, my + br), fill=_hex_rgba("#f59e0b", 38), outline=_hex_rgba("#f59e0b", 230), width=2 * S)
    # Center pin
    draw.ellipse((mx - 5 * S, my - 5 * S, mx + 5 * S, my + 5 * S), fill=_hex_rgba("#fbbf24"), outline=_hex_rgba("#fffbeb"), width=S)
    draw.text((mx, my + 14 * S), f"Build r={rad:.0f}b", fill=_hex_rgba("#fde68a"), font=_font(9 * S, bold=True), anchor="mm")

    # Camera position
    px = mx + dx * scale
    py = my + dz * scale
    cam_mode = str(build.get("cam_mode") or "fixed").lower()
    base_az = math.atan2(dx, dz)

    # Style-specific trajectory overlay on the Camera Radar
    if cam_mode in ("pan", "orbit"):
        default_arc = 180.0 if cam_mode == "orbit" else 35.0
        raw_arc = float(build.get("pan_arc_deg", default_arc))
        arc_rad = math.radians(raw_arc if raw_arc != 0.0 else default_arc)
        n_steps = max(24, min(72, int(abs(math.degrees(arc_rad)) / 5.0) + 1))
        pts = [
            (mx + math.sin(base_az + arc_rad * (i / float(n_steps))) * dist * scale,
             my + math.cos(base_az + arc_rad * (i / float(n_steps))) * dist * scale)
            for i in range(n_steps + 1)
        ]
        draw.line(pts, fill=_hex_rgba("#c084fc", 230), width=3 * S)
        ex, ey = pts[-1]
        draw.ellipse((ex - 4 * S, ey - 4 * S, ex + 4 * S, ey + 4 * S), fill=_hex_rgba("#c084fc"))
    elif cam_mode == "zoom_in":
        sx = mx + math.sin(base_az) * min(max_world * 0.96, dist * 1.45) * scale
        sy = my + math.cos(base_az) * min(max_world * 0.96, dist * 1.45) * scale
        draw.line((sx, sy, px, py), fill=_hex_rgba("#4ade80", 230), width=3 * S)
        draw.ellipse((sx - 4 * S, sy - 4 * S, sx + 4 * S, sy + 4 * S), fill=_hex_rgba("#4ade80"))
    elif cam_mode == "pull_back":
        sx = mx + math.sin(base_az) * max(12.0, dist * 0.55) * scale
        sy = my + math.cos(base_az) * max(12.0, dist * 0.55) * scale
        ex = mx + math.sin(base_az) * min(max_world * 0.96, dist * 1.42) * scale
        ey = my + math.cos(base_az) * min(max_world * 0.96, dist * 1.42) * scale
        draw.line((sx, sy, ex, ey), fill=_hex_rgba("#c084fc", 230), width=3 * S)
        draw.ellipse((sx - 4 * S, sy - 4 * S, sx + 4 * S, sy + 4 * S), fill=_hex_rgba("#4ade80"))
        draw.ellipse((ex - 4 * S, ey - 4 * S, ex + 4 * S, ey + 4 * S), fill=_hex_rgba("#c084fc"))
    elif cam_mode == "crane_rise":
        sx = mx + math.sin(base_az) * max(12.0, dist * 0.80) * scale
        sy = my + math.cos(base_az) * max(12.0, dist * 0.80) * scale
        ex = mx + math.sin(base_az) * min(max_world * 0.95, dist * 1.12) * scale
        ey = my + math.cos(base_az) * min(max_world * 0.95, dist * 1.12) * scale
        draw.line((sx, sy, ex, ey), fill=_hex_rgba("#fbbf24", 235), width=3 * S)
        draw.ellipse((ex - 4.5 * S, ey - 4.5 * S, ex + 4.5 * S, ey + 4.5 * S), fill=_hex_rgba("#fbbf24"))
    elif cam_mode == "top_down":
        draw.ellipse((mx - 16 * S, my - 16 * S, mx + 16 * S, my + 16 * S),
                     outline=_hex_rgba("#38bdf8", 230), width=2 * S)
        draw.text((mx, my - 22 * S), "TOP-DOWN", fill=_hex_rgba("#38bdf8"), font=_font(8 * S, bold=True), anchor="mm")

    # Translucent camera FOV beam pointing at build center
    if cam_mode != "top_down":
        ang = math.atan2(my - py, mx - px)
        beam_len = max(36 * S, min(min(W, H) * 0.45, math.hypot(mx - px, my - py) * 0.82))
        fov_half = 0.36
        c1 = (px + math.cos(ang - fov_half) * beam_len, py + math.sin(ang - fov_half) * beam_len)
        c2 = (px + math.cos(ang + fov_half) * beam_len, py + math.sin(ang + fov_half) * beam_len)
        draw.polygon([(px, py), c1, c2], fill=_hex_rgba("#38bdf8", 52))
        draw.line((px, py, c1[0], c1[1]), fill=_hex_rgba("#38bdf8", 120), width=S)
        draw.line((px, py, c2[0], c2[1]), fill=_hex_rgba("#38bdf8", 120), width=S)
        draw.line((px, py, mx, my), fill=_hex_rgba("#7dd3fc", 170), width=S)

    # Glowing camera marker
    draw.ellipse((px - 13 * S, py - 13 * S, px + 13 * S, py + 13 * S), fill=_hex_rgba("#38bdf8", 55))
    draw.ellipse((px - 7 * S, py - 7 * S, px + 7 * S, py + 7 * S), fill=_hex_rgba("#0ea5e9"), outline=_hex_rgba("#f8fafc"), width=2 * S)
    draw.ellipse((px - 2.5 * S, py - 2.5 * S, px + 2.5 * S, py + 2.5 * S), fill=_hex_rgba("#ffffff"))

    return img.resize((width, height), Image.Resampling.LANCZOS)


# ── 1B. Interactive 3D Isometric Terrain View & Side-Profile Y-Axis Sightline ──

def _sample_t3d_height(terrain_3d: dict[str, Any] | None, wx: float, wz: float) -> tuple[float | None, tuple[int, int, int]]:
    if not terrain_3d:
        return None, (70, 100, 70)
    cx = float(terrain_3d["cx"])
    cz = float(terrain_3d["cz"])
    span = float(terrain_3d["half_span"])
    n = int(terrain_3d["n"])
    fx = (wx - (cx - span)) / max(1e-6, span * 2.0) * (n - 1)
    fz = (wz - (cz - span)) / max(1e-6, span * 2.0) * (n - 1)
    ix = int(round(fx))
    iz = int(round(fz))
    if 0 <= ix < n and 0 <= iz < n:
        return terrain_3d["heights"][iz][ix], terrain_3d["colours"][iz][ix]
    return None, (70, 100, 70)


def render_camera_3d_view(
    width: int,
    height: int,
    build: dict[str, Any],
    cam_pose: tuple[float, float, float, float, float],
    terrain_3d: dict[str, Any] | None = None,
    *,
    view_yaw_deg: float = 35.0,
    view_pitch_deg: float = 28.0,
    zoom: float = 1.0,
    dark: bool = True,
) -> tuple[Image.Image, dict[str, Any]]:
    """Render a real 3D isometric Minecraft terrain + Camera Y-axis / frustum view.

    Returns ``(PIL.Image, handles)`` so dragging the Cyan Camera dot adjusts ``Height +Y`` /
    ``Distance``, dragging the Amber Target dot adjusts ``Center Y``, and right-dragging orbits 3D!
    """
    S = 2
    W_ui = max(220, int(width))
    H_ui = max(200, int(height))
    W, H = W_ui * S, H_ui * S
    img = Image.new("RGBA", (W, H), _hex_rgba("#09101d" if dark else "#111827"))
    draw = ImageDraw.Draw(img, "RGBA")

    cx = float(build.get("center_x", 0.0))
    cy = float(build.get("center_y", 70.0))
    cz = float(build.get("center_z", 0.0))
    rad = max(15.0, float(build.get("radius", 65.0)))
    cam_x, cam_y, cam_z, yaw, pitch = cam_pose
    dx_c = cam_x - cx
    dy_c = cam_y - cy
    dz_c = cam_z - cz
    dist = math.hypot(dx_c, dz_c)
    max_span = max(rad * 1.25, dist * 1.25, 85.0)
    scale = (min(W, H) * 0.36 * max(0.45, min(2.6, float(zoom)))) / max_span
    vy = math.radians(float(view_yaw_deg))
    vp = math.radians(max(6.0, min(80.0, float(view_pitch_deg))))
    cos_y, sin_y = math.cos(vy), math.sin(vy)
    cos_p, sin_p = math.cos(vp), math.sin(vp)

    ox = W * 0.5
    oy = H * 0.58

    def _proj(wx: float, wy: float, wz: float) -> tuple[float, float, float]:
        rx = wx * cos_y - wz * sin_y
        rz = wx * sin_y + wz * cos_y
        # Isometric / orthographic-perspective blend for crisp depth & exact Y-drag scaling
        sy_3d = wy * cos_p - rz * sin_p
        depth = rz * cos_p + wy * sin_p
        return ox + rx * scale, oy - sy_3d * scale, depth

    # 1. Painter's-algorithm 3D Minecraft terrain mesh!
    if terrain_3d and terrain_3d.get("heights"):
        n = int(terrain_3d["n"])
        t_cx = float(terrain_3d["cx"])
        t_cz = float(terrain_3d["cz"])
        t_span = float(terrain_3d["half_span"])
        cell = (t_span * 2.0) / float(n - 1)
        hs = terrain_3d["heights"]
        cs = terrain_3d["colours"]

        # Pre-project grid vertices
        pgrid: list[list[tuple[float, float, float] | None]] = [[None] * n for _ in range(n)]
        for iz in range(n):
            wz = (t_cz - t_span) + iz * cell - cz
            for ix in range(n):
                h0 = hs[iz][ix]
                if h0 is None:
                    continue
                wx = (t_cx - t_span) + ix * cell - cx
                pgrid[iz][ix] = _proj(wx, h0 - cy, wz)

        quads: list[tuple[float, list[tuple[float, float]], tuple[int, int, int, int]]] = []
        for iz in range(n - 1):
            for ix in range(n - 1):
                p00 = pgrid[iz][ix]
                p10 = pgrid[iz][ix + 1]
                p11 = pgrid[iz + 1][ix + 1]
                p01 = pgrid[iz + 1][ix]
                if not (p00 and p10 and p11 and p01):
                    continue
                d_avg = (p00[2] + p10[2] + p11[2] + p01[2]) * 0.25
                h00 = hs[iz][ix] or cy
                h10 = hs[iz][ix + 1] or h00
                h01 = hs[iz + 1][ix] or h00
                slope = (h00 - h01) * 0.6 + (h00 - h10) * 0.4
                shade = max(0.58, min(1.32, 0.96 + slope * 0.045))
                r0, g0, b0 = cs[iz][ix]
                col = (min(255, int(r0 * shade)), min(255, int(g0 * shade)), min(255, int(b0 * shade)), 238)
                quads.append((d_avg, [(p00[0], p00[1]), (p10[0], p10[1]), (p11[0], p11[1]), (p01[0], p01[1])], col))

        # Back-to-front draw (smallest depth = farthest away in _proj where +rz is toward viewer)
        quads.sort(key=lambda q: q[0])
        for _d, poly, col in quads:
            draw.polygon(poly, fill=col)
    else:
        # Clean 3D floor grid when no terrain loaded
        step_g = max(20.0, round(max_span / 4.0 / 10.0) * 10.0)
        lim = step_g * 4.0
        for g in (-3, -2, -1, 0, 1, 2, 3):
            v = g * step_g
            a0, a1, _ = _proj(v, 0, -lim)
            b0, b1, _ = _proj(v, 0, lim)
            draw.line((a0, a1, b0, b1), fill=_hex_rgba("#1e293b", 210), width=S)
            c0, c1, _ = _proj(-lim, 0, v)
            d0, d1, _ = _proj(lim, 0, v)
            draw.line((c0, c1, d0, d1), fill=_hex_rgba("#1e293b", 210), width=S)

    # 2. 3D Base footprint ring on Y = center_y plane
    ring_pts = []
    for i in range(49):
        a = (i / 48.0) * math.tau
        px_r, py_r, _ = _proj(math.sin(a) * rad, 0.0, math.cos(a) * rad)
        ring_pts.append((px_r, py_r))
    draw.line(ring_pts, fill=_hex_rgba("#f59e0b", 225), width=2 * S)

    # Ground vertical pole under target center
    g_target_y, _ = _sample_t3d_height(terrain_3d, cx, cz)
    if g_target_y is None:
        g_target_y = cy
    tx_s, ty_s, _ = _proj(0.0, 0.0, 0.0)
    tgx_s, tgy_s, _ = _proj(0.0, g_target_y - cy, 0.0)
    draw.line((tgx_s, tgy_s, tx_s, ty_s), fill=_hex_rgba("#fbbf24", 190), width=2 * S)
    draw.ellipse((tx_s - 6.5 * S, ty_s - 6.5 * S, tx_s + 6.5 * S, ty_s + 6.5 * S),
                 fill=_hex_rgba("#fbbf24"), outline=_hex_rgba("#ffffff"), width=2 * S)
    draw.text((tx_s + 9 * S, ty_s), f"Target Y={cy:.0f}", fill=_hex_rgba("#fde68a"), font=_font(8.5 * S, bold=True), anchor="lm")

    # 3. 3D Camera Trajectory Path (all 7 styles in true 3D!)
    cam_mode = str(build.get("cam_mode") or "fixed").lower()
    base_az = math.atan2(dx_c, dz_c)
    if cam_mode in ("pan", "orbit"):
        default_arc = 180.0 if cam_mode == "orbit" else 35.0
        raw_arc = float(build.get("pan_arc_deg", default_arc))
        arc_rad = math.radians(raw_arc if raw_arc != 0.0 else default_arc)
        p3 = [_proj(math.sin(base_az + arc_rad * (i / 36.0)) * dist, dy_c, math.cos(base_az + arc_rad * (i / 36.0)) * dist)[:2] for i in range(37)]
        draw.line(p3, fill=_hex_rgba("#c084fc", 235), width=3 * S)
        draw.ellipse((p3[-1][0] - 4 * S, p3[-1][1] - 4 * S, p3[-1][0] + 4 * S, p3[-1][1] + 4 * S), fill=_hex_rgba("#c084fc"))
    elif cam_mode == "zoom_in":
        p_s = _proj(math.sin(base_az) * dist * 1.65, dy_c * 1.32, math.cos(base_az) * dist * 1.65)[:2]
        p_e = _proj(dx_c, dy_c, dz_c)[:2]
        draw.line((p_s[0], p_s[1], p_e[0], p_e[1]), fill=_hex_rgba("#4ade80", 235), width=3 * S)
        draw.ellipse((p_s[0] - 4 * S, p_s[1] - 4 * S, p_s[0] + 4 * S, p_s[1] + 4 * S), fill=_hex_rgba("#4ade80"))
    elif cam_mode == "pull_back":
        p_s = _proj(math.sin(base_az) * dist * 0.55, max(6.0, dy_c * 0.65), math.cos(base_az) * dist * 0.55)[:2]
        p_e = _proj(math.sin(base_az) * dist * 1.45, dy_c * 1.28, math.cos(base_az) * dist * 1.45)[:2]
        draw.line((p_s[0], p_s[1], p_e[0], p_e[1]), fill=_hex_rgba("#c084fc", 235), width=3 * S)
        draw.ellipse((p_s[0] - 4 * S, p_s[1] - 4 * S, p_s[0] + 4 * S, p_s[1] + 4 * S), fill=_hex_rgba("#4ade80"))
        draw.ellipse((p_e[0] - 4 * S, p_e[1] - 4 * S, p_e[0] + 4 * S, p_e[1] + 4 * S), fill=_hex_rgba("#c084fc"))
    elif cam_mode == "crane_rise":
        p_s = _proj(math.sin(base_az) * dist * 0.82, max(5.0, min(11.0, dy_c * 0.25)), math.cos(base_az) * dist * 0.82)[:2]
        p_e = _proj(math.sin(base_az) * dist * 1.12, max(dy_c * 1.25, dy_c + 16.0), math.cos(base_az) * dist * 1.12)[:2]
        draw.line((p_s[0], p_s[1], p_e[0], p_e[1]), fill=_hex_rgba("#fbbf24", 240), width=3 * S)
        draw.ellipse((p_s[0] - 4 * S, p_s[1] - 4 * S, p_s[0] + 4 * S, p_s[1] + 4 * S), fill=_hex_rgba("#4ade80"))
        draw.ellipse((p_e[0] - 4.5 * S, p_e[1] - 4.5 * S, p_e[0] + 4.5 * S, p_e[1] + 4.5 * S), fill=_hex_rgba("#fbbf24"))

    # 4. 3D Camera altitude drop-pole + 3D Frustum + Draggable Cyan Camera Handle
    g_cam_y, _ = _sample_t3d_height(terrain_3d, cam_x, cam_z)
    if g_cam_y is None:
        g_cam_y = cy
    cam_sx, cam_sy, _ = _proj(dx_c, dy_c, dz_c)
    cam_gx, cam_gy, _ = _proj(dx_c, g_cam_y - cy, dz_c)
    draw.line((cam_gx, cam_gy, cam_sx, cam_sy), fill=_hex_rgba("#38bdf8", 180), width=2 * S)
    draw.ellipse((cam_gx - 3.5 * S, cam_gy - 3.5 * S, cam_gx + 3.5 * S, cam_gy + 3.5 * S), fill=_hex_rgba("#38bdf8", 170))

    # 3D Frustum cone lines toward base corners
    perp_x = math.cos(base_az) * (rad * 0.35)
    perp_z = -math.sin(base_az) * (rad * 0.35)
    f1 = _proj(perp_x, 8.0, perp_z)[:2]
    f2 = _proj(-perp_x, 8.0, -perp_z)[:2]
    f3 = _proj(perp_x, -6.0, perp_z)[:2]
    f4 = _proj(-perp_x, -6.0, -perp_z)[:2]
    draw.polygon([(cam_sx, cam_sy), f1, f2], fill=_hex_rgba("#38bdf8", 42))
    draw.polygon([(cam_sx, cam_sy), f3, f4], fill=_hex_rgba("#38bdf8", 32))
    for fp in (f1, f2, f3, f4):
        draw.line((cam_sx, cam_sy, fp[0], fp[1]), fill=_hex_rgba("#38bdf8", 110), width=S)
    draw.line((cam_sx, cam_sy, tx_s, ty_s), fill=_hex_rgba("#7dd3fc", 210), width=2 * S)

    # Draggable Camera Handle + Up/Down Y arrows
    draw.ellipse((cam_sx - 13 * S, cam_sy - 13 * S, cam_sx + 13 * S, cam_sy + 13 * S), fill=_hex_rgba("#38bdf8", 60))
    draw.ellipse((cam_sx - 7.5 * S, cam_sy - 7.5 * S, cam_sx + 7.5 * S, cam_sy + 7.5 * S),
                 fill=_hex_rgba("#0ea5e9"), outline=_hex_rgba("#ffffff"), width=2 * S)
    draw.text((cam_sx, cam_sy - 17 * S), f"CAM Y={cam_y:.0f} (+{dy_c:.0f})",
              fill=_hex_rgba("#7dd3fc"), font=_font(8.5 * S, bold=True), anchor="mm")

    # 5. Subtle 3D Compass + HUD Hint top-left
    draw.text((10 * S, 10 * S), f"3D VIEW · Orbit {int(round(view_yaw_deg)) % 360}°",
              fill=_hex_rgba("#94a3b8"), font=_font(8.5 * S, bold=True), anchor="lt")
    draw.text((W - 10 * S, 10 * S), f"Pitch {pitch:.1f}° · Dist {dist:.0f}b",
              fill=_hex_rgba("#7dd3fc"), font=_font(8.5 * S, bold=True), anchor="rt")
    draw.text((W * 0.5, H - 10 * S), "Drag CAM ↑↓ = Height +Y · Drag Target ↑↓ = Center Y · Right-drag = Rotate 3D",
              fill=_hex_rgba("#94a3b8"), font=_font(7.5 * S), anchor="mb")

    px_per_y_ui = max(0.35, (scale * cos_p) / float(S))
    handles = {
        "cam_px": (cam_sx / S, cam_sy / S),
        "target_px": (tx_s / S, ty_s / S),
        "px_per_y": px_per_y_ui,
        "px_per_horiz": max(0.35, scale / float(S)),
    }
    return img.resize((W_ui, H_ui), Image.Resampling.LANCZOS), handles


def render_camera_side_profile(
    width: int,
    height: int,
    build: dict[str, Any],
    cam_pose: tuple[float, float, float, float, float],
    terrain_3d: dict[str, Any] | None = None,
    *,
    dark: bool = True,
) -> tuple[Image.Image, dict[str, Any]]:
    """Render an interactive Side-Elevation (Y-Axis) Cross-Section slicing from Camera → Base!

    Immediately shows real Minecraft hills/obstacles along the camera's sightline so you can drag
    the Camera UP/DOWN (Height +Y), LEFT/RIGHT (Distance), or drag Target UP/DOWN (Center Y)!
    """
    S = 2
    W_ui = max(220, int(width))
    H_ui = max(200, int(height))
    W, H = W_ui * S, H_ui * S
    img = Image.new("RGBA", (W, H), _hex_rgba("#09101d" if dark else "#111827"))
    draw = ImageDraw.Draw(img, "RGBA")

    cx = float(build.get("center_x", 0.0))
    cy = float(build.get("center_y", 70.0))
    cz = float(build.get("center_z", 0.0))
    rad = max(15.0, float(build.get("radius", 65.0)))
    cam_x, cam_y, cam_z, yaw, pitch = cam_pose
    dx_c = cam_x - cx
    dz_c = cam_z - cz
    dist = max(12.0, math.hypot(dx_c, dz_c))
    ux = dx_c / dist
    uz = dz_c / dist

    # Horizontal axis s: s = 0 is Base Center, s = +dist is Camera, s = -rad is behind Base
    s_min = -max(rad * 0.85, 40.0)
    s_max = max(dist * 1.25, 130.0)

    # Sample actual Minecraft terrain heights along the slice
    n_samp = 72
    prof_pts: list[tuple[float, float, tuple[int, int, int]]] = []
    t_min_y = min(cy - 18.0, cam_y - 25.0)
    t_max_y = max(cy + 40.0, cam_y + 22.0)
    blocked_peak: tuple[float, float] | None = None

    for i in range(n_samp):
        s_val = s_min + (s_max - s_min) * (i / float(n_samp - 1))
        wx = cx + ux * s_val
        wz = cz + uz * s_val
        hy, col = _sample_t3d_height(terrain_3d, wx, wz)
        if hy is None:
            hy = cy - 2.0
        prof_pts.append((s_val, hy, col))
        t_min_y = min(t_min_y, hy - 8.0)
        t_max_y = max(t_max_y, hy + 14.0)
        # Check line-of-sight obstacle between camera (s=dist) and target (s=0)
        if 4.0 < s_val < dist - 4.0:
            frac = s_val / dist
            ray_y = cy + 2.0 + (cam_y - (cy + 2.0)) * frac
            if hy > ray_y + 1.5:
                if blocked_peak is None or (hy - ray_y) > (blocked_peak[1] - (cy + 2.0 + (cam_y - (cy + 2.0)) * (blocked_peak[0] / dist))):
                    blocked_peak = (s_val, hy)

    y_lo = math.floor(t_min_y / 10.0) * 10.0
    y_hi = math.ceil(max(t_max_y, y_lo + 60.0) / 10.0) * 10.0

    pad_l, pad_r, pad_t, pad_b = 42 * S, 16 * S, 24 * S, 26 * S
    plot_w = max(80 * S, W - pad_l - pad_r)
    plot_h = max(80 * S, H - pad_t - pad_b)

    def _s2x(s_val: float) -> float:
        # Put Camera on the LEFT (s_max) and Base Target toward the RIGHT (0 -> s_min) — natural reading!
        frac = (s_max - s_val) / max(1e-6, s_max - s_min)
        return pad_l + frac * plot_w

    def _y2py(y_val: float) -> float:
        frac = (y_val - y_lo) / max(1e-6, y_hi - y_lo)
        return pad_t + (1.0 - frac) * plot_h

    # Y-axis gridlines
    y_step = 20 if (y_hi - y_lo) <= 130 else 40
    yv = math.ceil(y_lo / y_step) * y_step
    f_ax = _font(8 * S)
    while yv <= y_hi:
        py = _y2py(yv)
        draw.line((pad_l, py, W - pad_r, py), fill=_hex_rgba("#1e293b", 210), width=S)
        draw.text((pad_l - 5 * S, py), f"Y{int(yv)}", fill=_hex_rgba("#94a3b8"), font=f_ax, anchor="rm")
        yv += y_step

    # Terrain polygon fill + crisp colored surface cap
    base_py = pad_t + plot_h
    poly = [(_s2x(prof_pts[0][0]), base_py)] + [(_s2x(s), _y2py(hy)) for s, hy, _c in prof_pts] + [(_s2x(prof_pts[-1][0]), base_py)]
    draw.polygon(poly, fill=_hex_rgba("#1e293b", 215))
    for i in range(len(prof_pts) - 1):
        s0, h0, c0 = prof_pts[i]
        s1, h1, _c1 = prof_pts[i + 1]
        draw.line((_s2x(s0), _y2py(h0), _s2x(s1), _y2py(h1)), fill=(c0[0], c0[1], c0[2], 245), width=3 * S)

    # Base footprint bracket at Y=center_y
    bx_l = _s2x(rad)
    bx_r = _s2x(-min(rad, abs(s_min)))
    ty_px = _y2py(cy)
    tx_px = _s2x(0.0)
    draw.line((bx_l, ty_px, bx_r, ty_px), fill=_hex_rgba("#f59e0b", 180), width=2 * S)

    # Sightline & Obstacle Warning
    cx_px = _s2x(dist)
    cy_px = _y2py(cam_y)
    ray_col = "#ef4444" if blocked_peak else "#38bdf8"
    draw.line((cx_px, cy_px, tx_px, ty_px), fill=_hex_rgba(ray_col, 225), width=2 * S)
    draw.line((cx_px, cy_px, cx_px, base_py), fill=_hex_rgba("#38bdf8", 120), width=S)

    if blocked_peak:
        ob_x = _s2x(blocked_peak[0])
        ob_y = _y2py(blocked_peak[1])
        draw.ellipse((ob_x - 6 * S, ob_y - 6 * S, ob_x + 6 * S, ob_y + 6 * S), fill=_hex_rgba("#ef4444"), outline=_hex_rgba("#ffffff"), width=S)
        status_txt = f"⚠ Terrain obstacle Y={blocked_peak[1]:.0f} — drag CAM higher!"
        status_col = "#f87171"
    else:
        status_txt = f"✅ Clear sightline · Pitch {pitch:.1f}° · Dist {dist:.0f}b"
        status_col = "#4ade80"

    # Target handle (draggable vertically = Center Y!)
    draw.ellipse((tx_px - 7 * S, ty_px - 7 * S, tx_px + 7 * S, ty_px + 7 * S),
                 fill=_hex_rgba("#fbbf24"), outline=_hex_rgba("#ffffff"), width=2 * S)
    draw.text((tx_px, ty_px - 14 * S), f"Target Y={cy:.0f}", fill=_hex_rgba("#fde68a"), font=_font(8 * S, bold=True), anchor="mm")

    # Camera handle (draggable vertically = Height +Y, horizontally = Distance!)
    draw.ellipse((cx_px - 12 * S, cy_px - 12 * S, cx_px + 12 * S, cy_px + 12 * S), fill=_hex_rgba("#38bdf8", 55))
    draw.ellipse((cx_px - 7.5 * S, cy_px - 7.5 * S, cx_px + 7.5 * S, cy_px + 7.5 * S),
                 fill=_hex_rgba("#0ea5e9"), outline=_hex_rgba("#ffffff"), width=2 * S)
    draw.text((cx_px, cy_px - 16 * S), f"CAM Y={cam_y:.0f} (+{cam_y - cy:.0f})",
              fill=_hex_rgba("#7dd3fc"), font=_font(8.5 * S, bold=True), anchor="mm")

    draw.text((pad_l, 10 * S), status_txt, fill=_hex_rgba(status_col), font=_font(8.5 * S, bold=True), anchor="lm")
    draw.text((W * 0.5, H - 9 * S), "Drag CAM ↑↓ = Height +Y, ←→ = Dist · Drag Target ↑↓ = Center Y",
              fill=_hex_rgba("#94a3b8"), font=_font(7.5 * S), anchor="mb")

    handles = {
        "cam_px": (cx_px / S, cy_px / S),
        "target_px": (tx_px / S, ty_px / S),
        "s_min": s_min,
        "s_max": s_max,
        "y_lo": y_lo,
        "y_hi": y_hi,
        "pad_l": pad_l / S,
        "pad_t": pad_t / S,
        "plot_w": plot_w / S,
        "plot_h": plot_h / S,
    }
    return img.resize((W_ui, H_ui), Image.Resampling.LANCZOS), handles


# ── 2. High-DPI Year-Separated Interactive Build Activity Timeline Graph ────

def render_year_timeline_graph(
    width: int,
    height: int,
    by_year: dict[int, list[dict[str, Any]]],
    *,
    sel_year: int | str = "All",
    active_mv: str = "",
    cur_recs: list[dict[str, Any]] | None = None,
    checked: set[int] | None = None,
    drag_box: tuple[float, float, float, float] | None = None,
    construction_windows: list[dict[str, Any]] | None = None,
    dark: bool = True,
) -> tuple[Image.Image, list[tuple], list[tuple]]:
    """Render a smooth, anti-aliased year-separated activity area + session timeline graph.

    Returns ``(PIL.Image, hits, lanes)`` so the Tk Canvas stays 100% interactive (hover, click, drag).
    """
    S = 2
    W_ui = max(480, int(width))
    H_ui = max(130, int(height))
    W, H = W_ui * S, H_ui * S
    th = _theme(dark)
    img = Image.new("RGBA", (W, H), _hex_rgba(th["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")

    hits: list[tuple] = []
    lanes: list[tuple] = []

    years = [yr for yr in sorted((by_year or {}).keys()) if yr > 0]
    if not years:
        draw.text(
            (W / 2, H / 2),
            "Load Main_world at the top of MCSM to see each build's 2025 & 2026 activity graph here.",
            fill=_hex_rgba(th["muted"]), font=_font(11 * S), anchor="mm",
        )
        return img.resize((W_ui, H_ui), Image.Resampling.LANCZOS), hits, lanes

    shown_years = [sel_year] if (isinstance(sel_year, int) and sel_year in by_year) else years
    left_pad_ui = 112.0
    right_pad_ui = 16.0
    top_pad_ui = 24.0
    bot_pad_ui = 10.0
    usable_w_ui = max(160.0, W_ui - left_pad_ui - right_pad_ui)
    n_lanes = len(shown_years)
    lane_h_ui = max(46.0, (H_ui - top_pad_ui - bot_pad_ui) / max(1, n_lanes))

    # Top month labels + subtle vertical gridlines
    f_mo = _font(9 * S, bold=True)
    for m_idx, doy in enumerate(_MONTH_DOY):
        x = (left_pad_ui + ((doy - 1) / 365.0) * usable_w_ui) * S
        draw.line((x, (top_pad_ui - 2) * S, x, (H_ui - bot_pad_ui) * S), fill=_hex_rgba(th["grid"]), width=S)
        cx = x + (usable_w_ui / 24.0) * S
        draw.text((cx, 11 * S), _MONTH_NAMES[m_idx], fill=_hex_rgba(th["axis"]), font=f_mo, anchor="mm")

    # Version legend top-right
    seen_vers = sorted({str(r.get("mc_version") or "") for yr in shown_years for r in (by_year.get(yr) or [])})
    f_leg = _font(8 * S, bold=True)
    lx = (W_ui - right_pad_ui - 2) * S
    for mv in reversed(seen_vers):
        col = _ver_col(mv, True)
        tw = draw.textlength(mv, font=f_leg)
        draw.text((lx, 11 * S), mv, fill=_hex_rgba(col), font=f_leg, anchor="rm")
        lx -= tw + 6 * S
        draw.ellipse((lx - 6 * S, 8 * S, lx, 14 * S), fill=_hex_rgba(col))
        lx -= 14 * S

    cur_recs = cur_recs or []
    checked = checked or set()
    cur_path_idx = {r["path"]: i for i, r in enumerate(cur_recs)}
    ordered_chk = sorted(checked)
    chk_num = {idx: k + 1 for k, idx in enumerate(ordered_chk)}

    for li, yr in enumerate(shown_years):
        y0_ui = top_pad_ui + li * lane_h_ui
        y1_ui = y0_ui + lane_h_ui - 6.0
        y0, y1 = y0_ui * S, y1_ui * S
        lx0, lx1 = left_pad_ui * S, (W_ui - right_pad_ui) * S

        # Rounded lane card
        draw.rounded_rectangle(
            (lx0, y0, lx1, y1), radius=6 * S,
            fill=_hex_rgba(th["card"]), outline=_hex_rgba(th["card_border"]), width=S,
        )
        # Subtle horizontal mid-gridline inside lane
        ymid = (y0 + y1) * 0.5
        draw.line((lx0 + 4 * S, ymid, lx1 - 4 * S, ymid), fill=_hex_rgba(th["grid"], 140), width=S)

        # Green "CONSTRUCTION BURST" bands from real Untouched -> Built backup diff!
        if construction_windows:
            for cw in construction_windows:
                sy_w = int(cw.get("start_year") or 0)
                ey_w = int(cw.get("end_year") or 0)
                if sy_w > yr or ey_w < yr:
                    continue
                d0 = int(cw.get("start_doy") or 1) if sy_w == yr else 1
                d1 = int(cw.get("end_doy") or 366) if ey_w == yr else 366
                bx0 = lx0 + ((max(1, d0) - 1) / 366.0) * (lx1 - lx0)
                bx1 = lx0 + ((min(366, max(d0 + 2, d1))) / 366.0) * (lx1 - lx0)
                blk_n = int(cw.get("blocks_changed") or 0)
                alpha_b = min(68, max(24, int(22 + blk_n / 80)))
                draw.rectangle((bx0, y0 + 2 * S, bx1, y1 - 2 * S), fill=_hex_rgba("#22c55e", alpha_b))
                draw.line((bx0, y0 + 2 * S, bx1, y0 + 2 * S), fill=_hex_rgba("#22c55e", 210), width=2 * S)
                if bx1 - bx0 >= 44 * S and blk_n >= 150:
                    draw.text(
                        ((bx0 + bx1) * 0.5, y0 + 9 * S),
                        f"+{blk_n:,} blk",
                        fill=_hex_rgba("#4ade80" if dark else "#15803d"),
                        font=_font(7.5 * S, bold=True),
                        anchor="mm",
                    )

        # Left Year Pill Badge (clickable!)
        yr_recs = by_year.get(yr) or []
        yr_hrs = sum(float(r.get("duration_sec") or 0) for r in yr_recs) / 3600.0
        yr_col = "#f59e0b" if yr == 2025 else ("#38bdf8" if yr == 2026 else "#a855f7")
        is_sel = (sel_year == yr)
        draw.rounded_rectangle(
            (6 * S, y0 + 2 * S, (left_pad_ui - 8) * S, y1 - 2 * S),
            radius=6 * S,
            fill=_hex_rgba(yr_col, 38 if is_sel else 16),
            outline=_hex_rgba(yr_col, 240 if is_sel else 140),
            width=2 * S if is_sel else S,
        )
        bcx = (left_pad_ui - 2) * 0.5 * S
        draw.text((bcx, y0 + (y1 - y0) * 0.34), str(yr), fill=_hex_rgba(yr_col), font=_font(12 * S, bold=True), anchor="mm")
        draw.text((bcx, y0 + (y1 - y0) * 0.72), f"{len(yr_recs)} · {yr_hrs:.0f}h", fill=_hex_rgba(th["muted"]), font=_font(8.5 * S), anchor="mm")
        lanes.append((y0_ui, y1_ui, yr, left_pad_ui, W_ui - right_pad_ui))

        # Smooth weekly density area curve across 52 weeks (true activity graph!)
        n_bins = 52
        bins = [0.0] * n_bins
        for r in yr_recs:
            doy = max(1, min(366, int(r.get("day_of_year") or 1)))
            bi = min(n_bins - 1, int((doy - 1) * n_bins / 366.0))
            bins[bi] += float(r.get("duration_sec") or 0) / 3600.0
        peak_h = max(1.0, max(bins))
        base_y = y1 - 4 * S
        usable_h = max(14.0 * S, (y1 - y0) - 18 * S)

        raw_pts = []
        for bi, val in enumerate(bins):
            bx = lx0 + ((bi + 0.5) / n_bins) * (lx1 - lx0)
            by = base_y - (val / peak_h) * (usable_h * 0.82)
            raw_pts.append((bx, by))
        sm_pts = _smooth_points(raw_pts, steps=4)
        if len(sm_pts) >= 2:
            poly = [(lx0, base_y)] + [(p[0], min(base_y, max(y0 + 10 * S, p[1]))) for p in sm_pts] + [(lx1, base_y)]
            draw.polygon(poly, fill=_hex_rgba(yr_col, 42))
            curve_pts = [(p[0], min(base_y, max(y0 + 10 * S, p[1]))) for p in sm_pts]
            draw.line(curve_pts, fill=_hex_rgba(yr_col, 165), width=2 * S)

        # Individual session spikes + glowing milestone pins
        for r in yr_recs:
            doy = max(1, min(366, int(r.get("day_of_year") or 1)))
            frac_day = (float(r.get("start_ts") or 0) % 86400.0) / 86400.0
            x_ui = left_pad_ui + ((doy - 1 + frac_day) / 366.0) * usable_w_ui
            x = x_ui * S
            dur = float(r.get("duration_sec") or 0)
            bh = max(6.0 * S, min(usable_h, (dur / 7200.0) * usable_h + 5.0 * S))
            mv = str(r.get("mc_version") or "")
            cidx = cur_path_idx.get(r["path"])
            is_active = (cidx is not None and mv == active_mv)
            is_chk = (cidx is not None and cidx in checked)

            if is_chk:
                draw.rounded_rectangle(
                    (x - 2.6 * S, base_y - bh, x + 2.6 * S, base_y),
                    radius=1.5 * S, fill=_hex_rgba("#fde047"), outline=_hex_rgba("#ffffff"), width=S,
                )
                pin = chk_num.get(cidx, "")
                py = y0 + 8 * S
                draw.ellipse((x - 6.5 * S, py - 6.5 * S, x + 6.5 * S, py + 6.5 * S),
                             fill=_hex_rgba("#fde047"), outline=_hex_rgba("#0f172a"), width=S)
                if len(ordered_chk) <= 12:
                    draw.text((x, py), str(pin), fill=_hex_rgba("#0f172a"), font=_font(7.5 * S, bold=True), anchor="mm")
            else:
                col = _ver_col(mv, is_active)
                bw = 2.0 * S if is_active else 1.1 * S
                al = 230 if is_active else 105
                draw.rounded_rectangle(
                    (x - bw / 2, base_y - bh, x + bw / 2, base_y),
                    radius=S, fill=_hex_rgba(col, al),
                )
            hits.append((x_ui, y0_ui, y1_ui, r, cidx, yr, mv))

    # Optional drag selection overlay
    if drag_box is not None:
        xa, ya, xb, yb = drag_box
        draw.rounded_rectangle(
            (min(xa, xb) * S, min(ya, yb) * S, max(xa, xb) * S, max(ya, yb) * S),
            radius=4 * S, fill=_hex_rgba("#38bdf8", 55), outline=_hex_rgba("#38bdf8", 230), width=2 * S,
        )

    return img.resize((W_ui, H_ui), Image.Resampling.LANCZOS), hits, lanes


# ── 3. Full Server Visual Analytics Dashboard (Area + Bars + Donut) ─────────

def render_server_analytics_dashboard(
    width: int,
    height: int,
    data,
    *,
    dark: bool = True,
) -> Image.Image:
    """Render a multi-panel publication-grade Server Analytics Dashboard (KPIs + 3 real graphs)."""
    S = 2
    W_ui = max(720, int(width))
    H_ui = max(400, int(height))
    W, H = W_ui * S, H_ui * S
    th = _theme(dark)
    img = Image.new("RGBA", (W, H), _hex_rgba(th["bg"]))
    draw = ImageDraw.Draw(img, "RGBA")

    replays = list(getattr(data, "replays", None) or []) if data is not None else []
    events = list(getattr(data, "events", None) or []) if data is not None else []
    if not replays and not events:
        draw.text(
            (W / 2, H / 2),
            "Load a server world at the top to see real graphical Server Analytics (2025 vs 2026 Activity, Player Hours & MC Versions).",
            fill=_hex_rgba(th["muted"]), font=_font(12 * S), anchor="mm",
        )
        return img.resize((W_ui, H_ui), Image.Resampling.LANCZOS)

    # Aggregate real metrics
    monthly: dict[int, list[float]] = {}  # year -> [12 months hours]
    player_hrs: dict[str, float] = {}
    ver_cnt: dict[str, int] = {}
    total_hrs = 0.0
    fb_cnt = 0
    rm_cnt = 0

    for r in replays:
        dur_h = float(getattr(r, "duration_ms", 0) or 0) / 3_600_000.0
        total_hrs += dur_h
        st = getattr(r, "start", None)
        if st is not None:
            yr = int(st.year)
            mo = max(1, min(12, int(st.month))) - 1
            monthly.setdefault(yr, [0.0] * 12)[mo] += dur_h
        pl = str(getattr(r, "recorded_player", "") or "").strip()
        if not pl:
            pns = getattr(r, "player_names", None) or []
            if pns:
                pl = str(pns[0] or "").strip()
        if pl:
            player_hrs[pl] = player_hrs.get(pl, 0.0) + dur_h
        mv = str(getattr(r, "mc_version", "") or "other").strip()
        ver_cnt[mv] = ver_cnt.get(mv, 0) + 1
        if str(getattr(r, "format", "")).lower() == "flashback":
            fb_cnt += 1
        else:
            rm_cnt += 1

    pad = 12 * S
    # ── Row 1: 4 KPI Metric Cards ──
    kpi_h = 62 * S
    kpis = [
        ("RECORDINGS", f"{len(replays):,}", f"{fb_cnt:,} Flashback · {rm_cnt:,} ReplayMod", "#38bdf8"),
        ("TOTAL FOOTAGE", f"{total_hrs:,.1f} hrs", f"{len(monthly)} year(s) captured", "#f59e0b"),
        ("ACTIVE PLAYERS", f"{len(player_hrs)}", f"Top: {max(player_hrs, key=player_hrs.get) if player_hrs else '—'}", "#10b981"),
        ("SERVER EVENTS", f"{len(events):,}", f"{len(ver_cnt)} MC versions", "#a855f7"),
    ]
    cw = (W - pad * 5) / 4.0
    for i, (lbl, val, sub, acc) in enumerate(kpis):
        x0 = pad + i * (cw + pad)
        y0 = pad
        x1 = x0 + cw
        y1 = y0 + kpi_h
        draw.rounded_rectangle((x0, y0, x1, y1), radius=8 * S, fill=_hex_rgba(th["card"]), outline=_hex_rgba(th["card_border"]), width=S)
        draw.rounded_rectangle((x0, y0 + 10 * S, x0 + 4 * S, y1 - 10 * S), radius=2 * S, fill=_hex_rgba(acc))
        draw.text((x0 + 14 * S, y0 + 12 * S), lbl, fill=_hex_rgba(th["muted"]), font=_font(8.5 * S, bold=True))
        draw.text((x0 + 14 * S, y0 + 27 * S), val, fill=_hex_rgba(th["fg"]), font=_font(16 * S, bold=True))
        draw.text((x0 + 14 * S, y0 + 47 * S), sub, fill=_hex_rgba(acc), font=_font(8.5 * S))

    # ── Row 2: Monthly Activity Area Graph (2025 vs 2026) ──
    top_y = pad * 2 + kpi_h
    rem_h = H - top_y - pad
    area_h = int(rem_h * 0.48)
    ax0, ay0, ax1, ay1 = pad, top_y, W - pad, top_y + area_h
    draw.rounded_rectangle((ax0, ay0, ax1, ay1), radius=8 * S, fill=_hex_rgba(th["card"]), outline=_hex_rgba(th["card_border"]), width=S)
    draw.text((ax0 + 14 * S, ay0 + 11 * S), "Monthly Recording Hours Over Time (2025 vs 2026)",
              fill=_hex_rgba(th["fg"]), font=_font(10.5 * S, bold=True))

    years = sorted(monthly.keys())
    yr_colors = {2025: "#f59e0b", 2026: "#38bdf8", 2027: "#a855f7"}
    lx = ax1 - 16 * S
    for yr in reversed(years):
        col = yr_colors.get(yr, "#10b981")
        yr_tot = sum(monthly[yr])
        txt = f"{yr} ({yr_tot:.0f}h)"
        tw = draw.textlength(txt, font=_font(9 * S, bold=True))
        draw.text((lx, ay0 + 16 * S), txt, fill=_hex_rgba(col), font=_font(9 * S, bold=True), anchor="rm")
        lx -= tw + 6 * S
        draw.ellipse((lx - 8 * S, ay0 + 12 * S, lx, ay0 + 20 * S), fill=_hex_rgba(col))
        lx -= 16 * S

    px0, py0, px1, py1 = ax0 + 48 * S, ay0 + 34 * S, ax1 - 18 * S, ay1 - 24 * S
    max_mo = max([1.0] + [v for arr in monthly.values() for v in arr])
    # Nice rounded Y max
    step_y = 10.0 if max_mo <= 50 else (25.0 if max_mo <= 150 else (50.0 if max_mo <= 300 else 100.0))
    ymax = math.ceil(max_mo / step_y) * step_y

    # Horizontal gridlines & Y-axis labels
    for g in range(5):
        frac = g / 4.0
        gy = py1 - frac * (py1 - py0)
        val = ymax * frac
        draw.line((px0, gy, px1, gy), fill=_hex_rgba(th["grid"]), width=S)
        draw.text((px0 - 8 * S, gy), f"{val:.0f}h", fill=_hex_rgba(th["axis"]), font=_font(8.5 * S), anchor="rm")

    # X-axis months
    for mi in range(12):
        mx = px0 + (mi / 11.0) * (px1 - px0)
        draw.line((mx, py0, mx, py1), fill=_hex_rgba(th["grid"], 110), width=S)
        draw.text((mx, py1 + 11 * S), _MONTH_NAMES[mi], fill=_hex_rgba(th["axis"]), font=_font(8.5 * S, bold=True), anchor="mm")

    # Draw smooth area curves per year
    for yr in years:
        col = yr_colors.get(yr, "#10b981")
        vals = monthly[yr]
        pts = [(px0 + (mi / 11.0) * (px1 - px0), py1 - (vals[mi] / ymax) * (py1 - py0)) for mi in range(12)]
        sm = _smooth_points(pts, steps=8)
        clamped = [(p[0], min(py1, max(py0, p[1]))) for p in sm]
        draw.polygon([(px0, py1)] + clamped + [(px1, py1)], fill=_hex_rgba(col, 48))
        draw.line(clamped, fill=_hex_rgba(col, 240), width=5)
        for p in pts:
            if p[1] < py1 - 1.5 * S:
                draw.ellipse((p[0] - 3.5 * S, p[1] - 3.5 * S, p[0] + 3.5 * S, p[1] + 3.5 * S),
                             fill=_hex_rgba(col), outline=_hex_rgba(th["card"]), width=S)

    # ── Row 3: Left = Player Hours Horizontal Bar Chart, Right = MC Version Donut Chart ──
    by0 = ay1 + pad
    by1 = H - pad
    split_x = int(W * 0.58)

    # Left Card: Player Hours Bar Chart
    draw.rounded_rectangle((pad, by0, split_x - pad // 2, by1), radius=8 * S,
                           fill=_hex_rgba(th["card"]), outline=_hex_rgba(th["card_border"]), width=S)
    draw.text((pad + 14 * S, by0 + 11 * S), "Recorded Hours by Player",
              fill=_hex_rgba(th["fg"]), font=_font(10.5 * S, bold=True))

    top_players = sorted(player_hrs.items(), key=lambda kv: -kv[1])[:8]
    if top_players:
        pmax = max(1.0, top_players[0][1])
        row_top = by0 + 34 * S
        row_h = max(16 * S, (by1 - row_top - 10 * S) / max(1, len(top_players)))
        bar_x0 = pad + 112 * S
        bar_x1 = split_x - pad // 2 - 58 * S
        for idx, (pl, hrs) in enumerate(top_players):
            ry = row_top + idx * row_h
            bh = min(14 * S, row_h * 0.62)
            cy = ry + row_h * 0.45
            col = PLAYER_PALETTE[idx % len(PLAYER_PALETTE)]
            draw.text((bar_x0 - 8 * S, cy), pl[:15], fill=_hex_rgba(th["fg"]), font=_font(9 * S), anchor="rm")
            draw.rounded_rectangle((bar_x0, cy - bh / 2, bar_x1, cy + bh / 2), radius=bh / 2, fill=_hex_rgba(th["grid"]))
            bw = max(6 * S, (hrs / pmax) * (bar_x1 - bar_x0))
            draw.rounded_rectangle((bar_x0, cy - bh / 2, bar_x0 + bw, cy + bh / 2), radius=bh / 2, fill=_hex_rgba(col))
            draw.text((bar_x1 + 8 * S, cy), f"{hrs:.1f}h", fill=_hex_rgba(th["muted"]), font=_font(8.5 * S, bold=True), anchor="lm")

    # Right Card: MC Version Donut Chart
    rx0, rx1 = split_x + pad // 2, W - pad
    draw.rounded_rectangle((rx0, by0, rx1, by1), radius=8 * S,
                           fill=_hex_rgba(th["card"]), outline=_hex_rgba(th["card_border"]), width=S)
    draw.text((rx0 + 14 * S, by0 + 11 * S), "Recordings by MC Version",
              fill=_hex_rgba(th["fg"]), font=_font(10.5 * S, bold=True))

    vers_sorted = sorted(ver_cnt.items(), key=lambda kv: -kv[1])
    tot_v = max(1, sum(c for _, c in vers_sorted))
    avail_h = max(60 * S, (by1 - by0) - 42 * S)
    avail_w = max(80 * S, (rx1 - rx0) * 0.48)
    d_rad = min(avail_h * 0.44, avail_w * 0.45)
    dcx = rx0 + 16 * S + d_rad
    dcy = by0 + 34 * S + avail_h * 0.48

    start_ang = -90.0
    for idx, (mv, cnt) in enumerate(vers_sorted):
        sweep = 360.0 * (cnt / float(tot_v))
        col = _ver_col(mv, True) if mv in VER_PALETTE else PLAYER_PALETTE[idx % len(PLAYER_PALETTE)]
        draw.pieslice((dcx - d_rad, dcy - d_rad, dcx + d_rad, dcy + d_rad),
                      start=start_ang, end=start_ang + sweep, fill=_hex_rgba(col))
        start_ang += sweep
    # Punch donut center hole
    inner_r = d_rad * 0.56
    draw.ellipse((dcx - inner_r, dcy - inner_r, dcx + inner_r, dcy + inner_r), fill=_hex_rgba(th["card"]))
    draw.text((dcx, dcy - 6 * S), f"{tot_v:,}", fill=_hex_rgba(th["fg"]), font=_font(11 * S, bold=True), anchor="mm")
    draw.text((dcx, dcy + 8 * S), "files", fill=_hex_rgba(th["muted"]), font=_font(8 * S), anchor="mm")

    # Legend next to donut
    leg_x = dcx + d_rad + 18 * S
    leg_y = by0 + 38 * S
    leg_step = min(22 * S, max(14 * S, avail_h / max(1, len(vers_sorted))))
    for idx, (mv, cnt) in enumerate(vers_sorted[:8]):
        col = _ver_col(mv, True) if mv in VER_PALETTE else PLAYER_PALETTE[idx % len(PLAYER_PALETTE)]
        pct = 100.0 * cnt / float(tot_v)
        yy = leg_y + idx * leg_step
        draw.rounded_rectangle((leg_x, yy - 4 * S, leg_x + 10 * S, yy + 6 * S), radius=2 * S, fill=_hex_rgba(col))
        draw.text((leg_x + 16 * S, yy + 1 * S), f"MC {mv}  ·  {cnt:,} ({pct:.0f}%)",
                  fill=_hex_rgba(th["fg"]), font=_font(9 * S), anchor="lm")

    return img.resize((W_ui, H_ui), Image.Resampling.LANCZOS)
