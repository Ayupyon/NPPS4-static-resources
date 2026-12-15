"""Validate 59.4 administration data independently of gameplay release bundles."""

import re
from pathlib import Path

from songs import common

MAX_VALUE = 2147483647


def validate_growth(growth: dict, cap: int) -> None:
    common.require(
        set(growth) == {"levels", "curve", "mode", "edits"}, "Invalid growth keys"
    )
    mode = growth["mode"]
    common.require(mode in ("manual", "custom", "original"), "Unknown growth mode")
    curve = growth["curve"]
    common.require(
        type(curve) is int and (curve == 1 or curve == 2 and cap > 100), "Invalid curve"
    )
    levels = common.as_array(growth["levels"], "levels")
    common.require(
        levels
        and all(type(x) is int for x in levels)
        and sorted(set(levels)) == levels
        and levels[0] == 1
        and levels[-1] == cap,
        "Invalid growth levels",
    )
    edits = common.as_object(growth["edits"], "growth.edits")
    common.require(cap != 1 or (not edits and mode == "original"), "Unexpected growth")
    for key, value in edits.items():
        cell = re.fullmatch(r"(custom|manual)\.([1-9][0-9]{0,2})\.[0-3]", key)
        common.require(
            cell
            and int(cell[2]) <= cap
            and (cell[1] != "custom" or int(cell[2]) in levels)
            and isinstance(value, str)
            and re.fullmatch("[0-9]{1,10}", value)
            and 0 < int(value) <= MAX_VALUE,
            f"Invalid cell {key}",
        )


def validate_document(doc: dict, rules: dict) -> None:
    common.validate_version(doc, "units/overrides.json")
    common.validate_version(rules, "units/editor-rules.json")
    common.require(
        set(doc) == {"schema_version", "base_client_version", "overrides"},
        "Unexpected override keys",
    )
    skills = common.as_object(rules["skills"], "skills")
    units = common.as_object(rules["units"], "units")
    for key, value in common.as_object(doc["overrides"], "overrides").items():
        record = common.as_object(value, key)
        common.require(
            key in units
            and type(record["unitId"]) is int
            and key == str(record["unitId"])
            and set(record) <= {"unitId", "changes", "growth", "skillTemplate"},
            f"Invalid member {key}",
        )
        sid, _, kind, cap, mins, extras = units[key]
        if "growth" in record:
            validate_growth(common.as_object(record["growth"], "growth"), cap)
        if "skillTemplate" in record:
            template = common.as_object(record["skillTemplate"], "skillTemplate")
            common.require(
                set(template) == {"sid", "effect", "trigger"}
                and all(type(v) is int for v in template.values())
                and template["sid"] != sid
                and kind in (1, 2, 3, 4, 5),
                "Invalid template",
            )
            sid = template["sid"]
            expected = skills[str(sid)][:2] if sid else [-1, 0]
            common.require(
                expected == [template["effect"], template["trigger"]]
                and (not sid or (kind == 4) == (expected[0] == 0)),
                "Incompatible skill",
            )
        validate_fields(key, record, skills, sid, mins, extras)


def validate_fields(
    key: str, record: dict, skills: dict, sid: int, mins: list, extras: int
) -> None:
    for field, number in common.as_object(record["changes"], "changes").items():
        lower, upper, decimal = 0, MAX_VALUE, False
        if stat := re.fullmatch(r"stat\.([0-3])", field):
            lower = mins[int(stat[1])]
        elif field == "rate" and extras >= 0:
            pass
        elif (extra := re.fullmatch(r"extra\.(0|[1-9][0-9]?)", field)) and int(
            extra[1]
        ) < extras:
            pass
        elif sid and (skill := re.fullmatch(r"skill\.([1-9][0-9]?)\.([0-4])", field)):
            effect, _, count, columns = skills[str(sid)]
            col = skill[2]
            common.require(
                int(skill[1]) <= count and col in columns, f"Invalid field {field}"
            )
            lower = int(col in "04")
            upper = 100 if col == "1" else MAX_VALUE
            decimal = col == "3" or col == "2" and effect in (2000, 2600)
        else:
            raise ValueError(f"Unknown field {field}")
        common.require(
            (type(number) is int or decimal and type(number) is float)
            and lower <= number <= upper
            and round(number, 3) == number,
            f"Invalid {key}/{field}",
        )


def validate(root: Path) -> None:
    directory = common.contained_path(root, "units")
    config = directory / "overrides.json"
    index = directory / "editor-rules.json"
    custom = common.contained_path(directory, "custom.json")
    if config.exists() or index.exists() or custom.exists():
        rules = common.as_object(
            common.read_json(common.contained_path(directory, "editor-rules.json")),
            "rules",
        )
        validate_document(
            common.as_object(
                common.read_json(common.contained_path(directory, "overrides.json")),
                "overrides",
            ),
            rules,
        )
        if custom.exists() or (directory / "custom-rules.json").exists():
            from units import validate_custom

            validate_custom.validate(directory, rules)
