"""Check the published editor constraints and representative admin changes."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from units import validate_overrides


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

    def test_invalid(self):
        for key in ("skill.1.5", "skill.1.2", "skill.17.0", "skill.1.1", "unknown"):
            with self.assertRaises(ValueError):
                self.check({key: 101})
        with self.assertRaises(ValueError):
            self.check({}, skillTemplate={"sid": 29, "effect": 5, "trigger": 3})
