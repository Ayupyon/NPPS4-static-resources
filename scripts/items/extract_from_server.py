"""Extract the complete 59.4 item master into per-item source documents."""

import argparse
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from items import common as item_common
from songs import common


def extract(server: Path, output: Path) -> None:
    """Stage an item module without replacing existing authoring data."""
    common.require(
        not output.resolve().is_relative_to(server.resolve()),
        "Extraction output must be outside server/",
    )
    target = common.contained_path(output.resolve(), "items")
    common.require(
        not target.exists(), f"Extraction destination already exists: {target}"
    )
    source = server / "data/db/59.4/item.db_"
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".extract-items-", dir=output) as temporary:
        stage = Path(temporary) / "items"
        common.write_json(
            stage / "module.json",
            {
                "schema_version": 1,
                "base_client_version": "59.4",
                "module": "items",
                "general_item_id_min": 1000001,
                "recovery_item_id_min": 1000001,
                "protected_general_item_ids": [2, 3, 4],
            },
        )
        with closing(common.open_read_only(source)) as database:
            schema = common.sqlite_schema(database)
            (stage / "global").mkdir()
            (stage / "global/schema.sql").write_text(
                "\n\n".join(sql.rstrip(";") + ";" for _, _, _, sql in schema if sql)
                + "\n",
                encoding="utf-8",
            )
            owned = set(item_common.SUBTABLES.values()) | {
                value[0] for value in item_common.TABLES.values()
            }
            static = {
                name: common.table_rows(database, name)
                for kind, name, _, _ in schema
                if kind == "table" and name not in owned
            }
            for kind, (table, key, _) in item_common.TABLES.items():
                identities = [
                    row[0]
                    for row in database.execute(
                        f'SELECT "{key}" FROM "{table}" ORDER BY "{key}"'
                    )
                ]
                for identity in identities:
                    common.write_json(
                        stage / kind / str(identity) / "item.json",
                        item_common.document(database, kind, identity),
                    )
                print(f"Extracted {len(identities)} {kind} items")
            static["item_expire_m"] = [
                row
                for row in static["item_expire_m"]
                if not any(
                    row["add_type"] == add_type
                    and database.execute(
                        f'SELECT 1 FROM "{table}" WHERE "{key}" = ?', (row["item_id"],)
                    ).fetchone()
                    for table, key, add_type in item_common.TABLES.values()
                )
            ]
            common.write_json(stage / "global/static_tables.json", static)
        stage.rename(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--server-dir", type=Path, default=common.ROOT.parent / "server"
    )
    parser.add_argument("--out-dir", type=Path, default=common.ROOT)
    args = parser.parse_args()
    extract(args.server_dir, args.out_dir)


if __name__ == "__main__":
    main()
