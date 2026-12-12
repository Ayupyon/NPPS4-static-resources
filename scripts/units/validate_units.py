"""Validate the released 59.4 unit index and its separate search classifications."""

import csv
import hashlib
from pathlib import Path

from songs import common, validate_songs

# SHA-256 of ordered "unit_number:unit_id:unit_type_id\n" from the released master.
# Both ID columns can be unique even after two internal IDs have been swapped.
IDENTITIES = "e1dafeca9ad7e9b39abe6b5af938c3f15b23344a9abc320aca03b383a189d5c9"
FIELDS = (
    "unit_number unit_id unit_type_id name eponym rarity attribute card_type "
    "card_type_name member_category team original_subunit subunit subunit_source "
    "member_tag_ids disable_rank_up hp_max smile_max pure_max cool_max "
    "default_unit_skill_id default_leader_skill_id normal_card_id rank_max_card_id "
    "normal_icon_asset rank_max_icon_asset"
).split()
TEAMS = {"0": "其他", "1": "μ's", "2": "Aqours", "3": "虹咲", "4": "Liella!"}


def check_cards(path: Path, module: dict) -> None:
    groups = common.as_object(module["subunits"], "subunits")
    extra = common.as_object(module["supplemental_members"], "supplemental_members")
    types = common.as_object(module["card_types"], "card_types")
    require = common.require
    tag_map = {str(tag): name for name, tag in groups.items() if tag is not None}
    require(
        len(groups) == 13
        and set(tag_map) == {str(i) for i in (*range(6, 12), 1000, 1001, 1002)}
        and {name for name, tag in groups.items() if tag is None}
        == {"R3BIRTH", "CatChu!", "KALEIDOSCORE", "5yncri5e!"},
        "Invalid 59.4 subunit definitions",
    )
    seen_ids, used_members = set(), set()
    previous = 0
    identities = hashlib.sha256()
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        require(reader.fieldnames == FIELDS, "Invalid units CSV header")
        for row in reader:
            line = f"cards.csv line {reader.line_num}"
            require(
                None not in row and None not in row.values(), f"{line}: column count"
            )
            number, uid, member = (row[key] for key in FIELDS[:3])
            require(
                int(number) > previous, f"{line}: duplicate or unordered unit_number"
            )
            require(uid not in seen_ids, f"{line}: duplicate unit_id")
            previous = int(number)
            seen_ids.add(uid)
            identities.update(f"{number}:{uid}:{member}\n".encode())
            require(
                row["name"].strip()
                and TEAMS.get(row["member_category"]) == row["team"],
                f"{line}: missing name or invalid team",
            )
            require(
                types.get(row["card_type"]) == row["card_type_name"],
                f"{line}: card type",
            )
            require(
                row["rarity"] in {"N", "R", "SR", "SSR", "UR"}
                and row["attribute"] in {"Smile", "Pure", "Cool", "All"},
                f"{line}: rarity or attribute",
            )
            for field in (
                "hp_max",
                "smile_max",
                "pure_max",
                "cool_max",
                "normal_card_id",
                "rank_max_card_id",
            ):
                require(int(row[field]) > 0, f"{line}: invalid {field}")
            tags = set(row["member_tag_ids"].split("|"))
            original = [tag_map[tag] for tag in tags if tag in tag_map]
            require(
                original
                == ([row["original_subunit"]] if row["original_subunit"] else []),
                f"{line}: master subunit disagrees with tags",
            )
            subunit, source = row["subunit"], row["subunit_source"]
            if original:
                require(
                    (subunit, source) == (original[0], "master"),
                    f"{line}: master subunit changed",
                )
            elif member in extra:
                used_members.add(member)
                require(
                    subunit in groups
                    and source in {"alternate", "transfer_identity", "official"}
                    and extra[member]
                    == {"name": row["name"], "subunit": subunit, "source": source},
                    f"{line}: supplemental membership mismatch",
                )
            else:
                if int(row["disable_rank_up"]) > 0:
                    reason = "support"
                elif member in {"84", "124"}:
                    reason = "group_card"
                elif "50" in tags:
                    reason = "transfer"
                elif "51" in tags:
                    reason = "other_group"
                else:
                    raise ValueError(f"{line}: unclassified member {member}")
                require(
                    not subunit and source == reason,
                    f"{line}: expected {reason} without subunit",
                )
    require(used_members == set(extra), "Unused supplemental member")
    require(
        len(seen_ids) == 4003 and identities.hexdigest() == IDENTITIES,
        "Unit identities differ from the 59.4 master",
    )


def validate(directory: Path, report: validate_songs.Report) -> dict[str, Path] | None:
    """Return only the two files that belong in the unit release."""
    try:
        files = {
            name: common.contained_path(directory, name)
            for name in ("module.json", "cards.csv")
        }
        module = common.as_object(
            common.read_json(files["module.json"]), "units/module.json"
        )
        common.validate_version(module, "units/module.json")
        common.require(module.get("module") == "units", "Expected units module")
        check_cards(files["cards.csv"], module)
        return files
    except (*validate_songs.INPUT_ERRORS, csv.Error) as error:
        report.errors.append(f"units: {error}")
        return None
