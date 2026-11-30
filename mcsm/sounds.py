"""The game's sounds for the history viewer: the launcher's asset index (``minecraft/sounds.json`` and the ``.ogg``
files it names), and which sound group a block uses (its SoundType: steps, breaking, placing).

The game sets each block's SoundType in code, not in data; :func:`block_group` matches a block to the sound groups
``sounds.json`` has (``block.<group>.step``): its own name first (deepslate, tuff, mud bricks...), then its family
(planks and logs: wood; ores and bricks: stone; dirt and gravel: gravel; grass and plants: grass...).
"""
from __future__ import annotations

import glob
import json
import os
import threading

_lock = threading.Lock()
_cache: dict = {}


def asset_dirs() -> list[str]:
    """The launchers' asset folders on this PC (Prism, MultiMC, the official launcher)."""
    app = os.environ.get("APPDATA") or os.path.expanduser("~")
    return [d for d in (os.path.join(app, "PrismLauncher", "assets"), os.path.join(app, "MultiMC", "assets"),
                        os.path.join(app, ".minecraft", "assets")) if os.path.isdir(os.path.join(d, "indexes"))]


def _index() -> tuple[str, dict] | None:
    """(assets folder, objects) of the newest asset index that has ``minecraft/sounds.json``."""
    if "index" in _cache:
        return _cache["index"]
    best = None
    for base in asset_dirs():
        for f in glob.glob(os.path.join(base, "indexes", "*.json")):
            try:
                objs = json.load(open(f, encoding="utf-8")).get("objects") or {}
            except (OSError, ValueError):
                continue
            h = (objs.get("minecraft/sounds.json") or {}).get("hash")
            if h and os.path.isfile(os.path.join(base, "objects", h[:2], h)):
                if best is None or os.path.getmtime(f) > best[0]:
                    best = (os.path.getmtime(f), base, objs)
    _cache["index"] = (best[1], best[2]) if best else None
    return _cache["index"]


def table() -> dict:
    """``{event: [[file, weight, volume, pitch], ...]}`` from sounds.json (a sound that names another event: that
    event's sounds), the file a path under ``sounds/`` without ``.ogg``; {} when no assets are found."""
    with _lock:
        if "table" in _cache:
            return _cache["table"]
        idx = _index()
        out: dict = {}
        if idx:
            base, objs = idx
            h = objs["minecraft/sounds.json"]["hash"]
            try:
                raw = json.load(open(os.path.join(base, "objects", h[:2], h), encoding="utf-8"))
            except (OSError, ValueError):
                raw = {}

            def entries(ev, depth=0):
                got = []
                for snd in (raw.get(ev) or {}).get("sounds") or []:
                    d = snd if isinstance(snd, dict) else {"name": snd}
                    name = str(d.get("name", "")).replace("minecraft:", "")
                    if d.get("type") == "event":
                        if depth < 4:
                            got += entries(name, depth + 1)
                        continue
                    got.append([name, int(d.get("weight", 1)), float(d.get("volume", 1)), float(d.get("pitch", 1))])
                return got
            for ev in raw:
                e = entries(ev)
                if e:
                    out[ev] = e
        _cache["table"] = out
        return out


def sound_file(name: str) -> str | None:
    """The ``.ogg`` of a sound file name (``block/stone/break1``) in the launcher's objects, or None."""
    if not name or ".." in name or not all(c.isalnum() or c in "_/-." for c in name):
        return None
    idx = _index()
    if not idx:
        return None
    base, objs = idx
    h = (objs.get(f"minecraft/sounds/{name}.ogg") or {}).get("hash")
    p = os.path.join(base, "objects", h[:2], h) if h else None
    return p if p and os.path.isfile(p) else None


_FAMILIES = [  # (name has any of these, group); first match wins
    (("cherry_",), "cherry_wood"), (("bamboo_planks", "bamboo_mosaic", "bamboo_block"), "bamboo_wood"),
    (("crimson_", "warped_"), "nether_wood"), (("oak_", "spruce_", "birch_", "jungle_", "acacia_", "mangrove_",
     "_planks", "_log", "_wood", "_fence", "_door", "_trapdoor", "_sign",
     "bookshelf", "crafting_table", "chest", "barrel", "lectern", "composter", "note_block", "jukebox", "beehive",
     "loom", "cartography_table", "fletching_table", "smithing_table"), "wood"),
    (("deepslate_bricks", "deepslate_tiles"), "deepslate_bricks"), (("deepslate",), "deepslate"),
    (("nether_brick",), "nether_bricks"), (("netherrack", "_nylium"), "netherrack"),
    (("wool", "carpet"), "wool"), (("glass",), "glass"), (("snow",), "snow"), (("sand",), "sand"),
    (("gravel", "dirt", "farmland", "clay", "path", "podzol", "mycelium"), "gravel"),
    (("grass", "leaves", "fern", "flower", "tulip", "poppy", "dandelion", "sapling", "vine", "bush", "kelp",
      "seagrass", "_crop", "wheat", "carrots", "potatoes", "beetroots", "hay"), "grass"),
    (("iron_", "gold_block", "diamond_block", "emerald_block", "netherite_block", "anvil", "cauldron", "hopper",
      "rail", "bell", "lantern", "chain"), "metal"),
    (("copper",), "copper"), (("ladder",), "ladder"), (("scaffolding",), "scaffolding"),
]


def block_group(block: str, groups: set) -> str:
    """The sound group a block uses (``stone`` when nothing nearer is known)."""
    n = block.replace("minecraft:", "").split("[")[0]
    if n in groups:
        return n
    for keys, g in _FAMILIES:
        if any(k in n for k in keys) and g in groups:
            return g
    for suffix in ("_stairs", "_slab", "_wall", "_block", "s"):     # stairs and slabs sound like their block
        b = n[: -len(suffix)] if n.endswith(suffix) else None
        if b and b in groups:
            return b
    return "stone"


def groups() -> set:
    """Every sound group with a step sound in sounds.json (``block.<group>.step``)."""
    return {k[len("block."):-len(".step")] for k in table() if k.startswith("block.") and k.endswith(".step")}
