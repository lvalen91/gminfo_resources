# Calibration Toolkit

> **Owner:** repo owner (solo-maintained — see repo-root `AGENTS.md` for general
> contribution conventions; no separate review process for this tool).
> **Status:** living document — describes current behavior and auto-updates with the
> code. It is not a frozen record.
> **Review cadence:** re-read and correct this file whenever `caltool/`, `cli.py`, or
> `web/` changes in a way that affects what's described below; otherwise, treat it as
> good for 6 months before a deliberate re-check.
> **History:** [`CHANGELOG.md`](CHANGELOG.md) is the frozen, append-only record of past
> reviews and fixes. This file never accumulates a growing "past fixes" list — only the
> current, true-today description of the tool lives here.

## 1. Introduction

Ingest, edit, repackage, and create GM "CalOvride" calibration modules for the A11
(gminfo37 CSM) radio platform — usable as a Python library/CLI by agents and scripts,
and, for human editing, as either a native macOS app or a local web UI.
The folder is self-contained: copy it anywhere and run it, with nothing to `pip install`.

**Key terms:**
- **CalOvride** — GM's XML schema for a set of calibration value overrides (see
  [§8 Appendices](#8-appendices) for the verified byte-level format).
- **CSM container** — the signed, gzip-wrapped container format that CalOvride XML
  ships inside on real hardware (`caltool/container.py`).
- **CalDef** — GM's reference database of ~3,000 known calibration definitions across
  ~145 groups (name, type, default, description); `caltool/caldef.py` loads the copy
  bundled in `data/caldefs/`.
- **Known effect** — what a separate research pass over decompiled firmware (the
  "calibration map", `research/calibration-map` in a `gminfo_resources` checkout) has
  traced about a calibration's behaviour on the device. A snapshot is bundled in
  `data/known_effects.json` and shown beside, never in place of, the CalDef text. See
  [§3](#3-component-descriptions) for its evidence labels.
- **Safety gate** — a deliberate friction control (not a security boundary) that
  requires explicit acknowledgment before editing an entry from a CalDef group this
  toolkit treats as elevated-caution. See [§3](#3-component-descriptions).

**Scope:** this README covers the toolkit's own behavior and how to run it. It does
**not** re-derive vehicle-specific facts — which calibration actually does what, which
slots are safe to touch, what's been proven on a real bench — that material lives in
[`CALIBRATION_SLOT_MAP.md`](docs/CALIBRATION_SLOT_MAP.md)
and
[`CALIBRATION_CUSTOMIZATION_GUIDE.md`](docs/CALIBRATION_CUSTOMIZATION_GUIDE.md).
Read both before using this tool's output on anything you intend to write to real
hardware — this toolkit produces correctly-formatted payloads, it does not tell you
what a given change actually does.

The bundled known-effect snapshot narrows that gap without closing it. For 168 of the
~3,000 calibrations a lookup also reports what the calibration map traced, with its
evidence label; for every other name it reports nothing, because nothing is known. It
is reference text on the read side only: it never validates, blocks or alters an edit,
and a traced rule in decompiled code is not a bench result.

## 2. System overview

Four surfaces share one core. Both interactive UIs go through the same backend,
`caltool/service.py`, so loading, validation, search, the safety gate and export behave
the same in each:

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
                                                          └── data/known_effects.json
```

Every surface reads and writes the same canonical JSON shape for an `Override`
(`calovride.to_jsonable`/`from_jsonable`), so a file produced by `cli.py ingest` can be
edited by hand, by an agent, or re-uploaded to the web UI interchangeably.

## 3. Component descriptions

- **`caltool/calovride.py`** — parses and serializes the CalOvride XML itself. Must
  byte-exact round-trip every genuine container on this platform (verified 28/28 against
  real LTZ/HC containers — re-verify this claim per [§7](#7-maintenance-procedures) any
  time this module changes). Twelve override types are supported: `Boolean`, `Integer`,
  `Float`, `Enumeration`, `String`, `IntegerArray`, `FloatArray`, `StringArray`,
  `EnumIntegerMap`, `EnumFloatMap`, `Record`, `BinaryFile`.
- **`caltool/container.py`** — parses and reseals the signed CSM container wrapper.
  **Deliberately not a signer**: `reseal()` recomputes only the one mutable payload
  digest and leaves the RSA header signature byte-identical to whatever template it was
  given, which means that signature is stale relative to any edit. Getting an edited
  container accepted by real hardware requires the separate CAN613/614 VIP-RAM bypass
  procedure documented in `DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md` — a live-bench
  action this tool does not and should not automate.
- **`caltool/caldef.py`** — the CalDef reference database and the safety gate.
  `SAFETY_RESTRICTED_GROUPS` lists CalDef groups this toolkit treats as elevated-caution
  (chime/alert/driver-workload/safety-volume behavior — see the customization guide
  §3). Editing or adding an entry from one of these groups raises `SafetyGateError`
  unless explicitly acknowledged (`--i-understand-the-safety-risk` on the CLI, or the
  confirmation dialog in the web UI). **Why this exists, and what it isn't**: this is a
  friction/awareness control for a single-user local tool, not a security boundary —
  anyone editing the JSON by hand can always bypass it, same as the CLI flag can always
  just be passed. Its only job is making sure nobody lands in that territory by
  accident.
  The same module serves the read-only known-effect lookup:
  `known_effect(name, group=None)` returns the bundled calibration-map record for a
  name, or `None` (the usual answer). It is separate from `CalDefEntry` and from the
  gate. A record keeps three kinds of evidence apart:
  - **`status`** — the map's own label for the row, copied verbatim: `effect traced`,
    `read, effect not traced`, `mentioned in decompiled Java, read not established`,
    `name only`, `not found outside bulk lists`. Only rows with something to show are
    bundled, so in practice `effect traced`; a row below that status appears only
    when it carries a prediction (none does at present).
  - **`rules[].level`** and **`value_effect`** — the map's findings. A rule is `traced`
    (code connects the setting to the effect) or `observed` (a saved log or owner
    record shows it); `expr` is the condition, over calibration and runtime-state
    names, under which `effect` holds. `image` and `bench` are the values the map
    recorded for firmware Y175 and the bench unit, not values from a file you loaded.
  - **`predicted`** — `predicted, untested`: reasoning from one code-reading session
    that is not in the map and has not been run on hardware, with its uncertainties
    listed. Seven names carry one (`predicted_effects.json`). A prediction never
    changes a row's `status`.
- **`build_known_effects.py`, `predicted_effects.json`** — the generator of
  `data/known_effects.json` and its hand-maintained input; see [§7](#7-maintenance-procedures).
- **`caltool/service.py`** — the shared backend of the two interactive UIs. Put
  behaviour here, not in a front end.
- **`gui.py`** — the native desktop UI (AppKit via PyObjC, macOS only). No server and no browser.
- **`run.py`** — the single entry point (`gui`, `web`, `cli`, `selftest`).
- **`vendor/`** — Flask 3.1.3 and its dependencies as pure Python, for the web UI.
- **`vendor_mac/`** — PyObjC 12.2.2 core and Cocoa (universal2, CPython 3.14 only), for
  the desktop UI. Licenses are in each `*.dist-info`.
- **`data/`, `docs/`, `tests/fixtures/`** — copies of repo material; see [§7](#7-maintenance-procedures).
- **`cli.py`** — the agent/LLM-friendly surface: every subcommand that emits data
  defaults to JSON on stdout, and every edit is a plain argument, nothing interactive.
- **`web/app.py` + `web/static/editor.js`** — the local human-editing surface. Kept
  deliberately simple (no build step, no framework) so the whole client is one readable
  file; see inline comments there for UI-specific design rationale (e.g. why the
  add-entry search is scoped per-module rather than global).

## 4. Installation / setup

Nothing to install into the folder. Copy it anywhere and run:

```sh
python3 run.py selftest
```

**Requirements**

| Mode | Needs |
|---|---|
| `cli` | Python 3.9+ (standard library only) |
| `web` | Python 3.10+; Flask comes from `vendor/` |
| `gui` | macOS and Python 3.14, which the bundled PyObjC is built for |

`gui` with another Python version works only if that Python has its own PyObjC. The
selftest skips, and names, whatever the current interpreter cannot run.

CalDef lookups read `data/caldefs/`. To use a different database, set
`CALTOOL_CALDEF_DIR` to its `caldefs` directory. `GMINFO_REPO_ROOT` is no longer read.

## 5. Usage instructions

### CLI

```sh
# Parse a signed container, an unwrapped container, or a bare .calovride file to JSON
python3 run.py cli ingest /path/to/spsCacheInternal/85102312 > slot0c.json

# Look up anything in the ~145 CalDef groups, including elevated-caution ones
python3 run.py cli explain SXM_Enabled
python3 run.py cli search carplay
python3 run.py cli groups
python3 run.py cli group GIS513_DeviceProjection

# explain adds a "known_effect" object (null when nothing is traced) after the CalDef
# fields; search and group add a one-line "known_effect_status" per entry
python3 run.py cli explain Apple_CarPlay_enableWireless

# Edit an existing entry, or add one that isn't present in the loaded file yet
python3 run.py cli set slot0c.json SXM_Enabled false
python3 run.py cli add slot0c.json Enable_Application_Apple_Carplay false

# Entries from an elevated-caution chime/safety group need an explicit flag -- see §3
python3 run.py cli add slot0c.json BEEP_2000_CHIME_GAIN 5 --i-understand-the-safety-risk

# Serialize back out -- plain XML, or a full container reusing a genuine file's header
python3 run.py cli pack slot0c.json -o custom.calovride --xml-only
python3 run.py cli pack slot0c.json -o custom_container --template /path/to/spsCacheInternal/85102312
```

`IntegerArray`/`FloatArray`/`StringArray`/`EnumIntegerMap`/`EnumFloatMap`/`Record`/
`BinaryFile` values can be ingested and re-packed as-is, but adding or restructuring one
of these types isn't exposed as a CLI flag — edit the ingested JSON directly (the shapes
match `caltool/calovride.py`'s dataclasses) and `pack` it.

### Desktop UI (macOS)

```sh
python3.14 run.py gui                       # then File > Open
python3.14 run.py gui 85102312 set.zip      # or pass files to open
```

A native AppKit window built to Apple's Human Interface Guidelines (sidebars, toolbars,
split views, lists and tables, alerts, the menu bar, toggles), so it follows the system's
light or dark appearance:

- **Sidebar:** loaded modules by slot, with part number and edit count.
- **Table:** entries grouped by CalDef group, enumeration values shown by label. Filter
  with the toolbar search, the All / Edited / Caution control and the type pop-up.
- **Inspector:** a switch for booleans, a pop-up for enumerations (with Custom Value…),
  a field for other scalars. Changes apply immediately and are validated; errors appear
  beside the control. Revert restores the loaded value. Structured types are read-only.
  Below the CalDef description, the known effect (if any) is shown as labelled text.
- **Add Entry** (toolbar or ⇧⌘N) is a sheet that searches the whole CalDef reference.
- **Export** (toolbar or File menu): container (⌘E), XML (⇧⌘E) or all as zip (⌥⌘E).

Elevated-caution entries ask for confirmation when added, and again at export if added or
changed; neither alert has a default button. Digest mismatches and skipped files are
shown above the table. The app refuses to save over a file you loaded in the same
session. The Dock shows the generic Python icon because this is not a packaged `.app`.

### Web UI

```sh
python3 run.py web                       # --port N to change it
# open http://127.0.0.1:5057/
```

- **`/`** — upload a file, edit scalar/String values inline (array/map/record/binary
  values show read-only with a type-appropriate note). Each loaded module has its own
  filter (for what's already loaded) and its own "+ Add entry…" control (to pull a new
  one in from the whole CalDef reference, scoped to that module — never a page-level
  search with a hidden target). Download the result as plain XML or a full container
  (borrowing the uploaded file's header; digest recomputed, signature stays stale,
  exactly like the CLI). An entry with a known effect shows it as a second, bordered
  block under the CalDef description ("more" expands it).
- **`/help`** — the 14-slot table, the elevated-caution safety-group list, the
  proven-trial summary, and the verified type schema, condensed from
  `CALIBRATION_SLOT_MAP.md` and `CALIBRATION_CUSTOMIZATION_GUIDE.md`. Read those two
  docs directly for full detail and citations — this page is a quick reference, not a
  replacement.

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

| Problem | Likely cause | Recommended steps |
|---|---|---|
| `no .caldef files found in …` | `data/caldefs/` is missing, or `CALTOOL_CALDEF_DIR` points elsewhere | Unset the variable, or refresh the bundle with `sync_bundle.py` |
| `the desktop UI needs Python 3.14` | The bundled PyObjC does not match this interpreter | Use `python3.14`, or see [§4](#4-installation--setup) |
| `'<name>' is ambiguous -- defined under 2 different groups` | One of 154 real CalDef names that collide across two `.caldef` groups with different CalIDs | Use `caldef.lookup_in_group(name, group)`, or the literal CalID, to disambiguate; `cli.py set` on an already-ingested entry resolves this automatically via the entry's own CalID |
| `SafetyGateError` on `add`/`set`, or a confirm dialog in the web UI that won't go away | The entry belongs to an elevated-caution CalDef group ([§3](#3-component-descriptions)) | Read `CALIBRATION_CUSTOMIZATION_GUIDE.md` §3, then pass `--i-understand-the-safety-risk` on the CLI or confirm the dialog in the web UI — this is a deliberate speed bump, not a bug |
| Web UI's "+ Add entry" shows a result as "not supported here" | The CalDef entry is an array/map/record/binary type, not yet addable from the web UI | Add it via `cli.py add` isn't available for these types either — ingest to JSON, hand-edit the entry matching `caltool/calovride.py`'s dataclass shape, then `pack` |
| An exported module with an empty array element can't be re-ingested | Known round-trip gap: the parser rejects an empty `<ArrayValue/>` the serializer is willing to write (tracked in [§7](#7-maintenance-procedures)) | Avoid leaving an array cell empty before exporting; fill it with an explicit value first |

## 7. Maintenance procedures

**Re-verifying the core format claim:** the 28/28 byte-exact round-trip of
`caltool/calovride.py` against real containers should be re-run any time that module
changes. The reference containers and the re-verification method are described in
`CALIBRATION_CUSTOMIZATION_GUIDE.md` §5.

**Bundled copies:** `data/`, `docs/` and `tests/fixtures/` are generated copies. Edit
the originals in a `gminfo_resources` checkout, then refresh (or check for drift):

```sh
python3 sync_bundle.py /path/to/gminfo_resources
python3 sync_bundle.py /path/to/gminfo_resources --check
```

Links in the copied guides that point outside the bundle become plain repo paths.
`slotinfo.py` and the web help page remain hand-condensed from the slot map.

**Known-effect snapshot:** `data/known_effects.json` is generated, not copied, from
`research/calibration-map/map.json` and `rules.py` plus this folder's
`predicted_effects.json`. `sync_bundle.py` above rebuilds and checks it with the rest;
to do only this file:

```sh
python3 build_known_effects.py /path/to/gminfo_resources
python3 build_known_effects.py /path/to/gminfo_resources --check
```

Regenerate after the map changes (the snapshot records the SHA-256 of both inputs) or
after editing `predicted_effects.json`. The generator copies statuses, rule text and
levels verbatim, bundles a row only if the map attaches a rule or value effect to it or
a prediction names it, and stops if `map.json` and `rules.py` disagree. Findings belong
in the calibration map; `predicted_effects.json` is only for reasoning not yet checked
there or on a bench, and an item should leave it once the map covers it. Update the
entry count in `tests/test_toolkit.py` and in §1 when the snapshot grows.

**Tests:** `python3 run.py selftest` runs offline. It uses an unsigned synthetic
container built around the bundled sample document, so it does not replace the
real-container round-trip above.

**Known gaps, tracked but not yet fixed** (found by a 2026-11-22 code review — see
`CHANGELOG.md`'s last entry for the full context of each):
- An array value containing an empty element round-trips to XML this tool can't
  re-ingest (`calovride.py`'s array parsing uses `.text`, which is `None` for an empty
  element, where scalar parsing already correctly uses `.findtext`).
- `BinaryFile` `Length`/`Checksum` fields are never verified on ingest or recomputed on
  edit (`calovride.verify_checksum()` exists but has no caller).

**Known, deliberately deferred limitations** (accepted trade-offs, not bugs — do not
"fix" these without discussion): a from-scratch `pack --template` repack of an
unmodified container is not byte-identical to the genuine original (Python's gzip
writes different XFL/OS header bytes than GM's own tool; the digest is still always
correctly recomputed over whatever bytes are actually present, so this doesn't affect
correctness); the local CalDef database's declared version for a given calibration
often differs from the version an actual shipped override uses (no way to know which
version a brand-new, never-shipped entry "should" claim); true concurrent (not just
rapid-sequential) CLI writes to the same JSON file can lose an update, same as any
unlocked file write; and the narrow-width (under ~450px) web layout can still scroll
horizontally at the page level in extreme cases.

## 8. Appendices

**CalOvride XML format**, verified byte-for-byte against every genuine LTZ and HC
container on this platform (28/28, independently re-verified — see the customization
guide §5): CRLF line endings, 2-space indent per nesting depth, no trailing newline, a
self-closing root when empty, and the twelve override value types listed in
[§3](#3-component-descriptions). CalIDs are EMF ids of the form `_` + 22 base64 chars.

**Two container forms** wrap that XML (`caltool/container.py` parses and repacks both;
`container.parse_any()` auto-detects, and the inner payload is **plaintext** gzipped XML
in both — a CSM container's high-entropy bytes are its signature header, not an encrypted
payload):

- **CSM SPS/DPS container** — the signed delivery form. 872-byte header: `CSM\x00` magic
  at offset 6, slot/ModID at byte 3, SHA‑256 payload digest at `0x1e` (= `SHA‑256(container[858:])`,
  recomputable), RSA header signature at `[600:856]` and CA signer record at `[62:344]`,
  DLS at `0x362`, part number (BE u32) at `0x364`; inner gzip → CalOvride XML at `0x368`.
  The RSA signature is the real acceptance gate and is **not** recomputed here (see the
  module docstring and the CAN613/614 note below).
- **Applied-override `.cmod`** — the on-device storage form under the radio's live ext4
  `/mnt/vendor/calibration/applied_overrides/` partition. A 14-byte field header with no
  signature and no digest: `[0:4]` reserved, `[4:6]` slot/ModID (BE u16, 0x02–0x0F),
  `[6:8]` reserved, `[8:10]` DLS (`AA`/`AB`), `[10:14]` part number (BE u32); inner gzip →
  CalOvride XML at offset 14. On-disk filename `<part>.<DLS>.<slot>.cmod` echoes those
  fields. Verified across all 14 live Y175 modules.

**Live `CalSets.db`** (`caltool/calsetsdb.py`, read-only) — the applied, at-rest SQLite
database at `/mnt/vendor/calibration/database/CalSets.db`, recoverable from an eMMC
`/calibration` partition dump. Plaintext; one row per calibration in `AllCalSets`, keyed
by the unique CalID (`_id`, PRIMARY KEY). **`OverRiden` is not a 0/1 flag — it stores the
owning slot/ModID (2–15); 0 = stock.** Verified against a live Y175 dump: 982/982
overridden cals matched their owning module, and the slots partition the CalID space with
no overlap (a convention, not a schema-enforced constraint — `AllCalSets` has no ModID
column and the apply path matches only on `_id`, so nothing prevents a module from writing
another slot's CalID).

**Targeting:** a module is routed by the **slot field in its header/content**, never by its
filename; the filename is a bookkeeping label. Values are addressed by CalID.

**Signature / hardware acceptance** is out of scope, as always: the SHA‑256 digest is a
plain integrity field, but the RSA signature over the CSM header is the gate, and getting a
resealed-but-unsigned module accepted on real hardware requires the separate CAN613/614
VIP‑RAM bypass documented in
[`DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md`](docs/DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md).

**Reference material:**
- [`CALIBRATION_SLOT_MAP.md`](docs/CALIBRATION_SLOT_MAP.md)
  — the full per-slot content catalog this toolkit's `/help` page condenses.
- [`CALIBRATION_CUSTOMIZATION_GUIDE.md`](docs/CALIBRATION_CUSTOMIZATION_GUIDE.md)
  — the safe-to-try/avoid risk triage; read before writing anything to real hardware.
- `research/calibration-map/README.md` (not bundled) — the method, per-group counts and
  limits behind the known-effect snapshot.
- [`CHANGELOG.md`](CHANGELOG.md) — the frozen, dated history of reviews and fixes to
  this toolkit itself.
