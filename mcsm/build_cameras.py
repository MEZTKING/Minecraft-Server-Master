"""Fixed-Camera Base & Big Build Timelapse Catalog & Guided Planner.

Stores per-world adjustable fixed camera presets in ``<world_dir>/build_cameras.json``,
auto-seeded with all major player homes & big builds on the server. Each preset lets you:

- Adjust the camera angle/distance/height interactively (compass/orbit or exact X/Y/Z/Yaw/Pitch),
- Grab your live camera pose straight from a running Flashback replay (``GET /camera``),
- Test the camera angle on 1 single recording in Flashback before stitching a multi-session timelapse,
- Browse that build's recordings cleanly grouped by Minecraft version (so merging never fails),
  with a 1-click **"Pick 5 Key Milestones (Start -> End)"** helper so you always know where to start!
"""

from __future__ import annotations

import copy
import datetime as _dt
import gzip
import io
import json
import math
import os
import re
import shutil
import struct
import uuid as uuid_mod
import zlib
from typing import Any

from PIL import Image

from . import areatimelapse, cli, fbpanel, flashback as fbm, flashlink, mcpr_to_flashback as m2f, terrain as terr_mod

BUILD_CAMERAS_FILE = "build_cameras.json"

# Compass labels matching McsmPanel.java:
#   x = cx + sin(az) * dist,  z = cz + cos(az) * dist
#   0° = South (+Z), 90° = East (+X), 180° = North (-Z), 270° = West (-X)
COMPASS_PRESETS: list[tuple[str, float]] = [
    ("N", 180.0),
    ("NE", 135.0),
    ("E", 90.0),
    ("SE", 45.0),
    ("S", 0.0),
    ("SW", 315.0),
    ("W", 270.0),
    ("NW", 225.0),
]

CAMERA_STYLES: list[tuple[str, str]] = [
    ("fixed", "🔒 Locked Fixed Camera (best for multi-month joins)"),
    ("pan", "🎥 Gentle Slow Pan (smooth horizontal arc)"),
    ("orbit", "🌀 Orbit Sweep (circular 90° / 180° / 360°)"),
    ("zoom_in", "🔍 Slow Zoom-In (wide → close)"),
    ("pull_back", "🚀 Cinematic Pull-Back Reveal (close → wide)"),
    ("crane_rise", "🏗 Crane Rise (low ground → aerial overlook)"),
    ("top_down", "🛰 Top-Down Bird's-Eye (straight overhead)"),
    ("none", "✋ Manual Camera (no auto camera keys)"),
]
VALID_CAM_MODES = {k for k, _ in CAMERA_STYLES}

DEFAULT_BUILDS: list[dict[str, Any]] = [
    {
        "id": "d_humancrafter_main",
        "name": "D_HumanCrafter — Main Base & Mega-Build Hub",
        "player": "D_HumanCrafter",
        "dimension": "overworld",
        "center_x": 360.0,
        "center_y": 78.0,
        "center_z": -2279.0,
        "radius": 80.0,
        "cam_azimuth_deg": 45.0,
        "cam_dist": 65.0,
        "cam_height": 42.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 406.0,
        "cam_y": 120.0,
        "cam_z": -2233.0,
        "cam_yaw": 135.0,
        "cam_pitch": 31.6,
        "hours_label": "490h (229h FB + 261h RM)",
        "era_label": "Apr 2025 – Nov 2026",
        "notes": "Server's biggest mega-build hub. Start with 5 milestones in 1.21.11 or 26.1.2!",
    },
    {
        "id": "d_humancrafter_starter",
        "name": "D_HumanCrafter — Early 2025 Starter Valley",
        "player": "D_HumanCrafter",
        "dimension": "overworld",
        "center_x": 211.0,
        "center_y": 70.0,
        "center_z": -2486.0,
        "radius": 65.0,
        "cam_azimuth_deg": 35.0,
        "cam_dist": 52.0,
        "cam_height": 32.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 240.8,
        "cam_y": 102.0,
        "cam_z": -2443.4,
        "cam_yaw": 145.0,
        "cam_pitch": 30.0,
        "hours_label": "81h (46 RM)",
        "era_label": "Apr – May 2025",
        "notes": "Early 2025 starter valley (1.21.5 .mcpr recordings).",
    },
    {
        "id": "vakirath_mountain",
        "name": "Vakirath — 2026 East Mountain Base",
        "player": "Vakirath",
        "dimension": "overworld",
        "center_x": 4766.0,
        "center_y": 101.0,
        "center_z": 379.0,
        "radius": 75.0,
        "cam_azimuth_deg": 225.0,
        "cam_dist": 60.0,
        "cam_height": 40.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 4723.6,
        "cam_y": 141.0,
        "cam_z": 336.6,
        "cam_yaw": -45.0,
        "cam_pitch": 32.3,
        "hours_label": "78h (79 FB)",
        "era_label": "Feb – Nov 2026",
        "notes": "Built completely from scratch in 2026 — easiest start-to-finish base timelapse!",
    },
    {
        "id": "estproguy_valley",
        "name": "Estproguy — Northeast Valley Main Base",
        "player": "Estproguy",
        "dimension": "overworld",
        "center_x": 1244.0,
        "center_y": 63.0,
        "center_z": -1899.0,
        "radius": 75.0,
        "cam_azimuth_deg": 135.0,
        "cam_dist": 58.0,
        "cam_height": 36.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 1285.0,
        "cam_y": 99.0,
        "cam_z": -1940.0,
        "cam_yaw": 45.0,
        "cam_pitch": 30.4,
        "hours_label": "122h (58h FB + 65h RM)",
        "era_label": "Apr 2025 – Nov 2026",
        "notes": "Northeast valley home & farms. Great across 1.21.10 / 1.21.11 / 26.1.2.",
    },
    {
        "id": "meztking_spawn_ridge",
        "name": "MEZTKING — Main Spawn-Ridge Base",
        "player": "MEZTKING",
        "dimension": "overworld",
        "center_x": 155.0,
        "center_y": 109.0,
        "center_z": -446.0,
        "radius": 70.0,
        "cam_azimuth_deg": 315.0,
        "cam_dist": 56.0,
        "cam_height": 36.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 115.4,
        "cam_y": 145.0,
        "cam_z": -406.4,
        "cam_yaw": -135.0,
        "cam_pitch": 31.3,
        "hours_label": "98h (25h FB + 73h RM)",
        "era_label": "Apr 2025 – Nov 2026",
        "notes": "Main spawn-ridge home overlooking the central valley.",
    },
    {
        "id": "meztking_outpost",
        "name": "MEZTKING — Early 2025 Ridge Outpost",
        "player": "MEZTKING",
        "dimension": "overworld",
        "center_x": 235.0,
        "center_y": 118.0,
        "center_z": -585.0,
        "radius": 60.0,
        "cam_azimuth_deg": 215.0,
        "cam_dist": 48.0,
        "cam_height": 30.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 207.5,
        "cam_y": 148.0,
        "cam_z": -624.3,
        "cam_yaw": -35.0,
        "cam_pitch": 30.3,
        "hours_label": "48h (29 RM)",
        "era_label": "Apr – May 2025",
        "notes": "Early 2025 ridge outpost (1.21.5 .mcpr recordings).",
    },
    {
        "id": "firstmirror_cliff",
        "name": "FirstMirror7097 — High-Altitude Cliff Base",
        "player": "FirstMirror7097",
        "dimension": "overworld",
        "center_x": 182.0,
        "center_y": 131.0,
        "center_z": -775.0,
        "radius": 70.0,
        "cam_azimuth_deg": 150.0,
        "cam_dist": 60.0,
        "cam_height": 38.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 212.0,
        "cam_y": 169.0,
        "cam_z": -827.0,
        "cam_yaw": 30.0,
        "cam_pitch": 31.0,
        "hours_label": "71h (37h FB + 35h RM)",
        "era_label": "Apr 2025 – Nov 2026",
        "notes": "High cliffside home at Y=131 — dramatic camera view looking across the cliff.",
    },
    {
        "id": "crow_shroom_sw",
        "name": "Crow_Shroom — Far Southwest Main Base",
        "player": "Crow_Shroom",
        "dimension": "overworld",
        "center_x": -5643.0,
        "center_y": 74.0,
        "center_z": 3357.0,
        "radius": 75.0,
        "cam_azimuth_deg": 45.0,
        "cam_dist": 58.0,
        "cam_height": 38.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": -5602.0,
        "cam_y": 112.0,
        "cam_z": 3398.0,
        "cam_yaw": 135.0,
        "cam_pitch": 31.8,
        "hours_label": "31h (27 FB)",
        "era_label": "Apr – Nov 2026",
        "notes": "Built from scratch in Spring–Fall 2026 (26.1.2 / 26.2).",
    },
    {
        "id": "crow_shroom_starter",
        "name": "Crow_Shroom — 2026 Starter Base",
        "player": "Crow_Shroom",
        "dimension": "overworld",
        "center_x": -1897.0,
        "center_y": 66.0,
        "center_z": 1824.0,
        "radius": 60.0,
        "cam_azimuth_deg": 45.0,
        "cam_dist": 48.0,
        "cam_height": 30.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": -1863.1,
        "cam_y": 96.0,
        "cam_z": 1857.9,
        "cam_yaw": 135.0,
        "cam_pitch": 30.3,
        "hours_label": "15h (9 FB)",
        "era_label": "Apr 7–10, 2026",
        "notes": "Compact 4-day starter build — super fast to timelapse all 9 sessions!",
    },
    {
        "id": "vegitogod_west",
        "name": "vegitogod22 — Main West Base",
        "player": "vegitogod22",
        "dimension": "overworld",
        "center_x": -809.0,
        "center_y": 84.0,
        "center_z": 49.0,
        "radius": 70.0,
        "cam_azimuth_deg": 120.0,
        "cam_dist": 56.0,
        "cam_height": 36.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": -760.5,
        "cam_y": 120.0,
        "cam_z": 21.0,
        "cam_yaw": 60.0,
        "cam_pitch": 31.3,
        "hours_label": "115h (21h FB + 95h RM)",
        "era_label": "Apr 2025 – Nov 2026",
        "notes": "Main west home built across 2025 and expanded in 2026.",
    },
    {
        "id": "vegitogod_starter",
        "name": "vegitogod22 — Early 2025 Starter Home",
        "player": "vegitogod22",
        "dimension": "overworld",
        "center_x": 71.0,
        "center_y": 97.0,
        "center_z": -542.0,
        "radius": 65.0,
        "cam_azimuth_deg": 300.0,
        "cam_dist": 50.0,
        "cam_height": 32.0,
        "cam_mode": "fixed",
        "pan_arc_deg": 35.0,
        "use_exact_cam": False,
        "cam_x": 27.7,
        "cam_y": 129.0,
        "cam_z": -517.0,
        "cam_yaw": -120.0,
        "cam_pitch": 31.0,
        "hours_label": "47h (55 RM)",
        "era_label": "Apr – May 2025",
        "notes": "Early 2025 starter home near spawn (1.21.5 .mcpr); second early camp at (-1072, 61, 216).",
    },
]


def look_at_yaw_pitch(fx: float, fy: float, fz: float, tx: float, ty: float, tz: float) -> tuple[float, float]:
    """Exact Minecraft yaw & pitch (degrees) from camera ``(fx, fy, fz)`` looking at ``(tx, ty, tz)``."""
    dx = tx - fx
    dy = ty - fy
    dz = tz - fz
    horiz = max(1e-6, math.hypot(dx, dz))
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = math.degrees(-math.atan2(dy, horiz))
    return round(yaw, 2), round(pitch, 2)


def compute_camera_pose(build: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """Return ``(cam_x, cam_y, cam_z, yaw, pitch)`` matching ``McsmPanel.java`` 1-to-1."""
    if build.get("use_exact_cam"):
        return (
            round(float(build.get("cam_x", 0.0)), 3),
            round(float(build.get("cam_y", 100.0)), 3),
            round(float(build.get("cam_z", 0.0)), 3),
            round(float(build.get("cam_yaw", 0.0)), 2),
            round(float(build.get("cam_pitch", 25.0)), 2),
        )
    cx = float(build.get("center_x", 0.0))
    cy = float(build.get("center_y", 70.0))
    cz = float(build.get("center_z", 0.0))
    az = math.radians(float(build.get("cam_azimuth_deg", 45.0)))
    dist = max(12.0, float(build.get("cam_dist", 55.0)))
    height = max(5.0, float(build.get("cam_height", 35.0)))
    if str(build.get("cam_mode") or "fixed").lower() == "top_down":
        x = cx + math.sin(az) * 2.5
        y = cy + max(38.0, height * 1.45)
        z = cz + math.cos(az) * 2.5
        yaw, pitch = look_at_yaw_pitch(x, y, z, cx, cy + 1.0, cz)
        return round(x, 2), round(y, 2), round(z, 2), yaw, pitch
    x = cx + math.sin(az) * dist
    y = cy + height
    z = cz + math.cos(az) * dist
    yaw, pitch = look_at_yaw_pitch(x, y, z, cx, cy + 2.0, cz)
    return round(x, 2), round(y, 2), round(z, 2), yaw, pitch


def azimuth_to_compass(deg: float) -> str:
    """Human-readable compass direction for camera placement relative to the build."""
    d = float(deg) % 360.0
    dirs = [
        (0.0, "S"), (45.0, "SE"), (90.0, "E"), (135.0, "NE"),
        (180.0, "N"), (225.0, "NW"), (270.0, "W"), (315.0, "SW"), (360.0, "S"),
    ]
    best = min(dirs, key=lambda pair: abs(d - pair[0]))
    return best[1]


def normalize_build(raw: dict[str, Any]) -> dict[str, Any]:
    """Ensure every build preset dict has all required fields with clean numeric types."""
    b = dict(raw)
    b["id"] = str(b.get("id") or f"build_{uuid_mod.uuid4().hex[:8]}")
    b["name"] = str(b.get("name") or "Untitled Build").strip()
    b["player"] = str(b.get("player") or "").strip()
    b["dimension"] = str(b.get("dimension") or "overworld").strip()
    b["center_x"] = round(float(b.get("center_x", 0.0)), 1)
    b["center_y"] = round(float(b.get("center_y", 70.0)), 1)
    b["center_z"] = round(float(b.get("center_z", 0.0)), 1)
    b["radius"] = max(15.0, round(float(b.get("radius", 65.0)), 1))
    b["cam_azimuth_deg"] = round(float(b.get("cam_azimuth_deg", 45.0)) % 360.0, 1)
    b["cam_dist"] = max(12.0, round(float(b.get("cam_dist", 55.0)), 1))
    b["cam_height"] = max(5.0, round(float(b.get("cam_height", 35.0)), 1))
    b["cam_mode"] = str(b.get("cam_mode") or "fixed").lower()
    if b["cam_mode"] not in VALID_CAM_MODES:
        b["cam_mode"] = "fixed"
    b["pan_arc_deg"] = round(float(b.get("pan_arc_deg", 35.0)), 1)
    b["use_exact_cam"] = bool(b.get("use_exact_cam", False))
    if b["use_exact_cam"]:
        b["cam_x"] = round(float(b.get("cam_x", b["center_x"])), 3)
        b["cam_y"] = round(float(b.get("cam_y", b["center_y"] + b["cam_height"])), 3)
        b["cam_z"] = round(float(b.get("cam_z", b["center_z"])), 3)
        b["cam_yaw"] = round(float(b.get("cam_yaw", 0.0)), 2)
        b["cam_pitch"] = round(float(b.get("cam_pitch", 25.0)), 2)
    else:
        cx, cy, cz, yaw, pitch = compute_camera_pose(b)
        b["cam_x"], b["cam_y"], b["cam_z"], b["cam_yaw"], b["cam_pitch"] = cx, cy, cz, yaw, pitch
    b["hours_label"] = str(b.get("hours_label") or "")
    b["era_label"] = str(b.get("era_label") or "")
    b["notes"] = str(b.get("notes") or "")
    return b


def catalog_path(world_dir: str) -> str:
    return os.path.join(world_dir, BUILD_CAMERAS_FILE)


def load_builds(world_dir: str | None) -> list[dict[str, Any]]:
    """Load saved fixed-camera build presets for *world_dir*, seeding the 11 defaults on first run."""
    if not world_dir or not os.path.isdir(world_dir):
        return [normalize_build(copy.deepcopy(b)) for b in DEFAULT_BUILDS]
    p = catalog_path(world_dir)
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            items = raw.get("builds") if isinstance(raw, dict) else raw
            if isinstance(items, list) and items:
                return [normalize_build(x) for x in items if isinstance(x, dict)]
        except Exception:
            pass
    seeded = [normalize_build(copy.deepcopy(b)) for b in DEFAULT_BUILDS]
    try:
        save_builds(world_dir, seeded)
    except OSError:
        pass
    return seeded


def save_builds(world_dir: str, builds: list[dict[str, Any]]) -> str:
    """Persist fixed-camera build presets to ``<world_dir>/build_cameras.json``."""
    os.makedirs(world_dir, exist_ok=True)
    p = catalog_path(world_dir)
    payload = {
        "version": 1,
        "updated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "builds": [normalize_build(b) for b in builds],
    }
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, p)
    return p


def grab_live_minecraft_camera() -> dict[str, Any]:
    """Read the live camera pose from any running Flashback Minecraft instance with ``mcsm-link 0.8.51+``."""
    link, why = flashlink.find_link(timeout=1.0)
    if link is None:
        return {"ok": False, "error": why}
    try:
        res = link.camera(timeout=2.5)
    except OSError as exc:
        return {"ok": False, "error": f"Could not reach Minecraft: {exc}"}
    if not isinstance(res, dict) or not res.get("ok"):
        err = res.get("error") if isinstance(res, dict) else "Unexpected response"
        if "404" in str(err) or "not found" in str(err).lower():
            return {
                "ok": False,
                "error": "Your running Minecraft is using an older mcsm-link (< 0.8.51). Restart Minecraft to load 0.8.51!",
            }
        return {"ok": False, "error": str(err or "No active camera in Minecraft.")}
    res["instance"] = (link.instance or {}).get("name") or "Minecraft"
    return res


def find_recordings_for_build(
    data,
    build: dict[str, Any],
    *,
    include_other_players: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Find all disk-accessible recordings relevant to *build*, grouped cleanly by MC version.

    Groups by ``mc_version`` (e.g. ``1.21.11``, ``26.1.2``, ``1.21.5``) so every group can be
    merged cleanly into one single uninterrupted Flashback replay without version mismatches!
    """
    if data is None or not getattr(data, "replays", None):
        return {}
    def _norm_pl(name: str) -> str:
        return re.sub(r"[^a-z0-9]", "", (name or "").lower())

    target_player = _norm_pl(str(build.get("player") or ""))
    groups: dict[str, list[dict[str, Any]]] = {}

    for r in data.replays:
        r_player = str(getattr(r, "recorded_player", "") or "").strip()
        if not r_player:
            pns = getattr(r, "player_names", None) or []
            if pns:
                r_player = str(pns[0] or "").strip()
        if target_player and not include_other_players:
            if _norm_pl(r_player) != target_player:
                continue
        fpath = cli._replay_file(data, r)
        if not fpath or not os.path.isfile(fpath):
            continue
        low = fpath.lower()
        if not (low.endswith(".zip") or low.endswith(".mcpr")):
            continue
        # Skip broken/empty <= 1s Flashback .zip stubs (e.g. early buggy ServerReplay 26.1.2 files with total_ticks=1)
        raw_meta = getattr(r, "raw_meta", None) or {}
        if low.endswith(".zip") and raw_meta.get("total_ticks") is not None:
            tt = int(raw_meta.get("total_ticks") or 0)
            if tt <= 20:
                continue
        mc_ver = str(getattr(r, "mc_version", "") or "").strip()
        if not mc_ver:
            mc_ver = "1.21.5" if low.endswith(".mcpr") else "unknown"
        start_dt = getattr(r, "start", None)
        if low.endswith(".zip") and raw_meta.get("total_ticks"):
            dur_sec = float(int(raw_meta["total_ticks"])) / 20.0
        else:
            dur_ms = getattr(r, "duration_ms", None)
            dur_sec = float(dur_ms) / 1000.0 if dur_ms else 0.0
        if dur_sec <= 0.0:
            end_dt = getattr(r, "end", None)
            if start_dt and end_dt:
                try:
                    dur_sec = max(0.0, (end_dt - start_dt).total_seconds())
                except Exception:
                    dur_sec = 0.0
        ts = start_dt.timestamp() if start_dt else 0.0
        date_str = start_dt.strftime("%Y-%m-%d %H:%M") if start_dt else os.path.basename(fpath)[:16]
        if start_dt:
            yr = int(start_dt.year)
            mo = int(start_dt.month)
            doy = int(start_dt.timetuple().tm_yday)
        else:
            ym = re.search(r"(20\d{2})[-_](\d{2})[-_](\d{2})", os.path.basename(fpath))
            if ym:
                yr, mo, dy = int(ym.group(1)), int(ym.group(2)), int(ym.group(3))
                try:
                    doy = _dt.date(yr, mo, dy).timetuple().tm_yday
                except ValueError:
                    doy = max(1, min(365, (mo - 1) * 30 + dy))
            else:
                yr, mo, doy = 0, 1, 1
        fmt = "RM .mcpr" if low.endswith(".mcpr") else "Flashback"
        entry = {
            "path": fpath,
            "filename": os.path.basename(fpath),
            "player": r_player or "Unknown",
            "mc_version": mc_ver,
            "format": fmt,
            "start_ts": ts,
            "date": date_str,
            "year": yr,
            "month": mo,
            "day_of_year": doy,
            "duration_sec": round(dur_sec, 1),
        }
        groups.setdefault(mc_ver, []).append(entry)

    # Sort each version group chronologically
    for mv in list(groups.keys()):
        groups[mv].sort(key=lambda x: (x["start_ts"], x["filename"]))
    return groups


def group_recordings_by_year(groups_by_ver: dict[str, list[dict[str, Any]]]) -> dict[int, list[dict[str, Any]]]:
    """Flatten ``{mc_ver: [recs]}`` into ``{year: [recs sorted chronologically]}`` for year-separated timelines."""
    by_year: dict[int, list[dict[str, Any]]] = {}
    for recs in (groups_by_ver or {}).values():
        for r in recs:
            yr = int(r.get("year") or 0)
            by_year.setdefault(yr, []).append(r)
    for yr in list(by_year.keys()):
        by_year[yr].sort(key=lambda x: (x["start_ts"], x["filename"]))
    return dict(sorted(by_year.items()))


def pick_milestone_recordings(recs: list[dict[str, Any]], count: int = 5) -> list[int]:
    """Pick *count* evenly spaced Start -> Middle -> Finished milestone indices from *recs*.

    Prefers substantial build sessions (>= 15 min) when available so you immediately capture
    real building progress instead of 1-minute accidental logins!
    """
    n = len(recs)
    if n == 0:
        return []
    count = max(1, min(int(count), n))
    if n <= count:
        return list(range(n))

    # Prefer sessions >= 15 minutes if enough exist; fall back to >= 5 min, then all
    pool = [i for i, r in enumerate(recs) if float(r.get("duration_sec") or 0) >= 900.0]
    if len(pool) < count:
        pool = [i for i, r in enumerate(recs) if float(r.get("duration_sec") or 0) >= 300.0]
    if len(pool) < count:
        pool = list(range(n))

    if count == 1:
        return [pool[len(pool) // 2]]
    picked: list[int] = []
    seen: set[int] = set()
    for k in range(count):
        pos = int(round(k * (len(pool) - 1) / float(count - 1)))
        idx = pool[pos]
        if idx not in seen:
            picked.append(idx)
            seen.add(idx)
    return sorted(picked)


def find_sessions_at_base(
    recs: list[dict[str, Any]],
    build: dict[str, Any],
    *,
    target_count: int = 5,
    include_other_players: bool = False,
) -> dict[str, Any]:
    """Quickly scan *recs* and pick evenly spaced Start -> End sessions guaranteed to be AT *build*."""
    from . import progress as prog_mod
    b = normalize_build(build)
    cx, cz, rad = b["center_x"], b["center_z"], b["radius"]
    players = {b["player"]} if (not include_other_players and b.get("player")) else None

    matching: list[int] = []
    dists: dict[int, float | None] = {}
    n = len(recs)
    for i, r in enumerate(recs):
        prog_mod.check()
        prog_mod.report(i, max(1, n), f"Checking base presence ({i + 1}/{n}): {r.get('filename', '')}…")
        q = areatimelapse.quick_check_recording_at_base(r["path"], cx, cz, rad, players=players)
        dists[i] = q.get("min_dist")
        if q.get("at_base"):
            matching.append(i)
    prog_mod.report(n, max(1, n), f"Found {len(matching)} session(s) at {b['name']}")

    # Pick target_count evenly spaced Start -> Middle -> End from matching sessions (preferring >= 10m)
    picked: list[int] = []
    if matching:
        long_m = [i for i in matching if float(recs[i].get("duration_sec") or 0) >= 600.0]
        pool = long_m if len(long_m) >= min(target_count, len(matching)) else matching
        k = max(1, min(int(target_count), len(pool)))
        if k == 1:
            picked = [pool[len(pool) // 2]]
        else:
            seen: set[int] = set()
            for j in range(k):
                idx = pool[int(round(j * (len(pool) - 1) / float(k - 1)))]
                if idx not in seen:
                    picked.append(idx)
                    seen.add(idx)
            picked.sort()

    closest_idx = min(
        (i for i, d in dists.items() if d is not None),
        key=lambda i: dists[i],  # type: ignore[arg-type]
        default=None,
    )
    return {
        "matching_indices": matching,
        "picked_indices": picked,
        "dists": dists,
        "closest_dist": dists.get(closest_idx) if closest_idx is not None else None,
        "scanned": n,
    }


def resolve_flashback_dir_for_version(mc_version: str) -> tuple[str, str]:
    """Find the best Flashback ``flashback/`` directory and instance name for *mc_version*."""
    folders = fbm.flashback_folders()
    if not folders:
        raise RuntimeError("No Flashback Minecraft instances were found on this PC.")
    mv = str(mc_version or "").strip()
    # Exact match first
    for f in folders:
        if str(f.get("mc") or "").strip() == mv:
            return f["path"], str(f.get("name") or mv)
    # Major.minor match (e.g. 26.2 -> 26.1.2 / 26.2)
    parts = mv.split(".")
    prefix = ".".join(parts[:2]) if len(parts) >= 2 else mv
    for f in folders:
        fmc = str(f.get("mc") or "").strip()
        if prefix and fmc.startswith(prefix):
            return f["path"], str(f.get("name") or fmc)
    return folders[0]["path"], str(folders[0].get("name") or "Flashback")


def prepare_and_open_camera_preview(
    build: dict[str, Any],
    rec_entry: dict[str, Any],
    *,
    launch: bool = True,
) -> dict[str, Any]:
    """Create/reuse a fast 1-recording preview copy locked to *build*'s exact fixed camera & open in Flashback.

    Lets you visually check trees, hills, and framing inside Minecraft in seconds — then fly to
    a better spot and click **"Grab Live Camera from Minecraft"** to save your exact angle!
    """
    b = normalize_build(build)
    src_path = rec_entry["path"]
    mc_ver = str(rec_entry.get("mc_version") or "1.21.11")
    fb_dir, inst_name = resolve_flashback_dir_for_version(mc_ver)
    rdir = os.path.join(fb_dir, "replays")
    os.makedirs(rdir, exist_ok=True)

    safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", b["id"])[:40] or "build"
    preview_name = f"Cam Preview - {b['name']}"
    dst_zip = os.path.join(rdir, f"_mcsm_cam_preview_{safe_id}.zip")

    if src_path.lower().endswith(".mcpr"):
        mres = m2f.convert_mcpr_to_flashback(
            src_path, dst_zip,
            display_name=preview_name,
            max_end_sec=600.0,
            source_player=str(rec_entry.get("player") or b.get("player") or ""),
        )
        uid = mres["uuid"]
        fbm.register_copy(dst_zip, uid, "", "Cam Preview", preview_name)
    else:
        # Fast safe-copy of 1 single Flashback .zip (no heavy multi-merge!)
        shutil.copy2(src_path, dst_zip)
        uid, _total_ticks = _register_preview_zip(fb_dir, dst_zip, preview_name)

    cam_x, cam_y, cam_z, cam_yaw, cam_pitch = compute_camera_pose(b)
    doc = fbpanel.read_panel(fb_dir, uid)
    doc["replay"] = uid
    doc["name"] = preview_name
    doc["file"] = os.path.basename(dst_zip)
    doc["copy"] = True
    doc["note"] = (
        f"Camera Angle Preview for {b['name']} @ ({cam_x:.1f}, {cam_y:.1f}, {cam_z:.1f}) "
        f"yaw={cam_yaw:.1f} pitch={cam_pitch:.1f}. Fly to adjust, then click Grab Live Camera in MCSM!"
    )
    # Minimal 5-tick span skips timelapse insertion (end <= start+10) while still applying the
    # exact fixed camera keyframe + teleporting the live free-cam straight to your angle on open!
    doc["pending_area_timelapse"] = {
        "center_x": b["center_x"],
        "center_y": b["center_y"],
        "center_z": b["center_z"],
        "radius": b["radius"],
        "cam_height": b["cam_height"],
        "cam_dist": b["cam_dist"],
        "cam_azimuth_deg": b["cam_azimuth_deg"],
        "pan_arc_deg": b["pan_arc_deg"],
        "cam_mode": b["cam_mode"] if b["cam_mode"] != "none" else "fixed",
        "use_exact_cam": True,
        "cam_x": cam_x,
        "cam_y": cam_y,
        "cam_z": cam_z,
        "cam_yaw": cam_yaw,
        "cam_pitch": cam_pitch,
        "spans": [{
            "start_tick": 0,
            "end_tick": 5,
            "output_sec": 1.0,
            "soft_sec": 0.0,
        }],
    }
    fbpanel.save_panel(fb_dir, uid, doc)

    open_res = {}
    if launch:
        open_res = fbpanel.open_in_flashback(fb_dir, dst_zip, instance_name=inst_name)
    return {
        "file": dst_zip,
        "uuid": uid,
        "instance": inst_name,
        "cam": (cam_x, cam_y, cam_z, cam_yaw, cam_pitch),
        "open": open_res,
    }


def _register_preview_zip(flashback_dir: str, zip_path: str, display_name: str) -> tuple[str, int]:
    """Update metadata.json inside a copied preview zip with a fresh UUID + register as safe copy."""
    import zipfile as _zf
    new_uid = str(uuid_mod.uuid4())
    orig_uid = ""
    total_ticks = 2400
    tmp_zip = zip_path + ".rewriting.zip"
    with _zf.ZipFile(zip_path, "r") as zin, _zf.ZipFile(tmp_zip, "w", compression=_zf.ZIP_STORED) as zout:
        for info in zin.infolist():
            raw = zin.read(info.filename)
            if info.filename == "metadata.json":
                meta = json.loads(raw.decode("utf-8"))
                orig_uid = str(meta.get("uuid") or "")
                meta["uuid"] = new_uid
                meta["name"] = display_name
                total_ticks = int(meta.get("total_ticks") or 2400)
                raw = json.dumps(meta, indent=2).encode("utf-8")
            zout.writestr(info, raw)
    os.replace(tmp_zip, zip_path)
    fbm.register_copy(zip_path, new_uid, orig_uid, "Cam Preview", display_name)
    return new_uid, total_ticks


def build_fixed_camera_timelapse(
    build: dict[str, Any],
    selected_recs: list[dict[str, Any]],
    *,
    target_output_sec: float | None = 45.0,
    target_speed: float = 20.0,
    min_gap_sec: float = 12.0,
    soft_ramp: bool = True,
    adaptive_build_speed: bool = False,
    build_speed: float = 4.0,
    idle_speed: float = 30.0,
    away_mode: str = "fast_forward",
    filter_to_builder: bool = True,
    open_after: bool = True,
    say=print,
) -> dict[str, Any]:
    """Build ONE unified fixed-camera timelapse replay for *build* from *selected_recs* and open in Flashback."""
    if not selected_recs:
        raise ValueError("Select at least 1 recording first (or click 'Pick 5 Key Milestones').")
    b = normalize_build(build)
    mcs = {str(r.get("mc_version") or "?") for r in selected_recs}
    if len(mcs) > 1:
        raise ValueError(
            f"Selected recordings span multiple MC versions ({', '.join(sorted(mcs))}). "
            f"Pick recordings from one MC version dropdown at a time."
        )
    mc_ver = next(iter(mcs))
    fb_dir, inst_name = resolve_flashback_dir_for_version(mc_ver)
    paths = [r["path"] for r in selected_recs]
    cam_pose = compute_camera_pose(b)
    players = {b["player"]} if (filter_to_builder and b.get("player")) else None
    disp = f"Timelapse - {b['name']} ({mc_ver})"

    res = areatimelapse.build_multi_recording_area_timelapse(
        paths,
        fb_dir,
        b["center_x"],
        b["center_y"],
        b["center_z"],
        b["radius"],
        display_name=disp,
        target_speed=target_speed,
        target_output_sec=None if adaptive_build_speed else target_output_sec,
        players=players,
        min_gap_sec=min_gap_sec,
        cam_height=b["cam_height"],
        cam_dist=b["cam_dist"],
        cam_mode=b["cam_mode"],
        cam_azimuth_deg=b["cam_azimuth_deg"],
        pan_arc_deg=b["pan_arc_deg"],
        exact_cam=cam_pose if b["use_exact_cam"] else None,
        adaptive_build_speed=adaptive_build_speed,
        build_speed=build_speed,
        idle_speed=idle_speed,
        away_mode=away_mode,
        soft_ramp=soft_ramp,
        say=say,
    )
    res["instance"] = inst_name
    res["cam_pose"] = cam_pose
    if open_after:
        res["open"] = fbpanel.open_in_flashback(fb_dir, res["file"], instance_name=inst_name)
    return res


# ── Rich Build Metadata, World-Map Aerial Thumbnails & 3D Snapshots ────────

_DIM_ALIASES = {
    "overworld": ("overworld", "🌍 Overworld", "🌍 OW"),
    "minecraft:overworld": ("overworld", "🌍 Overworld", "🌍 OW"),
    "nether": ("nether", "🔥 The Nether", "🔥 Nth"),
    "the_nether": ("nether", "🔥 The Nether", "🔥 Nth"),
    "minecraft:the_nether": ("nether", "🔥 The Nether", "🔥 Nth"),
    "end": ("end", "🌌 The End", "🌌 End"),
    "the_end": ("end", "🌌 The End", "🌌 End"),
    "minecraft:the_end": ("end", "🌌 The End", "🌌 End"),
}


def normalize_dimension(dim: str | None) -> tuple[str, str, str]:
    """Return ``(key, full_label, short_badge)`` for a dimension string."""
    k = str(dim or "overworld").strip().lower()
    return _DIM_ALIASES.get(k, ("overworld", "🌍 Overworld", "🌍 OW"))


def build_details(
    build: dict[str, Any],
    by_year: dict[int, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Compute rich coordinates, chunk/region, dimension, spawn distance, /tp commands & timeline stats."""
    b = normalize_build(build)
    cx, cy, cz = b["center_x"], b["center_y"], b["center_z"]
    rad = b["radius"]
    dim_key, dim_label, dim_short = normalize_dimension(b.get("dimension"))
    chunk_x = math.floor(cx / 16.0)
    chunk_z = math.floor(cz / 16.0)
    reg_x = chunk_x >> 5
    reg_z = chunk_z >> 5
    spawn_dist = math.hypot(cx, cz)
    spawn_az = math.degrees(math.atan2(cx, cz)) % 360.0
    spawn_dir = azimuth_to_compass(spawn_az)

    if dim_key == "overworld":
        portal_str = f"Nether Portal: ({int(round(cx / 8.0))}, {int(round(cz / 8.0))})"
    elif dim_key == "nether":
        portal_str = f"Overworld Portal: ({int(round(cx * 8.0))}, {int(round(cz * 8.0))})"
    else:
        portal_str = "End Dimension (no Nether link)"

    cam_x, cam_y, cam_z, cam_yaw, cam_pitch = compute_camera_pose(b)
    tp_base = f"/tp @s {cx:.0f} {cy + 4:.0f} {cz:.0f}"
    tp_cam = f"/tp @s {cam_x:.1f} {cam_y:.1f} {cam_z:.1f} {cam_yaw:.1f} {cam_pitch:.1f}"

    # Recording statistics across years
    total_recs = 0
    total_sec = 0.0
    yr_parts: list[str] = []
    mc_vers: set[str] = set()
    first_date = ""
    last_date = ""
    if by_year:
        all_recs: list[dict] = []
        for yr in sorted(by_year.keys()):
            if yr <= 0:
                continue
            rs = by_year[yr]
            hrs = sum(float(r.get("duration_sec") or 0) for r in rs) / 3600.0
            yr_parts.append(f"{yr}: {len(rs)} ({hrs:.0f}h)")
            all_recs.extend(rs)
        all_recs.sort(key=lambda r: float(r.get("start_ts") or 0))
        total_recs = len(all_recs)
        total_sec = sum(float(r.get("duration_sec") or 0) for r in all_recs)
        mc_vers = {str(r.get("mc_version") or "") for r in all_recs if r.get("mc_version")}
        if all_recs:
            first_date = str(all_recs[0].get("date") or "")[:10]
            last_date = str(all_recs[-1].get("date") or "")[:10]

    span_diam = int(round(rad * 2.0))
    return {
        "dimension_key": dim_key,
        "dimension_label": dim_label,
        "dimension_short": dim_short,
        "center": (cx, cy, cz),
        "camera": (cam_x, cam_y, cam_z, cam_yaw, cam_pitch),
        "chunk": (chunk_x, chunk_z),
        "region_file": f"r.{reg_x}.{reg_z}.mca",
        "spawn_dist": int(round(spawn_dist)),
        "spawn_dir": spawn_dir,
        "portal_str": portal_str,
        "footprint_str": f"r={rad:.0f}b ({span_diam}×{span_diam} blocks)",
        "tp_base": tp_base,
        "tp_cam": tp_cam,
        "total_recs": total_recs,
        "total_hours": round(total_sec / 3600.0, 1),
        "year_summary": "  |  ".join(yr_parts) if yr_parts else (b.get("hours_label") or "—"),
        "date_span": f"{first_date} → {last_date}" if (first_date and last_date) else (b.get("era_label") or "—"),
        "mc_versions": sorted(mc_vers),
    }


def _thumbs_dir(world_dir: str) -> str:
    d = os.path.join(world_dir, "build_thumbs")
    os.makedirs(d, exist_ok=True)
    return d


def _safe_build_id(build: dict[str, Any]) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", str(build.get("id") or "build"))[:48] or "build"


def _find_region_dirs_for_dimension(world_dir: str, dim_key: str) -> list[tuple[str, str]]:
    """Return ``[(backup_name, region_dir), ...]`` ordered newest backup first for *dim_key*."""
    broot = os.path.join(world_dir, "backups")
    if not os.path.isdir(broot):
        return []
    mc_dim = {"overworld": "overworld", "nether": "the_nether", "end": "the_end"}.get(dim_key, "overworld")
    legacy_sub = {"overworld": "region", "nether": os.path.join("DIM-1", "region"), "end": os.path.join("DIM1", "region")}.get(dim_key, "region")

    backups = sorted(
        [d for d in os.listdir(broot) if os.path.isdir(os.path.join(broot, d))],
        reverse=True,
    )
    out: list[tuple[str, str]] = []
    for bname in backups:
        bdir = os.path.join(broot, bname)
        try:
            subdirs = [os.path.join(bdir, x) for x in os.listdir(bdir) if os.path.isdir(os.path.join(bdir, x))]
        except OSError:
            continue
        # Prefer modern 26.x layout `dimensions/minecraft/<mc_dim>/region`, then legacy `<world>/region`
        for sd in subdirs:
            modern = os.path.join(sd, "dimensions", "minecraft", mc_dim, "region")
            if os.path.isdir(modern):
                out.append((bname, modern))
        for sd in subdirs:
            leg = os.path.join(sd, legacy_sub)
            if os.path.isdir(leg):
                out.append((bname, leg))
    return out


def _read_single_chunk_raw(mca_path: str, local_cx: int, local_cz: int) -> bytes | None:
    """Fast direct-seek reader for ONE single chunk inside an ``.mca`` region file."""
    idx = (local_cz & 31) * 32 + (local_cx & 31)
    try:
        with open(mca_path, "rb") as fh:
            fh.seek(idx * 4)
            loc = fh.read(4)
            if len(loc) < 4:
                return None
            off = int.from_bytes(loc[:3], "big")
            if off == 0:
                return None
            fh.seek(off * 4096)
            hdr = fh.read(5)
            if len(hdr) < 5:
                return None
            length = struct.unpack(">i", hdr[:4])[0]
            comp = hdr[4]
            if length <= 1 or length > 16 * 1024 * 1024:
                return None
            raw = fh.read(length - 1)
        if comp == 2:
            return zlib.decompress(raw)
        if comp == 1:
            return gzip.decompress(raw)
        if comp == 3:
            return raw
    except (OSError, zlib.error, EOFError, struct.error):
        return None
    return None


def render_build_map_thumbnail(
    world_dir: str | None,
    build: dict[str, Any],
    *,
    half_span: int | None = None,
    out_size: int = 256,
    force: bool = False,
) -> tuple[Image.Image | None, dict[str, Any]]:
    """Render (and cache) a real 1-block-per-pixel Minecraft aerial map thumbnail from the latest world backup."""
    b = normalize_build(build)
    cx_w = int(round(b["center_x"]))
    cz_w = int(round(b["center_z"]))
    dim_key, _dim_lbl, _dim_sh = normalize_dimension(b.get("dimension"))
    span = int(half_span if half_span is not None else max(96, min(160, round(max(b["radius"] * 1.4, b["cam_dist"] * 1.3)))))

    if not world_dir or not os.path.isdir(world_dir):
        return None, {"source": "none", "error": "World folder not loaded"}

    tdir = _thumbs_dir(world_dir)
    sid = _safe_build_id(b)
    png_path = os.path.join(tdir, f"{sid}_map.png")
    meta_path = os.path.join(tdir, f"{sid}_map.json")

    if not force and os.path.isfile(png_path) and os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            if (meta.get("cx") == cx_w and meta.get("cz") == cz_w
                    and meta.get("dim") == dim_key and abs(int(meta.get("half_span", 0)) - span) <= 8):
                img = Image.open(png_path).convert("RGBA")
                if img.size != (out_size, out_size):
                    img = img.resize((out_size, out_size), Image.Resampling.LANCZOS)
                return img, meta
        except Exception:
            pass

    # Find newest backup region dir that actually contains the build's center region file
    center_rx = (cx_w >> 4) >> 5
    center_rz = (cz_w >> 4) >> 5
    target_mca = f"r.{center_rx}.{center_rz}.mca"
    chosen_backup = ""
    chosen_rdir = ""
    for bname, rdir in _find_region_dirs_for_dimension(world_dir, dim_key):
        if os.path.isfile(os.path.join(rdir, target_mca)):
            chosen_backup = bname
            chosen_rdir = rdir
            break

    if not chosen_rdir:
        return None, {"source": "none", "error": f"Region {target_mca} not found in backups"}

    size = span * 2
    min_bx = cx_w - span
    min_bz = cz_w - span
    max_bx = min_bx + size - 1
    max_bz = min_bz + size - 1

    heights = [-32768] * (size * size)
    rgb_buf = bytearray(size * size * 3)
    # Fill missing pixels with deep slate
    for i in range(0, len(rgb_buf), 3):
        rgb_buf[i] = 15
        rgb_buf[i + 1] = 23
        rgb_buf[i + 2] = 42

    c_min_x = min_bx >> 4
    c_max_x = max_bx >> 4
    c_min_z = min_bz >> 4
    c_max_z = max_bz >> 4
    colour_cache: dict[str, tuple[int, int, int]] = {}
    y_min_seen = 9999
    y_max_seen = -9999
    chunks_loaded = 0

    for chx in range(c_min_x, c_max_x + 1):
        for chz in range(c_min_z, c_max_z + 1):
            rx, rz = chx >> 5, chz >> 5
            mca = os.path.join(chosen_rdir, f"r.{rx}.{rz}.mca")
            if not os.path.isfile(mca):
                continue
            raw = _read_single_chunk_raw(mca, chx & 31, chz & 31)
            if not raw:
                continue
            try:
                sections, min_y, hm = terr_mod._fast_sections(raw)
            except Exception:
                continue
            if not sections:
                continue
            chunks_loaded += 1
            motion = hm.get("MOTION_BLOCKING") or hm.get("WORLD_SURFACE")
            bits = 9
            if motion:
                bits = next((bt for bt in range(1, 17) if math.ceil(256 / (64 // bt)) == len(motion)), 9)

            bx0 = chx * 16
            bz0 = chz * 16
            lz_start = max(0, min_bz - bz0)
            lz_end = min(16, max_bz - bz0 + 1)
            lx_start = max(0, min_bx - bx0)
            lx_end = min(16, max_bx - bx0 + 1)

            for lz in range(lz_start, lz_end):
                pz = (bz0 + lz) - min_bz
                row_off = pz * size
                for lx in range(lx_start, lx_end):
                    px = (bx0 + lx) - min_bx
                    if dim_key == "nether":
                        # Scan downward below Nether bedrock ceiling (Y=118..30) to reveal Nether bridges/builds!
                        top = -32768
                        bname_top = None
                        for yy in range(118, 28, -2):
                            bn = terr_mod._block_at(sections, lx, yy, lz)
                            if bn and not bn.endswith("air"):
                                top = yy
                                bname_top = bn
                                break
                        if bname_top is None:
                            continue
                    else:
                        if not motion:
                            continue
                        top = terr_mod._unpack(motion, bits, lz * 16 + lx) + min_y - 1
                        if top < min_y:
                            continue
                        bname_top = terr_mod._block_at(sections, lx, top, lz)
                        if not bname_top:
                            continue

                    if top < y_min_seen:
                        y_min_seen = top
                    if top > y_max_seen:
                        y_max_seen = top
                    heights[row_off + px] = top
                    col = colour_cache.get(bname_top)
                    if col is None:
                        col = terr_mod.block_colour(bname_top)
                        colour_cache[bname_top] = col
                    o3 = (row_off + px) * 3
                    rgb_buf[o3] = col[0]
                    rgb_buf[o3 + 1] = col[1]
                    rgb_buf[o3 + 2] = col[2]

    if chunks_loaded == 0:
        return None, {"source": "none", "error": f"No chunks decoded around ({cx_w}, {cz_w})"}

    # Apply crisp northwest hill-shading so roofs, walls, cliffs & trees stand out in 3D relief!
    for pz in range(size):
        row = pz * size
        prev_row = max(0, pz - 1) * size
        for px in range(size):
            h = heights[row + px]
            if h == -32768:
                continue
            hn = heights[prev_row + px]
            hw = heights[row + max(0, px - 1)]
            dh = 0.0
            if hn != -32768:
                dh += (h - hn) * 0.65
            if hw != -32768:
                dh += (h - hw) * 0.35
            shade = max(0.62, min(1.28, 1.0 + dh * 0.055))
            o3 = (row + px) * 3
            rgb_buf[o3] = min(255, int(rgb_buf[o3] * shade))
            rgb_buf[o3 + 1] = min(255, int(rgb_buf[o3 + 1] * shade))
            rgb_buf[o3 + 2] = min(255, int(rgb_buf[o3 + 2] * shade))

    raw_img = Image.frombytes("RGB", (size, size), bytes(rgb_buf)).convert("RGBA")
    out_img = raw_img.resize((out_size, out_size), Image.Resampling.LANCZOS)
    meta = {
        "source": "backup_map",
        "cx": cx_w,
        "cz": cz_w,
        "dim": dim_key,
        "half_span": span,
        "backup": chosen_backup,
        "chunks": chunks_loaded,
        "min_y": y_min_seen if y_min_seen < 9999 else int(round(b["center_y"])),
        "max_y": y_max_seen if y_max_seen > -9999 else int(round(b["center_y"])),
        "png_path": png_path,
    }
    try:
        raw_img.save(png_path, "PNG")
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
    except OSError:
        pass
    return out_img, meta


def capture_3d_thumbnail(world_dir: str | None, build: dict[str, Any]) -> dict[str, Any]:
    """Capture a live 3D screenshot from running Minecraft (``GET /frame``) and cache as build's 3D thumbnail."""
    if not world_dir or not os.path.isdir(world_dir):
        return {"ok": False, "error": "Load a library world first."}
    link, why = flashlink.find_link(timeout=1.0)
    if link is None:
        return {"ok": False, "error": why}
    try:
        png_bytes = link.frame(width=640)
        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    except Exception as exc:
        return {"ok": False, "error": f"Could not capture 3D frame: {exc}"}
    tdir = _thumbs_dir(world_dir)
    dst = os.path.join(tdir, f"{_safe_build_id(build)}_3d.png")
    img.save(dst, "PNG")
    return {"ok": True, "path": dst, "image": img}


def load_cached_3d_thumbnail(world_dir: str | None, build: dict[str, Any]) -> Image.Image | None:
    if not world_dir or not os.path.isdir(world_dir):
        return None
    dst = os.path.join(world_dir, "build_thumbs", f"{_safe_build_id(build)}_3d.png")
    if not os.path.isfile(dst):
        return None
    try:
        return Image.open(dst).convert("RGBA")
    except Exception:
        return None


# ── Untouched -> Built World-Backup Evolution & Auto-Discovery Engine ──────

def _sample_surface_grid(
    rdir: str,
    cx: int,
    cz: int,
    rad: int,
    *,
    dim_key: str = "overworld",
    step: int = 2,
) -> dict[tuple[int, int], tuple[int, str]]:
    """Fast surface ``(height, block_name)`` grid around ``(cx, cz, rad)`` for backup diffing."""
    grid: dict[tuple[int, int], tuple[int, str]] = {}
    min_bx, max_bx = cx - rad, cx + rad
    min_bz, max_bz = cz - rad, cz + rad
    for chx in range(min_bx >> 4, (max_bx >> 4) + 1):
        for chz in range(min_bz >> 4, (max_bz >> 4) + 1):
            mca = os.path.join(rdir, f"r.{chx >> 5}.{chz >> 5}.mca")
            if not os.path.isfile(mca):
                continue
            raw = _read_single_chunk_raw(mca, chx & 31, chz & 31)
            if not raw:
                continue
            try:
                sections, min_y, hm = terr_mod._fast_sections(raw)
            except Exception:
                continue
            if not sections:
                continue
            motion = hm.get("MOTION_BLOCKING") or hm.get("WORLD_SURFACE")
            bits = 9
            if motion:
                bits = next((bt for bt in range(1, 17) if math.ceil(256 / (64 // bt)) == len(motion)), 9)
            bx0, bz0 = chx * 16, chz * 16
            for lz in range(0, 16, step):
                wz = bz0 + lz
                if wz < min_bz or wz > max_bz:
                    continue
                for lx in range(0, 16, step):
                    wx = bx0 + lx
                    if wx < min_bx or wx > max_bx:
                        continue
                    if dim_key == "nether":
                        top, bn = -32768, None
                        for yy in range(118, 28, -3):
                            b0 = terr_mod._block_at(sections, lx, yy, lz)
                            if b0 and not b0.endswith("air"):
                                top, bn = yy, b0
                                break
                        if bn:
                            grid[(wx, wz)] = (top, bn)
                    else:
                        if not motion:
                            continue
                        top = terr_mod._unpack(motion, bits, lz * 16 + lx) + min_y - 1
                        if top < min_y:
                            continue
                        bn = terr_mod._block_at(sections, lx, top, lz)
                        if bn:
                            grid[(wx, wz)] = (top, bn)
    return grid


def _render_region_patch_image(
    rdir: str,
    cx: int,
    cz: int,
    span: int,
    *,
    dim_key: str = "overworld",
    out_size: int = 160,
) -> Image.Image | None:
    """Render one aerial Minecraft map snapshot from a specific backup's region directory."""
    size = span * 2
    min_bx, min_bz = cx - span, cz - span
    max_bx, max_bz = min_bx + size - 1, min_bz + size - 1
    heights = [-32768] * (size * size)
    rgb = bytearray(size * size * 3)
    for i in range(0, len(rgb), 3):
        rgb[i], rgb[i + 1], rgb[i + 2] = 15, 23, 42
    cc: dict[str, tuple[int, int, int]] = {}
    chunks_ok = 0
    for chx in range(min_bx >> 4, (max_bx >> 4) + 1):
        for chz in range(min_bz >> 4, (max_bz >> 4) + 1):
            mca = os.path.join(rdir, f"r.{chx >> 5}.{chz >> 5}.mca")
            if not os.path.isfile(mca):
                continue
            raw = _read_single_chunk_raw(mca, chx & 31, chz & 31)
            if not raw:
                continue
            try:
                sections, min_y, hm = terr_mod._fast_sections(raw)
            except Exception:
                continue
            if not sections:
                continue
            chunks_ok += 1
            motion = hm.get("MOTION_BLOCKING") or hm.get("WORLD_SURFACE")
            bits = next((bt for bt in range(1, 17) if math.ceil(256 / (64 // bt)) == len(motion)), 9) if motion else 9
            bx0, bz0 = chx * 16, chz * 16
            for lz in range(max(0, min_bz - bz0), min(16, max_bz - bz0 + 1)):
                pz = (bz0 + lz) - min_bz
                roff = pz * size
                for lx in range(max(0, min_bx - bx0), min(16, max_bx - bx0 + 1)):
                    px = (bx0 + lx) - min_bx
                    if dim_key == "nether":
                        top, bn = -32768, None
                        for yy in range(118, 28, -2):
                            b0 = terr_mod._block_at(sections, lx, yy, lz)
                            if b0 and not b0.endswith("air"):
                                top, bn = yy, b0
                                break
                        if not bn:
                            continue
                    else:
                        if not motion:
                            continue
                        top = terr_mod._unpack(motion, bits, lz * 16 + lx) + min_y - 1
                        if top < min_y:
                            continue
                        bn = terr_mod._block_at(sections, lx, top, lz)
                        if not bn:
                            continue
                    heights[roff + px] = top
                    col = cc.get(bn)
                    if col is None:
                        col = terr_mod.block_colour(bn)
                        cc[bn] = col
                    o3 = (roff + px) * 3
                    rgb[o3], rgb[o3 + 1], rgb[o3 + 2] = col
    if chunks_ok == 0:
        return None
    for pz in range(size):
        row = pz * size
        prow = max(0, pz - 1) * size
        for px in range(size):
            h = heights[row + px]
            if h == -32768:
                continue
            hn = heights[prow + px]
            hw = heights[row + max(0, px - 1)]
            dh = (0.65 * (h - hn) if hn != -32768 else 0.0) + (0.35 * (h - hw) if hw != -32768 else 0.0)
            sh = max(0.62, min(1.28, 1.0 + dh * 0.055))
            o3 = (row + px) * 3
            rgb[o3] = min(255, int(rgb[o3] * sh))
            rgb[o3 + 1] = min(255, int(rgb[o3 + 1] * sh))
            rgb[o3 + 2] = min(255, int(rgb[o3 + 2] * sh))
    return Image.frombytes("RGB", (size, size), bytes(rgb)).convert("RGBA").resize((out_size, out_size), Image.Resampling.LANCZOS)


def _backup_date_to_ts(bname: str) -> float:
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:[\s_T](\d{2})-(\d{2}))?", bname or "")
    if not m:
        return 0.0
    yr, mo, dy = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hr, mn = int(m.group(4) or 0), int(m.group(5) or 0)
    try:
        return _dt.datetime(yr, mo, dy, hr, mn, tzinfo=_dt.timezone.utc).timestamp()
    except ValueError:
        return 0.0


def load_cached_evolution(world_dir: str | None, build: dict[str, Any]) -> dict[str, Any] | None:
    if not world_dir or not os.path.isdir(world_dir):
        return None
    b = normalize_build(build)
    p = os.path.join(world_dir, "build_thumbs", f"{_safe_build_id(b)}_evo.json")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as fh:
            evo = json.load(fh)
        if (evo.get("cx") == int(round(b["center_x"])) and evo.get("cz") == int(round(b["center_z"]))
                and evo.get("dim") == normalize_dimension(b.get("dimension"))[0]
                and abs(int(evo.get("radius", 0)) - int(round(b["radius"]))) <= 10):
            return evo
    except Exception:
        pass
    return None


def analyze_build_evolution(
    world_dir: str | None,
    build: dict[str, Any],
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Diff *build*'s area across ALL chronological world backups to find exact Untouched -> Built windows!

    Also renders & caches Before (Untouched), Mid-Build, and Final aerial thumbnails so you can
    visually confirm the build started from untouched terrain and jump straight to the real construction dates!
    """
    from . import progress as prog_mod
    b = normalize_build(build)
    if not world_dir or not os.path.isdir(world_dir):
        return {"ok": False, "error": "Load a library world with backups first."}

    if not force:
        cached = load_cached_evolution(world_dir, b)
        if cached:
            return cached

    cx = int(round(b["center_x"]))
    cz = int(round(b["center_z"]))
    rad = int(round(b["radius"]))
    dim_key, _dl, _ds = normalize_dimension(b.get("dimension"))

    # Deduplicate by backup name in priority order (modern dimensions/minecraft/<dim>/region FIRST!), then sort oldest -> newest!
    all_rdirs = _find_region_dirs_for_dimension(world_dir, dim_key)
    target_mca = f"r.{(cx >> 4) >> 5}.{(cz >> 4) >> 5}.mca"
    by_bname: dict[str, str] = {}
    for bname, rdir in all_rdirs:
        if bname not in by_bname and os.path.isfile(os.path.join(rdir, target_mca)):
            by_bname[bname] = rdir
    ordered_backups = sorted(by_bname.items(), key=lambda kv: kv[0])
    if len(ordered_backups) < 2:
        return {"ok": False, "error": f"Need at least 2 backups containing {target_mca} to detect Untouched -> Built changes."}

    prev_grid: dict | None = None
    prev_bname = ""
    prev_rdir = ""
    windows: list[dict[str, Any]] = []
    loaded_backups: list[tuple[str, str]] = []
    all_chg_x: list[int] = []
    all_chg_z: list[int] = []
    all_chg_y: list[int] = []

    for idx, (bname, rdir) in enumerate(ordered_backups):
        prog_mod.check()
        prog_mod.report(idx, len(ordered_backups) + 1, f"Scanning backup {bname[:10]} ({idx + 1}/{len(ordered_backups)})…")
        g = _sample_surface_grid(rdir, cx, cz, rad, dim_key=dim_key, step=2)
        if not g:
            continue
        loaded_backups.append((bname, rdir))
        if prev_grid is not None:
            chg = 0
            xs: list[int] = []
            zs: list[int] = []
            ys: list[int] = []
            for k, v in g.items():
                pv = prev_grid.get(k)
                if pv is not None and (pv[1] != v[1] or abs(pv[0] - v[0]) >= 1):
                    chg += 1
                    xs.append(k[0])
                    zs.append(k[1])
                    ys.append(v[0])
            est_blocks = chg * 4
            if est_blocks >= 40:
                c_x = int(round(sum(xs) / len(xs)))
                c_z = int(round(sum(zs) / len(zs)))
                c_y = int(round(sum(ys) / len(ys)))
                all_chg_x.extend(xs)
                all_chg_z.extend(zs)
                all_chg_y.extend(ys)
                s_ts = _backup_date_to_ts(prev_bname)
                e_ts = _backup_date_to_ts(bname)
                s_dt = _dt.datetime.fromtimestamp(s_ts, tz=_dt.timezone.utc) if s_ts else None
                e_dt = _dt.datetime.fromtimestamp(e_ts, tz=_dt.timezone.utc) if e_ts else None
                windows.append({
                    "from_backup": prev_bname,
                    "to_backup": bname,
                    "from_date": prev_bname[:10],
                    "to_date": bname[:10],
                    "start_ts": s_ts,
                    "end_ts": e_ts,
                    "start_year": s_dt.year if s_dt else 0,
                    "end_year": e_dt.year if e_dt else 0,
                    "start_doy": s_dt.timetuple().tm_yday if s_dt else 1,
                    "end_doy": e_dt.timetuple().tm_yday if e_dt else 365,
                    "blocks_changed": est_blocks,
                    "centroid": [c_x, c_y, c_z],
                })
        prev_grid = g
        prev_bname = bname
        prev_rdir = rdir

    total_changed = sum(w["blocks_changed"] for w in windows)
    # Identify the exact "Untouched Before" backup (just before first major construction >= 150 blocks, or oldest loaded)
    major = [w for w in windows if w["blocks_changed"] >= 150] or windows
    untouched_bname = major[0]["from_backup"] if major else (loaded_backups[0][0] if loaded_backups else "")
    first_built_bname = major[0]["to_backup"] if major else (loaded_backups[-1][0] if loaded_backups else "")
    final_bname = loaded_backups[-1][0] if loaded_backups else ""
    mid_bname = major[len(major) // 2]["to_backup"] if len(major) >= 2 else first_built_bname

    # Render Before (Untouched) / Mid-Build / Final thumbnails!
    tdir = _thumbs_dir(world_dir)
    sid = _safe_build_id(b)
    span = max(84, min(140, int(round(rad * 1.25))))
    snap_paths: dict[str, str] = {}
    prog_mod.report(len(ordered_backups), len(ordered_backups) + 1, "Rendering Before / Mid / Final thumbnails…")
    for tag, bnm in (("before", untouched_bname), ("mid", mid_bname), ("after", final_bname)):
        rd = by_bname.get(bnm)
        if not rd:
            continue
        im = _render_region_patch_image(rd, cx, cz, span, dim_key=dim_key, out_size=480)
        if im is not None:
            outp = os.path.join(tdir, f"{sid}_evo_{tag}.png")
            im.save(outp, "PNG")
            snap_paths[tag] = outp

    built_centroid = (
        [int(round(sum(all_chg_x) / len(all_chg_x))),
         int(round(sum(all_chg_y) / len(all_chg_y))),
         int(round(sum(all_chg_z) / len(all_chg_z)))]
        if all_chg_x else [cx, int(round(b["center_y"])), cz]
    )

    evo = {
        "ok": True,
        "cx": cx,
        "cz": cz,
        "radius": rad,
        "dim": dim_key,
        "backups_checked": len(loaded_backups),
        "first_loaded_backup": loaded_backups[0][0] if loaded_backups else "",
        "untouched_backup": untouched_bname,
        "mid_backup": mid_bname,
        "final_backup": final_bname,
        "total_blocks_changed": total_changed,
        "built_centroid": built_centroid,
        "windows": windows,
        "major_windows": major,
        "snap_paths": snap_paths,
    }
    try:
        with open(os.path.join(tdir, f"{sid}_evo.json"), "w", encoding="utf-8") as fh:
            json.dump(evo, fh, indent=2)
    except OSError:
        pass
    return evo


def pick_true_construction_sessions(
    recs: list[dict[str, Any]],
    build: dict[str, Any],
    evo: dict[str, Any] | None,
    *,
    target_count: int = 5,
    include_other_players: bool = False,
) -> dict[str, Any]:
    """Pick recordings specifically from the Untouched -> Built construction window where blocks were placed!

    1. Filters *recs* to the real backup-diff construction windows (starting from *untouched_backup*!)
       whenever any recordings fall inside those windows.
    2. Scans candidate recordings for ACTUAL base presence (and prioritizes sessions with real block changes),
       selecting an early 'before/foundation' recording + evenly spaced peak construction milestones!
    """
    from . import progress as prog_mod
    b = normalize_build(build)
    cx, cz, rad = b["center_x"], b["center_z"], b["radius"]
    players = {b["player"]} if (not include_other_players and b.get("player")) else None

    major = (evo or {}).get("major_windows") or (evo or {}).get("windows") or []
    # Restrict candidates to recordings overlapping major construction windows (with 3-day pad before start!)
    cand_indices: list[int] = []
    if major:
        for i, r in enumerate(recs):
            ts = float(r.get("start_ts") or 0)
            if ts <= 0:
                continue
            for w in major:
                if (float(w.get("start_ts") or 0) - 3 * 86400.0) <= ts <= (float(w.get("end_ts") or 0) + 86400.0):
                    cand_indices.append(i)
                    break
    used_evo_filter = bool(cand_indices)
    if not cand_indices:
        cand_indices = list(range(len(recs)))

    matching: list[int] = []
    dists: dict[int, float | None] = {}
    n = len(cand_indices)
    for step_i, idx in enumerate(cand_indices):
        prog_mod.check()
        r = recs[idx]
        prog_mod.report(step_i, max(1, n), f"Checking construction session ({step_i + 1}/{n}): {r.get('filename', '')}…")
        q = areatimelapse.quick_check_recording_at_base(r["path"], cx, cz, rad, players=players)
        dists[idx] = q.get("min_dist")
        if q.get("at_base"):
            matching.append(idx)

    picked: list[int] = []
    if matching:
        # Always include the EARLIEST matching session (shows untouched / foundation!) + evenly spaced milestones
        long_m = [i for i in matching if float(recs[i].get("duration_sec") or 0) >= 600.0]
        pool = long_m if len(long_m) >= min(target_count, len(matching)) else matching
        # Ensure the very earliest matching session is anchored at the start!
        if matching[0] not in pool:
            pool = [matching[0]] + pool
        k = max(1, min(int(target_count), len(pool)))
        if k == 1:
            picked = [pool[0]]
        else:
            seen: set[int] = set()
            for j in range(k):
                pos = int(round(j * (len(pool) - 1) / float(k - 1)))
                ii = pool[pos]
                if ii not in seen:
                    picked.append(ii)
                    seen.add(ii)
            picked.sort()

    closest_idx = min((i for i, d in dists.items() if d is not None), key=lambda i: dists[i], default=None)
    return {
        "used_evo_filter": used_evo_filter,
        "candidates_scanned": n,
        "matching_indices": matching,
        "picked_indices": picked,
        "closest_dist": dists.get(closest_idx) if closest_idx is not None else None,
        "major_windows": major,
    }


def discover_untouched_to_built_sites(
    world_dir: str,
    *,
    dim_key: str = "overworld",
    min_blocks_changed: int = 350,
    top_n: int = 20,
) -> list[dict[str, Any]]:
    """Scan ALL region files across oldest vs newest world backups to discover EVERY major untouched -> built site!"""
    from . import progress as prog_mod
    # Deduplicate by backup name in priority order (modern Main_world/dimensions/... FIRST!), then sort oldest -> newest!
    all_rdirs = _find_region_dirs_for_dimension(world_dir, dim_key)
    by_bname: dict[str, str] = {}
    for bname, rdir in all_rdirs:
        if bname not in by_bname:
            by_bname[bname] = rdir
    ordered = sorted(by_bname.items(), key=lambda kv: kv[0])
    if len(ordered) < 2:
        return []

    # Use newest backup's region list; compare each region against the OLDEST backup that contains that same region!
    newest_name, newest_rdir = ordered[-1]
    mca_files = sorted([f for f in os.listdir(newest_rdir) if re.fullmatch(r"r\.-?\d+\.-?\d+\.mca", f)])
    cells: dict[tuple[int, int], dict[str, Any]] = {}  # 96x96 world cells

    for fi, mca_name in enumerate(mca_files):
        prog_mod.check()
        prog_mod.report(fi, max(1, len(mca_files)), f"Scanning world regions ({fi + 1}/{len(mca_files)}): {mca_name}…")
        # Find earliest backup containing this region file (represents untouched baseline!)
        oldest_name, oldest_rdir = None, None
        for bname, rdir in ordered[:-1]:
            if os.path.isfile(os.path.join(rdir, mca_name)):
                oldest_name, oldest_rdir = bname, rdir
                break
        if not oldest_rdir:
            continue
        p_old = os.path.join(oldest_rdir, mca_name)
        p_new = os.path.join(newest_rdir, mca_name)
        try:
            if os.path.getsize(p_old) == os.path.getsize(p_new) and os.path.getsize(p_new) < 16384:
                continue
        except OSError:
            continue

        t_old = terr_mod.read_region_surface(p_old, step=4)
        t_new = terr_mod.read_region_surface(p_new, step=4)
        if t_old is None or t_new is None:
            continue
        sz = t_new.size
        base_x = t_new.rx * 512
        base_z = t_new.rz * 512
        oh, nh = t_old.heights, t_new.heights
        oc, nc = t_old.colours, t_new.colours
        nodata = terr_mod.Tile.NO_DATA

        for iz in range(sz):
            row = iz * sz
            wz = base_z + iz * 4
            for ix in range(sz):
                idx = row + ix
                h0, h1 = oh[idx], nh[idx]
                if h0 == nodata or h1 == nodata:
                    continue
                o3 = idx * 3
                if abs(h1 - h0) >= 2 or oc[o3:o3 + 3] != nc[o3:o3 + 3]:
                    wx = base_x + ix * 4
                    ck = (wx // 96, wz // 96)
                    c = cells.get(ck)
                    if c is None:
                        c = {"cnt": 0, "sx": 0.0, "sy": 0.0, "sz": 0.0, "untouched": oldest_name[:10], "final": newest_name[:10]}
                        cells[ck] = c
                    c["cnt"] += 16  # 4x4 block cell
                    c["sx"] += wx * 16
                    c["sy"] += h1 * 16
                    c["sz"] += wz * 16

    # Merge adjacent hot cells into distinct builds
    hot = [c for c in cells.values() if c["cnt"] >= min_blocks_changed]
    hot.sort(key=lambda c: -c["cnt"])
    merged: list[dict[str, Any]] = []
    for c in hot:
        cx = c["sx"] / c["cnt"]
        cy = c["sy"] / c["cnt"]
        cz = c["sz"] / c["cnt"]
        hit = None
        for m in merged:
            if math.hypot(m["center_x"] - cx, m["center_z"] - cz) <= 135.0:
                hit = m
                break
        if hit is not None:
            tot = hit["blocks_changed"] + c["cnt"]
            hit["center_x"] = (hit["center_x"] * hit["blocks_changed"] + cx * c["cnt"]) / tot
            hit["center_y"] = (hit["center_y"] * hit["blocks_changed"] + cy * c["cnt"]) / tot
            hit["center_z"] = (hit["center_z"] * hit["blocks_changed"] + cz * c["cnt"]) / tot
            hit["blocks_changed"] = tot
        else:
            merged.append({
                "center_x": cx,
                "center_y": cy,
                "center_z": cz,
                "blocks_changed": int(c["cnt"]),
                "untouched_date": c["untouched"],
                "final_date": c["final"],
                "dimension": dim_key,
            })

    merged.sort(key=lambda m: -m["blocks_changed"])
    out = []
    for idx, m in enumerate(merged[:top_n], 1):
        out.append({
            "rank": idx,
            "center_x": round(m["center_x"], 1),
            "center_y": round(m["center_y"], 1),
            "center_z": round(m["center_z"], 1),
            "blocks_changed": m["blocks_changed"],
            "untouched_date": m["untouched_date"],
            "final_date": m["final_date"],
            "dimension": dim_key,
        })
    return out


# ── Interactive World Map Area Picker & Chronological Full-Year / Per-Month Engine ──

_REGION_TILE_CACHE: dict[tuple[str, int], Any] = {}
_REGION_TILE_CACHE_MAX = 180
_TERRAIN_3D_CACHE: dict[tuple, dict[str, Any]] = {}


def sample_build_terrain_3d(
    world_dir: str | None,
    build: dict[str, Any],
    *,
    grid_n: int = 52,
    half_span: float | None = None,
) -> dict[str, Any] | None:
    """Fast cached ``grid_n x grid_n`` 3D Minecraft terrain height + colour grid around *build*.

    Used by the interactive **3D Isometric Camera View** and **Side-Profile Y-Axis Sightline**
    so you can literally see hills, cliffs & buildings in 3D and drag Camera +Y / Center Y cleanly!
    """
    b = normalize_build(build)
    cx = float(b["center_x"])
    cz = float(b["center_z"])
    dim_key, _dl, _ds = normalize_dimension(b.get("dimension"))
    span = float(
        half_span
        if half_span is not None
        else max(90.0, min(190.0, max(float(b["radius"]) * 1.35, float(b["cam_dist"]) * 1.32)))
    )
    backups = list_world_backups(world_dir, dim_key)
    if not backups:
        return None
    chosen_bn, chosen_rd = backups[-1]
    ck = (chosen_rd, int(round(cx / 8.0)), int(round(cz / 8.0)), int(round(span / 8.0)), int(grid_n))
    cached = _TERRAIN_3D_CACHE.get(ck)
    if cached is not None:
        return cached

    step = 2 if span <= 150.0 else 4
    n = max(24, min(72, int(grid_n)))
    min_bx = cx - span
    min_bz = cz - span
    cell_w = (span * 2.0) / float(n - 1)
    heights: list[list[float | None]] = [[None] * n for _ in range(n)]
    colours: list[list[tuple[int, int, int]]] = [[(30, 41, 59)] * n for _ in range(n)]
    nodata = terr_mod.Tile.NO_DATA
    y_min = 9999.0
    y_max = -9999.0

    # Gather needed region tiles once via shared cache
    tiles: dict[tuple[int, int], Any] = {}
    rx0 = math.floor(min_bx / 512.0)
    rx1 = math.floor((cx + span) / 512.0)
    rz0 = math.floor(min_bz / 512.0)
    rz1 = math.floor((cz + span) / 512.0)
    for rx in range(rx0, rx1 + 1):
        for rz in range(rz0, rz1 + 1):
            mca = os.path.join(chosen_rd, f"r.{rx}.{rz}.mca")
            if os.path.isfile(mca):
                t = _get_cached_region_surface(mca, step)
                if t is not None:
                    tiles[(rx, rz)] = t
    if not tiles:
        return None

    for iz in range(n):
        wz = min_bz + iz * cell_w
        rz = math.floor(wz / 512.0)
        lz_tile = int((wz - rz * 512.0) / step)
        for ix in range(n):
            wx = min_bx + ix * cell_w
            rx = math.floor(wx / 512.0)
            t = tiles.get((rx, rz))
            if t is None:
                continue
            lx_tile = int((wx - rx * 512.0) / step)
            if 0 <= lx_tile < t.size and 0 <= lz_tile < t.size:
                idx = lz_tile * t.size + lx_tile
                h = t.heights[idx]
                if h != nodata:
                    hf = float(h)
                    heights[iz][ix] = hf
                    if hf < y_min:
                        y_min = hf
                    if hf > y_max:
                        y_max = hf
                    o3 = idx * 3
                    colours[iz][ix] = (int(t.colours[o3]), int(t.colours[o3 + 1]), int(t.colours[o3 + 2]))

    if y_min > y_max:
        return None
    res = {
        "cx": cx,
        "cz": cz,
        "half_span": span,
        "n": n,
        "heights": heights,
        "colours": colours,
        "min_y": y_min,
        "max_y": y_max,
        "backup": chosen_bn,
    }
    if len(_TERRAIN_3D_CACHE) > 24:
        _TERRAIN_3D_CACHE.clear()
    _TERRAIN_3D_CACHE[ck] = res
    return res


def _get_cached_region_surface(mca_path: str, step: int):
    key = (mca_path, int(step))
    tile = _REGION_TILE_CACHE.get(key)
    if tile is not None:
        return tile
    tile = terr_mod.read_region_surface(mca_path, step=int(step))
    if tile is not None:
        if len(_REGION_TILE_CACHE) >= _REGION_TILE_CACHE_MAX:
            # Drop oldest quarter
            for old_k in list(_REGION_TILE_CACHE.keys())[:45]:
                _REGION_TILE_CACHE.pop(old_k, None)
        _REGION_TILE_CACHE[key] = tile
    return tile


def list_world_backups(world_dir: str | None, dim_key: str = "overworld") -> list[tuple[str, str]]:
    """Return deduplicated chronological ``[(backup_name, region_dir), ...]`` (oldest -> newest)."""
    if not world_dir or not os.path.isdir(world_dir):
        return []
    all_rdirs = _find_region_dirs_for_dimension(world_dir, dim_key)
    by_bname: dict[str, str] = {}
    for bname, rdir in all_rdirs:
        if bname not in by_bname:
            by_bname[bname] = rdir
    return sorted(by_bname.items(), key=lambda kv: kv[0])


def sample_surface_y(
    world_dir: str | None,
    dim_key: str,
    wx: float,
    wz: float,
    *,
    backup_name: str | None = None,
    default_y: float = 72.0,
) -> float:
    """Fast (<1ms) single-block surface elevation lookup from the world's ``.mca`` region file."""
    backups = list_world_backups(world_dir, dim_key)
    if not backups:
        return round(float(default_y), 1)
    rdir = None
    if backup_name:
        for bn, rd in backups:
            if bn == backup_name:
                rdir = rd
                break
    if not rdir:
        rdir = backups[-1][1]
    bx, bz = int(round(wx)), int(round(wz))
    chx, chz = bx >> 4, bz >> 4
    mca = os.path.join(rdir, f"r.{chx >> 5}.{chz >> 5}.mca")
    if not os.path.isfile(mca):
        return round(float(default_y), 1)
    raw = _read_single_chunk_raw(mca, chx & 31, chz & 31)
    if not raw:
        return round(float(default_y), 1)
    try:
        sections, min_y, hm = terr_mod._fast_sections(raw)
        if not sections:
            return round(float(default_y), 1)
        lx, lz = bx & 15, bz & 15
        if dim_key == "nether":
            for yy in range(118, 28, -2):
                bn = terr_mod._block_at(sections, lx, yy, lz)
                if bn and not bn.endswith("air"):
                    return float(yy)
            return round(float(default_y), 1)
        motion = hm.get("MOTION_BLOCKING") or hm.get("WORLD_SURFACE")
        if not motion:
            return round(float(default_y), 1)
        bits = next((bt for bt in range(1, 17) if math.ceil(256 / (64 // bt)) == len(motion)), 9)
        top = terr_mod._unpack(motion, bits, lz * 16 + lx) + min_y - 1
        if top >= min_y:
            return float(top)
    except Exception:
        pass
    return round(float(default_y), 1)


def render_world_overview_map(
    world_dir: str | None,
    *,
    dim_key: str = "overworld",
    backup_name: str | None = None,
    center_x: float = 0.0,
    center_z: float = 0.0,
    half_span: float = 1024.0,
    out_size: int = 620,
) -> tuple[Image.Image | None, dict[str, Any]]:
    """Render an interactive hill-shaded Minecraft map viewport around ``(center_x, center_z)``.

    Uses fast cached ``read_region_surface`` tiles so panning & zooming anywhere across the server
    map (or toggling **Oldest 2025 Untouched** vs **Latest Built** backup!) feels instant.
    """
    backups = list_world_backups(world_dir, dim_key)
    if not backups:
        return None, {"error": "No world backups found for this dimension."}

    chosen_bn, chosen_rd = backups[-1]
    if backup_name:
        for bn, rd in backups:
            if bn == backup_name:
                chosen_bn, chosen_rd = bn, rd
                break

    cx = float(center_x)
    cz = float(center_z)
    span = max(96.0, min(8192.0, float(half_span)))
    min_bx = cx - span
    max_bx = cx + span
    min_bz = cz - span
    max_bz = cz + span

    # Adaptive block sampling stride for snappy pan/zoom at any zoom level
    if span <= 180:
        step = 1
    elif span <= 420:
        step = 2
    elif span <= 1150:
        step = 4
    elif span <= 2600:
        step = 8
    else:
        step = 16

    # Discover world bounds quickly from region filenames
    w_min_rx, w_max_rx, w_min_rz, w_max_rz = 999999, -999999, 999999, -999999
    try:
        for fn in os.listdir(chosen_rd):
            m = re.fullmatch(r"r\.(-?\d+)\.(-?\d+)\.mca", fn)
            if m:
                rx0, rz0 = int(m.group(1)), int(m.group(2))
                w_min_rx = min(w_min_rx, rx0)
                w_max_rx = max(w_max_rx, rx0)
                w_min_rz = min(w_min_rz, rz0)
                w_max_rz = max(w_max_rz, rz0)
    except OSError:
        pass

    # For tight close-up zoom (step == 1), use direct high-detail patch renderer!
    if step == 1:
        im = _render_region_patch_image(
            chosen_rd, int(round(cx)), int(round(cz)), int(round(span)),
            dim_key=dim_key, out_size=out_size,
        )
        meta = {
            "backup": chosen_bn,
            "dim": dim_key,
            "center_x": cx,
            "center_z": cz,
            "half_span": span,
            "step": step,
            "world_bounds": (w_min_rx * 512, (w_max_rx + 1) * 512, w_min_rz * 512, (w_max_rz + 1) * 512)
            if w_min_rx <= w_max_rx else (-2048, 2048, -2048, 2048),
        }
        return im, meta

    grid_w = max(64, int(math.ceil((span * 2.0) / step)))
    rgb = bytearray(grid_w * grid_w * 3)
    for i in range(0, len(rgb), 3):
        rgb[i], rgb[i + 1], rgb[i + 2] = 12, 19, 34
    heights = [-32768] * (grid_w * grid_w)
    nodata = terr_mod.Tile.NO_DATA

    rx_min = math.floor(min_bx / 512.0)
    rx_max = math.floor(max_bx / 512.0)
    rz_min = math.floor(min_bz / 512.0)
    rz_max = math.floor(max_bz / 512.0)
    regions_loaded = 0

    for rx in range(rx_min, rx_max + 1):
        for rz in range(rz_min, rz_max + 1):
            mca = os.path.join(chosen_rd, f"r.{rx}.{rz}.mca")
            if not os.path.isfile(mca):
                continue
            tile = _get_cached_region_surface(mca, step)
            if tile is None:
                continue
            regions_loaded += 1
            sz = tile.size
            base_x = rx * 512
            base_z = rz * 512
            th = tile.heights
            tc = tile.colours
            iz0 = max(0, int(math.floor((min_bz - base_z) / step)))
            iz1 = min(sz, int(math.ceil((max_bz - base_z) / step)))
            ix0 = max(0, int(math.floor((min_bx - base_x) / step)))
            ix1 = min(sz, int(math.ceil((max_bx - base_x) / step)))
            for iz in range(iz0, iz1):
                wz = base_z + iz * step
                pz = int((wz - min_bz) / step)
                if pz < 0 or pz >= grid_w:
                    continue
                trow = iz * sz
                drow = pz * grid_w
                for ix in range(ix0, ix1):
                    wx = base_x + ix * step
                    px = int((wx - min_bx) / step)
                    if px < 0 or px >= grid_w:
                        continue
                    ti = trow + ix
                    h = th[ti]
                    if h == nodata:
                        continue
                    heights[drow + px] = h
                    s3 = ti * 3
                    d3 = (drow + px) * 3
                    rgb[d3] = tc[s3]
                    rgb[d3 + 1] = tc[s3 + 1]
                    rgb[d3 + 2] = tc[s3 + 2]

    # Hill-shading so structures, cliffs, roads & rivers jump off the map!
    for pz in range(grid_w):
        row = pz * grid_w
        prow = max(0, pz - 1) * grid_w
        for px in range(grid_w):
            h = heights[row + px]
            if h == -32768:
                continue
            hn = heights[prow + px]
            hw = heights[row + max(0, px - 1)]
            dh = (0.65 * (h - hn) if hn != -32768 else 0.0) + (0.35 * (h - hw) if hw != -32768 else 0.0)
            sh = max(0.65, min(1.25, 1.0 + dh * 0.045))
            o3 = (row + px) * 3
            rgb[o3] = min(255, int(rgb[o3] * sh))
            rgb[o3 + 1] = min(255, int(rgb[o3 + 1] * sh))
            rgb[o3 + 2] = min(255, int(rgb[o3 + 2] * sh))

    raw_im = Image.frombytes("RGB", (grid_w, grid_w), bytes(rgb)).convert("RGBA")
    out_im = raw_im.resize((out_size, out_size), Image.Resampling.BILINEAR)
    meta = {
        "backup": chosen_bn,
        "dim": dim_key,
        "center_x": cx,
        "center_z": cz,
        "half_span": span,
        "step": step,
        "regions_loaded": regions_loaded,
        "world_bounds": (w_min_rx * 512, (w_max_rx + 1) * 512, w_min_rz * 512, (w_max_rz + 1) * 512)
        if w_min_rx <= w_max_rx else (-2048, 2048, -2048, 2048),
    }
    return out_im, meta


PERIOD_MODES: list[tuple[str, str]] = [
    ("2025_full", "📅 Full 2025 — Beginning → End (Apr–Dec 2025)"),
    ("per_month_2025", "📆 2025 Per Month (1 Replay per Active Month)"),
    ("single_month", "🗓 Single Month (Pick Exact Month YYYY-MM)"),
    ("2026_full", "📅 Full 2026 — Beginning → End (Jan–Dec 2026)"),
    ("per_month_2026", "📆 2026 Per Month (1 Replay per Active Month)"),
    ("all_time", "🌍 All-Time — Very Beginning (2025) → Latest (2026)"),
    ("per_month_all", "📆 All-Time Per Month (1 Replay per Month)"),
    ("custom", "✂ Custom Date Range (From YYYY-MM-DD → To YYYY-MM-DD)"),
]


def list_available_months(data) -> list[str]:
    """Return sorted ``YYYY-MM`` months with valid recordings across the whole world."""
    months: set[str] = set()
    if data is None or not getattr(data, "replays", None):
        return []
    for r in data.replays:
        st = getattr(r, "start", None)
        if st:
            months.add(st.strftime("%Y-%m"))
    return sorted(months)


def collect_recordings_for_period(
    data,
    build: dict[str, Any],
    *,
    period_mode: str = "2025_full",
    single_month: str = "",
    custom_start: str = "",
    custom_end: str = "",
    include_other_players: bool = True,
) -> list[dict[str, Any]]:
    """Collect ALL valid recordings across ALL MC versions in *period_mode*, strictly oldest -> newest!"""
    groups = find_recordings_for_build(data, build, include_other_players=include_other_players)
    flat: list[dict[str, Any]] = []
    for rs in groups.values():
        flat.extend(rs)
    flat.sort(key=lambda r: (float(r.get("start_ts") or 0), str(r.get("filename") or "")))

    pm = str(period_mode or "2025_full").strip().lower()
    out: list[dict[str, Any]] = []
    for r in flat:
        yr = int(r.get("year") or 0)
        mo = int(r.get("month") or 0)
        ym = f"{yr:04d}-{mo:02d}" if (yr > 0 and mo > 0) else ""
        d_str = str(r.get("date") or "")[:10]
        if pm in ("2025_full", "per_month_2025"):
            if yr != 2025:
                continue
        elif pm in ("2026_full", "per_month_2026"):
            if yr != 2026:
                continue
        elif pm == "single_month":
            if single_month and ym != single_month.strip():
                continue
        elif pm == "custom":
            if custom_start and d_str and d_str < custom_start.strip():
                continue
            if custom_end and d_str and d_str > custom_end.strip():
                continue
        r2 = dict(r)
        r2["ym"] = ym
        out.append(r2)
    return out


def plan_chronological_area_timelapse(
    data,
    build: dict[str, Any],
    *,
    period_mode: str = "2025_full",
    single_month: str = "",
    custom_start: str = "",
    custom_end: str = "",
    per_month_cap: int = 3,
    include_other_players: bool = True,
) -> dict[str, Any]:
    """Scan ALL recordings in the chosen period (including early 2025 1.21.5 .mcpr!) from the VERY BEGINNING!

    - Always anchors the EARLIEST recording where anyone enters ``(center_x, center_z, radius)``.
    - Picks up to *per_month_cap* evenly spaced sessions per month (or ALL when ``per_month_cap <= 0``).
    - Groups into chronological MC-version-safe chapters (or 1 chapter per month in ``per_month_*`` modes),
      every chapter locked to the EXACT same camera pose & style!
    """
    from . import progress as prog_mod

    b = normalize_build(build)
    cx, cz, rad = b["center_x"], b["center_z"], b["radius"]
    players = {b["player"]} if (not include_other_players and b.get("player")) else None

    cands = collect_recordings_for_period(
        data, b,
        period_mode=period_mode,
        single_month=single_month,
        custom_start=custom_start,
        custom_end=custom_end,
        include_other_players=include_other_players,
    )
    if not cands:
        return {
            "ok": False,
            "error": "No recordings exist in that date range. Try 'All-Time' or unchecking 'Builder only'.",
            "scanned": 0,
            "matching": [],
            "chapters": [],
        }

    from concurrent.futures import ThreadPoolExecutor, as_completed

    matching_idx: list[int] = []
    closest_dist: float | None = None
    n = len(cands)
    done_cnt = 0

    def _check_one(idx: int) -> tuple[int, dict]:
        r = cands[idx]
        return idx, areatimelapse.quick_check_recording_at_base(r["path"], cx, cz, rad, players=players)

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(_check_one, i) for i in range(n)]
        for fut in as_completed(futs):
            prog_mod.check()
            idx, q = fut.result()
            done_cnt += 1
            if done_cnt == 1 or done_cnt % 15 == 0 or done_cnt == n:
                r_cur = cands[idx]
                prog_mod.report(
                    done_cnt, max(1, n),
                    f"Scanning from beginning ({done_cnt}/{n}) · {r_cur.get('date', '')[:10]} · MC {r_cur.get('mc_version', '')}…",
                )
            d = q.get("min_dist")
            if d is not None and (closest_dist is None or d < closest_dist):
                closest_dist = d
            if q.get("at_base"):
                matching_idx.append(idx)

    matching_idx.sort()
    matching: list[dict[str, Any]] = [cands[i] for i in matching_idx]

    prog_mod.report(n, max(1, n), f"Matched {len(matching)} recording(s) across {period_mode}")

    if not matching:
        hint = (
            f" Closest player came was {closest_dist:.0f} blocks away — try raising Radius to "
            f"{int(round(closest_dist / 10.0) * 10 + 25)} or unchecking 'Builder only'."
            if closest_dist is not None else ""
        )
        return {
            "ok": False,
            "error": f"No player visited within {rad:.0f}b of ({cx:.0f}, {cz:.0f}) during that period.{hint}",
            "scanned": n,
            "matching": [],
            "chapters": [],
            "closest_dist": closest_dist,
        }

    # Select chronologically per month, ALWAYS anchoring the very first matching recording!
    by_ym: dict[str, list[dict[str, Any]]] = {}
    for r in matching:
        by_ym.setdefault(r.get("ym") or "unknown", []).append(r)

    selected: list[dict[str, Any]] = []
    first_global_path = matching[0]["path"]
    for ym in sorted(by_ym.keys()):
        mrecs = by_ym[ym]
        if per_month_cap <= 0 or len(mrecs) <= per_month_cap:
            chosen = list(mrecs)
        else:
            # Prefer >= 10 min sessions for substantial building progress, ALWAYS keeping the earliest anchor!
            long_m = [r for r in mrecs if float(r.get("duration_sec") or 0) >= 600.0]
            pool = long_m if len(long_m) >= min(per_month_cap, len(mrecs)) else mrecs
            if mrecs[0]["path"] == first_global_path and all(r["path"] != first_global_path for r in pool):
                pool = [mrecs[0]] + pool
            k = max(1, min(int(per_month_cap), len(pool)))
            chosen = []
            seen_p: set[str] = set()
            if k == 1:
                chosen = [pool[0]]
            else:
                for j in range(k):
                    idx = int(round(j * (len(pool) - 1) / float(k - 1)))
                    rr = pool[idx]
                    if rr["path"] not in seen_p:
                        chosen.append(rr)
                        seen_p.add(rr["path"])
        selected.extend(chosen)

    selected.sort(key=lambda r: (float(r.get("start_ts") or 0), str(r.get("filename") or "")))

    # Group into MC-version-safe chronological chapters (or 1 chapter per month for per_month_* modes!)
    split_monthly = str(period_mode or "").startswith("per_month")
    chapters: list[dict[str, Any]] = []
    for r in selected:
        mv = str(r.get("mc_version") or "unknown")
        ym = str(r.get("ym") or "")
        if chapters and chapters[-1]["mc_version"] == mv and (not split_monthly or chapters[-1]["ym"] == ym):
            chapters[-1]["recs"].append(r)
        else:
            chapters.append({
                "mc_version": mv,
                "ym": ym,
                "recs": [r],
            })

    total_ch = len(chapters)
    for ci, ch in enumerate(chapters, 1):
        rs = ch["recs"]
        d0 = str(rs[0].get("date") or "")[:10]
        d1 = str(rs[-1].get("date") or "")[:10]
        ym0 = str(rs[0].get("ym") or d0[:7])
        ym1 = str(rs[-1].get("ym") or d1[:7])
        span_lbl = ym0 if ym0 == ym1 else f"{ym0}→{ym1}"
        ch["index"] = ci
        ch["total"] = total_ch
        ch["first_date"] = d0
        ch["last_date"] = d1
        ch["span_label"] = span_lbl
        ch["duration_hrs"] = round(sum(float(x.get("duration_sec") or 0) for x in rs) / 3600.0, 2)
        ch["display_name"] = (
            f"Timelapse - {b['name']} [{span_lbl} · {ch['mc_version']}]"
            if total_ch == 1
            else f"Timelapse - {b['name']} [Part {ci}/{total_ch} · {span_lbl} · {ch['mc_version']}]"
        )

    return {
        "ok": True,
        "scanned": n,
        "matching": matching,
        "selected": selected,
        "chapters": chapters,
        "first_date": str(selected[0].get("date") or "")[:10],
        "last_date": str(selected[-1].get("date") or "")[:10],
        "months_covered": sorted({str(r.get("ym") or "") for r in selected if r.get("ym")}),
        "closest_dist": closest_dist,
    }


def build_chronological_timelapse_chapters(
    build: dict[str, Any],
    chapters: list[dict[str, Any]],
    *,
    target_output_sec: float | None = 45.0,
    target_speed: float = 20.0,
    min_gap_sec: float = 12.0,
    soft_ramp: bool = True,
    adaptive_build_speed: bool = True,
    build_speed: float = 4.0,
    idle_speed: float = 30.0,
    away_mode: str = "fast_forward",
    filter_to_builder: bool = False,
    open_first: bool = True,
    say=print,
) -> dict[str, Any]:
    """Build 1 or more locked-camera chronological Flashback timelapse chapters (e.g. Full 2025 or Per-Month)!

    Every chapter shares the EXACT same fixed camera / style so exporting & joining them in
    Master Plan produces one seamless Beginning → End timelapse across months & MC versions!
    """
    from . import progress as prog_mod
    if not chapters:
        raise ValueError("No chapters to build.")
    b = normalize_build(build)
    cam_pose = compute_camera_pose(b)
    players = {b["player"]} if (filter_to_builder and b.get("player")) else None

    built: list[dict[str, Any]] = []
    errors: list[str] = []
    total_ch = len(chapters)

    for ci, ch in enumerate(chapters, 1):
        prog_mod.check()
        mv = str(ch.get("mc_version") or "1.21.11")
        rs = ch.get("recs") or []
        if not rs:
            continue
        ch_lo = int(round((ci - 1) * 1000.0 / float(max(1, total_ch))))
        ch_hi = int(round(ci * 1000.0 / float(max(1, total_ch))))
        ch_pfx = f"Part {ci}/{total_ch} ({ch.get('span_label', '')} · {mv})" if total_ch > 1 else ""
        try:
            fb_dir, inst_name = resolve_flashback_dir_for_version(mv)
            paths = [r["path"] for r in rs]
            disp = str(ch.get("display_name") or f"Timelapse - {b['name']} ({mv})")
            res = areatimelapse.build_multi_recording_area_timelapse(
                paths,
                fb_dir,
                b["center_x"],
                b["center_y"],
                b["center_z"],
                b["radius"],
                display_name=disp,
                target_speed=target_speed,
                target_output_sec=None if adaptive_build_speed else target_output_sec,
                players=players,
                min_gap_sec=min_gap_sec,
                cam_height=b["cam_height"],
                cam_dist=b["cam_dist"],
                cam_mode=b["cam_mode"],
                cam_azimuth_deg=b["cam_azimuth_deg"],
                pan_arc_deg=b["pan_arc_deg"],
                exact_cam=cam_pose if b["use_exact_cam"] else None,
                adaptive_build_speed=adaptive_build_speed,
                build_speed=build_speed,
                idle_speed=idle_speed,
                away_mode=away_mode,
                soft_ramp=soft_ramp,
                progress_range=(ch_lo, ch_hi),
                progress_prefix=ch_pfx,
                say=say,
            )
            res["instance"] = inst_name
            res["mc_version"] = mv
            res["span_label"] = ch.get("span_label", "")
            res["chapter_index"] = ci
            res["flashback_dir"] = fb_dir
            built.append(res)
        except Exception as exc:
            errors.append(f"Part {ci} ({ch.get('span_label', '')} · {mv}): {exc}")

    prog_mod.report(total_ch, total_ch, f"Built {len(built)}/{total_ch} chronological timelapse chapter(s)!")

    if not built:
        raise RuntimeError("Could not build any chapters:\n" + "\n".join(errors))

    opened = None
    if open_first and built:
        first = built[0]
        opened = fbpanel.open_in_flashback(first["flashback_dir"], first["file"], instance_name=first["instance"])

    return {
        "chapters_built": built,
        "errors": errors,
        "opened": opened,
        "cam_pose": cam_pose,
        "build_name": b["name"],
    }
