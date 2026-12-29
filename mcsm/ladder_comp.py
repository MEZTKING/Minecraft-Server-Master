"""Ladder Climb Detector & Flashback Compilation Builder.

Scans Flashback ``.zip`` recordings for genuine upward ladder climbs (matching Minecraft's exact
ladder physics ``vy ~2.35 b/s`` with locked 1x1 horizontal column), optionally cross-verifies
every climb against real ``minecraft:ladder`` blocks in the world's ``.mca`` region chunks
(filtering out scaffolding, water elevators, and vines while reading each ladder's exact
``facing`` direction and open-air clearance), and packages selected climbs into ready-to-open
Flashback compilation Safe Copies with:

- Chunk-trimmed multi-recording merges (1 seamless Flashback replay per MC version),
- MCSM True Cut List (``cuts``) jumping straight from climb #1 -> #2 -> #3 -> ... with zero dead air,
- Air-checked smooth ``LINEAR`` tracking ``CAMERA`` keyframes on the open side of each ladder
  (with ``HOLD`` cuts between climbs so the camera never whip-pans across the world),
- Optional speed-up (``1.0x``, ``1.25x``, ``1.5x``, ``2.0x``) and color-coded timeline markers.
"""

from __future__ import annotations

import gzip
import json
import math
import os
import pathlib
import re
import shutil
import struct
import tempfile
import uuid as uuid_mod
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from . import fbpanel, flashback as fbm, ignore as ignore_mod, mcpr_to_flashback as m2f, progress as prog_mod

_U32 = struct.Struct(">I").unpack_from
_SYNC_XYZ = struct.Struct(">ddd").unpack_from
_FB_MOVE = struct.Struct(">dddfffB").unpack_from

CAMERA_STYLES: list[tuple[str, str]] = [
    ("elevator", "Elevator Tracking (glides up with climber — Recommended)"),
    ("low_angle", "Hero Low-Angle (looks up from bottom of ladder)"),
    ("high_angle", "Vertigo High-Angle (looks down from top of ladder)"),
    ("none", "No Camera Track (free / click-spectate in Flashback)"),
]

_LADDER_FACING_VEC: dict[str, tuple[float, float]] = {
    "north": (0.0, -1.0),
    "south": (0.0, 1.0),
    "west": (-1.0, 0.0),
    "east": (1.0, 0.0),
}

_PASSABLE_KEYWORDS = (
    "air",
    "ladder",
    "torch",
    "sign",
    "lantern",
    "button",
    "lever",
    "carpet",
    "banner",
    "rail",
    "vine",
    "grass",
    "flower",
    "sapling",
    "snow",
    "trapdoor",
    "fence",
    "iron_bars",
    "glass_pane",
    "chain",
)

# Known username aliases (old IGN -> current IGN)
_PLAYER_ALIASES: dict[str, str] = {
    "5ou1s": "Vakirath",
    "insidiouscrow": "Crow_Shroom",
}


def _rv(buf: memoryview | bytes, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _look_at_yaw_pitch(fx: float, fy: float, fz: float, tx: float, ty: float, tz: float) -> tuple[float, float]:
    dx, dy, dz = tx - fx, ty - fy, tz - fz
    horiz = math.hypot(dx, dz)
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = math.degrees(-math.atan2(dy, max(1e-5, horiz)))
    return round(yaw, 2), round(pitch, 2)


def _load_uuid_map(world_dir: str) -> dict[str, str]:
    umap: dict[str, str] = {}
    wd = pathlib.Path(world_dir)
    candidates = [wd / "usercache.json"]
    bdir = wd / "backups"
    if bdir.is_dir():
        for b in sorted(bdir.iterdir(), reverse=True):
            if b.is_dir():
                candidates.append(b / "usercache.json")
                candidates.append(b / "server" / "usercache.json")
    for p in candidates:
        if p.is_file():
            try:
                arr = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
                if isinstance(arr, list):
                    for e in arr:
                        u = str(e.get("uuid") or "").lower().strip()
                        n = str(e.get("name") or "").strip()
                        if u and n and u not in umap:
                            umap[u] = n
            except Exception:
                pass
    idx = wd / "mcsm_data.json"
    if idx.is_file():
        try:
            d = json.loads(idx.read_text(encoding="utf-8", errors="ignore"))
            for u, n in (d.get("uuid_names") or {}).items():
                if u and n:
                    umap[str(u).lower()] = str(n)
        except Exception:
            pass
    # Also learn UUID -> player mappings from "Recordings for_ <Name> (<uuid>)" folders
    rdir = wd / "recordings"
    if rdir.is_dir():
        for d in rdir.rglob("*"):
            if d.is_dir():
                m = re.search(r"Recordings for_\s*([A-Za-z0-9_]+)\s*\(([0-9a-fA-F-]{36})\)", d.name)
                if m:
                    umap.setdefault(m.group(2).lower(), m.group(1))
    return umap


def scan_flashback_ladders(zip_path: str, folder_player: str = "", min_climb_blocks: float = 5.0) -> list[dict]:
    """Ultra-fast Flashback ``.zip`` local-player upward ladder-climb detector.

    Reads only ``next_tick``, ``create_local_player``, and ``move_entities`` actions (skipping
    all heavy ``game_packet`` blobs) so a typical recording scans in milliseconds.
    """
    climbs: list[dict] = []
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = set(zf.namelist())
            if "metadata.json" not in names:
                return climbs
            meta = json.loads(zf.read("metadata.json").decode("utf-8", "replace"))
            chunks_dict = meta.get("chunks") or {}
            chunk_names = sorted(
                (n for n in chunks_dict if re.fullmatch(r"c\d+\.flashback", n)),
                key=lambda n: int(n[1:-10]),
            )
            if not chunk_names:
                return climbs
            raw_name = str(meta.get("mcsm_source_player") or (meta.get("arcade") or {}).get("name") or "")
            mc_ver = str(meta.get("version_string") or "")

            pts: list[tuple[int, float, float, float, float]] = []  # (tick, x, y, z, yaw)
            local_pos: list[float] | None = None
            local_yaw: float = 0.0
            local_eid: int = -1
            tick = 0
            next_sample = 0

            for cname in chunk_names:
                if cname not in names:
                    continue
                raw = memoryview(zf.read(cname))
                n = len(raw)
                if n < 12:
                    continue
                pos = 4
                n_act, pos = _rv(raw, pos)
                pal: list[str] = []
                for _ in range(n_act):
                    slen, pos = _rv(raw, pos)
                    pal.append(bytes(raw[pos:pos + slen]).decode("utf-8", "replace"))
                    pos += slen
                snap_len = _U32(raw, pos)[0]
                pos += 4
                snap_end = min(n, pos + snap_len)

                act_next = pal.index("flashback:action/next_tick") if "flashback:action/next_tick" in pal else -1
                act_move = pal.index("flashback:action/move_entities") if "flashback:action/move_entities" in pal else -1
                act_local = pal.index("flashback:action/create_local_player") if "flashback:action/create_local_player" in pal else -1

                for p_start, p_end, is_snap in ((pos, snap_end, True), (snap_end, n, False)):
                    p = p_start
                    while p + 5 <= p_end:
                        aid, p = _rv(raw, p)
                        if p + 4 > p_end:
                            break
                        alen = _U32(raw, p)[0]
                        p += 4
                        aend = p + alen
                        if aend > p_end:
                            break
                        if aid == act_next and not is_snap:
                            tick += 1
                            if tick >= next_sample:
                                if local_pos is not None:
                                    pts.append((tick, local_pos[0], local_pos[1], local_pos[2], local_yaw))
                                next_sample = tick + 20
                        elif aid == act_local and alen >= 40:
                            try:
                                x, y, z = _SYNC_XYZ(raw, p + 16)
                                local_pos = [x, y, z]
                                local_eid = -1
                            except Exception:
                                pass
                        elif aid == act_move:
                            try:
                                q = p
                                lvl_cnt, q = _rv(raw, q)
                                for _ in range(lvl_cnt):
                                    lslen, q = _rv(raw, q)
                                    q += lslen
                                    ecnt, q = _rv(raw, q)
                                    for _ in range(ecnt):
                                        eid, q = _rv(raw, q)
                                        if eid == local_eid:
                                            x, y, z, yaw, _pit, _hy, _og = _FB_MOVE(raw, q)
                                            local_pos = [x, y, z]
                                            local_yaw = yaw
                                        elif local_eid == -1 and local_pos is not None:
                                            x, y, z, yaw, _pit, _hy, _og = _FB_MOVE(raw, q)
                                            if abs(x - local_pos[0]) < 1.5 and abs(y - local_pos[1]) < 2.0 and abs(z - local_pos[2]) < 1.5:
                                                local_eid = eid
                                                local_pos = [x, y, z]
                                                local_yaw = yaw
                                        q += 37
                            except Exception:
                                pass
                        p = aend

        n_pts = len(pts)
        i = 0
        min_dy = max(3.5, float(min_climb_blocks))
        while i < n_pts - 2:
            t0, x0, y0, z0, yaw0 = pts[i]
            t1, x1, y1, z1, _ = pts[i + 1]
            dt = (t1 - t0) / 20.0
            if not (0.5 <= dt <= 2.5):
                i += 1
                continue
            vy = (y1 - y0) / dt
            vh = math.hypot(x1 - x0, z1 - z0) / dt
            if not (1.4 <= vy <= 3.1 and vh <= 0.65):
                i += 1
                continue
            j = i + 1
            pauses = 0
            while j + 1 < n_pts:
                ta, xa, ya, za, _ = pts[j]
                tb, xb, yb, zb, _ = pts[j + 1]
                dt_s = (tb - ta) / 20.0
                if dt_s <= 0 or dt_s > 2.5:
                    break
                vy_s = (yb - ya) / dt_s
                vh_s = math.hypot(xb - xa, zb - za) / dt_s
                drift = math.hypot(xb - x0, zb - z0)
                if drift > 1.05:
                    break
                if 1.1 <= vy_s <= 3.3 and vh_s <= 0.70:
                    pauses = 0
                    j += 1
                elif -0.15 <= vy_s < 1.1 and vh_s <= 0.40 and pauses < 1:
                    pauses += 1
                    j += 1
                else:
                    break
            te, xe, ye, ze, _ = pts[j]
            dy = ye - y0
            dur = (te - t0) / 20.0
            if dy >= min_dy and dur >= 2.0:
                avg_vy = dy / max(0.5, dur)
                total_h = math.hypot(xe - x0, ze - z0)
                if 1.50 <= avg_vy <= 2.90 and total_h <= 1.05:
                    climbs.append({
                        "raw_player": raw_name,
                        "folder_player": folder_player,
                        "player": folder_player or raw_name or "Player",
                        "mc_ver": mc_ver,
                        "start_tick": int(t0),
                        "end_tick": int(te),
                        "start_sec": int(t0 // 20),
                        "end_sec": int(te // 20),
                        "dur_sec": round(dur, 1),
                        "y_start": round(y0, 2),
                        "y_end": round(ye, 2),
                        "climb_blocks": round(dy, 1),
                        "avg_vy": round(avg_vy, 2),
                        "x": round((x0 + xe) * 0.5, 2),
                        "z": round((z0 + ze) * 0.5, 2),
                        "yaw": round(yaw0, 1),
                        "file": os.path.basename(zip_path),
                        "path": zip_path,
                        "block_kind": "unverified",
                        "ladder_facing": "",
                        "dim": "Overworld",
                    })
                    i = j + 1
                    continue
            i += 1
    except Exception:
        pass
    return climbs


# --- Minimal NBT reader for .mca real minecraft:ladder verification + air clearance ---

def _nbt_read_tag(buf: bytes, pos: int, tid: int):
    if tid == 1:
        return struct.unpack_from(">b", buf, pos)[0], pos + 1
    if tid == 2:
        return struct.unpack_from(">h", buf, pos)[0], pos + 2
    if tid == 3:
        return struct.unpack_from(">i", buf, pos)[0], pos + 4
    if tid == 4:
        return struct.unpack_from(">q", buf, pos)[0], pos + 8
    if tid == 5:
        return struct.unpack_from(">f", buf, pos)[0], pos + 4
    if tid == 6:
        return struct.unpack_from(">d", buf, pos)[0], pos + 8
    if tid == 7:
        ln = struct.unpack_from(">i", buf, pos)[0]
        return buf[pos + 4:pos + 4 + ln], pos + 4 + ln
    if tid == 8:
        ln = struct.unpack_from(">H", buf, pos)[0]
        return buf[pos + 2:pos + 2 + ln].decode("utf-8", "replace"), pos + 2 + ln
    if tid == 9:
        etid = buf[pos]
        ln = struct.unpack_from(">i", buf, pos + 1)[0]
        p = pos + 5
        out = []
        for _ in range(max(0, ln)):
            v, p = _nbt_read_tag(buf, p, etid)
            out.append(v)
        return out, p
    if tid == 10:
        out = {}
        p = pos
        while True:
            t = buf[p]
            p += 1
            if t == 0:
                return out, p
            nlen = struct.unpack_from(">H", buf, p)[0]
            p += 2
            name = buf[p:p + nlen].decode("utf-8", "replace")
            p += nlen
            v, p = _nbt_read_tag(buf, p, t)
            out[name] = v
    if tid == 11:
        ln = struct.unpack_from(">i", buf, pos)[0]
        return struct.unpack_from(f">{ln}i", buf, pos + 4), pos + 4 + 4 * ln
    if tid == 12:
        ln = struct.unpack_from(">i", buf, pos)[0]
        return struct.unpack_from(f">{ln}q", buf, pos + 4), pos + 4 + 8 * ln
    raise ValueError(f"Unknown NBT tag {tid}")


def _read_chunk_nbt(region_dir: pathlib.Path, cx: int, cz: int) -> dict | None:
    rx, rz = cx >> 5, cz >> 5
    mca = region_dir / f"r.{rx}.{rz}.mca"
    if not mca.is_file():
        return None
    try:
        with open(mca, "rb") as fh:
            idx = ((cx & 31) + (cz & 31) * 32) * 4
            fh.seek(idx)
            loc_b = fh.read(4)
            if len(loc_b) < 4:
                return None
            loc = struct.unpack(">I", loc_b)[0]
            if loc == 0:
                return None
            off = (loc >> 8) * 4096
            fh.seek(off)
            hdr = fh.read(5)
            if len(hdr) < 5:
                return None
            length, comp = struct.unpack(">IB", hdr)
            if length <= 1 or length > 8_000_000:
                return None
            raw = fh.read(length - 1)
        if comp == 2:
            data = zlib.decompress(raw)
        elif comp == 1:
            data = gzip.decompress(raw)
        else:
            data = raw
        if not data or data[0] != 10:
            return None
        nlen = struct.unpack_from(">H", data, 1)[0]
        root, _ = _nbt_read_tag(data, 3 + nlen, 10)
        return root
    except Exception:
        return None


def _get_block_at(root: dict | None, wx: int, wy: int, wz: int) -> tuple[str, dict]:
    if not root:
        return "minecraft:air", {}
    sy_target = wy >> 4
    lx, ly, lz = wx & 15, wy & 15, wz & 15
    for sec in (root.get("sections") or []):
        if sec.get("Y") != sy_target:
            continue
        bs = sec.get("block_states") or {}
        pal = bs.get("palette") or []
        if not pal:
            return "minecraft:air", {}
        data = bs.get("data")
        if not data:
            e = pal[0]
            if isinstance(e, dict):
                return str(e.get("Name") or "minecraft:air"), dict(e.get("Properties") or {})
            return "minecraft:air", {}
        bits = max(4, (len(pal) - 1).bit_length())
        per_long = 64 // bits
        mask = (1 << bits) - 1
        bidx = (ly << 8) | (lz << 4) | lx
        li = bidx // per_long
        bi = (bidx % per_long) * bits
        if li < len(data):
            val = data[li]
            if val < 0:
                val &= (1 << 64) - 1
            pid = (val >> bi) & mask
            if pid < len(pal) and isinstance(pal[pid], dict):
                return str(pal[pid].get("Name") or "minecraft:air"), dict(pal[pid].get("Properties") or {})
    return "minecraft:air", {}


def _is_passable_block(name: str) -> bool:
    ln = (name or "").lower()
    if not ln or ln.endswith(":air") or ln.endswith(":cave_air") or ln.endswith(":void_air"):
        return True
    return any(k in ln for k in _PASSABLE_KEYWORDS)


def _discover_world_region_dirs(world_dir: str) -> list[tuple[str, pathlib.Path]]:
    """Return ``[(dim_name, region_path), ...]`` across backups (newest first), skipping dummy 'world'."""
    wd = pathlib.Path(world_dir)
    wname_low = wd.name.lower()
    bdir = wd / "backups"
    region_dirs: list[tuple[str, pathlib.Path]] = []
    backups = sorted([b for b in bdir.iterdir() if b.is_dir()], reverse=True) if bdir.is_dir() else []
    for b in backups:
        found_for_b: list[tuple[str, pathlib.Path]] = []
        for p in sorted(b.rglob("region")):
            if not p.is_dir():
                continue
            ps = str(p).lower()
            # Prefer the actual named world folder if present, skip tiny default 'world' stub when main world exists
            if "nether" in ps or "dim-1" in ps:
                dn = "Nether"
            elif "the_end" in ps or "dim1" in ps:
                dn = "End"
            else:
                dn = "Overworld"
            is_named = wname_low in ps
            found_for_b.append((0 if is_named else 1, dn, p))
        has_named = any(x[0] == 0 for x in found_for_b)
        for pri, dn, p in sorted(found_for_b, key=lambda t: (t[0], t[1])):
            if has_named and pri == 1:
                continue
            region_dirs.append((dn, p))
    return region_dirs


def _verify_climb_in_world(
    region_dirs: list[tuple[str, pathlib.Path]],
    x: float,
    y0: float,
    y1: float,
    z: float,
    cache: dict,
) -> tuple[str, str, str, pathlib.Path | None]:
    """Verify whether a climb column contains real ``minecraft:ladder`` blocks.

    Returns ``(kind, facing, dim, matched_region_dir)`` where ``kind`` is one of
    ``'ladder'``, ``'scaffolding'``, ``'vine'``, ``'water'``, or ``'unverified'``.
    """
    bx, bz = int(math.floor(x)), int(math.floor(z))
    found_other = ""
    for dim_name, rdir in region_dirs:
        for dx in (0, -1, 1):
            for dz in (0, -1, 1):
                tx, tz = bx + dx, bz + dz
                cx, cz = tx >> 4, tz >> 4
                ck = (str(rdir), cx, cz)
                if ck not in cache:
                    cache[ck] = _read_chunk_nbt(rdir, cx, cz)
                root = cache[ck]
                if not root:
                    continue
                lx, lz = tx & 15, tz & 15
                ladder_hits = 0
                ladder_facing = ""
                for sec in (root.get("sections") or []):
                    sy = sec.get("Y")
                    if sy is None or sy * 16 + 15 < y0 - 1 or sy * 16 > y1 + 1:
                        continue
                    bs = sec.get("block_states") or {}
                    pal = bs.get("palette") or []
                    if not pal:
                        continue
                    pnames = [str(e.get("Name") or "") if isinstance(e, dict) else "" for e in pal]
                    has_ladder = "minecraft:ladder" in pnames
                    has_other = any(k in nm for nm in pnames for k in ("scaffolding", "vine", "water", "bubble_column"))
                    if not has_ladder and not has_other:
                        continue
                    data = bs.get("data")
                    if not data:
                        if len(pal) == 1 and isinstance(pal[0], dict) and pal[0].get("Name") == "minecraft:ladder":
                            return "ladder", str((pal[0].get("Properties") or {}).get("facing") or ""), dim_name, rdir
                        continue
                    bits = max(4, (len(pal) - 1).bit_length())
                    per_long = 64 // bits
                    mask = (1 << bits) - 1
                    for ly in range(16):
                        wy = sy * 16 + ly
                        if wy < y0 - 1 or wy > y1 + 1:
                            continue
                        bidx = (ly << 8) | (lz << 4) | lx
                        li = bidx // per_long
                        bi = (bidx % per_long) * bits
                        if li < len(data):
                            val = data[li]
                            if val < 0:
                                val &= (1 << 64) - 1
                            pid = (val >> bi) & mask
                            if pid < len(pal) and isinstance(pal[pid], dict):
                                nm = str(pal[pid].get("Name") or "")
                                if nm == "minecraft:ladder":
                                    ladder_hits += 1
                                    if not ladder_facing:
                                        ladder_facing = str((pal[pid].get("Properties") or {}).get("facing") or "")
                                elif dx == 0 and dz == 0 and not found_other:
                                    if "scaffolding" in nm:
                                        found_other = "scaffolding"
                                    elif "vine" in nm:
                                        found_other = "vine"
                                    elif nm == "minecraft:water" or "bubble" in nm:
                                        found_other = "water"
                if ladder_hits >= 2:
                    return "ladder", ladder_facing, dim_name, rdir
    return (found_other or "unverified"), "", "Overworld", None


def _find_air_clearance(
    region_dir: pathlib.Path | None,
    x: float,
    y0: float,
    y1: float,
    z: float,
    facing: str,
    cache: dict,
) -> tuple[float, float, float, float]:
    """Return ``(offset_x, offset_z, best_dist, side_offset)`` keeping camera out of solid blocks!"""
    fx, fz = _LADDER_FACING_VEC.get((facing or "").lower(), (0.0, 1.0))
    # Right-hand perpendicular vector for a nice subtle 3/4 diagonal framing
    sx, sz = -fz, fx
    if region_dir is None:
        return fx, fz, 3.8, 0.8

    sample_ys = sorted({
        int(math.floor(y0 + 1.4)),
        int(math.floor((y0 + y1) * 0.5 + 1.0)),
        int(math.floor(y1 + 0.8)),
    })

    def _clear_at(wx: float, wz: float) -> bool:
        bx, bz = int(math.floor(wx)), int(math.floor(wz))
        cx, cz = bx >> 4, bz >> 4
        ck = (str(region_dir), cx, cz)
        if ck not in cache:
            cache[ck] = _read_chunk_nbt(region_dir, cx, cz)
        root = cache[ck]
        if not root:
            return True
        clear = 0
        for wy in sample_ys:
            nm, _ = _get_block_at(root, bx, wy, bz)
            if _is_passable_block(nm):
                clear += 1
        return clear >= max(1, len(sample_ys) - 1)

    best_d = 1.15
    best_side = 0.0
    for d in (4.6, 3.9, 3.2, 2.5, 1.9, 1.4, 1.15):
        # Verify the line of sight from ladder to camera isn't blocked by a wall
        ok_front = all(_clear_at(x + fx * step, z + fz * step) for step in (1.0, d * 0.5, d))
        if ok_front:
            best_d = d
            # Try a subtle 3/4 diagonal offset if also unobstructed
            for side in (1.2, -1.2, 0.7, -0.7):
                if _clear_at(x + fx * d + sx * side, z + fz * d + sz * side):
                    best_side = side
                    break
            break
    return fx, fz, best_d, best_side


def cache_path_for_world(world_dir: str) -> str:
    return os.path.join(world_dir, "ladder_climbs_cache.json")


def load_cached_climbs(world_dir: str) -> list[dict]:
    p = cache_path_for_world(world_dir)
    if not os.path.isfile(p):
        return []
    try:
        with open(p, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        arr = d.get("climbs") if isinstance(d, dict) else d
        if isinstance(arr, list):
            ign_n, _ = ignore_mod.names_of(ignore_mod.load())
            return [c for c in arr if isinstance(c, dict) and str(c.get("player") or "").lower() not in ign_n and os.path.isfile(str(c.get("path") or ""))]
    except Exception:
        pass
    return []


def save_cached_climbs(world_dir: str, climbs: list[dict]) -> None:
    p = cache_path_for_world(world_dir)
    try:
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"climbs": climbs}, fh, indent=2)
    except Exception:
        pass


def scan_world_ladder_climbs(
    world_dir: str,
    *,
    min_climb_blocks: float = 5.0,
    max_file_mb: float = 95.0,
    max_files_per_player: int = 55,
    mc_version_filter: str = "",
    verify_ladder_blocks: bool = True,
    keep_unverified: bool = False,
) -> list[dict]:
    """Scan Flashback recordings in *world_dir* for real upward ladder climbs (PyInstaller-safe)."""
    rdir = pathlib.Path(world_dir) / "recordings"
    if not rdir.is_dir():
        return []

    ign_n, _ = ignore_mod.names_of(ignore_mod.load())
    umap = _load_uuid_map(world_dir)
    max_bytes = int(max_file_mb * 1_000_000) if max_file_mb and max_file_mb > 0 else 0

    by_pl: dict[str, list[str]] = {}
    for p in sorted(rdir.rglob("*.zip")):
        if not p.is_file():
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        if sz < 50_000 or (max_bytes and sz > max_bytes):
            continue
        parent = p.parent.name
        m_pl = re.search(r"Recordings for_\s*([A-Za-z0-9_]+)", parent)
        pl = m_pl.group(1) if m_pl else parent
        if pl.lower() in ign_n:
            continue
        by_pl.setdefault(pl, []).append(str(p))

    jobs: list[tuple[str, str]] = []
    for pl, lst in sorted(by_pl.items()):
        if max_files_per_player and len(lst) > max_files_per_player:
            step = max(1, len(lst) // max_files_per_player)
            pick = lst[::step][:max_files_per_player]
        else:
            pick = lst
        for fp in pick:
            jobs.append((fp, pl))

    if not jobs:
        return []

    total_j = len(jobs)
    raw_climbs: list[dict] = []
    done = 0
    prog_mod.report(0, 1000, f"Scanning {total_j} Flashback recording(s) for ladder climbs…")

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(scan_flashback_ladders, fp, pl, min_climb_blocks): (fp, pl) for fp, pl in jobs}
        for fut in as_completed(futs):
            prog_mod.check()
            res = fut.result()
            raw_climbs.extend(res)
            done += 1
            if done % 10 == 0 or done == total_j:
                prog_mod.report(
                    int(750 * done / float(total_j)),
                    1000,
                    f"Scanned {done}/{total_j} recordings ({len(raw_climbs)} climb candidate(s))…",
                )

    # Resolve real usernames, apply aliases & ignored-player filtering, and MC version filter
    ver_flt = (mc_version_filter or "").strip()
    clean: list[dict] = []
    seen_key: set[tuple[str, str, int]] = set()
    for c in raw_climbs:
        rp = str(c.get("raw_player") or "").strip()
        fp = str(c.get("folder_player") or "").strip()
        nm = (
            umap.get(rp.lower(), "")
            or umap.get(fp.lower(), "")
            or (rp if (rp and "-" not in rp) else "")
            or (fp if (fp and "-" not in fp) else "")
            or fp
            or rp
            or "Player"
        )
        nm_norm = _PLAYER_ALIASES.get(nm.lower(), nm)
        if nm_norm.lower() in ign_n or nm.lower() in ign_n:
            continue
        if ver_flt and ver_flt.lower() != "all" and str(c.get("mc_ver") or "") != ver_flt:
            continue
        # Deduplicate across both full path and mirrored recordings/<uuid> vs recordings/Recordings for_ folders!
        ck = (nm_norm.lower(), str(c.get("file") or "").lower(), int(c["start_tick"]))
        if ck in seen_key:
            continue
        seen_key.add(ck)
        c["player"] = nm_norm
        clean.append(c)

    if verify_ladder_blocks and clean:
        prog_mod.report(780, 1000, f"Verifying {len(clean)} climb(s) against real minecraft:ladder blocks…")
        region_dirs = _discover_world_region_dirs(world_dir)
        cache: dict = {}
        out: list[dict] = []
        for idx, c in enumerate(clean):
            prog_mod.check()
            kind, facing, dim, matched_rdir = _verify_climb_in_world(
                region_dirs, c["x"], c["y_start"], c["y_end"], c["z"], cache
            )
            c["block_kind"] = kind
            c["ladder_facing"] = facing
            c["dim"] = dim
            if kind == "ladder":
                fx, fz, best_d, best_side = _find_air_clearance(
                    matched_rdir, c["x"], c["y_start"], c["y_end"], c["z"], facing, cache
                )
                c["cam_dist"] = round(best_d, 2)
                c["cam_side"] = round(best_side, 2)
                out.append(c)
            elif keep_unverified and kind == "unverified":
                c["cam_dist"] = 3.8
                c["cam_side"] = 0.8
                out.append(c)
            if (idx + 1) % 10 == 0 or idx + 1 == len(clean):
                prog_mod.report(
                    780 + int(200 * (idx + 1) / float(len(clean))),
                    1000,
                    f"Verified {idx + 1}/{len(clean)} candidates ({len(out)} real ladder climb(s))…",
                )
        clean = out

    clean.sort(key=lambda c: (-float(c.get("climb_blocks") or 0), str(c.get("player") or "")))
    save_cached_climbs(world_dir, clean)
    prog_mod.report(1000, 1000, f"Found {len(clean)} verified ladder climb(s).")
    return clean


def pick_balanced_highlights(climbs: list[dict], max_per_player: int = 2, max_total: int = 16) -> list[dict]:
    """Pick the tallest, most varied verified climbs across every player (avoiding repeats of the same ladder)."""
    by_pl: dict[str, list[dict]] = {}
    for c in sorted(climbs, key=lambda x: -float(x.get("climb_blocks") or 0)):
        by_pl.setdefault(str(c.get("player") or "?"), []).append(c)

    picked: list[dict] = []
    # Round-robin across players so every player gets featured cleanly!
    used_spots: set[tuple[str, int, int]] = set()
    used_keys: set[tuple[str, int]] = set()
    players = sorted(by_pl.keys(), key=lambda p: -float(by_pl[p][0].get("climb_blocks") or 0))
    for rnd in range(max_per_player):
        for pl in players:
            if len(picked) >= max_total:
                break
            chosen = None
            # Prefer a brand-new ladder location first
            for c in by_pl[pl]:
                k = (c["path"], int(c["start_tick"]))
                spot = (pl, int(c["x"] // 6), int(c["z"] // 6))
                if k not in used_keys and spot not in used_spots:
                    chosen = c
                    used_spots.add(spot)
                    used_keys.add(k)
                    break
            # Fallback to another tall climb by that player if they only have 1 iconic ladder
            if chosen is None and rnd < max_per_player:
                for c in by_pl[pl]:
                    k = (c["path"], int(c["start_tick"]))
                    if k not in used_keys:
                        chosen = c
                        used_keys.add(k)
                        break
            if chosen is not None:
                picked.append(chosen)
    return picked


def _build_camera_keys_for_climb(
    climb: dict,
    u_start: int,
    u_end: int,
    climb_u_start: int,
    climb_u_end: int,
    camera_style: str,
) -> dict[int, dict]:
    """Return ``{tick: Flashback CameraKeyframe dict}`` for one ladder climb segment.

    Holds cleanly during the lead-in pad, glides in exact sync from ``climb_u_start`` to
    ``climb_u_end``, then holds during the outro pad so cuts to the next climb never whip-pan!
    """
    style = (camera_style or "elevator").strip().lower()
    if style == "none" or u_end <= u_start:
        return {}

    x = float(climb["x"])
    z = float(climb["z"])
    y0 = float(climb["y_start"])
    y1 = float(climb["y_end"])
    facing = str(climb.get("ladder_facing") or "south").lower()
    fx, fz = _LADDER_FACING_VEC.get(facing, (0.0, 1.0))
    sx, sz = -fz, fx
    dist = max(1.15, float(climb.get("cam_dist") or 3.6))
    side = float(climb.get("cam_side") if climb.get("cam_side") is not None else 0.7)

    cx = x + fx * dist + sx * side
    cz = z + fz * dist + sz * side

    if style == "low_angle":
        cy0 = y0 + 0.8
        cy1 = y0 + min(2.2, (y1 - y0) * 0.25)
        yaw0, pitch0 = _look_at_yaw_pitch(cx, cy0, cz, x, y0 + 1.3, z)
        yaw1, pitch1 = _look_at_yaw_pitch(cx, cy1, cz, x, y1 + 0.9, z)
    elif style == "high_angle":
        cy0 = y1 + 2.0
        cy1 = y1 + 2.4
        yaw0, pitch0 = _look_at_yaw_pitch(cx, cy0, cz, x, y0 + 1.2, z)
        yaw1, pitch1 = _look_at_yaw_pitch(cx, cy1, cz, x, y1 + 0.9, z)
    else:  # "elevator" — smooth vertical elevator track rising right alongside the climber!
        cy0 = y0 + 1.5
        cy1 = y1 + 1.3
        yaw0, pitch0 = _look_at_yaw_pitch(cx, cy0, cz, x, y0 + 1.1, z)
        yaw1, pitch1 = _look_at_yaw_pitch(cx, cy1, cz, x, y1 + 0.9, z)

    ca = max(u_start, min(u_end - 2, int(climb_u_start)))
    cb = max(ca + 2, min(u_end, int(climb_u_end)))

    def _kf(cy: float, yaw: float, pitch: float, interp: str) -> dict:
        return {
            "type": "camera",
            "position": [round(cx, 3), round(cy, 3), round(cz, 3)],
            "yaw": yaw,
            "pitch": pitch,
            "roll": 0.0,
            "interpolation_type": interp,
        }

    keys: dict[int, dict] = {}
    if ca > u_start + 2:
        keys[int(u_start)] = _kf(cy0, yaw0, pitch0, "HOLD")
    keys[int(ca)] = _kf(cy0, yaw0, pitch0, "LINEAR")
    keys[int(cb)] = _kf(cy1, yaw1, pitch1, "HOLD")
    if u_end > cb + 2:
        keys[int(u_end)] = _kf(cy1, yaw1, pitch1, "HOLD")
    return keys


def _pick_flashback_dir_for_version(mc_ver: str) -> str | None:
    folders = fbm.flashback_folders()
    # Prefer dedicated Flashback <mc_ver> instance first
    for f in folders:
        if str(f.get("mc") or "") == mc_ver and "flashback" in str(f.get("name") or "").lower():
            return str(f["path"])
    for f in folders:
        if str(f.get("mc") or "") == mc_ver:
            return str(f["path"])
    return None


def build_ladder_compilation(
    climbs: list[dict],
    *,
    title: str = "Ladder Climb Compilation",
    camera_style: str = "elevator",
    pad_before_sec: float = 1.2,
    pad_after_sec: float = 1.2,
    clip_speed: float = 1.0,
    out_dir_fallback: str | None = None,
) -> list[dict]:
    """Build ready-to-open Flashback Ladder Climb Compilation Safe Copy replay(s).

    Automatically groups climbs by Minecraft version (since Flashback replays require a uniform
    protocol version inside a single ``.zip``), trims each source recording down to ONLY the
    chunk(s) covering the climb, merges them into ONE clean Flashback replay per MC version,
    writes MCSM's **True Cut List** (jumping instantaneously from climb to climb), installs
    smooth air-checked ``CAMERA`` tracking keyframes, and adds timeline markers for every climb!
    """
    if not climbs:
        raise ValueError("Select at least one ladder climb to build a compilation.")

    # Preserve caller's order within each MC version group
    by_ver: dict[str, list[dict]] = {}
    for c in climbs:
        ver = str(c.get("mc_ver") or "unknown").strip() or "unknown"
        by_ver.setdefault(ver, []).append(c)

    pad_pre = max(0, int(round(pad_before_sec * 20)))
    pad_post = max(0, int(round(pad_after_sec * 20)))
    spd = max(1.0, float(clip_speed or 1.0))

    results: list[dict] = []
    ver_items = list(by_ver.items())

    for vi, (mc_ver, v_climbs) in enumerate(ver_items):
        prog_mod.check()
        fb_dir = _pick_flashback_dir_for_version(mc_ver)
        installed = fb_dir is not None
        if not fb_dir:
            base_out = out_dir_fallback or os.path.join(os.path.expanduser("~"), "Videos", "MCSM Ladder Compilations")
            fb_dir = os.path.join(base_out, f"Flashback {mc_ver}")
        rdir = os.path.join(fb_dir, "replays")
        os.makedirs(rdir, exist_ok=True)

        players_in_v = []
        for c in v_climbs:
            pl = str(c.get("player") or "Player")
            if pl not in players_in_v:
                players_in_v.append(pl)

        disp = f"{title} ({mc_ver})" if len(ver_items) > 1 else f"{title} ({mc_ver})"
        safe_stem = re.sub(r'[<>:"/\\|?*]+', "_", disp)[:88].strip() or "Ladder_Compilation"
        dst_zip = os.path.join(rdir, f"{safe_stem} (mcsm).zip")
        n_suf = 2
        while os.path.exists(dst_zip):
            dst_zip = os.path.join(rdir, f"{safe_stem} (mcsm {n_suf}).zip")
            n_suf += 1

        tmp_trim_dir = tempfile.mkdtemp(prefix="mcsm-ladder-trim-")
        try:
            trimmed_sources: list[str] = []
            climb_local_windows: list[tuple[int, int, dict]] = []  # (local_a, local_b, climb)

            for ci, c in enumerate(v_climbs):
                prog_mod.check()
                frac = (vi + (ci / max(1, len(v_climbs))) * 0.55) / max(1, len(ver_items))
                prog_mod.report(
                    int(frac * 1000),
                    1000,
                    f"MC {mc_ver}: trimming climb {ci + 1}/{len(v_climbs)} ({c['player']} +{c['climb_blocks']:.0f}b)…",
                )
                src_zip = str(c["path"])
                win_a = max(0, int(c["start_tick"]) - pad_pre)
                win_b = int(c["end_tick"]) + pad_post
                t_out = os.path.join(tmp_trim_dir, f"climb_{ci:03d}.zip")
                t_meta = fbm.write_replay_copy(
                    src_zip,
                    t_out,
                    markers=[],
                    new_uuid=False,
                    trim=(win_a, win_b),
                    display_name=f"{c['player']} ladder",
                )
                trim_off = int(t_meta.get("_trim_offset") or 0)
                t_total = int(t_meta.get("total_ticks") or 0)
                la = max(0, win_a - trim_off)
                lb = min(t_total - 1, max(la + 20, win_b - trim_off)) if t_total > 20 else max(la + 20, win_b - trim_off)
                cla = max(la, int(c["start_tick"]) - trim_off)
                clb = min(lb, max(cla + 10, int(c["end_tick"]) - trim_off))
                trimmed_sources.append(t_out)
                climb_local_windows.append((la, lb, cla, clb, c))

            def _merge_cb(f: float, msg: str) -> None:
                frac = (vi + 0.55 + 0.35 * f) / max(1, len(ver_items))
                prog_mod.report(int(frac * 1000), 1000, f"MC {mc_ver}: {msg}")

            mres = m2f.merge_replays_to_flashback(
                trimmed_sources,
                dst_zip,
                display_name=disp,
                add_seam_markers=False,
                register_copy=True,
                status_cb=_merge_cb,
            )
            uid = str(mres["uuid"])
            total_ticks = int(mres["total_ticks"])
            part_offsets = list(mres.get("part_start_ticks") or [0])

            # Compute unified clip windows, camera keyframes, markers & True Cut List
            unified_clips: list[tuple[int, int, dict]] = []
            camera_keys: dict[int, dict] = {}
            markers: list[dict] = []
            timelapse_pts: list[tuple[int, int]] = []
            out_tick_cursor = 0
            palette_hex = ("#38BDF8", "#34D399", "#FBBF24", "#F472B6", "#A78BFA", "#FB923C")

            for ci, (la, lb, cla, clb, c) in enumerate(climb_local_windows):
                off = int(part_offsets[ci]) if ci < len(part_offsets) else 0
                ua = max(0, min(total_ticks - 2, off + la))
                ub = max(ua + 10, min(total_ticks - 1, off + lb))
                cua = max(ua, min(ub - 2, off + cla))
                cub = max(cua + 2, min(ub, off + clb))
                unified_clips.append((ua, ub, c))

                # Camera keyframes for this climb
                ckeys = _build_camera_keys_for_climb(c, ua, ub, cua, cub, camera_style)
                for tk, kv in ckeys.items():
                    camera_keys[tk] = kv

                # Timeline marker
                markers.append({
                    "id": uuid_mod.uuid4().hex[:8],
                    "tick": ua,
                    "title": f"#{ci + 1} {c['player']} (+{c['climb_blocks']:.0f}b)",
                    "category": "Ladder",
                    "colour": palette_hex[ci % len(palette_hex)],
                    "note": f"{c['player']} climbs +{c['climb_blocks']:.1f}b (y={c['y_start']:.0f}->{c['y_end']:.0f}) @ ({c['x']:.0f}, {c['z']:.0f}) [{c['file']}]",
                })

                # Optional speed-up via TIMELAPSE track (strictly increasing in & out ticks)
                if spd > 1.05:
                    if not timelapse_pts:
                        timelapse_pts.append((ua, 0))
                        out_tick_cursor = 0
                    elif ua > timelapse_pts[-1][0]:
                        out_tick_cursor += 1
                        timelapse_pts.append((ua, out_tick_cursor))
                    dur_out = max(10, int(round((ub - ua) / spd)))
                    out_tick_cursor += dur_out
                    timelapse_pts.append((ub, out_tick_cursor))

            # Build True Cut List skipping every dead tick outside [ua, ub]
            cuts_list: list[dict] = []
            cursor = 0
            for ci, (ua, ub, c) in enumerate(unified_clips):
                if ua - cursor >= 10:
                    cuts_list.append({
                        "id": uuid_mod.uuid4().hex[:8],
                        "start_tick": cursor,
                        "end_tick": ua,
                        "enabled": True,
                        "label": f"Skip to #{ci + 1} {c['player']}",
                    })
                cursor = max(cursor, ub)
            if total_ticks - cursor >= 10:
                cuts_list.append({
                    "id": uuid_mod.uuid4().hex[:8],
                    "start_tick": cursor,
                    "end_tick": total_ticks,
                    "enabled": True,
                    "label": "Skip tail",
                })

            # Embed native markers inside metadata.json only for compact zips (<60MB);
            # larger zips already show all color-coded markers instantly via mcsm-link's sidecar panel!
            try:
                if os.path.getsize(dst_zip) < 60_000_000:
                    fb_markers = {
                        str(mk["tick"]): {
                            "colour": int(mk["colour"].lstrip("#"), 16),
                            "description": mk["title"],
                        }
                        for mk in markers
                    }
                    _patch_zip_markers(dst_zip, fb_markers)
            except Exception:
                pass

            # Write Flashback editor_states/<uuid>.json with CAMERA (and optional TIMELAPSE)
            if camera_keys or timelapse_pts:
                est = fbm.editor_state(
                    disp,
                    camera=None,
                    timelapse=timelapse_pts,
                    export_range=(unified_clips[0][0], unified_clips[-1][1]) if unified_clips else None,
                    camera_keys=camera_keys if camera_keys else None,
                )
                try:
                    fbm.install_editor_state(fb_dir, uid, est)
                except FileExistsError:
                    pass

            # Write MCSM sidecar panel (cuts + markers + helpful summary note)
            total_clip_sec = sum((ub - ua) / 20.0 for ua, ub, _ in unified_clips)
            est_out_sec = total_clip_sec / spd
            doc = fbpanel.read_panel(fb_dir, uid)
            doc["replay"] = uid
            doc["name"] = disp
            doc["file"] = os.path.basename(dst_zip)
            doc["copy"] = True
            doc["cuts"] = cuts_list
            doc["markers"] = markers
            doc["note"] = (
                f"Ladder Climb Compilation ({len(unified_clips)} climbs · {', '.join(players_in_v)}) | "
                f"Camera: {camera_style} · Speed: {spd:.2g}x · ~{est_out_sec:.0f}s final"
            )
            fbpanel.save_panel(fb_dir, uid, doc)

            results.append({
                "mc_ver": mc_ver,
                "file": dst_zip,
                "flashback_dir": fb_dir,
                "installed": installed,
                "uuid": uid,
                "name": disp,
                "climbs_count": len(unified_clips),
                "players": players_in_v,
                "cuts_count": len(cuts_list),
                "camera_keys": len(camera_keys),
                "est_output_sec": round(est_out_sec, 1),
                "total_ticks": total_ticks,
            })
        finally:
            shutil.rmtree(tmp_trim_dir, ignore_errors=True)

    prog_mod.report(1000, 1000, f"Built {len(results)} Ladder Climb Compilation replay(s)!")
    return results


def _patch_zip_markers(zip_path: str, new_markers: dict[str, dict]) -> None:
    """Safely update metadata.json markers in a newly built compilation zip."""
    tmp = zip_path + ".mk.part"
    with zipfile.ZipFile(zip_path, "r") as zin, zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            if info.filename == "metadata.json":
                meta = json.loads(zin.read(info).decode("utf-8", "replace"))
                existing = dict(meta.get("markers") or {})
                existing.update(new_markers)
                meta["markers"] = dict(sorted(existing.items(), key=lambda kv: int(kv[0]) if str(kv[0]).lstrip("-").isdigit() else 0))
                zout.writestr(info, json.dumps(meta, indent=2), compress_type=zipfile.ZIP_DEFLATED)
            else:
                out_info = zipfile.ZipInfo(info.filename, info.date_time)
                out_info.compress_type = info.compress_type
                out_info.external_attr = info.external_attr
                with zin.open(info) as fin, zout.open(out_info, "w", force_zip64=True) as fout:
                    while True:
                        buf = fin.read(1 << 20)
                        if not buf:
                            break
                        fout.write(buf)
    os.replace(tmp, zip_path)
