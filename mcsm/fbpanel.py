"""What the Flashback add-on's panel shows for each recording: written by the app, read and edited inside Flashback.

For every recording in a Flashback's ``replays`` folder that the loaded server knows (by its id; the app's copies
by their original's id, or the original's file name), the app writes ``<flashback>/mcsm/<recording id>.json``:

``{"version": 2, "replay": id, "name": ..., "file": ..., "copy": true/false,
  "events": [{"tick", "kind", "player", "text"}],
  "moments": [{"tick", "end_tick", "title", "score"}],
  "music": {"file", "wav", "name", "bpm", "first_beat", "start", "offset", "until", "volume", "beats": [...]},
  "captions": [{"id", "text", "x", "y", "z", "yaw", "pitch", "roll", "facing", "size", "colour",
                "shadow", "glow", "background", "opacity", "start_tick", "end_tick", "anim", "anim_sec", "fade_out_sec"}]}``

Ticks count from the start of the recording (20 per second), like Flashback's timeline.
- **Events & moments**: clicking one in Flashback jumps straight there.
- **Captions**: live client-side ``TextDisplay`` entities anchored in 3D space (``facing: "fixed"`` by default so
  they stay put in the world instead of following the camera), rendered in both preview and Flashback video export.
- **Music**: played in Flashback synced to export video time (un-warped during timelapses) with clickable beats.
Your original recordings and edits are never modified by this module: refreshing events preserves any captions
and music you already created in Flashback.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid as uuid_mod
import wave
import zipfile
from datetime import datetime, timezone

from . import flashback as fbm
from . import models as m

KINDS = (m.EV_JOIN, m.EV_LEAVE, m.EV_CHAT, m.EV_DEATH, m.EV_ADVANCEMENT)
VERSION = 2

STATUS_OPTIONS = ("", "Planned", "Editing", "Nearly Done", "Exported", "Done")

MARKER_CATEGORIES = (
    "Highlight", "Funny", "Build", "Fight", "Story", "Music", "Cut / Skip", "Note",
)
MARKER_COLOURS = {
    "Highlight": "#FFCC33",
    "Funny": "#55EE66",
    "Build": "#33CCFF",
    "Fight": "#FF4444",
    "Story": "#BB66FF",
    "Music": "#FF8833",
    "Cut / Skip": "#99A3B2",
    "Note": "#F0F4FF",
}

_KF_LABELS = {
    "CAMERA": ("Camera", "Cam"),
    "CAMERA_ORBIT": ("Camera Orbit", "Orbit"),
    "TRACK_ENTITY": ("Track Entity", "Track"),
    "CAMERA_SHAKE": ("Camera Shake", "Shake"),
    "FOV": ("FOV", "FOV"),
    "SPEED": ("Speed", "Speed"),
    "TICKRATE": ("Speed", "Speed"),
    "TIMELAPSE": ("Timelapse", "Timelapse"),
    "TIME_OF_DAY": ("Time of Day", "Time"),
    "FREEZE": ("Freeze", "Freeze"),
    "AUDIO": ("Audio", "Audio"),
    "BLOCK_OVERRIDE": ("Block Override", "Block"),
}
_KF_ORDER = (
    "CAMERA", "CAMERA_ORBIT", "TRACK_ENTITY", "CAMERA_SHAKE",
    "FOV", "SPEED", "TICKRATE", "TIMELAPSE", "TIME_OF_DAY", "FREEZE", "AUDIO", "BLOCK_OVERRIDE",
)

CAPTION_DEFAULTS = {
    "group": "",
    "text": "New caption",
    "x": 0.0,
    "y": 70.0,
    "z": 0.0,
    "yaw": 0.0,
    "pitch": 0.0,
    "roll": 0.0,
    "facing": "fixed",          # anchored in the world by default (never follows camera unless changed)
    "size": 3.0,
    "colour": "#FFFFFF",
    "shadow": True,
    "glow": True,
    "background": 0,            # 0 = transparent; or ARGB signed int e.g. 0x60000000
    "opacity": 1.0,
    "start_tick": 0,
    "end_tick": -1,             # -1 = until the end of the recording
    "anim": "fade",             # none, fade, pop, rise, slam, bounce, flip
    "anim_sec": 0.4,
    "fade_out_sec": 0.4,
}


def _stem(name: str) -> str:
    """A recording's file name without the app's copy suffix: "2026-05-24--18-49-45 (text).zip" -> "2026-05-24--18-49-45"."""
    base = os.path.splitext(os.path.basename(name))[0]
    for _ in range(3):
        cut = fbm._COPY_FILE.search(base + ".zip")
        if not cut:
            break
        base = base[:cut.start()]
    return base.split(" (")[0] if " (" in base else base


def panel_path(flashback_dir: str, uid: str) -> str:
    """Path to the sidecar JSON for recording *uid* inside *flashback_dir*."""
    return os.path.join(fbm.mcsm_dir(flashback_dir), f"{uid}.json")


def read_panel(flashback_dir: str, uid: str) -> dict:
    """Read an existing sidecar JSON, or an empty skeleton if missing/corrupt."""
    p = panel_path(flashback_dir, uid)
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            return d
    except (OSError, ValueError):
        pass
    return {"version": VERSION, "replay": uid, "events": [], "moments": [], "music": None, "captions": []}


def save_panel(flashback_dir: str, uid: str, doc: dict) -> str:
    """Atomically write the sidecar JSON for *uid*."""
    p = panel_path(flashback_dir, uid)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out = {**doc, "version": VERSION, "replay": uid}
    out.setdefault("events", [])
    out.setdefault("moments", [])
    out.setdefault("markers", [])
    out.setdefault("captions", [])
    out.setdefault("groups", [])
    out.setdefault("songs", [])
    out.setdefault("note", "")
    out.setdefault("status", "")
    out.setdefault("exported_file", "")
    try:
        out["seq_order"] = max(0, min(999, int(out.get("seq_order") or 0)))
    except (TypeError, ValueError):
        out["seq_order"] = 0
    if "music" not in out:
        out["music"] = None
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    os.replace(p + ".part", p)
    return p


def default_caption(text: str = "New caption", x: float = 0.0, y: float = 70.0, z: float = 0.0, **extra) -> dict:
    """Create a normalized world-anchored caption entry (defaults to ``facing='fixed'``)."""
    cap = {**CAPTION_DEFAULTS, "id": extra.pop("id", None) or uuid_mod.uuid4().hex[:8],
           "text": str(text), "x": float(x), "y": float(y), "z": float(z)}
    for k, v in extra.items():
        if k in CAPTION_DEFAULTS:
            cap[k] = v
    if cap["facing"] not in ("fixed", "vertical", "center"):
        cap["facing"] = "fixed"
    return cap


def add_caption(flashback_dir: str, uid: str, caption: dict) -> dict:
    """Append (or replace by id) a caption in *uid*'s sidecar JSON and return it."""
    doc = read_panel(flashback_dir, uid)
    cap = default_caption(**caption)
    caps = [c for c in (doc.get("captions") or []) if c.get("id") != cap["id"]]
    caps.append(cap)
    doc["captions"] = caps
    save_panel(flashback_dir, uid, doc)
    return cap


def _ensure_pcm_wav(song_path: str, flashback_dir: str) -> tuple[str, float | None]:
    """Return ``(wav_path, duration_seconds)`` usable by Java's built-in Sound API.

    If *song_path* is already a 16-bit PCM WAV, returns it directly (copied into ``mcsm/audio/`` only if
    conversion is needed). Otherwise converts via ``ffmpeg`` into ``<flashback>/mcsm/audio/<hash>.wav``.
    """
    src = os.path.abspath(song_path)
    try:
        with wave.open(src, "rb") as wf:
            if wf.getcomptype() == "NONE" and wf.getsampwidth() in (1, 2):
                dur = wf.getnframes() / float(max(1, wf.getframerate()))
                return src, dur
    except (wave.Error, EOFError, OSError):
        pass

    from . import videotext as vt
    ffmpeg = vt.find_tool("ffmpeg") or shutil.which("ffmpeg")
    if not ffmpeg:
        return src, None

    st = os.stat(src)
    key = hashlib.sha1(f"{src}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "replace")).hexdigest()[:16]
    audio_dir = os.path.join(fbm.mcsm_dir(flashback_dir), "audio")
    os.makedirs(audio_dir, exist_ok=True)
    wav_dst = os.path.join(audio_dir, f"{key}.wav")
    if not os.path.isfile(wav_dst):
        part = wav_dst + ".part.wav"
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
               "-ac", "2", "-ar", "44100", "-sample_fmt", "s16", part]
        res = subprocess.run(cmd, capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if res.returncode != 0 or not os.path.isfile(part):
            if os.path.exists(part):
                os.remove(part)
            return src, None
        os.replace(part, wav_dst)
    dur = None
    try:
        with wave.open(wav_dst, "rb") as wf:
            dur = wf.getnframes() / float(max(1, wf.getframerate()))
    except (wave.Error, EOFError, OSError):
        pass
    return wav_dst, dur


def build_music_entry(song_path: str, flashback_dir: str, *, bpm: float | None = None,
                      first_beat: float | None = None, start: float = 0.0, offset: float = 0.0,
                      until: float | None = None, volume: float = 1.0, beats_per_bar: int = 4,
                      max_seconds: float | None = None) -> dict:
    """Analyse *song_path* (tempo + beat grid) and prepare a PCM WAV for Flashback playback."""
    from . import music as mus
    src = os.path.abspath(song_path)
    if not os.path.isfile(src):
        raise FileNotFoundError(f"song not found: {song_path}")
    wav_path, dur = _ensure_pcm_wav(src, flashback_dir)
    detect_src = wav_path if os.path.isfile(wav_path) else src
    if bpm is None:
        try:
            grid = mus.detect_beats(detect_src)
            bpm = round(grid.bpm, 2)
            if first_beat is None:
                first_beat = round(grid.first_beat, 3)
            if dur is None:
                dur = grid.song_length
        except Exception:
            bpm = 120.0
            first_beat = 0.0 if first_beat is None else first_beat
    else:
        bpm = float(bpm)
        first_beat = 0.0 if first_beat is None else float(first_beat)

    # Beat times in video seconds (export-time seconds from start of scene/replay)
    # song_t = first_beat + k * period; video_t = start + (song_t - offset)
    grid = mus.BeatGrid(bpm=bpm, first_beat=first_beat, beats_per_bar=max(1, int(beats_per_bar)),
                        music_start=float(start) - float(offset), song_length=dur)
    end_s = min(x for x in (until, max_seconds) if x is not None) if (until is not None or max_seconds is not None) else None
    beats = []
    for vid_s, idx in grid.beat_times(video_length=end_s):
        if vid_s < float(start) - 1e-6:
            continue
        is_bar = (idx % max(1, int(beats_per_bar))) == 0
        bar_num = (idx // max(1, int(beats_per_bar))) + 1
        beats.append({"sec": round(vid_s, 3), "tick": int(round(vid_s * 20.0)),
                      "beat": idx, "bar": bar_num, "is_bar": is_bar})
    from . import videomusic as vm
    audio_dir = os.path.join(fbm.mcsm_dir(flashback_dir), "audio")
    try:
        timeline_file = vm.song_copy(src, float(offset), audio_dir, {"volume": volume, "until": until})
    except Exception:
        timeline_file = wav_path if os.path.isfile(wav_path) else src

    wav_info = measure_wav_loudness(wav_path, offset=float(offset)) if os.path.isfile(wav_path) else None
    return {
        "id": uuid_mod.uuid4().hex[:8],
        "track_name": "mcsm music",
        "file": src,
        "wav": wav_path,
        "timeline_file": timeline_file,
        "name": os.path.basename(src),
        "bpm": round(float(bpm), 2),
        "first_beat": round(float(first_beat), 3),
        "beats_per_bar": int(beats_per_bar),
        "start": round(float(start), 3),
        "offset": round(float(offset), 3),
        "until": None if until is None else round(float(until), 3),
        "duration": None if dur is None else round(float(dur), 3),
        "volume": round(max(0.0, min(2.0, float(volume))), 3),
        "measured_rms_db": wav_info["rms_db"] if wav_info else None,
        "measured_peak_db": wav_info["peak_db"] if wav_info else None,
        "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "beats": beats,
    }


# ---------------------------------------------------------------------------
# Loudness Metering & Cross-Clip Volume Equaliser (pure Python + ffmpeg fallback)
# ---------------------------------------------------------------------------

LOUDNESS_TARGETS = (
    ("Background (-24 dB)", -24.0),
    ("Balanced (-18 dB)", -18.0),
    ("Loud / Punchy (-14 dB)", -14.0),
)

_LOUDNESS_CACHE: dict[tuple, dict | None] = {}
_RE_MEAN_VOL = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_RE_MAX_VOL = re.compile(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")


def gain_to_slider_pct(gain: float) -> float:
    """Perceptual audio taper matching in-game mcsm-link (``gain = (pct/100)^2.5``)."""
    g = max(0.0, min(1.0, float(gain or 0.0)))
    return round((g ** (1.0 / 2.5)) * 100.0 * 2.0) / 2.0


def slider_pct_to_gain(pct: float) -> float:
    """Inverse of :func:`gain_to_slider_pct`."""
    p = max(0.0, min(100.0, float(pct or 0.0))) / 100.0
    if p <= 0.001:
        return 0.0
    return round(p ** 2.5, 4)


def measure_wav_loudness(wav_path: str, *, offset: float = 0.0, clip_length: float = 0.0,
                         speed: float = 1.0) -> dict | None:
    """Fast pure-Python RMS & Peak dBFS measurement for a 16-bit PCM WAV segment (cached)."""
    if not wav_path or not os.path.isfile(wav_path):
        return None
    try:
        st = os.stat(wav_path)
    except OSError:
        return None
    key = ("wav", os.path.abspath(wav_path).lower(), st.st_size, int(st.st_mtime),
           round(max(0.0, float(offset or 0.0)), 1), round(max(0.0, float(clip_length or 0.0)), 1))
    if key in _LOUDNESS_CACHE:
        return _LOUDNESS_CACHE[key]
    try:
        with wave.open(wav_path, "rb") as wf:
            if wf.getcomptype() != "NONE" or wf.getsampwidth() != 2:
                _LOUDNESS_CACHE[key] = None
                return None
            nch = max(1, wf.getnchannels())
            sr = max(1, wf.getframerate())
            total = wf.getnframes()
            start_f = max(0, min(total, int(round(max(0.0, float(offset or 0.0)) * sr))))
            if clip_length and float(clip_length) > 0.05:
                want_f = max(1, int(round(float(clip_length) * sr * max(0.5, float(speed or 1.0)))))
                count_f = min(total - start_f, want_f)
            else:
                count_f = total - start_f
            if count_f <= 0:
                _LOUDNESS_CACHE[key] = None
                return None
            wf.setpos(start_f)
            # Stride reads across ~32 windows for long songs so even a 10-min WAV measures in <10ms
            sum_sq = 0.0
            peak = 0
            n_samples = 0
            chunk_frames = 4096
            if count_f <= 200_000:
                rem = count_f
                while rem > 0:
                    raw = wf.readframes(min(chunk_frames, rem))
                    if not raw:
                        break
                    samples = array.array("h")
                    samples.frombytes(raw)
                    if sys.byteorder == "big":
                        samples.byteswap()
                    for s in samples:
                        a = -s if s < 0 else s
                        if a > peak:
                            peak = a
                        sum_sq += s * s
                    n_samples += len(samples)
                    rem -= len(raw) // (nch * 2)
            else:
                windows = 32
                win_frames = min(4096, count_f // windows)
                step = max(win_frames, (count_f - win_frames) // max(1, windows - 1))
                for w in range(windows):
                    pos = start_f + w * step
                    if pos >= total:
                        break
                    wf.setpos(pos)
                    raw = wf.readframes(min(win_frames, total - pos))
                    if not raw:
                        break
                    samples = array.array("h")
                    samples.frombytes(raw)
                    if sys.byteorder == "big":
                        samples.byteswap()
                    for s in samples:
                        a = -s if s < 0 else s
                        if a > peak:
                            peak = a
                        sum_sq += s * s
                    n_samples += len(samples)
        if n_samples <= 0:
            res = None
        else:
            rms = math.sqrt(sum_sq / n_samples) / 32768.0
            pk = peak / 32768.0
            rms_db = round(max(-80.0, 20.0 * math.log10(max(rms, 1e-4))), 1)
            peak_db = round(max(-80.0, 20.0 * math.log10(max(pk, 1e-4))), 1)
            res = {"rms_db": rms_db, "peak_db": peak_db}
    except (wave.Error, EOFError, OSError, ValueError):
        res = None
    _LOUDNESS_CACHE[key] = res
    return res


def measure_media_loudness(path: str, *, offset: float = 0.0, clip_length: float = 0.0) -> dict | None:
    """Measure average (RMS) & Peak dBFS of any audio or video file (WAV in pure Python, else ffmpeg)."""
    if not path or not os.path.isfile(path):
        return None
    if path.lower().endswith(".wav"):
        r = measure_wav_loudness(path, offset=offset, clip_length=clip_length)
        if r is not None:
            return r
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = ("ff", os.path.abspath(path).lower(), st.st_size, int(st.st_mtime),
           round(max(0.0, float(offset or 0.0)), 1), round(max(0.0, float(clip_length or 0.0)), 1))
    if key in _LOUDNESS_CACHE:
        return _LOUDNESS_CACHE[key]
    from . import videotext as vt
    ff = vt.find_tool("ffmpeg") or shutil.which("ffmpeg")
    if not ff:
        _LOUDNESS_CACHE[key] = None
        return None
    cmd = [ff, "-hide_banner", "-nostats"]
    if offset and float(offset) > 0.05:
        cmd += ["-ss", f"{float(offset):.2f}"]
    if clip_length and float(clip_length) > 0.05:
        cmd += ["-t", f"{float(clip_length):.2f}"]
    cmd += ["-i", os.path.abspath(path), "-vn", "-af", "volumedetect", "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        stderr = proc.stderr or ""
        mm = _RE_MEAN_VOL.search(stderr)
        mp = _RE_MAX_VOL.search(stderr)
        if mm:
            res = {
                "rms_db": round(float(mm.group(1)), 1),
                "peak_db": round(float(mp.group(1)), 1) if mp else 0.0,
            }
        else:
            res = None
    except (OSError, subprocess.SubprocessError, ValueError):
        res = None
    _LOUDNESS_CACHE[key] = res
    return res


def recommended_gain_for_target(src_rms_db: float, src_peak_db: float, target_rms_db: float = -18.0, *,
                                normalize: bool = False, max_peak_db: float = -1.0) -> float:
    """Compute linear ``volume`` gain so output average loudness hits *target_rms_db* without clipping."""
    norm_db = 0.0
    if normalize and src_peak_db > -60.0:
        norm_db = min(12.0, (20.0 * math.log10(0.92)) - src_peak_db)
    base_rms = src_rms_db + norm_db
    base_peak = src_peak_db + norm_db
    needed_db = float(target_rms_db) - base_rms
    if base_peak + needed_db > max_peak_db:
        needed_db = max_peak_db - base_peak
    gain = 10.0 ** (needed_db / 20.0)
    return round(max(0.01, min(2.0, gain)), 4)


def song_loudness_info(song: dict | None, *, allow_ffmpeg: bool = False) -> dict:
    """Compute effective output loudness (dBFS), slider %, and EQ summary for a sidecar song dict."""
    empty = {
        "has_song": False,
        "volume": 0.0,
        "vol_pct": 0.0,
        "src_rms_db": None,
        "src_peak_db": None,
        "out_rms_db": None,
        "out_peak_db": None,
        "eq_bass": 0.0,
        "eq_mid": 0.0,
        "eq_treble": 0.0,
        "normalize": False,
        "loudness_label": "—",
    }
    if not isinstance(song, dict) or not (song.get("file") or song.get("wav") or song.get("name")):
        return empty
    vol = max(0.0, min(3.0, float(song.get("volume") if song.get("volume") is not None else 1.0)))
    pct = gain_to_slider_pct(min(1.0, vol))
    norm = bool(song.get("normalize", False))
    bass = float(song.get("bass") or 0.0)
    mid = float(song.get("mid") or 0.0)
    treble = float(song.get("treble") or 0.0)

    src_rms = song.get("measured_rms_db")
    src_peak = song.get("measured_peak_db")
    if not isinstance(src_rms, (int, float)) or not isinstance(src_peak, (int, float)):
        off = float(song.get("offset") or 0.0)
        clen = float(song.get("clip_length") or 0.0)
        spd = float(song.get("speed") or 1.0)
        wav = str(song.get("wav") or "")
        meas = measure_wav_loudness(wav, offset=off, clip_length=clen, speed=spd) if wav else None
        if meas is None and allow_ffmpeg:
            fp = str(song.get("file") or wav)
            meas = measure_media_loudness(fp, offset=off, clip_length=clen)
        if meas is not None:
            src_rms, src_peak = meas["rms_db"], meas["peak_db"]
        else:
            src_rms = src_peak = None
    else:
        src_rms, src_peak = float(src_rms), float(src_peak)

    if vol <= 0.0005:
        out_rms = out_peak = None
        lbl = "Muted (0%)"
    elif src_rms is not None and src_peak is not None:
        norm_db = min(12.0, (20.0 * math.log10(0.92)) - src_peak) if (norm and src_peak > -60.0) else 0.0
        vol_db = 20.0 * math.log10(vol)
        out_rms = round(src_rms + norm_db + vol_db, 1)
        out_peak = round(min(0.0, src_peak + norm_db + vol_db), 1)
        lbl = f"{out_rms:.1f} dB ({int(round(pct))}%)"
    else:
        vol_db = 20.0 * math.log10(vol)
        out_rms = None
        out_peak = None
        lbl = f"{int(round(pct))}% ({vol_db:+.0f} dB)"

    return {
        "has_song": True,
        "volume": vol,
        "vol_pct": pct,
        "src_rms_db": src_rms,
        "src_peak_db": src_peak,
        "out_rms_db": out_rms,
        "out_peak_db": out_peak,
        "eq_bass": bass,
        "eq_mid": mid,
        "eq_treble": treble,
        "normalize": norm,
        "loudness_label": lbl,
    }


def apply_song_equalizer(flashback_dir: str, uid: str, *, volume: float | None = None,
                         bass: float | None = None, mid: float | None = None, treble: float | None = None,
                         normalize: bool | None = None, target_db: float | None = None,
                         sync_timeline: bool = True) -> dict:
    """Update a replay's music volume / 3-band EQ / target loudness in its sidecar & Flashback timeline."""
    doc = read_panel(flashback_dir, uid)
    songs = [s for s in (doc.get("songs") or []) if isinstance(s, dict)]
    mus = songs[0] if songs else (doc.get("music") if isinstance(doc.get("music"), dict) else None)
    if mus is None:
        raise ValueError("This replay has no song attached.")

    # Ensure we have source loudness if targeting a dB level
    info = song_loudness_info(mus, allow_ffmpeg=True)
    if info["src_rms_db"] is not None:
        mus["measured_rms_db"] = info["src_rms_db"]
        mus["measured_peak_db"] = info["src_peak_db"]

    if normalize is not None:
        mus["normalize"] = bool(normalize)
    if bass is not None:
        mus["bass"] = round(max(-12.0, min(12.0, float(bass))), 1)
    if mid is not None:
        mus["mid"] = round(max(-12.0, min(12.0, float(mid))), 1)
    if treble is not None:
        mus["treble"] = round(max(-12.0, min(12.0, float(treble))), 1)

    if target_db is not None:
        if info["src_rms_db"] is None or info["src_peak_db"] is None:
            raise ValueError(f"Could not measure audio loudness for '{mus.get('name') or 'song'}'.")
        mus["volume"] = recommended_gain_for_target(
            info["src_rms_db"], info["src_peak_db"], float(target_db),
            normalize=bool(mus.get("normalize", False)),
        )
    elif volume is not None:
        mus["volume"] = round(max(0.0, min(2.0, float(volume))), 4)

    # Re-render Flashback timeline audio file if an edit exists so changes apply immediately!
    src_file = str(mus.get("wav") or mus.get("file") or "")
    if sync_timeline and src_file and os.path.isfile(src_file):
        from . import videomusic as vm
        audio_dir = os.path.join(fbm.mcsm_dir(flashback_dir), "audio")
        try:
            mus["timeline_file"] = vm.song_copy(src_file, float(mus.get("offset") or 0.0), audio_dir, mus)
            _sync_edit_audio_track(flashback_dir, uid, mus["timeline_file"], float(mus.get("start") or 0.0))
        except Exception:
            pass

    doc["music"] = mus
    if songs:
        songs[0] = mus
        doc["songs"] = songs
    else:
        doc["songs"] = [mus]
    save_panel(flashback_dir, uid, doc)
    return song_loudness_info(mus, allow_ffmpeg=False)


def lyric_ticks_for_song(song: dict | None, ed_sum: dict | None = None, total_ticks: int = 0) -> list[dict]:
    """Return in-clip synced lyric lines with their Flashback replay start ticks."""
    if not isinstance(song, dict):
        return []
    lyrics = [l for l in (song.get("lyrics") or []) if isinstance(l, dict) and l.get("text")]
    if not lyrics:
        return []
    off = max(0.0, float(song.get("offset") or 0.0))
    spd = max(0.5, min(2.0, float(song.get("speed") or 1.0)))
    loff = float(song.get("lyric_offset") or 0.0)
    clen = float(song.get("clip_length") or 0.0)
    clip_end_sec = (off + clen * spd) if clen > 0.05 else float("inf")

    tname = str(song.get("track_name") or "mcsm music")
    aticks = (ed_sum or {}).get("audio_track_ticks") or {}
    if tname in aticks:
        song_start_tick = int(aticks[tname])
    elif "*" in aticks:
        song_start_tick = int(aticks["*"])
    elif (ed_sum or {}).get("export_start") is not None:
        song_start_tick = int(ed_sum["export_start"])
    else:
        song_start_tick = int(round(max(0.0, float(song.get("start") or 0.0)) * 20.0))

    out: list[dict] = []
    for ll in lyrics:
        s0 = float(ll.get("start_sec") or 0.0)
        s1 = float(ll.get("end_sec") or 0.0)
        if s1 <= s0:
            s1 = s0 + 3.5
        eff0 = s0 + loff
        eff1 = s1 + loff
        if eff1 <= off + 0.05 or eff0 >= clip_end_sec - 0.05:
            continue
        rel_sec = (eff0 - off) / spd
        tk = max(0, int(round(song_start_tick + rel_sec * 20.0)))
        if total_ticks > 0:
            tk = min(total_ticks, tk)
        out.append({"tick": tk, "sec": round(max(0.0, eff0), 2), "text": str(ll.get("text") or "").strip()})
    out.sort(key=lambda x: x["tick"])
    return out


def sync_keyframes_to_lyrics(flashback_dir: str, uid: str, *, track_type: str = "CAMERA",
                             mode: str = "snap", max_dist_ticks: int = 50) -> dict:
    """Align existing Flashback keyframes in ``editor_states/<uid>.json`` onto synced music lyric ticks.

    Snapshots the editor state via :mod:`mcsm.editbackup` first so the change is always reversible.
    - ``mode='snap'``: snaps keyframes within *max_dist_ticks* to the closest lyric start tick (collision-free).
    - ``mode='match'``: maps keyframes 1-to-1 in chronological order onto the in-clip lyrics.
    """
    from . import editbackup
    edit_path = os.path.join(flashback_dir, "editor_states", f"{uid}.json")
    if not os.path.isfile(edit_path):
        raise FileNotFoundError("This replay has no Flashback editor state (keyframes) yet.")
    doc = read_panel(flashback_dir, uid)
    songs = [s for s in (doc.get("songs") or []) if isinstance(s, dict)]
    mus = songs[0] if songs else (doc.get("music") if isinstance(doc.get("music"), dict) else None)
    ed_sum = editor_state_summary(flashback_dir, uid)
    lyric_items = lyric_ticks_for_song(mus, ed_sum)
    if not lyric_items:
        raise ValueError("No synced lyrics found for this replay's song. Load lyrics in Flashback -> Music & Beats first.")
    target_ticks = [it["tick"] for it in lyric_items]

    with open(edit_path, encoding="utf-8") as fh:
        state = json.load(fh)
    scenes = state.get("scenes") or []
    if not scenes:
        raise ValueError("This Flashback edit has no scenes.")
    idx = int(state.get("sceneIndex") or 0)
    sc = scenes[idx if 0 <= idx < len(scenes) else 0]
    want = (track_type or "CAMERA").strip().upper()

    def _matches(kt: str) -> bool:
        k = (kt or "").upper()
        if k == "AUDIO":
            return False
        if want == "ALL":
            return True
        if want == "SPEED":
            return k in ("SPEED", "TICKRATE")
        return k == want

    editbackup.snapshot(edit_path, f"before syncing {want} keyframes to lyrics ({mode})")
    moved = 0
    touched = 0
    for tr in sc.get("keyframeTracks") or []:
        if not isinstance(tr, dict) or not tr.get("enabled", True):
            continue
        if not _matches(str(tr.get("keyframeType") or "")):
            continue
        kfs = tr.get("keyframesByTick") or {}
        if not kfs:
            continue
        ordered_kfs = sorted(((int(t), v) for t, v in kfs.items()), key=lambda kv: kv[0])
        new_kfs: dict[str, object] = {}
        claimed: set[int] = set()
        track_changed = False
        if mode == "match":
            for i, (orig_t, val) in enumerate(ordered_kfs):
                dest = target_ticks[i] if i < len(target_ticks) else orig_t
                while str(dest) in new_kfs:
                    dest += 1
                new_kfs[str(dest)] = val
                if dest != orig_t:
                    moved += 1
                    track_changed = True
        else:
            for orig_t, val in ordered_kfs:
                best_t = orig_t
                best_d = int(max_dist_ticks) + 1
                for cand in target_ticks:
                    if cand in claimed:
                        continue
                    d = abs(cand - orig_t)
                    if d < best_d:
                        best_d = d
                        best_t = cand
                while str(best_t) in new_kfs:
                    best_t += 1
                new_kfs[str(best_t)] = val
                if best_t != orig_t:
                    claimed.add(best_t)
                    moved += 1
                    track_changed = True
        if track_changed:
            tr["keyframesByTick"] = new_kfs
            touched += 1

    if touched > 0:
        tmp = edit_path + ".mcsm-part"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        os.replace(tmp, edit_path)
    return {"moved": moved, "tracks": touched, "lyric_count": len(target_ticks)}


def _fmt_ticks(ticks: int | None) -> str:
    if ticks is None or ticks < 0:
        return "—"
    sec = max(0, int(round(ticks / 20.0)))
    h, rem = divmod(sec, 3600)
    mn, s = divmod(rem, 60)
    return f"{h}:{mn:02d}:{s:02d}" if h else f"{mn:02d}:{s:02d}"


def editor_state_summary(flashback_dir: str, uid: str) -> dict:
    """Inspect ``<flashback>/editor_states/<uid>.json`` for keyframe counts, breakdown, scenes & export range."""
    empty = {
        "scenes": 0,
        "scene_name": "",
        "export_start": None,
        "export_end": None,
        "export_sec": None,
        "export_label": "—",
        "export_range_label": "Not set",
        "keyframes_total": 0,
        "keyframes_by_type": {},
        "keyframes_short": "—",
        "keyframes_detail": "No keyframes yet",
        "audio_track_ticks": {},
    }
    ep = os.path.join(flashback_dir, "editor_states", f"{uid}.json")
    if not os.path.isfile(ep):
        return empty
    try:
        with open(ep, encoding="utf-8") as fh:
            ed = json.load(fh)
    except (OSError, ValueError):
        return empty
    scenes = ed.get("scenes") or []
    if not scenes:
        return empty
    idx = ed.get("sceneIndex", 0)
    sc = scenes[idx] if isinstance(idx, int) and 0 <= idx < len(scenes) else scenes[0]
    counts_raw: dict[str, int] = {}
    audio_track_ticks: dict[str, int] = {}
    for tr in sc.get("keyframeTracks") or []:
        if not isinstance(tr, dict):
            continue
        ktype = str(tr.get("keyframeType") or "OTHER").upper()
        kfs = tr.get("keyframesByTick") or {}
        n = len(kfs)
        if n > 0:
            counts_raw[ktype] = counts_raw.get(ktype, 0) + n
            if ktype == "AUDIO":
                try:
                    min_t = min(int(t) for t in kfs.keys())
                    tname = str(tr.get("customName") or "mcsm music")
                    audio_track_ticks[tname] = min_t
                    audio_track_ticks.setdefault("*", min_t)
                except (ValueError, TypeError):
                    pass
    ordered_keys = [k for k in _KF_ORDER if k in counts_raw] + [k for k in sorted(counts_raw) if k not in _KF_ORDER]
    by_type: dict[str, int] = {}
    short_parts: list[str] = []
    detail_parts: list[str] = []
    total = 0
    for k in ordered_keys:
        n = counts_raw[k]
        total += n
        full_lbl, short_lbl = _KF_LABELS.get(k, (k.replace("_", " ").title(), k.replace("_", " ").title()))
        by_type[full_lbl] = by_type.get(full_lbl, 0) + n
        short_parts.append(f"{short_lbl} {n}")
        detail_parts.append(f"{full_lbl} ×{n}")

    es = sc.get("exportStartTicks")
    ee = sc.get("exportEndTicks")
    if isinstance(es, (int, float)) and isinstance(ee, (int, float)) and es >= 0 and ee > es:
        exp_start, exp_end = int(es), int(ee)
        exp_sec = round((exp_end - exp_start) / 20.0, 1)
        exp_label = _fmt_ticks(exp_end - exp_start)
        exp_range_label = f"{_fmt_ticks(exp_start)} → {_fmt_ticks(exp_end)} ({exp_sec:.1f}s)"
    else:
        exp_start = exp_end = exp_sec = None
        exp_label = "—"
        exp_range_label = "Not set (press I & O in Flashback)"

    if total > 0:
        short_str = f"{total} (" + ", ".join(short_parts[:3]) + (", …" if len(short_parts) > 3 else "") + ")"
        detail_str = ", ".join(detail_parts)
    else:
        short_str = "—"
        detail_str = "No keyframes yet"

    return {
        "scenes": len(scenes),
        "scene_name": str(sc.get("name") or "Main"),
        "export_start": exp_start,
        "export_end": exp_end,
        "export_sec": exp_sec,
        "export_label": exp_label,
        "export_range_label": exp_range_label,
        "keyframes_total": total,
        "keyframes_by_type": by_type,
        "keyframes_short": short_str,
        "keyframes_detail": detail_str,
        "audio_track_ticks": audio_track_ticks,
    }


def set_note(flashback_dir: str, uid: str, *, note: str | None = None, status: str | None = None,
             seq_order: int | None = None,
             name: str = "", file: str = "", copy: bool | None = None) -> dict:
    """Save a custom note, status tag, and/or playback sequence # for *uid* inside its MCSM sidecar JSON."""
    doc = read_panel(flashback_dir, uid)
    if name and not doc.get("name"):
        doc["name"] = name
    if file and not doc.get("file"):
        doc["file"] = file
    if copy is not None and "copy" not in doc:
        doc["copy"] = bool(copy)
    if note is not None:
        doc["note"] = str(note).strip()
    if status is not None:
        doc["status"] = str(status).strip()
    if seq_order is not None:
        try:
            doc["seq_order"] = max(0, min(999, int(seq_order)))
        except (TypeError, ValueError):
            doc["seq_order"] = 0
    save_panel(flashback_dir, uid, doc)
    so = int(doc.get("seq_order") or 0)
    return {
        "uuid": uid,
        "note": doc.get("note", ""),
        "status": doc.get("status", ""),
        "seq_order": so,
        "seq_label": f"#{so:02d}" if so > 0 else "—",
    }


def set_sequence_order(flashback_dir: str, uid: str, seq_order: int, *,
                       name: str = "", file: str = "", copy: bool | None = None) -> dict:
    """Persist a saved playback sequence slot (``1..999``, or ``0`` to clear) in *uid*'s sidecar JSON."""
    return set_note(flashback_dir, uid, seq_order=seq_order, name=name, file=file, copy=copy)


def next_free_seq_order(rows: list[dict], year: str = "") -> int:
    """Return ``max(seq_order) + 1`` across *rows* (optionally scoped to a 4-digit *year*)."""
    yr = (year or "").strip()
    max_n = 0
    for r in rows or ():
        if yr and yr.isdigit() and (r.get("year") or "") != yr:
            continue
        try:
            n = int(r.get("seq_order") or 0)
        except (TypeError, ValueError):
            n = 0
        if n > max_n:
            max_n = n
    return min(999, max_n + 1)


def swap_sequence_order(row_a: dict, row_b: dict) -> tuple[int, int]:
    """Swap saved playback sequence numbers between two Flashback replay rows (even across MC versions)."""
    a_cur = max(0, int(row_a.get("seq_order") or 0))
    b_cur = max(0, int(row_b.get("seq_order") or 0))
    if a_cur == b_cur:
        b_cur = min(999, a_cur + 1)
    set_sequence_order(row_a["flashback"], row_a["uuid"], b_cur,
                       name=row_a.get("name", ""), file=row_a.get("file", ""), copy=row_a.get("copy"))
    set_sequence_order(row_b["flashback"], row_b["uuid"], a_cur,
                       name=row_b.get("name", ""), file=row_b.get("file", ""), copy=row_b.get("copy"))
    row_a["seq_order"] = b_cur
    row_a["seq_label"] = f"#{b_cur:02d}" if b_cur > 0 else "—"
    row_b["seq_order"] = a_cur
    row_b["seq_label"] = f"#{a_cur:02d}" if a_cur > 0 else "—"
    return b_cur, a_cur


def renumber_sequence(rows: list[dict], start: int = 1) -> list[dict]:
    """Assign consecutive sequence numbers ``start, start+1, ...`` to *rows* in their given order."""
    n = max(1, int(start or 1))
    for r in rows:
        val = min(999, n)
        set_sequence_order(r["flashback"], r["uuid"], val,
                           name=r.get("name", ""), file=r.get("file", ""), copy=r.get("copy"))
        r["seq_order"] = val
        r["seq_label"] = f"#{val:02d}"
        n += 1
    return rows


def handoff_path() -> str:
    """Shared path for cross-recording song continuation (``%LOCALAPPDATA%\\mcsm\\music_handoff.json``)."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return os.path.join(local, "mcsm", "music_handoff.json")
    xdg = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(xdg, "mcsm", "music_handoff.json")


def read_music_handoff() -> dict | None:
    """Read the latest saved song continuation handoff if its audio file still exists."""
    p = handoff_path()
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict) and d.get("file") and os.path.isfile(d["file"]):
            return d
    except (OSError, ValueError):
        pass
    return None


def attach_handoff_to_copy(flashback_dir: str, uid: str) -> dict:
    """Attach the saved song continuation (exact offset, volume, EQ, speed & lyrics) onto Safe Copy *uid*."""
    h = read_music_handoff()
    if not h:
        raise ValueError("No saved song continuation found yet. Split or cut a song in Flashback first!")
    off = float(h.get("next_offset_sec") or 0.0)
    vol = float(h.get("volume", 0.22))
    mus = set_music(flashback_dir, uid, h["file"], start=0.0, offset=off, volume=vol)
    # Preserve EQ / speed / lyrics from the handoff on the sidecar!
    doc = read_panel(flashback_dir, uid)
    target = doc.get("music")
    if isinstance(target, dict):
        for k in ("speed", "pan", "bass", "mid", "treble", "reverb", "muffle", "normalize", "fade_curve",
                  "lyrics", "lyric_source", "lyric_offset"):
            if k in h and h[k] is not None:
                target[k] = h[k]
        target["fade_in"] = 0.0
        target["fade_out"] = 0.0
        target["continued_from"] = str(h.get("from_replay") or "")
        target["continued_from_uuid"] = str(h.get("from_replay_uuid") or "")
        songs = doc.get("songs") or []
        if songs and isinstance(songs[0], dict):
            songs[0].update({k: target[k] for k in ("speed", "pan", "bass", "mid", "treble", "reverb", "muffle",
                                                    "normalize", "fade_curve", "lyrics", "lyric_source",
                                                    "lyric_offset", "fade_in", "fade_out",
                                                    "continued_from", "continued_from_uuid") if k in target})
        save_panel(flashback_dir, uid, doc)
    return {"name": h.get("name") or os.path.basename(h["file"]), "offset": off, "music": mus}


def set_handoff_from_clip(flashback_dir: str, uid: str, *, offset_sec: float | None = None) -> dict:
    """Save ``music_handoff.json`` to continue from the end (or custom *offset_sec*) of clip *uid*'s song."""
    doc = read_panel(flashback_dir, uid)
    songs = [s for s in (doc.get("songs") or []) if isinstance(s, dict) and s.get("file")]
    mus = songs[0] if songs else (doc.get("music") if isinstance(doc.get("music"), dict) and doc["music"].get("file") else None)
    if not mus:
        raise ValueError("Selected recording does not have a song attached.")
    ed_sum = editor_state_summary(flashback_dir, uid)
    s_start, s_end, s_dur = _compute_song_segment(mus, ed_sum)
    if offset_sec is not None:
        nxt = max(0.0, float(offset_sec))
    elif s_end is not None:
        nxt = max(0.0, float(s_end))
    elif isinstance(mus.get("last_split_sec"), (int, float)) and float(mus["last_split_sec"]) > 0:
        nxt = float(mus["last_split_sec"])
    else:
        nxt = float(mus.get("offset") or 0.0)
    if s_dur and s_dur > 0:
        nxt = min(nxt, float(s_dur))

    # Preserve existing lyrics from handoff if the clip itself doesn't carry them
    old_h = read_music_handoff() or {}
    same_song = _song_identity(mus) == _song_identity(old_h)

    handoff = {
        "file": mus["file"],
        "name": mus.get("name") or os.path.basename(mus["file"]),
        "next_offset_sec": round(nxt, 3),
        "volume": float(mus.get("volume", 0.22)),
        "speed": float(mus.get("speed", 1.0)),
        "pan": float(mus.get("pan", 0.0)),
        "bass": float(mus.get("bass", 0.0)),
        "mid": float(mus.get("mid", 0.0)),
        "treble": float(mus.get("treble", 0.0)),
        "reverb": float(mus.get("reverb", 0.0)),
        "muffle": str(mus.get("muffle") or "off"),
        "normalize": bool(mus.get("normalize", False)),
        "fade_curve": str(mus.get("fade_curve") or "smooth"),
        "bpm": float(mus.get("bpm") or 0.0),
        "first_beat": float(mus.get("first_beat") or 0.0),
        "beats_per_bar": int(mus.get("beats_per_bar") or 4),
        "duration": float(s_dur or mus.get("duration") or 0.0),
        "lyrics": mus.get("lyrics") or (old_h.get("lyrics") if same_song else []) or [],
        "lyric_source": mus.get("lyric_source") or (old_h.get("lyric_source") if same_song else "") or "",
        "lyric_offset": float(mus.get("lyric_offset") if mus.get("lyric_offset") is not None else (old_h.get("lyric_offset") or 0.0)),
        "from_replay": str(doc.get("name") or uid),
        "from_replay_uuid": str(uid),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    p = handoff_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    part = p + ".part"
    with open(part, "w", encoding="utf-8") as fh:
        json.dump(handoff, fh, indent=2)
    os.replace(part, p)
    return handoff


def song_parts_overview(rows: list[dict], *, year: str = "All years") -> list[dict]:
    """Group Flashback recordings by song, ordered by song start timestamp, flagging overlaps & gaps."""
    groups: dict[str, dict] = {}
    for r in rows:
        if not r.get("has_music") or not r.get("song_key"):
            continue
        if year and year != "All years" and (r.get("year") or "") != year:
            continue
        sk = r["song_key"]
        g = groups.setdefault(sk, {
            "song_key": sk,
            "song_name": r.get("music_name") or sk,
            "duration_sec": 0.0,
            "parts": [],
        })
        dur = float(r.get("song_dur_sec") or 0.0)
        if dur > g["duration_sec"]:
            g["duration_sec"] = dur
        st = float(r["song_start_sec"]) if r.get("song_start_sec") is not None else 0.0
        en = float(r["song_end_sec"]) if r.get("song_end_sec") is not None else (dur or st)
        if en > g["duration_sec"]:
            g["duration_sec"] = en
        g["parts"].append({
            "row": r,
            "start_sec": st,
            "end_sec": max(st, en),
            "len_sec": max(0.0, en - st),
            "range_label": f"{_fmt_song_sec(st)} → {_fmt_song_sec(max(st, en))}",
            "note_flag": "",
        })

    out = list(groups.values())
    for g in out:
        g["parts"].sort(key=lambda p: (p["start_sec"], p["row"].get("seq_order") or 9999, p["row"].get("name") or ""))
        prev_end = None
        for idx, p in enumerate(g["parts"]):
            flags = []
            # Check overlap with any earlier part
            for o in g["parts"][:idx]:
                if o["end_sec"] > p["start_sec"] + 0.35 and o["start_sec"] < p["end_sec"] - 0.35:
                    flags.append(f"Overlaps {o['row'].get('seq_label') or o['row'].get('name', '')[:16]}")
                    break
            if prev_end is not None and p["start_sec"] > prev_end + 0.5:
                flags.append(f"Gap after {_fmt_song_sec(prev_end)} ({p['start_sec'] - prev_end:.1f}s)")
            p["note_flag"] = " · ".join(flags) if flags else "OK"
            prev_end = max(prev_end or 0.0, p["end_sec"])
    out.sort(key=lambda g: (-len(g["parts"]), g["song_name"].lower()))
    return out


_RE_YMD_TIME = re.compile(
    r"(20\d{2})[-.](\d{2})[-.](\d{2})(?:[T _-]+(\d{2})[.:_-](\d{2})(?:[.:_-](\d{2}))?)?"
)


def _extract_replay_date(file_name: str, display_name: str, meta: dict, zinfo_dt: tuple | None,
                         zpath: str, data_replay=None) -> tuple[str, str, float]:
    """Return ``(year, date_label, sort_ts)`` for a Flashback replay (e.g. ``('2025', '2025-11-14 20:40', ts)``)."""
    # 1. Explicit YYYY-MM-DD [HH:MM] in filename or display name
    for src in (file_name, display_name):
        if not src:
            continue
        mm = _RE_YMD_TIME.search(str(src))
        if mm:
            y, mo, d = int(mm.group(1)), int(mm.group(2)), int(mm.group(3))
            hh = int(mm.group(4)) if mm.group(4) else 0
            mi = int(mm.group(5)) if mm.group(5) else 0
            ss = int(mm.group(6)) if mm.group(6) else 0
            try:
                dt = datetime(y, mo, d, hh, mi, ss, tzinfo=timezone.utc)
                lbl = f"{y:04d}-{mo:02d}-{d:02d} {hh:02d}:{mi:02d}" if mm.group(4) else f"{y:04d}-{mo:02d}-{d:02d}"
                return str(y), lbl, dt.timestamp()
            except ValueError:
                pass
    # 2. Matched ServerData Replay timestamp (exact server clock!)
    if data_replay is not None and getattr(data_replay, "start", None) is not None:
        dt = data_replay.start
        return str(dt.year), dt.strftime("%Y-%m-%d %H:%M"), dt.timestamp()
    # 3. Zip metadata.json entry timestamp (Flashback preserves recording date on trimmed copies too)
    if zinfo_dt and len(zinfo_dt) >= 6 and 2015 <= zinfo_dt[0] <= 2099:
        try:
            dt = datetime(zinfo_dt[0], zinfo_dt[1], zinfo_dt[2], zinfo_dt[3], zinfo_dt[4], zinfo_dt[5], tzinfo=timezone.utc)
            return str(dt.year), dt.strftime("%Y-%m-%d %H:%M"), dt.timestamp()
        except ValueError:
            pass
    # 4. File modification time fallback
    try:
        dt = datetime.fromtimestamp(os.path.getmtime(zpath), tz=timezone.utc)
        return str(dt.year), dt.strftime("%Y-%m-%d %H:%M"), dt.timestamp()
    except OSError:
        return "", "—", 0.0


def _fmt_song_sec(sec: float | None) -> str:
    if sec is None or sec < 0:
        return "?"
    mins = int(sec // 60)
    rem = sec - mins * 60
    if abs(rem - round(rem)) < 0.05:
        return f"{mins}:{int(round(rem)):02d}"
    return f"{mins}:{rem:04.1f}"


def _short_replay_label(name: str, max_len: int = 24) -> str:
    s = re.sub(r"^\d{4}[-.]\d{2}[-.]\d{2}(?:[T _-]+\d{2}[.:_-]\d{2})?\s*[—\-–]*\s*", "", (name or "").strip())
    s = s.strip() or (name or "").strip()
    return (s[:max_len - 1] + "…") if len(s) > max_len else s


def _song_identity(song: dict | None) -> str:
    if not isinstance(song, dict):
        return ""
    nm = str(song.get("name") or "").strip()
    if nm:
        return os.path.basename(nm).lower()
    fp = str(song.get("file") or "").strip()
    return os.path.basename(fp).lower() if fp else ""


def _compute_song_segment(song: dict | None, ed_sum: dict) -> tuple[float | None, float | None, float | None]:
    """Return ``(start_sec, end_sec, total_dur_sec)`` within the song played by this replay."""
    if not isinstance(song, dict):
        return None, None, None
    off = max(0.0, float(song.get("offset") or 0.0))
    spd = max(0.5, float(song.get("speed") or 1.0))
    clip_len = float(song.get("clip_length") or 0.0)
    raw_dur = song.get("duration")
    dur = float(raw_dur) if isinstance(raw_dur, (int, float)) and raw_dur > 0 else None

    end_sec: float | None = None
    if clip_len > 0.05:
        end_sec = off + clip_len * spd
    else:
        tname = str(song.get("track_name") or "mcsm music")
        aticks = ed_sum.get("audio_track_ticks") or {}
        atick = aticks.get(tname) if tname in aticks else aticks.get("*")
        exp_end = ed_sum.get("export_end")
        exp_sec = ed_sum.get("export_sec")
        if isinstance(atick, int) and isinstance(exp_end, int) and exp_end > atick:
            end_sec = off + ((exp_end - atick) / 20.0) * spd
        elif isinstance(exp_sec, (int, float)) and exp_sec > 0.05:
            end_sec = off + float(exp_sec) * spd
        elif dur is not None:
            end_sec = dur

    if end_sec is not None:
        if dur is not None and end_sec > dur:
            end_sec = dur
        end_sec = round(max(off, end_sec), 1)
    return round(off, 1), end_sec, (round(dur, 1) if dur is not None else None)


def list_panels(flashback_dirs: list[dict] | list[str] | None = None, data: m.ServerData | None = None) -> list[dict]:
    """Overview of every Flashback replay on this PC with its date/year, attached song, timing, captions and events.

    Sorted with replays that have a song or captions first (most recently updated first).
    """
    if flashback_dirs is None:
        folders = fbm.flashback_folders()
    else:
        folders = [f if isinstance(f, dict) else {"path": f, "name": os.path.basename(os.path.dirname(f)) or f, "mc": None}
                   for f in flashback_dirs]
    by_id: dict = {}
    by_stem: dict = {}
    by_path: dict = {}
    if data is not None:
        for r in getattr(data, "replays", None) or ():
            ruid = r.raw_meta.get("uuid") if getattr(r, "raw_meta", None) else None
            if ruid:
                by_id[str(ruid)] = r
            norm_p = r.path.replace("\\", "/").rstrip("/")
            by_stem.setdefault(_stem(norm_p.split("/")[-1]), r)
            by_path[os.path.normcase(norm_p)] = r
            if getattr(r, "recorded_player", None):
                by_stem.setdefault(f"{_stem(norm_p.split('/')[-1])}|{r.recorded_player.lower()}", r)
    rows: list[dict] = []
    for fb in folders:
        fb_path = fb["path"]
        inst = fb.get("name") or fb_path
        mc = fb.get("mc") or ""
        rdir = os.path.join(fb_path, "replays")
        if not os.path.isdir(rdir):
            continue
        reg = fbm.registry(fb_path)["copies"]
        for name in sorted(os.listdir(rdir)):
            if not name.lower().endswith(".zip"):
                continue
            zpath = os.path.join(rdir, name)
            try:
                with zipfile.ZipFile(zpath) as z:
                    zinfo_dt = z.getinfo("metadata.json").date_time
                    meta = json.loads(z.read("metadata.json"))
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                continue
            uid = meta.get("uuid")
            if not uid:
                continue
            orig_uid = meta.get("original_uuid_mcsm") or (reg.get(uid) or {}).get("original")
            mcpr_name = str(meta.get("mcsm_converted_from_mcpr") or "")
            mcpr_src = str(meta.get("mcsm_source_path") or "").replace("\\", "/")
            mcpr_player = str(meta.get("mcsm_source_player") or "").lower()
            mcpr_stem = _stem(mcpr_name) if mcpr_name else ""
            matched_r = (
                by_id.get(uid)
                or (by_id.get(str(orig_uid)) if orig_uid else None)
                or (next((rr for k, rr in by_path.items() if mcpr_src and os.path.normcase(mcpr_src).endswith(k)), None) if mcpr_src else None)
                or (by_stem.get(f"{mcpr_stem}|{mcpr_player}") if (mcpr_stem and mcpr_player) else None)
                or (by_stem.get(mcpr_stem) if mcpr_stem else None)
                or by_stem.get(_stem(name))
            )
            year_txt, date_lbl, sort_ts = _extract_replay_date(name, meta.get("name") or "", meta, zinfo_dt, zpath, matched_r)
            sp = panel_path(fb_path, uid)
            has_sidecar = os.path.isfile(sp)
            doc = read_panel(fb_path, uid) if has_sidecar else {}
            songs = [s for s in (doc.get("songs") or [])
                     if isinstance(s, dict) and (s.get("file") or s.get("wav") or s.get("name"))]
            raw_mus = doc.get("music")
            legacy_mus = (raw_mus if isinstance(raw_mus, dict)
                          and (raw_mus.get("file") or raw_mus.get("wav") or raw_mus.get("name")) else None)
            mus = songs[0] if songs else legacy_mus
            extra_songs = max(0, len(songs) - 1)
            mtime_iso = (datetime.fromtimestamp(os.path.getmtime(sp), tz=timezone.utc).isoformat(timespec="seconds")
                         if has_sidecar else "")
            added_at = (mus.get("added_at") or mtime_iso) if mus else ""
            mname = ((mus.get("name") or "") + (f" (+{extra_songs} more)" if extra_songs else "")) if mus else ""
            ed_sum = editor_state_summary(fb_path, uid)
            total_ticks = int(meta.get("total_ticks") or 0)
            s_start, s_end, s_dur = _compute_song_segment(mus, ed_sum)
            s_key = _song_identity(mus)
            last_split = (float(mus.get("last_split_sec"))
                          if isinstance(mus, dict) and isinstance(mus.get("last_split_sec"), (int, float))
                          and float(mus.get("last_split_sec")) > 0.05 else None)
            cont_from = str(mus.get("continued_from") or "").strip() if isinstance(mus, dict) else ""
            cont_from_uid = str(mus.get("continued_from_uuid") or "").strip() if isinstance(mus, dict) else ""
            is_cont = bool(cont_from or cont_from_uid or (s_start is not None and s_start > 0.05))
            all_songs = songs if songs else ([legacy_mus] if legacy_mus else [])
            song_list = []
            songs_detail: list[dict] = []
            for s in all_songs:
                st0, st1, sd0 = _compute_song_segment(s, ed_sum)
                seg = ""
                rng = ""
                if st0 is not None:
                    rng = f"{_fmt_song_sec(st0)}→{_fmt_song_sec(st1)}" if st1 is not None else f"@ {_fmt_song_sec(st0)}"
                    seg_txt = rng + (f" of {_fmt_song_sec(sd0)}" if sd0 is not None else "")
                    seg = f" [{seg_txt}]"
                bpm_s = f" ({s['bpm']:.0f} BPM)" if s.get("bpm") else ""
                sname = str(s.get("name") or os.path.basename(str(s.get("file") or "")) or "Song")
                song_list.append(f"{sname}{seg}{bpm_s}")
                tname = str(s.get("track_name") or "mcsm music")
                t_ticks = (ed_sum.get("audio_track_ticks") or {}).get(tname)
                if t_ticks is None:
                    t_ticks = int(round(float(s.get("start") or 0.0) * 20.0))
                songs_detail.append({
                    "id": str(s.get("id") or ""),
                    "name": sname,
                    "file": str(s.get("file") or s.get("wav") or ""),
                    "track_name": tname,
                    "start_tick": int(t_ticks),
                    "start_sec": round(st0, 2) if st0 is not None else float(s.get("offset") or 0.0),
                    "end_sec": round(st1, 2) if st1 is not None else None,
                    "dur_sec": round(sd0, 2) if sd0 is not None else None,
                    "speed": float(s.get("speed") or 1.0),
                    "volume": float(s.get("volume", 1.0)),
                    "range_label": rng or "0:00",
                    "is_continued": bool(s.get("continued_from") or s.get("continued_from_uuid") or (st0 is not None and st0 > 0.05)),
                })
            note_txt = str(doc.get("note") or "").strip()
            status_txt = str(doc.get("status") or "").strip()
            exported_file = str(doc.get("exported_file") or "").strip()
            loud = song_loudness_info(mus, allow_ffmpeg=False)
            try:
                seq_ord = max(0, min(999, int(doc.get("seq_order") or 0)))
            except (TypeError, ValueError):
                seq_ord = 0
            rows.append({
                "seq_order": seq_ord,
                "seq_label": f"#{seq_ord:02d}" if seq_ord > 0 else "—",
                "instance": inst,
                "mc": mc,
                "year": year_txt,
                "date_label": date_lbl,
                "sort_ts": sort_ts,
                "flashback": fb_path,
                "uuid": uid,
                "name": meta.get("name") or name,
                "file": name,
                "copy": bool(reg.get(uid) or doc.get("copy")),
                "has_music": bool(mus),
                "music_name": mname,
                "loudness_label": loud["loudness_label"],
                "out_rms_db": loud["out_rms_db"],
                "out_peak_db": loud["out_peak_db"],
                "src_rms_db": loud["src_rms_db"],
                "src_peak_db": loud["src_peak_db"],
                "vol_pct": loud["vol_pct"],
                "song_volume": loud["volume"],
                "eq_bass": loud["eq_bass"],
                "eq_mid": loud["eq_mid"],
                "eq_treble": loud["eq_treble"],
                "song_normalize": loud["normalize"],
                "song_key": s_key,
                "song_start_sec": s_start,
                "song_end_sec": s_end,
                "song_dur_sec": s_dur,
                "song_last_split_sec": last_split,
                "is_continued": is_cont,
                "continued_from": cont_from,
                "continued_from_uuid": cont_from_uid,
                "continued_from_key": "",
                "continued_in": "",
                "continued_in_key": "",
                "song_part_label": "—",
                "song_list": song_list,
                "songs_detail": songs_detail,
                "song_count": len(songs_detail),
                "bpm": mus.get("bpm") if mus else None,
                "beats": len(mus.get("beats") or []) if mus else 0,
                "lyrics_count": len(mus.get("lyrics") or []) if mus else 0,
                "start": float(mus.get("start", 0.0)) if mus else None,
                "offset": float(mus.get("offset", 0.0)) if mus else None,
                "added_at": added_at,
                "captions": len(doc.get("captions") or []),
                "markers": len(doc.get("markers") or []),
                "cuts": len(doc.get("cuts") or []),
                "groups": len(doc.get("groups") or []),
                "events": len(doc.get("events") or []),
                "moments": len(doc.get("moments") or []),
                "total_ticks": total_ticks,
                "duration_label": _fmt_ticks(total_ticks) if total_ticks > 0 else "—",
                "note": note_txt,
                "status": status_txt,
                "exported_file": exported_file,
                "updated_at": mtime_iso,
                "matched_replay_path": matched_r.path if matched_r is not None else "",
                "source_mcpr": mcpr_src,
                "original_uuid": str(orig_uid or ""),
                "mcsm_trimmed_end_sec": meta.get("mcsm_trimmed_end_sec"),
                **ed_sum,
            })

    # Link continued clips (explicit continued_from_uuid / continued_from first, then auto-match song + timestamp!)
    by_uid = {r["uuid"]: r for r in rows}
    for r in rows:
        if not r["has_music"]:
            continue
        src_row = None
        if r["continued_from_uuid"] and r["continued_from_uuid"] in by_uid:
            src_row = by_uid[r["continued_from_uuid"]]
        elif r["continued_from"]:
            src_row = next((o for o in rows if o["uuid"] != r["uuid"] and o["name"] == r["continued_from"]), None)
        if src_row is None and r["song_start_sec"] is not None and r["song_start_sec"] > 0.05 and r["song_key"]:
            # Auto-detect source clip playing the same song whose end/split matches this clip's start offset (±2.0s)
            best_diff = 2.01
            for o in rows:
                if o["uuid"] == r["uuid"] or o["song_key"] != r["song_key"]:
                    continue
                for cand_end in (o["song_last_split_sec"], o["song_end_sec"]):
                    if cand_end is None:
                        continue
                    diff = abs(cand_end - r["song_start_sec"])
                    if diff < best_diff:
                        best_diff = diff
                        src_row = o
        if src_row is not None:
            r["is_continued"] = True
            if not r["continued_from"]:
                r["continued_from"] = src_row["name"]
            if not r["continued_from_uuid"]:
                r["continued_from_uuid"] = src_row["uuid"]
            r["continued_from_key"] = f"{src_row['flashback']}|{src_row['uuid']}"
            if not src_row["continued_in"]:
                src_row["continued_in"] = r["name"]
                src_row["continued_in_key"] = f"{r['flashback']}|{r['uuid']}"

    # Build clean human-readable Song Part labels for every replay
    for r in rows:
        if not r["has_music"] or r["song_start_sec"] is None:
            continue
        rng = (f"{_fmt_song_sec(r['song_start_sec'])}→{_fmt_song_sec(r['song_end_sec'])}"
               if r["song_end_sec"] is not None else f"@{_fmt_song_sec(r['song_start_sec'])}")
        if r["is_continued"]:
            if r["continued_from"]:
                r["song_part_label"] = f"↪ {rng} (from {_short_replay_label(r['continued_from'], 20)})"
            else:
                r["song_part_label"] = f"↪ {rng} (cont.)"
        else:
            r["song_part_label"] = rng

    rows.sort(key=lambda r: (0 if (r["has_music"] or r["note"] or r["status"]) else (1 if (r["captions"] or r["keyframes_total"]) else 2),
                             -(datetime.fromisoformat(r["added_at"]).timestamp() if r["added_at"] else 0.0),
                             r["instance"].lower(), r["file"].lower()))
    return rows


def recording_timeline_data(
    flashback_dir: str,
    uid: str,
    *,
    total_ticks: int = 0,
    cpy_db: dict | None = None,
) -> dict:
    """Extract a complete timeline map of everything inside Flashback recording *uid* without opening Minecraft.

    Reads ``editor_states/<uid>.json`` (export range, all keyframe tracks, timelapses, speed ramps, audio ticks)
    and ``mcsm/<uid>.json`` (all songs, timeline markers, 3D/2D captions, server events) so the desktop manager
    can render a full multi-track visual mini-timeline.
    """
    from . import copyright_test as cpy

    doc = read_panel(flashback_dir, uid)
    ep = os.path.join(flashback_dir, "editor_states", f"{uid}.json")
    ed: dict = {}
    if os.path.isfile(ep):
        try:
            with open(ep, encoding="utf-8") as fh:
                ed = json.load(fh)
        except (OSError, ValueError):
            ed = {}
    scenes = ed.get("scenes") or []
    sc = {}
    if scenes:
        sidx = ed.get("sceneIndex", 0)
        sc = scenes[sidx] if isinstance(sidx, int) and 0 <= sidx < len(scenes) else scenes[0]

    es = sc.get("exportStartTicks")
    ee = sc.get("exportEndTicks")
    exp_start = int(es) if isinstance(es, (int, float)) and es >= 0 else None
    exp_end = int(ee) if isinstance(ee, (int, float)) and ee > (exp_start or 0) else None

    kf_colors = {
        "CAMERA": "#38bdf8",
        "CAMERA_ORBIT": "#60a5fa",
        "TRACK_ENTITY": "#22d3ee",
        "FOV": "#a78bfa",
        "CAMERA_SHAKE": "#f472b6",
        "TIME_OF_DAY": "#facc15",
        "FREEZE": "#94a3b8",
        "SPEED": "#fb923c",
        "TIMELAPSE": "#f97316",
    }

    keyframes: list[dict] = []
    timelapses: list[dict] = []
    audio_track_ticks: dict[str, list[int]] = {}
    max_tick = int(total_ticks or 0)
    if exp_end and exp_end > max_tick:
        max_tick = exp_end

    for tr in sc.get("keyframeTracks") or []:
        if not isinstance(tr, dict):
            continue
        ktype = str(tr.get("keyframeType") or "OTHER").upper()
        kfs = tr.get("keyframesByTick") or {}
        tname = str(tr.get("customName") or "")
        sorted_ticks = sorted(int(t) for t in kfs.keys() if str(t).lstrip("-").isdigit())
        if sorted_ticks and sorted_ticks[-1] > max_tick:
            max_tick = sorted_ticks[-1]

        if ktype == "AUDIO":
            if sorted_ticks:
                audio_track_ticks[tname or "mcsm music"] = sorted_ticks
            continue

        if ktype == "TIMELAPSE" and sorted_ticks:
            # Flashback TIMELAPSE track: 1 keyframe = [0..t0], 2+ keyframes = consecutive spans [t_i..t_{i+1}]
            if len(sorted_ticks) == 1:
                t0, t1 = 0, sorted_ticks[0]
                kf_obj = kfs.get(str(sorted_ticks[0])) or {}
                out_s = float(kf_obj.get("value") or kf_obj.get("length") or 0.0)
                if out_s <= 0:
                    # Try reading seconds from customName like "Timelapse #1 (20s)"
                    m_s = re.search(r"\((\d+(?:\.\d+)?)s\)", tname)
                    out_s = float(m_s.group(1)) if m_s else max(1.0, (t1 - t0) / 20.0)
                raw_s = max(0.05, (t1 - t0) / 20.0)
                spd = round(raw_s / max(0.1, out_s), 1)
                timelapses.append({
                    "start_tick": t0,
                    "end_tick": t1,
                    "output_sec": round(out_s, 1),
                    "speed_x": spd,
                    "kind": "TIMELAPSE",
                    "label": tname or f"Timelapse ({out_s:.0f}s · {spd:.1f}×)",
                })
            else:
                for i in range(len(sorted_ticks) - 1):
                    t0, t1 = sorted_ticks[i], sorted_ticks[i + 1]
                    kf_obj = kfs.get(str(t1)) or kfs.get(str(t0)) or {}
                    out_s = float(kf_obj.get("value") or kf_obj.get("length") or 0.0)
                    if out_s <= 0:
                        m_s = re.search(r"\((\d+(?:\.\d+)?)s\)", tname)
                        out_s = float(m_s.group(1)) if m_s else max(1.0, (t1 - t0) / 20.0)
                    raw_s = max(0.05, (t1 - t0) / 20.0)
                    spd = round(raw_s / max(0.1, out_s), 1)
                    timelapses.append({
                        "start_tick": t0,
                        "end_tick": t1,
                        "output_sec": round(out_s, 1),
                        "speed_x": spd,
                        "kind": "TIMELAPSE",
                        "label": tname or f"Timelapse ({out_s:.0f}s · {spd:.1f}×)",
                    })
            continue

        if ktype == "SPEED" and len(sorted_ticks) >= 2:
            for i in range(len(sorted_ticks) - 1):
                t0, t1 = sorted_ticks[i], sorted_ticks[i + 1]
                v0 = kfs.get(str(t0)) or {}
                spd_val = float(v0.get("value") or 1.0) if isinstance(v0, dict) else 1.0
                if abs(spd_val - 1.0) > 0.05:
                    timelapses.append({
                        "start_tick": t0,
                        "end_tick": t1,
                        "output_sec": round(max(0.05, (t1 - t0) / (20.0 * max(0.05, spd_val))), 1),
                        "speed_x": round(spd_val, 2),
                        "kind": "SPEED",
                        "label": f"{tname or 'Speed'} ({spd_val:.1f}×)",
                    })

        full_lbl, short_lbl = _KF_LABELS.get(ktype, (ktype.title(), ktype.title()))
        col = kf_colors.get(ktype, "#cbd5e1")
        for tk in sorted_ticks:
            keyframes.append({"tick": tk, "kind": ktype, "label": short_lbl, "full_label": full_lbl, "color": col})

    # Build piecewise tick -> real_video_sec mapping so song spans accurately stretch across timelapses!
    tl_sorted = sorted([t for t in timelapses if t["kind"] == "TIMELAPSE" and t["end_tick"] > t["start_tick"]],
                       key=lambda x: x["start_tick"])

    def _speed_at(tick_pos: int) -> float:
        for seg in tl_sorted:
            if seg["start_tick"] <= tick_pos < seg["end_tick"]:
                return max(0.05, float(seg["speed_x"] or 1.0))
        return 1.0

    # Collect critical boundary ticks for fast exact tick <-> real_sec conversion
    bounds = sorted({0, max(1, max_tick)} | {b for s in tl_sorted for b in (s["start_tick"], s["end_tick"])})
    seg_real: list[tuple[int, int, float, float, float]] = []  # (t0, t1, r0, r1, speed)
    r_cur = 0.0
    for i in range(len(bounds) - 1):
        t0, t1 = bounds[i], bounds[i + 1]
        if t1 <= t0:
            continue
        spd = _speed_at(t0)
        r_len = (t1 - t0) / (20.0 * spd)
        seg_real.append((t0, t1, r_cur, r_cur + r_len, spd))
        r_cur += r_len

    def tick_to_real_sec(tk: int) -> float:
        if tk <= 0 or not seg_real:
            return max(0.0, tk / 20.0)
        for t0, t1, r0, r1, spd in seg_real:
            if tk <= t1:
                return r0 + (tk - t0) / (20.0 * spd)
        last = seg_real[-1]
        return last[3] + (tk - last[1]) / 20.0

    def real_sec_to_tick(rsec: float) -> int:
        if rsec <= 0.0 or not seg_real:
            return 0
        for t0, t1, r0, r1, spd in seg_real:
            if rsec <= r1:
                return int(round(t0 + (rsec - r0) * 20.0 * spd))
        last = seg_real[-1]
        return int(round(last[1] + (rsec - last[3]) * 20.0))

    # Songs (ALL songs in this recording!)
    cdb = cpy_db if cpy_db is not None else cpy.load_db()
    ed_sum = editor_state_summary(flashback_dir, uid)
    raw_songs = [s for s in (doc.get("songs") or []) if isinstance(s, dict) and (s.get("file") or s.get("wav") or s.get("name"))]
    if not raw_songs and isinstance(doc.get("music"), dict) and (doc["music"].get("file") or doc["music"].get("name")):
        raw_songs = [doc["music"]]

    songs_out: list[dict] = []
    for s in raw_songs:
        tname = str(s.get("track_name") or "mcsm music")
        aticks = audio_track_ticks.get(tname) or []
        if aticks:
            s_tick = aticks[0]
        elif float(s.get("start") or 0.0) > 0.001:
            s_tick = real_sec_to_tick(float(s["start"]))
        elif exp_start is not None:
            s_tick = exp_start
        else:
            s_tick = 0

        st0, st1, sd0 = _compute_song_segment(s, ed_sum)
        off_s = float(st0 if st0 is not None else (s.get("offset") or 0.0))
        spd_s = float(s.get("speed") or 1.0)
        if spd_s < 0.5 or spd_s > 2.0:
            spd_s = 1.0
        clip_len = float(s.get("clip_length") or 0.0)
        if clip_len > 0.1:
            real_dur = clip_len / spd_s
        elif st1 is not None and st1 > off_s + 0.1:
            real_dur = (st1 - off_s) / spd_s
        elif sd0 is not None and sd0 > off_s + 0.1:
            real_dur = (sd0 - off_s) / spd_s
        else:
            real_dur = 180.0
        start_r = tick_to_real_sec(s_tick)
        e_tick = real_sec_to_tick(start_r + real_dur)
        if max_tick > 0:
            e_tick = min(max_tick, max(s_tick + 1, e_tick))
        end_song_s = off_s + real_dur * spd_s
        sf = str(s.get("file") or s.get("wav") or "")
        sn = str(s.get("name") or (os.path.basename(sf) if sf else "Song"))
        sn_clean = cpy.clean_song_title(sn) or sn
        cinfo = cpy.get_status(sf or sn, cdb)
        songs_out.append({
            "name": sn_clean,
            "raw_name": sn,
            "file": sf,
            "track_name": tname,
            "start_tick": s_tick,
            "end_tick": e_tick,
            "start_real_sec": round(start_r, 1),
            "end_real_sec": round(start_r + real_dur, 1),
            "real_dur_sec": round(real_dur, 1),
            "offset_sec": round(off_s, 1),
            "end_song_sec": round(end_song_s, 1),
            "range_label": f"{_fmt_song_sec(off_s)}→{_fmt_song_sec(end_song_s)}",
            "yt_status": cinfo.get("status") or "",
            "yt_label": cinfo.get("label") or "Untested",
        })

    # Markers, Captions & Events
    markers_out = []
    for mk in doc.get("markers") or []:
        if not isinstance(mk, dict):
            continue
        tk = int(mk.get("tick") or 0)
        if tk > max_tick:
            max_tick = tk
        markers_out.append({
            "tick": tk,
            "title": str(mk.get("title") or "Marker"),
            "category": str(mk.get("category") or "Highlight"),
            "colour": str(mk.get("colour") or "#FFCC33"),
            "note": str(mk.get("note") or ""),
        })

    captions_out = []
    for cp in doc.get("captions") or []:
        if not isinstance(cp, dict):
            continue
        t0 = int(cp.get("start_tick") or 0)
        t1 = int(cp.get("end_tick") if cp.get("end_tick") is not None and int(cp.get("end_tick")) > t0 else t0 + 80)
        if t1 > max_tick:
            max_tick = t1
        captions_out.append({
            "start_tick": t0,
            "end_tick": t1,
            "text": str(cp.get("text") or "Caption").replace("\n", " ")[:48],
            "screen_mode": bool(cp.get("screen_mode")),
        })

    events_out = []
    for ev in doc.get("events") or []:
        if not isinstance(ev, dict):
            continue
        tk = int(ev.get("tick") or 0)
        if tk > max_tick:
            max_tick = tk
        events_out.append({
            "tick": tk,
            "kind": str(ev.get("kind") or "event"),
            "player": str(ev.get("player") or ""),
            "text": str(ev.get("text") or ""),
        })

    max_tick = max(20, max_tick)
    real_total = tick_to_real_sec(exp_end) - tick_to_real_sec(exp_start) if (exp_start is not None and exp_end is not None) else tick_to_real_sec(max_tick)

    return {
        "uid": uid,
        "name": str(doc.get("name") or uid),
        "total_ticks": max_tick,
        "export_start": exp_start,
        "export_end": exp_end,
        "real_total_sec": round(max(0.0, real_total), 1),
        "songs": songs_out,
        "timelapses": timelapses,
        "keyframes": keyframes,
        "markers": markers_out,
        "captions": captions_out,
        "events": events_out,
    }


def _sync_edit_audio_track(flashback_dir: str, uid: str, audio_file: str | None, start_sec: float = 0.0,
                           remove_names: set[str] | list[str] | None = None) -> bool:
    """Put (or remove) *audio_file* on Flashback's native ``AUDIO`` track (``mcsm music``) in
    ``editor_states/<uid>.json`` so it appears directly on Flashback's timeline.

    Always snapshots the edit via :mod:`mcsm.editbackup` first. Does nothing if the replay has no
    ``editor_states/<uid>.json`` yet (the Flashback add-on can also add it live with one click).
    """
    edit_path = os.path.join(flashback_dir, "editor_states", f"{uid}.json")
    if not os.path.isfile(edit_path):
        return False
    try:
        with open(edit_path, encoding="utf-8") as fh:
            state = json.load(fh)
        scenes = state.get("scenes") or []
        if not scenes:
            return False
        idx = int(state.get("sceneIndex") or 0)
        sc = scenes[idx if 0 <= idx < len(scenes) else 0]
        export_start = int(sc.get("exportStartTicks") or 0)
        tick = max(0, export_start + int(round(float(start_sec) * 20.0)))
        from . import videomusic as vm
        vm.set_audio_track(edit_path, audio_file, tick, remove_names=remove_names)
        return True
    except Exception:
        return False


def set_music(flashback_dir: str, uid: str, song_path: str | None, *, sync_timeline: bool = True, **kwargs) -> dict | None:
    """Attach (or clear, when *song_path* is None) a music track + beats in *uid*'s sidecar JSON,
    and also place/remove it on Flashback's native AUDIO timeline track when an edit exists."""
    doc = read_panel(flashback_dir, uid)
    old_songs = doc.get("songs") if isinstance(doc.get("songs"), list) else []
    if not song_path:
        remove_names = {s.get("track_name") for s in old_songs if isinstance(s, dict) and s.get("track_name")}
        if isinstance(doc.get("music"), dict) and doc["music"].get("track_name"):
            remove_names.add(doc["music"]["track_name"])
        doc["music"] = None
        doc["songs"] = []
        save_panel(flashback_dir, uid, doc)
        if sync_timeline:
            _sync_edit_audio_track(flashback_dir, uid, None, remove_names=remove_names)
        return None
    entry = build_music_entry(song_path, flashback_dir, **kwargs)
    doc["music"] = entry
    if len(old_songs) > 1:
        doc["songs"] = [entry, *old_songs[1:]]
    else:
        doc["songs"] = [entry]
    save_panel(flashback_dir, uid, doc)
    if sync_timeline:
        _sync_edit_audio_track(flashback_dir, uid, entry.get("timeline_file") or entry.get("wav") or entry["file"],
                               entry.get("start") or 0.0)
    return entry


def make_safe_copy(flashback_dir: str, replay_uid: str, label: str = "edit",
                   data: m.ServerData | None = None, *, clean_edit: bool = False) -> dict:
    """Duplicate a Flashback replay into a safe MCSM copy (new UUID, optional copied edit_state & sidecar,
    registered in ``flashback/mcsm/registry.json``). Original ``.zip`` and ``editor_states`` are never modified.

    When *clean_edit* is True (e.g. creating a fresh Part 2 / Part 3 copy), starts with a blank Flashback
    timeline and clears prior captions/music while preserving server events & moments.
    """
    import shutil as sh_mod
    rdir = os.path.join(flashback_dir, "replays")
    src_zip = None
    src_meta = None
    for name in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if not name.lower().endswith(".zip"):
            continue
        p = os.path.join(rdir, name)
        try:
            with zipfile.ZipFile(p) as z:
                meta = json.loads(z.read("metadata.json"))
            if meta.get("uuid") == replay_uid:
                src_zip, src_meta = p, meta
                break
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue
    if not src_zip or not src_meta:
        raise FileNotFoundError(f"replay {replay_uid} not found in {rdir}")

    new_uid = str(uuid_mod.uuid4())
    orig_name = src_meta.get("name") or os.path.splitext(os.path.basename(src_zip))[0]
    clean_orig_name = re.sub(r"\s*\(mcsm [^)]*\)\s*$", "", orig_name, flags=re.I).strip() or orig_name
    new_name = f"{clean_orig_name} (mcsm {label})"
    raw_stem = os.path.splitext(os.path.basename(src_zip))[0]
    stem = re.sub(r"\s*\(mcsm [^)]*\)\s*$", "", raw_stem, flags=re.I).strip() or raw_stem
    dst_zip = os.path.join(rdir, f"{stem} (mcsm {label}).zip")
    n = 2
    while os.path.exists(dst_zip):
        dst_zip = os.path.join(rdir, f"{stem} (mcsm {label} {n}).zip")
        n += 1

    # Copy the replay zip via 7-Zip (when installed) or ZIP64 fallback, replacing only metadata.json
    orig_root_uid = src_meta.get("original_uuid_mcsm") or replay_uid
    new_meta = {**src_meta, "uuid": new_uid, "name": new_name, "original_uuid_mcsm": orig_root_uid}
    from . import ziputil
    ziputil.update_zip_copy(src_zip, dst_zip, {"metadata.json": json.dumps(new_meta, indent=2).encode("utf-8")})

    # Copy editor_states/<old>.json -> editor_states/<new>.json (unless clean_edit requested)
    est_dir = os.path.join(flashback_dir, "editor_states")
    old_edit = os.path.join(est_dir, f"{replay_uid}.json")
    new_edit = os.path.join(est_dir, f"{new_uid}.json")
    if not clean_edit and os.path.isfile(old_edit) and not os.path.exists(new_edit):
        os.makedirs(est_dir, exist_ok=True)
        sh_mod.copyfile(old_edit, new_edit + ".part")
        os.replace(new_edit + ".part", new_edit)

    # Copy sidecar (events, moments, captions, music) -> mcsm/<new>.json (new copy starts unsequenced)
    old_doc = read_panel(flashback_dir, replay_uid)
    if clean_edit:
        new_doc = {
            "version": VERSION,
            "replay": new_uid,
            "name": new_name,
            "file": os.path.basename(dst_zip),
            "copy": True,
            "seq_order": 0,
            "note": "",
            "status": "",
            "exported_file": "",
            "events": list(old_doc.get("events") or []),
            "moments": list(old_doc.get("moments") or []),
            "music": None,
            "songs": [],
            "groups": [],
            "captions": [],
        }
    else:
        new_doc = {**old_doc, "replay": new_uid, "name": new_name, "file": os.path.basename(dst_zip),
                   "copy": True, "seq_order": 0}
    save_panel(flashback_dir, new_uid, new_doc)

    # Register in flashback/mcsm/registry.json so mcsm-link unlocks it as a safe copy
    fbm.register_copy(dst_zip, new_uid, orig_root_uid, label, new_name)

    # Auto-sync server events & moments onto the new safe copy when a server is loaded
    if data is not None and not new_doc.get("events"):
        try:
            write_all(data, [flashback_dir], say=lambda _m: None)
        except Exception:
            pass

    return {"uuid": new_uid, "name": new_name, "file": os.path.basename(dst_zip),
            "path": dst_zip, "flashback": flashback_dir, "original": orig_root_uid}


def make_next_part_copy(flashback_dir: str, replay_uid: str, *, part_num: int | None = None,
                        seq_order: int = 0, attach_handoff: bool = False,
                        data: m.ServerData | None = None) -> dict:
    """Create a fresh Safe Copy for returning to a different part of an already-used recording
    (e.g. ``Part 2``, ``Part 3``, ``Part 4``), cleanly separated from Part 1's keyframes/lyrics.

    Resolves back to the clean Original replay when available, auto-numbers the next Part label,
    saves ``seq_order`` + Note (``Part N``), and optionally attaches the saved continued song.
    """
    reg = fbm.registry(flashback_dir).get("copies") or {}
    rdir = os.path.join(flashback_dir, "replays")
    zips_by_uid: dict[str, tuple[str, dict]] = {}
    for fname in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if not fname.lower().endswith(".zip"):
            continue
        zp = os.path.join(rdir, fname)
        try:
            with zipfile.ZipFile(zp) as z:
                meta = json.loads(z.read("metadata.json"))
            u = meta.get("uuid")
            if u:
                zips_by_uid[u] = (zp, meta)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue

    if replay_uid not in zips_by_uid:
        raise FileNotFoundError(f"replay {replay_uid} not found in {rdir}")

    # Trace back to original UUID if replay_uid is a Safe Copy
    cur_meta = zips_by_uid[replay_uid][1]
    orig_uid = cur_meta.get("original_uuid_mcsm") or (reg.get(replay_uid) or {}).get("original") or replay_uid
    base_uid = orig_uid if orig_uid in zips_by_uid else replay_uid

    # Count existing parts/copies derived from the same original so Part 2 -> Part 3 -> Part 4 auto-increments
    if part_num is None:
        max_part = 1
        sib_copies = 0
        for u, (_zp, meta) in zips_by_uid.items():
            u_orig = meta.get("original_uuid_mcsm") or (reg.get(u) or {}).get("original")
            if u != orig_uid and (u_orig == orig_uid or u == replay_uid):
                sib_copies += 1
                nm = str(meta.get("name") or "")
                mm = re.search(r"\bpart\s*(\d+)\b", nm, re.I)
                if mm:
                    max_part = max(max_part, int(mm.group(1)))
                d = read_panel(flashback_dir, u)
                mm2 = re.search(r"\bpart\s*(\d+)\b", str(d.get("note") or ""), re.I)
                if mm2:
                    max_part = max(max_part, int(mm2.group(1)))
        part_n = max(2, max_part + 1, sib_copies + 1)
    else:
        part_n = max(2, int(part_num))

    res = make_safe_copy(flashback_dir, base_uid, label=f"part {part_n}", data=data, clean_edit=True)
    new_uid = res["uuid"]
    set_note(
        flashback_dir, new_uid,
        note=f"Part {part_n}",
        seq_order=max(0, int(seq_order or 0)),
        name=res["name"], file=res["file"], copy=True,
    )

    continued_song = ""
    if attach_handoff and read_music_handoff():
        try:
            hres = attach_handoff_to_copy(flashback_dir, new_uid)
            continued_song = str(hres.get("name") or "")
        except Exception:
            continued_song = ""

    return {
        **res,
        "part_num": part_n,
        "seq_order": max(0, int(seq_order or 0)),
        "continued_song": continued_song,
    }


def delete_safe_copy(flashback_dir: str, replay_uid: str) -> dict:
    """Delete an MCSM safe copy (its replay ``.zip``, ``editor_states/<uid>.json``, sidecar
    ``mcsm/<uid>.json``, and registry entry). Always refuses to delete original recordings."""
    from . import editbackup
    fbm.register_existing(flashback_dir)
    reg = fbm.registry(flashback_dir)
    copies = reg.get("copies") or {}
    doc = read_panel(flashback_dir, replay_uid)

    rdir = os.path.join(flashback_dir, "replays")
    target_zip = None
    target_name = doc.get("name") or replay_uid
    for fname in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if not fname.lower().endswith(".zip"):
            continue
        zp = os.path.join(rdir, fname)
        try:
            with zipfile.ZipFile(zp) as z:
                meta = json.loads(z.read("metadata.json"))
            if meta.get("uuid") == replay_uid:
                target_zip = zp
                target_name = meta.get("name") or fname
                break
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue

    is_copy = (
        replay_uid in copies
        or bool(doc.get("copy"))
        or (target_zip is not None and bool(fbm._COPY_FILE.search(os.path.basename(target_zip))))
    )
    if not is_copy:
        raise ValueError(f"'{target_name}' is an ORIGINAL replay and cannot be deleted here (only Safe Copies can be deleted).")

    removed_files: list[str] = []
    if target_zip and os.path.isfile(target_zip):
        os.remove(target_zip)
        removed_files.append(target_zip)

    edit_path = os.path.join(flashback_dir, "editor_states", f"{replay_uid}.json")
    if os.path.isfile(edit_path):
        try:
            editbackup.snapshot(edit_path, "before deleting safe copy")
        except Exception:
            pass
        os.remove(edit_path)
        removed_files.append(edit_path)

    sp = panel_path(flashback_dir, replay_uid)
    if os.path.isfile(sp):
        os.remove(sp)
        removed_files.append(sp)

    if replay_uid in copies:
        copies.pop(replay_uid, None)
        reg_path = os.path.join(fbm.mcsm_dir(flashback_dir), "registry.json")
        if os.path.isfile(reg_path):
            with open(reg_path + ".part", "w", encoding="utf-8") as fh:
                json.dump(reg, fh, indent=1)
            os.replace(reg_path + ".part", reg_path)

    return {"uuid": replay_uid, "name": target_name, "removed": removed_files}


def write_auto_open(flashback_dir: str, replay_path: str, tick: int | None = None) -> str:
    """Write a one-shot trigger file so ``mcsm-link`` auto-opens *replay_path* when Flashback boots."""
    import time
    d = fbm.mcsm_dir(flashback_dir)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "auto_open.json")
    payload: dict = {"path": os.path.abspath(replay_path), "ts": time.time()}
    if tick is not None and int(tick) >= 0:
        payload["tick"] = int(tick)
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    os.replace(p + ".part", p)
    return p


def write_auto_export(flashback_dir: str, jobs: list[dict]) -> str:
    """Write a one-shot ``auto_export.json`` trigger so ``mcsm-link 0.8.9+`` opens & exports *jobs* automatically."""
    import time
    d = fbm.mcsm_dir(flashback_dir)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "auto_export.json")
    payload = {"ts": time.time(), "jobs": jobs}
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(p + ".part", p)
    return p


def next_free_clip_number(folder: str) -> int:
    """Return the next unused sequential ``NN_`` clip number in *folder* (e.g. ``01_Intro.mp4`` -> ``2``)."""
    max_n = 0
    if folder and os.path.isdir(folder):
        for fn in os.listdir(folder):
            if not fn.lower().endswith((".mp4", ".mov", ".mkv", ".webm")):
                continue
            mm = re.match(r"^(\d{1,3})[_\-\s]+", fn.strip())
            if mm:
                try:
                    max_n = max(max_n, int(mm.group(1)))
                except ValueError:
                    pass
    return max_n + 1


def sanitize_clip_slug(raw: str) -> str:
    """Clean a replay name/note into a safe Windows clip filename stem."""
    s = (raw or "").strip()
    s = re.sub(r"^\d{4}[-.]\d{2}[-.]\d{2}(?:[T _-]+\d{2}[.:_-]\d{2}(?:[.:_-]\d{2})?)?\s*[—\-–]*\s*", "", s)
    s = re.sub(r"\s*\((?:mcsm[^)]*|copy[^)]*|highlights?|watch)\)\s*$", "", s, flags=re.I)
    paren = s.find(" (")
    if paren > 4:
        s = s[:paren]
    s = re.sub(r"\.(?:mp4|mov|mkv|webm)$", "", s, flags=re.I)
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", s)
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"_+", "_", s).strip("._-")
    if len(s) > 36:
        s = s[:36].rstrip("_")
    return s or "Clip"


def trigger_flashback_export(flashback_dir: str, jobs: list[dict], instance_name: str = "") -> dict:
    """Trigger Flashback native export for one or more *jobs* in *flashback_dir*.

    - If that Minecraft instance is already running with ``mcsm-link 0.8.9+``, sends ``POST /export-replay``
      directly (starts immediately if the replay is open, or switches into it and exports automatically).
    - Otherwise writes ``auto_export.json`` and launches that PrismLauncher instance so ``mcsm-link``
      boots straight into the replay and exports automatically with zero manual clicks.
    """
    from . import flashlink
    if not jobs:
        raise ValueError("No export jobs provided")
    for j in jobs:
        rp = j.get("replay_path") or ""
        if not rp or not os.path.exists(rp):
            raise FileNotFoundError(f"Replay file not found: {rp}")
        out_p = j.get("output_path") or ""
        if not out_p:
            raise ValueError("Missing output_path for export job")
        os.makedirs(os.path.dirname(os.path.abspath(out_p)) or ".", exist_ok=True)

    fb_abs = os.path.abspath(flashback_dir)
    pick = next((f for f in fbm.flashback_folders() if os.path.abspath(f["path"]) == fb_abs), None)
    inst_name = instance_name or (pick.get("name") if pick else "") or os.path.basename(os.path.dirname(fb_abs))

    link = flashlink.find_link_for_instance(flashback_dir)
    if link is not None:
        try:
            payload = jobs[0] if len(jobs) == 1 else {"jobs": jobs}
            res = link.export_replay(payload)
            if res.get("ok"):
                return {
                    "mode": "live",
                    "instance": inst_name,
                    "count": len(jobs),
                    "outputs": [j["output_path"] for j in jobs],
                    "message": (
                        f"Started export in running {inst_name}: {os.path.basename(jobs[0]['output_path'])}"
                        if len(jobs) == 1
                        else f"Scheduled {len(jobs)} exports in running {inst_name}!"
                    ),
                }
            err = res.get("error") or ""
            if "multiplayer" in err.lower():
                raise RuntimeError(err)
            if "404" in err or "not found" in err.lower():
                write_auto_export(flashback_dir, jobs)
                return {
                    "mode": "running_old_mod",
                    "instance": inst_name,
                    "count": len(jobs),
                    "outputs": [j["output_path"] for j in jobs],
                    "message": f"{inst_name} is running an older mcsm-link (< 0.8.9). Close it, click 'Install add-on…', and restart — your export is queued in auto_export.json!",
                }
            raise RuntimeError(err or "Export failed in running Minecraft instance")
        except OSError:
            pass

    write_auto_export(flashback_dir, jobs)
    if pick and pick.get("launcher") and pick.get("launcher") != "PrismLauncher":
        return {
            "mode": "manual",
            "instance": inst_name,
            "count": len(jobs),
            "outputs": [j["output_path"] for j in jobs],
            "message": f"Queued {len(jobs)} export(s) — launch {inst_name} ({pick.get('launcher')}) and mcsm-link will export automatically.",
        }
    fbm.launch_instance(inst_name)
    return {
        "mode": "launched",
        "instance": inst_name,
        "count": len(jobs),
        "outputs": [j["output_path"] for j in jobs],
        "message": (
            f"Launching {inst_name} — will auto-open & export {os.path.basename(jobs[0]['output_path'])}!"
            if len(jobs) == 1
            else f"Launching {inst_name} — will auto-export {len(jobs)} clip(s) in order!"
        ),
    }


def open_in_flashback(flashback_dir: str, replay_file_or_path: str, instance_name: str = "",
                      tick: int | None = None) -> dict:
    """Open *replay_file_or_path* straight inside the matching Minecraft Flashback instance.

    - If that exact Minecraft instance is already running with ``mcsm-link`` 0.7.3+, switches straight
      into the replay via ``POST /open-replay`` (and jumps straight to *tick* on ``0.8.28+``!)
      without launching a duplicate Minecraft window.
    - Otherwise writes ``auto_open.json`` and launches that exact Prism Launcher instance so
      ``mcsm-link`` opens the replay automatically as soon as Minecraft reaches the title screen.
    """
    from . import flashlink
    replay_path = (replay_file_or_path if os.path.isabs(replay_file_or_path)
                   else os.path.join(flashback_dir, "replays", replay_file_or_path))
    if not os.path.exists(replay_path):
        raise FileNotFoundError(f"Replay not found: {replay_path}")

    fb_abs = os.path.abspath(flashback_dir)
    pick = next((f for f in fbm.flashback_folders() if os.path.abspath(f["path"]) == fb_abs), None)
    inst_name = instance_name or (pick.get("name") if pick else "") or os.path.basename(os.path.dirname(fb_abs))
    shown = os.path.basename(replay_path)
    at_msg = f" @ {fmt_marker_tick(tick)}" if (tick is not None and int(tick) >= 0) else ""

    # 1. If that exact instance is already running, ask mcsm-link to open the replay directly!
    link = flashlink.find_link_for_instance(flashback_dir)
    if link is not None:
        try:
            res = link.open_replay(replay_path, tick=tick)
            if res.get("ok"):
                return {
                    "mode": "live",
                    "instance": inst_name,
                    "replay_path": replay_path,
                    "message": f"Opening '{shown}'{at_msg} directly inside running {inst_name}!",
                }
            err = res.get("error") or ""
            if "multiplayer" in err.lower():
                raise RuntimeError(err)
        except OSError:
            pass
        # Older mcsm-link running (< 0.7.3): write trigger file and let user know
        write_auto_open(flashback_dir, replay_path, tick=tick)
        return {
            "mode": "running_old_mod",
            "instance": inst_name,
            "replay_path": replay_path,
            "message": f"{inst_name} is already running (restart it after updating mcsm-link to auto-open '{shown}'{at_msg}, or pick it in Flashback).",
        }

    # 2. Not running yet: write 1-shot auto_open.json and launch the exact Prism Launcher instance
    write_auto_open(flashback_dir, replay_path, tick=tick)
    if pick and pick.get("launcher") and pick.get("launcher") != "PrismLauncher":
        return {
            "mode": "manual",
            "instance": inst_name,
            "replay_path": replay_path,
            "message": f"Queued '{shown}'{at_msg} to auto-open — start {inst_name} ({pick.get('launcher')}) and it will load straight into Flashback.",
        }
    fbm.launch_instance(inst_name)
    return {
        "mode": "launched",
        "instance": inst_name,
        "replay_path": replay_path,
        "message": f"Launching {inst_name} — '{shown}'{at_msg} will open automatically in Flashback!",
    }


def panel_data(data: m.ServerData, r: m.Replay, moments: list[dict] | None = None) -> dict:
    """Events and moments during recording *r*, in its ticks."""
    if r.start is None:
        return {"events": [], "moments": []}
    t0 = r.start
    t1 = r.end or t0
    events = []
    for e in data.events:
        if e.type in KINDS and t0 <= e.time <= t1:
            events.append({"tick": int(round((e.time - t0).total_seconds() * 20)), "kind": e.type,
                           "player": e.player or "", "text": (e.text or "")[:200]})
    ms0, ms1 = int(t0.timestamp() * 1000), int(t1.timestamp() * 1000)
    out_m = []
    for mo in moments or []:
        m_start = int(mo.get("start") or 0)
        m_end = int(mo.get("end") or m_start)
        if m_end < ms0 or m_start > ms1:
            continue
        # Skip imprecise multi-day backup-diff stat milestones (e.g. "first villager trade"
        # spanning weeks between backups) — they have no exact timestamp and would clamp to 0:00!
        span_ms = m_end - m_start
        if span_ms > 6 * 3600 * 1000:
            continue
        if m_start < ms0 - 300_000 and m_end > ms1 + 300_000:
            continue
        out_m.append({"tick": max(0, int((m_start - ms0) / 50)), "end_tick": int((min(m_end, ms1) - ms0) / 50),
                      "title": mo.get("title", "")[:160], "score": mo.get("score", 0),
                      "mood": mo.get("mood") or "", "tags": list(mo.get("tags") or [])})
    out_m.sort(key=lambda x: x["tick"])
    return {"events": events, "moments": out_m}


def write_all(data: m.ServerData, flashback_dirs: list[str] | None = None, say=print,
              tracks: dict | None = None) -> dict:
    """Write the panel's file for every recording of *data* that is in a Flashback replays folder.

    Preserves any existing ``captions`` and ``music`` already stored in each sidecar file.
    """
    from . import moments as mo
    if flashback_dirs is None:
        flashback_dirs = [f["path"] for f in fbm.flashback_folders()]
    by_id = {str(r.raw_meta.get("uuid")): r for r in data.replays if r.raw_meta.get("uuid")}
    by_stem = {}
    by_path = {}
    for r in data.replays:
        norm_p = r.path.replace("\\", "/").rstrip("/")
        by_stem.setdefault(_stem(norm_p.split("/")[-1]), r)
        by_path[os.path.normcase(norm_p)] = r
        if getattr(r, "recorded_player", None):
            by_stem.setdefault(f"{_stem(norm_p.split('/')[-1])}|{r.recorded_player.lower()}", r)
    moments = mo.find_moments(data, tracks=tracks)
    out = {"written": 0, "unknown": 0}
    for fb in flashback_dirs:
        fbm.register_existing(fb)
        reg = fbm.registry(fb)["copies"]
        d = os.path.join(fb, "replays")
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not name.lower().endswith(".zip"):
                continue
            try:
                with zipfile.ZipFile(os.path.join(d, name)) as z:
                    meta = json.loads(z.read("metadata.json"))
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                continue
            uid = meta.get("uuid")
            if not uid:
                continue
            copy = reg.get(uid)
            mcpr_name = str(meta.get("mcsm_converted_from_mcpr") or "")
            mcpr_src = str(meta.get("mcsm_source_path") or "").replace("\\", "/")
            mcpr_player = str(meta.get("mcsm_source_player") or "").lower()
            mcpr_stem = _stem(mcpr_name) if mcpr_name else ""
            r = (
                by_id.get(uid)
                or (by_id.get(str(copy.get("original"))) if copy else None)
                or (next((rr for k, rr in by_path.items() if mcpr_src and os.path.normcase(mcpr_src).endswith(k)), None) if mcpr_src else None)
                or (by_stem.get(f"{mcpr_stem}|{mcpr_player}") if (mcpr_stem and mcpr_player) else None)
                or (by_stem.get(mcpr_stem) if mcpr_stem else None)
                or by_stem.get(_stem(name))
            )
            if r is None:
                out["unknown"] += 1
                continue
            existing = read_panel(fb, uid)
            doc = {"version": VERSION, "replay": uid, "name": meta.get("name") or name, "file": name,
                   "copy": bool(copy), "made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   **panel_data(data, r, moments),
                   "music": existing.get("music"),
                   "songs": existing.get("songs") or [],
                   "groups": existing.get("groups") or [],
                   "captions": existing.get("captions") or [],
                   "now_playing": existing.get("now_playing"),
                   "note": existing.get("note") or "",
                   "status": existing.get("status") or "",
                   "seq_order": int(existing.get("seq_order") or 0),
                   "exported_file": existing.get("exported_file") or ""}
            save_panel(fb, uid, doc)
            out["written"] += 1
    say(f"Flashback panel: events for {out['written']} recordings written"
        + (f" ({out['unknown']} recordings not part of the loaded server)" if out["unknown"] else ""))
    return out


def parse_timestamp_sec(text: str) -> float:
    """Parse ``SS``, ``MM:SS``, or ``HH:MM:SS`` into seconds (raises ValueError on invalid text)."""
    s = (text or "").strip()
    if not s:
        raise ValueError("Empty timestamp")
    parts = [p.strip() for p in s.split(":")]
    if len(parts) == 1:
        val = float(parts[0])
    elif len(parts) == 2:
        val = int(parts[0]) * 60 + float(parts[1])
    elif len(parts) == 3:
        val = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    else:
        raise ValueError(f"Invalid timestamp: {text!r}")
    if val < 0 or not math.isfinite(val):
        raise ValueError(f"Negative or invalid timestamp: {text!r}")
    return val


def parse_split_ranges(spec: str, total_sec: float) -> list[tuple[float, float]]:
    """Parse split cut points (e.g. ``5:00, 12:30``) or explicit ranges (``0:00-5:00, 10:00-14:00``)
    into sorted ``[(start_sec, end_sec), ...]`` clipped to ``0..total_sec``."""
    raw = (spec or "").strip()
    if not raw:
        raise ValueError("Enter at least one split time (e.g. 5:00 or 3:30, 8:00) or range (e.g. 2:00-6:00).")
    tokens = [t.strip() for t in re.split(r"[,;\n]+", raw) if t.strip()]
    if any("-" in tok for tok in tokens):
        ranges: list[tuple[float, float]] = []
        for tok in tokens:
            if "-" not in tok:
                raise ValueError(f"Mix of ranges and cut times is unclear: {tok!r}. Use all ranges like '1:00-5:00, 6:00-10:00' or all cut points like '5:00, 10:00'.")
            a_s, b_s = tok.split("-", 1)
            a = parse_timestamp_sec(a_s)
            b = total_sec if b_s.strip().lower() in ("", "end") else parse_timestamp_sec(b_s)
            if total_sec > 0:
                a = max(0.0, min(total_sec, a))
                b = max(0.0, min(total_sec, b))
            if b <= a + 0.5:
                raise ValueError(f"Range end must be after start: {tok!r}")
            ranges.append((a, b))
        return ranges

    cuts = sorted({parse_timestamp_sec(tok) for tok in tokens})
    cuts = [c for c in cuts if c > 0.5 and (total_sec <= 0 or c < total_sec - 0.5)]
    if not cuts:
        raise ValueError("Split times must be strictly inside the recording's length.")
    end_pt = total_sec if total_sec > cuts[-1] else (cuts[-1] + 60.0)
    pts = [0.0, *cuts, end_pt]
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1) if pts[i + 1] > pts[i] + 0.5]


def _fmt_range_tag(a: float, b: float) -> str:
    def _f(sec: float) -> str:
        s = max(0, int(round(sec)))
        h, rem = divmod(s, 3600)
        m_, sc = divmod(rem, 60)
        return f"{h}:{m_:02d}:{sc:02d}" if h else f"{m_}:{sc:02d}"
    return f"{_f(a)}-{_f(b)}"


def split_replay_at_times(
    flashback_dir: str,
    replay_uid: str,
    ranges_sec: list[tuple[float, float]],
    *,
    data: m.ServerData | None = None,
    base_seq: int = 0,
    say=print,
) -> list[dict]:
    """Split a Flashback replay into clean Safe Copies — one per ``(start_sec, end_sec)`` range.

    - Trims each copy to the exact Flashback chunks covering ``start_sec..end_sec`` (fast & compact!).
    - Pre-sets each copy's Flashback ``exportStartTicks`` and ``exportEndTicks`` + timeline markers.
    - Never touches the original replay; registers every created Safe Copy and syncs events if *data* is given.
    """
    from . import highlights as hl
    rdir = os.path.join(flashback_dir, "replays")
    src_zip = None
    src_meta = None
    for name in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if not name.lower().endswith(".zip"):
            continue
        p = os.path.join(rdir, name)
        try:
            with zipfile.ZipFile(p) as z:
                meta = json.loads(z.read("metadata.json"))
            if meta.get("uuid") == replay_uid:
                src_zip, src_meta = p, meta
                break
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue
    if not src_zip or not src_meta:
        raise FileNotFoundError(f"Replay {replay_uid} not found in {rdir}")

    total_ticks = int(src_meta.get("total_ticks") or 0)
    orig_name = str(src_meta.get("name") or os.path.splitext(os.path.basename(src_zip))[0])
    clean_name = re.sub(r"\s*\(mcsm [^)]*\)\s*$", "", orig_name, flags=re.I).strip() or orig_name
    raw_stem = os.path.splitext(os.path.basename(src_zip))[0]
    clean_stem = re.sub(r"\s*\(mcsm [^)]*\)\s*$", "", raw_stem, flags=re.I).strip() or raw_stem

    # If this replay was converted from a .mcpr and we have the original .mcpr on disk,
    # splitting via mcpr_to_flashback lets us trim the END of each earlier part so Part 1 is tiny & fast!
    src_mcpr = str(src_meta.get("mcsm_source_path") or "")
    has_single_chunk = len(src_meta.get("chunks") or {}) <= 1
    if has_single_chunk and src_mcpr and os.path.isfile(src_mcpr):
        return split_mcpr_to_flashback_parts(
            src_mcpr, flashback_dir, ranges_sec,
            display_base=clean_name,
            source_player=str(src_meta.get("mcsm_source_player") or ""),
            data=data,
            base_seq=base_seq,
            say=say,
        )

    created: list[dict] = []
    for idx, (a_sec, b_sec) in enumerate(ranges_sec, 1):
        tag = _fmt_range_tag(a_sec, b_sec)
        part_label = f"Part {idx} [{tag}]"
        t_a = max(0, int(round(a_sec * 20)))
        t_b = max(t_a + 20, int(round(b_sec * 20)))
        if total_ticks > 0:
            t_a = min(total_ticks, t_a)
            t_b = min(total_ticks, max(t_a + 20, t_b))
        dst = os.path.join(rdir, hl._safe(f"{clean_stem} (mcsm part {idx} {tag})") + ".zip")
        n = 2
        while os.path.exists(dst):
            dst = os.path.join(rdir, hl._safe(f"{clean_stem} (mcsm part {idx} {tag} {n})") + ".zip")
            n += 1
        marks = [
            fbm.FlashbackMarker(t_a, f"▶ Part {idx} Start ({tag})", hl.START_COLOUR),
            fbm.FlashbackMarker(t_b, f"■ Part {idx} End ({tag})", hl.END_COLOUR),
        ]
        trim = (t_a, t_b) if not has_single_chunk else None
        say(f"Creating {part_label}…")
        new_meta = fbm.write_replay_copy(
            src_zip, dst, marks, f" (mcsm part {idx})",
            new_uuid=True, trim=trim, display_name=f"{clean_name} — {part_label}",
        )
        off = int((new_meta.get("trimmed_from_mcsm") or {}).get("start_tick") or 0)
        exp_a = max(0, t_a - off)
        exp_b = max(exp_a + 20, min(int(new_meta.get("total_ticks") or t_b), t_b - off))
        fbm.install_editor_state(flashback_dir, new_meta["uuid"], {
            "scenes": [{
                "name": part_label[:40],
                "keyframeTracks": [],
                "exportStartTicks": exp_a,
                "exportEndTicks": exp_b,
                "history": {"entries": [], "position": 0},
            }],
            "sceneIndex": 0,
        })
        orig_root = src_meta.get("original_uuid_mcsm") or replay_uid
        fbm.register_copy(dst, new_meta["uuid"], orig_root, f"part {idx}", new_meta.get("name") or part_label)
        set_note(flashback_dir, new_meta["uuid"], note=part_label, status="Planned")
        if base_seq > 0:
            set_sequence_order(flashback_dir, new_meta["uuid"], base_seq + idx - 1)
        created.append({
            "uuid": new_meta["uuid"],
            "file": dst,
            "name": new_meta.get("name") or part_label,
            "part": idx,
            "range": tag,
        })

    if data is not None:
        try:
            write_all(data, [flashback_dir], say=lambda _m: None)
        except Exception:
            pass
    return created


def split_mcpr_to_flashback_parts(
    src_mcpr: str,
    flashback_dir: str,
    ranges_sec: list[tuple[float, float]] | None = None,
    *,
    display_base: str = "",
    source_player: str = "",
    data: m.ServerData | None = None,
    base_seq: int = 0,
    say=print,
) -> list[dict]:
    """Convert a ReplayMod ``.mcpr`` into one or more Flashback ``1.21.5`` Safe Copies.

    When *ranges_sec* is omitted or empty, converts the full ``.mcpr`` as a single Flashback Safe Copy.
    When *ranges_sec* has one or more ``(start_sec, end_sec)`` spans, creates one Flashback Safe Copy
    per span — stopping conversion right at ``end_sec + 5s`` (so early splits of 3-hour ``.mcpr`` files
    stay small & fast!), adding timeline markers, and pre-setting Flashback's ``exportStartTicks`` /
    ``exportEndTicks`` to ``start_sec..end_sec``.
    """
    from . import highlights as hl, mcpr_to_flashback as m2f

    ok, reason, mcpr_meta = m2f.can_convert_mcpr(src_mcpr)
    if not ok:
        raise ValueError(reason)

    rdir = os.path.join(flashback_dir, "replays")
    os.makedirs(rdir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src_mcpr))[0]
    base_name = (display_base or stem).strip() or stem
    dur_sec = max(1.0, float(mcpr_meta.get("duration") or 0) / 1000.0)

    spans = ranges_sec if ranges_sec else [(0.0, dur_sec)]
    multi = len(spans) > 1 or (len(spans) == 1 and (spans[0][0] > 1.0 or spans[0][1] < dur_sec - 5.0))
    created: list[dict] = []

    for idx, (a_sec, b_sec) in enumerate(spans, 1):
        tag = _fmt_range_tag(a_sec, b_sec)
        is_trimmed_end = b_sec < dur_sec - 5.0
        max_end = (b_sec + 5.0) if is_trimmed_end else None
        if multi:
            part_label = f"Part {idx} [{tag}]" if len(spans) > 1 else f"Trim [{tag}]"
            shown = f"{base_name} — {part_label}"
            fname_base = f"{stem} (mcsm part {idx} {tag})" if len(spans) > 1 else f"{stem} (mcsm {tag})"
        else:
            part_label = "Converted from .mcpr"
            shown = base_name
            fname_base = f"{stem} (mcsm fb)"

        dst = os.path.join(rdir, hl._safe(fname_base) + ".zip")
        n = 2
        while os.path.exists(dst):
            dst = os.path.join(rdir, hl._safe(f"{fname_base} {n}") + ".zip")
            n += 1

        t_a = max(0, int(round(a_sec * 20)))
        t_b = max(t_a + 20, int(round(b_sec * 20)))
        marks = []
        if multi:
            marks = [
                fbm.FlashbackMarker(t_a, f"▶ {part_label} Start", hl.START_COLOUR),
                fbm.FlashbackMarker(t_b, f"■ {part_label} End", hl.END_COLOUR),
            ]

        part_tag = f"Part {idx}/{len(ranges_sec)} · " if len(ranges_sec) > 1 else ""
        say(f"Converting .mcpr → Flashback 1.21.5: {part_tag}{shown}…")
        res = m2f.convert_mcpr_to_flashback(
            src_mcpr, dst,
            display_name=shown,
            markers=marks,
            max_end_sec=max_end,
            source_player=source_player,
            say=say,
        )

        uid = res["uuid"]
        total_t = int(res["total_ticks"] or t_b)
        exp_a = max(0, min(total_t, t_a))
        exp_b = max(exp_a + 20, min(total_t, t_b))
        fbm.install_editor_state(flashback_dir, uid, {
            "scenes": [{
                "name": (part_label if multi else base_name)[:40],
                "keyframeTracks": [],
                "exportStartTicks": exp_a,
                "exportEndTicks": exp_b,
                "history": {"entries": [], "position": 0},
            }],
            "sceneIndex": 0,
        })
        fbm.register_copy(dst, uid, None, f"part {idx}" if len(spans) > 1 else "mcpr", shown)
        set_note(flashback_dir, uid, note=part_label, status="Planned" if multi else "")
        if base_seq > 0:
            set_sequence_order(flashback_dir, uid, base_seq + idx - 1)
        created.append({
            "uuid": uid,
            "file": dst,
            "name": shown,
            "part": idx,
            "range": tag,
            "total_ticks": total_t,
            "trimmed": res.get("trimmed", False),
        })

    if data is not None:
        try:
            write_all(data, [flashback_dir], say=lambda _m: None)
        except Exception:
            pass
    return created


# --- Timeline Markers (synced live between Flashback's timeline ruler and MCSM Desktop) ---

def fmt_marker_tick(tick: int) -> str:
    """Format a replay tick (20/s) as ``MM:SS`` or ``H:MM:SS``."""
    sec = max(0, int(round(int(tick or 0) / 20.0)))
    h, rem = divmod(sec, 3600)
    m_, s = divmod(rem, 60)
    return f"{h}:{m_:02d}:{s:02d}" if h > 0 else f"{m_:02d}:{s:02d}"


def parse_marker_time_to_tick(raw: str) -> int | None:
    """Parse flexible marker timestamps like ``1:23``, ``1:05:10``, ``83s``, ``83.5``, ``1660t`` into ticks."""
    s = (raw or "").strip().lower()
    if not s:
        return None
    try:
        if s.endswith("t"):
            return max(0, int(round(float(s[:-1].strip()))))
        if ":" in s:
            parts = [float(p.strip()) for p in s.split(":")]
            total = 0.0
            for p in parts:
                total = total * 60.0 + p
            return max(0, int(round(total * 20.0)))
        if s.endswith("s"):
            s = s[:-1].strip()
        return max(0, int(round(float(s) * 20.0)))
    except ValueError:
        return None


def marker_colour_for_category(category: str) -> str:
    cat = (category or "").strip()
    for k, v in MARKER_COLOURS.items():
        if k.lower() == cat.lower():
            return v
    return MARKER_COLOURS["Highlight"]


def _argb_int_to_hex(val: int | None) -> str:
    if val is None:
        return MARKER_COLOURS["Note"]
    try:
        rgb = int(val) & 0xFFFFFF
        return f"#{rgb:06X}"
    except (TypeError, ValueError):
        return MARKER_COLOURS["Note"]


def upsert_marker(
    flashback_dir: str,
    uid: str,
    *,
    marker_id: str = "",
    tick: int = 0,
    title: str = "",
    category: str = "Highlight",
    note: str = "",
    colour: str = "",
    replay_name: str = "",
    replay_file: str = "",
) -> dict:
    """Add a new timeline marker or update an existing one inside *uid*'s MCSM sidecar."""
    doc = read_panel(flashback_dir, uid)
    if replay_name and not doc.get("name"):
        doc["name"] = replay_name
    if replay_file and not doc.get("file"):
        doc["file"] = replay_file
    markers = list(doc.get("markers") or [])
    cat = (category or "Highlight").strip() or "Highlight"
    t = max(0, int(tick or 0))
    clean_title = (title or "").strip() or f"{cat} @ {fmt_marker_tick(t)}"
    col = (colour or "").strip() or marker_colour_for_category(cat)
    clean_note = (note or "").strip()

    existing = None
    if marker_id:
        for mk in markers:
            if isinstance(mk, dict) and str(mk.get("id") or "") == marker_id:
                existing = mk
                break
    if existing is not None:
        existing["tick"] = t
        existing["title"] = clean_title
        existing["category"] = cat
        existing["colour"] = col
        existing["note"] = clean_note
        entry = existing
    else:
        entry = {
            "id": marker_id or uuid_mod.uuid4().hex[:8],
            "tick": t,
            "title": clean_title,
            "category": cat,
            "colour": col,
            "note": clean_note,
            "x": 0.0,
            "y": 0.0,
            "z": 0.0,
            "has_pos": False,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        markers.append(entry)

    markers.sort(key=lambda x: int(x.get("tick") or 0) if isinstance(x, dict) else 0)
    doc["markers"] = markers
    save_panel(flashback_dir, uid, doc)
    return entry


def delete_marker(flashback_dir: str, uid: str, marker_id: str) -> bool:
    """Delete a timeline marker by *marker_id* from *uid*'s MCSM sidecar."""
    if not marker_id:
        return False
    doc = read_panel(flashback_dir, uid)
    before = list(doc.get("markers") or [])
    after = [mk for mk in before if not (isinstance(mk, dict) and str(mk.get("id") or "") == marker_id)]
    if len(after) == len(before):
        return False
    doc["markers"] = after
    save_panel(flashback_dir, uid, doc)
    return True


def _read_native_zip_markers(zip_path: str) -> list[dict]:
    """Read any native Flashback ``replayMarkers`` baked into a replay zip's ``metadata.json``."""
    out: list[dict] = []
    if not zip_path or not os.path.isfile(zip_path):
        return out
    try:
        with zipfile.ZipFile(zip_path) as zf:
            if "metadata.json" not in zf.namelist():
                return out
            meta = json.loads(zf.read("metadata.json").decode("utf-8", "replace"))
        rm = meta.get("replayMarkers") or meta.get("markers")
        if not isinstance(rm, dict):
            return out
        for k, v in rm.items():
            try:
                t = int(k)
            except (TypeError, ValueError):
                continue
            if not isinstance(v, dict):
                continue
            desc = str(v.get("description") or "").strip()
            if not desc:
                desc = f"Flashback Marker @ {fmt_marker_tick(t)}"
            col = _argb_int_to_hex(v.get("colour") or v.get("color"))
            out.append({
                "id": f"native_{t}",
                "tick": t,
                "title": desc,
                "category": "Flashback",
                "colour": col,
                "note": "Baked into Flashback replay zip",
                "source": "Flashback",
                "has_pos": isinstance(v.get("position"), dict),
            })
    except Exception:
        pass
    return out


def scan_all_markers(
    year: str | None = None,
    include_native: bool = True,
    flashback_dirs: list[dict] | list[str] | None = None,
) -> list[dict]:
    """Scan every Flashback instance and return all timeline markers organized with replay metadata."""
    panels = list_panels(flashback_dirs)
    yr_filter = str(year).strip() if year and str(year).strip() not in ("", "All years", "All") else ""
    out: list[dict] = []

    for p in panels:
        fb_dir = p.get("flashback") or ""
        uid = p.get("uuid") or p.get("uid") or ""
        rname = p.get("name") or p.get("file") or uid
        rfile = p.get("file") or ""
        inst = p.get("instance") or ""
        date_str = str(p.get("date_label") or p.get("date") or "")
        yr = str(p.get("year") or "").strip()
        if not yr and len(date_str) >= 4 and date_str[:4].isdigit():
            yr = date_str[:4]
        if yr_filter and yr != yr_filter:
            continue
        seq = int(p.get("seq_order") or 0)
        is_copy = bool(p.get("copy") or p.get("is_copy"))
        doc = read_panel(fb_dir, uid) if (fb_dir and uid) else {}
        mcsm_ticks: set[int] = set()

        for mk in (doc.get("markers") or []):
            if not isinstance(mk, dict):
                continue
            t = max(0, int(mk.get("tick") or 0))
            mcsm_ticks.add(t)
            cat = str(mk.get("category") or "Highlight").strip() or "Highlight"
            out.append({
                "id": str(mk.get("id") or ""),
                "tick": t,
                "time_str": fmt_marker_tick(t),
                "title": str(mk.get("title") or "").strip() or f"{cat} @ {fmt_marker_tick(t)}",
                "category": cat,
                "colour": str(mk.get("colour") or marker_colour_for_category(cat)),
                "note": str(mk.get("note") or "").strip(),
                "x": float(mk.get("x") or 0.0),
                "y": float(mk.get("y") or 0.0),
                "z": float(mk.get("z") or 0.0),
                "has_pos": bool(mk.get("has_pos")),
                "created": str(mk.get("created") or ""),
                "source": "MCSM",
                "uid": uid,
                "flashback": fb_dir,
                "instance": inst,
                "replay_name": rname,
                "replay_file": rfile,
                "replay_path": p.get("path") or (os.path.join(fb_dir, "replays", rfile) if fb_dir and rfile else ""),
                "date": date_str,
                "year": yr,
                "seq_order": seq,
                "is_copy": is_copy,
            })

        if include_native:
            zpath = p.get("path") or (os.path.join(fb_dir, "replays", rfile) if fb_dir and rfile else "")
            for nmk in _read_native_zip_markers(zpath):
                if nmk["tick"] in mcsm_ticks:
                    continue
                out.append({
                    **nmk,
                    "time_str": fmt_marker_tick(nmk["tick"]),
                    "x": 0.0,
                    "y": 0.0,
                    "z": 0.0,
                    "created": "",
                    "uid": uid,
                    "flashback": fb_dir,
                    "instance": inst,
                    "replay_name": rname,
                    "replay_file": rfile,
                    "replay_path": zpath,
                    "date": date_str,
                    "year": yr,
                    "seq_order": seq,
                    "is_copy": is_copy,
                })

    out.sort(key=lambda m_: (m_.get("date") or "9999", m_.get("replay_name") or "", int(m_.get("tick") or 0)))
    return out


def export_markers_markdown(markers: list[dict], out_path: str) -> str:
    """Export an organized Markdown log of timeline markers grouped by recording."""
    by_rec: dict[str, list[dict]] = {}
    for mk in markers:
        key = f"{mk.get('date') or 'Undated'} — {mk.get('replay_name') or mk.get('replay_file') or '(unknown)'}"
        by_rec.setdefault(key, []).append(mk)

    lines = [
        "# MCSM Timeline Markers Index",
        "",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} · **{len(markers)}** marker(s) across **{len(by_rec)}** recording(s)",
        "",
    ]
    for rec_label, items in by_rec.items():
        items_sorted = sorted(items, key=lambda x: int(x.get("tick") or 0))
        inst = items_sorted[0].get("instance") or ""
        lines.append(f"## {rec_label}" + (f" (`{inst}`)" if inst else ""))
        lines.append("")
        lines.append("| Time | Category | What Happened | Notes |")
        lines.append("|---:|---|---|---|")
        for mk in items_sorted:
            t_s = mk.get("time_str") or fmt_marker_tick(mk.get("tick") or 0)
            cat = str(mk.get("category") or "").replace("|", "\\|")
            ttl = str(mk.get("title") or "").replace("|", "\\|")
            nt = str(mk.get("note") or "").replace("|", "\\|")
            lines.append(f"| `{t_s}` | **{cat}** | {ttl} | {nt} |")
        lines.append("")

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return out_path


def import_server_events_as_markers(
    data: m.ServerData | None = None,
    *,
    flashback_dirs: list[dict] | list[str] | None = None,
    only_uid: str = "",
    kinds: tuple[str, ...] = ("death", "advancement"),
) -> dict:
    """Auto-populate editable MCSM timeline markers from server log events (and existing sidecar events).

    Matches each Flashback recording's start timestamp + duration against *data.events* (deaths,
    advancements, etc.) as well as any events/moments already stored in the sidecar, skipping
    duplicates within ±20 ticks.
    """
    panels = list_panels(flashback_dirs, data=data)
    want_kinds = {str(k).lower() for k in kinds}
    events_list = list(getattr(data, "events", None) or ()) if data is not None else []
    replays_by_uid: dict[str, object] = {}
    replays_by_stem: dict[str, object] = {}
    if data is not None:
        for r in getattr(data, "replays", None) or ():
            ruid = r.raw_meta.get("uuid") if getattr(r, "raw_meta", None) else None
            if ruid:
                replays_by_uid[str(ruid)] = r
            nm = os.path.splitext(os.path.basename(r.path.replace("\\", "/")))[0]
            replays_by_stem.setdefault(nm.lower(), r)

    total_added = 0
    recordings_updated = 0

    for p in panels:
        fb_dir = p.get("flashback") or ""
        uid = p.get("uuid") or ""
        if not fb_dir or not uid:
            continue
        if only_uid and uid != only_uid:
            continue

        doc = read_panel(fb_dir, uid)
        existing = list(doc.get("markers") or [])

        def _is_dup(tick_i: int, title_s: str) -> bool:
            tl = title_s.strip().lower()
            for ex in existing:
                if abs(int(ex.get("tick") or 0) - tick_i) <= 20 and str(ex.get("title") or "").strip().lower() == tl:
                    return True
            return False

        candidates: list[tuple[int, str, str, str]] = []  # (tick, cat, title, note)

        # 1. Existing sidecar moments & events
        for mo in doc.get("moments") or []:
            if not isinstance(mo, dict):
                continue
            t = max(0, int(mo.get("tick") or 0))
            et = int(mo.get("end_tick") or t)
            # Skip legacy imprecise full-replay-spanning stat milestones clamped to tick 0
            if t == 0 and (et - t) > 12000:
                continue
            title = str(mo.get("title") or "").strip() or f"Moment @ {fmt_marker_tick(t)}"
            candidates.append((t, "Highlight", title, "Imported from MCSM moments"))
        for ev in doc.get("events") or []:
            if not isinstance(ev, dict):
                continue
            k = str(ev.get("kind") or "").lower()
            if k not in want_kinds:
                continue
            t = max(0, int(ev.get("tick") or 0))
            title = str(ev.get("text") or "").strip() or f"{ev.get('player', '')} {k}".strip()
            cat = "Fight" if k == "death" else "Story"
            candidates.append((t, cat, title, f"Imported from server log ({k})"))

        # 2. Match against live loaded ServerData events using recording start time & duration
        if events_list:
            rec = replays_by_uid.get(uid)
            if rec is None:
                stem = os.path.splitext(str(p.get("file") or ""))[0].lower()
                rec = replays_by_stem.get(stem)
            start_dt = getattr(rec, "start", None) if rec is not None else None
            end_dt = getattr(rec, "end", None) if rec is not None else None
            total_ticks = int(p.get("total_ticks") or 0)
            if start_dt is not None and end_dt is None and total_ticks > 0:
                from datetime import timedelta
                end_dt = start_dt + timedelta(seconds=total_ticks / 20.0)
            if start_dt is not None and end_dt is not None:
                for ev in events_list:
                    ek = str(getattr(ev, "kind", "") or "").lower()
                    if ek not in want_kinds:
                        continue
                    edt = getattr(ev, "time", None)
                    if edt is None or edt < start_dt or edt > end_dt:
                        continue
                    rel_sec = (edt - start_dt).total_seconds()
                    t = max(0, int(round(rel_sec * 20.0)))
                    if total_ticks > 0 and t > total_ticks:
                        continue
                    title = str(getattr(ev, "text", "") or "").strip()
                    if not title:
                        pl = str(getattr(ev, "player", "") or "")
                        title = f"{pl} ({ek})".strip()
                    cat = "Fight" if ek == "death" else "Story"
                    candidates.append((t, cat, title, f"Imported from server log ({ek})"))

        added_here = 0
        for t, cat, title, note in candidates:
            if _is_dup(t, title):
                continue
            mk = upsert_marker(
                fb_dir, uid,
                tick=t,
                title=title,
                category=cat,
                note=note,
                replay_name=p.get("name") or "",
                replay_file=p.get("file") or "",
            )
            existing.append(mk)
            added_here += 1

        if added_here > 0:
            total_added += added_here
            recordings_updated += 1

    return {"added": total_added, "recordings": recordings_updated}
