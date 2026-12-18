"""Create localized native image members and deterministic event downloads."""

import hashlib
import io
import struct
import zipfile
import zlib
from pathlib import PurePosixPath

from songs import common


def member(path, data):
    import honkypy

    context = honkypy.encrypt_setup_by_gametype("JP", PurePosixPath(path).name, 2)
    return context.emit_header() + context.decrypt_block(data)


def texture(path, image):
    def name(prefix, resource):
        raw = prefix + resource.encode() + b"\0"
        return struct.pack(">H", len(raw)) + raw

    width, height = image.size
    size = 1 << (max(width, height) - 1).bit_length()
    canvas = image.crop((0, 0, size, size))
    target = path.replace(
        "/" + PurePosixPath(path).name, "/tx_" + PurePosixPath(path).stem + ".texb"
    )
    sprite = name(b"I", path + ".imag") + struct.pack(
        ">HBBHHHH", 1, 4, 6, width, height, 0, 0
    )
    for x, y in ((0, 0), (width, 0), (width, height), (0, height)):
        sprite += struct.pack(
            ">IIII", x << 16, y << 16, (x << 16) // size, (y << 16) // size
        )
    sprite += bytes((0, 1, 3, 3, 1, 2))
    body = name(b"T", target) + struct.pack(">6H", size, size, 0xCC, 4, 6, 1)
    body += (
        b"TIMG"
        + struct.pack(">H", len(sprite))
        + sprite
        + bytes(4)
        + zlib.compress(canvas.tobytes())
    )
    link = target.encode() + b"\0"
    return {
        target: member(target, b"TEXB" + struct.pack(">I", len(body)) + body),
        path + ".imag": member(
            path + ".imag", b"LINK" + struct.pack(">I", len(link)) + link
        ),
    }


def package(files, key, event, kind, catalogs):
    from PIL import Image

    base = f"definitions/{key}"
    revision = hashlib.sha256(
        common.json_bytes(event)
        + files[f"{base}/assets/banner.png"]
        + files[f"{base}/assets/background.png"]
    ).hexdigest()[:32]
    directory = f"assets/image/event/published/{revision}"
    root = f"client/event-presentations/releases/{revision}"
    members = {}
    assets = {}
    for label in (
        "banner",
        "background",
        "navi",
        "info",
        "token",
        "tutorial",
        "home_banner",
    ):
        source = (
            "background" if label in ("background", "info", "tutorial") else "banner"
        )
        with Image.open(io.BytesIO(files[f"{base}/assets/{source}.png"])) as image:
            if image.size != (1380, 640) or image.format != "PNG":
                raise ValueError("Expected 1380x640 PNG")
            image = image.convert("RGBA")
            image.thumbnail((1024, 1024))
            path = f"{directory}/{label}.png"
            assets[label] = dict(path=path, width=image.width, height=image.height)
            for name, data in texture(path, image).items():
                for prefix in ("", "en/"):
                    members[prefix + name] = data
                    files[f"{root}/files/{prefix}{name}"] = data
    attributes = {
        name: dict(
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            md5=hashlib.md5(data).hexdigest(),
        )
        for name, data in members.items()
    }
    home = assets.pop("home_banner")
    tutorials = [assets.pop("tutorial")]
    manifest = common.json_bytes(
        dict(
            schema_version=1,
            revision=revision,
            title=event["name"][:60],
            token_name=event["name"][:32],
            files=attributes,
            assets=assets,
            tutorials=tutorials,
            total_bytes=sum(map(len, members.values())),
        )
    )
    files[f"{root}/manifest.json"] = manifest
    catalogs["releases"][revision] = hashlib.sha256(manifest).hexdigest()
    catalogs["bindings"][key] = revision
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in sorted(members.items()):
            archive.writestr(zipfile.ZipInfo(name), data)
    data = stream.getvalue()
    category = "score-match" if kind == "score_match" else "event-home"
    path = f"{category}/releases/{revision}/package.zip"
    files["client/" + path] = data
    binding = dict(
        period_key=key,
        art_key=key,
        asset_path=home["path"],
        revision=revision,
        zip_path=path,
        zip_size=len(data),
        zip_sha256=hashlib.sha256(data).hexdigest(),
        package_id=900000000 + int(revision[:12], 16) % 100000000,
    )
    files[f"{base}/home.json"] = common.json_bytes(binding)
    return binding, assets
