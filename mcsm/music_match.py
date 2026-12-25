"""Scene-aware music recommender & local library Audio DNA analyzer.

Scans the user's local music folders (defaulting to ``F:\\Rakib\\Music`` when present, or the OS Music
folder), extracts compact Audio DNA from every track via ``ffmpeg`` (BPM, energy, dynamic range,
brightness, climax/drop timestamp, vocal/instrumental hint, folder & tag metadata), caches results in
``%APPDATA%\\mcsm\\music_index.json``, and ranks the best matching tracks for any Minecraft moment,
Flashback replay, or Montage chapter.

Also supports:
- **Climax / Drop Alignment**: computes the exact song offset so the track's biggest drop lands right
  on the moment's key event (e.g. boss kill, death, advancement).
- **Montage Continuity & Freshness**: checks ``fbpanel.read_music_handoff()`` and already-used songs so
  it suggests continuing the current song when the vibe matches, or fresh unused tracks when it shifts.
- **Instant Audition**: plays 15-second start or climax/drop previews via ``ffmpeg`` + Windows ``winsound``
  with zero extra dependencies.
- **Taste Learning**: remembers favourite tracks, custom vibe tags, thumbs-down demotions, and tracks
  you actually attach for each vibe in ``%APPDATA%\\mcsm\\music_prefs.json``.
"""

from __future__ import annotations

import array
import concurrent.futures
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable

from . import fbpanel

AUDIO_EXTS = frozenset({".mp3", ".flac", ".wav", ".ogg", ".m4a", ".opus", ".aac", ".wma"})
_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_INDEX_VERSION = 1

# 7 clear cinematic vibes tuned for Minecraft montages
VIBES: tuple[dict, ...] = (
    {"id": "epic", "label": "Epic / Boss / Action", "short": "Epic / Boss",
     "desc": "Boss fights, Nether fortresses, intense battles, big cinematic action"},
    {"id": "hype", "label": "Hype / Triumph / Pop-Off", "short": "Hype / Triumph",
     "desc": "Server firsts, diamonds, elytra, raids won, group celebrations"},
    {"id": "emotional", "label": "Emotional / Sad / Farewell", "short": "Emotional / Sad",
     "desc": "Long-life deaths, tragic lava/void losses, farewells, endings"},
    {"id": "adventure", "label": "Adventure / Discovery / Timelapse", "short": "Adventure",
     "desc": "Exploration, rare biomes, End islands, base building timelapses"},
    {"id": "tense", "label": "Tense / Suspense / Mystery", "short": "Tense / Dark",
     "desc": "Deep Dark, Warden, strongholds, sneaking, close calls"},
    {"id": "chill", "label": "Chill / Cozy / Slice-of-Life", "short": "Chill / Cozy",
     "desc": "Pets, cozy hangouts, farming, trading, relaxed moments"},
    {"id": "chaotic", "label": "Chaotic / Funny / Meme", "short": "Chaotic / Funny",
     "desc": "Death streaks, rage quits, funny chat chaos, fails"},
)
VIBE_BY_ID: dict[str, dict] = {v["id"]: v for v in VIBES}

# Target Audio DNA profiles for each vibe: (bpm_lo, bpm_hi, energy, dyn, bright, beat, instr_pref)
_VIBE_TARGETS: dict[str, dict] = {
    "epic":      {"bpm": (115, 165), "energy": 0.78, "dyn": 0.68, "bright": 0.55, "beat": 0.68, "instr": 0.60},
    "hype":      {"bpm": (100, 148), "energy": 0.80, "dyn": 0.55, "bright": 0.68, "beat": 0.78, "instr": 0.35},
    "emotional": {"bpm": (62,  104), "energy": 0.42, "dyn": 0.76, "bright": 0.38, "beat": 0.32, "instr": 0.55},
    "adventure": {"bpm": (92,  132), "energy": 0.58, "dyn": 0.60, "bright": 0.62, "beat": 0.52, "instr": 0.70},
    "tense":     {"bpm": (68,  112), "energy": 0.46, "dyn": 0.72, "bright": 0.28, "beat": 0.42, "instr": 0.85},
    "chill":     {"bpm": (65,  106), "energy": 0.30, "dyn": 0.32, "bright": 0.45, "beat": 0.36, "instr": 0.65},
    "chaotic":   {"bpm": (125, 185), "energy": 0.76, "dyn": 0.48, "bright": 0.72, "beat": 0.80, "instr": 0.40},
}

# Keyword nudges from folder/album/title/genre (kept modest so real Audio DNA leads)
_KEYWORD_VIBE_HINTS: dict[str, tuple[str, ...]] = {
    "epic": ("battle", "boss", "combat", "war", "fight", "final", "theme", "dragon", "titan", "storm",
             "destiny", "clash", "crusader", "vigil", "zoltraak", "attack on titan", "doom", "metal", "epic",
             "orchestra", "symphony", "vengeance", "wrath", "fury", "conquest", "glory"),
    "hype": ("blow me away", "hype", "victory", "triumph", "win", "champion", "rise", "hero", "unstoppable",
             "fire", "ignite", "power", "rock", "breaking benjamin", "anthem", "party", "run", "jump"),
    "emotional": ("sad", "farewell", "goodbye", "memory", "memories", "chord", "voices of the chord", "tears",
                  "sorrow", "elegy", "requiem", "lament", "ending", "outro", "piano", "nostalg", "alone",
                  "home", "miss", "fallen", "peace", "86", "violet evergarden", "your name", "silent", "cry"),
    "adventure": ("journey", "adventure", "quest", "explore", "world", "sky", "horizon", "overworld",
                  "travel", "voyage", "dawn", "meadow", "forest", "wild", "zelda", "minecraft", "kingdom",
                  "wandering", "road", "march", "sunrise", "wonder", "beyond"),
    "tense": ("dark", "shadow", "night", "stealth", "creep", "horror", "cave", "abyss", "void", "suspense",
              "mystery", "whisper", "omen", "dread", "haunt", "dungeon", "warden", "curse", "fog"),
    "chill": ("chill", "lofi", "lo-fi", "cozy", "calm", "relax", "ambient", "sleep", "rain", "cafe",
              "acoustic", "soft", "gentle", "morning", "breeze", "sunset", "tavern", "town", "village"),
    "chaotic": ("chaos", "meme", "funny", "crazy", "speed", "rush", "chase", "panic", "eurobeat",
                "gas", "drift", "goofy", "boing", "yakety", "benny", "troll", "fast", "turbo"),
}

_INSTRUMENTAL_HINTS = ("ost", "soundtrack", "instrumental", "orchestra", "piano", "symphony",
                       "game music", "movie music", "anime music", "score", "theme", "ambient", "lofi", "lo-fi")
_VOCAL_HINTS = ("feat.", "ft.", "vocal", "lyrics", "remix", "mainstream", "pop", "rap", "hip hop", "hip-hop")


def _appdata_mcsm_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "mcsm")
    os.makedirs(d, exist_ok=True)
    return d


def index_path() -> str:
    return os.path.join(_appdata_mcsm_dir(), "music_index.json")


def prefs_path() -> str:
    return os.path.join(_appdata_mcsm_dir(), "music_prefs.json")


def default_music_folders() -> list[str]:
    """Return sensible default local music folders on this PC."""
    cands = [
        r"F:\Rakib\Music",
        os.path.join(os.path.expanduser("~"), "Music"),
    ]
    out = [p for p in cands if os.path.isdir(p)]
    if not out:
        out.append(os.path.join(os.path.expanduser("~"), "Music"))
    return out


def load_prefs() -> dict:
    p = prefs_path()
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            d.setdefault("folders", default_music_folders())
            d.setdefault("ignored_folders", [])
            d.setdefault("favorites", [])
            d.setdefault("custom_vibes", {})
            d.setdefault("disliked", {})
            d.setdefault("picked_history", {})
            return d
    except (OSError, ValueError):
        pass
    return {
        "folders": default_music_folders(),
        "ignored_folders": [],
        "favorites": [],
        "custom_vibes": {},
        "custom_drops": {},
        "disliked": {},
        "picked_history": {},
    }


def parse_time_to_sec(text: str) -> float | None:
    """Parse ``mm:ss``, ``h:mm:ss``, or plain seconds (e.g. ``1:24.5`` or ``84.5``) into seconds."""
    s = str(text or "").strip()
    if not s:
        return None
    if ":" in s:
        parts = s.split(":")
        try:
            if len(parts) == 2:
                m_, sc = int(parts[0]), float(parts[1])
                return max(0.0, m_ * 60.0 + sc)
            if len(parts) == 3:
                h_, m_, sc = int(parts[0]), int(parts[1]), float(parts[2])
                return max(0.0, h_ * 3600.0 + m_ * 60.0 + sc)
        except ValueError:
            return None
        return None
    try:
        return max(0.0, float(s))
    except ValueError:
        return None


def get_custom_drop(path: str, prefs: dict | None = None) -> float | None:
    """Return user-picked custom drop timestamp (seconds) for *path*, or ``None`` if auto."""
    if not path:
        return None
    p = prefs if prefs is not None else load_prefs()
    cd = p.get("custom_drops") or {}
    nk = os.path.normcase(os.path.abspath(path))
    val = cd.get(nk)
    if val is None:
        val = cd.get(os.path.basename(path).lower())
    if val is None:
        return None
    try:
        return max(0.0, float(val))
    except (TypeError, ValueError):
        return None


def set_custom_drop(path: str, drop_sec: float | None) -> float | None:
    """Persist (or clear when *drop_sec* is ``None``) a user-picked drop timestamp for *path*."""
    if not path:
        return None
    prefs = load_prefs()
    cd = prefs.setdefault("custom_drops", {})
    nk = os.path.normcase(os.path.abspath(path))
    bk = os.path.basename(path).lower()
    if drop_sec is None or float(drop_sec) < 0.0:
        cd.pop(nk, None)
        cd.pop(bk, None)
        save_prefs(prefs)
        return None
    val = round(max(0.0, float(drop_sec)), 2)
    cd[nk] = val
    save_prefs(prefs)
    return val


def effective_drop_sec(path: str, track: dict | None = None, prefs: dict | None = None) -> tuple[float, bool]:
    """Return ``(drop_sec, is_custom)`` preferring any user-picked drop over auto-detected drop."""
    custom = get_custom_drop(path, prefs=prefs)
    if custom is not None:
        return custom, True
    auto_d = float((track or {}).get("drop_sec") or 0.0)
    return auto_d, False


def _norm_dir(path: str) -> str:
    return os.path.normcase(os.path.abspath((path or "").strip())).rstrip("\\/")


def get_ignored_folders(prefs: dict | None = None) -> list[str]:
    """Return normalized absolute paths of local music folders the user chose to ignore."""
    p = prefs if prefs is not None else load_prefs()
    return [_norm_dir(f) for f in (p.get("ignored_folders") or []) if isinstance(f, str) and f.strip()]


def is_folder_ignored(path: str, ignored_folders: list[str] | None = None) -> bool:
    """Return True if *path* (a file or directory) lies inside any ignored local music folder."""
    ign = ignored_folders if ignored_folders is not None else get_ignored_folders()
    if not ign or not path:
        return False
    np = _norm_dir(path)
    for f in ign:
        if np == f or np.startswith(f + os.sep):
            return True
    return False


def set_folder_ignored(folders: list[str], ignored: bool = True) -> list[str]:
    """Add or remove one or more local music folder paths from ``ignored_folders`` in ``music_prefs.json``."""
    prefs = load_prefs()
    cur = {_norm_dir(f): os.path.abspath(f) for f in (prefs.get("ignored_folders") or []) if isinstance(f, str) and f.strip()}
    for f in folders:
        if not f or not f.strip():
            continue
        k = _norm_dir(f)
        if ignored:
            cur[k] = os.path.abspath(f)
        else:
            cur.pop(k, None)
    prefs["ignored_folders"] = sorted(cur.values(), key=str.lower)
    save_prefs(prefs)
    return prefs["ignored_folders"]


def save_prefs(prefs: dict) -> str:
    p = prefs_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(prefs, fh, indent=2)
    os.replace(tmp, p)
    return p


def load_index() -> dict:
    p = index_path()
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict) and d.get("version") == _INDEX_VERSION and isinstance(d.get("tracks"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"version": _INDEX_VERSION, "tracks": {}, "updated": 0.0}


def save_index(idx: dict) -> str:
    p = index_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    idx["version"] = _INDEX_VERSION
    idx["updated"] = time.time()
    tmp = p + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(idx, fh, separators=(",", ":"))
    os.replace(tmp, p)
    return p


def _find_ffmpeg() -> str | None:
    try:
        from . import videotext as vt
        exe = vt.find_tool("ffmpeg")
        if exe:
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def _classify_category(path: str, roots: list[str] | None = None) -> str:
    low = path.replace("\\", "/").lower()
    if "/anime" in low or "anime music" in low:
        return "Anime"
    if "/game" in low or "game music" in low or "/ost" in low:
        return "Game"
    if "/movie" in low or "movie music" in low or "/film" in low:
        return "Movie"
    if "/mainstream" in low or "/pop" in low or "/rap" in low:
        return "Mainstream"
    if "/sockseek" in low or "/flac" in low or "/rock" in low or "/metal" in low:
        return "Rock / Hi-Fi"
    if roots:
        norm = os.path.normcase(os.path.abspath(path))
        for rt in roots:
            nrt = os.path.normcase(os.path.abspath(rt))
            if norm.startswith(nrt + os.sep):
                rel = os.path.relpath(os.path.abspath(path), os.path.abspath(rt))
                top = rel.split(os.sep)[0]
                if top and "." not in top:
                    return top[:18]
    return "Other"


def _parse_ffmpeg_meta(stderr_text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    in_meta = False
    for line in (stderr_text or "").splitlines():
        s = line.strip()
        if s.startswith("Metadata:"):
            in_meta = True
            continue
        if in_meta:
            if s.startswith("Duration:") or s.startswith("Stream ") or s.startswith("Output "):
                in_meta = False
                continue
            m = re.match(r"^([A-Za-z0-9_ -]{2,20})\s*:\s*(.+)$", s)
            if m:
                k = m.group(1).strip().lower()
                if k in ("title", "artist", "album", "genre", "album_artist") and k not in out:
                    out[k] = m.group(2).strip()[:120]
    return out


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _compute_audio_dna_from_pcm(raw_pcm: bytes, sr: int = 4000) -> dict:
    """Compute compact Audio DNA (BPM, energy, dynamics, brightness, climax/drop) from mono 16-bit PCM."""
    samples = array.array("h")
    n_bytes = (len(raw_pcm) // 2) * 2
    samples.frombytes(raw_pcm[:n_bytes])
    n = len(samples)
    if n < sr:
        return {
            "duration_sec": round(n / float(sr), 2),
            "rms_db": -60.0,
            "energy": 0.2,
            "dynamic_range": 0.2,
            "brightness": 0.4,
            "bpm": 110.0,
            "beat_strength": 0.3,
            "drop_sec": 0.0,
            "drop_strength": 0.0,
            "vocal_likelihood": 0.4,
        }

    dur_sec = n / float(sr)

    # Frame analysis: ~32ms frames (128 samples @ 4 kHz => 31.25 fps)
    hop = max(32, int(round(sr * 0.032)))
    n_frames = n // hop
    energies: list[float] = []
    zcr_sum = 0.0
    zcr_weight = 0.0
    total_sq = 0.0
    step_s = 4 if hop >= 128 else 2
    n_step = max(1, (hop - 1) // step_s)

    for fi in range(n_frames):
        off = fi * hop
        sq = 0.0
        zc = 0
        prev = samples[off]
        for j in range(off + step_s, off + hop, step_s):
            s = samples[j]
            sq += s * s
            if (s ^ prev) < 0:
                zc += 1
            prev = s
        rms = math.sqrt(sq / n_step) / 32768.0
        energies.append(rms)
        total_sq += sq
        if rms > 0.02:
            zcr_sum += (zc / float(n_step)) * rms
            zcr_weight += rms

    overall_rms = math.sqrt(total_sq / max(1, n_frames * n_step)) / 32768.0
    rms_db = 20.0 * math.log10(max(overall_rms, 1e-6))

    # Active frames (skip leading/trailing silence)
    active = sorted(e for e in energies if e > 0.008)
    if len(active) >= 10:
        p15 = active[int(len(active) * 0.15)]
        p50 = active[int(len(active) * 0.50)]
        p90 = active[int(len(active) * 0.90)]
        p98 = active[int(len(active) * 0.98)]
    else:
        p15 = p50 = p90 = p98 = overall_rms

    # Perceived energy 0..1 (maps -30 dB -> 0.0, -7 dB -> 1.0)
    energy = _clamp01((rms_db + 30.0) / 23.0)
    # Dynamic range 0..1 (quiet-to-loud ratio in dB: 3 dB -> 0.0, 16 dB -> 1.0)
    dyn_db = 20.0 * math.log10(max(p90, 1e-5) / max(p15, 1e-5))
    dynamic_range = _clamp01((dyn_db - 3.0) / 13.0)

    # Brightness 0..1 from energy-weighted zero-crossing rate
    avg_zcr = (zcr_sum / zcr_weight) if zcr_weight > 0 else 0.16
    brightness = _clamp01((avg_zcr - 0.06) / 0.34)

    # Onset envelope (positive log-energy flux) for BPM & beat strength
    fps = sr / float(hop)  # 31.25 Hz
    onsets = [0.0] * n_frames
    prev_l = math.log1p(energies[0] * 100.0)
    for i in range(1, n_frames):
        cur_l = math.log1p(energies[i] * 100.0)
        d = cur_l - prev_l
        if d > 0.0:
            onsets[i] = d
        prev_l = cur_l

    # Normalize onsets and compute autocorrelation over 62..190 BPM (cap to first 120s for speed)
    lim = min(n_frames, int(fps * 120))
    on_slice = onsets[:lim]
    mean_on = sum(on_slice) / max(1, len(on_slice))
    centered = [x - mean_on for x in on_slice]
    var = sum(x * x for x in centered) or 1e-9

    lag_min = max(4, int(round(fps * 60.0 / 190.0)))
    lag_max = min(lim // 3, int(round(fps * 60.0 / 62.0)))
    best_lag = int(round(fps * 60.0 / 120.0))
    best_score = -1.0
    raw_corr = 0.0
    for lag in range(lag_min, lag_max + 1):
        c = 0.0
        # Subsample by 2 for speed
        for i in range(0, lim - lag, 2):
            c += centered[i] * centered[i + lag]
        c_norm = (2.0 * c) / var
        bpm_cand = 60.0 * fps / lag
        # Gentle Gaussian prior around 120 BPM to prevent 2x/0.5x octave confusion
        prior = math.exp(-0.5 * ((math.log2(bpm_cand / 120.0)) / 0.55) ** 2)
        sc = c_norm * (0.65 + 0.35 * prior)
        if sc > best_score:
            best_score = sc
            best_lag = lag
            raw_corr = c_norm

    bpm = round(60.0 * fps / max(1, best_lag), 1)
    beat_strength = _clamp01(raw_corr * 2.4)

    # Climax / Drop detection: 2-second rolling energy windows (stride ~0.5s)
    win = max(1, int(round(fps * 2.0)))
    step = max(1, int(round(fps * 0.5)))
    win_e: list[tuple[float, float]] = []
    for i in range(0, max(1, n_frames - win), step):
        seg = energies[i:i + win]
        win_e.append((i / fps, sum(seg) / len(seg)))

    drop_sec = round(dur_sec * 0.35, 1)
    drop_strength = 0.0
    if len(win_e) >= 6:
        lo_t = min(dur_sec * 0.10, 12.0)
        hi_t = max(lo_t + 5.0, dur_sec * 0.88)
        best_drop = -1.0
        for idx in range(3, len(win_e)):
            t_sec, cur_e = win_e[idx]
            if t_sec < lo_t or t_sec > hi_t:
                continue
            prev_e = sum(w[1] for w in win_e[max(0, idx - 4):idx]) / min(4, idx)
            jump = max(0.0, cur_e - prev_e)
            # Favor moments that are BOTH loud (near p98) AND a sharp rise from the preceding 2s
            lvl = cur_e / max(p98, 1e-4)
            sc = (jump / max(p98, 1e-4)) * 0.65 + lvl * 0.35
            if sc > best_drop:
                best_drop = sc
                drop_sec = round(t_sec, 1)
                drop_strength = _clamp01((jump / max(p98, 1e-4)) * 1.8)

    # Vocal vs instrumental heuristic from syllable-rate envelope modulation & crest factor
    if n_frames > 20:
        diffs = [abs(energies[i] - energies[i - 1]) for i in range(1, min(n_frames, 2000))]
        mod_ratio = (sum(diffs) / len(diffs)) / max(p50, 1e-4)
        vocal_like = _clamp01((mod_ratio - 0.08) / 0.24)
    else:
        vocal_like = 0.45

    return {
        "duration_sec": round(dur_sec, 2),
        "rms_db": round(rms_db, 1),
        "energy": round(energy, 3),
        "dynamic_range": round(dynamic_range, 3),
        "brightness": round(brightness, 3),
        "bpm": bpm,
        "beat_strength": round(beat_strength, 3),
        "drop_sec": drop_sec,
        "drop_strength": round(drop_strength, 3),
        "vocal_likelihood": round(vocal_like, 3),
    }


def _score_track_vibes(dna: dict, path: str, meta: dict[str, str], category: str) -> tuple[dict[str, float], float]:
    """Compute affinity scores (0..100) for all 7 vibes + refined instrumentalness (0..1)."""
    text_blob = " ".join([
        os.path.basename(path),
        os.path.basename(os.path.dirname(path)),
        category,
        meta.get("title", ""),
        meta.get("artist", ""),
        meta.get("album", ""),
        meta.get("genre", ""),
    ]).lower()

    # Refine instrumental likelihood with category & tag priors
    instr = 0.55 - 0.35 * float(dna.get("vocal_likelihood", 0.45))
    if category in ("Game", "Movie"):
        instr = _clamp01(instr + 0.32)
    elif category in ("Mainstream", "Rock / Hi-Fi"):
        instr = _clamp01(instr - 0.28)
    if any(k in text_blob for k in _INSTRUMENTAL_HINTS):
        instr = _clamp01(instr + 0.20)
    if any(k in text_blob for k in _VOCAL_HINTS) or "voices" in text_blob:
        instr = _clamp01(instr - 0.30)

    bpm = float(dna.get("bpm", 110.0))
    energy = float(dna.get("energy", 0.5))
    dyn = float(dna.get("dynamic_range", 0.5))
    bright = float(dna.get("brightness", 0.5))
    beat = float(dna.get("beat_strength", 0.5))
    drop_s = float(dna.get("drop_strength", 0.3))

    scores: dict[str, float] = {}
    for vid, tgt in _VIBE_TARGETS.items():
        b_lo, b_hi = tgt["bpm"]
        if b_lo <= bpm <= b_hi:
            bpm_sim = 1.0
        else:
            dist = min(abs(bpm - b_lo), abs(bpm - b_hi))
            bpm_sim = max(0.0, 1.0 - dist / 55.0)
        e_sim = 1.0 - abs(energy - tgt["energy"])
        d_sim = 1.0 - abs(dyn - tgt["dyn"])
        br_sim = 1.0 - abs(bright - tgt["bright"])
        bt_sim = 1.0 - abs(beat - tgt["beat"])
        in_sim = 1.0 - abs(instr - tgt["instr"])

        # Weighted Audio DNA score (0..0.82 so keyword/category nudges cleanly differentiate top picks)
        audio_sc = (
            bpm_sim * 0.24
            + e_sim * 0.26
            + d_sim * 0.15
            + br_sim * 0.14
            + bt_sim * 0.13
            + in_sim * 0.08
        ) * 0.80
        # Bonus for strong climax/drop on epic/hype/emotional
        if vid in ("epic", "hype", "emotional"):
            audio_sc += drop_s * 0.06

        # Keyword & folder nudge (up to +0.16)
        kw_hits = sum(1 for kw in _KEYWORD_VIBE_HINTS.get(vid, ()) if kw in text_blob)
        kw_bonus = min(0.16, kw_hits * 0.08)

        # Category soft priors
        cat_bonus = 0.0
        if category == "Anime" and vid in ("epic", "emotional", "adventure", "hype"):
            cat_bonus = 0.03
        elif category == "Game" and vid in ("epic", "adventure", "tense", "chill"):
            cat_bonus = 0.04
        elif category == "Movie" and vid in ("epic", "emotional", "tense", "adventure"):
            cat_bonus = 0.04
        elif category in ("Mainstream", "Rock / Hi-Fi") and vid in ("hype", "epic", "chaotic"):
            cat_bonus = 0.03

        scores[vid] = round(_clamp01(audio_sc + kw_bonus + cat_bonus) * 100.0, 1)

    return scores, round(instr, 3)


def analyze_track(path: str, roots: list[str] | None = None, ffmpeg_exe: str | None = None) -> dict | None:
    """Analyze a single local audio file via ``ffmpeg`` and return its cached index entry."""
    if not os.path.isfile(path):
        return None
    exe = ffmpeg_exe or _find_ffmpeg()
    if not exe:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None

    # Decode mono 4 kHz s16le PCM (capped at 4 min for ultra-fast full-library scanning)
    cmd = [
        exe, "-hide_banner", "-i", path,
        "-t", "240", "-vn", "-ac", "1", "-ar", "4000", "-f", "s16le", "pipe:1",
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, timeout=20, creationflags=_WIN_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    pcm = proc.stdout or b""
    if len(pcm) < 2000:
        return None

    stderr_txt = (proc.stderr or b"").decode("utf-8", "replace")
    meta = _parse_ffmpeg_meta(stderr_txt)
    dna = _compute_audio_dna_from_pcm(pcm, sr=4000)

    # Read true full duration from ffmpeg stderr if track was > 7 min
    m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr_txt)
    if m_dur:
        full_dur = int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))
        if full_dur > dna["duration_sec"]:
            dna["duration_sec"] = round(full_dur, 2)

    cat = _classify_category(path, roots)
    vibe_scores, instr = _score_track_vibes(dna, path, meta, cat)
    best_vibe = max(vibe_scores, key=vibe_scores.get)

    stem = os.path.splitext(os.path.basename(path))[0]
    clean_title = re.sub(r"\s*\[[A-Za-z0-9_-]{8,14}\]\s*$", "", stem).strip() or stem
    title = meta.get("title") or clean_title
    artist = meta.get("artist") or os.path.basename(os.path.dirname(path))

    return {
        "path": os.path.abspath(path),
        "name": os.path.basename(path),
        "title": title,
        "artist": artist,
        "album": meta.get("album", ""),
        "genre": meta.get("genre", ""),
        "category": cat,
        "size": int(st.st_size),
        "mtime": int(st.st_mtime),
        "duration_sec": dna["duration_sec"],
        "rms_db": dna["rms_db"],
        "bpm": dna["bpm"],
        "energy": dna["energy"],
        "dynamic_range": dna["dynamic_range"],
        "brightness": dna["brightness"],
        "beat_strength": dna["beat_strength"],
        "drop_sec": dna["drop_sec"],
        "drop_strength": dna["drop_strength"],
        "instrumental": instr,
        "vibes": vibe_scores,
        "top_vibe": best_vibe,
    }


def discover_audio_files(folders: list[str], *, respect_ignored: bool = True) -> list[str]:
    """Recursively find all supported audio files under *folders* (deduplicated, skipping ignored & _Organized mirrors)."""
    seen: set[str] = set()
    out: list[str] = []
    ign = get_ignored_folders() if respect_ignored else []
    for root in folders or []:
        if not root or not os.path.isdir(root):
            continue
        for dp, dn, fns in os.walk(root):
            # Never double-scan MCSM's own hardlink/copy _Organized* mirror folders or ignored subtrees
            dn[:] = [
                d for d in dn
                if not d.lower().startswith("_organized")
                and not (ign and is_folder_ignored(os.path.join(dp, d), ign))
            ]
            if ign and is_folder_ignored(dp, ign):
                continue
            for fn in fns:
                if os.path.splitext(fn)[1].lower() in AUDIO_EXTS:
                    full = os.path.abspath(os.path.join(dp, fn))
                    k = os.path.normcase(full)
                    if k not in seen:
                        seen.add(k)
                        out.append(full)
    out.sort()
    return out


def scan_music_folders(
    folders: list[str] | None = None,
    *,
    force_rescan: bool = False,
    workers: int = 6,
    progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    """Incrementally scan & cache Audio DNA for every track in *folders*.

    Unchanged tracks (same path, size, mtime) are reused instantaneously from cache.
    Returns ``{"total", "scanned", "cached", "failed", "index"}``.
    """
    prefs = load_prefs()
    roots = folders if folders is not None else list(prefs.get("folders") or default_music_folders())
    files = discover_audio_files(roots)
    idx = load_index()
    tracks: dict[str, dict] = idx.get("tracks") or {}

    to_scan: list[str] = []
    kept: dict[str, dict] = {}
    cached_cnt = 0

    for fp in files:
        k = os.path.normcase(fp)
        old = tracks.get(k)
        if not force_rescan and isinstance(old, dict):
            try:
                st = os.stat(fp)
                if old.get("size") == int(st.st_size) and old.get("mtime") == int(st.st_mtime):
                    kept[k] = old
                    cached_cnt += 1
                    continue
            except OSError:
                continue
        to_scan.append(fp)

    total = len(files)
    done = cached_cnt
    scanned_cnt = 0
    failed_cnt = 0
    exe = _find_ffmpeg()

    if progress:
        try:
            progress(done, max(1, total), f"Loaded {cached_cnt} cached tracks…")
        except Exception:
            pass

    if to_scan and exe:
        n_workers = max(1, min(int(workers or 4), len(to_scan)))
        from . import progress as prog_mod
        with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
            futs = {pool.submit(analyze_track, fp, roots, exe): fp for fp in to_scan}
            for fut in concurrent.futures.as_completed(futs):
                if (cancel_event and cancel_event.is_set()) or prog_mod.is_cancelled():
                    for pending_f in futs:
                        pending_f.cancel()
                    break
                fp = futs[fut]
                done += 1
                try:
                    entry = fut.result()
                except Exception:
                    entry = None
                if entry:
                    kept[os.path.normcase(fp)] = entry
                    scanned_cnt += 1
                else:
                    failed_cnt += 1
                if scanned_cnt > 0 and scanned_cnt % 100 == 0:
                    idx["tracks"] = dict(kept)
                    try:
                        save_index(idx)
                    except OSError:
                        pass
                if progress and (done % 5 == 0 or done == total):
                    try:
                        progress(done, max(1, total), f"Analyzed {done}/{total}: {os.path.basename(fp)}")
                    except Exception:
                        pass

    idx["tracks"] = kept
    save_index(idx)
    return {
        "total": len(kept),
        "scanned": scanned_cnt,
        "cached": cached_cnt,
        "failed": failed_cnt,
        "index": idx,
    }


def detect_scene_vibe(
    *,
    title: str = "",
    tags: list[str] | tuple[str, ...] | None = None,
    mood: str | None = None,
    events: list[dict] | None = None,
    note: str = "",
    clip_duration_sec: float | None = None,
    climax_in_clip_sec: float | None = None,
) -> dict:
    """Infer the best cinematic vibe(s) and climax timing from a moment, Flashback replay, or montage scene."""
    scores: dict[str, float] = {v["id"]: 10.0 for v in VIBES}
    reasons: list[str] = []

    tag_set = {str(t).lower() for t in (tags or []) if t}
    ev_list = list(events or [])
    text_parts = [str(title or ""), str(note or "")]
    for ev in ev_list[:40]:
        if isinstance(ev, dict):
            text_parts.append(str(ev.get("text") or ev.get("label") or ev.get("title") or ""))
            for t in (ev.get("tags") or []):
                tag_set.add(str(t).lower())
    blob = " ".join(text_parts).lower()

    # 1. Strong structured mood/tag signals from moods.py
    if "boss" in tag_set or any(k in blob for k in ("ender dragon", "free the end", "wither", "withering heights", "warden")):
        scores["epic"] += 55.0
        scores["hype"] += 22.0
        reasons.append("Boss fight / epic milestone")
    if "server_first" in tag_set or "first" in tag_set or "challenge" in tag_set:
        scores["hype"] += 38.0
        scores["adventure"] += 24.0
        scores["epic"] += 16.0
        reasons.append("Server first / major challenge")
    if "together" in tag_set or "anniversary" in tag_set or "milestone" in tag_set:
        scores["hype"] += 32.0
        scores["adventure"] += 20.0
        scores["emotional"] += 16.0
        reasons.append("Group celebration / milestone")
    if "farewell" in tag_set or any(k in blob for k in ("farewell", "ending", "outro", "last day", "goodbye")):
        scores["emotional"] += 60.0
        reasons.append("Farewell / ending scene")
    if "long_life" in tag_set or "hours alive" in blob:
        scores["emotional"] += 52.0
        scores["epic"] += 12.0
        reasons.append("Long-life death")
    if "lossy" in tag_set or any(k in blob for k in ("lava", "out of the world", "void", "burned to death")):
        scores["emotional"] += 34.0
        scores["chaotic"] += 18.0
        reasons.append("Lossy death (lava / void)")
    if "death_streak" in tag_set or "rage_quit" in tag_set:
        scores["chaotic"] += 52.0
        scores["epic"] += 12.0
        reasons.append("Death streak / rage quit")
    if "pet" in tag_set or any(k in blob for k in ("tames their first pet", "best friends forever", "wolf", "cat")):
        scores["chill"] += 48.0
        scores["emotional"] += 16.0
        reasons.append("Pet / cozy moment")
    if "biome" in tag_set or any(k in blob for k in ("timelapse", "building", "base", "elytra", "savanna", "cherry", "jungle", "ocean", "outer end")):
        scores["adventure"] += 44.0
        scores["chill"] += 14.0
        reasons.append("Exploration / discovery / build")
    if any(k in blob for k in ("deep dark", "ancient city", "stronghold", "fortress", "nether", "bastion", "trial chamber")):
        scores["tense"] += 38.0
        scores["epic"] += 26.0
        reasons.append("Dangerous / tense area")
    if any(k in blob for k in ("slain by", "killed by", "shot by", "blown up", "pvp", "raid", "pillager")):
        scores["epic"] += 34.0
        scores["chaotic"] += 18.0
        reasons.append("Combat / raid action")

    # 2. Mood & chat tone
    if mood == "celebration":
        scores["hype"] += 22.0
        scores["adventure"] += 12.0
    elif mood == "sad":
        scores["emotional"] += 28.0
        scores["tense"] += 8.0

    if any(k in blob for k in ("lmao", "lol", "haha", "xd", "bruh", "rip bozo")):
        scores["chaotic"] += 26.0
        if "Funny chat" not in reasons:
            reasons.append("Funny / chaotic chat")
    elif any(k in blob for k in ("gg", "lets go", "pog", "insane", "nice", "yay")):
        scores["hype"] += 18.0
    elif any(k in blob for k in ("rip", "nooo", "sad", "oof")):
        scores["emotional"] += 16.0

    # If still mostly flat (e.g. generic chat/death), classify sensibly
    if max(scores.values()) <= 15.0:
        if "died" in blob or "drowned" in blob or "fell" in blob or "death" in blob:
            scores["chaotic"] += 24.0
            scores["emotional"] += 18.0
            reasons.append("Death scene")
        elif "chat:" in blob:
            scores["chill"] += 26.0
            scores["chaotic"] += 16.0
            reasons.append("Player chat hangout")
        else:
            scores["adventure"] += 26.0
            reasons.append("General Minecraft adventure")

    ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    primary = ordered[0][0]
    secondary = ordered[1][0] if ordered[1][1] >= ordered[0][1] * 0.68 else None

    top_val = max(ordered[0][1], 1.0)
    norm_scores = {k: round(v / top_val, 3) for k, v in scores.items()}

    lbl = VIBE_BY_ID[primary]["label"]
    why = f"Detected {lbl}" + (f" ({', '.join(reasons[:3])})" if reasons else "")
    if clip_duration_sec and clip_duration_sec > 0:
        why += f" · ~{int(round(clip_duration_sec))}s clip"
    if climax_in_clip_sec is not None and climax_in_clip_sec > 0:
        why += f" · Climax @ {int(climax_in_clip_sec // 60)}:{int(climax_in_clip_sec % 60):02d}"

    return {
        "primary": primary,
        "secondary": secondary,
        "scores": norm_scores,
        "reason": why,
        "clip_duration_sec": float(clip_duration_sec or 0.0),
        "climax_in_clip_sec": float(climax_in_clip_sec) if climax_in_clip_sec is not None else None,
    }


def _fmt_mmss(sec: float | None) -> str:
    if sec is None or sec < 0:
        return "0:00"
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}"


def recommend_music(
    scene: dict,
    *,
    vibe_override: str | None = None,
    category_filter: str = "All",
    unused_only: bool = False,
    instrumental_only: bool = False,
    favorites_only: bool = False,
    hide_blocked: bool = True,
    safe_only: bool = False,
    search: str = "",
    panel_rows: list[dict] | None = None,
    year: str = "All years",
    limit: int = 25,
    index: dict | None = None,
) -> dict:
    """Rank tracks in the indexed local library for *scene* and also check active ``Continue song`` handoff."""
    from . import copyright_test as cpy
    idx = index if index is not None else load_index()
    prefs = load_prefs()
    cpy_db = cpy.load_db()
    tracks_map: dict[str, dict] = idx.get("tracks") or {}

    vibe_id = vibe_override if (vibe_override and vibe_override in VIBE_BY_ID) else scene.get("primary", "adventure")
    sec_vibe = None if vibe_override else scene.get("secondary")

    # Build map of songs already used across Flashback Studio clips
    used_by_key: dict[str, list[str]] = {}
    if panel_rows:
        try:
            groups = fbpanel.song_parts_overview(panel_rows, year=year)
            for g in groups:
                k = g["song_key"]
                clips = [f"{p['row'].get('seq_label') or 'clip'} ({p['range_label']})" for p in g["parts"]]
                used_by_key[k] = clips
        except Exception:
            pass

    favs = {os.path.normcase(p) for p in (prefs.get("favorites") or [])}
    custom_vibes: dict[str, list[str]] = {
        os.path.normcase(k): list(v) for k, v in (prefs.get("custom_vibes") or {}).items() if isinstance(v, list)
    }
    disliked = {os.path.normcase(p) for p in ((prefs.get("disliked") or {}).get(vibe_id) or [])}
    picked_hist = (prefs.get("picked_history") or {}).get(vibe_id) or {}
    fav_artists: dict[str, int] = {}
    for pk_path, cnt in picked_hist.items():
        tr = tracks_map.get(os.path.normcase(pk_path))
        if tr and tr.get("artist"):
            a = str(tr["artist"]).lower()
            fav_artists[a] = fav_artists.get(a, 0) + int(cnt or 1)

    # Check active Continue Song handoff!
    continue_suggestion = None
    handoff = fbpanel.read_music_handoff()
    if handoff and handoff.get("file"):
        h_path = os.path.normcase(os.path.abspath(handoff["file"]))
        h_track = tracks_map.get(h_path)
        h_vibe_score = float((h_track.get("vibes") or {}).get(vibe_id, 55.0)) if h_track else 55.0
        next_sec = float(handoff.get("next_offset_sec") or 0.0)
        rem_sec = max(0.0, float(handoff.get("duration") or 0.0) - next_sec) if handoff.get("duration") else 60.0
        if rem_sec >= 5.0:
            match_txt = (
                "Great match for this vibe — keeps the song flowing seamlessly!"
                if h_vibe_score >= 65.0 else
                "Different vibe from this scene — consider a fresh track below (or continue anyway)."
            )
            continue_suggestion = {
                "handoff": handoff,
                "vibe_score": round(h_vibe_score, 1),
                "matches_vibe": h_vibe_score >= 65.0,
                "next_offset_sec": next_sec,
                "remaining_sec": round(rem_sec, 1),
                "summary": f"Continue '{handoff.get('name') or os.path.basename(handoff['file'])}' @ {_fmt_mmss(next_sec)} ({int(rem_sec)}s left) — {match_txt}",
            }

    q = (search or "").strip().lower()
    clip_dur = float(scene.get("clip_duration_sec") or 0.0)
    climax_in_clip = scene.get("climax_in_clip_sec")

    scored: list[dict] = []
    for k, tr in tracks_map.items():
        fp = tr.get("path") or ""
        if not fp:
            continue
        if category_filter and category_filter != "All":
            if (tr.get("category") or "Other").lower() != category_filter.lower():
                continue
        if instrumental_only and float(tr.get("instrumental", 0.0)) < 0.52:
            continue
        is_fav = k in favs
        if favorites_only and not is_fav:
            continue
        if q:
            hay = f"{tr.get('title', '')} {tr.get('artist', '')} {tr.get('album', '')} {tr.get('name', '')} {tr.get('category', '')}".lower()
            if q not in hay:
                continue

        song_key = os.path.basename(fp).lower()
        used_in = used_by_key.get(song_key) or []
        if unused_only and used_in:
            continue

        c_info = cpy.get_status(fp, cpy_db)
        if cpy.is_ignored(fp, cpy_db) or is_folder_ignored(fp):
            continue
        c_st = c_info["status"]
        if hide_blocked and c_st == cpy.STATUS_BLOCKED:
            continue
        if safe_only and c_st != cpy.STATUS_SAFE:
            continue

        vmap = tr.get("vibes") or {}
        base = float(vmap.get(vibe_id, 40.0))
        if sec_vibe:
            base = base * 0.78 + float(vmap.get(sec_vibe, 40.0)) * 0.22

        # User tags, favorites, learning, freshness, copyright safety, duration fit
        bonus = 0.0
        if vibe_id in custom_vibes.get(k, []):
            bonus += 18.0
        if is_fav:
            bonus += 7.0
        if k in disliked:
            bonus -= 35.0
        if c_st == cpy.STATUS_SAFE:
            bonus += 4.0
        elif c_st == cpy.STATUS_REGION_BLOCKED:
            bonus -= 4.0
        elif c_st == cpy.STATUS_BLOCKED:
            bonus -= 45.0
        art_low = str(tr.get("artist") or "").lower()
        if art_low and art_low in fav_artists:
            bonus += min(8.0, fav_artists[art_low] * 2.5)
        if not used_in:
            bonus += 3.0
        else:
            bonus -= 6.0

        dur = float(tr.get("duration_sec") or 0.0)
        if clip_dur > 5.0 and dur > 0:
            if dur >= clip_dur:
                bonus += 2.0
            elif dur < clip_dur * 0.5:
                bonus -= 6.0

        final_score = round(max(1.0, min(99.0, base + bonus)), 1)

        # Climax / Drop alignment suggestion (prefer user's custom picked drop when set!)
        drop_sec, is_custom_drop = effective_drop_sec(fp, tr, prefs)
        align_offset = 0.0
        if climax_in_clip is not None and climax_in_clip > 2.0 and drop_sec > 2.0:
            align_offset = max(0.0, round(drop_sec - float(climax_in_clip), 1))

        chips: list[str] = []
        if c_st:
            chips.append(c_info["label"])
        chips.append(f"{int(round(float(tr.get('bpm', 0))))} BPM")
        if is_custom_drop:
            chips.append(f"Drop @ ★{_fmt_mmss(drop_sec)}")
        elif float(tr.get("drop_strength", 0.0)) >= 0.35 and drop_sec > 5.0:
            chips.append(f"Drop @ {_fmt_mmss(drop_sec)}")
        if float(tr.get("instrumental", 0.0)) >= 0.58:
            chips.append("Instrumental")
        chips.append(tr.get("category") or "Other")
        if is_fav:
            chips.append("★ Fav")
        if vibe_id in custom_vibes.get(k, []):
            chips.append("Tagged")
        if used_in:
            chips.append(f"Used ({len(used_in)}×)")
        else:
            chips.append("Unused")

        scored.append({
            "track": tr,
            "score": final_score,
            "vibe_id": vibe_id,
            "favorite": is_fav,
            "copyright_status": c_st,
            "copyright_label": c_info["label"],
            "used_in": used_in,
            "drop_sec": round(drop_sec, 2),
            "drop_is_custom": is_custom_drop,
            "align_offset_sec": align_offset,
            "reasons": " · ".join(chips),
        })

    scored.sort(key=lambda x: (-x["score"], -int(x["favorite"]), x["track"].get("title", "").lower()))
    return {
        "vibe_id": vibe_id,
        "vibe_label": VIBE_BY_ID[vibe_id]["label"],
        "total_indexed": len(tracks_map),
        "continue_suggestion": continue_suggestion,
        "recommendations": scored[:max(1, int(limit))],
    }


def record_user_pick(track_path: str, vibe_id: str) -> None:
    """Learn from a track the user actually attached for *vibe_id*."""
    if not track_path or vibe_id not in VIBE_BY_ID:
        return
    prefs = load_prefs()
    hist = prefs.setdefault("picked_history", {})
    vdict = hist.setdefault(vibe_id, {})
    k = os.path.normcase(os.path.abspath(track_path))
    vdict[k] = int(vdict.get(k) or 0) + 1
    save_prefs(prefs)


def toggle_favorite(track_path: str) -> bool:
    prefs = load_prefs()
    favs = list(prefs.get("favorites") or [])
    k = os.path.normcase(os.path.abspath(track_path))
    norm_map = {os.path.normcase(p): p for p in favs}
    if k in norm_map:
        favs = [p for p in favs if os.path.normcase(p) != k]
        state = False
    else:
        favs.append(os.path.abspath(track_path))
        state = True
    prefs["favorites"] = favs
    save_prefs(prefs)
    return state


def toggle_custom_vibe(track_path: str, vibe_id: str) -> bool:
    if vibe_id not in VIBE_BY_ID:
        return False
    prefs = load_prefs()
    cv = prefs.setdefault("custom_vibes", {})
    k = os.path.normcase(os.path.abspath(track_path))
    cur = list(cv.get(k) or [])
    if vibe_id in cur:
        cur.remove(vibe_id)
        state = False
    else:
        cur.append(vibe_id)
        state = True
    cv[k] = cur
    save_prefs(prefs)
    return state


def mark_disliked(track_path: str, vibe_id: str) -> None:
    if vibe_id not in VIBE_BY_ID:
        return
    prefs = load_prefs()
    dis = prefs.setdefault("disliked", {})
    lst = list(dis.get(vibe_id) or [])
    k = os.path.normcase(os.path.abspath(track_path))
    if all(os.path.normcase(p) != k for p in lst):
        lst.append(os.path.abspath(track_path))
    dis[vibe_id] = lst
    save_prefs(prefs)


# ---------------------------------------------------------------------------
# Instant zero-dependency audio audition preview (Windows winsound + ffmpeg)
# ---------------------------------------------------------------------------

_PREVIEW_LOCK = threading.Lock()
_PREVIEW_WAV: str | None = None
_PREVIEW_LAST: dict | None = None

DEFAULT_PREVIEW_VOLUME_PCT = 30.0  # Gentle ~-29 dB default so previews never blast your ears


def preview_volume_gain(pct: float) -> tuple[float, float]:
    """Convert a 0..100 preview slider percentage into ``(linear_gain, db)`` on a smooth perceptual dB curve.

    Every 10% step across the entire slider changes loudness by an even +4.2 dB (-42 dB -> 0 dB),
    eliminating the huge volume spike that linear sliders suffer near the bottom.
    """
    p = max(0.0, min(100.0, float(pct)))
    if p <= 0.5:
        return 0.0, -96.0
    db = -42.0 * (1.0 - p / 100.0)
    return 10.0 ** (db / 20.0), round(db, 1)


def get_preview_volume_pct() -> float:
    """Return the user's saved preview volume percentage (default 30% / -29.4 dB)."""
    prefs = load_prefs()
    try:
        val = prefs.get("preview_volume_pct")
        if val is not None:
            return max(0.0, min(100.0, float(val)))
    except (TypeError, ValueError):
        pass
    return DEFAULT_PREVIEW_VOLUME_PCT


def set_preview_volume_pct(pct: float) -> float:
    """Persist the user's preview volume percentage (0..100) in ``music_prefs.json``."""
    p = round(max(0.0, min(100.0, float(pct))), 1)
    prefs = load_prefs()
    prefs["preview_volume_pct"] = p
    save_prefs(prefs)
    return p


def is_preview_playing() -> bool:
    with _PREVIEW_LOCK:
        return _PREVIEW_WAV is not None


def stop_preview() -> None:
    """Immediately stop any playing audition preview."""
    global _PREVIEW_WAV
    with _PREVIEW_LOCK:
        if os.name == "nt":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        if _PREVIEW_WAV and os.path.isfile(_PREVIEW_WAV):
            try:
                os.remove(_PREVIEW_WAV)
            except OSError:
                pass
        _PREVIEW_WAV = None


def preview_track(
    track_path: str,
    *,
    start_sec: float = 0.0,
    duration_sec: float | None = None,
    volume_pct: float | None = None,
) -> str:
    """Render a WAV (full remaining track by default, or *duration_sec* if given) via ``ffmpeg`` and play via ``winsound``."""
    stop_preview()
    if not os.path.isfile(track_path):
        raise FileNotFoundError(f"Audio file not found: {track_path}")
    exe = _find_ffmpeg()
    if not exe:
        raise RuntimeError("ffmpeg is required for instant audio preview.")

    pct = get_preview_volume_pct() if volume_pct is None else max(0.0, min(100.0, float(volume_pct)))
    gain, _db = preview_volume_gain(pct)

    fd, wav_path = tempfile.mkstemp(prefix="mcsm-prev-", suffix=".wav")
    os.close(fd)
    ss = max(0.0, float(start_sec))
    cmd = [exe, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{ss:.2f}"]
    if duration_sec is not None:
        dur = max(1.0, min(1800.0, float(duration_sec)))
        cmd += ["-t", f"{dur:.2f}"]
        af_chain = f"volume={gain:.6f},afade=t=in:st=0:d=0.15,afade=t=out:st={max(0.3, dur - 0.6):.2f}:d=0.55"
    else:
        dur = 1800.0
        cmd += ["-t", "1800"]
        af_chain = f"volume={gain:.6f},afade=t=in:st=0:d=0.12"
    cmd += [
        "-i", track_path,
        "-ac", "2", "-ar", "44100", "-sample_fmt", "s16",
        "-af", af_chain,
        wav_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=25, creationflags=_WIN_NO_WINDOW)
    if res.returncode != 0 or not os.path.isfile(wav_path):
        try:
            os.remove(wav_path)
        except OSError:
            pass
        raise RuntimeError(res.stderr.strip() or "Failed to decode audio preview.")

    with _PREVIEW_LOCK:
        global _PREVIEW_WAV, _PREVIEW_LAST
        _PREVIEW_WAV = wav_path
        _PREVIEW_LAST = {"path": track_path, "start_sec": ss, "duration_sec": dur}
        if os.name == "nt":
            import winsound
            winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    return wav_path


class AudioPlayer:
    """Seekable full-track audio player for MCSM dialogs (play/pause, scrub timeline, -10s/+10s, drop jump, live dB volume)."""

    def __init__(self) -> None:
        self.track_path: str = ""
        self.title: str = ""
        self.duration_sec: float = 0.0
        self.drop_sec: float = 0.0
        self.volume_pct: float = get_preview_volume_pct()
        self._pos_base: float = 0.0
        self._started_mono: float = 0.0
        self.playing: bool = False
        self.paused: bool = False
        self._gen: int = 0

    def load(self, track_path: str, *, title: str = "", duration_sec: float = 0.0, drop_sec: float = 0.0) -> None:
        ap = os.path.abspath(track_path)
        if ap != self.track_path:
            self.stop()
            self.track_path = ap
            self.title = title or os.path.splitext(os.path.basename(ap))[0]
            if duration_sec and duration_sec > 0:
                self.duration_sec = float(duration_sec)
            else:
                from . import copyright_test as cpy
                self.duration_sec = float(cpy.probe_duration_sec(ap) or 180.0)
            self.drop_sec = max(0.0, min(self.duration_sec, float(drop_sec or 0.0)))
            self._pos_base = 0.0

    def current_position(self) -> float:
        if not self.playing:
            return max(0.0, min(self.duration_sec or 0.0, self._pos_base))
        elapsed = max(0.0, time.monotonic() - self._started_mono)
        pos = self._pos_base + elapsed
        if self.duration_sec > 0 and pos >= self.duration_sec:
            self.playing = False
            self.paused = False
            self._pos_base = self.duration_sec
            return self.duration_sec
        return pos

    def play(self, start_sec: float | None = None) -> float:
        if not self.track_path or not os.path.isfile(self.track_path):
            raise FileNotFoundError("Load a valid audio track first.")
        if start_sec is not None:
            pos = max(0.0, min(max(0.0, self.duration_sec - 0.5), float(start_sec)))
        else:
            pos = self._pos_base
            if self.duration_sec > 0 and pos >= self.duration_sec - 0.5:
                pos = 0.0
        self._gen += 1
        preview_track(self.track_path, start_sec=pos, duration_sec=None, volume_pct=self.volume_pct)
        self._pos_base = pos
        self._started_mono = time.monotonic()
        self.playing = True
        self.paused = False
        return pos

    def pause(self) -> float:
        if self.playing:
            self._pos_base = self.current_position()
            self.playing = False
            self.paused = True
            stop_preview()
        return self._pos_base

    def toggle_play(self) -> bool:
        if self.playing:
            self.pause()
            return False
        self.play()
        return True

    def seek(self, sec: float) -> float:
        pos = max(0.0, min(max(0.0, self.duration_sec - 0.25) if self.duration_sec > 0 else max(0.0, sec), float(sec)))
        if self.playing:
            return self.play(start_sec=pos)
        self._pos_base = pos
        return pos

    def skip(self, delta_sec: float) -> float:
        return self.seek(self.current_position() + float(delta_sec))

    def set_volume(self, pct: float, *, live_apply: bool = False) -> float:
        p = set_preview_volume_pct(pct)
        self.volume_pct = p
        if live_apply and self.playing:
            pos = self.current_position()
            self.play(start_sec=pos)
        return p

    def stop(self) -> None:
        self._gen += 1
        stop_preview()
        self.playing = False
        self.paused = False
        self._pos_base = 0.0
        self._started_mono = 0.0
