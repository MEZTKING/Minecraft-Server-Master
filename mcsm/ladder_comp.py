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
    ("snake_eater", "🐍 Snake Eater Back-Follow (MGS3 Endless Ladder — Recommended)"),
    ("elevator", "Elevator Tracking (3/4 diagonal glide up with climber)"),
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


def _find_exact_ladder_column(
    region_dir: pathlib.Path | None,
    x: float,
    y0: float,
    y1: float,
    z: float,
    cache: dict,
) -> tuple[int, int, str] | None:
    """Return exact ``(ladder_bx, ladder_bz, facing)`` for the ladder column closest to ``(x, z)``."""
    if region_dir is None:
        return None
    bx, bz = int(math.floor(x)), int(math.floor(z))
    best = None
    best_hits = 0
    for dx in (0, -1, 1):
        for dz in (0, -1, 1):
            tx, tz = bx + dx, bz + dz
            cx, cz = tx >> 4, tz >> 4
            ck = (str(region_dir), cx, cz)
            if ck not in cache:
                cache[ck] = _read_chunk_nbt(region_dir, cx, cz)
            root = cache[ck]
            if not root:
                continue
            hits = 0
            fac = ""
            for wy in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
                nm, props = _get_block_at(root, tx, wy, tz)
                if nm == "minecraft:ladder":
                    hits += 1
                    if not fac:
                        fac = str(props.get("facing") or "")
            if hits > best_hits:
                best_hits = hits
                best = (tx, tz, fac)
    return best


def _sample_world_block(region_dir: pathlib.Path | None, wx: int, wy: int, wz: int, cache: dict) -> tuple[str, dict]:
    if region_dir is None:
        return "minecraft:air", {}
    cx, cz = wx >> 4, wz >> 4
    ck = (str(region_dir), cx, cz)
    if ck not in cache:
        cache[ck] = _read_chunk_nbt(region_dir, cx, cz)
    return _get_block_at(cache[ck], wx, wy, wz)


def _is_cam_box_clear(region_dir: pathlib.Path | None, fx_pos: float, fy_pos: float, fz_pos: float, cache: dict) -> bool:
    """Check camera voxel + 0.36-block horizontal / 0.32-block vertical margin so near-clip plane never grazes walls or ceilings."""
    if region_dir is None:
        return True
    checked: set[tuple[int, int, int]] = set()
    for ox in (-0.36, 0.0, 0.36):
        for oy in (-0.30, 0.0, 0.32):
            for oz in (-0.36, 0.0, 0.36):
                b = (int(math.floor(fx_pos + ox)), int(math.floor(fy_pos + oy)), int(math.floor(fz_pos + oz)))
                if b in checked:
                    continue
                checked.add(b)
                nm, _ = _sample_world_block(region_dir, b[0], b[1], b[2], cache)
                if not _is_passable_block(nm):
                    return False
    return True


def _is_sightline_clear(
    region_dir: pathlib.Path | None,
    cx: float,
    cy: float,
    cz: float,
    tx: float,
    ty: float,
    tz: float,
    cache: dict,
) -> bool:
    """3D DDA-stepped sightline check from camera to climber torso (excluding the ladder's own back wall)."""
    if region_dir is None:
        return True
    dx, dy, dz = tx - cx, ty - cy, tz - cz
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist < 0.2:
        return True
    steps = max(2, int(math.ceil(dist / 0.35)))
    checked: set[tuple[int, int, int]] = set()
    # Stop at 0.90 of distance so we don't accidentally hit the block the ladder is mounted on
    for s in range(steps):
        t = (s / float(steps)) * 0.88
        b = (int(math.floor(cx + dx * t)), int(math.floor(cy + dy * t)), int(math.floor(cz + dz * t)))
        if b in checked:
            continue
        checked.add(b)
        nm, _ = _sample_world_block(region_dir, b[0], b[1], b[2], cache)
        if not _is_passable_block(nm):
            return False
    return True


def solve_climb_camera(
    climb: dict,
    region_dir: pathlib.Path | None,
    camera_style: str = "snake_eater",
    *,
    cache: dict | None = None,
    dist_override: float | None = None,
    side_override: float | None = None,
) -> dict:
    """Full every-Y voxel + sightline camera solver for one ladder climb.

    Inspects EVERY SINGLE Y block from ``y_start`` to ``y_end`` so overhangs, ceilings, narrow
    1x1 mineshafts, or pillars never clip the camera or block the player mid-climb!

    In ``snake_eater`` mode:
    1. Prefers **Open Behind-the-Back Follow** (``d ~ 2.0-2.8b`` directly behind the climber's back
       with gentle upward gaze), clamping camera Y cleanly below any ceiling hatch at the top and
       tilting up to watch the climber exit the hatch without clipping into the ceiling.
    2. If the ladder runs inside a **1x1 vertical mineshaft / multi-floor tunnel** (where backing
       up hits solid stone/deepslate), automatically switches to **1x1 Shaft Upward Follow**:
       gliding smoothly *inside* the open 1x1 ladder column ~1.8 blocks below the climber's feet
       looking straight up the endless vertical tunnel (100% unobstructed, zero wall clipping!).
    """
    cache = cache if cache is not None else {}
    style = (camera_style or "snake_eater").strip().lower()
    y0 = float(climb["y_start"])
    y1 = float(climb["y_end"])
    x = float(climb["x"])
    z = float(climb["z"])
    facing = str(climb.get("ladder_facing") or "south").lower()

    # Snap anchor to the exact minecraft:ladder block center if available in world chunks!
    lbx = climb.get("ladder_bx")
    lbz = climb.get("ladder_bz")
    if (lbx is None or lbz is None) and region_dir is not None:
        exact = _find_exact_ladder_column(region_dir, x, y0, y1, z, cache)
        if exact is not None:
            lbx, lbz, exact_fac = exact
            if exact_fac:
                facing = exact_fac.lower()
    if lbx is not None and lbz is not None:
        ax, az = float(lbx) + 0.5, float(lbz) + 0.5
    else:
        ax, az = x, z
        lbx, lbz = int(math.floor(x)), int(math.floor(z))

    fx, fz = _LADDER_FACING_VEC.get(facing, (0.0, 1.0))
    sx, sz = -fz, fx

    y_lo = int(math.floor(y0))
    y_hi = max(y_lo, int(math.ceil(y1)))
    ys = list(range(y_lo, y_hi + 1))

    # Optional trim_top_blocks (used when an open room has a ceiling hatch on the very last 1-1.5 blocks!)
    trim_top_b = 0.0
    trim_bot_b = 0.0

    def _find_cam_ceiling_y(cx: float, cz: float, y_start_c: float, y_end_c: float) -> float:
        """Find highest safe camera Y below any ceiling block at (cx, cz) so we never clip a ceiling hatch."""
        if region_dir is None:
            return y_end_c
        cur = y_start_c
        y_top_chk = int(math.ceil(y_end_c))
        for wy in range(int(math.floor(y_start_c)), y_top_chk + 1):
            if _is_cam_box_clear(region_dir, cx, wy + 0.5, cz, cache):
                cur = min(y_end_c, wy + 0.55)
            else:
                return max(y_start_c, wy - 0.45)
        return y_end_c

    def _eval_open_candidate(d: float, side: float, eff_y1: float) -> tuple[float, list[int], float, float, float]:
        """Return (clear_ratio, blocked_ys, cy0, cy1, pitch_delta_deg)."""
        cx = ax + fx * d + sx * side
        cz = az + fz * d + sz * side
        if style == "snake_eater":
            cy_start_raw, cy_end_raw = y0 + 0.55, eff_y1 + 0.55
        elif style == "low_angle":
            cy_start_raw, cy_end_raw = y0 + 0.8, y0 + min(2.0, (eff_y1 - y0) * 0.25)
        elif style == "high_angle":
            cy_start_raw, cy_end_raw = eff_y1 + 1.8, eff_y1 + 2.2
        else:
            cy_start_raw, cy_end_raw = y0 + 1.35, eff_y1 + 1.35

        cy_end_clamped = _find_cam_ceiling_y(cx, cz, cy_start_raw, cy_end_raw) if style in ("snake_eater", "elevator") else cy_end_raw
        eff_hi = max(y_lo, int(math.floor(eff_y1)))
        eff_ys = list(range(y_lo, eff_hi + 1))

        blocked: list[int] = []
        span_y = max(1.0, float(eff_hi - y_lo))
        for wy in eff_ys:
            frac = (wy - y_lo) / span_y
            cy = cy_start_raw + frac * (cy_end_clamped - cy_start_raw)
            ty = wy + (1.45 if style == "snake_eater" else 1.15)
            if not _is_cam_box_clear(region_dir, cx, cy, cz, cache) or not _is_sightline_clear(
                region_dir, cx, cy, cz, ax, ty, az, cache
            ):
                blocked.append(wy)
        clear_ratio = (len(eff_ys) - len(blocked)) / float(max(1, len(eff_ys)))
        ty0 = y0 + (1.45 if style == "snake_eater" else 1.15)
        ty1 = eff_y1 + (1.45 if style == "snake_eater" else 1.15)
        _, p_a = _look_at_yaw_pitch(cx, cy_start_raw, cz, ax, ty0, az)
        _, p_b = _look_at_yaw_pitch(cx, cy_end_clamped, cz, ax, ty1, az)
        return clear_ratio, blocked, cy_start_raw, cy_end_clamped, abs(p_b - p_a)

    def _eval_shaft_rear_corner(corner_sign: float = 1.0) -> tuple[float, list[int], float, float, float, float, float]:
        """3/4 Rear-Corner Low-Angle Hero Cam inside a 1x1 vertical shaft!

        Places the camera in the open rear corner (Dist=+0.32b, Side=±0.28b) completely OUTSIDE
        the player's horizontal hitbox, ~1.25b below chest height -> dramatic -66° to -72° 3/4 view!
        Trims ~1.4b off the very bottom if floor is solid right at y0 so frame 1 is never inside boots.
        """
        d_in = 0.32
        s_in = 0.28 * (1.0 if corner_sign >= 0 else -1.0)
        cx = ax + fx * d_in + sx * s_in
        cz = az + fz * d_in + sz * s_in

        # Check if there is air space below y0 inside the shaft; if solid floor, trim first 1.2b of climb!
        bot_trim = 0.0
        cy_start = y0 - 1.25
        if region_dir is not None:
            below1, _ = _sample_world_block(region_dir, lbx, int(math.floor(y0)) - 1, lbz, cache)
            if not _is_passable_block(below1):
                bot_trim = min(1.5, max(0.0, (y1 - y0) * 0.18))
                cy_start = y0 + 0.32
            else:
                cy_start = max(y0 - 1.25, float(int(math.floor(y0)) - 1) + 0.35)
        eff_y0 = y0 + bot_trim
        cy_end = max(cy_start + 0.5, y1 - 1.25)

        eff_lo = int(math.floor(eff_y0))
        eff_ys = list(range(eff_lo, y_hi + 1))
        blocked: list[int] = []
        span_y = max(1.0, float(max(1, y_hi - eff_lo)))
        for wy in eff_ys:
            frac = (wy - eff_lo) / span_y
            cy = cy_start + frac * (cy_end - cy_start)
            ok = True
            if region_dir is not None:
                for sy_chk in range(int(math.floor(cy)), int(math.floor(wy + 1.0)) + 1):
                    nm, _ = _sample_world_block(region_dir, lbx, sy_chk, lbz, cache)
                    if not _is_passable_block(nm):
                        ok = False
                        break
            if not ok:
                blocked.append(wy)
        ratio = (len(eff_ys) - len(blocked)) / float(max(1, len(eff_ys)))
        return ratio, blocked, cy_start, cy_end, d_in, s_in, bot_trim

    # Alternate rear-corner side deterministically per climb (or caller hint) so repeated shafts get variety!
    corner_hint = float(climb.get("shaft_corner_sign") or (1.0 if (int(climb.get("start_tick") or 0) // 20) % 2 == 0 else -1.0))
    cam_mode_used = "open_back_follow" if style == "snake_eater" else style
    eff_y1_final = y1

    if dist_override is not None:
        best_d = max(0.18, float(dist_override))
        best_side = float(side_override or 0.0)
        if best_d <= 0.45 and abs(best_side) <= 0.35:
            best_ratio, best_blocked, cy0, cy1, best_d, best_side, trim_bot_b = _eval_shaft_rear_corner(
                1.0 if best_side >= 0 else -1.0
            )
            cam_mode_used = "shaft_rear_corner"
        else:
            best_ratio, best_blocked, cy0, cy1, _ = _eval_open_candidate(best_d, best_side, y1)
    else:
        if style == "snake_eater":
            # Prefer centered ~2.0-2.6b open back-follow; include 1.10b (centered in +1b column with 0.40b wall clearance!)
            candidates: list[tuple[float, float]] = [
                (2.6, 0.0), (2.3, 0.0), (2.0, 0.0), (2.9, 0.0), (3.2, 0.0),
                (1.75, 0.0), (1.10, 0.0), (1.20, 0.0),
                (2.3, 0.60), (2.3, -0.60), (1.85, 0.55), (1.85, -0.55),
            ]
        elif style in ("low_angle", "high_angle"):
            candidates = [
                (3.6, 0.0), (3.0, 0.0), (4.2, 0.0), (2.4, 0.0), (1.85, 0.0),
                (3.2, 0.8), (3.2, -0.8), (2.2, 0.6), (2.2, -0.6), (1.15, 0.0),
            ]
        else:  # elevator
            candidates = [
                (3.6, 0.9), (3.6, -0.9), (3.0, 0.8), (3.0, -0.8),
                (2.5, 0.65), (2.5, -0.65), (3.2, 0.0), (2.5, 0.0),
                (1.9, 0.0), (1.15, 0.0),
            ]

        def _search_open(try_y1: float) -> tuple[float, float, float, list[int], float, float, float]:
            bd, bs = candidates[0]
            br, bblk, bc0, bc1, bpd = -1.0, ys, y0 + 0.55, try_y1 + 0.55, 99.0
            for d_c, s_c in candidates:
                ratio, blk, c0, c1, pdelta = _eval_open_candidate(d_c, s_c, try_y1)
                # Penalize CCTV pitch whip-pans (>15° pitch swing) in snake_eater / elevator modes!
                whip_pen = 0.25 if (style in ("snake_eater", "elevator") and pdelta > 15.0) else 0.0
                score = ratio - whip_pen
                best_score = br - (0.25 if (style in ("snake_eater", "elevator") and bpd > 15.0) else 0.0)
                if score > best_score + 1e-6:
                    br, bblk, bc0, bc1, bpd = ratio, blk, c0, c1, pdelta
                    bd, bs = d_c, s_c
                    if ratio >= 0.999 and pdelta <= 15.0:
                        break
            return bd, bs, br, bblk, bc0, bc1, bpd

        best_d, best_side, best_ratio, best_blocked, cy0, cy1, best_pdelta = _search_open(y1)

        # AUTO CEILING-EXIT TRIM (Snake Eater endless-ladder polish!):
        # If the very top 1-1.6 blocks exit through a ceiling/hatch causing a blocked ray or whip-pan,
        # trim y_end by 1.5 blocks so we cut smoothly mid-climb with 100% open steady-pitch framing!
        if style in ("snake_eater", "elevator") and (best_ratio < 0.99 or best_pdelta > 15.0) and (y1 - y0) >= 5.5:
            for t_b in (1.2, 1.8, 2.3):
                if (y1 - t_b) - y0 < 3.8:
                    break
                td, ts, tr, tblk, tc0, tc1, tpd = _search_open(y1 - t_b)
                if tr >= 0.99 and tpd <= 15.0:
                    best_d, best_side, best_ratio, best_blocked, cy0, cy1, best_pdelta = td, ts, tr, tblk, tc0, tc1, tpd
                    trim_top_b = t_b
                    eff_y1_final = y1 - t_b
                    break

        # If open behind-the-back STILL fails (true enclosed 1x1 mineshaft or multi-floor tunnel),
        # switch cleanly to 3/4 Rear-Corner Low-Angle Hero Cam inside the 1x1 shaft!
        if (best_ratio < 0.88 or (style in ("snake_eater", "elevator") and best_pdelta > 20.0)) and style in ("snake_eater", "elevator", "low_angle"):
            sh_ratio, sh_blk, sh_c0, sh_c1, sh_d, sh_s, sh_btrim = _eval_shaft_rear_corner(corner_hint)
            if sh_ratio >= best_ratio or sh_ratio >= 0.92:
                best_ratio, best_blocked, cy0, cy1 = sh_ratio, sh_blk, sh_c0, sh_c1
                best_d, best_side = sh_d, sh_s
                trim_bot_b = sh_btrim
                trim_top_b = 0.0
                eff_y1_final = y1
                cam_mode_used = "shaft_rear_corner"

    if best_ratio >= 0.95:
        status = "clear"
    elif best_ratio >= 0.80:
        status = "partial"
    else:
        status = "blocked"

    cx = ax + fx * best_d + sx * best_side
    cz = az + fz * best_d + sz * best_side
    eff_y0_final = y0 + trim_bot_b

    if cam_mode_used == "shaft_rear_corner":
        # Aim diagonally up from rear corner toward the climber's torso/chest on the rungs (-66° to -72°)!
        tx_aim = ax - fx * 0.16
        tz_aim = az - fz * 0.16
        ty0 = max(cy0 + 1.05, eff_y0_final + 1.05)
        ty1 = max(cy1 + 1.05, eff_y1_final + 0.95)
    elif style == "snake_eater":
        tx_aim, tz_aim = ax, az
        ty0, ty1 = eff_y0_final + 1.45, eff_y1_final + 1.45
    elif style == "low_angle":
        tx_aim, tz_aim = ax, az
        ty0, ty1 = eff_y0_final + 1.3, eff_y1_final + 0.9
    elif style == "high_angle":
        tx_aim, tz_aim = ax, az
        ty0, ty1 = eff_y0_final + 1.2, eff_y1_final + 0.9
    else:
        tx_aim, tz_aim = ax, az
        ty0, ty1 = eff_y0_final + 1.10, eff_y1_final + 1.10

    yaw0, pitch0 = _look_at_yaw_pitch(cx, cy0, cz, tx_aim, ty0, tz_aim)
    yaw1, pitch1 = _look_at_yaw_pitch(cx, cy1, cz, tx_aim, ty1, tz_aim)
    return {
        "style": style,
        "cam_mode_used": cam_mode_used,
        "ladder_bx": int(lbx),
        "ladder_bz": int(lbz),
        "ladder_facing": facing,
        "anchor_x": round(ax, 2),
        "anchor_z": round(az, 2),
        "cam_dist": round(best_d, 2),
        "cam_side": round(best_side, 2),
        "cam_clear_ratio": round(best_ratio, 3),
        "cam_status": status,
        "blocked_ys": best_blocked,
        "trim_bot_blocks": round(trim_bot_b, 2),
        "trim_top_blocks": round(trim_top_b, 2),
        "eff_y0": round(eff_y0_final, 2),
        "eff_y1": round(eff_y1_final, 2),
        "cam_pos_start": [round(cx, 3), round(cy0, 3), round(cz, 3)],
        "cam_pos_end": [round(cx, 3), round(cy1, 3), round(cz, 3)],
        "yaw_start": yaw0,
        "pitch_start": pitch0,
        "yaw_end": yaw1,
        "pitch_end": pitch1,
    }


def _find_air_clearance(
    region_dir: pathlib.Path | None,
    x: float,
    y0: float,
    y1: float,
    z: float,
    facing: str,
    cache: dict,
) -> tuple[float, float, float, float]:
    """Legacy wrapper returning ``(fx, fz, best_dist, side_offset)`` via full every-Y solver."""
    fx, fz = _LADDER_FACING_VEC.get((facing or "").lower(), (0.0, 1.0))
    sol = solve_climb_camera(
        {"x": x, "z": z, "y_start": y0, "y_end": y1, "ladder_facing": facing},
        region_dir,
        "snake_eater",
        cache=cache,
    )
    return fx, fz, float(sol["cam_dist"]), float(sol["cam_side"])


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
                sol = solve_climb_camera(c, matched_rdir, "snake_eater", cache=cache)
                c["ladder_bx"] = sol["ladder_bx"]
                c["ladder_bz"] = sol["ladder_bz"]
                c["ladder_facing"] = sol["ladder_facing"]
                c["matched_region_dir"] = str(matched_rdir) if matched_rdir else ""
                c["cam_dist"] = sol["cam_dist"]
                c["cam_side"] = sol["cam_side"]
                c["cam_clear_ratio"] = sol["cam_clear_ratio"]
                c["cam_status"] = sol["cam_status"]
                out.append(c)
            elif keep_unverified and kind == "unverified":
                c["cam_dist"] = 2.6
                c["cam_side"] = 0.0
                c["cam_clear_ratio"] = 1.0
                c["cam_status"] = "unverified"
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


def pick_snake_eater_lineup(
    climbs: list[dict],
    *,
    target_sec: float = 176.0,
    pad_each_sec: float = 0.0,
    only_clear: bool = True,
) -> list[dict]:
    """Pick a diverse, unobstructed multi-player ladder sequence totaling ~``target_sec`` (e.g. 2:56 for Snake Eater).

    Strictly skips blind 1x1 / obstructed shafts when *only_clear* is True and alternates players
    so the stitched sequence feels like ONE continuous, endless ladder across the whole server!
    """
    pool = [c for c in climbs if (not only_clear) or str(c.get("cam_status") or "clear") in ("clear", "partial")]
    if not pool:
        pool = list(climbs)
    # Prefer 100%-clear climbs over partial, and taller climbs first inside each player bucket
    by_pl: dict[str, list[dict]] = {}
    for c in sorted(
        pool,
        key=lambda x: (
            0 if x.get("cam_status") == "clear" else 1,
            -float(x.get("climb_blocks") or 0),
        ),
    ):
        by_pl.setdefault(str(c.get("player") or "?"), []).append(c)

    picked: list[dict] = []
    used_keys: set[tuple[str, int]] = set()
    total_s = 0.0
    players = sorted(by_pl.keys(), key=lambda p: -float(by_pl[p][0].get("climb_blocks") or 0))
    # Round-robin across players so consecutive clips switch players smoothly!
    progress = True
    while progress and total_s < target_sec:
        progress = False
        for pl in players:
            if total_s >= target_sec:
                break
            for c in by_pl[pl]:
                k = (str(c.get("path") or ""), int(c.get("start_tick") or 0))
                if k in used_keys:
                    continue
                used_keys.add(k)
                picked.append(c)
                total_s += float(c.get("dur_sec") or 0.0) + pad_each_sec
                progress = True
                break
    return picked


def _resolve_region_dir_for_climb(climb: dict, world_dir: str | None, region_dirs_cache: list | None = None) -> pathlib.Path | None:
    mrd = str(climb.get("matched_region_dir") or "").strip()
    if mrd and os.path.isdir(mrd):
        return pathlib.Path(mrd)
    if not world_dir:
        return None
    rdirs = region_dirs_cache if region_dirs_cache is not None else _discover_world_region_dirs(world_dir)
    dim_want = str(climb.get("dim") or "Overworld").lower()
    # Try matching backup/dimension region dirs
    tmp_cache: dict = {}
    for dn, rd in rdirs:
        if dn.lower() != dim_want:
            continue
        exact = _find_exact_ladder_column(rd, float(climb["x"]), float(climb["y_start"]), float(climb["y_end"]), float(climb["z"]), tmp_cache)
        if exact is not None:
            climb["matched_region_dir"] = str(rd)
            climb["ladder_bx"] = exact[0]
            climb["ladder_bz"] = exact[1]
            if exact[2]:
                climb["ladder_facing"] = exact[2]
            return rd
    return None


def _build_camera_keys_for_climb(
    climb: dict,
    u_start: int,
    u_end: int,
    climb_u_start: int,
    climb_u_end: int,
    camera_style: str,
    *,
    region_dir: pathlib.Path | None = None,
    cache: dict | None = None,
) -> dict[int, dict]:
    """Return ``{tick: Flashback CameraKeyframe dict}`` for one ladder climb segment.

    Uses the full every-Y raycasted camera solver so overhangs & walls never clip!
    Holds cleanly during the lead-in pad, glides in exact sync from ``climb_u_start`` to
    ``climb_u_end``, then holds during the outro pad so cuts to the next climb never whip-pan!
    """
    style = (camera_style or "snake_eater").strip().lower()
    if style == "none" or u_end <= u_start:
        return {}

    d_ovr = climb.get("dist_override")
    s_ovr = climb.get("side_override")
    sol = solve_climb_camera(
        climb,
        region_dir,
        style,
        cache=cache,
        dist_override=float(d_ovr) if d_ovr is not None else None,
        side_override=float(s_ovr) if s_ovr is not None else None,
    )
    p0 = sol["cam_pos_start"]
    p1 = sol["cam_pos_end"]
    yaw0, pitch0 = sol["yaw_start"], sol["pitch_start"]
    yaw1, pitch1 = sol["yaw_end"], sol["pitch_end"]

    ca = max(u_start, min(u_end - 2, int(climb_u_start)))
    cb = max(ca + 2, min(u_end, int(climb_u_end)))

    def _kf(pos: list[float], yaw: float, pitch: float, interp: str) -> dict:
        return {
            "type": "camera",
            "position": [round(float(pos[0]), 3), round(float(pos[1]), 3), round(float(pos[2]), 3)],
            "yaw": yaw,
            "pitch": pitch,
            "roll": 0.0,
            "interpolation_type": interp,
        }

    keys: dict[int, dict] = {}
    if ca > u_start + 2:
        keys[int(u_start)] = _kf(p0, yaw0, pitch0, "HOLD")
    keys[int(ca)] = _kf(p0, yaw0, pitch0, "LINEAR")
    keys[int(cb)] = _kf(p1, yaw1, pitch1, "HOLD")
    if u_end > cb + 2:
        keys[int(u_end)] = _kf(p1, yaw1, pitch1, "HOLD")
    return keys


def _block_color_rgb(name: str) -> tuple[int, int, int] | None:
    """Return a clean architectural RGB color for a Minecraft block name (None for air/passable)."""
    ln = (name or "").lower()
    if not ln or ln.endswith(":air") or ln.endswith(":cave_air") or ln.endswith(":void_air"):
        return None
    if "ladder" in ln:
        return (235, 179, 66)
    if "water" in ln:
        return (46, 125, 214)
    if "glass" in ln:
        return (120, 200, 220)
    if any(k in ln for k in ("torch", "lantern", "sign", "trapdoor", "fence", "rail", "carpet", "button")):
        return None
    if any(k in ln for k in ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "cherry", "mangrove", "bamboo", "wood", "log", "plank")):
        return (138, 102, 66)
    if any(k in ln for k in ("grass_block", "moss", "leaves")):
        return (72, 126, 76)
    if any(k in ln for k in ("dirt", "podzol", "mud", "coarse")):
        return (116, 86, 62)
    if any(k in ln for k in ("deepslate", "obsidian", "basalt", "blackstone")):
        return (62, 68, 82)
    if any(k in ln for k in ("sand", "terracotta", "brick")):
        return (168, 134, 96)
    if any(k in ln for k in ("netherrack", "nether")):
        return (128, 62, 62)
    return (94, 104, 122)  # stone / cobble / concrete / generic solid


def render_climb_camera_preview(
    climb: dict,
    world_dir: str | None,
    camera_style: str = "snake_eater",
    *,
    width: int = 760,
    height: int = 340,
    region_dirs_cache: list | None = None,
    chunk_cache: dict | None = None,
    dist_override: float | None = None,
    side_override: float | None = None,
):
    """Render a 2-panel real-world `.mca` block cutaway + top-down camera clearance preview (PIL.Image).

    Left panel: Side vertical shaft cutaway along the ladder's facing axis showing every real solid
    block, the ladder rungs, the climber from y_start -> y_end, the camera track, and green/red
    sightline rays.
    Right panel: Top-down room plan at mid-climb Y showing surrounding walls, camera position, FOV
    cone, and exact clearance/angle stats.
    """
    from PIL import Image, ImageDraw, ImageFont

    ccache = chunk_cache if chunk_cache is not None else {}
    rdir = _resolve_region_dir_for_climb(climb, world_dir, region_dirs_cache=region_dirs_cache)
    sol = solve_climb_camera(
        climb, rdir, camera_style, cache=ccache,
        dist_override=dist_override, side_override=side_override,
    )

    bg = (15, 19, 28)
    panel_bg = (21, 27, 40)
    grid_col = (34, 42, 60)
    im = Image.new("RGB", (width, height), bg)
    dr = ImageDraw.Draw(im)

    def _font(sz: int, bold: bool = False):
        names = ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]
        for fn in names:
            p = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", fn)
            if os.path.isfile(p):
                try:
                    return ImageFont.truetype(p, sz)
                except Exception:
                    pass
        return ImageFont.load_default()

    f_title = _font(14, True)
    f_sub = _font(11, False)
    f_sm = _font(10, False)

    # Header bar
    st = sol["cam_status"]
    pct = int(round(sol["cam_clear_ratio"] * 100))
    if st == "clear":
        st_col = (52, 211, 153)
        st_txt = f"CLEAR {pct}%"
    elif st == "partial":
        st_col = (251, 191, 36)
        st_txt = f"PARTIAL {pct}%"
    else:
        st_col = (248, 113, 113)
        st_txt = f"{st.upper()} {pct}%"

    mm, ss = divmod(int(climb.get("start_sec") or 0), 60)
    hdr = f"{climb.get('player', '?')}  ·  +{float(climb['climb_blocks']):.1f}b ({float(climb['dur_sec']):.0f}s)  ·  MC {climb.get('mc_ver', '')}  ·  {climb.get('file', '')} @ {mm:02d}:{ss:02d}"
    dr.rectangle([0, 0, width, 34], fill=(22, 28, 42))
    dr.text((12, 8), hdr, fill=(236, 242, 250), font=f_title)
    # Status badge on right
    bw = 112
    dr.rounded_rectangle([width - bw - 10, 6, width - 10, 28], radius=4, fill=(30, 38, 56), outline=st_col, width=1)
    dr.text((width - bw - 2, 10), st_txt, fill=st_col, font=f_sub)

    # Geometry basis
    lbx, lbz = sol["ladder_bx"], sol["ladder_bz"]
    ax, az = sol["anchor_x"], sol["anchor_z"]
    facing = sol["ladder_facing"]
    fx, fz = _LADDER_FACING_VEC.get(facing, (0.0, 1.0))
    sx, sz = -fz, fx
    y0, y1 = float(climb["y_start"]), float(climb["y_end"])
    p0, p1 = sol["cam_pos_start"], sol["cam_pos_end"]
    cam_d = sol["cam_dist"]
    cam_s = sol["cam_side"]

    # --- LEFT PANEL: Side Vertical Shaft Cutaway ---
    lx0, ly0, lx1, ly1 = 12, 42, int(width * 0.57), height - 12
    dr.rectangle([lx0, ly0, lx1, ly1], fill=panel_bg, outline=(48, 58, 82), width=1)
    dr.text((lx0 + 8, ly0 + 5), f"Side Cutaway (facing={facing.upper()} → open air right)", fill=(165, 180, 205), font=f_sm)

    # Horizontal range in blocks along facing axis: d from -2 (wall behind) to +6 (open air)
    d_min, d_max = -2, 6
    y_bot = int(math.floor(y0)) - 2
    y_top = int(math.ceil(y1)) + 3
    span_y = max(8, y_top - y_bot + 1)
    span_d = d_max - d_min + 1

    pad_l, pad_t, pad_r, pad_b = 38, 24, 14, 22
    pw = (lx1 - lx0) - pad_l - pad_r
    ph = (ly1 - ly0) - pad_t - pad_b
    cell_x = pw / float(span_d)
    cell_y = ph / float(span_y)

    def _side_xy(d_val: float, y_val: float) -> tuple[float, float]:
        px = lx0 + pad_l + (d_val - (d_min - 0.5)) * cell_x
        py = ly1 - pad_b - (y_val - y_bot) * cell_y
        return px, py

    # Draw real .mca blocks on the cutaway slice (at camera's side plane or ladder plane)
    if rdir is not None:
        for wy in range(y_bot, y_top + 1):
            for di in range(d_min, d_max + 1):
                wx = int(round(lbx + fx * di))
                wz = int(round(lbz + fz * di))
                nm, _ = _sample_world_block(rdir, wx, wy, wz, ccache)
                col = _block_color_rgb(nm)
                x_a = lx0 + pad_l + (di - d_min) * cell_x
                y_b = ly1 - pad_b - (wy - y_bot) * cell_y
                y_a = y_b - cell_y
                if col is not None:
                    dr.rectangle([x_a + 0.5, y_a + 0.5, x_a + cell_x - 0.5, y_b - 0.5], fill=col)
                else:
                    dr.rectangle([x_a, y_a, x_a + cell_x, y_b], outline=grid_col)
                # Ladder rung highlight
                if nm == "minecraft:ladder":
                    rx_a = x_a + 1
                    rx_b = x_a + max(3, cell_x * 0.28)
                    dr.rectangle([rx_a, y_a + 1, rx_b, y_b - 1], fill=(245, 190, 68))

    # Y axis labels
    y_step = max(1, span_y // 6)
    for wy in range(y_bot, y_top + 1, y_step):
        _, py = _side_xy(0, wy + 0.5)
        dr.text((lx0 + 4, py - 5), f"y{wy}", fill=(130, 145, 170), font=f_sm)

    # Draw player climb path (green bar over effective trimmed range!)
    ey0 = float(sol.get("eff_y0", y0))
    ey1 = float(sol.get("eff_y1", y1))
    pl_x0, pl_y0 = _side_xy(0.12, ey0)
    pl_x1, pl_y1 = _side_xy(0.12, ey1 + 1.6)
    dr.line([pl_x0, pl_y0, pl_x1, pl_y1], fill=(52, 211, 153), width=3)
    # Player head markers at start & end
    for py_m in (ey0 + 1.5, (ey0 + ey1) * 0.5 + 1.5, ey1 + 1.5):
        px, py = _side_xy(0.12, py_m)
        dr.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(52, 211, 153), outline=(230, 255, 245))

    # Draw camera vertical track & sightline rays
    if camera_style != "none":
        cam_x0, cam_y0 = _side_xy(cam_d, p0[1])
        cam_x1, cam_y1 = _side_xy(cam_d, p1[1])
        dr.line([cam_x0, cam_y0, cam_x1, cam_y1], fill=(56, 189, 248), width=3)

        blocked_set = set(sol["blocked_ys"])
        # Draw 5 sightline rays from camera to climber
        n_rays = 5
        for ri in range(n_rays):
            frac = ri / float(max(1, n_rays - 1))
            ry_cam = p0[1] + frac * (p1[1] - p0[1])
            ry_pl = (ey0 + 1.4) + frac * (ey1 - ey0)
            wy_chk = int(math.floor(ey0 + frac * (ey1 - ey0)))
            ray_col = (248, 113, 113) if wy_chk in blocked_set else (251, 191, 36)
            rcx, rcy = _side_xy(cam_d, ry_cam)
            rpx, rpy = _side_xy(0.12, ry_pl)
            dr.line([rcx, rcy, rpx, rpy], fill=ray_col, width=1)

        # Camera icons at bottom & top
        for cx_i, cy_i, lbl in ((cam_x0, cam_y0, "CAM 0"), (cam_x1, cam_y1, "CAM 1")):
            dr.rectangle([cx_i - 5, cy_i - 4, cx_i + 5, cy_i + 4], fill=(56, 189, 248), outline=(240, 248, 255))
            dr.text((cx_i + 7, cy_i - 6), lbl, fill=(140, 215, 255), font=f_sm)

    dr.text((lx0 + pad_l, ly1 - 16), f"Wall (-1b)  |  Ladder (0b)  |  Cam (+{cam_d:.1f}b)", fill=(150, 165, 190), font=f_sm)

    # --- RIGHT PANEL: Top-Down Horizontal Plan View (mid-climb Y) + Angle Readout ---
    rx0, ry0, rx1, ry1 = lx1 + 10, 42, width - 12, height - 12
    dr.rectangle([rx0, ry0, rx1, ry1], fill=panel_bg, outline=(48, 58, 82), width=1)
    y_mid = int(math.floor((y0 + y1) * 0.5)) + 1
    dr.text((rx0 + 8, ry0 + 5), f"Top-Down Plan @ y={y_mid} (N=up, 9x9 blocks)", fill=(165, 180, 205), font=f_sm)

    grid_n = 9
    half_g = grid_n // 2
    g_size = min((rx1 - rx0) - 24, (ry1 - ry0) - 108)
    g_cell = g_size / float(grid_n)
    gx0 = rx0 + ((rx1 - rx0) - g_size) * 0.5
    gy0 = ry0 + 24

    for dz in range(-half_g, half_g + 1):
        for dx in range(-half_g, half_g + 1):
            wx, wz = lbx + dx, lbz + dz
            nm, _ = _sample_world_block(rdir, wx, y_mid, wz, ccache) if rdir else ("minecraft:air", {})
            col = _block_color_rgb(nm)
            bx_a = gx0 + (dx + half_g) * g_cell
            by_a = gy0 + (dz + half_g) * g_cell
            if col is not None:
                dr.rectangle([bx_a + 0.5, by_a + 0.5, bx_a + g_cell - 0.5, by_a + g_cell - 0.5], fill=col)
            else:
                dr.rectangle([bx_a, by_a, bx_a + g_cell, by_a + g_cell], outline=grid_col)

    # Center ladder & player dot on top-down plan
    def _top_xy(wx_f: float, wz_f: float) -> tuple[float, float]:
        return (
            gx0 + ((wx_f - lbx) + half_g) * g_cell,
            gy0 + ((wz_f - lbz) + half_g) * g_cell,
        )

    px_t, pz_t = _top_xy(ax, az)
    dr.ellipse([px_t - 5, pz_t - 5, px_t + 5, pz_t + 5], fill=(52, 211, 153), outline=(230, 255, 245))

    if camera_style != "none":
        cx_t, cz_t = _top_xy(p0[0], p0[2])
        # FOV wedge lines
        vdx, vdz = px_t - cx_t, pz_t - cz_t
        ang = math.atan2(vdz, vdx)
        flen = max(24.0, math.hypot(vdx, vdz) * 1.15)
        for da in (-0.42, 0.42):
            dr.line([cx_t, cz_t, cx_t + math.cos(ang + da) * flen, cz_t + math.sin(ang + da) * flen], fill=(251, 191, 36), width=1)
        dr.line([cx_t, cz_t, px_t, pz_t], fill=(56, 189, 248), width=2)
        dr.rectangle([cx_t - 5, cz_t - 5, cx_t + 5, cz_t + 5], fill=(56, 189, 248), outline=(240, 248, 255))

    # Bottom technical readout box inside right panel
    ty = gy0 + g_size + 10
    mode_lbl = {
        "open_back_follow": "Open Back-Follow",
        "shaft_rear_corner": "3/4 Rear-Corner Shaft",
        "shaft_upward": "1x1 Shaft Upward",
        "elevator": "Elevator 3/4 Track",
        "low_angle": "Hero Low-Angle",
        "high_angle": "Vertigo High-Angle",
    }.get(str(sol.get("cam_mode_used") or ""), str(sol.get("cam_mode_used") or camera_style))
    trim_note = ""
    if sol.get("trim_top_blocks"):
        trim_note = f"  [top -{sol['trim_top_blocks']:.1f}b hatch trim]"
    elif sol.get("trim_bot_blocks"):
        trim_note = f"  [bot +{sol['trim_bot_blocks']:.1f}b floor trim]"
    lines = [
        f"Mode: {mode_lbl}   ·   Dist: {cam_d:.2f}b   Side: {cam_s:+.2f}b",
        f"Yaw: {sol['yaw_start']:.1f}°   ·   Pitch: {sol['pitch_start']:+.1f}° → {sol['pitch_end']:+.1f}°",
        f"Ladder: ({lbx}, y={sol.get('eff_y0', y0):.0f}→{sol.get('eff_y1', y1):.0f}, {lbz}) facing {facing}{trim_note}",
        f"Blocked Ys: {len(sol['blocked_ys'])} / {max(1, int(math.ceil(sol.get('eff_y1', y1)) - math.floor(sol.get('eff_y0', y0)) + 1))}"
        + (f"  (first: y={sol['blocked_ys'][0]})" if sol["blocked_ys"] else "  (100% unobstructed!)"),
    ]
    for i, ln in enumerate(lines):
        col_t = st_col if i == 3 else (210, 222, 240)
        dr.text((rx0 + 10, ty + i * 16), ln, fill=col_t, font=f_sm)

    return im, sol


def render_compilation_contact_sheet(
    climbs: list[dict],
    world_dir: str | None,
    camera_style: str = "snake_eater",
    *,
    cols: int = 2,
    out_path: str | None = None,
) -> tuple[object, list[dict]]:
    """Render a multi-climb visual QA contact sheet PNG so user or QA agent can inspect every angle."""
    from PIL import Image

    rdirs = _discover_world_region_dirs(world_dir) if world_dir else []
    ccache: dict = {}
    tiles = []
    sols = []
    for c in climbs:
        im, sol = render_climb_camera_preview(
            c, world_dir, camera_style,
            width=740, height=320,
            region_dirs_cache=rdirs, chunk_cache=ccache,
        )
        tiles.append(im)
        sols.append(sol)
    if not tiles:
        return Image.new("RGB", (600, 120), (15, 19, 28)), []
    tw, th = tiles[0].size
    pad = 10
    rows = int(math.ceil(len(tiles) / float(max(1, cols))))
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (10, 13, 20))
    for i, t in enumerate(tiles):
        r, c_idx = divmod(i, cols)
        sheet.paste(t, (pad + c_idx * (tw + pad), pad + r * (th + pad)))
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        sheet.save(out_path)
    return sheet, sols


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
    camera_style: str = "snake_eater",
    pad_before_sec: float = 0.4,
    pad_after_sec: float = 0.4,
    clip_speed: float = 1.0,
    world_dir: str | None = None,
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
            rdirs_cache = _discover_world_region_dirs(world_dir) if world_dir else []
            chunk_cache: dict = {}

            for ci, (la, lb, cla, clb, c) in enumerate(climb_local_windows):
                off = int(part_offsets[ci]) if ci < len(part_offsets) else 0
                ua = max(0, min(total_ticks - 2, off + la))
                ub = max(ua + 10, min(total_ticks - 1, off + lb))
                cua = max(ua, min(ub - 2, off + cla))
                cub = max(cua + 2, min(ub, off + clb))
                # Solve exact camera & honor any floor/ceiling-hatch trim ticks so playback matches preview 1-to-1!
                crdir = _resolve_region_dir_for_climb(c, world_dir, region_dirs_cache=rdirs_cache)
                sol_c = solve_climb_camera(
                    c, crdir, camera_style, cache=chunk_cache,
                    dist_override=float(c["dist_override"]) if c.get("dist_override") is not None else None,
                    side_override=float(c["side_override"]) if c.get("side_override") is not None else None,
                )
                avg_vy = max(1.5, float(c.get("avg_vy") or 2.35))
                t_bot = int(round((float(sol_c.get("trim_bot_blocks") or 0.0) / avg_vy) * 20.0))
                t_top = int(round((float(sol_c.get("trim_top_blocks") or 0.0) / avg_vy) * 20.0))
                if t_bot > 0 and (cub - (cua + t_bot)) >= 16:
                    cua += t_bot
                    ua = max(ua, cua - min(pad_pre, 4))
                if t_top > 0 and ((cub - t_top) - cua) >= 16:
                    cub -= t_top
                    ub = min(ub, cub + min(pad_post, 4))
                unified_clips.append((ua, ub, c))

                # Camera keyframes for this climb (every-Y raycasted against real world chunks!)
                ckeys = _build_camera_keys_for_climb(
                    c, ua, ub, cua, cub, camera_style, region_dir=crdir, cache=chunk_cache,
                )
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
