"""Talk to the companion mod ``mcsm-link`` inside a running Minecraft with Flashback.

The mod (``companion/`` in this repository; built into the app as ``assets/mod/mcsm-link-*.jar``)
listens on 127.0.0.1 and writes its port and a secret token to ``<instance>/minecraft/config/
mcsm-link.json``. The app reads that file, so only programs on this computer that can read your
Minecraft folder can drive the game. The mod moves the replay camera and time on request and sends
back the real picture the game draws (see ``McsmLink.java``).
"""

from __future__ import annotations

import glob
import http.client
import json
import os
import shutil

LINK_FILE = "mcsm-link.json"
MOD_PREFIX = "mcsm-link-"


def instances() -> list[dict]:
    """Minecraft instances that have Flashback: ``{name, mc, minecraft (folder), mods, link_file}``."""
    from .flashback import flashback_folders
    out = []
    for f in flashback_folders():
        mc_dir = os.path.dirname(f["path"])
        out.append({"name": f.get("name") or mc_dir, "mc": f.get("mc"), "minecraft": mc_dir,
                    "mods": os.path.join(mc_dir, "mods"),
                    "link_file": os.path.join(mc_dir, "config", LINK_FILE)})
    return out


class Link:
    """One running game with the mod."""

    def __init__(self, port: int, token: str, instance: dict | None = None):
        self.port, self.token, self.instance = int(port), str(token), instance or {}

    def request(self, method: str, path: str, body: dict | None = None, timeout: float = 12.0) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            data = json.dumps(body).encode() if body is not None else None
            conn.request(method, path, body=data, headers={"X-MCSM-Token": self.token,
                                                           "Host": f"127.0.0.1:{self.port}",
                                                           "Content-Type": "application/json"})
            r = conn.getresponse()
            return r.status, r.read()
        finally:
            conn.close()

    def json(self, method: str, path: str, body: dict | None = None, timeout: float = 12.0) -> dict:
        code, data = self.request(method, path, body, timeout)
        try:
            out = json.loads(data.decode("utf-8") or "{}")
        except ValueError:
            out = {"error": data.decode("utf-8", "replace")[:200]}
        if code != 200 and "error" not in out:
            out["error"] = f"HTTP {code}"
        return out

    def status(self, timeout: float = 2.0) -> dict:
        return self.json("GET", "/status", timeout=timeout)

    def camera(self, timeout: float = 2.0) -> dict:
        """Read the live camera pose ``{ok, x, y, z, yaw, pitch, replay, tick}`` (mcsm-link 0.8.51+)."""
        return self.json("GET", "/camera", timeout=timeout)

    def view(self, tick: int | None, pos=None, yaw=None, pitch=None, fov=None, roll=None) -> dict:
        body: dict = {"tick": tick}
        if pos is not None:
            body.update({"x": pos[0], "y": pos[1], "z": pos[2], "yaw": yaw or 0.0, "pitch": pitch or 0.0})
        if fov is not None:
            body["fov"] = fov
        if roll is not None:
            body["roll"] = roll
        return self.json("POST", "/view", body)

    def stream_url(self, width: int = 960, fps: int = 30) -> str:
        """A one-time link to the live picture (MJPEG) the page can show directly; the long-lived
        token never leaves the app."""
        t = self.json("POST", "/ticket", {})
        if not t.get("ticket"):
            raise RuntimeError(t.get("error") or "no ticket (is the link mod 0.2 or newer?)")
        return f"http://127.0.0.1:{self.port}/stream?k={t['ticket']}&w={int(width)}&fps={int(fps)}"

    def clock(self) -> dict:
        return self.json("GET", "/clock", timeout=3.0)

    def path(self, points: list[float]) -> dict:
        """The editor's camera path: flat ``[tick, x, y, z, yaw, pitch, fov, ...]`` (feet height)."""
        return self.json("POST", "/path", {"p": points})

    def play(self, tick: int) -> dict:
        return self.json("POST", "/play", {"tick": tick})

    def pause(self) -> dict:
        return self.json("POST", "/pause", {})

    def open_replay(self, replay_path: str, tick: int | None = None) -> dict:
        """Ask the running game to open *replay_path* directly in Flashback (optionally jumping to *tick*)."""
        body: dict = {"path": os.path.abspath(replay_path)}
        if tick is not None and int(tick) >= 0:
            body["tick"] = int(tick)
        return self.json("POST", "/open-replay", body, timeout=8.0)

    def export_replay(self, payload: dict) -> dict:
        """Ask the running game (mcsm-link 0.8.9+) to export one or more replays directly in Flashback."""
        return self.json("POST", "/export-replay", payload, timeout=10.0)

    def frame(self, width: int = 960) -> bytes:
        code, data = self.request("GET", f"/frame?width={int(width)}")
        if code != 200:
            raise RuntimeError(data.decode("utf-8", "replace")[:300])
        return data


def find_link_for_instance(flashback_or_mc_dir: str, timeout: float = 0.5) -> Link | None:
    """Return a live :class:`Link` only if *that specific* Minecraft instance is currently running."""
    base = os.path.abspath(flashback_or_mc_dir)
    if os.path.basename(base).lower() == "flashback":
        mc_dir = os.path.dirname(base)
    else:
        mc_dir = base
    link_file = os.path.join(mc_dir, "config", LINK_FILE)
    try:
        with open(link_file, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return None
    inst = next((i for i in instances() if os.path.abspath(i["minecraft"]) == os.path.abspath(mc_dir)),
                {"name": os.path.basename(os.path.dirname(mc_dir)), "minecraft": mc_dir, "link_file": link_file})
    link = Link(cfg.get("port", 0), cfg.get("token", ""), inst)
    try:
        link.status(timeout=timeout)
        return link
    except OSError:
        return None


def find_link(timeout: float = 0.6) -> tuple[Link | None, str]:
    """The running game with the mod, or ``(None, why not)``."""
    insts = instances()
    if not insts:
        return None, "no Minecraft instance with Flashback was found"
    seen = False
    for inst in insts:
        try:
            with open(inst["link_file"], encoding="utf-8") as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            continue
        seen = True
        link = Link(cfg.get("port", 0), cfg.get("token", ""), inst)
        try:
            link.status(timeout=timeout)
            return link, ""
        except OSError:
            continue
    if not seen:
        return None, ("the companion mod isn't installed yet (Videos tab: 'Install the Flashback link…'), or "
                      "Minecraft hasn't been started with it")
    return None, "Minecraft with Flashback isn't running: start it and open the replay"


def _jar_mod_version(jar_path: str) -> tuple[int, ...]:
    """Numeric mod version tuple from ``mcsm-link-0.8.10+mc1.21.10.jar`` -> ``(0, 8, 10)``."""
    import re
    base = os.path.basename(jar_path)
    m = re.match(re.escape(MOD_PREFIX) + r"(\d+(?:\.\d+)*)", base)
    if not m:
        return (0,)
    return tuple(int(x) for x in m.group(1).split("."))


def bundled_mods() -> list[str]:
    """All companion mod jars bundled with this copy of the app, sorted by numeric version ascending."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "mod")
    jars = glob.glob(os.path.join(here, MOD_PREFIX + "*.jar"))
    return sorted(jars, key=lambda p: (_jar_mod_version(p), _mc_tuple(_jar_mc_tag(p)) or (0,), os.path.basename(p)))


def _jar_mc_tag(jar_path: str) -> str | None:
    """Extract the ``+mc<ver>`` suffix from a jar filename, or ``None`` for legacy 26.1+ jars."""
    import re
    base = os.path.basename(jar_path)
    m = re.search(r"\+mc(\d+(?:\.\d+)*)(?=\.jar$)", base)
    return m.group(1) if m else None


def _mc_tuple(mc: str | None) -> tuple[int, ...] | None:
    import re
    m = re.match(r"(\d+(?:\.\d+)*)", (mc or "").strip())
    if not m:
        return None
    return tuple(int(x) for x in m.group(1).split("."))


def bundled_mod(mc: str | None = None) -> str | None:
    """The bundled mod jar matching Minecraft version *mc* (or the newest 26.1+ jar when *mc* is None)."""
    jars = bundled_mods()
    if not jars:
        return None
    if not mc:
        modern = [j for j in jars if (_jar_mc_tag(j) or "26.1").startswith("26.")]
        return modern[-1] if modern else jars[-1]
    want = _mc_tuple(mc)
    if not want:
        return jars[-1]
    # 1) Exact version match (e.g. 1.21.11 -> +mc1.21.11.jar)
    exact = [j for j in jars if _mc_tuple(_jar_mc_tag(j)) == want]
    if exact:
        return exact[-1]
    # 2) Minecraft 26.1+ shares one unobfuscated jar (+mc26.1 or unsuffixed)
    if want >= MIN_MC:
        modern = [j for j in jars if (_mc_tuple(_jar_mc_tag(j)) or MIN_MC) >= MIN_MC]
        if modern:
            return modern[-1]
    # 3) Exact major.minor match if a generic jar exists (e.g. +mc1.21)
    if len(want) >= 2:
        mm = [j for j in jars if _mc_tuple(_jar_mc_tag(j)) == want[:2]]
        if mm:
            return mm[-1]
    return None


MIN_MC = (26, 1)                         # unobfuscated 26.1+ jars support any 26.1+ release
SUPPORTED_LEGACY_MC = {"1.21.5", "1.21.10", "1.21.11"}


def supports(mc: str | None) -> bool | None:
    """Whether a compatible companion mod jar is available for Minecraft *mc* (None: version unknown)."""
    want = _mc_tuple(mc)
    if not want:
        return None
    if bundled_mods():
        return bundled_mod(mc) is not None
    return want >= MIN_MC or (mc or "").strip() in SUPPORTED_LEGACY_MC


def installed_version(mods_dir: str) -> str | None:
    """The version of the mod already in *mods_dir* (from its file name), if any."""
    jars = sorted(
        glob.glob(os.path.join(mods_dir, MOD_PREFIX + "*.jar")),
        key=lambda p: (_jar_mod_version(p), os.path.basename(p)),
    )
    if not jars:
        return None
    return os.path.basename(jars[-1])[len(MOD_PREFIX):-4] or "?"


def install_mod(mods_dir: str, jar: str | None = None, mc: str | None = None) -> str:
    """Copy the mod into a Minecraft instance's ``mods`` folder (replacing an older copy of it only)."""
    jar = jar or bundled_mod(mc)
    if not jar or not os.path.isfile(jar):
        raise ValueError(f"no companion mod build is bundled for Minecraft {mc or 'this version'}")
    os.makedirs(mods_dir, exist_ok=True)
    for old in glob.glob(os.path.join(mods_dir, MOD_PREFIX + "*.jar")):
        if os.path.basename(old) != os.path.basename(jar):
            os.remove(old)
    dst = os.path.join(mods_dir, os.path.basename(jar))
    shutil.copyfile(jar, dst + ".part")
    os.replace(dst + ".part", dst)
    return dst
