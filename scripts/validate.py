"""Validate the enabled static resource modules."""

import argparse
from pathlib import Path

from events import release
from items import validate_items
from previews import validate_previews
from songs import common, validate_songs
from units import validate_overrides

VALIDATORS = {
    "events": release.validate,
    "items": validate_items.validate,
    "songs": validate_songs.validate,
    "previews": validate_previews.validate,
}


def main() -> int:
    """Dispatch validation across configured modules."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-dir", type=Path, default=common.ROOT)
    validate_songs.add_output_options(parser)
    args = parser.parse_args()
    report = validate_songs.Report()
    try:
        validate_overrides.validate(args.repo_dir)
        for module in common.read_repo(args.repo_dir):
            VALIDATORS[module](common.contained_path(args.repo_dir, module), report)
    except validate_songs.INPUT_ERRORS as error:
        report.errors.append(str(error))
    return report.emit(args.format, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
