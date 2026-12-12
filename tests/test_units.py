"""Regression checks for the 59.4 searchable card index."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import unittest
import zipfile
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from songs import common, validate_songs
from units import validate_units


class UnitsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.units = self.root / "units"
        shutil.copytree(common.ROOT / "units", self.units)
        self.table = self.units / "cards.csv"
        with self.table.open(encoding="utf8", newline="") as f:
            self.rows = list(csv.DictReader(f))

    def reject(self, message):
        with self.table.open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=validate_units.FIELDS)
            writer.writeheader()
            writer.writerows(self.rows)
        report = validate_songs.Report()
        self.assertIsNone(validate_units.validate(self.units, report))
        self.assertIn(message, str(report.errors))

    def test_coverage(self):
        self.assertIn("units", common.read_repo(common.ROOT))
        report = validate_songs.Report()
        self.assertIsNotNone(validate_units.validate(self.units, report), report.errors)
        cards = {r["unit_number"]: r for r in self.rows}
        self.assertEqual(len(cards), 4003)
        self.assertEqual(cards["127"]["unit_id"], "132")
        self.assertEqual(cards["132"]["unit_id"], "136")
        self.assertEqual(cards["3881"]["unit_id"], "3989")
        self.assertEqual(cards["3881"]["card_type"], "3")
        self.assertEqual(cards["2876"]["subunit"], "R3BIRTH")
        self.assertEqual(cards["3911"]["subunit"], "5yncri5e!")
        self.assertEqual(cards["2327"]["original_subunit"], "")
        self.assertEqual(cards["2327"]["subunit"], "Printemps")
        self.assertEqual(cards["1"]["subunit"], "A・ZU・NA")
        self.assertEqual(cards["1753"]["subunit"], "")
        self.assertEqual(cards["500001"]["subunit"], "")
        self.assertEqual(
            Counter(r["subunit_source"] for r in self.rows),
            dict(
                master=3198,
                official=162,
                alternate=90,
                transfer_identity=15,
                transfer=366,
                support=157,
                other_group=13,
                group_card=2,
            ),
        )

    def test_duplicate_number(self):
        self.rows[1]["unit_number"] = self.rows[0]["unit_number"]
        self.reject("duplicate or unordered unit_number")

    def test_duplicate_id(self):
        self.rows[1]["unit_id"] = self.rows[0]["unit_id"]
        self.reject("duplicate unit_id")

    def test_swapped_ids(self):
        a, b = self.rows[:2]
        a["unit_id"], b["unit_id"] = b["unit_id"], a["unit_id"]
        self.reject("identities differ")

    def test_incorrect_assignment(self):
        self.rows[0]["subunit"] = "BiBi"
        self.reject("supplemental membership mismatch")

    def test_do_not_assign_group_cards(self):
        self.rows[1752]["subunit"] = "BiBi"
        self.reject("expected group_card")

    def test_preserve_master(self):
        self.rows[126]["original_subunit"] = ""
        self.reject("master subunit disagrees")

    def test_repeatable_release(self):
        config = common.read_json(common.ROOT / "repo.json")
        config["modules"] = ["units"]
        common.write_json(self.root / "repo.json", config)
        output = self.root / "dist"

        def build():
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(common.ROOT / "scripts/build.py"),
                    "--repo-dir",
                    str(self.root),
                    "--revision",
                    "units-test",
                ],
                check=True,
                capture_output=True,
            )
            return json.loads((output / "manifest.json").read_bytes())["modules"][
                "units"
            ]

        module = build()
        self.assertEqual(module, build())
        bundle = output / "units-bundle.zip"
        self.assertEqual(module["bundle"], bundle.name)
        self.assertEqual(
            module["sha256"], hashlib.sha256(bundle.read_bytes()).hexdigest()
        )
        with zipfile.ZipFile(bundle) as archive:
            self.assertEqual(archive.namelist(), ["cards.csv", "module.json"])
            for name in archive.namelist():
                self.assertEqual(archive.read(name), (self.units / name).read_bytes())
