# NPPS4 Static Resources

Unified static resources for NPPS4, based on client version `59.4`. The release modules are `songs`, `previews` and `items`. Event data is maintained separately from client release bundles.

## Event configuration

The management application reads the six sets of Japanese reference schedules in `events/rewards/` through the Admin API. The API saves shared templates and event records to `events/config.json` and confirmed PNGs to `events/assets/<id>/`. Preserve existing records when editing this file. These settings do not activate the game scheduler.

## Member editor configuration

The Admin API reads `units/overrides.json` and `units/editor-rules.json` at the same commit. Both use schema 1 and client 59.4. Catalog edits write only the overrides file. Member files are validated during builds and stay outside the game release bundles.

Custom members have their own IDs starting at 1000001 in `units/custom.json`. The server commits each record together with its plain PNG files in `units/custom/<id>/`. The required `main.png` serves both states by default. Optional `awakened.png` supplies the second image for cards supporting both states. The record holds SHA-256 digests in `art`. The preview renders the stars and attribute separately.

The optional `frames` object maps each artwork slot to its framing settings. Mode `fixed` requires a 512 × 720 original. Mode `crop` retains the original and adds a plain 512 × 720 `<slot>-crop.png` with SHA-256 digest `rendered`. Integer `zoom` runs from 100 to 500 percent of the minimum scale to cover the card. Coordinates `x` and `y` run from 0 to 1 as fractions of the horizontal and vertical overflow, with 0.5 centered. Older entries without framing keep their original files and centered preview.

The same export script generates `units/custom-rules.json` with growth bases, leader types and bonus tags. The 67 base keys cover the kind, rarity and attribute combinations in 59.4. Regular cards retain keys such as `UR.Smile` and the first two-state template. Other kinds use the first matching card and a kind prefix, for example `5.UR.Smile` for BOX. Older records without `kind` default to regular cards (1).

Each record stores the growth base as `baseId`, selects a skill template in `sid` (0 for none), and uses the same numeric field keys as overrides. The editor initializes leader and bonus rates from the template, storing them in `changes`. Missing rates are zero. Custom skills never participate in catalog skill synchronization. BOX and costume records must have `awakenedOnly` enabled. Practice and LIVE ARENA records have one image and no awakening stage.

Each override is keyed by the decimal internal unit ID. For example, card No.127 has unit ID 132. Its entry may look like this.

```json
{
  "unitId": 132,
  "changes": {"stat.2": 5350, "skill.1.2": 6, "rate": 13},
  "skillTemplate": {"sid": 29, "effect": 9, "trigger": 3},
  "growth": {"mode": "manual", "curve": 1, "levels": [1, 80, 100, 500], "edits": {"manual.26.2": "4600"}}
}
```

The template borrows its level table without changing the source skill. Stat columns 0–3 are HP, Smile, Pure and Cool. Skill keys use one-based levels and columns 0–4 for threshold, chance, amount, duration and activation limit. Leader edits use `rate` or `extra.N`. Growth modes are `original`, `custom` and `manual`. Removing a unit entry restores the baseline.

Regenerate the constraints with `python scripts/units/export_rules.py ../web-management/src/members/catalog-59.4.json` from this repository. Unit tuples contain original skill ID, rarity, kind, level cap, minimum base stats and extra leader count (−1 for no leader). Skill tuples contain effect, trigger, level count and allowed column digits. Keep the overrides file when regenerating.

## Directory Structure

```text
.
├── repo.json                         # Repository manifest (schema_version, base_client_version, modules)
├── songs/
│   ├── module.json                   # Module config and custom ID range bounds
│   ├── global/
│   │   ├── schema.sql                # Captured live.db_ SQLite DDL
│   │   ├── rotations.json            # special_live_rotation_m rows
│   │   ├── reward_templates.json     # Common live_goal_reward_m templates
│   │   ├── static_tables.json        # Remaining master tables + orphaned goal rewards
│   │   └── official_audio_index.json # Optional ZIP byte-range index for official audio previews
│   ├── tracks/<05d>/
│   │   ├── track.json                # Track, live_time, settings, entries, goal_rewards, asset_overrides
│   │   ├── charts/                   # Note chart JSON files for the track
│   │   └── assets/                   # Optional per-track audio/image overrides
│   └── extra_beatmaps/               # Unreferenced official beatmap JSON files
├── previews/
│   ├── module.json                   # Previews module config (base client version 59.4)
│   ├── manifest.json                 # Virtual client asset path -> WebP preview file index
│   └── images/*.webp                 # Content-addressed official cover/title WebP previews
├── scripts/
│   ├── validate.py                   # Multi-module validation CLI (stdlib-only)
│   ├── build.py                      # Multi-module build & manifest CLI (stdlib-only)
│   ├── previews/
│   │   ├── extract_official_previews.py  # Offline n4dlapi preview/audio-index extractor
│   │   ├── klab_images.py                # HonokaMiku + KLab LINK/IMAG/TEXB decoder
│   │   ├── validate_previews.py          # Previews module validator
│   │   └── build_previews.py             # Previews bundle compiler
│   └── songs/
│       ├── extract_from_server.py    # One-time extractor from overlaid server data
│       ├── validate_songs.py         # Songs validator and SQLite catalog loader
│       ├── build_songs.py            # Songs bundle & client package compiler
│       └── common.py                 # Shared JSON/SQLite/verification helpers
└── tests/
    ├── test_previews.py              # KLab image decoding, audio index, and previews build tests
    └── test_songs.py                 # Unit and round-trip tests
```

## ID Range Conventions

Official `59.4` tracks use `"origin": "official"`. Custom additions must use `"origin": "custom"` and stay within the non-overlapping ranges enforced by `songs/module.json`:

| Identifier | Custom Range | Notes |
| --- | --- | --- |
| `live_track_id` | `>= 10001` | Must match the 5-digit zero-padded directory name (`tracks/<05d>`). |
| `live_setting_id` | `>= 50001` | Must belong to its parent `live_track_id`. |
| `live_difficulty_id` | `50001..89999` | Avoids the Marathon-reserved range `90000..99999`. |
| `live_goal_reward_id` | `>= 100001` | Optional in `track.json`; when omitted, deterministically generated as `live_difficulty_id * 10000 + live_goal_type * 10 + rank`. |

## CLI Commands

Run all commands from the repository root (`python3 -B` avoids writing `__pycache__` locally):

```bash
# 1. Extract overlaid 59.4 master data and beatmaps from a local server checkout
python3 -B scripts/songs/extract_from_server.py --server-dir ../server --out-dir .

# 2. Validate enabled modules (add --strict to fail on warnings, or --json for machine output)
python3 -B scripts/validate.py

# 3. Build release artifacts (optionally verify live.db_ against an overlaid reference DB)
python3 -B scripts/build.py --out-dir dist --revision local --verify-against-db path/to/overlaid_live.db_

# 4. Run unit tests
python3 -B -m unittest discover -s tests -v

# 5. Extract/refresh official cover/title WebPs and official_audio_index.json offline
#    (requires honkypy + Pillow with WebP support; CI validate.py/build.py remain stdlib-only)
python3 -B scripts/previews/extract_official_previews.py --dlapi-url https://ll.sif.moe/npps4_dlapi --workers 16
```

Standalone module entry points are also available at `scripts/songs/validate_songs.py`, `scripts/songs/build_songs.py`, and `scripts/previews/validate_previews.py`.

## Marathon Compatibility Notes

During validation, `normal` and `special` live entries are checked for Marathon mode compatibility and emit warnings (without failing non-strict validation) when incompatible:

- **LP cost**: Requires `capital_type = 1` and `capital_value` in `{5, 10, 15, 25}`.
- **AC charts**: Settings with truthy `ac_flag` are excluded from Marathon.
- **Variable speed**: Charts containing notes with `speed != 1` trigger a Marathon exclusion warning.
- **Plain tap quota**: Plain tap notes (`effect == 1`) must meet the LP-tier token quota (`5 -> 5`, `10 -> 10`, `15 -> 16`, `25 -> 27`).

## CI & Release Artifacts

The GitHub Actions workflow runs `unittest` and `scripts/validate.py` on pull requests and pushes to `main`. On `main`, it compiles reproducible artifacts (using the commit timestamp via `SOURCE_DATE_EPOCH`) and updates the rolling `latest-main` GitHub Release with:

- `manifest.json`: Top-level build metadata (`schema_version`, `base_client_version`, `revision`, `commit_sha`, `built_at`) and per-module `bundle`, `sha256`, `content_hash`, and `size`.
- `songs-bundle.zip`: Deterministic ZIP archive containing:
  - `live.db_`: Compiled SQLite master database.
  - `beatmaps/`: Validated chart JSON files.
  - `assets/` and `assets_manifest.json`: SHA-256 content-addressed asset files and lookup metadata.
  - `catalog_meta.json`: Track/difficulty counts, `track_origins`, `disabled_track_ids`, `disabled_difficulty_ids`, `revision`, and `built_at`.
  - `client/update/live_db_<sha8>.zip`: Client update package containing `db/live/live.db_`.
  - `client/live_packages/<track_id>.zip`: Per-track client asset override archives (when `asset_overrides` are defined).
  - `official_audio_index.json` (when present): Verified ZIP byte-range index for official song audio.
- `previews-bundle.zip`: Deterministic ZIP archive containing `module.json`, `manifest.json`, and content-addressed `images/*.webp` files for official song covers and titles.

### Item master data

`items/` contains the complete 59.4 item master: `general/<id>/item.json`
(582 official general items), `recovery/<id>/item.json` (47 recovery items),
`global/schema.sql`, and lossless auxiliary tables in `global/static_tables.json`.
Each document contains `origin`, `archived`, the complete SQLite `item` row,
optional named sub-table rows, and `asset_overrides` mapping client PNG paths to
filenames relative to that item's `assets/` directory. Reinforcement targets are
an array; other sub-table fields are single rows. Archived items remain in the
master database and carry their archive flag in catalog metadata.

Custom IDs start at 1000001 in each kind. General currencies 2, 3, and 4 must
remain official, active, and keep their original item category. PNG overrides
must reference an icon field, have valid PNG chunks, and stay inside `assets/`.

```sh
python3 -B scripts/items/extract_from_server.py --server-dir ../server --out-dir /tmp/item-extraction
python3 -B scripts/validate.py
python3 -B scripts/build.py --out-dir dist --revision local --verify-items-db ../server/data/db/59.4/item.db_
python3 -B -m unittest discover -s tests -v
```

The stdlib-only build publishes `items-bundle.zip` with `item.db_`,
`catalog_meta.json` (including source documents for archive/edit inspection),
content-addressed PNGs and `assets_manifest.json`, and
`client/update/item_db_<sha8>.zip` containing `db/item/item.db_`.
When overrides exist it also publishes `item_assets_<sha8>.zip` with the PNGs at
their virtual client paths. The repository build accepts `--verify-against-db`
with `item.db_` as a convenience; `--verify-items-db` allows independent item and
song reference comparisons in one build.

The offline official preview extractor also scans general/recovery icon fields,
including localized paths. Re-run the existing preview extraction command to
populate their content-addressed WebPs; extraction needs the configured official
asset provider and image encoder as described above.

## Event releases

Install the image build dependencies with `python3 -m pip install -r scripts/events/requirements.txt` in the build environment. Run `python3 scripts/validate.py` before building. Inspect the events entry in the release manifest and the generated `events-bundle.zip`.

The editor indexes UUIDs in `events/config.json`. A definition contains UTC dates, a rules snapshot with overrides, songs, resolved reward rows and two PNGs. Reward presets remain under `rewards/` and shared template exports under `templates/`. The initial `schedule.json` has no published events. Never reset its ID counter when withdrawing or archiving.

The authenticated publisher resolves the installed live catalog and checks engine constraints before atomically writing `published/<uuid>/<revision>/` and the schedule. Challenge Festival uses an explicit five-round V1 definition. Four other modes use V2. Only pinned revisions enter the module. The build checks identity, timing and file hashes, generates localized native textures and ZIPs and emits a runtime schedule and installed version index. A broken snapshot blocks the release. Publish a corrected revision rather than editing history.
