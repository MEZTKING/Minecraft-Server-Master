"""YouTube / YouTube Music Playlist Importer, Smart "Good Options" Ranker & Audio Downloader.

Lets creators paste any public/unlisted YouTube Music or YouTube playlist URL
(``music.youtube.com/playlist?list=...``, ``youtube.com/playlist?list=...``, album ``OLAK5uy_...``,
watch URL with ``&list=...``, or SoundCloud/Bandcamp playlists), pull every track cleanly,
rank which songs are strong montage options (matching scene vibes, ideal duration, OST/safety hints,
and checking whether you already own them in your local library), let you pick any tracks yourself,
and download selected songs straight into your local music library with instant Audio DNA indexing
and optional 1-click queueing into the Copyright Test Video Maker.

Uses standalone ``yt-dlp.exe`` (auto-downloaded on demand into ``%LOCALAPPDATA%\\mcsm\\tools\\yt-dlp.exe``)
plus a pure-Python ``ytInitialData`` fallback for playlist listing, and ``ffmpeg`` for clean MP3 audio.
Never modifies or overwrites existing local music files.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Callable

from . import copyright_test as cpy
from . import music_match as mm
from . import progress as prog_mod

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
YTDLP_RELEASE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"

# Channel / title signals for estimating YouTube Content ID safety before downloading
_LIKELY_SAFE_HINTS = (
    "no copyright", "nocopyright", "ncs", "royalty free", "royalty-free", "copyright free",
    "creative commons", "kevin macleod", "c418", "lena raine", "chris christodoulou",
    "toby fox", "gareth coker", "jeremy soule", "darren korb", "incompetech", "game ost",
    "original game soundtrack", "video game music", "indie game", "streambeats", "harris heller",
    "thefatrat", "epidemic sound", "artlist", "piano cover", "orchestral cover", "lofi girl",
    "chilledcow", "minecraft ost", "risk of rain", "hollow knight", "stardew valley",
    "undertale", "celeste", "ori and the", "baldur's gate", "crusader kings", "skyrim",
    "elden ring", "dark souls", "monster hunter", "nier",
)
_LIKELY_CLAIMED_HINTS = (
    "vevo", "official music video", "official video", "official audio", " - topic",
    "sony music", "aniplex", "universal music", "warner music", "atlantic records",
    "republic records", "columbia records", "interscope", "sawano", "yoasobi", "ado",
    "kenshi yonezu", "lisa", "breaking benjamin", "linkin park", "bring me the horizon",
    "imagine dragons", "the weeknd", "taylor swift", "billie eilish", "eminem", "drake",
)
_AVOID_HINTS = (
    "podcast", "interview", "full album", "1 hour", "2 hours", "3 hours", "10 hours",
    "compilation", "megamix", "reaction", "review", "tutorial", "commentary", "behind the scenes",
    "speech", "audiobook", "asmr", "white noise", "rain sounds only",
)


def _appdata_mcsm_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "mcsm")
    os.makedirs(d, exist_ok=True)
    return d


def _tools_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, "mcsm", "tools")
    os.makedirs(d, exist_ok=True)
    return d


def history_path() -> str:
    return os.path.join(_appdata_mcsm_dir(), "playlist_history.json")


def load_playlist_history() -> list[dict]:
    p = history_path()
    try:
        with open(p, encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict) and x.get("url")]
    except (OSError, ValueError):
        pass
    return []


def record_playlist_history(url: str, title: str, count: int) -> list[dict]:
    hist = load_playlist_history()
    u_clean = normalize_playlist_url(url)
    hist = [h for h in hist if h.get("url") != u_clean]
    hist.insert(0, {
        "url": u_clean,
        "title": str(title or u_clean).strip()[:80],
        "count": int(count),
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    hist = hist[:20]
    p = history_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(hist, fh, indent=2)
    os.replace(p + ".part", p)
    return hist


def default_import_folder(playlist_title: str = "") -> str:
    """Default local music subfolder for downloaded playlist tracks."""
    roots = mm.default_music_folders()
    base = roots[0] if roots else os.path.join(os.path.expanduser("~"), "Music")
    sub = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(playlist_title or "")).strip(" .")[:52]
    if sub:
        return os.path.join(base, "YouTube Imports", sub)
    return os.path.join(base, "YouTube Imports")


def find_ytdlp() -> str | None:
    """Locate ``yt-dlp`` on PATH or in MCSM's managed tools folder."""
    cand_local = os.path.join(_tools_dir(), "yt-dlp.exe" if os.name == "nt" else "yt-dlp")
    if os.path.isfile(cand_local):
        return cand_local
    return shutil.which("yt-dlp")


def ensure_ytdlp(progress: Callable[[str], None] | None = None, *, cancel_event: threading.Event | None = None) -> str:
    """Return path to ``yt-dlp`` executable, downloading official standalone binary on Windows if missing."""
    exe = find_ytdlp()
    if exe:
        return exe
    if os.name != "nt":
        raise RuntimeError("yt-dlp is required to fetch/download playlists. Install yt-dlp and ensure it is on PATH.")
    dest = os.path.join(_tools_dir(), "yt-dlp.exe")
    part = dest + ".part"
    if progress:
        progress("Downloading standalone yt-dlp.exe (one-time setup, ~22 MB)…")
    req = urllib.request.Request(YTDLP_RELEASE_URL, headers={"User-Agent": "MCSM/0.2"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp, open(part, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            while True:
                prog_mod.check(cancel_event)
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                if progress and total > 0:
                    pct = int(100 * got / total)
                    progress(f"Downloading yt-dlp.exe… {pct}% ({got / 1048576:.1f}/{total / 1048576:.1f} MB)")
        os.replace(part, dest)
        return dest
    except prog_mod.Cancelled:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass
        raise


def normalize_playlist_url(raw_url: str) -> str:
    """Normalize a YouTube / YouTube Music playlist URL or bare playlist ID into a clean playlist URL."""
    s = (raw_url or "").strip()
    if not s:
        return ""
    # Bare playlist ID (PL..., OLAK5uy_..., RDCLAK..., UU..., LL...)
    if re.fullmatch(r"[A-Za-z0-9_-]{12,64}", s) and not s.startswith("http"):
        return f"https://www.youtube.com/playlist?list={s}"
    if not re.match(r"^https?://", s, re.I):
        s = "https://" + s
    try:
        parsed = urllib.parse.urlparse(s)
        qs = urllib.parse.parse_qs(parsed.query)
        host = (parsed.netloc or "").lower()
        if ("youtube.com" in host or "youtu.be" in host) and qs.get("list"):
            pid = qs["list"][0].strip()
            if pid:
                # Preserve music.youtube.com if pasted from YT Music, or canonical youtube.com playlist URL
                if "music.youtube.com" in host:
                    return f"https://music.youtube.com/playlist?list={pid}"
                return f"https://www.youtube.com/playlist?list={pid}"
    except Exception:
        pass
    return s


def _parse_duration_str(s: str) -> float:
    parts = [p for p in re.findall(r"\d+", str(s or ""))]
    if not parts:
        return 0.0
    nums = [int(p) for p in parts]
    if len(nums) == 3:
        return float(nums[0] * 3600 + nums[1] * 60 + nums[2])
    if len(nums) == 2:
        return float(nums[0] * 60 + nums[1])
    return float(nums[0])


def _fetch_playlist_fallback_html(url: str) -> dict:
    """Pure-Python fallback scraper for public YouTube playlists when yt-dlp is unavailable."""
    # Convert music.youtube.com to www.youtube.com for ytInitialData compatibility
    fetch_url = url.replace("music.youtube.com", "www.youtube.com")
    req = urllib.request.Request(fetch_url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Cookie": "CONSENT=YES+cb.20230531-07-p0.en+FX+999; SOCS=CAI",
    })
    html_txt = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="ignore")
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});\s*</script>", html_txt, re.S)
    if not m:
        raise RuntimeError("Could not read playlist data from URL. Make sure the playlist is Public or Unlisted.")
    data = json.loads(m.group(1))
    pl_title = (
        (data.get("metadata") or {}).get("playlistMetadataRenderer", {}).get("title")
        or "YouTube Playlist"
    )
    tracks: list[dict] = []
    seen_ids: set[str] = set()

    def _walk(obj):
        if isinstance(obj, dict):
            if "playlistVideoRenderer" in obj:
                v = obj["playlistVideoRenderer"]
                vid = str(v.get("videoId") or "")
                if vid and vid not in seen_ids:
                    seen_ids.add(vid)
                    title = "".join(r.get("text", "") for r in (v.get("title", {}).get("runs") or [])) or str(v.get("title", {}).get("simpleText") or "")
                    artist = "".join(r.get("text", "") for r in (v.get("shortBylineText", {}).get("runs") or []))
                    dur = float(v.get("lengthSeconds") or 0) or _parse_duration_str((v.get("lengthText") or {}).get("simpleText", ""))
                    tracks.append({
                        "id": vid,
                        "title": title.strip() or vid,
                        "artist": artist.strip(),
                        "duration_sec": dur,
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "music_url": f"https://music.youtube.com/watch?v={vid}",
                    })
            for val in obj.values():
                _walk(val)
        elif isinstance(obj, list):
            for x in obj:
                _walk(x)

    _walk(data)
    return {"title": pl_title, "url": url, "tracks": tracks, "source": "html"}


def fetch_playlist(
    raw_url: str,
    *,
    auto_install_ytdlp: bool = True,
    progress: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    """Fetch all track entries from a YouTube Music / YouTube / SoundCloud / Bandcamp playlist URL."""
    prog_mod.check(cancel_event)
    url = normalize_playlist_url(raw_url)
    if not url:
        raise ValueError("Paste a YouTube Music or YouTube playlist URL first.")

    exe = find_ytdlp()
    if not exe and auto_install_ytdlp and os.name == "nt":
        try:
            exe = ensure_ytdlp(progress=progress, cancel_event=cancel_event)
        except prog_mod.Cancelled:
            raise
        except Exception:
            exe = None

    if exe:
        if progress:
            progress("Fetching playlist tracks via yt-dlp…")
        cmd = [
            exe,
            "--flat-playlist",
            "--dump-single-json",
            "--no-warnings",
            "--ignore-errors",
            url,
        ]
        res = prog_mod.run_cancellable(cmd, timeout=90, cancel_event=cancel_event, creationflags=_WIN_NO_WINDOW)
        if res.returncode == 0 and res.stdout.strip():
            # yt-dlp may output one JSON object (playlist) or newline JSON lines
            raw_out = res.stdout.strip()
            try:
                doc = json.loads(raw_out)
            except ValueError:
                doc = json.loads(raw_out.splitlines()[-1])
            pl_title = str(doc.get("title") or "Playlist").strip()
            entries = doc.get("entries") if isinstance(doc.get("entries"), list) else ([doc] if doc.get("id") else [])
            tracks: list[dict] = []
            seen: set[str] = set()
            for e in entries:
                if not isinstance(e, dict):
                    continue
                vid = str(e.get("id") or e.get("url") or "").strip()
                title = str(e.get("title") or "").strip()
                if not title or title.lower() in ("[deleted video]", "[private video]"):
                    continue
                if vid and vid in seen:
                    continue
                if vid:
                    seen.add(vid)
                artist = str(e.get("artist") or e.get("uploader") or e.get("channel") or e.get("creator") or "").strip()
                dur = float(e.get("duration") or 0.0)
                w_url = str(e.get("webpage_url") or e.get("url") or "")
                if not w_url.startswith("http") and vid:
                    w_url = f"https://www.youtube.com/watch?v={vid}"
                m_url = f"https://music.youtube.com/watch?v={vid}" if ("youtube.com" in w_url or "youtu.be" in w_url) and vid else w_url
                tracks.append({
                    "id": vid,
                    "title": title,
                    "artist": artist,
                    "duration_sec": dur,
                    "url": w_url,
                    "music_url": m_url,
                })
            if tracks:
                record_playlist_history(url, pl_title, len(tracks))
                return {"title": pl_title, "url": url, "tracks": tracks, "source": "yt-dlp"}
        err_s = (res.stderr or "").strip()
        if "private" in err_s.lower() or "sign in" in err_s.lower():
            raise RuntimeError(
                "This playlist appears to be Private. Set it to 'Unlisted' or 'Public' in YouTube Music / YouTube, then click Fetch Playlist again."
            )
        if not ("youtube.com" in url or "youtu.be" in url):
            raise RuntimeError(f"Could not fetch playlist: {err_s[:240] or 'Unknown error'}")

    # Fallback pure-Python HTML scrape for public YouTube playlists
    if progress:
        progress("Fetching playlist tracks…")
    res_fb = _fetch_playlist_fallback_html(url)
    if res_fb["tracks"]:
        record_playlist_history(url, res_fb["title"], len(res_fb["tracks"]))
        return res_fb
    raise RuntimeError(
        "No tracks found in that playlist. Make sure the URL is a Public or Unlisted YouTube / YouTube Music playlist."
    )


def _norm_title_key(text: str) -> str:
    s = re.sub(r"\s*\[[A-Za-z0-9_-]{8,14}\]\s*$", "", str(text or ""))
    s = re.sub(r"\([^)]*(?:official|audio|video|lyric|hd|4k|remaster)[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s


def _build_local_lookup(index: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    """Build fast lookups by YouTube video ID (`[id]` in filename) and normalized title."""
    by_id: dict[str, dict] = {}
    by_title: dict[str, dict] = {}
    for tr in (index.get("tracks") or {}).values():
        p = str(tr.get("path") or "")
        if not p or not os.path.isfile(p):
            continue
        m_id = re.search(r"\[([A-Za-z0-9_-]{11})\]", os.path.basename(p))
        if m_id:
            by_id[m_id.group(1)] = tr
        tk = _norm_title_key(tr.get("title") or os.path.basename(p))
        if len(tk) >= 4:
            by_title.setdefault(tk, tr)
    return by_id, by_title


def _estimate_vibe_scores_from_metadata(title: str, artist: str) -> dict[str, float]:
    hay = f"{title} {artist}".lower()
    scores: dict[str, float] = {v["id"]: 48.0 for v in mm.VIBES}
    for vid, kws in mm._KEYWORD_VIBE_HINTS.items():
        hits = sum(1 for kw in kws if kw in hay)
        if hits:
            scores[vid] += min(38.0, hits * 16.0)
    # Extra music-specific cues
    if any(w in hay for w in ("ost", "soundtrack", "theme", "orchestra", "symphony", "score")):
        scores["epic"] += 12.0
        scores["adventure"] += 10.0
    if any(w in hay for w in ("piano", "acoustic", "ambient", "lofi", "lo-fi", "calm", "sleep", "peace", "breeze", "dawn", "sunset")):
        scores["chill"] += 18.0
        scores["emotional"] += 14.0
    if any(w in hay for w in ("remix", "phonk", "eurobeat", "hyper", "speed", "nightcore")):
        scores["hype"] += 16.0
        scores["chaotic"] += 16.0
    if any(w in hay for w in ("rock", "metal", "guitar", "anthem")):
        scores["hype"] += 14.0
        scores["epic"] += 10.0
    return {k: round(min(99.0, v), 1) for k, v in scores.items()}


def rank_playlist_tracks(
    tracks: list[dict],
    *,
    target_vibe: str = "auto",
    music_index: dict | None = None,
    cpy_db: dict | None = None,
) -> list[dict]:
    """Score & annotate every playlist track so the user immediately sees which ones are good montage options."""
    idx = music_index if music_index is not None else mm.load_index()
    cdb = cpy_db if cpy_db is not None else cpy.load_db()
    by_id, by_title = _build_local_lookup(idx)
    tv = (target_vibe or "auto").strip().lower()
    if tv not in mm.VIBE_BY_ID:
        tv = "auto"

    ranked: list[dict] = []
    for i, t in enumerate(tracks, 1):
        vid = str(t.get("id") or "")
        title = str(t.get("title") or "").strip()
        artist = str(t.get("artist") or "").strip()
        dur = float(t.get("duration_sec") or 0.0)
        hay = f"{title} {artist}".lower()

        # Check if already owned locally in F:\Rakib\Music
        local_tr = (by_id.get(vid) if vid else None) or by_title.get(_norm_title_key(title))
        local_path = str(local_tr.get("path") or "") if local_tr else ""
        already_local = bool(local_path and os.path.isfile(local_path))

        if already_local and isinstance(local_tr.get("vibes"), dict) and local_tr["vibes"]:
            vscores = {k: float(v) for k, v in local_tr["vibes"].items()}
        else:
            vscores = _estimate_vibe_scores_from_metadata(title, artist)
        best_vibe = max(vscores, key=lambda k: vscores[k])
        vibe_fit = vscores.get(tv, vscores[best_vibe]) if tv != "auto" else vscores[best_vibe]

        # Real YouTube verdict if already local/tested, else smart safety estimate
        c_info = cpy.get_status(local_path or title, cdb)
        c_status = c_info["status"]
        reasons: list[str] = []

        if c_status != cpy.STATUS_UNTESTED:
            safety_label = c_info["label"]
            safety_bonus = 16.0 if c_status == cpy.STATUS_SAFE else (-40.0 if c_status == cpy.STATUS_BLOCKED else (-4.0 if c_status == cpy.STATUS_REGION_BLOCKED else 2.0))
        elif any(h in hay for h in _LIKELY_SAFE_HINTS):
            safety_label = "🟢 Likely Safe"
            safety_bonus = 12.0
            reasons.append("Game/OST/Safe hint")
        elif any(h in hay for h in _LIKELY_CLAIMED_HINTS):
            safety_label = "🟡 Test Recommended"
            safety_bonus = -3.0
            reasons.append("Label/Topic (test first)")
        else:
            safety_label = "⚪ Untested"
            safety_bonus = 0.0

        # Duration & non-music filters
        dur_bonus = 0.0
        is_avoid = any(h in hay for h in _AVOID_HINTS)
        if is_avoid:
            dur_bonus -= 28.0
            reasons.append("Long mix / non-song")
        elif dur > 0:
            if 85.0 <= dur <= 360.0:
                dur_bonus += 10.0
                reasons.append("Ideal montage length")
            elif dur < 45.0:
                dur_bonus -= 18.0
                reasons.append("Very short (<45s)")
            elif dur > 600.0:
                dur_bonus -= 22.0
                reasons.append("Long (>10m)")

        if already_local:
            reasons.insert(0, "💾 Already on PC")
        if tv != "auto" and vibe_fit >= 66.0:
            reasons.insert(0, f"Strong {tv.title()} match")
        elif tv == "auto" and vibe_fit >= 66.0:
            reasons.insert(0, f"Great for {best_vibe.title()}")

        raw_score = vibe_fit * 0.78 + safety_bonus + dur_bonus + (6.0 if "ost" in hay or "soundtrack" in hay else 0.0)
        good_score = round(max(1.0, min(99.0, raw_score)), 1)
        is_good = (good_score >= 60.0) and not is_avoid and (c_status != cpy.STATUS_BLOCKED)

        ranked.append({
            **t,
            "playlist_idx": i,
            "best_vibe": best_vibe,
            "vibe_scores": vscores,
            "good_score": good_score,
            "is_good": is_good,
            "safety_label": safety_label,
            "copyright_status": c_status,
            "already_local": already_local,
            "local_path": local_path,
            "reasons": " · ".join(reasons) if reasons else f"{best_vibe.title()} candidate",
        })
    return ranked


def download_playlist_tracks(
    tracks: list[dict],
    dest_dir: str,
    *,
    add_to_copyright_queue: bool = False,
    index_audio_dna: bool = True,
    progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    """Download selected playlist tracks as high-quality MP3 via ``yt-dlp`` + ``ffmpeg`` and index Audio DNA."""
    prog_mod.check(cancel_event)
    if not tracks:
        raise ValueError("Select at least one track from the playlist first.")
    os.makedirs(dest_dir, exist_ok=True)
    ffmpeg_exe = cpy._find_tool("ffmpeg")
    ffmpeg_dir = os.path.dirname(ffmpeg_exe) if ffmpeg_exe else None

    # Check if we actually need yt-dlp (skip download for tracks already owned locally!)
    need_dl = [t for t in tracks if not (t.get("already_local") and t.get("local_path") and os.path.isfile(t["local_path"]))]
    ytdlp_exe = None
    if need_dl:
        ytdlp_exe = ensure_ytdlp(progress=(lambda m: progress(0, len(tracks), m)) if progress else None, cancel_event=cancel_event)

    downloaded: list[str] = []
    reused_local: list[str] = []
    errors: list[str] = []
    idx = mm.load_index() if index_audio_dna else None
    n_tot = len(tracks)

    for i, t in enumerate(tracks):
        prog_mod.check(cancel_event)
        title = str(t.get("title") or t.get("id") or f"Track {i + 1}")
        if t.get("already_local") and t.get("local_path") and os.path.isfile(t["local_path"]):
            reused_local.append(os.path.abspath(t["local_path"]))
            if progress:
                progress(i + 1, n_tot, f"[{i + 1}/{n_tot}] Already local: {title[:36]}")
            continue

        url = str(t.get("url") or "")
        vid = str(t.get("id") or "")
        if not url and vid:
            url = f"https://www.youtube.com/watch?v={vid}"
        if not url:
            errors.append(f"{title}: missing URL")
            continue

        if progress:
            progress(i, n_tot, f"[{i + 1}/{n_tot}] Downloading: {title[:38]}…")

        # Snapshot existing files so we reliably identify the newly written audio file
        before = {os.path.normcase(f) for f in os.listdir(dest_dir)}
        out_tmpl = os.path.join(dest_dir, "%(title).90s [%(id)s].%(ext)s")
        cmd = [
            ytdlp_exe,
            "-x",
            "--audio-format", "mp3",
            "--audio-quality", "0",
            "--embed-metadata",
            "--no-playlist",
            "--no-warnings",
            "--restrict-filenames" if False else "--windows-filenames",
            "-o", out_tmpl,
        ]
        if ffmpeg_dir:
            cmd += ["--ffmpeg-location", ffmpeg_dir]
        cmd.append(url)
        res = prog_mod.run_cancellable(cmd, timeout=180, cancel_event=cancel_event, creationflags=_WIN_NO_WINDOW)
        if res.returncode != 0:
            errors.append(f"{title[:36]}: {(res.stderr or 'download failed').strip()[:140]}")
            continue

        # Locate the newly created file (prefer exact [vid] match)
        new_file = ""
        for fn in os.listdir(dest_dir):
            if vid and f"[{vid}]" in fn and os.path.splitext(fn)[1].lower() in mm.AUDIO_EXTS:
                new_file = os.path.abspath(os.path.join(dest_dir, fn))
                break
        if not new_file:
            for fn in os.listdir(dest_dir):
                if os.path.normcase(fn) not in before and os.path.splitext(fn)[1].lower() in mm.AUDIO_EXTS:
                    new_file = os.path.abspath(os.path.join(dest_dir, fn))
                    break
        if new_file and os.path.isfile(new_file):
            downloaded.append(new_file)
            if index_audio_dna and idx is not None:
                if progress:
                    progress(i + 1, n_tot, f"[{i + 1}/{n_tot}] Analyzing Audio DNA: {title[:34]}…")
                try:
                    info = mm.analyze_track(new_file)
                    if info:
                        idx.setdefault("tracks", {})[os.path.normcase(new_file)] = info
                except Exception:
                    pass
        else:
            errors.append(f"{title[:36]}: downloaded file not found")

    if index_audio_dna and idx is not None and downloaded:
        # Ensure dest_dir is remembered in user's music folders if outside existing roots
        prefs = mm.load_prefs()
        folders = list(prefs.get("folders") or mm.default_music_folders())
        ap_dest = os.path.abspath(dest_dir)
        covered = any(os.path.normcase(ap_dest).startswith(os.path.normcase(os.path.abspath(f))) for f in folders if f)
        if not covered:
            folders.append(ap_dest)
            prefs["folders"] = folders
            mm.save_prefs(prefs)
        mm.save_index(idx)

    all_ready = downloaded + reused_local
    if add_to_copyright_queue and all_ready:
        cpy.add_to_queue(all_ready)

    return {
        "dest_dir": os.path.abspath(dest_dir),
        "downloaded": downloaded,
        "reused_local": reused_local,
        "all_ready": all_ready,
        "errors": errors,
    }
