"""One-Click Final Movie Assembler & Automatic YouTube Chapters Generator.

Takes an ordered Master Plan (Flashback exports, Split-Screen clips, End Credits Scrapbook MP4,
or any custom MP4 clips), normalizes resolution/FPS/loudness (-14 LUFS) with a Smart Clip Cache
so unchanged clips never re-encode, stitches the final YouTube-ready MP4, and automatically
generates ready-to-paste YouTube Chapter timestamps + Tracklist Credits.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Callable

from . import fbpanel, progress as prog_mod

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

TRANSITION_MODES: tuple[tuple[str, str], ...] = (
    ("cut", "Clean Cuts (Instant stream-copy concat)"),
    ("fade_black", "Brief Fade-to-Black at each cut (Cached & fast)"),
    ("crossfade", "Smooth Crossfade (xfade + acrossfade)"),
)


def _find_ffmpeg() -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool("ffmpeg")
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def _find_ffprobe() -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool("ffprobe")
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which("ffprobe")


def probe_clip(path: str) -> dict[str, Any]:
    """Return ``{duration_sec, width, height, fps, has_audio}`` for *path* via ffprobe."""
    out = {"duration_sec": 0.0, "width": 0, "height": 0, "fps": 0.0, "has_audio": False}
    ffp = _find_ffprobe()
    if not ffp or not path or not os.path.isfile(path):
        return out
    try:
        res = subprocess.run(
            [ffp, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=15, creationflags=_WIN_NO_WINDOW,
        )
        doc = json.loads(res.stdout or "{}")
        fmt = doc.get("format") or {}
        dur = float(fmt.get("duration") or 0.0)
        if dur > 0:
            out["duration_sec"] = round(dur, 3)
        for st in (doc.get("streams") or []):
            ct = st.get("codec_type")
            if ct == "video" and out["width"] == 0:
                out["width"] = int(st.get("width") or 0)
                out["height"] = int(st.get("height") or 0)
                rfr = str(st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1")
                if "/" in rfr:
                    a, b = rfr.split("/", 1)
                    if float(b or 0) > 0:
                        out["fps"] = round(float(a) / float(b), 2)
            elif ct == "audio":
                out["has_audio"] = True
    except Exception:
        pass
    return out


def _extract_output_mp4_hint(text: str) -> str:
    m = re.search(r"Output:\s*([^\r\n]+\.(?:mp4|mov|mkv|webm))", str(text or ""), re.IGNORECASE)
    if m:
        cand = m.group(1).strip().strip('"').strip("'")
        if os.path.isfile(cand):
            return cand
    return ""


def resolve_plan_clips(
    plan: dict[str, Any],
    *,
    panels: list[dict[str, Any]] | None = None,
    crossfade_sec: float = 0.0,
) -> list[dict[str, Any]]:
    """Resolve every Master Plan item to its linked/exported MP4 + exact probed timing."""
    if panels is None:
        try:
            panels = fbpanel.list_panels()
        except Exception:
            panels = []
    by_uuid = {str(p.get("uuid") or ""): p for p in (panels or []) if p.get("uuid")}

    resolved: list[dict[str, Any]] = []
    cursor = 0.0
    for idx, it in enumerate(plan.get("items") or [], 1):
        vp = str(it.get("clip_path") or "").strip()
        if not (vp and os.path.isfile(vp)):
            ru = str(it.get("replay_uuid") or "").strip()
            if ru and ru in by_uuid:
                ef = str(by_uuid[ru].get("exported_file") or "").strip()
                if ef and os.path.isfile(ef):
                    vp = ef
        if not (vp and os.path.isfile(vp)):
            hint = _extract_output_mp4_hint(it.get("camera_notes") or "") or _extract_output_mp4_hint(it.get("notes") or "")
            if hint:
                vp = hint

        exists = bool(vp and os.path.isfile(vp))
        info = probe_clip(vp) if exists else {"duration_sec": 0.0, "width": 0, "height": 0, "fps": 0.0, "has_audio": False}
        dur = float(info["duration_sec"]) if info["duration_sec"] > 0 else float(it.get("duration_sec") or 0.0)
        ov = min(float(crossfade_sec or 0.0), dur * 0.25) if (exists and resolved and resolved[-1]["exists"] and crossfade_sec > 0) else 0.0
        st_t = max(0.0, cursor - ov) if exists else cursor
        en_t = st_t + dur if exists else cursor

        resolved.append({
            "index": idx,
            "item_id": str(it.get("id") or ""),
            "act": str(it.get("act") or "Act I").strip(),
            "title": str(it.get("title") or f"Clip #{idx}").strip(),
            "kind": str(it.get("kind") or ""),
            "song_name": str(it.get("song_name") or "").strip(),
            "song_file": str(it.get("song_file") or "").strip(),
            "transition": str(it.get("transition") or "Continue song").strip(),
            "video_path": vp if exists else "",
            "exists": exists,
            "duration_sec": round(dur, 2),
            "width": info["width"],
            "height": info["height"],
            "fps": info["fps"],
            "has_audio": info["has_audio"],
            "movie_start_sec": round(st_t, 2),
            "movie_end_sec": round(en_t, 2),
        })
        if exists:
            cursor = en_t
    return resolved


def fmt_yt_ts(sec: float, *, force_hours: bool = False) -> str:
    s = max(0, int(round(sec)))
    h, rem = divmod(s, 3600)
    m, ss = divmod(rem, 60)
    if h > 0 or force_hours:
        return f"{h}:{m:02d}:{ss:02d}"
    return f"{m}:{ss:02d}"


def generate_youtube_description(
    plan: dict[str, Any],
    resolved_clips: list[dict[str, Any]],
    *,
    include_shot_chapters: bool = False,
    world_dir: str = "",
) -> str:
    """Build ready-to-paste YouTube Chapters + Music Tracklist Credits with exact timestamps."""
    active = [c for c in resolved_clips if c.get("exists")]
    if not active:
        active = list(resolved_clips)
    total_sec = max((float(c.get("movie_end_sec") or 0.0) for c in active), default=0.0)
    use_h = total_sec >= 3600.0

    # 1. Act chapters (guaranteed to start at 0:00 and keep >= 10s spacing per YouTube rules)
    act_chapters: list[tuple[float, str]] = []
    seen_acts: set[str] = set()
    for c in active:
        act = str(c.get("act") or "Main").strip()
        if act not in seen_acts:
            ts = 0.0 if not act_chapters else float(c.get("movie_start_sec") or 0.0)
            if not act_chapters or (ts - act_chapters[-1][0]) >= 10.0:
                act_chapters.append((ts, act))
                seen_acts.add(act)

    # Optional granular shot chapters
    shot_chapters: list[tuple[float, str]] = []
    if include_shot_chapters:
        for c in active:
            ts = 0.0 if not shot_chapters else float(c.get("movie_start_sec") or 0.0)
            if not shot_chapters or (ts - shot_chapters[-1][0]) >= 10.0:
                shot_chapters.append((ts, str(c.get("title") or "Clip").strip()))

    # 2. Music Tracklist (merge consecutive clips sharing the same song + include End Credits chained songs!)
    music_entries: list[tuple[float, str]] = []
    last_song = ""
    for c in active:
        sn = str(c.get("song_name") or "").strip()
        if sn and sn.lower() != last_song.lower():
            music_entries.append((float(c.get("movie_start_sec") or 0.0), sn))
            last_song = sn
        # If this clip is the Discord End Credits Scrapbook, append its exact chained song timestamps!
        if world_dir and ("end credits" in str(c.get("title") or "").lower() or c.get("kind") == "discord"):
            try:
                from . import credits_montage as cm_mod
                doc = cm_mod.load_picks(world_dir)
                spans, _tot = cm_mod.song_chain_timeline(doc.get("settings") or {})
                base_t = float(c.get("movie_start_sec") or 0.0)
                clip_dur = float(c.get("duration_sec") or 0.0)
                for sp in spans:
                    st_off = float(sp.get("timeline_start") or 0.0)
                    if clip_dur > 0 and st_off >= clip_dur - 1.0:
                        break
                    t_nm = str(sp.get("title") or "").strip()
                    if t_nm and t_nm.lower() != last_song.lower():
                        music_entries.append((base_t + st_off, t_nm))
                        last_song = t_nm
            except Exception:
                pass

    lines: list[str] = []
    plan_name = str(plan.get("name") or "Minecraft Server Montage").strip()
    lines.append(f"{plan_name} ({fmt_yt_ts(total_sec, force_hours=use_h)})")
    lines.append("")
    lines.append("Chapters:")
    chosen_chaps = shot_chapters if (include_shot_chapters and len(shot_chapters) >= 3) else act_chapters
    if not chosen_chaps:
        lines.append(f"{fmt_yt_ts(0.0, force_hours=use_h)} Intro")
    else:
        for ts, lbl in chosen_chaps:
            lines.append(f"{fmt_yt_ts(ts, force_hours=use_h)} {lbl}")

    if music_entries:
        lines.append("")
        lines.append("Music Used:")
        for ts, sn in music_entries:
            lines.append(f"{fmt_yt_ts(ts, force_hours=use_h)} — {sn}")

    return "\n".join(lines) + "\n"


def default_cache_dir(out_mp4: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(out_mp4)), "_mcsm_movie_cache")


def clear_movie_cache(cache_dir: str) -> int:
    if not cache_dir or not os.path.isdir(cache_dir):
        return 0
    n = 0
    for fn in os.listdir(cache_dir):
        if fn.endswith(".mp4"):
            try:
                os.remove(os.path.join(cache_dir, fn))
                n += 1
            except OSError:
                pass
    return n


def _run_ff(cmd: list[str], label: str) -> None:
    proc = subprocess.Popen(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", creationflags=_WIN_NO_WINDOW,
    )
    try:
        while proc.poll() is None:
            if prog_mod.is_cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise prog_mod.CancelledError("Final Movie Assembly cancelled.")
            try:
                proc.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                pass
        err = (proc.stderr.read() if proc.stderr else "") or ""
        if proc.returncode != 0:
            tail = "\n".join(err.strip().splitlines()[-12:])
            raise RuntimeError(f"{label} failed (exit {proc.returncode}): {tail}")
    finally:
        if proc.stderr:
            proc.stderr.close()


def assemble_final_movie(
    plan: dict[str, Any],
    resolved_clips: list[dict[str, Any]],
    out_mp4: str,
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
    transition_mode: str = "cut",
    crossfade_sec: float = 0.6,
    normalize_lufs: bool = True,
    use_cache: bool = True,
    cache_dir: str | None = None,
    include_shot_chapters: bool = False,
    world_dir: str = "",
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Assemble linked Master Plan clips into one unified YouTube-ready MP4 + Chapters .txt."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg was not found.")
    ready = [c for c in resolved_clips if c.get("exists") and os.path.isfile(str(c.get("video_path") or ""))]
    if not ready:
        raise RuntimeError("No linked video files found — link at least one exported MP4 clip first.")

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    cdir = cache_dir or default_cache_dir(out_abs)
    if use_cache:
        os.makedirs(cdir, exist_ok=True)

    fade_mode = (transition_mode == "fade_black")
    xfade_mode = (transition_mode == "crossfade" and len(ready) >= 2)
    xf_sec = max(0.2, min(2.0, float(crossfade_sec or 0.6))) if xfade_mode else 0.0

    total_steps = len(ready) + 2
    if say:
        say(f"Assembling {len(ready)} clip(s) into final movie ({width}x{height} @ {fps}fps, {transition_mode})…")
    prog_mod.report(0, total_steps, f"Preparing {len(ready)} clip(s)…")

    cache_hits = 0
    encoded_new = 0
    norm_paths: list[str] = []

    with tempfile.TemporaryDirectory(prefix="mcsm_assemble_") as tmp:
        for idx, clip in enumerate(ready, 1):
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("Final Movie Assembly cancelled.")
            vp = str(clip["video_path"])
            st_stat = os.stat(vp)
            dur = max(0.5, float(clip.get("duration_sec") or probe_clip(vp)["duration_sec"] or 5.0))
            do_fade_in = fade_mode and idx > 1
            do_fade_out = fade_mode and idx < len(ready)

            h = hashlib.blake2b(digest_size=12)
            h.update(
                f"v1|{os.path.normcase(os.path.abspath(vp))}|{st_stat.st_size}|{int(st_stat.st_mtime)}"
                f"|{width}x{height}|{fps}|lufs={int(normalize_lufs)}|fi={int(do_fade_in)}|fo={int(do_fade_out)}".encode("utf-8")
            )
            key = h.hexdigest()
            cached = os.path.join(cdir, f"clip_{key}.mp4")

            if use_cache and os.path.isfile(cached) and os.path.getsize(cached) > 2048:
                norm_paths.append(cached)
                cache_hits += 1
                prog_mod.report(idx, total_steps, f"Cached clip {idx}/{len(ready)}: {clip['title'][:36]}…")
                continue

            prog_mod.report(idx - 1, total_steps, f"Normalizing clip {idx}/{len(ready)}: {clip['title'][:36]}…")
            target_p = cached if use_cache else os.path.join(tmp, f"norm_{idx:03d}.mp4")
            part_p = target_p + ".part.mp4" if use_cache else target_p

            vf_parts = [
                f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
                f"fps={fps}",
                "setsar=1",
                "format=yuv420p",
            ]
            if do_fade_in and dur > 1.2:
                vf_parts.append("fade=t=in:st=0:d=0.45")
            if do_fade_out and dur > 1.2:
                vf_parts.append(f"fade=t=out:st={max(0.1, dur - 0.45):.3f}:d=0.45")

            has_aud = bool(clip.get("has_audio"))
            cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", vp]
            if not has_aud:
                cmd.extend(["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"])
                af_parts = ["aformat=sample_rates=48000:channel_layouts=stereo"]
                a_map = "1:a:0"
            else:
                af_parts = ["aformat=sample_rates=48000:channel_layouts=stereo"]
                if normalize_lufs and dur >= 2.5:
                    af_parts.append("loudnorm=I=-14:TP=-1.5:LRA=11")
                if do_fade_in and dur > 1.2:
                    af_parts.append("afade=t=in:st=0:d=0.45")
                if do_fade_out and dur > 1.2:
                    af_parts.append(f"afade=t=out:st={max(0.1, dur - 0.45):.3f}:d=0.45")
                a_map = "0:a:0"

            cmd.extend([
                "-map", "0:v:0", "-map", a_map,
                "-vf", ",".join(vf_parts),
                "-af", ",".join(af_parts),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
                "-shortest",
                part_p,
            ])
            _run_ff(cmd, f"Normalize clip {idx}/{len(ready)}")
            if use_cache:
                os.replace(part_p, cached)
            norm_paths.append(target_p)
            encoded_new += 1
            if say:
                say(f"  Prepared clip {idx}/{len(ready)}: {clip['title']} ({dur:.1f}s)")

        if prog_mod.is_cancelled():
            raise prog_mod.CancelledError("Final Movie Assembly cancelled.")
        prog_mod.report(len(ready), total_steps, f"Stitching {len(norm_paths)} clip(s) into final MP4…")

        out_part = out_abs + ".part.mp4"
        if xfade_mode and len(norm_paths) >= 2:
            # Chain xfade + acrossfade across normalized clips
            cmd_fin = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
            norm_durs = []
            for np in norm_paths:
                cmd_fin.extend(["-i", np])
                norm_durs.append(max(1.0, float(probe_clip(np)["duration_sec"] or 5.0)))
            fc: list[str] = []
            cur_v = "0:v"
            cur_a = "0:a"
            cum_d = norm_durs[0]
            for i in range(1, len(norm_paths)):
                d_ov = min(xf_sec, norm_durs[i] * 0.3, cum_d * 0.3)
                off = max(0.05, cum_d - d_ov)
                nv = f"vx{i}"
                na = f"ax{i}"
                fc.append(f"[{cur_v}][{i}:v]xfade=transition=fade:duration={d_ov:.3f}:offset={off:.3f}[{nv}]")
                fc.append(f"[{cur_a}][{i}:a]acrossfade=d={d_ov:.3f}:c1=tri:c2=tri[{na}]")
                cur_v = nv
                cur_a = na
                cum_d = off + norm_durs[i]
            cmd_fin.extend([
                "-filter_complex", ";".join(fc),
                "-map", f"[{cur_v}]", "-map", f"[{cur_a}]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "320k",
                "-movflags", "+faststart",
                out_part,
            ])
        else:
            # Instant zero-loss stream-copy concat!
            concat_txt = os.path.join(tmp, "concat.txt")
            with open(concat_txt, "w", encoding="utf-8") as fh:
                for np in norm_paths:
                    esc = np.replace("\\", "/").replace("'", "'\\''")
                    fh.write(f"file '{esc}'\n")
            cmd_fin = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_txt,
                "-c", "copy",
                "-movflags", "+faststart",
                out_part,
            ]

        _run_ff(cmd_fin, "Final Movie Stitch")
        os.replace(out_part, out_abs)

    # Save exact YouTube Chapters & Tracklist .txt right beside the final MP4!
    yt_txt = generate_youtube_description(
        plan, resolved_clips, include_shot_chapters=include_shot_chapters, world_dir=world_dir,
    )
    yt_path = os.path.splitext(out_abs)[0] + " — YouTube Chapters & Tracklist.txt"
    with open(yt_path, "w", encoding="utf-8") as fh:
        fh.write(yt_txt)

    final_info = probe_clip(out_abs)
    size_mb = os.path.getsize(out_abs) / (1024 * 1024) if os.path.isfile(out_abs) else 0.0
    prog_mod.report(total_steps, total_steps, "Done!")
    if say:
        say(
            f"Final Movie Assembled: {out_abs} ({size_mb:.1f} MB, {fmt_yt_ts(final_info['duration_sec'])}, "
            f"{cache_hits} cached / {encoded_new} encoded) + Chapters saved to {os.path.basename(yt_path)}"
        )
    return {
        "out_path": out_abs,
        "chapters_path": yt_path,
        "chapters_text": yt_txt,
        "clips": len(ready),
        "cache_hits": cache_hits,
        "encoded_new": encoded_new,
        "duration_sec": round(float(final_info["duration_sec"]), 1),
        "size_mb": round(size_mb, 2),
    }
