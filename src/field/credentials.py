"""Private per-installation OpenRouter key. Never store it in room history."""

import os
from pathlib import Path
import stat
import tempfile
from . import config


def _path():
    return config.state / "openrouter.key"


def _validate(key):
    if (
        not key
        or len(key) > 512
        or not key.isascii()
        or not key.isprintable()
        or " " in key
    ):
        raise ValueError("Invalid key format. Use /key and paste just the key.")
    return key


def save(key):
    key = _validate(key.strip())
    target = _path()
    with tempfile.NamedTemporaryFile(dir=target.parent, mode="w", delete=False) as tmp:
        path = Path(tmp.name)
        try:
            os.fchmod(tmp.fileno(), 0o600)
            tmp.write(key + "\n")
            tmp.flush()
            os.fsync(tmp.fileno())
            path.replace(target)
        finally:
            path.unlink(missing_ok=True)


def clear():
    _path().unlink(missing_ok=True)


def saved():
    try:
        fd = os.open(_path(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > 513:
            raise RuntimeError("Unsafe OpenRouter key file. Use /key to replace it.")
        return _validate(f.read().decode("ascii", errors="replace").strip())


def resolve():
    return saved() or os.getenv("OPENROUTER_API_KEY")
