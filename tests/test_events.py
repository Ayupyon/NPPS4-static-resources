"""Check shared event data without building a browser or connecting to GitHub."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from events import rewards
from items import common


class EventData(unittest.TestCase):
    def test_shared_store(self):
        doc = json.loads((ROOT / "events/config.json").read_text("utf-8"))
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["base_client_version"], "59.4")
        self.assertIsInstance(doc["templates"], dict)
        for key, event in doc["events"].items():
            self.assertRegex(key, r"^[a-f0-9]{32}$")
            for i, name in enumerate(("banner", "background")):
                path = f"events/definitions/{key}/assets/{name}.png"
                self.assertEqual(event["art"][i], path)
                self.assertTrue((ROOT / path).is_file())

    def test_reference_tables(self):
        items = set()
        for kind, (_, column, _) in common.TABLES.items():
            for path in (ROOT / "items" / kind).glob("*/item.json"):
                doc = json.loads(path.read_text("utf-8"))
                if not doc["archived"]:
                    items.add(f"{kind}:{doc['item'][column]}")
        _, cases = rewards.load_rewards(ROOT / "events/rewards", items)
        counts = [sum(key.startswith(f"{i}-") for key in cases) for i in range(6)]
        self.assertEqual(counts, [7, 6, 6, 6, 6, 2])
        self.assertFalse(any(key.endswith("-2") for key in cases))
        self.assertEqual(sum(len(tab["pt"]) for tab in cases.values()), 2267)
        self.assertEqual(sum(len({tuple(r[:2]) for r in tab["rank"]}) for tab in cases.values()), 244)
        self.assertTrue(all(tab["rank"][-1][1] == 1000000 for tab in cases.values()))

    def test_bad_rows_are_rejected(self):
        for rows in (
            [[1, 10, "s1", 2], [10, 20, "s1", 1]],
            [[1, 10, "s1", 1], [1, 10, "s1", 2]],
            [[1, 10, "s1", 0]],
            [[1, 10, "s1", 1], [11, 20, "s2", 1]],
            [[1, 10, "s1", 1], [11, 20, "general:9999999", 1]],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                rewards.validate_rows(rows, True, {"s1"}, set(), 8)
