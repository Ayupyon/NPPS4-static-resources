"""Stage official previews and create their deterministic release bundle."""

import hashlib
import shutil
from pathlib import Path

from songs import build_songs, common

BUNDLE_NAME = "previews-bundle.zip"


def build(stage: Path, files: dict[str, Path]) -> common.JsonObject:
    """Build the previews module and return its release manifest entry."""
    directory = stage / "previews"
    staged = {}
    for name, source in files.items():
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        staged[name] = target
    bundle = stage / BUNDLE_NAME
    build_songs.write_zip(bundle, staged)
    digest = build_songs.checksum(bundle)
    content = {name: build_songs.checksum(path) for name, path in staged.items()}
    return {
        "bundle": bundle.name,
        "sha256": digest,
        "content_hash": hashlib.sha256(common.json_bytes(content)).hexdigest(),
        "size": bundle.stat().st_size,
    }
