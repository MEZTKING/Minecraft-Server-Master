"""Multi-POV Split-Screen & Picture-in-Picture Video Builder.

Lets you watch 2, 3, or 4 players simultaneously in ONE clean MP4:
  * 2-up Side-by-Side (Left / Right)
  * 2-up Stacked (Top / Bottom)
  * Picture-in-Picture (Main POV + Corner Cam)
  * 3-up Hero + 2 Side POVs
  * 4-up 2x2 Grid

Uses FFmpeg filtergraphs with crisp Pillow-rendered player name badges (no drawtext font bugs)
and optional -14 LUFS loudness normalization.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from typing import Any, Callable

from . import progress as prog_mod

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

LAYOUT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("side_by_side", "2-up Side-by-Side (Left / Right)"),
    ("top_bottom", "2-up Stacked (Top / Bottom)"),
    ("pip_br", "Picture-in-Picture (Main + Bottom-Right)"),
    ("pip_tr", "Picture-in-Picture (Main + Top-Right)"),
    ("grid_3", "3-up Hero Left + 2 Right"),
    ("grid_2x2", "4-up 2x2 Split-Screen"),
)

AUDIO_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("clip1", "Use Clip #1 audio only"),
    ("mix_all", "Mix audio from all clips"),
    ("music", "Use custom music file"),
    ("none", "Silent (video only)"),
)


def _find_ffmpeg() -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool("ffmpeg")
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def _find_ffprobe() -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool("ffprobe")
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which("ffprobe")


def probe_video_duration(path: str) -> float:
    ffp = _find_ffprobe()
    if not ffp or not path or not os.path.isfile(path):
        return 0.0
    try:
        res = subprocess.run(
            [ffp, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=12, creationflags=_WIN_NO_WINDOW,
        )
        v = float((res.stdout or "").strip())
        return v if v > 0 else 0.0
    except Exception:
        return 0.0


def probe_has_audio(path: str) -> bool:
    ffp = _find_ffprobe()
    if not ffp or not path or not os.path.isfile(path):
        return False
    try:
        res = subprocess.run(
            [ffp, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
             "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=10, creationflags=_WIN_NO_WINDOW,
        )
        return bool((res.stdout or "").strip())
    except Exception:
        return False


def layout_slots(layout: str, W: int, H: int, border: int = 4) -> list[tuple[int, int, int, int]]:
    """Return ``[(x, y, w, h), ...]`` even-dimension slot rectangles for *layout*."""
    b = max(0, int(border or 0))
    def even(v: int) -> int:
        return max(16, (int(v) // 2) * 2)

    if layout == "top_bottom":
        sh = even((H - b) // 2)
        return [(0, 0, even(W), sh), (0, H - sh, even(W), sh)]
    if layout == "pip_br":
        pw = even(int(W * 0.30))
        ph = even(int(H * 0.30))
        pad = max(16, int(H * 0.03))
        return [(0, 0, even(W), even(H)), (W - pw - pad, H - ph - pad, pw, ph)]
    if layout == "pip_tr":
        pw = even(int(W * 0.30))
        ph = even(int(H * 0.30))
        pad = max(16, int(H * 0.03))
        return [(0, 0, even(W), even(H)), (W - pw - pad, pad, pw, ph)]
    if layout == "grid_3":
        lw = even(int((W - b) * 0.60))
        rw = even(W - b - lw)
        rh = even((H - b) // 2)
        return [(0, 0, lw, even(H)), (W - rw, 0, rw, rh), (W - rw, H - rh, rw, rh)]
    if layout == "grid_2x2":
        sw = even((W - b) // 2)
        sh = even((H - b) // 2)
        return [
            (0, 0, sw, sh),
            (W - sw, 0, sw, sh),
            (0, H - sh, sw, sh),
            (W - sw, H - sh, sw, sh),
        ]
    # Default: side_by_side
    sw = even((W - b) // 2)
    return [(0, 0, sw, even(H)), (W - sw, 0, sw, even(H))]


def _make_label_overlay_png(
    clips: list[dict[str, Any]],
    slots: list[tuple[int, int, int, int]],
    W: int,
    H: int,
    layout: str,
    show_labels: bool,
) -> "Any":
    """Create a transparent RGBA overlay with crisp PiP border & player name pills."""
    from PIL import Image, ImageDraw, ImageFont

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    sc = H / 1080.0

    # Crisp frame around PiP inset window so it pops cleanly over the main POV
    if layout in ("pip_br", "pip_tr") and len(slots) >= 2:
        x, y, w, h = slots[1]
        bw = max(2, int(round(3 * sc)))
        dr.rectangle([x - bw, y - bw, x + w + bw, y + h + bw], outline=(230, 238, 250, 225), width=bw)

    if not show_labels:
        return ov

    font = None
    for fp in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if os.path.isfile(fp):
            try:
                font = ImageFont.truetype(fp, max(14, int(round(22 * sc))))
                break
            except OSError:
                pass
    if font is None:
        font = ImageFont.load_default()

    pill_cols = (
        (68, 170, 255),
        (255, 196, 68),
        (96, 220, 128),
        (235, 118, 180),
    )

    for idx, (clip, (x, y, w, h)) in enumerate(zip(clips, slots)):
        lbl = str(clip.get("label") or "").strip()
        if not lbl:
            continue
        bb = dr.textbbox((0, 0), lbl, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        dot_r = max(4, int(round(5 * sc)))
        pad_x = int(round(12 * sc))
        pad_y = int(round(6 * sc))
        pw = tw + dot_r * 2 + pad_x * 2 + int(round(8 * sc))
        ph = th + pad_y * 2
        px = x + int(round(14 * sc))
        py = y + int(round(14 * sc))
        ac = pill_cols[idx % len(pill_cols)]
        dr.rounded_rectangle(
            [px, py, px + pw, py + ph],
            radius=max(5, int(round(8 * sc))),
            fill=(10, 14, 22, 205),
            outline=(ac[0], ac[1], ac[2], 210),
            width=max(1, int(round(1.5 * sc))),
        )
        dcx = px + pad_x + dot_r
        dcy = py + ph // 2
        dr.ellipse([dcx - dot_r, dcy - dot_r, dcx + dot_r, dcy + dot_r], fill=(ac[0], ac[1], ac[2], 255))
        dr.text((dcx + dot_r + int(round(8 * sc)) - bb[0], py + (ph - th) // 2 - bb[1]),
                lbl, fill=(242, 246, 255, 255), font=font)
    return ov


def compose_layout_preview(
    clips: list[dict[str, Any]],
    *,
    layout: str = "side_by_side",
    show_labels: bool = True,
    width: int = 560,
    height: int = 315,
):
    """Build a fast live visual preview of the Multi-POV Split-Screen layout (extracting 1st frames if possible)."""
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGB", (width, height), (11, 14, 20))
    dr = ImageDraw.Draw(canvas)
    slots = layout_slots(layout, width, height, border=max(2, int(round(4 * height / 1080.0))))
    ffmpeg = _find_ffmpeg()

    slot_bg = ((24, 34, 52), (38, 30, 48), (22, 42, 36), (44, 34, 24))
    with tempfile.TemporaryDirectory(prefix="mcsm_ss_pv_") as tmp:
        for i, (x, y, w, h) in enumerate(slots):
            dr.rectangle([x, y, x + w, y + h], fill=slot_bg[i % len(slot_bg)], outline=(58, 70, 94), width=1)
            if i < len(clips):
                p = str(clips[i].get("path") or "")
                st = max(0.0, float(clips[i].get("start_sec") or 0.0))
                if ffmpeg and p and os.path.isfile(p):
                    jpg = os.path.join(tmp, f"f{i}.jpg")
                    try:
                        subprocess.run(
                            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                             "-ss", f"{st:.2f}", "-i", p, "-frames:v", "1", "-q:v", "4", jpg],
                            capture_output=True, timeout=8, creationflags=_WIN_NO_WINDOW,
                        )
                        if os.path.isfile(jpg):
                            with Image.open(jpg) as im:
                                im = im.convert("RGB")
                                sw, sh = im.size
                                scale = max(w / max(1, sw), h / max(1, sh))
                                nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
                                im = im.resize((nw, nh), Image.Resampling.BILINEAR)
                                ox = max(0, (nw - w) // 2)
                                oy = max(0, (nh - h) // 2)
                                canvas.paste(im.crop((ox, oy, ox + w, oy + h)), (x, y))
                    except Exception:
                        pass
            else:
                try:
                    f = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
                except OSError:
                    f = ImageFont.load_default()
                txt = f"POV Slot #{i + 1} (empty)"
                bb = dr.textbbox((0, 0), txt, font=f)
                dr.text((x + (w - (bb[2] - bb[0])) // 2, y + (h - (bb[3] - bb[1])) // 2), txt, fill=(130, 145, 170), font=f)

    ov = _make_label_overlay_png(clips[:len(slots)], slots, width, height, layout, show_labels)
    return Image.alpha_composite(canvas.convert("RGBA"), ov).convert("RGB")


def render_split_screen(
    clips: list[dict[str, Any]],
    out_mp4: str,
    *,
    layout: str = "side_by_side",
    fit_mode: str = "fill",
    show_labels: bool = True,
    border_px: int = 4,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
    max_duration_sec: float = 0.0,
    audio_mode: str = "clip1",
    music_path: str = "",
    normalize_audio: bool = True,
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Composite 2–4 player POV videos into ONE synced Split-Screen / PiP MP4."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg was not found.")
    valid = [c for c in (clips or []) if c.get("path") and os.path.isfile(str(c["path"]))]
    slots = layout_slots(layout, width, height, border=border_px)
    if len(valid) < 2:
        raise RuntimeError("Add at least 2 video clips to create a Multi-POV Split-Screen video.")
    used = valid[:len(slots)]

    durs = []
    for c in used:
        full_d = probe_video_duration(str(c["path"]))
        st = max(0.0, float(c.get("start_sec") or 0.0))
        if full_d > st:
            durs.append(full_d - st)
    target_dur = min(durs) if durs else 10.0
    if max_duration_sec and max_duration_sec > 0.5:
        target_dur = min(target_dur, float(max_duration_sec))
    target_dur = max(0.5, target_dur)

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    out_part = out_abs + ".part.mp4"

    if say:
        say(f"Rendering {len(used)}-POV Split-Screen ({layout}, {target_dur:.1f}s @ {width}x{height} {fps}fps)…")
    prog_mod.report(0, 100, f"Rendering {len(used)}-POV Split-Screen…")

    with tempfile.TemporaryDirectory(prefix="mcsm_split_") as tmp:
        ov_png = os.path.join(tmp, "overlay.png")
        ov_im = _make_label_overlay_png(used, slots, width, height, layout, show_labels)
        ov_im.save(ov_png, format="PNG")

        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        for c in used:
            st = max(0.0, float(c.get("start_sec") or 0.0))
            if st > 0.01:
                cmd.extend(["-ss", f"{st:.3f}"])
            cmd.extend(["-t", f"{target_dur:.3f}", "-i", str(c["path"])])
        ov_idx = len(used)
        cmd.extend(["-i", ov_png])

        music_idx = -1
        if audio_mode == "music" and music_path and os.path.isfile(music_path):
            music_idx = ov_idx + 1
            cmd.extend(["-t", f"{target_dur:.3f}", "-i", music_path])

        fc: list[str] = [f"color=c=#0b0e14:s={width}x{height}:r={fps}:d={target_dur:.3f}[base]"]
        cur = "base"
        for i, (x, y, w, h) in enumerate(slots[:len(used)]):
            if fit_mode == "fit":
                sc_f = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#0b0e14"
            else:
                sc_f = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
            fc.append(f"[{i}:v]fps={fps},{sc_f},setsar=1,format=yuv420p[v{i}]")
            nxt = f"c{i}"
            fc.append(f"[{cur}][v{i}]overlay={x}:{y}:shortest=1[{nxt}]")
            cur = nxt
        fc.append(f"[{cur}][{ov_idx}:v]overlay=0:0,format=yuv420p[vout]")

        # Audio handling
        audio_map: list[str] = []
        if audio_mode == "music" and music_idx >= 0:
            af = f"[{music_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{target_dur:.3f},asetpts=PTS-STARTPTS"
            if normalize_audio and target_dur >= 2.5:
                af += ",loudnorm=I=-14:TP=-1.5:LRA=11"
            fc.append(af + "[aout]")
            audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "320k"]
        elif audio_mode == "clip1" and probe_has_audio(str(used[0]["path"])):
            af = f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{target_dur:.3f},asetpts=PTS-STARTPTS"
            if normalize_audio and target_dur >= 2.5:
                af += ",loudnorm=I=-14:TP=-1.5:LRA=11"
            fc.append(af + "[aout]")
            audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "320k"]
        elif audio_mode == "mix_all":
            aud_idxs = [i for i, c in enumerate(used) if probe_has_audio(str(c["path"]))]
            if len(aud_idxs) == 1:
                i0 = aud_idxs[0]
                af = f"[{i0}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{target_dur:.3f},asetpts=PTS-STARTPTS"
                if normalize_audio and target_dur >= 2.5:
                    af += ",loudnorm=I=-14:TP=-1.5:LRA=11"
                fc.append(af + "[aout]")
                audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "320k"]
            elif len(aud_idxs) >= 2:
                ins = "".join(f"[{i}:a]" for i in aud_idxs)
                af = f"{ins}amix=inputs={len(aud_idxs)}:duration=shortest:normalize=1,aformat=sample_rates=48000:channel_layouts=stereo"
                if normalize_audio and target_dur >= 2.5:
                    af += ",loudnorm=I=-14:TP=-1.5:LRA=11"
                fc.append(af + "[aout]")
                audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "320k"]

        cmd.extend([
            "-filter_complex", ";".join(fc),
            "-map", "[vout]",
            *audio_map,
            "-c:v", "libx264", "-preset", "fast", "-crf", "17",
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-t", f"{target_dur:.3f}",
            "-movflags", "+faststart",
            out_part,
        ])

        proc = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", creationflags=_WIN_NO_WINDOW,
        )
        try:
            while proc.poll() is None:
                if prog_mod.is_cancelled():
                    proc.terminate()
                    raise prog_mod.CancelledError("Split-screen render cancelled.")
                try:
                    proc.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    pass
            stderr = (proc.stderr.read() if proc.stderr else "") or ""
            if proc.returncode != 0:
                tail = "\n".join(stderr.strip().splitlines()[-10:])
                raise RuntimeError(f"FFmpeg split-screen failed (exit {proc.returncode}): {tail}")
        finally:
            if proc.stderr:
                proc.stderr.close()

        os.replace(out_part, out_abs)

    prog_mod.report(100, 100, "Done!")
    size_mb = os.path.getsize(out_abs) / (1024 * 1024) if os.path.isfile(out_abs) else 0.0
    if say:
        say(f"Rendered Multi-POV Split-Screen: {out_abs} ({size_mb:.1f} MB, {target_dur:.1f}s)")
    return {"out_path": out_abs, "duration_sec": round(target_dur, 1), "size_mb": round(size_mb, 2), "povs": len(used)}
