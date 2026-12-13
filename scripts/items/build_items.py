"""Compile deterministic item database, icon and client update bundles."""

import argparse
import hashlib
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from items import validate_items
from songs import build_songs, common, validate_songs

BUNDLE_NAME = "items-bundle.zip"


def build(
    stage: Path,
    catalog: validate_items.Catalog,
    info: build_songs.BuildInfo,
    reference: Path | None = None,
) -> dict:
    directory = stage / "items"
    directory.mkdir()
    database = directory / "item.db_"
    build_songs.compile_database(database, catalog, reference)
    assets = {}
    clients = {}
    (directory / "assets").mkdir()
    for virtual, source in sorted(catalog.assets.items()):
        digest = build_songs.checksum(source)
        target = directory / "assets" / f"{digest}.png"
        shutil.copyfile(source, target)
        assets[virtual] = {
            "path": f"assets/{target.name}",
            "size": target.stat().st_size,
            "md5": build_songs.checksum(target, "md5"),
            "sha256": digest,
        }
        clients[virtual] = target
    common.write_json(directory / "assets_manifest.json", {"assets": assets})
    metadata = {
        "schema_version": 1,
        "base_client_version": "59.4",
        "documents": catalog.documents,
    }
    common.write_json(
        directory / "catalog_meta.json",
        metadata | {"revision": info.revision, "built_at": info.built_at},
    )
    build_songs.write_zip(
        directory
        / "client/update"
        / f"item_db_{build_songs.checksum(database)[:8]}.zip",
        {"db/item/item.db_": database},
    )
    if clients:
        digest = hashlib.sha256(common.json_bytes(assets)).hexdigest()[:8]
        build_songs.write_zip(
            directory / "client/update" / f"item_assets_{digest}.zip", clients
        )
    files = {
        path.relative_to(directory).as_posix(): path
        for path in common.iter_files(directory)
    }
    content = {name: build_songs.checksum(path) for name, path in files.items()}
    content["catalog_meta.json"] = hashlib.sha256(
        common.json_bytes(metadata)
    ).hexdigest()
    bundle = stage / BUNDLE_NAME
    build_songs.write_zip(bundle, files)
    return {
        "bundle": bundle.name,
        "sha256": build_songs.checksum(bundle),
        "size": bundle.stat().st_size,
        "content_hash": hashlib.sha256(common.json_bytes(content)).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--items-dir", type=Path, default=common.ROOT / "items")
    build_songs.add_build_options(parser)
    args = parser.parse_args()
    report = validate_songs.Report()
    catalog = validate_items.validate(args.items_dir, report)
    if report.emit("human", False) or catalog is None:
        return 1
    output = build_songs.prepare_output(
        args.out_dir or common.ROOT / "dist", args.items_dir, "items"
    )
    with TemporaryDirectory(prefix=".build-items-", dir=output) as temporary:
        stage = Path(temporary)
        build(
            stage,
            catalog,
            build_songs.BuildInfo.create(args.revision, args.commit_sha),
            args.verify_against_db,
        )
        build_songs.publish(stage, output, ["items", BUNDLE_NAME])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
