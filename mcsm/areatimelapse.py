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
_HDR = struct.Struct(">ii").unpack
_ADD_XYZ = struct.Struct(">dddbbb").unpack_from
_SYNC_XYZ = struct.Struct(">ddd").unpack_from
_MOVE_POS = struct.Struct(">hhh").unpack_from
_FB_MOVE = struct.Struct(">dddfff?").unpack_from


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
) -> dict:
    """Fast 1 Hz player position sampler for a Flashback ``.zip`` replay.

    Returns ``{"total_ticks": int, "samples": {sec: [(player_name, x, y, z), ...]}}``.
    """
    samples: dict[int, list[tuple[str, float, float, float]]] = {}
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
        local_name = str(meta.get("mcsm_source_player") or "LocalPlayer")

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
                            elif pid in (0x3E, 0x3F, 0x40, 0x44) and q + 20 <= aend:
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
                        except (struct.error, IndexError):
                            pass
                    p = aend

            _scan_slice(pos, snap_end, True)
            _scan_slice(snap_end, n, False)
        total_ticks = max(tick, int(meta.get("total_ticks") or 0))
    return {"total_ticks": total_ticks, "samples": samples}


def _sample_mcpr_positions(
    mcpr_path: str,
    *,
    sample_every_ticks: int = 20,
) -> dict:
    """Fast 1 Hz player position sampler for a ReplayMod ``.mcpr`` recording."""
    ok, _why, mcpr_meta = m2f.can_convert_mcpr(mcpr_path)
    if not ok:
        return {"total_ticks": 0, "samples": {}}
    proto = int(mcpr_meta.get("protocol") or 770)
    spec = m2f.PROTOCOL_SPECS.get(proto)
    if not spec:
        return {"total_ticks": 0, "samples": {}}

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
    total_ticks = max(last_tick, int(round((mcpr_meta.get("duration") or 0) / 50.0)))
    return {"total_ticks": total_ticks, "samples": samples}


def scan_recording_area_presence(
    path: str,
    center_x: float,
    center_z: float,
    radius: float,
    *,
    players: set[str] | None = None,
    min_gap_sec: float = 10.0,
    pad_sec: float = 2.0,
) -> dict:
    """Scan a ``.zip`` (Flashback) or ``.mcpr`` (ReplayMod) recording for active windows inside an area."""
    if path.lower().endswith(".mcpr"):
        sampled = _sample_mcpr_positions(path)
    else:
        sampled = _sample_flashback_positions(path)
    total_ticks = int(sampled.get("total_ticks") or 0)
    samples: dict[int, list[tuple[str, float, float, float]]] = sampled.get("samples") or {}
    r2 = float(radius) * float(radius)
    pl_filter = {p.lower() for p in players} if players else None

    active_secs: list[int] = []
    players_seen: set[str] = set()
    ys: list[float] = []
    for sec in sorted(samples.keys()):
        hit = False
        for nm, x, y, z in samples[sec]:
            if pl_filter is not None and nm.lower() not in pl_filter:
                continue
            dx = x - center_x
            dz = z - center_z
            if dx * dx + dz * dz <= r2:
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

    median_y = sorted(ys)[len(ys) // 2] if ys else 70.0
    return {
        "path": path,
        "total_ticks": total_ticks,
        "duration_sec": max_sec,
        "active_ranges": active_ranges,
        "active_sec": round(active_total, 1),
        "away_sec": round(max(0.0, max_sec - active_total), 1),
        "players_seen": sorted(players_seen),
        "median_y": round(median_y, 1),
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
    soft_ramp: bool = True,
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

    scans: list[dict] = []
    for idx, p in enumerate(source_paths):
        prog_mod.report(idx, max(1, len(source_paths) + 2),
                        f"Scanning area presence ({idx + 1}/{len(source_paths)}): {os.path.basename(p)}…")
        info = scan_recording_area_presence(
            p, center_x, center_z, radius,
            players=players, min_gap_sec=min_gap_sec,
        )
        say(f"  [{idx + 1}/{len(source_paths)}] {os.path.basename(p)}: "
            f"{info['active_sec'] / 60:.1f}m active ({len(info['active_ranges'])} window(s)), "
            f"{info['away_sec'] / 60:.1f}m away")
        if info["active_ranges"]:
            scans.append(info)

    if not scans:
        raise ValueError(
            f"No player was found within {radius:.0f} blocks of ({center_x:.0f}, {center_z:.0f}) "
            f"in any of the {len(source_paths)} selected recording(s). Try a larger radius or check X/Z."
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

    prog_mod.report(len(source_paths), len(source_paths) + 2,
                    f"Merging {len(active_paths)} active recording(s) into one seamless Flashback replay…")
    mres = m2f.merge_replays_to_flashback(
        active_paths, dst_zip,
        display_name=base_title,
        add_seam_markers=True,
        register_copy=True,
    )
    uid = mres["uuid"]
    total_ticks = int(mres["total_ticks"])
    part_offsets = mres.get("part_start_ticks") or [0]

    # Map every active window into the unified timeline
    unified_active: list[tuple[int, int]] = []
    for idx, sc in enumerate(scans):
        off = int(part_offsets[idx]) if idx < len(part_offsets) else 0
        for a, b in sc["active_ranges"]:
            ua = max(0, min(total_ticks, off + a))
            ub = max(ua, min(total_ticks, off + b))
            if ub - ua >= 20:
                if unified_active and ua <= unified_active[-1][1] + int(min_gap_sec * 20):
                    unified_active[-1] = (unified_active[-1][0], max(unified_active[-1][1], ub))
                else:
                    unified_active.append((ua, ub))

    # Build True Cut List for every away break between/around active windows!
    cuts_list: list[dict] = []
    cursor = 0
    for ua, ub in unified_active:
        if ua - cursor >= 20:
            cuts_list.append({
                "id": uuid_mod.uuid4().hex[:8],
                "start_tick": cursor,
                "end_tick": ua,
                "enabled": True,
                "label": "Away break",
            })
        cursor = max(cursor, ub)
    if total_ticks - cursor >= 20:
        cuts_list.append({
            "id": uuid_mod.uuid4().hex[:8],
            "start_tick": cursor,
            "end_tick": total_ticks,
            "enabled": True,
            "label": "Away tail",
        })

    # Compute exact timelapse output seconds for each active window
    if target_output_sec and target_output_sec >= 2.0 and total_active_sec > 0.1:
        eff_speed = max(1.0, total_active_sec / float(target_output_sec))
    else:
        eff_speed = max(1.0, float(target_speed or 15.0))

    tl_spans: list[dict] = []
    markers: list[dict] = []
    est_final_sec = 0.0
    for idx, (ua, ub) in enumerate(unified_active, 1):
        span_sec = max(1.0, (ub - ua) / 20.0)
        out_sec = max(1.0, round(span_sec / eff_speed, 2))
        est_final_sec += out_sec
        tl_spans.append({
            "start_tick": ua,
            "end_tick": ub,
            "output_sec": out_sec,
            "soft_sec": 1.2 if (soft_ramp and out_sec >= 5.0) else 0.0,
        })
        markers.append({
            "id": uuid_mod.uuid4().hex[:8],
            "tick": ua,
            "title": f"Build Window #{idx} ({int(span_sec // 60)}m {int(span_sec % 60):02d}s -> {out_sec:.0f}s)",
            "category": "Build",
            "colour": "#33CCFF",
            "note": f"Area ({center_x:.0f}, {center_z:.0f}) r={radius:.0f}",
        })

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
    prog_mod.report(len(source_paths) + 2, len(source_paths) + 2,
                    f"Built Smart Area Timelapse: {os.path.basename(dst_zip)}")

    return {
        "file": dst_zip,
        "uuid": uid,
        "name": base_title,
        "recordings_used": len(active_paths),
        "recordings_skipped": len(source_paths) - len(active_paths),
        "active_windows": len(tl_spans),
        "breaks_cut": len(cuts_list),
        "active_sec": round(total_active_sec, 1),
        "est_output_sec": round(est_final_sec, 1),
        "effective_speed": round(eff_speed, 1),
        "total_ticks": total_ticks,
    }
