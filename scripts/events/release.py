"""Build the installed event module exclusively from pinned publications."""

import hashlib
import json
import re
from pathlib import Path

from events import artwork
from songs import build_songs, common

KINDS = (
    "marathon",
    "score_match",
    "medley_festival",
    "team_duty",
    "challenge_festival",
)


def validate(root: Path, report) -> dict[str, bytes]:
    files = {}
    try:
        schedule = json.loads((root / "schedule.json").read_bytes())
        if schedule["schema_version"] != 1:
            raise ValueError("unsupported schedule version")
        catalogs = dict(schema_version=1, bindings={}, releases={})
        homes = {}
        entries = []
        windows = {}
        ids = set()
        for key, item in sorted(schedule["entries"].items()):
            number = item["event_id"]
            if (
                not re.fullmatch("[a-f0-9]{32}", key)
                or type(number) is not int
                or not 0 < number < schedule["next_event_id"]
                or number in ids
            ):
                raise ValueError(f"invalid or duplicate identity {key}")
            ids.add(number)
            if item["state"] != "published":
                if item["state"] not in ("withdrawn", "archived"):
                    raise ValueError("invalid state")
                continue
            revision = item["revision"]
            if type(revision) is not int or revision < 1 or item["kind"] not in KINDS:
                raise ValueError(f"unsupported publication {key}")
            source = root / "published" / key / str(revision)
            if source.resolve() != source.absolute():
                raise ValueError("symlink in snapshot path")
            target = f"definitions/{key}"
            for name in (
                "runtime.json",
                "rules.json",
                "assets/banner.png",
                "assets/background.png",
            ):
                path = source / name
                if path.resolve() != path.absolute():
                    raise ValueError("symlink in snapshot")
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != item["hashes"][name]:
                    raise ValueError(f"snapshot changed: {key}/{name}")
                files[f"{target}/{name}"] = data
            event = json.loads(files[f"{target}/runtime.json"])
            kind = item["kind"]
            if not 1 <= len(event["name"]) <= 60 or any(
                ord(c) < 32 or c in "{}" for c in event["name"]
            ):
                raise ValueError("invalid display name")
            if event["event_id"] != number or event["instance_key"] != key:
                raise ValueError("event identity mismatch")
            entry = dict(path=f"{target}/runtime.json", event_type=kind)
            if kind == "challenge_festival":
                if not event["courses"] or any(
                    len(c["rounds"]) != 5 or not all(c["rounds"])
                    for c in event["courses"]
                ):
                    raise ValueError("invalid challenge rounds")
            elif (
                event["schema_version"] != 2
                or event["event_type"] != kind
                or event["rule_preset"] != "rules.json"
                or not event["content"]["songs"]
                or {"assets", "content_manifest"} & event["content"].keys()
            ):
                raise ValueError("invalid runtime configuration")
            timing = event.get("schedule", event)
            start, end, settle, close = [
                timing[field]
                for field in ("start_at", "end_at", "settle_until", "close_at")
            ]
            opening = timing.get("open_at", start)
            if not 0 <= opening <= start < end <= settle <= close or any(
                opening < b and a < close for a, b in windows.setdefault(kind, [])
            ):
                raise ValueError(f"invalid or overlapping {kind} schedule")
            windows[kind].append((opening, close))
            entry["open_at"] = item.get("open_at", opening)
            binding, assets = artwork.package(files, key, event, kind, catalogs)
            homes[key] = binding
            entry["download"] = binding
            if kind == "score_match":
                event["presentation"]["home_manifest"] = "home.json"
            elif kind == "challenge_festival":
                event.update(
                    banner_asset=assets["banner"]["path"],
                    background_asset=assets["background"]["path"],
                )
            elif kind == "medley_festival":
                presentation = event["presentation"]
                presentation.update(
                    banner=assets["banner"]["path"],
                    background=assets["background"]["path"],
                    title=assets["banner"]["path"],
                )
                presentation["files"] = {
                    presentation[name]: hashlib.sha256(
                        files[f"{target}/assets/{name}.png"]
                    ).hexdigest()
                    for name in ("banner", "background")
                }
            else:
                event["presentation"]["banner_asset"] = assets["banner"]["path"]
                if kind == "marathon":
                    event["presentation"]["point_icon_asset"] = assets["token"]["path"]
            files[f"{target}/runtime.json"] = common.json_bytes(event)
            entries.append(entry)
        files["event_home.json"] = common.json_bytes(
            dict(schema_version=1, enabled=True, bindings=homes)
        )
        for name in ("event_presentation", "score_match_presentation"):
            files[name + ".json"] = common.json_bytes(catalogs)
        files["schedule.json"] = common.json_bytes(
            dict(schema_version=1, events=entries)
        )
        files["installed.json"] = common.json_bytes(schedule)
        for path in sorted((root / "shared").glob("*.json")):
            files[path.name] = common.json_bytes(json.loads(path.read_bytes()))
    except (OSError, ValueError, TypeError, KeyError) as error:
        report.errors.append(f"events: {error}")
    return files


def build(stage: Path, files: dict[str, bytes]) -> dict:
    paths = {}
    for name, data in files.items():
        path = stage / "events" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        paths[name] = path
    bundle = stage / "events-bundle.zip"
    build_songs.write_zip(bundle, paths)
    digest = build_songs.checksum(bundle)
    return dict(
        bundle=bundle.name,
        sha256=digest,
        content_hash=digest,
        size=bundle.stat().st_size,
    )
