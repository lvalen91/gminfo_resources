# Calibration Toolkit

## 1. Introduction

This Python tool parses, edits and repackages GM CalOvride modules for the A11 (gminfo37 CSM)
radio. The tool has three surfaces: CLI, macOS AppKit UI and local web UI. The runtime dependencies are in
`vendor/` and `vendor_mac/`. Dated changes: [changelog](CHANGELOG.md).

**Terms:**
- **CalOvride** — GM XML schema for a set of calibration value overrides (format: [§8](#8-appendices)).
- **CSM container** — signed, gzip-wrapped container that carries CalOvride XML (`caltool/container.py`).
- **CalDef** — GM calibration-definition database bundled in `data/caldefs/`
  (source `data/CALDEF_SOURCE.txt`: `GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023`):
  3,224 `<CalID>` elements in 146 `.caldef` files (one group per file), plus 69 `.enumdef`
  files (`grep -c '<CalID'`, `ls`); loaded by `caltool/caldef.py`.
- **Reader evidence** — per-CalID reader, effect and evidence level for Y175B calibrations on
  Y181B AAOS (`data/reader_evidence.json.gz`; `source`: aaos `Y181B W231E-Y181.3.2-SIHM22B-499.3`,
  database `Y175B`, hostos `85098662`, workbook SHA-256 `23f51e6ef3dc61bb3e86cd9a774f1ca9b8da3371fea2cce54b9c76d612fc2bf2`).
- **Known effect** — Y175 map rule, observed result, or labelled prediction (`data/known_effects.json`).
- **Safety gate** — acknowledgment that the user must give before the user edits an entry in a group listed in
  `caldef.SAFETY_RESTRICTED_GROUPS` (`caltool/caldef.py:51-66`). The gate is not a security boundary. The tool does not check JSON
  that the user edits by hand.

### Reader coverage

Source: `data/reader_evidence.json.gz` `counts` (2,574 entries).

| Y175B keys on Y181B AAOS | Count |
|---|---:|
| Traced read | 979 |
| Code reference | 138 |
| Component table or import | 33 |
| Key reference only | 18 |
| No downstream reader identified | 1,406 |
| **Total** | **2,574** |

| Item | Count | Evidence (`reader_evidence.json.gz`) |
|---|---:|---|
| Trace ends at VIP/PAL response | 202 | `boundary == "VIP/PAL response only"` |
| Accepted by GHS calibration service (`85098662 SOC_HOSTOS`, "Validated update receiver") | 230 | `peers[].kind` |
| Unresolved keys with a GHS receiver slot | 0 | `level == "No downstream reader resolved"` ∩ GHS peers |
| Host release of both Y175B host slots | 85098662 | `source.hostos` |

The requester behaviour for the 202 VIP/PAL keys is unknown. The trim applicability of unresolved keys is unknown.

## 2. System overview

The desktop UI and the web UI both call `caltool/service.py` (`gui.py:24`, `web/app.py:24`). The CLI
calls `caltool` modules directly (`cli.py:22`).

```
  ┌────────────┐  ┌──────────────────┐        ┌──────────┐  ┌─────────────┐
  │ Desktop UI │  │      Web UI      │        │   CLI    │  │ Your script │
  │  (gui.py)  │  │ (web/app.py +    │        │ (cli.py) │  │             │
  │            │  │    editor.js)    │        │          │  │             │
  └─────┬──────┘  └────────┬─────────┘        └────┬─────┘  └──────┬──────┘
        └────────┬─────────┘                       │               │
                 ▼                                 │               │
        caltool/service.py                         │               │
                 └───────────────┬─────────────────┴───────────────┘
                                 ▼
        calovride.py (XML)   container.py (CSM wrapper)   caldef.py (lookups, gate)
                                                          ├── data/caldefs/
                                                          ├── data/known_effects.json
                                                          └── data/reader_evidence.json.gz
```

JSON form of an `Override`: `calovride.to_jsonable` / `from_jsonable` (`caltool/calovride.py:349,361`).
The commands `set`, `add` and `pack`, and the web UI, accept the output of `cli.py ingest`.

## 3. Component descriptions

| Component | Function | Evidence |
|---|---|---|
| `caltool/calovride.py` | Parse/serialize CalOvride XML. Byte-exact round-trip of 28/28 genuine CSM containers (LTZ 14, HC 14; `85577468` is not a CSM container). Twelve override types: `Boolean`, `Integer`, `Float`, `Enumeration`, `String`, `IntegerArray`, `FloatArray`, `StringArray`, `EnumIntegerMap`, `EnumFloatMap`, `Record`, `BinaryFile` | `roundtrip_ok()` (`calovride.py:332`) over `GM_research/diagnostics/gm_dps/misc/Aug24_session/spsCacheInternal/{24_LTZ_A11,26_HC_A11}`: 28 match, 0 mismatch; `ALL_VALUE_TYPES` (`calovride.py:41-46`) |
| `caltool/container.py` | Parse and reseal CSM container. `reseal()` recomputes only the SHA-256 digest at `0x1e`; RSA header signature is copied unchanged (stale after any edit). Not a signer | `container.py:211-222` |
| `caltool/caldef.py` | CalDef lookups and safety gate. Gated edit/add raises `SafetyGateError` unless `--i-understand-the-safety-risk` (CLI) or the UI confirmation is given. `NEVER_SHIPPED_SAFETY_GROUPS` is an alias of `SAFETY_RESTRICTED_GROUPS` | `caldef.py:30,51-69`; `cli.py:250,259` |
| `known_effect` | Y175 map rules with traced/observed level; six entries labelled `predicted, untested` | `predicted_effects.json` (6 predictions) |
| `caltool/readers.py` | Join to reader evidence by exact CalID. `--sites` adds component, method, artifact, offset, field ranges, enum codes. Null result: CalID not in the audit | `readers.py`; `cli.py:231-232` |
| `build_known_effects.py`, `predicted_effects.json` | Generator of `data/known_effects.json` and its hand-maintained input ([§7](#7-maintenance-procedures)) | `build_known_effects.py:7-8,31` |
| `caltool/service.py` | Shared backend of the two interactive UIs | `gui.py:24`, `web/app.py:24` |
| `gui.py` | AppKit UI via PyObjC, macOS only | `run.py` gui branch |
| `run.py` | Entry point: `gui`, `web`, `cli`, `selftest` | `run.py:27-53` |
| `vendor/` | Flask 3.1.3, Werkzeug 3.1.9, Jinja2 3.1.6, MarkupSafe 3.0.4, ItsDangerous 2.2.0, Click 8.5.1, Blinker 1.9.0 | `vendor/*.dist-info` |
| `vendor_mac/` | PyObjC core + Cocoa 12.2.2, wheel tag `cp314-cp314-macosx_10_15_universal2` | `vendor_mac/pyobjc_core-12.2.2.dist-info/WHEEL` |
| `data/caldefs/`, `docs/`, `tests/fixtures/` | Copies of repo material ([§7](#7-maintenance-procedures)) | `sync_bundle.py:51-66` |
| `cli.py` | JSON on stdout for data-emitting subcommands; all edits are arguments | `cli.py:223-276` |
| `web/app.py` + `web/static/editor.js` | Local web editor; "Add entry" is per module (no global target) | `editor.js:4-5,278` |

## 4. Installation / setup

The toolkit has no install step. Run it from the folder:

```sh
python3 run.py selftest
```

| Mode | Needs | Evidence |
|---|---|---|
| `cli` | Python 3.9+ (standard library only) | `run.py cli explain`/`groups` run under `/usr/bin/python3` 3.9.6 |
| `web` | Python 3.10+; Flask from `vendor/` | `run.py:39-40` |
| `gui` | macOS and CPython 3.14 (bundled PyObjC), or a Python with its own PyObjC | `run.py:29-35`; wheel tag above |

The selftest skips the tests that the current interpreter cannot run (e.g. `tests/test_toolkit.py:300`).

CalDef directory: `data/caldefs/`, overridden by `CALTOOL_CALDEF_DIR` (`caldef.py:106`).
`GMINFO_REPO_ROOT` is not read by any toolkit module (grep).

## 5. Usage instructions

### CLI

```sh
# Parse a signed container, an unwrapped container, an applied .cmod or a bare .calovride file to JSON
python3 run.py cli ingest /path/to/spsCacheInternal/85102312 > slot0c.json

# CalDef lookups
python3 run.py cli explain SXM_Enabled
python3 run.py cli search carplay
python3 run.py cli groups
python3 run.py cli group GIS513_DeviceProjection

# Reader evidence summary
python3 run.py cli explain SCREEN_RESOLUTION --brief

# Read sites and field limits; --group selects a group for an ambiguous name
python3 run.py cli explain ValetMaskMenu --sites
python3 run.py cli explain VehicleTransmissionType --group GIS658_InfotainmentProgMaster_GlobalA

# Edit an existing entry, or add one absent from the file (scalar types only)
python3 run.py cli set slot0c.json SXM_Enabled false
python3 run.py cli add slot0c.json Enable_Application_Apple_Carplay false

# Entry from a SAFETY_RESTRICTED_GROUPS group
python3 run.py cli add slot0c.json BEEP_2000_CHIME_GAIN 5 --i-understand-the-safety-risk

# Serialize: plain XML, or a container reusing a genuine file's header
python3 run.py cli pack slot0c.json -o custom.calovride --xml-only
python3 run.py cli pack slot0c.json -o custom_container --template /path/to/spsCacheInternal/85102312

# Read a CalSets.db (OverRiden = owning slot)
python3 run.py cli calsetsdb /path/to/CalSets.db                  # totals: stock vs. per-slot overrides
python3 run.py cli calsetsdb /path/to/CalSets.db --slot 12        # one slot's overridden rows (2-15, decimal)
python3 run.py cli calsetsdb /path/to/CalSets.db --calid <CalID>  # one row, with reader evidence
```

Subcommands and flags: `cli.py:223-276`. The tool ingests and re-packs `IntegerArray`, `FloatArray`, `StringArray`,
`EnumIntegerMap`, `EnumFloatMap`, `Record` and `BinaryFile` values unchanged. To add or restructure them, edit the ingested JSON (shapes:
`caltool/calovride.py` dataclasses) and run `pack`.

### Desktop UI (macOS)

```sh
python3.14 run.py gui                       # then File > Open
python3.14 run.py gui 85102312 set.zip      # or pass files to open
```

| Element | Behaviour | Evidence |
|---|---|---|
| Table scope control | All / Edited / Caution | `gui.py:470` |
| Enumeration pop-up | includes "Custom Value…" | `gui.py:29,882` |
| Revert button | restores loaded value; "Remove Entry" for added entries | `gui.py:557,859` |
| Add Entry | ⇧⌘N | `gui.py:1224` |
| Export | container ⌘E, XML ⇧⌘E, all as zip ⌥⌘E | `gui.py:1226-1228` |
| Decision alerts | verb button plus Cancel, no default button | `gui.py:397` |
| Save target | the tool never overwrites files loaded in the session | `gui.py:362` |

### Web UI

```sh
python3 run.py web                       # --port N to change it
# open http://127.0.0.1:5057/
```

Routes (`web/app.py:118-195`): `/` (upload, edit, download as XML or container),
`/help` (condensed slot table, safety-group list, type schema; `web/templates/help.html`),
`/api/ingest`, `/api/ingest_zip`, `/api/caldef/search`, `/api/caldef/entry`,
`/api/caldef/groups`, `/api/export`, `/api/export_zip`. Container download reuses the
uploaded header. The tool recomputes the digest and does not change the signature (`container.reseal`).
Non-scalar types in the add-entry search show "not supported here" (`editor.js:883`).
Full detail: [`CALIBRATION_SLOT_MAP.md`](docs/CALIBRATION_SLOT_MAP.md),
[`CALIBRATION_CUSTOMIZATION_GUIDE.md`](docs/CALIBRATION_CUSTOMIZATION_GUIDE.md).

### Library

```python
from caltool import calovride, container, caldef

raw = open("spsCacheInternal/85102312", "rb").read()
c = container.parse(raw)
entries = calovride.parse(c.inner_xml)

sxm = next(e for e in entries if e.cal_id == caldef.lookup("SXM_Enabled").cal_id)
sxm.value = "false"

new_xml = calovride.serialize(entries)
unwrapped = container.reseal(c.header, new_xml)   # digest recomputed, signature stale
outer = container.pack_outer(unwrapped)
open("custom_container", "wb").write(outer)
```

## 6. Troubleshooting guide

| Message | Cause | Action |
|---|---|---|
| `no .caldef files found in …` | `data/caldefs/` missing or `CALTOOL_CALDEF_DIR` points elsewhere (`caldef.py:126`) | Unset the variable, or refresh the bundle with `sync_bundle.py` |
| `the desktop UI needs Python 3.14` | Bundled PyObjC does not match the interpreter (`run.py:34`) | Use `python3.14` ([§4](#4-installation--setup)) |
| `'<name>' is ambiguous -- defined under 2 different groups` | 154 CalDef names occur in two groups with different CalIDs (3,224 entries, 3,070 distinct names) (`caldef.py:230`) | `caldef.lookup_in_group(name, group)`, `--group`, or the literal CalID; `set` on an ingested entry uses the entry's CalID |
| `SafetyGateError` on `add`/`set`, or web confirmation dialog | Entry is in a `SAFETY_RESTRICTED_GROUPS` group | Pass `--i-understand-the-safety-risk` or confirm the dialog |
| Web "+ Add entry" result shows "not supported here" | Array/map/record/binary type | Ingest to JSON, edit the entry per `calovride.py` dataclass shape, `pack` |

## 7. Maintenance procedures

**Round-trip check:** `calovride.roundtrip_ok()` per container over
`GM_research/diagnostics/gm_dps/misc/Aug24_session/spsCacheInternal/{24_LTZ_A11,26_HC_A11}`
(28 CSM containers). The corpus and a driver script are not in this repo.

**Bundled copies** (`sync_bundle.py`): CalDefs, `data/CALDEF_SOURCE.txt`,
`data/known_effects.json`, the seven `docs/*.md`, `tests/fixtures/ltz_trim_sample.calovride`.
The sync does not copy custom sets and the reader audit. Edit the originals in a `gminfo_resources`
checkout, then run:

```sh
python3 sync_bundle.py /path/to/gminfo_resources
python3 sync_bundle.py /path/to/gminfo_resources --check
```

The sync rewrites links in copied docs that leave the bundle to `label (not bundled: \`research/eeprom-calibration/…\`)` (`sync_bundle.py:35-48`).
The sync does not copy `caltool/slotinfo.py` and `web/templates/help.html`.

**Known-effect snapshot:** `build_known_effects.py` generates `data/known_effects.json` from
`research/calibration-map/map.json`, `research/calibration-map/rules.py` and
`predicted_effects.json` (`build_known_effects.py:7-8`). `sync_bundle.py` rebuilds it. To rebuild it alone, run:

```sh
python3 build_known_effects.py /path/to/gminfo_resources
python3 build_known_effects.py /path/to/gminfo_resources --check
```

**Reader audit refresh** (the import needs `openpyxl`; `import_reader_evidence.py:15`):

```sh
python3 import_reader_evidence.py /path/to/Y181B_calibration_consumers.xlsx
python3 import_reader_evidence.py /path/to/Y181B_calibration_consumers.xlsx --check
```

Reference values in the audit: `y175b_bench` and `factory` (`reader_evidence.json.gz`
`reference_values`). Recorded bench trial: `SCREEN_RESOLUTION` 4 → 2 caused display tearing
on the bench panel. The user rolled it back (user-observed; `caltool/readers.py:17`).

**Tests:** `python3 run.py selftest` runs offline on an unsigned synthetic container built
from the bundled sample. It does not cover the real-container round-trip.

**Open defects:**
- The tool does not verify `BinaryFile` `Length`/`Checksum` on ingest and does not recompute them on edit;
  `calovride.verify_checksum()` (`calovride.py:138`) has no caller.

**Known limitations:**
- `pack --template` of an unmodified container is not byte-identical to the original: gzip
  header bytes 8-9 differ (genuine `85102312` outer `00 00`, inner `04 00`; Python
  `gzip.compress(mtime=0)` `00 ff`). The tool computes the digest over the bytes written.
- CalDef declared versions can differ from the version in a shipped override.
- The tool does not lock the JSON file when concurrent CLI writes use the same file.

## 8. Appendices

**CalOvride XML format** (`calovride.py:1-27,250-277`; round-trip 28/28, [§3](#3-component-descriptions)):
CRLF line endings, 2-space indent per depth, no trailing newline, self-closing root when
empty, twelve value types ([§3](#3-component-descriptions)). CalIDs are EMF ids: `_` + 22 base64 characters.

**Container forms** (`caltool/container.py`; `container.parse_any()` auto-detects). Inner payload is plaintext gzipped XML in both:

- **CSM SPS/DPS container** — header 872 bytes (`HEADER_LEN = 0x368`, `container.py:46`):

| Offset | Field |
|---|---|
| 3 | slot/ModID |
| 6 | `CSM\x00` magic |
| `0x1e` (32 B) | SHA-256 of `container[858:]` (`DIGEST_SPAN`, `container.py:47-48`) |
| `[62:344]` | CA signer record |
| `[600:856]` | RSA header signature (not recomputed by this tool) |
| `0x362` | DLS |
| `0x364` | part number, BE u32 |
| `0x368` | inner gzip → CalOvride XML |

- **Applied-override `.cmod`** — files in `applied_overrides/` of the `calibration` partition
  (mounted at `/mnt/vendor/calibration`, Y181B `vendor/etc/fstab:22`). 14-byte header, no
  signature, no digest (`container.py:52-55`):

| Offset | Field |
|---|---|
| `[0:4]` | zero |
| `[4:6]` | slot/ModID, BE u16, 0x02–0x0F |
| `[6:8]` | zero |
| `[8:10]` | DLS (`AA`/`AB`) |
| `[10:14]` | part number, BE u32 |
| 14 | inner gzip → CalOvride XML |

  Filename `<part>.<DLS>.<slot>.cmod` matches the header fields for all 14 files in
  `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emmc_dump/Y175_bench/EMMC/Y175B_partitions/calibration.img`
  `/applied_overrides/` (slots 02–15; parsed with `container.parse_applied`).

**`CalSets.db`** (`caltool/calsetsdb.py`, read-only) — SQLite at `database/CalSets.db` in the
same `calibration.img`. Table `AllCalSets`, `_id TEXT PRIMARY KEY`, 2,574 rows. `OverRiden`
holds the owning slot/ModID (2–15); 0 = stock (1,592 rows). 982 rows are nonzero; 982/982 match
the slot of the `.cmod` containing that CalID; no CalID occurs in two `.cmod` files.
`AllCalSets` has no ModID column and `calsetsdb.py` binds only `_id`. The schema does not enforce the slot partition.

**Hardware acceptance:** this tool does not produce the RSA signature over the CSM header.
For acceptance of a resealed module, see
[CANable calibration bench trials](docs/CANABLE_CALIBRATION_BENCH_TRIALS.md).

**Reference material:**
- [`CALIBRATION_SLOT_MAP.md`](docs/CALIBRATION_SLOT_MAP.md)
- [`CALIBRATION_CUSTOMIZATION_GUIDE.md`](docs/CALIBRATION_CUSTOMIZATION_GUIDE.md)
- `research/calibration-map/README.md` (not bundled)
- [`CHANGELOG.md`](CHANGELOG.md)

## Unverified

- "Module is routed by the slot field, never by its filename" (runtime routing in calserviced) — needs: calserviced disassembly of the apply path or a log of a renamed `.cmod` applied to its header slot.
- Narrow-width (<450 px) web layout scrolls horizontally at page level — needs: browser capture at that width.
