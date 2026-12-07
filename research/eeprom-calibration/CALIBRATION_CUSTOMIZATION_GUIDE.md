# Calibration Customization Notes — A11 (gminfo37 CSM)

Slot contents: [`CALIBRATION_SLOT_MAP.md`](CALIBRATION_SLOT_MAP.md). Write mechanism and trial log:
[`DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md`](DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md). Container
format and signature mechanics: [`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md).
Checksum/edit byte mechanics: [`CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md`](CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md).

## 1. Bench trial results

User-observed, CAN613/614 VIP-RAM write (ASAM XCP), 2026-11-16/17; full log in the workflow doc.

| Change | Slot | Result | Notes |
|---|---|---|---|
| SXM disable | 0C (edited value on existing CalID) | accepted; UI effect observed; survived one cold power cycle | not a pre-built stock override |
| CarPlay / Android Auto disable | 0C (CalIDs added, absent from stock container) | accepted; UI effect observed | no cold-cycle test |
| GMBrand 3→0 | 04 | accepted; live readback; theme change observed | no cold-cycle test |
| Screen resolution 4→2 | 08 | accepted; display tearing observed; rolled back | — |
| Google app visibility (Assistant/Maps/PlayStore) false | 04 | accepted; no observed change to icons/processes | — |
| Recorder enable, porch-view enable | 04 | accepted | porch-view gated on `SCREEN_RESOLUTION` = 1920×1080 or 1280×768; unit stock value 2400×960 |

Transfer acceptance (`76`/`76`/`77` + PEC `0000`) is distinct from functional effect (tearing and
no-op cases above).

## 2. Safety/chime CalDef groups shipped in stock slot 04

Direct container verification (toolkit container analysis; see SLOT_MAP): 162 entries from these
groups present in stock slot 04 (ADASIS 1, GIS604 1, GIS631 `StdTheme0` 159, GIS631 `GenericCal` 1).
Platform CalDef corpus (`tools/calibration_toolkit/data/caldefs/`): 146 `.caldef` group files, 69
`.enumdef`, 3224 `<CalID>` elements; the Y181B `CalSets.db` references 132 distinct `CalDefFileName`.

| Group | Domain |
|---|---|
| `GIS604_SafetyRelatedVolumeGroupOverrides` | safety-chime volume |
| `GIS631_ConfigChimeProd_CadTheme1_GlobalB`, `..._StdTheme0_GlobalB`, `GIS631_ConfigStdChimeProd_GenericCal_GlobalB`, `GIS631_StandardChimeProd_db_GlobalB` | chime/alert sound config |
| `GlobalChimeGainCals`, `MuteUnmuteRampTimes`, `VolumeGroupRampTimes` | chime/alert audio ducking |
| `DrivingRestrictions`, `GIS509_DriverWorkloadRestrictions` | driving-interaction gating |
| `SFS22_SecurityEventLoggingFRD` | security event logging |
| `ADASIS` | ADAS data interface |

All logged trials in §1 edited a CalID already present in a shipped override package. Behavior of
modified values in these groups is untested on this unit.

## 3. CalOvride XML compiler format

Hand-built `CalOvride` XML (CalID + type + value) serialized and diffed against GM-compiled output;
re-derived independently as a check. Format rules:

- CRLF line endings; `2 × nesting-depth` spaces of indent per level; no trailing newline after the
  final closing tag; empty root serializes self-closing (`<calovride:CalOvrideFile .../>`).
- Twelve override types (`calovride.py:41-46` `ALL_VALUE_TYPES`): `Boolean`, `Integer`, `Float`,
  `Enumeration`, `String`, `IntegerArray`, `FloatArray`, `StringArray`, `EnumIntegerMap`,
  `EnumFloatMap`, `Record` (repeated
  `<Field><FieldName>…</FieldName><TypedValue>…</TypedValue></Field>`, one level deeper than
  array/map types), `BinaryFile` (`<Filename>` + payload; 31 entries across the 14 stock LTZ
  containers, incl. slots 06 and 07). `FloatArray`, `EnumFloatMap`, `Record` appear only in the two
  full slot-04 documents (`85045371` LTZ / `85045386` HC): 198 `Record`, 11 `EnumFloatMap`, 6
  `FloatArray` each.
- All 28 genuine CSM containers across both trims reproduce byte-for-byte (SHA-256). `85577468` is
  excluded (SPS programming-utility script, not a CSM container).
- Negative control `calibration_prototypes/a11_gmbrand_gmc_single.calovride` does not match GM
  output: single-quoted lowercase `'1.0'`/`'ascii'` vs `"1.0"`/`"ASCII"`, LF vs CRLF, trailing
  newline. Positive control `a11_ltz_gmtrim_highcountry.calovride.xml` matches the formula (404
  entries, 594,177 bytes); differs from the real LTZ container by one `GMTrim` line and from the
  real HC container by one line.
The container signature was not derived or attempted here (see
`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md` and the CAN613/614 XCP RAM-write path in the workflow doc).

## Unverified

- CalID domain/safety-linkage attributions in §2 (e.g. OnStar tied to crash notification, GCWR feeds
  trailering math, DTC masks suppress fault reporting) — needs: CalDef definition or firmware
  reference per CalID.
