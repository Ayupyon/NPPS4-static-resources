"""Unit coverage for schedule pinning and native resource rendering."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from events import artwork, release
from previews import klab_images


class EventRelease(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.report = SimpleNamespace(errors=[])
        self.schedule = self.root / "schedule.json"
        self.schedule.write_text(
            json.dumps(dict(schema_version=1, next_event_id=103, entries={}))
        )

    def test_editor_changes_never_affect_empty_release(self):
        before = release.validate(self.root, self.report)
        (self.root / "config.json").write_text('{"templates":{"custom":{}}}')
        after = release.validate(self.root, self.report)
        self.assertFalse(self.report.errors)
        self.assertEqual(before, after)
        self.assertEqual(json.loads(after["schedule.json"])["events"], [])

    def test_unsupported_mode_and_unsafe_identity(self):
        for identity in ("a" * 32, "../escape"):
            item = dict(
                state="published", kind="adventure_stroll", event_id=103, revision=1
            )
            self.schedule.write_text(
                json.dumps(
                    dict(schema_version=1, next_event_id=104, entries={identity: item})
                )
            )
            self.report.errors.clear()
            release.validate(self.root, self.report)
            self.assertTrue(self.report.errors)

    def test_client_texture_round_trip(self):
        from PIL import Image

        members = artwork.texture(
            "assets/banner.png", Image.new("RGBA", (64, 32), (23, 45, 67, 255))
        )

        def decode(name):
            return klab_images.decrypt(name, members[name])

        name = "assets/banner.png.imag"
        raster = klab_images.decode_members(
            name, decode(name), lambda target: [decode(target)]
        )
        self.assertEqual((raster.width, raster.height), (64, 32))
        self.assertEqual(raster.pixels[:4], bytes([23, 45, 67, 255]))
