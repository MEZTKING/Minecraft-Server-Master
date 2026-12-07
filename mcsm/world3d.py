"""The real world in 3D from a backup: for the timelapse view (around a build) and the video editor's map
(along an edit's camera path).

Terrain (the same surface tiles as the history viewer) and, close by, real blocks with the game's own
textures (:mod:`mcsm.blockmesh`). The timelapse view uses the library backup saved at or right after the
build ended (so the finished build shows). Files are cached in ``%LOCALAPPDATA%/mcsm/build-view/``.
"""

from __future__ import annotations

import array
import hashlib
import json
import os
import sys
import threading

from . import blockmesh as bm, terrain

MAX_TILES = 25
BLOCK_MARGIN = 40.0          # real blocks this far around the build's area


# Pieces of real blocks built in worker processes (the history viewer: several at once, each on its own core; in
# threads they'd take turns, Python running one at a time). Each process opens the client jar once.
_POOL = None
_POOL_LOCK = threading.Lock()
_LOOKS: dict = {}
POOL_ERRORS: list = []                                  # why a piece was built here instead (the last few)


def _build_pool():
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            from concurrent.futures import ProcessPoolExecutor
            _POOL = ProcessPoolExecutor(max_workers=max(1, min(4, (os.cpu_count() or 2) - 1)))
        return _POOL


def _build_job(jar, root, world, dim, only, overrides, patches, slab):
    look = _LOOKS.get(jar)
    if look is None:
        look = _LOOKS[jar] = bm.Look(jar)
    return bm.build(root, world, [], look, dimension=dim, only=only, overrides=overrides, patches=patches, slab=slab)


def cache_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "mcsm", "build-view")


_SIDES = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0)}
_CW = {"north": "east", "east": "south", "south": "west", "west": "north"}
_CCW = {v: k for k, v in _CW.items()}


def stair_boxes(state: str) -> list | None:
    """A stairs block's outline as boxes ``[x0, y0, z0, x1, y1, z1]`` from its state (facing, half, shape); None for
    other blocks. The step is on the facing side; an outer corner keeps only the quarter where facing meets its
    left (ccw) or right (cw) side; an inner corner adds the quarter on the back half at that side."""
    name, _, props = (state or "").partition("[")
    if not name.endswith("_stairs"):
        return None
    p = dict(kv.split("=", 1) for kv in props.rstrip("]").split(",") if "=" in kv)
    facing, top, shape = p.get("facing", "north"), p.get("half") == "top", p.get("shape", "straight")
    slab = [0, 0.5, 0, 1, 1, 1] if top else [0, 0, 0, 1, 0.5, 1]
    y0, y1 = (0, 0.5) if top else (0.5, 1)

    def part(*sides):                                    # the part of the upper layer on these sides
        x0, x1, z0, z1 = 0, 1, 0, 1
        for sd in sides:
            dx, dz = _SIDES[sd]
            if dx < 0: x1 = 0.5
            if dx > 0: x0 = 0.5
            if dz < 0: z1 = 0.5
            if dz > 0: z0 = 0.5
        return [x0, y0, z0, x1, y1, z1]
    back = _CW[_CW[facing]]
    if shape == "outer_left":
        steps = [part(facing, _CCW[facing])]
    elif shape == "outer_right":
        steps = [part(facing, _CW[facing])]
    elif shape == "inner_left":
        steps = [part(facing), part(back, _CCW[facing])]
    elif shape == "inner_right":
        steps = [part(facing), part(back, _CW[facing])]
    else:
        steps = [part(facing)]
    return [slab] + steps



_TILE_LOCKS: dict = {}
_TILE_LOCKS_LOCK = threading.Lock()

class BuildWorld:
    """*area* ``[x0, z0, x1, z1]`` (a build) is where tiles and blocks are taken by default; the editor gives
    points along its camera path instead (:meth:`tiles`/:meth:`blocks` with *points*)."""

    def __init__(self, root: str, world: str, area: list[float] | None = None, mc: str | None = None,
                 label: str = "", cache: str | None = None):
        self.root, self.world, self.mc, self.label = root, world, mc, label
        self.area = [float(v) for v in area] if area else None
        self.cache = cache or cache_dir()
        self.key = hashlib.sha1(f"{os.path.abspath(root)}|{self.area}".encode()).hexdigest()[:16]
        self.jar: str | None = None
        self._regions: dict[tuple[int, int], str] | None = None
        self._look = None
        self._blocks: dict | None = None
        self.processes = False                          # build pieces in worker processes (the history viewer)

    def regions(self) -> dict[tuple[int, int], str]:
        if self._regions is None:
            have = {}
            for p in terrain.region_files(self.root, self.world, "minecraft:overworld"):
                try:
                    _r, rx, rz, _e = os.path.basename(p).split(".")
                    have[(int(rx), int(rz))] = p
                except ValueError:
                    continue
            self._regions = have
        return self._regions

    def tiles(self, points: list[tuple[float, float]] | None = None, max_tiles: int = MAX_TILES) -> dict:
        """The regions of the build or under *points* (every 2 blocks) and around them (every 4)."""
        if points is not None:
            near = {(int(x) >> 9, int(z) >> 9) for x, z in points}
        else:
            x0, z0, x1, z1 = self.area
            near = {(rx, rz) for rx in range(int(x0) >> 9, (int(x1) >> 9) + 1) for rz in range(int(z0) >> 9, (int(z1) >> 9) + 1)}
        around = {(rx + dx, rz + dz) for rx, rz in near for dx in (-1, 0, 1) for dz in (-1, 0, 1)}
        have = self.regions()
        keys = sorted(near) + sorted(around - near)
        out = [{"rx": rx, "rz": rz, "step": 2 if (rx, rz) in near else 4} for rx, rz in keys if (rx, rz) in have]
        return {"tiles": out[:max_tiles], "backup": self.label or os.path.basename(self.root)}

    def tile_file(self, rx: int, rz: int, step: int) -> str | None:
        p = self.regions().get((rx, rz))
        if not p or step not in (1, 2, 4, 8, 16):
            return None
        key = hashlib.sha1(f"{os.path.abspath(self.root)}|{rx}|{rz}|{step}".encode()).hexdigest()[:20]
        out = os.path.join(self.cache, "tiles", key + ".bin")
        if os.path.exists(out):
            return out
        t = terrain.read_region_cached(p, step, terrain.default_cache_dir())
        if t is None:
            return None
        heights = array.array("h", t.heights)
        if sys.byteorder != "little":
            heights.byteswap()
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out + ".part", "wb") as fh:
            fh.write(heights.tobytes() + bytes(t.colours))
        os.replace(out + ".part", out)
        return out

    def look(self):
        if self._look is None:
            self.jar = bm.find_client_jar(self.mc)
            self._look = bm.Look(self.jar)
        return self._look

    def blocks(self, url_prefix: str, points: list[tuple[float, float]] | None = None,
               radius: float = BLOCK_MARGIN) -> dict:
        """Real blocks over the build (or within *radius* of *points*), written to a file the page fetches
        (``<url_prefix>`` + the file's name, see :meth:`blocks_file`)."""
        if self._blocks is not None:
            return self._blocks
        look = self.look()
        if not look.zf:
            return {"faces": 0, "message": "no Minecraft client jar found on this PC (for the block textures)"}
        if points is None:
            x0, z0, x1, z1 = self.area
            pts = [(x, z) for x in _steps(x0, x1, 16) for z in _steps(z0, z1, 16)]
        else:
            pts = list(points)
            self.key = hashlib.sha1(f"{os.path.abspath(self.root)}|{pts[:1]}|{pts[-1:]}|{len(pts)}|{radius}".encode()).hexdigest()[:16]
        r = bm.build(self.root, self.world, pts, look, radius=radius)
        os.makedirs(self.cache, exist_ok=True)
        with open(self.blocks_file() + ".part", "wb") as fh:
            fh.write(r["faces"])
        os.replace(self.blocks_file() + ".part", self.blocks_file())
        self._blocks = {"faces": len(r["faces"]) // bm.RECORD.size, "origin": r["origin"],
                        "url": url_prefix + os.path.basename(self.blocks_file()),
                        "infos": bm.client_infos(r["infos"]),
                        "textures": r["textures"], "tints": {}, "sizes": bm.texture_sizes(look, r["textures"]),
                        "jar": os.path.basename(self.jar or "")}
        return self._blocks

    TILE = 128                                       # blocks per side of a block tile (the history viewer's pieces)
    TILE_VERSION = 1

    def _tile_key(self, tx: int, tz: int, dim: str) -> str:
        return hashlib.sha1(f"{self.TILE_VERSION}|{bm.VERSION}|{os.path.abspath(self.root)}|{self.world}|{dim}|{tx}|{tz}|"
                            f"{self.TILE}|{self.mc}".encode()).hexdigest()[:20]

    def tile_ready(self, tx: int, tz: int, dim: str) -> bool:
        """Whether that piece of real blocks has been built already (kept on disk)."""
        return os.path.isfile(os.path.join(self.cache, "tiles-blocks", self._tile_key(tx, tz, dim) + ".json"))

    def block_tile(self, tx: int, tz: int, dim: str, url_prefix: str) -> dict:
        """Real blocks of one 128 x 128 piece of the world (tile *tx*, *tz*), for the history viewer: built once
        and kept on disk (``blocktile-<key>.bin`` + ``.json``). ``faces`` 0: nothing there (not explored)."""
        return self._tile(tx, tz, dim, url_prefix, self._tile_key(tx, tz, dim), "tiles-blocks", None)

    MOMENT_KEEP = 400                                    # moment tiles kept on disk (the oldest go first)

    def moment_tile(self, tx: int, tz: int, dim: str, url_prefix: str, overrides: dict, sig: str,
                    patches: dict | None = None) -> dict:
        """Real blocks of one piece with *overrides* (chunks as recordings saw them at a moment, see
        :mod:`mcsm.moment`) in place of the backup's; *sig* identifies that state. Kept in a bounded cache."""
        key = hashlib.sha1(f"{self._tile_key(tx, tz, dim)}|moment|{sig}".encode()).hexdigest()[:20]
        info = self._tile(tx, tz, dim, url_prefix, key, "tiles-moment", overrides, patches=patches)
        folder = os.path.join(self.cache, "tiles-moment")
        try:
            files = sorted((e for e in os.scandir(folder) if e.name.endswith(".json")), key=lambda e: e.stat().st_mtime)
            for e in files[:max(0, len(files) - self.MOMENT_KEEP)]:
                for ext in (".json", ".bin"):
                    try:
                        os.remove(e.path[:-5] + ext)
                    except OSError:
                        pass
        except OSError:
            pass
        return info

    CAVE_BAND = 32                                       # cave pieces: bands of heights this tall (with 16 above/below)

    def cave_tile(self, tx: int, tz: int, dim: str, band: int, url_prefix: str) -> dict:
        """The caves of one piece, in heights band * 32 - 16 to band * 32 + 48: every face looking into open space
        the sky can't reach (shown when the camera is underground; the normal piece has the rest)."""
        key = hashlib.sha1(f"{self._tile_key(tx, tz, dim)}|caves|{band}".encode()).hexdigest()[:20]
        y0 = band * self.CAVE_BAND - 16
        return self._tile(tx, tz, dim, url_prefix, key, "tiles-caves", None, slab=(y0, y0 + self.CAVE_BAND + 32))

    def moment_chunk(self, cx: int, cz: int, dim: str, url_prefix: str, overrides: dict, sig: str,
                     patches: dict | None = None) -> dict:
        """One chunk's real blocks with *overrides* (as at a moment): live block changes during playback."""
        key = hashlib.sha1(f"{self._tile_key(cx, cz, dim)}|chunk|{sig}".encode()).hexdigest()[:20]
        return self._tile(cx, cz, dim, url_prefix, key, "tiles-moment", overrides, only={(cx, cz)}, patches=patches)

    def _tile(self, tx: int, tz: int, dim: str, url_prefix: str, key: str, folder: str, overrides,
              only: set | None = None, patches: dict | None = None, slab: tuple | None = None) -> dict:
        """(One build of a piece at a time: two at once could leave its blocks and its looks from different builds.)"""
        with _TILE_LOCKS_LOCK:
            lk = _TILE_LOCKS.setdefault((folder, key), threading.Lock())
        with lk:
            return self._tile_built(tx, tz, dim, url_prefix, key, folder, overrides, only, patches, slab)

    def _tile_built(self, tx: int, tz: int, dim: str, url_prefix: str, key: str, folder: str, overrides,
                    only: set | None = None, patches: dict | None = None, slab: tuple | None = None) -> dict:
        import json
        n = self.TILE // 16
        base = os.path.join(self.cache, folder, key)
        try:
            with open(base + ".json", encoding="utf-8") as fh:
                info = json.load(fh)
            if not info["faces"] or os.path.isfile(base + ".bin"):
                try:                                   # (used now: the newest, not the first trimmed)
                    os.utime(base + ".json")
                    if info["faces"]:
                        os.utime(base + ".bin")
                except OSError:
                    pass
                return {**info, "url": url_prefix + key + ".bin"}
        except (OSError, ValueError, KeyError):
            pass
        look = self.look()
        if not look.zf:
            return {"faces": 0, "message": "no Minecraft client jar found on this PC (for the block textures)"}
        if only is None:
            only = {(tx * n + i, tz * n + j) for i in range(n) for j in range(n)}
        r = None
        if self.processes:
            try:
                r = _build_pool().submit(_build_job, self.jar, self.root, self.world, dim, only, overrides, patches,
                                         slab).result()
            except Exception as exc:                    # noqa: BLE001 (a broken pool, something not picklable...)
                POOL_ERRORS[:] = (POOL_ERRORS + [repr(exc)[:300]])[-5:]
                r = None                                # built here instead
        if r is None:
            r = bm.build(self.root, self.world, [], look, dimension=dim, only=only, overrides=overrides,
                         patches=patches, slab=slab)
        os.makedirs(os.path.dirname(base), exist_ok=True)
        if r["faces"]:
            with open(base + ".bin.part", "wb") as fh:
                fh.write(r["faces"])
            os.replace(base + ".bin.part", base + ".bin")
        info = {"faces": len(r["faces"]) // bm.RECORD.size, "origin": r["origin"],
                "tile": [tx, tz, self.TILE if len(only) > 1 else 16],
                "infos": bm.client_infos(r["infos"]), "fx": r.get("fx", []), "fxk": r.get("fxk", []),
                "textures": r["textures"], "tints": {}, "sizes": bm.texture_sizes(look, r["textures"]),
                "jar": os.path.basename(self.jar or ""), "mc": self.mc,
                "exact_jar": bool(self.jar and self.mc and self.mc in os.path.basename(self.jar))}
        with open(base + ".json.part", "w", encoding="utf-8") as fh:
            json.dump(info, fh, separators=(",", ":"))
        os.replace(base + ".json.part", base + ".json")
        return {**info, "url": url_prefix + key + ".bin"}

    def _chunk(self, dim: str, cx: int, cz: int):
        """One chunk of the backup, read straight from its region file (the last 96 kept), or None."""
        cache = self.__dict__.setdefault("_light_chunks", {})
        key = (dim, cx, cz)
        if key in cache:
            c = cache.pop(key, None)                    # (most recent last)
            cache[key] = c
            return c
        regions = self.__dict__.setdefault("_light_regions", {})
        if dim not in regions:
            regions[dim] = {os.path.basename(p): p for p in terrain.region_files(self.root, self.world, dim)}
        path = regions[dim].get(f"r.{cx >> 5}.{cz >> 5}.mca")
        c = None
        if path:
            try:
                with open(path, "rb") as fh:
                    head = fh.read(4096)
                    i = ((cz & 31) * 32 + (cx & 31)) * 4
                    off = int.from_bytes(head[i:i + 3], "big") if len(head) >= i + 4 else 0
                    if off:
                        fh.seek(off * 4096)
                        n = int.from_bytes(fh.read(4), "big")
                        comp, raw = fh.read(1)[0], fh.read(max(0, n - 1))
                        import gzip
                        import zlib
                        raw = zlib.decompress(raw) if comp == 2 else gzip.decompress(raw) if comp == 1 else raw if comp == 3 else None
                        c = bm.Chunk(raw) if raw else None
            except (OSError, ValueError, IndexError, EOFError):
                c = None
        cache[key] = c
        while len(cache) > 96:
            try:
                cache.pop(next(iter(cache)), None)
            except (StopIteration, RuntimeError):
                break
        return c

    def block_box(self, x: int, y: int, z: int, dim: str = "minecraft:overworld") -> list | None:
        """The box round a block's model ``[x0, y0, z0, x1, y1, z1]`` (block units; a slab half, a carpet thin), for
        the outline of the block looked at; None for air or nothing there."""
        c = self._chunk(dim, x >> 4, z >> 4)
        st = c.state(x & 15, y, z & 15) if c else None
        if not st or st.split("[")[0].replace("minecraft:", "") in ("air", "cave_air", "void_air", "water", "lava"):
            return None
        look = self.look()
        i = look.info(st if st.startswith("minecraft:") else "minecraft:" + st)
        qs = [q for q in (look.infos[i]["quads"] if i is not None else []) if q]
        if not qs:
            return [0, 0, 0, 1, 1, 1]
        xs = [q[3 + 3 * k] for q in qs for k in range(4)]
        ys = [q[4 + 3 * k] for q in qs for k in range(4)]
        zs = [q[5 + 3 * k] for q in qs for k in range(4)]
        return [round(max(0, min(xs)), 4), round(max(0, min(ys)), 4), round(max(0, min(zs)), 4),
                round(min(1, max(xs)), 4), round(min(1.5, max(ys)), 4), round(min(1, max(zs)), 4)]

    def block_boxes(self, x: int, y: int, z: int, dim: str = "minecraft:overworld") -> list | None:
        """The boxes making up a block's outline shape: stairs as their slab and step (StairBlock's shapes: a straight
        step, an outer corner's quarter, an inner corner's half and quarter); others their one model box."""
        box = self.block_box(x, y, z, dim)
        if box is None:
            return None
        c = self._chunk(dim, x >> 4, z >> 4)
        st = c.state(x & 15, y, z & 15) if c else ""
        return stair_boxes(st) or [box]

    def lights_at(self, points: list, dim: str = "minecraft:overworld") -> list:
        """``[[sky, block], ...]`` light at each ``(x, y, z)`` of the backup (None where it has no chunk): what a mob
        or player standing there is lit by (EntityRenderer.getPackedLightCoords)."""
        out = []
        for x, y, z in points[:256]:
            c = self._chunk(dim, x >> 4, z >> 4)
            try:
                out.append(list(c.light(x & 15, y, z & 15)) if c else None)
            except (IndexError, ValueError, TypeError):
                out.append(None)
        return out

    def block_at(self, x: int, y: int, z: int, dim: str = "minecraft:overworld") -> dict:
        """What the backup has at one block (for the viewer's dev mode): state, light, biome, the column's top."""
        rx, rz, cx, cz = x >> 9, z >> 9, (x >> 4) & 31, (z >> 4) & 31
        for p in terrain.region_files(self.root, self.world, dim):
            if os.path.basename(p) != f"r.{rx}.{rz}.mca":
                continue
            for lx, lz, raw in terrain.iter_raw_chunks(p):
                if (lx, lz) == (cx, cz):
                    c = bm.Chunk(raw)
                    sky, blk = c.light(x & 15, y, z & 15)
                    return {"x": x, "y": y, "z": z, "state": c.state(x & 15, y, z & 15) or "minecraft:air",
                            "sky_light": sky, "block_light": blk, "biome": c.biome(x & 15, y, z & 15),
                            "top": c.tops[(z & 15) * 16 + (x & 15)], "backup": self.label or os.path.basename(self.root)}
        return {"x": x, "y": y, "z": z, "state": None, "message": "not in this backup (never explored)"}

    def block_tile_file(self, key: str) -> str | None:
        if not all(c in "0123456789abcdef" for c in key) or len(key) != 20:
            return None
        for folder in ("tiles-blocks", "tiles-moment", "tiles-caves"):
            p = os.path.join(self.cache, folder, key + ".bin")
            if os.path.isfile(p):
                return p
        return None

    def blocks_file(self) -> str:
        return os.path.join(self.cache, f"blocks-{self.key}.bin")

    def texture_meta(self, name: str) -> dict:
        """A texture's ``.png.mcmeta`` (an animated one: ``{"animation": {frametime, frames, interpolate}}``), or {}."""
        if not name or ".." in name or not all(c.isalnum() or c in "_/-." for c in name):
            return {}
        look = self.look()
        try:
            return json.loads(look.zf.read(f"assets/minecraft/textures/{name}.png.mcmeta")) if look.zf else {}
        except (KeyError, ValueError):
            return {}

    def texture(self, name: str) -> str | None:
        if not name or ".." in name or not all(c.isalnum() or c in "_/-." for c in name):
            return None
        data = self.look().texture_png(name)
        if data is None:
            return None
        out = os.path.join(self.cache, "textures", os.path.splitext(os.path.basename(self.jar or "jar"))[0],
                           *name.split("/")) + ".png"
        if not os.path.exists(out):
            # (several pieces ask for the same picture at once: each writes its own part file, the last one wins)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            part = f"{out}.{os.getpid()}.{threading.get_ident()}.part"
            with open(part, "wb") as fh:
                fh.write(data)
            try:
                os.replace(part, out)
            except OSError:                             # (Windows: another writer has it open right now)
                if not os.path.exists(out):
                    raise
                os.remove(part)
        return out


def _steps(a: float, b: float, step: float) -> list[float]:
    out, v = [], a
    while v < b:
        out.append(v)
        v += step
    out.append(b)
    return out
