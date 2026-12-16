"""Fast, ZIP64-safe archive helpers preferring 7-Zip (``7z.exe``) over Windows' built-in zip.

When 7-Zip is installed (e.g. ``C:\\Program Files\\7-Zip\\7z.exe`` or ``7z`` on ``PATH``),
heavy archive updates, extractions, and creations run through native multi-threaded 7-Zip
so multi-gigabyte 3+ hour ``.mcpr`` / Flashback ``.zip`` / server ``.tgz`` files never hit
4 GiB ZIP32 limits or single-threaded Python re-compression bottlenecks. When 7-Zip is not
installed, every helper falls back cleanly to Python's ``zipfile`` with ``allowZip64=True``
and ``force_zip64=True``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import zipfile

_WIN_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def find_7z() -> str | None:
    """Return the path to ``7z`` / ``7z.exe`` if installed on this machine, else None."""
    env = os.environ.get("MCSM_7Z")
    if env and os.path.isfile(env):
        return env
    on_path = shutil.which("7z") or shutil.which("7za")
    if on_path:
        return on_path
    if os.name == "nt":
        cands = [
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "7-Zip", "7z.exe"),
        ]
        for c in cands:
            if c and os.path.isfile(c):
                return c
    return None


def update_zip_copy(src_zip: str, dst_zip: str, updates: dict[str, bytes]) -> str:
    """Safely copy *src_zip* to *dst_zip* and add/replace entries in *updates* (``{rel_name: bytes}``).

    Never modifies *src_zip*. Uses 7-Zip (``7z a -tzip``) when installed so multi-gigabyte
    entries like ``recording.tmcpr`` or ``c0.flashback`` are copied untouched without
    decompressing/recompressing, with automatic ZIP64 support.
    """
    if not os.path.isfile(src_zip):
        raise FileNotFoundError(f"Archive not found: {src_zip}")
    os.makedirs(os.path.dirname(os.path.abspath(dst_zip)), exist_ok=True)
    part = dst_zip + ".part"
    seven = find_7z()

    try:
        if not updates:
            shutil.copy2(src_zip, part)
            os.replace(part, dst_zip)
            return "copy"

        norm_updates = {k.replace("\\", "/").lstrip("/"): v for k, v in updates.items()}

        if seven:
            # Try native 7-Zip in-place update on a raw copy (super fast & ZIP64-native on standard zips).
            # Note: 7-Zip returns rc=2 "Not implemented" when updating Java ZipOutputStream archives
            # that use streaming Data Descriptors (e.g. 4+ GB ServerReplay .mcpr); fall through cleanly!
            shutil.copy2(src_zip, part)
            stage = tempfile.mkdtemp(prefix="mcsm-7z-")
            try:
                rel_paths = []
                for rel, raw in norm_updates.items():
                    full = os.path.join(stage, rel.replace("/", os.sep))
                    os.makedirs(os.path.dirname(full), exist_ok=True)
                    with open(full, "wb") as fh:
                        fh.write(raw)
                    rel_paths.append(rel)
                cmd = [seven, "a", "-tzip", "-y", os.path.abspath(part), *rel_paths]
                res = subprocess.run(
                    cmd, cwd=stage, capture_output=True, text=True,
                    creationflags=_WIN_CREATE_NO_WINDOW,
                )
                if res.returncode == 0:
                    os.replace(part, dst_zip)
                    return "7zip"
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            try:
                if os.path.exists(part):
                    os.remove(part)
            except OSError:
                pass

        # ZIP64 fallback (fast raw-copy + central-directory append when adding brand-new entries like
        # markers.json, or streaming force_zip64=True rewrite when replacing existing entries)
        with zipfile.ZipFile(src_zip, "r") as zin:
            names = set(zin.namelist())
            can_fast_append = not (names & set(norm_updates.keys()))
            if can_fast_append:
                shutil.copy2(src_zip, part)
                with zipfile.ZipFile(part, "a", allowZip64=True) as zout:
                    for rel, raw in norm_updates.items():
                        zout.writestr(rel, raw, compress_type=zipfile.ZIP_DEFLATED)
            else:
                with zipfile.ZipFile(part, "w", allowZip64=True, compresslevel=1) as zout:
                    for info in zin.infolist():
                        if info.filename in norm_updates:
                            continue
                        out_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                        out_info.compress_type = info.compress_type
                        out_info.external_attr = info.external_attr
                        with zin.open(info, "r") as rfh, zout.open(out_info, "w", force_zip64=True) as wfh:
                            shutil.copyfileobj(rfh, wfh, 1024 * 1024)
                    for rel, raw in norm_updates.items():
                        zout.writestr(rel, raw, compress_type=zipfile.ZIP_DEFLATED)
        os.replace(part, dst_zip)
        return "python-zip64"
    except Exception:
        try:
            if os.path.exists(part):
                os.remove(part)
        except OSError:
            pass
        raise


def extract_archive(archive_path: str, dest_dir: str) -> str:
    """Extract *archive_path* (``.zip``, ``.mcpr``, ``.7z``, ``.tar``, ``.tgz``, ``.tar.gz``) into
    *dest_dir* using 7-Zip when installed, falling back to Python's ``zipfile``/``tarfile``."""
    os.makedirs(dest_dir, exist_ok=True)
    seven = find_7z()
    if seven:
        cmd = [seven, "x", "-y", f"-o{os.path.abspath(dest_dir)}", os.path.abspath(archive_path)]
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=_WIN_CREATE_NO_WINDOW)
        if res.returncode == 0:
            # 7-Zip extracts .tgz/.tar.gz in two stages (.tar inside); unpack the inner .tar if so!
            low = archive_path.lower()
            if low.endswith((".tgz", ".tar.gz")):
                entries = os.listdir(dest_dir)
                if len(entries) == 1 and entries[0].lower().endswith(".tar"):
                    inner_tar = os.path.join(dest_dir, entries[0])
                    res2 = subprocess.run(
                        [seven, "x", "-y", f"-o{os.path.abspath(dest_dir)}", inner_tar],
                        capture_output=True, text=True, creationflags=_WIN_CREATE_NO_WINDOW,
                    )
                    if res2.returncode == 0:
                        try:
                            os.remove(inner_tar)
                        except OSError:
                            pass
            return "7zip"

    if archive_path.lower().endswith((".zip", ".mcpr")):
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(dest_dir)
        return "python-zip"
    import tarfile
    with tarfile.open(archive_path, "r:*") as tf:
        tf.extractall(dest_dir)
    return "python-tar"


def create_zip(src_dir: str, dst_zip: str) -> str:
    """Zip all contents of *src_dir* into *dst_zip* using 7-Zip when available, else Python ZIP64."""
    os.makedirs(os.path.dirname(os.path.abspath(dst_zip)), exist_ok=True)
    part = dst_zip + ".part"
    seven = find_7z()
    try:
        if seven:
            cmd = [seven, "a", "-tzip", "-mx=1", "-y", os.path.abspath(part), "*"]
            res = subprocess.run(
                cmd, cwd=os.path.abspath(src_dir), capture_output=True, text=True,
                creationflags=_WIN_CREATE_NO_WINDOW,
            )
            if res.returncode != 0:
                raise RuntimeError(f"7-Zip create failed ({res.returncode}): {(res.stderr or res.stdout)[:300]}")
            os.replace(part, dst_zip)
            return "7zip"

        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True, compresslevel=1) as zout:
            for root, _dirs, files in os.walk(src_dir):
                for fn in files:
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, src_dir).replace(os.sep, "/")
                    zout.write(full, rel)
        os.replace(part, dst_zip)
        return "python-zip64"
    except Exception:
        try:
            if os.path.exists(part):
                os.remove(part)
        except OSError:
            pass
        raise
