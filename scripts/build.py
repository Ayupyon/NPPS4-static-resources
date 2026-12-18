"""Build enabled static resource modules and write the release manifest."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from events import release
from items import build_items, validate_items
from previews import build_previews, validate_previews
from songs import build_songs, common, validate_songs
from units import validate_overrides

MODULES = {
    "events": release.validate,
    "items": validate_items.validate,
    "songs": validate_songs.validate,
    "previews": validate_previews.validate,
}


def main() -> int:
    """Validate and build the configured modules."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-dir", type=Path, default=common.ROOT)
    build_songs.add_build_options(parser)
    parser.add_argument("--verify-items-db", type=Path)
    args = parser.parse_args()
    item_reference = args.verify_items_db
    song_reference = args.verify_against_db
    if song_reference is not None and song_reference.name == "item.db_":
        item_reference, song_reference = song_reference, None
    try:
        validate_overrides.validate(args.repo_dir)
        modules = common.read_repo(args.repo_dir)
        report = validate_songs.Report()
        catalogs = {}
        for module in modules:
            catalog = MODULES[module](
                common.contained_path(args.repo_dir, module), report
            )
            if catalog is not None:
                catalogs[module] = catalog
        if report.emit("human", strict=False):
            return 1

        output = args.out_dir or args.repo_dir / "dist"
        for module in modules:
            output = build_songs.prepare_output(output, args.repo_dir / module, module)
        info = build_songs.BuildInfo.create(args.revision, args.commit_sha)
        with TemporaryDirectory(prefix=".build-", dir=output) as temporary:
            stage = Path(temporary)
            entries = {}
            names = []
            for module in modules:
                catalog = catalogs[module]
                if module == "events":
                    modules_info = release.build(stage, catalog)
                elif isinstance(catalog, validate_songs.Catalog):
                    modules_info = build_songs.build(
                        stage, catalog, info, song_reference
                    )
                elif isinstance(catalog, validate_items.Catalog):
                    modules_info = build_items.build(
                        stage, catalog, info, item_reference
                    )
                else:
                    modules_info = build_previews.build(stage, catalog)
                entries[module] = modules_info
                names.extend((module, modules_info["bundle"]))
            common.write_json(
                stage / "manifest.json",
                {
                    "schema_version": common.SCHEMA_VERSION,
                    "base_client_version": common.VERSION,
                    "revision": info.revision,
                    "commit_sha": info.commit_sha,
                    "built_at": info.built_at,
                    "modules": entries,
                },
            )
            build_songs.publish(stage, output, [*names, "manifest.json"])
    except validate_songs.INPUT_ERRORS as error:
        print(f"Build failed: {error}", file=sys.stderr)
        return 1
    print(f"Built {output / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
