"""Exercise official preview extraction and release builds with a local provider."""

import base64
import io
import json
import re
import sqlite3
import struct
import threading
import unittest
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import test_songs

from previews import extract_official_previews as extractor
from previews import klab_images
from songs import common, validate_songs

COVER = "assets/image/live/live_icon/cover.png"
TITLE = "en/assets/image/live/title/title.png"
AUDIO = "assets/sound/music/song.mp3"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAACCAIAAADwyuo0AAAAC0lEQVR4nGNgwAUAABoAAbw84EEAAAAASUVORK5CYII="
)
WEBP = base64.b64decode("UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoEAAIAAUAmJaQAA3AA/v02aAA=")
MP3 = b"ID3" + b"mock audio" * 10000


def klab_chunk(tag: bytes, body: bytes) -> bytes:
    return struct.pack(">4sI", tag, len(body)) + body


def resource_name(prefix: bytes, path: str) -> bytes:
    name = prefix + path.encode() + b"\0"
    return struct.pack(">H", len(name)) + name


def atlas_sprite(name: str, start: int, end: int) -> bytes:
    record = resource_name(b"I", name)
    record += struct.pack(">HBBHHHH", 1, 4, 6, 1, 1, 0, 0)
    for u, v in ((start, 0), (end, 0), (end, 65536), (start, 65536)):
        record += struct.pack(">4I", 0, 0, u, v)
    record += bytes((0, 1, 2, 0, 2, 3))
    return struct.pack(">4sH", b"TIMG", len(record)) + record


def texture(
    atlas: str, flags: int, pixels: bytes, sprites: tuple[bytes, ...] = ()
) -> bytes:
    header = resource_name(b"T", atlas) + struct.pack(
        ">6H", 2, 1, flags, 4, 6, len(sprites)
    )
    return klab_chunk(b"TEXB", header + b"".join(sprites) + pixels)


class KLabTest(unittest.TestCase):
    """Use synthetic image containers with the wire layout of SIF textures."""

    def test_link_selects_the_correct_atlas_uvs(self):
        atlas = "assets/image/live/live_icon/shared.texb"
        name = COVER + ".imag"
        link = klab_chunk(b"LINK", atlas.encode() + b"\0")
        pixels = struct.pack("<2H", 0xF800, 0x07E0)
        sprites = (
            atlas_sprite("unused.png.imag", 0, 32768),
            atlas_sprite(name, 32768, 65536),
        )
        atlas_data = texture(atlas, 0x0B, bytes(4) + zlib.compress(pixels), sprites)
        raster = klab_images.decode_members(
            name, link, {atlas: [atlas_data]}.__getitem__
        )
        self.assertEqual(raster, klab_images.Raster(1, 1, bytes((0, 255, 0, 255))))

    def test_imag_crops_the_referenced_atlas_and_preserves_alpha(self):
        atlas = "assets/image/live/title/shared.texb"
        descriptor = klab_chunk(
            b"IMAG", atlas.encode() + b"\0" + struct.pack(">4H", 0, 0, 1, 1)
        )
        atlas_data = texture(atlas, 0x84, struct.pack("<2H", 0xF008, 0x00FF))
        raster = klab_images.decode_members(
            TITLE + ".imag", descriptor, {atlas: [atlas_data]}.__getitem__
        )
        self.assertEqual(raster, klab_images.Raster(1, 1, bytes((255, 0, 0, 136))))

    def test_texture_byte_and_5551_layouts(self):
        for flags, source, expected in (
            (
                0x44,
                struct.pack("<2H", 0xF801, 0x003E),
                bytes((255, 0, 0, 255, 0, 0, 255, 0)),
            ),
            (0xC0, bytes((9, 17)), bytes((255, 255, 255, 9, 255, 255, 255, 17))),
            (0xC4, bytes(range(8)), bytes(range(8))),
        ):
            with self.subTest(flags=flags):
                data = texture("sample.texb", flags, source)
                raster = klab_images.decode_members("sample.texb", data, lambda _: ())
                self.assertEqual(raster, klab_images.Raster(2, 1, expected))

    def test_scan_continues_past_bad_image_until_link_dependency_arrives(self):
        atlas = "assets/image/live/live_icon/shared.texb"
        name = COVER + ".imag"
        blobs = {
            "bad": b"not a PNG",
            "link": klab_chunk(b"LINK", atlas.encode() + b"\0"),
            "texture": texture(atlas, 0xC4, bytes(range(8))),
        }
        packages = [
            {COVER: extractor.Member("bad", COVER, 0, 9, 9, 0, 0)},
            {name: extractor.Member("link", name, 0, 32, 32, 0, 0)},
            {atlas: extractor.Member("texture", atlas, 0, 45, 45, 0, 0)},
        ]
        encode = mock.Mock(return_value=WEBP)
        with (
            mock.patch.object(extractor, "scan_zip", side_effect=packages) as scan,
            mock.patch.object(
                extractor,
                "extract_member",
                side_effect=lambda member: blobs[member.url],
            ),
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            found, audio = extractor.locate_members(
                ["bad", "link", "texture", "unused"], {COVER}, set(), workers, 1, encode
            )
        self.assertEqual(found, {COVER: WEBP})
        self.assertFalse(audio)
        self.assertEqual(scan.call_count, 3)
        encode.assert_called_once_with(COVER, klab_images.Raster(2, 1, bytes(range(8))))


class PreviewsTest(unittest.TestCase):
    """Verify exact range requests, manifest validation and release contents."""

    def setUp(self):
        fixture = test_songs.SongsTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with closing(sqlite3.connect(fixture.db)) as database, database:
            database.execute(
                "ALTER TABLE live_setting_m ADD COLUMN live_icon_asset TEXT"
            )
        fixture.extract()
        self.fixture = fixture
        self.repo = fixture.repo
        common.write_json(
            self.repo / "repo.json",
            common.read_json(common.ROOT / "repo.json")
            | {"modules": ["songs", "previews"]},
        )
        self.previews = self.repo / "previews"
        self.previews.mkdir(exist_ok=True)
        common.write_json(
            self.previews / "module.json",
            common.read_json(common.ROOT / "previews" / "module.json"),
        )
        common.write_json(
            self.previews / "manifest.json",
            {"schema_version": 1, "items": {}},
        )

    def local_provider(
        self, extra_images: tuple[str, ...] = ()
    ) -> tuple[str, list[tuple[int, int]]]:
        """Serve a real ZIP and the n4dlapi discovery endpoints."""
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr(AUDIO, MP3, compress_type=zipfile.ZIP_STORED)
            archive.writestr(
                "external/" + COVER, PNG, compress_type=zipfile.ZIP_DEFLATED
            )
            archive.writestr(TITLE, PNG, compress_type=zipfile.ZIP_STORED)
            for name in extra_images:
                archive.writestr(name, PNG)
            archive.writestr("assets/sound/music/tombstone.mp3", b"")
            archive.writestr(COVER + ".imag", b"")
            archive.comment = b"fixture PK\x05\x06 with misleading signature"
        payload = content.getvalue()
        byte_ranges: list[tuple[int, int]] = []

        class RangeHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def send_json(self, data: object) -> None:
                body = json.dumps(data).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if data.get("platform") != 1:
                    self.send_error(400)
                    return
                self.send_json([{"url": "/archive.zip", "version": "59.4"}])

            def do_GET(self) -> None:
                if self.path == "/api/publicinfo":
                    self.send_json({"gameVersion": "59.4"})
                    return
                match = re.fullmatch(
                    r"bytes=(\d*)-(\d+)", self.headers.get("Range", "")
                )
                if self.path != "/archive.zip" or match is None:
                    self.send_error(400)
                    return
                first, last = match.groups()
                start, end = (
                    (int(first), int(last))
                    if first
                    else (max(0, len(payload) - int(last)), len(payload) - 1)
                )
                byte_ranges.append((start, end))
                body = payload[start : end + 1]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(payload)}")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Encoding", "Identity")
                self.end_headers()
                self.wfile.write(body)

        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), RangeHandler))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", byte_ranges

    def check_build(self) -> dict:
        result = self.fixture.cli("validate.py", "--repo-dir", self.repo, "--strict")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.fixture.cli("build.py", "--repo-dir", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        manifest = common.read_json(self.repo / "dist/manifest.json")
        self.assertEqual(set(manifest["modules"]), {"songs", "previews"})
        return manifest

    def test_empty_previews_build(self) -> None:
        manifest = self.check_build()
        bundle = self.repo / "dist" / manifest["modules"]["previews"]["bundle"]
        with zipfile.ZipFile(bundle) as archive:
            self.assertEqual(archive.namelist(), ["manifest.json", "module.json"])

    def test_audio_index_integer_bounds(self) -> None:
        path = self.repo / "songs/global/official_audio_index.json"
        entry = {
            "url": "https://assets.example/songs.zip",
            "member": AUDIO,
            "local_header_offset": 2**64 - 1,
            "compressed_size": 20 * 1024**2,
            "uncompressed_size": 20 * 1024**2,
            "compress_type": 0,
            "crc32": 0xFFFFFFFF,
        }
        index = {
            "schema_version": 1,
            "base_url": "https://assets.example",
            "entries": {AUDIO: entry},
        }
        common.write_json(path, index)
        validate_songs.validate_audio_index(path)
        for name, value in (
            ("local_header_offset", 2**64),
            ("uncompressed_size", 20 * 1024**2 + 1),
            ("compressed_size", 20 * 1024**2 + 1),
            ("crc32", False),
        ):
            with self.subTest(name=name, value=value):
                common.write_json(
                    path, index | {"entries": {AUDIO: entry | {name: value}}}
                )
                with self.assertRaises(ValueError):
                    validate_songs.validate_audio_index(path)

    def test_extractor_and_release_build(self) -> None:
        base_url, ranges = self.local_provider()
        archive_url = base_url + "/archive.zip"
        members = extractor.scan_zip(archive_url)
        self.assertEqual(len(ranges), 2)
        self.assertNotIn("assets/sound/music/tombstone.mp3", members)
        self.assertNotIn(COVER + ".imag", members)
        self.assertEqual(extractor.extract_member(members[COVER]), PNG)
        self.assertEqual(extractor.extract_member(members[TITLE]), PNG)
        self.assertEqual(members[AUDIO].uncompressed_size, len(MP3))
        ranges.clear()

        track = common.read_json(self.fixture.track)
        track["settings"][0]["live_icon_asset"] = COVER
        track["title_asset"] = COVER
        track["title_asset_en"] = TITLE
        track["sound_asset"] = AUDIO
        common.write_json(self.fixture.track, track)
        try:
            encoder = extractor.select_encoder()
        except ValueError:
            # Python 3.12 CI uses the checked-in WebP fixture without an encoder.
            encoder = mock.Mock(return_value=WEBP)
        images_dir = self.previews / "images"
        images_dir.mkdir()
        obsolete = images_dir / "unreferenced.webp"
        obsolete.write_bytes(WEBP)
        extractor.extract(self.repo, base_url, "", 2, 2, 3, 80, encoder)
        self.assertFalse(obsolete.exists())
        if isinstance(encoder, mock.Mock):
            encoder.assert_has_calls(
                [mock.call(PNG, 2, 2, 80), mock.call(PNG, 3, None, 80)], any_order=True
            )

        index_file = self.repo / "songs/global/official_audio_index.json"
        entry = common.read_json(index_file)["entries"][AUDIO]
        self.assertEqual(entry["url"], archive_url)
        self.assertEqual(entry["compress_type"], zipfile.ZIP_STORED)
        self.assertEqual(entry["uncompressed_size"], len(MP3))
        self.assertEqual(len(ranges), 6)
        self.assertTrue(
            all(start > entry["local_header_offset"] for start, _ in ranges)
        )

        manifest = self.check_build()
        self.assertEqual(self.check_build(), manifest)
        for name, item in manifest["modules"].items():
            with zipfile.ZipFile(self.repo / "dist" / item["bundle"]) as archive:
                self.assertIsNone(archive.testzip())
                if name == "songs":
                    self.assertEqual(
                        archive.read("official_audio_index.json"),
                        index_file.read_bytes(),
                    )
                else:
                    images = json.loads(archive.read("manifest.json"))["items"]
                    self.assertEqual(
                        set(images), {COVER, "assets/image/live/en/title/title.png"}
                    )
                    for item in images.values():
                        self.assertEqual(archive.read(item["file"])[8:12], b"WEBP")

    def test_official_item_icons_extract_to_preview_manifest_offline(self):
        general = "assets/image/item/icon/fixture.png"
        localized = "en/assets/image/item/icon/fixture.png"
        recovery = "assets/image/recovery_item/fixture.png"
        common.write_json(
            self.repo / "items/general/1/item.json",
            {
                "origin": "official",
                "item": {"image_asset": general, "image_asset_en": localized},
            },
        )
        common.write_json(
            self.repo / "items/recovery/1/item.json",
            {"origin": "official", "item": {"small_asset": recovery}},
        )
        base_url, _ = self.local_provider((general, localized, recovery))
        extractor.extract(
            self.repo, base_url, "", 2, 128, 800, 80, mock.Mock(return_value=WEBP)
        )
        manifest = common.read_json(self.previews / "manifest.json")["items"]
        for name in (general, localized, recovery):
            self.assertEqual(
                (self.previews / manifest[name]["file"]).read_bytes(), WEBP
            )
