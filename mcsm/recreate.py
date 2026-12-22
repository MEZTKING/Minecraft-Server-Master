"""Re-create missing-footage Minecraft moments (no recording required).

Provides two non-destructive ways to bring moments without Flashback / ReplayMod footage into your
year-in-review movie:

1. **Instant Cinematic Re-creation Clip (``.mp4``)**:
   Combines nearby Discord screenshots (from ``<world>/discord/media/``) or custom images (with smooth
   Ken Burns zoom/pan) or a stylized dark cinematic memory card + authentic Minecraft-style event/chat
   feed + optional advancement/death toast + optional soundtrack via ``ffmpeg`` (1080p H.264 + AAC).
2. **In-Game Flashback World Stage (Singleplayer Copy)**:
   Copies the closest server backup save (never modifying the backup!) into the matching MC-version
   PrismLauncher Flashback instance's ``saves/`` folder, extracts exact player ``(X, Y, Z)`` &
   dimension from ``playerdata/<uuid>.dat``, writes a chronological ``RECREATION_SCRIPT.txt`` +
   ready-to-paste ``/tp`` command, and optionally launches PrismLauncher so you can film a live
   re-enactment or stationary pan in Flashback.

Pure Python standard library + ``ffmpeg`` + internal ``mcsm`` helpers; originals are never modified.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from typing import Callable

from . import copyright_test as cpy
from . import discord_timeline as dt_mod
from . import flashback as fbm
from . import nbt
from . import progress as prog_mod

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

STYLE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("ken_burns", "Screenshots Ken Burns (Discord / Custom Images)"),
    ("cinematic_dark", "Cinematic Dark Memory Card (No Image Needed)"),
    ("archival_gold", "Archival Gold / Minecraft History Card"),
)

_DIM_NAMES = {
    "minecraft:overworld": "minecraft:overworld",
    "minecraft:the_nether": "minecraft:the_nether",
    "minecraft:the_end": "minecraft:the_end",
    0: "minecraft:overworld",
    -1: "minecraft:the_nether",
    1: "minecraft:the_end",
}


def _find_ffmpeg() -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool("ffmpeg")
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def _safe_filename(name: str, max_len: int = 56) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(name or "Moment")).strip()
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or "Moment")[:max_len].strip(" .")


def _escape_drawtext(text: str, max_len: int = 86) -> str:
    s = str(text or "")
    # Normalize unicode symbols that may miss glyphs in Windows fonts
    s = s.replace("—", "-").replace("–", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    s = s.replace("\\", "/").replace(":", " -").replace("'", "").replace("%", "pct").replace(";", ",")
    s = re.sub(r"[\r\n\t]+", " ", s)
    return s.strip()[:max_len]


def _font_arg(bold: bool = False) -> str:
    if os.name == "nt":
        cands = (
            (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeui.ttf")
            if bold else
            (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf")
        )
        for cand in cands:
            if os.path.isfile(cand):
                return "fontfile='" + cand.replace("\\", "/").replace(":", "\\:") + "':"
    return ""


def _mono_font_arg() -> str:
    if os.name == "nt":
        for cand in (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\lucon.ttf", r"C:\Windows\Fonts\segoeui.ttf"):
            if os.path.isfile(cand):
                return "fontfile='" + cand.replace("\\", "/").replace(":", "\\:") + "':"
    return _font_arg(False)


def _moment_ts_ms(moment: dict) -> int:
    try:
        st = float(moment.get("start") or 0)
        return int(st if st > 1e11 else st * 1000.0)
    except (TypeError, ValueError):
        return 0


def find_nearby_discord_images(world_dir: str, ts_ms: int, *, window_days: float = 3.0, limit: int = 12) -> list[dict]:
    """Return local Discord screenshot images closest in time to *ts_ms* (within *window_days*, expanding to 14d)."""
    if not world_dir or not ts_ms:
        return []
    try:
        store = dt_mod.load_store(world_dir)
    except Exception:
        return []
    ddir = dt_mod.discord_dir(world_dir)
    msgs = store.get("messages") or []
    if not msgs:
        return []

    def _collect(max_delta_ms: float) -> list[dict]:
        found: list[dict] = []
        seen: set[str] = set()
        for msg in msgs:
            mts = int(msg.get("ts_ms") or 0)
            if not mts:
                continue
            delta = abs(mts - ts_ms)
            if delta > max_delta_ms:
                continue
            for att in msg.get("attachments") or []:
                if not isinstance(att, dict) or att.get("kind") != "image":
                    continue
                rel = str(att.get("file") or "")
                if not rel:
                    continue
                fp = os.path.abspath(os.path.join(ddir, rel))
                if not os.path.isfile(fp):
                    continue
                k = os.path.normcase(fp)
                if k in seen:
                    continue
                seen.add(k)
                is_gif = fp.lower().endswith(".gif")
                found.append({
                    "path": fp,
                    "name": att.get("name") or os.path.basename(fp),
                    "author": msg.get("author") or "",
                    "caption": (msg.get("content") or "").strip(),
                    "ts_ms": mts,
                    "delta_hours": round(delta / 3600000.0, 1),
                    "is_gif": is_gif,
                    "date_str": datetime.fromtimestamp(mts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M"),
                })
        # Prefer actual static Minecraft screenshots (.png/.jpg) ahead of reaction .gifs
        found.sort(key=lambda x: (1 if x.get("is_gif") else 0, x["delta_hours"], x["ts_ms"]))
        return found[:limit]

    hits = _collect(window_days * 86400000.0)
    if not hits and window_days < 14.0:
        hits = _collect(14.0 * 86400000.0)
    return hits


def find_closest_backup(world_dir: str, ts_ms: int) -> dict | None:
    """Find the closest server backup folder in ``<world_dir>/backups/`` to *ts_ms*."""
    if not world_dir:
        return None
    broot = os.path.join(world_dir, "backups")
    if not os.path.isdir(broot):
        return None
    cands: list[dict] = []
    for name in sorted(os.listdir(broot)):
        bdir = os.path.join(broot, name)
        if not os.path.isdir(bdir):
            continue
        meta_p = os.path.join(bdir, "mcsm-backup.json")
        meta: dict = {}
        if os.path.isfile(meta_p):
            try:
                with open(meta_p, encoding="utf-8") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                meta = {}
        snap_ms = int(meta.get("snapshot_ms") or 0)
        if not snap_ms:
            m_dt = re.match(r"(\d{4}-\d{2}-\d{2})[ T_](\d{2})-(\d{2})", name)
            if m_dt:
                try:
                    dt_obj = datetime.strptime(f"{m_dt.group(1)} {m_dt.group(2)}:{m_dt.group(3)}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
                    snap_ms = int(dt_obj.timestamp() * 1000)
                except ValueError:
                    pass
        lvl = str(meta.get("level_name") or "").strip()
        wsave = None
        for cand_sub in ([lvl] if lvl else []) + ["Main_world", "world"]:
            cp = os.path.join(bdir, cand_sub)
            if os.path.isdir(cp) and os.path.isfile(os.path.join(cp, "level.dat")):
                wsave = cp
                lvl = cand_sub
                break
        if not wsave:
            continue
        cands.append({
            "backup_name": name,
            "backup_dir": bdir,
            "world_save_dir": wsave,
            "level_name": lvl,
            "version": str(meta.get("version") or ""),
            "seed": meta.get("seed"),
            "snapshot_ms": snap_ms,
        })
    if not cands:
        return None
    if not ts_ms:
        best = cands[0]
        best["delta_days"] = 0.0
        return best

    # Prefer the earliest backup on/after ts_ms if within 21 days (so builds from that moment exist!), else nearest overall
    after = [c for c in cands if c["snapshot_ms"] >= ts_ms and (c["snapshot_ms"] - ts_ms) <= 21 * 86400000]
    if after:
        best = min(after, key=lambda c: c["snapshot_ms"] - ts_ms)
    else:
        best = min(cands, key=lambda c: abs((c["snapshot_ms"] or 0) - ts_ms))
    best["delta_days"] = round(((best["snapshot_ms"] or ts_ms) - ts_ms) / 86400000.0, 1)
    return best


def _load_uuid_map(backup_dir: str, data=None) -> dict[str, str]:
    """Map lower-case player names -> dashed UUID strings from *data* and backup ``usercache.json``."""
    out: dict[str, str] = {}
    if data is not None and getattr(data, "players", None):
        for p in data.players.values():
            uid = str(getattr(p, "uuid", "") or "").strip()
            if not uid:
                continue
            for nm in [getattr(p, "name", "")] + list(getattr(p, "names_seen", []) or []):
                if nm:
                    out[nm.lower()] = uid
    for fname in ("usercache.json", "ops.json", "whitelist.json"):
        fp = os.path.join(backup_dir, fname)
        if os.path.isfile(fp):
            try:
                with open(fp, encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, list):
                    for rec in raw:
                        if isinstance(rec, dict) and rec.get("name") and rec.get("uuid"):
                            out.setdefault(str(rec["name"]).lower(), str(rec["uuid"]))
            except (OSError, ValueError):
                pass
    return out


def read_player_coords(backup_info: dict | None, players: list[str], data=None) -> list[dict]:
    """Extract exact ``(x, y, z)`` and dimension from backup ``playerdata/<uuid>.dat`` + spawn fallback."""
    if not backup_info or not os.path.isdir(backup_info.get("world_save_dir") or ""):
        return []
    wsave = backup_info["world_save_dir"]
    bdir = backup_info["backup_dir"]
    umap = _load_uuid_map(bdir, data=data)
    pdir = os.path.join(wsave, "playerdata")
    results: list[dict] = []

    for pname in players or []:
        uid = umap.get((pname or "").lower())
        if not uid or not os.path.isdir(pdir):
            continue
        dat = os.path.join(pdir, f"{uid}.dat")
        if not os.path.isfile(dat):
            continue
        try:
            root = nbt.load(dat)
            pos = root.get("Pos") if isinstance(root, dict) else None
            dim_raw = root.get("Dimension", "minecraft:overworld") if isinstance(root, dict) else "minecraft:overworld"
            dim = _DIM_NAMES.get(dim_raw, str(dim_raw or "minecraft:overworld"))
            if isinstance(pos, list) and len(pos) >= 3:
                x, y, z = round(float(pos[0]), 1), round(float(pos[1]), 1), round(float(pos[2]), 1)
                results.append({
                    "player": pname,
                    "uuid": uid,
                    "x": x, "y": y, "z": z,
                    "dimension": dim,
                    "tp_cmd": f"/execute in {dim} run tp @s {int(round(x))} {int(round(y))} {int(round(z))}",
                })
        except Exception:
            continue

    # Always append world spawn fallback from level.dat
    ld = os.path.join(wsave, "level.dat")
    if os.path.isfile(ld):
        try:
            root = nbt.load(ld)
            d = root.get("Data") if isinstance(root, dict) else {}
            if isinstance(d, dict) and "SpawnX" in d:
                sx, sy, sz = int(d.get("SpawnX", 0)), int(d.get("SpawnY", 70)), int(d.get("SpawnZ", 0))
                results.append({
                    "player": "World Spawn",
                    "uuid": "",
                    "x": float(sx), "y": float(sy), "z": float(sz),
                    "dimension": "minecraft:overworld",
                    "tp_cmd": f"/execute in minecraft:overworld run tp @s {sx} {sy} {sz}",
                })
        except Exception:
            pass
    return results


def build_event_script(moment: dict) -> list[dict]:
    """Build clean chronological event lines (with relative ``offset_sec``) for overlay & script export."""
    raw_evs = list(moment.get("events") or [])
    if not raw_evs:
        return [{
            "offset_sec": 0.0,
            "kind": "moment",
            "player": ", ".join(moment.get("players") or []),
            "text": str(moment.get("title") or "Server Moment"),
            "display": str(moment.get("title") or "Server Moment"),
        }]
    raw_evs.sort(key=lambda e: float(e.get("t") or 0))
    t0 = float(raw_evs[0].get("t") or 0)
    out: list[dict] = []
    for e in raw_evs:
        et = float(e.get("t") or t0)
        off_s = max(0.0, (et - t0) / 1000.0)
        kind = str(e.get("kind") or "event")
        who = str(e.get("player") or "").strip()
        txt = str(e.get("text") or "").strip()
        if kind == "chat":
            disp = f"<{who}> {txt}" if (who and not txt.startswith("<")) else txt
        elif kind == "advancement":
            disp = f"[Advancement] {txt}" if txt else f"[Advancement] {who}"
        elif kind == "death":
            disp = f"[Death] {txt}" if txt else f"[Death] {who}"
        elif kind == "first_join":
            disp = f"[First Join] {who} joined the server for the first time!"
        else:
            disp = txt or who or "Server event"
        out.append({
            "offset_sec": round(off_s, 1),
            "kind": kind,
            "player": who,
            "text": txt,
            "display": disp,
        })
    return out


def gather_moment_context(world_dir: str, moment: dict, data=None) -> dict:
    """Gather all re-creation ingredients for *moment*: Discord images, closest backup, coords & event script."""
    ts_ms = _moment_ts_ms(moment)
    date_label = (
        datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        if ts_ms else ""
    )
    images = find_nearby_discord_images(world_dir, ts_ms) if world_dir else []
    backup = find_closest_backup(world_dir, ts_ms) if world_dir else None
    coords = read_player_coords(backup, list(moment.get("players") or []), data=data)
    script = build_event_script(moment)

    # Pick toast badge if an advancement or death occurred in this moment
    toast_kind = ""
    toast_title = ""
    toast_sub = ""
    for ev in script:
        if ev["kind"] == "advancement":
            toast_kind = "advancement"
            toast_title = "Advancement Made!"
            m_b = re.search(r"\[(.+?)\]", ev["text"])
            toast_sub = m_b.group(1) if m_b else ev["text"]
            break
    if not toast_kind:
        for ev in script:
            if ev["kind"] == "death":
                toast_kind = "death"
                toast_title = "Server Death"
                toast_sub = ev["text"]
                break
    if not toast_kind:
        for ev in script:
            if ev["kind"] == "first_join":
                toast_kind = "first_join"
                toast_title = "New Player Joined!"
                toast_sub = ev["player"] or ev["text"]
                break

    # Best matching Flashback PrismLauncher instance for the backup's MC version
    want_mc = (backup.get("version") if backup else "") or str(moment.get("mc") or "")
    instances = fbm.flashback_folders()
    matched_inst = None
    if want_mc:
        matched_inst = next((fb for fb in instances if (fb.get("mc") or "") == want_mc), None)
    if matched_inst is None and instances:
        matched_inst = next((fb for fb in instances if "flashback" in (fb.get("name") or "").lower()), instances[0])

    return {
        "ts_ms": ts_ms,
        "date_label": date_label,
        "discord_images": images,
        "backup": backup,
        "coords": coords,
        "script": script,
        "toast": {"kind": toast_kind, "title": toast_title, "sub": toast_sub},
        "matched_instance": matched_inst,
        "all_instances": instances,
    }


def render_recreation_video(
    moment: dict,
    out_mp4: str,
    *,
    style: str = "ken_burns",
    images: list[str] | None = None,
    duration_sec: float = 16.0,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    title_override: str = "",
    subtitle_override: str = "",
    date_label: str = "",
    script_lines: list[dict] | None = None,
    toast: dict | None = None,
    show_badge: bool = True,
    show_chat_feed: bool = True,
    song_path: str = "",
    song_offset_sec: float = 0.0,
    song_volume: float = 0.70,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Render a ready-to-edit 1080p H.264 + AAC cinematic Re-creation MP4 clip via ``ffmpeg``."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to render a re-creation clip.")

    valid_imgs = [os.path.abspath(p) for p in (images or []) if p and os.path.isfile(p)]
    dur = max(4.0, min(90.0, float(duration_sec)))
    fps_i = max(24, min(60, int(fps)))
    w_i, h_i = int(width), int(height)
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)) or ".", exist_ok=True)

    title_txt = _escape_drawtext(title_override or moment.get("title") or "Server Memory", max_len=66)
    players = ", ".join(moment.get("players") or [])
    sub_txt = _escape_drawtext(subtitle_override or (f"Players: {players}" if players else "Main_world Archive"), max_len=78)
    ts_ms = _moment_ts_ms(moment)
    if not date_label and ts_ms:
        date_label = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%d %b %Y  %H:%M")
    date_txt = _escape_drawtext(date_label, max_len=40)

    ev_lines = list(script_lines) if script_lines is not None else build_event_script(moment)
    fb_bold = _font_arg(True)
    fb_reg = _font_arg(False)
    fb_mono = _mono_font_arg()

    stage = tempfile.mkdtemp(prefix="mcsm-recreate-")
    part_mp4 = out_mp4 + ".part.mp4"
    try:
        # 1. Build base visual backdrop video (either Ken Burns image montage or stylized backdrop)
        base_mp4 = os.path.join(stage, "base.mp4")
        if style == "ken_burns" and valid_imgs:
            if progress:
                progress(f"Animating {len(valid_imgs)} screenshot(s) with Ken Burns motion…")
            per_img = dur / len(valid_imgs)
            seg_files: list[str] = []
            for idx_i, img_p in enumerate(valid_imgs[:6]):
                prog_mod.report(idx_i, len(valid_imgs[:6]) + 1, f"Animating screenshot {idx_i + 1}/{len(valid_imgs[:6])}…")
                seg = os.path.join(stage, f"kb_{idx_i:02d}.mp4")
                frames_n = max(1, int(round(per_img * fps_i)))
                ext_low = os.path.splitext(img_p)[1].lower()
                if ext_low == ".gif":
                    # Animated GIFs use the gif demuxer (-ignore_loop 0), NOT image2's -loop 1
                    vf_gif = (
                        f"scale={w_i}:{h_i}:force_original_aspect_ratio=increase,"
                        f"crop={w_i}:{h_i},setsar=1,fps={fps_i},format=yuv420p"
                    )
                    cmd = [
                        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                        "-ignore_loop", "0", "-i", img_p,
                        "-vf", vf_gif, "-t", f"{per_img:.3f}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                        seg,
                    ]
                else:
                    # Normalize non-standard image formats (e.g. .webp/.avif) to PNG first so image2 -loop 1 never fails
                    src_img = img_p
                    if ext_low not in (".png", ".jpg", ".jpeg", ".bmp"):
                        norm_png = os.path.join(stage, f"norm_{idx_i:02d}.png")
                        nr = prog_mod.run_cancellable(
                            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", img_p, "-frames:v", "1", norm_png],
                            timeout=30, creationflags=_WIN_NO_WINDOW,
                        )
                        if nr.returncode == 0 and os.path.isfile(norm_png):
                            src_img = norm_png
                    # Gentle alternating slow zoom-in / pan so every screenshot feels alive
                    if idx_i % 2 == 0:
                        zp = f"zoompan=z='min(zoom+0.0006,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames_n}:s={w_i}x{h_i}:fps={fps_i}"
                    else:
                        zp = f"zoompan=z='if(lte(zoom,1.0),1.14,max(1.0,zoom-0.0006))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames_n}:s={w_i}x{h_i}:fps={fps_i}"
                    vf_img = (
                        f"scale={w_i}:{h_i}:force_original_aspect_ratio=increase,"
                        f"crop={w_i}:{h_i},setsar=1,{zp},format=yuv420p"
                    )
                    cmd = [
                        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                        "-loop", "1", "-i", src_img,
                        "-vf", vf_img, "-t", f"{per_img:.3f}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                        seg,
                    ]
                res = prog_mod.run_cancellable(cmd, timeout=120, creationflags=_WIN_NO_WINDOW)
                if (res.returncode != 0 or not os.path.isfile(seg)) and ext_low == ".gif":
                    # Fallback for quirky GIFs: extract first frame to PNG and animate via image2
                    norm_png = os.path.join(stage, f"gif_fb_{idx_i:02d}.png")
                    nr = prog_mod.run_cancellable(
                        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", img_p, "-frames:v", "1", norm_png],
                        timeout=30, creationflags=_WIN_NO_WINDOW,
                    )
                    if nr.returncode == 0 and os.path.isfile(norm_png):
                        res = prog_mod.run_cancellable(
                            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", norm_png,
                             "-vf", f"scale={w_i}:{h_i}:force_original_aspect_ratio=increase,crop={w_i}:{h_i},setsar=1,fps={fps_i},format=yuv420p",
                             "-t", f"{per_img:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", seg],
                            timeout=120, creationflags=_WIN_NO_WINDOW,
                        )
                if res.returncode != 0 or not os.path.isfile(seg):
                    raise RuntimeError(f"Failed animating screenshot '{os.path.basename(img_p)}': {res.stderr.strip()[:220]}")
                seg_files.append(seg)

            if len(seg_files) == 1:
                shutil.copy2(seg_files[0], base_mp4)
            else:
                clist = os.path.join(stage, "concat.txt")
                with open(clist, "w", encoding="utf-8") as fh:
                    for sf in seg_files:
                        fh.write("file '" + sf.replace("\\", "/").replace("'", "'\\''") + "'\n")
                res = prog_mod.run_cancellable(
                    [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                     "-f", "concat", "-safe", "0", "-i", clist, "-c", "copy", base_mp4],
                    timeout=120, creationflags=_WIN_NO_WINDOW,
                )
                if res.returncode != 0 or not os.path.isfile(base_mp4):
                    raise RuntimeError(f"Failed joining animated screenshots: {res.stderr.strip()[:220]}")
            bg_input = ["-i", base_mp4]
            darken_alpha = 0.42
            accent = "#38bdf8"
        else:
            bg_col = "#14110e" if style == "archival_gold" else "#0f1520"
            accent = "#f59e0b" if style == "archival_gold" else "#58a6ff"
            bg_input = ["-f", "lavfi", "-i", f"color=c={bg_col}:s={w_i}x{h_i}:r={fps_i}:d={dur:.3f}"]
            darken_alpha = 0.0

        # 2. Compose authentic Minecraft cinematic overlay filtergraph
        if progress:
            progress("Compositing title banner, Minecraft event log & audio…")

        vfs: list[str] = []
        if darken_alpha > 0:
            vfs.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=black@{darken_alpha:.2f}:t=fill")

        # Subtle accent top bar + bottom dark gradient band
        vfs.append(f"drawbox=x=0:y=0:w=iw:h=6:color={accent}@0.95:t=fill")
        vfs.append(f"drawbox=x=0:y=ih*0.60:w=iw:h=ih*0.40:color=black@0.55:t=fill")

        # Top-left RE-CREATION badge + date
        if show_badge:
            vfs.append(f"drawbox=x=48:y=36:w=228:h=42:color={accent}@0.88:t=fill")
            vfs.append(f"drawtext={fb_bold}text='RE-CREATION':fontcolor=#0b0f17:fontsize=24:x=68:y=46")
            if date_txt:
                vfs.append(f"drawbox=x=288:y=36:w=320:h=42:color=black@0.62:t=fill")
                vfs.append(f"drawtext={fb_reg}text='{date_txt}':fontcolor=#e6edf3:fontsize=22:x=306:y=47")
        elif date_txt:
            vfs.append(f"drawbox=x=48:y=36:w=320:h=42:color=black@0.62:t=fill")
            vfs.append(f"drawtext={fb_reg}text='{date_txt}':fontcolor=#e6edf3:fontsize=22:x=66:y=47")

        # Top-right Minecraft-style Advancement / Death Toast (slides in smoothly from 1.2s to 7.5s)
        if toast and toast.get("title"):
            t_col = "#f59e0b" if toast.get("kind") == "advancement" else ("#ef4444" if toast.get("kind") == "death" else "#38bdf8")
            tt1 = _escape_drawtext(toast["title"], max_len=36)
            tt2 = _escape_drawtext(toast.get("sub") or "", max_len=44)
            t_end = min(dur - 0.6, 8.0)
            en = f"between(t,1.0,{t_end:.2f})"
            vfs.append(f"drawbox=x=iw-520:y=34:w=472:h=86:color=#1e222b@0.92:t=fill:enable='{en}'")
            vfs.append(f"drawbox=x=iw-520:y=34:w=8:h=86:color={t_col}@1.0:t=fill:enable='{en}'")
            vfs.append(f"drawtext={fb_bold}text='{tt1}':fontcolor={t_col}:fontsize=24:x=w-496:y=44:enable='{en}'")
            if tt2:
                vfs.append(f"drawtext={fb_reg}text='{tt2}':fontcolor=#ffffff:fontsize=21:x=w-496:y=78:enable='{en}'")

        # Main centered-upper Title & Subtitle
        title_y = int(h_i * (0.28 if show_chat_feed else 0.42))
        vfs.append(f"drawtext={fb_bold}text='{title_txt}':fontcolor=#ffffff:fontsize=54:shadowcolor=black@0.75:shadowx=3:shadowy=3:x=(w-text_w)/2:y={title_y}")
        if sub_txt:
            vfs.append(f"drawtext={fb_reg}text='{sub_txt}':fontcolor=#cbd5e1:fontsize=28:shadowcolor=black@0.7:shadowx=2:shadowy=2:x=(w-text_w)/2:y={title_y + 72}")

        # Bottom-left live timed Minecraft Chat / Event Feed
        if show_chat_feed and ev_lines:
            shown_evs = ev_lines[:6]
            box_h = 34 + len(shown_evs) * 38
            box_y = h_i - box_h - 42
            vfs.append(f"drawbox=x=48:y={box_y}:w=iw-96:h={box_h}:color=black@0.68:t=fill")
            vfs.append(f"drawbox=x=48:y={box_y}:w=6:h={box_h}:color={accent}@0.95:t=fill")
            span_avail = max(2.0, dur - 3.5)
            step = span_avail / max(1, len(shown_evs))
            for idx_e, ev in enumerate(shown_evs):
                t_show = 0.8 + idx_e * min(1.8, step)
                txt_e = _escape_drawtext(ev.get("display") or ev.get("text") or "", max_len=92)
                col_e = (
                    "#fbbf24" if ev.get("kind") == "advancement"
                    else "#f87171" if ev.get("kind") == "death"
                    else "#34d399" if ev.get("kind") == "first_join"
                    else "#f1f5f9"
                )
                ly = box_y + 18 + idx_e * 38
                vfs.append(
                    f"drawtext={fb_mono}text='{txt_e}':fontcolor={col_e}:fontsize=24:"
                    f"x=72:y={ly}:enable='gte(t,{t_show:.2f})'"
                )

        # Clean fade-in & fade-out on video
        vfs.append(f"fade=t=in:st=0:d=0.6,fade=t=out:st={max(0.5, dur - 0.8):.2f}:d=0.8")
        vf_full = ",".join(vfs)

        # 3. Audio input (optional soundtrack or silent stereo bed)
        has_song = bool(song_path and os.path.isfile(song_path))
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"] + bg_input
        if has_song:
            ss = max(0.0, float(song_offset_sec))
            vol = max(0.05, min(1.5, float(song_volume)))
            cmd += ["-ss", f"{ss:.2f}", "-t", f"{dur:.3f}", "-i", os.path.abspath(song_path)]
            af = f"volume={vol:.3f},afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.5, dur - 1.5):.2f}:d=1.5,apad=whole_dur={dur:.3f}"
        else:
            cmd += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            af = "anull"

        cmd += [
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", vf_full,
            "-af", af,
            "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            part_mp4,
        ]
        prog_mod.report(None, None, "Compositing final re-creation MP4…")
        res = prog_mod.run_cancellable(cmd, timeout=240, creationflags=_WIN_NO_WINDOW)
        if res.returncode != 0 or not os.path.isfile(part_mp4):
            raise RuntimeError(f"Failed rendering re-creation MP4: {res.stderr.strip()[:280]}")
        os.replace(part_mp4, out_mp4)
        return {
            "video": os.path.abspath(out_mp4),
            "duration_sec": round(dur, 1),
            "size_mb": round(os.path.getsize(out_mp4) / (1024 * 1024), 2),
            "used_images": len(valid_imgs) if style == "ken_burns" else 0,
            "has_song": has_song,
        }
    finally:
        if os.path.exists(part_mp4):
            try:
                os.remove(part_mp4)
            except OSError:
                pass
        shutil.rmtree(stage, ignore_errors=True)


def stage_flashback_world(
    world_dir: str,
    moment: dict,
    *,
    instance_info: dict,
    data=None,
    launch: bool = True,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Copy the closest world backup safely into a Flashback instance's ``saves/`` folder for live filming."""
    ctx = gather_moment_context(world_dir, moment, data=data)
    backup = ctx.get("backup")
    if not backup:
        raise FileNotFoundError("No server backup with a world save was found in this library.")
    fb_dir = str(instance_info.get("path") or "")
    if not fb_dir:
        raise ValueError("Choose a valid PrismLauncher Flashback instance first.")
    mc_dir = os.path.dirname(fb_dir.rstrip("\\/"))
    saves_dir = os.path.join(mc_dir, "saves")
    os.makedirs(saves_dir, exist_ok=True)

    date_tag = (ctx["date_label"][:10] if ctx["date_label"] else "archive")
    folder_name = _safe_filename(f"MCSM Re-create {date_tag} - {moment.get('title') or 'Moment'}", max_len=60)
    dst = os.path.join(saves_dir, folder_name)
    n = 2
    while os.path.exists(dst):
        dst = os.path.join(saves_dir, f"{folder_name} ({n})")
        n += 1

    if progress:
        progress(f"Copying closest backup ({backup['backup_name']}, MC {backup['version'] or '?'}) to saves…")

    def _ignore(_d, names):
        prog_mod.check()
        return [x for x in names if x.lower() == "session.lock"]

    try:
        shutil.copytree(backup["world_save_dir"], dst, ignore=_ignore)
    except prog_mod.Cancelled:
        shutil.rmtree(dst, ignore_errors=True)
        raise

    # Write a clear Re-creation Script & teleport cheat-sheet right inside the staged world folder
    coords = ctx["coords"]
    tp_cmd = coords[0]["tp_cmd"] if coords else "/gamemode spectator"
    script_lines = [
        f"MCSM RE-CREATION STAGE — {moment.get('title') or 'Moment'}",
        "=" * 72,
        f"Moment date/time:  {ctx['date_label'] or '?'}",
        f"Staged backup:     {backup['backup_name']} (MC {backup['version'] or '?'}, {backup['delta_days']:+.1f} days from moment)",
        f"Flashback instance:{instance_info.get('name') or mc_dir}",
        f"Original backup:   UNTOUCHED ({backup['world_save_dir']})",
        "",
        "STEP-BY-STEP FILMING GUIDE:",
        "1. Open Singleplayer -> select this world copy.",
        "2. Press ESC -> Open to LAN -> Allow Commands: ON (if cheats aren't enabled), or switch to Spectator.",
        f"3. Paste teleport command:  {tp_cmd}",
        "4. Press your Flashback Start Recording key, film your re-enactment or stationary pan, then stop recording.",
        "5. Edit & add music/lyrics/3D captions in Flashback Studio like any normal replay!",
        "",
        "PLAYER LOCATIONS FROM THIS BACKUP:",
    ]
    for c in coords:
        script_lines.append(f"  - {c['player']:18s}: {c['tp_cmd']}")
    script_lines += ["", "EXACT SERVER LOG EVENTS FROM THIS MOMENT:"]
    for ev in ctx["script"]:
        script_lines.append(f"  +{ev['offset_sec']:5.1f}s  {ev['display']}")
    script_path = os.path.join(dst, "RECREATION_SCRIPT.txt")
    with open(script_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(script_lines) + "\n")

    started_msg = ""
    if launch:
        inst_name = instance_info.get("name") or ""
        try:
            res = fbm.launch_prism_instance(inst_name) if hasattr(fbm, "launch_prism_instance") else None
            if isinstance(res, dict) and res.get("message"):
                started_msg = res["message"]
        except Exception:
            started_msg = ""
        if not started_msg and inst_name:
            # Fallback direct PrismLauncher launch
            for cand in (
                os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs", "PrismLauncher", "prismlauncher.exe"),
                r"C:\Program Files\PrismLauncher\prismlauncher.exe",
                shutil.which("prismlauncher") or "",
            ):
                if cand and os.path.isfile(cand):
                    subprocess.Popen([cand, "--launch", inst_name], creationflags=_WIN_NO_WINDOW)
                    started_msg = f"Launched {inst_name} in PrismLauncher!"
                    break

    return {
        "save_dir": dst,
        "save_name": os.path.basename(dst),
        "script_path": script_path,
        "backup_name": backup["backup_name"],
        "mc_version": backup["version"],
        "instance": instance_info.get("name") or "",
        "tp_cmd": tp_cmd,
        "coords": coords,
        "started": started_msg,
    }
