"""Compile the songs module into a SQLite database and static client bundles."""

import argparse
import hashlib
import os
import shutil
import sqlite3
import sys
import zipfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from songs import common, validate_songs

BUNDLE_NAME = "songs-bundle.zip"
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


@dataclass(frozen=True)
class BuildInfo:
    """Revision and timestamp shared by module and repository metadata."""

    revision: str
    built_at: str
    commit_sha: str | None

    @classmethod
    def create(cls, revision: str | None, commit_sha: str | None) -> "BuildInfo":
        """Honor SOURCE_DATE_EPOCH when a reproducible timestamp is supplied."""
        epoch = os.environ.get("SOURCE_DATE_EPOCH")
        stamp = (
            datetime.now(UTC)
            if epoch is None
            else datetime.fromtimestamp(int(epoch), UTC)
        )
        return cls(
            revision or commit_sha or "local",
            stamp.isoformat(timespec="seconds").replace("+00:00", "Z"),
            commit_sha,
        )


def checksum(path: Path, algorithm: str = "sha256") -> str:
    """Hash a file without loading it into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def write_zip(target: Path, sources: dict[str, Path]) -> None:
    """Write a ZIP with sorted paths, fixed timestamps and fixed permissions."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, source in sorted(sources.items()):
            info = zipfile.ZipInfo(common.relative_path(name), date_time=ZIP_TIMESTAMP)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.file_size = source.stat().st_size
            with source.open("rb") as stream, archive.open(info, "w") as member:
                shutil.copyfileobj(stream, member)


class DatabaseCatalog(Protocol):
    """A validated catalog that can populate a new SQLite connection."""

    def populate(self, database: sqlite3.Connection) -> None: ...


def compile_database(
    path: Path,
    catalog: DatabaseCatalog,
    reference: Path | None,
) -> None:
    """Compile the catalog, check integrity and optionally compare the master."""
    with closing(sqlite3.connect(path)) as database:
        catalog.populate(database)
        results = database.execute("PRAGMA integrity_check").fetchall()
        common.require(
            results == [("ok",)], f"SQLite integrity check failed: {results}"
        )
    if reference is not None:
        counts, differences = common.verify_databases(path, reference)
        common.require(
            not differences, "Reference DB differs:\n" + "\n".join(differences)
        )
        print(
            f"Verified {len(counts)} tables and {sum(counts.values())} rows "
            "against the reference database (0 schema or row differences)."
        )


def copy_assets(directory: Path, catalog: validate_songs.Catalog) -> None:
    """Publish hashed asset blobs and build per-track client packages."""
    assets_directory = directory / "assets"
    assets_directory.mkdir()
    manifest: dict[str, common.JsonObject] = {}
    for virtual, source in sorted(catalog.assets.items()):
        extension = source.suffix.lower()
        extension = ".jpg" if extension == ".jpeg" else extension
        digest = checksum(source)
        target = assets_directory / f"{digest}{extension}"
        if not target.exists():
            shutil.copyfile(source, target)
        manifest[virtual] = {
            "path": target.relative_to(directory).as_posix(),
            "size": target.stat().st_size,
            "md5": checksum(target, "md5"),
            "sha256": digest,
        }
    common.write_json(directory / "assets_manifest.json", {"assets": manifest})
    for track_id, paths in sorted(catalog.track_assets.items()):
        write_zip(directory / "client" / "live_packages" / f"{track_id}.zip", paths)


def build(
    stage: Path,
    catalog: validate_songs.Catalog,
    info: BuildInfo,
    reference: Path | None,
) -> common.JsonObject:
    """Build a songs directory and ZIP, then return its manifest entry."""
    directory = stage / "songs"
    directory.mkdir()
    database = directory / "live.db_"
    compile_database(database, catalog, reference)

    beatmaps = directory / "beatmaps"
    beatmaps.mkdir()
    for name, source in sorted(catalog.beatmaps.items()):
        target = beatmaps / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    copy_assets(directory, catalog)
    if catalog.official_audio_index is not None:
        shutil.copyfile(
            catalog.official_audio_index, directory / "official_audio_index.json"
        )

    stable_metadata = {
        "archived_track_ids": sorted(catalog.archived_tracks),
        "disabled_track_ids": sorted(catalog.disabled_tracks),
        "disabled_difficulty_ids": sorted(catalog.disabled_difficulties),
        "track_origins": {
            str(key): value for key, value in catalog.track_origins.items()
        },
        "track_count": len(catalog.rows[common.TRACK_TABLE]),
        "setting_count": len(catalog.rows[common.SETTING_TABLE]),
        "difficulty_count": sum(
            len(catalog.rows[table]) for table in common.ENTRY_TABLES.values()
        ),
    }
    if catalog.random_charts:
        stable_metadata["random_charts"] = catalog.random_charts
    common.write_json(
        directory / "catalog_meta.json",
        stable_metadata
        | {
            "revision": info.revision,
            "built_at": info.built_at,
        },
    )
    update = directory / "client" / "update" / f"live_db_{checksum(database)[:8]}.zip"
    write_zip(update, {"db/live/live.db_": database})

    files = {
        path.relative_to(directory).as_posix(): path
        for path in common.iter_files(directory)
    }
    # Revision and build time change the bundle checksum independently of its content.
    content = {
        name: checksum(path)
        for name, path in files.items()
        if name != "catalog_meta.json"
    }
    content["catalog_meta.json"] = hashlib.sha256(
        common.json_bytes(stable_metadata)
    ).hexdigest()
    bundle = stage / BUNDLE_NAME
    write_zip(bundle, files)
    return {
        "bundle": bundle.name,
        "sha256": checksum(bundle),
        "content_hash": hashlib.sha256(common.json_bytes(content)).hexdigest(),
        "size": bundle.stat().st_size,
    }


def prepare_output(output: Path, input_directory: Path, module: str = "songs") -> Path:
    """Resolve the build destination and protect the source module from replacement."""
    output, input_directory = output.resolve(), input_directory.resolve()
    published_module = output / module
    common.require(
        not output.is_relative_to(input_directory)
        and not input_directory.is_relative_to(published_module),
        f"Build output would overlap the source module directory: {input_directory}",
    )
    output.mkdir(parents=True, exist_ok=True)
    return output


def publish(stage: Path, output: Path, names: list[str]) -> None:
    """Install staged artifacts, restoring the previous generation on errors."""
    old = stage / ".previous"
    old.mkdir()
    backed_up = []
    installed = []
    lock = output / ".publish-lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"Another publication holds {lock}") from error
    try:
        for name in names:
            target = output / name
            if target.exists() or target.is_symlink():
                target.rename(old / name)
                backed_up.append(name)
            (stage / name).rename(target)
            installed.append(name)
    except OSError:
        for name in reversed(installed):
            (output / name).rename(stage / name)
        for name in backed_up:
            (old / name).rename(output / name)
        raise
    finally:
        lock.rmdir()


def add_build_options(parser: argparse.ArgumentParser) -> None:
    """Add options used by both build entry points."""
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--commit-sha")
    parser.add_argument(
        "--verify-against-db",
        type=Path,
        metavar="PATH",
        help="Compare against an already overlaid reference live.db_",
    )


def main() -> int:
    """Run the standalone songs builder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--songs-dir", type=Path, default=common.ROOT / "songs")
    add_build_options(parser)
    args = parser.parse_args()
    report = validate_songs.Report()
    catalog = validate_songs.validate(args.songs_dir, report)
    if report.emit("human", strict=False) or catalog is None:
        return 1
    try:
        output = prepare_output(args.out_dir or common.ROOT / "dist", args.songs_dir)
        info = BuildInfo.create(args.revision, args.commit_sha)
        with TemporaryDirectory(prefix=".build-", dir=output) as temporary:
            stage = Path(temporary)
            build(stage, catalog, info, args.verify_against_db)
            publish(stage, output, ["songs", BUNDLE_NAME])
    except validate_songs.INPUT_ERRORS as error:
        print(f"Build failed: {error}", file=sys.stderr)
        return 1
    print(f"Built {output / BUNDLE_NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
