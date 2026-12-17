"""Validate the songs module and assemble the data consumed by the builder."""

import argparse
import hashlib
import math
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from songs import common

INPUT_ERRORS = (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error)
INTEGER_NOTE_FIELDS = ("notes_attribute", "notes_level", "effect", "position")


@dataclass
class Report:
    """Structured validation results shared across CLI entry points."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def emit(self, output_format: str, strict: bool) -> int:
        """Print diagnostics and return the desired CLI status."""
        ok = not self.errors and not (strict and self.warnings)
        if output_format == "json":
            sys.stdout.buffer.write(
                common.json_bytes(
                    {
                        "ok": ok,
                        "strict": strict,
                        "errors": self.errors,
                        "warnings": self.warnings,
                        "error_count": len(self.errors),
                        "warning_count": len(self.warnings),
                    }
                )
            )
        else:
            for label, messages in (("ERROR", self.errors), ("WARNING", self.warnings)):
                for message in messages:
                    print(f"{label}: {message}")
            print(
                f"{'Passed' if ok else 'Failed'}: {len(self.errors)} errors, "
                f"{len(self.warnings)} warnings"
            )
        return 0 if ok else 1


@dataclass
class Catalog:
    """Validated rows and files used to compile a songs bundle."""

    ddl: list[str] = field(default_factory=list)
    columns: dict[str, dict[str, common.Column]] = field(default_factory=dict)
    rows: dict[str, list[tuple[Any, ...]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    beatmaps: dict[str, Path] = field(default_factory=dict)
    assets: dict[str, Path] = field(default_factory=dict)
    track_assets: dict[int, dict[str, Path]] = field(default_factory=dict)
    track_origins: dict[int, str] = field(default_factory=dict)
    archived_tracks: set[int] = field(default_factory=set)
    random_charts: dict[str, common.JsonObject] = field(default_factory=dict)
    disabled_tracks: set[int] = field(default_factory=set)
    disabled_difficulties: set[int] = field(default_factory=set)
    official_audio_index: Path | None = None

    def populate(self, database: sqlite3.Connection) -> None:
        """Create the captured SQLite schema and insert the validated rows."""
        with database:
            for statement in self.ddl:
                database.execute(statement)
            for table, columns in self.columns.items():
                common.insert_rows(database, table, columns, self.rows[table])


def validate_http_url(value: Any) -> None:
    """Require an absolute HTTP(S) URL with a valid port and no credentials."""
    common.require(
        isinstance(value, str)
        and all(ord(char) > 32 and char != "\\" for char in value),
        f"Invalid HTTP URL: {value!r}",
    )
    url = urlsplit(value)
    common.require(
        url.scheme in ("http", "https")
        and url.hostname
        and url.username is None
        and url.port != 0,
        f"Invalid HTTP URL: {value!r}",
    )


def validate_audio_index(path: Path) -> None:
    """Validate the optional ZIP entry metadata for official audio previews."""
    index = common.as_object(common.read_json(path), str(path))
    version = index.get("schema_version")
    common.require(
        type(version) is int and version == 1, f"{path}: invalid schema_version"
    )
    validate_http_url(index.get("base_url"))
    for virtual, value in common.as_object(index.get("entries"), "entries").items():
        common.require(
            common.relative_path(virtual).startswith("assets/sound/"),
            f"Invalid official audio path: {virtual}",
        )
        entry = common.as_object(value, virtual)
        validate_http_url(entry.get("url"))
        common.relative_path(entry.get("member"))
        for field_name in (
            "local_header_offset",
            "compressed_size",
            "uncompressed_size",
            "compress_type",
            "crc32",
        ):
            number = entry.get(field_name)
            common.require(
                type(number) is int and 0 <= number <= 2**64 - 1,
                f"{virtual}: invalid {field_name}",
            )
        common.require(
            entry["compress_type"] in (0, 8), f"{virtual}: unsupported compress_type"
        )
        common.require(entry["crc32"] <= 0xFFFFFFFF, f"{virtual}: invalid crc32")
        common.require(
            max(entry["uncompressed_size"], entry["compressed_size"]) <= 20 * 1024**2,
            f"{virtual}: official audio exceeds the preview size limit",
        )


def read_ddl(path: Path) -> list[str]:
    """Read only table and index creation statements from the captured SQL."""
    statements = []
    pending = ""
    for character in path.read_text(encoding="utf-8"):
        pending += character
        if character == ";" and sqlite3.complete_statement(pending):
            statement = pending.strip()
            common.require(
                re.match(
                    r"CREATE\s+(TABLE|(?:UNIQUE\s+)?INDEX)\s+", statement, re.IGNORECASE
                ),
                f"Unexpected schema statement: {statement[:80]!r}",
            )
            statements.append(statement)
            pending = ""
    common.require(
        not pending.strip() and statements, f"Incomplete or empty schema: {path}"
    )
    return statements


def supports_random_v2(notes: list[Any]) -> bool:
    """Check hand capacity at each millisecond, including fractional hold ends."""
    releases: list[int] = []
    previous_time = -1
    previous_start = -1
    for note in notes:
        timing = note["timing_sec"]
        if timing < previous_time or note["effect"] not in (1, 2, 3, 4):
            return False
        start = math.floor(timing * 1000) * 1000
        if start != previous_start:
            releases = [end for end in releases if end > start]
        if len(releases) >= 2:
            return False
        duration = round(note["effect_value"] * 1_000_000) if note["effect"] == 3 else 0
        releases.append(start + duration)
        previous_time, previous_start = timing, start
    return bool(notes)


@dataclass(frozen=True)
class ChartSummary:
    """Note counts and speed information used by setting validation."""

    note_count: int
    plain_tap_count: int
    variable_speed: bool
    random_v2: bool


def validate_note_chart(path: Path) -> ChartSummary:
    """Validate a LiveNote array and summarize its note types and speeds."""
    notes = common.as_array(common.read_json(path), str(path))
    plain_tap_count = 0
    variable_speed = False
    for index, note in enumerate(notes, start=1):
        label = f"note {index}"
        note = common.as_object(note, label)
        for name in INTEGER_NOTE_FIELDS:
            common.require(
                type(note.get(name)) is int, f"{label}: {name} must be an integer"
            )
        for name in ("timing_sec", "effect_value"):
            common.require(
                common.is_number(note.get(name)), f"{label}: {name} must be numeric"
            )
        common.require(
            note["timing_sec"] >= 0, f"{label}: timing_sec must be nonnegative"
        )
        common.require(1 <= note["position"] <= 9, f"{label}: position must be in 1..9")
        speed, vanish = note.get("speed", 1), note.get("vanish", 0)
        common.require(
            common.is_number(speed) and speed > 0, f"{label}: speed must be positive"
        )
        common.require(
            type(vanish) is int and vanish in (0, 1, 2),
            f"{label}: vanish must be in 0..2",
        )
        variable_speed |= speed != 1
        plain_tap_count += note["effect"] == 1
    return ChartSummary(len(notes), plain_tap_count, variable_speed, supports_random_v2(notes))


def asset_format(path: Path) -> str:
    """Validate size and magic bytes and return the canonical extension."""
    extension = path.suffix.lower()
    common.require(
        0 < path.stat().st_size <= common.MAX_ASSET_SIZE,
        f"{path}: asset must be 1..{common.MAX_ASSET_SIZE} bytes",
    )
    with path.open("rb") as stream:
        header = stream.read(16)
    signatures = {
        ".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": header.startswith(b"\xff\xd8\xff"),
        ".ogg": header.startswith(b"OggS"),
        ".mp3": header.startswith(b"ID3")
        or (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0),
    }
    extension = ".jpg" if extension == ".jpeg" else extension
    common.require(
        signatures.get(extension), f"{path}: unsupported format or invalid magic bytes"
    )
    return extension


def add_file(files: dict[str, Path], name: str, source: Path) -> None:
    """Coalesce byte-identical paths shared by different tracks."""
    previous = files.get(name)
    if previous is not None:
        with previous.open("rb") as first, source.open("rb") as second:
            common.require(
                hashlib.file_digest(first, "sha256").digest()
                == hashlib.file_digest(second, "sha256").digest(),
                f"Conflicting files for {name}: {previous} and {source}",
            )
    else:
        files[name] = source


class Validator:
    """Check a module and collect its normalized SQLite rows and file mappings."""

    def __init__(self, directory: Path, report: Report):
        self.directory = directory
        self.report = report
        self.catalog = Catalog()
        self.ranges: dict[str, int] = {}
        self.identities: dict[str, set[int]] = defaultdict(set)
        self.templates: dict[str, common.JsonObject] = {}
        self.pending_rewards: list[tuple[common.JsonObject, bool]] = []
        self.orphan_difficulties: set[int] = set()
        self.rotation_difficulties: set[int] = set()
        self.special_difficulties: set[int] = set()

    def load_global(self) -> None:
        """Load the module config, schema, templates, rotations and static rows."""
        module_path = common.contained_path(self.directory, "module.json")
        config = common.as_object(common.read_json(module_path), "module.json")
        common.validate_version(config, str(module_path))
        common.require(
            config.get("module") == "songs", "module.json: expected module songs"
        )
        ranges = common.as_object(config.get("id_ranges"), "id_ranges")
        common.require(
            ranges.keys() == common.ID_RANGES.keys(), "Unexpected id_ranges keys"
        )
        for name, limit in common.ID_RANGES.items():
            value = ranges[name]
            valid = type(value) is int and 0 < value < 2**63
            common.require(
                valid and (value <= limit if name.endswith("_max") else value >= limit),
                f"id_ranges: invalid {name}",
            )
        common.require(
            ranges["custom_difficulty_id_min"] <= ranges["custom_difficulty_id_max"],
            "Custom difficulty ID range is empty",
        )
        self.ranges = ranges

        directory = common.contained_path(self.directory, "global")
        audio_index = common.contained_path(directory, "official_audio_index.json")
        if audio_index.exists():
            validate_audio_index(audio_index)
            self.catalog.official_audio_index = audio_index
        self.catalog.ddl = read_ddl(common.contained_path(directory, "schema.sql"))
        with closing(sqlite3.connect(":memory:")) as database:
            for statement in self.catalog.ddl:
                database.execute(statement)
            self.catalog.columns = {
                name: common.table_columns(database, name)
                for kind, name, _, _ in common.sqlite_schema(database)
                if kind == "table"
            }
        missing = common.MASTER_TABLES - self.catalog.columns.keys()
        common.require(not missing, f"schema.sql: missing tables {sorted(missing)}")
        self.load_global_rows(directory)

    def load_global_rows(self, directory: Path) -> None:
        """Validate rows that live outside track documents."""
        templates = common.as_object(
            common.read_json(common.contained_path(directory, "reward_templates.json")),
            "reward_templates.json",
        )
        for name, template in templates.items():
            row = common.as_object(template, f"Reward template {name}")
            self.check_row(common.REWARD_TABLE, row, omit=set(common.REWARD_KEYS))
            self.templates[name] = row

        rotations = common.as_array(
            common.read_json(common.contained_path(directory, "rotations.json")),
            "rotations.json",
        )
        for rotation in rotations:
            row = common.as_object(rotation, "Rotation")
            self.add_row(common.ROTATION_TABLE, row)
            self.rotation_difficulties.add(row["live_difficulty_id"])

        static = common.as_object(
            common.read_json(common.contained_path(directory, "static_tables.json")),
            "static_tables.json",
        )
        expected = (self.catalog.columns.keys() - common.SONG_TABLES) | {
            common.REWARD_TABLE
        }
        common.require(
            static.keys() == expected,
            f"static_tables.json: missing {sorted(expected - static.keys())}, "
            f"unexpected {sorted(static.keys() - expected)}",
        )
        for table, rows in static.items():
            for row in common.as_array(rows, table):
                row = common.as_object(row, table)
                self.add_row(table, row)
                if table == common.REWARD_TABLE:
                    self.add_identity("live_goal_reward_id", row["live_goal_reward_id"])
                    self.orphan_difficulties.add(row["live_difficulty_id"])

    def check_row(
        self,
        table: str,
        row: common.JsonObject,
        omit: set[str] | None = None,
    ) -> tuple[Any, ...]:
        """Require all declared columns and type-check each value."""
        columns = {
            name: spec
            for name, spec in self.catalog.columns[table].items()
            if omit is None or name not in omit
        }
        common.require(
            row.keys() == columns.keys(),
            f"{table}: missing columns {sorted(columns.keys() - row.keys())}, "
            f"unexpected columns {sorted(row.keys() - columns.keys())}",
        )
        return tuple(
            common.column_value(row[name], spec, f"{table}.{name}")
            for name, spec in columns.items()
        )

    def add_row(self, table: str, row: common.JsonObject) -> None:
        """Append a normalized row in SQLite column order."""
        self.catalog.rows[table].append(self.check_row(table, row))

    def add_identity(self, name: str, value: Any, custom: bool = False) -> int:
        """Check positive IDs, global uniqueness and origin-specific ranges."""
        if type(value) is not int or not 0 < value < 2**63:
            raise ValueError(f"Invalid {name}: {value!r}")
        used = self.identities[name]
        common.require(value not in used, f"Duplicate {name} {value}")
        if name == "live_difficulty_id":
            common.require(
                value not in common.MARATHON_IDS,
                f"{name} {value} is reserved for Marathon",
            )
        if custom:
            minimum = self.ranges[f"custom_{name.removeprefix('live_')}_min"]
            common.require(
                value >= minimum, f"{name} {value} is below custom minimum {minimum}"
            )
            if name == "live_difficulty_id":
                common.require(
                    value <= self.ranges["custom_difficulty_id_max"],
                    f"{name} {value} exceeds the custom maximum",
                )
        used.add(value)
        return value

    def collect_charts(
        self, folder: Path, prefix: str = "charts"
    ) -> dict[str, ChartSummary | None]:
        """Validate and register every JSON file in a chart directory."""
        directory = common.contained_path(folder, prefix)
        charts: dict[str, ChartSummary | None] = {}
        for path in common.iter_files(directory):
            name = common.relative_path(path.relative_to(directory).as_posix())
            charts[name] = None
            try:
                common.require(path.suffix == ".json", "Expected a .json beatmap")
                summary = validate_note_chart(path)
                add_file(self.catalog.beatmaps, name, path)
                charts[name] = summary
            except INPUT_ERRORS as error:
                self.report.errors.append(f"{path}: {error}")
        return charts

    def collect_assets(self, folder: Path, overrides: Any, track_id: int) -> None:
        """Validate local assets and map overrides to client archive paths."""
        directory = common.contained_path(folder, "assets")
        assets = {
            common.relative_path(path.relative_to(directory).as_posix()): asset_format(
                path
            )
            for path in common.iter_files(directory)
        }
        overrides = common.as_object(overrides, "asset_overrides")
        track_assets = {}
        for path, source in overrides.items():
            virtual = common.relative_path(path)
            local = common.relative_path(source)
            common.require(
                virtual.startswith(("assets/", "en/assets/")),
                f"Invalid client asset path: {virtual}",
            )
            common.require(local in assets, f"Missing local asset: {local}")
            extension = Path(virtual).suffix.lower()
            extension = ".jpg" if extension == ".jpeg" else extension
            common.require(
                extension == assets[local],
                f"Asset format mismatch: {virtual} and {local}",
            )
            track_assets[virtual] = directory / local
            add_file(self.catalog.assets, virtual, directory / local)
        if track_assets:
            self.catalog.track_assets[track_id] = track_assets

    def validate_track(self, folder: Path) -> None:
        """Validate one track document and its chart and asset files."""
        path = common.contained_path(folder, "track.json")
        track = common.as_object(common.read_json(path), str(path))
        origin = track.get("origin")
        if origin not in ("official", "custom"):
            raise ValueError("origin must be official or custom")
        common.require(
            all(type(track.get(flag)) is bool for flag in ("enabled", "archived")),
            "enabled and archived must be booleans",
        )
        track_id = self.add_identity(
            "live_track_id", track.get("live_track_id"), origin == "custom"
        )
        common.require(
            folder.name == f"{track_id:05d}", "Track directory must match live_track_id"
        )
        self.add_row(common.TRACK_TABLE, without(track, common.TRACK_METADATA))
        live_time = track.get("live_time")
        if not common.is_number(live_time) or live_time < 0:
            raise ValueError("live_time must be a nonnegative number")
        self.add_row(
            common.TIME_TABLE, {"live_track_id": track_id, "live_time": live_time}
        )
        self.catalog.track_origins[track_id] = origin
        if track["archived"]:
            self.catalog.archived_tracks.add(track_id)
        disabled = not track["enabled"] or track["archived"]
        if disabled:
            self.catalog.disabled_tracks.add(track_id)
        self.collect_assets(folder, track.get("asset_overrides"), track_id)
        charts = self.collect_charts(folder)
        for setting in common.as_array(track.get("settings"), "settings"):
            self.validate_setting(
                setting, track_id, origin == "custom", disabled, charts
            )

    def validate_setting(
        self,
        value: Any,
        track_id: int,
        custom: bool,
        disabled: bool,
        charts: dict[str, ChartSummary | None],
    ) -> None:
        """Check setting ownership, charts and entry compatibility."""
        setting = common.as_object(value, "Setting")
        self.add_row(common.SETTING_TABLE, without(setting, common.SETTING_METADATA))
        setting_id = setting["live_setting_id"]
        self.add_identity("live_setting_id", setting_id, custom)
        common.require(
            setting["live_track_id"] == track_id, f"Setting {setting_id}: wrong track"
        )
        common.require(
            setting["s_rank_combo"] >= 0, f"Setting {setting_id}: negative s_rank_combo"
        )
        referenced_charts = self.check_chart_references(setting, charts, custom)
        if "random_chart" in setting:
            variant = common.as_object(setting["random_chart"], "random_chart")
            common.require(
                setting["difficulty"] != 5
                and set(variant) == {"enabled", "stage_level", "algorithm"}
                and type(variant["enabled"]) is bool
                and type(variant["stage_level"]) is int
                and 1 <= variant["stage_level"] <= 12
                and variant["algorithm"] == "sm-new-random-v2",
                f"Setting {setting_id}: invalid random_chart",
            )
            if variant["enabled"]:
                common.require(
                    setting["lane_count"] == 9
                    and not setting["swing_flag"]
                    and not setting.get("missing_beatmaps")
                    and bool(referenced_charts)
                    and all(chart.random_v2 for chart in referenced_charts.values()),
                    f"Setting {setting_id}: incompatible random chart",
                )
            self.catalog.random_charts[str(setting_id)] = variant
        is_ac = bool(setting["ac_flag"])
        if is_ac:
            self.report.warnings.append(
                f"Setting {setting_id}: Marathon excludes AC charts"
            )
        entries = common.as_array(
            setting.get("entries"), f"Setting {setting_id} entries"
        )
        for entry in entries:
            self.validate_entry(
                entry, setting_id, custom, disabled, {} if is_ac else referenced_charts
            )

    def check_chart_references(
        self,
        setting: common.JsonObject,
        charts: dict[str, ChartSummary | None],
        custom: bool,
    ) -> dict[str, ChartSummary]:
        """Distinguish unavailable reference charts from broken new references."""
        label = f"Setting {setting['live_setting_id']}"
        names = {common.relative_path(setting[common.CHART_COLUMNS[0]])}
        english = setting[common.CHART_COLUMNS[1]]
        if english is not None:
            names.add(common.relative_path(english))
        declared = [
            common.relative_path(name)
            for name in common.as_array(
                setting.get("missing_beatmaps", []),
                f"{label} missing_beatmaps",
            )
        ]
        common.require(
            not custom or not declared, f"{label}: custom charts cannot be missing"
        )
        common.require(
            len(declared) == len(set(declared)) and set(declared) <= names,
            f"{label}: invalid missing_beatmaps declaration",
        )
        ready = {}
        for name in sorted(names):
            if name not in charts:
                common.require(name in declared, f"{label}: missing beatmap {name}")
                self.report.warnings.append(
                    f"{label}: official reference beatmap missing: {name}"
                )
                continue
            common.require(
                name not in declared, f"{label}: remove stale missing beatmap {name}"
            )
            chart = charts[name]
            if chart is None:
                continue
            if setting["s_rank_combo"] > chart.note_count:
                message = (
                    f"{label}: {name} has {chart.note_count} notes for "
                    f"s_rank_combo {setting['s_rank_combo']}"
                )
                (self.report.errors if custom else self.report.warnings).append(message)
            if chart.variable_speed:
                self.report.warnings.append(
                    f"{label}: Marathon excludes variable-speed chart {name}"
                )
            ready[name] = chart
        return ready

    def validate_entry(
        self,
        value: Any,
        setting_id: int,
        custom: bool,
        disabled: bool,
        marathon_charts: dict[str, ChartSummary],
    ) -> None:
        """Check difficulty ownership, availability flags and reward definitions."""
        entry = common.as_object(value, "Entry")
        mode = entry.get("mode")
        if not isinstance(mode, str) or mode not in common.ENTRY_TABLES:
            raise ValueError("Invalid entry mode")
        self.add_row(common.ENTRY_TABLES[mode], without(entry, common.ENTRY_METADATA))
        entry_id = entry["live_difficulty_id"]
        self.add_identity("live_difficulty_id", entry_id, custom)
        common.require(
            entry["live_setting_id"] == setting_id, f"Entry {entry_id}: wrong setting"
        )
        common.require(
            type(entry.get("enabled")) is bool,
            f"Entry {entry_id}: invalid enabled flag",
        )
        if disabled or not entry["enabled"]:
            self.catalog.disabled_difficulties.add(entry_id)
        if mode == "special":
            self.special_difficulties.add(entry_id)
        if mode in ("normal", "special"):
            self.check_marathon_quota(entry, marathon_charts)
        for reward in common.as_array(
            entry.get("goal_rewards"), f"Entry {entry_id} goal_rewards"
        ):
            self.validate_reward(reward, entry_id, custom)

    def check_marathon_quota(
        self, entry: common.JsonObject, charts: dict[str, ChartSummary]
    ) -> None:
        """Warn about unsupported LP costs and charts with too few plain taps."""
        entry_id = entry["live_difficulty_id"]
        quota = common.MARATHON_TOKENS_BY_LP.get(entry["capital_value"])
        if entry["capital_type"] != 1 or quota is None:
            self.report.warnings.append(
                f"Entry {entry_id}: Marathon does not support this LP cost"
            )
            return
        for name, chart in charts.items():
            if chart.plain_tap_count < quota:
                self.report.warnings.append(
                    f"Entry {entry_id}: {name} has {chart.plain_tap_count} plain taps "
                    f"for the Marathon token quota of {quota}"
                )

    def validate_reward(self, value: Any, entry_id: int, custom: bool) -> None:
        """Expand a template and reserve explicit reward IDs before allocation."""
        reward = common.as_object(value, f"Entry {entry_id} reward")
        common.require(
            reward.keys() <= {"live_goal_reward_id", "template", "overrides"},
            f"Entry {entry_id}: unexpected reward fields",
        )
        template = reward.get("template")
        if not isinstance(template, str) or template not in self.templates:
            raise ValueError(f"Entry {entry_id}: unknown reward template {template!r}")
        overrides = common.as_object(reward.get("overrides", {}), "Reward overrides")
        common.require(
            overrides.keys() <= self.templates[template].keys(),
            f"Entry {entry_id}: unexpected reward override columns",
        )
        row = self.templates[template] | overrides | {"live_difficulty_id": entry_id}
        if "live_goal_reward_id" in reward:
            reward_id = reward["live_goal_reward_id"]
            self.add_identity("live_goal_reward_id", reward_id, custom)
            self.add_row(common.REWARD_TABLE, row | {"live_goal_reward_id": reward_id})
        else:
            self.check_row(common.REWARD_TABLE, row, omit={"live_goal_reward_id"})
            self.pending_rewards.append((row, custom))

    def finish(self) -> None:
        """Resolve global references and check SQLite constraints."""
        missing = self.rotation_difficulties - self.special_difficulties
        common.require(
            not missing,
            f"Rotations reference missing special entries: {sorted(missing)}",
        )
        disabled_targets = (
            self.rotation_difficulties & self.catalog.disabled_difficulties
        )
        if disabled_targets:
            self.report.warnings.append(
                f"Rotations reference disabled special entries: {sorted(disabled_targets)}"
            )
        attached = self.orphan_difficulties & self.identities["live_difficulty_id"]
        common.require(
            not attached,
            f"Move these static rewards to their entries: {sorted(attached)}",
        )

        for reward, custom in self.pending_rewards:
            reward_id = (
                reward["live_difficulty_id"] * 10_000
                + reward["live_goal_type"] * 10
                + reward["rank"]
            )
            self.add_identity("live_goal_reward_id", reward_id, custom)
            self.add_row(
                common.REWARD_TABLE, reward | {"live_goal_reward_id": reward_id}
            )

        with closing(sqlite3.connect(":memory:")) as database:
            self.catalog.populate(database)


def without(row: common.JsonObject, metadata: set[str]) -> common.JsonObject:
    """Select the SQLite columns from a track, setting or entry object."""
    return {key: value for key, value in row.items() if key not in metadata}


def validate(directory: Path, report: Report) -> Catalog | None:
    """Validate a songs module and return a catalog when it has no errors."""
    validator = Validator(directory, report)
    try:
        validator.load_global()
        tracks = common.contained_path(directory, "tracks")
        common.require(tracks.is_dir(), f"Missing tracks directory: {tracks}")
        folders = sorted(tracks.iterdir())
        common.require(folders, f"No tracks in {tracks}")
        for folder in folders:
            try:
                common.require(
                    folder.is_dir() and not folder.is_symlink(),
                    "Expected a track directory",
                )
                validator.validate_track(folder)
            except INPUT_ERRORS as error:
                report.errors.append(f"{folder}: {error}")
        validator.collect_charts(directory, "extra_beatmaps")
        if not report.errors:
            validator.finish()
    except INPUT_ERRORS as error:
        report.errors.append(str(error))
    return None if report.errors else validator.catalog


def add_output_options(parser: argparse.ArgumentParser) -> None:
    """Add the shared validation output options."""
    parser.add_argument(
        "--strict", action="store_true", help="Fail if there are warnings"
    )
    parser.add_argument("--format", choices=("human", "json"), default="human")
    parser.add_argument("--json", dest="format", action="store_const", const="json")


def main() -> int:
    """Run standalone songs validation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--songs-dir", type=Path, default=common.ROOT / "songs")
    add_output_options(parser)
    args = parser.parse_args()
    report = Report()
    validate(args.songs_dir, report)
    return report.emit(args.format, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
