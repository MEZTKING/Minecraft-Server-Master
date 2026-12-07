"""Writing cache files safely while the history server answers requests on several threads (Windows can't replace a
file another request is reading, and two requests writing one shared part file spoil it)."""
from __future__ import annotations

import os
import threading


def write_new(file: str, data: bytes | str) -> bool:
    """Write *file* whole: a part file of this thread's own, then put in place. False when it couldn't be put in
    place (another request's copy, the same content, is being read just now); the part file is removed then."""
    part = f"{file}.{threading.get_ident()}.part"
    try:
        os.makedirs(os.path.dirname(file) or ".", exist_ok=True)
        with open(part, "wb") as fh:
            fh.write(data.encode("utf-8") if isinstance(data, str) else data)
        os.replace(part, file)
        return True
    except OSError:
        try:
            os.remove(part)
        except OSError:
            pass
        return False
