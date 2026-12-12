"""Bundle a validated collection of static files without transforming it."""

import hashlib
import shutil
from pathlib import Path

from songs import build_songs, common


def build(stage: Path, module: str, files: dict[str, Path]) -> common.JsonObject:
    """Build a file module and return its release manifest entry."""
    directory = stage / module
    staged = {}
    for name, source in files.items():
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        staged[name] = target
    bundle = stage / f"{module}-bundle.zip"
    build_songs.write_zip(bundle, staged)
    digest = build_songs.checksum(bundle)
    content = {name: build_songs.checksum(path) for name, path in staged.items()}
    return {
        "bundle": bundle.name,
        "sha256": digest,
        "content_hash": hashlib.sha256(common.json_bytes(content)).hexdigest(),
        "size": bundle.stat().st_size,
    }
