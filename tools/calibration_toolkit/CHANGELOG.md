# Changelog

Dated entries, oldest first. Commit hashes reference this repository's git history.
Counts in an entry are correct as of the date of that entry. The current values are in `README.md`.

## 2026-11-22

- `7895118` feat: CLI (`cli.py`), library (`caltool/calovride.py`, `caltool/container.py`,
  `caltool/caldef.py`), local Flask web UI.
- `545f2af` fix: `container.parse()` raises `ContainerError` on non-gzip input.
- `61c1041` fix: enum label resolution uses the CalDef `EnumID`/`EnumValueDefinition` schema.
- `67578fb` feat: zip import (`spsCacheInternal/` directory), module-list UI, enum dropdowns, info popovers.
- `2c5ba00` fix: value column width on wide tables.
- `9addc9e` fix:
  - `calovride.serialize()` escapes `&`, `<`, `>`.
  - Web UI exports structured values (array/map/record/binary) from `value_raw`, not the display string.
  - `calovride.validate_value()` added; used by `cli.py set`/`add`.
  - Safety gate enforced server-side in `/api/export` and `/api/export_zip`.
  - `NEVER_SHIPPED_SAFETY_GROUPS` renamed `SAFETY_RESTRICTED_GROUPS` (old name kept as alias,
    `caltool/caldef.py:51-69`). Stock slot 04 (`85045371`) contains 162 entries from these groups.
  - `caldef.lookup()` raises on names defined in two groups with different CalIDs (154 names).
  - `container.parse_any()` does not raise. The commit adds a `digest_ok` field.
  - The decompression limit is 16 MiB (`container.py:61`). `export_zip` sanitizes member names.
  - The commit disables argparse prefix abbreviation (`allow_abbrev=False`, `cli.py:223-273`).
  - Flask runs with `debug=False` (`web/app.py:221`).
- `6477e3f` redesign: editor UI (grouped entry rows, Boolean toggle, enum number+select,
  structured-type panels, light/dark theme).
- `a3b23d3` fix: module body DOM persisted across `renderModuleList()` calls
  (`buildModuleShell` / `updateModuleShell`).
- `96c0a02` fix: CalDef search results clamp descriptions; fixed button column.
- `655c4bc` redesign: global CalDef lookup replaced by per-module "+ Add entry…" control.
- `aea5fb7` fix: failed Add no longer marks the row "Added"; add-time safety dialog shows
  warning text; added entry visible when its group is filtered/collapsed; slot summary
  cleared on module reload; filter bar sticky positioning.
  Open after this commit: web export value validation, empty array element round-trip,
  `digest_ok: false` in web UI, zip-member size cap, HTTP 400 for malformed export payloads,
  `BinaryFile` `Length`/`Checksum` verification.

## 2026-11-25

- `8107269` The bundle includes the CalDef database, linked docs, a sample document, Flask and PyObjC.
  `sync_bundle.py` refreshes and checks the copies. `CALTOOL_CALDEF_DIR` overrides the bundled
  database. The toolkit does not read `GMINFO_REPO_ROOT`.
- `8107269` The commit adds `run.py`, `tests/` and the AppKit desktop UI (`gui.py`). Shared UI behaviour moved to
  `caltool/service.py`. Web UI: scalar/String validation on export, zip member size cap,
  HTTP 400 for malformed export payloads, digest-mismatch badge, adding a name defined in two groups.
- `8107269` fix:
  - `calovride.py`: array with an empty element re-ingests; `validate_value("Float", …)`
    rejects `inf`/`nan`; `Enumeration` values must be integers.
  - `web/app.py`: `_check_structured` validates structured members on export; 8 MiB upload
    cap no longer applied to export responses; invalid JSON returns a JSON error.
  - `editor.js`: CalDef entries matched by name+group; network-error handling for search,
    Add lookup and export; structured-entry "Reset to loaded value" restores the value.
  - `gui.py`: modules indexed by identity, not `list.index()` value equality; Quit/Open
    blocked under an open Add sheet; uncommitted value committed before Quit/Open.
  - Two regression tests added (`tests/test_toolkit.py`).

## 2026-11-28

- `af1c4d4` The commit adds `data/known_effects.json` (a snapshot of `research/calibration-map`
  `map.json` + `rules.py`): 155 names, 84 rules. The generator is `build_known_effects.py`.
  `caldef.known_effect()`, `known_effect_summary()`, `known_effect_text()` added.
  `predicted_effects.json` added: 7 names labelled `predicted, untested` (`GPS_DATA_SOURCE`,
  `GNSS_DR_SRC`, `FM_RDS_Clocktime_enabled`, `BACK_OFFICE_SERVER_ENABLED`,
  `Apple_CarPlay_enableWireless`, `AndroidAuto_enableWireless`, `Enable_Application_Apple_Carplay`).
  `cli.py explain` key `known_effect`; `search`/`group` key `known_effect_status`;
  `service.entry_view`, `caldef_detail`, `search_caldefs` and both UIs show it.
  Seven tests added.
- `7242555` snapshot: 155 names, 85 rules; rule `time.trusted_clock_sync` added.
  `predicted_effects.json` notes for `GPS_DATA_SOURCE`, `BACK_OFFICE_SERVER_ENABLED` updated.
- `1238a85` snapshot: 161 names, 90 rules; rules `tuner.fm_settings_radio_text_row`,
  `tuner.fm_settings_traffic_program_row`, `tuner.settings_region_rows`,
  `tuner.settings_fade_balance_row`, `trailer.backoffice_sync`; value effects
  `SECURITY_EVENT_LOGGING_SERVER_HOST_PORT`, `ACCOUNT_AUTHENTICATOR_SERVER_NAME`.
- `59f9eff` snapshot: 168 names, 91 rules; rule `net.appshop_salesforce`; value effects
  `BACKOFFICE_SERVER_NAME`, `ACCOUNT_AUTHENTICATOR_SERVER_HOST_PORT`,
  `PERSONALIZATION_SYNCH_SERVER_NAME`, `PERSONALIZATION_SYNCH_SERVER_HOST_PORT`,
  `DEVICE_REGISTRATION_SERVER_NAME`, `DEVICE_REGISTRATION_SERVER_HOST_PORT`.
- `c4c18fb` snapshot: 168 names, 93 rules; rules `gnss.source_select` (observed),
  `time.location_fix_source` (traced). `GNSS_DR_SRC` status `effect traced`.
  `predicted_effects.json` notes for `GNSS_DR_SRC`, `GPS_DATA_SOURCE` updated.

## 2026-12-02

- `95ae41e` `caltool/container.py`: applied-override `.cmod` form (`AppliedModule`,
  `parse_applied()`, `reseal_applied()`; 14-byte header: slot BE u16 @4, DLS @8, part BE u32 @10,
  inner gzip @14). `parse_any()` detects both forms. Checked against the 14 `.cmod` files in
  Y175 bench `calibration.img` `/applied_overrides/`.
- `95ae41e` `caltool/calsetsdb.py` and `cli.py calsetsdb`: read-only `CalSets.db` reader;
  `AllCalSets.OverRiden` = owning slot (2–15), 0 = stock. Y175 bench `CalSets.db`: 982/982
  nonzero rows match their `.cmod` slot.
- `95ae41e` README §8: container forms, digest vs. RSA signature, plaintext payload, slot targeting.
- `95ae41e` tests: `AppliedModuleForm`, `CalSetsDB` classes; 27 tests, 1 Tk skip at this commit.

## 2026-12-03

- `90d984b` 2,574 Y175B keys joined to the Y181B reader audit by CalID; CLI and inspectors
  show reader evidence and GHS acceptance. `predicted_effects.json`: 6 predictions (CarPlay
  test-plan note removed). A bundle refresh does not change custom sets or the reader audit.
- `78f0fa3` docs/comments: CAN613/614 (VIP ASAM XCP) wording changed; no code behaviour change.
