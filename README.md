# NPPS4 Static Resources

Unified, multi-module static resource repository for NPPS4, built on base client version `59.4`. It manages the `songs` and `previews` modules and is structured to support future modules such as `scouting/`, `events/`, and `units/`.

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
