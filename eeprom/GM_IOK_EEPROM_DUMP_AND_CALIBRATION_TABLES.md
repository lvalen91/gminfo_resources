# GM IOK EEPROM Dump and Calibration Tables

**File:** `ADB_enabled.bin` — 8,192 bytes, ST M24C64 (64-Kbit I²C EEPROM). This dump has the ADB
bypass applied (both MEC data bytes `0xFF`).

`research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` ("ELA") holds this analysis:
- mechanism
- marker-byte
- MEC/ADB-bypass
- AUTOSAR NvM descriptor
- CRC-algorithm
- address-map

This file retains the raw numeric calibration appendix and facts not carried in ELA.

Platform: GM Infotainment 3 with Google Built-In (RPO IOK), Harman INFO3.7-3.8 CSM module. For the
MEC/ADB-bypass mechanism and marker/CalGroup analysis see ELA (header, §2–§3).

## Hardware identification

Address map for VIN, MTC, programming date, shop code, reprogram date, HW part numbers and the
VIN-tail residual field: ELA §5.3. Programming date payload at `0x0581–0x058A`: `20.02.2025`
(dump `ADB_enabled.bin` `0x0580`: `F0 32 30 2E 30 32 2E 32 30 32 35 F0`; ELA §5.3).

**MTC digit derivation** (not in ELA): the 16-digit Manufacturing Traceability Code assembles as
`0x04E1` (1 digit, "Line") + `0x0561` (1, "Shift") + `0x0541` (2, "Year") + `0x0521` (3, "Doy") +
`0x0501` (9, "Tn"); `0x0500` stores the trailing 9-digit "Tn" tail. `0x04E1` (ASCII `'4'`) is the
MTC "Line" digit, not a region code. Byte values from dump `ADB_enabled.bin`: `0x04E1`=`34` (`'4'`),
`0x0561`=`32` (`'2'`), `0x0541`=`3235` (`'25'`), `0x0521`=`303531` (`'051'`), `0x0501-0x0509`=
`'170003205'`; MTC tail digit-exact vs SPSVCS.LOG `mtc`/`infokey` per ELA §5.3. Sub-field labels
("Line"/"Shift"/"Year"/"Doy") unverified — see Unverified.

**VIN-tail residual (`0x14A0`)** (not in ELA): three real dumps show three states —
`ADB_enabled.bin` (LTZ unit, never re-VINed) reads its own current VIN tail; an external HC dump
reads the previous vehicle's VIN tail; `Y181_ADB_enabled_HC.bin` reads all-zero. Firmware strings
`cal_vin_relearn_en` / `Theftlocked` (present in VIP_APP) indicate a VIN-relearn/theft-lock
retention mechanism. Module ECUID `004B41DC0000160006104145610114AC` matches across the compared
SPS sessions.

**Unit Serial, `0x0680`** (unreconciled): this file reads `0x0680` as "Unit Serial" (`<SN_REDACTED>`).
ELA §5.3 reads `0x0680-0x0689` as the shop/dealer code (UDS DID `F198`, `shopcode` = `9999988888`,
a 10-char truncation of the logged 11-digit value). Not reconciled.

### System specifications (IOK platform)

| Field | Value | Evidence |
|-------|-------|----------|
| CPU | Intel Atom x7-A3960 | `hardware/specs.md:20` |
| GPU | Intel HD 505 | `hardware/specs.md:28,61` |
| RAM | 8 GB LPDDR4 physical; GHS grants guest 7830 MiB; kernel `MemTotal` 5530 MiB | `hardware/specs.md:31,87,89` |
| OS | Android Automotive 12 (API 32) | `VERIFICATION.md` |
| Storage | 64 GB Samsung KLMCG4JEUD eMMC | `hardware/specs.md:32` |
| Display | 2400×960 Chimei Innolux DD134IA-01B | `hardware/specs.md:34` |

Interpretation conflicts between this report and `teardown.md` (same bytes, different meaning):
`0x1A80` ("config CRC" vs "MEC NVM value"), `0x1B60`/`0x1B80` ("block CRC" vs "reflash/programming
counters"), `0x05A0` ("Serial Number" vs "Calibration file ID"). Tracked in ELA §6 and §5.3
(UNVERIFIED either way).

## Memory map

ELA §5 identifies fields; the [Y181 physical layout table](../evidence/decompiled/vip_y181_eeprom_layout.tsv)
covers every address. Labels from the original box diagram not individually in ELA:
`0x12E0-0x13FF`, `0x1400-0x15FF`, `0x0398-0x03BF`, `0x0600-0x07FF`, `0x0800-0x0A7F` (`0xFF`
padding), `0x0EC0-0x0EFF`. See ELA §5.4 (`0x0A00` is a structure base inside the `0x0800-0x0A7F`
span) and §5.6 (`0x0EC0-0x0F7F` display calibration tables).

Boot region `0x0060–0x0397`: 824 bytes including the two surrounding management bytes; both BOOT
views read the 822-byte payload at `0x0061–0x0396`; every payload byte is zero in the tracked LTZ
dump (ELA §5.1).

## Framing protocol

The Y181 Ea reader classifies the leading and trailing management bytes as a pair (ELA §7).
Different records share the same marker value. Use the physical offset and Ea layout to identify a
field. Observed values in this dump:

| Frame byte | Observed at | Note |
|------------|-------------|------|
| `0x5A` | Security/VIN region framing | not a dedicated "security" marker (ELA §2) |
| `0x69` | Config-region framing | not a dedicated "config" marker |
| `0xF0` | String/table-region framing | not a dedicated "data" marker |
| `0xC3` | Calibration-block framing | not a dedicated "calibration" marker |

Structure: `[FRAME_BYTE] [DATA...] [FRAME_BYTE]` (e.g. `5A FF 5A` = data byte `0xFF` framed by
`0x5A`). Framing bytes vary per read/write of the same EEPROM; cause unknown.

## Manufacturer Enable Counter

The Y181 VIP firmware maps the stored MEC to `0x0441` (NvM block `0x18`). `0x0A81` belongs to a
separate diagnostic-state block. [EEPROM layout audit §2](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting).

Owners reported changes in ADB authentication after some Android OTA updates. A stock calibration
write on 2026-11-10 retained ADB access. The trigger for the reported changes is unverified.

## Feature flags

Observed toggle-flag addresses (value read from this dump; purpose not established by code):

| Address | Frame | Value | State |
|---------|-------|-------|-------|
| `0x0C00` | `0xF0` | `0x01` | on |
| `0x15C0` | `0xF0` | `0x00` | off |
| `0x1A00` | `0xC3` | `0x00` | off |
| `0x1AC0` | `0xF0` | `0x00` | off |

`0x0000`, `0x0020`, `0x0440`/`0x0441` (MEC marker/data; `0x0A80`/`0x0A81` is the separate
diagnostic-state record), `0x0B40`/`0x0B41` (CalGroup `0xA3` member), `0x0BC0`, `0x1500` are in ELA
§5.1/§5.4/§5.8. `0x0B80`/`0x0BA0` are the language and time-format records; payloads at `0x0B81`/
`0x0BA1` (ELA §5.4). `0x0B40` was operator-tested across `0x00`/`0x01`/`0xFF` with no observed
effect (ELA §5.4).

### Mixed audio and UI settings (0x0E80-0x0EAF)

```
0xE80: 5a 03 01 01 01 01 01 00 00 2c 01 00 00 01 00 00 ...
       ^  ─────────────────────────────────────────── ^
     Frame                   Data                   Frame
```

First three payload bytes resolved against Y181 APP static trace (ELA §5.5); remaining per-offset
purposes unverified.

| Offset | Hex | Binary | Purpose |
|--------|-----|--------|---------|
| `0xE81` | `0x03` | `00000011` | Amplifier mode `[C static Y181]` |
| `0xE82` | `0x01` | `00000001` | Microphone 1 status monitoring mode `[C static Y181]` |
| `0xE83` | `0x01` | `00000001` | Microphone 2 status monitoring mode `[C static Y181]` |
| `0xE84` | `0x01` | `00000001` | unverified |
| `0xE85` | `0x01` | `00000001` | unverified |
| `0xE86` | `0x01` | `00000001` | unverified |
| `0xE87` | `0x00` | `00000000` | unverified |
| `0xE88` | `0x00` | `00000000` | unverified |
| `0xE89` | `0x2C` | `00101100` | bitfield, bits 2/3/5 set; unverified |
| `0xE8A` | `0x01` | `00000001` | unverified |
| `0xE8D` | `0x01` | `00000001` | unverified |

## Display calibration tables

ELA §5.6 identifies these ranges but does not reproduce the values.

### Brightness levels (0x0F00) — 11-point LUT

| Level | Value | Percentage |
|-------|-------|------------|
| 0 | 0 | 0% |
| 1 | 5 | 5% |
| 2 | 15 | 15% |
| 3 | 25 | 25% |
| 4 | 35 | 35% |
| 5 | 45 | 45% |
| 6 | 55 | 55% |
| 7 | 65 | 65% |
| 8 | 75 | 75% |
| 9 | 85 | 85% |
| 10 | 100 | 100% |

### Secondary brightness (0x0F80) — 22-point curve
```
0, 5, 9, 13, 17, 21, 25, 29, 33, 37, 40, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 0
```

### Color calibration (0x0F40)

| Index | RGB | R | G | B |
|-------|-----|---|---|---|
| 0 | 0x000000 | 0 | 0 | 0 |
| 1 | 0x000CCD | 0 | 12 | 205 |
| 2 | 0x002666 | 0 | 38 | 102 |
| 3 | 0x004000 | 0 | 64 | 0 |
| 4 | 0x005999 | 0 | 89 | 153 |
| 5 | 0x007333 | 0 | 115 | 51 |
| 6 | 0x008CCC | 0 | 140 | 204 |
| 7 | 0x00A666 | 0 | 166 | 102 |
| 8 | 0x00BFFF | 0 | 191 | 255 |
| 9 | 0x00D999 | 0 | 217 | 153 |
| 10 | 0x00FFFF | 0 | 255 | 255 |

## Backlight/display-dimming calibration tables

ELA §5.7 confirms these ranges are backlight-dimming (byte-matched in shape against VIP_APP LUT
defaults at `0xf8414-0xf8500`); raw values kept here.

### Dimming curve (0x0FE0)

| Level | Raw value |
|-------|-----------|
| 0 | 66 |
| 1 | 328 |
| 2 | 655 |
| 3 | 983 |
| 4 | 1311 |
| 5 | 1966 |
| 6 | 2621 |
| 7 | 3932 |
| 8 | 6554 |
| 9 | 9830 |
| 10 | 13107 |

### Dimming curve (0x1160)

| Index | Value |
|-------|-------|
| 0 | 3277 |
| 1 | 3932 |
| 2 | 5898 |
| 3 | 9175 |
| 4 | 13107 |
| 5 | 16384 |
| 6 | 19661 |
| 7 | 22937 |
| 8 | 26214 |
| 9 | 29491 |
| 10 | 32768 |

### Dimming curve (0x1100)
22-point linear curve (channel 4 of the backlight-dimming LUT set).

## Lifecycle and display settings (0x0E00-0x0E7F)

ELA §5.5 describes this as a single ~34-field struct; only the last 7 fields are confirmed against
named VIP_APP constants (`cal_str_min_temp_threshold`, `soc_min_threshold_1-3`,
`max_suspend_time_1-3` @ `0xf8126-0xf8141`). The other 27 fields' labels are unverified `[I]`
(`cal_startup_delay_wait_timeout_msec` was tested and found wrong); only the raw values and
addresses are confirmed. 16-bit little-endian.

| Address | Value | Label (unverified unless noted) |
|---------|-------|---------------------------------|
| `0xE01` | 30 | screen timeout A (s) |
| `0xE05` | 60 | screen timeout B (s) |
| `0xE09` | 35 | brightness threshold |
| `0xE0D` | 1 | step increment |
| `0xE0F–0xE12` | 10 | background-sleep timeout (s) `[C Y181 APP]` |
| `0xE13` | 900 | display width (scaled px) |
| `0xE17` | 600 | display height (scaled px) |
| `0xE1B` | 600 | active area height |
| `0xE1F` | 200 | backlight max |
| `0xE23` | 15 | DIM threshold |
| `0xE27` | 30 | DIM timeout (s) |
| `0xE31` | 500 | touch timeout (ms) |
| `0xE35` | 1 | touch enable |
| `0xE39` | 30 | gesture timeout (s) |
| `0xE41` | 30 | animation speed (ms/frame) |
| `0xE45` | 60 | fade duration (ms) |
| `0xE49` | 30 | popup timeout (s) |
| `0xE4D` | 10 | button repeat count |

## Checksums and data integrity

Structure/algorithm analysis (the `[00][version][hash]` block structure, the split CRC verdict, the
`0x9896`/`0xAD9B` split-hash refutation evidence, the confirmed `0x1DC0` CRC-16/CCITT-FALSE match)
is in ELA §6. Raw sample values (not in ELA):

| Address | Name | Value | Note |
|---------|------|-------|------|
| `0x16E0` | primary integrity block | `0xE2890000` | ELA §6 |
| `0x19E0` | secondary integrity block | `0xF1890000` | ELA §6 |
| `0x1A80` | config CRC | `0x00000107` | ELA §6 — unresolved vs teardown's MEC NVM reading |
| `0x1B40` | third integrity block | `0x128A0000` | ELA §6 |
| `0x1B60` | block CRC #1 | `0x00000001` | ELA §6 — unresolved vs teardown's counter reading |
| `0x1B80` | block CRC #2 | `0x00000001` | ELA §6 — unresolved vs teardown's counter reading |

The algorithm covering `0x16E0`/`0x19E0`/`0x1B40` is unknown. `0x1DC0`'s algorithm is confirmed
(CRC-16/CCITT-FALSE); modifying data it covers without recalculating may cause boot failures or
factory-reset behavior (ELA §6).

## Notes

- OTA updates: owners reported that security flags reset to `0x00`, which re-enables ADB authentication
  requirements. This is not universal (a 2026-11-10 stock calibration write retained ADB). The reset
  trigger is unidentified (see `eeprom/README.md`).
- ELA §8 empirically confirms CRC is not boot-time enforced for at least the VIN region. A test that set
  the VIN field to all `0xFF` still booted into AAOS, with no observable change (ELA §8).
- AUTOSAR NvM `copies`-field analysis, the 12-byte block-descriptor table, the `0x0400/0x0420`
  REDUNDANT-pair finding, and the distinction from the `0x0440`/`0x0441` MEC record are in ELA §7.
  Both `0x0400` and `0x0420` contain payload `1900e4a4` (dump `ADB_enabled.bin` `0x0400`/`0x0420`:
  `69 19 00 E4 A4 69`, payload `0x0401-0x0404`/`0x0421-0x0424`; ELA §7 `copies=2` REDUNDANT pair).

## Tools

XGecu with minipro; ST M24C64 TSSOP8; Python struct, xxd.

## References

AUTOSAR_SWS_NVRAMManager, AUTOSAR_SWS_CRCLibrary, Renesas AN R01AN2296EJ, Renesas R20UT2846EJ,
CVE-2025-32058 / Black Hat Asia 2025, and the Willem Melching DEF CON 30 Toyota-header research are
cited in ELA's references section.

- [ST M24C64 Datasheet](https://www.st.com/resource/en/datasheet/m24c64-f.pdf)
- [NHTSA TSB — IOK Radio Software Y175](https://static.nhtsa.gov/odi/tsbs/2025/MC-11014087-0001.pdf)
- [Chevrolet Infotainment Support](https://www.chevrolet.com/support/vehicle/entertainment/displays-radio/infotainment)
- [XDA Forums — GM Google Built-In](https://xdaforums.com/t/general-motors-google-built-in-tinkering.4668105/)
- [CameraLoops — ADB Access on gminfo 3.7-3.8](https://www.cameraloops.ru/forums/topic/6151-adb-access-on-gminfo-37-38-global-b/)
- [GM-Trucks — Developer Mode Enabled](https://www.gm-trucks.com/forums/topic/245317-developer-mode-enabled/)

## Unverified

- Vehicle model 2024 Chevrolet Silverado 2500HD — needs: a non-VIN evidence source (currently
  VIN-decode only; VIN excluded from repo).
- MTC sub-field labels "Line"/"Shift"/"Year"/"Doy" for `0x04E1`/`0x0561`/`0x0541`/`0x0521` — needs:
  firmware or SPS-log field-name mapping (only the raw byte values and the MTC tail digit-exact
  match at `0x0500` are confirmed).
- Toggle-flag purposes for `0x0C00`, `0x15C0`, `0x1A00`, `0x1AC0` — needs: firmware code reading
  each offset.
- Per-offset purposes for `0x0E84`–`0x0E8D` and the 27 unconfirmed `0x0E00-0x0E7F` struct field
  labels — needs: named VIP_APP constant or runtime correlation (only the last 7 struct fields and
  the three `0xE81-0xE83` bytes are confirmed).
- `0x05A0` Serial Number vs Calibration file ID; `0x1A80` config CRC vs MEC NVM; `0x1B60`/`0x1B80`
  block CRC vs reflash counters; `0x0680` Unit Serial vs shop code — needs: joint re-read against
  the Ea/NvM map (ELA §6/§5.3).
