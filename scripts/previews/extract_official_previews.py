"""Extract official image previews and index audio with ZIP range requests."""

import argparse
import hashlib
import importlib
import io
import json
import re
import shutil
import struct
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import batched
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile, TemporaryDirectory

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from items import common as item_common
from previews import klab_images, validate_previews
from songs import common

EOCD = struct.Struct("<4s4H2LH")
LOCAL_HEADER = struct.Struct("<4s5H3L2H")
TAIL_SIZE = EOCD.size + 65535
MAX_DIRECTORY_BYTES = 64 * 1024**2
MAX_IMAGE_BYTES = 20 * 1024**2
IOS = 1
USER_AGENT = "sif-official-previews/1"
IMAGE_PREFIX = "assets/image/live/"
EN_IMAGE_PREFIX = "en/" + IMAGE_PREFIX
IMAGE_ERRORS = (OSError, ValueError, RuntimeError, zipfile.BadZipFile, zlib.error)
ImageSource = bytes | klab_images.Raster
Encoder = Callable[[ImageSource, int, int | None, int], bytes]


@dataclass(frozen=True)
class Member:
    """ZIP member metadata copied into the official audio index."""

    url: str
    member: str
    local_header_offset: int
    compressed_size: int
    uncompressed_size: int
    compress_type: int
    crc32: int


def api_request(
    base_url: str,
    endpoint: str,
    shared_key: str,
    payload: common.JsonObject | None = None,
):
    """Read n4dlapi metadata."""
    headers = {"User-Agent": USER_AGENT}
    if shared_key:
        headers["DLAPI-Shared-Key"] = urllib.parse.quote(shared_key)
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    request = urllib.request.Request(f"{base_url}/{endpoint}", data, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def package_urls(base_url: str, shared_key: str) -> list[str]:
    """List distinct iOS packages, prioritizing live assets and newer updates."""
    info = api_request(base_url, "api/publicinfo", shared_key)
    if info.get("gameVersion") != common.VERSION:
        raise ValueError(
            f"Expected n4dlapi gameVersion {common.VERSION}, got {info.get('gameVersion')}"
        )

    def batch(package_type: int) -> list[common.JsonObject]:
        return api_request(
            base_url,
            "api/v1/batch",
            shared_key,
            {"package_type": package_type, "platform": IOS, "exclude": []},
        )

    for version in ("0.0", "59.0"):
        try:
            updates = api_request(
                base_url,
                "api/v1/update",
                shared_key,
                {"version": version, "platform": IOS},
            )
        except urllib.error.HTTPError as error:
            if version != "0.0" or error.code not in (400, 404, 422):
                raise
            continue
        if any(row.get("version") == common.VERSION for row in updates):
            break
    else:
        raise ValueError(f"n4dlapi update listing does not include {common.VERSION}")

    updates.sort(
        key=lambda row: tuple(map(int, row["version"].split("."))), reverse=True
    )
    provider = urllib.parse.urlsplit(base_url)
    urls = {}
    for row in [*batch(1), *updates, *batch(0), *batch(4)]:
        url = urllib.parse.urlsplit(urllib.parse.urljoin(base_url + "/", row["url"]))
        if (
            url.scheme == "http"
            and provider.scheme == "https"
            and url.netloc == provider.netloc
        ):
            url = url._replace(scheme="https")
        urls[url.geturl()] = None
    return list(urls)


def read_range(url: str, start: int, size: int) -> tuple[bytes, int]:
    """Read and verify a suffix or exact byte range without a full-body fallback."""
    value = f"bytes=-{size}" if start < 0 else f"bytes={start}-{start + size - 1}"
    request = urllib.request.Request(
        url,
        headers={
            "Range": value,
            "Accept-Encoding": "identity",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        match = re.fullmatch(
            r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
        )
        if (
            response.status != 206
            or match is None
            or response.headers.get("Content-Encoding", "identity").lower()
            != "identity"
        ):
            raise ValueError(f"Provider did not honor {value}")
        first, last, total = map(int, match.groups())
        expected_start = max(0, total - size) if start < 0 else start
        expected_size = min(size, total) if start < 0 else size
        if (
            first != expected_start
            or last != first + expected_size - 1
            or last >= total
        ):
            raise ValueError(f"Unexpected Content-Range for {value}: {match[0]}")
        data = response.read(expected_size + 1)
        if len(data) != expected_size:
            raise ValueError(f"Incomplete response for {value}")
        return data, total


def scan_zip(url: str) -> dict[str, Member]:
    """Read EOCD and the central directory, keeping original member offsets."""
    tail, total = read_range(url, -1, TAIL_SIZE)
    position = len(tail) - EOCD.size
    while (position := tail.rfind(b"PK\x05\x06", 0, position + 4)) >= 0:
        if position + EOCD.size <= len(tail):
            _, disk, directory_disk, disk_count, count, size, offset, comment = (
                EOCD.unpack_from(tail, position)
            )
            if position + EOCD.size + comment == len(tail):
                break
        position -= 1
    else:
        raise zipfile.BadZipFile("End of central directory not found")

    end = total - len(tail) + position
    if (
        disk
        or directory_disk
        or disk_count != count
        or size > MAX_DIRECTORY_BYTES
        or offset + size != end
    ):
        raise zipfile.BadZipFile(
            "Unsupported ZIP layout or oversized central directory"
        )
    if not count and not size:
        return {}
    directory, directory_total = read_range(url, offset, size)
    if directory_total != total:
        raise zipfile.BadZipFile("ZIP changed during range scanning")

    # A synthetic archive with its directory at zero lets zipfile parse names
    # and metadata while preserving the original local header offsets.
    trailer = EOCD.pack(b"PK\x05\x06", 0, 0, count, count, size, 0, 0)
    with zipfile.ZipFile(io.BytesIO(directory + trailer)) as archive:
        members = archive.infolist()
    if len(members) != count:
        raise zipfile.BadZipFile("ZIP directory member count mismatch")
    return {
        name: Member(
            url,
            entry.orig_filename,
            entry.header_offset,
            entry.compress_size,
            entry.file_size,
            entry.compress_type,
            entry.CRC,
        )
        for entry in members
        if not entry.is_dir()
        and entry.file_size > 0
        and not entry.flag_bits & 0x41
        and entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        and (name := entry.orig_filename.removeprefix("external/"))
        and entry.header_offset + LOCAL_HEADER.size + entry.compress_size <= offset
    }


def extract_member(entry: Member) -> bytes:
    """Read and verify one image member using exact ranges."""
    if max(entry.uncompressed_size, entry.compressed_size) > MAX_IMAGE_BYTES:
        raise ValueError("ZIP image exceeds the preview size limit")
    header, total = read_range(entry.url, entry.local_header_offset, LOCAL_HEADER.size)
    signature, _, flags, method, _, _, _, _, _, name_size, extra_size = (
        LOCAL_HEADER.unpack(header)
    )
    if (
        signature != b"PK\x03\x04"
        or flags & 0x41
        or method != entry.compress_type
        or not name_size
    ):
        raise zipfile.BadZipFile("Invalid ZIP local header")
    block, payload_total = read_range(
        entry.url,
        entry.local_header_offset + LOCAL_HEADER.size,
        name_size + extra_size + entry.compressed_size,
    )
    if (
        payload_total != total
        or block[:name_size].decode("utf-8" if flags & 0x800 else "cp437")
        != entry.member
    ):
        raise zipfile.BadZipFile("ZIP local header does not match the indexed member")
    payload = block[name_size + extra_size :]
    if method == zipfile.ZIP_DEFLATED:
        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
        payload = decoder.decompress(payload, entry.uncompressed_size + 1)
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise zipfile.BadZipFile("Invalid or oversized ZIP deflate stream")
    if len(payload) != entry.uncompressed_size or zlib.crc32(payload) != entry.crc32:
        raise zipfile.BadZipFile("ZIP member size or CRC32 mismatch")
    return payload


def collect_targets(repo: Path) -> dict[str, set[str]]:
    """Read official assets from both track and setting documents."""
    targets: dict[str, set[str]] = {"covers": set(), "titles": set(), "audio": set()}
    fields = {
        "covers": ("live_icon_asset", "live_icon_asset_en"),
        "titles": ("title_asset", "title_asset_en"),
        "audio": ("sound_asset",),
    }
    for path in sorted((repo / "songs" / "tracks").glob("*/track.json")):
        track = common.read_json(path)
        if track["origin"] != "official":
            continue
        for row in [track, *track.get("settings", [])]:
            for kind, names in fields.items():
                for field in names:
                    if virtual := row.get(field):
                        targets[kind].add(
                            common.relative_path(virtual.removeprefix("external/"))
                        )
    for kind in item_common.TABLES:
        for path in sorted((repo / "items" / kind).glob("*/item.json")):
            document = common.read_json(path)
            if document["origin"] != "official":
                continue
            for field in item_common.ICON_FIELDS:
                if virtual := document["item"].get(field):
                    targets["covers"].add(
                        common.relative_path(virtual.removeprefix("external/"))
                    )
    return targets


def image_candidates(target: str) -> tuple[str, ...]:
    """Return the known archive names for one client image."""
    path = PurePosixPath(target)
    stem = str(path.with_suffix(""))
    return tuple(
        dict.fromkeys(
            (
                target,
                target + ".imag",
                stem + ".imag",
                target + ".texb",
                stem + ".texb",
                str(path.with_name(f"tx_{path.stem}.texb")),
            )
        )
    )


@lru_cache(maxsize=2048)
def _read_descriptor(entry: Member) -> bytes:
    return klab_images.decrypt(entry.member, extract_member(entry))


def _read_klab(entry: Member) -> bytes:
    if entry.member.endswith(".imag") and entry.uncompressed_size <= 4096:
        return _read_descriptor(entry)
    return klab_images.decrypt(entry.member, extract_member(entry))


def read_image(
    entry: Member,
    lookup: Callable[[str], list[Member]],
    virtual_path: str | None = None,
) -> ImageSource:
    """Read an image or resolve the atlas records referenced by a KLab member."""
    if not entry.member.endswith((".imag", ".texb")):
        data = extract_member(entry)
        if validate_previews.image_content_type(data) is None:
            raise ValueError("Unsupported preview image format")
        return data

    def references(path: str) -> Iterator[bytes]:
        # Prefer the same archive when it contains the descriptor and texture.
        candidates = sorted(
            lookup(path), key=lambda candidate: candidate.url != entry.url
        )
        for candidate in candidates:
            try:
                yield _read_klab(candidate)
            except IMAGE_ERRORS as error:
                print(
                    f"Could not read {candidate.member} from {candidate.url}: {error}",
                    file=sys.stderr,
                )

    data = _read_klab(entry)
    normalized = entry.member.removeprefix("external/")
    if normalized.endswith(".texb") and virtual_path:
        normalized = (
            virtual_path if virtual_path.endswith(".imag") else virtual_path + ".imag"
        )
    return klab_images.decode_members(normalized, data, references)


def locate_members(
    urls: list[str],
    images: set[str],
    audio: set[str],
    executor: ThreadPoolExecutor,
    workers: int,
    render: Callable[[str, ImageSource], bytes],
) -> tuple[dict[str, bytes], dict[str, Member]]:
    """Scan until targets are indexed and all discovered images can be rendered."""
    candidates = {target: image_candidates(target) for target in images}
    dependencies: dict[str, set[str]] = {}
    index: dict[str, list[Member]] = {}
    rendered: dict[str, bytes] = {}
    audio_entries: dict[str, Member] = {}

    def scan(url: str) -> dict[str, Member]:
        try:
            return scan_zip(url)
        except IMAGE_ERRORS as error:
            print(f"Could not scan {url}: {error}", file=sys.stderr)
            return {}

    def try_image(target: str) -> tuple[str, bytes | None, set[str]]:
        attempted = set(candidates[target])

        def lookup(name: str) -> list[Member]:
            attempted.add(name)
            return index.get(name, [])

        for name in candidates[target]:
            for entry in lookup(name):
                try:
                    data = render(target, read_image(entry, lookup, target))
                    if validate_previews.image_content_type(data) != "image/webp":
                        raise ValueError("Encoder did not produce WebP")
                    return target, data, attempted
                except IMAGE_ERRORS as error:
                    print(
                        f"Could not convert {entry.member} from {entry.url}: {error}",
                        file=sys.stderr,
                    )
        return target, None, attempted

    for batch in batched(urls, workers):
        changed = set()
        for members in executor.map(scan, batch):
            for name, entry in members.items():
                if (
                    name in audio
                    and max(entry.uncompressed_size, entry.compressed_size)
                    <= MAX_IMAGE_BYTES
                ):
                    audio_entries.setdefault(name, entry)
                if name.endswith((".imag", ".texb", ".png", ".jpg", ".jpeg", ".webp")):
                    index.setdefault(name, []).append(entry)
                    changed.add(name)
        ready = sorted(
            target
            for target in images - rendered.keys()
            if changed.intersection(dependencies.get(target, candidates[target]))
        )
        for target, data, attempted in executor.map(try_image, ready):
            if data is not None:
                rendered[target] = data
            else:
                dependencies[target] = attempted
        if images <= rendered.keys() and audio <= audio_entries.keys():
            break
    return rendered, audio_entries


def select_encoder() -> Encoder:
    """Select Pillow, cwebp or ffmpeg with WebP support."""
    try:
        image_module = importlib.import_module("PIL.Image")
        features = importlib.import_module("PIL.features")
    except ImportError:
        image_module = features = None
    if image_module is not None and features is not None and features.check("webp"):
        pillow_image = image_module

        def pillow(
            data: ImageSource, max_width: int, max_height: int | None, quality: int
        ) -> bytes:
            source = (
                pillow_image.frombytes("RGBA", (data.width, data.height), data.pixels)
                if isinstance(data, klab_images.Raster)
                else pillow_image.open(io.BytesIO(data))
            )
            with source as image:
                image.thumbnail(
                    (max_width, max_height or image.height),
                    pillow_image.Resampling.LANCZOS,
                )
                mode = (
                    "RGBA"
                    if "A" in image.getbands() or "transparency" in image.info
                    else "RGB"
                )
                output = io.BytesIO()
                image.convert(mode).save(output, format="WEBP", quality=quality)
                return output.getvalue()

        return pillow

    ffmpeg = shutil.which("ffmpeg")
    cwebp = shutil.which("cwebp")
    if ffmpeg:
        encoders = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
        )
        if not re.search(r"\blibwebp\b", encoders.stdout):
            ffmpeg = None
    if not (ffmpeg or cwebp):
        raise ValueError(
            "WebP encoder unavailable: install Pillow with WebP support, cwebp, or ffmpeg with libwebp"
        )

    def command(
        data: ImageSource, max_width: int, max_height: int | None, quality: int
    ) -> bytes:
        if isinstance(data, klab_images.Raster):
            raise klab_images.MissingDecoder(
                "Pillow with WebP support is required to convert KLab textures"
            )
        with TemporaryDirectory(prefix="preview-image-") as temporary:
            target = Path(temporary) / "preview.webp"
            if cwebp:
                source = Path(temporary) / "source"
                source.write_bytes(data)
                # cwebp's resize option has no downscale-only mode.
                dimensions = image_dimensions(data)
                scale = min(
                    1.0,
                    max_width / dimensions[0],
                    (max_height or dimensions[1]) / dimensions[1],
                )
                width, height = (
                    str(max(1, round(size * scale))) for size in dimensions
                )
                arguments = [
                    cwebp,
                    "-quiet",
                    "-q",
                    str(quality),
                    "-resize",
                    width,
                    height,
                    str(source),
                    "-o",
                    str(target),
                ]
            else:
                assert ffmpeg is not None
                max_height_expression = f"min(ih,{max_height})" if max_height else "ih"
                scale_filter = (
                    f"scale=w='min(iw,{max_width})':h='{max_height_expression}'"
                    ":force_original_aspect_ratio=decrease"
                )
                arguments = [
                    ffmpeg,
                    "-v",
                    "error",
                    "-i",
                    "pipe:0",
                    "-vf",
                    scale_filter,
                    "-frames:v",
                    "1",
                    "-c:v",
                    "libwebp",
                    "-quality",
                    str(quality),
                    str(target),
                ]
            result = subprocess.run(
                arguments,
                input=data if not cwebp else None,
                capture_output=True,
                check=False,
            )
            if result.returncode:
                raise ValueError(result.stderr.decode(errors="replace").strip())
            return target.read_bytes()

    return command


def image_dimensions(data: bytes) -> tuple[int, int]:
    """Read PNG or JPEG dimensions for cwebp's resize arguments."""
    content_type = validate_previews.image_content_type(data)
    if content_type == "image/png" and len(data) >= 24:
        width, height = struct.unpack_from(">II", data, 16)
        if width and height:
            return width, height
    if content_type == "image/jpeg":
        position = 2
        while position + 4 <= len(data) and data[position] == 255:
            position += 1
            if data[position] == 255:
                continue
            marker = data[position]
            size = int.from_bytes(data[position + 1 : position + 3], "big")
            if marker in (0xC0, 0xC1, 0xC2) and size >= 7 and position + 8 <= len(data):
                height, width = struct.unpack_from(">HH", data, position + 4)
                if width and height:
                    return width, height
            if size < 2 or marker == 0xDA:
                break
            position += 1 + size
    raise ValueError("Expected an image with readable PNG or JPEG dimensions")


def atomic_write(path: Path, content: bytes) -> None:
    """Replace a generated file after all bytes have been written."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def extract(
    repo: Path,
    base_url: str,
    shared_key: str,
    workers: int,
    cover_size: int,
    title_max_width: int,
    webp_quality: int,
    encoder: Encoder,
) -> None:
    """Write image previews and audio index, and report missing source assets."""
    targets = collect_targets(repo)
    previews = common.contained_path(repo, "previews")
    images = common.contained_path(previews, "images")
    images.mkdir(exist_ok=True)
    urls = package_urls(base_url, shared_key)

    def render(target: str, source: ImageSource) -> bytes:
        is_cover = target in targets["covers"]
        width = cover_size if is_cover else title_max_width
        return encoder(source, width, cover_size if is_cover else None, webp_quality)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        rendered, members = locate_members(
            urls,
            targets["covers"] | targets["titles"],
            targets["audio"],
            executor,
            workers,
            render,
        )
    audio = {path: asdict(entry) for path, entry in members.items()}
    items: dict[str, common.JsonObject] = {}
    for virtual, payload in sorted(rendered.items()):
        digest = hashlib.sha256(payload).hexdigest()
        filename = f"images/{digest[:16]}.webp"
        path = common.contained_path(previews, filename)
        if not path.exists() or path.read_bytes() != payload:
            atomic_write(path, payload)
        name = virtual
        if virtual.startswith(EN_IMAGE_PREFIX):
            name = IMAGE_PREFIX + "en/" + virtual.removeprefix(EN_IMAGE_PREFIX)
        if name in items:
            raise ValueError(f"Duplicate normalized preview key: {name}")
        items[name] = {
            "file": filename,
            "content_type": "image/webp",
            "size": len(payload),
            "sha256": digest,
        }

    manifest = common.contained_path(previews, "manifest.json")
    audio_index = common.contained_path(repo, "songs/global/official_audio_index.json")
    atomic_write(manifest, common.json_bytes({"schema_version": 1, "items": items}))
    atomic_write(
        audio_index,
        common.json_bytes(
            {"schema_version": 1, "base_url": base_url, "entries": audio}
        ),
    )
    referenced = {item["file"] for item in items.values()}
    for path in images.glob("*.webp"):
        if path.relative_to(previews).as_posix() not in referenced and (
            path.is_file() or path.is_symlink()
        ):
            path.unlink()
    summary = []
    for kind, paths in targets.items():
        missing = paths - (audio.keys() if kind == "audio" else rendered.keys())
        for path in sorted(missing):
            print(f"Missing {kind}: {path}", file=sys.stderr)
        summary.append(
            f"{kind}: {len(paths) - len(missing)} found, {len(missing)} missing"
        )
    image_bytes = sum(path.stat().st_size for path in common.iter_files(images))
    print("; ".join(summary) + f"; previews/images: {image_bytes / 1_000_000:.2f} MB")


def main() -> int:
    """Run the offline extraction CLI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-dir", type=Path, default=common.ROOT)
    parser.add_argument("--dlapi-url", required=True)
    parser.add_argument("--shared-key", default="")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--cover-size", type=int, default=200)
    parser.add_argument("--title-max-width", type=int, default=512)
    parser.add_argument("--webp-quality", type=int, default=80)
    parser.add_argument("--format", choices=("webp",), default="webp")
    args = parser.parse_args()
    if (
        min(args.workers, args.cover_size, args.title_max_width) < 1
        or not 0 <= args.webp_quality <= 100
    ):
        parser.error(
            "workers and dimensions must be positive, and WebP quality must be 0–100"
        )
    try:
        encoder = select_encoder()
        extract(
            args.repo_dir,
            args.dlapi_url.rstrip("/"),
            args.shared_key,
            args.workers,
            args.cover_size,
            args.title_max_width,
            args.webp_quality,
            encoder,
        )
    except (*IMAGE_ERRORS, ImportError, KeyError, TypeError) as error:
        print(f"Extraction failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
