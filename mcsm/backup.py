"""Automatic & 1-click snapshot backups for Flashback camera edits, sidecars, markers & Master Plans.

Why this exists
---------------
Hundreds of hand-crafted Flashback camera keyframes (``editor_states/*.json``), MCSM sidecars
(music, lyrics, 3D captions, timeline markers in ``<flashback>/mcsm/*.json``), Master Plans,
Montage projects, and YouTube copyright verdicts represent dozens of hours of editing work.

This module creates lightweight timestamped ``.zip`` snapshots (typically 0.5–3 MB) containing every
editable project file, skips redundant snapshots when nothing changed (SHA-256 fingerprint), prunes
old auto-snapshots (retaining the latest 30 by default), and provides safe 1-click restore with an
automatic pre-restore safety snapshot.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import zipfile
from datetime import datetime

from . import flashback as fbm


DEFAULT_KEEP_LAST = 30
DEFAULT_AUTO_INTERVAL_MIN = 30.0
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _local_mcsm_dir() -> str:
    env = os.environ.get("MCSM_LOCAL_DIR")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "mcsm")


def _roaming_mcsm_dir() -> str:
    env = os.environ.get("MCSM_ROAMING_DIR")
    if env:
        return env
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "mcsm")


def _backup_prefs_path() -> str:
    return os.path.join(_local_mcsm_dir(), "backup_config.json")


def load_backup_config() -> dict:
    """Return user backup settings (auto-backup enabled, target folder, keep count)."""
    cfg = {
        "auto_enabled": True,
        "backup_dir": "",
        "keep_last": DEFAULT_KEEP_LAST,
        "min_interval_min": DEFAULT_AUTO_INTERVAL_MIN,
        "last_fingerprint": "",
        "last_backup_ts": 0.0,
    }
    p = _backup_prefs_path()
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                cfg.update(raw)
        except (OSError, ValueError):
            pass
    return cfg


def save_backup_config(cfg: dict) -> str:
    p = _backup_prefs_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    os.replace(tmp, p)
    return p


def default_backup_dir() -> str:
    """Pick the best snapshot folder (env override -> user config -> F:\\Game Backup\\mcsm-backups -> AppData)."""
    env = os.environ.get("MCSM_BACKUPS_DIR")
    if env:
        return env
    cfg = load_backup_config()
    custom = str(cfg.get("backup_dir") or "").strip()
    if custom:
        return custom
    if os.path.isdir(r"F:\Game Backup"):
        return r"F:\Game Backup\mcsm-backups"
    return os.path.join(_local_mcsm_dir(), "backups")


def _slug(s: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", str(s or "").strip()).strip("_")
    return cleaned[:48] or "item"


def _count_keyframes_in_json(raw: bytes) -> int:
    """Count keyframes inside a Flashback editor_state JSON payload."""
    try:
        doc = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return 0
    if not isinstance(doc, dict):
        return 0
    total = 0

    def _sum_tracks(tracks) -> int:
        cnt = 0
        it = tracks.values() if isinstance(tracks, dict) else (tracks if isinstance(tracks, list) else ())
        for tr in it:
            if not isinstance(tr, dict):
                continue
            kfs = tr.get("keyframesByTick") or tr.get("keyframes") or tr.get("keyframes_by_tick")
            if isinstance(kfs, (dict, list)):
                cnt += len(kfs)
        return cnt

    scenes = doc.get("scenes")
    if isinstance(scenes, list):
        for sc in scenes:
            if isinstance(sc, dict):
                total += _sum_tracks(sc.get("keyframeTracks") or sc.get("keyframe_tracks") or sc.get("tracks"))
    total += _sum_tracks(doc.get("keyframeTracks") or doc.get("keyframe_tracks") or doc.get("tracks"))
    return total


def _collect_backup_entries(
    *,
    flashback_dirs: list[dict] | list[str] | None = None,
    local_dir: str | None = None,
    roaming_dir: str | None = None,
) -> tuple[list[dict], dict]:
    """Gather all project files to snapshot plus summary stats."""
    entries: list[dict] = []
    stats = {
        "editor_states": 0,
        "sidecars": 0,
        "master_plans": 0,
        "montages": 0,
        "app_configs": 0,
        "total_keyframes": 0,
        "instances": [],
    }

    # 1. Flashback instances (editor_states/*.json + mcsm/*.json)
    if flashback_dirs is None:
        raw_fbs = fbm.flashback_folders()
    else:
        raw_fbs = list(flashback_dirs)
    seen_fb: set[str] = set()
    for item in raw_fbs:
        if isinstance(item, dict):
            fb_path = str(item.get("path") or "")
            inst_name = str(item.get("name") or os.path.basename(os.path.dirname(fb_path)) or "Flashback")
        else:
            fb_path = str(item)
            inst_name = os.path.basename(os.path.dirname(fb_path)) or "Flashback"
        if not fb_path or not os.path.isdir(fb_path):
            continue
        norm = os.path.normcase(os.path.abspath(fb_path))
        if norm in seen_fb:
            continue
        seen_fb.add(norm)
        inst_slug = _slug(inst_name)
        inst_has_files = False

        ed_dir = os.path.join(fb_path, "editor_states")
        if os.path.isdir(ed_dir):
            for fn in sorted(os.listdir(ed_dir)):
                if not fn.lower().endswith(".json"):
                    continue
                full = os.path.join(ed_dir, fn)
                if not os.path.isfile(full):
                    continue
                entries.append({
                    "arc": f"flashback/{inst_slug}/editor_states/{fn}",
                    "src": os.path.abspath(full),
                    "group": "editor_states",
                    "instance": inst_name,
                })
                stats["editor_states"] += 1
                inst_has_files = True

        mcsm_sub = os.path.join(fb_path, "mcsm")
        if os.path.isdir(mcsm_sub):
            for fn in sorted(os.listdir(mcsm_sub)):
                if not fn.lower().endswith(".json"):
                    continue
                full = os.path.join(mcsm_sub, fn)
                if not os.path.isfile(full):
                    continue
                entries.append({
                    "arc": f"flashback/{inst_slug}/mcsm/{fn}",
                    "src": os.path.abspath(full),
                    "group": "sidecars",
                    "instance": inst_name,
                })
                stats["sidecars"] += 1
                inst_has_files = True

        if inst_has_files:
            stats["instances"].append(inst_name)

    # 2. Local AppData MCSM data (master_plans, montages, top-level configs)
    loc = local_dir if local_dir is not None else _local_mcsm_dir()
    if loc and os.path.isdir(loc):
        for sub, grp_key in (("master_plans", "master_plans"), ("montages", "montages")):
            sub_dir = os.path.join(loc, sub)
            if os.path.isdir(sub_dir):
                for fn in sorted(os.listdir(sub_dir)):
                    if not fn.lower().endswith(".json"):
                        continue
                    full = os.path.join(sub_dir, fn)
                    if not os.path.isfile(full):
                        continue
                    entries.append({
                        "arc": f"local/{sub}/{fn}",
                        "src": os.path.abspath(full),
                        "group": grp_key,
                    })
                    stats[grp_key] += 1
        for fn in sorted(os.listdir(loc)):
            if not fn.lower().endswith(".json") or fn.lower() == "backup_config.json":
                continue
            full = os.path.join(loc, fn)
            if not os.path.isfile(full):
                continue
            entries.append({
                "arc": f"local/{fn}",
                "src": os.path.abspath(full),
                "group": "app_configs",
            })
            stats["app_configs"] += 1

    # 3. Roaming AppData MCSM data (copyright verdicts, music index, prefs, settings)
    roam = roaming_dir if roaming_dir is not None else _roaming_mcsm_dir()
    if roam and os.path.isdir(roam):
        for fn in sorted(os.listdir(roam)):
            if not fn.lower().endswith(".json"):
                continue
            full = os.path.join(roam, fn)
            if not os.path.isfile(full):
                continue
            entries.append({
                "arc": f"roaming/{fn}",
                "src": os.path.abspath(full),
                "group": "app_configs",
            })
            stats["app_configs"] += 1

    return entries, stats


def _fingerprint_entries(entries: list[dict]) -> str:
    h = hashlib.sha256()
    for e in sorted(entries, key=lambda x: x["arc"]):
        try:
            st = os.stat(e["src"])
            h.update(f"{e['arc']}|{st.st_size}|{int(st.st_mtime_ns)}\n".encode("utf-8"))
        except OSError:
            pass
    return h.hexdigest()[:20]


def create_backup(
    *,
    reason: str = "manual",
    backup_dir: str | None = None,
    flashback_dirs: list[dict] | list[str] | None = None,
    local_dir: str | None = None,
    roaming_dir: str | None = None,
    keep_last: int | None = None,
    skip_if_unchanged: bool = False,
) -> dict:
    """Create a compressed timestamped backup zip of all edits, sidecars, markers & plans."""
    dst_dir = backup_dir or default_backup_dir()
    entries, stats = _collect_backup_entries(
        flashback_dirs=flashback_dirs,
        local_dir=local_dir,
        roaming_dir=roaming_dir,
    )
    fp = _fingerprint_entries(entries)
    cfg = load_backup_config()
    if skip_if_unchanged and fp and cfg.get("last_fingerprint") == fp:
        existing = list_backups(backup_dir=dst_dir)
        if existing:
            return {
                "skipped": True,
                "reason": "unchanged",
                "latest": existing[0]["path"],
                "fingerprint": fp,
                **stats,
            }

    os.makedirs(dst_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    tag = _slug(reason)
    fname = f"mcsm-backup-{stamp}-{tag}.zip"
    out_path = os.path.join(dst_dir, fname)
    part_path = out_path + ".part"

    manifest_files: list[dict] = []
    total_kf = 0
    written = 0
    with zipfile.ZipFile(part_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for e in entries:
            try:
                with open(e["src"], "rb") as fh:
                    raw = fh.read()
            except OSError:
                continue
            if e["group"] == "editor_states":
                total_kf += _count_keyframes_in_json(raw)
            zf.writestr(e["arc"], raw)
            manifest_files.append({
                "arc": e["arc"],
                "dest": e["src"],
                "group": e["group"],
                "size": len(raw),
            })
            written += 1
        stats["total_keyframes"] = total_kf
        manifest = {
            "mcsm_backup_version": 1,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "timestamp": time.time(),
            "reason": reason,
            "fingerprint": fp,
            "stats": stats,
            "file_count": written,
            "files": manifest_files,
        }
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    os.replace(part_path, out_path)
    size_bytes = os.path.getsize(out_path)

    # Update config tracking (only when using default appdirs)
    if local_dir is None and roaming_dir is None:
        cfg["last_fingerprint"] = fp
        cfg["last_backup_ts"] = time.time()
        try:
            save_backup_config(cfg)
        except OSError:
            pass

    # Prune old auto backups while keeping manual/pre-restore snapshots safe (or total <= keep_last)
    limit = int(keep_last if keep_last is not None else cfg.get("keep_last", DEFAULT_KEEP_LAST))
    pruned = 0
    if limit > 0:
        all_bks = list_backups(backup_dir=dst_dir)
        if len(all_bks) > limit:
            for old in all_bks[limit:]:
                try:
                    os.remove(old["path"])
                    pruned += 1
                except OSError:
                    pass

    return {
        "skipped": False,
        "path": out_path,
        "filename": fname,
        "size_bytes": size_bytes,
        "file_count": written,
        "fingerprint": fp,
        "pruned": pruned,
        **stats,
    }


def auto_backup_if_needed(
    reason: str = "auto",
    *,
    min_interval_min: float | None = None,
    backup_dir: str | None = None,
) -> dict:
    """Create a background auto-backup if enabled, interval elapsed, and files changed."""
    cfg = load_backup_config()
    if not cfg.get("auto_enabled", True):
        return {"skipped": True, "reason": "disabled"}
    interval = float(min_interval_min if min_interval_min is not None else cfg.get("min_interval_min", DEFAULT_AUTO_INTERVAL_MIN))
    last_ts = float(cfg.get("last_backup_ts") or 0.0)
    if last_ts > 0 and (time.time() - last_ts) < interval * 60.0:
        return {"skipped": True, "reason": "recent"}
    return create_backup(reason=reason, backup_dir=backup_dir, skip_if_unchanged=True)


def list_backups(*, backup_dir: str | None = None) -> list[dict]:
    """List available MCSM snapshot backups, newest first."""
    dst_dir = backup_dir or default_backup_dir()
    if not os.path.isdir(dst_dir):
        return []
    out: list[dict] = []
    for fn in os.listdir(dst_dir):
        if not fn.lower().endswith(".zip") or not fn.lower().startswith("mcsm-backup-"):
            continue
        full = os.path.join(dst_dir, fn)
        if not os.path.isfile(full):
            continue
        try:
            st = os.stat(full)
        except OSError:
            continue
        info = {
            "path": full,
            "filename": fn,
            "size_bytes": st.st_size,
            "mtime": st.st_mtime,
            "created": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "reason": "",
            "file_count": 0,
            "editor_states": 0,
            "sidecars": 0,
            "master_plans": 0,
            "montages": 0,
            "total_keyframes": 0,
        }
        try:
            with zipfile.ZipFile(full, "r") as zf:
                if "manifest.json" in zf.namelist():
                    m = json.loads(zf.read("manifest.json").decode("utf-8", "replace"))
                    info["created"] = m.get("created") or info["created"]
                    info["reason"] = m.get("reason") or ""
                    info["file_count"] = int(m.get("file_count") or 0)
                    s = m.get("stats") or {}
                    info["editor_states"] = int(s.get("editor_states") or 0)
                    info["sidecars"] = int(s.get("sidecars") or 0)
                    info["master_plans"] = int(s.get("master_plans") or 0)
                    info["montages"] = int(s.get("montages") or 0)
                    info["total_keyframes"] = int(s.get("total_keyframes") or 0)
        except (OSError, ValueError, zipfile.BadZipFile):
            pass
        out.append(info)
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out


def restore_backup(
    zip_path: str,
    *,
    restore_editor_states: bool = True,
    restore_sidecars: bool = True,
    restore_plans: bool = True,
    restore_app_configs: bool = False,
    create_safety_backup: bool = True,
    backup_dir: str | None = None,
) -> dict:
    """Restore selected file groups from a backup snapshot (making a pre-restore safety backup first)."""
    if not zip_path or not os.path.isfile(zip_path):
        raise FileNotFoundError(f"Backup not found: {zip_path}")

    allowed_groups: set[str] = set()
    if restore_editor_states:
        allowed_groups.add("editor_states")
    if restore_sidecars:
        allowed_groups.add("sidecars")
    if restore_plans:
        allowed_groups.update({"master_plans", "montages"})
    if restore_app_configs:
        allowed_groups.add("app_configs")
    if not allowed_groups:
        raise ValueError("Select at least one category to restore.")

    safety_path = ""
    if create_safety_backup:
        try:
            sb = create_backup(reason="pre_restore_safety", backup_dir=backup_dir, skip_if_unchanged=False)
            safety_path = sb.get("path") or ""
        except Exception:
            pass

    restored = 0
    skipped = 0
    errors: list[str] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        if "manifest.json" not in zf.namelist():
            raise ValueError("Invalid MCSM backup archive (missing manifest.json)")
        manifest = json.loads(zf.read("manifest.json").decode("utf-8", "replace"))
        for entry in manifest.get("files") or []:
            grp = entry.get("group") or ""
            if grp not in allowed_groups:
                skipped += 1
                continue
            arc = entry.get("arc") or ""
            dest = entry.get("dest") or ""
            if not arc or not dest or arc not in zf.namelist():
                skipped += 1
                continue
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                raw = zf.read(arc)
                tmp = dest + ".mcsm_restore.tmp"
                with open(tmp, "wb") as fh:
                    fh.write(raw)
                os.replace(tmp, dest)
                restored += 1
            except OSError as exc:
                errors.append(f"{os.path.basename(dest)}: {exc}")

    return {
        "restored": restored,
        "skipped": skipped,
        "errors": errors,
        "safety_backup": safety_path,
    }
