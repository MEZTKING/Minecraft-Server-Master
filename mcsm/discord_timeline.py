"""Discord screenshots & messages timeline synced side-by-side with Minecraft server history.

Stores imported Discord messages and locally downloaded screenshots/clips inside
``<world_dir>/discord/`` (``messages.json`` + ``media/``) so expired Discord CDN links
never break your archive, and builds a standalone offline-ready interactive HTML timeline
(``timeline.html``) aligned chronologically with server deaths, advancements, recordings,
and missing-footage gaps.

Supported import sources:
* DiscordChatExporter JSON exports (with or without ``--media`` local files)
* MCSM browser-captured Discord JSON exports (``{"channel": ..., "messages": [...]}``)
* Plain folders of dated Minecraft/Discord screenshots (``.png/.jpg/.webp/.gif/.mp4``)
"""

from __future__ import annotations

import bisect
import hashlib
import html
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS

_MC_F2_SHOT_RE = re.compile(r"^20\d{2}-\d{2}-\d{2}_\d{2}\.\d{2}\.\d{2}", re.IGNORECASE)
_MC_KEYWORDS_RE = re.compile(
    r"\b(minecraft|mc|server|world|base|build|builds|building|nether|end|dragon|wither|"
    r"skeleton|fortress|village|villager|villagers|diamond|diamonds|netherite|elytra|"
    r"farm|farms|xp|exp1|exp2|exp3|replay|replaymod|flashback|shader|shaders|mod|mods|"
    r"seed|coords|portal|creeper|raid|mansion|trial|breeze|warden|ancient city|mob|mobs|"
    r"beacon|enchant|enchanted|armor|armour|sword|pickaxe|biome|map art|litematica|"
    r"died|death|deaths|advancement|advancements|achievement|spawn|chunk|chunks|"
    r"redstone|copper|iron|gold|emerald|spawner|enderman|blaze|ghast|shulker|trident|"
    r"mace|pebblehost|backup|main_world|divers|bedrock|obsidian|totem|stronghold|"
    r"bastion|pillager|allay|sniffer|deep dark|amethyst|axolotl|camel|spear|nautilus|"
    r"prism|fabric|sodium|iris|smp|afk|ender|chest|shulkers|beacon|mining|cave)\b",
    re.IGNORECASE,
)

# Known missing-footage windows for Main_world (also dynamically complemented by day_cov["gap"])
KNOWN_GAP_WINDOWS = [
    ("2025-04-16", "2025-04-21", "2025-04_Early_World_Gap"),
    ("2025-11-04", "2025-11-10", "2025-11_MC1.21.10_Gap"),
    ("2026-04-20", "2026-05-20", "2026-04_to_05_ServerReplay_Bug"),
    ("2026-06-17", "2026-07-03", "2026-06_to_07_MC26.2_Gap"),
    ("2026-10-25", "2026-10-31", "2026-10_MC26.3_Gap"),
]

CATEGORY_LABELS = {
    "highlight": "Minecraft & Highlights",
    "video_clip": "Clips & Videos",
    "general_image": "General Images",
    "meme_gif": "Memes & GIFs",
    "text_only": "Text Messages",
}


def gap_folder_for_day(day: str) -> str | None:
    """Return the named missing-footage gap folder if *day* (YYYY-MM-DD) falls inside one."""
    if not day or len(day) < 10:
        return None
    d = day[:10]
    for a, b, label in KNOWN_GAP_WINDOWS:
        if a <= d <= b:
            return label
    return None


def classify_message(msg: dict, nearby_events: list[dict] | None = None) -> tuple[str, list[str]]:
    """Classify a Discord message into a clean montage category + helpful tags.

    Categories:
      - ``highlight``: `#block-and-highlights` posts, Minecraft F2 screenshots (`YYYY-MM-DD_HH.MM.SS.png`),
        or `#general` posts with Minecraft/server keywords.
      - ``video_clip``: uploaded `.mp4/.mov/.webm/.mkv` clips from `#general`.
      - ``general_image``: non-GIF images in `#general` (e.g. Ctrl+V `image.png` screenshots or photos).
      - ``meme_gif``: `.gif` uploads in `#general` (reaction memes/GIFs).
      - ``text_only``: messages without attachments.
    """
    ch = str(msg.get("channel") or "").lower().lstrip("#")
    content = str(msg.get("content") or "")
    atts = list(msg.get("attachments") or [])
    tags: list[str] = []

    if not atts:
        if _MC_KEYWORDS_RE.search(content):
            tags.append("mc-talk")
        return "text_only", tags

    names = [str(a.get("name") or "") for a in atts]
    exts = [os.path.splitext(n)[1].lower() for n in names]
    has_f2 = any(_MC_F2_SHOT_RE.match(n) for n in names)
    has_video = any(a.get("kind") == "video" or ext in VIDEO_EXTS for a, ext in zip(atts, exts))
    all_gifs = bool(exts) and all(ext == ".gif" for ext in exts)
    has_mc_text = bool(_MC_KEYWORDS_RE.search(content))

    if has_f2:
        tags.append("mc-f2-screenshot")
    if has_video:
        tags.append("video")
    if has_mc_text:
        tags.append("mc-caption")
    if nearby_events:
        tags.append("near-server-event")

    if ch in ("block-and-highlights", "screenshots", "highlights", "world-journal"):
        tags.append("curated-channel")
        return "highlight", tags
    if has_f2 or (has_mc_text and not all_gifs):
        return "highlight", tags
    if all_gifs:
        tags.append("gif")
        return "meme_gif", tags
    if has_video:
        return "video_clip", tags
    return "general_image", tags


def _link_or_copy(src: str, dst: str) -> None:
    if os.path.exists(dst):
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def organize_vault_folders(world_dir: str, vault_dir: str, data=None) -> dict:
    """Create cleanly organised human-browsable folders inside *vault_dir* using NTFS hardlinks
    (0 extra disk space on the same drive, copy fallback across drives) so every screenshot/clip
    is easy to browse in Explorer and drop straight into DaVinci Resolve or MCSM Montage."""
    doc = load_store(world_dir)
    ctx = _server_timeline_context(data)
    sv_events = ctx["events"]
    day_cov = ctx["day_coverage"]
    m_root = discord_dir(world_dir)

    counts = {
        "block_and_highlights": 0,
        "general_minecraft": 0,
        "gap_rescues": 0,
        "general_other_media": 0,
        "general_memes_gifs": 0,
        "missing_local": 0,
    }
    os.makedirs(vault_dir, exist_ok=True)
    # Mirror canonical messages.json & media/ so vault timeline.html works standalone too
    if os.path.isfile(store_path(world_dir)):
        shutil.copy2(store_path(world_dir), os.path.join(vault_dir, "messages.json"))
    vault_media = os.path.join(vault_dir, "media")
    os.makedirs(vault_media, exist_ok=True)

    for msg in (doc.get("messages") or []):
        ts = int(msg.get("ts_ms") or 0)
        day = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if ts else "undated"
        yr = day[:4] if day[:4].isdigit() else "undated"
        ch = str(msg.get("channel") or "general").lower().lstrip("#")
        nearby = [e for e in sv_events if abs(e["ts_ms"] - ts) <= 2 * 3600 * 1000][:3] if ts else []
        cat, _tags = classify_message(msg, nearby)
        gap_lbl = gap_folder_for_day(day)
        cov = day_cov.get(day)
        is_gap = bool(gap_lbl) or (cov is not None and bool(cov.get("gap")))

        for a in (msg.get("attachments") or []):
            rel = a.get("file")
            if not rel:
                counts["missing_local"] += 1
                continue
            src = os.path.join(m_root, rel.replace("/", os.sep))
            if not os.path.isfile(src):
                counts["missing_local"] += 1
                continue
            fname = os.path.basename(src)
            # 1. Flat vault media mirror (for vault timeline.html)
            _link_or_copy(src, os.path.join(vault_media, fname))

            # 2. Primary organised category folder
            if ch in ("block-and-highlights", "screenshots", "highlights", "world-journal"):
                sub = os.path.join("01 - Block & Highlights (Minecraft)", yr)
                counts["block_and_highlights"] += 1
            elif cat == "highlight":
                sub = os.path.join("02 - General - Minecraft Screenshots", yr)
                counts["general_minecraft"] += 1
            elif cat == "meme_gif":
                sub = os.path.join("05 - General - Memes & GIFs", yr)
                counts["general_memes_gifs"] += 1
            else:
                sub = os.path.join("04 - General - Other Images & Videos", yr)
                counts["general_other_media"] += 1
            _link_or_copy(src, os.path.join(vault_dir, sub, fname))

            # 3. Also surface non-meme screenshots/clips from missing-footage gaps in a dedicated folder!
            if is_gap and cat != "meme_gif":
                g_sub = os.path.join("03 - Missing-Footage Gap Rescues", gap_lbl or f"{day[:7]}_Gap")
                _link_or_copy(src, os.path.join(vault_dir, g_sub, fname))
                counts["gap_rescues"] += 1

    return counts

_DATE_PATTERNS = [
    # 2025-05-03_18.22.10 or 2025-05-03--18-22-10 or 2025-05-03 18-22-10
    re.compile(r"(20\d{2})[-_.](\d{2})[-_.](\d{2})[T _-]+(\d{2})[-_.:](\d{2})(?:[-_.:](\d{2}))?"),
    # Screenshot_20250503_182210 or 20250503_182210
    re.compile(r"(20\d{2})(\d{2})(\d{2})[-_T](\d{2})(\d{2})(\d{2})"),
    # 2025-05-03
    re.compile(r"(20\d{2})[-_.](\d{2})[-_.](\d{2})"),
]


def _safe_name(text: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(text or "")).strip(" .")
    return (cleaned[:max_len] or "item")


def resolve_world_dir(world_dir: str) -> str:
    """Resolve a merged library backup snapshot (``<world>/backups/<snapshot>``) up to ``<world>``."""
    p = os.path.abspath(world_dir)
    parent = os.path.dirname(p)
    grand = os.path.dirname(parent)
    if os.path.basename(parent).lower() == "backups" and os.path.isfile(os.path.join(grand, "mcsm-world.json")):
        return grand
    return p


def discord_dir(world_dir: str) -> str:
    return os.path.join(resolve_world_dir(world_dir), "discord")


def media_dir(world_dir: str) -> str:
    return os.path.join(discord_dir(world_dir), "media")


def store_path(world_dir: str) -> str:
    return os.path.join(discord_dir(world_dir), "messages.json")


def timeline_html_path(world_dir: str) -> str:
    return os.path.join(discord_dir(world_dir), "timeline.html")


def parse_timestamp_ms(value: Any) -> int | None:
    """Parse an ISO8601 timestamp string, epoch seconds, or epoch ms into UTC epoch milliseconds."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if v <= 0:
            return None
        return int(v * 1000) if v < 1e11 else int(v)
    s = str(value).strip()
    if not s:
        return None
    if s.isdigit():
        return parse_timestamp_ms(int(s))
    try:
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except ValueError:
        pass
    for pat in _DATE_PATTERNS:
        m = pat.search(s)
        if m:
            nums = [int(g) for g in m.groups() if g is not None]
            try:
                yr, mo, dy = nums[0], nums[1], nums[2]
                hr = nums[3] if len(nums) > 3 else 12
                mi = nums[4] if len(nums) > 4 else 0
                sc = nums[5] if len(nums) > 5 else 0
                dt = datetime(yr, mo, dy, hr, mi, sc, tzinfo=timezone.utc)
                return int(dt.timestamp() * 1000)
            except ValueError:
                continue
    return None


def _media_kind(name_or_url: str, content_type: str = "") -> str:
    ct = (content_type or "").lower()
    if ct.startswith("image/"):
        return "image"
    if ct.startswith("video/"):
        return "video"
    path = urllib.parse.urlparse(name_or_url).path if "://" in name_or_url else name_or_url
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    return "file"


def load_store(world_dir: str) -> dict:
    p = store_path(world_dir)
    if not os.path.isfile(p):
        return {"version": 1, "channels": [], "messages": []}
    try:
        with open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
        if isinstance(doc, dict) and isinstance(doc.get("messages"), list):
            return doc
    except (OSError, ValueError):
        pass
    return {"version": 1, "channels": [], "messages": []}


def save_store(world_dir: str, doc: dict) -> str:
    os.makedirs(discord_dir(world_dir), exist_ok=True)
    msgs = sorted(doc.get("messages") or [], key=lambda x: (int(x.get("ts_ms") or 0), str(x.get("id") or "")))
    channels = sorted({str(m.get("channel") or "discord") for m in msgs if m.get("channel")})
    out: dict[str, Any] = {"version": 1, "channels": channels, "messages": msgs}
    if doc.get("guild_id"):
        out["guild_id"] = str(doc["guild_id"])
    if isinstance(doc.get("channel_ids"), dict) and doc["channel_ids"]:
        out["channel_ids"] = {str(k): str(v) for k, v in doc["channel_ids"].items()}
    p = store_path(world_dir)
    part = p + ".part"
    with open(part, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    os.replace(part, p)
    return p


def summary(world_dir: str) -> dict:
    doc = load_store(world_dir)
    msgs = doc.get("messages") or []
    media_n = sum(len(m.get("attachments") or []) for m in msgs)
    img_n = sum(1 for m in msgs for a in (m.get("attachments") or []) if a.get("kind") == "image")
    vid_n = sum(1 for m in msgs for a in (m.get("attachments") or []) if a.get("kind") == "video")
    txt_n = sum(1 for m in msgs if not (m.get("attachments") or []))
    return {
        "messages": len(msgs),
        "text_only": txt_n,
        "attachments": media_n,
        "images": img_n,
        "videos": vid_n,
        "channels": list(doc.get("channels") or []),
    }


def _copy_or_download_media(world_dir: str, src_ref: str, *, base_dir: str = "",
                            msg_id: str = "", ts_ms: int = 0, idx: int = 0,
                            orig_name: str = "", download_remote: bool = True) -> tuple[str | None, str]:
    """Copy a local media file or download an https:// attachment into ``<world>/discord/media/``.
    Returns ``(rel_path_or_None, resolved_filename)``."""
    os.makedirs(media_dir(world_dir), exist_ok=True)
    name = orig_name or os.path.basename(urllib.parse.urlparse(src_ref).path) or f"attachment_{idx}.png"
    stem, ext = os.path.splitext(name)
    if not ext:
        ext = ".png"
    day = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if ts_ms else "undated"
    tag = _safe_name(msg_id or hashlib.sha1(f"{ts_ms}|{src_ref}".encode()).hexdigest()[:10], 24)
    dst_name = f"{day}_{tag}_{idx}_{_safe_name(stem, 48)}{ext.lower()}"
    dst_abs = os.path.join(media_dir(world_dir), dst_name)
    rel = f"media/{dst_name}"

    if os.path.isfile(dst_abs) and os.path.getsize(dst_abs) > 0:
        return rel, name

    # 1. Local path (absolute or relative to export JSON dir)
    cand = None
    if src_ref and not re.match(r"^https?://", src_ref, re.IGNORECASE):
        if os.path.isfile(src_ref):
            cand = src_ref
        elif base_dir:
            joined = os.path.join(base_dir, src_ref)
            if os.path.isfile(joined):
                cand = joined
            else:
                # DiscordChatExporter URL-encodes some local paths
                unq = os.path.join(base_dir, urllib.parse.unquote(src_ref))
                if os.path.isfile(unq):
                    cand = unq
    if cand:
        shutil.copy2(cand, dst_abs)
        return rel, name

    # 2. Remote URL download (saves offline copy before Discord CDN link expires!)
    if download_remote and src_ref and re.match(r"^https?://", src_ref, re.IGNORECASE):
        try:
            req = urllib.request.Request(
                src_ref,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36"},
            )
            part = dst_abs + ".part"
            with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as fh:
                shutil.copyfileobj(resp, fh)
            if os.path.getsize(part) > 0:
                os.replace(part, dst_abs)
                return rel, name
            os.remove(part)
        except Exception:
            try:
                if os.path.exists(dst_abs + ".part"):
                    os.remove(dst_abs + ".part")
            except OSError:
                pass
    return None, name


_AUTHOR_TS_RE = re.compile(r"\s*\d{1,2}/\d{1,2}/20\d{2},\s*\d{1,2}:\d{2}\s*(?:am|pm)\s*$", re.IGNORECASE)


def _clean_author(name: str) -> str:
    s = str(name or "").strip()
    if s.startswith("@") and len(s) > 1:
        s = s[1:].strip()
    s = re.sub(r"Click to see attachment.*$", "", s, flags=re.IGNORECASE).strip()
    s = _AUTHOR_TS_RE.sub("", s).strip()
    s = re.sub(r"(\([^)]+\))\s*MHH$", r"\1", s).strip()
    return s or "Unknown"


def _normalize_message(raw: dict, default_channel: str, world_dir: str, *,
                       base_dir: str = "", download_remote: bool = True) -> dict | None:
    ts_ms = (parse_timestamp_ms(raw.get("ts_ms"))
             or parse_timestamp_ms(raw.get("timestamp"))
             or parse_timestamp_ms(raw.get("date")))
    if ts_ms is None:
        return None
    iso = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()

    author_raw = raw.get("author")
    if isinstance(author_raw, dict):
        author = str(author_raw.get("nickname") or author_raw.get("name") or author_raw.get("username") or "Unknown")
    else:
        author = str(author_raw or "Unknown")
    author = _clean_author(author)

    channel = str(raw.get("channel") or default_channel or "discord").strip().lstrip("#") or "discord"
    content = str(raw.get("content") or raw.get("text") or "").strip()

    msg_id = str(raw.get("id") or "").strip()
    raw_atts = list(raw.get("attachments") or [])
    # Also pick up image embeds (e.g. posted direct image links)
    for emb in (raw.get("embeds") or []):
        if isinstance(emb, dict):
            img = emb.get("image") or emb.get("thumbnail")
            if isinstance(img, dict) and img.get("url"):
                raw_atts.append({"url": img["url"], "fileName": os.path.basename(urllib.parse.urlparse(img["url"]).path)})

    if not msg_id:
        att_sig = "|".join(str(a.get("fileName") or a.get("name") or a.get("file") or a.get("url") or "") for a in raw_atts if isinstance(a, dict))
        msg_id = hashlib.sha1(f"{ts_ms}|{channel}|{author}|{content[:80]}|{att_sig}".encode("utf-8", "replace")).hexdigest()[:16]

    attachments = []
    for idx, att in enumerate(raw_atts):
        if isinstance(att, str):
            att = {"url": att}
        if not isinstance(att, dict):
            continue
        src_ref = str(att.get("local_path") or att.get("file") or att.get("url") or "").strip()
        orig_name = str(att.get("fileName") or att.get("name") or "").strip()
        if not src_ref:
            continue
        rel, resolved_name = _copy_or_download_media(
            world_dir, src_ref, base_dir=base_dir, msg_id=msg_id, ts_ms=ts_ms,
            idx=idx, orig_name=orig_name, download_remote=download_remote,
        )
        kind = _media_kind(resolved_name or src_ref, str(att.get("content_type") or att.get("contentType") or ""))
        entry = {
            "name": resolved_name,
            "kind": kind,
        }
        if rel:
            entry["file"] = rel
        if re.match(r"^https?://", src_ref, re.IGNORECASE):
            entry["url"] = src_ref
        attachments.append(entry)

    # Skip completely empty system messages with no content and no attachments
    if not content and not attachments:
        return None

    out_msg: dict[str, Any] = {
        "id": msg_id,
        "timestamp": iso,
        "ts_ms": ts_ms,
        "author": author,
        "channel": channel,
        "content": content,
        "attachments": attachments,
    }
    ch_id = str(raw.get("channel_id") or "").strip()
    if ch_id and _SNOWFLAKE_RE.match(ch_id):
        out_msg["channel_id"] = ch_id

    reply_raw = raw.get("reply_to")
    if not reply_raw and isinstance(raw.get("referencedMessage"), dict):
        rm = raw["referencedMessage"]
        ra = rm.get("author")
        ra_name = (ra.get("nickname") or ra.get("name") or "") if isinstance(ra, dict) else str(ra or "")
        rc = str(rm.get("content") or "").strip()
        if ra_name or rc:
            reply_raw = f"{ra_name}: {rc}" if (ra_name and rc) else (ra_name or rc)
    if isinstance(reply_raw, dict):
        ra = str(reply_raw.get("author") or "").strip()
        rt = str(reply_raw.get("text") or reply_raw.get("content") or "").strip()
        reply_str = f"{ra}: {rt}" if (ra and rt) else (ra or rt)
    else:
        reply_str = str(reply_raw or "").strip()
    if reply_str:
        out_msg["reply_to"] = reply_str[:160]

    raw_rx = raw.get("reactions") or []
    reactions = []
    if isinstance(raw_rx, list):
        for rx in raw_rx:
            if not isinstance(rx, dict):
                continue
            em = rx.get("emoji")
            if isinstance(em, dict):
                em_str = str(em.get("name") or em.get("code") or "").strip()
            else:
                em_str = str(em or "").strip()
            try:
                cnt = int(rx.get("count") or 1)
            except (TypeError, ValueError):
                cnt = 1
            if em_str and cnt > 0:
                reactions.append({"emoji": em_str[:24], "count": cnt})
    if reactions:
        out_msg["reactions"] = reactions[:12]

    return out_msg


def merge_messages(world_dir: str, raw_messages: list[dict], *, channel: str = "discord",
                   base_dir: str = "", download_remote: bool = True,
                   vault_backup_dir: str | None = None,
                   guild_id: str = "", channel_id: str = "") -> dict:
    """Normalize, download/copy attachments locally, deduplicate, and save into ``<world>/discord/``."""
    doc = load_store(world_dir)
    if guild_id and _SNOWFLAKE_RE.match(str(guild_id).strip()):
        doc["guild_id"] = str(guild_id).strip()
    if channel_id and _SNOWFLAKE_RE.match(str(channel_id).strip()):
        cids = dict(doc.get("channel_ids") or {})
        cids[str(channel or "discord").strip().lstrip("#").lower()] = str(channel_id).strip()
        doc["channel_ids"] = cids

    by_id: dict[str, dict] = {str(m["id"]): m for m in (doc.get("messages") or []) if m.get("id")}
    added = 0
    updated = 0
    downloaded = 0

    for raw in raw_messages:
        if not isinstance(raw, dict):
            continue
        norm = _normalize_message(raw, channel, world_dir, base_dir=base_dir, download_remote=download_remote)
        if norm is None:
            continue
        mid = norm["id"]
        if mid in by_id:
            old = by_id[mid]
            changed = False
            old_atts = list(old.get("attachments") or [])
            new_atts = list(norm.get("attachments") or [])
            old_local = sum(1 for a in old_atts if a.get("file"))
            new_local = sum(1 for a in new_atts if a.get("file"))
            merged = dict(old)
            # Never lose already-downloaded local media when merging text-only or URL-only records
            if new_atts and (new_local > old_local or (new_local == old_local and len(new_atts) > len(old_atts))):
                merged["attachments"] = new_atts
                changed = True
            # Upgrade text content when the new record carries fuller/non-empty text
            new_c = str(norm.get("content") or "").strip()
            old_c = str(old.get("content") or "").strip()
            if new_c and (not old_c or len(new_c) > len(old_c)):
                merged["content"] = new_c
                changed = True
            if (not old.get("author") or old.get("author") == "Unknown") and norm.get("author") and norm.get("author") != "Unknown":
                merged["author"] = norm["author"]
                changed = True
            if norm.get("reply_to") and not old.get("reply_to"):
                merged["reply_to"] = norm["reply_to"]
                changed = True
            if norm.get("reactions") and norm.get("reactions") != old.get("reactions"):
                merged["reactions"] = norm["reactions"]
                changed = True
            if norm.get("channel_id") and not old.get("channel_id"):
                merged["channel_id"] = norm["channel_id"]
                changed = True
            if changed:
                by_id[mid] = merged
                updated += 1
        else:
            by_id[mid] = norm
            added += 1
        downloaded += sum(1 for a in norm["attachments"] if a.get("file"))

    doc["messages"] = list(by_id.values())
    saved_path = save_store(world_dir, doc)

    # Optionally mirror into Originals Vault (e.g. F:\Game Backup\Minecraft Divers\05 - Discord Screenshots & Timeline\)
    if vault_backup_dir:
        try:
            os.makedirs(vault_backup_dir, exist_ok=True)
            shutil.copy2(saved_path, os.path.join(vault_backup_dir, "messages.json"))
            dst_media = os.path.join(vault_backup_dir, "media")
            os.makedirs(dst_media, exist_ok=True)
            src_media = media_dir(world_dir)
            if os.path.isdir(src_media):
                for fn in os.listdir(src_media):
                    sp = os.path.join(src_media, fn)
                    dp = os.path.join(dst_media, fn)
                    if os.path.isfile(sp) and not os.path.exists(dp):
                        shutil.copy2(sp, dp)
        except OSError:
            pass

    return {
        "added": added,
        "updated": updated,
        "total": len(by_id),
        "media_saved": downloaded,
        "store": saved_path,
    }


def import_discord_json(world_dir: str, json_path: str, *, download_remote: bool = True,
                        vault_backup_dir: str | None = None) -> dict:
    """Import a DiscordChatExporter JSON or MCSM browser-captured JSON file."""
    with open(json_path, encoding="utf-8-sig") as fh:
        payload = json.load(fh)
    base_dir = os.path.dirname(os.path.abspath(json_path))
    channel = "discord"
    guild_id = ""
    channel_id = ""
    raw_msgs: list[dict] = []
    if isinstance(payload, list):
        raw_msgs = payload
    elif isinstance(payload, dict):
        g = payload.get("guild")
        if isinstance(g, dict):
            guild_id = str(g.get("id") or "").strip()
        elif payload.get("guild_id"):
            guild_id = str(payload.get("guild_id") or "").strip()
        ch = payload.get("channel")
        if isinstance(ch, dict):
            channel = str(ch.get("name") or "discord")
            channel_id = str(ch.get("id") or "").strip()
        elif isinstance(ch, str) and ch.strip():
            channel = ch.strip()
        if not channel_id and payload.get("channel_id"):
            channel_id = str(payload.get("channel_id") or "").strip()
        raw_msgs = list(payload.get("messages") or [])
    else:
        raise ValueError("Unsupported Discord JSON structure")
    return merge_messages(
        world_dir, raw_msgs, channel=channel, base_dir=base_dir,
        download_remote=download_remote, vault_backup_dir=vault_backup_dir,
        guild_id=guild_id, channel_id=channel_id,
    )


def import_screenshot_folder(world_dir: str, folder: str, *, channel: str = "screenshots",
                             author: str = "Discord", vault_backup_dir: str | None = None) -> dict:
    """Import any folder containing Discord JSON exports and/or dated screenshot images/videos."""
    json_files = []
    media_files = []
    for root, _dirs, files in os.walk(folder):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            low = fn.lower()
            if low.endswith(".json") and low != "timeline.json":
                json_files.append(full)
            elif os.path.splitext(low)[1] in MEDIA_EXTS:
                media_files.append(full)

    # If the folder has Discord JSON exports, import those first (they carry exact captions & timestamps!)
    if json_files:
        tot_added, tot_updated, tot_media = 0, 0, 0
        last_res: dict = {"added": 0, "updated": 0, "total": 0, "media_saved": 0, "store": store_path(world_dir)}
        for jp in json_files:
            try:
                res = import_discord_json(world_dir, jp, download_remote=True, vault_backup_dir=vault_backup_dir)
                tot_added += res["added"]
                tot_updated += res["updated"]
                tot_media += res["media_saved"]
                last_res = res
            except (OSError, ValueError):
                continue
        last_res["added"] = tot_added
        last_res["updated"] = tot_updated
        last_res["media_saved"] = tot_media
        return last_res

    raw_msgs = []
    for fp in media_files:
        fn = os.path.basename(fp)
        ts_ms = parse_timestamp_ms(fn)
        if ts_ms is None:
            try:
                ts_ms = int(os.path.getmtime(fp) * 1000)
            except OSError:
                continue
        rel_sub = os.path.relpath(os.path.dirname(fp), folder)
        ch = channel if rel_sub in (".", "") else os.path.basename(os.path.dirname(fp))
        raw_msgs.append({
            "ts_ms": ts_ms,
            "author": author,
            "channel": ch,
            "content": "",
            "attachments": [{"local_path": fp, "fileName": fn}],
        })
    return merge_messages(
        world_dir, raw_msgs, channel=channel, base_dir=folder,
        download_remote=False, vault_backup_dir=vault_backup_dir,
    )


_SNOWFLAKE_RE = re.compile(r"^\d{15,22}$")
_ATT_CHAN_RE = re.compile(r"/attachments/(\d{15,22})/")


def _fmt_hms_ms(ms: int) -> str:
    sec = max(0, int(ms) // 1000)
    return f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def _server_timeline_context(data) -> dict:
    """Extract server moments/events, playable recordings & per-day recording coverage."""
    if data is None:
        return {"events": [], "day_coverage": {}, "day_recordings": {}, "all_recordings": [], "world_name": "Main_world"}

    from . import cli, moments as mo
    world_name = (data.world or {}).get("level_name") or os.path.basename(os.path.abspath(data.root)) or "Main_world"

    # Per-day playable recording coverage AND playable recording index for direct 1-click launch
    day_cov: dict[str, dict] = {}
    day_recs: dict[str, list[dict]] = {}
    all_recs: list[dict] = []
    for r in (data.replays or []):
        if r.start is None:
            continue
        day = r.start.astimezone(timezone.utc).strftime("%Y-%m-%d")
        slot = day_cov.setdefault(day, {"flashback": 0, "replaymod": 0, "broken": 0, "mc": set()})
        if r.mc_version:
            slot["mc"].add(r.mc_version)
        if r.unfinished or (r.raw_meta or {}).get("duration_note"):
            slot["broken"] += 1
            continue
        if r.format == "replaymod":
            slot["replaymod"] += 1
        elif r.format == "flashback":
            slot["flashback"] += 1
        else:
            continue
        start_ms = int(r.start.timestamp() * 1000)
        dur_ms = int(r.duration_ms or 0)
        end_ms = int(r.end.timestamp() * 1000) if r.end else (start_ms + dur_ms)
        try:
            abs_p = cli._replay_file(data, r)
        except Exception:
            abs_p = r.path
        rec_info = {
            "path": r.path,
            "abs_path": abs_p,
            "player": r.recorded_player or "",
            "format": r.format,
            "mc": r.mc_version or "",
            "start_ms": start_ms,
            "end_ms": end_ms,
            "dur_s": max(1, (end_ms - start_ms) // 1000),
            "day": day,
        }
        all_recs.append(rec_info)
        day_recs.setdefault(day, []).append(rec_info)

    all_recs.sort(key=lambda x: x["start_ms"])
    for d in day_recs:
        # Put full/main recordings (>= 60s, longest first) ahead of tiny <1 min reconnect blips
        day_recs[d].sort(key=lambda x: (0 if x["dur_s"] >= 60 else 1, -x["dur_s"], x["start_ms"]))

    # Also use Find Moments so the timeline shows meaningful grouped moments (deaths, advancements, first joins, etc.)
    try:
        moms = mo.find_moments(data)
    except Exception:
        moms = []

    sv_events = []
    for m0 in moms:
        recs = m0.get("recordings") or []
        fmts = sorted({r.get("format") for r in recs if r.get("format")})
        best_r = recs[0] if recs else None
        sv_events.append({
            "id": str(m0.get("id") or ""),
            "ts_ms": int(m0["start"]),
            "end_ms": int(m0.get("end") or m0["start"]),
            "day": datetime.fromtimestamp(m0["start"] / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
            "title": str(m0.get("title") or ""),
            "score": float(m0.get("score") or 0),
            "players": list(m0.get("players") or []),
            "kinds": dict(m0.get("kinds") or {}),
            "mc": str(m0.get("mc") or ""),
            "rec_count": len(recs),
            "rec_formats": fmts,
            "rec_path": best_r.get("path", "") if best_r else "",
            "rec_player": best_r.get("player", "") if best_r else "",
            "rec_format": best_r.get("format", "") if best_r else "",
        })
    sv_events.sort(key=lambda x: x["ts_ms"])

    day_cov_json = {
        d: {
            "flashback": v["flashback"],
            "replaymod": v["replaymod"],
            "broken": v["broken"],
            "mc": sorted(v["mc"]),
            "gap": (v["flashback"] == 0 and v["replaymod"] == 0),
        }
        for d, v in day_cov.items()
    }
    return {
        "events": sv_events,
        "day_coverage": day_cov_json,
        "day_recordings": day_recs,
        "all_recordings": all_recs,
        "world_name": world_name,
    }


def _find_best_recording_for_ts(ts_ms: int, day: str, all_recs: list[dict], day_recs: dict[str, list[dict]]) -> dict | None:
    """Find the best playable recording covering *ts_ms* (exact overlap first, else closest within ±3h on same day)."""
    if not ts_ms:
        return None
    # Check recordings on the same day + previous day (for sessions crossing midnight) in O(k)
    cand_pool = list(day_recs.get(day) or [])
    if ts_ms >= 86_400_000:
        prev_day = datetime.fromtimestamp((ts_ms - 86_400_000) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
        if prev_day != day and prev_day in day_recs:
            cand_pool.extend(day_recs[prev_day])
    # 1. Exact overlap (recording was active when Discord screenshot/message was posted!)
    hits = [r for r in cand_pool if r["start_ms"] - 60_000 <= ts_ms <= r["end_ms"] + 60_000]
    if hits:
        # Prefer Flashback if both exist, else longest/closest
        hits.sort(key=lambda r: (0 if r["format"] == "flashback" else 1, -r["dur_s"]))
        r = hits[0]
        off = max(0, min(r["end_ms"] - r["start_ms"], ts_ms - r["start_ms"]))
        return {
            "path": r["path"], "abs_path": r["abs_path"], "player": r["player"],
            "format": r["format"], "mc": r["mc"], "exact": True,
            "offset_ms": off, "offset_hms": _fmt_hms_ms(off), "ts_ms": ts_ms,
        }
    # 2. Same-day recording within ±3 hours (e.g. player posted screenshot right after logging off!)
    cands = day_recs.get(day) or []
    if cands:
        def dist(r):
            if ts_ms < r["start_ms"]:
                return r["start_ms"] - ts_ms
            if ts_ms > r["end_ms"]:
                return ts_ms - r["end_ms"]
            return 0
        best = min(cands, key=dist)
        if dist(best) <= 3 * 3600 * 1000:
            off = max(0, min(best["end_ms"] - best["start_ms"], ts_ms - best["start_ms"]))
            return {
                "path": best["path"], "abs_path": best["abs_path"], "player": best["player"],
                "format": best["format"], "mc": best["mc"], "exact": False,
                "offset_ms": off, "offset_hms": _fmt_hms_ms(off), "ts_ms": max(best["start_ms"], min(best["end_ms"], ts_ms)),
            }
    return None


def _discord_jump_urls(msg: dict, guild_id: str, channel_ids: dict[str, str]) -> tuple[str, str]:
    """Return ``(web_url, desktop_app_url)`` jumping directly to *msg* in Discord, or ``("", "")``."""
    mid = str(msg.get("id") or "").strip()
    if not guild_id or not _SNOWFLAKE_RE.match(mid):
        return "", ""
    ch_name = str(msg.get("channel") or "").strip().lstrip("#").lower()
    cid = str(msg.get("channel_id") or channel_ids.get(ch_name) or "").strip()
    if not cid:
        # Infer channel snowflake from any Discord attachment URL on this message
        for a in (msg.get("attachments") or []):
            u = str(a.get("url") or "")
            m = _ATT_CHAN_RE.search(u)
            if m:
                cid = m.group(1)
                break
    if not cid:
        return "", ""
    return (
        f"https://discord.com/channels/{guild_id}/{cid}/{mid}",
        f"discord://-/channels/{guild_id}/{cid}/{mid}",
    )


def build_timeline_html(world_dir: str, data=None, *, out_path: str | None = None,
                        vault_backup_dir: str | None = None,
                        live_token: str | None = None) -> str:
    """Build the interactive offline-ready (and live-server-capable) Discord + Minecraft Server Timeline HTML page."""
    doc = load_store(world_dir)
    ctx = _server_timeline_context(data)
    msgs = list(doc.get("messages") or [])
    guild_id = str(doc.get("guild_id") or "")
    channel_ids = {str(k).lower(): str(v) for k, v in (doc.get("channel_ids") or {}).items()}

    sv_events = ctx["events"]
    sv_ts = [e["ts_ms"] for e in sv_events]
    day_cov = ctx["day_coverage"]
    day_recs = ctx["day_recordings"]
    all_recs = ctx["all_recordings"]

    enriched_msgs = []
    for msg in msgs:
        ts = int(msg.get("ts_ms") or 0)
        day = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if ts else "unknown"
        cov = day_cov.get(day) or {"flashback": 0, "replaymod": 0, "broken": 0, "mc": [], "gap": True}
        lo = bisect.bisect_left(sv_ts, ts - 2 * 3600 * 1000)
        hi = bisect.bisect_right(sv_ts, ts + 2 * 3600 * 1000)
        nearby = [
            {
                "title": e["title"], "ts_ms": e["ts_ms"], "end_ms": e["end_ms"],
                "rec_count": e["rec_count"], "score": e["score"],
                "rec_path": e["rec_path"], "rec_player": e["rec_player"], "rec_format": e["rec_format"],
            }
            for e in sv_events[lo:hi][:6]
        ]
        cat, tags = classify_message(msg, nearby)
        gap_lbl = gap_folder_for_day(day)
        is_gap = bool(gap_lbl) or bool(cov.get("gap"))
        best_rec = _find_best_recording_for_ts(ts, day, all_recs, day_recs)
        d_web, d_app = _discord_jump_urls(msg, guild_id, channel_ids)
        enriched_msgs.append({
            **msg,
            "day": day,
            "category": cat,
            "category_label": CATEGORY_LABELS.get(cat, cat),
            "tags": tags,
            "is_gap": is_gap,
            "gap_label": gap_lbl or "",
            "day_cov": cov,
            "has_rec": (not cov.get("gap")),
            "best_rec": best_rec,
            "discord_web": d_web,
            "discord_app": d_app,
            "nearby": nearby,
        })

    # Trim day_recordings to compact per-day list (main sessions >= 60s first, up to 15 per day)
    day_recs_compact = {
        d: [
            {
                "path": r["path"], "abs_path": r["abs_path"], "player": r["player"],
                "format": r["format"], "mc": r["mc"], "start_ms": r["start_ms"],
                "end_ms": r["end_ms"], "dur_s": r["dur_s"],
            }
            for r in lst[:15]
        ]
        for d, lst in day_recs.items()
    }

    try:
        from . import credits_montage as cm_mod
        saved_picks = cm_mod.load_picks(world_dir, world_name=ctx["world_name"]).get("items") or []
    except Exception:
        saved_picks = []

    payload = {
        "world_name": ctx["world_name"],
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "live": bool(live_token),
        "live_token": live_token or "",
        "messages": enriched_msgs,
        "server_events": sv_events,
        "day_coverage": day_cov,
        "day_recordings": day_recs_compact,
        "credits_picks": saved_picks,
    }
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    page = _TIMELINE_HTML_TEMPLATE.replace("__MCSM_WORLD__", html.escape(ctx["world_name"]))
    page = page.replace("__MCSM_DATA_JSON__", payload_json)

    target = out_path or timeline_html_path(world_dir)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    part = target + ".part"
    with open(part, "w", encoding="utf-8") as fh:
        fh.write(page)
    os.replace(part, target)

    if vault_backup_dir and not live_token:
        try:
            os.makedirs(vault_backup_dir, exist_ok=True)
            shutil.copy2(target, os.path.join(vault_backup_dir, "timeline.html"))
        except OSError:
            pass
    return target


def _reveal_in_explorer(path: str) -> None:
    p = os.path.abspath(path)
    if sys.platform == "win32":
        if os.path.isfile(p):
            subprocess.Popen(["explorer", "/select,", p])
        elif os.path.isdir(p):
            os.startfile(p)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", p])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(p) if os.path.isfile(p) else p])


class DiscordTimelineServer:
    """Tiny localhost HTTP server serving the Discord Timeline with smooth byte-range video
    streaming and 1-click ``Open in Flashback / ReplayMod`` + ``Reveal in Explorer`` endpoints."""

    def __init__(self, world_dir: str, data=None, *, vault_backup_dir: str | None = None,
                 on_open_credits: Callable[[], None] | None = None):
        self.world_dir = resolve_world_dir(world_dir)
        self.data = data
        self.vault_backup_dir = vault_backup_dir
        self.on_open_credits = on_open_credits
        self.token = secrets.token_hex(16)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.url: str = ""
        self._live_html: str = ""

    def rebuild(self, data=None) -> None:
        if data is not None:
            self.data = data
        # Save clean offline timeline.html (for double-click in Explorer) AND live-token HTML in memory
        offline_path = build_timeline_html(self.world_dir, self.data, vault_backup_dir=self.vault_backup_dir, live_token=None)
        live_tmp = os.path.join(discord_dir(self.world_dir), ".timeline.live.html")
        build_timeline_html(self.world_dir, self.data, out_path=live_tmp, live_token=self.token)
        with open(live_tmp, encoding="utf-8") as fh:
            self._live_html = fh.read()
        try:
            os.remove(live_tmp)
        except OSError:
            pass
        _ = offline_path

    def _serve_live_html(self) -> bytes:
        """Return live HTML with the freshest saved picks always injected so browser F5 never loses progress."""
        html_txt = self._live_html
        try:
            from . import credits_montage as cm_mod
            fresh_picks = cm_mod.load_picks(self.world_dir).get("items") or []
            marker = '"credits_picks": '
            idx = html_txt.rfind(marker)
            if idx != -1:
                arr_start = idx + len(marker)
                # Find matching end of JSON array before "};"
                end_obj = html_txt.find("};\nconst state =", arr_start)
                if end_obj != -1:
                    fresh_json = json.dumps(fresh_picks, ensure_ascii=False).replace("</", "<\\/")
                    html_txt = html_txt[:arr_start] + fresh_json + html_txt[end_obj:]
        except Exception:
            pass
        return html_txt.encode("utf-8")

    def start(self) -> str:
        if self._httpd is not None:
            self.rebuild(self.data)
            return self.url
        self.rebuild(self.data)
        srv = self
        root_dir = discord_dir(self.world_dir)

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def _send_json(self, code: int, obj: dict):
                raw = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                p = urllib.parse.unquote(parsed.path)
                if p in ("/", "/timeline.html"):
                    raw = srv._serve_live_html()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                if p == "/api/credits-picks":
                    from . import credits_montage as cm_mod
                    doc = cm_mod.load_picks(srv.world_dir)
                    self._send_json(200, {"ok": True, "items": doc.get("items") or [], "settings": doc.get("settings") or {}})
                    return
                if p.startswith("/media/"):
                    rel = p[len("/media/"):]
                    full = os.path.abspath(os.path.join(root_dir, "media", rel))
                    base = os.path.abspath(os.path.join(root_dir, "media"))
                    if not full.startswith(base + os.sep) or not os.path.isfile(full):
                        self.send_error(404)
                        return
                    size = os.path.getsize(full)
                    ext_low = os.path.splitext(full)[1].lower()
                    if ext_low in (".mp4", ".mov", ".m4v"):
                        ctype = "video/mp4"
                    elif ext_low == ".webm":
                        ctype = "video/webm"
                    else:
                        ctype, _ = mimetypes.guess_type(full)
                        ctype = ctype or "application/octet-stream"
                    rng = self.headers.get("Range")
                    if rng and rng.startswith("bytes="):
                        try:
                            part = rng.split("=", 1)[1].split(",")[0]
                            s_a, s_b = part.split("-", 1)
                            start = int(s_a) if s_a else 0
                            end = int(s_b) if s_b else size - 1
                            end = min(end, size - 1)
                            if start > end or start < 0:
                                self.send_error(416)
                                return
                            length = end - start + 1
                            self.send_response(206)
                            self.send_header("Content-Type", ctype)
                            self.send_header("Accept-Ranges", "bytes")
                            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                            self.send_header("Content-Length", str(length))
                            self.end_headers()
                            with open(full, "rb") as fh:
                                fh.seek(start)
                                rem = length
                                while rem > 0:
                                    chunk = fh.read(min(262144, rem))
                                    if not chunk:
                                        break
                                    self.wfile.write(chunk)
                                    rem -= len(chunk)
                            return
                        except Exception:
                            pass
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(size))
                    self.end_headers()
                    with open(full, "rb") as fh:
                        shutil.copyfileobj(fh, self.wfile, 262144)
                    return
                self.send_error(404)

            def do_POST(self):
                if self.headers.get("X-MCSM-Token") != srv.token:
                    self._send_json(403, {"ok": False, "error": "Invalid session token"})
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                if self.path == "/api/credits-picks":
                    from . import credits_montage as cm_mod
                    items = list(body.get("items") or [])
                    cm_mod.save_picks(srv.world_dir, items)
                    self._send_json(200, {"ok": True, "count": len(items), "message": f"Saved {len(items)} Discord Timeline Picker item(s)."})
                    return

                if self.path == "/api/open-credits-studio":
                    from . import credits_montage as cm_mod
                    if isinstance(body.get("items"), list):
                        cm_mod.save_picks(srv.world_dir, list(body.get("items") or []))
                    if srv.on_open_credits is not None:
                        try:
                            srv.on_open_credits()
                            self._send_json(200, {"ok": True, "message": "Opened Discord Timeline Picker & End Credits Studio in MCSM!"})
                        except Exception as exc:
                            self._send_json(500, {"ok": False, "error": str(exc)})
                    else:
                        self._send_json(200, {"ok": True, "message": "Picks saved! Open MCSM -> Extra / Niche -> Discord Timeline Picker & Credits to customize & render."})
                    return

                if self.path == "/api/reveal-recording":
                    abs_p = str(body.get("abs_path") or "")
                    if not abs_p or not os.path.exists(abs_p):
                        self._send_json(404, {"ok": False, "error": "Recording file not found on disk."})
                        return
                    _reveal_in_explorer(abs_p)
                    self._send_json(200, {"ok": True, "message": f"Opened folder for {os.path.basename(abs_p)}"})
                    return

                if self.path == "/api/open-media":
                    rel = str(body.get("file") or "")
                    if not rel.startswith("media/"):
                        self._send_json(400, {"ok": False, "error": "Invalid media path"})
                        return
                    full = os.path.abspath(os.path.join(root_dir, rel.replace("/", os.sep)))
                    base = os.path.abspath(os.path.join(root_dir, "media"))
                    if not full.startswith(base + os.sep) or not os.path.isfile(full):
                        self._send_json(404, {"ok": False, "error": "Media file not found"})
                        return
                    if sys.platform == "win32":
                        os.startfile(full)
                    else:
                        _reveal_in_explorer(full)
                    self._send_json(200, {"ok": True, "message": f"Opened {os.path.basename(full)}"})
                    return

                if self.path == "/api/stage-day-recordings":
                    if srv.data is None:
                        self._send_json(400, {"ok": False, "error": "Load your world in MCSM first."})
                        return
                    from . import moments as mo
                    recs_in = list(body.get("recs") or [])[:12]
                    day_lbl = str(body.get("day") or "Day")
                    if not recs_in:
                        self._send_json(400, {"ok": False, "error": "No recordings specified."})
                        return
                    staged = 0
                    last_res = None
                    errs = []
                    for i_r, r_item in enumerate(recs_in):
                        ts_ms = int(r_item.get("ts_ms") or 0)
                        end_ms = int(r_item.get("end_ms") or (ts_ms + 60_000))
                        player = str(r_item.get("player") or "")
                        title = f"{day_lbl} {player or 'POV'} #{i_r + 1}"
                        syn = {"start": ts_ms, "end": max(end_ms, ts_ms + 15_000), "title": title,
                               "players": [player] if player else [], "events": []}
                        try:
                            # Launch Minecraft only once (on the last staged recording) so you don't reopen it!
                            last_res = mo.watch_moment_in_flashback(
                                srv.data, syn, player=player, launch=(i_r == len(recs_in) - 1), say=lambda _m: None
                            )
                            staged += 1
                        except Exception as exc:
                            errs.append(str(exc))
                    if staged == 0:
                        self._send_json(500, {"ok": False, "error": "; ".join(errs[:2]) or "Failed to stage recordings."})
                    else:
                        inst = (last_res or {}).get("instance") or "Minecraft"
                        self._send_json(200, {"ok": True, "message": f"Staged {staged} main recording(s) for {day_lbl} into {inst} & launched once!"})
                    return

                if self.path == "/api/open-recording":
                    if srv.data is None:
                        self._send_json(400, {"ok": False, "error": "Load your world in MCSM first so recordings can be opened."})
                        return
                    from . import moments as mo
                    ts_ms = int(body.get("ts_ms") or 0)
                    end_ms = int(body.get("end_ms") or (ts_ms + 30_000))
                    player = str(body.get("player") or "")
                    title = str(body.get("title") or "Discord Moment")[:60]
                    syn_moment = {
                        "start": ts_ms,
                        "end": max(end_ms, ts_ms + 15_000),
                        "title": title,
                        "players": [player] if player else [],
                        "events": [],
                    }
                    try:
                        res = mo.watch_moment_in_flashback(srv.data, syn_moment, player=player, launch=True, say=lambda _m: None)
                        if res.get("format") == "replaymod":
                            msg = (f"Ready in {res.get('instance') or 'ReplayMod'} (MC {res.get('minecraft')}): "
                                   f"open '{res['name']}' -> jump to {res.get('offset_hms', '00:00:00')}! "
                                   f"({res.get('started') or ''})")
                        elif res.get("converted_from_mcpr"):
                            extra = " (trimmed after moment)" if res.get("trimmed") else ""
                            msg = (f"Converted .mcpr → {res.get('instance') or 'Flashback'} (MC {res.get('minecraft')}){extra}: "
                                   f"'{res['name']}' ({res.get('started') or ''})")
                        else:
                            msg = (f"Ready in {res.get('instance') or 'Flashback'} (MC {res.get('minecraft')}): "
                                   f"'{res['name']}' ({res.get('started') or ''})")
                        self._send_json(200, {"ok": True, "message": msg, "result": res})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                self._send_json(404, {"ok": False, "error": "Unknown endpoint"})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = self._httpd.server_address[1]
        self.url = f"http://127.0.0.1:{port}/timeline.html"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
            self._thread = None


_TIMELINE_HTML_TEMPLATE = r"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>__MCSM_WORLD__ — Discord &amp; Server Timeline</title>
<style>
  :root {
    --bg: #0f1219; --card: #171c26; --card2: #1e2533; --border: #2a3346;
    --text: #e6edf7; --muted: #93a1b8; --accent: #5865f2; --accent2: #3fb950;
    --warn: #f0ad4e; --purple: #a371f7; --danger: #f85149;
  }
  [data-theme="light"] {
    --bg: #f3f5f9; --card: #ffffff; --card2: #f8fafc; --border: #d7dfeb;
    --text: #18202c; --muted: #5b687c; --accent: #4752c4; --accent2: #1f883d;
    --warn: #b86e00; --purple: #6f42c1; --danger: #cf222e;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }
  header {
    position: sticky; top: 0; z-index: 30; background: var(--card); border-bottom: 1px solid var(--border);
    padding: 12px 18px; display: flex; flex-direction: column; gap: 10px;
  }
  .top-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; justify-content: space-between; }
  h1 { margin: 0; font-size: 18px; display: flex; align-items: center; gap: 8px; }
  .pill-stats { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; }
  .stat { background: var(--card2); border: 1px solid var(--border); padding: 4px 10px; border-radius: 999px; color: var(--muted); }
  .stat b { color: var(--text); }
  .stat.gap b { color: var(--warn); }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  select, input[type="search"], button {
    background: var(--card2); color: var(--text); border: 1px solid var(--border);
    border-radius: 7px; padding: 6px 10px; font-size: 13px;
  }
  input[type="search"] { min-width: 220px; flex: 1; max-width: 340px; }
  button { cursor: pointer; }
  button.active { background: var(--accent); border-color: var(--accent); color: #fff; }
  button:hover { filter: brightness(1.08); }
  .minimap {
    display: flex; gap: 4px; overflow-x: auto; padding-bottom: 2px;
  }
  .mm-pill {
    font-size: 11px; padding: 3px 8px; border-radius: 6px; border: 1px solid var(--border);
    background: var(--card2); color: var(--muted); cursor: pointer; white-space: nowrap;
  }
  .mm-pill:hover { border-color: var(--accent); color: var(--text); }
  .mm-pill.has-gap { border-color: var(--warn); }
  .mm-pill.yr-pill {
    font-weight: 800; background: rgba(88,101,242,.22); border-color: rgba(88,101,242,.65);
    color: var(--text); letter-spacing: .04em;
  }
  .year-divider {
    display: flex; align-items: center; gap: 14px; margin: 28px 0 18px; padding: 12px 18px;
    background: linear-gradient(90deg, rgba(88,101,242,.18), rgba(63,185,80,.08) 55%, rgba(23,28,38,.9));
    border: 1px solid rgba(88,101,242,.45); border-left: 5px solid var(--accent); border-radius: 12px;
  }
  .year-divider .yd-yr {
    font-size: 26px; font-weight: 800; letter-spacing: .08em; color: var(--text); line-height: 1;
  }
  .year-divider .yd-meta { font-size: 12.5px; color: var(--muted); flex: 1; }
  .year-divider .yd-meta b { color: var(--text); }
  .year-divider .yd-btn {
    font-size: 12px; font-weight: 600; padding: 5px 11px; border-radius: 7px;
    background: rgba(88,101,242,.22); border: 1px solid rgba(88,101,242,.6); color: var(--text); cursor: pointer;
  }
  .year-divider .yd-btn:hover { background: var(--accent); color: #fff; }
  .year-divider .yd-btn.added { background: rgba(63,185,80,.22); border-color: rgba(63,185,80,.65); color: var(--accent2); }
  main { max-width: 1280px; margin: 18px auto 64px; padding: 0 18px; }
  .empty {
    text-align: center; padding: 56px 24px; background: var(--card); border: 1px dashed var(--border);
    border-radius: 14px; color: var(--muted);
  }
  .day-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 14px;
    margin-bottom: 18px; overflow: hidden;
  }
  .day-hdr {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
    padding: 10px 16px; background: var(--card2); border-bottom: 1px solid var(--border);
  }
  .day-title { font-weight: 700; font-size: 15px; }
  .badges { display: flex; flex-wrap: wrap; gap: 6px; font-size: 11px; }
  .badge { padding: 2px 8px; border-radius: 999px; font-weight: 600; border: 1px solid transparent; }
  .badge.fb { background: rgba(63,185,80,.15); color: var(--accent2); border-color: rgba(63,185,80,.35); }
  .badge.rm { background: rgba(163,113,247,.15); color: var(--purple); border-color: rgba(163,113,247,.35); }
  .badge.gap { background: rgba(240,173,78,.16); color: var(--warn); border-color: rgba(240,173,78,.45); }
  .badge.mc { background: var(--card); color: var(--muted); border-color: var(--border); }
  .day-body { display: grid; grid-template-columns: minmax(0, 1.85fr) minmax(260px, 1fr); gap: 14px; padding: 14px 16px; }
  .day-body.single { grid-template-columns: 1fr; }
  @media (max-width: 860px) { .day-body { grid-template-columns: 1fr; } }
  .msg-list { display: flex; flex-direction: column; gap: 10px; }
  .msg {
    background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
  }
  .msg.text-msg {
    padding: 7px 11px; border-left: 3px solid rgba(88,101,242,.5); border-radius: 8px;
  }
  .msg.text-msg.has-live-rec {
    border-left-color: rgba(63,185,80,.75);
  }
  .msg-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; margin-bottom: 6px; }
  .msg.text-msg .msg-meta { margin-bottom: 3px; }
  .msg-meta-right { margin-left: auto; display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
  .author { font-weight: 700; color: var(--text); }
  .chan { color: var(--accent); font-weight: 600; }
  .time { color: var(--muted); }
  .reply-bar {
    font-size: 11.5px; color: var(--muted); border-left: 2px solid var(--accent);
    padding: 2px 8px; margin-bottom: 4px; background: rgba(88,101,242,.07); border-radius: 4px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .msg-text { font-size: 14px; line-height: 1.45; white-space: pre-wrap; word-break: break-word; margin-bottom: 8px; }
  .msg.text-msg .msg-text { margin-bottom: 2px; font-size: 13.5px; }
  .rx-row { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
  .rx-pill {
    font-size: 11px; padding: 1px 6px; border-radius: 999px;
    background: var(--card); border: 1px solid var(--border); color: var(--muted);
  }
  .day-expand-wrap { text-align: center; padding: 6px 0 2px; }
  .day-expand-btn { font-size: 12px; padding: 5px 14px; background: var(--card); border-color: var(--accent); color: var(--text); }
  .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px; }
  .thumb {
    position: relative; border-radius: 8px; overflow: hidden; border: 1px solid var(--border);
    background: #090b10; cursor: pointer; aspect-ratio: 16 / 9; display: flex; align-items: center; justify-content: center;
  }
  .thumb.picked { border-color: #5865f2; box-shadow: 0 0 0 2px rgba(88,101,242,.65); }
  .thumb.picked.solo { border-color: #f0ad4e; box-shadow: 0 0 0 2px rgba(240,173,78,.8); }
  .thumb-norec {
    position: absolute; top: 6px; left: 6px; z-index: 4; pointer-events: none;
    font-size: 10px; font-weight: 700; letter-spacing: .03em; padding: 2px 6px; border-radius: 5px;
    background: rgba(42, 28, 10, .88); border: 1px solid rgba(240,173,78,.85); color: #ffd682;
  }
  .thumb-pick-bar {
    position: absolute; top: 6px; right: 6px; z-index: 5; display: flex; gap: 4px;
    opacity: 0; transition: opacity .14s ease;
  }
  .thumb:hover .thumb-pick-bar, .thumb.picked .thumb-pick-bar, body.pick-mode .thumb-pick-bar { opacity: 1; }
  .tp-btn {
    font-size: 11px; font-weight: 700; padding: 3px 7px; border-radius: 6px;
    background: rgba(15, 20, 30, .88); border: 1px solid rgba(255,255,255,.28); color: #e6edf7; cursor: pointer;
  }
  .tp-btn:hover { background: rgba(88,101,242,.92); border-color: #8ea1ff; }
  .tp-btn.on { background: #5865f2; border-color: #8ea1ff; color: #fff; }
  .tp-btn.solo-on { background: #d98a1c; border-color: #ffd682; color: #fff; }
  .tp-btn.note-on { background: #2f7d4d; border-color: #7ee2a8; color: #fff; }
  #credits-bar {
    position: fixed; bottom: 0; left: 0; right: 0; z-index: 60;
    background: rgba(17, 22, 33, .96); backdrop-filter: blur(8px);
    border-top: 2px solid var(--accent); padding: 10px 18px;
    display: none; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
    box-shadow: 0 -6px 28px rgba(0,0,0,.45);
  }
  #credits-bar.show { display: flex; }
  #credits-bar .cb-info { font-size: 13px; color: var(--text); display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  #credits-bar .cb-batch {
    display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px;
    background: rgba(45, 92, 168, .22); border: 1px solid rgba(88,101,242,.5); border-radius: 7px; font-size: 11.5px;
  }
  .cb-slot {
    width: 38px; height: 22px; border-radius: 4px; overflow: hidden; border: 1px solid rgba(255,255,255,.35);
    display: inline-flex; align-items: center; justify-content: center; background: #0c1018; cursor: pointer;
    font-size: 10px; color: var(--muted);
  }
  .cb-slot img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .cb-slot.empty { border-style: dashed; border-color: rgba(255,255,255,.22); cursor: default; }
  #credits-bar .cb-btns { display: flex; flex-wrap: wrap; gap: 7px; align-items: center; }
  .cb-primary { background: var(--accent) !important; border-color: #8ea1ff !important; color: #fff !important; font-weight: 700; }
  body.has-credits-bar main { padding-bottom: 72px; }
  .thumb img, .thumb video { width: 100%; height: 100%; object-fit: cover; display: block; }
  .thumb .vid-badge {
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px;
    width: 100%; height: 100%; background: radial-gradient(circle at center, #222b3e, #0d1119); color: #e6edf7;
  }
  .thumb .vid-play { font-size: 30px; line-height: 1; opacity: .9; }
  .load-more-wrap { text-align: center; margin: 18px 0 32px; }
  .load-more-btn { padding: 10px 22px; font-size: 14px; font-weight: 600; background: var(--accent); border-color: var(--accent); color: #fff; }
  .thumb .cap {
    position: absolute; bottom: 0; left: 0; right: 0; padding: 4px 7px; font-size: 11px;
    background: linear-gradient(transparent, rgba(0,0,0,.78)); color: #fff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .nearby { margin-top: 8px; display: flex; flex-wrap: wrap; gap: 5px; }
  .nearby span {
    font-size: 11px; padding: 2px 7px; border-radius: 6px;
    background: rgba(88,101,242,.14); border: 1px solid rgba(88,101,242,.3); color: var(--text);
  }
  .sv-col {
    background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
    align-self: start;
  }
  .sv-col h3 { margin: 0 0 8px; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
  .sv-ev { padding: 6px 0; border-top: 1px solid var(--border); font-size: 12.5px; line-height: 1.35; }
  .sv-ev:first-of-type { border-top: none; padding-top: 0; }
  .sv-ev .sv-t { color: var(--muted); font-size: 11px; margin-right: 6px; }
  .sv-ev .sv-rec { font-size: 10.5px; color: var(--accent2); margin-left: 5px; }
  .sv-ev .sv-norec { font-size: 10.5px; color: var(--warn); margin-left: 5px; }
  .mini-btn {
    display: inline-flex; align-items: center; gap: 4px; font-size: 11px; padding: 2px 7px;
    border-radius: 6px; border: 1px solid var(--border); background: var(--card); color: var(--text);
    text-decoration: none; cursor: pointer; line-height: 1.35;
  }
  .mini-btn:hover { border-color: var(--accent); filter: brightness(1.1); }
  .mini-btn.discord { background: rgba(88,101,242,.18); border-color: rgba(88,101,242,.45); color: #b6c0ff; }
  [data-theme="light"] .mini-btn.discord { color: #3d48b8; }
  .mini-btn.rec-fb { background: rgba(63,185,80,.16); border-color: rgba(63,185,80,.45); color: var(--accent2); }
  .mini-btn.rec-rm { background: rgba(163,113,247,.16); border-color: rgba(163,113,247,.45); color: var(--purple); }
  .msg-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; align-items: center; }
  .day-recs {
    margin-bottom: 10px; padding-bottom: 10px; border-bottom: 1px solid var(--border);
  }
  .rec-row {
    display: flex; flex-wrap: wrap; align-items: center; gap: 5px; justify-content: space-between;
    padding: 4px 0; font-size: 12px;
  }
  .rec-row .rec-lbl { color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 190px; }
  .thumb .expired-badge {
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
    width: 100%; height: 100%; padding: 8px; text-align: center; background: #161820; color: var(--warn); font-size: 12px;
  }
  #lb-actions { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
  #toast {
    position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); z-index: 200;
    background: #1b2436; color: #e6edf7; border: 1px solid var(--accent); border-radius: 10px;
    padding: 10px 18px; font-size: 13px; box-shadow: 0 8px 30px rgba(0,0,0,.5); display: none; max-width: 85vw;
  }
  #toast.show { display: block; }
  #lightbox {
    position: fixed; inset: 0; z-index: 100; background: rgba(6,8,12,.92); display: none;
    flex-direction: column; align-items: center; justify-content: center; padding: 20px;
  }
  #lightbox.open { display: flex; }
  #lb-media { max-width: 92vw; max-height: 76vh; border-radius: 10px; box-shadow: 0 12px 44px rgba(0,0,0,.6); }
  #lb-info { margin-top: 12px; max-width: 900px; text-align: center; color: #e6edf7; font-size: 14px; }
  #lb-sub { color: #93a1b8; font-size: 12px; margin-top: 4px; }
  .lb-nav {
    position: fixed; top: 50%; transform: translateY(-50%); font-size: 26px; padding: 12px 16px;
    background: rgba(23,28,38,.85); color: #fff; border: 1px solid #38445c; border-radius: 10px; cursor: pointer;
  }
  #lb-prev { left: 16px; } #lb-next { right: 16px; }
  #lb-close { position: fixed; top: 16px; right: 18px; font-size: 18px; padding: 6px 12px; }
</style>
</head>
<body>
<header>
  <div class="top-row">
    <h1>📸 __MCSM_WORLD__ — Discord &amp; Server Timeline</h1>
    <div class="pill-stats" id="stats"></div>
  </div>
  <div class="controls">
    <select id="f-cat">
      <option value="CURATED">Curated (Screenshots + Texts, No Memes)</option>
      <option value="MEDIA_CURATED">📸 Screenshots &amp; Clips only (No Memes)</option>
      <option value="highlight">🏆 Minecraft &amp; Highlights only</option>
      <option value="text_only">💬 Text Messages only</option>
      <option value="video_clip">🎬 Clips &amp; Videos only</option>
      <option value="general_image">🖼️ General Images only</option>
      <option value="meme_gif">😂 Memes &amp; GIFs only</option>
      <option value="ALL">All (Everything incl. Memes)</option>
    </select>
    <select id="f-rec" title="Filter by whether playable Minecraft recordings exist">
      <option value="ALL">All recordings</option>
      <option value="HAS">🎬 Has recording (any)</option>
      <option value="FB">🟢 Has Flashback (.zip)</option>
      <option value="RM">🟣 Has ReplayMod (.mcpr)</option>
      <option value="NONE">🩹 No recording (Missing footage)</option>
    </select>
    <select id="f-year"></select>
    <select id="f-chan"></select>
    <select id="f-author"></select>
    <select id="f-sort">
      <option value="asc">Oldest first (Chronological)</option>
      <option value="desc">Newest first</option>
      <option value="has_rec">Has recording first</option>
      <option value="no_rec">No recording first</option>
    </select>
    <button id="b-img" title="Show only Discord messages that contain screenshots or clips">Screenshots only</button>
    <button id="b-txt" title="Show only text-only Discord chat messages">Text only</button>
    <button id="b-near" title="Show only posts made within ±2 hours of a live Minecraft server event">Near server event</button>
    <button id="b-sv" class="active" title="Show matching Minecraft server deaths, advancements &amp; recordings beside Discord posts">Show server &amp; recs</button>
    <input type="search" id="f-q" placeholder="Search Discord texts, captions, authors, filenames, or server events…" />
    <button id="b-credits" title="Toggle Discord Timeline Picker overlay on every screenshot (auto-saved between sessions)">🎬 Discord Timeline Picker</button>
    <button id="b-theme" title="Toggle Dark / Light mode">☀ Light</button>
  </div>
  <div class="minimap" id="minimap"></div>
</header>
<main id="root"></main>
<div id="credits-bar">
  <div class="cb-info" id="cb-info"></div>
  <div class="cb-btns">
    <button id="cb-pick-vis" title="Add all currently visible screenshots (non-GIF) to Discord Timeline Picker">+ Pick Visible</button>
    <button id="cb-pick-norec" title="Add all visible screenshots from No-Recording days">+ Pick Visible No-Rec</button>
    <button id="cb-year-split" title="Insert clean 2025 / 2026 chapter separator cards between years in your single video">📅 Split 2025/2026</button>
    <button id="cb-export" title="Download a backup JSON copy of your picks &amp; comments">⬇ Backup</button>
    <button id="cb-clear" title="Clear all picked screenshots (a safety backup is kept on disk)">Clear</button>
    <button id="cb-open" class="cb-primary" title="Save picks and open Discord Timeline Picker &amp; End Credits Studio in MCSM">🎬 Open Picker &amp; Credits Studio</button>
  </div>
</div>
<div id="toast"></div>

<div id="lightbox">
  <button id="lb-close">✕ Close</button>
  <button class="lb-nav" id="lb-prev">‹</button>
  <button class="lb-nav" id="lb-next">›</button>
  <div id="lb-stage"></div>
  <div id="lb-info"></div>
  <div id="lb-sub"></div>
  <div id="lb-actions"></div>
</div>

<script>
const DATA = __MCSM_DATA_JSON__;
const state = { cat: "CURATED", rec: "ALL", year: "ALL", chan: "ALL", author: "ALL", sort: "asc", imgOnly: false, txtOnly: false, nearOnly: false, showServer: true, q: "", limit: 25, pickMode: false };
const expandedDays = new Set();
let galleryItems = [];
let actionRegistry = [];
let currentDays = [];
let currentByDay = new Map();
let currentSvByDay = new Map();
let renderedDayCount = 0;
let lastRenderedYear = "";
let isAppendingDays = false;
let loadMoreObserver = null;
let lbIdx = 0;
let toastTimer = null;

// Discord Timeline Picker state (ordered Map: id -> pickItem, persisted to BOTH MCSM disk & localStorage!)
const LS_PICKS_KEY = "mcsm_timeline_picker_v1_" + (DATA.world_name || "default");
const creditsPicks = new Map();
let saveStatusText = "";
let savePicksTimer = null;

function loadPicksFromLocalStorage() {
  try {
    const raw = localStorage.getItem(LS_PICKS_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && Array.isArray(parsed.items)) return parsed;
  } catch (e) {}
  return null;
}

function writePicksToLocalStorage() {
  try {
    localStorage.setItem(LS_PICKS_KEY, JSON.stringify({ updated_ms: Date.now(), items: creditsItemsArray() }));
  } catch (e) {}
}

function hydratePicksList(list) {
  creditsPicks.clear();
  for (const it of (list || [])) {
    if (it && it.id) creditsPicks.set(it.id, it);
  }
}

// Initial hydration: start from server-injected picks, or recover from localStorage when opened offline
hydratePicksList(DATA.credits_picks || []);
const _lsInit = loadPicksFromLocalStorage();
if (!DATA.live && _lsInit && _lsInit.items.length) {
  hydratePicksList(_lsInit.items);
} else if (DATA.live && creditsPicks.size === 0 && _lsInit && _lsInit.items.length) {
  // Recover any offline browser picks seamlessly into MCSM disk store!
  hydratePicksList(_lsInit.items);
  setTimeout(() => syncPicksToServer(true), 250);
}

// Always pull freshest picks from MCSM disk on load (survives browser F5, MCSM studio edits & restarts!)
async function fetchFreshPicksFromServer() {
  if (!DATA.live) return;
  try {
    const r = await fetch("/api/credits-picks", { cache: "no-store" });
    const j = await r.json();
    if (j && j.ok && Array.isArray(j.items)) {
      if (j.items.length > 0 || creditsPicks.size === 0) {
        hydratePicksList(j.items);
        writePicksToLocalStorage();
        saveStatusText = "● Saved";
        renderDays();
        updateCreditsBar();
      }
    }
  } catch (e) {}
}

function creditsItemsArray() {
  return [...creditsPicks.values()];
}

async function syncPicksToServer(immediate = false) {
  writePicksToLocalStorage();
  saveStatusText = DATA.live ? "Saving…" : "● Saved in browser";
  updateCreditsBar();
  const send = async () => {
    if (!DATA.live) return;
    try {
      const r = await fetch("/api/credits-picks", {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
        body: JSON.stringify({ items: creditsItemsArray() })
      });
      if (r.ok) {
        saveStatusText = "● Saved";
        updateCreditsBar();
      }
    } catch (e) {
      saveStatusText = "● Saved locally";
      updateCreditsBar();
    }
  };
  if (savePicksTimer) clearTimeout(savePicksTimer);
  if (immediate) await send();
  else savePicksTimer = setTimeout(send, 250);
}

window.addEventListener("beforeunload", () => {
  writePicksToLocalStorage();
  if (DATA.live && savePicksTimer) {
    clearTimeout(savePicksTimer);
    savePicksTimer = null;
    try {
      fetch("/api/credits-picks", {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
        body: JSON.stringify({ items: creditsItemsArray() })
      });
    } catch (e) {}
  }
});

function updateCreditsBar() {
  const bar = document.getElementById("credits-bar");
  const info = document.getElementById("cb-info");
  if (!bar || !info) return;
  const items = creditsItemsArray();
  const imgs = items.filter(x => (x.kind || "image") === "image");
  const vids = items.filter(x => x.kind === "video");
  const cards = items.filter(x => x.kind === "card");
  const show = state.pickMode || items.length > 0;
  bar.classList.toggle("show", show);
  document.body.classList.toggle("has-credits-bar", show);
  const norec = imgs.filter(x => !x.has_rec).length + vids.filter(x => !x.has_rec).length;
  const solos = imgs.filter(x => x.layout === "solo").length;
  const noted = items.filter(x => x.comment && x.comment.trim()).length;
  const grids = imgs.length - solos;
  const gridBatches = Math.ceil(grids / 4);
  const vidSec = vids.reduce((a, v) => a + Math.max(2, Number(v.clip_duration_sec || 8)), 0);
  const estSec = Math.round(solos * 6.0 + gridBatches * 8.3 + vidSec + cards.length * 5.4 + ((imgs.length || vids.length) ? 11 : 0));
  const mm = Math.floor(estSec / 60), ss = String(estSec % 60).padStart(2, "0");
  const savedBadge = saveStatusText ? `<span style="color:var(--accent2);font-size:12px">${esc(saveStatusText)}</span>` : "";
  // Show live thumbnails of what is currently inside the active 4-Grid batch!
  let openGrid = [];
  for (const x of items) {
    if (x.kind === "card" || x.kind === "video" || x.layout === "solo") { openGrid = []; continue; }
    openGrid.push(x);
    if (openGrid.length >= 4) openGrid = [];
  }
  // If the last batch just filled to 4, display those 4 so you see the completed 4-Grid!
  if (openGrid.length === 0 && grids > 0) {
    const trailing = [];
    for (let i = items.length - 1; i >= 0 && trailing.length < 4; i--) {
      const x = items[i];
      if (x.kind === "card" || x.kind === "video" || x.layout === "solo") break;
      trailing.unshift(x);
    }
    if (trailing.length) openGrid = trailing;
  }
  let batchHtml = "";
  if (openGrid.length) {
    const slots = [];
    for (let k = 0; k < 4; k++) {
      const it = openGrid[k];
      if (it && it.file) {
        slots.push(`<span class="cb-slot" title="${esc((it.day||"") + " · " + (it.author||"") + (it.caption ? " — " + it.caption : "") + " (click to remove)")}" onclick="removePickById('${esc(it.id)}')"><img src="${esc(it.file)}" /></span>`);
      } else {
        slots.push(`<span class="cb-slot empty" title="Open slot in current 4-Grid">+</span>`);
      }
    }
    batchHtml = `<span class="cb-batch"><span>Current 4-Grid (${openGrid.length}/4):</span>${slots.join("")}</span>`;
  }
  info.innerHTML = items.length
    ? `<b>🎬 Discord Timeline Picker: ${imgs.length} photo${imgs.length===1?"":"s"}${vids.length ? ` + ${vids.length} clip${vids.length===1?"":"s"}` : ""}${cards.length ? ` + ${cards.length} card${cards.length===1?"":"s"}` : ""}</b> <span>(${norec} No-Rec · ${solos} ★ Solo · ${grids} in 4-Grid → ~${gridBatches} batch${gridBatches===1?"":"es"}${noted ? ` · ${noted} ✎` : ""} · ~${mm}:${ss})</span> ${batchHtml} ${savedBadge}`
    : `<b>🎬 Discord Timeline Picker active</b> <span>Click <b>+ Pick</b> on any screenshot or video clip, <b>★</b> for Solo highlight, or <b>✎</b> to add a comment — saved automatically between sessions.</span>`;
}

function removePickById(fileId) {
  if (!creditsPicks.has(fileId)) return;
  creditsPicks.delete(fileId);
  refreshPickVisuals(fileId);
  updateCreditsBar();
  syncPicksToServer(false);
}

function makePickFromGallery(gIdx, layout = "grid") {
  const it = galleryItems[gIdx];
  if (!it || !it.file || (it.kind !== "image" && it.kind !== "video")) return null;
  if (it.kind === "video") {
    return {
      id: it.file,
      kind: "video",
      file: it.file,
      msg_id: it.msg_id || "",
      day: it.day || "",
      ts_ms: it.ts_ms || 0,
      author: it.author || "",
      channel: it.channel || "",
      caption: (it.content || it.name || "").slice(0, 140),
      has_rec: Boolean(it.has_rec),
      layout: "solo",
      clip_start_sec: 0.0,
      clip_duration_sec: 8.0,
      clip_audio: "mute"
    };
  }
  return {
    id: it.file,
    kind: "image",
    file: it.file,
    msg_id: it.msg_id || "",
    day: it.day || "",
    ts_ms: it.ts_ms || 0,
    author: it.author || "",
    channel: it.channel || "",
    caption: (it.content || "").slice(0, 140),
    has_rec: Boolean(it.has_rec),
    layout: layout
  };
}

function togglePick(ev, gIdx) {
  if (ev) ev.stopPropagation();
  const it = galleryItems[gIdx];
  if (!it || !it.file || (it.kind !== "image" && it.kind !== "video")) return;
  if (creditsPicks.has(it.file)) {
    creditsPicks.delete(it.file);
  } else {
    const p = makePickFromGallery(gIdx, it.kind === "video" ? "solo" : "grid");
    if (p) creditsPicks.set(p.id, p);
  }
  refreshPickVisuals(it.file);
  updateCreditsBar();
  syncPicksToServer(false);
}

function toggleSoloPick(ev, gIdx) {
  if (ev) ev.stopPropagation();
  const it = galleryItems[gIdx];
  if (!it || !it.file || it.kind !== "image") return;
  const cur = creditsPicks.get(it.file);
  if (cur) {
    cur.layout = (cur.layout === "solo") ? "grid" : "solo";
    creditsPicks.set(cur.id, cur);
  } else {
    const p = makePickFromGallery(gIdx, "solo");
    if (p) creditsPicks.set(p.id, p);
  }
  refreshPickVisuals(it.file);
  updateCreditsBar();
  syncPicksToServer(false);
}

function editPickComment(ev, gIdx) {
  if (ev) ev.stopPropagation();
  const it = galleryItems[gIdx];
  if (!it || !it.file || (it.kind !== "image" && it.kind !== "video")) return;
  let cur = creditsPicks.get(it.file);
  const existing = (cur && cur.comment) ? cur.comment : "";
  const val = window.prompt(
    `Write your End Credits comment / note for this ${it.kind === "video" ? "video clip" : "screenshot"} (${it.day} · ${it.author}):\n(Leave blank to remove comment)`,
    existing
  );
  if (val === null) return;
  if (!cur) {
    cur = makePickFromGallery(gIdx, it.kind === "video" ? "solo" : "grid");
    if (!cur) return;
  }
  cur.comment = val.trim();
  cur.show_comment_on_video = true;
  creditsPicks.set(cur.id, cur);
  refreshPickVisuals(it.file);
  updateCreditsBar();
  syncPicksToServer(true);
  showToast(cur.comment ? `Saved comment on ${it.day} item!` : "Cleared comment.");
}

function refreshPickVisuals(fileId) {
  const p = creditsPicks.get(fileId);
  document.querySelectorAll(`.thumb[data-pick-id="${CSS.escape(fileId)}"]`).forEach(el => {
    el.classList.toggle("picked", Boolean(p));
    el.classList.toggle("solo", Boolean(p && p.layout === "solo"));
    const b1 = el.querySelector(".tp-pick");
    const b2 = el.querySelector(".tp-solo");
    const b3 = el.querySelector(".tp-note");
    if (b1) {
      b1.classList.toggle("on", Boolean(p));
      if (p && p.kind === "video") b1.textContent = "✓ Clip";
      else b1.textContent = p ? (p.layout === "solo" ? "✓ Solo" : "✓ 4-Grid") : (el.dataset.isVideo === "1" ? "+ Pick Clip" : "+ Pick");
    }
    if (b2) {
      b2.classList.toggle("solo-on", Boolean(p && p.layout === "solo"));
    }
    if (b3) {
      const hasC = Boolean(p && p.comment);
      b3.classList.toggle("note-on", hasC);
      b3.title = hasC ? ("Comment: " + p.comment) : "Write your own End Credits comment";
    }
  });
  if (document.getElementById("lightbox").classList.contains("open")) {
    const cur = galleryItems[lbIdx];
    if (cur && cur.file === fileId) openLb(lbIdx);
  }
}

function pickVisibleImages(onlyNoRec = false) {
  let added = 0;
  for (let i = 0; i < galleryItems.length; i++) {
    const it = galleryItems[i];
    if (!it || !it.file || it.kind !== "image") continue;
    if (it.file.toLowerCase().endsWith(".gif")) continue;
    if (onlyNoRec && it.has_rec) continue;
    if (!creditsPicks.has(it.file)) {
      const p = makePickFromGallery(i, "grid");
      if (p) { creditsPicks.set(p.id, p); added++; }
    }
  }
  renderDays();
  updateCreditsBar();
  syncPicksToServer(true);
  showToast(added ? `Added ${added} screenshot(s) to End Credits!` : "All visible matching screenshots are already picked.");
}

function insertYearSeparatorsInPicks(targetYear = "") {
  const existing = creditsItemsArray().filter(x => !(x && x.kind === "card" && x.accent === "year"));
  if (!existing.length) {
    showToast("Pick some screenshots first, then click Split 2025/2026 to separate years in one video!");
    return;
  }
  const out = [];
  const seenYears = new Set();
  let inserted = 0;
  for (const it of existing) {
    const yr = ((it.day || "").slice(0, 4) || "");
    if (/^20\d\d$/.test(yr) && !seenYears.has(yr)) {
      if (!targetYear || targetYear === yr) {
        out.push({
          id: `year_sep_${yr}`,
          kind: "card",
          accent: "year",
          year: yr,
          title: yr,
          subtitle: yr === "2025" ? "Year One · Server Memories" : (yr === "2026" ? "Year Two · Continuing the Story" : `Year ${yr}`),
          comment: "",
          show_comment_on_video: true,
        });
        inserted++;
      }
      seenYears.add(yr);
    }
    out.push(it);
  }
  hydratePicksList(out);
  updateCreditsBar();
  syncPicksToServer(true);
  document.querySelectorAll(".yd-btn").forEach(btn => {
    const y = btn.dataset.year;
    if (creditsPicks.has(`year_sep_${y}`)) {
      btn.classList.add("added");
      btn.textContent = `✓ ${y} Separator in Video`;
    }
  });
  showToast(inserted ? `Inserted ${inserted} year separator card(s) (${[...seenYears].join(" / ")}) in your single video!` : "No matching years found in your current picks yet.");
}

async function openCreditsStudio() {
  const items = creditsItemsArray();
  if (!DATA.live) {
    const blob = new Blob([JSON.stringify({ version: 1, items }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "credits_picks.json";
    a.click();
    showToast("Saved credits_picks.json! Open Timeline from MCSM for 1-click End Credits Studio launch.", 6000);
    return;
  }
  try {
    const r = await fetch("/api/open-credits-studio", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
      body: JSON.stringify({ items })
    });
    const j = await r.json();
    showToast(j.ok ? j.message : ("Error: " + (j.error || "failed")), 6000);
  } catch (e) {
    showToast("Could not reach MCSM (is MCSM still running?): " + e, 6000);
  }
}

window.onerror = function(msg, src, line) {
  const root = document.getElementById("root");
  if (root) root.innerHTML = `<div class="empty"><h3>Timeline render error</h3><p>${esc(msg)} (line ${line})</p></div>`;
};

function showToast(msg, ms = 4500) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("show");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), ms);
}

function regAct(obj) {
  const id = actionRegistry.length;
  actionRegistry.push(obj);
  return id;
}

async function openRecording(actId) {
  const info = actionRegistry[actId];
  if (!info) return;
  if (!DATA.live) {
    const p = info.abs_path || info.path || "";
    try { await navigator.clipboard.writeText(p); } catch (e) {}
    showToast(`Open Timeline from MCSM (Find Moments → Discord Timeline) for 1-click Flashback/ReplayMod launch! Path copied: ${p}`, 6500);
    return;
  }
  showToast(`Opening '${info.title || "moment"}' in ${info.format === "replaymod" ? "Flashback 1.21.5 (converting .mcpr…)" : "Flashback"}…`, 12000);
  try {
    const r = await fetch("/api/open-recording", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
      body: JSON.stringify({ ts_ms: info.ts_ms, end_ms: info.end_ms || (info.ts_ms + 30000), player: info.player || "", title: info.title || "Discord Moment" })
    });
    const j = await r.json();
    showToast(j.ok ? j.message : ("Error: " + (j.error || "failed")), 7000);
  } catch (e) {
    showToast("Could not reach MCSM (is MCSM still running?): " + e, 6000);
  }
}

async function stageDayRecordings(actId) {
  const info = actionRegistry[actId];
  if (!info || !info.recs || !info.recs.length) return;
  if (!DATA.live) {
    showToast("Open Timeline from MCSM (Find Moments → Discord Timeline) to batch-stage a whole day's recordings into Flashback/ReplayMod in 1 click!", 6500);
    return;
  }
  showToast(`Staging ${info.recs.length} main recording(s) for ${info.day} (launching Minecraft once)…`, 12000);
  try {
    const r = await fetch("/api/stage-day-recordings", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
      body: JSON.stringify({ day: info.day, recs: info.recs })
    });
    const j = await r.json();
    showToast(j.ok ? j.message : ("Error: " + (j.error || "failed")), 8000);
  } catch (e) {
    showToast("Could not reach MCSM: " + e, 6000);
  }
}

async function revealRecording(actId) {
  const info = actionRegistry[actId];
  if (!info) return;
  const p = info.abs_path || info.path || "";
  if (!DATA.live) {
    try { await navigator.clipboard.writeText(p); } catch (e) {}
    showToast(`Path copied to clipboard (open Timeline from MCSM to open Explorer directly): ${p}`, 6000);
    return;
  }
  try {
    const r = await fetch("/api/reveal-recording", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
      body: JSON.stringify({ abs_path: p })
    });
    const j = await r.json();
    showToast(j.ok ? j.message : ("Error: " + (j.error || "failed")));
  } catch (e) {
    showToast("Could not reach MCSM: " + e);
  }
}

async function openMediaExternal(relFile) {
  if (!relFile) return;
  if (!DATA.live) {
    window.open(relFile, "_blank");
    return;
  }
  try {
    const r = await fetch("/api/open-media", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-MCSM-Token": DATA.live_token },
      body: JSON.stringify({ file: relFile })
    });
    const j = await r.json();
    showToast(j.ok ? j.message : ("Error: " + (j.error || "failed")));
  } catch (e) {
    showToast("Could not open file: " + e);
  }
}

function esc(s) {
  return String(s || "").replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}
function fmtTime(ms) {
  const d = new Date(ms);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
function fmtDateLong(day) {
  const d = new Date(day + "T12:00:00Z");
  if (isNaN(d)) return day;
  return d.toLocaleDateString([], { weekday: "short", year: "numeric", month: "short", day: "numeric" });
}
function fmtDur(s) {
  const m = Math.floor(s / 60), sec = s % 60;
  return m >= 60 ? `${Math.floor(m/60)}h ${m%60}m` : `${m}m ${String(sec).padStart(2,"0")}s`;
}

function initFilters() {
  const years = [...new Set([
    ...DATA.messages.map(m => m.day.slice(0, 4)),
    ...DATA.server_events.map(e => e.day.slice(0, 4))
  ])].filter(y => /^20\d\d$/.test(y)).sort();
  const chans = [...new Set(DATA.messages.map(m => m.channel).filter(Boolean))].sort();
  const authors = [...new Set(DATA.messages.map(m => m.author).filter(Boolean))].sort((a,b)=>a.localeCompare(b));

  const fy = document.getElementById("f-year");
  fy.innerHTML = `<option value="ALL">All years</option>` + years.map(y => `<option value="${y}">${y}</option>`).join("");
  const fc = document.getElementById("f-chan");
  fc.innerHTML = `<option value="ALL">All channels (${chans.length})</option>` + chans.map(c => `<option value="${esc(c)}">#${esc(c)}</option>`).join("");
  const fa = document.getElementById("f-author");
  fa.innerHTML = `<option value="ALL">All authors (${authors.length})</option>` + authors.map(a => `<option value="${esc(a)}">${esc(a)}</option>`).join("");

  document.getElementById("f-cat").onchange = e => { state.cat = e.target.value; state.limit = 25; render(); };
  document.getElementById("f-rec").onchange = e => { state.rec = e.target.value; state.limit = 25; render(); };
  fy.onchange = e => { state.year = e.target.value; state.limit = 25; render(); };
  fc.onchange = e => { state.chan = e.target.value; state.limit = 25; render(); };
  fa.onchange = e => { state.author = e.target.value; state.limit = 25; render(); };
  document.getElementById("f-sort").onchange = e => { state.sort = e.target.value; state.limit = 25; render(); };
  document.getElementById("f-q").oninput = e => { state.q = e.target.value.trim().toLowerCase(); state.limit = 25; render(); };
  document.getElementById("b-img").onclick = e => {
    state.imgOnly = !state.imgOnly;
    if (state.imgOnly) { state.txtOnly = false; document.getElementById("b-txt").classList.remove("active"); }
    state.limit = 25; e.target.classList.toggle("active", state.imgOnly); render();
  };
  document.getElementById("b-txt").onclick = e => {
    state.txtOnly = !state.txtOnly;
    if (state.txtOnly) { state.imgOnly = false; document.getElementById("b-img").classList.remove("active"); }
    state.limit = 25; e.target.classList.toggle("active", state.txtOnly); render();
  };
  document.getElementById("b-near").onclick = e => { state.nearOnly = !state.nearOnly; state.limit = 25; e.target.classList.toggle("active", state.nearOnly); render(); };
  document.getElementById("b-sv").onclick = e => { state.showServer = !state.showServer; e.target.classList.toggle("active", state.showServer); render(); };
  document.getElementById("b-credits").onclick = e => {
    state.pickMode = !state.pickMode;
    document.body.classList.toggle("pick-mode", state.pickMode);
    e.target.classList.toggle("active", state.pickMode);
    updateCreditsBar();
  };
  document.getElementById("cb-pick-vis").onclick = () => pickVisibleImages(false);
  document.getElementById("cb-pick-norec").onclick = () => pickVisibleImages(true);
  document.getElementById("cb-year-split").onclick = () => insertYearSeparatorsInPicks("");
  document.getElementById("cb-export").onclick = () => {
    const blob = new Blob([JSON.stringify({ version: 1, items: creditsItemsArray() }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "discord_timeline_picker_backup.json";
    a.click();
    showToast("Downloaded backup of your Discord Timeline Picker list!");
  };
  document.getElementById("cb-clear").onclick = () => {
    if (!creditsPicks.size) return;
    if (!window.confirm(`Clear all ${creditsPicks.size} picked item(s) from Discord Timeline Picker?`)) return;
    creditsPicks.clear();
    renderDays();
    updateCreditsBar();
    syncPicksToServer(true);
    showToast("Cleared Discord Timeline Picker (safety backup kept on disk).");
  };
  document.getElementById("cb-open").onclick = openCreditsStudio;
  updateCreditsBar();
  fetchFreshPicksFromServer();
  document.getElementById("b-theme").onclick = e => {
    const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", cur);
    e.target.textContent = cur === "dark" ? "☀ Light" : "🌙 Dark";
  };
}

function dayHasRec(day) {
  const cov = DATA.day_coverage[day] || { flashback: 0, replaymod: 0, gap: true };
  return (cov.flashback > 0 || cov.replaymod > 0);
}

function render() {
  const q = state.q;
  const msgs = DATA.messages.filter(m => {
    const hasAtts = Boolean(m.attachments && m.attachments.length);
    if (state.cat === "CURATED" && m.category === "meme_gif") return false;
    if (state.cat === "MEDIA_CURATED" && (!hasAtts || m.category === "meme_gif")) return false;
    if (state.cat !== "ALL" && state.cat !== "CURATED" && state.cat !== "MEDIA_CURATED" && m.category !== state.cat) return false;
    const cov = m.day_cov || DATA.day_coverage[m.day] || { flashback: 0, replaymod: 0, gap: true };
    const hasRec = (cov.flashback > 0 || cov.replaymod > 0);
    if (state.rec === "HAS" && !hasRec) return false;
    if (state.rec === "FB" && !(cov.flashback > 0)) return false;
    if (state.rec === "RM" && !(cov.replaymod > 0)) return false;
    if (state.rec === "NONE" && hasRec) return false;
    if (state.year !== "ALL" && !m.day.startsWith(state.year)) return false;
    if (state.chan !== "ALL" && m.channel !== state.chan) return false;
    if (state.author !== "ALL" && m.author !== state.author) return false;
    if (state.imgOnly && !hasAtts) return false;
    if (state.txtOnly && hasAtts) return false;
    if (state.nearOnly && !(m.nearby && m.nearby.length)) return false;
    if (q) {
      const hay = [m.content, m.reply_to || "", m.author, m.channel, m.day, m.category_label, ...(m.attachments||[]).map(a=>a.name), ...(m.nearby||[]).map(n=>n.title)].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const svByDay = new Map();
  for (const ev of DATA.server_events) {
    if (!svByDay.has(ev.day)) svByDay.set(ev.day, []);
    svByDay.get(ev.day).push(ev);
  }

  const byDay = new Map();
  for (const m of msgs) {
    if (!byDay.has(m.day)) byDay.set(m.day, []);
    byDay.get(m.day).push(m);
  }

  const days = [...byDay.keys()].sort((a, b) => {
    if (state.sort === "has_rec") {
      const ha = dayHasRec(a) ? 0 : 1, hb = dayHasRec(b) ? 0 : 1;
      return ha !== hb ? ha - hb : a.localeCompare(b);
    }
    if (state.sort === "no_rec") {
      const ha = dayHasRec(a) ? 1 : 0, hb = dayHasRec(b) ? 1 : 0;
      return ha !== hb ? ha - hb : a.localeCompare(b);
    }
    return state.sort === "desc" ? b.localeCompare(a) : a.localeCompare(b);
  });

  const totalShots = msgs.reduce((s, m) => s + (m.attachments || []).length, 0);
  const totalTexts = msgs.reduce((s, m) => s + ((m.attachments && m.attachments.length) ? 0 : 1), 0);
  const recDays = days.filter(d => dayHasRec(d)).length;
  const gapDays = days.length - recDays;
  document.getElementById("stats").innerHTML = `
    <span class="stat">Messages: <b>${msgs.length}</b></span>
    <span class="stat">Text chat: <b>${totalTexts}</b></span>
    <span class="stat">Screenshots / Clips: <b>${totalShots}</b></span>
    <span class="stat">Days w/ Recording: <b>${recDays}</b></span>
    <span class="stat gap">No-recording days: <b>${gapDays}</b></span>
    ${DATA.live ? `<span class="stat" style="border-color:rgba(63,185,80,.45);color:var(--accent2)">● MCSM Live (1-click Open)</span>` : ""}
  `;

  // Year + Month minimap
  const yearFirst = new Map();
  const months = new Map();
  for (const d of days) {
    const yr = d.slice(0, 4);
    if (/^20\d\d$/.test(yr) && !yearFirst.has(yr)) yearFirst.set(yr, { firstDay: d, days: 0 });
    if (yearFirst.has(yr)) yearFirst.get(yr).days++;
    const ym = d.slice(0, 7);
    const cur = months.get(ym) || { count: 0, firstDay: d, gap: false };
    cur.count += byDay.get(d).length;
    if (!dayHasRec(d)) cur.gap = true;
    months.set(ym, cur);
  }
  const mm = document.getElementById("minimap");
  const yrPills = [...yearFirst.entries()].map(([yr, info]) =>
    `<span class="mm-pill yr-pill" data-year="${yr}" data-day="${info.firstDay}">📅 ${yr} (${info.days}d)</span>`
  ).join("");
  const moPills = [...months.entries()].map(([ym, info]) =>
    `<span class="mm-pill ${info.gap ? 'has-gap' : ''}" data-day="${info.firstDay}">${ym} (${info.count})</span>`
  ).join("");
  mm.innerHTML = yrPills + moPills;
  mm.querySelectorAll(".mm-pill").forEach(el => {
    el.onclick = () => {
      const idx = currentDays.indexOf(el.dataset.day);
      if (idx >= renderedDayCount) {
        appendDaysChunk((idx - renderedDayCount) + 12);
      }
      const target = (el.dataset.year ? document.getElementById("year-" + el.dataset.year) : null) || document.getElementById("day-" + el.dataset.day);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    };
  });

  currentDays = days;
  currentByDay = byDay;
  currentSvByDay = svByDay;
  renderDays();
}

function buildYearDividerHtml(yr) {
  let dCount = 0, sCount = 0, nrDays = 0;
  for (const d of currentDays) {
    if (d.slice(0, 4) !== yr) continue;
    dCount++;
    if (!dayHasRec(d)) nrDays++;
    for (const m of (currentByDay.get(d) || [])) sCount += (m.attachments || []).length;
  }
  const hasSep = creditsPicks.has(`year_sep_${yr}`);
  return `<div class="year-divider" id="year-${yr}">
    <span class="yd-yr">${yr}</span>
    <span class="yd-meta"><b>${dCount} day${dCount===1?"":"s"}</b> · <b>${sCount} screenshot${sCount===1?"":"s"} / clip${sCount===1?"":"s"}</b>${nrDays ? ` · ${nrDays} no-recording day${nrDays===1?"":"s"}` : ""}</span>
    <button class="yd-btn${hasSep ? " added" : ""}" data-year="${yr}" onclick="insertYearSeparatorsInPicks('')" title="Insert clean 2025 / 2026 chapter divider slides in your single End Credits video">${hasSep ? `✓ ${yr} Separator in Video` : `+ Add 2025/2026 Separator to Video`}</button>
  </div>`;
}

function renderSingleDayHtml(day) {
    const list = currentByDay.get(day).sort((a, b) => state.sort === "desc" ? b.ts_ms - a.ts_ms : a.ts_ms - b.ts_ms);
    const maxPerDay = (state.q || expandedDays.has(day)) ? list.length : 45;
    const shownList = list.slice(0, maxPerDay);
    const hiddenCount = list.length - shownList.length;
    const cov = DATA.day_coverage[day] || { flashback: 0, replaymod: 0, broken: 0, mc: [], gap: true };
    const sv = currentSvByDay.get(day) || [];
    const drecs = (DATA.day_recordings && DATA.day_recordings[day]) || [];
    const badges = [];
    if (cov.mc && cov.mc.length) badges.push(`<span class="badge mc">MC ${esc(cov.mc.join(", "))}</span>`);
    if (cov.flashback > 0) badges.push(`<span class="badge fb">Flashback (${cov.flashback})</span>`);
    if (cov.replaymod > 0) badges.push(`<span class="badge rm">ReplayMod (${cov.replaymod})</span>`);
    if (cov.gap) badges.push(`<span class="badge gap">No Recording${cov.broken ? ` (${cov.broken} broken 1-tick)` : ""} — Bridged by Discord!</span>`);

    const msgHtml = shownList.map(m => {
      const isTextOnly = !(m.attachments && m.attachments.length);
      const bestRec = m.best_rec || null;
      const msgRecAct = bestRec ? regAct({
        ts_ms: bestRec.ts_ms, end_ms: bestRec.ts_ms + 30000, player: bestRec.player,
        format: bestRec.format, path: bestRec.path, abs_path: bestRec.abs_path,
        title: (m.content || (m.attachments && m.attachments[0] && m.attachments[0].name) || `Discord ${m.author}`).slice(0, 56)
      }) : -1;

      const atts = (m.attachments || []).map(a => {
        const hasLocal = Boolean(a.file);
        const src = a.file || a.url || "";
        const gIdx = galleryItems.length;
        const msgHasRec = Boolean(m.has_rec || bestRec);
        galleryItems.push({
          src, file: a.file || "", hasLocal, kind: a.kind, name: a.name, msg_id: m.id || "",
          author: m.author, channel: m.channel, day, ts_ms: m.ts_ms, content: m.content,
          nearby: m.nearby || [], discord_web: m.discord_web || "", discord_app: m.discord_app || "",
          bestRec, recAct: msgRecAct, has_rec: msgHasRec
        });
        if (!hasLocal) {
          return `<div class="thumb" onclick="openLb(${gIdx})"><div class="expired-badge"><span>⚠ Expired Discord link</span><span style="font-size:10px;opacity:.8">${esc(a.name)}</span></div></div>`;
        }
        const noRecBadge = !msgHasRec ? `<span class="thumb-norec" title="No playable Minecraft recording covers this moment">NO REC</span>` : "";
        if (a.kind === "video") {
          const pv = creditsPicks.get(a.file);
          const vcls = pv ? " picked solo" : "";
          const vPickBar = `<div class="thumb-pick-bar" onclick="event.stopPropagation()">
            <button class="tp-btn tp-pick${pv ? " on" : ""}" onclick="togglePick(event, ${gIdx})" title="Add/remove this Discord video clip in your End Credits video">${pv ? "✓ Clip" : "+ Pick Clip"}</button>
            <button class="tp-btn tp-note${pv && pv.comment ? " note-on" : ""}" onclick="editPickComment(event, ${gIdx})" title="${pv && pv.comment ? ("Comment: " + esc(pv.comment)) : "Write an End Credits comment for this video clip"}">✎</button>
          </div>`;
          return `<div class="thumb${vcls}" data-pick-id="${esc(a.file)}" data-is-video="1" onclick="openLb(${gIdx})">${noRecBadge}${vPickBar}<div class="vid-badge"><span class="vid-play">▶</span><span style="font-size:11px;opacity:.75">Click to play clip</span></div><div class="cap">▶ ${esc(a.name)}</div></div>`;
        }
        const p = creditsPicks.get(a.file);
        const cls = p ? (p.layout === "solo" ? " picked solo" : " picked") : "";
        const pickLbl = p ? (p.layout === "solo" ? "✓ Solo" : "✓ 4-Grid") : "+ Pick";
        const pickBar = `<div class="thumb-pick-bar" onclick="event.stopPropagation()">
          <button class="tp-btn tp-pick${p ? " on" : ""}" onclick="togglePick(event, ${gIdx})" title="Add/remove this screenshot for End Credits">${pickLbl}</button>
          <button class="tp-btn tp-solo${p && p.layout === "solo" ? " solo-on" : ""}" onclick="toggleSoloPick(event, ${gIdx})" title="Display this highlight ALONE (Solo) instead of grouped in 4s">★</button>
          <button class="tp-btn tp-note${p && p.comment ? " note-on" : ""}" onclick="editPickComment(event, ${gIdx})" title="${p && p.comment ? ("Comment: " + esc(p.comment)) : "Write your own End Credits comment for this screenshot"}">✎</button>
        </div>`;
        return `<div class="thumb${cls}" data-pick-id="${esc(a.file)}" onclick="openLb(${gIdx})">${noRecBadge}${pickBar}<img src="${esc(src)}" loading="lazy" decoding="async" alt="${esc(a.name)}" /><div class="cap">${esc(a.name)}</div></div>`;
      }).join("");

      const nearHtml = (state.showServer && m.nearby && m.nearby.length)
        ? `<div class="nearby">${m.nearby.map(n => {
            if (n.rec_count > 0) {
              const na = regAct({ ts_ms: n.ts_ms, end_ms: n.end_ms, player: n.rec_player, format: n.rec_format, path: n.rec_path, title: n.title });
              return `<span style="cursor:pointer" title="Click to open recording for this server moment" onclick="openRecording(${na})">▶ ⛏ ${esc(n.title)}</span>`;
            }
            return `<span>⛏ ${esc(n.title)}</span>`;
          }).join("")}</div>` : "";

      const actions = [];
      if (m.discord_web) {
        actions.push(`<a class="mini-btn discord" href="${esc(m.discord_web)}" target="_blank" rel="noopener" title="Jump directly to this exact message in Discord Web">💬${isTextOnly ? "" : " Discord"}</a>`);
      }
      if (m.discord_app) {
        actions.push(`<a class="mini-btn discord" href="${esc(m.discord_app)}" title="Open directly in the Discord desktop app at this exact message">⚡${isTextOnly ? "" : " App"}</a>`);
      }
      if (bestRec) {
        const cls = bestRec.format === "replaymod" ? "rec-rm" : "rec-fb";
        const tool = bestRec.format === "replaymod" ? "ReplayMod" : "Flashback";
        const shortTool = bestRec.format === "replaymod" ? "RM" : "FB";
        const approx = bestRec.exact ? "" : "~";
        const lbl = isTextOnly
          ? `▶ ${shortTool} ${esc(bestRec.player || "POV")} ${approx}@ ${esc(bestRec.offset_hms)}`
          : `▶ ${tool}: ${esc(bestRec.player || "POV")} (${esc(bestRec.mc)} ${approx}@ ${esc(bestRec.offset_hms)})`;
        actions.push(`<button class="mini-btn ${cls}" onclick="openRecording(${msgRecAct})" title="Open matching ${tool} recording around this moment">${lbl}</button>`);
        if (!isTextOnly) {
          actions.push(`<button class="mini-btn" onclick="revealRecording(${msgRecAct})" title="Show recording file in Windows Explorer">📂</button>`);
        }
      }

      const replyHtml = m.reply_to ? `<div class="reply-bar">↩ ${esc(m.reply_to)}</div>` : "";
      const rxHtml = (m.reactions && m.reactions.length)
        ? `<div class="rx-row">${m.reactions.map(r => `<span class="rx-pill">${esc(r.emoji)} ${r.count}</span>`).join("")}</div>` : "";

      if (isTextOnly) {
        return `<div class="msg text-msg${bestRec && bestRec.exact ? " has-live-rec" : ""}">
          <div class="msg-meta"><span class="author">${esc(m.author)}</span><span class="chan">#${esc(m.channel)}</span><span class="time">${fmtTime(m.ts_ms)}</span>${actions.length ? `<span class="msg-meta-right">${actions.join("")}</span>` : ""}</div>
          ${replyHtml}
          ${m.content ? `<div class="msg-text">${esc(m.content)}</div>` : ""}
          ${rxHtml}
          ${nearHtml}
        </div>`;
      }

      const catPill = m.category_label ? `<span class="badge mc">${esc(m.category_label)}</span>` : "";
      return `<div class="msg">
        <div class="msg-meta"><span class="author">${esc(m.author)}</span><span class="chan">#${esc(m.channel)}</span>${catPill}<span class="time">${fmtTime(m.ts_ms)}</span></div>
        ${replyHtml}
        ${m.content ? `<div class="msg-text">${esc(m.content)}</div>` : ""}
        ${atts ? `<div class="gallery">${atts}</div>` : ""}
        ${rxHtml}
        ${actions.length ? `<div class="msg-actions">${actions.join("")}</div>` : ""}
        ${nearHtml}
      </div>`;
    }).join("") + (hiddenCount > 0 ? `<div class="day-expand-wrap"><button class="day-expand-btn" onclick="expandDay('${day}')">💬 Show all ${list.length} messages on ${day} (+${hiddenCount} more)</button></div>` : "");

    const showSide = state.showServer && (sv.length > 0 || drecs.length > 0);
    let sideHtml = "";
    if (showSide) {
      const mainRecs = drecs.filter(r => r.dur_s >= 60);
      const shortRecs = drecs.filter(r => r.dur_s < 60);
      const shownRecs = mainRecs.length ? mainRecs : drecs;
      const stageAct = mainRecs.length > 1 ? regAct({
        day,
        recs: mainRecs.slice(0, 8).map(r => ({ ts_ms: r.start_ms, end_ms: Math.min(r.end_ms, r.start_ms + 60000), player: r.player }))
      }) : -1;
      const recsHtml = drecs.length ? `<div class="day-recs">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:6px">
          <h3 style="margin:0">🎬 Recordings (${mainRecs.length} main${shortRecs.length ? `, ${shortRecs.length} <1m` : ""})</h3>
          ${stageAct >= 0 ? `<button class="mini-btn" onclick="stageDayRecordings(${stageAct})" title="Copy all main recordings for this day into ReplayMod/Flashback at once &amp; launch Minecraft once">📦 Stage all</button>` : ""}
        </div>
        ${shownRecs.map(r => {
          const ra = regAct({ ts_ms: r.start_ms, end_ms: Math.min(r.end_ms, r.start_ms + 60000), player: r.player, format: r.format, path: r.path, abs_path: r.abs_path, title: `${day} ${r.player || "Recording"}` });
          const cls = r.format === "replaymod" ? "rec-rm" : "rec-fb";
          const tag = r.format === "replaymod" ? "RM" : "FB";
          return `<div class="rec-row">
            <span class="rec-lbl" title="${esc(r.path)}">${fmtTime(r.start_ms)} · ${esc(r.player || "POV")} (${fmtDur(r.dur_s)})</span>
            <span>
              <button class="mini-btn ${cls}" onclick="openRecording(${ra})" title="Open in ${tag === 'RM' ? 'ReplayMod' : 'Flashback'}">▶ ${tag} ${esc(r.mc)}</button>
              <button class="mini-btn" onclick="revealRecording(${ra})" title="Show file in Explorer">📂</button>
            </span>
          </div>`;
        }).join("")}
      </div>` : "";
      const evHtml = sv.length ? `<h3>Minecraft Server Events (${sv.length})</h3>
        ${sv.slice(0, 18).map(e => {
          if (e.rec_count > 0) {
            const ea = regAct({ ts_ms: e.ts_ms, end_ms: e.end_ms, player: e.rec_player, format: e.rec_format, path: e.rec_path, title: e.title });
            return `<div class="sv-ev"><span class="sv-t">${fmtTime(e.ts_ms)}</span>${esc(e.title)} <button class="mini-btn ${e.rec_format === 'replaymod' ? 'rec-rm' : 'rec-fb'}" onclick="openRecording(${ea})">▶ ${e.rec_count} rec</button></div>`;
          }
          return `<div class="sv-ev"><span class="sv-t">${fmtTime(e.ts_ms)}</span>${esc(e.title)}<span class="sv-norec">[no video]</span></div>`;
        }).join("")}` : "";
      sideHtml = `<aside class="sv-col">${recsHtml}${evHtml}</aside>`;
    }

    return `<section class="day-card" id="day-${day}">
      <div class="day-hdr"><span class="day-title">${fmtDateLong(day)} · ${day}</span><div class="badges">${badges.join("")}</div></div>
      <div class="day-body ${showSide ? "" : "single"}"><div class="msg-list">${msgHtml}</div>${sideHtml}</div>
    </section>`;
}

function updateLoadMoreSentinel() {
  const wrap = document.getElementById("load-more-sentinel");
  if (!wrap) return;
  const rem = currentDays.length - renderedDayCount;
  if (rem > 0) {
    wrap.style.display = "block";
    wrap.innerHTML = `<button class="load-more-btn" onclick="loadMoreDays()">Auto-loading next days… (${rem} remaining — showing ${renderedDayCount} of ${currentDays.length})</button>`;
  } else {
    wrap.style.display = "none";
    wrap.innerHTML = "";
  }
}

function setupInfiniteScrollObserver() {
  if (loadMoreObserver) {
    try { loadMoreObserver.disconnect(); } catch (e) {}
    loadMoreObserver = null;
  }
  const sentinel = document.getElementById("load-more-sentinel");
  if (!sentinel || typeof IntersectionObserver === "undefined") return;
  loadMoreObserver = new IntersectionObserver(entries => {
    for (const ent of entries) {
      if (ent.isIntersecting && renderedDayCount < currentDays.length && !isAppendingDays) {
        loadMoreDays();
      }
    }
  }, { rootMargin: "1400px 0px" });
  loadMoreObserver.observe(sentinel);
}

function appendDaysChunk(count = 20) {
  if (isAppendingDays || renderedDayCount >= currentDays.length) return;
  isAppendingDays = true;
  try {
    const container = document.getElementById("days-container");
    if (!container) return;
    const end = Math.min(currentDays.length, renderedDayCount + Math.max(1, count));
    const parts = [];
    for (let i = renderedDayCount; i < end; i++) {
      const day = currentDays[i];
      const yr = day.slice(0, 4);
      if (/^20\d\d$/.test(yr) && yr !== lastRenderedYear) {
        parts.push(buildYearDividerHtml(yr));
        lastRenderedYear = yr;
      }
      parts.push(renderSingleDayHtml(day));
    }
    container.insertAdjacentHTML("beforeend", parts.join(""));
    renderedDayCount = end;
    state.limit = Math.max(state.limit, renderedDayCount);
    updateLoadMoreSentinel();
  } finally {
    isAppendingDays = false;
  }
}

function renderDays() {
  const root = document.getElementById("root");
  galleryItems = [];
  actionRegistry = [];
  renderedDayCount = 0;
  lastRenderedYear = "";
  if (!currentDays.length) {
    root.innerHTML = `<div class="empty"><h3>No Discord messages match these filters yet</h3><p>Adjust filters above or import a Discord export / screenshot folder in MCSM (Extra / Niche → Card 5).</p></div>`;
    return;
  }
  root.innerHTML = `<div id="days-container"></div><div id="load-more-sentinel" class="load-more-wrap"></div>`;
  appendDaysChunk(state.limit);
  setupInfiniteScrollObserver();
}

function loadMoreDays() {
  appendDaysChunk(20);
}

// Scroll fallback in case the user jumps quickly past the observer threshold
window.addEventListener("scroll", () => {
  if (isAppendingDays || renderedDayCount >= currentDays.length) return;
  const distToBottom = document.documentElement.scrollHeight - (window.scrollY + window.innerHeight);
  if (distToBottom < 1400) loadMoreDays();
}, { passive: true });

function expandDay(day) {
  expandedDays.add(day);
  const el = document.getElementById("day-" + day);
  if (el) {
    el.outerHTML = renderSingleDayHtml(day);
  } else {
    renderDays();
  }
}

function openLb(idx) {
  if (!galleryItems.length) return;
  lbIdx = (idx + galleryItems.length) % galleryItems.length;
  const it = galleryItems[lbIdx];
  const stage = document.getElementById("lb-stage");
  if (!it.hasLocal) {
    stage.innerHTML = `<div class="empty" style="max-width:520px"><h3>⚠ Expired Discord Link</h3><p><code>${esc(it.name)}</code> was posted as an older Discord link that had already expired on Discord's servers before archiving.</p><p>Click <b>💬 Discord</b> below to view the original chat context.</p></div>`;
  } else if (it.kind === "video") {
    stage.innerHTML = `<video id="lb-media" src="${esc(it.src)}" controls autoplay playsinline onerror="onLbVideoErr('${esc(it.file)}','${esc(it.name)}')"></video>`;
  } else {
    stage.innerHTML = `<img id="lb-media" src="${esc(it.src)}" alt="${esc(it.name)}" />`;
  }
  document.getElementById("lb-info").textContent = it.content || it.name;
  const near = it.nearby.length ? " · Server: " + it.nearby.map(n => n.title).slice(0, 2).join(" | ") : "";
  document.getElementById("lb-sub").textContent = `${it.author} in #${it.channel} · ${it.day} ${fmtTime(it.ts_ms)} (${lbIdx + 1}/${galleryItems.length})${near}`;

  const acts = [];
  if (it.hasLocal && (it.kind === "image" || it.kind === "video") && it.file) {
    const p = creditsPicks.get(it.file);
    if (it.kind === "video") {
      acts.push(`<button class="mini-btn${p ? " rec-fb" : ""}" onclick="togglePick(event, ${lbIdx})">${p ? "✓ Picked Video Clip" : "+ Pick Video Clip for End Credits"}</button>`);
    } else {
      acts.push(`<button class="mini-btn${p ? " rec-fb" : ""}" onclick="togglePick(event, ${lbIdx})">${p ? (p.layout === "solo" ? "✓ Picked (Solo)" : "✓ Picked (4-Grid)") : "+ Pick for End Credits"}</button>`);
      acts.push(`<button class="mini-btn${p && p.layout === "solo" ? " discord" : ""}" onclick="toggleSoloPick(event, ${lbIdx})">${p && p.layout === "solo" ? "★ Solo Highlight (ON)" : "☆ Highlight Solo"}</button>`);
    }
    acts.push(`<button class="mini-btn${p && p.comment ? " rec-fb" : ""}" onclick="editPickComment(event, ${lbIdx})">${p && p.comment ? "✎ Edit Comment" : "✎ Add Comment"}</button>`);
  }
  if (it.hasLocal && it.file && creditsPicks.get(it.file)?.comment) {
    document.getElementById("lb-info").textContent = (it.content ? it.content + "  |  " : "") + "✎ " + creditsPicks.get(it.file).comment;
  }
  if (!it.has_rec) {
    acts.push(`<span class="badge gap" style="padding:3px 9px">🩹 No Recording</span>`);
  }
  if (it.discord_web) acts.push(`<a class="mini-btn discord" href="${esc(it.discord_web)}" target="_blank" rel="noopener">💬 Jump to Discord (Web)</a>`);
  if (it.discord_app) acts.push(`<a class="mini-btn discord" href="${esc(it.discord_app)}">⚡ Open in Discord App</a>`);
  if (it.bestRec && it.recAct >= 0) {
    const tool = it.bestRec.format === "replaymod" ? "ReplayMod" : "Flashback";
    acts.push(`<button class="mini-btn ${it.bestRec.format === 'replaymod' ? 'rec-rm' : 'rec-fb'}" onclick="openRecording(${it.recAct})">▶ Open in ${tool} (${esc(it.bestRec.player || 'POV')} @ ${esc(it.bestRec.offset_hms)})</button>`);
    acts.push(`<button class="mini-btn" onclick="revealRecording(${it.recAct})">📂 Reveal Recording</button>`);
  }
  if (it.file) {
    acts.push(`<button class="mini-btn" onclick="openMediaExternal('${esc(it.file)}')">↗ Open in Windows Player</button>`);
  }
  document.getElementById("lb-actions").innerHTML = acts.join("");
  document.getElementById("lightbox").classList.add("open");
}
function onLbVideoErr(relFile, name) {
  const stage = document.getElementById("lb-stage");
  if (!stage) return;
  stage.innerHTML = `<div class="empty" style="max-width:520px"><h3>⚠ Browser couldn't decode this video codec</h3><p><code>${esc(name)}</code> is saved locally, but this browser cannot play its video codec inline.</p><p><button class="mini-btn rec-fb" style="font-size:13px;padding:7px 14px" onclick="openMediaExternal('${esc(relFile)}')">↗ Open in Windows Media Player</button></p></div>`;
}
function closeLb() { document.getElementById("lightbox").classList.remove("open"); document.getElementById("lb-stage").innerHTML = ""; }
document.getElementById("lb-close").onclick = closeLb;
document.getElementById("lb-prev").onclick = () => openLb(lbIdx - 1);
document.getElementById("lb-next").onclick = () => openLb(lbIdx + 1);
document.getElementById("lightbox").onclick = e => { if (e.target.id === "lightbox") closeLb(); };
document.addEventListener("keydown", e => {
  if (!document.getElementById("lightbox").classList.contains("open")) return;
  if (e.key === "Escape") closeLb();
  if (e.key === "ArrowLeft") openLb(lbIdx - 1);
  if (e.key === "ArrowRight") openLb(lbIdx + 1);
});

initFilters();
render();
</script>
</body>
</html>
"""
