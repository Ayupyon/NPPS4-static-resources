"""Validate item documents, SQLite rows and custom PNG overrides using stdlib."""

import argparse
import collections.abc
import sqlite3
import struct
import sys
import zlib
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from items import common as item_common
from songs import common, validate_songs


def validate_png(content: bytes, *, crop_source: bool = False) -> None:
    """Validate the PNG. Only free-crop originals may exceed the item pixel limits."""
    common.require(
        content.startswith(b"\x89PNG\r\n\x1a\n") and len(content) <= 20 * 1024**2,
        "Expected a PNG image under 20 MiB",
    )
    position = 8
    kinds = []
    compressed = bytearray()
    header = b""
    while position + 12 <= len(content):
        length, kind = struct.unpack_from(">I4s", content, position)
        end = position + 12 + length
        common.require(end <= len(content), "Truncated PNG chunk")
        payload = content[position + 8 : end - 4]
        common.require(
            zlib.crc32(kind + payload) == struct.unpack_from(">I", content, end - 4)[0],
            "Invalid PNG CRC",
        )
        if not kinds:
            common.require(kind == b"IHDR" and length == 13, "Missing PNG IHDR")
            header = payload
            width, height = struct.unpack_from(">II", payload)
            common.require(
                0 < width < 2**31 and 0 < height < 2**31, "Invalid PNG dimensions"
            )
            if not crop_source:
                common.require(max(width, height) <= 8192, "Invalid PNG dimensions")
        validate_png_chunk(kind, payload, kinds, header)
        if kind == b"IDAT":
            compressed.extend(payload)
        common.require(kind != b"IHDR" or not kinds, "Duplicate PNG IHDR")
        kinds.append(kind)
        position = end
        if kind == b"IEND":
            common.require(
                length == 0 and position == len(content) and b"IDAT" in kinds,
                "Invalid PNG IEND or missing IDAT",
            )
            validate_png_pixels(header, bytes(compressed), crop_source=crop_source)
            return
    raise ValueError("Missing PNG IEND")


def validate_png_chunk(
    kind: bytes, payload: bytes, previous: list[bytes], header: bytes
) -> None:
    """Check PNG critical chunks, palette bounds and image-data ordering."""
    common.require(
        all(65 <= character <= 90 or 97 <= character <= 122 for character in kind)
        and not kind[2] & 32,
        "Invalid PNG chunk type",
    )
    common.require(
        kind[0] & 32 or kind in (b"IHDR", b"PLTE", b"IDAT", b"IEND"),
        "Unknown PNG critical chunk",
    )
    depth, color = header[8:10]
    if kind == b"PLTE":
        common.require(
            b"PLTE" not in previous and b"IDAT" not in previous,
            "Invalid PNG palette ordering",
        )
        common.require(
            color not in (0, 4) and 0 < len(payload) <= 768 and len(payload) % 3 == 0,
            "Invalid PNG palette length",
        )
        common.require(
            color != 3 or len(payload) // 3 <= 2**depth,
            "PNG palette exceeds indexed bit depth",
        )
    if kind == b"IDAT":
        common.require(
            color != 3 or b"PLTE" in previous, "Indexed PNG requires PLTE before IDAT"
        )
        common.require(
            b"IDAT" not in previous or previous[-1] == b"IDAT",
            "Nonconsecutive PNG IDAT chunks",
        )
    if kind in (b"cHRM", b"gAMA", b"iCCP", b"sBIT", b"sRGB"):
        common.require(
            b"PLTE" not in previous and b"IDAT" not in previous,
            "Invalid PNG color chunk ordering",
        )
    if kind in (b"bKGD", b"hIST", b"tRNS", b"pHYs", b"sPLT"):
        common.require(b"IDAT" not in previous, "Invalid PNG ancillary chunk ordering")
    if kind == b"hIST" or (color == 3 and kind in (b"bKGD", b"tRNS")):
        common.require(b"PLTE" in previous, "PNG palette must precede dependent chunks")


def _png_blocks(compressed: bytes) -> collections.abc.Iterator[bytes]:
    """Limit both the inflater output and the unconsumed input copied per call."""
    decoder = zlib.decompressobj()
    try:
        for offset in range(0, len(compressed), 65536):
            pending = compressed[offset : offset + 65536]
            while pending:
                block = decoder.decompress(pending, 256 * 1024)
                common.require(not decoder.unused_data, "Invalid PNG pixel stream size")
                pending = decoder.unconsumed_tail
                if block:
                    yield block
    except zlib.error as error:
        raise ValueError("Invalid PNG compressed pixels") from error
    common.require(decoder.eof, "Invalid PNG pixel stream size")


def validate_png_pixels(
    header: bytes, compressed: bytes, *, crop_source: bool = False
) -> None:
    """Check scanline lengths and filters across block and Adam7 pass boundaries."""
    width, height, depth, color, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", header
    )
    depths = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
    common.require(
        color in depths
        and depth in depths[color]
        and compression == 0
        and filtering == 0
        and interlace in (0, 1),
        "Invalid PNG IHDR format",
    )
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    passes = (
        [(0, 0, 1, 1)]
        if interlace == 0
        else [
            (0, 0, 8, 8),
            (4, 0, 8, 8),
            (0, 4, 4, 8),
            (2, 0, 4, 4),
            (0, 2, 2, 4),
            (1, 0, 2, 2),
            (0, 1, 1, 2),
        ]
    )
    rows = []
    for start_x, start_y, step_x, step_y in passes:
        columns = max(0, (width - start_x + step_x - 1) // step_x)
        count = max(0, (height - start_y + step_y - 1) // step_y)
        if columns and count:
            rows.append((1 + (columns * channels * depth + 7) // 8, count))
    if not crop_source:
        expected = sum(size * count for size, count in rows)
        common.require(expected <= 64 * 1024**2, "PNG decoded image exceeds 64 MiB")
    blocks = _png_blocks(compressed)
    block = b""
    for size, count in rows:
        remaining = size * count
        while remaining:
            if not block:
                block = next(blocks, b"")
                common.require(block, "Invalid PNG pixel stream size")
            length = min(len(block), remaining)
            # Each pass ends on a row boundary, so the remainder locates the next filter byte.
            filters = block[remaining % size : length : size]
            common.require(max(filters, default=0) <= 4, "Invalid PNG scanline filter")
            remaining -= length
            block = block[length:]
    common.require(
        not block and not next(blocks, None), "Invalid PNG pixel stream size"
    )


@dataclass
class Catalog:
    """Validated item source and compiled rows."""

    schema: str
    rows: dict[str, list[dict]]
    documents: dict[str, dict[str, dict]]
    assets: dict[str, Path] = field(default_factory=dict)

    def populate(self, database: sqlite3.Connection) -> None:
        database.executescript(self.schema)
        for table, rows in self.rows.items():
            columns = common.table_columns(database, table)
            values = []
            for row in rows:
                common.require(
                    set(row) == set(columns), f"{table}: unexpected or missing columns"
                )
                values.append(
                    tuple(
                        common.column_value(row[name], column, f"{table}.{name}")
                        for name, column in columns.items()
                    )
                )
            common.insert_rows(database, table, columns, values)
        database.commit()


def add_subtables(catalog: Catalog, document: dict, kind: str, identity: int) -> None:
    """Validate owned foreign keys and append item sub-table rows."""
    label = f"{kind}/{identity}"
    add_type = item_common.TABLES[kind][2]
    rows = catalog.rows
    for field_name, subtable in item_common.SUBTABLES.items():
        if field_name not in document:
            continue
        values = (
            document[field_name]
            if field_name == "unit_reinforce_target_units"
            else [document[field_name]]
        )
        common.require(isinstance(values, list), f"{label}: expected sub-table array")
        for row in values:
            common.require(
                row["item_id"] == identity,
                f"{label}: sub-table foreign key mismatch",
            )
            rows[subtable].append(row)
    common.require(
        not document.get("unit_reinforce_target_units") or "unit_reinforce" in document,
        f"{label}: targets require unit_reinforce",
    )
    if expire := document.get("expire"):
        common.require(
            expire["item_id"] == identity and expire["add_type"] == add_type,
            f"{label}: expire foreign key mismatch",
        )
        rows["item_expire_m"].append(expire)


def add_assets(catalog: Catalog, document: dict, path: Path, label: str) -> None:
    """Validate PNG override sources and reject conflicting shared virtual paths."""
    asset_values = {
        value.removeprefix("external/")
        for field_name, value in document["item"].items()
        if field_name in item_common.ICON_FIELDS and value
    }
    for virtual, filename in common.as_object(
        document.get("asset_overrides"), "asset_overrides"
    ).items():
        common.require(
            common.relative_path(virtual).startswith(("assets/", "en/assets/"))
            and virtual.endswith(".png")
            and virtual in asset_values,
            f"{label}: invalid PNG virtual path {virtual}",
        )
        source = common.contained_path(
            path.parent / "assets", common.relative_path(filename)
        )
        common.require(
            source.suffix.lower() == ".png" and source.is_file(),
            f"{label}: missing PNG override {filename}",
        )
        validate_png(source.read_bytes())
        previous = catalog.assets.get(virtual)
        common.require(
            previous is None or previous.read_bytes() == source.read_bytes(),
            f"Conflicting asset override {virtual}",
        )
        catalog.assets[virtual] = source


def assemble(directory: Path) -> Catalog:
    """Read the authoring tree and validate relationships before SQLite insertion."""
    common.iter_files(directory)
    module = common.as_object(
        common.read_json(directory / "module.json"), "items module"
    )
    common.validate_version(module, "items")
    common.require(module.get("module") == "items", "Expected items module")
    for kind in item_common.TABLES:
        common.require(
            module.get(f"{kind}_item_id_min") == item_common.MINIMUM_ID,
            "Invalid custom item ID bounds",
        )
    common.require(
        module.get("protected_general_item_ids") == [2, 3, 4],
        "Invalid protected currency IDs",
    )
    schema = "\n".join(validate_songs.read_ddl(directory / "global/schema.sql"))
    rows = common.as_object(
        common.read_json(directory / "global/static_tables.json"), "static tables"
    )
    catalog = Catalog(schema, rows, {kind: {} for kind in item_common.TABLES})
    with closing(sqlite3.connect(":memory:")) as database:
        database.executescript(schema)
        tables = {
            name
            for kind, name, _, _ in common.sqlite_schema(database)
            if kind == "table"
        }
    owned = set(item_common.SUBTABLES.values()) | {
        value[0] for value in item_common.TABLES.values()
    }
    common.require(set(rows) == tables - owned, "Unexpected static tables")
    for table in sorted(owned):
        rows[table] = []
    global_expires = list(rows["item_expire_m"])
    for kind, (table, key, add_type) in item_common.TABLES.items():
        for path in sorted((directory / kind).glob("*/item.json")):
            document = common.as_object(common.read_json(path), str(path))
            identity = document["item"][key]
            label = f"{kind}/{identity}"
            common.require(
                type(identity) is int
                and identity > 0
                and path.parent.name == str(identity),
                f"{label}: directory ID mismatch",
            )
            common.require(
                document.get("origin") in ("official", "custom")
                and type(document.get("archived")) is bool,
                f"{label}: invalid metadata",
            )
            common.require(
                document["origin"] != "custom" or identity >= item_common.MINIMUM_ID,
                f"{label}: custom ID must be >= 1000001",
            )
            allowed = {"origin", "archived", "item", "asset_overrides", "expire"} | (
                set(item_common.SUBTABLES) if kind == "general" else set()
            )
            common.require(
                not set(document) - allowed, f"{label}: unknown document fields"
            )
            if kind == "general" and identity in item_common.PROTECTED_IDS:
                common.require(
                    document["origin"] == "official"
                    and not document["archived"]
                    and document["item"]["item_category_id"] == identity,
                    f"Protected currency {identity}: invalid key fields or archived",
                )
            if kind == "recovery":
                common.require(
                    document["item"]["recovery_type"] in (1, 2)
                    and document["item"]["recovery_value"] > 0,
                    f"{label}: invalid LP recovery effect",
                )
            rows[table].append(document["item"])
            catalog.documents[kind][str(identity)] = document
            add_subtables(catalog, document, kind, identity)
            add_assets(catalog, document, path, label)
    for row in global_expires:
        kind = {1000: "general", 8000: "recovery"}.get(row["add_type"])
        common.require(
            kind is None or str(row["item_id"]) not in catalog.documents[kind],
            "Owned expire row in global tables",
        )
    for identity in item_common.PROTECTED_IDS:
        common.require(
            str(identity) in catalog.documents["general"],
            f"Protected currency {identity} missing",
        )
    general_ids = {row["item_id"] for row in rows["kg_item_m"]}
    for row in rows["item_exchange_m"]:
        common.require(
            row["next_item_id"] in general_ids and row["amount"] > 0,
            "Invalid item_exchange target or amount",
        )
    return catalog


def validate(directory: Path, report: validate_songs.Report) -> Catalog | None:
    try:
        catalog = assemble(directory)
        with closing(sqlite3.connect(":memory:")) as database:
            catalog.populate(database)
            common.require(
                database.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                "Invalid item SQLite database",
            )
        return catalog
    except validate_songs.INPUT_ERRORS as error:
        report.errors.append(str(error))
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--items-dir", type=Path, default=common.ROOT / "items")
    validate_songs.add_output_options(parser)
    args = parser.parse_args()
    report = validate_songs.Report()
    validate(args.items_dir, report)
    return report.emit(args.format, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
