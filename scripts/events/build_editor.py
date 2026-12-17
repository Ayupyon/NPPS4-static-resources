"""Build a portable event editor without changing the client release modules."""

import argparse
import base64
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from events.rewards import load_rewards
from items import common as item_common
from songs import common

GROUPS = ("累计 PT", "PT 排名", "分数排名", "SM 评分排名", "共同目标", "地点任务")
FORMATS = {"csv": "text/csv;charset=utf-8", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def embed(value) -> str:
    """Keep literal HTML, including closing script tags, out of the data block."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def data_url(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def render(template: Path, replacements: dict[str, str]) -> str:
    source = text(template)
    for key in replacements:
        if source.count(key) != 1:
            raise ValueError(f"{template.name}: expected one {key}")
    # Only replace markers in the source template, never in user data.
    return re.sub("|".join(map(re.escape, replacements)), lambda match: replacements[match[0]], source)


def data_tag(key: str, value) -> str:
    return f'<script type="application/json" id="{key}">{embed(value)}</script>'


def load_songs(root: Path) -> tuple[list, dict, list[int]]:
    """Resolve daily rotation entry IDs against enabled charts, never by song title."""
    previews = root / "previews"
    manifest = common.read_json(previews / "manifest.json")["items"]
    songs = root / "songs"
    daily_ids = {r["live_difficulty_id"] for r in common.read_json(songs / "global/rotations.json")}
    tracks, images, daily = [], {}, set()
    for path in sorted((songs / "tracks").glob("*/track.json")):
        track = common.read_json(path)
        if track["archived"] or not track["enabled"]:
            continue
        identity = track["live_track_id"]
        charts, cover = [], ""
        for chart in track["settings"]:
            entries = {e["live_difficulty_id"] for e in chart["entries"] if e["enabled"]}
            if not entries:
                continue
            if entries & daily_ids:
                daily.add(identity)
            charts.append([chart[key] for key in (
                "live_setting_id", "difficulty", "stage_level", "attribute_icon_id",
                "s_rank_combo", "swing_flag", "ac_flag",
            )])
            image = manifest.get(chart["live_icon_asset"])
            if image and not cover:
                file = common.contained_path(previews, image["file"])
                cover = file.stem
                if cover not in images:
                    images[cover] = data_url(file, "image/webp")
        if charts:
            tracks.append([identity, track["name"], track["name_en"] or "", int(track["live_time"] + 0.5),
                           cover, sorted(charts), track["member_category"] or 0])
    return tracks, images, sorted(daily)


def load_items(root: Path) -> list:
    """Use the Admin API's item key, subtype and recovery units for the offline catalog."""
    result = []
    for kind, (_, column, _) in item_common.TABLES.items():
        for path in (root / "items" / kind).glob("*/item.json"):
            doc = common.read_json(path)
            if doc["archived"]:
                continue
            item = doc["item"]
            identity = item[column]
            effect = ""
            if kind == "recovery":
                percent = item["recovery_type"] == 1
                subtype = "recovery_percentage" if percent else "recovery_fixed"
                effect = f"LP +{item['recovery_value']}" + ("%" if percent else "")
            elif identity in item_common.PROTECTED_IDS:
                subtype = "currency"
            else:
                subtype = next((key for key in item_common.SUBTABLES if doc.get(key)), "general")
                # 59.4 scouting ticket IDs in the offline editor snapshot.
                if subtype == "general" and identity in (1, 5, 8):
                    subtype = "scouting_ticket"
            result.append([kind, identity, item["name"], item["name_en"] or "", subtype, effect, doc["origin"]])
    return sorted(result)


def image_cache(path: Path | None) -> dict:
    if not path:
        return {}
    cache = common.read_json(path)
    for key, value in cache.items():
        if not re.fullmatch(r"data:image/(?:png|webp|jpeg);base64,[A-Za-z0-9+/]+=*", value):
            raise ValueError(f"invalid embedded image for {key}")
    return cache


def load_members(directory: Path, icons: Path | None, art: Path | None) -> tuple[list, dict, str]:
    data = common.read_json(directory / "catalog-59.4.json")
    data["images"] = image_cache(art)
    portraits = image_cache(icons)
    rows, paths = [], {}
    for c in sorted(data["cards"], key=lambda card: -card["no"]):
        key = c["id"]
        if key in paths or not c["icon"].startswith("assets/image/"):
            raise ValueError(f"invalid member record {key}")
        paths[key] = c["icon"]
        rows.append([key, c["no"], c["who"], data["zh"]["people"].get(str(c["who"])) or c["name"],
                     data["zh"]["titles"].get(str(key)) or c["title"], c["rarity"], c["color"],
                     c["team"], c["name"], c["title"], c["sub"], c["kind"]])
    if icons and set(paths.values()) != set(portraits):
        raise ValueError("portrait keys must match all card icon paths in the 59.4 catalog")
    picker = render(directory / "picker.html", {
        "/* PICKER_CSS */": text(directory / "picker.css"),
        "/* LOCALE_JS */": text(directory / "locale.js"),
        "/* PICKER_JS */": text(directory / "picker.js"),
        '<script type="application/json" id="card-icons"></script>': data_tag("card-icons", portraits),
        '<script type="application/json" id="data"></script>': data_tag("data", data),
    })
    return rows, paths, picker


def build(root: Path, output: Path, icons: Path | None = None, art: Path | None = None) -> dict:
    events = root / "events"
    items = load_items(root)
    prizes, schedules = load_rewards(events / "rewards", {f"{r[0]}:{r[1]}" for r in items})
    tracks, covers, daily = load_songs(root)
    cards, paths, picker = load_members(events / "members", icons, art)
    resources = {
        "itemSeed": items, "tracks": tracks, "trackImages": covers, "dailyTracks": daily,
        "cardRows": cards, "iconPaths": paths, "jpRewards": schedules, "prizes": prizes,
        "rewardDownloads": {
            f"{group}.{ext}": data_url(events / "imports" / f"{group}.{ext}", mime)
            for group in GROUPS for ext, mime in FORMATS.items()
        },
    }
    document = render(events / "index.html", {
        "/* EDITOR_CSS */": text(events / "editor.css"),
        "/* EDITOR_JS */": text(events / "editor.js"),
        '<script type="application/json" id="resources"></script>': data_tag("resources", resources),
        '<script type="application/json" id="member-library-data"></script>': data_tag("member-library-data", picker),
    })
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8", newline="\n")
    return {"tracks": len(tracks), "daily": len(daily), "items": len(items), "members": len(cards),
            "templates": len(schedules), "local_icons": bool(icons), "output": str(output)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-dir", type=Path, default=common.ROOT)
    parser.add_argument("--output", type=Path, help="Default: dist/event-editor.html")
    parser.add_argument("--icons", type=Path, help="Optional 59.4 card icon data URL map")
    parser.add_argument("--art", type=Path, help="Optional supplemental preview data URL map")
    args = parser.parse_args()
    output = args.output or args.repo_dir / "dist/event-editor.html"
    print(json.dumps(build(args.repo_dir, output, args.icons, args.art), ensure_ascii=False))


if __name__ == "__main__":
    main()
