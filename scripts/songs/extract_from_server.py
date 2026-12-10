"""Extract the overlaid 59.4 song master and copy available server beatmaps."""

import argparse
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from songs import common

OVERLAY_KEYS = {
    common.REWARD_TABLE: ("live_goal_reward_id",),
    common.ROTATION_TABLE: ("rotation_group_id", "base_date"),
}


def apply_overlay(database: sqlite3.Connection, patch: common.JsonObject) -> None:
    """Apply the server's exact-row, idempotent live master overlay."""
    common.require(
        patch.get("schema_version") == 1
        and patch.get("client_master_version") == common.VERSION,
        "Unsupported live master overlay",
    )
    operations = patch["operations"]
    common.require(
        set(operations) == set(OVERLAY_KEYS), "Unexpected live master overlay tables"
    )
    for table, operation in operations.items():
        columns = common.table_columns(database, table)
        keys = OVERLAY_KEYS[table]
        where = " AND ".join(f"{common.quote(key)}=?" for key in keys)
        for action in ("remove_exact_rows", "insert_rows"):
            for row in operation[action]:
                common.require(
                    set(row) == set(columns), f"Unexpected columns in {table}"
                )
                identity = tuple(row[key] for key in keys)
                expected = tuple(row[column] for column in columns)
                previous = database.execute(
                    f"SELECT * FROM {common.quote(table)} WHERE {where}",
                    identity,
                ).fetchone()
                common.require(
                    previous is None or previous == expected,
                    f"Conflicting reference row in {table}: {identity}",
                )
                if action == "remove_exact_rows" and previous is not None:
                    database.execute(
                        f"DELETE FROM {common.quote(table)} WHERE {where}", identity
                    )
                if action == "insert_rows" and previous is None:
                    common.insert_rows(database, table, columns, [expected])


def extract_rewards(
    rewards: list[common.JsonObject],
    entries: dict[int, common.JsonObject],
) -> tuple[dict[str, common.JsonObject], list[common.JsonObject]]:
    """Use the most frequent reward per goal and rank as its template."""
    fields = (
        [field for field in rewards[0] if field not in common.REWARD_KEYS]
        if rewards
        else []
    )
    frequencies: dict[tuple[int, int], Counter[tuple[object, ...]]] = defaultdict(
        Counter
    )
    orphaned = []
    for row in rewards:
        if row["live_difficulty_id"] not in entries:
            orphaned.append(row)
            continue
        group = row["live_goal_type"], row["rank"]
        frequencies[group][tuple(row[field] for field in fields)] += 1

    templates = {
        f"goal-{goal}-rank-{rank}": dict(
            zip(fields, counts.most_common(1)[0][0], strict=True)
        )
        for (goal, rank), counts in sorted(frequencies.items())
    }
    for row in rewards:
        entry = entries.get(row["live_difficulty_id"])
        if entry is None:
            continue
        name = f"goal-{row['live_goal_type']}-rank-{row['rank']}"
        overrides = {
            field: row[field]
            for field in fields
            if row[field] != templates[name][field]
        }
        reward = {"live_goal_reward_id": row["live_goal_reward_id"], "template": name}
        if overrides:
            reward["overrides"] = overrides
        entry["goal_rewards"].append(reward)
    return templates, orphaned


def assemble_tracks(
    rows: dict[str, list[common.JsonObject]],
) -> tuple[dict[int, common.JsonObject], dict[str, common.JsonObject]]:
    """Move master rows into tracks and retain unattached rewards globally."""
    times = {
        row["live_track_id"]: row["live_time"] for row in rows.pop(common.TIME_TABLE)
    }
    tracks = {
        row["live_track_id"]: dict(
            row,
            origin="official",
            enabled=True,
            archived=False,
            settings=[],
            live_time=times.pop(row["live_track_id"]),
            asset_overrides={},
        )
        for row in rows.pop(common.TRACK_TABLE)
    }
    common.require(not times, f"Unattached live time rows: {sorted(times)}")
    settings = {}
    for setting in rows.pop(common.SETTING_TABLE):
        setting["entries"] = []
        tracks[setting["live_track_id"]]["settings"].append(setting)
        settings[setting["live_setting_id"]] = setting

    entries = {}
    for mode, table in common.ENTRY_TABLES.items():
        for entry in rows.pop(table):
            identity = entry["live_difficulty_id"]
            common.require(
                identity not in entries, f"Duplicate live_difficulty_id {identity}"
            )
            entry.update(mode=mode, enabled=True, goal_rewards=[])
            settings[entry["live_setting_id"]]["entries"].append(entry)
            entries[identity] = entry
    templates, rows[common.REWARD_TABLE] = extract_rewards(
        rows[common.REWARD_TABLE], entries
    )
    return tracks, templates


def extract_beatmaps(
    source: Path,
    songs: Path,
    tracks: dict[int, common.JsonObject],
) -> tuple[int, int, int]:
    """Copy charts verbatim and declare missing official chart references."""
    common.require(source.is_dir(), f"Missing source beatmap directory: {source}")
    available = {
        path.relative_to(source).as_posix(): path
        for path in common.iter_files(source)
        if path.suffix == ".json"
    }
    referenced: set[str] = set()
    missing: set[str] = set()
    for track_id, track in tracks.items():
        track_directory = songs / "tracks" / f"{track_id:05d}"
        for setting in track["settings"]:
            names = {
                setting[column] for column in common.CHART_COLUMNS if setting[column]
            }
            for name in sorted(names):
                relative_name = common.relative_path(name)
                referenced.add(relative_name)
                if relative_name in available:
                    target = track_directory / "charts" / relative_name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(available[relative_name], target)
                else:
                    setting.setdefault("missing_beatmaps", []).append(relative_name)
                    missing.add(relative_name)
        common.write_json(track_directory / "track.json", track)

    extras = available.keys() - referenced
    for name in sorted(extras):
        target = songs / "extra_beatmaps" / common.relative_path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(available[name], target)
    return len(available), len(extras), len(missing)


def extract(server: Path, output: Path) -> None:
    """Write the extracted module to an empty destination or Phase 0 skeleton."""
    output = output.resolve()
    server = server.resolve()
    common.require(
        not output.is_relative_to(server), "Extraction output must be outside server/"
    )
    output.mkdir(parents=True, exist_ok=True)
    songs = common.contained_path(output, "songs")
    songs.mkdir(exist_ok=True)
    configs = {
        output / "repo.json": {
            "schema_version": common.SCHEMA_VERSION,
            "base_client_version": common.VERSION,
            "modules": ["songs"],
        },
        songs / "module.json": {
            "schema_version": common.SCHEMA_VERSION,
            "base_client_version": common.VERSION,
            "module": "songs",
            "id_ranges": common.ID_RANGES,
        },
    }
    for path, config in configs.items():
        common.require(not path.is_symlink(), f"Symbolic links are unsupported: {path}")
        if path.exists():
            common.require(
                common.read_json(path) == config, f"Conflicting config: {path}"
            )
    destinations = ("global", "tracks", "extra_beatmaps")
    for name in destinations:
        path = common.contained_path(songs, name)
        common.require(
            not path.exists(), f"Extraction destination already exists: {path}"
        )

    original = server / "data" / "db" / common.VERSION / "live.db_"
    patch = common.read_json(
        server / "resources" / "master-overlays" / f"live-{common.VERSION}.json"
    )
    with (
        closing(common.open_read_only(original)) as baseline,
        closing(sqlite3.connect(":memory:")) as database,
    ):
        baseline.backup(database)
        with database:
            apply_overlay(database, patch)
        schema = common.sqlite_schema(database)
        rows = {
            name: common.table_rows(database, name)
            for kind, name, _, _ in schema
            if kind == "table"
        }
    tracks, templates = assemble_tracks(rows)

    with TemporaryDirectory(prefix=".extract-", dir=output) as temporary:
        stage = Path(temporary)
        global_directory = stage / "global"
        global_directory.mkdir()
        (global_directory / "schema.sql").write_text(
            "\n\n".join(
                sql.rstrip(";") + ";" for _, _, _, sql in schema if sql is not None
            )
            + "\n",
            encoding="utf-8",
        )
        common.write_json(
            global_directory / "rotations.json", rows.pop(common.ROTATION_TABLE)
        )
        common.write_json(global_directory / "reward_templates.json", templates)
        common.write_json(global_directory / "static_tables.json", rows)
        beatmaps, extras, missing = extract_beatmaps(
            server / "resources/beatmaps", stage, tracks
        )
        for path, config in configs.items():
            if not path.exists():
                common.write_json(path, config)
        for name in destinations:
            if (stage / name).exists():
                (stage / name).rename(songs / name)
    print(
        f"Extracted {len(tracks)} tracks and {beatmaps} beatmaps ({extras} extra, "
        f"{missing} referenced files missing from the source)."
    )


def main() -> int:
    """Run the standalone extractor."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        extract(args.server_dir, args.out_dir)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        print(f"Extraction failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
