"""Optional private same-host handoff from the upload API to the analysis worker."""

import hashlib
import logging
import os
from pathlib import Path
import tempfile
import time

logger = logging.getLogger(__name__)
TTL = 1800
MAX_FILES = 128


def _path(asset):
    root = os.getenv("GARMENT_HANDOFF_DIR")
    if not root or asset.asset_type != "wardrobe" or not asset.checksum:
        return None
    folder = Path(root)
    stat = folder.stat()
    if stat.st_uid != os.geteuid() or stat.st_mode & 0o077:
        return None
    identity = f"{asset.user_id}/{asset.id}/{asset.checksum}"
    return folder / (hashlib.sha256(identity.encode()).hexdigest() + ".upload")


def stage(asset, data):
    """Only called after successful storage. B2 remains authoritative."""
    temp = None
    try:
        path = _path(asset)
        if path is None:
            return
        files = sorted(path.parent.glob("*.upload"), key=lambda p: p.stat().st_mtime)
        now = time.time()
        for index, old in enumerate(files):
            if len(files) - index >= MAX_FILES or now - old.stat().st_mtime > TTL:
                old.unlink(missing_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
        temp.replace(path)
    except OSError:
        logger.warning("Upload handoff unavailable, using object storage")
    finally:
        if temp:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not clean temporary upload")


def take(asset):
    """Consume once, only after MediaService has authorized the ready asset."""
    try:
        path = _path(asset)
        if path is None:
            return None
        with path.open("rb") as stream:
            path.unlink()
            if time.time() - os.fstat(stream.fileno()).st_mtime > TTL:
                return None
            data = stream.read(512000)
        if hashlib.sha256(data).hexdigest() == asset.checksum:
            return data
    except OSError:
        pass
    return None
