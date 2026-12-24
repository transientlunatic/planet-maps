"""Intermediate grids, kept in the cache and remade when the settings they came from change."""
import hashlib
import json

from . import assets


def cached(world, filename, key, make):
    """The path of `filename` in the world's work folder, calling make(path) if it is absent or stale."""
    path = assets.cache() / "work" / world / filename
    stamp = path.with_name(path.name + ".key")
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
    if not (path.exists() and stamp.exists() and stamp.read_text() == digest):
        print(f"preparing {world}/{filename}")
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp.unlink(missing_ok=True)
        make(path)
        stamp.write_text(digest)
    return path
