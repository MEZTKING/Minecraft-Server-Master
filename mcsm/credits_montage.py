"""Custom End-Credits Discord Screenshot Montage Builder.

Creates clean, effect-free end-credits sequences from user-picked Discord screenshots (and custom
section/title/credits cards):

* Consecutive ``grid`` screenshots automatically batch into crisp 4-up (2x2), 2-up (1x2), or 6-up
  (3x2) layouts — phasing in smoothly, holding cleanly, and phasing out before the next batch.
* Any highlighted screenshot marked ``solo`` breaks out into its own full-frame spotlight slide.
* Screenshots from days/moments without recordings (``has_rec=False``) can display a clean
  customizable ``NO RECORDING`` badge and/or be auto-grouped into a dedicated opening section.
* Pure fade-in / fade-out transitions with optional brief dark beat between batches — zero Ken
  Burns zoom, shake, or gimmicky effects.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from typing import Any, Callable

from . import discord_timeline as dt_mod
from . import progress as prog_mod

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

GRID_SIZE_OPTIONS: tuple[tuple[int, str], ...] = (
    (4, "4 per batch (2x2 Grid)"),
    (2, "2 per batch (Side-by-Side)"),
    (6, "6 per batch (3x2 Grid)"),
    (1, "1 per batch (All Solo)"),
)

NOREC_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("minimal", "Simple corner text (no box)"),
    ("dot", "Subtle dot + text (● No recording)"),
    ("tag", "Simple inline text beside date"),
    ("badge", "Amber corner pill"),
    ("caption_only", "Compact corner stamp"),
    ("off", "Off (hide no-recording label)"),
)

NOREC_LABEL_PRESETS: tuple[str, ...] = (
    "No recording",
    "No footage",
    "No video",
    "Screenshot only",
    "Discord archive",
    "Lost footage",
    "NO RECORDING",
)

ASPECT_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("smart", "Smart (Fill widescreen, Fit small/tooltips)"),
    ("fit", "Fit whole image (clean matte, no crop)"),
    ("fill", "Fill cell neatly (center crop)"),
    ("native", "Keep small images crisp (no upscale crop)"),
)

ITEM_FIT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("auto", "Auto (Global)"),
    ("smart", "Smart"),
    ("fit", "Fit (No Crop)"),
    ("native", "Crisp / Small"),
    ("fill", "Fill (Crop)"),
)

BG_STYLE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("cinema", "Deep Cinema Charcoal (#0b0d12)"),
    ("black", "Pure Black (#000000)"),
    ("midnight", "Midnight Slate (#0f141e)"),
)

FRAME_STYLE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("subtle", "Subtle Thin Border (Default)"),
    ("none", "Frameless (No Border)"),
    ("rounded", "Rounded Corners + Shadow"),
    ("polaroid", "Scrapbook Polaroid Print"),
    ("gallery", "Gallery Matte (Double Frame)"),
    ("cinema", "Cinema Film Strip"),
    ("gold", "Classic Gold Double Line"),
    ("glow", "Elevated Soft Shadow"),
    ("brackets", "Viewfinder Corner Brackets"),
)

ITEM_FRAME_OPTIONS: tuple[tuple[str, str], ...] = (
    ("auto", "Auto (Global)"),
    ("subtle", "Subtle Border"),
    ("none", "Frameless"),
    ("rounded", "Rounded"),
    ("polaroid", "Polaroid"),
    ("gallery", "Gallery Matte"),
    ("cinema", "Film Strip"),
    ("gold", "Gold Frame"),
    ("glow", "Soft Shadow"),
    ("brackets", "Corner Brackets"),
)

FRAME_THICKNESS_OPTIONS: tuple[tuple[int, str], ...] = (
    (1, "Thin"),
    (2, "Medium"),
    (4, "Bold"),
    (6, "Thick"),
)

CLIP_AUDIO_OPTIONS: tuple[tuple[str, str], ...] = (
    ("mute", "Muted (Music only)"),
    ("duck", "Soft Clip Audio (30% under music)"),
    ("full", "Full Clip Audio"),
)

CARD_FONT_OPTIONS: tuple[str, ...] = (
    "Segoe UI",
    "Georgia",
    "Bahnschrift",
    "Cambria",
    "Trebuchet MS",
    "Calibri",
    "Consolas",
    "Impact",
    "Times New Roman",
    "Arial",
    "Courier New",
)

CARD_ALIGN_OPTIONS: tuple[tuple[str, str], ...] = (
    ("center", "Centered"),
    ("left", "Left-Aligned"),
    ("right", "Right-Aligned"),
    ("bottom_left", "Bottom-Left (Cinematic)"),
)

CARD_DECOR_OPTIONS: tuple[tuple[str, str], ...] = (
    ("bar", "Accent Bar"),
    ("thin_line", "Thin Full Divider"),
    ("double_line", "Double Cinema Rules"),
    ("frame", "Outer Border Frame"),
    ("brackets", "Corner Brackets"),
    ("top_bar", "Top & Bottom Accent Bars"),
    ("none", "None (Pure Typography)"),
)

CARD_STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "Clean Cinema": {
        "align": "center", "font_family": "Segoe UI", "title_scale": 100, "sub_scale": 100,
        "body_scale": 100, "letter_spacing": 1, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#0b0d12", "bg_gradient": True, "title_color": "#f0f4fc",
        "sub_color": "#acb8ce", "body_color": "#d6deec", "accent_color": "#7289da",
        "decor": "bar",
    },
    "Minimal Serif": {
        "align": "center", "font_family": "Georgia", "title_scale": 112, "sub_scale": 98,
        "body_scale": 100, "letter_spacing": 3, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#090a0e", "bg_gradient": True, "title_color": "#f6f2e9",
        "sub_color": "#c7bea9", "body_color": "#dfd8c8", "accent_color": "#d4af6a",
        "decor": "thin_line",
    },
    "Framed Poster": {
        "align": "center", "font_family": "Bahnschrift", "title_scale": 118, "sub_scale": 100,
        "body_scale": 96, "letter_spacing": 5, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#0d111a", "bg_gradient": True, "title_color": "#ffffff",
        "sub_color": "#9db4d8", "body_color": "#d3dfee", "accent_color": "#58a6ff",
        "decor": "frame",
    },
    "Bottom-Left Film": {
        "align": "bottom_left", "font_family": "Bahnschrift", "title_scale": 108, "sub_scale": 96,
        "body_scale": 95, "letter_spacing": 2, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#080a0f", "bg_gradient": True, "title_color": "#f4f7fc",
        "sub_color": "#c2cde0", "body_color": "#d9e1ee", "accent_color": "#4fc18a",
        "decor": "bar",
    },
    "Gold Chapter": {
        "align": "center", "font_family": "Cambria", "title_scale": 135, "sub_scale": 102,
        "body_scale": 100, "letter_spacing": 8, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#0d0c10", "bg_gradient": True, "title_color": "#f9e7b8",
        "sub_color": "#d2c39d", "body_color": "#e9dfc6", "accent_color": "#e6b450",
        "decor": "double_line",
    },
    "Classic Credits": {
        "align": "center", "font_family": "Trebuchet MS", "title_scale": 96, "sub_scale": 96,
        "body_scale": 104, "letter_spacing": 2, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#000000", "bg_gradient": False, "title_color": "#f5f5f5",
        "sub_color": "#b5b5b5", "body_color": "#e2e2e2", "accent_color": "#888888",
        "decor": "none",
    },
    "Arcade / Retro": {
        "align": "center", "font_family": "Consolas", "title_scale": 105, "sub_scale": 95,
        "body_scale": 95, "letter_spacing": 2, "offset_x_pct": 0, "offset_y_pct": 0,
        "bg_color": "#0b1018", "bg_gradient": True, "title_color": "#7ee2a8",
        "sub_color": "#9bb7d4", "body_color": "#d3e6dc", "accent_color": "#3fb950",
        "decor": "brackets",
    },
}


def default_card_style(role: str = "intro") -> dict[str, Any]:
    base = {
        "align": "center",
        "font_family": "Segoe UI",
        "title_scale": 100,
        "sub_scale": 100,
        "body_scale": 100,
        "letter_spacing": 1,
        "offset_x_pct": 0,
        "offset_y_pct": 0,
        "bg_color": "#0b0d12",
        "bg_gradient": True,
        "title_color": "#f0f4fc",
        "sub_color": "#acb8ce",
        "body_color": "#d6deec",
        "accent_color": "#7289da",
        "decor": "bar",
        "bg_image": "",
        "bg_dim_pct": 68,
        "bg_blur": 8,
        "hold_sec": 0.0,
        "kicker": "",
    }
    if role == "year":
        base.update({
            "font_family": "Cambria",
            "title_scale": 145,
            "letter_spacing": 10,
            "accent_color": "#e6b450",
            "title_color": "#f9e7b8",
            "sub_color": "#d2c39d",
            "decor": "double_line",
            "kicker": "CHAPTER",
        })
    elif role == "norec":
        base.update({"accent_color": "#f0ad4e"})
    elif role == "outro":
        base.update({"decor": "thin_line"})
    return base


def effective_card_style(slide: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    accent = str(slide.get("accent") or "section").lower()
    role = accent if accent in ("intro", "outro", "year", "norec") else "section"
    style = default_card_style(role)
    # Apply background default from global bg_style unless explicitly customized
    g_bg_hex = "#000000" if settings.get("bg_style") == "black" else ("#0f141e" if settings.get("bg_style") == "midnight" else "#0b0d12")
    style["bg_color"] = g_bg_hex
    key_map = {
        "intro": "intro_style",
        "outro": "outro_style",
        "year": "year_style",
        "section": "section_style",
        "norec": "section_style",
    }
    saved = settings.get(key_map.get(role, "section_style"))
    if isinstance(saved, dict):
        style.update({k: v for k, v in saved.items() if v is not None})
    per_slide = slide.get("style")
    if isinstance(per_slide, dict):
        style.update({k: v for k, v in per_slide.items() if v is not None})
    return style


def default_settings(world_name: str = "Main_world") -> dict[str, Any]:
    return {
        "grid_size": 4,
        "grid_hold_sec": 6.5,
        "solo_hold_sec": 4.2,
        "card_hold_sec": 3.5,
        "fade_sec": 0.8,
        "gap_black_sec": 0.25,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "show_date_author": True,
        "show_caption": True,
        "show_comments": True,
        "show_slide_counter": False,
        "norec_mode": "minimal",
        "norec_label": "No recording",
        "group_norec_section": False,
        "norec_section_title": "Moments Only Saved in Discord",
        "norec_section_subtitle": "Days without replay recordings — preserved by server screenshots",
        "rec_section_title": "Server Scrapbook",
        "rec_section_subtitle": "Highlights & memories from Discord",
        "intro_enabled": True,
        "intro_title": f"{world_name} — Server Scrapbook",
        "intro_subtitle": "Memories & Screenshots from Discord",
        "intro_style": default_card_style("intro"),
        "outro_enabled": True,
        "outro_title": "Thanks for Playing",
        "outro_lines": "",
        "outro_style": default_card_style("outro"),
        "year_style": default_card_style("year"),
        "section_style": default_card_style("section"),
        "credits_header": "",
        "aspect_mode": "smart",
        "bg_style": "cinema",
        "frame_style": "subtle",
        "frame_color": "",
        "frame_thickness": 2,
        "song_path": "",
        "song_start_sec": 0.0,
        "songs": [],
        "song_crossfade_sec": 2.5,
        "fit_to_song": False,
        "normalize_audio": True,
        "use_slide_cache": True,
    }


def picks_path(world_dir: str) -> str:
    return os.path.join(dt_mod.discord_dir(world_dir), "credits_picks.json")


def load_picks(world_dir: str, *, world_name: str = "") -> dict[str, Any]:
    """Load saved End Credits picks & settings from ``<world>/discord/credits_picks.json``."""
    wname = world_name or os.path.basename(dt_mod.resolve_world_dir(world_dir)) or "Main_world"
    base = default_settings(wname)
    p = picks_path(world_dir)
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                doc = json.load(fh)
            if isinstance(doc, dict):
                saved_s = doc.get("settings")
                if isinstance(saved_s, dict):
                    base.update(saved_s)
                items = [x for x in (doc.get("items") or []) if isinstance(x, dict)]
                return {"version": 1, "settings": base, "items": items}
        except (OSError, ValueError):
            pass
    return {"version": 1, "settings": base, "items": []}


def save_picks(world_dir: str, items: list[dict[str, Any]], settings: dict[str, Any] | None = None) -> str:
    """Persist Discord Timeline Picker & End Credits picks atomically (with rolling backup)."""
    wdir = dt_mod.resolve_world_dir(world_dir)
    cur = load_picks(wdir)
    merged_settings = dict(cur["settings"])
    if isinstance(settings, dict):
        merged_settings.update(settings)
    new_items = list(items or [])
    p = picks_path(wdir)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    # Keep a safety backup whenever a populated list is shrunk or cleared so progress is never lost
    old_items = list(cur.get("items") or [])
    if os.path.isfile(p) and len(old_items) >= 3 and len(new_items) < len(old_items):
        try:
            shutil.copy2(p, p + ".backup.json")
        except OSError:
            pass
    out = {
        "version": 1,
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "settings": merged_settings,
        "items": new_items,
    }
    part = p + ".part"
    with open(part, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    os.replace(part, p)
    return p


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


_AUDIO_DUR_CACHE: dict[str, float] = {}


def probe_audio_duration(path: str) -> float:
    """Return audio duration in seconds (0.0 if unreadable), cached by path+mtime."""
    if not path or not os.path.isfile(path):
        return 0.0
    try:
        key = f"{os.path.normcase(os.path.abspath(path))}|{int(os.path.getmtime(path))}"
    except OSError:
        key = path
    if key in _AUDIO_DUR_CACHE:
        return _AUDIO_DUR_CACHE[key]
    ffp = _find_ffprobe()
    if not ffp:
        return 0.0
    try:
        res = subprocess.run(
            [ffp, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=15, creationflags=_WIN_NO_WINDOW,
        )
        val = float((res.stdout or "").strip())
        dur = val if val > 0 else 0.0
        _AUDIO_DUR_CACHE[key] = dur
        return dur
    except Exception:
        return 0.0


def effective_song_chain(settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Return normalized list of playable chained songs (backward-compatible with single ``song_path``)."""
    raw_list = list(settings.get("songs") or [])
    if not raw_list:
        sp = str(settings.get("song_path") or "").strip()
        if sp:
            raw_list = [{
                "path": sp,
                "title": os.path.splitext(os.path.basename(sp))[0],
                "start_sec": float(settings.get("song_start_sec") or 0.0),
                "duration_sec": 0.0,
            }]
    out: list[dict[str, Any]] = []
    for entry in raw_list:
        if not isinstance(entry, dict):
            continue
        p = str(entry.get("path") or "").strip()
        if not p or not os.path.isfile(p):
            continue
        st = max(0.0, float(entry.get("start_sec") or 0.0))
        req_dur = max(0.0, float(entry.get("duration_sec") or 0.0))
        full_dur = probe_audio_duration(p)
        avail = max(0.0, full_dur - st) if full_dur > 0 else req_dur
        play_dur = min(avail, req_dur) if (req_dur > 0 and avail > 0) else (req_dur or avail)
        out.append({
            "path": p,
            "title": str(entry.get("title") or os.path.splitext(os.path.basename(p))[0]).strip(),
            "start_sec": st,
            "duration_sec": req_dur,
            "play_sec": round(play_dur, 2),
        })
    return out


def song_chain_timeline(settings: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
    """Compute timeline ``(start_sec, end_sec)`` spans for each chained song + total music length."""
    chain = effective_song_chain(settings)
    if not chain:
        return [], 0.0
    xfade = max(0.0, min(8.0, float(settings.get("song_crossfade_sec", 2.5))))
    cursor = 0.0
    spans: list[dict[str, Any]] = []
    for idx, tr in enumerate(chain):
        dur = max(1.0, float(tr.get("play_sec") or 0.0))
        ov = min(xfade, dur * 0.35, spans[-1]["play_sec"] * 0.35) if (idx > 0 and spans) else 0.0
        st_t = max(0.0, cursor - ov)
        en_t = st_t + dur
        spans.append({**tr, "timeline_start": round(st_t, 2), "timeline_end": round(en_t, 2), "overlap_in": round(ov, 2)})
        cursor = en_t
    return spans, round(cursor, 2)


def extract_video_poster(video_path: str, start_sec: float = 0.0, world_dir: str = "") -> str:
    """Extract & cache a crisp JPEG poster frame for a Discord video clip so Studio previews are instant."""
    if not video_path or not os.path.isfile(video_path):
        return ""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        return ""
    try:
        st = os.stat(video_path)
        h = hashlib.blake2b(digest_size=10)
        h.update(f"{os.path.normcase(os.path.abspath(video_path))}|{st.st_size}|{int(st.st_mtime)}|{float(start_sec):.2f}".encode("utf-8"))
        cdir = os.path.join(slide_cache_dir(world_dir), "posters") if world_dir else tempfile.gettempdir()
        os.makedirs(cdir, exist_ok=True)
        out_jpg = os.path.join(cdir, f"poster_{h.hexdigest()}.jpg")
        if os.path.isfile(out_jpg) and os.path.getsize(out_jpg) > 512:
            return out_jpg
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
             "-ss", f"{max(0.0, float(start_sec)):.2f}", "-i", video_path,
             "-frames:v", "1", "-q:v", "3", out_jpg],
            capture_output=True, timeout=12, creationflags=_WIN_NO_WINDOW,
        )
        return out_jpg if (os.path.isfile(out_jpg) and os.path.getsize(out_jpg) > 512) else ""
    except Exception:
        return ""


def build_preview_audio_wav(
    settings: dict[str, Any],
    start_sec: float,
    duration_sec: float,
    out_wav: str,
) -> bool:
    """Render a tiny temporary WAV slice of the chained song playlist starting at *start_sec*
    for instant Live Audio + Slide Playback Preview inside End Credits Studio."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        return False
    song_spans, music_tot = song_chain_timeline(settings)
    if not song_spans or music_tot <= 0.5 or start_sec >= music_tot - 0.3:
        return False
    dur = min(max(1.0, float(duration_sec)), max(1.0, music_tot - float(start_sec)))
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for tr in song_spans:
        cmd.extend(["-ss", f"{float(tr['start_sec']):.3f}"])
        if float(tr.get("duration_sec") or 0.0) > 0:
            cmd.extend(["-t", f"{float(tr['duration_sec']):.3f}"])
        cmd.extend(["-i", tr["path"]])
    fc: list[str] = []
    for idx_a, _tr in enumerate(song_spans):
        fc.append(f"[{idx_a}:a]aformat=sample_rates=44100:channel_layouts=stereo[s{idx_a}]")
    cur_l = "s0"
    for idx_a in range(1, len(song_spans)):
        ov = float(song_spans[idx_a].get("overlap_in") or 0.0)
        nxt = f"s{idx_a}"
        out_l = f"m{idx_a}"
        if ov >= 0.15:
            fc.append(f"[{cur_l}][{nxt}]acrossfade=d={ov:.3f}:c1=tri:c2=tri[{out_l}]")
        else:
            fc.append(f"[{cur_l}][{nxt}]concat=n=2:v=0:a=1[{out_l}]")
        cur_l = out_l
    fc.append(f"[{cur_l}]atrim=start={max(0.0, float(start_sec)):.3f}:duration={dur:.3f},asetpts=PTS-STARTPTS[aout]")
    cmd.extend([
        "-filter_complex", ";".join(fc),
        "-map", "[aout]",
        "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2",
        out_wav,
    ])
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=25, creationflags=_WIN_NO_WINDOW)
        return r.returncode == 0 and os.path.isfile(out_wav) and os.path.getsize(out_wav) > 1024
    except Exception:
        return False


def refresh_picks_recording_status(world_dir: str, items: list[dict[str, Any]], data) -> int:
    """Sync each picked image's ``has_rec`` flag against real loaded server recordings.
    Returns the number of items whose ``has_rec`` status changed."""
    if data is None or not items:
        return 0
    ctx = dt_mod._server_timeline_context(data)
    day_cov = ctx["day_coverage"]
    day_recs = ctx["day_recordings"]
    all_recs = ctx["all_recordings"]
    changed = 0
    for it in items:
        if str(it.get("kind") or "image") != "image":
            continue
        ts = int(it.get("ts_ms") or 0)
        day = str(it.get("day") or "").strip()
        if not day and ts:
            day = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
        if not day:
            continue
        cov = day_cov.get(day) or {"flashback": 0, "replaymod": 0, "gap": True}
        has_rec = not bool(cov.get("gap"))
        if not has_rec and ts:
            if dt_mod._find_best_recording_for_ts(ts, day, all_recs, day_recs):
                has_rec = True
        if bool(it.get("has_rec")) != has_rec:
            it["has_rec"] = has_rec
            changed += 1
    return changed


def resolve_item_image_path(world_dir: str, item: dict[str, Any]) -> str:
    """Resolve an item's ``abs_path`` or ``file`` (relative to ``<world>/discord/``) to an existing file."""
    for key in ("abs_path", "path"):
        p = str(item.get(key) or "").strip()
        if p and os.path.isfile(p):
            return p
    rel = str(item.get("file") or "").strip()
    if rel:
        if os.path.isfile(rel):
            return rel
        cand = os.path.join(dt_mod.discord_dir(world_dir), rel.replace("/", os.sep))
        if os.path.isfile(cand):
            return cand
    return ""


def build_auto_picks(
    world_dir: str,
    data=None,
    *,
    mode: str = "norec_highlights",
    max_items: int = 48,
    include_gifs: bool = False,
) -> list[dict[str, Any]]:
    """Auto-select a clean starter list of Discord screenshots from ``<world>/discord/messages.json``.

    Modes:
      - ``norec_highlights``: Prioritise missing-recording screenshots (non-GIF) + top `#block-and-highlights`.
      - ``norec_only``: Only screenshots from days without playable recordings.
      - ``block_highlights``: Curated `#block-and-highlights` screenshots chronologically.
      - ``all_curated``: All non-GIF screenshots spread chronologically across the server history.
    """
    doc = dt_mod.load_store(world_dir)
    ctx = dt_mod._server_timeline_context(data)
    day_cov = ctx["day_coverage"]
    day_recs = ctx["day_recordings"]
    all_recs = ctx["all_recordings"]
    ddir = dt_mod.discord_dir(world_dir)

    candidates: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for msg in (doc.get("messages") or []):
        atts = msg.get("attachments") or []
        if not atts:
            continue
        ts = int(msg.get("ts_ms") or 0)
        day = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if ts else ""
        ch = str(msg.get("channel") or "discord").strip().lstrip("#")
        cov = day_cov.get(day) or {"flashback": 0, "replaymod": 0, "gap": True}
        has_rec = (not bool(cov.get("gap")))
        best_rec = dt_mod._find_best_recording_for_ts(ts, day, all_recs, day_recs) if ts else None
        if best_rec:
            has_rec = True
        cat, _tags = dt_mod.classify_message(msg, [])
        content = str(msg.get("content") or "").strip()
        author = str(msg.get("author") or "Discord").strip()
        for a in atts:
            if not isinstance(a, dict) or a.get("kind") != "image":
                continue
            rel = str(a.get("file") or "").strip()
            if not rel:
                continue
            if not include_gifs and rel.lower().endswith(".gif"):
                continue
            if rel in seen_files:
                continue
            abs_p = os.path.join(ddir, rel.replace("/", os.sep))
            if not os.path.isfile(abs_p):
                continue
            seen_files.add(rel)
            if mode == "norec_only" and has_rec:
                continue
            if mode == "block_highlights" and ch.lower() != "block-and-highlights":
                continue
            if mode in ("norec_highlights", "all_curated") and cat == "meme_gif":
                continue
            score = 0.0
            if not has_rec:
                score += 6.0 if mode == "norec_highlights" else 2.0
            if ch.lower() == "block-and-highlights":
                score += 4.0
            if content and len(content) >= 6:
                score += 3.0
            if cat == "highlight":
                score += 2.0
            candidates.append({
                "id": rel,
                "kind": "image",
                "file": rel,
                "abs_path": abs_p,
                "msg_id": str(msg.get("id") or ""),
                "day": day,
                "ts_ms": ts,
                "author": author,
                "channel": ch,
                "caption": content[:140],
                "has_rec": has_rec,
                "layout": "solo" if (not has_rec and len(content) >= 18 and ch.lower() == "block-and-highlights") else "grid",
                "_score": score,
            })

    if not candidates:
        return []

    limit = max(1, int(max_items or 48))
    if len(candidates) > limit:
        if mode == "norec_highlights":
            candidates.sort(key=lambda x: (-x["_score"], x["ts_ms"]))
            candidates = candidates[:limit]
            candidates.sort(key=lambda x: (x["ts_ms"], x["id"]))
        else:
            # Spread evenly across chronology so the entire timeline is represented
            candidates.sort(key=lambda x: (x["ts_ms"], x["id"]))
            step = len(candidates) / float(limit)
            candidates = [candidates[min(len(candidates) - 1, int(i * step))] for i in range(limit)]
    else:
        candidates.sort(key=lambda x: (x["ts_ms"], x["id"]))

    # Cap auto-solo highlights to ~20% so most images cleanly batch into 4-up grids
    solo_cap = max(2, limit // 5)
    solos = 0
    out: list[dict[str, Any]] = []
    for c in candidates:
        c = {k: v for k, v in c.items() if not k.startswith("_")}
        if c["layout"] == "solo":
            solos += 1
            if solos > solo_cap:
                c["layout"] = "grid"
        out.append(c)
    return out


def insert_year_separators(
    items: list[dict[str, Any]],
    *,
    mode: str = "all_years",
    subtitles: dict[str, str] | None = None,
    titles: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Insert clean Year Separator cards (e.g. ``2025`` & ``2026``) into *items* in chronological order.

    * Strips previous auto-generated year cards (``accent == "year"``) so repeated runs never duplicate.
    * ``mode == "all_years"`` inserts a card before the first shot of every year (e.g. 2025 and 2026).
    * ``mode == "transition_only"`` inserts a divider card only when the year changes (e.g. between 2025 & 2026).
    * Returns ``(new_items, years_inserted)``.
    """
    sub_map = {
        "2025": "Year One · Server Memories",
        "2026": "Year Two · Continuing the Story",
        **(subtitles or {}),
    }
    title_map = dict(titles or {})
    cleaned = [x for x in (items or []) if not (str(x.get("kind") or "") == "card" and str(x.get("accent") or "") == "year")]
    out: list[dict[str, Any]] = []
    seen_years: list[str] = []
    inserted_years: list[str] = []
    last_yr = ""
    for it in cleaned:
        kind = str(it.get("kind") or "image")
        if kind == "image":
            day = str(it.get("day") or "").strip()
            yr = day[:4] if re.match(r"^20\d\d", day) else ""
            if yr and yr != last_yr:
                should_add = (mode == "all_years" and yr not in seen_years) or (
                    mode == "transition_only" and bool(seen_years) and yr not in seen_years
                )
                if should_add:
                    out.append({
                        "id": f"year_sep_{yr}",
                        "kind": "card",
                        "accent": "year",
                        "year": yr,
                        "title": str(title_map.get(yr) or yr).strip() or yr,
                        "subtitle": str(sub_map.get(yr) or f"Year {yr} Highlights").strip(),
                        "comment": "",
                        "show_comment_on_video": True,
                    })
                    inserted_years.append(yr)
                if yr not in seen_years:
                    seen_years.append(yr)
                last_yr = yr
        out.append(it)
    return out, inserted_years


def year_slide_ranges(slides: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """Return ``{year: (first_1based_slide_idx, last_1based_slide_idx)}`` for quick partial exports."""
    ranges: dict[str, tuple[int, int]] = {}
    for sl in (slides or []):
        idx = int(sl.get("index") or 0)
        if idx <= 0:
            continue
        yrs: set[str] = set()
        if sl.get("type") == "card":
            y = str(sl.get("year") or "").strip()
            if not y:
                m = re.search(r"\b(20\d\d)\b", str(sl.get("title") or ""))
                if m:
                    y = m.group(1)
            if y:
                yrs.add(y)
        else:
            for it in (sl.get("items") or []):
                d = str(it.get("day") or "")
                if re.match(r"^20\d\d", d):
                    yrs.add(d[:4])
        for y in yrs:
            if y not in ranges:
                ranges[y] = (idx, idx)
            else:
                ranges[y] = (min(ranges[y][0], idx), max(ranges[y][1], idx))
    return ranges


def _pack_stream_into_slides(stream: list[dict[str, Any]], grid_size: int) -> list[dict[str, Any]]:
    """Pack a flat list of items into ordered slide dicts (``card``, ``solo``, ``custom_batch``, or ``grid``).

    * Items with ``layout == "solo"`` always get their own full-screen slide.
    * Consecutive items sharing a non-empty ``batch_id`` stay locked together on one slide (2–6 images).
    * Remaining ``grid`` items pack automatically into batches of ``grid_size``.
    """
    gs = max(1, min(6, int(grid_size or 4)))
    slides: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []
    custom_buf: list[dict[str, Any]] = []
    custom_bid: str = ""

    def flush_auto() -> None:
        nonlocal buf
        while buf:
            chunk = buf[:gs]
            buf = buf[gs:]
            if len(chunk) == 1:
                slides.append({"type": "solo", "items": chunk})
            else:
                slides.append({"type": "grid", "grid_size": gs, "items": chunk})

    def flush_custom() -> None:
        nonlocal custom_buf, custom_bid
        while custom_buf:
            chunk = custom_buf[:6]
            custom_buf = custom_buf[6:]
            if len(chunk) == 1:
                slides.append({"type": "solo", "items": chunk, "batch_id": custom_bid})
            else:
                slides.append({"type": "grid", "grid_size": len(chunk), "custom_batch": True, "batch_id": custom_bid, "items": chunk})
        custom_bid = ""

    for it in stream:
        kind = str(it.get("kind") or "image").lower()
        if kind == "card":
            flush_custom()
            flush_auto()
            slides.append({
                "type": "card",
                "id": str(it.get("id") or ""),
                "title": str(it.get("title") or it.get("caption") or "").strip(),
                "subtitle": str(it.get("subtitle") or "").strip(),
                "comment": str(it.get("comment") or "").strip(),
                "show_comment_on_video": bool(it.get("show_comment_on_video", True)),
                "lines": str(it.get("lines") or "").strip(),
                "accent": str(it.get("accent") or "").strip(),
                "year": str(it.get("year") or "").strip(),
                "style": dict(it.get("style") or {}) if isinstance(it.get("style"), dict) else {},
            })
            continue
        if kind == "video":
            flush_custom()
            flush_auto()
            slides.append({"type": "video", "items": [it]})
            continue
        layout = str(it.get("layout") or "grid").lower()
        bid = str(it.get("batch_id") or "").strip()
        if layout == "solo":
            flush_custom()
            flush_auto()
            slides.append({"type": "solo", "items": [it]})
        elif bid:
            flush_auto()
            if custom_bid and bid != custom_bid:
                flush_custom()
            custom_bid = bid
            custom_buf.append(it)
            if len(custom_buf) >= 6:
                flush_custom()
        elif gs == 1:
            flush_custom()
            flush_auto()
            slides.append({"type": "solo", "items": [it]})
        else:
            flush_custom()
            buf.append(it)
            if len(buf) >= gs:
                flush_auto()
    flush_custom()
    flush_auto()
    return slides


def plan_slides(items: list[dict[str, Any]], settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Build the full ordered slide sequence (Intro -> [No-Rec Section / Scrapbook] -> Outro)."""
    s = {**default_settings(), **(settings or {})}
    gs = max(1, min(6, int(s.get("grid_size") or 4)))
    slides: list[dict[str, Any]] = []

    intro_t = str(s.get("intro_title") or "").strip()
    intro_sub = str(s.get("intro_subtitle") or "").strip()
    if bool(s.get("intro_enabled", True)) and (intro_t or intro_sub):
        slides.append({
            "type": "card", "id": "__intro__", "title": intro_t, "subtitle": intro_sub,
            "lines": "", "accent": "intro",
        })

    if s.get("group_norec_section"):
        norec_items = [x for x in items if str(x.get("kind") or "image") == "image" and not x.get("has_rec")]
        rec_items = [x for x in items if str(x.get("kind") or "image") == "image" and x.get("has_rec")]
        if norec_items:
            t1 = str(s.get("norec_section_title") or "Moments Only Saved in Discord").strip()
            sub1 = str(s.get("norec_section_subtitle") or "").strip()
            if t1:
                slides.append({"type": "card", "id": "__norec_sec__", "title": t1, "subtitle": sub1, "lines": "", "accent": "norec"})
            slides.extend(_pack_stream_into_slides(norec_items, gs))
        if rec_items:
            t2 = str(s.get("rec_section_title") or "Server Scrapbook").strip()
            sub2 = str(s.get("rec_section_subtitle") or "").strip()
            if t2 and norec_items:
                slides.append({"type": "card", "id": "__rec_sec__", "title": t2, "subtitle": sub2, "lines": "", "accent": "section"})
            slides.extend(_pack_stream_into_slides(rec_items, gs))
    else:
        slides.extend(_pack_stream_into_slides(list(items or []), gs))

    outro_t = str(s.get("outro_title") or "").strip()
    outro_l = str(s.get("outro_lines") or "").strip()
    if bool(s.get("outro_enabled", True)) and (outro_t or outro_l):
        slides.append({
            "type": "card", "id": "__outro__", "title": outro_t, "subtitle": "",
            "lines": outro_l, "accent": "outro",
        })

    # Attach timing per slide
    fade = max(0.1, min(2.5, float(s.get("fade_sec") or 0.8)))
    gap = max(0.0, min(2.0, float(s.get("gap_black_sec") or 0.25)))
    grid_hold = max(0.8, float(s.get("grid_hold_sec") or 6.5))
    solo_hold = max(0.8, float(s.get("solo_hold_sec") or 4.2))
    card_hold = max(0.8, float(s.get("card_hold_sec") or 3.5))
    # Ensure multi-image grids (especially 4-up / 6-up) stay on screen longer than a single solo shot
    if grid_hold <= solo_hold:
        grid_hold = round(solo_hold + 2.0, 2)

    def _base_hold_for_slide(sl: dict[str, Any]) -> float:
        if sl["type"] == "card":
            st_c = effective_card_style(sl, s)
            custom_h = float(st_c.get("hold_sec") or 0.0)
            return max(0.8, custom_h) if custom_h >= 0.8 else card_hold
        if sl["type"] == "video":
            vit = (sl.get("items") or [{}])[0]
            req_d = max(2.0, min(60.0, float(vit.get("clip_duration_sec") or 8.0)))
            return max(0.8, round(req_d - 2.0 * fade, 2))
        if sl["type"] == "solo":
            return solo_hold
        cnt_i = len(sl.get("items") or [])
        if cnt_i <= 2:
            return round((solo_hold + grid_hold) * 0.5, 2)
        if cnt_i >= 5:
            return round(grid_hold * 1.25, 2)
        return grid_hold

    # Optional Auto-Fit to Chained Song duration
    _song_spans, total_music_sec = song_chain_timeline(s)
    hold_scale = 1.0
    if s.get("fit_to_song") and total_music_sec >= 8.0 and slides:
        fixed_overhead = len(slides) * (2.0 * fade + gap)
        avail_hold = max(len(slides) * 1.0, total_music_sec - fixed_overhead)
        w_sum = sum(_base_hold_for_slide(sl) for sl in slides) or 1.0
        hold_scale = avail_hold / w_sum

    total_slides = len(slides)
    cursor_t = 0.0
    for idx, sl in enumerate(slides):
        hold = max(0.8, round(_base_hold_for_slide(sl) * hold_scale, 2))
        sl["index"] = idx + 1
        sl["total"] = total_slides
        sl["fade_sec"] = fade
        sl["hold_sec"] = hold
        sl["gap_sec"] = gap if idx < total_slides - 1 else 0.0
        sl["duration_sec"] = round(fade + hold + fade + sl["gap_sec"], 3)
        sl["start_sec"] = round(cursor_t, 3)
        cursor_t += sl["duration_sec"]
        sl["end_sec"] = round(cursor_t, 3)

    return slides


def estimate_summary(items: list[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
    """Return a concise breakdown of slides, batch counts, no-rec counts, music chain, and total duration."""
    slides = plan_slides(items, settings)
    total_sec = sum(float(sl["duration_sec"]) for sl in slides)
    song_spans, music_sec = song_chain_timeline(settings)
    img_items = [x for x in (items or []) if str(x.get("kind") or "image") == "image"]
    vid_items = [x for x in (items or []) if str(x.get("kind") or "") == "video"]
    norec_n = sum(1 for x in (img_items + vid_items) if not x.get("has_rec"))
    solo_slides = sum(1 for sl in slides if sl["type"] == "solo")
    video_slides = sum(1 for sl in slides if sl["type"] == "video")
    grid_slides = sum(1 for sl in slides if sl["type"] == "grid")
    card_slides = sum(1 for sl in slides if sl["type"] == "card")
    return {
        "image_count": len(img_items),
        "video_count": len(vid_items),
        "norec_count": norec_n,
        "slide_count": len(slides),
        "grid_slides": grid_slides,
        "solo_slides": solo_slides,
        "video_slides": video_slides,
        "card_slides": card_slides,
        "total_sec": round(total_sec, 1),
        "music_sec": round(music_sec, 1),
        "song_spans": song_spans,
        "slides": slides,
    }


def _bg_rgb(bg_style: str) -> tuple[int, int, int]:
    if bg_style == "black":
        return (0, 0, 0)
    if bg_style == "midnight":
        return (15, 20, 30)
    return (11, 13, 18)


_WIN_FONT_FILES: dict[str, tuple[str, str, str]] = {
    # family: (regular, bold, italic)
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf"),
    "Bahnschrift": ("bahnschrift.ttf", "bahnschrift.ttf", "bahnschrift.ttf"),
    "Cambria": ("cambria.ttc", "cambriab.ttf", "cambriai.ttf"),
    "Trebuchet MS": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf"),
    "Calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf"),
    "Consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf"),
    "Impact": ("impact.ttf", "impact.ttf", "impact.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf"),
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf"),
}


def _hex_to_rgb(hex_str: str, fallback: tuple[int, int, int] = (240, 244, 252)) -> tuple[int, int, int]:
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return fallback


def _load_pil_font(size: int, bold: bool = False, italic: bool = False, family: str = "Segoe UI"):
    from PIL import ImageFont
    cands: list[str] = []
    if os.name == "nt":
        fdir = r"C:\Windows\Fonts"
        fam = _WIN_FONT_FILES.get(str(family or "Segoe UI").strip())
        if fam:
            idx = 2 if italic else (1 if bold else 0)
            cands.append(os.path.join(fdir, fam[idx]))
            cands.append(os.path.join(fdir, fam[0]))
        if italic:
            cands.extend([os.path.join(fdir, "segoeuii.ttf"), os.path.join(fdir, "ariali.ttf"), os.path.join(fdir, "segoeui.ttf")])
        elif bold:
            cands.extend([os.path.join(fdir, "segoeuib.ttf"), os.path.join(fdir, "arialbd.ttf"), os.path.join(fdir, "segoeui.ttf")])
        else:
            cands.extend([os.path.join(fdir, "segoeui.ttf"), os.path.join(fdir, "arial.ttf")])
    else:
        if italic:
            cands = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf"]
        elif bold:
            cands = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
        else:
            cands = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
    for fp in cands:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _measure_tracked(draw, text: str, font, tracking: float = 0.0) -> tuple[int, int]:
    if not text:
        return (0, 0)
    if tracking <= 0.1:
        bb = draw.textbbox((0, 0), text, font=font)
        return (bb[2] - bb[0], bb[3] - bb[1])
    total_w = 0.0
    max_h = 0
    for i, ch in enumerate(text):
        bb = draw.textbbox((0, 0), ch, font=font)
        adv = max(bb[2] - bb[0], int(draw.textlength(ch, font=font)))
        total_w += adv + (tracking if i < len(text) - 1 else 0.0)
        max_h = max(max_h, bb[3] - bb[1])
    return (int(round(total_w)), max_h)


def _draw_tracked(draw, x: int, y: int, text: str, font, fill, tracking: float = 0.0, shadow: bool = False) -> None:
    if not text:
        return
    if tracking <= 0.1:
        if shadow:
            draw.text((x + 2, y + 2), text, fill=(0, 0, 0), font=font)
        draw.text((x, y), text, fill=fill, font=font)
        return
    cx = float(x)
    for ch in text:
        if shadow:
            draw.text((int(round(cx)) + 2, y + 2), ch, fill=(0, 0, 0), font=font)
        draw.text((int(round(cx)), y), ch, fill=fill, font=font)
        cx += float(draw.textlength(ch, font=font)) + tracking


def _wrap_text(draw, text: str, font, max_width: int, max_lines: int = 2, tracking: float = 0.0) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return []
    words = clean.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip() if cur else w
        tw, _th = _measure_tracked(draw, trial, font, tracking=tracking)
        if tw <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    elif cur and len(lines) == max_lines and words:
        last = lines[-1]
        while len(last) > 4:
            tw, _th = _measure_tracked(draw, last + "…", font, tracking=tracking)
            if tw <= max_width:
                break
            last = last[:-1].rstrip()
        lines[-1] = last + "…"
    return lines


def _draw_framed_photo(
    canvas,
    draw,
    fitted,
    cx: int,
    cy: int,
    ox: int,
    oy: int,
    rx1: int,
    ry1: int,
    img_rect: tuple[int, int, int, int],
    *,
    frame_style: str,
    frame_color: str,
    frame_thickness: int,
    used_mode: str,
    item_scale: int,
    sc: float,
) -> tuple[int, int, int, int]:
    """Composite *fitted* onto *canvas* with the chosen frame style and return ``actual_rect``."""
    from PIL import Image, ImageDraw, ImageFilter

    fst = str(frame_style or "subtle").lower()
    thick = max(1, int(round(max(1, min(8, int(frame_thickness or 2))) * sc)))
    custom_col = _hex_to_rgb(frame_color, (0, 0, 0)) if str(frame_color or "").strip() else None

    ax0, ay0, ax1, ay1 = cx + ox, cy + oy, cx + rx1, cy + ry1
    pw, ph = max(1, ax1 - ax0), max(1, ay1 - ay0)

    def _paste_shadow(rect: tuple[int, int, int, int], radius: int = 0, blur: float = 10.0, alpha: int = 125) -> None:
        pad = max(6, int(round(blur * 2.2)))
        sw = (rect[2] - rect[0]) + pad * 2
        sh = (rect[3] - rect[1]) + pad * 2
        sh_im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        sh_dr = ImageDraw.Draw(sh_im)
        box = [pad, pad + max(2, int(round(4 * sc))), pad + (rect[2] - rect[0]), pad + (rect[3] - rect[1]) + max(2, int(round(4 * sc)))]
        if radius > 0:
            sh_dr.rounded_rectangle(box, radius=radius, fill=(0, 0, 0, alpha))
        else:
            sh_dr.rectangle(box, fill=(0, 0, 0, alpha))
        sh_im = sh_im.filter(ImageFilter.GaussianBlur(radius=max(1.0, blur * sc)))
        px0 = rect[0] - pad
        py0 = rect[1] - pad
        canvas.paste(sh_im, (px0, py0), sh_im)

    # Subtle dark matte slot behind small/fitted images for subtle/gallery/glow styles
    if fst in ("subtle", "glow") and (used_mode != "fill" or item_scale < 100):
        draw.rectangle(img_rect, fill=(16, 19, 27), outline=(34, 41, 56), width=1)

    if fst == "none":
        canvas.paste(fitted, (ax0, ay0))
        return (ax0, ay0, ax1, ay1)

    if fst == "rounded":
        rad = max(6, int(round(16 * sc)))
        _paste_shadow((ax0, ay0, ax1, ay1), radius=rad, blur=9.0, alpha=130)
        # Anti-aliased 2x rounded mask
        mask_2x = Image.new("L", (pw * 2, ph * 2), 0)
        ImageDraw.Draw(mask_2x).rounded_rectangle([0, 0, pw * 2 - 1, ph * 2 - 1], radius=rad * 2, fill=255)
        mask = mask_2x.resize((pw, ph), Image.Resampling.LANCZOS)
        canvas.paste(fitted, (ax0, ay0), mask)
        col = custom_col or (76, 88, 114)
        draw.rounded_rectangle([ax0, ay0, ax1, ay1], radius=rad, outline=col, width=thick)
        return (ax0, ay0, ax1, ay1)

    if fst == "glow":
        _paste_shadow((ax0, ay0, ax1, ay1), radius=0, blur=14.0, alpha=165)
        canvas.paste(fitted, (ax0, ay0))
        col = custom_col or (96, 112, 144)
        draw.rectangle([ax0, ay0, ax1, ay1], outline=col, width=max(1, int(round(1.2 * sc))))
        return (ax0, ay0, ax1, ay1)

    if fst == "polaroid":
        pad_s = max(5, int(round(12 * sc)))
        pad_b = max(12, int(round(28 * sc)))
        # Shrink photo slightly inside ax0..ay1 so the white polaroid border stays inside the slot
        inner_w = max(24, pw - 2 * pad_s)
        inner_h = max(24, ph - pad_s - pad_b)
        pic = fitted.resize((inner_w, inner_h), Image.Resampling.LANCZOS)
        _paste_shadow((ax0, ay0, ax1, ay1), radius=max(2, int(round(3 * sc))), blur=10.0, alpha=145)
        paper_col = custom_col or (242, 238, 229)
        draw.rounded_rectangle([ax0, ay0, ax1, ay1], radius=max(2, int(round(3 * sc))), fill=paper_col, outline=(210, 204, 192), width=1)
        px, py = ax0 + pad_s, ay0 + pad_s
        canvas.paste(pic, (px, py))
        draw.rectangle([px, py, px + inner_w, py + inner_h], outline=(185, 179, 168), width=1)
        return (px, py, px + inner_w, py + inner_h)

    if fst == "gallery":
        pad_m = max(6, int(round(14 * sc)))
        inner_w = max(24, pw - 2 * pad_m)
        inner_h = max(24, ph - 2 * pad_m)
        pic = fitted.resize((inner_w, inner_h), Image.Resampling.LANCZOS)
        outer_col = custom_col or (175, 186, 206)
        inner_col = (outer_col[0] // 2 + 40, outer_col[1] // 2 + 40, outer_col[2] // 2 + 40)
        draw.rectangle([ax0, ay0, ax1, ay1], fill=(20, 24, 34), outline=outer_col, width=thick)
        px, py = ax0 + pad_m, ay0 + pad_m
        canvas.paste(pic, (px, py))
        draw.rectangle([px - 1, py - 1, px + inner_w + 1, py + inner_h + 1], outline=inner_col, width=max(1, int(round(1.2 * sc))))
        return (px, py, px + inner_w, py + inner_h)

    if fst == "cinema":
        bar_h = max(8, int(round(18 * sc)))
        inner_h = max(24, ph - 2 * bar_h)
        pic = fitted.resize((pw, inner_h), Image.Resampling.LANCZOS)
        strip_col = (18, 20, 26)
        border_col = custom_col or (90, 102, 126)
        draw.rectangle([ax0, ay0, ax1, ay1], fill=strip_col, outline=border_col, width=max(1, thick // 2))
        canvas.paste(pic, (ax0, ay0 + bar_h))
        # Subtle cinema sprocket holes along top and bottom rails
        hole_w = max(5, int(round(10 * sc)))
        hole_h = max(4, int(round(8 * sc)))
        step_x = max(14, int(round(26 * sc)))
        top_hy = ay0 + (bar_h - hole_h) // 2
        bot_hy = ay1 - bar_h + (bar_h - hole_h) // 2
        for hx in range(ax0 + int(round(10 * sc)), ax1 - hole_w - int(round(6 * sc)), step_x):
            draw.rounded_rectangle([hx, top_hy, hx + hole_w, top_hy + hole_h], radius=max(1, int(round(2 * sc))), fill=(44, 50, 64))
            draw.rounded_rectangle([hx, bot_hy, hx + hole_w, bot_hy + hole_h], radius=max(1, int(round(2 * sc))), fill=(44, 50, 64))
        return (ax0, ay0 + bar_h, ax1, ay0 + bar_h + inner_h)

    if fst == "gold":
        _paste_shadow((ax0, ay0, ax1, ay1), radius=0, blur=8.0, alpha=110)
        canvas.paste(fitted, (ax0, ay0))
        gold_col = custom_col or (218, 178, 96)
        gold_dim = (max(0, gold_col[0] - 65), max(0, gold_col[1] - 55), max(0, gold_col[2] - 40))
        draw.rectangle([ax0, ay0, ax1, ay1], outline=gold_col, width=thick)
        ins = max(3, int(round(6 * sc))) + thick
        if (ax1 - ax0) > ins * 3 and (ay1 - ay0) > ins * 3:
            draw.rectangle([ax0 + ins, ay0 + ins, ax1 - ins, ay1 - ins], outline=gold_dim, width=1)
        return (ax0, ay0, ax1, ay1)

    if fst == "brackets":
        canvas.paste(fitted, (ax0, ay0))
        col = custom_col or (136, 162, 224)
        blen = max(12, int(round(min(pw, ph) * 0.14)))
        lw = max(2, thick)
        # 4 corner L-brackets
        draw.line([ax0, ay0, ax0 + blen, ay0], fill=col, width=lw)
        draw.line([ax0, ay0, ax0, ay0 + blen], fill=col, width=lw)
        draw.line([ax1 - blen, ay0, ax1, ay0], fill=col, width=lw)
        draw.line([ax1, ay0, ax1, ay0 + blen], fill=col, width=lw)
        draw.line([ax0, ay1, ax0 + blen, ay1], fill=col, width=lw)
        draw.line([ax0, ay1 - blen, ax0, ay1], fill=col, width=lw)
        draw.line([ax1 - blen, ay1, ax1, ay1], fill=col, width=lw)
        draw.line([ax1, ay1 - blen, ax1, ay1], fill=col, width=lw)
        return (ax0, ay0, ax1, ay1)

    # Default: subtle thin border
    canvas.paste(fitted, (ax0, ay0))
    col = custom_col or (52, 62, 82)
    draw.rectangle([ax0, ay0, ax1, ay1], outline=col, width=thick)
    return (ax0, ay0, ax1, ay1)


def _fit_or_fill_image(src_img, target_w: int, target_h: int, aspect_mode: str, *, scale_pct: int = 100, ui_scale: float = 1.0):
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(src_img)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    if img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (14, 17, 24))
        bg.paste(img, mask=img.split()[-1])
        img = bg

    sw, sh = img.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGB", (target_w, target_h), (22, 26, 36)), (0, 0, target_w, target_h), "fit"

    sp = max(0.35, min(1.0, float(scale_pct or 100) / 100.0))
    box_w = max(24, int(round(target_w * sp)))
    box_h = max(24, int(round(target_h * sp)))
    ar = sw / float(sh)

    eff_mode = str(aspect_mode or "smart").lower()
    is_small = (sw < 540 or sh < 340)
    is_non_wide = (ar < 1.32 or ar > 2.35)
    if eff_mode == "smart":
        if is_small:
            eff_mode = "native"
        elif is_non_wide:
            eff_mode = "fit"
        else:
            eff_mode = "fill"

    if eff_mode == "fill":
        scale = max(box_w / sw, box_h / sh)
        nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
        resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
        left = max(0, (nw - box_w) // 2)
        top = max(0, (nh - box_h) // 2)
        cropped = resized.crop((left, top, left + box_w, top + box_h))
        ox = (target_w - box_w) // 2
        oy = (target_h - box_h) // 2
        return cropped, (ox, oy, ox + box_w, oy + box_h), "fill"

    fit_scale = min(box_w / sw, box_h / sh)
    if eff_mode == "native":
        # Keep tiny tooltips & small crops crisp without blowing them up huge or stretching
        max_up = max(0.25, 1.55 * ui_scale * sp)
        scale = min(fit_scale, max_up)
    else:
        scale = fit_scale

    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    # Use crisp Lanczos (or Bicubic) — never stretches aspect ratio
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    ox = (target_w - nw) // 2
    oy = (target_h - nh) // 2
    return resized, (ox, oy, ox + nw, oy + nh), eff_mode


def compose_slide_image(
    slide: dict[str, Any],
    settings: dict[str, Any],
    world_dir: str,
    *,
    width: int | None = None,
    height: int | None = None,
):
    """Compose a single crisp End-Credits slide as a ``PIL.Image.Image`` (RGB)."""
    from PIL import Image, ImageDraw

    s = {**default_settings(), **(settings or {})}
    W = int(width or s.get("width") or 1920)
    H = int(height or s.get("height") or 1080)
    sc = H / 1080.0
    bg_col = _bg_rgb(str(s.get("bg_style") or "cinema"))

    canvas = Image.new("RGB", (W, H), bg_col)
    draw = ImageDraw.Draw(canvas)

    # Optional subtle top credits header / slide counter
    hdr_txt = str(s.get("credits_header") or "").strip()
    show_cnt = bool(s.get("show_slide_counter"))
    top_pad = int(round(36 * sc))
    if hdr_txt or show_cnt:
        f_hdr = _load_pil_font(max(12, int(round(20 * sc))), bold=False)
        if hdr_txt:
            draw.text((int(round(48 * sc)), int(round(18 * sc))), hdr_txt, fill=(138, 150, 174), font=f_hdr)
        if show_cnt and slide.get("total"):
            cnt_s = f"{slide.get('index', 1)} / {slide.get('total', 1)}"
            bb = draw.textbbox((0, 0), cnt_s, font=f_hdr)
            draw.text((W - int(round(48 * sc)) - (bb[2] - bb[0]), int(round(18 * sc))), cnt_s, fill=(120, 132, 156), font=f_hdr)
        top_pad = int(round(56 * sc))

    stype = slide.get("type") or "grid"

    # 1. Title / Section / Year / Outro Credits Card (fully hand-customizable!)
    if stype == "card":
        from PIL import ImageFilter

        cst = effective_card_style(slide, s)
        card_bg = _hex_to_rgb(str(cst.get("bg_color") or ""), bg_col)
        canvas = Image.new("RGB", (W, H), card_bg)

        # Optional custom background image with blur & dim overlay
        bg_img_path = str(cst.get("bg_image") or "").strip()
        if bg_img_path and not os.path.isfile(bg_img_path):
            cand_bg = os.path.join(dt_mod.discord_dir(world_dir), bg_img_path.replace("/", os.sep))
            if os.path.isfile(cand_bg):
                bg_img_path = cand_bg
        has_bg_img = False
        if bg_img_path and os.path.isfile(bg_img_path):
            try:
                with Image.open(bg_img_path) as bim:
                    bim.seek(0)
                    fitted_bg, _r, _m = _fit_or_fill_image(bim, W, H, "fill", scale_pct=100, ui_scale=sc)
                blur_r = max(0.0, min(28.0, float(cst.get("bg_blur") or 0))) * sc
                if blur_r >= 0.4:
                    fitted_bg = fitted_bg.filter(ImageFilter.GaussianBlur(radius=blur_r))
                dim_alpha = max(0.0, min(0.96, float(cst.get("bg_dim_pct", 68)) / 100.0))
                dim_layer = Image.new("RGB", (W, H), card_bg)
                canvas = Image.blend(fitted_bg, dim_layer, dim_alpha)
                has_bg_img = True
            except Exception:
                pass

        # Optional silky-smooth cinema vignette & subtle ambient center glow (upscaled from tiny buffer = zero banding!)
        if bool(cst.get("bg_gradient", True)):
            acc_rgb = _hex_to_rgb(str(cst.get("accent_color") or "#7289da"), (114, 137, 218))
            gw, gh = 160, 90
            ov_s = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
            px_s = ov_s.load()
            glow_peak = 26.0 if has_bg_img else 34.0
            vig_peak = 105.0 if has_bg_img else 90.0
            for yy in range(gh):
                ny = (yy / float(gh - 1)) * 2.0 - 1.0
                for xx in range(gw):
                    nx = (xx / float(gw - 1)) * 2.0 - 1.0
                    d2 = nx * nx * 0.72 + ny * ny * 1.15
                    if d2 < 1.0:
                        g_a = int(round(glow_peak * ((1.0 - d2) ** 1.8)))
                        px_s[xx, yy] = (acc_rgb[0], acc_rgb[1], acc_rgb[2], g_a)
                    else:
                        v_a = int(round(min(vig_peak, vig_peak * ((d2 - 1.0) / 0.85) ** 1.3)))
                        px_s[xx, yy] = (0, 0, 0, v_a)
            ov = ov_s.resize((W, H), Image.Resampling.BICUBIC)
            canvas = Image.alpha_composite(canvas.convert("RGBA"), ov).convert("RGB")

        draw = ImageDraw.Draw(canvas)

        # Re-draw optional top header / slide counter over custom card background
        if hdr_txt or show_cnt:
            f_hdr = _load_pil_font(max(12, int(round(20 * sc))), bold=False)
            if hdr_txt:
                draw.text((int(round(48 * sc)), int(round(18 * sc))), hdr_txt, fill=(138, 150, 174), font=f_hdr)
            if show_cnt and slide.get("total"):
                cnt_s = f"{slide.get('index', 1)} / {slide.get('total', 1)}"
                bb = draw.textbbox((0, 0), cnt_s, font=f_hdr)
                draw.text((W - int(round(48 * sc)) - (bb[2] - bb[0]), int(round(18 * sc))), cnt_s, fill=(120, 132, 156), font=f_hdr)

        title = str(slide.get("title") or "").strip()
        subtitle = str(slide.get("subtitle") or "").strip()
        kicker = str(cst.get("kicker") or "").strip()
        show_comm = bool(s.get("show_comments", True)) and bool(slide.get("show_comment_on_video", True))
        comment_raw = str(slide.get("comment") or "").strip() if show_comm else ""
        lines_raw = str(slide.get("lines") or "").strip()
        accent = str(slide.get("accent") or "")

        fam = str(cst.get("font_family") or "Segoe UI")
        align = str(cst.get("align") or "center").lower()
        decor = str(cst.get("decor") or "bar").lower()
        t_scale = max(0.5, min(2.2, float(cst.get("title_scale", 100)) / 100.0))
        sub_scale = max(0.5, min(1.8, float(cst.get("sub_scale", 100)) / 100.0))
        body_scale = max(0.5, min(1.8, float(cst.get("body_scale", 100)) / 100.0))
        tracking = max(0.0, min(24.0, float(cst.get("letter_spacing", 1)))) * sc
        off_x = int(round((float(cst.get("offset_x_pct", 0)) / 100.0) * W))
        off_y = int(round((float(cst.get("offset_y_pct", 0)) / 100.0) * H))

        accent_col = _hex_to_rgb(str(cst.get("accent_color") or ""), (240, 173, 78) if accent == "norec" else (114, 137, 218))
        title_col = _hex_to_rgb(str(cst.get("title_color") or ""), (240, 244, 252))
        sub_col = _hex_to_rgb(str(cst.get("sub_color") or ""), (172, 184, 206))
        body_col = _hex_to_rgb(str(cst.get("body_color") or ""), (214, 222, 236))

        # Full-canvas frame / bracket / top-bottom bar decorations
        pad_f = int(round(56 * sc))
        lw_f = max(1, int(round(2.5 * sc)))
        if decor == "frame":
            draw.rectangle([pad_f, pad_f, W - pad_f, H - pad_f], outline=accent_col, width=lw_f)
            inner_f = pad_f + int(round(10 * sc))
            draw.rectangle([inner_f, inner_f, W - inner_f, H - inner_f], outline=(accent_col[0] // 2, accent_col[1] // 2, accent_col[2] // 2), width=1)
        elif decor == "brackets":
            blen = int(round(64 * sc))
            # Top-left
            draw.line([pad_f, pad_f, pad_f + blen, pad_f], fill=accent_col, width=lw_f)
            draw.line([pad_f, pad_f, pad_f, pad_f + blen], fill=accent_col, width=lw_f)
            # Top-right
            draw.line([W - pad_f - blen, pad_f, W - pad_f, pad_f], fill=accent_col, width=lw_f)
            draw.line([W - pad_f, pad_f, W - pad_f, pad_f + blen], fill=accent_col, width=lw_f)
            # Bottom-left
            draw.line([pad_f, H - pad_f, pad_f + blen, H - pad_f], fill=accent_col, width=lw_f)
            draw.line([pad_f, H - pad_f - blen, pad_f, H - pad_f], fill=accent_col, width=lw_f)
            # Bottom-right
            draw.line([W - pad_f - blen, H - pad_f, W - pad_f, H - pad_f], fill=accent_col, width=lw_f)
            draw.line([W - pad_f, H - pad_f - blen, W - pad_f, H - pad_f], fill=accent_col, width=lw_f)
        elif decor == "top_bar":
            bh_f = max(4, int(round(8 * sc)))
            draw.rectangle([0, 0, W, bh_f], fill=accent_col)
            draw.rectangle([0, H - bh_f, W, H], fill=accent_col)

        t_px = max(22, int(round(64 * sc * t_scale)))
        sub_px = max(14, int(round(28 * sc * sub_scale)))
        body_px = max(13, int(round(26 * sc * body_scale)))
        kick_px = max(11, int(round(18 * sc * sub_scale)))

        f_title = _load_pil_font(t_px, bold=True, family=fam)
        f_sub = _load_pil_font(sub_px, bold=False, family=fam)
        f_comm = _load_pil_font(max(14, int(round(25 * sc * sub_scale))), italic=True, family=fam)
        f_line = _load_pil_font(body_px, bold=False, family=fam)
        f_kick = _load_pil_font(kick_px, bold=True, family=fam)

        max_tw = int(W * (0.76 if align in ("left", "right", "bottom_left") else 0.82))
        title_lines = _wrap_text(draw, title, f_title, max_tw, max_lines=3, tracking=tracking) if title else []
        sub_lines = _wrap_text(draw, subtitle, f_sub, int(W * 0.74), max_lines=3) if subtitle else []
        comm_lines: list[str] = []
        if comment_raw:
            for para in comment_raw.splitlines():
                para = para.strip()
                if para:
                    comm_lines.extend(_wrap_text(draw, para, f_comm, int(W * 0.72), max_lines=4))
            comm_lines = comm_lines[:5]
        body_lines = [ln.strip() for ln in lines_raw.splitlines() if ln.strip()][:16] if lines_raw else []

        t_step = int(round(t_px * 1.24))
        sub_step = int(round(sub_px * 1.42))
        comm_step = int(round(max(14, int(round(25 * sc * sub_scale))) * 1.42))
        body_step = int(round(body_px * 1.44))

        block_h = 0
        if accent == "norec":
            block_h += int(round(50 * sc))
        if kicker:
            block_h += int(round(kick_px * 1.8))
        block_h += len(title_lines) * t_step
        if title_lines and decor in ("bar", "thin_line", "double_line") and (sub_lines or comm_lines or body_lines or accent == "year"):
            block_h += int(round(32 * sc))
        block_h += len(sub_lines) * sub_step
        if comm_lines:
            block_h += int(round(16 * sc)) + len(comm_lines) * comm_step
        if body_lines:
            block_h += int(round(18 * sc)) + len(body_lines) * body_step

        margin_side = int(round(120 * sc))
        if align == "bottom_left":
            y = H - block_h - int(round(110 * sc)) + off_y
        else:
            y = (H - block_h) // 2 + off_y
        y = max(int(round(40 * sc)), min(H - int(round(60 * sc)), y))

        def _line_x(line_w: int) -> int:
            if align in ("left", "bottom_left"):
                return margin_side + off_x
            if align == "right":
                return W - margin_side - line_w + off_x
            return (W - line_w) // 2 + off_x

        if accent == "norec":
            pill_txt = str(s.get("norec_label") or "NO RECORDING").strip() or "NO RECORDING"
            f_pill = _load_pil_font(max(13, int(round(20 * sc))), bold=True, family=fam)
            bb = draw.textbbox((0, 0), pill_txt, font=f_pill)
            pw, ph = (bb[2] - bb[0]) + int(round(30 * sc)), (bb[3] - bb[1]) + int(round(14 * sc))
            px = _line_x(pw)
            draw.rounded_rectangle([px, y, px + pw, y + ph], radius=int(round(14 * sc)),
                                   fill=(72, 48, 16), outline=accent_col, width=max(1, int(round(2 * sc))))
            draw.text((px + int(round(15 * sc)) - bb[0], y + (ph - (bb[3] - bb[1])) // 2 - bb[1]),
                      pill_txt, fill=(255, 214, 130), font=f_pill)
            y += ph + int(round(22 * sc))

        if kicker:
            k_up = kicker.upper()
            k_track = max(tracking * 0.6, 3.5 * sc)
            kw, _kh = _measure_tracked(draw, k_up, f_kick, tracking=k_track)
            _draw_tracked(draw, _line_x(kw), y, k_up, f_kick, accent_col, tracking=k_track, shadow=has_bg_img)
            y += int(round(kick_px * 1.8))

        for tl in title_lines:
            tw, _th = _measure_tracked(draw, tl, f_title, tracking=tracking)
            _draw_tracked(draw, _line_x(tw), y, tl, f_title, title_col, tracking=tracking, shadow=has_bg_img)
            y += t_step

        if title_lines and decor in ("bar", "thin_line", "double_line") and (sub_lines or comm_lines or body_lines or accent == "year"):
            ly = y + int(round(8 * sc))
            if decor == "bar":
                rw = int(round(160 * sc))
                rx0 = _line_x(rw)
                draw.rectangle([rx0, ly, rx0 + rw, ly + max(2, int(round(4 * sc)))], fill=accent_col)
            elif decor == "thin_line":
                rw = int(round(min(W * 0.56, 620 * sc)))
                rx0 = _line_x(rw)
                draw.rectangle([rx0, ly, rx0 + rw, ly + max(1, int(round(2 * sc)))], fill=accent_col)
            elif decor == "double_line":
                rw = int(round(min(W * 0.44, 480 * sc)))
                rx0 = _line_x(rw)
                draw.rectangle([rx0, ly, rx0 + rw, ly + max(1, int(round(2 * sc)))], fill=accent_col)
                rw2 = int(rw * 0.55)
                rx2 = _line_x(rw2)
                draw.rectangle([rx2, ly + int(round(7 * sc)), rx2 + rw2, ly + int(round(8.5 * sc))], fill=(accent_col[0] // 2, accent_col[1] // 2, accent_col[2] // 2))
            y += int(round(32 * sc))

        for sln in sub_lines:
            sw_t, _sh_t = _measure_tracked(draw, sln, f_sub)
            _draw_tracked(draw, _line_x(sw_t), y, sln, f_sub, sub_col, shadow=has_bg_img)
            y += sub_step

        if comm_lines:
            y += int(round(12 * sc))
            for cl in comm_lines:
                cw_t, _ch_t = _measure_tracked(draw, cl, f_comm)
                _draw_tracked(draw, _line_x(cw_t), y, cl, f_comm, (242, 214, 152), shadow=has_bg_img)
                y += comm_step

        if body_lines:
            y += int(round(14 * sc))
            for bl in body_lines:
                bw_t, _bh_t = _measure_tracked(draw, bl, f_line)
                _draw_tracked(draw, _line_x(bw_t), y, bl, f_line, body_col, shadow=has_bg_img)
                y += body_step

        return canvas

    # 2. Image Slide (Solo / 2-up / 4-up / 6-up)
    items = list(slide.get("items") or [])
    n = len(items)
    if n <= 1:
        cols, rows = 1, 1
    elif n == 2:
        cols, rows = 2, 1
    elif n <= 4:
        cols, rows = 2, 2
    else:
        cols, rows = 3, 2

    show_meta = bool(s.get("show_date_author", True))
    show_cap = bool(s.get("show_caption", True))
    show_comm = bool(s.get("show_comments", True))
    norec_mode = str(s.get("norec_mode") or "badge")
    norec_lbl = str(s.get("norec_label") or "NO RECORDING").strip() or "NO RECORDING"
    aspect_mode = str(s.get("aspect_mode") or "fit")
    global_frame = str(s.get("frame_style") or "subtle").lower()
    frame_color = str(s.get("frame_color") or "").strip()
    frame_thick = int(s.get("frame_thickness") or 2)

    has_any_comm = show_comm and any(
        str(it.get("comment") or "").strip() and bool(it.get("show_comment_on_video", True))
        for it in items
    )

    margin_x = int(round((72 if n == 1 else 44) * sc))
    margin_bottom = int(round((44 if n == 1 else 32) * sc))
    gap_x = int(round(28 * sc))
    gap_y = int(round(24 * sc))

    avail_w = W - 2 * margin_x - gap_x * (cols - 1)
    avail_h = H - top_pad - margin_bottom - gap_y * (rows - 1)
    cell_w = max(80, avail_w // cols)
    cell_h = max(80, avail_h // rows)

    # Reserve clean label strip below each image (expands slightly only when comments are present on this slide)
    if n == 1:
        base_lh = 72 if (show_meta and show_cap) else (44 if (show_meta or show_cap) else 0)
        comm_lh = 56 if has_any_comm else 0
        label_h = int(round((base_lh + comm_lh) * sc))
        f_meta = _load_pil_font(max(14, int(round(23 * sc))), bold=True)
        f_cap = _load_pil_font(max(13, int(round(22 * sc))), bold=False)
        f_comm = _load_pil_font(max(13, int(round(22 * sc))), italic=True)
        f_badge = _load_pil_font(max(12, int(round(18 * sc))), bold=True)
    elif n == 2:
        base_lh = 58 if (show_meta and show_cap) else (34 if (show_meta or show_cap) else 0)
        comm_lh = 44 if has_any_comm else 0
        label_h = int(round((base_lh + comm_lh) * sc))
        f_meta = _load_pil_font(max(12, int(round(19 * sc))), bold=True)
        f_cap = _load_pil_font(max(12, int(round(18 * sc))), bold=False)
        f_comm = _load_pil_font(max(12, int(round(18 * sc))), italic=True)
        f_badge = _load_pil_font(max(11, int(round(16 * sc))), bold=True)
    else:
        base_lh = 48 if (show_meta and show_cap) else (28 if (show_meta or show_cap) else 0)
        comm_lh = 32 if has_any_comm else 0
        label_h = int(round((base_lh + comm_lh) * sc))
        f_meta = _load_pil_font(max(11, int(round(16 * sc))), bold=True)
        f_cap = _load_pil_font(max(11, int(round(15 * sc))), bold=False)
        f_comm = _load_pil_font(max(11, int(round(15 * sc))), italic=True)
        f_badge = _load_pil_font(max(10, int(round(14 * sc))), bold=True)

    img_box_h = max(60, cell_h - label_h)

    for idx, it in enumerate(items):
        r = idx // cols
        c = idx % cols
        # Center incomplete last row cleanly (e.g. 3 images in a 2x2 grid -> center the 3rd!)
        row_items = min(cols, n - r * cols)
        row_total_w = row_items * cell_w + (row_items - 1) * gap_x
        row_x0 = (W - row_total_w) // 2
        cx = row_x0 + c * (cell_w + gap_x)
        cy = top_pad + r * (cell_h + gap_y)

        img_path = resolve_item_image_path(world_dir, it)
        if stype == "video" and img_path:
            img_path = extract_video_poster(img_path, float(it.get("clip_start_sec") or 0.0), world_dir=world_dir)
        img_rect = (cx, cy, cx + cell_w, cy + img_box_h)
        actual_rect = img_rect

        if img_path:
            try:
                item_fit = str(it.get("fit_mode") or "auto").lower()
                eff_aspect = aspect_mode if item_fit in ("", "auto") else item_fit
                item_scale = int(it.get("scale_pct") or 100)
                item_frame = str(it.get("frame_style") or "auto").lower()
                eff_frame = global_frame if item_frame in ("", "auto") else item_frame
                with Image.open(img_path) as im:
                    # Handle animated GIFs cleanly by taking first frame
                    im.seek(0)
                    fitted, (ox, oy, rx1, ry1), used_mode = _fit_or_fill_image(
                        im, cell_w, img_box_h, eff_aspect, scale_pct=item_scale, ui_scale=sc,
                    )
                actual_rect = _draw_framed_photo(
                    canvas, draw, fitted, cx, cy, ox, oy, rx1, ry1, img_rect,
                    frame_style=eff_frame, frame_color=frame_color, frame_thickness=frame_thick,
                    used_mode=used_mode, item_scale=item_scale, sc=sc,
                )
            except Exception:
                draw.rectangle(img_rect, fill=(22, 26, 36), outline=(56, 66, 86), width=1)
        else:
            draw.rectangle(img_rect, fill=(22, 26, 36), outline=(56, 66, 86), width=1)

            if stype == "video":
                # Subtle play pill on top-right of preview thumbnail
                clip_d = float(it.get("clip_duration_sec") or 8.0)
                ptxt = f"▶ VIDEO CLIP · {clip_d:.1f}s"
                f_vp = _load_pil_font(max(10, int(round(16 * sc))), bold=True)
                bb_v = draw.textbbox((0, 0), ptxt, font=f_vp)
                pw_v = (bb_v[2] - bb_v[0]) + int(round(18 * sc))
                ph_v = (bb_v[3] - bb_v[1]) + int(round(10 * sc))
                vx0 = actual_rect[2] - pw_v - int(round(10 * sc))
                vy0 = actual_rect[1] + int(round(10 * sc))
                draw.rounded_rectangle([vx0, vy0, vx0 + pw_v, vy0 + ph_v], radius=max(4, int(round(6 * sc))),
                                       fill=(18, 28, 48), outline=(92, 164, 255), width=max(1, int(round(1.5 * sc))))
                draw.text((vx0 + int(round(9 * sc)) - bb_v[0], vy0 + (ph_v - (bb_v[3] - bb_v[1])) // 2 - bb_v[1]),
                          ptxt, fill=(224, 238, 255), font=f_vp)

        # Optional NO RECORDING indicator (multiple simple/minimal styles + amber pill)
        is_norec = not bool(it.get("has_rec", True))
        if is_norec and norec_mode in ("badge", "minimal", "dot", "caption_only"):
            lbl_draw = norec_lbl
            bx = actual_rect[0] + int(round(10 * sc))
            by = actual_rect[1] + int(round(10 * sc))
            if norec_mode == "badge":
                bb = draw.textbbox((0, 0), lbl_draw, font=f_badge)
                bw = (bb[2] - bb[0]) + int(round(18 * sc))
                bh = (bb[3] - bb[1]) + int(round(10 * sc))
                draw.rounded_rectangle(
                    [bx, by, bx + bw, by + bh],
                    radius=max(4, int(round(6 * sc))),
                    fill=(42, 28, 10),
                    outline=(240, 173, 78),
                    width=max(1, int(round(1.5 * sc))),
                )
                draw.text((bx + int(round(9 * sc)) - bb[0], by + (bh - (bb[3] - bb[1])) // 2 - bb[1]),
                          lbl_draw, fill=(255, 214, 130), font=f_badge)
            elif norec_mode == "minimal":
                # Ultra-clean shadow text directly in the corner — no box, no heavy border
                f_min = _load_pil_font(max(10, int(round((17 if n == 1 else (15 if n == 2 else 13)) * sc))), bold=False)
                bb = draw.textbbox((0, 0), lbl_draw, font=f_min)
                tx, ty_b = bx + int(round(2 * sc)) - bb[0], by + int(round(1 * sc)) - bb[1]
                draw.text((tx + 1, ty_b + 1), lbl_draw, fill=(0, 0, 0), font=f_min)
                draw.text((tx, ty_b), lbl_draw, fill=(232, 236, 244), font=f_min)
            elif norec_mode == "dot":
                # Minimal small amber dot + clean white text on a subtle dark translucent-look strip
                f_min = _load_pil_font(max(10, int(round((17 if n == 1 else (15 if n == 2 else 13)) * sc))), bold=False)
                bb = draw.textbbox((0, 0), lbl_draw, font=f_min)
                dot_r = max(3, int(round(4 * sc)))
                pw = (bb[2] - bb[0]) + dot_r * 2 + int(round(22 * sc))
                ph = (bb[3] - bb[1]) + int(round(10 * sc))
                draw.rounded_rectangle([bx, by, bx + pw, by + ph], radius=max(4, int(round(5 * sc))), fill=(14, 17, 24))
                dy_c = by + ph // 2
                dx_c = bx + int(round(9 * sc)) + dot_r
                draw.ellipse([dx_c - dot_r, dy_c - dot_r, dx_c + dot_r, dy_c + dot_r], fill=(240, 173, 78))
                draw.text((dx_c + dot_r + int(round(7 * sc)) - bb[0], by + (ph - (bb[3] - bb[1])) // 2 - bb[1]),
                          lbl_draw, fill=(224, 230, 240), font=f_min)
            elif norec_mode == "caption_only":
                # Compact subtle dark charcoal stamp with soft muted text
                f_min = _load_pil_font(max(9, int(round((15 if n == 1 else (14 if n == 2 else 12)) * sc))), bold=False)
                bb = draw.textbbox((0, 0), lbl_draw, font=f_min)
                bw = (bb[2] - bb[0]) + int(round(14 * sc))
                bh = (bb[3] - bb[1]) + int(round(8 * sc))
                draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=max(3, int(round(4 * sc))), fill=(16, 20, 28))
                draw.text((bx + int(round(7 * sc)) - bb[0], by + (bh - (bb[3] - bb[1])) // 2 - bb[1]),
                          lbl_draw, fill=(186, 198, 218), font=f_min)

        # Clean bottom metadata & caption strip
        if label_h > 0:
            ty = cy + img_box_h + int(round(6 * sc))
            day = str(it.get("day") or "").strip()
            author = str(it.get("author") or "").strip()
            caption = str(it.get("caption") or "").strip()

            if show_meta:
                meta_parts = [p for p in (day, author) if p]
                meta_str = " · ".join(meta_parts)
                if is_norec and norec_mode == "tag":
                    meta_str = f"{meta_str} · {norec_lbl}" if meta_str else norec_lbl
                if meta_str:
                    meta_lines = _wrap_text(draw, meta_str, f_meta, cell_w - int(round(8 * sc)), max_lines=1)
                    if meta_lines:
                        col = (240, 198, 120) if (is_norec and norec_mode == "tag") else (196, 206, 224)
                        if n == 1:
                            bb = draw.textbbox((0, 0), meta_lines[0], font=f_meta)
                            mx = cx + max(0, (cell_w - (bb[2] - bb[0])) // 2)
                        else:
                            mx = cx + int(round(4 * sc))
                        draw.text((mx, ty), meta_lines[0], fill=col, font=f_meta)
                        ty += int(round((28 if n == 1 else (24 if n == 2 else 20)) * sc))

            if show_cap and caption:
                cap_lines = _wrap_text(draw, caption, f_cap, cell_w - int(round(8 * sc)), max_lines=1)
                if cap_lines:
                    if n == 1:
                        bb = draw.textbbox((0, 0), cap_lines[0], font=f_cap)
                        kx = cx + max(0, (cell_w - (bb[2] - bb[0])) // 2)
                    else:
                        kx = cx + int(round(4 * sc))
                    draw.text((kx, ty), cap_lines[0], fill=(154, 166, 188), font=f_cap)
                    ty += int(round((26 if n == 1 else (22 if n == 2 else 19)) * sc))

            comment = str(it.get("comment") or "").strip() if (show_comm and bool(it.get("show_comment_on_video", True))) else ""
            if comment:
                max_cl = 2 if n <= 2 else 1
                c_lines = _wrap_text(draw, comment, f_comm, cell_w - int(round(8 * sc)), max_lines=max_cl)
                step_c = int(round((26 if n == 1 else (21 if n == 2 else 18)) * sc))
                for cl in c_lines:
                    if n == 1:
                        bb = draw.textbbox((0, 0), cl, font=f_comm)
                        kx = cx + max(0, (cell_w - (bb[2] - bb[0])) // 2)
                    else:
                        kx = cx + int(round(4 * sc))
                    draw.text((kx, ty), cl, fill=(242, 214, 152), font=f_comm)
                    ty += step_c

    return canvas


def _run_ffmpeg_cancelable(cmd: list[str], *, label: str = "ffmpeg") -> None:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_WIN_NO_WINDOW,
    )
    try:
        while proc.poll() is None:
            if prog_mod.is_cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise prog_mod.CancelledError("End Credits render cancelled.")
            try:
                proc.wait(timeout=0.15)
            except subprocess.TimeoutExpired:
                pass
        stderr = (proc.stderr.read() if proc.stderr else "") or ""
        if proc.returncode != 0:
            tail = "\n".join(stderr.strip().splitlines()[-12:])
            raise RuntimeError(f"{label} failed (exit {proc.returncode}): {tail}")
    finally:
        if proc.stderr:
            try:
                proc.stderr.close()
            except Exception:
                pass


def slide_cache_dir(world_dir: str) -> str:
    return os.path.join(dt_mod.discord_dir(world_dir), "_credits_slide_cache")


def clear_slide_cache(world_dir: str) -> int:
    """Remove cached rendered slide segments and return the count deleted."""
    cdir = slide_cache_dir(world_dir)
    if not os.path.isdir(cdir):
        return 0
    removed = 0
    for fn in os.listdir(cdir):
        if fn.endswith(".mp4"):
            try:
                os.remove(os.path.join(cdir, fn))
                removed += 1
            except OSError:
                pass
    return removed


def render_credits_montage(
    world_dir: str,
    items: list[dict[str, Any]],
    settings: dict[str, Any],
    out_mp4: str,
    *,
    slide_range: tuple[int, int] | None = None,
    audio_mode: str = "timeline_slice",
    use_cache: bool | None = None,
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Render the custom End-Credits Screenshot Montage MP4 (pure phase-in/phase-out, no effects).

    * ``slide_range=(start_1based, end_1based)`` exports ONLY that subset of slides (e.g. a single
      tweaked image, Intro/Outro only, or 2025/2026 only) with exact timestamp-synced audio!
    * ``use_cache=True`` caches each slide's encoded H.264 segment keyed by its exact composed
      pixels + timing, so tweaking 1 image and re-rendering the full video only re-encodes that
      1 changed slide and rebuilds the full MP4 in seconds!
    """
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg was not found on PATH or bundled tools.")
    try:
        import PIL  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Pillow (PIL) is required to composite End Credits slides.") from exc

    s = {**default_settings(), **(settings or {})}
    all_slides = plan_slides(items, s)
    if not all_slides:
        raise RuntimeError("No slides to render — pick at least one screenshot or add a title card first.")

    if slide_range is not None:
        r_lo = max(1, min(len(all_slides), int(slide_range[0])))
        r_hi = max(r_lo, min(len(all_slides), int(slide_range[1])))
        slides = all_slides[r_lo - 1 : r_hi]
        is_partial = (r_lo > 1 or r_hi < len(all_slides))
    else:
        r_lo, r_hi = 1, len(all_slides)
        slides = all_slides
        is_partial = False

    W = int(s.get("width") or 1920)
    H = int(s.get("height") or 1080)
    fps = int(s.get("fps") or 30)
    total_slides = len(slides)
    slice_start_sec = float(slides[0]["start_sec"]) if slides else 0.0
    total_sec = sum(float(sl["duration_sec"]) for sl in slides)

    caching = bool(s.get("use_slide_cache", True)) if use_cache is None else bool(use_cache)
    cdir = slide_cache_dir(world_dir)
    if caching:
        os.makedirs(cdir, exist_ok=True)

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)

    part_tag = f" [Slides {r_lo}–{r_hi} of {len(all_slides)}]" if is_partial else ""
    if say:
        say(f"Preparing {total_slides} End Credits slide(s){part_tag} ({total_sec:.1f}s @ {W}x{H} {fps}fps)…")
    prog_mod.report(0, total_slides + 2, f"Compositing {total_slides} slide(s){part_tag}…")

    cache_hits = 0
    encoded_new = 0

    with tempfile.TemporaryDirectory(prefix="mcsm_credits_") as tmp:
        seg_paths: list[str] = []
        for idx, sl in enumerate(slides, 1):
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("End Credits render cancelled.")

            fade = float(sl["fade_sec"])
            hold = float(sl["hold_sec"])
            gap = float(sl["gap_sec"])
            vis_dur = fade + hold + fade
            seg_dur = vis_dur + gap
            fade_out_start = max(0.05, fade + hold)
            if sl.get("type") == "card":
                cst = effective_card_style(sl, s)
                bg_hex = str(cst.get("bg_color") or "#0b0d12").strip()
                if not re.match(r"^#[0-9a-fA-F]{6}$", bg_hex):
                    bg_hex = "#0b0d12"
            else:
                bg_hex = "#000000" if s.get("bg_style") == "black" else ("#0f141e" if s.get("bg_style") == "midnight" else "#0b0d12")

            # Live Discord Video Clip Slide (renders real moving video + matching caption/badge overlay!)
            if sl.get("type") == "video":
                vit = (sl.get("items") or [{}])[0]
                v_path = resolve_item_image_path(world_dir, vit)
                v_start = max(0.0, float(vit.get("clip_start_sec") or 0.0))
                if v_path and os.path.isfile(v_path):
                    vst = os.stat(v_path)
                    # Build RGBA overlay with background + bottom labels + NO RECORDING badge, cutting transparent hole for the live video!
                    ov_im = compose_slide_image(sl, s, world_dir, width=W, height=H).convert("RGBA")
                    sc_v = H / 1080.0
                    show_meta_v = bool(s.get("show_date_author", True))
                    show_cap_v = bool(s.get("show_caption", True))
                    show_comm_v = bool(s.get("show_comments", True)) and bool(str(vit.get("comment") or "").strip()) and bool(vit.get("show_comment_on_video", True))
                    top_p = int(round((56 if (str(s.get("credits_header") or "").strip() or s.get("show_slide_counter")) else 36) * sc_v))
                    mx_v = int(round(72 * sc_v))
                    mb_v = int(round(44 * sc_v))
                    base_lh = 72 if (show_meta_v and show_cap_v) else (44 if (show_meta_v or show_cap_v) else 0)
                    lh_v = int(round((base_lh + (56 if show_comm_v else 0)) * sc_v))
                    box_w = ((W - 2 * mx_v) // 2) * 2
                    box_h = (max(60, H - top_p - mb_v - lh_v) // 2) * 2
                    # Punch out the video slot cleanly on the overlay so the live video shows through while labels remain crisp
                    from PIL import ImageDraw as _ID
                    _ID.Draw(ov_im).rectangle([mx_v, top_p, mx_v + box_w, top_p + box_h], fill=(0, 0, 0, 0))
                    # Re-draw crisp subtle border around the live video window
                    _ID.Draw(ov_im).rectangle([mx_v, top_p, mx_v + box_w, top_p + box_h], outline=(62, 74, 98, 255), width=max(1, int(round(2 * sc_v))))

                    hv = hashlib.blake2b(digest_size=12)
                    hv.update(f"vid2|{os.path.normcase(os.path.abspath(v_path))}|{vst.st_size}|{int(vst.st_mtime)}|{v_start:.2f}|{seg_dur:.3f}|{W}x{H}|{fps}|{bg_hex}".encode("utf-8"))
                    hv.update(ov_im.tobytes())
                    seg_key = hv.hexdigest()
                    cached_seg = os.path.join(cdir, f"seg_{seg_key}.mp4")

                    if caching and os.path.isfile(cached_seg) and os.path.getsize(cached_seg) > 1024:
                        seg_paths.append(cached_seg)
                        cache_hits += 1
                        prog_mod.report(idx, total_slides + 2, f"Cached video slide {idx}/{total_slides} ({cache_hits} reused)…")
                        continue

                    prog_mod.report(idx - 1, total_slides + 2, f"Rendering Discord video slide {idx}/{total_slides}…")
                    ov_png = os.path.join(tmp, f"vov_{idx:04d}.png")
                    ov_im.save(ov_png, format="PNG")
                    seg_target = cached_seg if caching else os.path.join(tmp, f"seg_{idx:04d}.mp4")
                    seg_part = seg_target + ".part.mp4" if caching else seg_target
                    fc_v = (
                        f"color=c={bg_hex}:s={W}x{H}:r={fps}:d={seg_dur:.3f}[bg];"
                        f"[0:v]fps={fps},scale={box_w}:{box_h}:force_original_aspect_ratio=decrease,"
                        f"pad={box_w}:{box_h}:(ow-iw)/2:(oh-ih)/2:color={bg_hex},setsar=1[vid];"
                        f"[bg][vid]overlay={mx_v}:{top_p}:eof_action=pass[c1];"
                        f"[c1][1:v]overlay=0:0,format=yuv420p,"
                        f"fade=t=in:st=0:d={fade:.3f}:color={bg_hex},"
                        f"fade=t=out:st={fade_out_start:.3f}:d={fade:.3f}:color={bg_hex}[vout]"
                    )
                    cmd = [
                        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                        "-ss", f"{v_start:.3f}", "-t", f"{vis_dur:.3f}", "-i", v_path,
                        "-loop", "1", "-framerate", str(fps), "-t", f"{seg_dur:.3f}", "-i", ov_png,
                        "-filter_complex", fc_v,
                        "-map", "[vout]",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                        "-pix_fmt", "yuv420p", "-r", str(fps), "-t", f"{seg_dur:.3f}",
                        "-an", seg_part,
                    ]
                    _run_ffmpeg_cancelable(cmd, label=f"Video slide {idx}/{total_slides}")
                    if caching:
                        os.replace(seg_part, cached_seg)
                    seg_paths.append(seg_target)
                    encoded_new += 1
                    continue

            im = compose_slide_image(sl, s, world_dir, width=W, height=H)

            # Deterministic pixel + timing hash so unchanged slides reuse cached H.264 segments instantaneously!
            h = hashlib.blake2b(digest_size=12)
            h.update(f"v2|{W}x{H}|{fps}|{fade:.3f}|{hold:.3f}|{gap:.3f}|{bg_hex}".encode("ascii"))
            h.update(im.tobytes())
            seg_key = h.hexdigest()
            cached_seg = os.path.join(cdir, f"seg_{seg_key}.mp4")

            if caching and os.path.isfile(cached_seg) and os.path.getsize(cached_seg) > 1024:
                seg_paths.append(cached_seg)
                cache_hits += 1
                prog_mod.report(idx, total_slides + 2, f"Cached slide {idx}/{total_slides} ({cache_hits} reused)…")
                continue

            prog_mod.report(idx - 1, total_slides + 2, f"Rendering slide {idx}/{total_slides} ({sl['type']})…")
            png_path = os.path.join(tmp, f"slide_{idx:04d}.png")
            im.save(png_path, format="PNG", compress_level=1)

            seg_target = cached_seg if caching else os.path.join(tmp, f"seg_{idx:04d}.mp4")
            seg_part = seg_target + ".part.mp4" if caching else seg_target
            vf = (
                f"format=yuv420p,"
                f"fade=t=in:st=0:d={fade:.3f}:color={bg_hex},"
                f"fade=t=out:st={fade_out_start:.3f}:d={fade:.3f}:color={bg_hex}"
            )
            cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-loop", "1", "-framerate", str(fps), "-t", f"{seg_dur:.3f}",
                "-i", png_path,
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                "-pix_fmt", "yuv420p", "-r", str(fps),
                "-an",
                seg_part,
            ]
            _run_ffmpeg_cancelable(cmd, label=f"Slide {idx}/{total_slides}")
            if caching:
                os.replace(seg_part, cached_seg)
            seg_paths.append(seg_target)
            encoded_new += 1
            if say and (encoded_new == 1 or idx == total_slides or encoded_new % 5 == 0):
                say(f"  Rendered slide {idx}/{total_slides} ({sl['type']}, {seg_dur:.1f}s)")

        if prog_mod.is_cancelled():
            raise prog_mod.CancelledError("End Credits render cancelled.")
        prog_mod.report(total_slides, total_slides + 2, f"Joining {total_slides} slides ({cache_hits} cached, {encoded_new} encoded)…")

        concat_txt = os.path.join(tmp, "concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as fh:
            for sp in seg_paths:
                esc = sp.replace("\\", "/").replace("'", "'\\''")
                fh.write(f"file '{esc}'\n")

        song_spans, music_tot = song_chain_timeline(s)
        want_audio = bool(song_spans) and (audio_mode != "none")
        aud_seek = slice_start_sec if (is_partial and audio_mode == "timeline_slice") else 0.0
        if want_audio and music_tot > 0 and aud_seek >= (music_tot - 0.35):
            want_audio = False

        out_part = out_abs + ".part.mp4"
        if want_audio:
            prog_mod.report(total_slides + 1, total_slides + 2, f"Mixing {len(song_spans)} chained song(s) & finishing MP4…")
            cmd_fin = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_txt,
            ]
            for tr in song_spans:
                cmd_fin.extend(["-ss", f"{float(tr['start_sec']):.3f}"])
                if float(tr.get("duration_sec") or 0.0) > 0:
                    cmd_fin.extend(["-t", f"{float(tr['duration_sec']):.3f}"])
                cmd_fin.extend(["-i", tr["path"]])

            fc_parts: list[str] = []
            for idx_a, tr in enumerate(song_spans):
                in_i = idx_a + 1
                fc_parts.append(f"[{in_i}:a]aformat=sample_rates=48000:channel_layouts=stereo[s{idx_a}]")
            cur_lbl = "s0"
            for idx_a in range(1, len(song_spans)):
                ov = float(song_spans[idx_a].get("overlap_in") or 0.0)
                nxt = f"s{idx_a}"
                out_l = f"m{idx_a}"
                if ov >= 0.15:
                    fc_parts.append(f"[{cur_lbl}][{nxt}]acrossfade=d={ov:.3f}:c1=tri:c2=tri[{out_l}]")
                else:
                    fc_parts.append(f"[{cur_lbl}][{nxt}]concat=n=2:v=0:a=1[{out_l}]")
                cur_lbl = out_l

            aud_dur = min(total_sec, max(0.5, music_tot - aud_seek)) if music_tot > 0 else total_sec
            post_f: list[str] = [f"atrim=start={aud_seek:.3f}:duration={aud_dur:.3f}", "asetpts=PTS-STARTPTS"]
            if s.get("normalize_audio", True) and aud_dur >= 2.5:
                post_f.append("loudnorm=I=-14:TP=-1.5:LRA=11")
            fi_d = min(0.8, max(0.15, aud_dur * 0.12))
            fo_d = min(2.5, max(0.25, aud_dur * 0.18))
            post_f.append(f"afade=t=in:st=0:d={fi_d:.3f}")
            if aud_dur > (fi_d + fo_d + 0.3):
                post_f.append(f"afade=t=out:st={max(0.0, aud_dur - fo_d):.3f}:d={fo_d:.3f}")
            fc_parts.append(f"[{cur_lbl}]{','.join(post_f)}[aout]")

            cmd_fin.extend([
                "-filter_complex", ";".join(fc_parts),
                "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "320k",
                "-shortest",
                "-movflags", "+faststart",
                out_part,
            ])
        else:
            prog_mod.report(total_slides + 1, total_slides + 2, "Writing final MP4…")
            cmd_fin = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_txt,
                "-c:v", "copy",
                "-movflags", "+faststart",
                out_part,
            ]

        _run_ffmpeg_cancelable(cmd_fin, label="Finalizing End Credits MP4")
        os.replace(out_part, out_abs)

    prog_mod.report(total_slides + 2, total_slides + 2, "Done!")
    size_mb = os.path.getsize(out_abs) / (1024 * 1024) if os.path.isfile(out_abs) else 0.0
    if say:
        say(
            f"Rendered End Credits{part_tag}: {out_abs} "
            f"({size_mb:.1f} MB, {total_slides} slides [{cache_hits} cached, {encoded_new} new], {total_sec:.1f}s)"
        )
    return {
        "out_path": out_abs,
        "slides": total_slides,
        "total_slides": len(all_slides),
        "slide_range": (r_lo, r_hi),
        "is_partial": is_partial,
        "cache_hits": cache_hits,
        "encoded_new": encoded_new,
        "duration_sec": round(total_sec, 1),
        "size_mb": round(size_mb, 2),
    }
