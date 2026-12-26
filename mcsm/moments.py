"""Find the important moments in a server's history, for picking what to edit.

Events from the logs (deaths, advancements, first joins, chat, markers placed in replays) that happen
close together are joined into **moments** (at most :data:`MAX_MS` long). Each moment gets a score from
the weights in :data:`WEIGHTS` (one place, so they're easy to tune), raised when more players were
online and when more players' recordings show it, and is listed best first. A moment no recording
shows is still listed but can't be exported. Picking a moment turns it into a highlight
(:mod:`mcsm.highlights`), which makes Flashback copies with markers and one ready scene.

Approach and weights advised by Fable (2026-11-22); its review then led to: a length cap, the killer
taken from the log parser (not a name search of the text), rarity among regular players only,
the app's own replay copies left out, no "first join" on the first day of the logs.
"""

from __future__ import annotations

import bisect
import hashlib
import os
import re
from datetime import datetime

from . import models as m
from . import moods

WEIGHTS = {
    "damage": 2.0,               # a build damaged (Ledger): times log2(1 + blocks lost)
    "death_by_player": 6.0,      # killed by another player
    "death": 3.0,                # any other death
    "advancement_max": 5.0,      # an advancement scores 1 / share of regular players who got it, at most this
    "first_join": 5.0,           # a player's first time on the server
    "chat": 0.3,                 # per message (and /me)
    "chat_max": 4.0,             # chat in one moment counts at most this
    "marker": 4.0,               # a marker someone placed in a replay on purpose
    "together": 0.5,             # x (1 + this per extra player online), ...
    "together_max": 3,           # ... counting at most this many extra players
    "per_view": 0.25,            # x (1 + this per extra player whose recording shows it), ...
    "views_max": 4,              # ... counting at most this many extra points of view
    "repeat": 0.5,               # the same player's same kind again in one moment counts this much less each time
    "work": 4.0,                 # building/exploring stretches: this x log2(1 + hours), so 3 hours ~ 8
    "gathering": 3.5,            # 3+ players physically gathered in one area (version-independent tracks)
}
WORK_KINDS = ("building", "map_art", "exploring", "searching", "journey")
WORK_LABEL = {"building": "building", "map_art": "map art / flattening", "exploring": "exploring",
              "searching": "searching", "journey": "a journey"}
GAP_MS = 3 * 60 * 1000           # events closer than this belong to one moment ...
MAX_MS = 10 * 60 * 1000          # ... as long as the moment stays this short
PAD_BEFORE_MS = 30 * 1000
PAD_AFTER_MS = 15 * 1000
REGULAR_S = 3600                 # players with at least this much playtime count for advancement rarity
APP_COPIES = ("(highlights)", "(text)", "(timelapse")   # replay copies the app made: not more recordings, not more markers
KINDS = ("death", "advancement", "first_join", "chat", "marker")


def _ms(dt: datetime | None) -> int | None:
    return int(dt.timestamp() * 1000) if dt else None


def _advancement_name(e: m.Event) -> str:
    title = (e.data or {}).get("title")
    if title:
        return str(title).strip()
    found = re.search(r"\[(.+?)\]", e.text or "")
    return (found.group(1) if found else e.text or "").strip()


class _Spans:
    """Intervals ``(start ms, end ms, item)`` with a quick "which overlap this span"."""

    def __init__(self, items: list[tuple[int, int, object]]):
        self.items = sorted(items, key=lambda x: x[0])
        self.starts = [x[0] for x in self.items]
        self.longest = max((b - a for a, b, _ in self.items), default=0)

    def overlapping(self, start: int, end: int) -> list:
        lo = bisect.bisect_left(self.starts, start - self.longest)
        hi = bisect.bisect_right(self.starts, end)
        return [x[2] for x in self.items[lo:hi] if x[1] >= start]


def find_moments(data: m.ServerData, weights: dict | None = None, tracks: dict | None = None,
                 builds: list | None = None, incidents: list | None = None) -> list[dict]:
    """The moments of *data*, best first: ``{id, start, end (ms, padded), score, title, kinds {kind: n},
    players, events [{t, kind, player, text, points}], online, recordings [{path, player}], why [text]}``.
    With *tracks* (players' positions from the recordings, see :mod:`mcsm.activity`) long stretches of
    building, map art and exploring are moments too (``mode``, ``area``, ``clip``: the best 3 minutes). With
    *builds* (from the server's Ledger log, :func:`mcsm.ledger.find_builds`: who placed which blocks, exactly)
    those replace the building and map art guessed from movement. *incidents* (:func:`mcsm.ledger.find_incidents`)
    add builds damaged by explosions, fire, lava or another player."""
    w = {**WEIGHTS, **(weights or {})}
    names = {n.lower(): p.name for p in data.players.values() for n in p.names_seen + [p.name]}
    canon = lambda n: names.get((n or "").lower(), n)           # noqa: E731
    regulars = {p.name for p in data.players.values() if p.session_seconds >= REGULAR_S} \
        or {p.name for p in data.players.values()} or {"?"}

    # how rare each advancement is: share of the regular players who got it (from the logs)
    holders: dict[str, set] = {}
    for e in data.events:
        if e.type == m.EV_ADVANCEMENT and e.player:
            holders.setdefault(_advancement_name(e), set()).add(canon(e.player))

    # a first join only counts after the logs' first day (before that, everyone "joins for the first time")
    log_start = min((_ms(f.first_time) for f in data.log_files if f.first_time), default=None)
    first_join: dict[str, datetime] = {}
    for e in sorted((e for e in data.events if e.type == m.EV_JOIN and e.player), key=lambda e: e.time):
        first_join.setdefault(canon(e.player), e.time)

    scored = []
    for e in sorted(data.events, key=lambda e: e.time):
        t = _ms(e.time)
        who = canon(e.player)
        d = e.data or {}
        if e.type == m.EV_DEATH:
            killer = canon(d.get("killer")) if d.get("killer") else None
            by_player = bool(killer and killer != who and (d.get("killer") or "").lower() in names)
            kind, pts = "death", w["death_by_player"] if by_player else w["death"]
            if by_player:
                d = {**d, "killer_player": killer}
        elif e.type == m.EV_ADVANCEMENT:
            got = holders.get(_advancement_name(e), {who}) & regulars or {who}
            share = len(got) / max(1, len(regulars))
            kind, pts = "advancement", min(w["advancement_max"], 1.0 / max(share, 1e-6))
        elif (e.type == m.EV_JOIN and who and first_join.get(who) == e.time and not d.get("formerly")
              and (log_start is None or t - log_start > 24 * 3600 * 1000)):
            kind, pts = "first_join", w["first_join"]
        elif e.type in (m.EV_CHAT, m.EV_ME):
            kind, pts = "chat", w["chat"]
        elif e.type == m.EV_REPLAY_MARKER and not any(c in (e.source or "") for c in APP_COPIES):
            kind, pts = "marker", w["marker"]
        else:
            continue
        scored.append({"t": t, "kind": kind, "player": who, "text": (e.text or "")[:200], "points": round(pts, 2),
                       "killer": d.get("killer_player")})
        if kind == "chat":
            scored[-1]["chat_mood"] = moods.chat_mood(e.text or "")

    # celebrations and sad moments: tags on these events, plus farewells and anniversaries (mcsm.moods)
    scored += moods.tag_events(data, scored, canon, _advancement_name)
    scored.sort(key=lambda e: e["t"])

    # join events close together into moments, none longer than MAX_MS
    groups: list[list[dict]] = []
    for ev in scored:
        if groups and ev["t"] - groups[-1][-1]["t"] < GAP_MS and ev["t"] - groups[-1][0]["t"] < MAX_MS:
            groups[-1].append(ev)
        else:
            groups.append([ev])

    sessions = _Spans([(_ms(s.start), _ms(s.end) if s.end else (_ms(s.start) + 1), canon(s.player))
                       for s in data.sessions if s.start])
    if data.sessions:                                  # a session still open at the end of the logs: to the end
        last = max((_ms(e.time) for e in data.events), default=0)
        sessions = _Spans([(a, b if b > a + 1 else max(b, last), n) for a, b, n in sessions.items])
    replays = _Spans([(_ms(r.start), _ms(r.end or r.start), r) for r in data.replays
                      if r.format in ("flashback", "replaymod") and not r.unfinished and r.start is not None
                      and not r.raw_meta.get("duration_note") and not any(c in r.path for c in APP_COPIES)])

    out = []
    for g in groups:
        chat = sum(e["points"] for e in g if e["kind"] == "chat")
        seen: dict[tuple, int] = {}                    # repeats add less and less: 1, 1/2, 1/4, ...
        base = min(w["chat_max"], chat)
        for e in g:
            if e["kind"] == "chat":
                continue
            k = (e["player"], e["kind"])
            base += e["points"] * w["repeat"] ** seen.get(k, 0)
            seen[k] = seen.get(k, 0) + 1
        if base <= 0:
            continue
        start, end = g[0]["t"] - PAD_BEFORE_MS, g[-1]["t"] + PAD_AFTER_MS
        players = sorted({e["player"] for e in g if e["player"]} | {e["killer"] for e in g if e.get("killer")})
        online = sorted(set(sessions.overlapping(start, end)))
        extra = len(set(online) - set(players))
        together = 1 + w["together"] * min(w["together_max"], extra)
        recs = replays.overlapping(start, end)
        views = {r.recorded_player or r.path for r in recs}
        cover = 1 + w["per_view"] * min(w["views_max"], max(0, len(views) - 1))
        score = base * together * cover
        kinds: dict[str, int] = {}
        for e in g:
            kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
        why = [f"{k.replace('_', ' ')} x{n}" for k, n in kinds.items()]
        tags = sorted({t for e in g for t in e.get("tags", [])})
        if tags:
            why.append(", ".join(t.replace("_", " ") for t in tags))
        if extra:
            why.append(f"{extra} more player{'s' if extra > 1 else ''} online (x{together:g})")
        why.append(f"{len(recs)} recording{'s' if len(recs) != 1 else ''}"
                   + (f" from {len(views)} points of view (x{cover:g})" if cover > 1 else ""))
        out.append({"id": hashlib.sha1(f"{g[0]['t']}|{g[0]['kind']}|{g[0]['player']}".encode()).hexdigest()[:12],
                    "start": start, "end": end, "score": round(score, 1), "title": _title(g), "kinds": kinds,
                    "players": players, "events": [{k: v for k, v in e.items() if k not in ("killer", "_adv", "chat_mood", "label")} for e in g],
                    "mood": moods.group_mood(g), "tags": tags,
                    "online": online, "recordings": [{"path": r.path, "player": r.recorded_player,
                                                      "mc": r.mc_version, "format": r.format} for r in recs],
                    "mc": _version(recs), "why": why})
    if tracks or builds:
        out += _work_moments(data, tracks or {}, w, sessions, replays, canon, builds)
    if tracks:
        out += _gathering_moments(tracks, w, sessions, replays, canon, existing=out)
    if incidents:
        out += _damage_moments(incidents, w, sessions, replays, canon)
    out += moods.stat_moments(data, canon)              # records, firsts, binges between backups
    if tracks:
        _annotate_proximity(out, tracks, canon, radius=48.0)
    out.sort(key=lambda x: -x["score"])
    return out


def _annotate_proximity(out: list[dict], tracks: dict, canon, *, radius: float = 48.0) -> None:
    """Annotate every moment with ``nearby_players`` (physically within *radius* blocks in same dim)
    and ``closest_dist`` (meters), distinguishing real proximity from merely being online."""
    import math
    norm_tracks = {canon(n): p for n, p in (tracks or {}).items() if p}
    if len(norm_tracks) < 2:
        return
    # Pre-sort timestamps per player for O(log N) slicing
    t_index = {pl: [int(pt[0]) for pt in pts] for pl, pts in norm_tracks.items()}
    r2 = radius * radius

    for m0 in out:
        if m0.get("kinds", {}).get("gathering") and m0.get("players"):
            m0.setdefault("nearby_players", list(m0["players"]))
            m0.setdefault("closest_dist", 16.0)
            continue
        st, en = int(m0.get("start") or 0), int(m0.get("end") or 0)
        if en <= st:
            continue
        # Bucket samples by 10s + dimension inside [st, en]
        buckets: dict[tuple[int, str], dict[str, tuple[float, float, float]]] = {}
        for pl, pts in norm_tracks.items():
            ts = t_index[pl]
            lo = bisect.bisect_left(ts, st)
            hi = bisect.bisect_right(ts, en)
            for pt in pts[lo:hi]:
                if len(pt) < 5:
                    continue
                b = (int(pt[0]) // 10_000, str(pt[4]))
                buckets.setdefault(b, {})[pl] = (float(pt[1]), float(pt[2]), float(pt[3]))
        near_set: set[str] = set()
        best_d2 = float("inf")
        for _bk, people in buckets.items():
            if len(people) < 2:
                continue
            pnames = list(people.keys())
            for i in range(len(pnames)):
                ax, ay, az = people[pnames[i]]
                for j in range(i + 1, len(pnames)):
                    bx, by, bz = people[pnames[j]]
                    d2 = (ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2
                    if d2 < best_d2:
                        best_d2 = d2
                    if d2 <= r2:
                        near_set.add(pnames[i])
                        near_set.add(pnames[j])
        if near_set:
            m0["nearby_players"] = sorted(near_set)
            m0["closest_dist"] = round(math.sqrt(best_d2), 1)
        elif best_d2 < float("inf"):
            m0["nearby_players"] = []
            m0["closest_dist"] = round(math.sqrt(best_d2), 1)


def scan_moment_proximity(data: m.ServerData, moment: dict, *, radius: float = 48.0) -> dict:
    """Fast on-demand 3D proximity check directly from *moment*'s Flashback ``.zip`` / ReplayMod ``.mcpr`` files.

    Combines all POV recordings covering *moment* by wall-clock timestamp so even separate single-POV
    ``.mcpr`` files can be compared in real 3D block coordinates!
    """
    import math
    import os
    from . import areatimelapse as atl

    st_ms = int(moment.get("start") or 0)
    en_ms = int(moment.get("end") or st_ms + 30_000)
    recs_meta = list(moment.get("recordings") or [])
    if not recs_meta:
        return {"nearby_players": [], "closest_dist": None, "pairs": [], "players_found": [], "elsewhere": list(moment.get("online") or []), "recs_scanned": 0}

    # Resolve ReplayInfo objects from data.replays
    by_path = {os.path.normcase(r.path.replace("\\", "/")): r for r in (data.replays or [])}
    timeline_pos: dict[int, dict[str, tuple[float, float, float]]] = {}  # epoch_sec -> {player: (x,y,z)}
    players_found: set[str] = set()
    scanned = 0

    def _resolve_disk_path(r_obj) -> str | None:
        from . import cli
        try:
            p = cli._replay_file(data, r_obj)
            if p and os.path.isfile(p):
                return p
        except Exception:
            pass
        raw = getattr(r_obj, "path", "") or ""
        if os.path.isfile(raw):
            return raw
        return None

    win_lo_s = (st_ms // 1000) - 15
    win_hi_s = (en_ms // 1000) + 15

    for rm in recs_meta[:6]:
        rp = str(rm.get("path") or "")
        r_obj = by_path.get(os.path.normcase(rp.replace("\\", "/")))
        if r_obj is None or r_obj.start is None:
            continue
        disk_p = _resolve_disk_path(r_obj)
        if not disk_p:
            continue
        r_start_s = int(_ms(r_obj.start) // 1000)
        try:
            if r_obj.format == "flashback" and disk_p.lower().endswith(".zip"):
                res = atl._sample_flashback_positions(disk_p, sample_every_ticks=20)
            elif r_obj.format == "replaymod" and disk_p.lower().endswith(".mcpr"):
                res = atl._sample_mcpr_positions(disk_p, sample_every_ticks=20)
            else:
                continue
        except Exception:
            continue
        scanned += 1
        pov_name = str(r_obj.recorded_player or rm.get("player") or "").strip()
        for rel_s, pts in (res.get("samples") or {}).items():
            abs_s = r_start_s + int(rel_s)
            if abs_s < win_lo_s or abs_s > win_hi_s:
                continue
            bucket = timeline_pos.setdefault(abs_s, {})
            for nm, x, y, z in pts:
                clean_nm = pov_name if (nm == "LocalPlayer" and pov_name) else str(nm)
                if not clean_nm or clean_nm.startswith("Player_"):
                    continue
                players_found.add(clean_nm)
                bucket[clean_nm] = (float(x), float(y), float(z))

    r2 = radius * radius
    pair_best: dict[tuple[str, str], tuple[float, int]] = {}  # (a, b) -> (min_dist, abs_sec)
    near_set: set[str] = set()
    overall_best = float("inf")

    for abs_s, people in sorted(timeline_pos.items()):
        pnames = sorted(people.keys())
        for i in range(len(pnames)):
            ax, ay, az = people[pnames[i]]
            for j in range(i + 1, len(pnames)):
                bx, by, bz = people[pnames[j]]
                d = math.sqrt((ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2)
                if d < overall_best:
                    overall_best = d
                key = (pnames[i], pnames[j])
                if key not in pair_best or d < pair_best[key][0]:
                    pair_best[key] = (d, abs_s)
                if d * d <= r2:
                    near_set.add(pnames[i])
                    near_set.add(pnames[j])

    pairs_out = [
        (a, b, round(d, 1), max(0, s - (st_ms // 1000)))
        for (a, b), (d, s) in sorted(pair_best.items(), key=lambda kv: kv[1][0])
    ]
    online_all = list(moment.get("online") or [])
    elsewhere = [p for p in online_all if p not in near_set]
    closest_val = round(overall_best, 1) if overall_best < float("inf") else None

    moment["nearby_players"] = sorted(near_set)
    moment["closest_dist"] = closest_val
    moment["proximity_pairs"] = pairs_out[:6]
    moment["proximity_checked"] = True
    return {
        "nearby_players": sorted(near_set),
        "closest_dist": closest_val,
        "pairs": pairs_out[:6],
        "players_found": sorted(players_found),
        "elsewhere": elsewhere,
        "recs_scanned": scanned,
    }


def _gathering_moments(tracks: dict, w: dict, sessions: "_Spans", replays: "_Spans", canon,
                       existing: list[dict] | None = None) -> list[dict]:
    """Moments where 3+ players physically met up (even with no chat or log events)."""
    import math
    from . import activity
    norm_tracks = {canon(n): p for n, p in tracks.items()}
    gatherings = activity.find_gatherings(norm_tracks)
    out = []
    for g in gatherings:
        start = g["start"] - PAD_BEFORE_MS
        end = g["end"] + PAD_AFTER_MS
        # Skip if already inside an overlapping high-scoring death/event moment
        if existing and any(m0["start"] <= g["end"] and m0["end"] >= g["start"] and m0.get("score", 0) >= 8.0
                            and "death" in (m0.get("kinds") or {}) for m0 in existing):
            continue
        players = g["players"]
        online = sorted(set(sessions.overlapping(start, end)) | set(players))
        recs = replays.overlapping(start, end)
        views = {r.recorded_player or r.path for r in recs}
        cover = 1 + w["per_view"] * min(w["views_max"], max(0, len(views) - 1))
        dur_min = max(0.3, g["duration_s"] / 60.0)
        score = w["gathering"] * max(1, g["peak_players"] - 1) * math.log2(1.0 + dur_min) * cover
        dur_lbl = f"{round(dur_min)} min" if dur_min >= 1.5 else f"{int(round(g['duration_s']))} s"
        who = ", ".join(players[:3]) + (f" (+{len(players) - 3})" if len(players) > 3 else "")
        title = f"Gathering: {who} at {round(g['centre'][0])}, {round(g['centre'][2])} ({dur_lbl})"
        why = [f"{g['peak_players']} players within 32 blocks for {dur_lbl}",
               f"{len(recs)} recording{'s' if len(recs) != 1 else ''}"
               + (f" from {len(views)} points of view (x{cover:g})" if cover > 1 else "")]
        out.append({
            "id": hashlib.sha1(f"gather|{g['dim']}|{g['start'] // 60_000}|{','.join(players[:3])}".encode()).hexdigest()[:12],
            "start": start, "end": end, "score": round(score, 1),
            "title": title, "kinds": {"gathering": 1}, "players": players, "events": [],
            "mood": "celebration", "tags": ["gathering"], "online": online,
            "recordings": [{"path": r.path, "player": r.recorded_player, "mc": r.mc_version, "format": r.format} for r in recs],
            "mc": _version(recs), "why": why,
            "area": g["area"], "dim": g["dim"], "y": g["centre"][1],
        })
    return out


class TriageStore:
    """Fast per-world triage decisions for moments (``keep`` / ``skip`` / ``maybe`` + optional tag).

    Stored as JSON right next to highlights (``<highlights-dir>/<world>.triage.json``) so triaging
    hundreds of detected moments persists across runs.
    """

    STATUSES = ("keep", "skip", "maybe")

    def __init__(self, path: str):
        self.path = path
        self._items: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        import json, os
        if not os.path.isfile(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                self._items = {str(k): v for k, v in raw.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        import json, os
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path + ".part", "w", encoding="utf-8") as fh:
            json.dump(self._items, fh, indent=2, sort_keys=True)
        os.replace(self.path + ".part", self.path)

    def all(self) -> dict[str, dict]:
        return dict(self._items)

    def set(self, moment_id: str, status: str | None, tag: str = "") -> dict[str, dict]:
        mid = str(moment_id).strip()
        if not mid:
            raise ValueError("moment_id is required")
        if not status:
            self._items.pop(mid, None)
        else:
            if status not in self.STATUSES:
                raise ValueError(f"status must be one of {self.STATUSES}")
            self._items[mid] = {"status": status, "tag": str(tag or "").strip()[:40]}
        self._save()
        return self.all()


def _work_moments(data: m.ServerData, tracks: dict, w: dict, sessions: "_Spans", replays: "_Spans", canon,
                  builds: list | None = None) -> list[dict]:
    """Building / map art / exploring stretches as moments; players working together in one area (or
    travelling at the same time) are one moment."""
    import math
    from . import activity
    stretches = activity.find_stretches({canon(n): p for n, p in tracks.items()}) if tracks else []
    if builds is not None:                                 # exact builders from the Ledger log
        stretches = [s for s in stretches if s["kind"] not in ("building", "map_art")]             + [{**b, "player": canon(b["player"])} for b in builds]
        stretches.sort(key=lambda s: s["start"])
    groups: list[list[dict]] = []
    for s in stretches:                                   # sorted by start
        family = "build" if s["kind"] in ("building", "map_art") else "travel"
        for g in groups:
            h = g[0]
            hf = "build" if h["kind"] in ("building", "map_art") else "travel"
            near = math.hypot(h["centre"][0] - s["centre"][0], h["centre"][2] - s["centre"][2]) < (96 if family == "build" else 512)
            if hf == family and h["dim"] == s["dim"] and s["start"] <= max(x["end"] for x in g) and near:
                g.append(s)
                break
        else:
            groups.append([s])
    out = []
    for g in groups:
        start, end = min(s["start"] for s in g), max(s["end"] for s in g)
        players = sorted({s["player"] for s in g})
        lead = max(g, key=lambda s: s["minutes"])
        kind = "map_art" if any(s["kind"] == "map_art" for s in g) else lead["kind"]
        hours = (end - start) / 3_600_000
        active_h = max(s["active_minutes"] for s in g) / 60    # time really working (AFK doesn't count)
        online = sorted(set(sessions.overlapping(start, end)))
        extra = 0                                         # over hours everyone is online at some point: count the workers
        together = 1 + w["together"] * min(w["together_max"], len(players) - 1)
        recs = replays.overlapping(start, end)
        views = {r.recorded_player or r.path for r in replays.overlapping(*lead["clip"])}   # who films the best part
        cover = 1 + w["per_view"] * min(w["views_max"], max(0, len(views) - 1))
        score = w["work"] * math.log2(1 + active_h) * together * cover
        area = [min(s["area"][0] for s in g), min(s["area"][1] for s in g), max(s["area"][2] for s in g),
                max(s["area"][3] for s in g)]
        length = f"{int(hours)} h {round((hours % 1) * 60)} min" if hours >= 1 else f"{round(hours * 60)} min"
        where = f"at {round(lead['centre'][0])}, {round(lead['centre'][2])}" if kind in ("building", "map_art") \
            else f"{sum(s['km'] for s in g):.1f} km"
        stats = _stats_note(data, players, start)
        placed = sum(s.get("placed") or 0 for s in g)
        if placed:                                       # from the Ledger log: exactly what was placed
            tops: dict[str, int] = {}
            for s in g:
                for b, n in s.get("top") or []:
                    tops[b] = tops.get(b, 0) + n
            main = ", ".join(b.replace("_", " ") for b, _n in sorted(tops.items(), key=lambda kv: -kv[1])[:2])
            stats = f"placed {placed:,} blocks (mostly {main})" + (f"; {stats}" if stats else "")
        why = [f"{WORK_LABEL[kind]} for {length}", f"{round(active_h * 60)} min of it active",
               f"{len(players)} player{'s' if len(players) > 1 else ''}"]
        if stats:
            why.append(stats)
        if extra:
            why.append(f"{extra} more online")
        why.append(f"{len(recs)} recording{'s' if len(recs) != 1 else ''}"
                   + (f" from {len(views)} points of view (x{cover:g})" if cover > 1 else ""))
        out.append({"id": hashlib.sha1(f"work|{lead['kind']}|{lead['player']}|{lead['start'] // 600_000}".encode()).hexdigest()[:12],
                    "start": start, "end": end, "score": round(score, 1),
                    "title": f"{', '.join(players[:3])}{' and others' if len(players) > 3 else ''}: "
                             f"{WORK_LABEL[kind]} {where} ({length})",
                    "kinds": {kind: len(g)}, "players": players, "events": [], "online": online,
                    "recordings": [{"path": r.path, "player": r.recorded_player, "mc": r.mc_version, "format": r.format} for r in recs],
                    "mc": _version(recs), "why": why,
                    "mode": kind, "area": area, "dim": lead["dim"], "y": lead["centre"][1], "clip": lead["clip"]})
    return out


def _damage_moments(incidents: list, w: dict, sessions: "_Spans", replays: "_Spans", canon) -> list[dict]:
    """Builds damaged (from the Ledger log): a creeper's crater, a fire, lava, or another player taking blocks."""
    import math
    out = []
    for i in incidents:
        owners = [canon(o) for o in i["owners"]]
        whose = " and ".join(owners[:2]) + (" and others" if len(owners) > 2 else "")
        what = ", ".join(b.replace("_", " ") for b, _n in i["top"][:2])
        if i["kind"] == "explosion":
            title = f"{i['cause'][0].upper() + i['cause'][1:]} blew up {i['blocks']} of {whose}'s blocks"
            mood, tag = "sad", "explosion"
        elif i["kind"] == "fire":
            title = f"Fire burned {i['blocks']} of {whose}'s blocks"
            mood, tag = "sad", "fire"
        elif i["kind"] == "fluid":
            title = f"Lava or water took {i['blocks']} of {whose}'s blocks"
            mood, tag = "sad", "accident"
        else:
            title = f"{canon(i['cause'])} took down {i['blocks']} of {whose}'s blocks"
            mood, tag = None, "others' blocks"
        title += f" at {round(i['centre'][0])}, {round(i['centre'][2])}"
        start, end = i["start"] - PAD_BEFORE_MS, max(i["end"], i["start"] + 5_000) + 30_000
        players = sorted(set(owners) | ({canon(i["cause"])} if i["kind"] == "player" else set())
                         | ({canon(i["near"])} if i.get("near") else set()))
        recs = replays.overlapping(start, end)
        why = [f"{i['blocks']} placed blocks lost ({what})", "from the server's Ledger log"]
        if i.get("near"):
            why.insert(1, f"{i['cause']} {'chasing' if i['cause'] == 'a creeper' else 'by'} {canon(i['near'])}")
        out.append({"id": hashlib.sha1(f"damage|{i['kind']}|{i['cause']}|{i['start']}".encode()).hexdigest()[:12],
                    "start": start, "end": end, "score": round(w["damage"] * math.log2(1 + i["blocks"]), 1),
                    "title": title, "kinds": {"damage": 1}, "players": players, "events": [],
                    "online": sorted(set(sessions.overlapping(start, end))),
                    "recordings": [{"path": r.path, "player": r.recorded_player, "mc": r.mc_version, "format": r.format} for r in recs],
                    "mc": _version(recs), "why": why, "tags": [tag], **({"mood": mood} if mood else {}),
                    "area": i["area"], "dim": i["dim"], "y": i["centre"][1]})
    return out


def _stats_note(data: m.ServerData, players: list[str], t_ms: int) -> str:
    """What the players' statistics say about the backup interval around *t_ms* (blocks placed, mined, flown)."""
    bits = []
    for name in players:
        hist = sorted((h for h in data.player_history.get(name, []) if hasattr(h.get("time"), "timestamp")),
                      key=lambda h: h["time"])
        after = next((i for i, h in enumerate(hist) if _ms(h["time"]) >= t_ms), None)
        if not after:                                    # no backup before and after it
            continue
        a, b = hist[after - 1], hist[after]
        used = (b.get("used") or 0) - (a.get("used") or 0)
        mined = (b.get("blocks_mined") or 0) - (a.get("blocks_mined") or 0)
        fly = ((b.get("fly_cm") or 0) - (a.get("fly_cm") or 0)) / 100_000
        top = ""
        before = a.get("used_by_item") or {}
        if b.get("used_by_item") and before:
            # only items listed in both backups (the lists keep each player's 12 most used)
            diff = {k: v - before[k] for k, v in b["used_by_item"].items() if k in before and not _tool(k)}
            if diff:
                k = max(diff, key=diff.get)
                if diff[k] > 0.3 * max(1, used):
                    top = f", mostly {k.split(':')[-1].replace('_', ' ')}"
        parts = []
        if used > 1000:
            parts.append(f"items used {used / 1000:.0f}k{top}")
        if mined > 1000:
            parts.append(f"mined {mined / 1000:.0f}k")
        if fly > 5:
            parts.append(f"flew {fly:.0f} km")
        if parts:
            bits.append(f"{name} between backups: " + ", ".join(parts))
    return "; ".join(bits)


_TOOLS = ("pickaxe", "_axe", "shovel", "_hoe", "sword", "bow", "trident", "shears", "flint_and_steel",
          "fishing_rod", "firework_rocket", "elytra", "spyglass", "brush", "mace", "ender_pearl")


def _tool(item: str) -> bool:
    """Tools and weapons also count as "used": they don't say what was built."""
    return any(t in item for t in _TOOLS)


def _version(recs) -> str | None:
    """The Minecraft version most of the recordings were made in."""
    counts: dict[str, int] = {}
    for r in recs:
        if r.mc_version:
            counts[r.mc_version] = counts.get(r.mc_version, 0) + 1
    return max(counts, key=counts.get) if counts else None


def _title(g: list[dict]) -> str:
    """A short title from the strongest event of a moment."""
    top = max((e for e in g if e["kind"] != "chat"), key=lambda e: e["points"], default=None)
    if top is not None and top.get("label"):
        return top["label"]
    if top is None:
        talkers = sorted({e["player"] for e in g if e["player"]})
        return f"Chat: {', '.join(talkers[:3])}{' and others' if len(talkers) > 3 else ''} ({len(g)} messages)"
    text = top["text"]
    if top["kind"] == "advancement":
        found = re.search(r"\[(.+?)\]", text)
        return f"{top['player']}: {found.group(1) if found else text}"
    if top["kind"] == "first_join":
        return f"{top['player']} joins for the first time"
    if top["kind"] == "marker":
        return f"Marker: {text or top['player'] or ''}".strip()
    return text or top["kind"]


def world_stores(data: m.ServerData):
    """Return ``(highlights_store, triage_store)`` shared with the History viewer for *data*'s world."""
    from . import highlights as hl
    world_name = data.world.get("level_name") or os.path.basename(os.path.abspath(data.root)) or "world"
    hl_path = hl.default_file(world_name)
    tri_path = os.path.splitext(hl_path)[0] + ".triage.json"
    return hl.Store(hl_path), TriageStore(tri_path)


def watch_moment_in_replaymod(data: m.ServerData, moment: dict, r: m.Replay, *,
                              launch: bool = True, say=print) -> dict:
    """Create a safe ReplayMod ``.mcpr`` copy with timeline markers around *moment* inside the
    matching ReplayMod instance's ``replay_recordings/`` folder, and optionally launch it in Prism Launcher."""
    from datetime import datetime
    from . import cli, flashback as fbm, highlights as hl

    start_ms = int(moment["start"])
    end_ms = int(moment.get("end") or start_ms)
    r0 = hl._ms(r.start)
    if r0 is None:
        raise ValueError("The covering ReplayMod recording has no start timestamp.")

    hl_store, _tri = world_stores(data)
    rm_dir = fbm.find_replaymod_dir(None, r.mc_version, exact=True)
    installed = bool(rm_dir)
    if not rm_dir:
        rm_dir = os.path.join(
            os.path.dirname(os.path.abspath(hl_store.path)),
            f"ReplayMod for Minecraft {hl._safe(str(r.mc_version or 'unknown version'))}",
        )
    os.makedirs(rm_dir, exist_ok=True)

    dur_ms = int(r.duration_ms or 0)
    off_start = max(0, min(dur_ms, start_ms - r0)) if dur_ms else max(0, start_ms - r0)
    off_end = max(off_start + 2000, min(dur_ms, end_ms - r0)) if dur_ms else max(off_start + 2000, end_ms - r0)

    when = datetime.fromtimestamp(start_ms / 1000).strftime("%Y-%m-%d %H.%M")
    title = str(moment.get("title") or "Moment").strip()[:56]
    shown = f"{when} — {title}" + (f" ({r.recorded_player})" if r.recorded_player else "")

    dst = os.path.join(rm_dir, hl._safe(shown) + " (watch).mcpr")
    n = 2
    while os.path.exists(dst):
        dst = os.path.join(rm_dir, hl._safe(shown) + f" (watch {n}).mcpr")
        n += 1

    markers = [
        {"offset_ms": off_start, "name": f"▶ {title}"},
        {"offset_ms": off_end, "name": f"■ End: {title}"},
    ]
    for ev in (moment.get("events") or [])[:10]:
        try:
            ev_off = max(0, int(ev["t"]) - r0)
            if dur_ms:
                ev_off = min(dur_ms, ev_off)
            txt = str(ev.get("text") or ev.get("kind") or "Event").strip()[:80]
            markers.append({"offset_ms": ev_off, "name": txt})
        except (KeyError, TypeError, ValueError):
            continue

    src = cli._replay_file(data, r)
    say(f"Creating marked ReplayMod safe copy for '{title}' ({r.recorded_player or 'recording'}, MC {r.mc_version or '?'})…")
    # Leave display_name="" so write_replaymod_copy uses the 40x faster raw copy + append markers.json
    # (Replay Viewer already displays the safe copy's descriptive filename!)
    fbm.write_replaymod_copy(src, dst, markers, display_name="")

    inst_name = ""
    started = None
    if installed:
        pick = next((f for f in fbm.replaymod_folders() if os.path.abspath(f["path"]) == os.path.abspath(rm_dir)), None)
        if pick:
            inst_name = pick.get("name") or ""
            if launch:
                if pick.get("launcher") == "PrismLauncher":
                    try:
                        started = fbm.launch_instance(inst_name)
                    except (OSError, ValueError, RuntimeError) as exc:
                        started = f"couldn't start it ({exc})"
                else:
                    started = f"start {inst_name} ({pick.get('launcher') or 'Minecraft'}) and open Replay Viewer"

    sec = off_start // 1000
    offset_hms = f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"
    return {
        "format": "replaymod",
        "name": shown,
        "file": dst,
        "replaymod_dir": rm_dir,
        "flashback": rm_dir,
        "instance": inst_name,
        "installed": installed,
        "started": started,
        "minecraft": r.mc_version or "",
        "recorded_by": r.recorded_player or "",
        "offset_ms": off_start,
        "offset_hms": offset_hms,
    }


def watch_mcpr_in_flashback(data: m.ServerData, moment: dict, r: m.Replay, fb: str, *,
                            launch: bool = True, trim_mcpr: bool = True, say=print) -> dict:
    """Convert a ReplayMod ``.mcpr`` into a native Flashback safe copy inside *fb* (e.g. Flashback 1.21.5),
    pre-mark the moment's export window, sync ``mcsm-link`` events, and optionally launch Flashback."""
    from datetime import datetime
    from . import cli, fbpanel, flashback as fbm, highlights as hl, mcpr_to_flashback as m2f

    start_ms = int(moment["start"])
    end_ms = int(moment.get("end") or start_ms)
    r0 = hl._ms(r.start)
    if r0 is None:
        raise ValueError("The covering ReplayMod recording has no start timestamp.")

    dur_ms = int(r.duration_ms or 0)
    dur_sec = dur_ms / 1000.0 if dur_ms > 0 else 0.0
    off_start_ms = max(0, min(dur_ms, start_ms - r0)) if dur_ms else max(0, start_ms - r0)
    off_end_ms = max(off_start_ms + 2000, min(dur_ms, end_ms - r0)) if dur_ms else max(off_start_ms + 2000, end_ms - r0)
    t_start = max(0, round(off_start_ms / 50))
    t_end = max(t_start + 40, round(off_end_ms / 50))

    # Smart end-trim for long (>20 min) .mcpr recordings so huge 3h recordings open in a few seconds
    max_end_sec = None
    if trim_mcpr and dur_sec > 20 * 60:
        want_end = (off_end_ms / 1000.0) + 180.0  # 3 min breathing room past moment end
        if want_end < dur_sec - 180.0:
            max_end_sec = max(60.0, want_end)

    when = datetime.fromtimestamp(start_ms / 1000).strftime("%Y-%m-%d %H.%M")
    title = str(moment.get("title") or "Moment").strip()[:56]
    shown = f"{when} — {title}" + (f" ({r.recorded_player})" if r.recorded_player else "")

    os.makedirs(os.path.join(fb, "replays"), exist_ok=True)
    dst = os.path.join(fb, "replays", hl._safe(shown) + " (watch).zip")
    n = 2
    while os.path.exists(dst):
        dst = os.path.join(fb, "replays", hl._safe(shown) + f" (watch {n}).zip")
        n += 1

    marks = [
        fbm.FlashbackMarker(t_start, f"▶ {title}", hl.START_COLOUR),
        fbm.FlashbackMarker(t_end, f"■ End: {title}", hl.END_COLOUR),
    ]
    for ev in (moment.get("events") or [])[:10]:
        try:
            ev_t = max(0, round((int(ev["t"]) - r0) / 50))
            txt = str(ev.get("text") or ev.get("kind") or "Event").strip()[:80]
            marks.append(fbm.FlashbackMarker(ev_t, txt, 0x55AAFF))
        except (KeyError, TypeError, ValueError):
            continue

    src = cli._replay_file(data, r)
    trim_note = f", trimmed to 0:00-{int(max_end_sec // 60)}:{int(max_end_sec % 60):02d}" if max_end_sec else ""
    say(f"Converting ReplayMod .mcpr → Flashback {r.mc_version or '1.21.5'} for '{title}' ({r.recorded_player or 'recording'}{trim_note})…")
    res = m2f.convert_mcpr_to_flashback(
        src, dst,
        display_name=shown,
        markers=marks,
        max_end_sec=max_end_sec,
        source_player=r.recorded_player or "",
    )
    uid = res["uuid"]
    total_t = int(res["total_ticks"] or t_end)
    exp_a = max(0, min(total_t, t_start))
    exp_b = max(exp_a + 40, min(total_t, max(t_end, exp_a + 400)))
    fbm.install_editor_state(fb, uid, {
        "scenes": [{
            "name": title[:40] or "Moment",
            "keyframeTracks": [],
            "exportStartTicks": exp_a,
            "exportEndTicks": exp_b,
            "history": {"entries": [], "position": 0},
        }],
        "sceneIndex": 0,
    })
    fbm.register_copy(dst, uid, None, "watch", shown)
    try:
        fbpanel.write_all(data, [fb], say=lambda _m: None)
    except Exception:
        pass

    inst_name = ""
    started = None
    pick = next((f for f in fbm.flashback_folders() if os.path.abspath(f["path"]) == os.path.abspath(fb)), None)
    if pick:
        inst_name = pick.get("name") or ""
        if launch:
            try:
                open_res = fbpanel.open_in_flashback(fb, dst, instance_name=inst_name)
                started = open_res.get("message") or f"Starting {inst_name}"
            except (OSError, ValueError, RuntimeError) as exc:
                started = f"couldn't start it ({exc})"

    sec = off_start_ms // 1000
    offset_hms = f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"
    return {
        "format": "flashback",
        "converted_from_mcpr": True,
        "trimmed": bool(res.get("trimmed")),
        "trimmed_end_sec": res.get("trimmed_end_sec"),
        "uuid": uid,
        "name": shown,
        "file": dst,
        "flashback": fb,
        "instance": inst_name,
        "installed": bool(pick),
        "started": started,
        "minecraft": r.mc_version or "",
        "recorded_by": r.recorded_player or "",
        "offset_ms": off_start_ms,
        "offset_hms": offset_hms,
    }


def watch_moment_in_flashback(data: m.ServerData, moment: dict, *, player: str = "",
                              launch: bool = True, say=print,
                              prefer_flashback: bool = True, trim_mcpr: bool = True) -> dict:
    """Cut a fast trimmed safe copy around *moment* in the exact version-matched Flashback folder
    (automatically converting early-2025 ReplayMod ``.mcpr`` files into native Flashback 1.21.5
    safe copies when Flashback 1.21.5 is installed, or falling back to ReplayMod otherwise),
    auto-sync its MCSM events sidecar, and optionally launch that PrismLauncher Minecraft instance."""
    from datetime import datetime
    from . import cli, fbpanel, flashback as fbm, highlights as hl, mcpr_to_flashback as m2f

    start_ms = int(moment["start"])
    end_ms = int(moment.get("end") or start_ms)
    span = {"start": start_ms, "end": max(end_ms, start_ms)}
    reps = hl.covering(data, span, include_replaymod=False)
    if not reps:
        rm_reps = hl.covering(data, span, include_replaymod=True)
        if not rm_reps:
            raise ValueError("No finished Flashback or ReplayMod recording covers this moment.")
        want = (player or "").lower()
        r = next((x for x in rm_reps if want and (x.recorded_player or "").lower() == want), None)
        if r is None:
            featured = {p.lower() for p in (moment.get("players") or [])}
            r = next((x for x in rm_reps if (x.recorded_player or "").lower() in featured), None) or rm_reps[0]
        if prefer_flashback:
            fb_dir = fbm.find_flashback_dir(None, r.mc_version, exact=True)
            if fb_dir:
                try:
                    src = cli._replay_file(data, r)
                    ok, _why, _m = m2f.can_convert_mcpr(src)
                except Exception:
                    ok = False
                if ok:
                    return watch_mcpr_in_flashback(
                        data, moment, r, fb_dir, launch=launch, trim_mcpr=trim_mcpr, say=say
                    )
        return watch_moment_in_replaymod(data, moment, r, launch=launch, say=say)

    want = (player or "").lower()
    r = next((x for x in reps if want and (x.recorded_player or "").lower() == want), None)
    if r is None:
        # Prefer a recording made by one of the moment's featured players
        featured = {p.lower() for p in (moment.get("players") or [])}
        r = next((x for x in reps if (x.recorded_player or "").lower() in featured), None) or reps[0]

    hl_store, _tri = world_stores(data)
    fb, installed = fbm.export_target(
        r,
        lambda rec: fbm.find_flashback_dir(None, rec.mc_version, exact=True),
        None,
        os.path.dirname(os.path.abspath(hl_store.path)),
    )
    r0 = hl._ms(r.start)
    if r0 is None:
        raise ValueError("The covering recording has no start timestamp.")
    total = int(r.raw_meta.get("total_ticks") or 0) or int(r.duration_ms / 50)
    t_start = max(0, min(total, round((start_ms - r0) / 50)))
    t_end = max(t_start + 40, min(total, round((end_ms - r0) / 50)))
    when = datetime.fromtimestamp(start_ms / 1000).strftime("%Y-%m-%d %H.%M")
    title = str(moment.get("title") or "Moment").strip()[:56]
    shown = f"{when} — {title}" + (f" ({r.recorded_player})" if r.recorded_player else "")

    os.makedirs(os.path.join(fb, "replays"), exist_ok=True)
    dst = os.path.join(fb, "replays", hl._safe(shown) + " (watch).zip")
    n = 2
    while os.path.exists(dst):
        dst = os.path.join(fb, "replays", hl._safe(shown) + f" (watch {n}).zip")
        n += 1

    src = cli._replay_file(data, r)
    # Trim to 30s before .. 45s after (capped at 6 min window) so copying is near-instant!
    span_end = min(t_end, t_start + 20 * 240)
    trim = (max(0, t_start - 600), min(total, span_end + 900))
    say(f"Creating trimmed safe copy for '{title}' ({r.recorded_player or 'recording'}, MC {r.mc_version or '?'})…")
    marks = [
        fbm.FlashbackMarker(t_start, f"▶ {title}", hl.START_COLOUR),
        fbm.FlashbackMarker(min(span_end, trim[1]), f"■ End: {title}", hl.END_COLOUR),
    ]
    meta = fbm.write_replay_copy(src, dst, marks, " (watch)", trim=trim, display_name=shown)
    off = meta.get("_trim_offset") or 0
    a = max(0, t_start - off)
    b = max(a + 60, min(meta.get("total_ticks") or (a + 1200), span_end - off))
    fbm.install_editor_state(fb, meta["uuid"], {
        "scenes": [{
            "name": title[:40] or "Moment",
            "keyframeTracks": [],
            "exportStartTicks": a,
            "exportEndTicks": b,
            "history": {"entries": [], "position": 0},
        }],
        "sceneIndex": 0,
    })
    try:
        fbpanel.write_all(data, [fb], say=lambda _m: None)
    except Exception:
        pass

    inst_name = ""
    started = None
    if installed:
        pick = next((f for f in fbm.flashback_folders() if os.path.abspath(f["path"]) == os.path.abspath(fb)), None)
        if pick:
            inst_name = pick.get("name") or ""
            if launch:
                try:
                    res = fbpanel.open_in_flashback(fb, dst, instance_name=inst_name)
                    started = res.get("message") or f"Starting {inst_name}"
                except (OSError, ValueError, RuntimeError) as exc:
                    started = f"couldn't start it ({exc})"

    return {
        "format": "flashback",
        "uuid": meta["uuid"],
        "name": shown,
        "file": dst,
        "flashback": fb,
        "instance": inst_name,
        "installed": installed,
        "started": started,
        "minecraft": r.mc_version or "",
        "recorded_by": r.recorded_player or "",
    }
