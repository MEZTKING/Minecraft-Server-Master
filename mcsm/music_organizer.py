"""Music Library Folder Inspector & Safe Music Organizer.

Lets creators:
1. Inspect every music root & subfolder with live track counts and toggle **Ignored Folders**
   (stored in ``music_prefs.json``; ignored folders stay untouched on disk and are hidden across
   Suggest Music, Copyright Test, Smart Batch Test, and Master Plan).
2. Organize their entire music library cleanly using 3 schemes:
   - **By Cinematic Vibe** (``01 - Epic & Boss``, ``02 - Hype & Triumph``, ..., ``06 - Chill & Peaceful Outro``)
   - **By Category → Artist** (``Game / Chris Christodoulou``, ``Anime / Hiroyuki Sawano``, ``Rock / Breaking Benjamin``)
   - **By YouTube Copyright Status** (``01 - Safe``, ``02 - Claimed (OK)``, ``03 - Region-Blocked``, ``04 - Untested``, ``05 - Blocked``)
3. Choose 3 execution modes (previewed first):
   - **Smart Hardlink Mirror** (default — 0 extra disk space on NTFS, originals untouched, zero broken Flashback links!)
   - **Copy to Organized Folder** (full standalone copies, originals untouched)
   - **Move In-Place + Reversible Undo** (moves files, writes ``undo_move_manifest.json``, updates MCSM index & verdicts)

Automatically detects cross-folder duplicates (preferring lossless ``.flac`` / ``.wav`` over ``.mp3``)
and writes a clean ``README - Music Index.txt`` beside the organized folders.
Pure Python standard library + internal ``mcsm`` helpers.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
from collections import Counter
from datetime import datetime, timezone
from typing import Callable

from . import copyright_test as cpy
from . import music_match as mm
from . import progress as prog_mod

ORGANIZE_SCHEMES: tuple[tuple[str, str], ...] = (
    ("vibe", "🎬 By Cinematic Vibe (01 Epic, 02 Hype, …, 06 Chill & Peaceful Outro)"),
    ("category_artist", "🎵 By Category → Artist (Clean Music Library)"),
    ("copyright", "🛡 By YouTube Copyright Status (Safe / Claimed / Region-Blocked / Untested / Blocked)"),
)

ORGANIZE_MODES: tuple[tuple[str, str], ...] = (
    ("hardlink", "🔗 Smart Mirror via Hardlinks (0 extra space, originals & Flashback links untouched)"),
    ("copy", "📋 Copy into Organized Folder (originals untouched)"),
    ("move", "🚚 Move Files + Re-link MCSM Index (reversible with 1-click Undo)"),
)

_VIBE_FOLDERS: dict[str, str] = {
    "epic": "01 - Epic & Boss",
    "hype": "02 - Hype & Triumph",
    "emotional": "03 - Emotional & Sad",
    "adventure": "04 - Adventure & Exploration",
    "tense": "05 - Tense & Dark",
    "chill": "06 - Chill & Peaceful Outro",
    "chaotic": "07 - Chaotic & Funny",
}

_CPY_FOLDERS: dict[str, str] = {
    cpy.STATUS_SAFE: "01 - Safe (No Claim)",
    cpy.STATUS_CLAIMED: "02 - Claimed (Watchable OK)",
    cpy.STATUS_REGION_BLOCKED: "03 - Region-Blocked (Check Countries)",
    cpy.STATUS_UNTESTED: "04 - Untested",
    cpy.STATUS_BLOCKED: "05 - Blocked Worldwide (Avoid)",
}

_EXT_QUALITY: dict[str, int] = {
    ".flac": 5, ".wav": 5, ".m4a": 3, ".opus": 3, ".ogg": 3, ".mp3": 2, ".aac": 2, ".wma": 1,
}


def _safe_dir_part(name: str, fallback: str = "Other", max_len: int = 48) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(name or "")).strip(" .")
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or fallback)[:max_len].strip(" .") or fallback


def _dedupe_key(title: str, artist: str = "") -> str:
    s = re.sub(r"\s*\[[A-Za-z0-9_-]{8,14}\]\s*$", "", str(title or ""))
    s = re.sub(r"^\d{1,3}[\s._-]+", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    a = re.sub(r"[^a-z0-9]+", " ", str(artist or "").lower()).strip()
    return f"{s}|{a[:24]}" if len(s) >= 3 else ""


def undo_manifest_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "mcsm")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "music_organize_undo.json")


def list_music_folders_tree(roots: list[str] | None = None) -> list[dict]:
    """Scan configured music root folders and return every directory containing audio (top-level + subfolders)."""
    prefs = mm.load_prefs()
    scan_roots = list(roots) if roots is not None else list(prefs.get("folders") or mm.default_music_folders())
    ign_list = mm.get_ignored_folders()

    direct_counts: Counter = Counter()
    total_counts: Counter = Counter()
    dir_meta: dict[str, tuple[str, int]] = {}  # abs_dir -> (root, depth)

    for root in scan_roots:
        if not root or not os.path.isdir(root):
            continue
        aroot = os.path.abspath(root)
        for dirpath, dirnames, files in os.walk(aroot):
            # Skip MCSM's own organized mirror folders so they don't clutter the folder list
            dirnames[:] = sorted(d for d in dirnames if not d.lower().startswith("_organized"))
            ap = os.path.abspath(dirpath)
            rel = os.path.relpath(ap, aroot)
            depth = 0 if rel == "." else len(rel.split(os.sep))
            n_audio = sum(1 for f in files if os.path.splitext(f)[1].lower() in mm.AUDIO_EXTS)
            if depth <= 2 or n_audio > 0:
                dir_meta[ap] = (aroot, depth)
            if n_audio > 0:
                direct_counts[ap] += n_audio
                # Propagate counts up to parent folders inside aroot
                cur = ap
                while True:
                    total_counts[cur] += n_audio
                    if os.path.normcase(cur) == os.path.normcase(aroot):
                        break
                    par = os.path.dirname(cur)
                    if not par or par == cur:
                        break
                    cur = par

    rows: list[dict] = []
    for ap, (aroot, depth) in sorted(dir_meta.items(), key=lambda x: (os.path.normcase(x[1][0]), os.path.normcase(x[0]))):
        tot = int(total_counts.get(ap, 0))
        if depth > 0 and tot == 0:
            continue
        rel = os.path.relpath(ap, aroot)
        disp = os.path.basename(aroot) if rel == "." else ("  " * (depth - 1) + "↳ " + rel)
        ign_direct = any(os.path.normcase(ap) == x for x in ign_list)
        ign_any = mm.is_folder_ignored(ap, ign_list)
        rows.append({
            "path": ap,
            "root": aroot,
            "rel": rel,
            "display": disp,
            "depth": depth,
            "direct_tracks": int(direct_counts.get(ap, 0)),
            "total_tracks": tot,
            "ignored": ign_any,
            "ignored_direct": ign_direct,
            "status_label": "🙈 Ignored" if ign_direct else ("🙈 Ignored (parent)" if ign_any else "✅ Active"),
        })
    return rows


def default_organized_dir(scheme: str = "vibe") -> str:
    roots = mm.default_music_folders()
    base = roots[0] if roots else os.path.join(os.path.expanduser("~"), "Music")
    tag = {"vibe": "_Organized by Vibe", "category_artist": "_Organized by Category", "copyright": "_Organized by YouTube Safety"}.get(scheme, "_Organized Music")
    return os.path.join(base, tag)


def plan_music_organization(
    *,
    scheme: str = "vibe",
    mode: str = "hardlink",
    target_dir: str = "",
    skip_ignored: bool = True,
    dedupe: bool = True,
    music_index: dict | None = None,
    cpy_db: dict | None = None,
) -> dict:
    """Build a dry-run preview plan mapping every local music track to its clean organized destination."""
    idx = music_index if music_index is not None else mm.load_index()
    cdb = cpy_db if cpy_db is not None else cpy.load_db()
    ign_folders = mm.get_ignored_folders()
    out_root = os.path.abspath(target_dir or default_organized_dir(scheme))

    raw_tracks = [
        tr for tr in (idx.get("tracks") or {}).values()
        if isinstance(tr, dict) and tr.get("path") and os.path.isfile(tr["path"])
    ]
    # Sort best-quality extensions first so dedupe keeps FLAC/WAV over lower-bitrate MP3 duplicates
    raw_tracks.sort(key=lambda tr: (
        -_EXT_QUALITY.get(os.path.splitext(tr["path"])[1].lower(), 0),
        -float(tr.get("size") or 0),
        os.path.normcase(tr["path"]),
    ))

    items: list[dict] = []
    seen_dedupe: dict[str, str] = {}
    used_dests: set[str] = set()
    folder_counts: Counter = Counter()
    dup_count = 0
    ignored_count = 0
    active_count = 0

    for tr in raw_tracks:
        src = os.path.abspath(tr["path"])
        title = str(tr.get("title") or cpy.clean_song_title(src)).strip()
        artist = str(tr.get("artist") or "").strip()
        cat = str(tr.get("category") or os.path.basename(os.path.dirname(src)) or "Other").strip()
        top_vibe = str(tr.get("top_vibe") or "adventure").lower()
        st_info = cpy.get_status(src, cdb)
        st = st_info["status"]

        if skip_ignored and (mm.is_folder_ignored(src, ign_folders) or cpy.is_ignored(src, cdb)):
            ignored_count += 1
            continue

        # Duplicate check across messy dump folders (e.g. Sockseek vs Anime Music)
        dk = _dedupe_key(title, artist)
        if dedupe and dk and dk in seen_dedupe:
            dup_count += 1
            items.append({
                "src": src,
                "dst": "",
                "rel_folder": "—",
                "title": title,
                "artist": artist,
                "vibe": top_vibe,
                "copyright_label": st_info["label"],
                "action": "skip_duplicate",
                "note": f"Duplicate of {os.path.basename(seen_dedupe[dk])}",
            })
            continue
        if dk:
            seen_dedupe[dk] = src

        # Compute clean relative folder according to chosen scheme
        if scheme == "copyright":
            rel_folder = _CPY_FOLDERS.get(st, _CPY_FOLDERS[cpy.STATUS_UNTESTED])
        elif scheme == "category_artist":
            cat_part = _safe_dir_part(cat, "Other")
            art_part = _safe_dir_part(artist or os.path.basename(os.path.dirname(src)), "Various Artists")
            rel_folder = os.path.join(cat_part, art_part)
        else:
            rel_folder = _VIBE_FOLDERS.get(top_vibe, _VIBE_FOLDERS["adventure"])

        fname = os.path.basename(src)
        cand_dst = os.path.join(out_root, rel_folder, fname)
        # Disambiguate colliding filenames cleanly
        base_stem, ext = os.path.splitext(fname)
        n = 2
        while os.path.normcase(cand_dst) in used_dests:
            cand_dst = os.path.join(out_root, rel_folder, f"{base_stem} ({n}){ext}")
            n += 1
        used_dests.add(os.path.normcase(cand_dst))

        same_loc = os.path.normcase(src) == os.path.normcase(cand_dst)
        action = "already_there" if same_loc else mode
        if not same_loc:
            active_count += 1
        folder_counts[rel_folder] += 1

        items.append({
            "src": src,
            "dst": cand_dst,
            "rel_folder": rel_folder,
            "title": title,
            "artist": artist,
            "vibe": top_vibe,
            "copyright_label": st_info["label"],
            "action": action,
            "note": os.path.basename(os.path.dirname(src)),
        })

    return {
        "scheme": scheme,
        "mode": mode,
        "target_dir": out_root,
        "items": items,
        "active_count": active_count,
        "duplicate_count": dup_count,
        "ignored_count": ignored_count,
        "folder_counts": dict(folder_counts.most_common()),
    }


def apply_music_organization(
    plan: dict,
    *,
    progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    """Execute a planned music organization (hardlink mirror, copy, or reversible move)."""
    items = [it for it in (plan.get("items") or []) if it.get("action") in ("hardlink", "copy", "move") and it.get("dst")]
    mode = plan.get("mode") or "hardlink"
    out_root = plan.get("target_dir") or ""
    if not items:
        raise ValueError("Nothing to organize — all active tracks are already in place or filtered out.")
    os.makedirs(out_root, exist_ok=True)

    done = 0
    linked = 0
    copied = 0
    moved = 0
    errors: list[str] = []
    undo_moves: list[dict] = []
    remap: dict[str, str] = {}
    tot = len(items)

    cancelled = False
    for i, it in enumerate(items):
        if prog_mod.is_cancelled(cancel_event):
            cancelled = True
            break
        src = it["src"]
        dst = it["dst"]
        if not os.path.isfile(src):
            continue
        if progress and (i % 15 == 0 or i == tot - 1):
            progress(i + 1, tot, f"[{i + 1}/{tot}] {mode.title()}: {it['title'][:38]}")
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst):
                # If already hardlinked to exact same file, count as done cleanly
                try:
                    if os.path.samefile(src, dst):
                        done += 1
                        continue
                except OSError:
                    pass
                # Avoid overwriting an unrelated existing file
                stem, ext = os.path.splitext(dst)
                k = 2
                while os.path.exists(f"{stem} ({k}){ext}"):
                    k += 1
                dst = f"{stem} ({k}){ext}"

            if mode == "hardlink":
                try:
                    os.link(src, dst)
                    linked += 1
                except OSError:
                    shutil.copy2(src, dst)
                    copied += 1
            elif mode == "copy":
                shutil.copy2(src, dst)
                copied += 1
            elif mode == "move":
                shutil.move(src, dst)
                moved += 1
                undo_moves.append({"src": src, "dst": dst})
                remap[os.path.normcase(os.path.abspath(src))] = os.path.abspath(dst)
            done += 1
        except Exception as exc:
            errors.append(f"{os.path.basename(src)}: {exc}")

    # If files were moved in-place, save undo manifest & cleanly re-link MCSM caches so zero data is lost!
    if mode == "move" and undo_moves:
        up = undo_manifest_path()
        with open(up + ".part", "w", encoding="utf-8") as fh:
            json.dump({
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "target_dir": out_root,
                "moves": undo_moves,
            }, fh, indent=2)
        os.replace(up + ".part", up)
        _relink_moved_paths(remap)

    # Write a helpful README - Music Index.txt inside the organized root
    readme_p = os.path.join(out_root, "README - Music Index.txt")
    lines = [
        f"MCSM ORGANIZED MUSIC LIBRARY ({plan.get('scheme', 'vibe').upper()})",
        f"Mode: {mode}   |   Organized: {done} track(s)   |   Duplicates skipped: {plan.get('duplicate_count', 0)}",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "=" * 72,
        "",
        "FOLDERS:",
    ]
    for fld, cnt in (plan.get("folder_counts") or {}).items():
        lines.append(f"  {fld:45s} : {cnt} tracks")
    if mode == "hardlink":
        lines += [
            "",
            "NOTE: This folder uses NTFS hardlinks (0 extra disk space!). Your original files in",
            "F:\\Rakib\\Music remain untouched, so Flashback Studio & Master Plans keep working.",
        ]
    elif mode == "move":
        lines += [
            "",
            "NOTE: Files were moved here. You can revert every move in 1 click via MCSM ->",
            "Folders & Organize -> '↩ Undo Last Move'.",
        ]
    with open(readme_p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    return {
        "target_dir": out_root,
        "readme": readme_p,
        "done": done,
        "linked": linked,
        "copied": copied,
        "moved": moved,
        "duplicates_skipped": int(plan.get("duplicate_count") or 0),
        "errors": errors,
        "cancelled": cancelled,
    }


def _relink_moved_paths(remap: dict[str, str]) -> None:
    """Update ``music_index.json`` and ``music_copyright.json`` after an in-place move."""
    if not remap:
        return
    # Update music_index.json
    try:
        idx = mm.load_index()
        tracks = idx.get("tracks") or {}
        new_tracks: dict[str, dict] = {}
        for k, tr in tracks.items():
            old_p = str(tr.get("path") or "")
            nk = os.path.normcase(os.path.abspath(old_p)) if old_p else k
            if nk in remap:
                np = remap[nk]
                tr = {**tr, "path": np, "name": os.path.basename(np)}
                new_tracks[os.path.normcase(np)] = tr
            else:
                new_tracks[k] = tr
        idx["tracks"] = new_tracks
        mm.save_index(idx)
    except Exception:
        pass
    # Update music_copyright.json
    try:
        db = cpy.load_db()
        db["queue"] = [remap.get(os.path.normcase(os.path.abspath(p)), p) for p in (db.get("queue") or [])]
        statuses = db.get("statuses") or {}
        for old_k, new_p in remap.items():
            if old_k in statuses:
                statuses[os.path.normcase(new_p)] = statuses[old_k]
        cpy.save_db(db)
    except Exception:
        pass


def undo_last_move() -> dict:
    """Revert the most recent in-place Move organization cleanly back to every original path."""
    up = undo_manifest_path()
    if not os.path.isfile(up):
        raise FileNotFoundError("No previous in-place music Move found to undo.")
    with open(up, encoding="utf-8") as fh:
        doc = json.load(fh)
    moves = list(doc.get("moves") or [])
    restored = 0
    errors: list[str] = []
    remap: dict[str, str] = {}
    for mv in reversed(moves):
        orig_src = mv.get("src") or ""
        cur_dst = mv.get("dst") or ""
        if not cur_dst or not orig_src or not os.path.isfile(cur_dst):
            continue
        try:
            os.makedirs(os.path.dirname(orig_src), exist_ok=True)
            shutil.move(cur_dst, orig_src)
            restored += 1
            remap[os.path.normcase(os.path.abspath(cur_dst))] = os.path.abspath(orig_src)
        except Exception as exc:
            errors.append(f"{os.path.basename(cur_dst)}: {exc}")
    if remap:
        _relink_moved_paths(remap)
    try:
        os.remove(up)
    except OSError:
        pass
    return {"restored": restored, "errors": errors}
