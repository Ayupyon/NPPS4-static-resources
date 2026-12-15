"""Check the published editor constraints and representative admin changes."""

import base64
import hashlib
import json
import tempfile
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import item_png_fixtures
from items import validate_items
from units import validate_custom, validate_overrides


class MemberOverrides(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads(
            (ROOT / "units/editor-rules.json").read_text(encoding="utf-8")
        )

    def check(self, fields, **extra):
        row = {"unitId": 132, "changes": fields, **extra}
        doc = {
            "base_client_version": "59.4",
            "schema_version": 1,
            "overrides": {"132": row},
        }
        validate_overrides.validate_document(doc, self.rules)

    def test_snapshot(self):
        self.assertEqual(len(self.rules["units"]), 4003)
        self.assertEqual(len(self.rules["skills"]), 2955)
        self.assertTrue((ROOT / "units/overrides.json").is_file())
        validate_overrides.validate(ROOT)
        self.check({"skill.16.3": 5.5, "extra.0": 9, "stat.1": 5000})
        self.check(
            {"skill.8.2": 6}, skillTemplate={"sid": 29, "effect": 9, "trigger": 3}
        )
        self.check(
            {},
            growth={
                "mode": "manual",
                "curve": 2,
                "levels": [1, 500],
                "edits": {"manual.500.2": "2"},
            },
        )

    def test_free_crop_streaming_validation(self):
        for width, height in ((10000, 11), (11, 10000), (4096, 4096)):
            source = item_png_fixtures.rgba_png(width, height)
            validate_items.validate_png(source, crop_source=True)
            with self.assertRaises(ValueError):
                validate_items.validate_png(source)
        with self.assertRaisesRegex(ValueError, "scanline filter"):
            validate_items.validate_png(
                item_png_fixtures.rgba_png(9000, 33, last_filter=5), crop_source=True
            )

    def test_custom_art_and_parameters(self):
        image = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAQAAAACCAIAAADwyuo0AAAAC0lEQVR4nGNgwAUAABoAAbw84EEAAAAASUVORK5CYII="
        )
        doc = json.loads((ROOT / "units/custom.json").read_text(encoding="utf-8"))
        card = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAgAAAALQAQAAAADOPfV4AAAARElEQVR4nO3BMQEAA"
            "ADCoPVPbQsvoAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
            "AAAAAAAHgYttAAAdHeXWsAAAAASUVORK5CYII="
        )
        row = {
            "name": "Custom",
            "title": "",
            "baseId": 72,
            "rarity": "UR",
            "color": "Smile",
            "awakenedOnly": False,
            "sid": 29,
            "skillName": "",
            "lead": 1,
            "bonusTag": 4,
            "bonusColor": 1,
            "growth": {
                "mode": "manual",
                "curve": 2,
                "levels": [1, 500],
                "edits": {"manual.9.2": "7"},
            },
            "changes": {"skill.8.2": 6, "extra.0": 4},
            "art": {"main": hashlib.sha256(image).hexdigest()},
        }
        doc["members"] = {"1000001": row}
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "custom-rules.json").write_bytes(
                (ROOT / "units/custom-rules.json").read_bytes()
            )
            path = directory / "custom/1000001/main.png"
            path.parent.mkdir(parents=True)
            path.write_bytes(image)

            def check():
                (directory / "custom.json").write_text(
                    json.dumps(doc), encoding="utf-8"
                )
                validate_custom.validate(directory, self.rules)

            check()
            frame = {
                "mode": "crop",
                "zoom": 150,
                "x": 1,
                "y": 0.25,
                "rendered": hashlib.sha256(card).hexdigest(),
            }
            path.with_name("main-crop.png").write_bytes(card)
            large = item_png_fixtures.rgba_png(9000, 2000)
            path.write_bytes(large)
            doc["members"]["1000001"] = row | {
                "art": {"main": hashlib.sha256(large).hexdigest()},
                "frames": {"main": frame},
            }
            check()
            path.write_bytes(image)
            doc["members"]["1000001"] = row | {"frames": {"main": frame}}
            check()
            for invalid_frames in (
                {"main": {"mode": "fixed"}},
                {"awakened": frame},
                {"main": frame | {"x": -0.5}},
                {"main": frame | {"zoom": 501}},
                {"main": frame | {"rendered": "x"}},
                {"main": frame | {"y": True}},
            ):
                doc["members"]["1000001"] = row | {"frames": invalid_frames}
                with self.assertRaises(ValueError):
                    check()
            path.with_name("main-crop.png").write_bytes(image)
            doc["members"]["1000001"] = row | {
                "frames": {"main": frame | {"rendered": row["art"]["main"]}}
            }
            with self.assertRaises(ValueError):
                check()
            path.with_name("main-crop.png").unlink()
            box = row | {"kind": 5, "baseId": 1336, "awakenedOnly": True}
            practice = row | {
                "kind": 4,
                "baseId": 390,
                "color": "All",
                "sid": 500,
                "lead": 0,
                "bonusTag": 0,
                "changes": {},
                "growth": {"mode": "original", "curve": 1, "levels": [1], "edits": {}},
            }
            costume = practice | {
                "kind": 6,
                "baseId": 2972,
                "color": "Smile",
                "awakenedOnly": True,
                "sid": 0,
            }
            arena = costume | {"kind": 7, "baseId": 3095, "awakenedOnly": False}
            for valid in (box, practice, costume, arena):
                doc["members"]["1000001"] = valid
                check()
            for invalid in (
                box | {"awakenedOnly": False},
                box | {"kind": 1},
                practice | {"sid": 29},
                costume | {"lead": 1},
                arena | {"sid": 500},
                arena | {"awakenedOnly": True},
            ):
                doc["members"]["1000001"] = invalid
                with self.assertRaises(ValueError):
                    check()
            for bad in (
                {"baseId": 69},
                {"changes": {"skill.8.1": 101}},
                {"art": {"other": "x"}},
                {"bonusTag": 59},
            ):
                doc["members"]["1000001"] = row | bad
                with self.assertRaises(ValueError):
                    check()
            doc["members"]["1000001"] = row
            path.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                check()

    def test_invalid(self):
        for key in ("skill.1.5", "skill.1.2", "skill.17.0", "skill.1.1", "unknown"):
            with self.assertRaises(ValueError):
                self.check({key: 101})
        with self.assertRaises(ValueError):
            self.check({}, skillTemplate={"sid": 29, "effect": 5, "trigger": 3})
