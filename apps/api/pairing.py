"""Single-use local pairing, serialized across the CLI and server."""

import fcntl
import os
import secrets
import tempfile
import time
from contextlib import contextmanager

TTL = 300


@contextmanager
def locked(root):
    with (root / "pair.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield root / "pair.key"


def issue(root):
    with locked(root) as path:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as tmp:
            tmp.write(secrets.token_urlsafe(24).encode())
        os.replace(tmp.name, path)


def consume(root, value):
    with locked(root) as path:
        if not path.exists():
            return False
        if not 0 <= time.time() - path.stat().st_mtime < TTL:
            path.unlink()
            return False
        if not secrets.compare_digest(path.read_bytes(), value.encode()):
            return False
        path.unlink()
        return True
