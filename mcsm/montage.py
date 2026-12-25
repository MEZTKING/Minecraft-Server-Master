"""Montage Project manager for multi-version year-in-review montages (e.g. ``2026 Montage``, ``2025 Montage``).

Tracks every clip from discovery to final assembly:
``Shortlisted`` -> ``Safe Copy`` -> ``Exported (.mp4)`` -> ``Done``,
manages continuous chapter songs spanning ranges of clips, renders the final seamless MP4 via
:func:`mcsm.videojoin.render_montage`, and exports a Final Cut Pro XML (``.fcpxml``) timeline
ready for DaVinci Resolve.

Pure Python standard library; original recordings and song files are never modified.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from . import fbpanel
from . import videojoin as vj
from .videotext import video_duration

VERSION = 1
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm")


def montages_dir() -> str:
    """Directory where montage project JSON files are stored."""
    env = os.environ.get("MCSM_MONTAGES_DIR")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "mcsm", "montages")


def export_config_path() -> str:
    """Shared export organizer config (``%LOCALAPPDATA%/mcsm/export_config.json``) synced with in-game mcsm-link."""
    env = os.environ.get("MCSM_EXPORT_CONFIG")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "mcsm", "export_config.json")


def default_videos_dir() -> str:
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    vids = os.path.join(home, "Videos")
    return vids if os.path.isdir(vids) else home


def load_export_config() -> dict:
    """Read the shared Flashback export organizer settings (or defaults if not created yet)."""
    defaults = {
        "active_folder": os.path.join(default_videos_dir(), "2025 Montage Clips"),
        "active_project": "2025 Montage Clips",
        "recent_folders": [],
        "width": 1920,
        "height": 1080,
        "fps": 60,
        "bitrate_mbps": 45,
        "record_audio": True,
        "stereo_audio": True,
        "no_gui": False,
        "ssaa": False,
        "reset_rng": False,
        "auto_number": True,
        "auto_handoff_song": True,
        "auto_mark_exported": True,
        "anti_gap_cuts": True,
        "cut_warmup_frames": 10,
        "export_dummy_frames": 0,
    }
    p = export_config_path()
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                defaults.update({k: v for k, v in raw.items() if v is not None})
        except (OSError, ValueError):
            pass
    if not str(defaults.get("active_folder") or "").strip():
        defaults["active_folder"] = os.path.join(default_videos_dir(), "2025 Montage Clips")
    return defaults


def save_export_config(cfg: dict) -> str:
    """Atomically write ``export_config.json`` so in-game Flashback and MCSM desktop stay synced."""
    merged = {**load_export_config(), **(cfg or {})}
    af = str(merged.get("active_folder") or "").strip()
    if af:
        rec = [af] + [f for f in (merged.get("recent_folders") or [])
                      if f and f.lower() != af.lower()][:7]
        merged["recent_folders"] = rec
        if not merged.get("active_project"):
            merged["active_project"] = os.path.basename(af.rstrip("\\/")) or "Montage Clips"
    p = export_config_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=2)
    os.replace(p + ".part", p)
    return p


def project_clips_folder(proj: dict | None = None) -> str:
    """Best organized clips folder for *proj* (e.g. ``~/Videos/2025 Montage Clips``) or active export folder."""
    cfg = load_export_config()
    if proj:
        explicit = str(proj.get("clips_folder") or "").strip()
        if explicit:
            return explicit
        name = str(proj.get("name") or "").strip()
        if name:
            folder_name = name if name.lower().endswith("clips") else f"{name} Clips"
            cand = os.path.join(default_videos_dir(), folder_name)
            if os.path.isdir(cand):
                return cand
            # If the project matches active_folder's basename/year, return active_folder
            af = str(cfg.get("active_folder") or "")
            if af and name.lower() in os.path.basename(af.rstrip("\\/")).lower():
                return af
            return cand
    return str(cfg.get("active_folder") or os.path.join(default_videos_dir(), "2025 Montage Clips"))


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (name or "montage").strip().lower()).strip("-")
    return s or "montage"


def project_path(proj_id: str) -> str:
    return os.path.join(montages_dir(), f"{_slug(proj_id)}.json")


def clip_status(clip: dict) -> str:
    """Live pipeline status of a clip: ``done``, ``exported``, ``safe_copy``, or ``shortlisted``."""
    if clip.get("done"):
        return "done"
    vp = clip.get("video_path") or ""
    if vp and os.path.isfile(vp):
        return "exported"
    if clip.get("safe_copy_uuid"):
        return "safe_copy"
    return "shortlisted"


def status_label(clip: dict) -> str:
    st = clip_status(clip)
    mc = clip.get("mc_version") or ""
    if st == "done":
        return "Done"
    if st == "exported":
        return "Exported (.mp4)"
    if st == "safe_copy":
        return f"Safe Copy ({mc})" if mc else "Safe Copy Ready"
    return f"Shortlisted ({mc})" if mc else "Shortlisted"


def new_clip(title: str = "Clip", **extra) -> dict:
    c = {
        "id": extra.pop("id", None) or uuid.uuid4().hex[:8],
        "title": str(title or "Clip").strip(),
        "mc_version": str(extra.pop("mc_version", "") or ""),
        "date": str(extra.pop("date", "") or ""),
        "highlight_id": str(extra.pop("highlight_id", "") or ""),
        "flashback_dir": str(extra.pop("flashback_dir", "") or ""),
        "replay_uuid": str(extra.pop("replay_uuid", "") or ""),
        "safe_copy_uuid": str(extra.pop("safe_copy_uuid", "") or ""),
        "video_path": str(extra.pop("video_path", "") or ""),
        "trim_start": max(0.0, float(extra.pop("trim_start", 0.0) or 0.0)),
        "trim_end": None if extra.get("trim_end") in (None, "") else float(extra.pop("trim_end")),
        "game_volume": max(0.0, min(2.0, float(extra.pop("game_volume", 0.4) if extra.get("game_volume") is not None else 0.4))),
        "transition": str(extra.pop("transition", "fade") or "fade"),
        "chapter_title": str(extra.pop("chapter_title", "") or ""),
        "notes": str(extra.pop("notes", "") or ""),
        "done": bool(extra.pop("done", False)),
    }
    if c["transition"] not in vj.TRANSITIONS:
        c["transition"] = "fade"
    return c


def new_song(file_path: str, start_clip: int = 0, end_clip: int | None = None, **extra) -> dict:
    src = os.path.abspath(file_path)
    return {
        "id": extra.pop("id", None) or uuid.uuid4().hex[:8],
        "file": src,
        "name": os.path.basename(src),
        "start_clip": max(0, int(start_clip)),
        "end_clip": None if end_clip in (None, "") else max(0, int(end_clip)),
        "offset": max(0.0, float(extra.pop("offset", 0.0) or 0.0)),
        "volume": max(0.0, min(2.0, float(extra.pop("volume", 0.9) if extra.get("volume") is not None else 0.9))),
        "fade_in": max(0.0, float(extra.pop("fade_in", 1.0) if extra.get("fade_in") is not None else 1.0)),
        "fade_out": max(0.0, float(extra.pop("fade_out", 2.0) if extra.get("fade_out") is not None else 2.0)),
        "loop": bool(extra.pop("loop", True)),
    }


def _normalize_project(doc: dict) -> dict:
    out = {
        "version": VERSION,
        "id": _slug(doc.get("id") or doc.get("name") or "montage"),
        "name": str(doc.get("name") or doc.get("id") or "Untitled Montage").strip(),
        "year": str(doc.get("year") or "").strip(),
        "clips_folder": str(doc.get("clips_folder") or "").strip(),
        "updated_at": str(doc.get("updated_at") or datetime.now(timezone.utc).isoformat(timespec="seconds")),
        "default_transition": doc.get("default_transition") if doc.get("default_transition") in vj.TRANSITIONS else "fade",
        "transition_length": max(0.1, min(3.0, float(doc.get("transition_length") or vj.DEFAULT_LENGTH))),
        "seamless_music": bool(doc.get("seamless_music", True)),
        "seamless_clip_audio": max(0.0, min(1.0, float(doc.get("seamless_clip_audio", 0.0) if doc.get("seamless_clip_audio") is not None else 0.0))),
        "clips": [new_clip(**c) for c in (doc.get("clips") or []) if isinstance(c, dict)],
        "songs": [new_song(s["file"], s.get("start_clip", 0), s.get("end_clip"),
                           **{k: v for k, v in s.items() if k not in ("file", "start_clip", "end_clip", "name")})
                  for s in (doc.get("songs") or []) if isinstance(s, dict) and s.get("file")],
    }
    return out


def list_projects() -> list[dict]:
    """All saved montage projects, newest updated first."""
    d = montages_dir()
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith(".json"):
            continue
        p = os.path.join(d, name)
        try:
            with open(p, encoding="utf-8") as fh:
                doc = _normalize_project(json.load(fh))
            out.append(doc)
        except (OSError, ValueError):
            continue
    out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return out


def load_project(proj_id: str) -> dict:
    p = project_path(proj_id)
    if not os.path.isfile(p):
        raise FileNotFoundError(f"montage project not found: {proj_id}")
    with open(p, encoding="utf-8") as fh:
        return _normalize_project(json.load(fh))


def save_project(proj: dict) -> str:
    doc = _normalize_project(proj)
    doc["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    p = project_path(doc["id"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    os.replace(p + ".part", p)
    return p


def create_project(name: str, year: str = "") -> dict:
    base_id = _slug(name)
    pid = base_id
    n = 2
    while os.path.exists(project_path(pid)):
        pid = f"{base_id}-{n}"
        n += 1
    doc = _normalize_project({"id": pid, "name": name.strip() or pid, "year": year.strip()})
    save_project(doc)
    return doc


def delete_project(proj_id: str) -> bool:
    p = project_path(proj_id)
    if os.path.isfile(p):
        os.remove(p)
        return True
    return False


def _natural_key(s: str) -> list:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", s)]


def import_exported_folder(proj: dict, folder: str) -> int:
    """Import all exported video files from *folder* in natural sorted order (skipping duplicates)."""
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"folder not found: {folder}")
    existing = {os.path.abspath(c["video_path"]).lower() for c in proj.get("clips", []) if c.get("video_path")}
    files = sorted(
        [f for f in os.listdir(folder) if f.lower().endswith(VIDEO_EXTS)],
        key=_natural_key,
    )
    default_gvol = 1.0 if not proj.get("songs") else 0.4
    added = 0
    for f in files:
        full = os.path.abspath(os.path.join(folder, f))
        if full.lower() in existing:
            continue
        title = os.path.splitext(f)[0]
        proj.setdefault("clips", []).append(new_clip(
            title=title,
            video_path=full,
            game_volume=default_gvol,
            transition=proj.get("default_transition", "fade"),
        ))
        existing.add(full.lower())
        added += 1
    if added or proj.get("clips_folder") != os.path.abspath(folder):
        proj["clips_folder"] = os.path.abspath(folder)
        save_project(proj)
    return added


def import_highlights(proj: dict, highlights_path: str, year_filter: str = "") -> int:
    """Import kept highlights from a History Viewer ``highlights.json`` file into *proj*."""
    if not os.path.isfile(highlights_path):
        raise FileNotFoundError(f"highlights file not found: {highlights_path}")
    with open(highlights_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    items = raw.get("highlights") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    seen_ids = {c.get("highlight_id") for c in proj.get("clips", []) if c.get("highlight_id")}
    year_q = (year_filter or proj.get("year") or "").strip()
    added = 0
    # Sort chronologically by start timestamp
    sorted_items = sorted(
        [h for h in items if isinstance(h, dict)],
        key=lambda h: float(h.get("start") or h.get("t") or 0),
    )
    for h in sorted_items:
        hid = str(h.get("id") or "")
        if hid and hid in seen_ids:
            continue
        start_ms = h.get("start") or h.get("t") or 0
        date_str = ""
        if start_ms:
            try:
                sec = float(start_ms) / 1000.0 if float(start_ms) > 1e11 else float(start_ms)
                dt = datetime.fromtimestamp(sec, tz=timezone.utc)
                date_str = dt.strftime("%Y-%m-%d %H:%M")
            except (ValueError, OSError):
                pass
        if year_q and date_str and not date_str.startswith(year_q):
            continue
        title = str(h.get("title") or h.get("note") or h.get("label") or f"Highlight {added + 1}").strip()
        proj.setdefault("clips", []).append(new_clip(
            title=title,
            highlight_id=hid,
            date=date_str,
            mc_version=str(h.get("mc") or h.get("version") or ""),
            replay_uuid=str(h.get("replay_uuid") or h.get("uuid") or ""),
            flashback_dir=str(h.get("flashback") or ""),
            safe_copy_uuid=str(h.get("copy_uuid") or ""),
            notes=str(h.get("note") or ""),
            transition=proj.get("default_transition", "fade"),
        ))
        if hid:
            seen_ids.add(hid)
        added += 1
    if added:
        save_project(proj)
    return added


def import_flashback_copies(proj: dict, panels: list[dict] | None = None, only_copies: bool = True) -> int:
    """Import Flashback safe copies (from :func:`mcsm.fbpanel.list_panels`) directly into *proj*.

    Any recordings with a saved ``seq_order`` are imported first in exact sequence order, and any
    already-exported ``.mp4`` file is linked automatically.
    """
    rows = list(panels if panels is not None else fbpanel.list_panels())
    rows.sort(key=lambda r: (
        0 if int(r.get("seq_order") or 0) > 0 else 1,
        int(r.get("seq_order") or 0),
        float(r.get("sort_ts") or 0.0),
        (r.get("name") or "").lower(),
    ))
    seen = {(c.get("safe_copy_uuid") or c.get("replay_uuid")) for c in proj.get("clips", []) if (c.get("safe_copy_uuid") or c.get("replay_uuid"))}
    added = 0
    for r in rows:
        if only_copies and not r.get("copy"):
            continue
        uid = r.get("uuid") or ""
        if not uid or uid in seen:
            continue
        exp = str(r.get("exported_file") or "").strip()
        vp = os.path.abspath(exp) if (exp and os.path.isfile(exp)) else ""
        proj.setdefault("clips", []).append(new_clip(
            title=r.get("name") or r.get("file") or uid,
            mc_version=r.get("mc") or "",
            date=r.get("date_label") or "",
            flashback_dir=r.get("flashback") or "",
            replay_uuid=uid,
            safe_copy_uuid=uid if r.get("copy") else "",
            video_path=vp,
            notes=r.get("note") or "",
            transition=proj.get("default_transition", "fade"),
        ))
        seen.add(uid)
        added += 1
    if added:
        save_project(proj)
    return added


def sync_flashback_sequence(proj: dict, panels: list[dict] | None = None, year_filter: str = "") -> dict:
    """Sync all sequenced Flashback recordings (``seq_order > 0``) into *proj* in exact playback order.

    Existing clips matching by replay/safe-copy UUID keep their custom transitions, trims, and volumes,
    are reordered to match their saved ``seq_order``, and auto-link any newly exported ``.mp4`` files.
    Any unrelated manual clips already in *proj* are preserved after the sequenced clips.
    """
    rows = list(panels if panels is not None else fbpanel.list_panels())
    yr = (year_filter or proj.get("year") or "").strip()
    seq_rows = [
        r for r in rows
        if int(r.get("seq_order") or 0) > 0 and (not yr or not yr.isdigit() or (r.get("year") or "") == yr)
    ]
    seq_rows.sort(key=lambda r: (
        int(r.get("seq_order") or 0),
        float(r.get("sort_ts") or 0.0),
        (r.get("name") or "").lower(),
    ))
    if not seq_rows:
        return {"added": 0, "updated": 0, "total_sequenced": 0}

    existing_clips = list(proj.get("clips") or [])
    by_uid: dict[str, dict] = {}
    by_vpath: dict[str, dict] = {}
    for c in existing_clips:
        for k in (c.get("safe_copy_uuid"), c.get("replay_uuid")):
            if k:
                by_uid.setdefault(k, c)
        vp = str(c.get("video_path") or "").strip()
        if vp:
            by_vpath.setdefault(os.path.abspath(vp).lower(), c)

    default_gvol = 1.0 if not proj.get("songs") else 0.4
    ordered_clips: list[dict] = []
    used_ids: set[str] = set()
    added = 0
    updated = 0
    for r in seq_rows:
        uid = r.get("uuid") or ""
        exp = str(r.get("exported_file") or "").strip()
        vp = os.path.abspath(exp) if (exp and os.path.isfile(exp)) else ""
        match = by_uid.get(uid) or (by_vpath.get(vp.lower()) if vp else None)
        if match is not None and match["id"] not in used_ids:
            if vp and (not match.get("video_path") or not os.path.isfile(match["video_path"])):
                match["video_path"] = vp
            if r.get("mc") and not match.get("mc_version"):
                match["mc_version"] = r["mc"]
            if r.get("date_label") and not match.get("date"):
                match["date"] = r["date_label"]
            if r.get("flashback") and not match.get("flashback_dir"):
                match["flashback_dir"] = r["flashback"]
            if r.get("copy") and not match.get("safe_copy_uuid"):
                match["safe_copy_uuid"] = uid
            if not match.get("replay_uuid"):
                match["replay_uuid"] = uid
            ordered_clips.append(match)
            used_ids.add(match["id"])
            updated += 1
        else:
            clip = new_clip(
                title=r.get("name") or r.get("file") or uid,
                mc_version=r.get("mc") or "",
                date=r.get("date_label") or "",
                flashback_dir=r.get("flashback") or "",
                replay_uuid=uid,
                safe_copy_uuid=uid if r.get("copy") else "",
                video_path=vp,
                game_volume=default_gvol,
                notes=r.get("note") or "",
                transition=proj.get("default_transition", "fade"),
            )
            ordered_clips.append(clip)
            used_ids.add(clip["id"])
            added += 1

    # Keep any additional manually-added clips safely after the synced sequence
    for c in existing_clips:
        if c["id"] not in used_ids:
            ordered_clips.append(c)

    proj["clips"] = ordered_clips
    save_project(proj)
    return {"added": added, "updated": updated, "total_sequenced": len(seq_rows)}


def make_clip_safe_copy(proj: dict, clip_id: str) -> dict:
    """Create a Flashback safe copy for a shortlisted clip that references an original replay."""
    target = next((c for c in proj.get("clips", []) if c["id"] == clip_id), None)
    if target is None:
        raise ValueError(f"clip not found: {clip_id}")
    fb_dir = target.get("flashback_dir") or ""
    ruid = target.get("replay_uuid") or ""
    if not fb_dir or not ruid:
        raise ValueError("this clip has no linked Flashback replay yet")
    res = fbpanel.make_safe_copy(fb_dir, ruid, label="montage")
    target["safe_copy_uuid"] = res["uuid"]
    save_project(proj)
    return res


def detect_continuous_song_runs(proj: dict, *, panels: list[dict] | None = None) -> list[dict]:
    """Detect consecutive clips in *proj* sharing the same Flashback song file into unbroken master runs.

    Reads each clip's linked Flashback sidecar (or matching panel) and merges back-to-back clips
    using the same audio track into a single continuous ``songs`` entry starting at the first clip's
    song offset, so stitching produces one seamless lossless/HQ master audio span with zero cut pops.
    """
    clips = proj.get("clips") or []
    if not clips:
        return []

    by_uid: dict[str, dict] = {}
    if panels is not None:
        for p in panels:
            u = str(p.get("uuid") or "").strip()
            if u:
                by_uid[u] = p

    runs: list[dict] = []
    cur_key = ""
    cur_file = ""
    cur_start = 0
    cur_offset = 0.0
    cur_vol = 0.9

    def _flush(end_idx: int) -> None:
        if cur_key and cur_file:
            runs.append(new_song(
                cur_file,
                start_clip=cur_start,
                end_clip=end_idx,
                offset=cur_offset,
                volume=cur_vol,
                fade_in=1.0,
                fade_out=2.0,
                loop=True,
            ))

    for idx, c in enumerate(clips):
        fb_dir = str(c.get("flashback_dir") or "").strip()
        uid = str(c.get("safe_copy_uuid") or c.get("replay_uuid") or "").strip()
        sf = ""
        off = 0.0
        vol = 0.9
        if fb_dir and uid:
            try:
                doc = fbpanel.read_panel(fb_dir, uid)
                songs_list = [s for s in (doc.get("songs") or []) if isinstance(s, dict)]
                mus = songs_list[0] if songs_list else (doc.get("music") if isinstance(doc.get("music"), dict) else None)
                if mus:
                    sf = str(mus.get("file") or "").strip()
                    off = max(0.0, float(mus.get("offset") or 0.0))
                    if mus.get("volume") is not None:
                        vol = max(0.05, min(2.0, float(mus.get("volume"))))
            except Exception:
                pass
        if (not sf or not os.path.isfile(sf)) and uid and uid in by_uid:
            p = by_uid[uid]
            sd = p.get("songs_detail") or []
            if sd and isinstance(sd[0], dict):
                sf = str(sd[0].get("file") or "").strip()
                off = max(0.0, float(sd[0].get("offset") or 0.0))

        valid = bool(sf and os.path.isfile(sf))
        sk = os.path.normcase(os.path.abspath(sf)) if valid else ""
        if sk and sk == cur_key:
            continue
        _flush(idx - 1)
        if sk:
            cur_key = sk
            cur_file = os.path.abspath(sf)
            cur_start = idx
            cur_offset = off
            cur_vol = vol
        else:
            cur_key = ""
            cur_file = ""

    _flush(len(clips) - 1)
    return runs


def render_project(
    proj: dict,
    out_path: str,
    say=print,
    *,
    seamless_music: bool | None = None,
    seamless_clip_audio: float | None = None,
) -> dict:
    """Render all exported clips of *proj* with its continuous chapter songs & transitions.

    When *seamless_music* is enabled (default on projects with chapter songs), clips covered by a
    continuous song span have their baked clip audio lowered to *seamless_clip_audio* (default ``0.0``
    so baked-in clip music never doubles up) and replaced with one unbroken master audio track directly
    from the original song file across the entire clip run.
    """
    use_seamless = bool(proj.get("seamless_music", True) if seamless_music is None else seamless_music)
    under_vol = max(
        0.0,
        min(1.0, float(proj.get("seamless_clip_audio", 0.0) if seamless_clip_audio is None else seamless_clip_audio)),
    )

    all_clips = proj.get("clips") or []
    raw_songs = list(proj.get("songs") or [])
    if use_seamless and not raw_songs:
        raw_songs = detect_continuous_song_runs(proj)

    index_map: dict[int, int] = {}
    render_clips: list[dict] = []
    for idx, c in enumerate(all_clips):
        vp = c.get("video_path") or ""
        if vp and os.path.isfile(vp):
            index_map[idx] = len(render_clips)
            render_clips.append({
                "video": vp,
                "trim_start": c.get("trim_start", 0.0),
                "trim_end": c.get("trim_end"),
                "game_volume": c.get("game_volume", 0.4),
                "transition": c.get("transition") or proj.get("default_transition", "fade"),
                "title": c.get("title", ""),
            })
    if not render_clips:
        raise ValueError("no clips in this montage have an exported .mp4 video linked yet")

    # Remap song start_clip/end_clip indices onto the exported clips subset
    render_songs: list[dict] = []
    covered_clip_indices: set[int] = set()
    for s in raw_songs:
        if not s.get("file") or not os.path.isfile(s["file"]):
            continue
        raw_sc = int(s.get("start_clip") or 0)
        raw_ec = len(all_clips) - 1 if s.get("end_clip") is None else int(s["end_clip"])
        mapped = [index_map[i] for i in range(max(0, raw_sc), min(len(all_clips), raw_ec + 1)) if i in index_map]
        if not mapped:
            continue
        sc_m, ec_m = min(mapped), max(mapped)
        for ci in range(sc_m, ec_m + 1):
            covered_clip_indices.add(ci)
        render_songs.append({
            **s,
            "start_clip": sc_m,
            "end_clip": ec_m,
        })

    if use_seamless and covered_clip_indices:
        for ci in covered_clip_indices:
            render_clips[ci]["game_volume"] = under_vol
        say(
            f"Seamless continuous music enabled: laying {len(render_songs)} unbroken master song run(s) "
            f"across {len(covered_clip_indices)} clip(s) (clip audio under music: {int(round(under_vol * 100))}%)."
        )

    res = vj.render_montage(
        render_clips,
        out_path,
        songs=render_songs,
        transition_length=float(proj.get("transition_length") or vj.DEFAULT_LENGTH),
        say=say,
    )
    res["seamless_music"] = bool(use_seamless and covered_clip_indices)
    res["seamless_clips"] = len(covered_clip_indices)
    return res


def _file_url(path: str) -> str:
    p = os.path.abspath(path).replace("\\", "/")
    if not p.startswith("/"):
        p = "/" + p
    return "file://" + urllib.parse.quote(p, safe="/:")


def _fcpx_time(seconds: float, fps: int = 60) -> str:
    frames = max(0, int(round(float(seconds) * fps)))
    return f"{frames}/{fps}s"


def export_resolve_fcpxml(proj: dict, out_xml: str, fps: int = 60) -> str:
    """Export *proj* as a Final Cut Pro XML (``.fcpxml`` v1.9) timeline for DaVinci Resolve."""
    all_clips = proj.get("clips") or []
    exported = [(idx, c) for idx, c in enumerate(all_clips)
                if c.get("video_path") and os.path.isfile(c["video_path"])]
    if not exported:
        raise ValueError("no clips have an exported .mp4 video linked yet")

    root = ET.Element("fcpxml", version="1.9")
    resources = ET.SubElement(root, "resources")
    ET.SubElement(resources, "format", id="r1", name=f"FFVideoFormat1080p{fps}",
                  frameDuration=f"1/{fps}s", width="1920", height="1080")

    clip_assets: list[tuple[int, dict, str, float, float, float]] = []
    index_map: dict[int, int] = {}
    cursor = 0.0
    for idx, c in exported:
        aid = f"r{len(clip_assets) + 2}"
        vp = os.path.abspath(c["video_path"])
        raw_d = video_duration(vp) or 5.0
        ts = max(0.0, float(c.get("trim_start") or 0.0))
        te = raw_d if c.get("trim_end") in (None, "") else min(raw_d, float(c["trim_end"]))
        dur = max(0.2, te - ts)
        ET.SubElement(resources, "asset", id=aid, name=c.get("title") or os.path.basename(vp),
                      src=_file_url(vp), start="0s", duration=_fcpx_time(raw_d, fps),
                      hasVideo="1", hasAudio="1", format="r1")
        index_map[idx] = len(clip_assets)
        clip_assets.append((idx, c, aid, ts, dur, cursor))
        cursor += dur

    total_sec = cursor
    song_assets: list[tuple[dict, str, float, float, float]] = []
    for s in proj.get("songs") or []:
        if not s.get("file") or not os.path.isfile(s["file"]):
            continue
        raw_sc = int(s.get("start_clip") or 0)
        raw_ec = len(all_clips) - 1 if s.get("end_clip") is None else int(s["end_clip"])
        mapped = [index_map[i] for i in range(max(0, raw_sc), min(len(all_clips), raw_ec + 1)) if i in index_map]
        if not mapped:
            continue
        t0 = clip_assets[min(mapped)][5]
        last = clip_assets[max(mapped)]
        t1 = last[5] + last[4]
        span = max(0.2, t1 - t0)
        aid = f"r{len(clip_assets) + len(song_assets) + 2}"
        sp = os.path.abspath(s["file"])
        sdur = video_duration(sp) or span
        ET.SubElement(resources, "asset", id=aid, name=s.get("name") or os.path.basename(sp),
                      src=_file_url(sp), start="0s", duration=_fcpx_time(max(sdur, span), fps),
                      hasVideo="0", hasAudio="1")
        song_assets.append((s, aid, t0, span, float(s.get("offset") or 0.0)))

    lib = ET.SubElement(root, "library")
    ev = ET.SubElement(lib, "event", name=proj.get("name") or "Montage")
    pr = ET.SubElement(ev, "project", name=proj.get("name") or "Montage")
    seq = ET.SubElement(pr, "sequence", format="r1", duration=_fcpx_time(total_sec, fps),
                        tcStart="0s", tcFormat="NDF", audioLayout="stereo", audioRate="48k")
    spine = ET.SubElement(seq, "spine")

    first_clip_el = None
    for _idx, c, aid, ts, dur, offset in clip_assets:
        el = ET.SubElement(spine, "asset-clip", name=c.get("title") or "Clip", ref=aid,
                           offset=_fcpx_time(offset, fps), start=_fcpx_time(ts, fps),
                           duration=_fcpx_time(dur, fps), tcFormat="NDF")
        if first_clip_el is None:
            first_clip_el = el

    if first_clip_el is not None:
        for lane_i, (s, aid, t0, span, soff) in enumerate(song_assets, start=1):
            ET.SubElement(first_clip_el, "asset-clip", name=s.get("name") or "Song", ref=aid,
                          lane=str(-lane_i), offset=_fcpx_time(t0, fps),
                          start=_fcpx_time(soff, fps), duration=_fcpx_time(span, fps),
                          role="music")

    os.makedirs(os.path.dirname(os.path.abspath(out_xml)) or ".", exist_ok=True)
    ET.indent(root, space="  ")
    xml_bytes = b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(root, encoding="utf-8")
    with open(out_xml + ".part", "wb") as fh:
        fh.write(xml_bytes)
    os.replace(out_xml + ".part", out_xml)
    return os.path.abspath(out_xml)
