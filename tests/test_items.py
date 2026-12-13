"""Item extraction, lossless compilation, protection and asset regression tests."""

import base64
import copy
import hashlib
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import unittest
import zipfile
import zlib
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import item_png_fixtures

from items import build_items, extract_from_server, validate_items
from previews import extract_official_previews
from songs import build_songs, common, validate_songs

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT.parent / "server/data/db/59.4/item.db_"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAACCAIAAADwyuo0AAAAC0lEQVR4nGNgwAUAABoAAbw84EEAAAAASUVORK5CYII="
)


class ItemsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = self.enterContext(TemporaryDirectory())
        self.root = Path(self.temporary)
        self.items = self.root / "items"
        shutil.copytree(ROOT / "items", self.items)
        self.server = self.root / "server"
        self.reference = self.server / "data/db/59.4/item.db_"
        self.reference.parent.mkdir(parents=True)
        if REFERENCE.is_file():
            shutil.copyfile(REFERENCE, self.reference)
        else:
            # Standalone static-resources CI has no server submodule.
            catalog = validate_items.assemble(self.items)
            with closing(sqlite3.connect(self.reference)) as database:
                catalog.populate(database)

    def validate(self):
        report = validate_songs.Report()
        catalog = validate_items.validate(self.items, report)
        return catalog, report.errors

    def read(self, kind="general", identity=1):
        return common.read_json(self.items / kind / str(identity) / "item.json")

    def write(self, document, kind="general", identity=1):
        common.write_json(self.items / kind / str(identity) / "item.json", document)

    def test_extraction_and_round_trip_all_tables(self):
        output = self.root / "extracted"
        extract_from_server.extract(self.server, output)
        self.assertEqual(len(list((output / "items/general").glob("*/item.json"))), 582)
        self.assertEqual(len(list((output / "items/recovery").glob("*/item.json"))), 47)
        report = validate_songs.Report()
        catalog = validate_items.validate(output / "items", report)
        self.assertEqual(report.errors, [])
        assert catalog is not None
        database = self.root / "item.db_"
        with closing(sqlite3.connect(database)) as connection:
            catalog.populate(connection)
        counts, differences = common.verify_databases(database, self.reference)
        self.assertEqual(len(counts), 22)
        self.assertEqual(differences, [])
        with self.assertRaisesRegex(ValueError, "already exists"):
            extract_from_server.extract(self.server, output)

    def test_deterministic_bundle_and_db_client_package(self):
        bundles = []
        for seed in ("1", "2"):
            stage = self.root / f"seed-{seed}"
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "scripts/items/build_items.py"),
                    "--items-dir",
                    str(self.items),
                    "--out-dir",
                    str(stage),
                    "--revision",
                    "test",
                    "--verify-against-db",
                    str(self.reference),
                ],
                env=dict(
                    os.environ, PYTHONHASHSEED=seed, SOURCE_DATE_EPOCH="1765584000"
                ),
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            bundles.append(
                hashlib.sha256((stage / "items-bundle.zip").read_bytes()).hexdigest()
            )
            with zipfile.ZipFile(stage / "items-bundle.zip") as archive:
                names = archive.namelist()
                self.assertIn("item.db_", names)
                self.assertIn("assets_manifest.json", names)
                self.assertFalse(any("item_assets_" in path for path in names))
                package = next(path for path in names if "item_db_" in path)
            with zipfile.ZipFile(stage / "items" / package) as archive:
                self.assertEqual(archive.namelist(), ["db/item/item.db_"])
                self.assertEqual(
                    archive.read("db/item/item.db_"),
                    (stage / "items/item.db_").read_bytes(),
                )
        self.assertEqual(*bundles)

    def test_custom_id_boundary_and_directory_identity(self):
        document = self.read()
        document["origin"] = "custom"
        self.write(document)
        self.assertIn("custom ID", " ".join(self.validate()[1]))
        original = copy.deepcopy(document)
        original["origin"] = "official"
        self.write(original)
        document["item"]["item_id"] = 1000001
        self.write(document, identity=1000001)
        self.write(self.read("recovery", 1), kind="recovery", identity=2)
        self.assertIn("directory ID mismatch", " ".join(self.validate()[1]))

    def test_protected_currency_cannot_be_removed_archived_or_recategorized(self):
        for identity in (2, 3, 4):
            original = self.read(identity=identity)
            for field, value in (
                ("archived", True),
                ("origin", "custom"),
                ("item_category_id", 1),
            ):
                document = copy.deepcopy(original)
                if field == "item_category_id":
                    document["item"][field] = value
                else:
                    document[field] = value
                self.write(document, identity=identity)
                self.assertTrue(self.validate()[1])
            path = self.items / "general" / str(identity) / "item.json"
            path.unlink()
            self.assertIn("Protected currency", " ".join(self.validate()[1]))
            self.write(original, identity=identity)

    def test_subtable_schema_ownership_and_exchange_targets(self):
        for field, value, message in (
            ("buff", {"item_id": 2}, "foreign key"),
            (
                "expire",
                {"item_id": 1, "add_type": 8000, "expire_date": "2027/1/1"},
                "foreign key",
            ),
            (
                "unit_reinforce_target_units",
                [{"item_id": 1, "unit_id": 1}],
                "require unit_reinforce",
            ),
            (
                "item_exchange",
                {
                    "item_id": 1,
                    "next_item_id": 9999999,
                    "amount": 1,
                    "game_coin_amount": 0,
                },
                "exchange",
            ),
        ):
            document = self.read()
            document[field] = value
            self.write(document)
            self.assertIn(message, " ".join(self.validate()[1]))
            document.pop(field)
            self.write(document)
        document = self.read()
        document["item"]["name"] = 3
        self.write(document)
        self.assertIn("must be TEXT", " ".join(self.validate()[1]))

    def test_custom_png_manifest_client_package_and_invalid_assets(self):
        document = self.read()
        document["origin"] = "custom"
        document["item"]["item_id"] = 1000001
        virtual = "assets/image/item/custom_icon.png"
        document["item"]["icon_image_asset"] = virtual
        document["asset_overrides"] = {virtual: "icon.png"}
        self.write(document, identity=1000001)
        assets = self.items / "general/1000001/assets"
        assets.mkdir()
        (assets / "icon.png").write_bytes(PNG)
        catalog, errors = self.validate()
        self.assertEqual(errors, [])
        assert catalog is not None
        stage = self.root / "build"
        stage.mkdir()
        build_items.build(stage, catalog, build_songs.BuildInfo("test", "fixed", None))
        manifest = common.read_json(stage / "items/assets_manifest.json")["assets"]
        self.assertIn(virtual, manifest)
        package = next((stage / "items/client/update").glob("item_assets_*.zip"))
        with zipfile.ZipFile(package) as archive:
            self.assertEqual(archive.read(virtual), PNG)
        for data in (b"not png", PNG[:-3], PNG[:20] + b"bad" + PNG[23:]):
            (assets / "icon.png").write_bytes(data)
            self.assertTrue(self.validate()[1])
        (assets / "icon.png").write_bytes(PNG)
        document["asset_overrides"][virtual] = "../icon.png"
        self.write(document, identity=1000001)
        self.assertIn("Unsafe relative path", " ".join(self.validate()[1]))

    def test_official_item_preview_targets_and_custom_exclusion(self):
        targets = extract_official_previews.collect_targets(self.root)
        self.assertIn(self.read()["item"]["image_asset"], targets["covers"])
        self.assertIn(
            self.read("recovery", 1)["item"]["small_asset"], targets["covers"]
        )
        document = self.read()
        document["origin"] = "custom"
        document["item"]["image_asset"] = "assets/image/item/custom.png"
        self.write(document)
        self.assertNotIn(
            "assets/image/item/custom.png",
            extract_official_previews.collect_targets(self.root)["covers"],
        )

    def test_png_pixels_and_schema_commands_are_validated(self):
        content = bytearray(PNG)
        position = 8
        while content[position + 4 : position + 8] != b"IDAT":
            position += struct.unpack_from(">I", content, position)[0] + 12
        length = struct.unpack_from(">I", content, position)[0]
        content[position + 8 : position + 8 + length] = b"x" * length
        struct.pack_into(
            ">I",
            content,
            position + 8 + length,
            zlib.crc32(content[position + 4 : position + 8 + length]),
        )
        with self.assertRaisesRegex(ValueError, "compressed pixels"):
            validate_items.validate_png(bytes(content))
        schema = self.items / "global/schema.sql"
        schema.write_text(schema.read_text() + "\nDELETE FROM kg_item_m;\n")
        self.assertIn("Unexpected schema statement", " ".join(self.validate()[1]))

    def test_symlink_asset_and_invalid_recovery_effect_are_rejected(self):
        document = self.read("recovery", 1)
        document["item"]["recovery_value"] = 0
        self.write(document, kind="recovery", identity=1)
        self.assertIn("invalid LP recovery effect", " ".join(self.validate()[1]))
        document["item"]["recovery_value"] = 50
        self.write(document, kind="recovery", identity=1)
        (self.items / "general/link").symlink_to(
            self.items / "general/1", target_is_directory=True
        )
        self.assertIn("Symbolic links", " ".join(self.validate()[1]))

    def test_indexed_png_chunk_regressions(self):
        valid, invalid = item_png_fixtures.indexed_cases()
        for name, content in valid.items():
            with self.subTest(name=name):
                validate_items.validate_png(content)
        for name, content in invalid.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_items.validate_png(content)
