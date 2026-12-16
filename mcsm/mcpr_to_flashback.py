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

from . import flashback as fbm
from . import ziputil

FLASHBACK_MAGIC = -679417724  # 0xD780E884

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
        "unsup_play": frozenset({
            3, 4, 11, 12, 15, 16, 17, 18, 19, 21, 22, 23, 24, 26, 27, 28,
            33, 35, 38, 45, 48, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61,
            65, 67, 68, 69, 78, 86, 87, 88, 89, 104, 111, 113, 116, 119,
            120, 121, 122, 123, 126, 129, 130,
        }),
    },
}

_ACTIONS = (
    "flashback:action/configuration_packet",  # 0
    "flashback:action/game_packet",           # 1
    "flashback:action/next_tick",             # 2
)
_ACT_CONFIG = 0
_ACT_GAME = 1
_ACT_NEXT_TICK = 2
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
    progress: Callable[[int, int], None] | None = None,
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

    max_end_ms = int(round(max_end_sec * 1000)) if (max_end_sec is not None and max_end_sec > 0) else None
    replay_uuid = new_uuid or str(uuid_mod.uuid4())

    stage = tempfile.mkdtemp(prefix="mcsm-mcpr2fb-")
    try:
        header_buf = bytearray()
        header_buf += struct.pack(">i", FLASHBACK_MAGIC)
        header_buf += _encode_varint(len(_ACTIONS))
        for act_name in _ACTIONS:
            header_buf += _encode_mc_string(act_name)

        snap_buf = bytearray()
        data_tmp = os.path.join(stage, "data.tmp")

        state = "LOGIN"
        in_snapshot = True
        current_tick = 0
        packets_written = 0
        packets_skipped = 0
        last_ts_ms = 0
        trimmed = False

        extra_files: dict[str, bytes] = {}

        with zipfile.ZipFile(src_mcpr, "r") as zin:
            tmcpr_info = zin.getinfo("recording.tmcpr")
            total_bytes = max(1, int(tmcpr_info.file_size or 1))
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
            pack_u32 = struct.Struct(">I").pack
            unpack_hdr = struct.Struct(">ii").unpack

            with zin.open(tmcpr_info, "r") as rfh, open(data_tmp, "wb", buffering=1024 * 1024) as dfh:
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

                    if progress and bytes_read >= next_prog:
                        next_prog = bytes_read + 2 * 1024 * 1024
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
                    pid = _read_varint_bytes(pkt[:5])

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
                        packets_written += 1
                        continue

                    # state == "PLAY"
                    if pid == start_config_pid:
                        state = "CONFIG"
                        packets_skipped += 1
                        continue
                    if pid in unsup_play:
                        packets_skipped += 1
                        continue
                    if pid == bundle_pid and plen <= 1:
                        packets_skipped += 1
                        continue

                    if in_snapshot:
                        # The very first Play packet (Login / JoinGame 0x2b) finishes the initial snapshot.
                        snap_buf += b"\x01" + pack_u32(plen) + pkt
                        packets_written += 1
                        if pid == play_login_pid:
                            in_snapshot = False
                            dfh.write(_NEXT_TICK_BYTES)
                            current_tick = 1
                        continue

                    target_tick = max(1, ts_ms // 50)
                    if target_tick > current_tick:
                        gap = target_tick - current_tick
                        # Cap insane clock jumps (shouldn't happen, guards corrupt timestamps)
                        if gap > 20 * 60 * 60:
                            gap = 1
                        dfh.write(_NEXT_TICK_BYTES * gap)
                        current_tick += gap

                    dfh.write(b"\x01" + pack_u32(plen) + pkt)
                    packets_written += 1

        if in_snapshot:
            # Recording ended before a Play Login packet arrived (degenerate/empty recording)
            with open(data_tmp, "ab") as dfh:
                dfh.write(_NEXT_TICK_BYTES)
            current_tick = max(1, current_tick)

        total_ticks = max(1, current_tick)

        # Assemble c0.flashback = header + snapshot_len + snapshot + data
        c0_path = os.path.join(stage, "c0.flashback")
        with open(c0_path, "wb", buffering=1024 * 1024) as out_f:
            out_f.write(header_buf)
            out_f.write(struct.pack(">I", len(snap_buf)))
            out_f.write(snap_buf)
            with open(data_tmp, "rb", buffering=1024 * 1024) as dfh:
                shutil.copyfileobj(dfh, out_f, 1024 * 1024)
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
            "chunks": {
                "c0.flashback": {
                    "duration": total_ticks,
                    "forcePlaySnapshot": False,
                },
            },
            "mcsm_converted_from_mcpr": os.path.basename(src_mcpr),
            "mcsm_source_path": os.path.abspath(src_mcpr),
        }
        if source_player:
            fb_meta["mcsm_source_player"] = source_player
        if trimmed and max_end_sec is not None:
            fb_meta["mcsm_trimmed_end_sec"] = round(float(max_end_sec), 2)

        with open(os.path.join(stage, "metadata.json"), "w", encoding="utf-8") as fh:
            json.dump(fb_meta, fh, indent=2)

        for rel, raw in extra_files.items():
            with open(os.path.join(stage, rel), "wb") as fh:
                fh.write(raw)

        # Pack into dst_zip using 7-Zip (or ZIP64 fallback)
        os.makedirs(os.path.dirname(os.path.abspath(dst_zip)), exist_ok=True)
        part_zip = dst_zip + ".part"
        if os.path.exists(part_zip):
            try:
                os.remove(part_zip)
            except OSError:
                pass
        engine = ziputil.create_zip(stage, part_zip)
        os.replace(part_zip, dst_zip)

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
            "duration_sec": round(total_ticks / 20.0, 2),
            "packets_written": packets_written,
            "packets_skipped": packets_skipped,
            "trimmed": trimmed,
            "trimmed_end_sec": round(float(max_end_sec), 2) if trimmed and max_end_sec else None,
            "engine": engine,
        }
    finally:
        shutil.rmtree(stage, ignore_errors=True)
