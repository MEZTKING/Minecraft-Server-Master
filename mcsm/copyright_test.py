"""YouTube Copyright Test Video Maker & Song Claim Tracker — integrated with MEZTKING/copyright-test-video.

Matches the workflow of https://github.com/MEZTKING/copyright-test-video natively inside MCSM:
- Collect candidate songs (from Suggest Music, Flashback Studio, Montage, or disk) into a queue.
- Render one compact, fast-uploading 720p 1-fps MP4 with a clean title card per song + 1s gaps,
  plus a YouTube-ready timestamped tracklist (``00:00 Track 1``, ``03:25 Track 2``, ...).
- Upload as Private to YouTube Studio so Content ID checks every song in a single pass.
- Record each song's verdict (``safe``, ``claimed``, ``blocked``) persistently in
  ``%APPDATA%\\mcsm\\music_copyright.json`` so Suggest Music and Flashback Studio display
  clear badges and filter out blocked tracks automatically.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from typing import Callable

from . import progress as prog_mod

WEB_TOOL_URL = "https://meztking.github.io/copyright-test-video/"
REPO_URL = "https://github.com/MEZTKING/copyright-test-video"
YOUTUBE_UPLOAD_URL = "https://studio.youtube.com/"

STATUS_UNTESTED = ""
STATUS_SAFE = "safe"
STATUS_CLAIMED = "claimed"
STATUS_REGION_BLOCKED = "region_blocked"
STATUS_BLOCKED = "blocked"

STATUS_LABELS: dict[str, str] = {
    STATUS_UNTESTED: "Untested",
    STATUS_SAFE: "✅ Safe",
    STATUS_CLAIMED: "⚠ Claimed (OK)",
    STATUS_REGION_BLOCKED: "🌍 Region-Blocked",
    STATUS_BLOCKED: "🚫 Blocked",
}

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _appdata_mcsm_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "mcsm")
    os.makedirs(d, exist_ok=True)
    return d


def db_path() -> str:
    return os.path.join(_appdata_mcsm_dir(), "music_copyright.json")


def load_db() -> dict:
    p = db_path()
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            d.setdefault("statuses", {})
            d.setdefault("queue", [])
            d.setdefault("ignored", [])
            d.setdefault("last_video", "")
            return d
    except (OSError, ValueError):
        pass
    return {"statuses": {}, "queue": [], "ignored": [], "last_video": ""}


def save_db(db: dict) -> str:
    p = db_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(db, fh, indent=2)
    os.replace(tmp, p)
    return p


def _norm_key(path_or_name: str) -> str:
    s = (path_or_name or "").strip()
    if not s:
        return ""
    if os.path.sep in s or "/" in s or ":" in s:
        return os.path.normcase(os.path.abspath(s))
    return s.lower()


def _base_key(path_or_name: str) -> str:
    return os.path.basename((path_or_name or "").strip()).lower()


def get_status(path_or_name: str, db: dict | None = None) -> dict:
    """Return ``{"status": ..., "label": ..., "note": ..., "updated": ...}`` for a song."""
    d = db if db is not None else load_db()
    statuses = d.get("statuses") or {}
    entry = statuses.get(_norm_key(path_or_name)) or statuses.get(_base_key(path_or_name))
    if isinstance(entry, dict):
        st = str(entry.get("status") or "")
        if st not in STATUS_LABELS:
            st = STATUS_UNTESTED
        note = str(entry.get("note") or "").strip()
        lbl = STATUS_LABELS[st]
        if st == STATUS_REGION_BLOCKED and note:
            lbl = f"🌍 Blocked: {note[:24]}"
        return {
            "status": st,
            "label": lbl,
            "note": note,
            "updated": str(entry.get("updated") or ""),
        }
    return {"status": STATUS_UNTESTED, "label": STATUS_LABELS[STATUS_UNTESTED], "note": "", "updated": ""}


def set_status(path_or_name: str, status: str, note: str = "") -> dict:
    """Persist copyright status (``''``, ``'safe'``, ``'claimed'``, ``'blocked'``) for a track."""
    st = status if status in STATUS_LABELS else STATUS_UNTESTED
    db = load_db()
    statuses = db.setdefault("statuses", {})
    k_full = _norm_key(path_or_name)
    k_base = _base_key(path_or_name)
    if st == STATUS_UNTESTED and not note.strip():
        statuses.pop(k_full, None)
        statuses.pop(k_base, None)
    else:
        rec = {
            "status": st,
            "note": note.strip()[:200],
            "name": os.path.basename(path_or_name),
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if k_full:
            statuses[k_full] = rec
        if k_base:
            statuses[k_base] = rec
    save_db(db)
    return get_status(path_or_name, db)


def get_queue() -> list[str]:
    db = load_db()
    return [p for p in (db.get("queue") or []) if isinstance(p, str) and os.path.isfile(p)]


def add_to_queue(paths: list[str]) -> list[str]:
    db = load_db()
    q = [p for p in (db.get("queue") or []) if isinstance(p, str) and os.path.isfile(p)]
    seen = {os.path.normcase(os.path.abspath(p)) for p in q}
    for p in paths:
        if not p or not os.path.isfile(p):
            continue
        ap = os.path.abspath(p)
        k = os.path.normcase(ap)
        if k not in seen:
            seen.add(k)
            q.append(ap)
    db["queue"] = q
    save_db(db)
    return q


def remove_from_queue(paths: list[str]) -> list[str]:
    drop = {os.path.normcase(os.path.abspath(p)) for p in paths if p}
    db = load_db()
    q = [p for p in (db.get("queue") or []) if os.path.normcase(os.path.abspath(p)) not in drop]
    db["queue"] = q
    save_db(db)
    return q


def clear_queue() -> None:
    db = load_db()
    db["queue"] = []
    save_db(db)


def is_ignored(path_or_name: str, db: dict | None = None) -> bool:
    """Return True if *path_or_name* is on the user's ignored/hidden music list."""
    d = db if db is not None else load_db()
    ign = set(d.get("ignored") or [])
    if not ign:
        return False
    return (_norm_key(path_or_name) in ign) or (_base_key(path_or_name) in ign)


def set_ignored(paths: list[str], ignored: bool = True) -> list[str]:
    """Add or remove *paths* from the ignored/hidden music list (never touches files on disk)."""
    db = load_db()
    ign = set(db.get("ignored") or [])
    drop_q: set[str] = set()
    for p in paths:
        if not p:
            continue
        kf = _norm_key(p)
        kb = _base_key(p)
        if ignored:
            if kf:
                ign.add(kf)
                drop_q.add(kf)
            if kb:
                ign.add(kb)
        else:
            ign.discard(kf)
            ign.discard(kb)
    db["ignored"] = sorted(ign)
    if ignored and drop_q:
        db["queue"] = [
            q for q in (db.get("queue") or [])
            if _norm_key(q) not in drop_q
        ]
    save_db(db)
    return db["ignored"]


def delete_music_file(path: str) -> dict:
    """Move *path* safely to the OS Recycle Bin (recoverable on Windows) and clean up MCSM queues & index."""
    ap = os.path.abspath(path)
    if not os.path.isfile(ap):
        raise FileNotFoundError(f"Audio file not found: {ap}")

    # Stop preview in case this exact file was playing
    try:
        from . import music_match as mm
        mm.stop_preview()
    except Exception:
        pass

    recycled = False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class _SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_uint16),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ]

        FO_DELETE = 3
        FOF_SILENT = 0x0004
        FOF_NOCONFIRMATION = 0x0010
        FOF_ALLOWUNDO = 0x0040
        FOF_NOERRORUI = 0x0400
        op = _SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = ap + "\0\0"
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if rc != 0 or op.fAnyOperationsAborted or os.path.exists(ap):
            raise OSError(f"Could not move '{os.path.basename(ap)}' to Recycle Bin (code {rc}).")
        recycled = True
    else:
        os.remove(ap)

    # Clean up queue, statuses, ignored, and music index cache
    db = load_db()
    kf, kb = _norm_key(ap), _base_key(ap)
    db["queue"] = [q for q in (db.get("queue") or []) if _norm_key(q) != kf]
    (db.get("statuses") or {}).pop(kf, None)
    (db.get("statuses") or {}).pop(kb, None)
    db["ignored"] = [x for x in (db.get("ignored") or []) if x not in (kf, kb)]
    save_db(db)

    try:
        from . import music_match as mm
        idx = mm.load_index()
        tracks = idx.get("tracks") or {}
        if kf in tracks:
            tracks.pop(kf, None)
            mm.save_index(idx)
    except Exception:
        pass

    return {"deleted": ap, "recycled": recycled}


def move_in_queue(path: str, delta: int) -> list[str]:
    """Move *path* up (delta < 0) or down (delta > 0) in the test queue."""
    db = load_db()
    q = [p for p in (db.get("queue") or []) if isinstance(p, str) and os.path.isfile(p)]
    target = os.path.normcase(os.path.abspath(path))
    idx = next((i for i, p in enumerate(q) if os.path.normcase(os.path.abspath(p)) == target), -1)
    if idx < 0:
        return q
    new_idx = max(0, min(len(q) - 1, idx + int(delta)))
    if new_idx != idx:
        item = q.pop(idx)
        q.insert(new_idx, item)
        db["queue"] = q
        save_db(db)
    return q


_VERDICT_ORDER: dict[str, int] = {
    STATUS_UNTESTED: 0,
    STATUS_SAFE: 1,
    STATUS_CLAIMED: 2,
    STATUS_REGION_BLOCKED: 3,
    STATUS_BLOCKED: 4,
}


def list_library_tracks(
    *,
    music_index: dict | None = None,
    db: dict | None = None,
    query: str = "",
    category: str = "",
    vibe: str = "",
    status_filter: str = "all",
    sort_by: str = "cat_title",
    reverse: bool = False,
    include_ignored: bool = False,
) -> list[dict]:
    """Return all music library tracks merged with YouTube verdicts, filtered & sorted for 1-click queueing."""
    from . import music_match as mm

    idx = music_index if music_index is not None else mm.load_index()
    cdb = db if db is not None else load_db()
    q_keys = {os.path.normcase(os.path.abspath(p)) for p in (cdb.get("queue") or []) if isinstance(p, str)}

    raw_tracks = list((idx.get("tracks") or {}).values())
    if not raw_tracks:
        # Fallback: quick filesystem discovery without ffmpeg decode if index has not been built yet
        prefs = mm.load_prefs()
        folders = prefs.get("folders") or mm.default_music_folders()
        for fp in mm.discover_audio_files(folders):
            raw_tracks.append({
                "path": fp,
                "name": os.path.basename(fp),
                "title": clean_song_title(fp),
                "artist": "",
                "album": "",
                "category": os.path.basename(os.path.dirname(fp)) or "Music",
                "duration_sec": 0.0,
                "bpm": 0.0,
                "top_vibe": "",
            })

    q_low = (query or "").strip().lower()
    cat_low = (category or "").strip().lower()
    vibe_low = (vibe or "").strip().lower()
    st_flt = (status_filter or "all").strip().lower()

    out: list[dict] = []
    for tr in raw_tracks:
        p = str(tr.get("path") or "")
        if not p or not os.path.isfile(p):
            continue
        title = str(tr.get("title") or clean_song_title(p)).strip()
        artist = str(tr.get("artist") or "").strip()
        album = str(tr.get("album") or "").strip()
        folder = os.path.basename(os.path.dirname(p)) or ""
        cat = str(tr.get("category") or folder or "Other").strip()
        top_vibe = str(tr.get("top_vibe") or "").strip().lower()
        dur = float(tr.get("duration_sec") or 0.0)
        bpm = float(tr.get("bpm") or 0.0)
        st_info = get_status(p, cdb)
        st = st_info["status"]
        ign = is_ignored(p, cdb) or mm.is_folder_ignored(p)

        if st_flt == "ignored":
            if not ign:
                continue
        elif not include_ignored and ign:
            continue

        if cat_low and cat_low not in ("all", "all categories") and cat.lower() != cat_low:
            continue
        if vibe_low and vibe_low not in ("all", "all vibes") and top_vibe != vibe_low:
            continue
        if st_flt == "untested" and st != STATUS_UNTESTED:
            continue
        elif st_flt in (STATUS_SAFE, STATUS_CLAIMED, STATUS_REGION_BLOCKED, STATUS_BLOCKED) and st != st_flt:
            continue
        if q_low:
            hay = f"{title} {artist} {album} {folder} {cat} {os.path.basename(p)}".lower()
            if q_low not in hay:
                continue

        ap = os.path.abspath(p)
        out.append({
            "path": ap,
            "title": title,
            "artist": artist,
            "album": album,
            "folder": folder,
            "category": cat,
            "top_vibe": top_vibe,
            "duration_sec": dur,
            "drop_sec": float(tr.get("drop_sec") or 0.0),
            "bpm": bpm,
            "status": st,
            "status_label": ("🙈 Ignored" if ign else st_info["label"]),
            "ignored": ign,
            "in_queue": os.path.normcase(ap) in q_keys,
        })

    if sort_by == "title":
        key_fn = lambda r: (r["title"].lower(), r["artist"].lower())
    elif sort_by == "artist":
        key_fn = lambda r: ((r["artist"] or "zzz").lower(), r["title"].lower())
    elif sort_by == "folder":
        key_fn = lambda r: (r["folder"].lower(), r["title"].lower())
    elif sort_by == "vibe":
        key_fn = lambda r: ((r["top_vibe"] or "zzz"), r["title"].lower())
    elif sort_by == "verdict":
        key_fn = lambda r: (_VERDICT_ORDER.get(r["status"], 9), r["category"].lower(), r["title"].lower())
    elif sort_by == "duration":
        key_fn = lambda r: (r["duration_sec"], r["title"].lower())
    elif sort_by == "bpm":
        key_fn = lambda r: (r["bpm"], r["title"].lower())
    else:
        # Default: grouped cleanly by Category -> Folder -> Title A-Z
        key_fn = lambda r: (r["category"].lower(), r["folder"].lower(), r["title"].lower())

    out.sort(key=key_fn, reverse=bool(reverse))
    return out


def pick_untested_batch(
    tracks: list[dict],
    *,
    max_total_sec: float = 14.0 * 60.0,
    cap_sec: float | None = None,
    gap_sec: float = 1.0,
) -> list[str]:
    """Select the next untested, not-yet-queued tracks from *tracks* fitting inside *max_total_sec*."""
    picked: list[str] = []
    acc = 0.0
    for r in tracks:
        if r.get("status") != STATUS_UNTESTED or r.get("in_queue"):
            continue
        p = r.get("path") or ""
        if not p or not os.path.isfile(p):
            continue
        d_full = float(r.get("duration_sec") or 0.0) or 180.0
        d_use = min(d_full, cap_sec) if (cap_sec and cap_sec > 0) else d_full
        need = d_use + (gap_sec if picked else 0.0)
        if picked and acc + need > max_total_sec:
            break
        picked.append(p)
        acc += need
    return picked


def _find_tool(name: str) -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool(name)
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which(name)


def probe_duration_sec(path: str, ffprobe_exe: str | None = None, ffmpeg_exe: str | None = None) -> float:
    """Return audio track duration in seconds (fast ffprobe with ffmpeg stderr fallback)."""
    fp = ffprobe_exe or _find_tool("ffprobe")
    if fp:
        try:
            r = subprocess.run(
                [fp, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", path],
                capture_output=True, text=True, timeout=10, creationflags=_WIN_NO_WINDOW,
            )
            if r.returncode == 0 and r.stdout.strip():
                val = float(r.stdout.strip())
                if val > 0:
                    return val
        except Exception:
            pass
    ff = ffmpeg_exe or _find_tool("ffmpeg")
    if ff:
        try:
            r = subprocess.run(
                [ff, "-hide_banner", "-i", path],
                capture_output=True, text=True, timeout=10, creationflags=_WIN_NO_WINDOW,
            )
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
            if m:
                return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
    return 0.0


def format_yt_timestamp(sec: float, use_hours: bool = False) -> str:
    s = max(0, int(round(sec)))
    h, rem = divmod(s, 3600)
    m_, sc = divmod(rem, 60)
    if use_hours or h > 0:
        return f"{h}:{m_:02d}:{sc:02d}"
    return f"{m_:02d}:{sc:02d}"


def clean_song_title(path: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0]
    cleaned = re.sub(r"\s*\[[A-Za-z0-9_-]{8,14}\]\s*$", "", stem).strip()
    return cleaned or stem


def _escape_drawtext(text: str) -> str:
    # Escape characters special to ffmpeg drawtext filter
    s = str(text or "")
    s = s.replace("\\", "/").replace(":", " -").replace("'", "").replace("%", "pct")
    s = re.sub(r"[\r\n\t]+", " ", s)
    return s.strip()[:72]


def _default_font_arg() -> str:
    if os.name == "nt":
        for cand in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"):
            if os.path.isfile(cand):
                # ffmpeg drawtext on Windows requires forward slashes and escaped drive colon
                return "fontfile='" + cand.replace("\\", "/").replace(":", "\\:") + "':"
    return ""


def build_copyright_test_video(
    song_paths: list[str],
    out_mp4: str,
    *,
    max_clip_sec: float | None = None,
    gap_sec: float = 1.0,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Build a compact YouTube Private Content ID test video (.mp4) + timestamped tracklist.

    Each song gets a crisp dark title card (index, title, artist/folder, timestamp) at 1 fps
    so the MP4 is tiny and uploads to YouTube Studio in seconds, matching
    https://github.com/MEZTKING/copyright-test-video.
    """
    valid = [os.path.abspath(p) for p in song_paths if p and os.path.isfile(p)]
    if not valid:
        raise ValueError("Add at least one existing audio file to build a copyright test video.")
    ffmpeg = _find_tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to build a copyright test video.")
    ffprobe = _find_tool("ffprobe")

    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    gap = max(0.0, min(5.0, float(gap_sec)))
    cap_sec = float(max_clip_sec) if (max_clip_sec is not None and max_clip_sec > 0) else None

    # 1. Measure durations & compute exact timestamps
    entries: list[dict] = []
    cursor = 0.0
    for idx, sp in enumerate(valid, 1):
        full_dur = probe_duration_sec(sp, ffprobe, ffmpeg)
        if full_dur <= 0:
            full_dur = 180.0
        play_dur = min(full_dur, cap_sec) if cap_sec else full_dur
        entries.append({
            "index": idx,
            "path": sp,
            "title": clean_song_title(sp),
            "folder": os.path.basename(os.path.dirname(sp)),
            "start_sec": cursor,
            "play_dur": play_dur,
            "end_sec": cursor + play_dur,
        })
        cursor += play_dur + (gap if idx < len(valid) else 0.0)

    total_sec = cursor
    use_hours = total_sec >= 3600.0
    lines = []
    for e in entries:
        ts = format_yt_timestamp(e["start_sec"], use_hours=use_hours)
        end_ts = format_yt_timestamp(e["end_sec"], use_hours=use_hours)
        lines.append(f"{ts}  {e['title']}  ({e['folder']})  [{ts}–{end_ts}]")
    tracklist_text = "\n".join(lines)

    # 2. Render each song segment as a tiny 1-fps 1280x720 H.264 + AAC clip, then stream-concat!
    stage = tempfile.mkdtemp(prefix="mcsm-cpytest-")
    font_arg = _default_font_arg()
    part_mp4 = out_mp4 + ".part.mp4"
    try:
        seg_files: list[str] = []
        n_tot = len(entries)
        for i, e in enumerate(entries):
            prog_mod.report(i, n_tot, f"Encoding {i + 1}/{n_tot}: {e['title'][:40]}")
            if progress:
                try:
                    progress(i, n_tot, f"Encoding {i + 1}/{n_tot}: {e['title'][:40]}")
                except Exception:
                    pass
            seg = os.path.join(stage, f"seg_{i:03d}.mp4")
            ts_str = format_yt_timestamp(e["start_sec"], use_hours=use_hours)
            end_str = format_yt_timestamp(e["end_sec"], use_hours=use_hours)
            t1 = _escape_drawtext(f"{e['index']:02d} / {n_tot:02d}   YOUTUBE COPYRIGHT TEST")
            t2 = _escape_drawtext(e["title"])
            t3 = _escape_drawtext(f"{e['folder']}   |   {ts_str} to {end_str}")
            seg_dur = e["play_dur"] + (gap if i < n_tot - 1 else 0.0)

            vf = (
                f"drawtext={font_arg}text='{t1}':fontcolor=#f0803c:fontsize=26:x=(w-text_w)/2:y=h*0.30,"
                f"drawtext={font_arg}text='{t2}':fontcolor=#ffffff:fontsize=46:x=(w-text_w)/2:y=h*0.45,"
                f"drawtext={font_arg}text='{t3}':fontcolor=#9aa3b0:fontsize=26:x=(w-text_w)/2:y=h*0.60"
            )
            af = f"apad=whole_dur={seg_dur:.3f}" if (i < n_tot - 1 and gap > 0) else "anull"
            cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", f"color=c=#12151a:s=1280x720:r=1:d={seg_dur:.3f}",
            ]
            if cap_sec:
                cmd += ["-t", f"{e['play_dur']:.3f}"]
            cmd += [
                "-i", e["path"],
                "-map", "0:v:0", "-map", "1:a:0",
                "-vf", vf,
                "-af", af,
                "-t", f"{seg_dur:.3f}",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-crf", "28", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-shortest", seg,
            ]
            res = prog_mod.run_cancellable(cmd, timeout=180, creationflags=_WIN_NO_WINDOW)
            if res.returncode != 0 or not os.path.isfile(seg):
                raise RuntimeError(f"Failed encoding '{e['title']}': {res.stderr.strip()[:240]}")
            seg_files.append(seg)

        prog_mod.report(n_tot, n_tot, "Joining segments into final MP4…")
        if progress:
            try:
                progress(n_tot, n_tot, "Joining segments into final MP4…")
            except Exception:
                pass

        if len(seg_files) == 1:
            shutil.copy2(seg_files[0], part_mp4)
        else:
            list_txt = os.path.join(stage, "concat.txt")
            with open(list_txt, "w", encoding="utf-8") as fh:
                for sf in seg_files:
                    safe_p = sf.replace("\\", "/").replace("'", "'\\''")
                    fh.write(f"file '{safe_p}'\n")
            res = prog_mod.run_cancellable(
                [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                 "-f", "concat", "-safe", "0", "-i", list_txt,
                 "-c", "copy", "-movflags", "+faststart", part_mp4],
                timeout=120, creationflags=_WIN_NO_WINDOW,
            )
            if res.returncode != 0 or not os.path.isfile(part_mp4):
                raise RuntimeError(f"Failed joining test video: {res.stderr.strip()[:240]}")

        os.replace(part_mp4, out_mp4)

        # Save companion timestamped tracklist right beside the MP4
        tl_path = os.path.splitext(out_mp4)[0] + " - Tracklist.txt"
        with open(tl_path, "w", encoding="utf-8") as fh:
            fh.write("YOUTUBE COPYRIGHT TEST TRACKLIST\n")
            fh.write("Upload the companion MP4 to YouTube Studio as PRIVATE, wait for Checks -> See details,\n")
            fh.write("then mark each song Safe / Claimed / Blocked in MCSM -> Suggest Music / Copyright Test.\n")
            fh.write("Web tool: " + WEB_TOOL_URL + "\n")
            fh.write("=" * 72 + "\n\n")
            fh.write(tracklist_text + "\n")

        db = load_db()
        db["last_video"] = os.path.abspath(out_mp4)
        save_db(db)

        return {
            "video": os.path.abspath(out_mp4),
            "tracklist_file": os.path.abspath(tl_path),
            "tracklist_text": tracklist_text,
            "entries": entries,
            "total_sec": round(total_sec, 1),
            "over_15_min": total_sec > 15 * 60,
            "size_mb": round(os.path.getsize(out_mp4) / (1024 * 1024), 2),
        }
    finally:
        if os.path.exists(part_mp4):
            try:
                os.remove(part_mp4)
            except OSError:
                pass
        shutil.rmtree(stage, ignore_errors=True)


# ---------------------------------------------------------------------------
# Smart "Useful Music" Batch Selector & Multi-MP4 Batch Test Builder
# ---------------------------------------------------------------------------

BATCH_PRESETS: tuple[tuple[str, str], ...] = (
    ("montage_useful", "⭐ Most Useful for Montage (Master Plans + Top picks across all 7 vibes)"),
    ("game_ost", "🎮 Game & Instrumental OSTs (Highest YouTube Safe chance)"),
    ("peaceful_outro", "🕊 Peaceful & Outro Candidates (Chill / Emotional)"),
    ("epic_hype", "🔥 Epic, Hype & Climax Candidates (Action / Boss / Pop-Off)"),
    ("current_view", "📋 Current Filtered Music Library View (All visible untested)"),
)


def suggest_useful_tracks_for_batch(
    preset: str = "montage_useful",
    *,
    limit: int = 36,
    music_index: dict | None = None,
    db: dict | None = None,
    visible_rows: list[dict] | None = None,
    priority_paths: list[str] | None = None,
) -> list[dict]:
    """Select the highest-value untested, non-ignored tracks for batch YouTube Content ID testing.

    Returns a list of ``{"path", "title", "category", "vibe", "duration_sec", "reason"}`` dicts.
    """
    from . import music_match as mm

    idx = music_index if music_index is not None else mm.load_index()
    cdb = db if db is not None else load_db()
    prefs = mm.load_prefs()
    fav_set = set(prefs.get("favorites") or [])
    cap_n = max(1, int(limit or 36))

    tracks_by_key: dict[str, dict] = {}
    for tr in (idx.get("tracks") or {}).values():
        p = str(tr.get("path") or "")
        if not p or not os.path.isfile(p):
            continue
        if is_ignored(p, cdb) or mm.is_folder_ignored(p):
            continue
        if get_status(p, cdb)["status"] != STATUS_UNTESTED:
            continue
        tracks_by_key[_norm_key(p)] = tr

    picked: list[dict] = []
    seen: set[str] = set()

    def _add(p: str, reason: str, tr_hint: dict | None = None) -> bool:
        if len(picked) >= cap_n or not p or not os.path.isfile(p):
            return False
        k = _norm_key(p)
        if k in seen or is_ignored(p, cdb) or mm.is_folder_ignored(p):
            return False
        if get_status(p, cdb)["status"] != STATUS_UNTESTED:
            return False
        tr = tr_hint or tracks_by_key.get(k) or {}
        seen.add(k)
        picked.append({
            "path": os.path.abspath(p),
            "title": str(tr.get("title") or clean_song_title(p)).strip(),
            "category": str(tr.get("category") or os.path.basename(os.path.dirname(p)) or "Music").strip(),
            "vibe": str(tr.get("top_vibe") or tr.get("vibe") or "adventure").lower(),
            "duration_sec": float(tr.get("duration_sec") or 0.0) or 180.0,
            "reason": reason,
        })
        return True

    # Mode: Current filtered library view
    if preset == "current_view" and visible_rows is not None:
        for r in visible_rows:
            _add(r.get("path") or "", f"Library ({r.get('category') or 'Music'})", tr_hint=r)
            if len(picked) >= cap_n:
                break
        return picked

    # 1. Always prioritize untested songs already used in Master Plans / Flashback / Montage for 'montage_useful'
    if preset == "montage_useful":
        for p in (priority_paths or []):
            _add(p, "In Active Plan / Edit")
        # Also scan saved Master Plans automatically
        try:
            from . import masterplan as mp_mod
            for plan in mp_mod.list_plans():
                for sp in mp_mod.collect_plan_songs(plan):
                    _add(sp, f"Master Plan ({plan.get('name', 'Plan')[:18]})")
        except Exception:
            pass
        # Also boost user's starred Favorites
        for k, tr in tracks_by_key.items():
            if k in fav_set:
                _add(tr["path"], "★ Starred Favorite", tr_hint=tr)

    all_cands = list(tracks_by_key.values())
    if not all_cands:
        return picked

    def _quality_bonus(tr: dict) -> float:
        cat = str(tr.get("category") or "").lower()
        inst = float(tr.get("instrumental") or 0.0)
        b = inst * 6.0
        if "game" in cat or "movie" in cat:
            b += 7.0
        elif "anime" in cat or "rock" in cat:
            b += 3.5
        if _norm_key(tr.get("path") or "") in fav_set:
            b += 15.0
        dur = float(tr.get("duration_sec") or 0.0)
        if 90.0 <= dur <= 360.0:
            b += 4.0
        return b

    if preset == "game_ost":
        scored = []
        for tr in all_cands:
            cat = str(tr.get("category") or "").lower()
            inst = float(tr.get("instrumental") or 0.0)
            top_v = max((tr.get("vibes") or {}).values(), default=50.0)
            sc = top_v + inst * 25.0 + (22.0 if "game" in cat else (12.0 if "movie" in cat else 0.0))
            scored.append((sc, tr))
        scored.sort(key=lambda x: x[0], reverse=True)
        for _sc, tr in scored:
            if not _add(tr["path"], f"Game/OST ({tr.get('category') or 'Inst'})", tr_hint=tr):
                if len(picked) >= cap_n:
                    break
        return picked

    if preset == "peaceful_outro":
        scored = []
        for tr in all_cands:
            v = tr.get("vibes") or {}
            sc = max(float(v.get("chill", 0.0)), float(v.get("emotional", 0.0))) + float(tr.get("instrumental") or 0.0) * 14.0 + _quality_bonus(tr) * 0.5
            scored.append((sc, tr))
        scored.sort(key=lambda x: x[0], reverse=True)
        for _sc, tr in scored:
            if not _add(tr["path"], "Peaceful / Outro", tr_hint=tr):
                if len(picked) >= cap_n:
                    break
        return picked

    if preset == "epic_hype":
        scored = []
        for tr in all_cands:
            v = tr.get("vibes") or {}
            sc = max(float(v.get("epic", 0.0)), float(v.get("hype", 0.0)), float(v.get("chaotic", 0.0)) * 0.92) + _quality_bonus(tr) * 0.5
            scored.append((sc, tr))
        scored.sort(key=lambda x: x[0], reverse=True)
        for _sc, tr in scored:
            if not _add(tr["path"], "Epic / Hype Climax", tr_hint=tr):
                if len(picked) >= cap_n:
                    break
        return picked

    # Default 'montage_useful': round-robin top picks across all 7 cinematic vibes so every scene type gets verified tracks!
    vibe_order = ("epic", "hype", "chill", "emotional", "adventure", "tense", "chaotic")
    ranked_by_vibe: dict[str, list[dict]] = {}
    for vid in vibe_order:
        ranked_by_vibe[vid] = sorted(
            all_cands,
            key=lambda tr, v_=vid: float((tr.get("vibes") or {}).get(v_, 0.0)) + _quality_bonus(tr),
            reverse=True,
        )
    cursors = {vid: 0 for vid in vibe_order}
    while len(picked) < cap_n:
        progressed = False
        for vid in vibe_order:
            if len(picked) >= cap_n:
                break
            lst = ranked_by_vibe[vid]
            while cursors[vid] < len(lst):
                tr = lst[cursors[vid]]
                cursors[vid] += 1
                if _add(tr["path"], f"Top {vid.title()}", tr_hint=tr):
                    progressed = True
                    break
        if not progressed:
            break
    return picked


def plan_copyright_batches(
    tracks: list[dict],
    *,
    max_batch_sec: float = 14.0 * 60.0,
    cap_sec: float | None = 60.0,
    gap_sec: float = 1.0,
) -> list[dict]:
    """Split *tracks* cleanly into YouTube-sized MP4 batches, computing exact timestamps per batch."""
    batches: list[dict] = []
    cur_items: list[dict] = []
    cur_sec = 0.0
    max_s = max(60.0, float(max_batch_sec))
    gap = max(0.0, float(gap_sec))
    cap = float(cap_sec) if (cap_sec is not None and cap_sec > 0) else None

    def _flush():
        nonlocal cur_items, cur_sec
        if not cur_items:
            return
        batches.append({
            "batch_num": len(batches) + 1,
            "items": cur_items,
            "paths": [it["path"] for it in cur_items],
            "total_sec": round(cur_sec, 1),
            "total_label": format_yt_timestamp(cur_sec),
        })
        cur_items = []
        cur_sec = 0.0

    for t in tracks:
        p = t.get("path") or ""
        if not p or not os.path.isfile(p):
            continue
        d_full = float(t.get("duration_sec") or 0.0) or 180.0
        d_play = min(d_full, cap) if cap else d_full
        need = d_play + (gap if cur_items else 0.0)
        if cur_items and cur_sec + need > max_s:
            _flush()
        start_s = cur_sec + (gap if cur_items else 0.0)
        cur_items.append({
            **t,
            "batch_num": len(batches) + 1,
            "start_sec": round(start_s, 1),
            "start_label": format_yt_timestamp(start_s),
            "play_dur": round(d_play, 1),
        })
        cur_sec = start_s + d_play
    _flush()
    return batches


def build_copyright_test_batches(
    tracks: list[dict],
    out_dir: str,
    *,
    max_batch_sec: float = 14.0 * 60.0,
    cap_sec: float | None = 60.0,
    gap_sec: float = 1.0,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Render one or more numbered YouTube Copyright Test MP4 batches + combined master tracklist."""
    batches = plan_copyright_batches(tracks, max_batch_sec=max_batch_sec, cap_sec=cap_sec, gap_sec=gap_sec)
    if not batches:
        raise ValueError("No valid untested songs selected to batch-build.")
    os.makedirs(out_dir, exist_ok=True)
    results: list[dict] = []
    combined_lines = [
        "MCSM SMART BATCH COPYRIGHT TEST — ALL TRACKLISTS",
        "Upload each Batch MP4 to YouTube Studio as PRIVATE. When a batch passes with 'No issues found',",
        "click '✅ Mark Untested Safe' in MCSM to approve all clean songs in 1 click!",
        "=" * 76,
        "",
    ]
    total_songs = sum(len(b["paths"]) for b in batches)
    done_songs = 0
    for b in batches:
        prog_mod.check()
        bnum = b["batch_num"]
        mp4_name = f"Copyright-Batch-{bnum:02d} ({len(b['paths'])} songs).mp4"
        mp4_path = os.path.join(out_dir, mp4_name)

        def _sub_prog(i, n, msg, bn=bnum, tot_b=len(batches), base_d=done_songs):
            if progress:
                progress(base_d + i, total_songs, f"Batch {bn}/{tot_b} — {msg}")

        res = build_copyright_test_video(
            b["paths"], mp4_path, max_clip_sec=cap_sec, gap_sec=gap_sec, progress=_sub_prog,
        )
        done_songs += len(b["paths"])
        results.append({**res, "batch_num": bnum})
        combined_lines += [
            f"--- BATCH {bnum:02d}: {mp4_name} ({res['size_mb']} MB, {format_yt_timestamp(res['total_sec'])}) ---",
            res["tracklist_text"],
            "",
        ]

    master_tl = os.path.join(out_dir, "ALL_BATCHES_TRACKLIST.txt")
    with open(master_tl, "w", encoding="utf-8") as fh:
        fh.write("\n".join(combined_lines))

    return {
        "out_dir": os.path.abspath(out_dir),
        "batches": results,
        "batch_count": len(results),
        "total_songs": total_songs,
        "master_tracklist_file": os.path.abspath(master_tl),
        "master_tracklist_text": "\n".join(combined_lines),
    }


def mark_untested_in_paths_safe(paths: list[str]) -> int:
    """Mark every currently-untested song in *paths* as ``✅ Safe`` (leaves Claimed/Blocked untouched)."""
    db = load_db()
    count = 0
    for p in paths:
        if not p:
            continue
        if get_status(p, db)["status"] == STATUS_UNTESTED:
            set_status(p, STATUS_SAFE)
            count += 1
    return count
