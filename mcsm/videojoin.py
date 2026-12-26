"""Join the videos exported from a timelapse's Flashback copies into one, optionally with music.

A build that spans several recording files becomes several Flashback copies ("... (timelapse 2 of 9)"),
each exported on its own. :func:`join` puts the exported videos one after another with ffmpeg (found on
this PC, never downloaded):

- order: by the "(timelapse n of N)" in the file names when every file has one, otherwise in the order
  given (the app's file picker sorts them by name, so oldest-first names work too);
- videos with the same size, frame rate and codec are joined without re-encoding (fast, no quality
  loss); otherwise they are re-encoded to the first video's size and frame rate;
- music (optional) replaces the sound: it starts at *music_start* seconds into the song, loops if the
  song is shorter than the video, and fades out over the last 2 seconds;
- a **transition** at each cut (:data:`TRANSITIONS`): a hard cut, or one of ffmpeg's ``xfade`` effects
  (cross-fade, dip to black/white, whip blur, block wipe, wipes, slides, zoom, circle). A transition
  overlaps the two clips by its length, so the joined video is that much shorter; the videos' own sound
  cross-fades too. Any transition means re-encoding (all clips are brought to the first one's size and
  frame rate).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from .videotext import find_tool, video_duration

FADE_S = 2.0
DEFAULT_LENGTH = 0.6            # seconds a transition takes
# name -> (label, ffmpeg xfade transition or None for a hard cut, its own length or None for the chosen one)
TRANSITIONS = {
    "cut": ("Cut (no transition)", None, 0.0),
    "fade": ("Cross-fade", "fade", None),
    "dip_black": ("Dip to black", "fadeblack", None),
    "dip_white": ("Dip to white", "fadewhite", None),
    "whip": ("Whip blur (fast, sideways blur)", "hblur", 0.3),
    "blocks": ("Block wipe (pixels)", "pixelize", None),
    "wipe_left": ("Wipe to the left", "wipeleft", None),
    "wipe_right": ("Wipe to the right", "wiperight", None),
    "slide_left": ("Slide to the left", "slideleft", None),
    "slide_up": ("Slide up", "slideup", None),
    "zoom": ("Zoom in", "zoomin", None),
    "circle": ("Circle open", "circleopen", None),
    "dissolve": ("Dissolve", "dissolve", None),
}


def transition_names() -> list[tuple[str, str]]:
    """``[(name, label)]`` for menus."""
    return [(k, v[0]) for k, v in TRANSITIONS.items()]


def _cuts(n: int, transitions, length: float) -> list[tuple[str, str | None, float]]:
    """One ``(name, xfade, seconds)`` per cut between *n* clips: *transitions* is one name for all, or a
    list (one per cut; missing ones are cuts)."""
    if n < 2:
        return []
    names = [transitions] * (n - 1) if isinstance(transitions, str) or transitions is None else list(transitions)
    names = (names + ["cut"] * (n - 1))[:n - 1]
    out = []
    for name in names:
        name = name or "cut"
        if name not in TRANSITIONS:
            raise ValueError(f"unknown transition '{name}' (choose from {', '.join(TRANSITIONS)})")
        _label, xf, own = TRANSITIONS[name]
        out.append((name, xf, 0.0 if xf is None else float(own if own is not None else length)))
    return out
_PART = re.compile(r"\(timelapse (\d+) of (\d+)\)", re.IGNORECASE)


def ordered(paths: list[str]) -> list[str]:
    """The videos in timelapse order (see the module docstring)."""
    nums = [_PART.search(os.path.basename(p)) for p in paths]
    if paths and all(nums):
        return [p for _n, p in sorted(zip((int(n.group(1)) for n in nums), paths), key=lambda q: q[0])]
    return list(paths)


def _streams(probe: str, path: str) -> dict:
    out = subprocess.run([probe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate",
                          "-of", "json", path], capture_output=True, text=True, timeout=60, check=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    info = {"audio": False}
    for st in json.loads(out).get("streams", []):
        if st.get("codec_type") == "video" and "video" not in info:
            info["video"] = (st.get("codec_name"), st.get("width"), st.get("height"), st.get("r_frame_rate"))
        elif st.get("codec_type") == "audio":
            info["audio"] = True
    return info


def plan(paths: list[str], transitions=None, length: float = DEFAULT_LENGTH) -> dict:
    """What :func:`join` would do: ``{"order", "copy", "seconds", "audio", "cuts", ...}`` (needs ffprobe)."""
    probe = find_tool("ffprobe")
    if not probe:
        raise ValueError("ffprobe (part of ffmpeg) was not found on this PC: install ffmpeg first")
    if not paths:
        raise ValueError("no videos chosen")
    order = ordered(paths)
    infos = [_streams(probe, p) for p in order]
    if any("video" not in i for i in infos):
        bad = [os.path.basename(p) for p, i in zip(order, infos) if "video" not in i]
        raise ValueError(f"not a video: {', '.join(bad)}")
    durations = [video_duration(p) or 0.0 for p in order]
    cuts = _cuts(len(order), transitions, length)
    for i, (name, xf, d) in enumerate(cuts):               # a transition can't be longer than the clips it joins
        if xf and d > 0.9 * min(durations[i], durations[i + 1]):
            cuts[i] = (name, xf, round(0.9 * min(durations[i], durations[i + 1]), 3))
    smooth = any(xf for _n, xf, _d in cuts)
    return {"order": order, "copy": len({i["video"] for i in infos}) == 1 and not smooth,
            "seconds": sum(durations) - sum(d for _n, _x, d in cuts), "durations": durations, "cuts": cuts,
            "audio": all(i["audio"] for i in infos), "size": infos[0]["video"][1:3], "fps": infos[0]["video"][3]}


def command(p: dict, out: str, music: str | None = None, music_start: float = 0.0, list_file: str = "") -> list[str]:
    """The ffmpeg command for plan *p* (the concat list is written to *list_file* by :func:`join`)."""
    ff = find_tool("ffmpeg") or "ffmpeg"
    total = p["seconds"]
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error"]
    if p["copy"]:
        cmd += ["-f", "concat", "-safe", "0", "-i", list_file]
    else:
        for v in p["order"]:
            cmd += ["-i", v]
    n = 1 if p["copy"] else len(p["order"])
    if music:
        cmd += ["-stream_loop", "-1", "-ss", f"{max(0.0, music_start):g}", "-i", music]
    if p["copy"]:
        cmd += ["-map", "0:v"]
        vcodec = ["-c:v", "copy"]
    else:
        w, h = p["size"]
        fps = p["fps"] or "30"
        graph = "".join(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                        f"fps={fps},setsar=1,format=yuv420p,settb=AVTB[v{i}];" for i in range(n))
        # the clips one after another: a hard cut joins them, a transition overlaps them by its length
        cur, length = "[v0]", p["durations"][0]
        audio_chain = not music and p["audio"]
        if audio_chain:                                    # the same sound format, so the sounds can join
            graph += "".join(f"[{i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}];"
                             for i in range(n))
        acur = "[a0]"
        for i in range(1, n):
            _name, xf, d = p["cuts"][i - 1]
            nxt = f"[j{i}]"
            if xf:
                graph += f"{cur}[v{i}]xfade=transition={xf}:duration={d:.3f}:offset={max(0.0, length - d):.3f}{nxt};"
                length += p["durations"][i] - d
            else:
                graph += f"{cur}[v{i}]concat=n=2:v=1:a=0{nxt};"
                length += p["durations"][i]
            cur = nxt
            if audio_chain:
                anext = f"[ja{i}]"
                graph += (f"{acur}[a{i}]acrossfade=d={d:.3f}{anext};" if xf
                          else f"{acur}[a{i}]concat=n=2:v=0:a=1{anext};")
                acur = anext
        cmd += ["-filter_complex", graph.rstrip(";"), "-map", cur]
        if audio_chain:
            cmd += ["-map", acur, "-c:a", "aac", "-b:a", "192k"]
        vcodec = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
    if music:
        fade = max(0.0, total - FADE_S)
        cmd += ["-map", f"{n}:a", "-af", f"afade=t=out:st={fade:.3f}:d={FADE_S:g}", "-c:a", "aac", "-b:a", "192k"]
    elif p["copy"] and p["audio"]:
        cmd += ["-map", "0:a", "-c:a", "copy"]
    elif not (not p["copy"] and p["audio"]):
        cmd += ["-an"]
    if total:
        cmd += ["-t", f"{total:.3f}"]
    return cmd + vcodec + ["-movflags", "+faststart", out]


def join(paths: list[str], out: str, music: str | None = None, music_start: float = 0.0, say=print,
         transitions=None, length: float = DEFAULT_LENGTH) -> dict:
    """Join *paths* into *out* (with *transitions* at the cuts: one name or one per cut); returns the plan."""
    p = plan(paths, transitions, length)
    if not find_tool("ffmpeg"):
        raise ValueError("ffmpeg was not found on this PC: install ffmpeg first")
    if os.path.abspath(out) in {os.path.abspath(v) for v in p["order"]}:
        raise ValueError("the joined video would overwrite one of the parts: choose another name")
    why = "with transitions" if any(x for _n, x, _d in p["cuts"]) else "they differ in size or frame rate"
    say(f"Joining {len(p['order'])} videos ({'without re-encoding' if p['copy'] else 're-encoding: ' + why})"
        + (f" with music from {os.path.basename(music)}" if music else "") + "…")
    for i, v in enumerate(p["order"], 1):
        say(f"  {i}. {os.path.basename(v)}")
        if i < len(p["order"]) and p["cuts"][i - 1][1]:
            name, _x, d = p["cuts"][i - 1]
            say(f"     {TRANSITIONS[name][0].lower()}, {d:g} s")
    fd, lst = tempfile.mkstemp(suffix=".txt", prefix="mcsm-join-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for v in p["order"]:
                fh.write("file '" + os.path.abspath(v).replace("\\", "/").replace("'", "'\\''") + "'\n")
        res = subprocess.run(command(p, out, music, music_start, lst), capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if res.returncode != 0:
            raise ValueError("ffmpeg failed: " + (res.stderr.strip().splitlines() or ["unknown error"])[-1])
    finally:
        try:
            os.remove(lst)
        except OSError:
            pass
    say(f"Done: {out}")
    return p


def _escape_drawtext(text: str) -> str:
    return (str(text).replace("\\", "\\\\").replace(":", "\\:")
            .replace("'", "\\'").replace("%", "\\%").replace("\n", " "))


def render_montage(clips: list[dict], out: str, songs: list[dict] | None = None, *,
                   transition_length: float = DEFAULT_LENGTH, say=print) -> dict:
    """Render a multi-clip, multi-song montage with per-clip trims, per-cut transitions,
    automatic resolution/fps normalization across Minecraft versions, and continuous chapter songs.

    Each item in *clips*: ``{"video": path, "trim_start": 0.0, "trim_end": None,
    "game_volume": 1.0, "transition": "fade", "title": "..."}``.
    Each item in *songs*: ``{"file": path, "start_clip": 0, "end_clip": None, "offset": 0.0,
    "volume": 0.9, "fade_in": 1.0, "fade_out": 2.0, "loop": True}``.
    """
    probe = find_tool("ffprobe")
    ff = find_tool("ffmpeg")
    if not probe or not ff:
        raise ValueError("ffmpeg and ffprobe are required to render a montage: install ffmpeg first")
    valid = [c for c in clips if c.get("video") and os.path.isfile(c["video"])]
    if not valid:
        raise ValueError("no exported video clips found to render")
    out_abs = os.path.abspath(out)
    if out_abs in {os.path.abspath(c["video"]) for c in valid}:
        raise ValueError("the output video would overwrite one of the input clips: choose another filename")

    infos = [_streams(probe, c["video"]) for c in valid]
    if any("video" not in i for i in infos):
        bad = [os.path.basename(c["video"]) for c, i in zip(valid, infos) if "video" not in i]
        raise ValueError(f"not a video: {', '.join(bad)}")

    raw_durs = [video_duration(c["video"]) or 0.0 for c in valid]
    trims: list[tuple[float, float]] = []
    durations: list[float] = []
    for c, raw_d in zip(valid, raw_durs):
        ts = max(0.0, float(c.get("trim_start") or 0.0))
        te_raw = c.get("trim_end")
        te = raw_d if (te_raw is None or te_raw == "") else min(raw_d, float(te_raw))
        if te <= ts + 0.05:
            ts, te = 0.0, max(0.1, raw_d)
        trims.append((ts, te))
        durations.append(max(0.1, te - ts))

    trans_list = [c.get("transition") or "cut" for c in valid[:-1]]
    cuts = _cuts(len(valid), trans_list, transition_length)
    for i, (name, xf, d) in enumerate(cuts):
        if xf and d > 0.85 * min(durations[i], durations[i + 1]):
            cuts[i] = (name, xf, round(0.85 * min(durations[i], durations[i + 1]), 3))

    # Compute exact timeline span of each clip after transition overlaps
    clip_spans: list[tuple[float, float]] = []
    cursor = 0.0
    for i, dur in enumerate(durations):
        start_t = cursor
        end_t = start_t + dur
        clip_spans.append((start_t, end_t))
        if i < len(cuts):
            _nm, xf, d = cuts[i]
            cursor = end_t - (d if xf else 0.0)
        else:
            cursor = end_t
    total = max(0.1, clip_spans[-1][1])

    w, h = infos[0]["video"][1:3]
    fps = infos[0]["video"][3] or "60"
    active_songs = [s for s in (songs or []) if s.get("file") and os.path.isfile(s["file"])]

    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error"]
    for c, (ts, te) in zip(valid, trims):
        if ts > 0.001:
            cmd += ["-ss", f"{ts:.3f}"]
        cmd += ["-t", f"{(te - ts):.3f}", "-i", os.path.abspath(c["video"])]

    n_clips = len(valid)
    for s in active_songs:
        if s.get("loop", True):
            cmd += ["-stream_loop", "-1"]
        off = max(0.0, float(s.get("offset") or 0.0))
        if off > 0.001:
            cmd += ["-ss", f"{off:.3f}"]
        cmd += ["-i", os.path.abspath(s["file"])]

    parts: list[str] = []
    for i in range(n_clips):
        parts.append(
            f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1,format=yuv420p,settb=AVTB[v{i}]"
        )
        gvol = max(0.0, min(2.0, float(valid[i].get("game_volume", 1.0))))
        if infos[i]["audio"] and gvol > 0.001:
            parts.append(
                f"[{i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={gvol:.3f},atrim=duration={durations[i]:.3f},asetpts=PTS-STARTPTS[a{i}]"
            )
        else:
            parts.append(
                f"anullsrc=r=48000:cl=stereo,atrim=duration={durations[i]:.3f},asetpts=PTS-STARTPTS[a{i}]"
            )

    vcur, acur, length = "[v0]", "[a0]", durations[0]
    for i in range(1, n_clips):
        _nm, xf, d = cuts[i - 1]
        vnxt, anxt = f"[jv{i}]", f"[ja{i}]"
        if xf:
            parts.append(f"{vcur}[v{i}]xfade=transition={xf}:duration={d:.3f}:offset={max(0.0, length - d):.3f}{vnxt}")
            parts.append(f"{acur}[a{i}]acrossfade=d={d:.3f}{anxt}")
            length += durations[i] - d
        else:
            parts.append(f"{vcur}[v{i}]concat=n=2:v=1:a=0{vnxt}")
            parts.append(f"{acur}[a{i}]concat=n=2:v=0:a=1{anxt}")
            length += durations[i]
        vcur, acur = vnxt, anxt

    # Mix continuous chapter songs over the joined game audio
    if active_songs:
        mix_labels = [acur]
        for si, s in enumerate(active_songs):
            inp = n_clips + si
            sc = max(0, min(n_clips - 1, int(s.get("start_clip") or 0)))
            ec_raw = s.get("end_clip")
            ec = n_clips - 1 if (ec_raw is None or ec_raw == "") else max(sc, min(n_clips - 1, int(ec_raw)))
            t0 = clip_spans[sc][0]
            t1 = clip_spans[ec][1]
            span = max(0.2, t1 - t0)
            vol = max(0.0, min(2.0, float(s.get("volume", 0.9))))
            fi = max(0.0, min(span * 0.45, float(s.get("fade_in", 1.0))))
            fo = max(0.0, min(span * 0.45, float(s.get("fade_out", 2.0))))
            chain = [
                f"aresample=48000",
                f"aformat=sample_fmts=fltp:channel_layouts=stereo",
                f"atrim=duration={span:.3f}",
                f"asetpts=PTS-STARTPTS",
                f"volume={vol:.3f}",
            ]
            if fi > 0.02:
                chain.append(f"afade=t=in:st=0:d={fi:.3f}")
            if fo > 0.02:
                chain.append(f"afade=t=out:st={max(0.0, span - fo):.3f}:d={fo:.3f}")
            delay_ms = int(round(t0 * 1000.0))
            if delay_ms > 0:
                chain.append(f"adelay={delay_ms}|{delay_ms}")
            lbl = f"[ms{si}]"
            parts.append(f"[{inp}:a]" + ",".join(chain) + lbl)
            mix_labels.append(lbl)
        parts.append(
            "".join(mix_labels) + f"amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[aout]"
        )
        afinal = "[aout]"
    else:
        afinal = acur

    say(f"Rendering montage: {n_clips} clip(s), {len(active_songs)} chapter song(s), {total:.1f}s total…")
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)
    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", vcur, "-map", afinal,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "320k",
        "-t", f"{total:.3f}",
        "-movflags", "+faststart",
        out_abs,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if res.returncode != 0:
        raise ValueError("ffmpeg montage render failed: " + (res.stderr.strip().splitlines() or ["unknown error"])[-1])
    say(f"Done: {out_abs}")
    return {
        "output": out_abs,
        "seconds": round(total, 3),
        "clips": n_clips,
        "songs": len(active_songs),
        "clip_spans": [(round(a, 3), round(b, 3)) for a, b in clip_spans],
        "size": (w, h),
        "fps": fps,
    }
