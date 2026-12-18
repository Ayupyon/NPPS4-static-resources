"""Shared file formats and SQLite helpers for the songs module."""

import base64
import json
import math
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, TypeGuard

ROOT = Path(__file__).resolve().parents[2]
VERSION = "59.4"
SCHEMA_VERSION = 1
ID_RANGES = {
    "custom_track_id_min": 10001,
    "custom_setting_id_min": 50001,
    "custom_difficulty_id_min": 50001,
    "custom_difficulty_id_max": 89999,
    "custom_goal_reward_id_min": 100001,
}
ENTRY_TABLES = {
    "normal": "normal_live_m",
    "special": "special_live_m",
    "free": "free_live_m",
}
TRACK_TABLE = "live_track_m"
TIME_TABLE = "live_time_m"
SETTING_TABLE = "live_setting_m"
REWARD_TABLE = "live_goal_reward_m"
ROTATION_TABLE = "special_live_rotation_m"
SONG_TABLES = {
    TRACK_TABLE,
    TIME_TABLE,
    SETTING_TABLE,
    REWARD_TABLE,
    ROTATION_TABLE,
    *ENTRY_TABLES.values(),
}
MASTER_TABLES = SONG_TABLES | {
    "live_combo_m",
    "live_unit_reward_lot_m",
    "live_goal_reward_common_m",
    "live_note_score_factor_m",
    "live_cutin_brightness_m",
    "training_mode_m",
    "live_skill_icon_m",
}
MARATHON_IDS = range(90000, 100000)
MARATHON_TOKENS_BY_LP = {5: 5, 10: 10, 15: 16, 25: 27}
REWARD_KEYS = ("live_goal_reward_id", "live_difficulty_id")
TRACK_METADATA = {
    "origin",
    "enabled",
    "archived",
    "live_time",
    "asset_overrides",
    "settings",
}
SETTING_METADATA = {"entries", "missing_beatmaps", "random_chart"}
ENTRY_METADATA = {"mode", "enabled", "goal_rewards"}
CHART_COLUMNS = ("notes_setting_asset", "notes_setting_asset_en")
MAX_ASSET_SIZE = 64 * 1024 * 1024

JsonObject = dict[str, Any]


def require(condition: object, message: str) -> None:
    """Reject invalid input with a user-facing error."""
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> Any:
    """Load JSON with unambiguous object keys and finite literals."""

    def parse_object(pairs: list[tuple[str, Any]]) -> JsonObject:
        result: JsonObject = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key {key!r}")
            result[key] = value
        return result

    def invalid_constant(value: str) -> None:
        raise ValueError(f"Invalid JSON number {value}")

    try:
        return json.loads(
            path.read_bytes(),
            object_pairs_hook=parse_object,
            parse_constant=invalid_constant,
        )
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def json_bytes(value: Any) -> bytes:
    """Encode canonical, readable UTF-8 JSON."""
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        + "\n"
    ).encode()


def write_json(path: Path, value: Any) -> None:
    """Write canonical JSON and create any missing parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def as_object(value: Any, label: str) -> JsonObject:
    """Require a JSON object."""
    if not isinstance(value, dict):
        raise TypeError(f"{label} must be an object")
    return value


def as_array(value: Any, label: str) -> list[Any]:
    """Require a JSON array."""
    if not isinstance(value, list):
        raise TypeError(f"{label} must be an array")
    return value


def is_number(value: Any) -> TypeGuard[int | float]:
    """Recognize finite JSON numbers while excluding booleans."""
    return type(value) is int or (type(value) is float and math.isfinite(value))


def read_repo(root: Path) -> list[str]:
    """Read and validate the repository module list."""
    path = root / "repo.json"
    config = as_object(read_json(path), "repo.json")
    validate_version(config, str(path))
    modules = as_array(config.get("modules"), "modules")
    require(
        modules and all(module in ("songs", "previews", "items", "events") for module in modules),
        "Unknown or empty modules",
    )
    require(len(modules) == len(set(modules)), "Duplicate modules in repo.json")
    return modules


def validate_version(config: JsonObject, label: str) -> None:
    """Check the static resource format and client master versions."""
    version = config.get("schema_version")
    require(
        type(version) is int and version == SCHEMA_VERSION,
        f"{label}: unsupported schema_version",
    )
    require(
        config.get("base_client_version") == VERSION,
        f"{label}: expected base_client_version {VERSION}",
    )


def relative_path(value: Any) -> str:
    """Validate a portable relative path for filesystem and ZIP use."""
    if not isinstance(value, str) or not value:
        raise ValueError(f"Expected a relative path, got {value!r}")
    require(
        all(ord(char) >= 32 and char not in "\\:" for char in value)
        and all(part not in {"", ".", ".."} for part in value.split("/")),
        f"Unsafe relative path {value!r}",
    )
    return value


def contained_path(directory: Path, name: str) -> Path:
    """Resolve a relative path without following symlink components."""
    path = directory
    require(not path.is_symlink(), f"Symbolic links are unsupported: {path}")
    for part in PurePosixPath(relative_path(name)).parts:
        path = path / part
        require(not path.is_symlink(), f"Symbolic links are unsupported: {path}")
    return path


def iter_files(directory: Path) -> list[Path]:
    """Return files in deterministic order, rejecting symlinks."""
    require(not directory.is_symlink(), f"Symbolic links are unsupported: {directory}")
    if not directory.exists():
        return []
    require(directory.is_dir(), f"Expected a directory: {directory}")
    files = []
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), f"Symbolic links are unsupported: {path}")
        if not path.is_dir():
            require(path.is_file(), f"Expected a regular file: {path}")
            files.append(path)
    return files


def quote(identifier: str) -> str:
    """Quote an SQLite identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def open_read_only(path: Path) -> sqlite3.Connection:
    """Open an existing SQLite database without writing to it."""
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def sqlite_schema(
    database: sqlite3.Connection,
) -> list[tuple[str, str, str, str | None]]:
    """Return all schema objects, including implicit indexes."""
    return database.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY rowid"
    ).fetchall()


@dataclass(frozen=True)
class Column:
    """Declared SQLite column information used to validate resource rows."""

    kind: str
    nullable: bool


def table_columns(database: sqlite3.Connection, table: str) -> dict[str, Column]:
    """Return declared column types and nullability in SQL column order."""
    return {
        name: Column(kind.upper(), not (not_null or primary_key))
        for _, name, kind, not_null, _, primary_key in database.execute(
            f"PRAGMA table_info({quote(table)})"
        )
    }


def sqlite_value(value: Any) -> Any:
    """Encode a SQLite value in JSON, including BLOB columns."""
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    return value


def column_value(value: Any, column: Column, label: str) -> Any:
    """Validate a JSON value against its column and return its SQL value."""
    if value is None and column.nullable:
        return None
    if (
        column.kind == "BLOB"
        and isinstance(value, dict)
        and set(value) == {"base64"}
        and isinstance(value["base64"], str)
    ):
        return base64.b64decode(value["base64"], validate=True)
    if column.kind == "INTEGER" and type(value) is int and -(2**63) <= value < 2**63:
        return value
    if column.kind == "TEXT" and isinstance(value, str):
        return value
    if column.kind == "REAL" and is_number(value):
        return float(value)
    raise ValueError(
        f"{label} must be {column.kind}" + (" or null" if column.nullable else "")
    )


def table_rows(database: sqlite3.Connection, table: str) -> list[JsonObject]:
    """Read all rows in primary-key order and encode their SQLite values."""
    columns = table_columns(database, table)
    primary_key = sorted(
        (info[5], info[1])
        for info in database.execute(f"PRAGMA table_info({quote(table)})")
        if info[5]
    )
    order = ", ".join(quote(name) for _, name in primary_key) or "rowid"
    return [
        dict(zip(columns, map(sqlite_value, row), strict=True))
        for row in database.execute(f"SELECT * FROM {quote(table)} ORDER BY {order}")
    ]


def insert_rows(
    database: sqlite3.Connection,
    table: str,
    columns: dict[str, Column],
    rows: list[tuple[Any, ...]],
) -> None:
    """Insert validated rows with bound parameters in declared column order."""
    names = ", ".join(map(quote, columns))
    params = ", ".join("?" for _ in columns)
    database.executemany(
        f"INSERT INTO {quote(table)} ({names}) VALUES ({params})", rows
    )


def verify_databases(
    compiled: Path, reference: Path
) -> tuple[dict[str, int], list[str]]:
    """Compare schema objects and typed row multisets across two databases."""
    counts: dict[str, int] = {}
    differences: list[str] = []
    with (
        closing(open_read_only(compiled)) as built,
        closing(open_read_only(reference)) as source,
    ):
        actual = {
            (kind, name): (table, sql)
            for kind, name, table, sql in sqlite_schema(built)
        }
        expected = {
            (kind, name): (table, sql)
            for kind, name, table, sql in sqlite_schema(source)
        }
        for key in sorted(actual.keys() | expected.keys()):
            if actual.get(key) != expected.get(key):
                differences.append(f"{key[0]} {key[1]}: schema mismatch")
        tables = sorted(
            name for kind, name in actual.keys() & expected.keys() if kind == "table"
        )
        for table in tables:

            def typed_rows(connection: sqlite3.Connection, table: str) -> Counter[Any]:
                return Counter(
                    tuple((type(value), value) for value in row)
                    for row in connection.execute(f"SELECT * FROM {quote(table)}")
                )

            built_rows, source_rows = (
                typed_rows(built, table),
                typed_rows(source, table),
            )
            counts[table] = source_rows.total()
            if built_rows != source_rows:
                missing = (source_rows - built_rows).total()
                extra = (built_rows - source_rows).total()
                differences.append(
                    f"{table}: {missing} missing and {extra} extra/changed rows"
                )
    return counts, differences
