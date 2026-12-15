"""Check the independent custom member catalog and its uncomposited artwork."""

import hashlib
import re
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
            and set(member) - {"kind"} == FIELDS,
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
        for slot, digest in art.items():
            path = common.contained_path(directory, f"custom/{key}/{slot}.png")
            content = path.read_bytes()
            common.require(
                hashlib.sha256(content).hexdigest() == digest,
                f"Artwork mismatch {path}",
            )
            validate_items.validate_png(content)
