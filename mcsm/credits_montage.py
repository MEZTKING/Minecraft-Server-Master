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
        "intro_title": f"{world_name} — Server Scrapbook",
        "intro_subtitle": "Memories & Screenshots from Discord",
        "outro_title": "Thanks for Playing",
        "outro_lines": "",
        "credits_header": "",
        "aspect_mode": "smart",
        "bg_style": "cinema",
        "song_path": "",
        "song_start_sec": 0.0,
        "songs": [],
        "song_crossfade_sec": 2.5,
        "fit_to_song": False,
        "normalize_audio": True,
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
            })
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
    if intro_t or intro_sub:
        slides.append({"type": "card", "title": intro_t, "subtitle": intro_sub, "lines": "", "accent": "intro"})

    if s.get("group_norec_section"):
        norec_items = [x for x in items if str(x.get("kind") or "image") == "image" and not x.get("has_rec")]
        rec_items = [x for x in items if str(x.get("kind") or "image") == "image" and x.get("has_rec")]
        if norec_items:
            t1 = str(s.get("norec_section_title") or "Moments Only Saved in Discord").strip()
            sub1 = str(s.get("norec_section_subtitle") or "").strip()
            if t1:
                slides.append({"type": "card", "title": t1, "subtitle": sub1, "lines": "", "accent": "norec"})
            slides.extend(_pack_stream_into_slides(norec_items, gs))
        if rec_items:
            t2 = str(s.get("rec_section_title") or "Server Scrapbook").strip()
            sub2 = str(s.get("rec_section_subtitle") or "").strip()
            if t2 and norec_items:
                slides.append({"type": "card", "title": t2, "subtitle": sub2, "lines": "", "accent": "section"})
            slides.extend(_pack_stream_into_slides(rec_items, gs))
    else:
        slides.extend(_pack_stream_into_slides(list(items or []), gs))

    outro_t = str(s.get("outro_title") or "").strip()
    outro_l = str(s.get("outro_lines") or "").strip()
    if outro_t or outro_l:
        slides.append({"type": "card", "title": outro_t, "subtitle": "", "lines": outro_l, "accent": "outro"})

    # Attach timing per slide
    fade = max(0.1, min(2.5, float(s.get("fade_sec") or 0.8)))
    gap = max(0.0, min(2.0, float(s.get("gap_black_sec") or 0.25)))
    grid_hold = max(0.8, float(s.get("grid_hold_sec") or 6.5))
    solo_hold = max(0.8, float(s.get("solo_hold_sec") or 4.2))
    card_hold = max(0.8, float(s.get("card_hold_sec") or 3.5))
    # Ensure multi-image grids (especially 4-up / 6-up) stay on screen longer than a single solo shot
    if grid_hold <= solo_hold:
        grid_hold = round(solo_hold + 2.0, 2)

    # Optional Auto-Fit to Chained Song duration
    _song_spans, total_music_sec = song_chain_timeline(s)
    if s.get("fit_to_song") and total_music_sec >= 8.0 and slides:
        fixed_overhead = len(slides) * (2.0 * fade + gap)
        avail_hold = max(len(slides) * 1.0, total_music_sec - fixed_overhead)
        weights = [
            (card_hold if sl["type"] == "card" else (solo_hold if sl["type"] == "solo" else grid_hold))
            for sl in slides
        ]
        w_sum = sum(weights) or 1.0
        scale = avail_hold / w_sum
        grid_hold = max(1.0, round(grid_hold * scale, 2))
        solo_hold = max(1.0, round(solo_hold * scale, 2))
        card_hold = max(1.0, round(card_hold * scale, 2))

    total_slides = len(slides)
    cursor_t = 0.0
    for idx, sl in enumerate(slides):
        if sl["type"] == "card":
            hold = card_hold
        elif sl["type"] == "solo":
            hold = solo_hold
        else:
            cnt_i = len(sl.get("items") or [])
            if cnt_i <= 2:
                hold = round((solo_hold + grid_hold) * 0.5, 2)
            elif cnt_i >= 5:
                hold = round(grid_hold * 1.25, 2)
            else:
                hold = grid_hold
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
    norec_n = sum(1 for x in img_items if not x.get("has_rec"))
    solo_slides = sum(1 for sl in slides if sl["type"] == "solo")
    grid_slides = sum(1 for sl in slides if sl["type"] == "grid")
    card_slides = sum(1 for sl in slides if sl["type"] == "card")
    return {
        "image_count": len(img_items),
        "norec_count": norec_n,
        "slide_count": len(slides),
        "grid_slides": grid_slides,
        "solo_slides": solo_slides,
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


def _load_pil_font(size: int, bold: bool = False, italic: bool = False):
    from PIL import ImageFont
    if os.name == "nt":
        if italic:
            cands = (r"C:\Windows\Fonts\segoeuii.ttf", r"C:\Windows\Fonts\ariali.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        elif bold:
            cands = (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeui.ttf")
        else:
            cands = (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf")
    else:
        if italic:
            cands = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf")
        elif bold:
            cands = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
        else:
            cands = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")
    for fp in cands:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int, max_lines: int = 2) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return []
    words = clean.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip() if cur else w
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    elif cur and len(lines) == max_lines and words:
        # Ellipsize last line if overflowed
        last = lines[-1]
        while len(last) > 4:
            bbox = draw.textbbox((0, 0), last + "…", font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                break
            last = last[:-1].rstrip()
        lines[-1] = last + "…"
    return lines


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

    # 1. Title / Section / Outro Credits Card
    if stype == "card":
        title = str(slide.get("title") or "").strip()
        subtitle = str(slide.get("subtitle") or "").strip()
        show_comm = bool(s.get("show_comments", True)) and bool(slide.get("show_comment_on_video", True))
        comment_raw = str(slide.get("comment") or "").strip() if show_comm else ""
        lines_raw = str(slide.get("lines") or "").strip()
        accent = str(slide.get("accent") or "")
        accent_col = (240, 173, 78) if accent == "norec" else (114, 137, 218)

        f_title = _load_pil_font(max(24, int(round(62 * sc))), bold=True)
        f_sub = _load_pil_font(max(16, int(round(28 * sc))), bold=False)
        f_comm = _load_pil_font(max(15, int(round(26 * sc))), italic=True)
        f_line = _load_pil_font(max(15, int(round(26 * sc))), bold=False)

        title_lines = _wrap_text(draw, title, f_title, int(W * 0.80), max_lines=2) if title else []
        sub_lines = _wrap_text(draw, subtitle, f_sub, int(W * 0.74), max_lines=2) if subtitle else []
        comm_lines: list[str] = []
        if comment_raw:
            for para in comment_raw.splitlines():
                para = para.strip()
                if para:
                    comm_lines.extend(_wrap_text(draw, para, f_comm, int(W * 0.72), max_lines=4))
            comm_lines = comm_lines[:5]
        body_lines = [ln.strip() for ln in lines_raw.splitlines() if ln.strip()][:14] if lines_raw else []

        # Measure vertical stack so it's perfectly centered
        block_h = 0
        if accent == "norec":
            block_h += int(round(48 * sc))
        block_h += len(title_lines) * int(round(76 * sc))
        if title_lines and (sub_lines or comm_lines or body_lines):
            block_h += int(round(28 * sc))
        block_h += len(sub_lines) * int(round(40 * sc))
        if comm_lines:
            block_h += int(round(18 * sc)) + len(comm_lines) * int(round(36 * sc))
        if body_lines:
            block_h += int(round(20 * sc)) + len(body_lines) * int(round(38 * sc))

        y = max(top_pad + int(round(30 * sc)), (H - block_h) // 2)

        if accent == "norec":
            pill_txt = str(s.get("norec_label") or "NO RECORDING").strip() or "NO RECORDING"
            f_pill = _load_pil_font(max(13, int(round(20 * sc))), bold=True)
            bb = draw.textbbox((0, 0), pill_txt, font=f_pill)
            pw, ph = (bb[2] - bb[0]) + int(round(30 * sc)), (bb[3] - bb[1]) + int(round(14 * sc))
            px = (W - pw) // 2
            draw.rounded_rectangle([px, y, px + pw, y + ph], radius=int(round(14 * sc)),
                                   fill=(72, 48, 16), outline=(240, 173, 78), width=max(1, int(round(2 * sc))))
            draw.text((px + int(round(15 * sc)) - bb[0], y + (ph - (bb[3] - bb[1])) // 2 - bb[1]),
                      pill_txt, fill=(255, 214, 130), font=f_pill)
            y += ph + int(round(24 * sc))

        for tl in title_lines:
            bb = draw.textbbox((0, 0), tl, font=f_title)
            draw.text(((W - (bb[2] - bb[0])) // 2, y), tl, fill=(240, 244, 252), font=f_title)
            y += int(round(76 * sc))

        if title_lines and (sub_lines or comm_lines or body_lines):
            line_w = int(round(160 * sc))
            ly = y + int(round(6 * sc))
            draw.rectangle([(W - line_w) // 2, ly, (W + line_w) // 2, ly + max(2, int(round(3 * sc)))], fill=accent_col)
            y += int(round(28 * sc))

        for sln in sub_lines:
            bb = draw.textbbox((0, 0), sln, font=f_sub)
            draw.text(((W - (bb[2] - bb[0])) // 2, y), sln, fill=(172, 184, 206), font=f_sub)
            y += int(round(40 * sc))

        if comm_lines:
            y += int(round(14 * sc))
            for cl in comm_lines:
                bb = draw.textbbox((0, 0), cl, font=f_comm)
                draw.text(((W - (bb[2] - bb[0])) // 2, y), cl, fill=(242, 214, 152), font=f_comm)
                y += int(round(36 * sc))

        if body_lines:
            y += int(round(14 * sc))
            for bl in body_lines:
                bb = draw.textbbox((0, 0), bl, font=f_line)
                draw.text(((W - (bb[2] - bb[0])) // 2, y), bl, fill=(214, 222, 236), font=f_line)
                y += int(round(38 * sc))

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
        img_rect = (cx, cy, cx + cell_w, cy + img_box_h)
        actual_rect = img_rect

        if img_path:
            try:
                item_fit = str(it.get("fit_mode") or "auto").lower()
                eff_aspect = aspect_mode if item_fit in ("", "auto") else item_fit
                item_scale = int(it.get("scale_pct") or 100)
                with Image.open(img_path) as im:
                    # Handle animated GIFs cleanly by taking first frame
                    im.seek(0)
                    fitted, (ox, oy, rx1, ry1), used_mode = _fit_or_fill_image(
                        im, cell_w, img_box_h, eff_aspect, scale_pct=item_scale, ui_scale=sc,
                    )
                # Subtle dark matte card behind fitted/native images so every grid slot looks cleanly aligned
                if used_mode != "fill" or item_scale < 100:
                    draw.rectangle(img_rect, fill=(16, 19, 27), outline=(34, 41, 56), width=1)
                canvas.paste(fitted, (cx + ox, cy + oy))
                actual_rect = (cx + ox, cy + oy, cx + rx1, cy + ry1)
                draw.rectangle(actual_rect, outline=(52, 62, 82), width=max(1, int(round(1.5 * sc))))
            except Exception:
                draw.rectangle(img_rect, fill=(22, 26, 36), outline=(56, 66, 86), width=1)
        else:
            draw.rectangle(img_rect, fill=(22, 26, 36), outline=(56, 66, 86), width=1)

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


def render_credits_montage(
    world_dir: str,
    items: list[dict[str, Any]],
    settings: dict[str, Any],
    out_mp4: str,
    *,
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Render the custom End-Credits Screenshot Montage MP4 (pure phase-in/phase-out, no effects)."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg was not found on PATH or bundled tools.")
    try:
        import PIL  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Pillow (PIL) is required to composite End Credits slides.") from exc

    s = {**default_settings(), **(settings or {})}
    slides = plan_slides(items, s)
    if not slides:
        raise RuntimeError("No slides to render — pick at least one screenshot or add a title card first.")

    W = int(s.get("width") or 1920)
    H = int(s.get("height") or 1080)
    fps = int(s.get("fps") or 30)
    total_slides = len(slides)
    total_sec = sum(float(sl["duration_sec"]) for sl in slides)

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)

    if say:
        say(f"Preparing {total_slides} End Credits slide(s) ({total_sec:.1f}s @ {W}x{H} {fps}fps)…")
    prog_mod.report(0, total_slides + 2, f"Compositing {total_slides} slides…")

    with tempfile.TemporaryDirectory(prefix="mcsm_credits_") as tmp:
        seg_paths: list[str] = []
        for idx, sl in enumerate(slides, 1):
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("End Credits render cancelled.")
            prog_mod.report(idx - 1, total_slides + 2, f"Rendering slide {idx}/{total_slides} ({sl['type']})…")

            png_path = os.path.join(tmp, f"slide_{idx:04d}.png")
            im = compose_slide_image(sl, s, world_dir, width=W, height=H)
            im.save(png_path, format="PNG", compress_level=1)

            fade = float(sl["fade_sec"])
            hold = float(sl["hold_sec"])
            gap = float(sl["gap_sec"])
            vis_dur = fade + hold + fade
            seg_dur = vis_dur + gap
            fade_out_start = max(0.05, fade + hold)
            bg_hex = "#000000" if s.get("bg_style") == "black" else ("#0f141e" if s.get("bg_style") == "midnight" else "#0b0d12")

            seg_path = os.path.join(tmp, f"seg_{idx:04d}.mp4")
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
                seg_path,
            ]
            _run_ffmpeg_cancelable(cmd, label=f"Slide {idx}/{total_slides}")
            seg_paths.append(seg_path)
            if say and (idx == 1 or idx == total_slides or idx % 5 == 0):
                say(f"  Rendered slide {idx}/{total_slides} ({sl['type']}, {seg_dur:.1f}s)")

        if prog_mod.is_cancelled():
            raise prog_mod.CancelledError("End Credits render cancelled.")
        prog_mod.report(total_slides, total_slides + 2, "Joining slides…")

        concat_txt = os.path.join(tmp, "concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as fh:
            for sp in seg_paths:
                esc = sp.replace("\\", "/").replace("'", "'\\''")
                fh.write(f"file '{esc}'\n")

        song_spans, _music_tot = song_chain_timeline(s)
        out_part = out_abs + ".part.mp4"
        if song_spans:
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

            # Build smooth chained audio filtergraph (acrossfade between consecutive songs + fade in/out + -14 LUFS)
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

            post_f: list[str] = [f"atrim=0:{total_sec:.3f}", "asetpts=PTS-STARTPTS"]
            if s.get("normalize_audio", True):
                post_f.append("loudnorm=I=-14:TP=-1.5:LRA=11")
            post_f.append("afade=t=in:st=0:d=0.8")
            if total_sec > 3.5:
                post_f.append(f"afade=t=out:st={max(0.0, total_sec - 2.5):.3f}:d=2.5")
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
        say(f"Rendered End Credits Montage: {out_abs} ({size_mb:.1f} MB, {total_slides} slides, {total_sec:.1f}s)")
    return {
        "out_path": out_abs,
        "slides": total_slides,
        "duration_sec": round(total_sec, 1),
        "size_mb": round(size_mb, 2),
    }
