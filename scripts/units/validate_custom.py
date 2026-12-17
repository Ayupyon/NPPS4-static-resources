"""Check the independent custom member catalog and its uncomposited artwork."""

import hashlib
import re
import struct
from pathlib import Path

from items import validate_items
from songs import common
from units import validate_overrides as editor

FIELDS = {
    "name",
    "title",
    "rarity",
    "color",
    "awakenedOnly",
    "baseId",
    "growth",
    "sid",
    "skillName",
    "lead",
    "bonusTag",
    "bonusColor",
    "changes",
    "art",
}


def validate_image(
    path: Path, digest: str, fixed: bool, *, crop_source: bool = False
) -> None:
    content = path.read_bytes()
    common.require(
        hashlib.sha256(content).hexdigest() == digest, f"Artwork mismatch {path}"
    )
    validate_items.validate_png(content, crop_source=crop_source)
    if fixed:
        common.require(
            content[16:24] == struct.pack(">II", 512, 720),
            f"Expected 512 x 720 PNG {path}",
        )


def validate(directory: Path, rules: dict) -> None:
    def read(name: str) -> dict:
        obj = common.as_object(
            common.read_json(common.contained_path(directory, name)), name
        )
        common.validate_version(obj, name)
        return obj

    doc = read("custom.json")
    options = read("custom-rules.json")
    common.require(
        set(doc) == {"schema_version", "base_client_version", "members"},
        "Invalid custom catalog",
    )
    for key, value in common.as_object(doc["members"], "members").items():
        member = common.as_object(value, key)
        common.require(
            re.fullmatch("[1-9][0-9]{6,9}", key)
            and 1000001 <= int(key) <= editor.MAX_VALUE
            and set(member) - {"kind", "frames"} == FIELDS,
            f"Invalid custom member {key}",
        )
        common.require(
            all(
                isinstance(member[k], str) and len(member[k]) <= 80
                for k in ("name", "title", "skillName")
            )
            and member["name"].strip()
            and type(member["awakenedOnly"]) is bool,
            "Invalid profile",
        )
        common.require(
            all(
                type(member[k]) is int
                for k in ("baseId", "sid", "lead", "bonusTag", "bonusColor")
            ),
            "Expected integer IDs",
        )
        kind = member.get("kind", 1)
        common.require(type(kind) is int and 1 <= kind <= 7, "Invalid card kind")
        prefix = "" if kind == 1 else f"{kind}."
        combination = f"{prefix}{member['rarity']}.{member['color']}"
        common.require(
            options["bases"].get(combination) == member["baseId"], "Invalid base"
        )
        _, rarity, base_kind, cap, mins, _ = rules["units"][str(member["baseId"])]
        common.require((rarity, base_kind) == (member["rarity"], kind), "Base mismatch")
        common.require(
            kind not in (5, 6) or member["awakenedOnly"], "Expected awakened card"
        )
        common.require(
            kind not in (4, 7) or not member["awakenedOnly"], "No awakening stage"
        )
        growth = common.as_object(member["growth"], "growth")
        editor.validate_growth(growth, cap)
        sid, lead, bonus = member["sid"], member["lead"], member["bonusTag"]
        skill = rules["skills"].get(str(sid))
        common.require(
            kind not in (4, 6, 7) or (cap == 1 and not lead), "Invalid special card"
        )
        valid_skill = skill and (
            skill[:2] == [0, 0]
            if kind == 4
            else kind not in (6, 7) and skill[0] > 0 and skill[1]
        )
        common.require(
            (not sid and not member["skillName"]) or (sid and valid_skill),
            "Invalid skill",
        )
        common.require(
            (not lead or lead in options["leaders"])
            and (not bonus or lead and bonus in options["tags"])
            and member["bonusColor"] in (1, 2, 3),
            "Invalid leader configuration",
        )
        editor.validate_fields(
            key, member, rules["skills"], sid, mins, int(bool(bonus)) if lead else -1
        )
        art = common.as_object(member["art"], "art")
        common.require(
            set(art) == {"main"}
            or (
                kind not in (4, 7)
                and not member["awakenedOnly"]
                and set(art) == {"main", "awakened"}
            ),
            "Invalid artwork slots",
        )
        frames = common.as_object(member.get("frames", {}), "frames")
        common.require(frames.keys() <= art.keys(), "Missing artwork for frame")
        for slot, digest in art.items():
            path = common.contained_path(directory, f"custom/{key}/{slot}.png")
            frame = common.as_object(frames[slot], slot) if slot in frames else None
            fixed = frame == {"mode": "fixed"}
            validate_image(
                path,
                digest,
                fixed,
                crop_source=frame is not None and frame.get("mode") == "crop",
            )
            if fixed or frame is None:
                continue
            common.require(
                set(frame) == {"mode", "zoom", "x", "y", "rendered"}
                and frame["mode"] == "crop"
                and type(frame["zoom"]) is int
                and 100 <= frame["zoom"] <= 500
                and all(
                    type(frame[k]) in (int, float) and 0 <= frame[k] <= 1
                    for k in ("x", "y")
                ),
                "Invalid crop",
            )
            crop = common.contained_path(directory, f"custom/{key}/{slot}-crop.png")
            validate_image(crop, frame["rendered"], True)
