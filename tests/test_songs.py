"""Unit and CLI smoke tests using a small, self-contained server fixture."""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from songs import build_songs, common, extract_from_server, validate_songs

SCHEMA = """
CREATE TABLE live_track_m (
    live_track_id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_en TEXT,
    name_kana TEXT NOT NULL, name_kana_en TEXT, member_category INTEGER NOT NULL,
    member_tag_id INTEGER NOT NULL, unit_type_id INTEGER, title_asset TEXT NOT NULL,
    title_asset_en TEXT, sound_asset TEXT NOT NULL, release_tag TEXT,
    _encryption_release_id INTEGER
);
CREATE TABLE live_time_m (live_track_id INTEGER PRIMARY KEY, live_time REAL NOT NULL);
CREATE TABLE live_setting_m (
    live_setting_id INTEGER PRIMARY KEY, live_track_id INTEGER NOT NULL,
    notes_setting_asset TEXT NOT NULL, notes_setting_asset_en TEXT,
    s_rank_combo INTEGER NOT NULL, ac_flag INTEGER NOT NULL,
    difficulty INTEGER NOT NULL, lane_count INTEGER NOT NULL, swing_flag INTEGER NOT NULL
);
CREATE TABLE normal_live_m (
    live_difficulty_id INTEGER PRIMARY KEY, live_setting_id INTEGER NOT NULL,
    capital_type INTEGER NOT NULL, capital_value INTEGER NOT NULL
);
CREATE TABLE special_live_m (
    live_difficulty_id INTEGER PRIMARY KEY, live_setting_id INTEGER NOT NULL,
    capital_type INTEGER NOT NULL, capital_value INTEGER NOT NULL
);
CREATE TABLE free_live_m (
    live_difficulty_id INTEGER PRIMARY KEY, live_setting_id INTEGER NOT NULL,
    random_flag INTEGER NOT NULL
);
CREATE TABLE live_goal_reward_m (
    live_goal_reward_id INTEGER PRIMARY KEY, live_difficulty_id INTEGER NOT NULL,
    live_goal_type INTEGER NOT NULL, rank INTEGER NOT NULL, amount INTEGER NOT NULL
);
CREATE INDEX reward_difficulty ON live_goal_reward_m (live_difficulty_id);
CREATE TABLE special_live_rotation_m (
    rotation_group_id INTEGER NOT NULL, live_difficulty_id INTEGER NOT NULL,
    base_date TEXT NOT NULL, PRIMARY KEY (rotation_group_id, base_date)
);
"""
ROWS = """
INSERT INTO live_track_m VALUES (
    1, '曲', 'Song', 'キョク', NULL, 1, 4, NULL, 'assets/image/title.png', NULL,
    'assets/sound/music/song.ogg', 'release', 17
);
INSERT INTO live_time_m VALUES (1, 12.5);
INSERT INTO live_setting_m VALUES (2, 1, 'ja.json', 'en.json', 1, 0, 4, 9, 0);
INSERT INTO normal_live_m VALUES (3, 2, 1, 5);
INSERT INTO special_live_m VALUES (4, 2, 1, 10);
INSERT INTO free_live_m VALUES (5, 2, 0);
INSERT INTO live_goal_reward_m VALUES (9, 99, 1, 1, 2);
INSERT INTO special_live_rotation_m VALUES (1, 4, '2020-01-02'), (1, 99, '2020-01-03');
"""
PATCH = {
    "schema_version": 1,
    "client_master_version": "59.4",
    "operations": {
        "live_goal_reward_m": {
            "remove_exact_rows": [],
            "insert_rows": [
                {
                    "live_goal_reward_id": 6,
                    "live_difficulty_id": 3,
                    "live_goal_type": 1,
                    "rank": 1,
                    "amount": 4,
                }
            ],
        },
        "special_live_rotation_m": {
            "remove_exact_rows": [
                {
                    "rotation_group_id": 1,
                    "live_difficulty_id": 99,
                    "base_date": "2020-01-03",
                }
            ],
            "insert_rows": [],
        },
    },
}
NOTE = {
    "timing_sec": 0,
    "notes_attribute": 1,
    "notes_level": 1,
    "effect": 1,
    "effect_value": 0,
    "position": 5,
}


CHART = [NOTE | {"timing_sec": index} for index in range(10)]


class SongsTest(unittest.TestCase):
    """Exercise the CLI and validation against a portable SQLite fixture."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.server = self.directory / "server"
        self.repo = self.directory / "repo"
        self.songs = self.repo / "songs"
        self.track = self.songs / "tracks/00001/track.json"
        self.db = self.server / "data/db/59.4/live.db_"
        self.db.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.db)) as database:
            database.executescript(SCHEMA + ROWS)
            for name in common.MASTER_TABLES - common.SONG_TABLES:
                database.execute(
                    f"CREATE TABLE {common.quote(name)} (id INTEGER PRIMARY KEY)"
                )
        common.write_json(
            self.server / "resources/master-overlays/live-59.4.json", PATCH
        )
        for name in ("ja.json", "en.json", "extra.json"):
            common.write_json(self.server / "resources/beatmaps" / name, CHART)

    def cli(
        self, command: str, *arguments: str | Path
    ) -> subprocess.CompletedProcess[str]:
        """Run a script with stable build timestamps."""
        return subprocess.run(
            [
                sys.executable,
                str(common.ROOT / "scripts" / command),
                *map(str, arguments),
            ],
            check=False,
            capture_output=True,
            text=True,
            env=os.environ | {"SOURCE_DATE_EPOCH": "0"},
        )

    def extract(self):
        """Extract the fixture through the public command line."""
        result = self.cli(
            "songs/extract_from_server.py",
            "--server-dir",
            self.server,
            "--out-dir",
            self.repo,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def add_custom_track(
        self, track_id: int, setting_id: int, difficulty_id: int
    ) -> Path:
        """Add a custom track with one entry and an omitted reward ID."""
        track = common.read_json(self.track)
        track.update(live_track_id=track_id, origin="custom")
        setting = track["settings"][0]
        entry = setting["entries"][0]
        entry.update(live_setting_id=setting_id, live_difficulty_id=difficulty_id)
        del entry["goal_rewards"][0]["live_goal_reward_id"]
        setting.update(
            live_track_id=track_id,
            live_setting_id=setting_id,
            entries=[entry],
            notes_setting_asset_en=None,
        )
        folder = self.songs / "tracks" / f"{track_id:05d}"
        common.write_json(folder / "charts/ja.json", CHART)
        path = folder / "track.json"
        common.write_json(path, track)
        return path

    def assert_invalid(self, message: str) -> validate_songs.Report:
        """Assert that validation rejects the current fixture for a specific reason."""
        report = validate_songs.Report()
        self.assertIsNone(validate_songs.validate(self.songs, report))
        self.assertTrue(any(message in error for error in report.errors), report.errors)
        return report

    def test_publish_random_variant_and_reject_incompatible_source(self):
        self.extract()
        track = common.read_json(self.track)
        variant = {"enabled": True, "stage_level": 11, "algorithm": "sm-new-random-v2"}
        track["settings"][0]["random_chart"] = variant
        common.write_json(self.track, track)
        result = self.cli("build.py", "--repo-dir", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        out = self.repo / "dist"
        manifest = common.read_json(out / "manifest.json")["modules"]["songs"]
        with zipfile.ZipFile(out / manifest["bundle"]) as archive:
            data = json.loads(archive.read("catalog_meta.json"))
            self.assertEqual(data["random_charts"], {"2": variant})
        common.write_json(self.track.parent / "charts/en.json", [NOTE] * 3)
        report = validate_songs.Report()
        validate_songs.validate(self.songs, report)
        self.assertIn("incompatible random chart", str(report.errors))

    def test_cli_round_trip(self):
        original = self.db.read_bytes()
        self.extract()
        self.assertEqual(original, self.db.read_bytes())
        self.assertEqual(
            self.cli("validate.py", "--repo-dir", self.repo, "--strict").returncode, 0
        )

        reference = self.directory / "reference.db_"
        reference.write_bytes(original)
        with closing(sqlite3.connect(reference)) as database, database:
            database.execute("INSERT INTO live_goal_reward_m VALUES (6, 3, 1, 1, 4)")
            database.execute(
                "DELETE FROM special_live_rotation_m WHERE live_difficulty_id=99"
            )
        result = self.cli(
            "build.py", "--repo-dir", self.repo, "--verify-against-db", reference
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        out = self.repo / "dist"
        manifest = common.read_json(out / "manifest.json")["modules"]["songs"]
        bundle = out / manifest["bundle"]
        self.assertEqual(
            manifest["sha256"], hashlib.sha256(bundle.read_bytes()).hexdigest()
        )
        with zipfile.ZipFile(bundle) as archive:
            self.assertIsNone(archive.testzip())
            for name in ("ja.json", "en.json", "extra.json"):
                self.assertEqual(
                    archive.read(f"beatmaps/{name}"),
                    (self.server / "resources/beatmaps" / name).read_bytes(),
                )
            update = next(
                name for name in archive.namelist() if name.startswith("client/update/")
            )
        with zipfile.ZipFile(out / "songs" / update) as archive:
            self.assertEqual(archive.namelist(), ["db/live/live.db_"])
            self.assertEqual(archive.infolist()[0].date_time, build_songs.ZIP_TIMESTAMP)

        with closing(sqlite3.connect(reference)) as database, database:
            database.execute("UPDATE live_time_m SET live_time=10")
        result = self.cli(
            "build.py", "--repo-dir", self.repo, "--verify-against-db", reference
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("live_time_m: 1 missing", result.stderr)
        self.assertEqual(
            manifest, common.read_json(out / "manifest.json")["modules"]["songs"]
        )

    def test_assets_and_generated_reward_ids(self):
        self.extract()
        track = common.read_json(self.track)
        track["enabled"] = False
        virtual = "assets/sound/music/song.ogg"
        track["asset_overrides"] = {virtual: "custom.ogg"}
        default_reward = track["settings"][0]["entries"][0]["goal_rewards"][0]
        rewards = track["settings"][0]["entries"][0]["goal_rewards"]
        rewards += [
            {
                "template": default_reward["template"],
                "overrides": {"amount": 12, "rank": 2},
            },
            {"template": default_reward["template"], "live_goal_reward_id": 100001},
        ]
        common.write_json(self.track, track)
        asset = self.track.parent / "assets/custom.ogg"
        asset.parent.mkdir()
        asset.write_bytes(b"OggSfixture")
        result = self.cli("build.py", "--repo-dir", self.repo, "--revision", "test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        output = self.repo / "dist/songs"
        meta = common.read_json(output / "catalog_meta.json")
        self.assertEqual(meta["disabled_track_ids"], [1])
        self.assertEqual(meta["disabled_difficulty_ids"], [3, 4, 5])
        metadata = common.read_json(output / "assets_manifest.json")["assets"][virtual]
        self.assertEqual((output / metadata["path"]).read_bytes(), asset.read_bytes())
        with zipfile.ZipFile(output / "client/live_packages/1.zip") as archive:
            self.assertEqual(archive.read(virtual), asset.read_bytes())
        with closing(common.open_read_only(output / "live.db_")) as database:
            self.assertEqual(
                database.execute(
                    "SELECT amount FROM live_goal_reward_m WHERE live_goal_reward_id=30012"
                ).fetchone(),
                (12,),
            )

        track["asset_overrides"] = {virtual: "../escaped.ogg"}
        common.write_json(self.track, track)
        report = validate_songs.Report()
        self.assertIsNone(validate_songs.validate(self.songs, report))
        self.assertIn("Unsafe relative path", report.errors[0])

    def test_marathon_warning_and_reserved_entry(self):
        self.extract()
        chart = self.track.parent / "charts/ja.json"
        common.write_json(chart, [CHART[0] | {"speed": 0.5, "vanish": 2}, *CHART[1:]])
        report = validate_songs.Report()
        self.assertIsNotNone(validate_songs.validate(self.songs, report))
        self.assertEqual(len(report.warnings), 1)
        self.assertIn("variable-speed", report.warnings[0])

        result = self.cli("validate.py", "--repo-dir", self.repo, "--strict", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn('"error_count": 0', result.stdout)

        track = common.read_json(self.track)
        track["settings"][0]["entries"][0]["live_difficulty_id"] = 90000
        common.write_json(self.track, track)
        report = validate_songs.Report()
        self.assertIsNone(validate_songs.validate(self.songs, report))
        self.assertIn("reserved for Marathon", report.errors[0])

    def test_custom_track_validation(self):
        self.extract()
        path = self.add_custom_track(10001, 50001, 50001)
        report = validate_songs.Report()
        self.assertIsNotNone(validate_songs.validate(self.songs, report), report.errors)
        cases = (
            ("track", {"live_track_id": 10000}, "live_track_id 10000 is below"),
            ("setting", {"live_setting_id": 50000}, "live_setting_id 50000 is below"),
            (
                "entry",
                {"live_difficulty_id": 50000},
                "live_difficulty_id 50000 is below",
            ),
            (
                "entry",
                {"live_difficulty_id": 100000},
                "live_difficulty_id 100000 exceeds",
            ),
            (
                "reward",
                {"live_goal_reward_id": 100000},
                "live_goal_reward_id 100000 is below",
            ),
            (
                "setting",
                {
                    "notes_setting_asset": "missing.json",
                    "missing_beatmaps": ["missing.json"],
                },
                "custom charts cannot be missing",
            ),
            ("setting", {"s_rank_combo": 11}, "has 10 notes for s_rank_combo 11"),
        )
        original = path.read_bytes()
        for level, updates, message in cases:
            with self.subTest(message=message):
                path.write_bytes(original)
                track = common.read_json(path)
                setting = track["settings"][0]
                entry = setting["entries"][0]
                fields = {
                    "track": track,
                    "setting": setting,
                    "entry": entry,
                    "reward": entry["goal_rewards"][0],
                }
                fields[level].update(updates)
                common.write_json(path, track)
                self.assert_invalid(message)

    def test_archived_track_and_disabled_rotation_entry(self):
        self.extract()
        original = self.track.read_bytes()
        for archived, disabled_entries in ((True, {3, 4, 5}), (False, {4})):
            with self.subTest(archived=archived):
                self.track.write_bytes(original)
                track = common.read_json(self.track)
                track["archived"] = archived
                if not archived:
                    track["settings"][0]["entries"][1]["enabled"] = False
                common.write_json(self.track, track)
                report = validate_songs.Report()
                catalog = validate_songs.validate(self.songs, report)
                if catalog is None:
                    self.fail(report.errors)
                self.assertEqual(catalog.disabled_tracks, {1} if archived else set())
                self.assertEqual(catalog.disabled_difficulties, disabled_entries)
                self.assertEqual(
                    report.warnings,
                    ["Rotations reference disabled special entries: [4]"],
                )

    def test_marathon_plain_tap_quota_and_truthy_ac_flag(self):
        self.extract()
        track = common.read_json(self.track)
        setting = track["settings"][0]
        setting["entries"][1]["capital_value"] = 15
        common.write_json(self.track, track)
        chart = self.track.parent / "charts/ja.json"
        common.write_json(
            chart, [*CHART[:4], *(note | {"effect": 3} for note in CHART[4:])]
        )
        report = validate_songs.Report()
        self.assertIsNotNone(validate_songs.validate(self.songs, report), report.errors)
        self.assertEqual(
            report.warnings,
            [
                "Entry 3: ja.json has 4 plain taps for the Marathon token quota of 5",
                "Entry 4: en.json has 10 plain taps for the Marathon token quota of 16",
                "Entry 4: ja.json has 4 plain taps for the Marathon token quota of 16",
            ],
        )
        setting["ac_flag"] = 2
        common.write_json(self.track, track)
        report = validate_songs.Report()
        self.assertIsNotNone(validate_songs.validate(self.songs, report), report.errors)
        self.assertEqual(report.warnings, ["Setting 2: Marathon excludes AC charts"])

    def test_invalid_chart_reports_only_the_note_error(self):
        self.extract()
        common.write_json(
            self.track.parent / "charts/ja.json", [NOTE | {"position": 10}]
        )
        report = self.assert_invalid("position must be in 1..9")
        self.assertEqual(len(report.errors), 1)

    def test_traversal_and_symlink_rejection(self):
        self.extract()
        track = common.read_json(self.track)
        track["asset_overrides"] = {"assets/sound/../escaped.ogg": "audio.ogg"}
        common.write_json(self.track, track)
        self.assert_invalid("Unsafe relative path 'assets/sound/../escaped.ogg'")
        track["asset_overrides"] = {}
        setting = track["settings"][0]
        setting["notes_setting_asset"] = "../escaped.json"
        common.write_json(self.track, track)
        self.assert_invalid("Unsafe relative path '../escaped.json'")

        setting["notes_setting_asset"] = "ja.json"
        common.write_json(self.track, track)
        for folder, filename, contents in (
            ("assets", "linked.ogg", b"OggSfixture"),
            ("charts", "linked.json", common.json_bytes(CHART)),
        ):
            with self.subTest(folder=folder):
                external = self.directory / filename
                external.write_bytes(contents)
                link = self.track.parent / folder / filename
                link.parent.mkdir(exist_ok=True)
                link.symlink_to(external)
                self.assert_invalid("Symbolic links are unsupported")
                link.unlink()

    def test_asset_magic_must_match_extension(self):
        asset = self.directory / "image.png"
        asset.write_bytes(b"OggSfixture")
        with self.assertRaisesRegex(ValueError, "invalid magic bytes"):
            validate_songs.asset_format(asset)

    def test_read_ddl_rejects_non_create_table_or_index(self):
        path = self.directory / "schema.sql"
        for statement in (
            "DROP TABLE example;",
            "PRAGMA user_version = 1;",
            "CREATE VIEW view_example AS SELECT * FROM example;",
        ):
            with self.subTest(statement=statement):
                path.write_text(
                    f"CREATE TABLE example (id INTEGER);\n{statement}", encoding="utf-8"
                )
                with self.assertRaisesRegex(ValueError, "Unexpected schema statement"):
                    validate_songs.read_ddl(path)

    def test_generated_reward_ids_survive_inserting_lower_track(self):
        self.extract()
        self.add_custom_track(10002, 50002, 50002)
        for add_lower_track in (False, True):
            with self.subTest(add_lower_track=add_lower_track):
                if add_lower_track:
                    self.add_custom_track(10001, 50001, 50001)
                result = self.cli("build.py", "--repo-dir", self.repo)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                with closing(
                    common.open_read_only(self.repo / "dist/songs/live.db_")
                ) as database:
                    reward_ids = database.execute(
                        "SELECT live_goal_reward_id FROM live_goal_reward_m "
                        "WHERE live_difficulty_id >= 50001 ORDER BY live_difficulty_id"
                    ).fetchall()
                expected = (
                    [(500010011,), (500020011,)] if add_lower_track else [(500020011,)]
                )
                self.assertEqual(reward_ids, expected)

    def test_generated_reward_id_collision_with_explicit_id(self):
        self.extract()
        self.add_custom_track(10001, 50001, 50001)
        track = common.read_json(self.track)
        track["settings"][0]["entries"][0]["goal_rewards"][0]["live_goal_reward_id"] = (
            500010011
        )
        common.write_json(self.track, track)
        self.assert_invalid("Duplicate live_goal_reward_id 500010011")

    def test_overlay_exact_rows_and_idempotence(self):
        with closing(sqlite3.connect(self.db)) as database, database:
            extract_from_server.apply_overlay(database, PATCH)
            extract_from_server.apply_overlay(database, PATCH)
            self.assertEqual(
                database.execute("SELECT count(*) FROM live_goal_reward_m").fetchone(),
                (2,),
            )
            database.execute(
                "UPDATE live_goal_reward_m SET amount=9 WHERE live_goal_reward_id=6"
            )
            with self.assertRaisesRegex(ValueError, "Conflicting reference row"):
                extract_from_server.apply_overlay(database, PATCH)


if __name__ == "__main__":
    unittest.main()
