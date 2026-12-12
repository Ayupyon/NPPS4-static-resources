# NPPS4 Static Resources

Unified, multi-module static resource repository for NPPS4, built on base client version `59.4`. It manages the `songs`, `previews` and `units` modules.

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
├── units/
│   ├── cards.csv                     # 59.4 card identities, stats, classifications and asset references
│   └── module.json                   # Card type labels, subunit definitions and membership sources
├── scripts/
│   ├── build_files.py                # Deterministic previews and units bundles
│   ├── units/validate_units.py        # Unit identity and membership checks
│   ├── validate.py                   # Multi-module validation CLI (stdlib-only)
│   ├── build.py                      # Multi-module build & manifest CLI (stdlib-only)
│   ├── previews/
│   │   ├── extract_official_previews.py  # Offline n4dlapi preview/audio-index extractor
│   │   ├── klab_images.py                # HonokaMiku + KLab LINK/IMAG/TEXB decoder
│   │   └── validate_previews.py          # Previews module validator
│   └── songs/
│       ├── extract_from_server.py    # One-time extractor from overlaid server data
│       ├── validate_songs.py         # Songs validator and SQLite catalog loader
│       ├── build_songs.py            # Songs bundle & client package compiler
│       └── common.py                 # Shared JSON/SQLite/verification helpers
└── tests/
    ├── test_units.py                 # Identity, classification and release tests
    ├── test_previews.py              # KLab image decoding, audio index, and previews build tests
    └── test_songs.py                 # Unit and round-trip tests
```

## Unit catalog

Use [units/cards.csv](units/cards.csv) as the UTF-8 lookup table for all 4,003 released cards. Search by `unit_number` (album number) and store `unit_id` in scouting and event configurations. Both are unique. For example, No.127 maps to ID 132, while No.132 maps to ID 136. Never retry a missing album number as an internal ID. The validator checks the ordered identity triples including `unit_type_id` against the 59.4 snapshot.

The catalog uses the released master, including No.3881 (ID 3989). [LLSIF card lookup](https://card.ganbaru.by/) supplied the seven `card_type` labels and a second identity check, with [No.3881](https://card.ganbaru.by/cardApi/3881) verified separately. The four stat caps exclude equipment and limit breaks. Blank skill IDs are valid for N and support cards. Card IDs and icon paths reference the client assets.

### Subunit fields

- `member_category`, `team`, `member_tag_ids` (pipe-separated) and `original_subunit` preserve the master classification. Gameplay continues to use the original tags.
- `subunit` is a search field. `subunit_source` explains its origin or why it is blank. [module.json](units/module.json) records reviewed exceptions by `unit_type_id`. A null tag ID represents a search-only group. Updating the search field does not change leader skills, bonuses or the client database.

| Source | Cards | Meaning |
|---|---:|---|
| master | 3,198 | Original subunit tag |
| alternate | 90 | Same member in a special or crossover series |
| transfer_identity | 15 | Transfer-student versions of Shizuku, Kanata and Emma |
| official | 162 | [R3BIRTH](https://www.lovelive-anime.jp/nijigasaki/detail.php?p=01_6564) and [Liella! units](https://www.lovelive-anime.jp/yuigaoka/live/live_detail.php?p=4thlive) |
| transfer | 366 | Other transfer students |
| support | 157 | Support or special cards without a subunit |
| other_group | 13 | A-RISE, Saint Snow and Sunny Passion |
| group_card | 2 | Whole-group cards |

The last four categories retain empty subunits. For a reviewed supplemental correction, update the affected CSV rows and the corresponding member entry together. The release includes the public card catalog only. Player inventories and live server settings stay outside this repository.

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
- `units-bundle.zip`: Deterministic ZIP archive containing `cards.csv` and `module.json`. The deployment watcher extracts these under `units/`.
