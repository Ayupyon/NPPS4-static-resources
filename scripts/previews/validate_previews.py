"""Validate the official image preview module."""

import argparse
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from songs import build_songs, common, validate_songs

IMAGE_TYPES = {"image/webp", "image/png", "image/jpeg"}


def image_content_type(header: bytes) -> str | None:
    """Identify supported image signatures without decoding the image."""
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


def validate(directory: Path, report: validate_songs.Report) -> dict[str, Path] | None:
    """Return the validated module files, including an empty manifest."""
    try:
        module_path = common.contained_path(directory, "module.json")
        manifest_path = common.contained_path(directory, "manifest.json")
        module = common.as_object(common.read_json(module_path), str(module_path))
        common.validate_version(module, str(module_path))
        common.require(module.get("module") == "previews", "Expected previews module")
        manifest = common.as_object(common.read_json(manifest_path), str(manifest_path))
        version = manifest.get("schema_version")
        common.require(
            type(version) is int and version == 1, "Invalid preview schema_version"
        )
        files = {"manifest.json": manifest_path, "module.json": module_path}
        for virtual, value in common.as_object(manifest.get("items"), "items").items():
            common.require(
                common.relative_path(virtual).startswith(
                    ("assets/image/", "en/assets/image/")
                ),
                f"Invalid preview virtual path: {virtual}",
            )
            item = common.as_object(value, virtual)
            name = common.relative_path(item.get("file"))
            common.require(
                name.startswith("images/"), f"{virtual}: expected images/ file"
            )
            path = common.contained_path(directory, name)
            common.require(path.is_file(), f"{virtual}: missing image {path}")
            size = item.get("size")
            digest = item.get("sha256")
            common.require(
                type(size) is int and path.stat().st_size == size,
                f"{virtual}: size mismatch",
            )
            common.require(
                isinstance(digest, str)
                and re.fullmatch(r"[0-9a-f]{64}", digest)
                and build_songs.checksum(path) == digest,
                f"{virtual}: SHA-256 mismatch",
            )
            with path.open("rb") as image:
                actual_type = image_content_type(image.read(12))
            common.require(
                actual_type in IMAGE_TYPES and actual_type == item.get("content_type"),
                f"{virtual}: invalid image magic bytes or content_type",
            )
            files[name] = path
        return files
    except validate_songs.INPUT_ERRORS as error:
        report.errors.append(str(error))
        return None


def main() -> int:
    """Run standalone preview validation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previews-dir", type=Path, default=common.ROOT / "previews")
    validate_songs.add_output_options(parser)
    args = parser.parse_args()
    report = validate_songs.Report()
    validate(args.previews_dir, report)
    return report.emit(args.format, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
