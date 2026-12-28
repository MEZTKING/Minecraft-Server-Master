"""Smart Building / Area Timelapse builder across single or multiple recordings (.zip & .mcpr).

Scans player 3D trajectories across one or more Flashback ``.zip`` and/or ReplayMod ``.mcpr``
recordings, finds every window where players are actively inside ``(center_x, center_z, radius)``,
drops long breaks/offline gaps cleanly via MCSM's zero-track **True Cut List** (``cuts``), and
packages all active sessions into **one uninterrupted combined Flashback replay** with an
auto-applied timelapse + overhead camera plan for ``mcsm-link``.
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import uuid as uuid_mod
import zipfile
from typing import Callable

from . import fbpanel, flashback as fbm, mcpr_to_flashback as m2f, progress as prog_mod

_U32 = struct.Struct(">I").unpack_from
_I64 = struct.Struct(">q").unpack_from
_HDR = struct.Struct(">ii").unpack
_ADD_XYZ = struct.Struct(">dddbbb").unpack_from
_SYNC_XYZ = struct.Struct(">ddd").unpack_from
_MOVE_POS = struct.Struct(">hhh").unpack_from
_FB_MOVE = struct.Struct(">dddfff?").unpack_from

# Clientbound SectionBlocksUpdate packet IDs across MC 1.21.5 – 26.3
_SECTION_UPDATE_PIDS = frozenset({0x4D, 0x52, 0x55, 0x56})


def _decode_block_pos(val: int) -> tuple[int, int, int]:
    """Unpack Minecraft's 64-bit packed BlockPos ``(x, y, z)``."""
    x = val >> 38
    if x >= (1 << 25):
        x -= (1 << 26)
    z = (val >> 12) & 0x3FFFFFF
    if z >= (1 << 25):
        z -= (1 << 26)
    y = val & 0xFFF
    if y >= (1 << 11):
        y -= (1 << 12)
    return x, y, z


def _decode_section_pos(val: int) -> tuple[int, int, int]:
    """Unpack Minecraft's 64-bit packed SectionPos -> center ``(x, y, z)`` in block coords."""
    sx = val >> 42
    if sx >= (1 << 21):
        sx -= (1 << 22)
    sz = (val >> 20) & 0x3FFFFF
    if sz >= (1 << 21):
        sz -= (1 << 22)
    sy = val & 0xFFFFF
    if sy >= (1 << 19):
        sy -= (1 << 20)
    return sx * 16 + 8, sy * 16 + 8, sz * 16 + 8


def _near_tracked_player(
    bx: float,
    bz: float,
    positions: dict[str, list[float]],
    local_pos: list[float] | None,
    pl_filter: set[str] | None,
    max_dist: float,
) -> bool:
    """Return True if any tracked (matching) player is within *max_dist* blocks horizontally of ``(bx, bz)``."""
    d2 = max_dist * max_dist
    for nm, pos in positions.items():
        if pl_filter is not None and nm.lower() not in pl_filter:
            continue
        dx = pos[0] - bx
        dz = pos[2] - bz
        if dx * dx + dz * dz <= d2:
            return True
    if local_pos is not None and pl_filter is None:
        dx = local_pos[0] - bx
        dz = local_pos[2] - bz
        if dx * dx + dz * dz <= d2:
            return True
    return False


def _rv(buf: bytes | memoryview, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _read_exact(fh, n: int) -> bytes:
    buf = fh.read(n)
    if len(buf) == n or not buf:
        return buf
    chunks = [buf]
    rem = n - len(buf)
    while rem > 0:
        more = fh.read(rem)
        if not more:
            break
        chunks.append(more)
        rem -= len(more)
    return b"".join(chunks)


def _sample_flashback_positions(
    zip_path: str,
    *,
    sample_every_ticks: int = 20,
    area_box: tuple[float, float, float] | None = None,
    pl_filter: set[str] | None = None,
) -> dict:
    """Fast 1 Hz player position (+ optional base block-placement) sampler for a Flashback ``.zip`` replay.

    Returns ``{"total_ticks": int, "samples": {sec: [(player_name, x, y, z), ...]}, "block_secs": {sec: count}}``.
    """
    samples: dict[int, list[tuple[str, float, float, float]]] = {}
    block_secs: dict[int, int] = {}
    area_cx = area_box[0] if area_box else 0.0
    area_cz = area_box[1] if area_box else 0.0
    area_r2 = (area_box[2] * area_box[2]) if area_box else 0.0
    area_sr2 = ((area_box[2] + 16.0) * (area_box[2] + 16.0)) if area_box else 0.0
    total_ticks = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        meta = json.loads(zf.read("metadata.json"))
        chunks_dict = meta.get("chunks") or {}
        chunk_names = list(chunks_dict.keys()) or sorted(
            [n for n in zf.namelist() if re.fullmatch(r"c\d+\.flashback", n)],
            key=lambda n: int(n[1:-len(".flashback")]),
        )
        pnames: dict[bytes, str] = {}   # 16-byte uuid -> name
        player_eids: dict[int, str] = {}  # entity_id -> name
        positions: dict[str, list[float]] = {}  # name -> [x, y, z]
        local_pos: list[float] | None = None
        local_name = str(meta.get("mcsm_source_player") or (meta.get("arcade") or {}).get("name") or "")
        if not local_name and "arcade_replay_meta.json" in zf.namelist():
            try:
                am = json.loads(zf.read("arcade_replay_meta.json"))
                local_name = str(am.get("name") or "")
            except Exception:
                pass
        if not local_name:
            m_dir = re.search(r"Recordings for_\s*([A-Za-z0-9_]+)", os.path.basename(os.path.dirname(zip_path)))
            if m_dir:
                local_name = m_dir.group(1)
        if not local_name:
            local_name = "LocalPlayer"

        tick = 0
        next_sample_tick = 0

        def _record(t: int) -> None:
            sec = t // 20
            pts = [(nm, pos[0], pos[1], pos[2]) for nm, pos in positions.items()]
            if local_pos is not None and local_name not in positions:
                pts.append((local_name, local_pos[0], local_pos[1], local_pos[2]))
            if pts:
                samples[sec] = pts

        for cname in chunk_names:
            prog_mod.check()
            if cname not in zf.namelist():
                continue
            raw = memoryview(zf.read(cname))
            n = len(raw)
            if n < 12:
                continue
            pos = 4  # magic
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
            act_game = pal.index("flashback:action/game_packet") if "flashback:action/game_packet" in pal else -1
            act_local = pal.index("flashback:action/create_local_player") if "flashback:action/create_local_player" in pal else -1

            def _scan_slice(p_start: int, p_end: int, is_snap: bool) -> None:
                nonlocal tick, next_sample_tick, local_pos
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
                        if tick >= next_sample_tick:
                            _record(tick)
                            next_sample_tick = tick + sample_every_ticks
                    elif aid == act_local and alen >= 40:
                        try:
                            u = bytes(raw[p:p + 16])
                            x, y, z = _SYNC_XYZ(raw, p + 16)
                            local_pos = [x, y, z]
                            if u in pnames:
                                positions[pnames[u]] = [x, y, z]
                        except (struct.error, IndexError):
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
                                    x, y, z, _yaw, _pit, _hy, _og = _FB_MOVE(raw, q)
                                    q += 37
                                    nm = player_eids.get(eid)
                                    if nm is not None:
                                        positions[nm] = [x, y, z]
                                    elif local_pos is not None and abs(x - local_pos[0]) < 1.5 and abs(z - local_pos[2]) < 1.5:
                                        player_eids[eid] = local_name
                                        positions[local_name] = [x, y, z]
                        except (struct.error, IndexError):
                            pass
                    elif aid == act_game and alen >= 2:
                        try:
                            pid, q = _rv(raw, p)
                            if pid == 0x01 and q + 44 <= aend:  # AddEntity
                                eid, q = _rv(raw, q)
                                u = bytes(raw[q:q + 16])
                                q += 16
                                etype, q = _rv(raw, q)
                                x, y, z, _pb, _yb, _hyb = _ADD_XYZ(raw, q)
                                if u in pnames:
                                    nm = pnames[u]
                                    player_eids[eid] = nm
                                    positions[nm] = [x, y, z]
                                elif etype in (148, 149, 150, 151, 152, 128, 122):
                                    nm = player_eids.get(eid) or f"Player_{eid}"
                                    player_eids[eid] = nm
                                    positions[nm] = [x, y, z]
                            elif 0x3E <= pid <= 0x4A and q + 20 <= aend:
                                mask = raw[q]
                                if mask & 0x01:
                                    r = q + 1
                                    pcnt, r = _rv(raw, r)
                                    if 1 <= pcnt <= 64 and r + 17 <= aend:
                                        u = bytes(raw[r:r + 16])
                                        r += 16
                                        nl, r = _rv(raw, r)
                                        if 1 <= nl <= 32 and r + nl <= aend:
                                            nm = bytes(raw[r:r + nl]).decode("utf-8", "replace")
                                            if all(32 <= ord(ch) < 127 for ch in nm):
                                                pnames[u] = nm
                            elif area_box is not None and not is_snap and pid == 0x08 and 9 <= (aend - q) <= 13:
                                # ClientboundBlockUpdatePacket (0x08 across MC 1.21.5 – 26.3)
                                bval = _I64(raw, q)[0]
                                st_id, q2 = _rv(raw, q + 8)
                                if q2 == aend and 0 < st_id <= 40000:
                                    bx, by, bz = _decode_block_pos(bval)
                                    if -64 <= by <= 320:
                                        dx = bx - area_cx
                                        dz = bz - area_cz
                                        if dx * dx + dz * dz <= area_r2 and _near_tracked_player(
                                            bx, bz, positions, local_pos, pl_filter, 14.0
                                        ):
                                            s_now = tick // 20
                                            block_secs[s_now] = block_secs.get(s_now, 0) + 1
                            elif area_box is not None and not is_snap and pid in _SECTION_UPDATE_PIDS and (aend - q) >= 10:
                                # ClientboundSectionBlocksUpdatePacket (beds, doors, double chests, fast building)
                                sval = _I64(raw, q)[0]
                                cnt, _q2 = _rv(raw, q + 8)
                                if 1 <= cnt <= 256:
                                    sx, sy, sz = _decode_section_pos(sval)
                                    if -64 <= sy <= 320:
                                        dx = sx - area_cx
                                        dz = sz - area_cz
                                        if dx * dx + dz * dz <= area_sr2 and _near_tracked_player(
                                            sx, sz, positions, local_pos, pl_filter, 22.0
                                        ):
                                            s_now = tick // 20
                                            block_secs[s_now] = block_secs.get(s_now, 0) + min(cnt, 4)
                        except (struct.error, IndexError):
                            pass
                    p = aend

            _scan_slice(pos, snap_end, True)
            _scan_slice(snap_end, n, False)
        total_ticks = max(tick, int(meta.get("total_ticks") or 0))
    return {"total_ticks": total_ticks, "samples": samples, "block_secs": block_secs}


def _sample_mcpr_positions(
    mcpr_path: str,
    *,
    sample_every_ticks: int = 20,
    area_box: tuple[float, float, float] | None = None,
    pl_filter: set[str] | None = None,
) -> dict:
    """Fast 1 Hz player position (+ optional base block-placement) sampler for a ReplayMod ``.mcpr`` recording."""
    ok, _why, mcpr_meta = m2f.can_convert_mcpr(mcpr_path)
    if not ok:
        return {"total_ticks": 0, "samples": {}, "block_secs": {}}
    proto = int(mcpr_meta.get("protocol") or 770)
    spec = m2f.PROTOCOL_SPECS.get(proto)
    if not spec:
        return {"total_ticks": 0, "samples": {}, "block_secs": {}}

    login_ok = spec["login_success_pid"]
    finish_cfg = spec["finish_config_pid"]
    start_cfg = spec["start_config_pid"]
    add_pid = spec["add_entity_pid"]
    sync_pid = spec["entity_pos_sync_pid"]
    mpos_pid = spec["move_pos_pid"]
    mposrot_pid = spec["move_pos_rot_pid"]
    pinfo_pid = spec["player_info_update_pid"]
    rem_pid = spec["remove_entities_pid"]

    samples: dict[int, list[tuple[str, float, float, float]]] = {}
    block_secs: dict[int, int] = {}
    area_cx = area_box[0] if area_box else 0.0
    area_cz = area_box[1] if area_box else 0.0
    area_r2 = (area_box[2] * area_box[2]) if area_box else 0.0
    area_sr2 = ((area_box[2] + 16.0) * (area_box[2] + 16.0)) if area_box else 0.0
    pnames: dict[bytes, str] = {}
    player_eids: dict[int, str] = {}
    positions: dict[str, list[float]] = {}
    last_tick = 0
    next_sample_tick = 0

    with zipfile.ZipFile(mcpr_path, "r") as zin:
        info = zin.getinfo("recording.tmcpr")
        state = "LOGIN"
        bytes_read = 0
        next_check = 0
        with zin.open(info, "r") as rfh:
            while True:
                hdr = _read_exact(rfh, 8)
                if len(hdr) < 8:
                    break
                ts_ms, plen = _HDR(hdr)
                bytes_read += 8
                if plen < 0 or plen > 64 * 1024 * 1024:
                    break
                pkt = _read_exact(rfh, plen)
                bytes_read += len(pkt)
                if len(pkt) < plen:
                    break
                if bytes_read >= next_check:
                    prog_mod.check()
                    next_check = bytes_read + 4 * 1024 * 1024
                if plen == 0:
                    continue
                pid, q = _rv(pkt, 0)
                if state == "LOGIN":
                    if pid == login_ok:
                        state = "CONFIG"
                    continue
                if state == "CONFIG":
                    if pid == finish_cfg:
                        state = "PLAY"
                    continue
                if pid == start_cfg:
                    state = "CONFIG"
                    continue

                tick = max(0, ts_ms // 50)
                if tick > last_tick:
                    last_tick = tick
                if tick >= next_sample_tick:
                    if positions:
                        samples[tick // 20] = [(nm, p[0], p[1], p[2]) for nm, p in positions.items()]
                    next_sample_tick = tick + sample_every_ticks

                if pid == pinfo_pid and q < plen:
                    try:
                        mask = pkt[q]
                        if mask & 0x01:
                            r = q + 1
                            pcnt, r = _rv(pkt, r)
                            if 1 <= pcnt <= 64 and r + 17 <= plen:
                                u = pkt[r:r + 16]
                                r += 16
                                nl, r = _rv(pkt, r)
                                if 1 <= nl <= 32 and r + nl <= plen:
                                    nm = pkt[r:r + nl].decode("utf-8", "replace")
                                    if all(32 <= ord(ch) < 127 for ch in nm):
                                        pnames[u] = nm
                    except (IndexError, ValueError):
                        pass
                elif pid == add_pid and q + 44 <= plen:
                    try:
                        eid, q = _rv(pkt, q)
                        u = pkt[q:q + 16]
                        q += 16
                        etype, q = _rv(pkt, q)
                        x, y, z, _pb, _yb, _hyb = _ADD_XYZ(pkt, q)
                        if u in pnames:
                            nm = pnames[u]
                            player_eids[eid] = nm
                            positions[nm] = [x, y, z]
                        elif etype == 148:
                            nm = player_eids.get(eid) or f"Player_{eid}"
                            player_eids[eid] = nm
                            positions[nm] = [x, y, z]
                    except (struct.error, IndexError):
                        pass
                elif pid == sync_pid and q + 25 <= plen:
                    try:
                        eid, q = _rv(pkt, q)
                        nm = player_eids.get(eid)
                        if nm is not None:
                            x, y, z = _SYNC_XYZ(pkt, q)
                            positions[nm] = [x, y, z]
                    except (struct.error, IndexError):
                        pass
                elif pid in (mpos_pid, mposrot_pid) and q + 7 <= plen:
                    try:
                        eid, q = _rv(pkt, q)
                        nm = player_eids.get(eid)
                        if nm is not None:
                            dx, dy, dz = _MOVE_POS(pkt, q)
                            p = positions[nm]
                            p[0] += dx / 4096.0
                            p[1] += dy / 4096.0
                            p[2] += dz / 4096.0
                    except (struct.error, IndexError):
                        pass
                elif pid == rem_pid:
                    try:
                        cnt, q = _rv(pkt, q)
                        for _ in range(cnt):
                            eid, q = _rv(pkt, q)
                            player_eids.pop(eid, None)
                    except IndexError:
                        pass
                elif area_box is not None and pid == 0x08 and 9 <= (plen - q) <= 13:
                    try:
                        bval = _I64(pkt, q)[0]
                        st_id, q2 = _rv(pkt, q + 8)
                        if q2 == plen and 0 < st_id <= 40000:
                            bx, by, bz = _decode_block_pos(bval)
                            if -64 <= by <= 320:
                                dx = bx - area_cx
                                dz = bz - area_cz
                                if dx * dx + dz * dz <= area_r2 and _near_tracked_player(
                                    bx, bz, positions, None, pl_filter, 14.0
                                ):
                                    s_now = tick // 20
                                    block_secs[s_now] = block_secs.get(s_now, 0) + 1
                    except (struct.error, IndexError):
                        pass
                elif area_box is not None and pid == 0x4D and (plen - q) >= 10:
                    try:
                        sval = _I64(pkt, q)[0]
                        cnt, _q2 = _rv(pkt, q + 8)
                        if 1 <= cnt <= 256:
                            sx, sy, sz = _decode_section_pos(sval)
                            if -64 <= sy <= 320:
                                dx = sx - area_cx
                                dz = sz - area_cz
                                if dx * dx + dz * dz <= area_sr2 and _near_tracked_player(
                                    sx, sz, positions, None, pl_filter, 22.0
                                ):
                                    s_now = tick // 20
                                    block_secs[s_now] = block_secs.get(s_now, 0) + min(cnt, 4)
                    except (struct.error, IndexError):
                        pass
    total_ticks = max(last_tick, int(round((mcpr_meta.get("duration") or 0) / 50.0)))
    return {"total_ticks": total_ticks, "samples": samples, "block_secs": block_secs}


def scan_recording_area_presence(
    path: str,
    center_x: float,
    center_z: float,
    radius: float,
    *,
    players: set[str] | None = None,
    min_gap_sec: float = 10.0,
    pad_sec: float = 2.0,
    detect_blocks: bool = False,
    build_gap_sec: float = 25.0,
    build_pad_sec: float = 3.0,
) -> dict:
    """Scan a ``.zip`` (Flashback) or ``.mcpr`` (ReplayMod) recording for active windows inside an area.

    When *detect_blocks* is True, also detects every second where a player actively places blocks
    inside ``(center_x, center_z, radius)`` so the timelapse can slow down for physical building
    and speed up whenever the player is idle / walking around without building!
    """
    pl_filter = {p.lower() for p in players} if players else None
    abox = (float(center_x), float(center_z), float(radius)) if detect_blocks else None
    if path.lower().endswith(".mcpr"):
        sampled = _sample_mcpr_positions(path, area_box=abox, pl_filter=pl_filter)
    else:
        sampled = _sample_flashback_positions(path, area_box=abox, pl_filter=pl_filter)
    total_ticks = int(sampled.get("total_ticks") or 0)
    samples: dict[int, list[tuple[str, float, float, float]]] = sampled.get("samples") or {}
    block_secs: dict[int, int] = sampled.get("block_secs") or {}
    r2 = float(radius) * float(radius)

    active_secs: list[int] = []
    players_seen: set[str] = set()
    ys: list[float] = []
    closest_dist = float("inf")
    closest_pos: tuple[float, float, float, str] | None = None
    for sec in sorted(samples.keys()):
        hit = False
        for nm, x, y, z in samples[sec]:
            if pl_filter is not None and nm.lower() not in pl_filter:
                continue
            dx = x - center_x
            dz = z - center_z
            d2 = dx * dx + dz * dz
            if d2 < closest_dist * closest_dist:
                closest_dist = math.sqrt(d2)
                closest_pos = (round(x, 1), round(y, 1), round(z, 1), nm)
            if d2 <= r2:
                hit = True
                players_seen.add(nm)
                ys.append(y)
        if hit:
            active_secs.append(sec)

    # Collapse contiguous seconds into padded [start_tick, end_tick] spans, merging gaps < min_gap_sec
    spans_sec: list[list[float]] = []
    for s in active_secs:
        a = max(0.0, s - pad_sec)
        b = s + 1.0 + pad_sec
        if not spans_sec or a > spans_sec[-1][1] + min_gap_sec:
            spans_sec.append([a, b])
        else:
            spans_sec[-1][1] = max(spans_sec[-1][1], b)

    max_sec = max(1.0, total_ticks / 20.0)
    active_ranges: list[tuple[int, int]] = []
    active_total = 0.0
    for a, b in spans_sec:
        a_c = max(0.0, min(max_sec, a))
        b_c = max(a_c, min(max_sec, b))
        if b_c - a_c >= 1.5:
            active_ranges.append((int(round(a_c * 20)), int(round(b_c * 20))))
            active_total += (b_c - a_c)

    # Smooth block-placement seconds into building spans [start_tick, end_tick]
    build_spans_sec: list[list[float]] = []
    for s in sorted(block_secs.keys()):
        a = max(0.0, s - build_pad_sec)
        b = s + 1.0 + build_pad_sec
        if not build_spans_sec or a > build_spans_sec[-1][1] + build_gap_sec:
            build_spans_sec.append([a, b])
        else:
            build_spans_sec[-1][1] = max(build_spans_sec[-1][1], b)

    build_ranges: list[tuple[int, int]] = []
    build_total = 0.0
    for a, b in build_spans_sec:
        a_c = max(0.0, min(max_sec, a))
        b_c = max(a_c, min(max_sec, b))
        if b_c - a_c >= 1.5:
            build_ranges.append((int(round(a_c * 20)), int(round(b_c * 20))))
            build_total += (b_c - a_c)

    median_y = sorted(ys)[len(ys) // 2] if ys else 70.0
    return {
        "path": path,
        "total_ticks": total_ticks,
        "duration_sec": max_sec,
        "active_ranges": active_ranges,
        "active_sec": round(active_total, 1),
        "away_sec": round(max(0.0, max_sec - active_total), 1),
        "build_ranges": build_ranges,
        "build_sec": round(build_total, 1),
        "blocks_placed": int(sum(block_secs.values())),
        "players_seen": sorted(players_seen),
        "median_y": round(median_y, 1),
        "closest_dist": round(closest_dist, 1) if closest_dist < float("inf") else None,
        "closest_pos": closest_pos,
    }


def _scan_cache_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "Minecraft Server Master", "scan_cache")
    os.makedirs(d, exist_ok=True)
    return d


def _load_cached_mcpr_quick(path: str) -> list[tuple[float, float]] | None:
    import hashlib as _hl
    try:
        st = os.stat(path)
        key = _hl.sha1(f"q|{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "ignore")).hexdigest()[:20]
        cp = os.path.join(_scan_cache_dir(), f"q_{key}.json")
        if os.path.isfile(cp):
            with open(cp, "r", encoding="utf-8") as fh:
                arr = json.load(fh)
            if isinstance(arr, list):
                return [(float(p[0]), float(p[1])) for p in arr if len(p) >= 2]
    except Exception:
        pass
    return None


def _save_cached_mcpr_quick(path: str, pts: list[tuple[float, float]]) -> None:
    import hashlib as _hl
    try:
        st = os.stat(path)
        key = _hl.sha1(f"q|{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "ignore")).hexdigest()[:20]
        cp = os.path.join(_scan_cache_dir(), f"q_{key}.json")
        with open(cp, "w", encoding="utf-8") as fh:
            json.dump(pts, fh)
    except Exception:
        pass


_AREA_SCAN_MEM_CACHE: dict[tuple, dict] = {}


def _quick_sample_mcpr_positions(path: str, max_bytes: int = 1572864) -> list[tuple[float, float]]:
    """Ultra-fast (~3ms, disk-cached!) player & chunk position sampler for ReplayMod ``.mcpr`` files.

    Reads only the initial *max_bytes* of ``recording.tmcpr`` (instead of decompressing 100+ MB)
    and extracts player spawn / teleport / movement coordinates (deduplicated to 16-block cells).
    """
    cached = _load_cached_mcpr_quick(path)
    if cached is not None:
        return cached
    pts: list[tuple[float, float]] = []
    seen_cells: set[tuple[int, int]] = set()
    try:
        with zipfile.ZipFile(path, "r") as zf:
            if "recording.tmcpr" not in zf.namelist():
                return pts
            with zf.open("recording.tmcpr", "r") as fh:
                head = fh.read(max_bytes)
    except Exception:
        return pts

    raw = memoryview(head)
    n = len(raw)
    pos = 0
    in_play = False
    player_eids: set[int] = set()
    p_coords: dict[int, list[float]] = {}

    def _add(x: float, z: float) -> None:
        if -3e7 < x < 3e7 and -3e7 < z < 3e7 and (abs(x) > 0.05 or abs(z) > 0.05):
            ck = (int(x) >> 4, int(z) >> 4)
            if ck not in seen_cells:
                seen_cells.add(ck)
                pts.append((round(x, 1), round(z, 1)))

    while pos + 8 <= n:
        _ts, plen = struct.unpack_from(">II", raw, pos)
        pos += 8
        if plen <= 0 or pos + plen > n:
            break
        p_end = pos + plen
        pid, p = _rv(raw, pos)
        if not in_play:
            # Login (play) is 0x2B in 1.21.2-1.21.5, 0x2C in 1.21.6+, 0x29 in 1.20.x
            if pid in (0x2B, 0x2C, 0x29) and plen > 16:
                in_play = True
        else:
            if pid == 0x01 and p + 1 + 16 + 24 <= p_end:  # AddEntity
                eid, p2 = _rv(raw, p)
                p2 += 16  # uuid
                etype, p2 = _rv(raw, p2)
                if p2 + 24 <= p_end:
                    x, _y, z = struct.unpack_from(">ddd", raw, p2)
                    # Player entity type id is typically 128..155 across 1.20-1.21.5; accept all valid spawns near player
                    if 100 <= etype <= 180 or not pts:
                        player_eids.add(eid)
                        p_coords[eid] = [x, z]
                        _add(x, z)
            elif pid in (0x41, 0x42, 0x40) and p + 25 <= p_end:  # PlayerPosition / SynchronizePlayerPosition
                _tid, p2 = _rv(raw, p)
                if p2 + 24 <= p_end:
                    x, _y, z = struct.unpack_from(">ddd", raw, p2)
                    _add(x, z)
            elif pid in (0x1F, 0x70, 0x76) and p + 25 <= p_end:  # TeleportEntity / EntityPositionSync
                eid, p2 = _rv(raw, p)
                if eid in player_eids and p2 + 24 <= p_end:
                    x, _y, z = struct.unpack_from(">ddd", raw, p2)
                    p_coords[eid] = [x, z]
                    _add(x, z)
            elif pid in (0x2E, 0x2F, 0x30) and p + 7 <= p_end:  # MoveEntityPos / PosRot
                eid, p2 = _rv(raw, p)
                if eid in player_eids and p2 + 6 <= p_end:
                    dx_s, _dy_s, dz_s = struct.unpack_from(">hhh", raw, p2)
                    c = p_coords[eid]
                    c[0] += dx_s / 4096.0
                    c[1] += dz_s / 4096.0
                    _add(c[0], c[1])
        pos = p_end
    _save_cached_mcpr_quick(path, pts)
    return pts


def _load_cached_mcpr_full_cells(path: str) -> list[tuple[float, float]] | None:
    import hashlib as _hl
    try:
        st = os.stat(path)
        key = _hl.sha1(f"f2|{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "ignore")).hexdigest()[:20]
        cp = os.path.join(_scan_cache_dir(), f"f_{key}.json")
        if os.path.isfile(cp):
            with open(cp, "r", encoding="utf-8") as fh:
                arr = json.load(fh)
            if isinstance(arr, list):
                return [(float(p[0]), float(p[1])) for p in arr if len(p) >= 2]
    except Exception:
        pass
    return None


def _save_cached_mcpr_full_cells(path: str, pts: list[tuple[float, float]]) -> None:
    import hashlib as _hl
    try:
        st = os.stat(path)
        key = _hl.sha1(f"f2|{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "ignore")).hexdigest()[:20]
        cp = os.path.join(_scan_cache_dir(), f"f_{key}.json")
        with open(cp, "w", encoding="utf-8") as fh:
            json.dump(pts, fh)
    except Exception:
        pass


def _full_sample_mcpr_cells_cached(path: str) -> list[tuple[float, float]]:
    """Disk-cached full-recording 24-block waypoint cells for a ``.mcpr`` file.

    Catches players who spawned elsewhere (e.g. an outpost 160b away) and walked to the build
    later in the session — runs once per file and takes ~1ms forever after!
    """
    cached = _load_cached_mcpr_full_cells(path)
    if cached is not None:
        return cached
    pts: list[tuple[float, float]] = []
    seen: set[tuple[int, int]] = set()
    try:
        sampled = _sample_mcpr_positions(path, sample_every_sec=4)
        for _sec, plist in (sampled.get("samples") or {}).items():
            for _nm, x, _y, z in plist:
                ck = (int(x) // 24, int(z) // 24)
                if ck not in seen:
                    seen.add(ck)
                    pts.append((round(x, 1), round(z, 1)))
    except Exception:
        pts = _quick_sample_mcpr_positions(path)
    _save_cached_mcpr_full_cells(path, pts)
    return pts


def quick_check_recording_at_base(
    path: str,
    center_x: float,
    center_z: float,
    radius: float,
    *,
    players: set[str] | None = None,
    deep_mcpr_nearby_dist: float = 750.0,
) -> dict:
    """Fast check whether *path* contains player presence within *radius* of ``(center_x, center_z)``.

    For Flashback ``.zip`` files, reads only each chunk's initial snapshot (``create_local_player``
    and spawned player positions); for ``.mcpr``, samples the initial 1.5 MB (~3ms) and, if the
    player started within *deep_mcpr_nearby_dist* blocks (or cached), checks full-session waypoints
    so walking to a base mid-session is NEVER missed!
    """
    r2 = float(radius) * float(radius)
    pl_filter = {p.lower() for p in players} if players else None
    closest_d2 = float("inf")
    hits = 0

    if path.lower().endswith(".mcpr"):
        # If full-session cells are already cached on disk, use them immediately (~1ms)!
        pts = _load_cached_mcpr_full_cells(path)
        if pts is None:
            pts = _quick_sample_mcpr_positions(path)
            near_d2 = min(((px - center_x) ** 2 + (pz - center_z) ** 2 for px, pz in pts), default=float("inf"))
            # If not already inside radius, but player started nearby (e.g. nearby outpost/spawn),
            # run the cached full-file waypoint scan so mid-session visits are caught!
            if near_d2 > r2 and (near_d2 <= (float(radius) + deep_mcpr_nearby_dist) ** 2 or not pts):
                pts = _full_sample_mcpr_cells_cached(path)
        for px, pz in pts:
            d2 = (px - center_x) ** 2 + (pz - center_z) ** 2
            if d2 < closest_d2:
                closest_d2 = d2
            if d2 <= r2:
                hits += 1
        return {
            "at_base": hits > 0,
            "active_sec": float(hits * 30.0) if hits > 0 else 0.0,
            "min_dist": round(math.sqrt(closest_d2), 1) if closest_d2 < float("inf") else None,
            "hits": hits,
        }

    try:
        with zipfile.ZipFile(path, "r") as zf:
            if "metadata.json" not in zf.namelist():
                return {"at_base": False, "active_sec": 0.0, "min_dist": None, "hits": 0}
            meta = json.loads(zf.read("metadata.json"))
            total_ticks = int(meta.get("total_ticks") or 0)
            if total_ticks <= 20:
                return {"at_base": False, "active_sec": 0.0, "min_dist": None, "hits": 0}
            local_name = str(meta.get("mcsm_source_player") or (meta.get("arcade") or {}).get("name") or "")
            if not local_name and "arcade_replay_meta.json" in zf.namelist():
                try:
                    local_name = str(json.loads(zf.read("arcade_replay_meta.json")).get("name") or "")
                except Exception:
                    pass
            if not local_name:
                m_dir = re.search(r"Recordings for_\s*([A-Za-z0-9_]+)", os.path.basename(os.path.dirname(path)))
                if m_dir:
                    local_name = m_dir.group(1)
            # If the zip's metadata doesn't embed the recorded player's username (e.g. ServerReplay
            # files stored under players/<uuid>/), treat local_ok=True since callers already filter by player.
            local_ok = (pl_filter is None) or (not local_name) or (local_name.lower() in pl_filter)

            chunks_dict = meta.get("chunks") or {}
            cnames = list(chunks_dict.keys()) or sorted(
                [n for n in zf.namelist() if re.fullmatch(r"c\d+\.flashback", n)],
                key=lambda n: int(n[1:-len(".flashback")]),
            )
            # Sample every chunk's snapshot + start of body (create_local_player sits in body on c0 and in snapshot on c1+)
            for cname in cnames:
                prog_mod.check()
                if cname not in zf.namelist():
                    continue
                with zf.open(cname, "r") as fh:
                    head = fh.read(327680)
                raw = memoryview(head)
                n = len(raw)
                if n < 12:
                    continue
                pos = 4
                n_act, pos = _rv(raw, pos)
                pal: list[str] = []
                for _ in range(n_act):
                    slen, pos = _rv(raw, pos)
                    if pos + slen > n:
                        break
                    pal.append(bytes(raw[pos:pos + slen]).decode("utf-8", "replace"))
                    pos += slen
                if pos + 4 > n:
                    continue
                snap_len = _U32(raw, pos)[0]
                snap_start = pos + 4
                snap_end = snap_start + snap_len
                if snap_end > n:
                    # Large snapshot (rare) — read full chunk header + 64KB of body
                    try:
                        with zf.open(cname, "r") as fh:
                            head = fh.read(snap_end + 65536)
                        raw = memoryview(head)
                        n = len(raw)
                    except Exception:
                        continue
                act_local = pal.index("flashback:action/create_local_player") if "flashback:action/create_local_player" in pal else -1
                act_move = pal.index("flashback:action/move_entities") if "flashback:action/move_entities" in pal else -1
                chunk_hit = False
                for reg_start, reg_end in ((snap_start, min(n, snap_end)), (snap_end, min(n, snap_end + 98304))):
                    p = reg_start
                    while p + 5 <= reg_end:
                        aid, p = _rv(raw, p)
                        if p + 4 > reg_end:
                            break
                        alen = _U32(raw, p)[0]
                        p += 4
                        aend = p + alen
                        if aend > reg_end:
                            break
                        if aid == act_local and alen >= 40 and local_ok:
                            try:
                                x, _y, z = _SYNC_XYZ(raw, p + 16)
                                d2 = (x - center_x) ** 2 + (z - center_z) ** 2
                                if d2 < closest_d2:
                                    closest_d2 = d2
                                if d2 <= r2:
                                    chunk_hit = True
                            except (struct.error, IndexError):
                                pass
                        elif aid == act_move and pl_filter is None:
                            try:
                                q = p
                                lvl_cnt, q = _rv(raw, q)
                                for _ in range(lvl_cnt):
                                    lslen, q = _rv(raw, q)
                                    q += lslen
                                    ecnt, q = _rv(raw, q)
                                    for _ in range(ecnt):
                                        _eid, q = _rv(raw, q)
                                        x, _y, z, *_rest = _FB_MOVE(raw, q)
                                        q += 37
                                        d2 = (x - center_x) ** 2 + (z - center_z) ** 2
                                        if d2 < closest_d2:
                                            closest_d2 = d2
                                        if d2 <= r2:
                                            chunk_hit = True
                            except (struct.error, IndexError):
                                pass
                        p = aend
                if chunk_hit:
                    hits += 1
    except Exception:
        pass
    return {
        "at_base": hits > 0,
        "active_sec": hits * 300.0,
        "min_dist": round(math.sqrt(closest_d2), 1) if closest_d2 < float("inf") else None,
        "hits": hits,
    }


def detect_busy_build_spots(
    paths: list[str],
    *,
    cell_size: float = 48.0,
    top_n: int = 8,
) -> list[dict]:
    """Quickly scan recordings to find the top clustered base/building areas (X, Y, Z + minutes spent)."""
    cells: dict[tuple[int, int], dict] = {}
    for idx, p in enumerate(paths):
        prog_mod.report(idx, max(1, len(paths)), f"Scanning build spots ({idx + 1}/{len(paths)}): {os.path.basename(p)}…")
        try:
            sampled = _sample_mcpr_positions(p) if p.lower().endswith(".mcpr") else _sample_flashback_positions(p)
        except Exception:
            continue
        for _sec, pts in (sampled.get("samples") or {}).items():
            for nm, x, y, z in pts:
                cx = int(math.floor(x / cell_size))
                cz = int(math.floor(z / cell_size))
                c = cells.get((cx, cz))
                if c is None:
                    c = {"cnt": 0, "sx": 0.0, "sy": 0.0, "sz": 0.0, "players": set(), "files": set()}
                    cells[(cx, cz)] = c
                c["cnt"] += 1
                c["sx"] += x
                c["sy"] += y
                c["sz"] += z
                c["players"].add(nm)
                c["files"].add(os.path.basename(p))
    ranked = sorted(cells.values(), key=lambda c: c["cnt"], reverse=True)[:top_n]
    out = []
    for c in ranked:
        n = max(1, c["cnt"])
        out.append({
            "x": round(c["sx"] / n, 1),
            "y": round(c["sy"] / n, 1),
            "z": round(c["sz"] / n, 1),
            "minutes": round(n / 60.0, 1),
            "players": sorted(c["players"]),
            "files_count": len(c["files"]),
        })
    return out


def build_multi_recording_area_timelapse(
    source_paths: list[str],
    flashback_dir: str,
    center_x: float,
    center_y: float,
    center_z: float,
    radius: float,
    *,
    display_name: str = "",
    target_speed: float = 15.0,
    target_output_sec: float | None = None,
    players: set[str] | None = None,
    min_gap_sec: float = 10.0,
    cam_height: float = 28.0,
    cam_dist: float = 34.0,
    cam_mode: str = "fixed",   # "fixed", "pan", or "none"
    cam_azimuth_deg: float = 45.0,
    pan_arc_deg: float = 35.0,
    exact_cam: tuple[float, float, float, float, float] | None = None,
    adaptive_build_speed: bool = False,
    build_speed: float = 4.0,
    idle_speed: float = 30.0,
    away_mode: str = "fast_forward",   # "fast_forward" (no cuts, best for music), "none" (no cuts), or "cut"
    soft_ramp: bool = True,
    progress_range: tuple[int, int] = (0, 1000),
    progress_prefix: str = "",
    say: Callable[[str], None] = print,
) -> dict:
    """Build ONE unified Smart Building / Area Timelapse Flashback replay across 1+ recordings.

    1. Scans every recording for active player presence within ``radius`` blocks of ``(center_x, center_z)``.
    2. Drops recordings with 0 active building time; merges active recordings into one seamless
       multi-chunk Flashback replay via :func:`mcpr_to_flashback.merge_replays_to_flashback`.
    3. Writes MCSM's **True Cut List** (``cuts``) covering every away break (so playback auto-skips
       all breaks and Smart Multi-Segment Export never wastes GPU time rendering empty footage!).
    4. Stores ``pending_area_timelapse`` in the MCSM sidecar so ``mcsm-link`` automatically inserts
       exact Timelapse spans + overhead camera framing the instant you open the replay in Flashback!
    """
    if not source_paths:
        raise ValueError("Select at least one recording (.zip or .mcpr).")

    p_lo, p_hi = int(progress_range[0]), max(int(progress_range[0]) + 10, int(progress_range[1]))
    p_span = p_hi - p_lo
    pfx = f"{progress_prefix} · " if progress_prefix else ""

    def _rep_overall(frac: float, msg: str) -> None:
        val = p_lo + int(round(max(0.0, min(1.0, float(frac))) * p_span))
        prog_mod.report(val, 1000, f"{pfx}{msg}")

    # Phase 1/3 (0% -> 35%): Parallel cached scan of all candidate recordings!
    from concurrent.futures import ThreadPoolExecutor, as_completed

    n_src_all = max(1, len(source_paths))
    pl_key = tuple(sorted(p.lower() for p in players)) if players else None

    def _scan_one_cached(idx_s: int, p_s: str) -> tuple[int, dict, bool]:
        prog_mod.check()
        try:
            st = os.stat(p_s)
            ck = (os.path.abspath(p_s), st.st_size, int(st.st_mtime),
                  round(center_x, 1), round(center_z, 1), round(radius, 1),
                  round(min_gap_sec, 1), bool(adaptive_build_speed), pl_key)
        except OSError:
            ck = None
        if ck is not None and ck in _AREA_SCAN_MEM_CACHE:
            return idx_s, _AREA_SCAN_MEM_CACHE[ck], True
        info_s = scan_recording_area_presence(
            p_s, center_x, center_z, radius,
            players=players, min_gap_sec=min_gap_sec,
            detect_blocks=bool(adaptive_build_speed),
        )
        if ck is not None:
            if len(_AREA_SCAN_MEM_CACHE) > 256:
                _AREA_SCAN_MEM_CACHE.clear()
            _AREA_SCAN_MEM_CACHE[ck] = info_s
        return idx_s, info_s, False

    _rep_overall(0.01, f"Phase 1/3 · Scanning {len(source_paths)} recording(s) across CPU cores…")
    scanned_by_idx: dict[int, dict] = {}
    done_scan = 0
    max_w = max(1, min(4, len(source_paths)))
    with ThreadPoolExecutor(max_workers=max_w) as ex:
        futs = [ex.submit(_scan_one_cached, idx, p) for idx, p in enumerate(source_paths)]
        for fut in as_completed(futs):
            prog_mod.check()
            idx, info, was_c = fut.result()
            scanned_by_idx[idx] = info
            done_scan += 1
            ctag = " (cached)" if was_c else ""
            _rep_overall(
                0.35 * (done_scan / float(n_src_all)),
                f"Phase 1/3 · Scanned ({done_scan}/{len(source_paths)}){ctag}: {os.path.basename(source_paths[idx])}…",
            )

    scans: list[dict] = []
    all_scanned: list[dict] = []
    for idx in range(len(source_paths)):
        info = scanned_by_idx[idx]
        p = source_paths[idx]
        all_scanned.append(info)
        blk_txt = f", {info['blocks_placed']} blocks placed ({info['build_sec'] / 60:.1f}m building)" if adaptive_build_speed else ""
        say(f"  [{idx + 1}/{len(source_paths)}] {os.path.basename(p)}: "
            f"{info['active_sec'] / 60:.1f}m active ({len(info['active_ranges'])} window(s)), "
            f"{info['away_sec'] / 60:.1f}m away{blk_txt}")
        if info["active_ranges"]:
            scans.append(info)

    if not scans:
        empty_cnt = sum(1 for x in all_scanned if int(x.get("total_ticks") or 0) <= 20)
        best = min(
            (x for x in all_scanned if x.get("closest_dist") is not None),
            key=lambda x: x["closest_dist"],
            default=None,
        )
        hint_parts = []
        if empty_cnt:
            hint_parts.append(f"{empty_cnt} of the selected file(s) are empty 1-tick recordings.")
        if best and best.get("closest_pos"):
            bx, by, bz, bnm = best["closest_pos"]
            hint_parts.append(
                f"Closest {bnm} came was ({bx:.0f}, {by:.0f}, {bz:.0f}) — {best['closest_dist']:.0f} blocks away "
                f"(try raising Radius to {int(math.ceil(best['closest_dist'] / 10.0) * 10 + 15)} or click '🎯 Find At Base')."
            )
        else:
            hint_parts.append("Try clicking '🎯 Find At Base' to automatically pick recordings where the player was at this base!")
        raise ValueError(
            f"No player was found within {radius:.0f} blocks of ({center_x:.0f}, {center_z:.0f}) "
            f"in any of the {len(source_paths)} selected recording(s).\n\n" + " ".join(hint_parts)
        )

    active_paths = [s["path"] for s in scans]
    total_active_sec = sum(s["active_sec"] for s in scans)
    rdir = os.path.join(flashback_dir, "replays")
    os.makedirs(rdir, exist_ok=True)
    base_title = (display_name or f"Area Timelapse ({int(round(center_x))}, {int(round(center_z))})").strip()
    safe_stem = re.sub(r'[<>:"/\\|?*]+', "_", base_title)[:90].strip() or "Area_Timelapse"
    dst_zip = os.path.join(rdir, f"{safe_stem} (mcsm area).zip")
    n = 2
    while os.path.exists(dst_zip):
        dst_zip = os.path.join(rdir, f"{safe_stem} (mcsm area {n}).zip")
        n += 1

    # Trim each .mcpr conversion right after its last active tick (+6s pad) — 3x-5x faster & smaller replays!
    trim_end_secs: list[float | None] = []
    for s in scans:
        if s["path"].lower().endswith(".mcpr") and s.get("active_ranges"):
            last_t = max(b_t for _a_t, b_t in s["active_ranges"])
            trim_end_secs.append(round(last_t / 20.0 + 6.0, 1))
        else:
            trim_end_secs.append(None)

    _rep_overall(0.36, f"Phase 2/3 · Converting & merging {len(active_paths)} active recording(s)…")
    mres = m2f.merge_replays_to_flashback(
        active_paths, dst_zip,
        display_name=base_title,
        add_seam_markers=True,
        register_copy=True,
        max_end_secs=trim_end_secs,
        status_cb=lambda f, m: _rep_overall(0.36 + 0.56 * f, f"Phase 2/3 · {m}"),
    )
    _rep_overall(0.93, "Phase 3/3 · Computing smooth timelapse spans & camera lock…")
    uid = mres["uuid"]
    total_ticks = int(mres["total_ticks"])
    part_offsets = mres.get("part_start_ticks") or [0]

    # Map every active window (and block-placement building windows) into the unified timeline
    unified_active: list[tuple[int, int]] = []
    unified_build: list[tuple[int, int]] = []
    total_blocks_placed = 0
    for idx, sc in enumerate(scans):
        off = int(part_offsets[idx]) if idx < len(part_offsets) else 0
        total_blocks_placed += int(sc.get("blocks_placed") or 0)
        for a, b in sc["active_ranges"]:
            ua = max(0, min(total_ticks, off + a))
            ub = max(ua, min(total_ticks, off + b))
            if ub - ua >= 20:
                if unified_active and ua <= unified_active[-1][1] + int(min_gap_sec * 20):
                    unified_active[-1] = (unified_active[-1][0], max(unified_active[-1][1], ub))
                else:
                    unified_active.append((ua, ub))
        for a, b in sc.get("build_ranges") or []:
            ua = max(0, min(total_ticks, off + a))
            ub = max(ua, min(total_ticks, off + b))
            if ub - ua >= 20:
                if unified_build and ua <= unified_build[-1][1] + 600:  # merge <= 30s chest/inventory pauses
                    unified_build[-1] = (unified_build[-1][0], max(unified_build[-1][1], ub))
                else:
                    unified_build.append((ua, ub))

    amode = str(away_mode or "fast_forward").strip().lower()
    if amode not in ("fast_forward", "none", "cut"):
        amode = "fast_forward"

    # Find every away-from-base gap outside unified_active
    away_gaps: list[tuple[int, int]] = []
    cursor = 0
    for ua, ub in unified_active:
        if ua - cursor >= 20:
            away_gaps.append((cursor, ua))
        cursor = max(cursor, ub)
    if total_ticks - cursor >= 20:
        away_gaps.append((cursor, total_ticks))

    # Only write True Cut List when away_mode == "cut"; otherwise keep 0 cuts for continuous music!
    cuts_list: list[dict] = []
    if amode == "cut":
        for gi, (ga, gb) in enumerate(away_gaps):
            cuts_list.append({
                "id": uuid_mod.uuid4().hex[:8],
                "start_tick": ga,
                "end_tick": gb,
                "enabled": True,
                "label": "Away tail" if (gi == len(away_gaps) - 1 and gb >= total_ticks - 20) else "Away break",
            })

    # Compute exact timelapse output seconds for each active window
    if target_output_sec and target_output_sec >= 2.0 and total_active_sec > 0.1:
        eff_speed = max(1.0, total_active_sec / float(target_output_sec))
    else:
        eff_speed = max(1.0, float(target_speed or 15.0))

    tl_spans: list[dict] = []
    markers: list[dict] = []
    est_final_sec = 0.0
    build_raw_sec = 0.0
    idle_raw_sec = 0.0
    away_out_sec = 0.0
    b_spd = max(1.0, float(build_speed or 4.0))
    i_spd = max(b_spd, float(idle_speed or 30.0))

    # Assemble chronological sequence of (start_tick, end_tick, kind) where kind in {"away", "build", "idle", "active"}
    timeline_segs: list[tuple[int, int, str]] = []
    if amode in ("fast_forward", "none"):
        for ga, gb in away_gaps:
            timeline_segs.append((ga, gb, "away"))
    for ua, ub in unified_active:
        if adaptive_build_speed:
            in_builds: list[tuple[int, int]] = []
            for ba, bb in unified_build:
                ca = max(ua, ba)
                cb = min(ub, bb)
                if cb - ca >= 240:  # ignore tiny < 12s stray placements so timeline stays clean & fast!
                    if in_builds and ca - in_builds[-1][1] <= 600:  # absorb <= 30s chest/hotbar pauses
                        in_builds[-1] = (in_builds[-1][0], max(in_builds[-1][1], cb))
                    else:
                        in_builds.append((ca, cb))
            pos_t = ua
            sub_segs: list[tuple[int, int, str]] = []
            for ba, bb in in_builds:
                if ba - pos_t >= 600:  # only speed up idle stretches >= 30s!
                    sub_segs.append((pos_t, ba, "idle"))
                else:
                    ba = pos_t
                sub_segs.append((ba, bb, "build"))
                pos_t = bb
            if ub - pos_t >= 600:
                sub_segs.append((pos_t, ub, "idle"))
            elif sub_segs:
                sub_segs[-1] = (sub_segs[-1][0], ub, sub_segs[-1][2])
            else:
                sub_segs.append((ua, ub, "idle"))
            timeline_segs.extend(sub_segs)
        else:
            timeline_segs.append((ua, ub, "active"))

    timeline_segs.sort(key=lambda s: s[0])

    # Coalesce adjacent identical kinds AND enforce a clean performance cap (<= 36 spans max per replay!)
    def _coalesce_segs(segs: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
        out: list[tuple[int, int, str]] = []
        for a, b, k in segs:
            if out and out[-1][2] == k and a - out[-1][1] <= 40:
                out[-1] = (out[-1][0], max(out[-1][1], b), k)
            else:
                out.append((a, b, k))
        return out

    timeline_segs = _coalesce_segs(timeline_segs)
    while len(timeline_segs) > 36:
        # Absorb the shortest segment that touches a neighbor (<= 40t gap) so Flashback stays
        # silky smooth without ever bridging across a true cut gap!
        touching = [
            i for i in range(len(timeline_segs))
            if (i > 0 and timeline_segs[i][0] - timeline_segs[i - 1][1] <= 40)
            or (i + 1 < len(timeline_segs) and timeline_segs[i + 1][0] - timeline_segs[i][1] <= 40)
        ]
        if not touching:
            break
        best_i = min(touching, key=lambda i: timeline_segs[i][1] - timeline_segs[i][0])
        sa_m, sb_m, _km = timeline_segs[best_i]
        left_ok = best_i > 0 and (sa_m - timeline_segs[best_i - 1][1] <= 40)
        right_ok = (best_i + 1 < len(timeline_segs)) and (timeline_segs[best_i + 1][0] - sb_m <= 40)
        left_len = (timeline_segs[best_i - 1][1] - timeline_segs[best_i - 1][0]) if left_ok else -1
        right_len = (timeline_segs[best_i + 1][1] - timeline_segs[best_i + 1][0]) if right_ok else -1
        if left_ok and left_len >= right_len:
            pa, pb, pk = timeline_segs[best_i - 1]
            timeline_segs[best_i - 1] = (pa, max(pb, sb_m), pk)
            timeline_segs.pop(best_i)
        elif right_ok:
            na, nb, nk = timeline_segs[best_i + 1]
            timeline_segs[best_i + 1] = (min(sa_m, na), nb, nk)
            timeline_segs.pop(best_i)
        else:
            break
        timeline_segs = _coalesce_segs(timeline_segs)

    # Keep ONLY 1 clean session marker per merged recording part (NEVER hundreds of micro-span dots!)
    for pi, sc in enumerate(scans, 1):
        off = int(part_offsets[pi - 1]) if (pi - 1) < len(part_offsets) else 0
        markers.append({
            "id": uuid_mod.uuid4().hex[:8],
            "tick": off,
            "title": f"Part {pi}: {os.path.basename(sc['path'])[:48]}",
            "category": "Build",
            "colour": "#38BDF8",
            "note": f"Active {sc['active_sec'] / 60:.1f}m at ({center_x:.0f}, {center_z:.0f}) r={radius:.0f}",
        })

    prev_end = -10
    for sa, sb, kind in timeline_segs:
        # 2-tick safety gap between adjacent Flashback timelapse spans so they never overlap!
        sa_g = max(sa, prev_end + 2)
        if sb - sa_g < 20:
            continue
        seg_sec = (sb - sa_g) / 20.0

        if kind == "away":
            if amode == "fast_forward":
                out_sec = round(max(1.0, min(2.0, seg_sec / 180.0)), 2)
            else:
                spd = i_spd if adaptive_build_speed else eff_speed
                out_sec = max(1.0, round(seg_sec / spd, 2))
            away_out_sec += out_sec
            est_final_sec += out_sec
            tl_spans.append({
                "start_tick": sa_g,
                "end_tick": sb,
                "output_sec": out_sec,
                "soft_sec": 0.0,
            })
            prev_end = sb
            continue

        if kind == "build":
            build_raw_sec += seg_sec
            if b_spd <= 1.05:
                est_final_sec += seg_sec
                prev_end = sb
                continue
            out_sec = max(1.0, round(seg_sec / b_spd, 2))
            est_final_sec += out_sec
            soft_s = round(min(0.8, out_sec * 0.25), 2) if (soft_ramp and out_sec >= 3.5) else 0.0
            tl_spans.append({"start_tick": sa_g, "end_tick": sb, "output_sec": out_sec, "soft_sec": soft_s})
            prev_end = sb
        elif kind == "idle":
            idle_raw_sec += seg_sec
            out_sec = max(1.0, round(seg_sec / i_spd, 2))
            est_final_sec += out_sec
            soft_s = round(min(0.8, out_sec * 0.25), 2) if (soft_ramp and out_sec >= 3.5) else 0.0
            tl_spans.append({"start_tick": sa_g, "end_tick": sb, "output_sec": out_sec, "soft_sec": soft_s})
            prev_end = sb
        else:  # "active" (non-adaptive)
            out_sec = max(1.0, round(seg_sec / eff_speed, 2))
            est_final_sec += out_sec
            tl_spans.append({
                "start_tick": sa_g,
                "end_tick": sb,
                "output_sec": out_sec,
                "soft_sec": 1.2 if (soft_ramp and out_sec >= 5.0) else 0.0,
            })
            prev_end = sb

    if not tl_spans and unified_active:
        tl_spans.append({
            "start_tick": unified_active[0][0],
            "end_tick": min(unified_active[0][0] + 5, unified_active[-1][1]),
            "output_sec": 1.0,
            "soft_sec": 0.0,
        })
    if adaptive_build_speed:
        eff_speed = round(max(1.0, total_active_sec / max(1.0, est_final_sec)), 1)

    # Write MCSM sidecar with True Cut List + auto-applied Timelapse & Camera plan!
    doc = fbpanel.read_panel(flashback_dir, uid)
    doc["replay"] = uid
    doc["name"] = base_title
    doc["file"] = os.path.basename(dst_zip)
    doc["copy"] = True
    doc["cuts"] = cuts_list
    doc["markers"] = markers
    doc["note"] = (
        f"Smart Area Timelapse @ ({center_x:.0f}, {center_y:.0f}, {center_z:.0f}) r={radius:.0f} | "
        f"{len(active_paths)} rec(s), {len(tl_spans)} active window(s), {len(cuts_list)} break(s) auto-cut | "
        f"~{est_final_sec:.0f}s final @ {eff_speed:.1f}x"
    )
    pending_cam: dict = {
        "center_x": round(float(center_x), 2),
        "center_y": round(float(center_y), 2),
        "center_z": round(float(center_z), 2),
        "radius": round(float(radius), 1),
        "cam_height": round(float(cam_height), 1),
        "cam_dist": round(float(cam_dist), 1),
        "cam_azimuth_deg": round(float(cam_azimuth_deg) % 360.0, 2),
        "pan_arc_deg": round(float(pan_arc_deg), 2),
        "cam_mode": cam_mode,
        "use_exact_cam": bool(exact_cam is not None),
        "spans": tl_spans,
    }
    if exact_cam is not None and len(exact_cam) >= 5:
        pending_cam["cam_x"] = round(float(exact_cam[0]), 3)
        pending_cam["cam_y"] = round(float(exact_cam[1]), 3)
        pending_cam["cam_z"] = round(float(exact_cam[2]), 3)
        pending_cam["cam_yaw"] = round(float(exact_cam[3]), 2)
        pending_cam["cam_pitch"] = round(float(exact_cam[4]), 2)
    doc["pending_area_timelapse"] = pending_cam
    fbpanel.save_panel(flashback_dir, uid, doc)
    _rep_overall(1.0, f"Built Smart Area Timelapse: {os.path.basename(dst_zip)}")

    return {
        "file": dst_zip,
        "uuid": uid,
        "name": base_title,
        "recordings_used": len(active_paths),
        "recordings_skipped": len(source_paths) - len(active_paths),
        "active_windows": len(tl_spans),
        "breaks_cut": len(cuts_list),
        "away_mode": amode,
        "away_out_sec": round(away_out_sec, 1),
        "active_sec": round(total_active_sec, 1),
        "build_sec": round(build_raw_sec, 1),
        "idle_sec": round(idle_raw_sec, 1),
        "blocks_placed": total_blocks_placed,
        "adaptive_build_speed": bool(adaptive_build_speed),
        "build_speed": b_spd,
        "idle_speed": i_spd,
        "est_output_sec": round(est_final_sec, 1),
        "effective_speed": round(eff_speed, 1),
        "total_ticks": total_ticks,
    }
