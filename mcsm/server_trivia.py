"""Selectable Server Trivia & Lore Card Studio for MCSM Montages.

Scans a world's backups, player stats, player inventories, region block entities
(books, treaties, signs, stored gear), chunk entities (named & unnamed pets),
and server logs (fallen pets, crossplay milestones) into cleanly categorized
trivia cards that the user can selectively include or exclude by category
(for example: **Pets Only**, or any custom combination of categories) or card-by-card.

Outputs:
* Live 16:9 cinema-styled card previews (PIL),
* Standalone 1080p MP4 clip with pure fade-in / fade-out transitions & optional music
  (ready to drop directly into the active Montage Project),
* 1-click append into Discord Timeline Picker / End Credits Studio (never overwriting
  existing Discord screenshot picks),
* Clean Markdown Almanac export.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import tempfile
import uuid as uuid_mod
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFont

from . import credits_montage as cm_mod
from . import discord_timeline as dt_mod
from . import ignore as ignore_mod
from . import nbt as nbt_mod
from . import progress as prog_mod

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

TRIVIA_FILE = "server_trivia_picks.json"

# (key, icon, label, accent_hex, description)
TRIVIA_CATEGORIES: tuple[tuple[str, str, str, str, str], ...] = (
    ("pets", "🐾", "Pets & Companions", "#58c994",
     "Everyone's named pets, companions & unnamed tamed totals"),
    ("fallen_pets", "🕯", "Fallen Pets Memorial", "#e59866",
     "Named pets & villagers memorialized from server logs"),
    ("named_gear", "⚔", "Named Weapons & Gear", "#7289da",
     "Custom-named swords, pickaxes, armor sets, shields & relics"),
    ("books_signs", "📜", "Books, Treaties & Signs", "#e6b450",
     "Signed written books, diplomatic treaties, RPG dialogues & iconic signs"),
    ("records", "🏆", "Server Records & Stats", "#58a6ff",
     "Playtime king, top miner, diamond king, mob slayer, horse baron & nemesis awards"),
    ("milestones", "🌍", "Server Lore & Milestones", "#c084fc",
     "World timeline, player roster, version journey & technical milestones"),
)

CATEGORY_META: dict[str, tuple[str, str, str, str]] = {
    k: (ic, lbl, col, desc) for k, ic, lbl, col, desc in TRIVIA_CATEGORIES
}

CARD_THEMES: tuple[tuple[str, str], ...] = (
    ("cinema", "Deep Forest Ink (Editorial Default)"),
    ("gallery", "Gallery Paper Light (Archival)"),
    ("gold", "Obsidian & Champagne Gold (Serif)"),
    ("midnight", "Deep Marine Architectural"),
    ("black", "Pure Black Editorial"),
)

_THEME_PALETTES: dict[str, dict[str, Any]] = {
    "cinema": {
        "bg": (13, 23, 21),
        "bg_edge": (13, 23, 21),
        "right_bg": (18, 32, 29),
        "rule": (42, 66, 60),
        "title": (244, 241, 234),
        "sub": (168, 186, 180),
        "accent": (200, 169, 106),
        "key": (244, 241, 234),
        "body": (198, 212, 206),
        "muted": (128, 150, 144),
        "bar_track": (30, 48, 44),
        "font_display": "Bahnschrift",
        "font_body": "Segoe UI",
    },
    "gallery": {
        "bg": (245, 242, 235),
        "bg_edge": (245, 242, 235),
        "right_bg": (235, 230, 219),
        "rule": (204, 198, 184),
        "title": (22, 25, 26),
        "sub": (82, 90, 88),
        "accent": (39, 92, 76),
        "key": (22, 25, 26),
        "body": (68, 76, 74),
        "muted": (118, 124, 120),
        "bar_track": (214, 208, 194),
        "font_display": "Georgia",
        "font_body": "Segoe UI",
    },
    "gold": {
        "bg": (17, 16, 20),
        "bg_edge": (17, 16, 20),
        "right_bg": (24, 22, 29),
        "rule": (64, 56, 44),
        "title": (246, 239, 224),
        "sub": (188, 176, 152),
        "accent": (217, 176, 97),
        "key": (246, 239, 224),
        "body": (212, 202, 182),
        "muted": (146, 134, 114),
        "bar_track": (42, 38, 34),
        "font_display": "Georgia",
        "font_body": "Segoe UI",
    },
    "midnight": {
        "bg": (11, 21, 35),
        "bg_edge": (11, 21, 35),
        "right_bg": (16, 30, 49),
        "rule": (38, 62, 92),
        "title": (238, 244, 252),
        "sub": (156, 182, 214),
        "accent": (106, 168, 232),
        "key": (238, 244, 252),
        "body": (196, 214, 236),
        "muted": (122, 148, 182),
        "bar_track": (28, 46, 72),
        "font_display": "Bahnschrift",
        "font_body": "Segoe UI",
    },
    "black": {
        "bg": (0, 0, 0),
        "bg_edge": (0, 0, 0),
        "right_bg": (10, 11, 14),
        "rule": (42, 44, 50),
        "title": (248, 248, 248),
        "sub": (168, 170, 176),
        "accent": (224, 224, 224),
        "key": (248, 248, 248),
        "body": (204, 206, 212),
        "muted": (128, 130, 136),
        "bar_track": (28, 30, 34),
        "font_display": "Bahnschrift",
        "font_body": "Segoe UI",
    },
}


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def trivia_picks_path(world_dir: str) -> str:
    wdir = dt_mod.resolve_world_dir(world_dir)
    return os.path.join(wdir, TRIVIA_FILE)


FONT_CHOICES: tuple[str, ...] = (
    "(Theme Default)",
    "Bahnschrift",
    "Georgia",
    "Segoe UI",
    "Cambria",
    "Trebuchet MS",
    "Calibri",
    "Times New Roman",
    "Arial",
    "Consolas",
)

INTRO_LAYOUT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("centered", "Centered Cinema Title"),
    ("editorial_left", "Architectural Left-Anchored"),
    ("lower_third", "Lower-Third Over Scenery"),
)

CREDITS_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("scroll", "Classic Movie Scrolling Roll"),
    ("card", "Clean Editorial Fade Card"),
)


def default_style_overrides() -> dict[str, str]:
    return {
        "bg_color": "",
        "right_bg_color": "",
        "accent_color": "",
        "title_color": "",
        "body_color": "",
        "font_display": "",
        "font_body": "",
    }


def default_movie_intro(world_name: str = "Main_world") -> dict[str, Any]:
    return {
        "enabled": True,
        "title": world_name,
        "subtitle": "A Server Chronicle",
        "credit_line": "Produced with Minecraft Server Master",
        "year_line": "2025 · 2026",
        "layout": "centered",
        "hold_sec": 5.0,
        "bg_image": "",
        "bg_dim_pct": 62,
        "letterbox": True,
    }


def default_credits_script(world_name: str = "Main_world", players: list[str] | None = None,
                           named_pets: int = 0) -> str:
    pl_list = list(players or [])
    lines: list[str] = [
        "[THE CAST]",
    ]
    if pl_list:
        for nm in pl_list:
            lines.append(f"Player :: {nm}")
    else:
        lines.append("Featuring :: Everyone who built this world")
    lines.extend([
        "",
        "[PRODUCTION]",
        f"World :: {world_name}",
        "Directed & Edited by :: You",
        "Camera & Archive :: Flashback & ReplayMod",
    ])
    if named_pets > 0:
        lines.extend([
            "",
            "[COMPANIONS]",
            f"Co-Starring :: {named_pets} Named Server Companions",
        ])
    lines.extend([
        "",
        "[SPECIAL THANKS]",
        "To every builder, explorer, and late-night voice call",
    ])
    return "\n".join(lines)


def default_movie_credits(world_name: str = "Main_world", players: list[str] | None = None,
                          named_pets: int = 0) -> dict[str, Any]:
    return {
        "enabled": True,
        "mode": "scroll",
        "title": world_name,
        "subtitle": "Thank you for watching",
        "closing_note": "Until the next chapter.",
        "duration_sec": 20.0,
        "bg_image": "",
        "bg_dim_pct": 78,
        "letterbox": False,
        "lines": default_credits_script(world_name, players=players, named_pets=named_pets),
    }


def default_trivia_deck(world_name: str = "Main_world") -> dict[str, Any]:
    return {
        "version": 1,
        "world_name": world_name,
        "updated_utc": "",
        "theme": "cinema",
        "fps": 30,
        "fade_sec": 0.75,
        "gap_sec": 0.25,
        "music_path": "",
        "music_start_sec": 0.0,
        "normalize_audio": True,
        "style_overrides": default_style_overrides(),
        "intro": default_movie_intro(world_name),
        "credits": default_movie_credits(world_name),
        "pet_owner_overrides": {},
        "pets_catalog": [],
        "unnamed_tamed": {},
        "categories_enabled": {k: True for k, *_ in TRIVIA_CATEGORIES},
        "cards": [],
    }


def load_trivia_deck(world_dir: str, *, world_name: str = "") -> dict[str, Any]:
    wdir = dt_mod.resolve_world_dir(world_dir)
    wname = world_name or os.path.basename(wdir.rstrip("\\/")) or "Main_world"
    deck = default_trivia_deck(wname)
    p = trivia_picks_path(wdir)
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                for k in ("theme", "fps", "fade_sec", "gap_sec", "music_path",
                          "music_start_sec", "normalize_audio", "updated_utc", "world_name"):
                    if k in raw and raw[k] is not None:
                        deck[k] = raw[k]
                if isinstance(raw.get("style_overrides"), dict):
                    deck["style_overrides"].update({
                        k: str(v or "") for k, v in raw["style_overrides"].items()
                        if k in deck["style_overrides"]
                    })
                if isinstance(raw.get("intro"), dict):
                    deck["intro"].update({k: v for k, v in raw["intro"].items() if v is not None})
                if isinstance(raw.get("credits"), dict):
                    deck["credits"].update({k: v for k, v in raw["credits"].items() if v is not None})
                if isinstance(raw.get("pet_owner_overrides"), dict):
                    deck["pet_owner_overrides"] = {
                        str(k).strip().lower(): str(v).strip()
                        for k, v in raw["pet_owner_overrides"].items()
                        if str(k).strip() and str(v).strip()
                    }
                if isinstance(raw.get("pets_catalog"), list):
                    deck["pets_catalog"] = [x for x in raw["pets_catalog"] if isinstance(x, dict)]
                if isinstance(raw.get("unnamed_tamed"), dict):
                    deck["unnamed_tamed"] = dict(raw["unnamed_tamed"])
                cats = raw.get("categories_enabled")
                if isinstance(cats, dict):
                    for ck, *_ in TRIVIA_CATEGORIES:
                        if ck in cats:
                            deck["categories_enabled"][ck] = bool(cats[ck])
                cards = [c for c in (raw.get("cards") or []) if isinstance(c, dict)]
                deck["cards"] = cards
        except (OSError, ValueError):
            pass
    return deck


def save_trivia_deck(world_dir: str, deck: dict[str, Any]) -> str:
    p = trivia_picks_path(world_dir)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out = dict(deck)
    out["version"] = 1
    out["updated_utc"] = datetime.now(timezone.utc).isoformat()
    part = p + ".part"
    with open(part, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    os.replace(part, p)
    return p


def merge_scanned_cards(deck: dict[str, Any], scanned_cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge freshly scanned cards into *deck*, preserving category picks, toggles, edits, and custom cards."""
    cats_en = dict(deck.get("categories_enabled") or {})
    for ck, *_ in TRIVIA_CATEGORIES:
        cats_en.setdefault(ck, True)

    old_by_id: dict[str, dict[str, Any]] = {}
    custom_cards: list[dict[str, Any]] = []
    for c in (deck.get("cards") or []):
        if c.get("custom"):
            custom_cards.append(dict(c))
        elif c.get("id"):
            old_by_id[str(c["id"])] = c

    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for sc in scanned_cards:
        cid = str(sc.get("id") or "")
        cat = str(sc.get("category") or "milestones")
        prev = old_by_id.get(cid)
        card = dict(sc)
        if prev:
            card["enabled"] = bool(prev.get("enabled", cats_en.get(cat, True)))
            card["hold_sec"] = float(prev.get("hold_sec") or sc.get("hold_sec") or 5.5)
            if prev.get("edited"):
                for fld in ("kicker", "title", "subtitle", "lines", "footer"):
                    if fld in prev:
                        card[fld] = prev[fld]
                card["edited"] = True
        else:
            card["enabled"] = bool(cats_en.get(cat, True))
        merged.append(card)
        seen_ids.add(cid)

    # Keep any user-added custom cards at the end
    for cc in custom_cards:
        if cc.get("id") not in seen_ids:
            merged.append(cc)

    out = dict(deck)
    out["categories_enabled"] = cats_en
    out["cards"] = merged
    return out


# ---------------------------------------------------------------------------
# Fast World Backup NBT / Stats / Logs Extractors
# ---------------------------------------------------------------------------

def _unwrap_text(val: Any) -> str:
    """Decode Minecraft JSON text components or compound text tags into clean plain text."""
    if val is None:
        return ""
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("{") or s.startswith("[") or (s.startswith('"') and s.endswith('"')):
            try:
                parsed = json.loads(s)
                return _unwrap_text(parsed)
            except Exception:
                pass
        return re.sub(r"§.", "", s).strip()
    if isinstance(val, dict):
        parts: list[str] = []
        if "raw" in val and isinstance(val["raw"], (str, dict, list)):
            parts.append(_unwrap_text(val["raw"]))
        elif "text" in val:
            parts.append(str(val["text"]))
        elif "translate" in val:
            parts.append(str(val["translate"]))
        for ex in (val.get("extra") or []):
            t = _unwrap_text(ex)
            if t:
                parts.append(t)
        return re.sub(r"§.", "", "".join(parts)).strip()
    if isinstance(val, list):
        return "".join(_unwrap_text(x) for x in val).strip()
    return str(val).strip()


def _uuid_from_int_array(arr: Any) -> str:
    if isinstance(arr, (list, tuple)) and len(arr) == 4:
        try:
            raw = struct.pack(">4i", *[int(x) for x in arr])
            return str(uuid_mod.UUID(bytes=raw))
        except Exception:
            return ""
    if isinstance(arr, str) and len(arr) >= 32:
        try:
            return str(uuid_mod.UUID(arr))
        except Exception:
            return arr.lower()
    return ""


def _find_backup_roots(world_dir: str) -> list[tuple[str, str]]:
    """Return chronologically sorted ``(label, world_root_path)`` pairs."""
    wdir = dt_mod.resolve_world_dir(world_dir)
    found: list[tuple[str, str]] = []
    bdir = os.path.join(wdir, "backups")
    if os.path.isdir(bdir):
        for name in sorted(os.listdir(bdir)):
            sub = os.path.join(bdir, name)
            if not os.path.isdir(sub):
                continue
            # Check sub or nested world folder inside sub
            if os.path.isfile(os.path.join(sub, "level.dat")) or os.path.isdir(os.path.join(sub, "dimensions")) or os.path.isdir(os.path.join(sub, "region")):
                found.append((name, sub))
            else:
                for ch in sorted(os.listdir(sub)):
                    cand = os.path.join(sub, ch)
                    if os.path.isdir(cand) and (
                        os.path.isfile(os.path.join(cand, "level.dat"))
                        or os.path.isdir(os.path.join(cand, "dimensions"))
                        or os.path.isdir(os.path.join(cand, "region"))
                    ):
                        found.append((name, cand))
                        break
    if not found and (
        os.path.isfile(os.path.join(wdir, "level.dat"))
        or os.path.isdir(os.path.join(wdir, "dimensions"))
        or os.path.isdir(os.path.join(wdir, "region"))
    ):
        found.append((os.path.basename(wdir) or "world", wdir))
    return found


def _dim_dirs(backup_root: str, kind: str) -> list[tuple[str, str]]:
    """Return ``(dim_label, dir_path)`` for ``kind`` in ``('entities', 'region')``."""
    out: list[tuple[str, str]] = []
    # Modern MC 26.x layout
    dim_base = os.path.join(backup_root, "dimensions", "minecraft")
    if os.path.isdir(dim_base):
        for dname, lbl in (("overworld", "Overworld"), ("the_nether", "Nether"), ("the_end", "End")):
            p = os.path.join(dim_base, dname, kind)
            if os.path.isdir(p):
                out.append((lbl, p))
        if out:
            return out
    # Legacy MC 1.21 layout
    for sub, lbl in ((kind, "Overworld"), (os.path.join("DIM-1", kind), "Nether"), (os.path.join("DIM1", kind), "End")):
        p = os.path.join(backup_root, sub)
        if os.path.isdir(p):
            out.append((lbl, p))
    return out


def _build_uuid_name_map(world_dir: str, backups: list[tuple[str, str]], data: Any = None) -> dict[str, str]:
    """Map lowercase hyphenated UUID strings to player names from all available local sources."""
    umap: dict[str, str] = {}
    if data is not None:
        try:
            for p in getattr(data, "players", None) or []:
                uid = str(getattr(p, "uuid", "") or "").strip().lower()
                nm = str(getattr(p, "name", "") or "").strip()
                if uid and nm:
                    umap[uid] = nm
        except Exception:
            pass
        try:
            names_dict = getattr(data, "player_names", None) or {}
            if isinstance(names_dict, dict):
                for uid, nm in names_dict.items():
                    if uid and nm:
                        umap[str(uid).strip().lower()] = str(nm).strip()
        except Exception:
            pass

    wdir = dt_mod.resolve_world_dir(world_dir)
    candidates = [
        os.path.join(wdir, "usercache.json"),
        os.path.join(wdir, "players.json"),
    ]
    for _lbl, broot in reversed(backups):
        candidates.append(os.path.join(broot, "usercache.json"))
        candidates.append(os.path.join(os.path.dirname(broot), "usercache.json"))

    for cp in candidates:
        if not os.path.isfile(cp):
            continue
        try:
            with open(cp, encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, list):
                for row in raw:
                    if isinstance(row, dict) and row.get("uuid") and row.get("name"):
                        umap.setdefault(str(row["uuid"]).strip().lower(), str(row["name"]).strip())
            elif isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, str) and len(k) >= 32:
                        umap.setdefault(k.strip().lower(), v.strip())
                    elif isinstance(v, dict) and v.get("name"):
                        umap.setdefault(k.strip().lower(), str(v["name"]).strip())
        except Exception:
            pass

    # Also check Flashback / ServerReplay recordings metadata or world summary cache if present
    cache_dir = os.path.join(wdir, ".mcsm_cache")
    if os.path.isdir(cache_dir):
        for fn in os.listdir(cache_dir):
            if fn.endswith(".json"):
                try:
                    with open(os.path.join(cache_dir, fn), encoding="utf-8") as fh:
                        txt = fh.read(120000)
                    for m in re.finditer(r'"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"\s*:\s*"([A-Za-z0-9_]{2,20})"', txt, re.I):
                        umap.setdefault(m.group(1).lower(), m.group(2))
                except Exception:
                    pass
    return umap


def _load_known_bases(world_dir: str) -> list[tuple[str, float, float, str]]:
    """Return ``(player_name, x, z, dim)`` from ``build_cameras.json`` if present."""
    wdir = dt_mod.resolve_world_dir(world_dir)
    bp = os.path.join(wdir, "build_cameras.json")
    out: list[tuple[str, float, float, str]] = []
    if os.path.isfile(bp):
        try:
            with open(bp, encoding="utf-8") as fh:
                doc = json.load(fh)
            builds = doc.get("builds") if isinstance(doc, dict) else (doc if isinstance(doc, list) else [])
            for b in builds or []:
                if not isinstance(b, dict):
                    continue
                pl = str(b.get("player") or b.get("builder") or "").strip()
                dim = str(b.get("dimension") or b.get("dim") or "Overworld")
                try:
                    raw_x = b.get("center_x") if b.get("center_x") is not None else b.get("x")
                    raw_z = b.get("center_z") if b.get("center_z") is not None else b.get("z")
                    if raw_x is None or raw_z is None:
                        continue
                    x = float(raw_x)
                    z = float(raw_z)
                except (TypeError, ValueError):
                    continue
                if pl:
                    out.append((pl, x, z, dim))
        except Exception:
            pass
    return out


def _iter_mca_chunks(mca_path: str, prefilter_needles: tuple[bytes, ...]) -> list[dict[str, Any]]:
    """Yield decoded NBT dicts for chunks inside *mca_path* whose raw payload contains any needle."""
    out: list[dict[str, Any]] = []
    try:
        size = os.path.getsize(mca_path)
        if size < 8192:
            return out
        with open(mca_path, "rb") as fh:
            header = fh.read(4096)
            for idx in range(1024):
                off_val = struct.unpack(">I", header[idx * 4:idx * 4 + 4])[0]
                sec_off = off_val >> 8
                sec_cnt = off_val & 0xFF
                if sec_off < 2 or sec_cnt == 0:
                    continue
                byte_off = sec_off * 4096
                if byte_off + 5 >= size:
                    continue
                fh.seek(byte_off)
                hdr = fh.read(5)
                if len(hdr) < 5:
                    continue
                length, comp = struct.unpack(">IB", hdr)
                if length <= 1 or length > 8 * 1024 * 1024:
                    continue
                payload = fh.read(length - 1)
                try:
                    if comp == 2:
                        raw = zlib.decompress(payload)
                    elif comp == 1:
                        raw = gzip.decompress(payload)
                    elif comp == 3:
                        raw = payload
                    else:
                        continue
                except Exception:
                    continue
                if prefilter_needles and not any(nd in raw for nd in prefilter_needles):
                    continue
                try:
                    root = nbt_mod.loads(raw)
                    if isinstance(root, dict):
                        out.append(root)
                except Exception:
                    continue
    except OSError:
        pass
    return out


def _load_ignored_sets(umap: dict[str, str] | None = None, data: Any = None) -> tuple[set[str], set[str]]:
    """Return ``(ignored_names_lower, ignored_uuids_no_hyphen_lower)`` from MCSM's Ignore Players list."""
    items = ignore_mod.load()
    ign_names, ign_uuids = ignore_mod.names_of(items) if items else (set(), set())
    if data is not None:
        for nm in (getattr(data, "ignored", None) or []):
            if nm:
                ign_names.add(str(nm).strip().lower())
    if umap:
        for uid, nm in umap.items():
            uid_c = str(uid).replace("-", "").strip().lower()
            nm_c = str(nm).strip().lower()
            if nm_c in ign_names or uid_c in ign_uuids:
                if nm_c:
                    ign_names.add(nm_c)
                if uid_c:
                    ign_uuids.add(uid_c)
    return ign_names, ign_uuids


def _is_ignored_player(name: str, uid: str, ign_names: set[str], ign_uuids: set[str]) -> bool:
    if name and str(name).strip().lower() in ign_names:
        return True
    if uid and str(uid).replace("-", "").strip().lower() in ign_uuids:
        return True
    return False


def deck_contains_ignored_players(deck: dict[str, Any]) -> bool:
    """Return True if any card or credits script in *deck* still mentions a currently ignored player."""
    ign_names, _ign_uuids = _load_ignored_sets()
    if not ign_names:
        return False
    pats = [re.compile(rf"(?<![A-Za-z0-9_]){re.escape(nm)}(?![A-Za-z0-9_])", re.I) for nm in ign_names if nm]
    for c in (deck.get("cards") or []):
        blob = " ".join([
            str(c.get("id") or ""),
            str(c.get("title") or ""),
            str(c.get("subtitle") or ""),
            " ".join(str(x) for x in (c.get("lines") or [])),
        ])
        if any(p.search(blob) for p in pats):
            return True
    cred_txt = str((deck.get("credits") or {}).get("lines") or "")
    if any(p.search(cred_txt) for p in pats):
        return True
    return False


def strip_ignored_from_credits_script(script: str) -> str:
    """Remove any lines mentioning an ignored player from an End Credits roll script."""
    ign_names, _ign_uuids = _load_ignored_sets()
    if not ign_names:
        return script
    pats = [re.compile(rf"(?<![A-Za-z0-9_]){re.escape(nm)}(?![A-Za-z0-9_])", re.I) for nm in ign_names if nm]
    kept = [ln for ln in (script or "").splitlines() if not any(p.search(ln) for p in pats)]
    return "\n".join(kept)


def _scan_stats(
    latest_backup: str,
    umap: dict[str, str],
    ign_names: set[str] | None = None,
    ign_uuids: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Scan ``players/stats/*.json`` (MC 26.x) or ``stats/*.json`` (legacy), respecting Ignore Players."""
    sdir = os.path.join(latest_backup, "players", "stats")
    if not os.path.isdir(sdir):
        sdir = os.path.join(latest_backup, "stats")
    if not os.path.isdir(sdir):
        return {}

    ig_n = ign_names or set()
    ig_u = ign_uuids or set()
    results: dict[str, dict[str, Any]] = {}
    for fn in sorted(os.listdir(sdir)):
        if not fn.endswith(".json"):
            continue
        uid = fn[:-5].strip().lower()
        name = umap.get(uid) or uid[:8]
        if _is_ignored_player(name, uid, ig_n, ig_u):
            continue
        try:
            with open(os.path.join(sdir, fn), encoding="utf-8") as fh:
                doc = json.load(fh)
        except Exception:
            continue
        st = doc.get("stats") if isinstance(doc, dict) else {}
        if not isinstance(st, dict):
            continue
        cust = st.get("minecraft:custom") or {}
        mined = st.get("minecraft:mined") or {}
        used = st.get("minecraft:used") or {}
        killed_by = st.get("minecraft:killed_by") or {}

        play_ticks = int(cust.get("minecraft:play_time") or cust.get("minecraft:play_one_minute") or 0)
        play_h = round(play_ticks / 72000.0, 1)
        if play_h <= 0.05 and int(cust.get("minecraft:deaths") or 0) == 0 and sum(int(v) for v in mined.values()) == 0:
            continue

        top_nem = "None"
        if killed_by:
            nk, nv = max(killed_by.items(), key=lambda kv: int(kv[1]))
            top_nem = f"{nk.replace('minecraft:', '').replace('_', ' ').title()} ({int(nv)}×)"

        dia = int(mined.get("minecraft:diamond_ore") or 0) + int(mined.get("minecraft:deepslate_diamond_ore") or 0)
        debris = int(mined.get("minecraft:ancient_debris") or 0)
        blocks_mined = sum(int(v) for v in mined.values())
        blocks_placed = sum(int(v) for k, v in used.items() if not any(
            k.endswith(suf) for suf in ("_pickaxe", "_axe", "_shovel", "_hoe", "_sword", "bow", "rod", "shears", "potion", "food", "apple", "bread", "beef", "porkchop", "chicken", "mutton", "carrot", "potato", "bucket", "ender_pearl", "firework_rocket", "bone_meal")
        ))
        results[name] = {
            "play_hours": play_h,
            "deaths": int(cust.get("minecraft:deaths") or 0),
            "mob_kills": int(cust.get("minecraft:mob_kills") or 0),
            "player_kills": int(cust.get("minecraft:player_kills") or 0),
            "blocks_mined": blocks_mined,
            "blocks_placed": blocks_placed,
            "diamonds": dia,
            "ancient_debris": debris,
            "trades": int(cust.get("minecraft:traded_with_villager") or 0),
            "fish": int(cust.get("minecraft:fish_caught") or 0),
            "bred": int(cust.get("minecraft:animals_bred") or 0),
            "jumps": int(cust.get("minecraft:jump") or 0),
            "walk_km": round((int(cust.get("minecraft:walk_one_cm") or 0) + int(cust.get("minecraft:sprint_one_cm") or 0)) / 100000.0, 1),
            "boat_km": round(int(cust.get("minecraft:boat_one_cm") or 0) / 100000.0, 1),
            "horse_km": round(int(cust.get("minecraft:horse_one_cm") or 0) / 100000.0, 1),
            "top_nemesis": top_nem,
        }
    return results


def _extract_item_info(item: dict[str, Any], owner: str, location: str,
                       gear_out: list[dict[str, Any]], books_out: list[dict[str, Any]]) -> None:
    if not isinstance(item, dict):
        return
    iid = str(item.get("id") or "").replace("minecraft:", "")
    comps = item.get("components") if isinstance(item.get("components"), dict) else {}
    tag = item.get("tag") if isinstance(item.get("tag"), dict) else {}

    # Recurse into bundles / shulkers
    bundle_items = comps.get("minecraft:bundle_contents") or []
    if isinstance(bundle_items, list):
        for sub in bundle_items:
            _extract_item_info(sub, owner, f"{location} (Bundle)", gear_out, books_out)
    cont_items = comps.get("minecraft:container") or []
    if isinstance(cont_items, list):
        for slot_wrap in cont_items:
            if isinstance(slot_wrap, dict) and isinstance(slot_wrap.get("item"), dict):
                _extract_item_info(slot_wrap["item"], owner, f"{location} (Container)", gear_out, books_out)

    # Written / Writable Books
    if iid in ("written_book", "writable_book"):
        wbc = comps.get("minecraft:written_book_content") or comps.get("minecraft:writable_book_content") or {}
        title = ""
        author = ""
        pages: list[str] = []
        if isinstance(wbc, dict) and wbc:
            title = _unwrap_text(wbc.get("title")) or _unwrap_text(comps.get("minecraft:custom_name"))
            author = str(wbc.get("author") or "").strip()
            for pg in (wbc.get("pages") or []):
                txt = _unwrap_text(pg)
                if txt:
                    pages.append(txt)
        elif tag:
            title = _unwrap_text(tag.get("title"))
            author = str(tag.get("author") or "").strip()
            for pg in (tag.get("pages") or []):
                txt = _unwrap_text(pg)
                if txt:
                    pages.append(txt)
        if pages and any(len(p.strip()) > 3 for p in pages):
            books_out.append({
                "title": title or "(Book & Quill)",
                "author": author or owner or "Unsigned",
                "location": location,
                "pages": pages,
            })
        return

    # Custom-named weapons, tools, armor & notable relics
    cname = _unwrap_text(comps.get("minecraft:custom_name"))
    if not cname and isinstance(tag.get("display"), dict):
        cname = _unwrap_text(tag["display"].get("Name"))
    if not cname:
        return

    # Extract enchantments cleanly
    ench_parts: list[str] = []
    ench_comp = comps.get("minecraft:enchantments")
    if isinstance(ench_comp, dict):
        levels = ench_comp.get("levels") if isinstance(ench_comp.get("levels"), dict) else ench_comp
        for ek, ev in levels.items():
            if isinstance(ev, (int, float)):
                ench_parts.append(f"{str(ek).replace('minecraft:', '').replace('_', ' ').title()} {int(ev)}")
    gear_out.append({
        "owner": owner,
        "name": cname,
        "item": iid,
        "location": location,
        "enchants": ", ".join(sorted(ench_parts)),
    })


def _scan_playerdata(
    latest_backup: str,
    umap: dict[str, str],
    ign_names: set[str] | None = None,
    ign_uuids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[tuple[str, float, float, str]]]:
    """Scan player inventories/equipped/ender chests for named gear, books, and player positions."""
    pdir = os.path.join(latest_backup, "players", "data")
    if not os.path.isdir(pdir):
        pdir = os.path.join(latest_backup, "playerdata")
    if not os.path.isdir(pdir):
        return [], [], []

    ig_n = ign_names or set()
    ig_u = ign_uuids or set()
    gear: list[dict[str, Any]] = []
    books: list[dict[str, Any]] = []
    positions: list[tuple[str, float, float, str]] = []
    for fn in sorted(os.listdir(pdir)):
        if not fn.endswith(".dat"):
            continue
        uid = fn[:-4].strip().lower()
        owner = umap.get(uid) or uid[:8]
        if _is_ignored_player(owner, uid, ig_n, ig_u):
            continue
        try:
            root = nbt_mod.load(os.path.join(pdir, fn))
        except Exception:
            continue
        if not isinstance(root, dict):
            continue
        pos = root.get("Pos")
        dim_raw = str(root.get("Dimension") or "minecraft:overworld")
        dim_lbl = "Nether" if "nether" in dim_raw else ("End" if "the_end" in dim_raw else "Overworld")
        if isinstance(pos, list) and len(pos) == 3:
            try:
                positions.append((owner, float(pos[0]), float(pos[2]), dim_lbl))
            except Exception:
                pass
        for inv_key, loc_lbl in (("Inventory", "Inventory"), ("EnderItems", "Ender Chest")):
            for it in (root.get(inv_key) or []):
                _extract_item_info(it, owner, f"{owner}'s {loc_lbl}", gear, books)
        eq = root.get("equipment")
        if isinstance(eq, dict):
            for slot, it in eq.items():
                _extract_item_info(it, owner, f"{owner}'s Equipped ({slot})", gear, books)
    return gear, books, positions


def _pluralize_mob(name: str, count: int) -> str:
    s = name.replace("_", " ").strip()
    if count == 1:
        return s
    low = s.lower()
    if low.endswith("wolf"):
        return s[:-1] + "ves"
    if low.endswith("sheep") or low.endswith("cod") or low.endswith("salmon"):
        return s
    if low.endswith(("s", "x", "z", "ch", "sh")):
        return s + "es"
    if low.endswith("y") and len(s) > 1 and low[-2] not in "aeiou":
        return s[:-1] + "ies"
    return s + "s"


def _nearest_owner(x: float, z: float, dim: str, bases: list[tuple[str, float, float, str]]) -> str:
    best_pl = ""
    best_d = 9e18
    for pl, bx, bz, bdim in bases:
        if bdim.lower() == dim.lower():
            d = math.hypot(x - bx, z - bz)
            limit = 950.0
        elif dim.lower() == "nether" and bdim.lower() == "overworld":
            # Overworld base -> Nether portal equivalent (1/8 scale)
            d = math.hypot(x - (bx / 8.0), z - (bz / 8.0))
            limit = 160.0
        else:
            continue
        if d < best_d and d <= limit:
            best_d = d
            best_pl = pl
    return best_pl


def _infer_owner_from_name(pet_name: str, known_players: list[str]) -> str:
    """Match explicit possessive clues like \"Human's Boat\" -> D_HumanCrafter."""
    low = (pet_name or "").lower()
    if not low:
        return ""
    for pl in known_players:
        pl_l = pl.lower()
        # Exact username or clear possessive prefix (e.g. "human's" -> D_HumanCrafter)
        if re.search(rf"\b{re.escape(pl_l)}(?:'s|s)?\b", low):
            return pl
        for tok in re.split(r"[_\s]+", pl_l):
            if len(tok) >= 5 and re.search(rf"\b{re.escape(tok)}'s\b", low):
                return pl
    return ""


def _find_earliest_pet_positions(
    backups: list[tuple[str, str]],
    target_names_lower: set[str],
) -> dict[str, tuple[str, int, int, str]]:
    """Fast scan of earlier backups (byte pre-filtered by pet name!) to find where untamed pets first appeared."""
    if not backups or not target_names_lower or len(backups) <= 1:
        return {}
    needles = tuple(nm.encode("utf-8") for nm in target_names_lower if len(nm) >= 3)
    if not needles:
        return {}
    # Sample up to 6 chronological earlier backups (earliest + evenly spaced) so scan stays <1.5s!
    earlier = backups[:-1]
    if len(earlier) > 6:
        step = (len(earlier) - 1) / 5.0
        sampled = [earlier[int(round(i * step))] for i in range(6)]
    else:
        sampled = earlier

    found: dict[str, tuple[str, int, int, str]] = {}
    remaining = set(target_names_lower)
    for lbl, broot in sampled:
        if not remaining:
            break
        rem_needles = tuple(nm.encode("utf-8") for nm in remaining if len(nm) >= 3)
        rem_needles_cap = tuple(nm.title().encode("utf-8") for nm in remaining if len(nm) >= 3)
        all_nd = rem_needles + rem_needles_cap
        for dim_lbl, edir in _dim_dirs(broot, "entities"):
            for fn in os.listdir(edir):
                if not fn.endswith(".mca"):
                    continue
                for ch in _iter_mca_chunks(os.path.join(edir, fn), all_nd):
                    for ent in (ch.get("Entities") or []):
                        if not isinstance(ent, dict):
                            continue
                        cname = _unwrap_text(ent.get("CustomName"))
                        cl = cname.lower() if cname else ""
                        if cl in remaining:
                            pos = ent.get("Pos") or [0, 0, 0]
                            try:
                                px, pz = int(round(float(pos[0]))), int(round(float(pos[2])))
                            except Exception:
                                px, pz = 0, 0
                            found[cl] = (dim_lbl, px, pz, lbl[:10])
                            remaining.discard(cl)
    return found


def _scan_pets(
    latest_backup: str,
    umap: dict[str, str],
    bases: list[tuple[str, float, float, str]],
    ign_names: set[str] | None = None,
    ign_uuids: set[str] | None = None,
    backups: list[tuple[str, str]] | None = None,
    pet_owner_overrides: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    """Fast scan of chunk ``entities/*.mca`` using exact Owner UUID -> manual override -> earliest backup -> name clue -> nearest base."""
    named_pets: list[dict[str, Any]] = []
    unnamed_tamed: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    ig_n = ign_names or set()
    ig_u = ign_uuids or set()
    ov_map = {str(k).strip().lower(): str(v).strip() for k, v in (pet_owner_overrides or {}).items()}
    known_players = sorted({b[0] for b in bases} | {nm for nm in umap.values() if not _is_ignored_player(nm, "", ig_n, ig_u)})

    pet_needles = (b"CustomName", b"Owner", b"Tame")
    for dim_lbl, edir in _dim_dirs(latest_backup, "entities"):
        for fn in sorted(os.listdir(edir)):
            if not fn.endswith(".mca"):
                continue
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("Server Trivia scan cancelled.")
            chunks = _iter_mca_chunks(os.path.join(edir, fn), pet_needles)
            for ch in chunks:
                for ent in (ch.get("Entities") or []):
                    if not isinstance(ent, dict):
                        continue
                    eid = str(ent.get("id") or "").replace("minecraft:", "")
                    cname = _unwrap_text(ent.get("CustomName"))
                    owner_uid = _uuid_from_int_array(ent.get("Owner"))
                    owner_name = umap.get(owner_uid.lower(), "") if owner_uid else ""
                    if _is_ignored_player(owner_name, owner_uid, ig_n, ig_u):
                        continue
                    pos = ent.get("Pos") or [0, 0, 0]
                    try:
                        px, py, pz = int(round(float(pos[0]))), int(round(float(pos[1]))), int(round(float(pos[2])))
                    except Exception:
                        px, py, pz = 0, 0, 0

                    if cname:
                        if eid in ("item", "text_display", "block_display", "item_display", "armor_stand", "item_frame", "glow_item_frame", "interaction"):
                            continue
                        if owner_name:
                            src_lbl = "Exact UUID"
                        else:
                            owner_name = _infer_owner_from_name(cname, known_players)
                            src_lbl = "Name Clue" if owner_name else ""
                            if not owner_name:
                                owner_name = _nearest_owner(px, pz, dim_lbl, bases)
                                src_lbl = "Inferred (Base)" if owner_name else "Unassigned"
                        if _is_ignored_player(owner_name, owner_uid, ig_n, ig_u):
                            continue
                        named_pets.append({
                            "name": cname,
                            "type": eid.replace("_", " ").title(),
                            "raw_type": eid,
                            "owner": owner_name or "Unassigned",
                            "owner_source": src_lbl or "Inferred (Base)",
                            "dim": dim_lbl,
                            "pos": [px, py, pz],
                        })
                    elif owner_uid and eid in ("wolf", "cat", "parrot", "horse", "donkey", "mule", "llama", "camel", "skeleton_horse", "nautilus", "happy_ghast"):
                        pl = umap.get(owner_uid.lower()) or owner_name or owner_uid[:8]
                        if not _is_ignored_player(pl, owner_uid, ig_n, ig_u):
                            unnamed_tamed[pl][eid] += 1

    # Upgrade untamed / base-inferred non-villager pets using First-Appearance Backup Location!
    inferred_names = {
        p["name"].lower() for p in named_pets
        if p["raw_type"] != "villager" and p["owner_source"] == "Inferred (Base)"
    }
    if backups and inferred_names:
        earliest_pos = _find_earliest_pet_positions(backups, inferred_names)
        for p in named_pets:
            if p["raw_type"] != "villager" and p["owner_source"] == "Inferred (Base)":
                ep = earliest_pos.get(p["name"].lower())
                if ep:
                    edim, epx, epz, edate = ep
                    e_owner = _nearest_owner(epx, epz, edim, bases)
                    if e_owner and not _is_ignored_player(e_owner, "", ig_n, ig_u):
                        if e_owner != p["owner"]:
                            p["owner"] = e_owner
                            p["owner_source"] = f"First Backup ({edate})"
                        else:
                            p["owner_source"] = f"Base & First Backup ({edate})"

    # Apply any explicit user manual overrides last (always highest priority!)
    for p in named_pets:
        ov = ov_map.get(f"{p['name'].lower()}|{p['raw_type']}") or ov_map.get(p["name"].lower())
        if ov:
            p["owner"] = ov
            p["owner_source"] = "Manual Override"

    return named_pets, {k: dict(v) for k, v in unnamed_tamed.items()}


def build_pet_cards(
    wname: str,
    named_pets: list[dict[str, Any]],
    unnamed_tamed: dict[str, dict[str, int]],
    pet_owner_overrides: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Build the categorized Pets & Companions trivia cards from *named_pets* + *unnamed_tamed* + overrides."""
    ov_map = {str(k).strip().lower(): str(v).strip() for k, v in (pet_owner_overrides or {}).items()}
    footer = f"{wname}  ·  Server Trivia"

    pets_by_owner: dict[str, list[dict[str, Any]]] = defaultdict(list)
    vils_by_owner: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for raw_p in named_pets:
        p = dict(raw_p)
        ov = ov_map.get(f"{str(p.get('name') or '').lower()}|{str(p.get('raw_type') or '').lower()}") or ov_map.get(str(p.get("name") or "").lower())
        if ov:
            p["owner"] = ov
            p["owner_source"] = "Manual Override"
        if str(p.get("owner") or "") == "__exclude__":
            continue
        if p.get("raw_type") == "villager":
            vils_by_owner[p["owner"]].append(p)
        else:
            pets_by_owner[p["owner"]].append(p)

    cards: list[dict[str, Any]] = []
    total_named_pets = sum(len(v) for v in pets_by_owner.values())
    total_unnamed = sum(sum(d.values()) for d in unnamed_tamed.values())
    if not (total_named_pets or total_unnamed):
        return cards

    all_owners = sorted(
        set(pets_by_owner.keys()) | set(unnamed_tamed.keys()),
        key=lambda o: (len(pets_by_owner.get(o, [])) * 3 + sum(unnamed_tamed.get(o, {}).values())),
        reverse=True,
    )
    top_lines: list[str] = []
    for ow in all_owners[:8]:
        np_cnt = len(pets_by_owner.get(ow, []))
        un_d = unnamed_tamed.get(ow, {})
        un_cnt = sum(un_d.values())
        bits = []
        if np_cnt:
            bits.append(f"{np_cnt} named")
        if un_cnt:
            top_sp = ", ".join(f"{cnt} {_pluralize_mob(sp, cnt)}" for sp, cnt in sorted(un_d.items(), key=lambda kv: -kv[1])[:2])
            prefix = "+ " if np_cnt else ""
            bits.append(f"{prefix}{un_cnt} unnamed ({top_sp})")
        if bits:
            top_lines.append(f"{ow}: {' '.join(bits)}")
    cards.append({
        "id": "pets_overview",
        "category": "pets",
        "enabled": True,
        "kicker": "Server Pet Census",
        "title": f"{total_named_pets} Named Companions & {total_unnamed} Tamed Animals",
        "subtitle": f"Every wolf, cat, horse, parrot, bee, sniffer & copper golem on {wname}",
        "lines": top_lines,
        "footer": footer,
        "hold_sec": 6.5,
    })

    for ow in all_owners:
        plist = sorted(pets_by_owner.get(ow, []), key=lambda x: (x["type"], x["name"].lower()))
        un_d = unnamed_tamed.get(ow, {})
        if not plist and sum(un_d.values()) < 4:
            continue
        by_t: dict[str, list[str]] = defaultdict(list)
        for p in plist:
            by_t[p["type"]].append(p["name"])
        lines: list[str] = []
        for mtype, names in sorted(by_t.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            n_str = ", ".join(names[:15])
            if len(names) > 15:
                n_str += f" (+{len(names) - 15} more)"
            plural = _pluralize_mob(mtype, len(names))
            lines.append(f"{plural} ({len(names)}): {n_str}")
        if ow in vils_by_owner and len(vils_by_owner[ow]) >= 4:
            vnames = sorted(x["name"] for x in vils_by_owner[ow])
            lines.append(f"Named Villagers ({len(vnames)}): {', '.join(vnames[:8])}" + (f" … +{len(vnames) - 8} more" if len(vnames) > 8 else ""))
        if un_d:
            un_txt = ", ".join(f"{cnt} {_pluralize_mob(sp, cnt)}" for sp, cnt in sorted(un_d.items(), key=lambda kv: -kv[1]))
            lines.append(f"Unnamed Tamed: {un_txt}")
        slug = re.sub(r"[^a-z0-9]+", "_", ow.lower()).strip("_") or "player"
        if plist and un_d:
            sub_t = f"{len(plist)} named companion(s) · {sum(un_d.values())} unnamed tamed"
        elif plist:
            sub_t = f"{len(plist)} named companion(s)"
        else:
            sub_t = f"{sum(un_d.values())} unnamed tamed companion(s)"
        cards.append({
            "id": f"pets_player_{slug}",
            "category": "pets",
            "enabled": True,
            "kicker": "Player Pets",
            "title": f"{ow}'s Companions",
            "subtitle": sub_t,
            "lines": lines[:8],
            "footer": footer,
            "hold_sec": 6.0,
        })
    return cards


def _scan_world_books_signs_gear(
    latest_backup: str,
    bases: list[tuple[str, float, float, str]],
    pet_positions: list[tuple[float, float, str]],
    owner_bases: list[tuple[str, float, float, str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan targeted base/spawn region ``.mca`` files for written books, notable signs, and stored named gear."""
    attr_bases = owner_bases if owner_bases is not None else bases
    target_regions: dict[str, set[tuple[int, int]]] = defaultdict(set)
    # Always include spawn neighborhood
    for rx in (-1, 0):
        for rz in (-1, 0):
            target_regions["Overworld"].add((rx, rz))
            target_regions["Nether"].add((rx, rz))
    for _pl, bx, bz, dim in bases:
        if abs(bx) > 50000 or abs(bz) > 50000:
            continue
        rx, rz = int(math.floor(bx / 512.0)), int(math.floor(bz / 512.0))
        target_regions[dim].add((rx, rz))
        # Only pull neighboring region if base is within 96 blocks of a region edge
        rem_x = bx - rx * 512.0
        rem_z = bz - rz * 512.0
        if rem_x < 96.0:
            target_regions[dim].add((rx - 1, rz))
        elif rem_x > 416.0:
            target_regions[dim].add((rx + 1, rz))
        if rem_z < 96.0:
            target_regions[dim].add((rx, rz - 1))
        elif rem_z > 416.0:
            target_regions[dim].add((rx, rz + 1))
    for px, pz, dim in pet_positions:
        rx, rz = int(math.floor(px / 512.0)), int(math.floor(pz / 512.0))
        target_regions[dim].add((rx, rz))

    books: list[dict[str, Any]] = []
    signs: list[dict[str, Any]] = []
    gear: list[dict[str, Any]] = []
    needles = (b"written_book", b"writable_book", b"minecraft:sign", b"hanging_sign", b"custom_name")

    for dim_lbl, rdir in _dim_dirs(latest_backup, "region"):
        wanted = target_regions.get(dim_lbl) or set()
        for rx, rz in sorted(wanted):
            mca = os.path.join(rdir, f"r.{rx}.{rz}.mca")
            if not os.path.isfile(mca):
                continue
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("Server Trivia scan cancelled.")
            chunks = _iter_mca_chunks(mca, needles)
            for ch in chunks:
                for be in (ch.get("block_entities") or []):
                    if not isinstance(be, dict):
                        continue
                    bid = str(be.get("id") or "").replace("minecraft:", "")
                    bx, by, bz = int(be.get("x") or 0), int(be.get("y") or 0), int(be.get("z") or 0)
                    owner = _nearest_owner(bx, bz, dim_lbl, attr_bases) or "World"

                    if bid in ("sign", "hanging_sign"):
                        lines: list[str] = []
                        for side in ("front_text", "back_text"):
                            st = be.get(side)
                            if isinstance(st, dict):
                                for msg in (st.get("messages") or []):
                                    t = _unwrap_text(msg)
                                    if t:
                                        lines.append(t)
                        if lines:
                            txt = " / ".join(lines)
                            if len(txt) >= 5:
                                signs.append({"dim": dim_lbl, "pos": [bx, by, bz], "owner": owner, "text": txt})
                    elif bid == "lectern":
                        bk = be.get("Book")
                        if isinstance(bk, dict):
                            _extract_item_info(bk, owner, f"{dim_lbl} Lectern ({bx}, {by}, {bz})", gear, books)
                    elif bid in ("chest", "trapped_chest", "barrel", "shulker_box", "chiseled_bookshelf", "decorated_pot"):
                        for it in (be.get("Items") or []):
                            _extract_item_info(it, owner, f"{dim_lbl} {bid.title()} ({bx}, {by}, {bz})", gear, books)
                        if isinstance(be.get("item"), dict):
                            _extract_item_info(be["item"], owner, f"{dim_lbl} Pot ({bx}, {by}, {bz})", gear, books)
    return books, signs, gear


def _scan_logs_for_memorial_and_milestones(world_dir: str, backups: list[tuple[str, str]] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Scan server logs (across world root & all backups, deduplicated by filename) for fallen pets & milestones."""
    from concurrent.futures import ThreadPoolExecutor

    wdir = dt_mod.resolve_world_dir(world_dir)
    log_dirs: list[str] = []
    for cand in (os.path.join(wdir, "logs"), os.path.join(wdir, "server_logs")):
        if os.path.isdir(cand):
            log_dirs.append(cand)
    for _lbl, broot in (backups or []):
        for cand in (os.path.join(broot, "logs"), os.path.join(os.path.dirname(broot), "logs")):
            if os.path.isdir(cand) and cand not in log_dirs:
                log_dirs.append(cand)

    # Deduplicate log files by (basename, size) so overlapping backups are only scanned once!
    unique_files: dict[tuple[str, int], str] = {}
    for ld in log_dirs:
        try:
            for fn in os.listdir(ld):
                if not (fn.endswith(".log.gz") or fn.endswith(".log")):
                    continue
                fp = os.path.join(ld, fn)
                try:
                    sz = os.path.getsize(fp)
                except OSError:
                    continue
                unique_files.setdefault((fn, sz), fp)
        except OSError:
            continue

    if not unique_files:
        return [], {"installed_date": "", "bedrock_users": [], "sessions": 0}

    pat_named = re.compile(r"Named entity [^\[]+\['([^']+)'/\d+.*?\]\s+died:\s*(.+)$")
    pat_vil = re.compile(r"Villager [^\[]+\['([^']+)'/\d+.*?\]\s+died,\s*message:\s*'([^']+)'")
    pat_geyser_start = re.compile(r"Started Geyser on UDP port (\d+)", re.I)
    pat_geyser_join = re.compile(r"Bedrock user with ip:.*logged in as ([A-Za-z0-9_.*-]+)|Player connected with username ([A-Za-z0-9_.*-]+)", re.I)

    _vanilla_vil_names = {
        "villager", "armorer", "butcher", "cartographer", "cleric", "farmer",
        "fisherman", "fletcher", "leatherworker", "librarian", "mason", "nitwit",
        "shepherd", "toolsmith", "weaponsmith",
    }

    def _scan_one(item: tuple[str, str]) -> tuple[list[dict[str, Any]], str, list[str]]:
        fn, fp = item
        dm = re.match(r"(\d{4}-\d{2}-\d{2})", fn)
        fdate = dm.group(1) if dm else ""
        loc_fallen: list[dict[str, Any]] = []
        g_date = ""
        g_users: list[str] = []
        try:
            if fn.endswith(".gz"):
                with gzip.open(fp, "rb") as fh:
                    raw = fh.read()
            else:
                with open(fp, "rb") as fh:
                    raw = fh.read()
            has_died = (b"died:" in raw) or (b"died, message:" in raw)
            has_geyser = (b"Geyser" in raw) or (b"Bedrock user" in raw)
            if not (has_died or has_geyser):
                return loc_fallen, g_date, g_users
            for line in raw.decode("utf-8", errors="ignore").splitlines():
                if has_died and "died" in line:
                    m = pat_named.search(line)
                    if m:
                        loc_fallen.append({"date": fdate, "name": m.group(1).strip(), "kind": "Pet", "cause": m.group(2).strip()})
                        continue
                    m2 = pat_vil.search(line)
                    if m2:
                        nm = m2.group(1).strip()
                        if nm.lower() not in _vanilla_vil_names:
                            loc_fallen.append({"date": fdate, "name": nm, "kind": "Villager", "cause": m2.group(2).strip()})
                elif has_geyser and ("Geyser" in line or "Bedrock" in line):
                    if not g_date and pat_geyser_start.search(line):
                        g_date = fdate
                    mj = pat_geyser_join.search(line)
                    if mj:
                        u = (mj.group(1) or mj.group(2) or "").strip()
                        if u:
                            g_users.append(u)
        except Exception:
            pass
        return loc_fallen, g_date, g_users

    fallen: list[dict[str, Any]] = []
    seen_fallen: set[tuple[str, str]] = set()
    g_dates: list[str] = []
    g_users_all: set[str] = set()
    g_sess = 0

    work = sorted(((fn, fp) for (fn, _sz), fp in unique_files.items()), key=lambda x: x[0])
    with ThreadPoolExecutor(max_workers=min(8, max(2, os.cpu_count() or 4))) as pool:
        for loc_f, gd, gus in pool.map(_scan_one, work):
            for d in loc_f:
                k = (d["date"], f"{d['name']}|{d['cause']}")
                if k not in seen_fallen:
                    seen_fallen.add(k)
                    fallen.append(d)
            if gd:
                g_dates.append(gd)
            for u in gus:
                g_users_all.add(u)
                g_sess += 1

    fallen.sort(key=lambda d: (d.get("date") or "", d.get("name") or ""))
    return fallen, {
        "installed_date": min(g_dates) if g_dates else "",
        "bedrock_users": sorted(g_users_all),
        "sessions": g_sess,
    }


def _is_notable_sign(txt: str) -> bool:
    """Filter out routine 1-word chest storage labels while keeping lore, funny, and landmark signs."""
    t = txt.strip()
    if len(t) < 12:
        return False
    low = t.lower()
    boring = (
        "animal / products", "natural / products", "building / materials",
        "raw ore", "monster / loot", "copper / materials", "non-combat",
        "armour / &", "community chest", "community box", "construction / boxes",
        "room 1", "room 2", "room 3", "luxary goods", "animal products",
        "[closed]", "[opened]", "area / set / for / terraforming", "area set for",
    )
    if any(b in low for b in boring):
        return False
    return True


def _clean_item_label(raw: str) -> str:
    return raw.replace("_", " ").title()


# ---------------------------------------------------------------------------
# Build Categorized Trivia Cards from Live Scan
# ---------------------------------------------------------------------------

def scan_world_trivia(
    world_dir: str,
    *,
    data: Any = None,
    pet_owner_overrides: dict[str, str] | None = None,
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Scan *world_dir* and return ``{"world_name", "cards", "pets_catalog", "unnamed_tamed", "summary"}``."""
    wdir = dt_mod.resolve_world_dir(world_dir)
    wname = os.path.basename(wdir.rstrip("\\/")) or "Main_world"
    backups = _find_backup_roots(wdir)
    if not backups:
        raise FileNotFoundError(f"No world backups or level.dat found under {wdir}")

    if pet_owner_overrides is None:
        pet_owner_overrides = load_trivia_deck(wdir, world_name=wname).get("pet_owner_overrides") or {}

    latest_lbl, latest_root = backups[-1]
    earliest_lbl = backups[0][0]
    umap = _build_uuid_name_map(wdir, backups, data=data)
    ign_names, ign_uuids = _load_ignored_sets(umap, data=data)
    bases = [b for b in _load_known_bases(wdir) if not _is_ignored_player(b[0], "", ign_names, ign_uuids)]

    prog_mod.report(1, 6, "Scanning player stats & leaderboards…")
    stats = _scan_stats(latest_root, umap, ign_names=ign_names, ign_uuids=ign_uuids)

    prog_mod.report(2, 6, "Scanning player inventories & signed books…")
    pd_gear, pd_books, pd_pos = _scan_playerdata(latest_root, umap, ign_names=ign_names, ign_uuids=ign_uuids)
    # Use configured home bases for pet/chest ownership; only fall back to logout pos for players with no configured base
    known_pl_lower = {b[0].lower() for b in bases}
    owner_bases = list(bases) + [p for p in pd_pos if p[0].lower() not in known_pl_lower]
    scan_bases = list(bases) + list(pd_pos)

    prog_mod.report(3, 6, "Scanning everyone's pets (UUIDs + first-appearance history)…")
    named_pets, unnamed_tamed = _scan_pets(
        latest_root, umap, owner_bases,
        ign_names=ign_names, ign_uuids=ign_uuids,
        backups=backups, pet_owner_overrides=pet_owner_overrides,
    )

    prog_mod.report(4, 6, "Scanning base chests, lecterns & world signs…")
    pet_pts = [(p["pos"][0], p["pos"][2], p["dim"]) for p in named_pets if abs(p["pos"][0]) < 50000]
    w_books, w_signs, w_gear = _scan_world_books_signs_gear(latest_root, scan_bases, pet_pts, owner_bases=owner_bases)
    w_books = [b for b in w_books if not _is_ignored_player(str(b.get("author") or ""), "", ign_names, ign_uuids)]
    w_signs = [sg for sg in w_signs if not _is_ignored_player(str(sg.get("owner") or ""), "", ign_names, ign_uuids)]
    w_gear = [g for g in w_gear if not _is_ignored_player(str(g.get("owner") or ""), "", ign_names, ign_uuids)]

    prog_mod.report(5, 6, "Scanning server logs for fallen pets & milestones…")
    fallen, geyser_info = _scan_logs_for_memorial_and_milestones(wdir, backups=backups)

    prog_mod.report(6, 6, "Building categorized Server Trivia deck…")
    cards: list[dict[str, Any]] = []
    footer = f"{wname}  ·  Server Trivia"

    # ── 1. PETS & COMPANIONS ──────────────────────────────────────────────
    pet_cards = build_pet_cards(wname, named_pets, unnamed_tamed, pet_owner_overrides=pet_owner_overrides)
    cards.extend(pet_cards)
    total_named_pets = sum(1 for p in named_pets if p.get("raw_type") != "villager" and p.get("owner") != "__exclude__")
    total_unnamed = sum(sum(d.values()) for d in unnamed_tamed.values())

    # ── 2. FALLEN PETS MEMORIAL ───────────────────────────────────────────
    if fallen:
        pet_deaths = [x for x in fallen if x["kind"] != "Villager"]
        vil_deaths = [x for x in fallen if x["kind"] == "Villager"]
        mem_lines: list[str] = []
        for d in pet_deaths[:8]:
            dt_s = f"[{d['date']}] " if d["date"] else ""
            mem_lines.append(f"{d['name']}: {dt_s}{d['cause']}")
        if vil_deaths:
            v_names = ", ".join(d["name"] for d in vil_deaths[:6])
            mem_lines.append(f"Fallen Named Villagers ({len(vil_deaths)}): {v_names}")
        cards.append({
            "id": "fallen_pets_memorial",
            "category": "fallen_pets",
            "enabled": True,
            "kicker": "🕯 IN MEMORIAM",
            "title": "Fallen Companions of the Server",
            "subtitle": f"{len(fallen)} memorialized companion(s) from the server logs",
            "lines": mem_lines[:8],
            "footer": footer,
            "hold_sec": 6.5,
        })

    # ── 3. NAMED WEAPONS, ARMOR & RELICS ──────────────────────────────────
    all_gear = pd_gear + w_gear
    # Deduplicate by (owner, name, item) and separate signature weapons/armor from relics/compasses
    seen_g: set[tuple[str, str, str]] = set()
    weapons_armor: list[dict[str, Any]] = []
    relics_compasses: list[dict[str, Any]] = []
    _equip_suffixes = (
        "_sword", "_pickaxe", "_axe", "_shovel", "_hoe",
        "_helmet", "_chestplate", "_leggings", "_boots",
        "shield", "bow", "crossbow", "trident", "mace", "elytra", "fishing_rod",
    )
    _relic_items = ("compass", "bundle", "sugar", "oxidized_copper_golem_statue", "copper_golem_statue")
    for g in all_gear:
        gk = (g["owner"], g["name"], g["item"])
        if gk in seen_g:
            continue
        seen_g.add(gk)
        itm = str(g["item"] or "").lower()
        if itm in _relic_items:
            relics_compasses.append(g)
        elif itm in _equip_suffixes or any(itm.endswith(sf) for sf in _equip_suffixes):
            weapons_armor.append(g)

    if weapons_armor:
        # Split cleanly into chunks of 7 lines per card so every card is crisp & easy to read
        for ci in range(0, min(len(weapons_armor), 21), 7):
            chunk = weapons_armor[ci:ci + 7]
            lines = []
            for g in chunk:
                itm = _clean_item_label(g["item"])
                lines.append(f"{g['name']}: {itm} ({g['owner']})")
            part_lbl = f" ({ci // 7 + 1}/{(min(len(weapons_armor), 21) + 6) // 7})" if len(weapons_armor) > 7 else ""
            cards.append({
                "id": f"gear_weapons_{ci // 7 + 1}",
                "category": "named_gear",
                "enabled": True,
                "kicker": "⚔ LEGENDARY ARMORY",
                "title": f"Custom-Named Weapons, Tools & Armor{part_lbl}",
                "subtitle": "Signature gear carried in inventories or preserved in base vaults",
                "lines": lines,
                "footer": footer,
                "hold_sec": 6.0,
            })

    if relics_compasses:
        by_ow: dict[str, list[str]] = defaultdict(list)
        for r in relics_compasses:
            by_ow[r["owner"]].append(f"{r['name']} ({_clean_item_label(r['item'])})")
        lines = [f"{ow}: {', '.join(lst[:6])}" + (f" (+{len(lst) - 6} more)" if len(lst) > 6 else "") for ow, lst in by_ow.items()]
        cards.append({
            "id": "gear_relics",
            "category": "named_gear",
            "enabled": True,
            "kicker": "🧭 NAMED RELICS & COMPASSES",
            "title": "Curiosities, Statues & Named Lodestone Compasses",
            "subtitle": f"{len(relics_compasses)} custom-named keepsakes & navigation compasses",
            "lines": lines[:7],
            "footer": footer,
            "hold_sec": 5.5,
        })

    # ── 4. BOOKS, TREATIES & NOTABLE SIGNS ────────────────────────────────
    all_books = pd_books + w_books
    uniq_books: list[dict[str, Any]] = []
    seen_b: set[tuple[str, str]] = set()
    for b in all_books:
        t = str(b.get("title") or "").strip()
        p0 = (b.get("pages") or [""])[0][:45]
        bk = (t.lower(), p0.lower())
        if bk in seen_b:
            continue
        seen_b.add(bk)
        if t == "(Book & Quill)" and len(b.get("pages") or []) <= 2 and len(p0) < 35:
            continue
        uniq_books.append(b)
    uniq_books.sort(key=lambda b: -len(b.get("pages") or []))

    if uniq_books:
        b_lines: list[str] = []
        for b in uniq_books[:8]:
            t = b["title"]
            pgs = len(b.get("pages") or [])
            au = b.get("author") or "Unsigned"
            first_line = (b["pages"][0].splitlines()[0].strip() if b.get("pages") else "")[:55]
            if t == "(Book & Quill)" and first_line:
                t = first_line
            b_lines.append(f"{t}: {pgs}p · {au}")
        cards.append({
            "id": "books_library",
            "category": "books_signs",
            "enabled": True,
            "kicker": "📜 SERVER ARCHIVES & TREATIES",
            "title": f"{len(uniq_books)} Written Books, Treaties & RPG Stories",
            "subtitle": "Found in player inventories, lecterns & base bookshelves",
            "lines": b_lines,
            "footer": footer,
            "hold_sec": 6.5,
        })

    notable_signs = [sg for sg in w_signs if _is_notable_sign(sg.get("text", ""))]
    # Deduplicate near-identical sign text
    uniq_signs: list[dict[str, Any]] = []
    seen_sg: set[str] = set()
    for sg in notable_signs:
        k = sg["text"].lower()[:40]
        if k not in seen_sg:
            seen_sg.add(k)
            uniq_signs.append(sg)
    if uniq_signs:
        s_lines = [f"({sg['pos'][0]}, {sg['pos'][2]}): \"{sg['text'][:78]}\"" for sg in uniq_signs[:7]]
        cards.append({
            "id": "signs_landmarks",
            "category": "books_signs",
            "enabled": True,
            "kicker": "🪧 ICONIC WORLD SIGNS",
            "title": "Memorable Signs & Landmarks Across the World",
            "subtitle": f"Selected from {len(w_signs)} signs scanned near spawn & player bases",
            "lines": s_lines,
            "footer": footer,
            "hold_sec": 6.5,
        })

    # ── 5. SERVER RECORDS & LEADERBOARDS ──────────────────────────────────
    if stats:
        def _top(key: str) -> tuple[str, Any]:
            return max(((pl, d.get(key, 0)) for pl, d in stats.items()), key=lambda kv: kv[1])

        p_hr, v_hr = _top("play_hours")
        p_mn, v_mn = _top("blocks_mined")
        p_pl, v_pl = _top("blocks_placed")
        p_di, v_di = _top("diamonds")
        p_de, v_de = _top("ancient_debris")
        p_tr, v_tr = _top("trades")
        p_jp, v_jp = _top("jumps")

        cards.append({
            "id": "records_builders",
            "category": "records",
            "enabled": True,
            "kicker": "Server Records: Time & Industry",
            "title": "Playtime, Mining & Building Champions",
            "subtitle": f"Verified from Minecraft player statistics ({len(stats)} active players)",
            "lines": [
                f"Most Hours Played: {p_hr}, {v_hr:.1f} hours ({v_hr / 24.0:.1f} full days)",
                f"Most Blocks Placed: {p_pl}, {v_pl:,} blocks",
                f"Most Blocks Mined: {p_mn}, {v_mn:,} blocks",
                f"Diamond King: {p_di}, {v_di:,} diamond ores mined",
                f"Netherite Hunter: {p_de}, {v_de:,} ancient debris mined",
                f"Villager Trade Tycoon: {p_tr}, {v_tr:,} trades completed",
                f"Most Jumps: {p_jp}, {v_jp:,} jumps",
            ],
            "footer": footer,
            "hold_sec": 6.5,
        })

        p_mk, v_mk = _top("mob_kills")
        p_dt, v_dt = _top("deaths")
        p_hs, v_hs = _top("horse_km")
        p_fi, v_fi = _top("fish")
        p_br, v_br = _top("bred")
        vet_players = [(pl, d) for pl, d in stats.items() if d["play_hours"] >= 50.0]
        p_surv, d_surv = min(vet_players, key=lambda kv: kv[1]["deaths"]) if vet_players else (p_hr, stats[p_hr])
        nem_txt = stats[p_dt].get("top_nemesis") or ""

        cards.append({
            "id": "records_combat_travel",
            "category": "records",
            "enabled": True,
            "kicker": "Server Records: Combat & Adventure",
            "title": "Slayers, Survivors, Riders & Anglers",
            "subtitle": "Every hard-won milestone and every Skeleton ambush",
            "lines": [
                f"Top Mob Slayer: {p_mk}, {v_mk:,} mobs defeated",
                f"Hardcore Survivor (50h+): {p_surv}, only {d_surv['deaths']} deaths in {d_surv['play_hours']:.1f}h",
                f"Most Deaths: {p_dt}, {v_dt:,} deaths" + (f" (Top nemesis: {nem_txt})" if nem_txt and nem_txt != "None" else ""),
                f"Horse Baron: {p_hs}, {v_hs:,.1f} km ridden",
                f"Master Angler: {p_fi}, {v_fi:,} fish caught",
                f"Animal Breeder: {p_br}, {v_br:,} animals bred",
            ],
            "footer": footer,
            "hold_sec": 6.5,
        })

    # ── 6. SERVER LORE & MILESTONES ───────────────────────────────────────
    total_hours = sum(d["play_hours"] for d in stats.values()) if stats else 0.0
    total_mined = sum(d["blocks_mined"] for d in stats.values()) if stats else 0
    total_placed = sum(d["blocks_placed"] for d in stats.values()) if stats else 0
    total_deaths = sum(d["deaths"] for d in stats.values()) if stats else 0
    m_lines = [
        f"World Span: {earliest_lbl} to {latest_lbl} ({len(backups)} archived backups)",
        f"Active Players: {len(stats) or len(umap)} ({', '.join(sorted(stats.keys())[:8])})" if stats else f"Known Players: {len(umap)}",
        f"Combined Playtime: {total_hours:,.1f} hours ({total_hours / 24.0:.1f} days of server life)",
        f"World Shaped: {total_mined:,} blocks mined · {total_placed:,} blocks placed",
        f"Total Server Deaths: {total_deaths:,} · Named Companions: {total_named_pets}",
    ]
    if geyser_info.get("installed_date"):
        bu = ", ".join(geyser_info["bedrock_users"][:4]) or "Bedrock/Console"
        m_lines.append(f"GeyserMC Crossplay Era: Enabled {geyser_info['installed_date']} ({bu})")
    cards.append({
        "id": "milestones_world",
        "category": "milestones",
        "enabled": True,
        "kicker": "World Milestones",
        "title": f"{wname} Server Milestones",
        "subtitle": "From the first day to the latest backup",
        "lines": m_lines,
        "footer": footer,
        "hold_sec": 6.0,
    })

    if say:
        say(f"Scanned {wname}: {len(cards)} trivia card(s) across {len({c['category'] for c in cards})} categories.")
    sorted_players = [
        pl for pl, _d in sorted(stats.items(), key=lambda kv: -float(kv[1].get("play_hours") or 0))
    ] if stats else [nm for nm in sorted(set(umap.values())) if not _is_ignored_player(nm, "", ign_names, ign_uuids)]
    return {
        "world_name": wname,
        "cards": cards,
        "players": sorted_players,
        "pets_catalog": named_pets,
        "unnamed_tamed": unnamed_tamed,
        "date_span": f"{earliest_lbl[:4]} · {latest_lbl[:4]}" if earliest_lbl[:4] != latest_lbl[:4] else earliest_lbl[:4],
        "summary": {
            "backups": len(backups),
            "players": len(stats),
            "named_pets": total_named_pets,
            "unnamed_tamed": total_unnamed,
            "fallen_pets": len(fallen),
            "named_gear": len(weapons_armor) + len(relics_compasses),
            "books": len(uniq_books),
            "signs": len(uniq_signs),
        },
    }


# ---------------------------------------------------------------------------
# Crisp 16:9 Cinema Card Image Renderer (PIL)
# ---------------------------------------------------------------------------

def _load_font(size: int, *, bold: bool = False, italic: bool = False, family: str = "Segoe UI") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    fam_map = {
        "Segoe UI": ("segoeuib.ttf", "segoeuii.ttf", "segoeui.ttf"),
        "Georgia": ("georgiab.ttf", "georgiai.ttf", "georgia.ttf"),
        "Bahnschrift": ("bahnschrift.ttf", "bahnschrift.ttf", "bahnschrift.ttf"),
        "Cambria": ("cambriab.ttf", "cambriai.ttf", "cambria.ttc"),
        "Trebuchet MS": ("trebucbd.ttf", "trebucit.ttf", "trebuc.ttf"),
        "Calibri": ("calibrib.ttf", "calibrii.ttf", "calibri.ttf"),
        "Times New Roman": ("timesbd.ttf", "timesi.ttf", "times.ttf"),
        "Arial": ("arialbd.ttf", "ariali.ttf", "arial.ttf"),
        "Consolas": ("consolab.ttf", "consolai.ttf", "consola.ttf"),
    }
    bf, itf, rf = fam_map.get(family, fam_map["Segoe UI"])
    pick = bf if bold else (itf if italic else rf)
    for cand in (
        os.path.join(win_fonts, pick),
        os.path.join(win_fonts, "segoeuib.ttf" if bold else "segoeui.ttf"),
        os.path.join(win_fonts, "arialbd.ttf" if bold else "arial.ttf"),
    ):
        if os.path.isfile(cand):
            try:
                return ImageFont.truetype(cand, max(10, int(size)))
            except Exception:
                pass
    return ImageFont.load_default()


def _blend_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, float(t)))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _resolve_palette(theme: str, style_overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    pal = dict(_THEME_PALETTES.get(theme, _THEME_PALETTES["cinema"]))
    ov = style_overrides if isinstance(style_overrides, dict) else {}
    bg_h = str(ov.get("bg_color") or "").strip()
    if bg_h:
        bg_rgb = _hex_to_rgb(bg_h, pal["bg"])
        is_light = (0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2]) > 140
        pal["bg"] = bg_rgb
        pal["bg_edge"] = bg_rgb
        shift_tgt = (0, 0, 0) if is_light else (255, 255, 255)
        pal["right_bg"] = _blend_rgb(bg_rgb, shift_tgt, 0.045)
        pal["rule"] = _blend_rgb(bg_rgb, shift_tgt, 0.18)
        pal["bar_track"] = _blend_rgb(bg_rgb, shift_tgt, 0.10)
    rbg_h = str(ov.get("right_bg_color") or "").strip()
    if rbg_h:
        pal["right_bg"] = _hex_to_rgb(rbg_h, pal["right_bg"])
    acc_h = str(ov.get("accent_color") or "").strip()
    if acc_h:
        pal["accent"] = _hex_to_rgb(acc_h, pal["accent"])
    ttl_h = str(ov.get("title_color") or "").strip()
    if ttl_h:
        c = _hex_to_rgb(ttl_h, pal["title"])
        pal["title"] = c
        pal["key"] = c
    body_h = str(ov.get("body_color") or "").strip()
    if body_h:
        c = _hex_to_rgb(body_h, pal["body"])
        pal["body"] = c
        pal["sub"] = _blend_rgb(c, pal["bg"], 0.18)
        pal["muted"] = _blend_rgb(c, pal["bg"], 0.42)
    fd = str(ov.get("font_display") or "").strip()
    if fd and fd != "(Theme Default)":
        pal["font_display"] = fd
    fb = str(ov.get("font_body") or "").strip()
    if fb and fb != "(Theme Default)":
        pal["font_body"] = fb
    return pal


def _prepare_bg_canvas(W: int, H: int, bg_rgb: tuple[int, int, int], bg_image: str = "", dim_pct: int = 65) -> Image.Image:
    """Create a full-bleed 16:9 canvas with an optional softly dimmed background image."""
    im = Image.new("RGB", (W, H), bg_rgb)
    bp = str(bg_image or "").strip()
    if bp and os.path.isfile(bp):
        try:
            from PIL import ImageFilter, ImageOps
            with Image.open(bp) as src:
                src = ImageOps.exif_transpose(src).convert("RGB")
                fitted = ImageOps.fit(src, (W, H), method=Image.Resampling.LANCZOS)
                fitted = fitted.filter(ImageFilter.GaussianBlur(radius=max(1.5, H / 260.0)))
            alpha = max(0.08, min(0.95, float(dim_pct) / 100.0))
            veil = Image.new("RGB", (W, H), bg_rgb)
            im = Image.blend(fitted, veil, alpha)
        except Exception:
            pass
    return im


def _hex_to_rgb(h: str, fallback: tuple[int, int, int] = (114, 137, 218)) -> tuple[int, int, int]:
    s = str(h or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return fallback


def _strip_emoji_for_pil(text: str) -> str:
    """PIL TrueType fonts on Windows don't render color emoji glyphs — replace leading emoji cleanly."""
    # Remove common supplementary-plane emoji (U+1F000..U+1FFFF) and variation selectors so no tofu boxes appear
    s = re.sub(r"[\U00010000-\U0010FFFF\u2600-\u27BF\uFE0F]", "", text or "")
    return re.sub(r"\s{2,}", " ", s).strip()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _parse_row_metric(val_text: str) -> float:
    """Extract a comparable numeric magnitude for proportional hairline bars (e.g. pet counts)."""
    # Sum "12 named + 27 unnamed" -> 39.0
    m_pair = re.search(r"(\d+)\s+named\s*\+\s*(\d+)\s+unnamed", val_text, re.I)
    if m_pair:
        return float(int(m_pair.group(1)) + int(m_pair.group(2)))
    m_named = re.search(r"(\d+)\s+named\b", val_text, re.I)
    if m_named:
        return float(int(m_named.group(1)))
    m_pages = re.match(r"^\s*(\d+)p\b", val_text, re.I)
    if m_pages:
        return float(int(m_pages.group(1)))
    return 0.0


def render_trivia_card_image(
    card: dict[str, Any],
    *,
    width: int = 1920,
    height: int = 1080,
    theme: str = "cinema",
    style_overrides: dict[str, Any] | None = None,
) -> Image.Image:
    """Render a full-bleed 16:9 editorial Server Trivia card (zero decorative pills or nested card boxes)."""
    W, H = max(320, int(width)), max(180, int(height))
    sc = H / 1080.0
    pal = _resolve_palette(theme, style_overrides)

    cat = str(card.get("category") or "milestones")
    _ic, cat_lbl, _cat_hex, _desc = CATEGORY_META.get(cat, ("", "Server Trivia", "#c8a96a", ""))

    # Full-bleed asymmetric two-zone architectural surface (no nested outer box, no rounded cage!)
    split_x = int(round(W * 0.39))
    im = Image.new("RGB", (W, H), pal["bg"])
    draw = ImageDraw.Draw(im)
    draw.rectangle([split_x, 0, W, H], fill=pal["right_bg"])
    # Crisp 1px vertical architectural rule spanning the composition
    draw.line([(split_x, int(round(72 * sc))), (split_x, H - int(round(72 * sc)))],
              fill=pal["rule"], width=max(1, int(round(1.5 * sc))))

    # Strict 2-font discipline (Display + versatile Body sans across weights) & 3 body scale steps
    fam_disp = pal["font_display"]
    fam_body = pal["font_body"]
    f_hero_num = _load_font(int(round(134 * sc)), bold=True, family=fam_disp)
    f_hero_lbl = _load_font(int(round(36 * sc)), bold=True, family=fam_disp)
    f_title_lg = _load_font(int(round(66 * sc)), bold=True, family=fam_disp)
    f_sub = _load_font(int(round(26 * sc)), bold=False, family=fam_body)
    f_row_key = _load_font(int(round(29 * sc)), bold=True, family=fam_body)
    f_row_val = _load_font(int(round(26 * sc)), bold=False, family=fam_body)
    f_foot = _load_font(int(round(20 * sc)), bold=False, family=fam_body)

    accent = pal["accent"]
    left_x = int(round(96 * sc))
    left_w = split_x - left_x - int(round(64 * sc))
    y = int(round(118 * sc))

    # ── LEFT ANCHOR COLUMN: Direct monumental display type (ZERO eyebrow pill/badge!) ──
    title_txt = _strip_emoji_for_pil(str(card.get("title") or "Server Trivia")).replace(" — ", " · ")
    m_two_nums = re.match(r"^\s*(\d[\d,]*)\s+([^&]+?)\s*&\s*(\d[\d,]*)\s+(.+?)\s*$", title_txt)
    m_one_num = re.match(r"^\s*(\d[\d,]*)\s+(.+?)\s*$", title_txt)

    if m_two_nums:
        n1, l1, n2, l2 = m_two_nums.group(1), m_two_nums.group(2).strip(), m_two_nums.group(3), m_two_nums.group(4).strip()
        # First monumental stat
        bb1 = draw.textbbox((0, 0), n1, font=f_hero_num)
        draw.text((left_x, y - bb1[1]), n1, fill=accent, font=f_hero_num)
        y += (bb1[3] - bb1[1]) + int(round(14 * sc))
        for wl in _wrap_text(draw, l1, f_hero_lbl, left_w)[:2]:
            bb_l = draw.textbbox((0, 0), wl, font=f_hero_lbl)
            draw.text((left_x, y - bb_l[1]), wl, fill=pal["title"], font=f_hero_lbl)
            y += int(round(44 * sc))
        # Quiet hairline divider between the two hero figures
        y += int(round(22 * sc))
        draw.line([(left_x, y), (left_x + int(round(110 * sc)), y)], fill=pal["rule"], width=max(1, int(round(2 * sc))))
        y += int(round(32 * sc))
        # Second monumental stat
        bb2 = draw.textbbox((0, 0), n2, font=f_hero_num)
        draw.text((left_x, y - bb2[1]), n2, fill=pal["title"], font=f_hero_num)
        y += (bb2[3] - bb2[1]) + int(round(14 * sc))
        for wl in _wrap_text(draw, l2, f_hero_lbl, left_w)[:2]:
            bb_l = draw.textbbox((0, 0), wl, font=f_hero_lbl)
            draw.text((left_x, y - bb_l[1]), wl, fill=pal["sub"], font=f_hero_lbl)
            y += int(round(44 * sc))
    elif m_one_num:
        n1, rest_t = m_one_num.group(1), m_one_num.group(2).strip()
        bb1 = draw.textbbox((0, 0), n1, font=f_hero_num)
        draw.text((left_x, y - bb1[1]), n1, fill=accent, font=f_hero_num)
        y += (bb1[3] - bb1[1]) + int(round(24 * sc))
        f_t_med = _load_font(int(round(48 * sc)), bold=True, family=fam_disp)
        for tl in _wrap_text(draw, rest_t, f_t_med, left_w)[:3]:
            bb_t = draw.textbbox((0, 0), tl, font=f_t_med)
            draw.text((left_x, y - bb_t[1]), tl, fill=pal["title"], font=f_t_med)
            y += int(round(58 * sc))
    else:
        # Start directly with bold architectural display heading
        t_lines = _wrap_text(draw, title_txt, f_title_lg, left_w)
        if len(t_lines) > 3:
            f_title_lg = _load_font(int(round(54 * sc)), bold=True, family=fam_disp)
            t_lines = _wrap_text(draw, title_txt, f_title_lg, left_w)
            t_step = int(round(64 * sc))
        else:
            t_step = int(round(76 * sc))
        for tl in t_lines[:4]:
            bb_t = draw.textbbox((0, 0), tl, font=f_title_lg)
            draw.text((left_x, y - bb_t[1]), tl, fill=pal["title"], font=f_title_lg)
            y += t_step

    # Single understated accent rule beneath display headline
    y += int(round(28 * sc))
    draw.rectangle([left_x, y, left_x + int(round(84 * sc)), y + max(2, int(round(3 * sc)))], fill=accent)
    y += int(round(34 * sc))

    # Concise supporting subtitle (sentence case, readable body scale)
    sub_txt = _strip_emoji_for_pil(str(card.get("subtitle") or "")).replace(" — ", ", ")
    if sub_txt:
        for sl in _wrap_text(draw, sub_txt, f_sub, left_w)[:3]:
            bb_s = draw.textbbox((0, 0), sl, font=f_sub)
            draw.text((left_x, y - bb_s[1]), sl, fill=pal["sub"], font=f_sub)
            y += int(round(38 * sc))

    # Quiet plain-text metadata footer anchored at bottom-left (sentence case, zero badge chrome)
    raw_foot = _strip_emoji_for_pil(str(card.get("footer") or "")).replace(" — ", " · ")
    world_part = raw_foot.split("·")[0].strip() if raw_foot else ""
    foot_txt = f"{world_part}  ·  {cat_lbl}" if world_part else cat_lbl
    fy = H - int(round(98 * sc))
    draw.text((left_x, fy), foot_txt, fill=pal["muted"], font=f_foot)

    # ── RIGHT LEDGER COLUMN: Balanced full-height editorial rows (NO bullet dots, NO dead void!) ──
    raw_lines = [
        _strip_emoji_for_pil(str(ln).strip()).replace(" — ", ", ")
        for ln in (card.get("lines") or [])
        if _strip_emoji_for_pil(str(ln).strip())
    ]
    rx = split_x + int(round(78 * sc))
    rw = W - rx - int(round(96 * sc))
    ry_top = int(round(108 * sc))
    ry_bot = H - int(round(96 * sc))
    avail_h = max(160, ry_bot - ry_top)

    if raw_lines:
        rows = raw_lines[:8]
        n_rows = len(rows)

        # Parse each row into (key, value, optional_metric)
        parsed_rows: list[tuple[str, str, float]] = []
        for ln in rows:
            if ":" in ln and ln.index(":") <= 40:
                kp, vp = ln.split(":", 1)
                kp, vp = kp.strip(), vp.strip()
                parsed_rows.append((kp, vp, _parse_row_metric(vp)))
            else:
                parsed_rows.append(("", ln, 0.0))

        metrics = [m for _k, _v, m in parsed_rows if m > 0]
        show_bars = len(metrics) >= 3 and max(metrics) > 0
        max_metric = max(metrics) if show_bars else 1.0

        # Compute clean, harmonious slot height filling the full vertical column evenly!
        slot_h = min(int(round(148 * sc)), max(int(round(88 * sc)), avail_h // n_rows))
        total_block_h = slot_h * n_rows
        y_cur = ry_top + max(0, (avail_h - total_block_h) // 2)

        # Determine if keys are short enough for crisp side-by-side tabular layout vs stacked editorial layout
        max_key_px = 0
        for kp, _vp, _m in parsed_rows:
            if kp:
                bb_k = draw.textbbox((0, 0), kp, font=f_row_key)
                max_key_px = max(max_key_px, bb_k[2] - bb_k[0])
        side_by_side = (max_key_px > 0) and (max_key_px <= int(rw * 0.36))
        key_col_w = max_key_px + int(round(36 * sc)) if side_by_side else 0

        # Top hairline closing the editorial table cleanly
        draw.line([(rx, y_cur), (rx + rw, y_cur)], fill=pal["rule"], width=max(1, int(round(1 * sc))))

        for idx_r, (kp, vp, met) in enumerate(parsed_rows):
            row_top = y_cur
            row_bot = y_cur + slot_h
            inner_pad_y = max(int(round(14 * sc)), (slot_h - int(round(62 * sc))) // 2)

            if kp and side_by_side:
                # Reserve subtle right-aligned total figure when proportional bars are active
                tot_lbl = str(int(met)) if (show_bars and met > 0 and met == int(met)) else ""
                tot_w = 0
                if tot_lbl:
                    bb_tot = draw.textbbox((0, 0), tot_lbl, font=f_row_key)
                    tot_w = (bb_tot[2] - bb_tot[0]) + int(round(28 * sc))
                val_w = max(200, rw - key_col_w - tot_w)
                v_wrapped = _wrap_text(draw, vp, f_row_val, val_w)[:2]
                text_h = len(v_wrapped) * int(round(34 * sc))
                vy = row_top + max(int(round(14 * sc)), (slot_h - text_h) // 2 - (int(round(4 * sc)) if show_bars else 0))
                # Draw bold key aligned with first value line
                bb_k = draw.textbbox((0, 0), kp, font=f_row_key)
                draw.text((rx, vy - int(round(2 * sc)) - bb_k[1]), kp, fill=pal["key"], font=f_row_key)
                # Highlight champion / player lead before first comma on record cards (when no bar total)
                if not show_bars and len(v_wrapped) == 1 and "," in v_wrapped[0] and v_wrapped[0].index(",") <= 22:
                    lead_p, tail_p = v_wrapped[0].split(",", 1)
                    bb_lp = draw.textbbox((0, 0), lead_p, font=f_row_key)
                    draw.text((rx + key_col_w, vy - int(round(2 * sc)) - bb_lp[1]), lead_p, fill=accent, font=f_row_key)
                    bb_tp = draw.textbbox((0, 0), "," + tail_p, font=f_row_val)
                    draw.text((rx + key_col_w + (bb_lp[2] - bb_lp[0]), vy - bb_tp[1]), "," + tail_p, fill=pal["body"], font=f_row_val)
                else:
                    for wl in v_wrapped:
                        bb_v = draw.textbbox((0, 0), wl, font=f_row_val)
                        draw.text((rx + key_col_w, vy - bb_v[1]), wl, fill=pal["body"], font=f_row_val)
                        vy += int(round(34 * sc))
                if tot_lbl:
                    bb_tot = draw.textbbox((0, 0), tot_lbl, font=f_row_key)
                    tx_tot = rx + rw - (bb_tot[2] - bb_tot[0])
                    ty_tot = row_top + max(int(round(14 * sc)), (slot_h - (bb_tot[3] - bb_tot[1])) // 2 - int(round(4 * sc)))
                    draw.text((tx_tot, ty_tot - bb_tot[1]), tot_lbl, fill=accent, font=f_row_key)
            elif kp:
                # Stacked editorial row: Key on line 1, body value cleanly right beneath
                v_wrapped = _wrap_text(draw, vp, f_row_val, rw)[:2]
                tot_h = int(round(36 * sc)) + len(v_wrapped) * int(round(32 * sc))
                ty = row_top + max(int(round(10 * sc)), (slot_h - tot_h) // 2)
                bb_k = draw.textbbox((0, 0), kp, font=f_row_key)
                draw.text((rx, ty - bb_k[1]), kp, fill=accent if idx_r == 0 else pal["key"], font=f_row_key)
                ty += int(round(36 * sc))
                for wl in v_wrapped:
                    bb_v = draw.textbbox((0, 0), wl, font=f_row_val)
                    draw.text((rx, ty - bb_v[1]), wl, fill=pal["body"], font=f_row_val)
                    ty += int(round(32 * sc))
            else:
                # Plain editorial statement row
                v_wrapped = _wrap_text(draw, vp, f_row_val, rw)[:2]
                tot_h = len(v_wrapped) * int(round(34 * sc))
                ty = row_top + max(int(round(12 * sc)), (slot_h - tot_h) // 2)
                for wl in v_wrapped:
                    bb_v = draw.textbbox((0, 0), wl, font=f_row_val)
                    draw.text((rx, ty - bb_v[1]), wl, fill=pal["body"], font=f_row_val)
                    ty += int(round(34 * sc))

            # Subtle bottom rule + optional minimalist proportional accent hairline bar
            draw.line([(rx, row_bot), (rx + rw, row_bot)], fill=pal["rule"], width=max(1, int(round(1 * sc))))
            if show_bars and met > 0:
                bar_w = max(int(round(14 * sc)), int(round(rw * (met / max_metric))))
                bar_h = max(2, int(round(3 * sc)))
                draw.rectangle([rx, row_bot - bar_h + 1, rx + bar_w, row_bot + 1], fill=accent)

            y_cur = row_bot

    return im


def render_movie_intro_image(
    intro: dict[str, Any],
    *,
    width: int = 1920,
    height: int = 1080,
    theme: str = "cinema",
    style_overrides: dict[str, Any] | None = None,
) -> Image.Image:
    """Render a full-bleed 16:9 movie-style opening title card (zero decorative pill chrome)."""
    W, H = max(320, int(width)), max(180, int(height))
    sc = H / 1080.0
    pal = _resolve_palette(theme, style_overrides)

    im = _prepare_bg_canvas(
        W, H, pal["bg"],
        bg_image=str(intro.get("bg_image") or ""),
        dim_pct=int(intro.get("bg_dim_pct") if intro.get("bg_dim_pct") is not None else 62),
    )
    draw = ImageDraw.Draw(im)

    # Subtle 2.39:1 cinema-scope letterbox bars when enabled
    lb_h = int(round(H * 0.085)) if bool(intro.get("letterbox", True)) else 0
    if lb_h > 0:
        draw.rectangle([0, 0, W, lb_h], fill=(0, 0, 0))
        draw.rectangle([0, H - lb_h, W, H], fill=(0, 0, 0))

    fam_disp = pal["font_display"]
    fam_body = pal["font_body"]
    f_title = _load_font(int(round(112 * sc)), bold=True, family=fam_disp)
    f_sub = _load_font(int(round(34 * sc)), bold=False, family=fam_body)
    f_meta = _load_font(int(round(24 * sc)), bold=False, family=fam_body)

    title_txt = _strip_emoji_for_pil(str(intro.get("title") or "Main_world")).replace(" — ", " · ")
    sub_txt = _strip_emoji_for_pil(str(intro.get("subtitle") or "")).replace(" — ", " · ")
    credit_txt = _strip_emoji_for_pil(str(intro.get("credit_line") or "")).replace(" — ", " · ")
    year_txt = _strip_emoji_for_pil(str(intro.get("year_line") or "")).replace(" — ", " · ")
    layout = str(intro.get("layout") or "centered").lower()
    accent = pal["accent"]

    margin_x = int(round(130 * sc))
    max_w = W - 2 * margin_x
    t_lines = _wrap_text(draw, title_txt, f_title, max_w)
    if len(t_lines) > 2:
        f_title = _load_font(int(round(84 * sc)), bold=True, family=fam_disp)
        t_lines = _wrap_text(draw, title_txt, f_title, max_w)[:3]
        t_step = int(round(96 * sc))
    else:
        t_step = int(round(126 * sc))

    s_lines = _wrap_text(draw, sub_txt, f_sub, int(max_w * 0.8))[:2] if sub_txt else []

    if layout == "lower_third":
        # Cinema-scope bottom-left title anchored cleanly above letterbox edge
        y = H - lb_h - int(round(108 * sc))
        if credit_txt or year_txt:
            foot_line = "  ·  ".join(x for x in (credit_txt, year_txt) if x)
            bb_m = draw.textbbox((0, 0), foot_line, font=f_meta)
            y -= (bb_m[3] - bb_m[1])
            draw.text((margin_x, y - bb_m[1]), foot_line, fill=pal["muted"], font=f_meta)
            y -= int(round(28 * sc))
        if s_lines:
            for sl in reversed(s_lines):
                bb_s = draw.textbbox((0, 0), sl, font=f_sub)
                y -= int(round(44 * sc))
                draw.text((margin_x, y - bb_s[1]), sl, fill=pal["sub"], font=f_sub)
            y -= int(round(20 * sc))
        draw.rectangle([margin_x, y, margin_x + int(round(110 * sc)), y + max(2, int(round(3 * sc)))], fill=accent)
        y -= int(round(26 * sc))
        for tl in reversed(t_lines):
            bb_t = draw.textbbox((0, 0), tl, font=f_title)
            y -= t_step
            draw.text((margin_x, y - bb_t[1]), tl, fill=pal["title"], font=f_title)
        return im

    if layout == "editorial_left":
        block_h = len(t_lines) * t_step + int(round(48 * sc)) + len(s_lines) * int(round(46 * sc))
        y = lb_h + max(int(round(90 * sc)), ((H - 2 * lb_h) - block_h) // 2 - int(round(24 * sc)))
        for tl in t_lines:
            bb_t = draw.textbbox((0, 0), tl, font=f_title)
            draw.text((margin_x, y - bb_t[1]), tl, fill=pal["title"], font=f_title)
            y += t_step
        y += int(round(14 * sc))
        draw.rectangle([margin_x, y, margin_x + int(round(120 * sc)), y + max(2, int(round(3 * sc)))], fill=accent)
        y += int(round(36 * sc))
        for sl in s_lines:
            bb_s = draw.textbbox((0, 0), sl, font=f_sub)
            draw.text((margin_x, y - bb_s[1]), sl, fill=pal["sub"], font=f_sub)
            y += int(round(46 * sc))
        foot_y = H - lb_h - int(round(78 * sc))
        if credit_txt:
            draw.text((margin_x, foot_y), credit_txt, fill=pal["muted"], font=f_meta)
        if year_txt:
            bb_y = draw.textbbox((0, 0), year_txt, font=f_meta)
            draw.text((W - margin_x - (bb_y[2] - bb_y[0]), foot_y), year_txt, fill=accent, font=f_meta)
        return im

    # Default: Centered Cinema Title
    block_h = len(t_lines) * t_step + int(round(56 * sc)) + len(s_lines) * int(round(46 * sc))
    y = lb_h + max(int(round(80 * sc)), ((H - 2 * lb_h) - block_h) // 2 - int(round(18 * sc)))
    for tl in t_lines:
        bb_t = draw.textbbox((0, 0), tl, font=f_title)
        tw = bb_t[2] - bb_t[0]
        draw.text(((W - tw) // 2, y - bb_t[1]), tl, fill=pal["title"], font=f_title)
        y += t_step
    y += int(round(16 * sc))
    rw = int(round(116 * sc))
    draw.rectangle([(W - rw) // 2, y, (W + rw) // 2, y + max(2, int(round(3 * sc)))], fill=accent)
    y += int(round(38 * sc))
    for sl in s_lines:
        bb_s = draw.textbbox((0, 0), sl, font=f_sub)
        sw_t = bb_s[2] - bb_s[0]
        draw.text(((W - sw_t) // 2, y - bb_s[1]), sl, fill=pal["sub"], font=f_sub)
        y += int(round(46 * sc))

    foot_line = "  ·  ".join(x for x in (credit_txt, year_txt) if x)
    if foot_line:
        bb_m = draw.textbbox((0, 0), foot_line, font=f_meta)
        mw = bb_m[2] - bb_m[0]
        draw.text(((W - mw) // 2, H - lb_h - int(round(78 * sc))), foot_line, fill=pal["muted"], font=f_meta)
    return im


def _parse_credits_script(raw_lines: str) -> list[tuple[str, str, str]]:
    """Parse editable credits text into ``(kind, col_a, col_b)`` entries.

    Syntax:
    * ``[SECTION]`` -> section heading
    * ``Role :: Name`` -> two-column cinema credit row
    * blank line -> vertical spacer
    * plain text -> centered credit line
    """
    out: list[tuple[str, str, str]] = []
    for raw in (raw_lines or "").splitlines():
        s = _strip_emoji_for_pil(raw).strip()
        if not s:
            out.append(("gap", "", ""))
            continue
        if s.startswith("[") and s.endswith("]") and len(s) > 2:
            out.append(("section", s[1:-1].strip(), ""))
        elif "::" in s:
            a, b = s.split("::", 1)
            out.append(("pair", a.strip(), b.strip()))
        else:
            out.append(("line", s, ""))
    return out


def render_movie_credits_roll_image(
    credits: dict[str, Any],
    *,
    width: int = 1920,
    height: int = 1080,
    theme: str = "cinema",
    style_overrides: dict[str, Any] | None = None,
) -> Image.Image:
    """Render a full-height 1920px-wide cinema scrolling credit roll canvas (enters from bottom, rests on closing)."""
    W, H = max(320, int(width)), max(180, int(height))
    sc = H / 1080.0
    pal = _resolve_palette(theme, style_overrides)

    fam_disp = pal["font_display"]
    fam_body = pal["font_body"]
    f_title = _load_font(int(round(78 * sc)), bold=True, family=fam_disp)
    f_sec = _load_font(int(round(28 * sc)), bold=True, family=fam_body)
    f_role = _load_font(int(round(27 * sc)), bold=False, family=fam_body)
    f_name = _load_font(int(round(30 * sc)), bold=True, family=fam_body)
    f_close = _load_font(int(round(46 * sc)), bold=True, family=fam_disp)
    f_sub = _load_font(int(round(26 * sc)), bold=False, family=fam_body)

    entries = _parse_credits_script(str(credits.get("lines") or ""))
    title_txt = _strip_emoji_for_pil(str(credits.get("title") or "")).replace(" — ", " · ")
    sub_txt = _strip_emoji_for_pil(str(credits.get("subtitle") or "")).replace(" — ", " · ")
    close_txt = _strip_emoji_for_pil(str(credits.get("closing_note") or "")).replace(" — ", " · ")

    # Measure total vertical height needed cleanly
    y_calc = int(round(H * 0.92))  # Starts just below bottom of first frame
    if title_txt:
        y_calc += int(round(110 * sc))
    if sub_txt:
        y_calc += int(round(56 * sc))
    y_calc += int(round(72 * sc))
    for kind, _a, _b in entries:
        if kind == "gap":
            y_calc += int(round(38 * sc))
        elif kind == "section":
            y_calc += int(round(76 * sc))
        elif kind == "pair":
            y_calc += int(round(52 * sc))
        else:
            y_calc += int(round(46 * sc))
    y_calc += int(round(H * 0.55))  # Final closing note centers cleanly at the end!
    if close_txt:
        y_calc += int(round(80 * sc))
    total_h = max(H + int(round(320 * sc)), y_calc + int(round(H * 0.45)))

    im = Image.new("RGB", (W, total_h), pal["bg"])
    draw = ImageDraw.Draw(im)
    accent = pal["accent"]
    cx = W // 2
    col_gap = int(round(44 * sc))

    y = int(round(H * 0.92))
    if title_txt:
        bb = draw.textbbox((0, 0), title_txt, font=f_title)
        draw.text((cx - (bb[2] - bb[0]) // 2, y - bb[1]), title_txt, fill=pal["title"], font=f_title)
        y += int(round(104 * sc))
    if sub_txt:
        bb = draw.textbbox((0, 0), sub_txt, font=f_sub)
        draw.text((cx - (bb[2] - bb[0]) // 2, y - bb[1]), sub_txt, fill=pal["sub"], font=f_sub)
        y += int(round(56 * sc))
    rw = int(round(96 * sc))
    draw.rectangle([cx - rw // 2, y, cx + rw // 2, y + max(2, int(round(3 * sc)))], fill=accent)
    y += int(round(74 * sc))

    for kind, a, b in entries:
        if kind == "gap":
            y += int(round(38 * sc))
        elif kind == "section":
            y += int(round(18 * sc))
            bb = draw.textbbox((0, 0), a, font=f_sec)
            draw.text((cx - (bb[2] - bb[0]) // 2, y - bb[1]), a, fill=accent, font=f_sec)
            y += int(round(58 * sc))
        elif kind == "pair":
            bb_a = draw.textbbox((0, 0), a, font=f_role)
            bb_b = draw.textbbox((0, 0), b, font=f_name)
            draw.text((cx - col_gap // 2 - (bb_a[2] - bb_a[0]), y - bb_a[1]), a, fill=pal["sub"], font=f_role)
            draw.text((cx + col_gap // 2, y - int(round(2 * sc)) - bb_b[1]), b, fill=pal["title"], font=f_name)
            y += int(round(52 * sc))
        else:
            bb = draw.textbbox((0, 0), a, font=f_name)
            draw.text((cx - (bb[2] - bb[0]) // 2, y - bb[1]), a, fill=pal["body"], font=f_name)
            y += int(round(46 * sc))

    # Closing mark centered neatly in the final viewport
    y_end = total_h - int(round(H * 0.52))
    draw.rectangle([cx - int(round(48 * sc)), y_end - int(round(36 * sc)),
                    cx + int(round(48 * sc)), y_end - int(round(33 * sc))], fill=accent)
    final_line = close_txt or sub_txt or "Thank you for watching"
    bb_c = draw.textbbox((0, 0), final_line, font=f_close)
    draw.text((cx - (bb_c[2] - bb_c[0]) // 2, y_end - bb_c[1]), final_line, fill=pal["title"], font=f_close)
    return im


def render_movie_credits_card_image(
    credits: dict[str, Any],
    *,
    width: int = 1920,
    height: int = 1080,
    theme: str = "cinema",
    style_overrides: dict[str, Any] | None = None,
) -> Image.Image:
    """Render a crisp 16:9 movie End Credits frame (preview of Scroll Roll OR static Editorial Fade Card)."""
    W, H = max(320, int(width)), max(180, int(height))
    sc = H / 1080.0
    pal = _resolve_palette(theme, style_overrides)
    mode = str(credits.get("mode") or "scroll").lower()

    if mode == "scroll":
        # Show the actual live cinema credit roll frame (composed cleanly at the main cast section)
        roll = render_movie_credits_roll_image(credits, width=W, height=H, theme=theme, style_overrides=style_overrides)
        crop_y = min(max(0, roll.height - H), int(round(H * 0.80)))
        frame = roll.crop((0, crop_y, W, crop_y + H))
        if bool(credits.get("letterbox", False)):
            lb_h = int(round(H * 0.085))
            dr = ImageDraw.Draw(frame)
            dr.rectangle([0, 0, W, lb_h], fill=(0, 0, 0))
            dr.rectangle([0, H - lb_h, W, H], fill=(0, 0, 0))
        return frame

    # Static Editorial Fade Card mode (asymmetric 2-column closing credits matching Trivia Cards)
    split_x = int(round(W * 0.40))
    im = _prepare_bg_canvas(
        W, H, pal["bg"],
        bg_image=str(credits.get("bg_image") or ""),
        dim_pct=int(credits.get("bg_dim_pct") if credits.get("bg_dim_pct") is not None else 78),
    )
    draw = ImageDraw.Draw(im)
    if not str(credits.get("bg_image") or "").strip():
        draw.rectangle([split_x, 0, W, H], fill=pal["right_bg"])
    draw.line([(split_x, int(round(76 * sc))), (split_x, H - int(round(76 * sc)))],
              fill=pal["rule"], width=max(1, int(round(1.5 * sc))))

    fam_disp = pal["font_display"]
    fam_body = pal["font_body"]
    f_title = _load_font(int(round(68 * sc)), bold=True, family=fam_disp)
    f_sub = _load_font(int(round(28 * sc)), bold=False, family=fam_body)
    f_sec = _load_font(int(round(24 * sc)), bold=True, family=fam_body)
    f_role = _load_font(int(round(24 * sc)), bold=False, family=fam_body)
    f_name = _load_font(int(round(26 * sc)), bold=True, family=fam_body)
    f_foot = _load_font(int(round(21 * sc)), bold=False, family=fam_body)
    accent = pal["accent"]

    left_x = int(round(96 * sc))
    left_w = split_x - left_x - int(round(64 * sc))
    y = int(round(132 * sc))
    title_txt = _strip_emoji_for_pil(str(credits.get("title") or "Thank you for watching")).replace(" — ", " · ")
    sub_txt = _strip_emoji_for_pil(str(credits.get("subtitle") or "")).replace(" — ", " · ")
    close_txt = _strip_emoji_for_pil(str(credits.get("closing_note") or "")).replace(" — ", " · ")

    for tl in _wrap_text(draw, title_txt, f_title, left_w)[:3]:
        bb = draw.textbbox((0, 0), tl, font=f_title)
        draw.text((left_x, y - bb[1]), tl, fill=pal["title"], font=f_title)
        y += int(round(78 * sc))
    y += int(round(20 * sc))
    draw.rectangle([left_x, y, left_x + int(round(88 * sc)), y + max(2, int(round(3 * sc)))], fill=accent)
    y += int(round(34 * sc))
    if sub_txt:
        for sl in _wrap_text(draw, sub_txt, f_sub, left_w)[:2]:
            bb = draw.textbbox((0, 0), sl, font=f_sub)
            draw.text((left_x, y - bb[1]), sl, fill=pal["sub"], font=f_sub)
            y += int(round(40 * sc))
    if close_txt:
        draw.text((left_x, H - int(round(104 * sc))), close_txt, fill=pal["muted"], font=f_foot)

    # Right column: clean compact cast & credits table
    entries = [e for e in _parse_credits_script(str(credits.get("lines") or "")) if e[0] != "gap"]
    rx = split_x + int(round(76 * sc))
    rw = W - rx - int(round(96 * sc))
    ry = int(round(112 * sc))
    max_y = H - int(round(96 * sc))
    for kind, a, b in entries:
        if ry > max_y - int(round(42 * sc)):
            break
        if kind == "section":
            ry += int(round(14 * sc))
            draw.text((rx, ry), a, fill=accent, font=f_sec)
            ry += int(round(38 * sc))
            draw.line([(rx, ry), (rx + rw, ry)], fill=pal["rule"], width=1)
            ry += int(round(16 * sc))
        elif kind == "pair":
            draw.text((rx, ry), a, fill=pal["sub"], font=f_role)
            bb_b = draw.textbbox((0, 0), b, font=f_name)
            draw.text((rx + rw - (bb_b[2] - bb_b[0]), ry - int(round(2 * sc))), b, fill=pal["title"], font=f_name)
            ry += int(round(44 * sc))
        else:
            draw.text((rx, ry), a, fill=pal["body"], font=f_role)
            ry += int(round(40 * sc))

    if bool(credits.get("letterbox", False)):
        lb_h = int(round(H * 0.085))
        draw.rectangle([0, 0, W, lb_h], fill=(0, 0, 0))
        draw.rectangle([0, H - lb_h, W, H], fill=(0, 0, 0))
    return im


# ---------------------------------------------------------------------------
# Video & End-Credits / Markdown Exporters
# ---------------------------------------------------------------------------

def render_trivia_video(
    cards: list[dict[str, Any]],
    out_mp4: str,
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    fade_sec: float = 0.75,
    gap_sec: float = 0.25,
    theme: str = "cinema",
    style_overrides: dict[str, Any] | None = None,
    intro: dict[str, Any] | None = None,
    credits: dict[str, Any] | None = None,
    music_path: str = "",
    music_start_sec: float = 0.0,
    normalize_audio: bool = True,
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Render Movie Intro + enabled Trivia Cards + Movie End Credits (scroll or card) into a single MP4."""
    active = [c for c in (cards or []) if c.get("enabled", True)]
    use_intro = bool(isinstance(intro, dict) and intro.get("enabled", False))
    use_credits = bool(isinstance(credits, dict) and credits.get("enabled", False))
    if not active and not use_intro and not use_credits:
        raise ValueError("Nothing is enabled! Check at least one Trivia category/card, Movie Intro, or End Credits.")

    ffmpeg = cm_mod._find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg not found. Install FFmpeg or make sure it is available in PATH.")

    W, H = max(640, int(width)), max(360, int(height))
    fps = max(24, min(60, int(fps)))
    fade = max(0.15, min(2.0, float(fade_sec)))
    gap = max(0.0, min(2.0, float(gap_sec)))
    pal = _resolve_palette(theme, style_overrides)
    bg_hex = "#{:02x}{:02x}{:02x}".format(*pal["bg_edge"])

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)

    total_parts = len(active) + (1 if use_intro else 0) + (1 if use_credits else 0)
    step_i = 0
    total_sec = 0.0

    with tempfile.TemporaryDirectory(prefix="mcsm_trivia_") as tmp:
        seg_paths: list[str] = []

        def _encode_still(im: Image.Image, seg_name: str, hold_s: float, label: str) -> float:
            nonlocal total_sec
            hold_c = max(2.0, min(30.0, float(hold_s)))
            seg_dur = fade + hold_c + fade + gap
            total_sec += seg_dur
            fade_out_start = max(0.05, fade + hold_c)
            png_p = os.path.join(tmp, f"{seg_name}.png")
            im.save(png_p, format="PNG", compress_level=1)
            seg_p = os.path.join(tmp, f"{seg_name}.mp4")
            vf = (
                f"format=yuv420p,"
                f"fade=t=in:st=0:d={fade:.3f}:color={bg_hex},"
                f"fade=t=out:st={fade_out_start:.3f}:d={fade:.3f}:color={bg_hex}"
            )
            cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-loop", "1", "-framerate", str(fps), "-t", f"{seg_dur:.3f}",
                "-i", png_p,
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                "-pix_fmt", "yuv420p", "-r", str(fps), "-an",
                seg_p,
            ]
            cm_mod._run_ffmpeg_cancelable(cmd, label=label)
            seg_paths.append(seg_p)
            return seg_dur

        # 1. Optional Movie Opening Intro
        if use_intro and intro is not None:
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("Movie render cancelled.")
            prog_mod.report(step_i, total_parts + 2, "Rendering Movie Opening Intro…")
            im_in = render_movie_intro_image(intro, width=W, height=H, theme=theme, style_overrides=style_overrides)
            _encode_still(im_in, "000_intro", float(intro.get("hold_sec") or 5.0), "Movie Intro")
            step_i += 1

        # 2. Enabled Server Trivia Cards
        for idx, card in enumerate(active, 1):
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("Server Trivia render cancelled.")
            prog_mod.report(step_i, total_parts + 2, f"Rendering trivia card {idx}/{len(active)}: {card.get('title', '')[:36]}…")
            im = render_trivia_card_image(card, width=W, height=H, theme=theme, style_overrides=style_overrides)
            _encode_still(im, f"card_{idx:03d}", float(card.get("hold_sec") or 5.5), f"Trivia card {idx}/{len(active)}")
            step_i += 1

        # 3. Optional Movie End Credits (Scrolling Cinema Roll OR Editorial Fade Card)
        if use_credits and credits is not None:
            if prog_mod.is_cancelled():
                raise prog_mod.CancelledError("Movie render cancelled.")
            cmode = str(credits.get("mode") or "scroll").lower()
            cdur = max(6.0, min(120.0, float(credits.get("duration_sec") or 20.0)))
            if cmode == "scroll":
                prog_mod.report(step_i, total_parts + 2, f"Rendering Movie Scrolling End Credits ({cdur:.0f}s)…")
                roll_im = render_movie_credits_roll_image(credits, width=W, height=H, theme=theme, style_overrides=style_overrides)
                roll_png = os.path.join(tmp, "999_credits_roll.png")
                roll_im.save(roll_png, format="PNG", compress_level=1)
                travel_px = max(1, roll_im.height - H)
                scroll_t = max(4.0, cdur - 2.6)  # Hold closing note cleanly at bottom for ~2.2s before fade-out
                px_per_sec = travel_px / scroll_t
                fade_out_st = max(1.0, cdur - max(1.0, fade))
                vf_parts = [
                    f"crop={W}:{H}:0:'min({travel_px},max(0,(t-0.35)*{px_per_sec:.4f}))'",
                ]
                if bool(credits.get("letterbox", False)):
                    lb_h = int(round(H * 0.085))
                    vf_parts.append(f"drawbox=x=0:y=0:w={W}:h={lb_h}:color=black:t=fill")
                    vf_parts.append(f"drawbox=x=0:y={H - lb_h}:w={W}:h={lb_h}:color=black:t=fill")
                vf_parts.extend([
                    "format=yuv420p",
                    f"fade=t=in:st=0:d={fade:.3f}:color={bg_hex}",
                    f"fade=t=out:st={fade_out_st:.3f}:d={max(1.0, fade):.3f}:color={bg_hex}",
                ])
                seg_cr = os.path.join(tmp, "999_credits.mp4")
                cmd_cr = [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-loop", "1", "-framerate", str(fps), "-t", f"{cdur:.3f}",
                    "-i", roll_png,
                    "-vf", ",".join(vf_parts),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                    "-pix_fmt", "yuv420p", "-r", str(fps), "-an",
                    seg_cr,
                ]
                cm_mod._run_ffmpeg_cancelable(cmd_cr, label="Movie End Credits Roll")
                seg_paths.append(seg_cr)
                total_sec += cdur
            else:
                prog_mod.report(step_i, total_parts + 2, "Rendering Movie End Credits Card…")
                im_cr = render_movie_credits_card_image(credits, width=W, height=H, theme=theme, style_overrides=style_overrides)
                _encode_still(im_cr, "999_credits", min(20.0, cdur), "Movie End Credits Card")
            step_i += 1

        concat_txt = os.path.join(tmp, "concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as fh:
            for sp in seg_paths:
                esc = sp.replace("\\", "/").replace("'", "'\\''")
                fh.write(f"file '{esc}'\n")

        out_part = out_abs + ".part.mp4"
        mp = str(music_path or "").strip()
        if mp and os.path.isfile(mp):
            prog_mod.report(total_parts, total_parts + 2, "Mixing background music & normalizing (-14 LUFS)…")
            st_s = max(0.0, float(music_start_sec or 0.0))
            af_parts = [
                "aformat=sample_rates=48000:channel_layouts=stereo",
                f"atrim=start=0:duration={total_sec:.3f}",
                "asetpts=PTS-STARTPTS",
            ]
            if normalize_audio and total_sec >= 2.5:
                af_parts.append("loudnorm=I=-14:TP=-1.5:LRA=11")
            fi = min(0.8, total_sec * 0.12)
            fo = min(2.4, total_sec * 0.18)
            af_parts.append(f"afade=t=in:st=0:d={fi:.3f}")
            if total_sec > fi + fo + 0.3:
                af_parts.append(f"afade=t=out:st={max(0.0, total_sec - fo):.3f}:d={fo:.3f}")
            cmd_fin = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_txt,
                "-ss", f"{st_s:.3f}", "-i", mp,
                "-filter_complex", f"[1:a]{','.join(af_parts)}[aout]",
                "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "320k",
                "-shortest", "-movflags", "+faststart",
                out_part,
            ]
        else:
            prog_mod.report(total_parts, total_parts + 2, "Joining Movie Trivia MP4…")
            cmd_fin = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_txt,
                "-c:v", "copy", "-movflags", "+faststart",
                out_part,
            ]

        cm_mod._run_ffmpeg_cancelable(cmd_fin, label="Finalizing Server Trivia Movie MP4")
        os.replace(out_part, out_abs)

    prog_mod.report(total_parts + 2, total_parts + 2, "Done!")
    size_mb = os.path.getsize(out_abs) / (1024 * 1024) if os.path.isfile(out_abs) else 0.0
    if say:
        say(f"Rendered Server Trivia Movie MP4: {out_abs} ({len(active)} cards, {total_sec:.1f}s, {size_mb:.1f} MB)")
    return {
        "out_path": out_abs,
        "cards": len(active),
        "has_intro": use_intro,
        "has_credits": use_credits,
        "duration_sec": round(total_sec, 1),
        "size_mb": round(size_mb, 2),
    }


def export_trivia_cards_to_credits(
    world_dir: str,
    cards: list[dict[str, Any]],
    *,
    theme: str = "cinema",
    style_overrides: dict[str, Any] | None = None,
    intro: dict[str, Any] | None = None,
    credits: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render enabled trivia cards (and optional Intro / Credits cards) to PNGs and append to End Credits."""
    active = [c for c in (cards or []) if c.get("enabled", True)]
    use_intro = bool(isinstance(intro, dict) and intro.get("enabled", False))
    use_credits = bool(isinstance(credits, dict) and credits.get("enabled", False))
    if not active and not use_intro and not use_credits:
        raise ValueError("Nothing is checked/enabled! Check at least one category, Intro, or End Credits first.")

    wdir = dt_mod.resolve_world_dir(world_dir)
    out_dir = os.path.join(wdir, "trivia_cards")
    os.makedirs(out_dir, exist_ok=True)

    cur = cm_mod.load_picks(wdir)
    items = list(cur.get("items") or [])
    existing_idx = {str(it.get("id") or ""): i for i, it in enumerate(items)}

    added = 0
    updated = 0
    today = datetime.now().strftime("%Y-%m-%d")

    def _upsert(item_id: str, png_path: str, caption: str) -> None:
        nonlocal added, updated
        entry = {
            "id": item_id,
            "kind": "image",
            "file": "",
            "abs_path": png_path,
            "day": today,
            "author": "Server Trivia",
            "caption": caption,
            "has_rec": True,
            "layout": "solo",
            "fit_mode": "fit",
            "frame_style": "none",
            "comment": "",
            "show_comment_on_video": False,
        }
        if item_id in existing_idx:
            items[existing_idx[item_id]] = entry
            updated += 1
        else:
            items.append(entry)
            existing_idx[item_id] = len(items) - 1
            added += 1

    exported = 0
    if use_intro and intro is not None:
        p_in = os.path.join(out_dir, "trivia_movie_intro.png")
        render_movie_intro_image(intro, width=1920, height=1080, theme=theme, style_overrides=style_overrides).save(p_in, format="PNG")
        _upsert("server_trivia::__intro__", p_in, str(intro.get("title") or "Movie Intro"))
        exported += 1

    for idx, card in enumerate(active, 1):
        cid = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(card.get("id") or f"trivia_{idx}")).strip("_")
        png_path = os.path.join(out_dir, f"trivia_{cid}.png")
        im = render_trivia_card_image(card, width=1920, height=1080, theme=theme, style_overrides=style_overrides)
        im.save(png_path, format="PNG")
        _upsert(f"server_trivia::{cid}", png_path, str(card.get("title") or "Server Trivia"))
        exported += 1

    if use_credits and credits is not None:
        p_cr = os.path.join(out_dir, "trivia_movie_credits.png")
        render_movie_credits_card_image(
            {**credits, "mode": "card"},
            width=1920, height=1080, theme=theme, style_overrides=style_overrides,
        ).save(p_cr, format="PNG")
        _upsert("server_trivia::__credits__", p_cr, str(credits.get("title") or "Movie End Credits"))
        exported += 1

    cm_mod.save_picks(wdir, items, cur.get("settings"))
    return {"added": added, "updated": updated, "total_exported": exported, "folder": out_dir}


def export_trivia_markdown(
    world_dir: str,
    cards: list[dict[str, Any]],
    *,
    out_md: str = "",
    only_enabled: bool = True,
) -> str:
    """Export selected (or all) trivia cards as a clean Markdown document."""
    wdir = dt_mod.resolve_world_dir(world_dir)
    wname = os.path.basename(wdir.rstrip("\\/")) or "Main_world"
    target = out_md or os.path.join(wdir, "Server_Trivia_Selected.md")
    chosen = [c for c in (cards or []) if (not only_enabled or c.get("enabled", True))]

    lines = [
        f"# {wname} — Server Trivia Cards",
        "",
        f"> Exported {len(chosen)} card(s) from MCSM Server Trivia Studio.",
        "",
    ]
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in chosen:
        by_cat[str(c.get("category") or "milestones")].append(c)

    for ck, ic, lbl, _col, _desc in TRIVIA_CATEGORIES:
        clist = by_cat.get(ck) or []
        if not clist:
            continue
        lines.append(f"## {ic} {lbl}")
        lines.append("")
        for c in clist:
            lines.append(f"### {c.get('title') or 'Untitled'}")
            if c.get("subtitle"):
                lines.append(f"*{c['subtitle']}*")
            lines.append("")
            for ln in (c.get("lines") or []):
                lines.append(f"- {ln}")
            lines.append("")

    with open(target, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return target
