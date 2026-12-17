"""Validate the Japanese event schedules before embedding them in the editor."""

from datetime import date
import json
from pathlib import Path

# Ordinals are persistent draft IDs. Four SR (2) and generic cases (5, 6) are custom.
KINDS = ("marathon", "score_match", "medley_festival", "team_duty", "challenge_festival", "adventure_stroll")
# Each case specifies the variant and the exact PT / PT ranking slots used.
SCENARIOS = {
    "sr": (0, {"s1"}, {"s1"}),
    "two_sr": (1, {"s1"}, {"s2"}),
    "ur": (3, {"s1", "a1", "a2"}, {"s1", "a3"}),
    "two_sr_transfer": (4, {"s1", "a4"}, {"s2", "a5"}),
    "seven_sr": (7, {"s1", "s2", "s3", "s4", "s5"}, {"s6", "s7"}),
    "three_ur": (8, {"s1", "s2", "s3", "a2"}, {"s1", "s2", "s3", "a3"}),
    "no_card": (9, set(), set()),
}


def validate_rows(rows: list, ranked: bool, slots: set, items: set, prize_count: int) -> None:
    """A rank range can repeat for different awards. Distinct ranges must be consecutive."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty reward table")
    seen = set()
    used = set()
    last = (0, 0)
    for row in rows:
        if not isinstance(row, list) or len(row) != (4 if ranked else 3):
            raise ValueError(f"bad reward row {row}")
        start, end = row[0], row[1] if ranked else row[0]
        prize, amount = row[-2:]
        if any(type(n) is not int or n <= 0 for n in (start, end, amount)) or end < start:
            raise ValueError(f"bad threshold or quantity {row}")
        if ranked and (start, end) != last and start != last[1] + 1:
            raise ValueError(f"rank gap or overlap {row}")
        if not ranked and start < last[0]:
            raise ValueError(f"unordered PT threshold {row}")
        last = start, end
        if type(prize) is int and 4 <= prize < prize_count:
            pass  # Named sticker, support card or other non-item reward.
        elif isinstance(prize, str) and prize in slots:
            used.add(prize)
        elif not isinstance(prize, str) or prize not in items:
            raise ValueError(f"unknown reward {row}")
        if (start, prize) in seen:
            raise ValueError(f"duplicate reward {row}")
        seen.add((start, prize))
    if used != slots:
        raise ValueError(f"missing card slots {sorted(slots - used)}")


def load_rewards(directory: Path, items: set[str]) -> tuple[list[str], dict]:
    prizes = json.loads((directory / "prizes.json").read_text("utf-8"))
    result = {}
    for kind_id, kind in enumerate(KINDS):
        source = directory / f"{kind}.json"
        doc = json.loads(source.read_text("utf-8"))
        if doc["schema_version"] != 1 or doc["kind"] != kind or not doc["schedules"]:
            raise ValueError(f"invalid schedule header in {source}")
        for schedule in doc["schedules"]:
            scenario = schedule.pop("scenario")
            try:
                variant, pt_slots, rank_slots = SCENARIOS[scenario]
                key = f"{kind_id}-{variant}"
                if key in result:
                    raise ValueError("duplicate schedule")
                if type(schedule["num"]) is not int or schedule["num"] <= 0 or not schedule["name"].strip():
                    raise ValueError("missing reference edition")
                date.fromisoformat(schedule["start"])
                validate_rows(schedule["pt"], False, pt_slots, items, len(prizes))
                validate_rows(schedule["rank"], True, rank_slots, items, len(prizes))
                result[key] = schedule
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{source.name} / {scenario}: {error}") from error
    return prizes, result
