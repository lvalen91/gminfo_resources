# Changelog

**Status:** frozen per entry — this is an append-only historical record. Once a dated
entry is written it is not edited or deleted, even if later work supersedes it; a
correction gets its own new entry. (See `README.md`'s doc-control header for the
distinction between this file and that one.)

Entries are grouped by date, oldest first within each date, newest date at the bottom.

## 2026-11-22

- `7895118` **feat:** added the calibration toolkit itself — CLI (`cli.py`), library
  (`caltool/calovride.py`, `caltool/container.py`, `caltool/caldef.py`), and a local
  Flask web UI, for ingesting, editing, and repacking GM CalOvride calibration modules.
- `545f2af` **fix:** `container.parse()` raised an uncaught exception on non-gzip input
  instead of a clean `ContainerError`.
- `61c1041` **fix:** enum label resolution never worked at all — the code assumed the
  wrong `EnumID`/`EnumValueDefinition` XML schema for the CalDef reference database.
- `67578fb` **feat:** zip import (a whole `spsCacheInternal/` directory in one upload),
  the multi-module list UI, enum dropdowns in place of raw integers, and info popovers.
- `2c5ba00` **fix:** the value column was clipped by an unconstrained `<select>` width
  on wide tables.
- `9addc9e` **fix, stress-tested via parallel agents (Fable analysis, Opus fixes):**
  - `calovride.serialize()` never escaped `&`/`<`/`>` — unescaped text could produce
    invalid XML or inject a sibling `<OverrideValue>` element past the safety gate.
  - The web UI flattened structured values (array/map/record/binary) to a display
    string and exported *that* string back — silently corrupting arrays and crashing
    on maps/records/binaries. Fixed with an authoritative `value_raw` field alongside
    the display `value`; confirmed via a live round-trip of all 10 types.
  - `cli.py set`/`add` validated nothing; any string could be written into any typed
    field. Added `calovride.validate_value()`.
  - The safety gate was enforced only client-side on add, never at export time — an
    already-loaded restricted entry could be edited with no gate at all. Added
    server-side enforcement in `/api/export` and `/api/export_zip`.
  - **The gate's own premise was incorrect; corrected**: its restricted groups were
    documented as "never shipped"; direct verification found 162 real entries from
    these groups already present in stock slot 04 alone. Renamed
    `NEVER_SHIPPED_SAFETY_GROUPS` → `SAFETY_RESTRICTED_GROUPS` (old name kept as a
    deprecated alias) and corrected the warning text.
  - 154 real CalDef names collide across two different `.caldef` groups with
    different CalIDs; `caldef.lookup()` now raises on ambiguity instead of silently
    picking whichever group loaded last.
  - `container.parse_any()` now genuinely never raises; `digest_ok` added so a
    tampered-but-structurally-valid container is flagged, not silently trusted.
  - Decompression capped at 16 MiB (zip-bomb protection); `export_zip` member names
    sanitized against path traversal and basename collisions.
  - `argparse`'s prefix-abbreviation let a bare `--i` silently satisfy
    `--i-understand-the-safety-risk`; abbreviation is now disabled.
  - Flask no longer runs with `debug=True`.
- `6477e3f` **redesign:** full editor UI redesign (grouped entry rows, elastic identity
  column, Boolean segmented toggle, coupled enum number+select, structured-type expand
  panels, light/dark theming), based on two independent human-interface design reviews;
  addresses a Name-column truncation bug.
- `a3b23d3` **fix, critical regression:** the above redesign broke every module after one
  edit or one collapse/expand — `renderModuleList()` destroyed and recreated each
  module's body `<div>` on every call, while the body-builder's lazy-render guard
  assumed the DOM would persist across calls. Fixed by splitting "build once"
  (`buildModuleShell`) from "update in place" (`updateModuleShell`); re-verified against
  the exact reported repro using real `.click()`/`dispatchEvent()` interactions, not
  direct state mutation.
- `96c0a02` **fix:** the CalDef search-results section (separate from the redesigned
  entry rows above) still dumped full, unclamped descriptions with a button whose
  position drifted with description length. Fixed with the same clamp-plus-fixed-column
  pattern already used for entry rows.
- `655c4bc` **redesign:** replaced the global "look up any calibration" section (which
  only worked if some module happened to already be expanded, tracked by a hidden
  `expandedIndex` global with no visible UI connection to it) with a per-module
  "+ Add entry…" control, scoped to its own module by JS closure instead of a global
  pointer. Follows prior art: GitHub Projects' "Add item" row, Airtable/Notion's
  per-table "+ add field", Xcode's target-scoped "+ Capability".
- `aea5fb7` **fix:** a Fable-agent review of the above redesign found four regressions,
  confirmed live and fixed: a failed Add (e.g. one of the 154 ambiguous CalDef names)
  still marked the row "Added"; the add-time safety dialog showed no real warning text
  (wrong field read from the search-result shape vs. the full-entry shape); adding into
  a currently-filtered-out or collapsed group made the new entry invisible with no way
  to find it; and reloading a second file into a reused module slot left the old file's
  slot-summary text on screen. Also fixed in the same pass: the filter bar's sticky
  positioning broke when the redesign wrapped it in a new, shorter parent element.

  The same review surfaced further gaps **not yet fixed, tracked here as of this entry**:
  web export performs no value validation (the CLI's `validate_value` is not called from
  `web/app.py`); an array value with an empty element round-trips to XML this tool then
  cannot re-ingest; a container's `digest_ok: false` is surfaced in CLI output but never
  in the web UI; zip-member decompression has no size cap (only the two gzip layers do);
  malformed export payloads return HTTP 500 instead of a clean 400; and `BinaryFile`
  `Length`/`Checksum` fields are never verified or recomputed on edit. See `README.md`'s
  Maintenance section for current status of each.

## 2026-11-25 — self-contained folder and desktop UI

- CalDef database, linked guides, a sample document Flask (pure Python) and PyObjC are bundled;
  `sync_bundle.py` refreshes or checks the copies. `GMINFO_REPO_ROOT` is no longer read;
  `CALTOOL_CALDEF_DIR` overrides the bundled database.
- Added `run.py`, `tests/`, and a native AppKit desktop UI for macOS (`gui.py`).
- Moved shared UI behaviour from `web/app.py` into `caltool/service.py`. As a result the
  web UI now validates scalar/String values on export, caps zip member size, returns 400
  for the malformed export payloads covered by the tests, shows a digest-mismatch badge,
  and can add a CalDef name defined in two groups.
- `fix, two independent review passes (core library; web + desktop UI):`
  - `calovride.py`: an array value with an empty element now round-trips to XML this tool
    can re-ingest (the gap the previous entry tracked as open); `validate_value("Float", …)`
    rejects `inf`/`nan`; `Enumeration` values must now be integers (previously any string
    validated and was written into a container bound for hardware).
  - `web/app.py`: structured members (array/map/record) were never validated on export --
    only scalar/String was. A new `_check_structured` runs every structured member through
    the public `validate_value` at export time, closing the data-corruption gap the prior
    entry's own "not yet fixed" list named. Also: the 8 MiB upload cap was wrongly applied
    to export response bodies (a real container's export is ~26x larger than its on-disk
    size); invalid JSON returned werkzeug's HTML error page instead of a clean JSON error.
  - `editor.js`: ~154 CalDef names that exist in two different groups were matched by name
    only, so the second group's entry showed as already-present and could not be added, and
    "Show" jumped to the wrong row; now matched by name+group. CalDef search, the Add lookup,
    and export all had no network-error handling (a failed request could fail silently, or
    leave Add disabled forever). The structured-entry panel's "Reset to loaded value" just
    closed the panel instead of restoring it.
  - `gui.py`: `list.index()` compares dicts by value, so with two structurally-equal loaded
    modules, editing then reverting one could silently switch the sidebar selection to the
    other, and Remove Entry could delete the wrong duplicate -- now indexed by identity.
    Quit/Open could replace the module underneath an open Add sheet. A typed-but-uncommitted
    value could be lost on Quit/Open without being committed first.
  - Two regression tests added (`tests/test_toolkit.py`); full suite green before and after.

## 2026-11-28 — known effects from the calibration map

- Added `data/known_effects.json`, a bundled snapshot of `research/calibration-map`
  (`map.json` rows with a rule or value effect, rule text from `rules.py`): 155 names,
  84 rules. Generated by the new `build_known_effects.py`; `sync_bundle.py` rebuilds and
  checks it with the other bundled files.
- Added `caldef.known_effect()`, `known_effect_summary()` and `known_effect_text()`:
  read-only lookups that return the map's status, values, rules (`traced` / `observed`)
  and value effect for a name, or `None`. Names without a rule or value effect in the
  map get nothing; no effect text is written by this toolkit.
- Added `predicted_effects.json`: seven names (`GPS_DATA_SOURCE`, `GNSS_DR_SRC`,
  `FM_RDS_Clocktime_enabled`, `BACK_OFFICE_SERVER_ENABLED`,
  `Apple_CarPlay_enableWireless`, `AndroidAuto_enableWireless`,
  `Enable_Application_Apple_Carplay`) carry a note labelled `predicted, untested`, kept
  apart from the map's findings. None was run on hardware.
- `cli.py explain` gained a `known_effect` key; `search` and `group` gained
  `known_effect_status` per entry. `service.entry_view`, `caldef_detail` and
  `search_caldefs` carry the same, and the desktop inspector and the web entry row show
  it under the CalDef description. The edit, validation, safety-gate and export paths
  were not changed.
- Six tests added for the lookup and its CLI surfacing, one for the desktop inspector;
  full suite green before and after.

## 2026-11-28 — known-effect snapshot refreshed

- `data/known_effects.json` regenerated from the calibration map: still 155 names, now
  85 rules. New traced rule `time.trusted_clock_sync` (attached to `GPS_DATA_SOURCE`):
  the time-of-day service applies trusted time in both `auto_time` modes; the mode
  selects only whether the stored clock offset is kept or reset.
- `predicted_effects.json`: the `GPS_DATA_SOURCE` and `BACK_OFFICE_SERVER_ENABLED` notes
  now state what that rule implies for the two `BACK_OFFICE_SERVER_ENABLED` cases. Still
  `predicted, untested`.
- No code change; full suite green before and after.

## 2026-11-28 — known-effect snapshot refreshed (bench pass)

- `data/known_effects.json` regenerated from the calibration map: 161 names (was 155),
  90 rules (was 85). New traced rules: four audio-settings-list rows
  (`tuner.fm_settings_radio_text_row`, `tuner.fm_settings_traffic_program_row`,
  `tuner.settings_region_rows`, `tuner.settings_fade_balance_row`) and
  `trailer.backoffice_sync`. New value effects: `SECURITY_EVENT_LOGGING_SERVER_HOST_PORT`
  and `ACCOUNT_AUTHENTICATOR_SERVER_NAME` (host and port of the trailering app's
  back-office URL; no security-event logging code reads either).
- `tests/test_toolkit.py`: the pinned snapshot entry count follows (155 to 161).
  `README.md`: same count.
- No code change; full suite green after.

## 2026-11-28 — known-effect snapshot refreshed (network-destinations pass)

- `data/known_effects.json` regenerated from the calibration map: 168 names (was 161),
  91 rules (was 90). The calibration-map pass inventoried every row naming an external
  network destination and, for each live reader, checked whether redirecting the address
  to an owner-controlled host would connect or be refused by the client's TLS checks
  (the GM back-office/PAPI/trailering/registration clients pin the server cert to the GM
  root CA store with the hostname check disabled, so a bare redirect is rejected at the
  TLS handshake). New traced rule: `net.appshop_salesforce`. New value effects:
  `BACKOFFICE_SERVER_NAME`, `ACCOUNT_AUTHENTICATOR_SERVER_HOST_PORT`,
  `PERSONALIZATION_SYNCH_SERVER_NAME`, `PERSONALIZATION_SYNCH_SERVER_HOST_PORT`,
  `DEVICE_REGISTRATION_SERVER_NAME`, `DEVICE_REGISTRATION_SERVER_HOST_PORT`.
- `tests/test_toolkit.py`: the pinned snapshot entry count follows (161 to 168).
  `README.md`: same count.
- No code change; full suite green after.

## 2026-11-28 — known-effect snapshot refreshed (GNSS-source follow-up)

- `data/known_effects.json` regenerated from the calibration map: 168 names (unchanged),
  93 rules (was 91). New rules: `gnss.source_select` (observed, value 0 only: the
  navigation-sensor daemon behind both the standard Android GNSS HAL and the GM location
  service takes its fix from the VIP microcontroller with `GNSS_DR_SRC` = 0, from a u-blox
  receiver with 1) and `time.location_fix_source` (traced: `GPS_DATA_SOURCE` = 1 routes
  that same fix to the clock through `GMLocationClient`; the time-of-day service never
  uses `LocationManager`). `GNSS_DR_SRC` moves from `read, effect not traced` to
  `effect traced`.
- `predicted_effects.json`: the `GNSS_DR_SRC` and `GPS_DATA_SOURCE` notes rewritten. The
  earlier text called `GMLocationClient` a source separate from the standard Android
  location stack; the map now shows one shared source.
- `tests/test_toolkit.py`: the three assertions that used `GNSS_DR_SRC` as the example of
  a predicted row without a map rule follow its new status; the invariant is now checked
  over every bundled row. `README.md`: same.
- No code change; full suite green after.

## 2026-12-02 — applied-override .cmod form + live CalSets.db reader

- **feat:** `caltool/container.py` now handles the **applied-override `.cmod`** form in
  addition to the signed CSM container — the on-device representation stored under the
  radio's live ext4 `/mnt/vendor/calibration/applied_overrides/` partition (14-byte field
  header: slot/ModID BE u16 @4, DLS @8, part number BE u32 @10, then inner gzip; no
  signature, no digest). New `AppliedModule`, `parse_applied()`, `reseal_applied()`; both
  forms share one read/`repack()` interface and `parse_any()` auto-detects. Verified
  against all 14 live Y175 modules (slot/DLS/part match the `<part>.<DLS>.<slot>.cmod`
  filename, inner payload is plaintext CalOvride XML). `cli.py ingest`/`pack` and
  `service` accept `.cmod` templates transparently.
- **feat:** `caltool/calsetsdb.py` — read-only reader for a live on-device `CalSets.db`
  (recoverable from an eMMC `/calibration` dump), plus a `caltool calsetsdb` CLI command
  (slot summary / per-slot rows / CalID lookup). Encodes the corrected semantic that
  **`AllCalSets.OverRiden` is the owning slot/ModID (2–15), not a 0/1 flag** (0 = stock);
  verified against a live Y175 dump (982/982 overridden cals matched their owning module).
- **docs:** README §8 rewritten to document both container forms, the SHA-256 digest
  (= `SHA-256(container[858:])`, recomputable) vs. the RSA signature being the real gate,
  the plaintext-payload fact (a CSM container's high entropy is its signature header, not
  encryption), content-not-filename targeting, and the CalID↔slot disjoint-but-unenforced
  relationship.
- `tests/test_toolkit.py`: added `AppliedModuleForm` and `CalSetsDB` classes (synthetic
  fixtures); full suite green (27 tests, 1 Tk skip).

## 2026-12-03 — Y181B reader evidence

- Joined 2,574 Y175B keys to the reader audit by CalID. CLI and inspectors display reader evidence and GHS acceptance.
- Retained the Y175 map and six unverified bench predictions. Removed the redundant CarPlay test-plan note.
- Preserved evidence when adding an entry. Bundle refresh now preserves custom sets and the reader audit.
- **docs:** terminology correction — reworded CAN613/614 (VIP ASAM XCP interface) framing
  across docs and code comments/docstrings from "bypass"/"override path" language to neutral
  engineering-tool wording (an XCP RAM-write setting the header-verifier's words), per
  `CLAUDE.md`'s terminology guide. No technical facts, evidence, or test behavior changed.
