"""Master Ideation & Fixed Sequence Order Maker (Storyboard Planner).

Lets creators combine everything they have already edited in Flashback Studio, top suggested
moments from Find Moments, Discord memories, and custom B-roll / stationary pan shots (e.g. a
peaceful sunset pan of base builds for the outro) into a single fixed, lockable master order.

Key features:
- Persists named Master Plans in ``%LOCALAPPDATA%\\mcsm\\master_plans\\<id>.json``.
- Auto-computes cumulative movie runtime, per-song continuous playback splits
  (``0:00->0:30``, ``-> 0:30->0:45``), YouTube copyright badges, and Flashback sync warnings.
- Smart ``auto_build_plan`` ideation generator supporting multiple story-arc templates
  (Classic Movie Arc with Peaceful Outro, Chronological Year-in-Review, Hype Reel, Existing Only).
- 1-click ``apply_order_to_flashback`` to stamp exact ``seq_order`` numbers onto every linked
  Flashback Studio replay so the sequence never drifts.
- 1-click ``sync_plan_to_montage`` to push both clip order AND continuous chapter song spans into
  a Montage project ready for rendering or DaVinci Resolve ``.fcpxml`` export.
- Exports a thorough Production Shot Sheet (``.md`` or interactive ``.html``).

Pure Python standard library + internal ``mcsm`` helpers; never modifies original recordings or songs.
"""

from __future__ import annotations

import html
import json
import os
import re
import uuid
from datetime import datetime, timezone

from . import copyright_test as cpy
from . import fbpanel
from . import montage as mo_proj
from . import music_match as mm

VERSION = 1

KIND_EXISTING = "existing_edit"
KIND_MOMENT = "moment"
KIND_DISCORD = "discord"
KIND_CUSTOM = "custom_shot"

KIND_LABELS: dict[str, str] = {
    KIND_EXISTING: "🎬 Existing Edit",
    KIND_MOMENT: "⭐ Moment",
    KIND_DISCORD: "📸 Discord",
    KIND_CUSTOM: "🎥 Custom Shot",
}

VIBE_ENERGY: dict[str, tuple[float, str, str]] = {
    # vibe_id: (energy 0..1, short badge, hex color for story arc strip)
    "epic":      (0.95, "🔥 Epic",      "#e05d44"),
    "hype":      (0.88, "⚡ Hype",      "#f59e0b"),
    "chaotic":   (0.82, "💥 Chaotic",   "#ec4899"),
    "adventure": (0.62, "🧭 Adventure", "#10b981"),
    "tense":     (0.55, "🌑 Tense",     "#8b5cf6"),
    "emotional": (0.40, "💜 Emotional", "#6366f1"),
    "chill":     (0.24, "🕊 Peaceful",  "#38bdf8"),
}

TRANSITION_OPTIONS: tuple[str, ...] = (
    "Continue song",
    "Crossfade song",
    "Cut on beat drop",
    "Fade to black",
    "Fade to peaceful outro",
    "Hard cut",
)

PLAN_GROUPS: tuple[str, ...] = (
    "Active / Main",
    "Draft",
    "Idea",
    "Final",
    "Archived",
)

_GROUP_RANK: dict[str, int] = {
    "active / main": 0,
    "final": 1,
    "draft": 2,
    "idea": 3,
    "archived": 4,
}

TEMPLATES: tuple[dict, ...] = (
    {
        "id": "classic_arc",
        "label": "Classic Movie Arc (Intro → Rising → Climax → Peaceful Outro)",
        "desc": "Builds energy across 4 story acts, then slows down into a peaceful stationary pan of your builds.",
    },
    {
        "id": "chronological",
        "label": "Chronological Year-in-Review (Earliest → Latest + Peaceful Outro)",
        "desc": "Follows the real timeline from start of the year to the end, closing with a calm base showcase.",
    },
    {
        "id": "hype_reel",
        "label": "Hype Highlight Reel (Fast Hook → Pop-Offs → Boss Climax → Chill Credits)",
        "desc": "Opens strong with your best edits, stacks action & chaos, then lands gently on credits.",
    },
    {
        "id": "existing_only",
        "label": "My Existing Flashback Edits Only (+ Peaceful Outro)",
        "desc": "Locks in every replay you already edited in Flashback Studio, plus a peaceful ending showcase.",
    },
)

CUSTOM_SHOT_PRESETS: tuple[dict, ...] = (
    {
        "id": "peaceful_pan_base",
        "label": "Peaceful Stationary Pan — Main Base & Buildings (Outro)",
        "act": "Act V: Peaceful Outro — Base Showcase",
        "title": "Stationary Sunset Pan — Main Base & Landmarks",
        "vibe": "chill",
        "duration_sec": 35.0,
        "transition": "Fade to peaceful outro",
        "camera_notes": "Stationary wide pan across main base & builds at sunset (Golden Hour, slow yaw sweep, HUD hidden, shaders on).",
    },
    {
        "id": "aerial_base_glide",
        "label": "Slow Aerial Glide Over Finished Builds (Outro)",
        "act": "Act V: Peaceful Outro — Base Showcase",
        "title": "Slow Aerial Glide — Houses, Farms & Monuments",
        "vibe": "chill",
        "duration_sec": 30.0,
        "transition": "Continue song",
        "camera_notes": "Gentle high-altitude camera glide smoothly framing each player's builds; zero sudden cuts.",
    },
    {
        "id": "outro_credits",
        "label": "Outro Credits & Server Year Stamp",
        "act": "Act V: Peaceful Outro — Base Showcase",
        "title": "Outro Credits — Twilight Base Vista & Player Roster",
        "vibe": "emotional",
        "duration_sec": 22.0,
        "transition": "Fade to black",
        "camera_notes": "Hold on calm twilight view of the base while player names & year stamp fade in; gently fade song to silence.",
    },
    {
        "id": "opening_title",
        "label": "Opening Title Card / Cold Open",
        "act": "Act I: Opening & Early Memories",
        "title": "Opening Title Card — World Establishing Shot",
        "vibe": "adventure",
        "duration_sec": 14.0,
        "transition": "Crossfade song",
        "camera_notes": "Slow cinematic push-in toward spawn or central landmark with 3D world title text.",
    },
    {
        "id": "chapter_break",
        "label": "Chapter Transition / Scenic Interlude",
        "act": "Act II: Rising Action & Highlights",
        "title": "Scenic Interlude — Day-to-Night Timelapse",
        "vibe": "adventure",
        "duration_sec": 10.0,
        "transition": "Crossfade song",
        "camera_notes": "Short stationary sunrise/sunset timelapse bridging two chapters and resetting pacing.",
    },
    {
        "id": "discord_collage",
        "label": "Discord Screenshots & Chat Collage (Bridging Missing Footage)",
        "act": "Act II: Rising Action & Highlights",
        "title": "Discord Memories — Screenshot & Chat Montage",
        "vibe": "chaotic",
        "duration_sec": 18.0,
        "transition": "Cut on beat drop",
        "camera_notes": "Pop in 4–6 dated Discord screenshots & funny quotes synced to beats for days without replay footage.",
    },
)


def plans_dir() -> str:
    env = os.environ.get("MCSM_MASTER_PLANS_DIR")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "mcsm", "master_plans")


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (name or "master-plan").strip().lower()).strip("-")
    return s or "master-plan"


def plan_path(plan_id: str) -> str:
    return os.path.join(plans_dir(), f"{_slug(plan_id)}.json")


def new_item(title: str = "New Shot", **extra) -> dict:
    kind = str(extra.pop("kind", KIND_CUSTOM) or KIND_CUSTOM)
    if kind not in KIND_LABELS:
        kind = KIND_CUSTOM
    vibe = str(extra.pop("vibe", "adventure") or "adventure").lower()
    if vibe not in VIBE_ENERGY:
        vibe = "adventure"
    song_file = str(extra.pop("song_file", "") or "").strip()
    song_name = str(extra.pop("song_name", "") or "").strip()
    if song_file and not song_name:
        song_name = cpy.clean_song_title(song_file)
    try:
        dur = max(2.0, float(extra.pop("duration_sec", 25.0) or 25.0))
    except (TypeError, ValueError):
        dur = 25.0
    return {
        "id": str(extra.pop("id", "") or uuid.uuid4().hex[:8]),
        "act": str(extra.pop("act", "Act I: Opening & Early Memories") or "Act I: Opening & Early Memories").strip(),
        "kind": kind,
        "title": str(title or "New Shot").strip(),
        "vibe": vibe,
        "duration_sec": round(dur, 1),
        "song_file": song_file,
        "song_name": song_name,
        "song_offset_sec": max(0.0, float(extra.pop("song_offset_sec", 0.0) or 0.0)),
        "transition": str(extra.pop("transition", "Continue song") or "Continue song").strip(),
        "camera_notes": str(extra.pop("camera_notes", "") or "").strip(),
        "notes": str(extra.pop("notes", "") or "").strip(),
        "date": str(extra.pop("date", "") or "").strip(),
        "mc_version": str(extra.pop("mc_version", "") or "").strip(),
        "flashback_dir": str(extra.pop("flashback_dir", "") or "").strip(),
        "replay_uuid": str(extra.pop("replay_uuid", "") or "").strip(),
        "moment_id": str(extra.pop("moment_id", "") or "").strip(),
        "clip_path": str(extra.pop("clip_path", "") or "").strip(),
        "done": bool(extra.pop("done", False)),
    }


def _normalize_plan(doc: dict) -> dict:
    raw_grp = str(doc.get("group") or "").strip()
    if not raw_grp:
        raw_grp = "Active / Main" if bool(doc.get("locked", False)) else "Draft"
    items = [new_item(**it) for it in (doc.get("items") or []) if isinstance(it, dict)]
    raw_acts: list[str] = []
    seen_a: set[str] = set()
    for a in (doc.get("acts") or []):
        s = str(a or "").strip()
        if s and s not in seen_a:
            seen_a.add(s)
            raw_acts.append(s)
    for it in items:
        s = (it.get("act") or "").strip()
        if s and s not in seen_a:
            seen_a.add(s)
            raw_acts.append(s)
    return {
        "version": VERSION,
        "id": _slug(doc.get("id") or doc.get("name") or "master-plan"),
        "name": str(doc.get("name") or doc.get("id") or "Untitled Master Plan").strip(),
        "year": str(doc.get("year") or "").strip(),
        "group": raw_grp,
        "locked": bool(doc.get("locked", False)),
        "template": str(doc.get("template") or "classic_arc").strip(),
        "notes": str(doc.get("notes") or "").strip(),
        "updated_at": str(doc.get("updated_at") or datetime.now(timezone.utc).isoformat(timespec="seconds")),
        "acts": raw_acts,
        "items": items,
    }


def list_plans(*, year: str = "", group: str = "") -> list[dict]:
    d = plans_dir()
    if not os.path.isdir(d):
        return []
    out: list[dict] = []
    yr_f = (year or "").strip()
    grp_f = (group or "").strip().lower()
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith(".json"):
            continue
        p = os.path.join(d, name)
        try:
            with open(p, encoding="utf-8") as fh:
                doc = _normalize_plan(json.load(fh))
        except (OSError, ValueError):
            continue
        if yr_f and yr_f.lower() != "all years":
            if yr_f.lower() == "unassigned":
                if doc.get("year"):
                    continue
            elif (doc.get("year") or "") != yr_f:
                continue
        if grp_f and grp_f != "all groups" and (doc.get("group") or "").lower() != grp_f:
            continue
        out.append(doc)
    out.sort(key=lambda x: (
        -(int(x["year"]) if (x.get("year") or "").isdigit() else 0),
        _GROUP_RANK.get((x.get("group") or "draft").lower(), 2),
        (x.get("name") or "").lower(),
    ))
    return out


def suggest_unique_name(base_name: str, *, plans: list[dict] | None = None) -> str:
    """Return a clean unique display name (e.g. ``'2025 Master Plan — Draft 2'`` if taken)."""
    clean = (base_name or "Master Plan").strip()
    existing = plans if plans is not None else list_plans()
    taken = {(p.get("name") or "").strip().lower() for p in existing}
    if clean.lower() not in taken:
        return clean
    stem = re.sub(r"\s*[—–-]\s*Draft\s+\d+\s*$", "", clean, flags=re.I).strip() or clean
    n = 2
    while f"{stem} — Draft {n}".lower() in taken:
        n += 1
    return f"{stem} — Draft {n}"


def load_plan(plan_id: str) -> dict:
    p = plan_path(plan_id)
    if not os.path.isfile(p):
        raise FileNotFoundError(f"master plan not found: {plan_id}")
    with open(p, encoding="utf-8") as fh:
        return _normalize_plan(json.load(fh))


def save_plan(plan: dict) -> str:
    doc = _normalize_plan(plan)
    doc["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    p = plan_path(doc["id"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    os.replace(tmp, p)
    if not os.environ.get("MCSM_MASTERPLANS_DIR"):
        try:
            from . import backup as _bk
            _bk.auto_backup_if_needed("plan_save")
        except Exception:
            pass
    return p


def create_plan(name: str, year: str = "", template: str = "classic_arc", group: str = "Draft", notes: str = "") -> dict:
    unique_name = suggest_unique_name(name)
    base_id = _slug(unique_name)
    pid = base_id
    n = 2
    while os.path.exists(plan_path(pid)):
        pid = f"{base_id}-{n}"
        n += 1
    doc = _normalize_plan({
        "id": pid,
        "name": unique_name,
        "year": year.strip(),
        "group": (group or "Draft").strip() or "Draft",
        "template": template,
        "notes": notes.strip(),
    })
    save_plan(doc)
    return doc


def rename_plan(
    plan_id: str,
    *,
    name: str | None = None,
    year: str | None = None,
    group: str | None = None,
    notes: str | None = None,
) -> dict:
    """Update a Master Plan's name, year, draft group, and/or notes in place."""
    doc = load_plan(plan_id)
    if name is not None and name.strip():
        doc["name"] = name.strip()
    if year is not None:
        doc["year"] = year.strip()
    if group is not None and group.strip():
        doc["group"] = group.strip()
    if notes is not None:
        doc["notes"] = notes.strip()
    save_plan(doc)
    return doc


def delete_plan(plan_id: str) -> bool:
    p = plan_path(plan_id)
    if os.path.isfile(p):
        os.remove(p)
        return True
    return False


def list_acts(plan: dict) -> list[str]:
    """Return distinct Act / Chapter names in order (including user-created empty Acts)."""
    seen: set[str] = set()
    acts: list[str] = []
    # Preserve shot order first, then any empty declared acts at their saved position
    shot_acts: list[str] = []
    for it in plan.get("items") or []:
        a = (it.get("act") or "").strip() or "Unassigned"
        if a not in seen:
            seen.add(a)
            shot_acts.append(a)
    declared = [str(a or "").strip() for a in (plan.get("acts") or []) if str(a or "").strip()]
    if not declared:
        return shot_acts
    # Merge: keep declared order for empty acts while respecting current shot_acts order
    out = list(shot_acts)
    for pos, a in enumerate(declared):
        if a not in seen:
            seen.add(a)
            out.insert(min(pos, len(out)), a)
    return out


def add_act(plan: dict, act_name: str, *, position: int | None = None) -> bool:
    """Create a brand-new (initially empty) Act / Chapter in *plan* so you can move or add shots into it."""
    nm = (act_name or "").strip()
    if not nm:
        return False
    cur = list_acts(plan)
    if nm in cur:
        return False
    if position is None or position < 0 or position >= len(cur):
        cur.append(nm)
    else:
        cur.insert(int(position), nm)
    plan["acts"] = cur
    save_plan(plan)
    return True


def rename_act(plan: dict, old_act: str, new_act: str) -> int:
    """Rename every shot (and declared entry) belonging to *old_act* to *new_act* and save the plan."""
    old_k = (old_act or "").strip()
    new_k = (new_act or "").strip()
    if not old_k or not new_k or old_k == new_k:
        return 0
    changed = 0
    for it in plan.get("items") or []:
        if (it.get("act") or "").strip() == old_k:
            it["act"] = new_k
            changed += 1
    acts = list_acts(plan)
    had_declared = old_k in (plan.get("acts") or [])
    new_acts: list[str] = []
    for a in (plan.get("acts") or acts):
        v = new_k if a == old_k else a
        if v and v not in new_acts:
            new_acts.append(v)
    if new_k not in new_acts:
        new_acts.append(new_k)
    plan["acts"] = new_acts
    if changed or had_declared:
        save_plan(plan)
    return changed


def delete_act(plan: dict, act_name: str, *, move_shots_to: str | None = None, remove_shots: bool = False) -> dict:
    """Delete an Act — either reassigning its shots to *move_shots_to* (safe), removing them, or deleting if empty."""
    tgt = (act_name or "").strip()
    if not tgt:
        return {"removed_shots": 0, "moved_shots": 0, "deleted": False}
    moved = 0
    removed = 0
    if move_shots_to and move_shots_to.strip() and move_shots_to.strip() != tgt:
        dest = move_shots_to.strip()
        for it in plan.get("items") or []:
            if (it.get("act") or "").strip() == tgt:
                it["act"] = dest
                moved += 1
        acts = [a for a in list_acts(plan) if a != tgt]
        if dest not in acts:
            acts.append(dest)
        plan["acts"] = acts
    elif remove_shots:
        before = len(plan.get("items") or [])
        plan["items"] = [it for it in (plan.get("items") or []) if (it.get("act") or "").strip() != tgt]
        removed = before - len(plan["items"])
        plan["acts"] = [a for a in (plan.get("acts") or []) if a != tgt]
    else:
        # Only remove if empty
        if any((it.get("act") or "").strip() == tgt for it in (plan.get("items") or [])):
            return {"removed_shots": 0, "moved_shots": 0, "deleted": False}
        plan["acts"] = [a for a in (plan.get("acts") or []) if a != tgt]
    save_plan(plan)
    return {"removed_shots": removed, "moved_shots": moved, "deleted": True}


def merge_acts(plan: dict, source_act: str, target_act: str) -> int:
    """Merge all shots from *source_act* into *target_act* and remove *source_act*."""
    res = delete_act(plan, source_act, move_shots_to=target_act)
    return int(res.get("moved_shots") or 0)


def _roman(n: int) -> str:
    vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    rem = max(1, int(n))
    for v, sym in vals:
        while rem >= v:
            out += sym
            rem -= v
    return out


def autonumber_acts(plan: dict) -> int:
    """Re-number all Act prefixes cleanly as ``Act I: …``, ``Act II: …``, ``Act III: …`` in current order."""
    acts = list_acts(plan)
    if not acts:
        return 0
    mapping: dict[str, str] = {}
    new_acts: list[str] = []
    changed = 0
    for idx_i, a in enumerate(acts, 1):
        clean_tail = re.sub(r"^\s*Act\s+[IVXLC0-9]+[A-Z]?\s*[:—–-]\s*", "", a, flags=re.I).strip() or a
        renamed = f"Act {_roman(idx_i)}: {clean_tail}"
        mapping[a] = renamed
        new_acts.append(renamed)
        if renamed != a:
            changed += 1
    for it in plan.get("items") or []:
        cur = (it.get("act") or "").strip()
        if cur in mapping:
            it["act"] = mapping[cur]
    plan["acts"] = new_acts
    if changed:
        save_plan(plan)
    return changed


def move_act_block(plan: dict, act_name: str, delta: int) -> bool:
    """Move a contiguous Act/Chapter block (or empty declared Act) up (``delta < 0``) or down (``delta > 0``)."""
    tgt = (act_name or "").strip()
    if not tgt or not delta:
        return False
    items = list(plan.get("items") or [])
    blocks: list[tuple[str, list[dict]]] = []
    for it in items:
        a = (it.get("act") or "").strip()
        if blocks and blocks[-1][0] == a:
            blocks[-1][1].append(it)
        else:
            blocks.append((a, [it]))
    # Include empty declared acts so they can also be moved up/down!
    present = {a for a, _b in blocks}
    for pos, a in enumerate(plan.get("acts") or []):
        if a and a not in present:
            blocks.insert(min(pos, len(blocks)), (a, []))
            present.add(a)
    target_idx = next((i for i, (a, _b) in enumerate(blocks) if a == tgt), -1)
    if target_idx < 0:
        return False
    new_idx = max(0, min(len(blocks) - 1, target_idx + (-1 if delta < 0 else 1)))
    if new_idx == target_idx:
        return False
    blk = blocks.pop(target_idx)
    blocks.insert(new_idx, blk)
    plan["items"] = [it for _a, grp in blocks for it in grp]
    seen_o: set[str] = set()
    plan["acts"] = [a for a, _g in blocks if a and not (a in seen_o or seen_o.add(a))]
    save_plan(plan)
    return True


def split_act_at(plan: dict, item_id: str, new_act: str) -> int:
    """Start a brand-new Act/Chapter at *item_id* through the end of its current Act block."""
    new_k = (new_act or "").strip()
    if not new_k:
        return 0
    items = plan.get("items") or []
    start = next((i for i, it in enumerate(items) if it.get("id") == item_id), -1)
    if start < 0:
        return 0
    orig_act = (items[start].get("act") or "").strip()
    changed = 0
    for i in range(start, len(items)):
        if (items[i].get("act") or "").strip() != orig_act:
            break
        items[i]["act"] = new_k
        changed += 1
    if changed:
        plan["acts"] = list_acts(plan)
        save_plan(plan)
    return changed


def move_items_bulk(plan: dict, item_ids: list[str], delta: int) -> bool:
    """Move all selected *item_ids* up (``delta < 0``) or down (``delta > 0``) by 1 slot together."""
    want = set(item_ids or [])
    items = plan.get("items") or []
    if not want or not items or not delta:
        return False
    moved = False
    if delta < 0:
        for i in range(1, len(items)):
            if items[i].get("id") in want and items[i - 1].get("id") not in want:
                items[i - 1], items[i] = items[i], items[i - 1]
                moved = True
    else:
        for i in range(len(items) - 2, -1, -1):
            if items[i].get("id") in want and items[i + 1].get("id") not in want:
                items[i], items[i + 1] = items[i + 1], items[i]
                moved = True
    if moved:
        save_plan(plan)
    return moved


def set_items_position_bulk(plan: dict, item_ids: list[str], new_pos_1based: int) -> bool:
    """Jump all selected *item_ids* together as a block starting at 1-based position *new_pos_1based*."""
    want = set(item_ids or [])
    items = plan.get("items") or []
    if not want or not items:
        return False
    picked = [it for it in items if it.get("id") in want]
    if not picked:
        return False
    rest = [it for it in items if it.get("id") not in want]
    ins_at = max(0, min(len(rest), int(new_pos_1based) - 1))
    plan["items"] = rest[:ins_at] + picked + rest[ins_at:]
    save_plan(plan)
    return True


def move_items_to_act(plan: dict, item_ids: list[str], target_act: str, *, regroup: bool = True) -> int:
    """Reassign all *item_ids* to *target_act*, optionally grouping them together at the end of that Act."""
    tgt = (target_act or "").strip()
    want = set(item_ids or [])
    items = plan.get("items") or []
    if not tgt or not want or not items:
        return 0
    picked = [it for it in items if it.get("id") in want]
    if not picked:
        return 0
    for it in picked:
        it["act"] = tgt
    if regroup:
        rest = [it for it in items if it.get("id") not in want]
        last_in_tgt = -1
        for i, it in enumerate(rest):
            if (it.get("act") or "").strip() == tgt:
                last_in_tgt = i
        if last_in_tgt >= 0:
            plan["items"] = rest[: last_in_tgt + 1] + picked + rest[last_in_tgt + 1 :]
        else:
            # Place where the declared Act sits if it's an empty declared Act, else keep original top slot
            acts_ord = list_acts(plan)
            if tgt in acts_ord:
                tgt_pos = acts_ord.index(tgt)
                # Find first item belonging to an Act after tgt_pos
                after_acts = set(acts_ord[tgt_pos + 1 :])
                ins_at = next((i for i, it in enumerate(rest) if (it.get("act") or "").strip() in after_acts), len(rest))
            else:
                first_orig = next((i for i, it in enumerate(items) if it.get("id") in want), len(rest))
                ins_at = min(first_orig, len(rest))
            plan["items"] = rest[:ins_at] + picked + rest[ins_at:]
    acts = list(plan.get("acts") or [])
    if tgt not in acts:
        acts.append(tgt)
    plan["acts"] = acts
    save_plan(plan)
    return len(picked)


def move_item_to_act(plan: dict, item_id: str, target_act: str, *, regroup: bool = True) -> bool:
    """Reassign *item_id* to *target_act*, optionally placing it at the end of that Act block."""
    return move_items_to_act(plan, [item_id], target_act, regroup=regroup) > 0


def toggle_done_bulk(plan: dict, item_ids: list[str]) -> int:
    """Toggle Done across all *item_ids* (if any is undone, mark all Done; else unmark all)."""
    want = set(item_ids or [])
    picked = [it for it in (plan.get("items") or []) if it.get("id") in want]
    if not picked:
        return 0
    new_val = not all(bool(it.get("done")) for it in picked)
    for it in picked:
        it["done"] = new_val
    save_plan(plan)
    return len(picked)


def remove_items_bulk(plan: dict, item_ids: list[str]) -> int:
    """Remove all *item_ids* from *plan* in one save."""
    want = set(item_ids or [])
    before = len(plan.get("items") or [])
    if not want or not before:
        return 0
    plan["items"] = [it for it in plan["items"] if it.get("id") not in want]
    removed = before - len(plan["items"])
    if removed:
        save_plan(plan)
    return removed


def list_plan_songs(plan: dict, *, timeline: dict | None = None) -> list[dict]:
    """Summarize every unique song currently used in *plan* (shot count, Acts, duration, YouTube verdict)."""
    tl = timeline if timeline is not None else compute_timeline(plan)
    buckets: dict[str, dict] = {}
    order: list[str] = []
    for r in tl.get("rows") or []:
        multi = r.get("all_songs") or []
        entries = (
            [
                (
                    asi.get("song_key") or "",
                    asi.get("song_file") or "",
                    asi.get("song_name") or "",
                    asi.get("copyright_status") or "",
                    asi.get("copyright_label") or "Untested",
                )
                for asi in multi
            ]
            if multi
            else [
                (
                    r.get("song_key") or "",
                    r.get("song_file") or "",
                    r.get("song_name") or "",
                    r.get("copyright_status") or "",
                    r.get("copyright_label") or "Untested",
                )
            ]
        )
        for sk, sf, sn, cst, clbl in entries:
            if not sk:
                continue
            b = buckets.get(sk)
            if b is None:
                b = {
                    "song_key": sk,
                    "song_file": sf,
                    "song_name": sn,
                    "shot_count": 0,
                    "acts": [],
                    "total_sec": 0.0,
                    "copyright_status": cst,
                    "copyright_label": clbl,
                }
                buckets[sk] = b
                order.append(sk)
            b["shot_count"] += 1
            b["total_sec"] += float(r.get("effective_dur") or 0.0) / max(1, len(entries))
            act_nm = (r["item"].get("act") or "").strip()
            if act_nm and act_nm not in b["acts"]:
                b["acts"].append(act_nm)
    return [buckets[k] for k in order]


def set_song_for_items(plan: dict, item_ids: list[str], song_file: str, song_name: str = "") -> int:
    """Assign (or clear when *song_file* and *song_name* are empty) a song across *item_ids*."""
    want = set(item_ids or [])
    if not want:
        return 0
    sf = (song_file or "").strip()
    sn = (song_name or (cpy.clean_song_title(sf) if sf else "")).strip()
    changed = 0
    for it in plan.get("items") or []:
        if it.get("id") in want:
            it["song_file"] = sf
            it["song_name"] = sn
            if not sf and not sn:
                it["song_offset_sec"] = 0.0
            changed += 1
    if changed:
        save_plan(plan)
    return changed


def set_song_for_act(plan: dict, act_name: str, song_file: str, song_name: str = "") -> int:
    """Assign (or clear) a song across every shot in *act_name*."""
    tgt = (act_name or "").strip()
    if not tgt:
        return 0
    ids = [it["id"] for it in (plan.get("items") or []) if (it.get("act") or "").strip() == tgt]
    return set_song_for_items(plan, ids, song_file, song_name)


def replace_song_in_plan(plan: dict, old_song_key: str, new_song_file: str, new_song_name: str = "") -> int:
    """Replace (or clear) every occurrence of *old_song_key* anywhere in *plan*."""
    old_k = (old_song_key or "").strip()
    if not old_k:
        return 0
    sf = (new_song_file or "").strip()
    sn = (new_song_name or (cpy.clean_song_title(sf) if sf else "")).strip()
    changed = 0
    for it in plan.get("items") or []:
        sk = _norm_song_key(it.get("song_file") or "", it.get("song_name") or "")
        if sk == old_k:
            it["song_file"] = sf
            it["song_name"] = sn
            if not sf and not sn:
                it["song_offset_sec"] = 0.0
            changed += 1
    if changed:
        save_plan(plan)
    return changed


def _clean_discord_caption(text: str) -> str:
    s = re.sub(r"<[^>]+>", " ", str(text or ""))
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_discord_highlights(
    world_dir: str,
    *,
    year: str = "",
    max_items: int = 12,
    exclude_days: set[str] | None = None,
) -> list[dict]:
    """Read ``<world_dir>/discord/messages.json`` and rank the most important screenshot/caption days."""
    if not world_dir:
        return []
    try:
        from . import discord_timeline as dt_mod
        store_p = dt_mod.store_path(world_dir)
    except Exception:
        store_p = os.path.join(world_dir, "discord", "messages.json")
    if not os.path.isfile(store_p):
        return []
    try:
        with open(store_p, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return []
    msgs = doc.get("messages") or []
    if not msgs:
        return []

    yr = (year or "").strip()
    skip_days = exclude_days or set()
    by_day: dict[str, list[dict]] = {}
    for m in msgs:
        if not isinstance(m, dict):
            continue
        ts = str(m.get("timestamp") or "")
        day = ts[:10]
        if len(day) != 10:
            continue
        if yr and yr.isdigit() and not day.startswith(yr):
            continue
        if day in skip_days:
            continue
        atts = m.get("attachments") or []
        if not atts:
            continue
        # Prefer non-GIF screenshots / videos so reaction-GIF spam doesn't dominate
        non_gif = [a for a in atts if not str((a or {}).get("filename") or (a or {}).get("local_file") or "").lower().endswith(".gif")]
        if not non_gif and (m.get("channel") or "").lower() != "block-and-highlights":
            continue
        by_day.setdefault(day, []).append(m)

    ranked: list[dict] = []
    for day, dmsgs in by_day.items():
        bh_msgs = [x for x in dmsgs if (x.get("channel") or "").lower() == "block-and-highlights"]
        media_n = sum(len(x.get("attachments") or []) for x in dmsgs)
        bh_media = sum(len(x.get("attachments") or []) for x in bh_msgs)
        # Pick best caption (prefer #block-and-highlights with meaningful text)
        best_cap = ""
        best_author = ""
        best_chan = ""
        for pool in (bh_msgs, dmsgs):
            for x in pool:
                cap = _clean_discord_caption(x.get("content") or "")
                if len(cap) >= 6 and cap != "#":
                    if len(cap) > len(best_cap):
                        best_cap = cap
                        best_author = str(x.get("author") or "").strip()
                        best_chan = str(x.get("channel") or "").strip()
            if best_cap:
                break
        if not best_cap:
            ref = bh_msgs[0] if bh_msgs else dmsgs[0]
            best_author = str(ref.get("author") or "").strip()
            best_chan = str(ref.get("channel") or "").strip()

        sample_files: list[str] = []
        for x in (bh_msgs + dmsgs):
            for a in (x.get("attachments") or []):
                lf = str((a or {}).get("local_file") or (a or {}).get("filename") or "").strip()
                if lf and not lf.lower().endswith(".gif") and lf not in sample_files:
                    sample_files.append(lf)
                if len(sample_files) >= 4:
                    break
            if len(sample_files) >= 4:
                break

        score = media_n * 1.0 + bh_media * 1.4 + (10.0 if best_cap else 0.0) + (6.0 if bh_msgs else 0.0)
        title = f"{best_author}: {best_cap[:64]}" if best_cap else f"Discord Screenshots ({media_n} media — {best_author or 'Server'})"
        ranked.append({
            "day": day,
            "title": title,
            "caption": best_cap,
            "author": best_author,
            "channel": best_chan or "discord",
            "media_count": media_n,
            "msg_count": len(dmsgs),
            "bh_count": len(bh_msgs),
            "sample_files": sample_files,
            "vibe": _guess_vibe_from_text(best_cap or title),
            "score": round(score, 1),
        })

    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked[: max(1, int(max_items or 12))]


def discord_day_index(world_dir: str, *, year: str = "") -> dict[str, dict]:
    """Return a day-keyed summary map ``YYYY-MM-DD -> highlight`` for boosting & annotating moments."""
    return {h["day"]: h for h in extract_discord_highlights(world_dir, year=year, max_items=400)}


def _fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    h, rem = divmod(s, 3600)
    m_, sc = divmod(rem, 60)
    return f"{h}:{m_:02d}:{sc:02d}" if h > 0 else f"{m_}:{sc:02d}"


def _norm_song_key(song_file: str, song_name: str = "") -> str:
    if song_file:
        return os.path.normcase(os.path.abspath(song_file))
    return (song_name or "").strip().lower()


def _track_duration_map(index: dict | None = None) -> dict[str, float]:
    idx = index if index is not None else mm.load_index()
    out: dict[str, float] = {}
    for tr in (idx.get("tracks") or {}).values():
        p = tr.get("path") or ""
        d = float(tr.get("duration_sec") or 0.0)
        if p and d > 0:
            out[os.path.normcase(os.path.abspath(p))] = d
            out[os.path.basename(p).lower()] = d
    return out


def _match_panel_for_item(
    item: dict,
    p_rows: list[dict],
    by_uid: dict[str, dict],
    by_name: dict[str, dict],
) -> dict | None:
    """Resolve the live Flashback panel for a Master Plan shot (UUID -> exact title -> date+fuzzy title)."""
    uid = str(item.get("replay_uuid") or "").strip()
    if uid and uid in by_uid:
        return by_uid[uid]
    title = (item.get("title") or "").strip()
    tlow = title.lower()
    if tlow and tlow in by_name:
        return by_name[tlow]
    if not title or not p_rows:
        return None
    item_day = str(item.get("date") or "").strip()[:10]
    cands: list[tuple[tuple, dict]] = []
    for r in p_rows:
        rname = (r.get("name") or "").strip()
        if not rname:
            continue
        rday = str(r.get("date_label") or "").strip()[:10]
        if item_day and len(item_day) == 10 and rday and len(rday) == 10 and item_day != rday:
            continue
        if _similar_title(title, rname):
            rank = (
                1 if r.get("has_music") else 0,
                1 if float(r.get("export_sec") or 0.0) >= 2.0 else 0,
                int(r.get("keyframes_total") or 0),
                1 if r.get("copy") else 0,
                str(r.get("updated_at") or ""),
            )
            cands.append((rank, r))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0], reverse=True)
    return cands[0][1]


def _panel_live_music_range(panel: dict | None) -> tuple[str, str, float, float, float, bool]:
    """Return ``(song_file, song_name, start_sec, end_sec, dur_sec, has_real_cut)`` from a live Flashback panel."""
    if not panel or not panel.get("has_music"):
        return "", "", 0.0, 0.0, 0.0, False
    fb_sf, fb_sn = _panel_song_info(panel)
    st = max(0.0, float(panel.get("song_start_sec") or 0.0))
    en = max(0.0, float(panel.get("song_end_sec") or 0.0))
    dur = max(0.0, float(panel.get("song_dur_sec") or 0.0))
    last_sp = max(0.0, float(panel.get("song_last_split_sec") or 0.0))
    span = max(0.0, en - st) if en > st else 0.0
    # Treat as a deliberate Flashback cut/edit when trimmed shorter than the full song, split, offset, or continued
    has_real_cut = bool(
        span >= 2.0
        and (
            dur <= 0.0
            or span < dur - 1.0
            or last_sp > 0.0
            or st > 0.0
            or bool(panel.get("is_continued"))
        )
    )
    return fb_sf, fb_sn, st, en, dur, has_real_cut


def _same_song(sf_a: str, sn_a: str, sf_b: str, sn_b: str) -> bool:
    ka = _norm_song_key(sf_a, sn_a)
    kb = _norm_song_key(sf_b, sn_b)
    if ka and kb and ka == kb:
        return True
    ca = cpy.clean_song_title(sf_a or sn_a).lower() if (sf_a or sn_a) else ""
    cb = cpy.clean_song_title(sf_b or sn_b).lower() if (sf_b or sn_b) else ""
    return bool(ca and cb and (ca == cb or ca in cb or cb in ca))


def compute_timeline(
    plan: dict,
    *,
    panels: list[dict] | None = None,
    cpy_db: dict | None = None,
    music_index: dict | None = None,
) -> dict:
    """Compute live runtime, song continuity splits, copyright badges, and warnings for every slot."""
    p_rows = list(panels) if panels is not None else fbpanel.list_panels()
    by_uid = {str(r.get("uuid") or ""): r for r in p_rows if r.get("uuid")}
    by_name = {(r.get("name") or "").strip().lower(): r for r in p_rows if r.get("name")}
    cdb = cpy_db if cpy_db is not None else cpy.load_db()
    dur_map = _track_duration_map(music_index)

    rows: list[dict] = []
    movie_cursor = 0.0
    prev_song_key = ""
    song_cursor = 0.0
    song_start_slot = 0
    warnings_total = 0
    exported_count = 0
    blocked_count = 0
    unique_songs: list[str] = []
    seen_song_keys: set[str] = set()
    total_keyframes = 0
    keyframes_by_type: dict[str, int] = {}
    shots_by_kind: dict[str, int] = {}
    total_captions = 0
    total_markers = 0
    seen_panel_uids: set[str] = set()

    for idx_i, item in enumerate(plan.get("items") or [], 1):
        panel = _match_panel_for_item(item, p_rows, by_uid, by_name)
        fb_sf, fb_sn, fb_s_start, fb_s_end, fb_s_dur, fb_has_cut = _panel_live_music_range(panel)
        fb_exp_sec = float(panel.get("export_sec") or 0.0) if panel else 0.0

        # Effective duration: prefer live Flashback export_sec (I..O), else real Flashback music cut length, else plan estimate
        eff_dur = float(item.get("duration_sec") or 25.0)
        dur_from_fb = False
        if fb_exp_sec >= 2.0:
            eff_dur = fb_exp_sec
            dur_from_fb = True
        elif fb_has_cut and (fb_s_end - fb_s_start) >= 2.0:
            eff_dur = fb_s_end - fb_s_start
            dur_from_fb = True

        # Song resolution: prefer plan's explicit song, else fall back to live Flashback song
        song_file = item.get("song_file") or ""
        song_name = item.get("song_name") or ""
        if not song_file and not song_name and (fb_sf or fb_sn):
            song_file, song_name = fb_sf, fb_sn
        if song_file and not song_name:
            song_name = cpy.clean_song_title(song_file)

        skey = _norm_song_key(song_file, song_name)
        is_cont = False
        song_start_s = 0.0
        song_end_s = 0.0
        song_part_label = "—"
        song_dur_s = 0.0
        live_music_from_fb = False
        if skey:
            if skey not in seen_song_keys:
                seen_song_keys.add(skey)
                unique_songs.append(song_file or song_name)
            song_dur_s = dur_map.get(skey) or (dur_map.get(os.path.basename(song_file).lower()) if song_file else 0.0) or fb_s_dur or 0.0
            fb_matches_song = bool((fb_sf or fb_sn) and _same_song(song_file, song_name, fb_sf, fb_sn))
            if fb_matches_song and (fb_has_cut or (fb_exp_sec >= 2.0 and fb_s_end > fb_s_start)):
                # Pull exact edited song start -> end live from Flashback and cascade downstream splits from it!
                live_music_from_fb = True
                is_cont = bool(
                    (panel and panel.get("is_continued"))
                    or (skey == prev_song_key and (item.get("transition") or "") != "Crossfade song" and fb_s_start > 0.0)
                )
                song_start_s = fb_s_start
                song_end_s = fb_s_end if fb_has_cut else min(fb_s_end, fb_s_start + eff_dur)
                if not is_cont:
                    song_start_slot = idx_i
            elif skey == prev_song_key and (item.get("transition") or "") != "Crossfade song":
                is_cont = True
                song_start_s = song_cursor
                song_end_s = song_start_s + eff_dur
            else:
                song_start_s = float(item.get("song_offset_sec") or 0.0)
                song_start_slot = idx_i
                song_end_s = song_start_s + eff_dur
            song_cursor = song_end_s
            prefix = ("⚡ " if live_music_from_fb else "") + ("↪ " if is_cont else "")
            song_part_label = f"{prefix}{_fmt_mmss(song_start_s)}→{_fmt_mmss(song_end_s)}"
            prev_song_key = skey
        else:
            prev_song_key = ""
            song_cursor = 0.0

        # Multi-song support: collect ALL songs inside the linked Flashback recording!
        fb_songs_detail = list((panel or {}).get("songs_detail") or [])
        all_songs_info: list[dict] = []
        if fb_songs_detail:
            for sd in fb_songs_detail:
                sf_i = str(sd.get("file") or "")
                sn_i = cpy.clean_song_title(str(sd.get("name") or sf_i)) or str(sd.get("name") or "Song")
                ci_i = cpy.get_status(sf_i or sn_i, cdb)
                sk_i = _norm_song_key(sf_i, sn_i)
                if sk_i and sk_i not in seen_song_keys:
                    seen_song_keys.add(sk_i)
                    unique_songs.append(sf_i or sn_i)
                all_songs_info.append({
                    "song_file": sf_i,
                    "song_name": sn_i,
                    "song_key": sk_i,
                    "range_label": str(sd.get("range_label") or "0:00"),
                    "start_sec": float(sd.get("start_sec") or 0.0),
                    "end_sec": sd.get("end_sec"),
                    "start_tick": int(sd.get("start_tick") or 0),
                    "copyright_status": ci_i.get("status") or "",
                    "copyright_label": ci_i.get("label") or "Untested",
                    "copyright_note": ci_i.get("note") or "",
                })

        # Copyright verdict (strictest verdict across ALL songs in this recording!)
        _st_prio = {
            cpy.STATUS_BLOCKED: 4,
            cpy.STATUS_REGION_BLOCKED: 3,
            cpy.STATUS_CLAIMED: 2,
            cpy.STATUS_SAFE: 1,
            "": 0,
        }
        c_info = cpy.get_status(song_file or song_name, cdb) if (song_file or song_name) else {"status": "", "label": "—"}
        c_status = c_info.get("status") or ""
        c_label = c_info.get("label") or ("—" if not (song_file or song_name) else "Untested")
        c_note = c_info.get("note") or ""
        for asi in all_songs_info:
            if _st_prio.get(asi["copyright_status"], 0) > _st_prio.get(c_status, 0):
                c_status = asi["copyright_status"]
                c_label = asi["copyright_label"]
                c_note = asi["copyright_note"]
        if c_status == cpy.STATUS_BLOCKED:
            blocked_count += 1

        # Display string for Song & Split column (shows ALL songs when a recording has multiple!)
        if len(all_songs_info) > 1:
            others = ", ".join(x["song_name"][:20] for x in all_songs_info[1:3])
            more_tail = f" +{len(all_songs_info) - 3}" if len(all_songs_info) > 3 else ""
            song_col_label = f"{all_songs_info[0]['song_name']} [{all_songs_info[0]['range_label']}]  + {len(all_songs_info) - 1} more ({others}{more_tail})"
        elif song_name:
            song_col_label = f"{song_name}  [{song_part_label}]"
        else:
            song_col_label = "— (pick song)"

        # Live editing status + warnings
        warns: list[str] = []
        if c_status == cpy.STATUS_BLOCKED:
            warns.append("Blocked worldwide on YouTube")
        elif c_status == cpy.STATUS_REGION_BLOCKED:
            terr = c_note or "some countries"
            warns.append(f"Blocked in {terr} (playable elsewhere)")
        if len(all_songs_info) <= 1 and song_dur_s > 0 and song_end_s > song_dur_s + 2.0:
            warns.append(f"Song ends at {_fmt_mmss(song_dur_s)} (clip runs to {_fmt_mmss(song_end_s)})")

        if item.get("done"):
            live_status = "✅ Done"
            exported_count += 1
        elif panel:
            fb_st = str(panel.get("status") or "").strip().lower()
            exp_f = str(panel.get("exported_file") or "").strip()
            if fb_st == "exported" or (exp_f and os.path.isfile(exp_f)):
                live_status = "✅ Exported"
                exported_count += 1
            elif int(panel.get("keyframes_total") or 0) > 0:
                live_status = f"🎬 Editing ({panel.get('keyframes_total')} kf)"
            else:
                live_status = "📂 In Flashback"
            fb_seq = int(panel.get("seq_order") or 0)
            if fb_seq != idx_i:
                warns.append(f"FB Seq is #{fb_seq or '—'} (plan is #{idx_i})")
            fb_mname = str(panel.get("music_name") or "").strip()
            if song_name and fb_mname and song_name.lower() not in fb_mname.lower() and os.path.basename(song_file).lower() not in fb_mname.lower():
                warns.append("FB song differs")
        elif item.get("kind") == KIND_CUSTOM:
            live_status = "🎥 To Film"
        elif item.get("kind") == KIND_DISCORD:
            live_status = "📸 Discord Asset"
        else:
            live_status = "📝 Planned"

        if warns:
            warnings_total += 1

        m_start = movie_cursor
        m_end = movie_cursor + eff_dur
        movie_cursor = m_end

        v_info = VIBE_ENERGY.get(item.get("vibe") or "adventure", VIBE_ENERGY["adventure"])
        ikind = item.get("kind") or KIND_CUSTOM
        shots_by_kind[ikind] = shots_by_kind.get(ikind, 0) + 1
        if panel:
            puid = str(panel.get("uuid") or "")
            if not puid or puid not in seen_panel_uids:
                if puid:
                    seen_panel_uids.add(puid)
                total_keyframes += int(panel.get("keyframes_total") or 0)
                total_captions += int(panel.get("captions") or 0)
                total_markers += int(panel.get("markers") or 0)
                for k_lbl, k_cnt in (panel.get("keyframes_by_type") or {}).items():
                    keyframes_by_type[k_lbl] = keyframes_by_type.get(k_lbl, 0) + int(k_cnt or 0)
        rows.append({
            "order": idx_i,
            "item": item,
            "panel": panel,
            "effective_dur": round(eff_dur, 1),
            "movie_start_sec": round(m_start, 1),
            "movie_end_sec": round(m_end, 1),
            "movie_range_label": f"{_fmt_mmss(m_start)}–{_fmt_mmss(m_end)}",
            "song_file": song_file,
            "song_name": song_name,
            "song_key": skey,
            "song_start_sec": round(song_start_s, 1),
            "song_end_sec": round(song_end_s, 1),
            "song_dur_sec": round(song_dur_s, 1),
            "song_part_label": song_part_label,
            "song_col_label": song_col_label,
            "all_songs": all_songs_info,
            "song_count": max(len(all_songs_info), 1 if skey else 0),
            "is_continued": is_cont,
            "live_music_from_fb": live_music_from_fb,
            "dur_from_fb": dur_from_fb,
            "song_start_slot": song_start_slot if skey else 0,
            "copyright_status": c_status,
            "copyright_label": c_label,
            "live_status": live_status,
            "warnings": warns,
            "vibe_energy": v_info[0],
            "vibe_badge": v_info[1],
            "vibe_color": v_info[2],
            "kind_label": KIND_LABELS.get(item.get("kind") or KIND_CUSTOM, "🎥 Custom Shot"),
        })

    return {
        "rows": rows,
        "total_shots": len(rows),
        "total_sec": round(movie_cursor, 1),
        "total_label": _fmt_mmss(movie_cursor),
        "exported_count": exported_count,
        "unique_songs": unique_songs,
        "warnings_count": warnings_total,
        "blocked_count": blocked_count,
        "total_keyframes": total_keyframes,
        "keyframes_by_type": keyframes_by_type,
        "shots_by_kind": shots_by_kind,
        "total_captions": total_captions,
        "total_markers": total_markers,
    }


def _pick_best_song_for_vibe(
    vibe: str,
    *,
    index: dict,
    cpy_db: dict,
    exclude_keys: set[str],
    prefer_instrumental: bool = False,
) -> tuple[str, str]:
    """Return ``(path, clean_title)`` for the strongest non-blocked local track matching *vibe*."""
    tracks = list((index.get("tracks") or {}).values())
    if not tracks:
        return "", ""
    scored: list[tuple[float, dict]] = []
    for tr in tracks:
        p = str(tr.get("path") or "")
        if not p or not os.path.isfile(p):
            continue
        if cpy.is_ignored(p, cpy_db) or mm.is_folder_ignored(p):
            continue
        k = os.path.normcase(os.path.abspath(p))
        if k in exclude_keys:
            continue
        cst = cpy.get_status(p, cpy_db).get("status") or ""
        if cst == cpy.STATUS_BLOCKED:
            continue
        dur = float(tr.get("duration_sec") or 0.0)
        if dur > 0 and dur < 45.0:
            continue
        base = float((tr.get("vibes") or {}).get(vibe, 0.0))
        if prefer_instrumental:
            base += float(tr.get("instrumental") or 0.0) * 14.0
        if cst == cpy.STATUS_SAFE:
            base += 12.0
        elif cst == cpy.STATUS_CLAIMED:
            base -= 3.0
        elif cst == cpy.STATUS_REGION_BLOCKED:
            base -= 6.0
        scored.append((base, tr))
    if not scored:
        return "", ""
    scored.sort(key=lambda x: x[0], reverse=True)
    best = scored[0][1]
    p = str(best["path"])
    return p, cpy.clean_song_title(p)


def _guess_vibe_from_text(title: str, tags: list[str] | None = None, mood: str | None = None) -> str:
    try:
        sc = mm.detect_scene_vibe(title=title, tags=tags or [], mood=mood)
        v = str(sc.get("primary") or sc.get("vibe_id") or "adventure")
        if v in VIBE_ENERGY:
            return v
    except Exception:
        pass
    low = (title or "").lower()
    if any(w in low for w in ("dragon", "wither", "fortress", "boss", "warden", "raid")):
        return "epic"
    if any(w in low for w in ("died", "dies", "drowned", "farewell", "ending", "lost")):
        return "emotional"
    if any(w in low for w in ("chat", "chaos", "troll", "fail", "streak")):
        return "chaotic"
    if any(w in low for w in ("first", "diamond", "100 hours", "elytra", "achievement")):
        return "hype"
    if any(w in low for w in ("sunset", "pan", "peaceful", "base", "build", "pet", "cozy")):
        return "chill"
    return "adventure"


def _panel_song_info(p: dict) -> tuple[str, str]:
    slist = p.get("song_list") or []
    for s in slist:
        if isinstance(s, dict) and s.get("file"):
            fp = str(s["file"])
            return fp, cpy.clean_song_title(fp)
    # Read full panel JSON on disk when available to recover the exact audio file path
    fb_dir = str(p.get("flashback") or "")
    uid = str(p.get("uuid") or "")
    if fb_dir and uid:
        try:
            doc = fbpanel.read_panel(fb_dir, uid)
            for s in (doc.get("songs") or []) + ([doc.get("music")] if isinstance(doc.get("music"), dict) else []):
                fp = str((s or {}).get("file") or "") if isinstance(s, dict) else ""
                if fp:
                    return fp, cpy.clean_song_title(fp)
        except Exception:
            pass
    mname = re.sub(r"\s*\(\+\d+\s+more\)\s*$", "", str(p.get("music_name") or "")).strip()
    return "", cpy.clean_song_title(mname) if mname else ""


def _moment_date_str(m: dict) -> str:
    st = m.get("start") or 0
    if not st:
        return ""
    try:
        sec = float(st) / 1000.0 if float(st) > 1e11 else float(st)
        return datetime.fromtimestamp(sec, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
    except (ValueError, OSError):
        return ""


def _similar_title(a: str, b: str) -> bool:
    na = re.sub(r"[^a-z0-9]+", " ", (a or "").lower()).strip()
    nb = re.sub(r"[^a-z0-9]+", " ", (b or "").lower()).strip()
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True
    ta = set(na.split())
    tb = set(nb.split())
    if len(ta) >= 3 and len(tb) >= 3 and len(ta & tb) >= min(len(ta), len(tb)) * 0.65:
        return True
    return False


def auto_build_plan(
    *,
    name: str,
    year: str = "",
    group: str = "Draft",
    template: str = "classic_arc",
    replace_plan_id: str | None = None,
    include_existing: bool = True,
    include_moments: bool = True,
    max_moments: int = 8,
    include_discord: bool = True,
    max_discord: int = 5,
    world_dir: str = "",
    include_peaceful_outro: bool = True,
    recorded_only: bool = False,
    auto_pick_songs: bool = True,
    panels: list[dict] | None = None,
    moments: list[dict] | None = None,
    music_index: dict | None = None,
    cpy_db: dict | None = None,
) -> dict:
    """Generate a thorough, editable Master Plan draft combining existing edits, top moments,
    Discord highlights/screenshots, a peaceful building-pan outro, and non-blocked song suggestions per Act."""
    yr = (year or "").strip()
    p_rows = list(panels) if panels is not None else fbpanel.list_panels()
    idx = music_index if music_index is not None else mm.load_index()
    cdb = cpy_db if cpy_db is not None else cpy.load_db()
    disc_by_day = discord_day_index(world_dir, year=yr) if (include_discord and world_dir) else {}

    # 1. Gather existing Flashback edits matching the year filter
    existing_items: list[dict] = []
    if include_existing:
        copy_names = [
            (p.get("name") or "").strip().lower()
            for p in p_rows
            if p.get("copy") and (not yr or not yr.isdigit() or str(p.get("year") or "") == yr)
        ]
        cand_panels = []
        for p in p_rows:
            if yr and yr.isdigit() and str(p.get("year") or "") != yr:
                continue
            pname_low = (p.get("name") or "").strip().lower()
            # Skip an Original replay if a Safe Copy of it already exists
            if not p.get("copy") and pname_low and any(cn.startswith(pname_low) for cn in copy_names):
                continue
            has_work = bool(
                int(p.get("seq_order") or 0) > 0
                or p.get("has_music")
                or int(p.get("keyframes_total") or 0) > 0
                or str(p.get("status") or "").strip().lower() == "exported"
                or p.get("copy")
            )
            if has_work:
                cand_panels.append(p)
        # Prefer sequenced first, then edited/music copies, then other copies
        cand_panels.sort(key=lambda r: (
            0 if int(r.get("seq_order") or 0) > 0 else 1,
            int(r.get("seq_order") or 9999),
            0 if (r.get("has_music") or int(r.get("keyframes_total") or 0) > 0) else 1,
            float(r.get("sort_ts") or 0.0),
            (r.get("name") or "").lower(),
        ))
        for p in cand_panels:
            s_file, s_name = _panel_song_info(p)
            dur = float(p.get("export_sec") or 0.0)
            if dur < 2.0:
                dur = 28.0
            vibe = _guess_vibe_from_text(p.get("name") or "")
            existing_items.append(new_item(
                title=p.get("name") or p.get("file") or "Flashback Replay",
                act="Act II: Rising Action & Highlights" if int(p.get("seq_order") or 0) > 0 else "Act III: Peak Chaos & Climax",
                kind=KIND_EXISTING,
                vibe=vibe,
                duration_sec=dur,
                song_file=s_file,
                song_name=s_name,
                transition="Continue song",
                camera_notes=(f"Existing Flashback edit ({p.get('keyframes_short')})" if p.get("keyframes_short") and p.get("keyframes_short") != "—" else "Already in Flashback Studio"),
                notes=p.get("note") or "",
                date=p.get("date_label") or "",
                mc_version=p.get("mc") or "",
                flashback_dir=p.get("flashback") or "",
                replay_uuid=p.get("uuid") or "",
                done=(str(p.get("status") or "").strip().lower() == "exported"),
            ))

    # 2. Gather top non-duplicate moments from Find Moments
    moment_items: list[dict] = []
    if include_moments and template != "existing_only" and moments:
        existing_titles = [it["title"] for it in existing_items]
        scored_m = []
        for m in moments:
            if not isinstance(m, dict):
                continue
            dstr = _moment_date_str(m)
            if yr and yr.isdigit() and dstr and not dstr.startswith(yr):
                continue
            # Prefer (or strictly require when recorded_only) moments that actually have real recordings
            has_rec = bool(m.get("recordings") or m.get("replays") or m.get("has_replay") or m.get("replay_count"))
            if not has_rec and (recorded_only or len(moments) > 20):
                continue
            title = str(m.get("title") or "").strip()
            if not title:
                continue
            if any(_similar_title(title, et) for et in existing_titles):
                continue
            day_k = dstr[:10] if dstr else ""
            d_hit = disc_by_day.get(day_k)
            disc_boost = min(14.0, (d_hit["media_count"] * 0.35 + (4.0 if d_hit.get("bh_count") else 0.0))) if d_hit else 0.0
            scored_m.append((float(m.get("score") or 0.0) + disc_boost, dstr, m))
        scored_m.sort(key=lambda x: x[0], reverse=True)
        picked_m = []
        picked_days: dict[str, int] = {}
        for _sc, dstr, m in scored_m:
            day = dstr[:10] if dstr else ""
            # Spread across days so one session doesn't hog every slot
            if day and picked_days.get(day, 0) >= 2:
                continue
            if any(_similar_title(str(m.get("title") or ""), str(pm.get("title") or "")) for pm in picked_m):
                continue
            picked_m.append(m)
            if day:
                picked_days[day] = picked_days.get(day, 0) + 1
            if len(picked_m) >= max(1, int(max_moments)):
                break

        for m in picked_m:
            dstr = _moment_date_str(m)
            vibe = _guess_vibe_from_text(str(m.get("title") or ""), m.get("tags") or [], m.get("mood"))
            start_ms = float(m.get("start") or 0)
            end_ms = float(m.get("end") or start_ms)
            est_dur = max(15.0, min(40.0, (end_ms - start_ms) / 1000.0 if end_ms > start_ms else 25.0))
            players = ", ".join(m.get("players") or [])
            cam_n = f"Players: {players}" if players else "Open in Flashback to frame key moment."
            d_hit = disc_by_day.get(dstr[:10]) if dstr else None
            if d_hit:
                cam_n += f" | Discord ({d_hit['media_count']} media): {d_hit['title'][:60]}"
            moment_items.append(new_item(
                title=str(m.get("title") or "Highlight Moment"),
                act="Act I: Opening & Early Memories",
                kind=KIND_MOMENT,
                vibe=vibe,
                duration_sec=est_dur,
                transition="Continue song",
                camera_notes=cam_n,
                date=dstr,
                mc_version=str(m.get("mc") or ""),
                moment_id=str(m.get("id") or ""),
            ))

    # 2b. Gather top Discord screenshot/caption highlights on days not already covered
    if include_discord and not recorded_only and world_dir and template != "existing_only" and max_discord > 0:
        covered_days = {
            (it.get("date") or "")[:10]
            for it in (existing_items + moment_items)
            if len(it.get("date") or "") >= 10
        }
        d_highs = extract_discord_highlights(world_dir, year=yr, max_items=int(max_discord), exclude_days=covered_days)
        for dh in d_highs:
            moment_items.append(new_item(
                title=f"Discord: {dh['title']}",
                act="Act II: Rising Action & Highlights",
                kind=KIND_DISCORD,
                vibe=dh["vibe"],
                duration_sec=18.0,
                transition="Continue song",
                camera_notes=(
                    f"#{dh['channel']} · {dh['media_count']} screenshot(s)/clips on {dh['day']} — "
                    "use '🎬 Re-create…' for Ken Burns Discord collage!"
                ),
                date=dh["day"],
            ))

    # 3. Arrange into Acts according to chosen template
    ordered: list[dict] = []
    if template == "existing_only":
        for i, it in enumerate(existing_items):
            it["act"] = "Act I: My Edited Sequence" if i < 6 else "Act II: Additional Edits"
            ordered.append(it)
    elif template == "chronological":
        # Keep explicitly sequenced edits together in their chain, merge remaining chronologically
        combined = existing_items + moment_items
        combined.sort(key=lambda it: (it.get("date") or "9999-99-99", it.get("title") or ""))
        n = max(1, len(combined))
        for i, it in enumerate(combined):
            frac = i / n
            if frac < 0.25:
                it["act"] = "Act I: Early Year & Foundations"
            elif frac < 0.55:
                it["act"] = "Act II: Mid-Year Adventures & Grind"
            elif frac < 0.85:
                it["act"] = "Act III: Late-Year Chaos & Milestones"
            else:
                it["act"] = "Act IV: Final Stretch"
            ordered.append(it)
    elif template == "hype_reel":
        # Open with existing sequenced edits, then high-energy moments, then epic climax
        if not recorded_only:
            ordered.append(new_item(
                title=f"Cold Open — {yr or 'Server'} Highlights Teaser",
                act="Act I: Hook & Cold Open",
                kind=KIND_CUSTOM,
                vibe="hype",
                duration_sec=12.0,
                transition="Cut on beat drop",
                camera_notes="Fast 2-second flash cuts of the biggest moments synced to the intro beat drop.",
            ))
        for it in existing_items:
            it["act"] = "Act II: Main Sequence (Your Edits)"
            ordered.append(it)
        moment_items.sort(key=lambda it: VIBE_ENERGY.get(it["vibe"], (0.5,))[0], reverse=True)
        mid = max(1, len(moment_items) // 2)
        for i, it in enumerate(moment_items):
            it["act"] = "Act III: Peak Action & Pop-Offs" if i < mid else "Act IV: Big Climax & Chaos"
            ordered.append(it)
    else:
        # classic_arc: Intro -> Existing Sequenced Block -> Rising/Climax -> Turning Point
        if not recorded_only:
            ordered.append(new_item(
                title=f"Opening Title Card — {yr or 'Main_world'} Story Begins",
                act="Act I: Opening & Early Memories",
                kind=KIND_CUSTOM,
                vibe="adventure",
                duration_sec=14.0,
                transition="Crossfade song",
                camera_notes="Slow cinematic zoom over spawn/main landmark with 3D world title text.",
            ))
        # Split moments by energy/date: early/adventure for Act I, hype/epic/chaotic for Act III, emotional/milestones for Act IV
        early_m = [m for m in moment_items if m["vibe"] in ("adventure", "chill", "tense")]
        peak_m = [m for m in moment_items if m["vibe"] in ("epic", "hype", "chaotic")]
        turn_m = [m for m in moment_items if m["vibe"] == "emotional"]
        # Rebalance if any bucket is empty
        if not early_m and len(peak_m) > 2:
            early_m.append(peak_m.pop(0))

        early_m.sort(key=lambda it: it.get("date") or "")
        for it in early_m:
            it["act"] = "Act I: Opening & Early Memories"
            ordered.append(it)

        # Keep existing edits right in Act II in their exact user sequence!
        for it in existing_items:
            it["act"] = "Act II: Core Sequence (Your Existing Edits)"
            ordered.append(it)

        peak_m.sort(key=lambda it: VIBE_ENERGY.get(it["vibe"], (0.5,))[0], reverse=True)
        for it in peak_m:
            it["act"] = "Act III: Peak Climax & Chaos"
            ordered.append(it)

        for it in turn_m:
            it["act"] = "Act IV: Turning Point & Memories"
            ordered.append(it)

    # 4. Append Peaceful Outro Showcase (stationary pan of buildings + slow glide + credits)
    if include_peaceful_outro and not recorded_only:
        for preset_id in ("peaceful_pan_base", "aerial_base_glide", "outro_credits"):
            pr = next(p for p in CUSTOM_SHOT_PRESETS if p["id"] == preset_id)
            ordered.append(new_item(
                title=pr["title"],
                act=pr["act"],
                kind=KIND_CUSTOM,
                vibe=pr["vibe"],
                duration_sec=pr["duration_sec"],
                transition=pr["transition"],
                camera_notes=pr["camera_notes"],
            ))

    # 5. Auto-assign non-blocked songs per Act (preserving songs already attached to existing edits!)
    if auto_pick_songs and ordered:
        used_keys: set[str] = set()
        for it in ordered:
            if it.get("song_file"):
                used_keys.add(os.path.normcase(os.path.abspath(it["song_file"])))
        # Group consecutive items by Act
        act_song_cache: dict[str, tuple[str, str]] = {}
        # First check if an Act already has a dominant song from existing edits
        for it in ordered:
            if it.get("song_file") and it["act"] not in act_song_cache:
                act_song_cache[it["act"]] = (it["song_file"], it["song_name"])

        # Reserve the best peaceful / chill instrumental track for any Peaceful Outro act FIRST
        for it in ordered:
            act = it["act"]
            is_outro = "outro" in act.lower() or "peaceful" in act.lower()
            if is_outro and act not in act_song_cache and not (it.get("song_file") or it.get("song_name")):
                sf, sn = _pick_best_song_for_vibe(
                    "chill", index=idx, cpy_db=cdb, exclude_keys=used_keys, prefer_instrumental=True,
                )
                if sf:
                    used_keys.add(os.path.normcase(os.path.abspath(sf)))
                    act_song_cache[act] = (sf, sn)

        for it in ordered:
            if it.get("song_file") or it.get("song_name"):
                continue
            act = it["act"]
            if act not in act_song_cache:
                is_outro = "outro" in act.lower() or "peaceful" in act.lower() or it["vibe"] == "chill"
                target_vibe = "chill" if is_outro else it["vibe"]
                sf, sn = _pick_best_song_for_vibe(
                    target_vibe,
                    index=idx,
                    cpy_db=cdb,
                    exclude_keys=used_keys,
                    prefer_instrumental=is_outro,
                )
                if not sf:
                    # Small library fallback: allow best non-blocked song even if already used in another act
                    sf, sn = _pick_best_song_for_vibe(
                        target_vibe,
                        index=idx,
                        cpy_db=cdb,
                        exclude_keys=set(),
                        prefer_instrumental=is_outro,
                    )
                if sf:
                    used_keys.add(os.path.normcase(os.path.abspath(sf)))
                    act_song_cache[act] = (sf, sn)
                else:
                    act_song_cache[act] = ("", "")
            sf, sn = act_song_cache[act]
            if sf:
                it["song_file"] = sf
                it["song_name"] = sn

        # Mark clean song transition cues wherever the song changes
        prev_sk = ""
        for i, it in enumerate(ordered):
            sk = _norm_song_key(it.get("song_file") or "", it.get("song_name") or "")
            if i == 0:
                if not it.get("transition"):
                    it["transition"] = "Crossfade song"
            elif sk and prev_sk and sk == prev_sk:
                if it.get("transition") not in ("Fade to black", "Cut on beat drop"):
                    it["transition"] = "Continue song"
            elif sk and prev_sk and sk != prev_sk:
                if "outro" in (it.get("act") or "").lower() or it.get("vibe") == "chill":
                    it["transition"] = "Fade to peaceful outro"
                else:
                    it["transition"] = "Crossfade song"
            prev_sk = sk

    if replace_plan_id:
        try:
            plan = load_plan(replace_plan_id)
            plan["name"] = (name or plan["name"]).strip()
            plan["year"] = yr
            plan["group"] = (group or plan.get("group") or "Draft").strip()
            plan["template"] = template
            plan["locked"] = False
        except FileNotFoundError:
            plan = create_plan(name=name, year=yr, template=template, group=group)
    else:
        plan = create_plan(name=name, year=yr, template=template, group=group)
    plan["items"] = ordered
    save_plan(plan)
    return plan


def collect_plan_songs(plan: dict) -> list[str]:
    """Return unique existing song file paths in exact Master Plan playback order."""
    out: list[str] = []
    seen: set[str] = set()
    for it in plan.get("items") or []:
        fp = str(it.get("song_file") or "").strip()
        if not fp or not os.path.isfile(fp):
            continue
        k = os.path.normcase(os.path.abspath(fp))
        if k not in seen:
            seen.add(k)
            out.append(os.path.abspath(fp))
    return out


def apply_order_to_flashback(plan: dict, *, panels: list[dict] | None = None) -> dict:
    """Stamp exact 1-based Master Plan order numbers onto every linked Flashback Studio panel."""
    p_rows = list(panels) if panels is not None else fbpanel.list_panels()
    by_uid = {str(r.get("uuid") or ""): r for r in p_rows if r.get("uuid")}
    by_name = {(r.get("name") or "").strip().lower(): r for r in p_rows if r.get("name")}
    updated = 0
    skipped = 0
    for idx_i, it in enumerate(plan.get("items") or [], 1):
        panel = _match_panel_for_item(it, p_rows, by_uid, by_name)
        if not panel or not panel.get("flashback") or not panel.get("uuid"):
            skipped += 1
            continue
        fbpanel.set_sequence_order(
            panel["flashback"],
            panel["uuid"],
            idx_i,
            name=panel.get("name") or it.get("title") or "",
            file=panel.get("file") or "",
            copy=bool(panel.get("copy")),
        )
        # Remember resolved link on the plan item too
        it["flashback_dir"] = panel["flashback"]
        it["replay_uuid"] = panel["uuid"]
        updated += 1
    if updated:
        save_plan(plan)
    return {"updated": updated, "skipped": skipped, "total": len(plan.get("items") or [])}


def sync_from_flashback(
    plan: dict,
    *,
    panels: list[dict] | None = None,
    pull_songs: bool = True,
) -> dict:
    """Pull real edited clip lengths, cut song ranges, songs, links, and export status from Flashback into *plan*."""
    p_rows = list(panels) if panels is not None else fbpanel.list_panels()
    by_uid = {str(r.get("uuid") or ""): r for r in p_rows if r.get("uuid")}
    by_name = {(r.get("name") or "").strip().lower(): r for r in p_rows if r.get("name")}
    updated_shots = 0
    linked_replays = 0
    synced_songs = 0
    for it in plan.get("items") or []:
        panel = _match_panel_for_item(it, p_rows, by_uid, by_name)
        if not panel:
            continue
        changed = False
        if panel.get("uuid") and it.get("replay_uuid") != panel["uuid"]:
            it["replay_uuid"] = panel["uuid"]
            it["flashback_dir"] = panel.get("flashback") or it.get("flashback_dir") or ""
            linked_replays += 1
            changed = True
        fb_sf, fb_sn, fb_s_start, fb_s_end, _fb_dur, fb_has_cut = _panel_live_music_range(panel)
        fb_exp = float(panel.get("export_sec") or 0.0)
        new_dur = fb_exp if fb_exp >= 2.0 else ((fb_s_end - fb_s_start) if fb_has_cut else 0.0)
        if new_dur >= 2.0 and abs(float(it.get("duration_sec") or 0.0) - new_dur) >= 0.5:
            it["duration_sec"] = round(new_dur, 1)
            changed = True
        if pull_songs and (fb_sf or fb_sn):
            if fb_sf and it.get("song_file") != fb_sf:
                it["song_file"] = fb_sf
                it["song_name"] = fb_sn or cpy.clean_song_title(fb_sf)
                synced_songs += 1
                changed = True
            elif fb_sn and not it.get("song_name"):
                it["song_name"] = fb_sn
                synced_songs += 1
                changed = True
            if (fb_has_cut or fb_s_start > 0.0) and abs(float(it.get("song_offset_sec") or 0.0) - fb_s_start) >= 0.5:
                it["song_offset_sec"] = round(fb_s_start, 1)
                changed = True
        fb_st = str(panel.get("status") or "").strip().lower()
        exp_f = str(panel.get("exported_file") or "").strip()
        if (fb_st == "exported" or (exp_f and os.path.isfile(exp_f))) and not it.get("done"):
            it["done"] = True
            changed = True
        if changed:
            updated_shots += 1
    if updated_shots:
        save_plan(plan)
    return {
        "updated_shots": updated_shots,
        "linked_replays": linked_replays,
        "synced_songs": synced_songs,
        "total": len(plan.get("items") or []),
    }


def sync_plan_to_montage(plan: dict, proj: dict, *, panels: list[dict] | None = None) -> dict:
    """Push exact Master Plan shot order AND continuous chapter songs into a Montage project."""
    tl = compute_timeline(plan, panels=panels)
    rows = tl["rows"]
    existing_clips = list(proj.get("clips") or [])
    by_uid = {}
    by_title = {}
    for c in existing_clips:
        for k in (c.get("safe_copy_uuid"), c.get("replay_uuid")):
            if k:
                by_uid.setdefault(k, c)
        t = (c.get("title") or "").strip().lower()
        if t:
            by_title.setdefault(t, c)

    new_clips: list[dict] = []
    used_ids: set[str] = set()
    for r in rows:
        it = r["item"]
        panel = r["panel"]
        uid = (panel.get("uuid") if panel else "") or it.get("replay_uuid") or ""
        exp = str(panel.get("exported_file") or "").strip() if panel else ""
        vp = os.path.abspath(exp) if (exp and os.path.isfile(exp)) else ""
        match = (by_uid.get(uid) if uid else None) or by_title.get((it.get("title") or "").strip().lower())
        trans = "fade"
        tr_low = (it.get("transition") or "").lower()
        if "hard cut" in tr_low or "beat" in tr_low:
            trans = "cut"
        elif "fade to black" in tr_low:
            trans = "fadeblack"

        if match is not None and match["id"] not in used_ids:
            if vp and (not match.get("video_path") or not os.path.isfile(match["video_path"])):
                match["video_path"] = vp
            match["chapter_title"] = it.get("act") or ""
            if it.get("camera_notes") and not match.get("notes"):
                match["notes"] = it["camera_notes"]
            new_clips.append(match)
            used_ids.add(match["id"])
        else:
            clip = mo_proj.new_clip(
                title=it.get("title") or "Shot",
                mc_version=(panel.get("mc") if panel else "") or it.get("mc_version") or "",
                date=(panel.get("date_label") if panel else "") or it.get("date") or "",
                flashback_dir=(panel.get("flashback") if panel else "") or it.get("flashback_dir") or "",
                replay_uuid=uid,
                safe_copy_uuid=uid if (panel and panel.get("copy")) else "",
                video_path=vp,
                transition=trans,
                chapter_title=it.get("act") or "",
                notes=it.get("camera_notes") or it.get("notes") or "",
                done=bool(it.get("done")),
            )
            new_clips.append(clip)
            used_ids.add(clip["id"])

    # Group consecutive clips sharing the same existing song file into continuous Montage chapter songs
    chapter_songs: list[dict] = []
    cur_file = ""
    cur_key = ""
    cur_start = 0
    cur_offset = 0.0
    for idx0, r in enumerate(rows):
        sf = r.get("song_file") or ""
        valid = bool(sf and os.path.isfile(sf))
        sk = os.path.normcase(os.path.abspath(sf)) if valid else ""
        force_new = (r["item"].get("transition") or "") == "Crossfade song"
        if sk and sk == cur_key and not force_new:
            continue
        if cur_key and cur_file:
            chapter_songs.append(mo_proj.new_song(
                cur_file,
                start_clip=cur_start,
                end_clip=idx0 - 1,
                offset=cur_offset,
                volume=0.88,
                fade_in=1.2,
                fade_out=2.2,
            ))
        if sk:
            cur_file = os.path.abspath(sf)
            cur_key = sk
            cur_start = idx0
            cur_offset = float(r["item"].get("song_offset_sec") or 0.0)
        else:
            cur_file = ""
            cur_key = ""
    if cur_key and cur_file and rows:
        chapter_songs.append(mo_proj.new_song(
            cur_file,
            start_clip=cur_start,
            end_clip=len(rows) - 1,
            offset=cur_offset,
            volume=0.88,
            fade_in=1.2,
            fade_out=3.0,
        ))

    proj["clips"] = new_clips
    if chapter_songs:
        proj["songs"] = chapter_songs
    mo_proj.save_project(proj)
    return {
        "clips_synced": len(new_clips),
        "songs_synced": len(chapter_songs),
        "project_name": proj.get("name") or proj.get("id"),
    }


def export_shot_sheet(
    plan: dict,
    out_path: str,
    *,
    panels: list[dict] | None = None,
    cpy_db: dict | None = None,
) -> str:
    """Export a clean, thorough Master Sequence Shot Sheet as ``.md`` or ``.html``."""
    tl = compute_timeline(plan, panels=panels, cpy_db=cpy_db)
    rows = tl["rows"]
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    is_html = out_path.lower().endswith((".html", ".htm"))

    if not is_html:
        lines = [
            f"# {plan.get('name') or 'Master Plan'} — Fixed Sequence Shot Sheet",
            "",
            f"- **Year:** {plan.get('year') or 'All'}",
            f"- **Order Lock:** {'🔒 Locked' if plan.get('locked') else 'Unlocked'}",
            f"- **Total Shots:** {tl['total_shots']} ({tl['exported_count']} exported/done)",
            f"- **Estimated Runtime:** {tl['total_label']}",
            f"- **Unique Songs:** {len(tl['unique_songs'])}",
            f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
        ]
        if plan.get("notes"):
            lines += [f"> {plan['notes']}", ""]
        cur_act = None
        for r in rows:
            it = r["item"]
            if it["act"] != cur_act:
                cur_act = it["act"]
                lines += [
                    f"## {cur_act}",
                    "",
                    "| # | Movie @ | Type | Shot / Moment | Vibe | Len | Song & Split | YouTube | Transition | Status | Camera / Direction |",
                    "|---:|:---:|---|---|---|---:|---|---|---|---|---|",
                ]
            song_col = f"{r['song_name']} (`{r['song_part_label']}`)" if r["song_name"] else "—"
            cam = (it.get("camera_notes") or it.get("notes") or "—").replace("|", "/").replace("\n", " ")
            title = it["title"].replace("|", "/")
            warn_txt = f" ⚠ {'; '.join(r['warnings'])}" if r["warnings"] else ""
            lines.append(
                f"| **#{r['order']:02d}** | {r['movie_range_label']} | {r['kind_label']} | **{title}** | "
                f"{r['vibe_badge']} | {_fmt_mmss(r['effective_dur'])} | {song_col} | {r['copyright_label']} | "
                f"{it.get('transition') or '—'} | {r['live_status']}{warn_txt} | {cam} |"
            )
        lines += ["", "---", "*Generated by Minecraft Server Master — Master Plan & Order Maker*"]
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return os.path.abspath(out_path)

    # Interactive HTML Shot Sheet (dark theme, printable, checkable)
    sections = []
    cur_act = None
    act_rows: list[str] = []

    def _flush_act():
        if cur_act is not None and act_rows:
            sections.append(
                f"<section class='act'><h2>{html.escape(cur_act)}</h2>"
                "<table><thead><tr><th>#</th><th>Movie @</th><th>Type</th><th>Shot / Moment</th>"
                "<th>Vibe</th><th>Len</th><th>Song &amp; Split</th><th>YouTube</th>"
                "<th>Transition</th><th>Status</th><th>Camera / Direction</th></tr></thead>"
                f"<tbody>{''.join(act_rows)}</tbody></table></section>"
            )

    for r in rows:
        it = r["item"]
        if it["act"] != cur_act:
            _flush_act()
            cur_act = it["act"]
            act_rows = []
        song_html = (
            f"<strong>{html.escape(r['song_name'])}</strong><br><span class='muted'>{html.escape(r['song_part_label'])}</span>"
            if r["song_name"] else "<span class='muted'>—</span>"
        )
        warn_html = (
            f"<div class='warn'>⚠ {html.escape('; '.join(r['warnings']))}</div>"
            if r["warnings"] else ""
        )
        act_rows.append(
            "<tr>"
            f"<td class='num'>#{r['order']:02d}</td>"
            f"<td class='mono'>{html.escape(r['movie_range_label'])}</td>"
            f"<td>{html.escape(r['kind_label'])}</td>"
            f"<td><strong>{html.escape(it['title'])}</strong>{warn_html}</td>"
            f"<td><span class='vibe' style='border-color:{r['vibe_color']}'>{html.escape(r['vibe_badge'])}</span></td>"
            f"<td class='mono'>{html.escape(_fmt_mmss(r['effective_dur']))}</td>"
            f"<td>{song_html}</td>"
            f"<td>{html.escape(r['copyright_label'])}</td>"
            f"<td>{html.escape(it.get('transition') or '—')}</td>"
            f"<td>{html.escape(r['live_status'])}</td>"
            f"<td class='cam'>{html.escape(it.get('camera_notes') or it.get('notes') or '—')}</td>"
            "</tr>"
        )
    _flush_act()

    doc_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(plan.get('name') or 'Master Plan')} — Shot Sheet</title>
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #0f141d; color: #e6edf3; margin: 24px; }}
  h1 {{ margin: 0 0 6px; font-size: 24px; }}
  .meta {{ color: #8b9bb4; margin-bottom: 18px; font-size: 14px; }}
  .act {{ margin-bottom: 24px; background: #161d2b; border: 1px solid #263248; border-radius: 10px; padding: 14px; }}
  .act h2 {{ margin: 0 0 10px; font-size: 16px; color: #7cc4fa; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 9px; border-bottom: 1px solid #233044; vertical-align: top; }}
  th {{ color: #9fb0c7; font-weight: 600; font-size: 12px; text-transform: uppercase; }}
  .num {{ font-weight: 700; color: #58a6ff; white-space: nowrap; }}
  .mono {{ font-family: Consolas, monospace; white-space: nowrap; }}
  .muted {{ color: #8b9bb4; font-size: 12px; }}
  .vibe {{ display: inline-block; padding: 2px 7px; border-radius: 999px; border: 1px solid #58a6ff; font-size: 12px; white-space: nowrap; }}
  .warn {{ color: #fbbf24; font-size: 12px; margin-top: 3px; }}
  .cam {{ color: #cbd5e1; max-width: 280px; }}
  @media print {{ body {{ background: #fff; color: #111; }} .act {{ background: #fff; border-color: #ccc; }} }}
</style>
</head>
<body>
  <h1>{html.escape(plan.get('name') or 'Master Plan')} — Fixed Master Sequence</h1>
  <div class="meta">
    Year: <strong>{html.escape(plan.get('year') or 'All')}</strong> ·
    Shots: <strong>{tl['total_shots']}</strong> ({tl['exported_count']} exported/done) ·
    Runtime: <strong>{html.escape(tl['total_label'])}</strong> ·
    Songs: <strong>{len(tl['unique_songs'])}</strong> ·
    Order: <strong>{'🔒 Locked' if plan.get('locked') else 'Unlocked'}</strong>
  </div>
  {''.join(sections)}
</body>
</html>
"""
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(doc_html)
    return os.path.abspath(out_path)


def _parse_fps(rate_str: str) -> float:
    s = str(rate_str or "").strip()
    if not s:
        return 0.0
    if "/" in s:
        a, b = s.split("/", 1)
        try:
            num, den = float(a), float(b)
            return round(num / den, 2) if den > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(s), 2)
    except ValueError:
        return 0.0


def _probe_video_clip(path: str, *, probe_loudness: bool = False) -> dict:
    """Inspect an exported video clip's resolution, FPS, duration, and optional mean volume."""
    import subprocess
    from . import videotext as _vt

    info = {
        "path": path,
        "exists": bool(path and os.path.isfile(path)),
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "duration": 0.0,
        "has_audio": False,
        "mean_volume_db": None,
        "size_mb": 0.0,
    }
    if not info["exists"]:
        return info
    try:
        info["size_mb"] = round(os.path.getsize(path) / (1024 * 1024), 2)
    except OSError:
        pass
    ffprobe = _vt.find_tool("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe, "-v", "error",
                    "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                    "-of", "json", path,
                ],
                capture_output=True, text=True, timeout=20,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout)
                fmt = data.get("format") or {}
                if fmt.get("duration"):
                    info["duration"] = round(float(fmt["duration"]), 2)
                for st in data.get("streams") or []:
                    ct = st.get("codec_type")
                    if ct == "video" and info["width"] == 0:
                        info["width"] = int(st.get("width") or 0)
                        info["height"] = int(st.get("height") or 0)
                        info["fps"] = _parse_fps(st.get("r_frame_rate") or "")
                    elif ct == "audio":
                        info["has_audio"] = True
        except Exception:
            pass
    if probe_loudness and info["has_audio"]:
        ffmpeg = _vt.find_tool("ffmpeg")
        if ffmpeg:
            try:
                proc = subprocess.run(
                    [ffmpeg, "-hide_banner", "-t", "30", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                    capture_output=True, text=True, timeout=25,
                )
                m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", proc.stderr or "")
                if m:
                    info["mean_volume_db"] = round(float(m.group(1)), 1)
            except Exception:
                pass
    return info


def preflight_check(
    plan: dict,
    *,
    panels: list[dict] | None = None,
    cpy_db: dict | None = None,
    probe_clips: bool = True,
    probe_loudness: bool = False,
) -> dict:
    """Run a comprehensive Pre-Flight Check on a Master Plan before final stitching & upload.

    Flags:
    - Blocked / Region-Blocked / Untested YouTube music verdicts
    - Missing audio files on disk
    - Missing exported video clips
    - Mismatched video resolutions or frame rates across exported clips
    - Large loudness jumps (> 5 dB) between adjacent exported clips (when *probe_loudness=True*)
    """
    tl = compute_timeline(plan, panels=panels, cpy_db=cpy_db)
    rows = tl["rows"]

    errors: list[dict] = []
    warnings: list[dict] = []
    info_msgs: list[dict] = []
    clip_probes: list[dict] = []

    res_counts: dict[tuple[int, int], int] = {}
    fps_counts: dict[int, int] = {}
    exported_count = 0
    missing_exports = 0

    for r in rows:
        it = r["item"]
        ord_n = r["order"]
        title = it.get("title") or f"Shot #{ord_n}"
        panel = r.get("panel") or {}
        verdict = str(r.get("copyright_status") or r.get("copyright_verdict") or "").lower()
        sf = str(r.get("song_file") or "").strip()
        sn = str(r.get("song_name") or "").strip()

        # 1. Copyright & song checks
        if verdict == "blocked":
            errors.append({
                "order": ord_n,
                "title": title,
                "code": "yt_blocked",
                "message": f"Song '{sn or os.path.basename(sf)}' is BLOCKED globally on YouTube — swap before uploading!",
            })
        elif verdict == "region_blocked":
            warnings.append({
                "order": ord_n,
                "title": title,
                "code": "yt_region_blocked",
                "message": f"Song '{sn or os.path.basename(sf)}' is blocked in some countries — verify region list or swap.",
            })
        elif (sf or sn) and verdict in ("", "untested"):
            warnings.append({
                "order": ord_n,
                "title": title,
                "code": "yt_untested",
                "message": f"Song '{sn or os.path.basename(sf)}' has not been copyright-tested yet.",
            })

        if sf and not os.path.isfile(sf):
            errors.append({
                "order": ord_n,
                "title": title,
                "code": "missing_song",
                "message": f"Attached audio file not found on disk: {sf}",
            })

        # 2. Exported video check
        exp_path = str(panel.get("exported_file") or "").strip()
        if exp_path and os.path.isfile(exp_path):
            exported_count += 1
            pr = _probe_video_clip(exp_path, probe_loudness=probe_loudness) if probe_clips else {
                "path": exp_path, "exists": True, "width": 0, "height": 0, "fps": 0.0,
                "duration": 0.0, "has_audio": True, "mean_volume_db": None, "size_mb": 0.0,
            }
            if pr["width"] > 0 and pr["height"] > 0:
                res_counts[(pr["width"], pr["height"])] = res_counts.get((pr["width"], pr["height"]), 0) + 1
            if pr["fps"] > 0:
                rf = int(round(pr["fps"]))
                fps_counts[rf] = fps_counts.get(rf, 0) + 1
            clip_probes.append({
                "order": ord_n,
                "title": title,
                "plan_dur": round(float(r.get("effective_dur") or 0.0), 1),
                **pr,
            })
        else:
            missing_exports += 1
            clip_probes.append({
                "order": ord_n,
                "title": title,
                "plan_dur": round(float(r.get("effective_dur") or 0.0), 1),
                "path": exp_path,
                "exists": False,
                "width": 0,
                "height": 0,
                "fps": 0.0,
                "duration": 0.0,
                "has_audio": False,
                "mean_volume_db": None,
                "size_mb": 0.0,
            })

    target_res = max(res_counts.items(), key=lambda kv: kv[1])[0] if res_counts else (0, 0)
    target_fps = float(max(fps_counts.items(), key=lambda kv: kv[1])[0]) if fps_counts else 0.0
    target_res_str = f"{target_res[0]}x{target_res[1]}" if target_res[0] > 0 else ""

    prev_db = None
    prev_ord = None
    for pr in clip_probes:
        if not pr["exists"]:
            continue
        if target_res[0] > 0 and pr["width"] > 0 and (pr["width"], pr["height"]) != target_res:
            warnings.append({
                "order": pr["order"],
                "title": pr["title"],
                "code": "res_mismatch",
                "message": f"Resolution {pr['width']}x{pr['height']} differs from majority {target_res_str} (will be scaled on stitch).",
            })
        if target_fps > 0 and pr["fps"] > 0 and abs(pr["fps"] - target_fps) > 1.5:
            warnings.append({
                "order": pr["order"],
                "title": pr["title"],
                "code": "fps_mismatch",
                "message": f"Frame rate {pr['fps']:.0f} fps differs from majority {target_fps:.0f} fps.",
            })
        if pr["mean_volume_db"] is not None:
            if prev_db is not None and abs(pr["mean_volume_db"] - prev_db) >= 5.0:
                warnings.append({
                    "order": pr["order"],
                    "title": pr["title"],
                    "code": "loudness_jump",
                    "message": (
                        f"Audio loudness jump of {pr['mean_volume_db'] - prev_db:+.1f} dB "
                        f"vs shot #{prev_ord:02d} ({prev_db:.1f} dB -> {pr['mean_volume_db']:.1f} dB)."
                    ),
                })
            prev_db = pr["mean_volume_db"]
            prev_ord = pr["order"]

    if missing_exports > 0:
        info_msgs.append({
            "order": 0,
            "title": "Exports",
            "code": "missing_exports",
            "message": f"{exported_count}/{len(rows)} shots have exported .mp4 clips ready ({missing_exports} still to export).",
        })
    else:
        info_msgs.append({
            "order": 0,
            "title": "Exports",
            "code": "all_exported",
            "message": f"All {exported_count}/{len(rows)} shots have exported .mp4 files ready to stitch!",
        })

    status_txt = (
        f"Ready — 0 blockers, {len(warnings)} warning(s)"
        if not errors
        else f"{len(errors)} blocker(s), {len(warnings)} warning(s)"
    )
    if target_res_str:
        status_txt += f" · Majority: {target_res_str}" + (f" @ {target_fps:.0f}fps" if target_fps > 0 else "")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "info": info_msgs,
        "target_resolution": target_res_str,
        "target_fps": target_fps,
        "exported_count": exported_count,
        "missing_exports": missing_exports,
        "total_shots": len(rows),
        "clip_probes": clip_probes,
        "summary": status_txt,
    }


def _fmt_yt_ts(sec: float, use_hours: bool) -> str:
    s = max(0, int(round(float(sec or 0.0))))
    h, rem = divmod(s, 3600)
    m, ss = divmod(rem, 60)
    if use_hours:
        return f"{h}:{m:02d}:{ss:02d}"
    return f"{m}:{ss:02d}"


def _clean_yt_chapter_label(text: str) -> str:
    s = re.sub(r"^\d{4}-\d{2}-\d{2}\s+\d{2}[.:]\d{2}\s*[—–-]\s*", "", str(text or "").strip())
    s = re.sub(r"\s*\[0:00[^\]]*\]\s*$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:90] or "Chapter"


def _clean_song_credit_name(song_name: str, song_file: str = "") -> str:
    base = str(song_name or "").strip() or os.path.splitext(os.path.basename(song_file or ""))[0]
    base = re.sub(r"\.(mp3|flac|wav|ogg|m4a|opus)$", "", base, flags=re.IGNORECASE)
    base = re.sub(r"\s*\[[A-Za-z0-9_-]{8,14}\]\s*$", "", base).strip()
    return base or "Unknown Track"


def generate_youtube_description(
    plan: dict,
    *,
    panels: list[dict] | None = None,
    cpy_db: dict | None = None,
    markers: list[dict] | None = None,
    mode: str = "acts_and_shots",
    include_markers: bool = True,
    include_music_credits: bool = True,
) -> dict:
    """Generate YouTube-ready Chapters (starting at 0:00, >=10s spacing) & Music Credits."""
    tl = compute_timeline(plan, panels=panels, cpy_db=cpy_db)
    rows = tl["rows"]
    total_sec = float(tl.get("total_sec") or 0.0)
    use_hours = total_sec >= 3600.0

    raw_entries: list[tuple[float, str, int]] = []  # (sec, label, priority: 0=act, 1=shot, 2=marker)
    seen_acts: set[str] = set()

    # Optional index of markers by replay_uuid
    markers_by_uid: dict[str, list[dict]] = {}
    if include_markers and markers:
        for mk in markers:
            uid = str(mk.get("uid") or mk.get("uuid") or "").strip()
            if uid:
                markers_by_uid.setdefault(uid, []).append(mk)

    for r in rows:
        it = r["item"]
        t0 = float(r.get("movie_start_sec") or r.get("movie_start") or 0.0)
        act = str(it.get("act") or "Main Sequence").strip()
        if act not in seen_acts:
            seen_acts.add(act)
            if mode in ("acts", "acts_and_shots"):
                raw_entries.append((t0, _clean_yt_chapter_label(act), 0))
        if mode in ("acts_and_shots", "shots"):
            lbl = _clean_yt_chapter_label(it.get("title") or "")
            raw_entries.append((t0, lbl, 1))
        if include_markers and markers_by_uid:
            panel = r.get("panel") or {}
            uid = str(panel.get("uuid") or it.get("replay_uuid") or "").strip()
            if uid and uid in markers_by_uid:
                exp_s = float(panel.get("export_start_ticks") or 0) / 20.0
                shot_dur = float(r.get("effective_dur") or 0.0)
                for mk in markers_by_uid[uid]:
                    if mk.get("source") == "Flashback":
                        continue  # prefer user's curated MCSM markers for public chapters
                    rel_s = (float(mk.get("tick") or 0) / 20.0) - exp_s
                    if 0.0 <= rel_s <= max(0.0, shot_dur - 1.0):
                        raw_entries.append((t0 + rel_s, _clean_yt_chapter_label(mk.get("title") or ""), 2))

    # Enforce YouTube chapter rules: start at 0:00, strictly ascending, >= 10s between chapters
    raw_entries.sort(key=lambda x: (x[0], x[2]))
    chapters: list[dict] = []
    for sec, label, prio in raw_entries:
        if not chapters:
            chapters.append({"sec": 0.0, "ts": _fmt_yt_ts(0.0, use_hours), "label": label, "priority": prio})
            continue
        prev = chapters[-1]
        if sec - prev["sec"] < 10.0:
            # Prefer Act title over shot/marker if they start at the exact same timestamp
            if abs(sec - prev["sec"]) < 1.0 and prio < prev["priority"]:
                prev["label"] = label
                prev["priority"] = prio
            continue
        chapters.append({"sec": sec, "ts": _fmt_yt_ts(sec, use_hours), "label": label, "priority": prio})

    # Build Music Credits (chronological spans, merging consecutive identical songs)
    credits: list[dict] = []
    flagged_credits: list[str] = []
    for r in rows:
        sn = str(r.get("song_name") or "").strip()
        sf = str(r.get("song_file") or "").strip()
        if not sn and not sf:
            continue
        clean = _clean_song_credit_name(sn, sf)
        verdict = str(r.get("copyright_status") or r.get("copyright_verdict") or "").lower()
        t0 = float(r.get("movie_start_sec") or r.get("movie_start") or 0.0)
        t1 = float(r.get("movie_end_sec") or r.get("movie_end") or t0)
        if credits and credits[-1]["name"].lower() == clean.lower():
            credits[-1]["end_sec"] = t1
            credits[-1]["end_ts"] = _fmt_yt_ts(t1, use_hours)
        else:
            credits.append({
                "name": clean,
                "start_sec": t0,
                "end_sec": t1,
                "start_ts": _fmt_yt_ts(t0, use_hours),
                "end_ts": _fmt_yt_ts(t1, use_hours),
                "verdict": verdict,
            })
        if verdict in ("blocked", "region_blocked") and clean not in flagged_credits:
            flagged_credits.append(f"{clean} ({verdict.replace('_', '-')})")

    lines: list[str] = []
    title_hdr = str(plan.get("name") or "Minecraft Server Movie").strip()
    lines.append(title_hdr)
    if plan.get("notes"):
        lines.append(str(plan["notes"]).strip())
    lines.append("")

    if chapters:
        lines.append("Chapters:")
        for ch in chapters:
            lines.append(f"{ch['ts']} {ch['label']}")
        lines.append("")

    if include_music_credits and credits:
        lines.append("Music Used:")
        for cr in credits:
            lines.append(f"{cr['start_ts']} – {cr['end_ts']} | {cr['name']}")
        if flagged_credits:
            lines.append("")
            lines.append("# Note (remove before posting): check copyright on -> " + ", ".join(flagged_credits))

    return {
        "text": "\n".join(lines).strip() + "\n",
        "chapters": chapters,
        "credits": credits,
        "chapter_count": len(chapters),
        "song_count": len(credits),
        "flagged_credits": flagged_credits,
    }


def _fmt_shot_orders(orders: list[int]) -> str:
    if not orders:
        return "—"
    s = sorted(set(int(x) for x in orders))
    ranges: list[str] = []
    start = prev = s[0]
    for x in s[1:]:
        if x == prev + 1:
            prev = x
        else:
            ranges.append(f"#{start:02d}" if start == prev else f"#{start:02d}–#{prev:02d}")
            start = prev = x
    ranges.append(f"#{start:02d}" if start == prev else f"#{start:02d}–#{prev:02d}")
    return ", ".join(ranges)


def summarize_act(timeline: dict | None, act_name: str) -> dict:
    """Compute a complete, detailed breakdown for a single Act / Chapter from *compute_timeline()*."""
    tl = timeline or {}
    all_rows = tl.get("rows") or []
    target = str(act_name or "").strip()
    rows_in = [r for r in all_rows if (r["item"].get("act") or "").strip() == target]
    total_movie_sec = float(tl.get("total_sec") or 0.0)

    total_sec = sum(float(r.get("effective_dur") or 0.0) for r in rows_in)
    m_start = float(rows_in[0].get("movie_start_sec") or 0.0) if rows_in else 0.0
    m_end = float(rows_in[-1].get("movie_end_sec") or (m_start + total_sec)) if rows_in else 0.0
    movie_pct = round((total_sec / total_movie_sec) * 100.0, 1) if total_movie_sec > 0 else 0.0

    done_count = 0
    exported_count = 0
    editing_count = 0
    planned_count = 0
    unassigned_song_shots = 0

    total_keyframes = 0
    keyframes_by_type: dict[str, int] = {}
    total_captions = 0
    total_markers = 0

    vibe_counts: dict[str, int] = {}
    kind_counts: dict[str, int] = {}
    dates: list[str] = []
    instances: set[str] = set()
    warnings_list: list[dict] = []

    # Aggregate EVERY song used in this Act (including multi-song Flashback recordings!)
    songs_map: dict[str, dict] = {}
    songs_order: list[str] = []

    def _add_song_entry(
        skey: str, sname: str, sfile: str, c_stat: str, c_lbl: str,
        order_n: int, shot_m0: float, shot_m1: float, shot_dur: float, split_lbl: str,
    ) -> None:
        k = (skey or sname.lower()).strip()
        if not k:
            return
        if k not in songs_map:
            songs_order.append(k)
            songs_map[k] = {
                "song_key": k,
                "song_name": sname or os.path.basename(sfile) or "Unknown Song",
                "song_file": sfile,
                "copyright_status": c_stat,
                "copyright_label": c_lbl or "Untested",
                "shot_orders": [],
                "movie_start_sec": shot_m0,
                "movie_end_sec": shot_m1,
                "total_sec": 0.0,
                "split_ranges": [],
            }
        ent = songs_map[k]
        if order_n not in ent["shot_orders"]:
            ent["shot_orders"].append(order_n)
        ent["movie_start_sec"] = min(ent["movie_start_sec"], shot_m0)
        ent["movie_end_sec"] = max(ent["movie_end_sec"], shot_m1)
        ent["total_sec"] += max(0.0, shot_dur)
        if sfile and not ent["song_file"]:
            ent["song_file"] = sfile
        if split_lbl and split_lbl not in ("—", "") and split_lbl not in ent["split_ranges"]:
            ent["split_ranges"].append(split_lbl)
        # Keep strictest copyright verdict if same song appears with differing info
        prio = {"blocked": 4, "region_blocked": 3, "claimed": 2, "safe": 1, "": 0}
        if prio.get(c_stat, 0) > prio.get(ent["copyright_status"], 0):
            ent["copyright_status"] = c_stat
            ent["copyright_label"] = c_lbl or ent["copyright_label"]

    for r in rows_in:
        it = r["item"]
        panel = r.get("panel") or {}
        ord_n = int(r.get("order") or 0)
        eff_dur = float(r.get("effective_dur") or 0.0)
        r_m0 = float(r.get("movie_start_sec") or 0.0)
        r_m1 = float(r.get("movie_end_sec") or (r_m0 + eff_dur))

        st_low = str(r.get("live_status") or "").lower()
        if it.get("done") or "done" in st_low or "exported" in st_low:
            done_count += 1
        if "exported" in st_low or (panel.get("exported_file") and os.path.isfile(str(panel.get("exported_file")))):
            exported_count += 1
        if "editing" in st_low or "in flashback" in st_low:
            editing_count += 1
        elif not (it.get("done") or "done" in st_low or "exported" in st_low):
            planned_count += 1

        vb = str(r.get("vibe_badge") or it.get("vibe") or "Adventure")
        vibe_counts[vb] = vibe_counts.get(vb, 0) + 1
        kd = str(r.get("kind_label") or "Shot")
        kind_counts[kd] = kind_counts.get(kd, 0) + 1

        dt = str(panel.get("date_label") or it.get("date") or "").strip()
        if dt and len(dt) >= 10 and dt[:4].isdigit():
            dates.append(dt[:10])
        inst = str(panel.get("instance") or it.get("instance") or "").strip()
        if inst:
            instances.add(inst)

        if panel:
            total_keyframes += int(panel.get("keyframes_total") or 0)
            total_captions += int(panel.get("captions") or 0)
            total_markers += int(panel.get("markers") or 0)
            for k_lbl, k_cnt in (panel.get("keyframes_by_type") or {}).items():
                keyframes_by_type[k_lbl] = keyframes_by_type.get(k_lbl, 0) + int(k_cnt or 0)

        all_s = r.get("all_songs") or []
        if all_s:
            for asi in all_s:
                _add_song_entry(
                    str(asi.get("song_key") or ""),
                    str(asi.get("song_name") or ""),
                    str(asi.get("song_file") or ""),
                    str(asi.get("copyright_status") or ""),
                    str(asi.get("copyright_label") or "Untested"),
                    ord_n, r_m0, r_m1,
                    float(asi.get("dur_sec") or eff_dur),
                    str(asi.get("range_label") or ""),
                )
        elif r.get("song_name") or r.get("song_file"):
            _add_song_entry(
                str(r.get("song_key") or ""),
                str(r.get("song_name") or ""),
                str(r.get("song_file") or ""),
                str(r.get("copyright_status") or ""),
                str(r.get("copyright_label") or "Untested"),
                ord_n, r_m0, r_m1, eff_dur,
                str(r.get("song_part_label") or ""),
            )
        else:
            unassigned_song_shots += 1

        for w in (r.get("warnings") or []):
            warnings_list.append({"order": ord_n, "title": it.get("title") or f"Shot #{ord_n}", "message": str(w)})

    songs_out: list[dict] = []
    for k in songs_order:
        ent = songs_map[k]
        ent["shots_label"] = _fmt_shot_orders(ent["shot_orders"])
        ent["shot_count"] = len(ent["shot_orders"])
        ent["movie_range_label"] = f"{_fmt_mmss(ent['movie_start_sec'])}–{_fmt_mmss(ent['movie_end_sec'])}"
        ent["total_label"] = _fmt_mmss(ent["total_sec"])
        songs_out.append(ent)

    dates_sorted = sorted(set(dates))
    date_range = (
        f"{dates_sorted[0]} → {dates_sorted[-1]}"
        if len(dates_sorted) > 1
        else (dates_sorted[0] if dates_sorted else "")
    )

    return {
        "act_name": target,
        "shot_count": len(rows_in),
        "first_order": int(rows_in[0]["order"]) if rows_in else 0,
        "last_order": int(rows_in[-1]["order"]) if rows_in else 0,
        "shots_range_label": _fmt_shot_orders([int(r["order"]) for r in rows_in]),
        "movie_start_sec": round(m_start, 1),
        "movie_end_sec": round(m_end, 1),
        "movie_range_label": f"{_fmt_mmss(m_start)}–{_fmt_mmss(m_end)}" if rows_in else "—",
        "total_sec": round(total_sec, 1),
        "total_label": _fmt_mmss(total_sec),
        "movie_pct": movie_pct,
        "done_count": done_count,
        "exported_count": exported_count,
        "editing_count": editing_count,
        "planned_count": planned_count,
        "songs": songs_out,
        "song_count": len(songs_out),
        "unassigned_song_shots": unassigned_song_shots,
        "total_keyframes": total_keyframes,
        "keyframes_by_type": keyframes_by_type,
        "total_captions": total_captions,
        "total_markers": total_markers,
        "vibes": sorted(vibe_counts.items(), key=lambda kv: (-kv[1], kv[0])),
        "kinds": sorted(kind_counts.items(), key=lambda kv: (-kv[1], kv[0])),
        "date_range": date_range,
        "instances": sorted(instances),
        "warnings": warnings_list,
        "rows": rows_in,
    }
