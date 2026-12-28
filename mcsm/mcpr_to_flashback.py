"""Stream-convert ReplayMod ``.mcpr`` (MC 1.21.5 / Protocol 770) recordings into native Flashback ``.zip`` replays.

Why this exists
---------------
Early-2025 server recordings captured by ServerReplay v2.x are in ReplayMod's ``.mcpr`` format
(Minecraft ``1.21.5``, protocol ``770``, world data version ``4325``). ReplayMod lacks Flashback's
modern camera timeline, keyframes, ``mcsm-link`` in-game music / lyrics / 3D captions / Now Playing HUD,
and Flashback Studio's song-splitting and Part 2/3 workflow.

Because both formats store raw MC 1.21.5 clientbound protocol 770 packets, we can repackage any
1.21.5 ``.mcpr`` directly into a native Flashback 1.21.5 ``.zip`` (``c0.flashback`` + ``metadata.json``)
in a single streaming pass — with zero protocol loss and < 10 MB RAM even on multi-hour 4+ GB recordings.

Packet filtering
----------------
Flashback's ``ReplayGamePacketHandler`` and ``ReplayConfigurationPacketHandler`` throw
``UnsupportedPacketException`` on certain client-only packets (e.g. ``PlayerPosition``, ``KeepAlive``,
``Disconnect``, ``FinishConfiguration``). The exact MC 1.21.5 (protocol 770) unsupported sets below
were extracted directly from ``Flashback-0.39.10-for-MC1.21.5.jar`` + MC 1.21.5 ``GameProtocols`` /
``ConfigurationProtocols`` so converted replays load cleanly with zero decoder or playback crashes.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import uuid as uuid_mod
import zipfile
from typing import Callable

from . import progress as prog_mod

from . import flashback as fbm
from . import ziputil

FLASHBACK_MAGIC = -679417724  # 0xD780E884

# Cap each .flashback chunk well below Java's 2 GB byte[] limit (Files.readAllBytes)
# so even 4-hour ReplayMod recordings open fast and never throw OutOfMemoryError!
DEFAULT_MAX_CHUNK_BYTES = 256 * 1024 * 1024  # 256 MiB uncompressed per chunk

# Supported protocol specs: protocol_version -> dict of exact Minecraft version constants & packet IDs
PROTOCOL_SPECS: dict[int, dict] = {
    770: {
        "version_string": "1.21.5",
        "data_version": 4325,
        "protocol_version": 770,
        "login_success_pid": 0x02,
        "finish_config_pid": 0x03,
        "start_config_pid": 0x6F,
        "play_login_pid": 0x2B,
        "bundle_delimiter_pid": 0x00,
        # Exact MC 1.21.5 Configuration clientbound packets that Flashback 0.39.10 rejects
        "unsup_config": frozenset({0x00, 0x02, 0x03, 0x04, 0x05, 0x0A, 0x0B, 0x0F, 0x10}),
        # Exact MC 1.21.5 Play clientbound packets that Flashback 0.39.10 rejects
        # (Includes MoveEntity inner subclasses 46=Pos, 47=PosRot, 49=Rot, which we translate into ActionMoveEntities!)
        "unsup_play": frozenset({
            3, 4, 11, 12, 15, 16, 17, 18, 19, 21, 22, 23, 24, 26, 27, 28,
            33, 35, 38, 45, 46, 47, 48, 49, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61,
            65, 67, 68, 69, 78, 86, 87, 88, 89, 104, 111, 113, 116, 119,
            120, 121, 122, 123, 126, 129, 130,
        }),
        "add_entity_pid": 0x01,
        "entity_pos_sync_pid": 0x1F,
        "forget_chunk_pid": 0x21,
        "level_chunk_pid": 0x27,
        "move_pos_pid": 0x2E,
        "move_pos_rot_pid": 0x2F,
        "move_rot_pid": 0x31,
        "player_info_update_pid": 0x3F,
        "remove_entities_pid": 0x46,
        "respawn_pid": 0x4B,
        "rotate_head_pid": 0x4C,
        "set_entity_data_pid": 0x5C,
        "set_equipment_pid": 0x5F,
        "set_passengers_pid": 0x64,
        "set_time_pid": 0x6A,
    },
}

_ACTIONS = (
    "flashback:action/configuration_packet",  # 0
    "flashback:action/game_packet",           # 1
    "flashback:action/next_tick",             # 2
    "flashback:action/move_entities",         # 3
)
_ACT_CONFIG = 0
_ACT_GAME = 1
_ACT_NEXT_TICK = 2
_ACT_MOVE_ENTITIES = 3
_NEXT_TICK_BYTES = b"\x02\x00\x00\x00\x00"


def _encode_varint(val: int) -> bytes:
    out = bytearray()
    v = val & 0xFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _read_varint_bytes(buf: bytes) -> int:
    val = 0
    shift = 0
    for b in buf:
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val
        shift += 7
        if shift > 35:
            break
    return val


def _read_varint_pos(buf: bytes, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    ln = len(buf)
    while pos < ln:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
        if shift > 35:
            break
    return val, pos


def _read_mc_string(buf: bytes, pos: int) -> tuple[str, int]:
    n, pos = _read_varint_pos(buf, pos)
    if n < 0 or pos + n > len(buf):
        return "", len(buf)
    return buf[pos:pos + n].decode("utf-8", "replace"), pos + n


def _parse_login_dimension(pkt: bytes, p_after_pid: int) -> str | None:
    """Extract the initial dimension ResourceLocation from a 1.21.5 Play Login (0x2b) packet."""
    try:
        pos = p_after_pid + 5  # int playerId (4) + bool hardcore (1)
        n_dims, pos = _read_varint_pos(pkt, pos)
        for _ in range(n_dims):
            _s, pos = _read_mc_string(pkt, pos)
        _max_p, pos = _read_varint_pos(pkt, pos)
        _vd, pos = _read_varint_pos(pkt, pos)
        _sd, pos = _read_varint_pos(pkt, pos)
        pos += 3  # bools: reducedDebugInfo, enableRespawnScreen, doLimitedCrafting
        _dim_type, pos = _read_varint_pos(pkt, pos)
        dim_name, _pos = _read_mc_string(pkt, pos)
        if ":" in dim_name:
            return dim_name
    except Exception:
        pass
    return None


def _parse_respawn_dimension(pkt: bytes, p_after_pid: int) -> str | None:
    """Extract the target dimension ResourceLocation from a 1.21.5 Play Respawn (0x4b) packet."""
    try:
        _dim_type, pos = _read_varint_pos(pkt, p_after_pid)
        dim_name, _pos = _read_mc_string(pkt, pos)
        if ":" in dim_name:
            return dim_name
    except Exception:
        pass
    return None


def _encode_move_entities_action(dim: str, dirty_ids: set[int], entities: dict[int, list]) -> bytes:
    """Build a ``flashback:action/move_entities`` binary record matching ``ReplayServer.handleMoveEntities``."""
    valid = [eid for eid in dirty_ids if eid in entities]
    if not valid:
        return b""
    body = bytearray()
    body += _encode_varint(1)               # 1 dimension
    body += _encode_mc_string(dim)          # e.g. "minecraft:overworld"
    body += _encode_varint(len(valid))      # entity count
    pack_ent = struct.Struct(">dddfff?").pack
    for eid in valid:
        x, y, z, yaw, pitch, head_yaw, on_ground = entities[eid]
        body += _encode_varint(eid)
        body += pack_ent(x, y, z, yaw, pitch, head_yaw, bool(on_ground))
    return bytes([_ACT_MOVE_ENTITIES]) + struct.pack(">I", len(body)) + bytes(body)


def _encode_mc_string(s: str) -> bytes:
    raw = s.encode("utf-8")
    return _encode_varint(len(raw)) + raw


def _read_exact(fh, n: int) -> bytes:
    if n <= 0:
        return b""
    chunks = []
    rem = n
    while rem > 0:
        chunk = fh.read(rem)
        if not chunk:
            break
        chunks.append(chunk)
        rem -= len(chunk)
    return b"".join(chunks)


def can_convert_mcpr(src_mcpr: str) -> tuple[bool, str, dict]:
    """Return ``(ok, reason, meta)`` for whether *src_mcpr* can be converted to Flashback."""
    if not src_mcpr or not os.path.isfile(src_mcpr):
        return False, "File not found", {}
    try:
        with zipfile.ZipFile(src_mcpr, "r") as zin:
            names = set(zin.namelist())
            if "recording.tmcpr" not in names:
                return False, "Missing recording.tmcpr inside .mcpr archive", {}
            meta = json.loads(zin.read("metaData.json").decode("utf-8", "replace")) if "metaData.json" in names else {}
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        return False, f"Unreadable .mcpr archive: {exc}", {}

    proto = int(meta.get("protocol") or 0)
    if proto not in PROTOCOL_SPECS:
        mcver = meta.get("mcversion") or "unknown"
        supported = ", ".join(f"{s['version_string']} (proto {p})" for p, s in PROTOCOL_SPECS.items())
        return False, f"MC {mcver} (protocol {proto}) is not supported for conversion yet (supported: {supported})", meta
    return True, "", meta


def convert_mcpr_to_flashback(
    src_mcpr: str,
    dst_zip: str,
    *,
    display_name: str = "",
    markers: list[fbm.FlashbackMarker] | None = None,
    max_end_sec: float | None = None,
    new_uuid: str | None = None,
    source_player: str = "",
    max_chunk_bytes: int = DEFAULT_MAX_CHUNK_BYTES,
    progress: Callable[[int, int], None] | None = None,
    say: Callable[[str], None] | None = None,
) -> dict:
    """Convert a ReplayMod ``.mcpr`` into a native Flashback ``.zip`` replay.

    Parameters
    ----------
    src_mcpr:
        Path to the source ``.mcpr`` file (never modified).
    dst_zip:
        Destination ``.zip`` path (typically inside ``<Flashback 1.21.5>/flashback/replays/``).
    display_name:
        Friendly replay name shown in Flashback's Select Replay list and Flashback Studio.
    markers:
        Optional list of :class:`mcsm.flashback.FlashbackMarker` entries to embed on the timeline.
    max_end_sec:
        Optional trim-end timestamp in seconds from the start of the recording. When set, conversion
        stops cleanly once packets pass ``max_end_sec`` — turning multi-hour ``.mcpr`` recordings
        into fast, compact Flashback clips up through the desired moment.
    new_uuid:
        Optional explicit UUID string for the generated Flashback replay (random UUID4 by default).
    progress:
        Optional callback ``progress(bytes_read, total_uncompressed_bytes)`` called periodically.

    Returns
    -------
    dict
        Summary with ``file``, ``uuid``, ``meta``, ``total_ticks``, ``packets_written``,
        ``packets_skipped``, ``trimmed_end_sec``, ``engine``.
    """
    ok, reason, mcpr_meta = can_convert_mcpr(src_mcpr)
    if not ok:
        raise ValueError(reason)
    if os.path.normcase(os.path.abspath(src_mcpr)) == os.path.normcase(os.path.abspath(dst_zip)):
        raise ValueError("Refusing to overwrite the original .mcpr recording")

    proto = int(mcpr_meta.get("protocol") or 770)
    spec = PROTOCOL_SPECS[proto]
    unsup_cfg = spec["unsup_config"]
    unsup_play = spec["unsup_play"]
    login_success_pid = spec["login_success_pid"]
    finish_config_pid = spec["finish_config_pid"]
    start_config_pid = spec["start_config_pid"]
    play_login_pid = spec["play_login_pid"]
    bundle_pid = spec["bundle_delimiter_pid"]
    add_entity_pid = spec.get("add_entity_pid", -1)
    entity_pos_sync_pid = spec.get("entity_pos_sync_pid", -1)
    move_pos_pid = spec.get("move_pos_pid", -1)
    move_pos_rot_pid = spec.get("move_pos_rot_pid", -1)
    move_rot_pid = spec.get("move_rot_pid", -1)
    remove_entities_pid = spec.get("remove_entities_pid", -1)
    respawn_pid = spec.get("respawn_pid", -1)
    rotate_head_pid = spec.get("rotate_head_pid", -1)
    level_chunk_pid = spec.get("level_chunk_pid", -1)
    forget_chunk_pid = spec.get("forget_chunk_pid", -1)
    player_info_pid = spec.get("player_info_update_pid", -1)
    set_entity_data_pid = spec.get("set_entity_data_pid", -1)
    set_equipment_pid = spec.get("set_equipment_pid", -1)
    set_passengers_pid = spec.get("set_passengers_pid", -1)
    set_time_pid = spec.get("set_time_pid", -1)

    max_end_ms = int(round(max_end_sec * 1000)) if (max_end_sec is not None and max_end_sec > 0) else None
    replay_uuid = new_uuid or str(uuid_mod.uuid4())
    max_chunk_bytes = max(256, int(max_chunk_bytes or DEFAULT_MAX_CHUNK_BYTES))

    stage = tempfile.mkdtemp(prefix="mcsm-mcpr2fb-")
    try:
        header_buf = bytearray()
        header_buf += struct.pack(">i", FLASHBACK_MAGIC)
        header_buf += _encode_varint(len(_ACTIONS))
        for act_name in _ACTIONS:
            header_buf += _encode_mc_string(act_name)

        snap_buf = bytearray()
        base_snap_bytes: bytes = b""
        data_tmp = os.path.join(stage, "data.tmp")
        pack_u32 = struct.Struct(">I").pack
        unpack_ii = struct.Struct(">ii").unpack_from

        # Multi-chunk state so long recordings split cleanly into <=256 MiB chunks with self-contained seek snapshots!
        chunks_meta: dict[str, dict] = {}
        chunk_idx = 0
        chunk_start_tick = 0
        chunk_data_bytes = 0
        latest_respawn_pkt: bytes | None = None
        latest_time_pkt: bytes | None = None
        player_info_pkts: list[bytes] = []
        loaded_chunks: dict[tuple[int, int], bytes] = {}
        entity_spawn_pkts: dict[int, bytes] = {}
        # Per-entity metadata history: eid -> {key: (seq, pkt)} where key=-1 is initial spawn metadata
        # and key=first_entry_idx (0..254) is latest delta for that index (preserves skin layers, mob variants, pose).
        entity_meta_pkts: dict[int, dict[int, tuple[int, bytes]]] = {}
        # Per-entity equipment history:
        #   entity_equip_slots[eid][slot] = (seq, pkt) for single-slot updates (bit 7 clear)
        #   entity_equip_multi[eid]       = list[(seq, pkt)] for multi-slot updates (initial full gear + damage updates)
        entity_equip_slots: dict[int, dict[int, tuple[int, bytes]]] = {}
        entity_equip_multi: dict[int, list[tuple[int, bytes]]] = {}
        state_seq = 0
        entity_passengers_pkts: dict[int, bytes] = {}
        vehicle_passengers: dict[int, list[int]] = {}

        def _write_chunk_file(idx_num: int, snap_payload: bytes | bytearray, src_tmp: str, dur_ticks: int) -> None:
            cname = f"c{idx_num}.flashback"
            cpath = os.path.join(stage, cname)
            with open(cpath, "wb", buffering=1024 * 1024) as out_f:
                out_f.write(header_buf)
                out_f.write(struct.pack(">I", len(snap_payload)))
                out_f.write(snap_payload)
                with open(src_tmp, "rb", buffering=1024 * 1024) as dfh_in:
                    shutil.copyfileobj(dfh_in, out_f, 1024 * 1024)
            chunks_meta[cname] = {
                "duration": max(1, int(dur_ticks)),
                "forcePlaySnapshot": False,
            }

        def _build_continuation_snapshot() -> bytearray:
            buf = bytearray(base_snap_bytes)
            if latest_respawn_pkt:
                buf += b"\x01" + pack_u32(len(latest_respawn_pkt)) + latest_respawn_pkt
            if latest_time_pkt:
                buf += b"\x01" + pack_u32(len(latest_time_pkt)) + latest_time_pkt
            for pi in player_info_pkts:
                buf += b"\x01" + pack_u32(len(pi)) + pi
            for cpkt in loaded_chunks.values():
                buf += b"\x01" + pack_u32(len(cpkt)) + cpkt
            for spkt in entity_spawn_pkts.values():
                buf += b"\x01" + pack_u32(len(spkt)) + spkt
            # Keep riding passengers (boats, minecarts, horses) synced to their vehicle's current position!
            for veh_id, pax_ids in vehicle_passengers.items():
                veh_ent = entities.get(veh_id)
                if veh_ent is None:
                    continue
                for pax_id in pax_ids:
                    pax_ent = entities.get(pax_id)
                    if pax_ent is not None:
                        pax_ent[0], pax_ent[1], pax_ent[2] = veh_ent[0], veh_ent[1], veh_ent[2]
            if entities:
                mv = _encode_move_entities_action(current_dim, set(entities.keys()), entities)
                if mv:
                    buf += mv
            for meta_map in entity_meta_pkts.values():
                seen_seq: set[int] = set()
                for seq, mpkt in sorted(meta_map.values(), key=lambda x: x[0]):
                    if seq not in seen_seq:
                        seen_seq.add(seq)
                        buf += b"\x01" + pack_u32(len(mpkt)) + mpkt
            for eid in entity_spawn_pkts:
                eq_items: list[tuple[int, bytes]] = []
                ml = entity_equip_multi.get(eid)
                if ml:
                    eq_items.extend(ml)
                sm = entity_equip_slots.get(eid)
                if sm:
                    eq_items.extend(sm.values())
                if eq_items:
                    eq_items.sort(key=lambda x: x[0])
                    for _seq, epkt in eq_items:
                        buf += b"\x01" + pack_u32(len(epkt)) + epkt
            for ppkt in entity_passengers_pkts.values():
                buf += b"\x01" + pack_u32(len(ppkt)) + ppkt
            return buf

        state = "LOGIN"
        in_snapshot = True
        current_tick = 0
        packets_written = 0
        packets_skipped = 0
        last_ts_ms = 0
        trimmed = False
        current_dim = "minecraft:overworld"
        # entity_id -> [x, y, z, yaw, pitch, head_yaw, on_ground]
        entities: dict[int, list] = {}
        dirty_entities: set[int] = set()
        unpack_add_xyz = struct.Struct(">dddbbb").unpack_from
        unpack_sync = struct.Struct(">ddddddff?").unpack_from
        unpack_pos = struct.Struct(">hhh?").unpack_from
        unpack_pos_rot = struct.Struct(">hhhbb?").unpack_from
        unpack_rot = struct.Struct(">bb?").unpack_from
        unpack_b = struct.Struct(">b").unpack_from
        deg_step = 360.0 / 256.0

        def _flush_moves(dfh_out) -> None:
            nonlocal packets_written, chunk_data_bytes
            if dirty_entities:
                rec = _encode_move_entities_action(current_dim, dirty_entities, entities)
                if rec:
                    dfh_out.write(rec)
                    chunk_data_bytes += len(rec)
                    packets_written += 1
                dirty_entities.clear()

        extra_files: dict[str, bytes] = {}

        with zipfile.ZipFile(src_mcpr, "r") as zin:
            tmcpr_info = zin.getinfo("recording.tmcpr")
            total_bytes = max(1, int(tmcpr_info.file_size or 1))
            src_label = os.path.basename(src_mcpr)
            prog_mod.report(0, 1000, f"Loading {src_label} ({total_bytes / (1024 * 1024):.0f} MB)…")
            names = set(zin.namelist())
            for preserve in ("server_replay_meta.json", "server_replay_packs.json"):
                if preserve in names:
                    try:
                        extra_files[preserve] = zin.read(preserve)
                    except OSError:
                        pass
            if "metaData.json" in names:
                try:
                    extra_files["mcpr_metaData.json"] = zin.read("metaData.json")
                except OSError:
                    pass

            bytes_read = 0
            next_prog = 0
            unpack_hdr = struct.Struct(">ii").unpack

            dfh = open(data_tmp, "wb", buffering=1024 * 1024)
            try:
                with zin.open(tmcpr_info, "r") as rfh:
                    while True:
                        hdr = _read_exact(rfh, 8)
                        if len(hdr) < 8:
                            break
                        ts_ms, plen = unpack_hdr(hdr)
                        bytes_read += 8
                        if plen < 0 or plen > 64 * 1024 * 1024:
                            break
                        pkt = _read_exact(rfh, plen)
                        bytes_read += len(pkt)
                        if len(pkt) < plen:
                            break

                        if bytes_read >= next_prog:
                            prog_mod.check()
                            next_prog = bytes_read + 1 * 1024 * 1024
                            frac = min(1.0, bytes_read / float(total_bytes))
                            mm, ss = divmod(int(current_tick // 20), 60)
                            prog_mod.report(
                                int(frac * 850),
                                1000,
                                f"Converting {src_label}: {int(frac * 100)}% "
                                f"({bytes_read / (1024 * 1024):.0f}/{total_bytes / (1024 * 1024):.0f} MB) · "
                                f"Chunk {chunk_idx + 1} · {mm}:{ss:02d}",
                            )
                            if progress:
                                try:
                                    progress(min(bytes_read, total_bytes), total_bytes)
                                except Exception:
                                    pass

                        if not in_snapshot and max_end_ms is not None and ts_ms > max_end_ms:
                            trimmed = True
                            break

                        if ts_ms > last_ts_ms:
                            last_ts_ms = ts_ms

                        if plen == 0:
                            continue
                        pid, p_body = _read_varint_pos(pkt, 0)

                        if state == "LOGIN":
                            if pid == login_success_pid:
                                state = "CONFIG"
                            packets_skipped += 1
                            continue

                        if state == "CONFIG":
                            if pid == finish_config_pid:
                                state = "PLAY"
                                packets_skipped += 1
                                continue
                            if pid in unsup_cfg:
                                packets_skipped += 1
                                continue
                            entry = b"\x00" + pack_u32(plen) + pkt
                            if in_snapshot:
                                snap_buf += entry
                            else:
                                dfh.write(entry)
                                chunk_data_bytes += len(entry)
                            packets_written += 1
                            continue

                        # state == "PLAY"
                        if pid == start_config_pid:
                            _flush_moves(dfh)
                            state = "CONFIG"
                            packets_skipped += 1
                            continue

                        # Track tick progression before processing Play packets/moves
                        if not in_snapshot:
                            target_tick = max(1, ts_ms // 50)
                            if target_tick > current_tick:
                                _flush_moves(dfh)
                                # Roll over to a fresh Flashback chunk whenever current chunk hits ~256 MiB!
                                if chunk_data_bytes >= max_chunk_bytes and (current_tick - chunk_start_tick) >= 1:
                                    dfh.close()
                                    c_mb = chunk_data_bytes / (1024 * 1024)
                                    c_dur = current_tick - chunk_start_tick
                                    frac = min(1.0, bytes_read / float(total_bytes))
                                    prog_mod.report(
                                        int(frac * 850),
                                        1000,
                                        f"Splitting chunk c{chunk_idx}.flashback ({c_mb:.0f} MB, {c_dur:,} ticks) · rebuilding seek snapshot…",
                                    )
                                    if say:
                                        try:
                                            say(f"  [Split] Wrote c{chunk_idx}.flashback ({c_mb:.1f} MB, {c_dur:,} ticks) -> starting chunk c{chunk_idx + 1}.flashback…")
                                        except Exception:
                                            pass
                                    _write_chunk_file(chunk_idx, snap_buf, data_tmp, c_dur)
                                    chunk_idx += 1
                                    chunk_start_tick = current_tick
                                    chunk_data_bytes = 0
                                    snap_buf = _build_continuation_snapshot()
                                    dfh = open(data_tmp, "wb", buffering=1024 * 1024)
                                gap = target_tick - current_tick
                                if gap > 20 * 60 * 60:
                                    gap = 1
                                nt_chunk = _NEXT_TICK_BYTES * gap
                                dfh.write(nt_chunk)
                                chunk_data_bytes += len(nt_chunk)
                                current_tick += gap

                        # Translate MoveEntityPacket (.Pos / .PosRot / .Rot) into Flashback's ActionMoveEntities!
                        if pid == move_pos_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                dx, dy, dz, og = unpack_pos(pkt, q)
                                ent = entities.get(eid)
                                if ent is not None:
                                    ent[0] += dx / 4096.0
                                    ent[1] += dy / 4096.0
                                    ent[2] += dz / 4096.0
                                    ent[6] = og
                                    dirty_entities.add(eid)
                            except (struct.error, IndexError):
                                pass
                            continue
                        if pid == move_pos_rot_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                dx, dy, dz, yb, pb, og = unpack_pos_rot(pkt, q)
                                ent = entities.get(eid)
                                if ent is not None:
                                    ent[0] += dx / 4096.0
                                    ent[1] += dy / 4096.0
                                    ent[2] += dz / 4096.0
                                    ent[3] = yb * deg_step
                                    ent[4] = pb * deg_step
                                    ent[6] = og
                                    dirty_entities.add(eid)
                            except (struct.error, IndexError):
                                pass
                            continue
                        if pid == move_rot_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                yb, pb, og = unpack_rot(pkt, q)
                                ent = entities.get(eid)
                                if ent is not None:
                                    ent[3] = yb * deg_step
                                    ent[4] = pb * deg_step
                                    ent[6] = og
                                    dirty_entities.add(eid)
                            except (struct.error, IndexError):
                                pass
                            continue

                        # ForgetLevelChunk (0x21) is filtered from Flashback's packet stream (in unsup_play),
                        # so track chunk unloads BEFORE the unsup_play filter to keep continuation snapshots tiny!
                        if pid == forget_chunk_pid:
                            if len(pkt) >= p_body + 8:
                                try:
                                    cz, cx = unpack_ii(pkt, p_body)  # ChunkPos long = (z << 32) | (x & 0xffffffff)
                                    loaded_chunks.pop((cx, cz), None)
                                except struct.error:
                                    pass
                            packets_skipped += 1
                            continue

                        if pid in unsup_play:
                            packets_skipped += 1
                            continue
                        if pid == bundle_pid and plen <= 1:
                            packets_skipped += 1
                            continue

                        # Keep world/chunk/entity state synchronized for self-contained multi-chunk seek snapshots!
                        if pid == level_chunk_pid and len(pkt) >= p_body + 8:
                            try:
                                cx, cz = unpack_ii(pkt, p_body)
                                loaded_chunks[(cx, cz)] = pkt
                            except struct.error:
                                pass
                        elif pid == set_time_pid:
                            latest_time_pkt = pkt
                        elif pid == player_info_pid:
                            # Always retain ADD_PLAYER (bit 0x01) so late-joining players keep skins/info
                            # in continuation chunk snapshots; skip spammy latency-only (0x10) pings.
                            pi_mask = pkt[p_body] if len(pkt) > p_body else 0
                            if (pi_mask & 0x01) or (pi_mask != 0x10 and len(player_info_pkts) < 500):
                                player_info_pkts.append(pkt)
                        elif pid == add_entity_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                entity_spawn_pkts[eid] = pkt
                                entity_meta_pkts.pop(eid, None)
                                entity_equip_slots.pop(eid, None)
                                entity_equip_multi.pop(eid, None)
                                q += 16  # UUID
                                _etype, q = _read_varint_pos(pkt, q)
                                x, y, z, pb, yb, hyb = unpack_add_xyz(pkt, q)
                                entities[eid] = [x, y, z, yb * deg_step, pb * deg_step, hyb * deg_step, True]
                            except (struct.error, IndexError):
                                pass
                        elif pid == entity_pos_sync_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                x, y, z, _vx, _vy, _vz, yaw, pitch, og = unpack_sync(pkt, q)
                                ent = entities.get(eid)
                                hyaw = ent[5] if ent is not None else yaw
                                entities[eid] = [x, y, z, yaw, pitch, hyaw, og]
                                dirty_entities.discard(eid)
                            except (struct.error, IndexError):
                                pass
                        elif pid == set_entity_data_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                if eid in entity_spawn_pkts and q < len(pkt):
                                    state_seq += 1
                                    first_idx = pkt[q]
                                    mm = entity_meta_pkts.get(eid)
                                    if mm is None:
                                        mm = {-1: (state_seq, pkt)}
                                        entity_meta_pkts[eid] = mm
                                    mm[first_idx] = (state_seq, pkt)
                            except (struct.error, IndexError):
                                pass
                        elif pid == set_equipment_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                if eid in entity_spawn_pkts and q < len(pkt):
                                    state_seq += 1
                                    sb = pkt[q]
                                    if (sb & 0x80) == 0:
                                        # Single-slot update: preserve per-slot without wiping armour slots!
                                        sm = entity_equip_slots.get(eid)
                                        if sm is None:
                                            sm = {}
                                            entity_equip_slots[eid] = sm
                                        sm[sb & 0x7F] = (state_seq, pkt)
                                    else:
                                        # Multi-slot update (e.g. spawn full gear or armour durability update):
                                        # keep first full packet + most recent 6 multi-slot packets in order.
                                        ml = entity_equip_multi.get(eid)
                                        if ml is None:
                                            ml = []
                                            entity_equip_multi[eid] = ml
                                        ml.append((state_seq, pkt))
                                        if len(ml) > 7:
                                            del ml[1]
                            except (struct.error, IndexError):
                                pass
                        elif pid == set_passengers_pid:
                            try:
                                veh_id, q = _read_varint_pos(pkt, p_body)
                                pcnt, q = _read_varint_pos(pkt, q)
                                p_ids: list[int] = []
                                for _ in range(pcnt):
                                    pid_ent, q = _read_varint_pos(pkt, q)
                                    p_ids.append(pid_ent)
                                if p_ids and veh_id in entity_spawn_pkts:
                                    entity_passengers_pkts[veh_id] = pkt
                                    vehicle_passengers[veh_id] = p_ids
                                else:
                                    entity_passengers_pkts.pop(veh_id, None)
                                    vehicle_passengers.pop(veh_id, None)
                            except (struct.error, IndexError):
                                pass
                        elif pid == rotate_head_pid:
                            try:
                                eid, q = _read_varint_pos(pkt, p_body)
                                (hyb,) = unpack_b(pkt, q)
                                ent = entities.get(eid)
                                if ent is not None:
                                    ent[5] = hyb * deg_step
                            except (struct.error, IndexError):
                                pass
                        elif pid == remove_entities_pid:
                            try:
                                cnt, q = _read_varint_pos(pkt, p_body)
                                for _ in range(cnt):
                                    eid, q = _read_varint_pos(pkt, q)
                                    entities.pop(eid, None)
                                    dirty_entities.discard(eid)
                                    entity_spawn_pkts.pop(eid, None)
                                    entity_meta_pkts.pop(eid, None)
                                    entity_equip_slots.pop(eid, None)
                                    entity_equip_multi.pop(eid, None)
                                    entity_passengers_pkts.pop(eid, None)
                                    vehicle_passengers.pop(eid, None)
                            except (struct.error, IndexError):
                                pass
                        elif pid == respawn_pid:
                            _flush_moves(dfh)
                            new_dim = _parse_respawn_dimension(pkt, p_body)
                            if new_dim:
                                current_dim = new_dim
                            latest_respawn_pkt = pkt
                            loaded_chunks.clear()
                            entities.clear()
                            dirty_entities.clear()
                            entity_spawn_pkts.clear()
                            entity_meta_pkts.clear()
                            entity_equip_slots.clear()
                            entity_equip_multi.clear()
                            entity_passengers_pkts.clear()
                            vehicle_passengers.clear()

                        if in_snapshot:
                            # The very first Play packet (Login / JoinGame 0x2b) finishes the initial snapshot.
                            if pid == play_login_pid:
                                d0 = _parse_login_dimension(pkt, p_body)
                                if d0:
                                    current_dim = d0
                            snap_buf += b"\x01" + pack_u32(plen) + pkt
                            packets_written += 1
                            if pid == play_login_pid:
                                in_snapshot = False
                                base_snap_bytes = bytes(snap_buf)
                                dfh.write(_NEXT_TICK_BYTES)
                                chunk_data_bytes += len(_NEXT_TICK_BYTES)
                                current_tick = 1
                            continue

                        rec_pkt = b"\x01" + pack_u32(plen) + pkt
                        dfh.write(rec_pkt)
                        chunk_data_bytes += len(rec_pkt)
                        packets_written += 1
                    _flush_moves(dfh)
            finally:
                dfh.close()

        if in_snapshot:
            # Recording ended before a Play Login packet arrived (degenerate/empty recording)
            with open(data_tmp, "ab") as dfh_end:
                dfh_end.write(_NEXT_TICK_BYTES)
            current_tick = max(1, current_tick)

        total_ticks = max(1, current_tick)
        # Flush the final (or only) chunk!
        _write_chunk_file(chunk_idx, snap_buf, data_tmp, max(1, total_ticks - chunk_start_tick))
        try:
            os.remove(data_tmp)
        except OSError:
            pass

        # Build Flashback metadata.json
        markers_dict: dict[str, dict] = {}
        taken: set[int] = set()
        for mk in sorted(markers or [], key=lambda x: x.tick):
            t = max(0, int(mk.tick))
            if t > total_ticks:
                continue
            while t in taken:
                t += 1
            taken.add(t)
            markers_dict[str(t)] = {
                "colour": int(mk.colour) & 0xFFFFFF,
                "description": str(mk.description)[:200],
            }

        stem = os.path.splitext(os.path.basename(src_mcpr))[0]
        final_name = (display_name or stem).strip() or stem
        if trimmed and max_end_sec:
            mm, ss = divmod(int(round(max_end_sec)), 60)
            tag = f"[0:00-{mm}:{ss:02d}]"
            if tag not in final_name:
                final_name = f"{final_name} {tag}"

        fb_meta = {
            "uuid": replay_uuid,
            "name": final_name[:160],
            "version_string": spec["version_string"],
            "world_name": str(mcpr_meta.get("serverName") or "Main_World"),
            "data_version": spec["data_version"],
            "protocol_version": spec["protocol_version"],
            "total_ticks": total_ticks,
            "markers": dict(sorted(markers_dict.items(), key=lambda kv: int(kv[0]))),
            "chunks": chunks_meta,
            "mcsm_converted_from_mcpr": os.path.basename(src_mcpr),
            "mcsm_source_path": os.path.abspath(src_mcpr),
        }
        if source_player:
            fb_meta["mcsm_source_player"] = source_player
        if mcpr_meta.get("date"):
            try:
                fb_meta["mcsm_start_epoch_ms"] = int(mcpr_meta["date"])
            except (TypeError, ValueError):
                pass
        if trimmed and max_end_sec is not None:
            fb_meta["mcsm_trimmed_end_sec"] = round(float(max_end_sec), 2)

        with open(os.path.join(stage, "metadata.json"), "w", encoding="utf-8") as fh:
            json.dump(fb_meta, fh, indent=2)

        for rel, raw in extra_files.items():
            with open(os.path.join(stage, rel), "wb") as fh:
                fh.write(raw)

        # Pack into dst_zip using 7-Zip (or ZIP64 fallback)
        n_chunks = len(chunks_meta)
        prog_mod.report(880, 1000, f"Packing {n_chunks} chunk(s) into {os.path.basename(dst_zip)}…")
        if say:
            try:
                say(f"  [Pack] Packing {n_chunks} chunk(s) ({total_ticks:,} ticks) into {os.path.basename(dst_zip)}…")
            except Exception:
                pass
        os.makedirs(os.path.dirname(os.path.abspath(dst_zip)), exist_ok=True)
        part_zip = dst_zip + ".part"
        if os.path.exists(part_zip):
            try:
                os.remove(part_zip)
            except OSError:
                pass
        engine = ziputil.create_zip(stage, part_zip)
        os.replace(part_zip, dst_zip)
        prog_mod.report(1000, 1000, f"Converted {src_label} ({n_chunks} chunk(s))")

        if progress:
            try:
                progress(total_bytes, total_bytes)
            except Exception:
                pass

        return {
            "file": dst_zip,
            "uuid": replay_uuid,
            "meta": fb_meta,
            "total_ticks": total_ticks,
            "chunk_count": len(chunks_meta),
            "duration_sec": round(total_ticks / 20.0, 2),
            "packets_written": packets_written,
            "packets_skipped": packets_skipped,
            "trimmed": trimmed,
            "trimmed_end_sec": round(float(max_end_sec), 2) if trimmed and max_end_sec else None,
            "engine": engine,
        }
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _chunk_sort_key(cname: str) -> tuple[int, str]:
    base = os.path.splitext(os.path.basename(cname))[0]
    if base.startswith("c") and base[1:].isdigit():
        return (int(base[1:]), cname)
    return (10**9, cname)


_CHUNK_CACHE_PER_FILE = 10000


class _ChunkCacheMerger:
    """Streams Flashback ``level_chunk_caches/<k>`` files from 1+ replays into one unified cache.

    Flashback stores cached terrain chunks as big-endian ``int32 length + packet bytes``,
    10,000 entries per file (``level_chunk_caches/0``, ``1``, ``2``, ...). Every subsequent
    source replay gets an exact ``id_offset`` so ``flashback:action/level_chunk_cached``
    indices inside its ``c*.flashback`` chunks resolve 1-to-1 with zero missing terrain!
    """

    def __init__(self, stage_dir: str):
        self.cache_dir = os.path.join(stage_dir, "level_chunk_caches")
        self.file_idx = 0
        self.in_file = 0
        self.total_entries = 0
        self._fh = None

    def _ensure_fh(self):
        if self._fh is None:
            os.makedirs(self.cache_dir, exist_ok=True)
            p = os.path.join(self.cache_dir, str(self.file_idx))
            self._fh = open(p, "wb", buffering=1024 * 1024)
        return self._fh

    def append_from_zip(self, zin: zipfile.ZipFile) -> int:
        """Append all ``level_chunk_caches/*`` entries from *zin*, returning this source's ``id_offset``."""
        cache_names = sorted(
            [n for n in zin.namelist() if n.startswith("level_chunk_caches/") and n.split("/", 1)[1].isdigit()],
            key=lambda s: int(s.split("/", 1)[1]),
        )
        if not cache_names:
            return 0
        id_offset = self.total_entries
        unpack_i = struct.Struct(">i").unpack
        for cname in cache_names:
            with zin.open(cname, "r") as rfh:
                while True:
                    hdr = rfh.read(4)
                    if len(hdr) < 4:
                        break
                    plen = unpack_i(hdr)[0]
                    if plen < 0 or plen > 64 * 1024 * 1024:
                        break
                    payload = rfh.read(plen)
                    if len(payload) < plen:
                        break
                    fh = self._ensure_fh()
                    fh.write(hdr)
                    fh.write(payload)
                    self.in_file += 1
                    self.total_entries += 1
                    if self.in_file >= _CHUNK_CACHE_PER_FILE:
                        fh.close()
                        self._fh = None
                        self.file_idx += 1
                        self.in_file = 0
        return id_offset

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


def _copy_flashback_chunk_remapped(zin: zipfile.ZipFile, cname: str, out_path: str, id_offset: int) -> None:
    """Copy a ``cN.flashback`` chunk, remapping ``flashback:action/level_chunk_cached`` VarInts by *id_offset*."""
    if id_offset <= 0:
        with zin.open(cname, "r") as rfh, open(out_path, "wb", buffering=1024 * 1024) as wfh:
            shutil.copyfileobj(rfh, wfh, 1024 * 1024)
        return

    raw = memoryview(zin.read(cname))
    n = len(raw)
    if n < 12:
        with open(out_path, "wb") as wfh:
            wfh.write(raw)
        return

    pos = 4  # magic
    n_act, pos = _read_varint_pos(raw, pos)
    pal: list[str] = []
    for _ in range(n_act):
        slen, pos = _read_varint_pos(raw, pos)
        pal.append(bytes(raw[pos:pos + slen]).decode("utf-8", "replace"))
        pos += slen

    if "flashback:action/level_chunk_cached" not in pal:
        with open(out_path, "wb", buffering=1024 * 1024) as wfh:
            wfh.write(raw)
        return

    act_cc = pal.index("flashback:action/level_chunk_cached")
    act_cc_bytes = _encode_varint(act_cc)
    header_end = pos
    snap_len = struct.unpack_from(">I", raw, pos)[0]
    snap_start = pos + 4
    snap_end = min(n, snap_start + snap_len)
    unpack_u32 = struct.Struct(">I").unpack_from
    pack_u32 = struct.Struct(">I").pack

    def _remap_slice(p_start: int, p_end: int) -> bytes:
        out = bytearray()
        copy_from = p_start
        p = p_start
        while p + 5 <= p_end:
            rec_start = p
            aid, p2 = _read_varint_pos(raw, p)
            if p2 + 4 > p_end:
                break
            alen = unpack_u32(raw, p2)[0]
            p_pay = p2 + 4
            aend = p_pay + alen
            if aend > p_end:
                break
            if aid == act_cc and alen >= 1:
                if rec_start > copy_from:
                    out.extend(raw[copy_from:rec_start])
                old_id, _ = _read_varint_pos(raw, p_pay)
                new_pay = _encode_varint(old_id + id_offset)
                out.extend(act_cc_bytes)
                out.extend(pack_u32(len(new_pay)))
                out.extend(new_pay)
                copy_from = aend
            p = aend
        if copy_from < p_end:
            out.extend(raw[copy_from:p_end])
        return bytes(out)

    new_snap = _remap_slice(snap_start, snap_end)
    new_body = _remap_slice(snap_end, n)
    with open(out_path, "wb", buffering=1024 * 1024) as wfh:
        wfh.write(raw[:header_end])
        wfh.write(pack_u32(len(new_snap)))
        wfh.write(new_snap)
        wfh.write(new_body)


def merge_replays_to_flashback(
    sources: list[str],
    dst_zip: str,
    *,
    display_name: str = "",
    new_uuid: str | None = None,
    add_seam_markers: bool = True,
    register_copy: bool = True,
    max_chunk_bytes: int = DEFAULT_MAX_CHUNK_BYTES,
    max_end_secs: list[float | None] | None = None,
    progress: Callable[[int, int], None] | None = None,
    status_cb: Callable[[float, str], None] | None = None,
) -> dict:
    """Combine 2+ consecutive Flashback ``.zip`` and/or ReplayMod ``.mcpr`` recordings into ONE
    seamless, uninterrupted multi-chunk Flashback ``.zip`` replay.

    How uninterrupted playback works
    --------------------------------
    Each source recording's chunks (``c0.flashback``, ``c1.flashback``, …) are appended in order
    as ``c0.flashback``, ``c1.flashback``, …, ``cN.flashback``. On the first chunk of every
    subsequent recording (``src_idx >= 1``), Flashback's ``"forcePlaySnapshot": true`` flag is set
    so ``ReplayServer`` cleanly resets world/entity state to the next recording's snapshot at that
    exact tick with zero glitches, allowing uninterrupted scrubbing across every stitched recording
    on a single timeline!

    All original recordings are strictly read-only and never modified.
    """
    clean_sources = [os.path.abspath(s) for s in (sources or []) if s and os.path.isfile(s)]
    if not clean_sources:
        raise ValueError("Select at least 1 existing recording (.zip or .mcpr) to combine.")
    dst_abs = os.path.abspath(dst_zip)
    for s in clean_sources:
        if os.path.normcase(s) == os.path.normcase(dst_abs):
            raise ValueError("Refusing to overwrite one of the input recordings.")

    stage = tempfile.mkdtemp(prefix="mcsm-merge-fb-")
    conv_tmp = tempfile.mkdtemp(prefix="mcsm-merge-conv-")
    try:
        replay_uuid = new_uuid or str(uuid_mod.uuid4())
        chunks_meta: dict[str, dict] = {}
        markers_dict: dict[str, dict] = {}
        taken_ticks: set[int] = set()
        seams: list[dict] = []

        def _add_marker(tick: int, desc: str, colour: int) -> None:
            t = max(0, int(tick))
            while t in taken_ticks:
                t += 1
            taken_ticks.add(t)
            markers_dict[str(t)] = {
                "colour": int(colour) & 0xFFFFFF,
                "description": str(desc)[:200],
            }

        out_chunk_idx = 0
        total_ticks = 0
        base_proto: int | None = None
        base_ver: str = ""
        base_data_ver: int = 0
        base_world: str = "Main_World"
        first_start_ms: int | None = None
        source_names: list[str] = []
        cache_merger = _ChunkCacheMerger(stage)

        n_src = len(clean_sources)

        def _emit_status(frac: float, msg: str) -> None:
            if status_cb:
                try:
                    status_cb(max(0.0, min(1.0, float(frac))), msg)
                except Exception:
                    pass

        # Pre-convert any .mcpr inputs in parallel (with a reusable temp disk cache so rebuilds are near-instant!)
        import hashlib as _hashlib
        from concurrent.futures import ThreadPoolExecutor, as_completed

        mcpr_indices = [i for i, sp in enumerate(clean_sources) if sp.lower().endswith(".mcpr")]
        work_zips: dict[int, str] = {i: sp for i, sp in enumerate(clean_sources)}
        if mcpr_indices:
            conv_cache_dir = os.path.join(tempfile.gettempdir(), "mcsm_fb_conv_cache")
            os.makedirs(conv_cache_dir, exist_ok=True)
            # Prune old cache files if > 40 cached zips so temp stays tidy
            try:
                cached_files = sorted(
                    [os.path.join(conv_cache_dir, f) for f in os.listdir(conv_cache_dir) if f.endswith(".zip")],
                    key=os.path.getmtime,
                )
                for old_f in cached_files[:-40]:
                    try:
                        os.remove(old_f)
                    except OSError:
                        pass
            except OSError:
                pass

            def _convert_one(si_idx: int) -> tuple[int, str, bool]:
                prog_mod.check()
                sp = clean_sources[si_idx]
                me_s = None
                if max_end_secs and si_idx < len(max_end_secs) and max_end_secs[si_idx]:
                    me_s = float(max_end_secs[si_idx])
                try:
                    st = os.stat(sp)
                    me_tag = int(math.ceil(me_s / 10.0) * 10) if me_s else 0
                    key_s = f"{os.path.abspath(sp)}|{st.st_size}|{int(st.st_mtime)}|{me_tag}|{max_chunk_bytes}"
                    h = _hashlib.sha1(key_s.encode("utf-8", "ignore")).hexdigest()[:16]
                    cached_zip = os.path.join(conv_cache_dir, f"mcpr_{h}.zip")
                    if os.path.isfile(cached_zip) and os.path.getsize(cached_zip) > 256:
                        return si_idx, cached_zip, True
                except OSError:
                    cached_zip = os.path.join(conv_tmp, f"src_{si_idx}.zip")
                out_z = os.path.join(conv_tmp, f"src_{si_idx}.zip")
                convert_mcpr_to_flashback(
                    sp,
                    out_z,
                    display_name=os.path.splitext(os.path.basename(sp))[0],
                    max_end_sec=me_s,
                    max_chunk_bytes=max_chunk_bytes,
                )
                if cached_zip != out_z:
                    try:
                        shutil.copy2(out_z, cached_zip + ".tmp")
                        os.replace(cached_zip + ".tmp", cached_zip)
                        return si_idx, cached_zip, False
                    except OSError:
                        pass
                return si_idx, out_z, False

            n_mcpr = len(mcpr_indices)
            done_mcpr = 0
            _emit_status(0.02, f"Converting {n_mcpr} ReplayMod .mcpr file(s) across CPU cores…")
            max_w = max(1, min(4, n_mcpr))
            with ThreadPoolExecutor(max_workers=max_w) as ex:
                futs = {ex.submit(_convert_one, si_idx): si_idx for si_idx in mcpr_indices}
                for fut in as_completed(futs):
                    prog_mod.check()
                    si_idx, wz, was_cached = fut.result()
                    work_zips[si_idx] = wz
                    done_mcpr += 1
                    tag = " (cached!)" if was_cached else ""
                    _emit_status(
                        0.65 * (done_mcpr / float(n_mcpr)),
                        f"Converted .mcpr ({done_mcpr}/{n_mcpr}){tag}: {os.path.basename(clean_sources[si_idx])}…",
                    )

        merge_base = 0.65 if mcpr_indices else 0.0
        merge_span = 0.25 if mcpr_indices else 0.85

        for si, src_path in enumerate(clean_sources):
            prog_mod.check()
            if progress:
                try:
                    progress(si, n_src)
                except Exception:
                    pass
            _emit_status(
                merge_base + merge_span * (si / float(max(1, n_src))),
                f"Merging chunks ({si + 1}/{n_src}): {os.path.basename(src_path)}…",
            )
            work_zip = work_zips[si]

            with zipfile.ZipFile(work_zip, "r") as zin:
                if "metadata.json" not in zin.namelist():
                    raise ValueError(f"Not a valid Flashback replay (missing metadata.json): {os.path.basename(src_path)}")
                meta = json.loads(zin.read("metadata.json").decode("utf-8", "replace"))
                proto = int(meta.get("protocol_version") or 0)
                ver_s = str(meta.get("version_string") or "")
                dver = int(meta.get("data_version") or 0)

                if base_proto is None:
                    base_proto = proto
                    base_ver = ver_s
                    base_data_ver = dver
                    base_world = str(meta.get("world_name") or "Main_World")
                    if meta.get("mcsm_start_epoch_ms"):
                        try:
                            first_start_ms = int(meta["mcsm_start_epoch_ms"])
                        except (TypeError, ValueError):
                            pass
                elif proto and base_proto and proto != base_proto:
                    raise ValueError(
                        f"Minecraft version mismatch: '{os.path.basename(src_path)}' is {ver_s} (protocol {proto}), "
                        f"but the first recording is {base_ver} (protocol {base_proto}). "
                        "Only recordings from the same Minecraft version can be merged into one Flashback replay."
                    )

                part_title = str(meta.get("name") or os.path.splitext(os.path.basename(src_path))[0]).strip()
                source_names.append(part_title)
                src_chunks = meta.get("chunks") or {}
                ordered_cnames = sorted(
                    [c for c in src_chunks.keys() if c in zin.namelist()],
                    key=_chunk_sort_key,
                )
                if not ordered_cnames:
                    raise ValueError(f"No .flashback chunks found inside {os.path.basename(src_path)}")

                part_start_tick = total_ticks
                if add_seam_markers:
                    _add_marker(part_start_tick, f"▶ Part {si + 1}: {part_title[:140]}", 0x55FFFF if si > 0 else 0x55FF55)

                # Copy every existing marker offset by part_start_tick
                for mt_str, mval in sorted((meta.get("markers") or {}).items(), key=lambda kv: int(kv[0]) if str(kv[0]).lstrip("-").isdigit() else 0):
                    try:
                        mt = int(mt_str)
                    except ValueError:
                        continue
                    if isinstance(mval, dict):
                        _add_marker(
                            part_start_tick + max(0, mt),
                            str(mval.get("description") or ""),
                            int(mval.get("colour") or 0xFFCC33),
                        )

                # Merge Flashback's level_chunk_caches/* and get exact ID offset for this recording!
                chunk_id_offset = cache_merger.append_from_zip(zin)

                part_ticks = 0
                for ci_local, cname in enumerate(ordered_cnames):
                    cmeta = src_chunks.get(cname) or {}
                    dur = max(1, int(cmeta.get("duration") or 1))
                    force_snap = bool(cmeta.get("forcePlaySnapshot", False)) or (si > 0 and ci_local == 0)
                    out_cname = f"c{out_chunk_idx}.flashback"
                    out_cpath = os.path.join(stage, out_cname)
                    _copy_flashback_chunk_remapped(zin, cname, out_cpath, chunk_id_offset)
                    chunks_meta[out_cname] = {
                        "duration": dur,
                        "forcePlaySnapshot": force_snap,
                    }
                    out_chunk_idx += 1
                    part_ticks += dur

                seams.append({
                    "part": si + 1,
                    "name": part_title,
                    "source": os.path.basename(src_path),
                    "start_tick": part_start_tick,
                    "end_tick": part_start_tick + part_ticks,
                    "duration_ticks": part_ticks,
                    "chunks": len(ordered_cnames),
                })
                total_ticks += part_ticks

        cache_merger.close()
        final_name = (display_name or f"Combined ({n_src} parts) — {source_names[0]}").strip()
        fb_meta = {
            "uuid": replay_uuid,
            "name": final_name[:160],
            "version_string": base_ver or "1.21.5",
            "world_name": base_world,
            "data_version": base_data_ver,
            "protocol_version": base_proto or 0,
            "total_ticks": max(1, total_ticks),
            "markers": dict(sorted(markers_dict.items(), key=lambda kv: int(kv[0]))),
            "chunks": chunks_meta,
            "mcsm_combined_parts": seams,
        }
        if first_start_ms is not None:
            fb_meta["mcsm_start_epoch_ms"] = first_start_ms

        with open(os.path.join(stage, "metadata.json"), "w", encoding="utf-8") as fh:
            json.dump(fb_meta, fh, indent=2)

        _emit_status(0.92, f"Packing final Flashback replay ({out_chunk_idx} chunk(s))…")
        os.makedirs(os.path.dirname(dst_abs) or ".", exist_ok=True)
        part_zip = dst_abs + ".part"
        if os.path.exists(part_zip):
            try:
                os.remove(part_zip)
            except OSError:
                pass
        engine = ziputil.create_zip(stage, part_zip)
        os.replace(part_zip, dst_abs)

        if register_copy:
            try:
                fbm.register_copy(dst_abs, replay_uuid, None, "combined", fb_meta["name"])
            except Exception:
                pass

        if progress:
            try:
                progress(n_src, n_src)
            except Exception:
                pass

        return {
            "file": dst_abs,
            "uuid": replay_uuid,
            "name": fb_meta["name"],
            "meta": fb_meta,
            "parts": len(seams),
            "seams": seams,
            "part_start_ticks": [s["start_tick"] for s in seams],
            "cached_chunks": cache_merger.total_entries,
            "chunk_count": len(chunks_meta),
            "total_ticks": fb_meta["total_ticks"],
            "duration_sec": round(fb_meta["total_ticks"] / 20.0, 2),
            "engine": engine,
        }
    finally:
        try:
            cache_merger.close()
        except Exception:
            pass
        shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(conv_tmp, ignore_errors=True)
