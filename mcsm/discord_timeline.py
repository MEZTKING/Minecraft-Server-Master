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

import hashlib
import html
import json
import os
import re
import shutil
import urllib.parse
import urllib.request
from datetime import datetime, timezone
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
    out = {"version": 1, "channels": channels, "messages": msgs}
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
    return {
        "messages": len(msgs),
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
            req = urllib.request.Request(src_ref, headers={"User-Agent": "Mozilla/5.0 Minecraft-Server-Master/1.0"})
            part = dst_abs + ".part"
            with urllib.request.urlopen(req, timeout=20) as resp, open(part, "wb") as fh:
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
    author = author.strip() or "Unknown"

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

    return {
        "id": msg_id,
        "timestamp": iso,
        "ts_ms": ts_ms,
        "author": author,
        "channel": channel,
        "content": content,
        "attachments": attachments,
    }


def merge_messages(world_dir: str, raw_messages: list[dict], *, channel: str = "discord",
                   base_dir: str = "", download_remote: bool = True,
                   vault_backup_dir: str | None = None) -> dict:
    """Normalize, download/copy attachments locally, deduplicate, and save into ``<world>/discord/``."""
    doc = load_store(world_dir)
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
            # Keep any already-downloaded local files if the new record lacks them
            old_atts = by_id[mid].get("attachments") or []
            if len(norm["attachments"]) >= len(old_atts):
                by_id[mid] = norm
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
    raw_msgs: list[dict] = []
    if isinstance(payload, list):
        raw_msgs = payload
    elif isinstance(payload, dict):
        ch = payload.get("channel")
        if isinstance(ch, dict):
            channel = str(ch.get("name") or "discord")
        elif isinstance(ch, str) and ch.strip():
            channel = ch.strip()
        raw_msgs = list(payload.get("messages") or [])
    else:
        raise ValueError("Unsupported Discord JSON structure")
    return merge_messages(
        world_dir, raw_msgs, channel=channel, base_dir=base_dir,
        download_remote=download_remote, vault_backup_dir=vault_backup_dir,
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


def _server_timeline_context(data) -> dict:
    """Extract server moments/events & per-day recording coverage (for gap detection & side-by-side sync)."""
    if data is None:
        return {"events": [], "day_coverage": {}, "world_name": "Main_world"}

    from . import moments as mo
    world_name = (data.world or {}).get("level_name") or os.path.basename(os.path.abspath(data.root)) or "Main_world"

    # Per-day playable recording coverage: day -> {"flashback": n, "replaymod": n, "broken": n, "mc": set}
    day_cov: dict[str, dict] = {}
    for r in (data.replays or []):
        if r.start is None:
            continue
        day = r.start.astimezone(timezone.utc).strftime("%Y-%m-%d")
        slot = day_cov.setdefault(day, {"flashback": 0, "replaymod": 0, "broken": 0, "mc": set()})
        if r.mc_version:
            slot["mc"].add(r.mc_version)
        if r.unfinished or (r.raw_meta or {}).get("duration_note"):
            slot["broken"] += 1
        elif r.format == "replaymod":
            slot["replaymod"] += 1
        elif r.format == "flashback":
            slot["flashback"] += 1

    # Also use Find Moments so the timeline shows meaningful grouped moments (deaths, advancements, first joins, etc.)
    try:
        moms = mo.find_moments(data)
    except Exception:
        moms = []

    sv_events = []
    for m0 in moms:
        recs = m0.get("recordings") or []
        fmts = sorted({r.get("format") for r in recs if r.get("format")})
        sv_events.append({
            "ts_ms": int(m0["start"]),
            "day": datetime.fromtimestamp(m0["start"] / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
            "title": str(m0.get("title") or ""),
            "score": float(m0.get("score") or 0),
            "players": list(m0.get("players") or []),
            "kinds": dict(m0.get("kinds") or {}),
            "mc": str(m0.get("mc") or ""),
            "rec_count": len(recs),
            "rec_formats": fmts,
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
    return {"events": sv_events, "day_coverage": day_cov_json, "world_name": world_name}


def build_timeline_html(world_dir: str, data=None, *, out_path: str | None = None,
                        vault_backup_dir: str | None = None) -> str:
    """Build the interactive offline-ready Discord + Minecraft Server Timeline HTML page."""
    doc = load_store(world_dir)
    ctx = _server_timeline_context(data)
    msgs = list(doc.get("messages") or [])

    # Annotate each Discord message with category, nearby server events (±2 hours) & day recording coverage
    sv_events = ctx["events"]
    day_cov = ctx["day_coverage"]
    enriched_msgs = []
    for msg in msgs:
        ts = int(msg.get("ts_ms") or 0)
        day = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if ts else "unknown"
        cov = day_cov.get(day) or {"flashback": 0, "replaymod": 0, "broken": 0, "mc": [], "gap": True}
        nearby = [
            {"title": e["title"], "ts_ms": e["ts_ms"], "rec_count": e["rec_count"], "score": e["score"]}
            for e in sv_events
            if abs(e["ts_ms"] - ts) <= 2 * 3600 * 1000
        ][:6]
        cat, tags = classify_message(msg, nearby)
        gap_lbl = gap_folder_for_day(day)
        is_gap = bool(gap_lbl) or bool(cov.get("gap"))
        enriched_msgs.append({
            **msg,
            "day": day,
            "category": cat,
            "category_label": CATEGORY_LABELS.get(cat, cat),
            "tags": tags,
            "is_gap": is_gap,
            "gap_label": gap_lbl or "",
            "day_cov": cov,
            "nearby": nearby,
        })

    payload = {
        "world_name": ctx["world_name"],
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "messages": enriched_msgs,
        "server_events": sv_events,
        "day_coverage": day_cov,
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

    if vault_backup_dir:
        try:
            os.makedirs(vault_backup_dir, exist_ok=True)
            shutil.copy2(target, os.path.join(vault_backup_dir, "timeline.html"))
        except OSError:
            pass
    return target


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
  .msg-list { display: flex; flex-direction: column; gap: 12px; }
  .msg {
    background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
  }
  .msg-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; margin-bottom: 6px; }
  .author { font-weight: 700; color: var(--text); }
  .chan { color: var(--accent); font-weight: 600; }
  .time { color: var(--muted); }
  .msg-text { font-size: 14px; line-height: 1.45; white-space: pre-wrap; word-break: break-word; margin-bottom: 8px; }
  .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px; }
  .thumb {
    position: relative; border-radius: 8px; overflow: hidden; border: 1px solid var(--border);
    background: #090b10; cursor: pointer; aspect-ratio: 16 / 9; display: flex; align-items: center; justify-content: center;
  }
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
      <option value="CURATED">Curated (No Memes/GIFs)</option>
      <option value="highlight">🏆 Minecraft &amp; Highlights only</option>
      <option value="video_clip">🎬 Clips &amp; Videos only</option>
      <option value="general_image">🖼️ General Images only</option>
      <option value="meme_gif">😂 Memes &amp; GIFs only</option>
      <option value="ALL">All categories</option>
    </select>
    <select id="f-year"></select>
    <select id="f-chan"></select>
    <select id="f-author"></select>
    <select id="f-sort">
      <option value="asc">Oldest first (Chronological)</option>
      <option value="desc">Newest first</option>
    </select>
    <button id="b-img" title="Show only Discord messages that contain screenshots or clips">Screenshots only</button>
    <button id="b-gap" title="Show only days where server footage is missing (bridged by Discord!)">Missing-footage gaps only</button>
    <button id="b-near" title="Show only posts made within ±2 hours of a live Minecraft server event">Near server event</button>
    <button id="b-sv" class="active" title="Show matching Minecraft server deaths, advancements &amp; events beside Discord posts">Show server events</button>
    <input type="search" id="f-q" placeholder="Search Discord captions, authors, filenames, or server events…" />
    <button id="b-theme" title="Toggle Dark / Light mode">☀ Light</button>
  </div>
  <div class="minimap" id="minimap"></div>
</header>
<main id="root"></main>

<div id="lightbox">
  <button id="lb-close">✕ Close</button>
  <button class="lb-nav" id="lb-prev">‹</button>
  <button class="lb-nav" id="lb-next">›</button>
  <div id="lb-stage"></div>
  <div id="lb-info"></div>
  <div id="lb-sub"></div>
</div>

<script>
const DATA = __MCSM_DATA_JSON__;
const state = { cat: "CURATED", year: "ALL", chan: "ALL", author: "ALL", sort: "asc", imgOnly: false, gapOnly: false, nearOnly: false, showServer: true, q: "", limit: 25 };
let galleryItems = [];
let currentDays = [];
let currentByDay = new Map();
let currentSvByDay = new Map();
let lbIdx = 0;

window.onerror = function(msg, src, line) {
  const root = document.getElementById("root");
  if (root) root.innerHTML = `<div class="empty"><h3>Timeline render error</h3><p>${esc(msg)} (line ${line})</p></div>`;
};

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
  fy.onchange = e => { state.year = e.target.value; state.limit = 25; render(); };
  fc.onchange = e => { state.chan = e.target.value; state.limit = 25; render(); };
  fa.onchange = e => { state.author = e.target.value; state.limit = 25; render(); };
  document.getElementById("f-sort").onchange = e => { state.sort = e.target.value; state.limit = 25; render(); };
  document.getElementById("f-q").oninput = e => { state.q = e.target.value.trim().toLowerCase(); state.limit = 25; render(); };
  document.getElementById("b-img").onclick = e => { state.imgOnly = !state.imgOnly; state.limit = 25; e.target.classList.toggle("active", state.imgOnly); render(); };
  document.getElementById("b-gap").onclick = e => { state.gapOnly = !state.gapOnly; state.limit = 25; e.target.classList.toggle("active", state.gapOnly); render(); };
  document.getElementById("b-near").onclick = e => { state.nearOnly = !state.nearOnly; state.limit = 25; e.target.classList.toggle("active", state.nearOnly); render(); };
  document.getElementById("b-sv").onclick = e => { state.showServer = !state.showServer; e.target.classList.toggle("active", state.showServer); render(); };
  document.getElementById("b-theme").onclick = e => {
    const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", cur);
    e.target.textContent = cur === "dark" ? "☀ Light" : "🌙 Dark";
  };
}

function render() {
  const q = state.q;
  const msgs = DATA.messages.filter(m => {
    if (state.cat === "CURATED" && m.category === "meme_gif") return false;
    if (state.cat !== "ALL" && state.cat !== "CURATED" && m.category !== state.cat) return false;
    if (state.year !== "ALL" && !m.day.startsWith(state.year)) return false;
    if (state.chan !== "ALL" && m.channel !== state.chan) return false;
    if (state.author !== "ALL" && m.author !== state.author) return false;
    if (state.imgOnly && !(m.attachments && m.attachments.length)) return false;
    if (state.gapOnly && !m.is_gap) return false;
    if (state.nearOnly && !(m.nearby && m.nearby.length)) return false;
    if (q) {
      const hay = [m.content, m.author, m.channel, m.day, m.category_label, ...(m.attachments||[]).map(a=>a.name), ...(m.nearby||[]).map(n=>n.title)].join(" ").toLowerCase();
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

  const days = [...byDay.keys()].sort((a, b) => state.sort === "asc" ? a.localeCompare(b) : b.localeCompare(a));
  const totalShots = msgs.reduce((s, m) => s + (m.attachments || []).length, 0);
  const gapDays = days.filter(d => (DATA.day_coverage[d] || { gap: true }).gap).length;
  document.getElementById("stats").innerHTML = `
    <span class="stat">Messages: <b>${msgs.length}</b></span>
    <span class="stat">Screenshots / Clips: <b>${totalShots}</b></span>
    <span class="stat">Days: <b>${days.length}</b></span>
    <span class="stat gap">Missing-footage days bridged: <b>${gapDays}</b></span>
  `;

  // Month minimap
  const months = new Map();
  for (const d of days) {
    const ym = d.slice(0, 7);
    const cur = months.get(ym) || { count: 0, firstDay: d, gap: false };
    cur.count += byDay.get(d).length;
    if ((DATA.day_coverage[d] || { gap: true }).gap) cur.gap = true;
    months.set(ym, cur);
  }
  const mm = document.getElementById("minimap");
  mm.innerHTML = [...months.entries()].map(([ym, info]) =>
    `<span class="mm-pill ${info.gap ? 'has-gap' : ''}" data-day="${info.firstDay}">${ym} (${info.count})</span>`
  ).join("");
  mm.querySelectorAll(".mm-pill").forEach(el => {
    el.onclick = () => {
      const idx = currentDays.indexOf(el.dataset.day);
      if (idx >= state.limit) {
        state.limit = idx + 15;
        renderDays();
      }
      const target = document.getElementById("day-" + el.dataset.day);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    };
  });

  currentDays = days;
  currentByDay = byDay;
  currentSvByDay = svByDay;
  renderDays();
}

function renderDays() {
  const root = document.getElementById("root");
  galleryItems = [];
  if (!currentDays.length) {
    root.innerHTML = `<div class="empty"><h3>No Discord messages match these filters yet</h3><p>Import a Discord export JSON or screenshot folder in MCSM (Extra / Niche → Import Discord…) to populate your timeline.</p></div>`;
    return;
  }

  const visibleDays = currentDays.slice(0, state.limit);
  const cardsHtml = visibleDays.map(day => {
    const list = currentByDay.get(day).sort((a, b) => state.sort === "asc" ? a.ts_ms - b.ts_ms : b.ts_ms - a.ts_ms);
    const cov = DATA.day_coverage[day] || { flashback: 0, replaymod: 0, broken: 0, mc: [], gap: true };
    const sv = currentSvByDay.get(day) || [];
    const badges = [];
    if (cov.mc && cov.mc.length) badges.push(`<span class="badge mc">MC ${esc(cov.mc.join(", "))}</span>`);
    if (cov.flashback > 0) badges.push(`<span class="badge fb">Flashback (${cov.flashback})</span>`);
    if (cov.replaymod > 0) badges.push(`<span class="badge rm">ReplayMod (${cov.replaymod})</span>`);
    if (cov.gap) badges.push(`<span class="badge gap">Missing Footage Gap${cov.broken ? ` (${cov.broken} broken 1-tick)` : ""} — Bridged by Discord!</span>`);

    const msgHtml = list.map(m => {
      const atts = (m.attachments || []).map(a => {
        const src = a.file || a.url || "";
        const gIdx = galleryItems.length;
        galleryItems.push({ src, kind: a.kind, name: a.name, author: m.author, channel: m.channel, day, ts_ms: m.ts_ms, content: m.content, nearby: m.nearby || [] });
        if (a.kind === "video") {
          return `<div class="thumb" onclick="openLb(${gIdx})"><div class="vid-badge"><span class="vid-play">▶</span><span style="font-size:11px;opacity:.75">Click to play clip</span></div><div class="cap">▶ ${esc(a.name)}</div></div>`;
        }
        return `<div class="thumb" onclick="openLb(${gIdx})"><img src="${esc(src)}" loading="lazy" decoding="async" alt="${esc(a.name)}" /><div class="cap">${esc(a.name)}</div></div>`;
      }).join("");
      const nearHtml = (state.showServer && m.nearby && m.nearby.length)
        ? `<div class="nearby">${m.nearby.map(n => `<span>⛏ ${esc(n.title)}</span>`).join("")}</div>` : "";
      const catPill = m.category_label ? `<span class="badge mc">${esc(m.category_label)}</span>` : "";
      return `<div class="msg">
        <div class="msg-meta"><span class="author">${esc(m.author)}</span><span class="chan">#${esc(m.channel)}</span>${catPill}<span class="time">${fmtTime(m.ts_ms)}</span></div>
        ${m.content ? `<div class="msg-text">${esc(m.content)}</div>` : ""}
        ${atts ? `<div class="gallery">${atts}</div>` : ""}
        ${nearHtml}
      </div>`;
    }).join("");

    const showSvCol = state.showServer && sv.length > 0;
    const svHtml = showSvCol ? `<aside class="sv-col">
      <h3>Minecraft Server Events (${sv.length})</h3>
      ${sv.slice(0, 18).map(e => `<div class="sv-ev"><span class="sv-t">${fmtTime(e.ts_ms)}</span>${esc(e.title)}${e.rec_count > 0 ? `<span class="sv-rec">[${e.rec_count} rec]</span>` : `<span class="sv-norec">[no video]</span>`}</div>`).join("")}
    </aside>` : "";

    return `<section class="day-card" id="day-${day}">
      <div class="day-hdr"><span class="day-title">${fmtDateLong(day)} · ${day}</span><div class="badges">${badges.join("")}</div></div>
      <div class="day-body ${showSvCol ? "" : "single"}"><div class="msg-list">${msgHtml}</div>${svHtml}</div>
    </section>`;
  }).join("");

  const rem = currentDays.length - visibleDays.length;
  const moreHtml = rem > 0
    ? `<div class="load-more-wrap"><button class="load-more-btn" onclick="loadMoreDays()">Load more days (${rem} remaining — showing ${visibleDays.length} of ${currentDays.length})</button></div>`
    : "";
  root.innerHTML = cardsHtml + moreHtml;
}

function loadMoreDays() {
  state.limit += 25;
  renderDays();
}

function openLb(idx) {
  if (!galleryItems.length) return;
  lbIdx = (idx + galleryItems.length) % galleryItems.length;
  const it = galleryItems[lbIdx];
  const stage = document.getElementById("lb-stage");
  stage.innerHTML = it.kind === "video"
    ? `<video id="lb-media" src="${esc(it.src)}" controls autoplay></video>`
    : `<img id="lb-media" src="${esc(it.src)}" alt="${esc(it.name)}" />`;
  document.getElementById("lb-info").textContent = it.content || it.name;
  const near = it.nearby.length ? " · Server: " + it.nearby.map(n => n.title).slice(0, 2).join(" | ") : "";
  document.getElementById("lb-sub").textContent = `${it.author} in #${it.channel} · ${it.day} ${fmtTime(it.ts_ms)} (${lbIdx + 1}/${galleryItems.length})${near}`;
  document.getElementById("lightbox").classList.add("open");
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
