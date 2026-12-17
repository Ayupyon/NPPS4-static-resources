"""Check the standalone event authoring tool without a live game server."""

import base64
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from events import build_editor, rewards


class EventEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.output = Path(directory.name) / "event-editor.html"
        build_editor.build(ROOT, cls.output)
        cls.page = cls.output.read_text(encoding="utf-8")
        cls.data = json.loads(re.search(r'id="resources">(.+?)</script>', cls.page)[1])

    def test_repository_inputs(self):
        resources = self.data
        ids = {t[0] for t in resources["tracks"]}
        self.assertIn(1, ids)
        self.assertIn(16, resources["dailyTracks"])
        self.assertTrue(set(resources["dailyTracks"]) <= ids)
        self.assertTrue(all(t[5] for t in resources["tracks"]))
        self.assertTrue(all(t[4] in resources["trackImages"] for t in resources["tracks"] if t[4]))
        self.assertEqual(len(resources["cardRows"]), 4003)
        self.assertEqual({str(c[0]) for c in resources["cardRows"]}, set(resources["iconPaths"]))
        items = {(row[0], row[1]) for row in resources["itemSeed"]}
        self.assertEqual(len(items), len(resources["itemSeed"]))
        self.assertIn(("recovery", 1), items)
        self.assertIn(("general", 1), items)

    def test_all_imports_travel_with_the_page(self):
        downloads = self.data["rewardDownloads"]
        self.assertEqual(len(downloads), 12)
        for group in build_editor.GROUPS:
            csv = base64.b64decode(downloads[group + ".csv"].split(",")[1]).decode("utf-8-sig")
            self.assertIn(group, csv)
            blob = base64.b64decode(downloads[group + ".xlsx"].split(",")[1])
            with zipfile.ZipFile(BytesIO(blob)) as book:
                self.assertIn("xl/workbook.xml", book.namelist())

    def test_japanese_schedules(self):
        cases = self.data["jpRewards"]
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

    def test_safe_document_embedding(self):
        self.assertNotIn("</script>", build_editor.embed(["</script>"]))
        self.assertNotIn("NPPS4-work/", self.page)
        self.assertNotIn("outputs/", self.page)
        self.assertNotIn("/* EDITOR_JS */", self.page)
        member = json.loads(re.search(r'id="member-library-data">(.+?)</script>', self.page)[1])
        self.assertIn("npps4-focus-ready", member)
        self.assertIn("eventFocusPick", member)
        self.assertNotIn("/* PICKER_JS */", member)

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for the browser logic check")
    def test_apply_and_match_in_editor(self):
        script = ROOT / "tests/check_event_editor.cjs"
        subprocess.run(["node", str(script), str(self.output)], check=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
