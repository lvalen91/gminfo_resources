# M24C64 EEPROM Reference

This document covers the ST M24C64 on the VIP MCU bus, its physical package, record framing,
and structured memory map. The EEPROM layout audit contains the MEC and diagnostic-state
record analysis (§5).

Related: [`identity_bom.md`](identity_bom.md) (BOM entry, board architecture),
[`vip_mcu.md`](vip_mcu.md) (RH850 VIP MCU that owns the I2C bus to this chip),
[`../../platform/eeprom_i2c_security.md`](../../platform/eeprom_i2c_security.md) (MEC storage, NvM blocks), [`../../platform/security.md`](../../platform/security.md)
(ProtoKey/ADB authentication, MEC consumption), [`../teardown.md`](../teardown.md) (index entry
for this doc).

Confidence tags: **[C]** confirmed · **[FW]** firmware evidence · **[?]** open question.

## 1. Physical Device

| Field | Value |
|-------|-------|
| Part | ST M24C64 |
| Markings | `464RQ`, `K228` |
| Package | TSSOP-8 |
| Capacity | 8 KB (64 Kbit), byte-addressable [ST M24C64 datasheet] |
| Bus | I2C, slave address `0x50` |
| Bus master | RH850 VIP MCU (R7F7015873AFP) — see [`vip_mcu.md`](vip_mcu.md) |
| Address and page size | Two-byte word address, high byte first; 32-byte pages [ST M24C64 datasheet] |

**[C]** The markings are legible in close-up photography. They match the board I2C enumeration in
`../../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` §8 (I2C table) and the BOM entry in
[`identity_bom.md`](identity_bom.md) §4.1 ("VIP EEPROM").

The Y181 APP and both `85056831` boot components have local I²C access. The APP resolves
logical NvM jobs through the Ea layer. The boot components also have fixed-address
callers. The [layout audit](../../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#1-device--reader-facts)
records the firmware trace.

## 2. Framing Protocol

The Y181 Ea map describes 184 physical slots. Some slots carry separate NvM check bytes.
The management bytes bracket the data and the optional check bytes.

```
[leading management byte] [payload] [optional NvM check bytes] [trailing management byte] [slot padding]
```

The APP reader classifies the management-byte pair during record selection. Refer to the
[physical layout table](../../evidence/decompiled/vip_y181_eeprom_layout.tsv) for each slot's
boundaries. All 160 bytes outside the recovered slots are erased in the LTZ snapshot.

The map contains four observed framing byte values (ELA §7 marker-framing quartet
`0x69`/`0xF0`/`0x5A`/`0xC3`; per-slot boundaries in the [layout table](../../evidence/decompiled/vip_y181_eeprom_layout.tsv)):

| Framing byte | Observed role |
|--------------|---------------|
| `0x69` | Configuration/state records (counters, ECUID, SBAT, calibration IDs) |
| `0xF0` | String/data records (part numbers, dates, VIN, HW part number, DTC IDs, counters) |
| `0xC3` | Calibration/numeric records (flag-adjacent values, MEC NVM, SecurityAccess bitmask) |
| `0x5A` | Short-form/placeholder records (test data, short VIN, non-zero single-byte flags) |

The same framing byte recurs across unrelated regions: `0x69` tags both the boot counter at
`0x0040` and the secure-boot hash at `0x1F60` (ELA §7, L688–691).

## 3. Structured Regions (Full 8KB Map, Non-MEC)

Offsets, framing bytes, and observed data below are from direct hex reads of `gm_csm_stock.bin`
and `ADB_enabled.bin`, cross-referenced to ELA §5 and the
[layout table](../../evidence/decompiled/vip_y181_eeprom_layout.tsv). This repository redacts the values shown with `X`. See the source dump for provenance. Framing bytes vary per dump
(ELA §7); the slot boundaries are fixed by the layout table.

| Offset | Framing | Data | Region | Evidence |
|--------|---------|------|--------|----------|
| `0x0040` | `69` | `0x27E6` (10,214) | Boot/write counter | dump `0x0041`; ELA §5.1 |
| `0x03A0` | `69` | `004B41DC...14AC` (16 bytes) | ECUID | dump `0x03A1`; `evidence/dps-logs/A11_CSM_x80.Txt` (ECUID `$004B41DC...14AC`) |
| `0x0400` | `69` | `0x19`, checksum `0xE4A4` (duplicated at `0x0420`) | Security-config bitmask | dump `0x0401`/`0x0421`; ELA §5.2, §7 (REDUNDANT pair) |
| `0x0500` | `F0` | `<SN_REDACTED>` | GM service part number fragment | dump `0x0501`; ELA §5.3 |
| `0x0580` | `F0` | `"20.02.2025"` | Programming date | dump `0x0581`; ELA §5.3 |
| `0x05A0` | `F0` | `"7310500000000X"` | CVPPS value (naming unresolved — see Unverified) | dump `0x05A1`; ELA §5.3 |
| `0x05C0` | `F0` | `<VIN_REDACTED>` | VIN | dump `0x05C1`; ELA §5.3 |
| `0x0680` | `5A` | `"9999988888"` | Shop/dealer code (UDS DID `F198`); "Unit Serial" naming unresolved — see Unverified | dump `0x0681`; ELA §5.3 |
| `0x06E0` | `F0` | `0x600202B1` | HW part number, matches VIP log | dump `0x06E1`; ELA §5.3 |
| `0x0B60` | `C3` | `791` at `0x0B61–0x0B64` | PLC boot counter | ELA §5.4 (L281) |
| `0x0B80` | `F0` | `0x00` at `0x0B81` | Language preference | ELA §5.4 (L282) |
| `0x0BA0` | `F0` | `0x00` at `0x0BA1` | Time-display format | ELA §5.4 (L283) |
| `0x0C01` | `5A` | `0x01` | Non-zero single-byte flag; function undetermined — see Unverified | dump `0x0C01` |
| `0x0E00` | `—` | slot `0x0E00–0x0E7D` (126 B incl. markers; 124 B payload `0x0E01–0x0E7C`) | Display/UI & power-thermal struct | layout table (slot_base `0x0E00`); ELA §5.5 |
| `0x0EC0` | `C3` | `0x0186...` | SBAT state (`keyNBID`/`appNBID`) | dump `0x0EC1`; `../../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` (SBAT keyNBID/appNBID, L848) |
| `0x0EE0` | `5A` | `0x7C4A`, `0x8F42` | DTC identifiers | dump `0x0EE1` |
| `0x0F00`–`0x12D9` | mixed | brightness/backlight-dimming LUTs | Display calibration tables | ELA §5.6, §5.7 |
| `0x14A0` | `5A` | `<SHORT_VIN+PLANT_REDACTED>` | Short VIN + plant code | dump `0x14A1`; ELA §5.3 |
| `0x15E0` | `69` | boot-counter area | `PLC_BootCounter` region (exact offset — see Unverified) | ELA §5.4 |
| `0x1A80` | `F0` | 8-B payload `0x1A81–0x1A88`, dump-dependent (stock `4C 00 00 00 13 0D B5..`, ADB `07 01 00 00 89 F1 AC..`) | Field purpose unverified — see Unverified | dump `0x1A80`; layout table (slot_base `0x1A80`) |
| `0x1AE0` | `F0` | `0x06` at `0x1AE1` | value only; role unverified — see Unverified | dump `0x1AE1` |
| `0x1B60` | `F0` | `0x92` (146) at `0x1B67` | reflash/programming counter (interpretation disputed — see Unverified) | dump `0x1B67` |
| `0x1B80` | `F0` | `0x035A` (858) at `0x1B86–0x1B87` | second counter region (interpretation disputed — see Unverified) | dump `0x1B86` |
| `0x1F60` | `69` | 96-B payload `0x1F61–0x1FC0`, high-entropy (contains `"15-47WYBN"` at `0x1F86`) | Secure-boot hash / signed blob | dump `0x1F86`; ELA §7 (L691) |

## 4. Structure-Base Regions and Candidate Offsets

| Offset | Status | Observed Value | Evidence |
|--------|--------|-----------------|------|
| `0x0A00` | Structure-base address, not an individual flag | — | ELA §5.4 |
| `0x0B00` | Structure-base address, not an individual flag | — | ELA §5.4 |
| `0x04A0` | No stored data; no code reference | `0xFF` (unwritten) in `gm_csm_stock.bin` and `ADB_enabled.bin` | direct hex read; `Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md` §4 |
| `0x04C0` | Referenced by CalGroup `0x44` handler; cell empty | `0xFF` (unwritten) in both dumps | direct hex read; CALGROUP §3 |
| `0x0A20` | Adjacent to `0x0A00` structure | — | No independent data |
| `0x0A40` | No stored data; no code reference | `0xFF` (unwritten) in both dumps | direct hex read; CALGROUP §5 |
| `0x0A60` | Adjacent to `0x0A00` structure | — | No independent data |
| `0x0AC0` | Adjacent to `0x0A00` structure | — | No independent data |
| `0x0B20` | Adjacent to `0x0B00` structure | — | No independent data |
| `0x0BE0` | No stored data; no code reference | `0xFF` (unwritten) in both dumps | direct hex read; CALGROUP §5 |

`0x04A0`, `0x04C0`, `0x0A40`, `0x0BE0` are `0xFF` (unwritten) in both `gm_csm_stock.bin` and
`ADB_enabled.bin`; they hold no stored data. `0x0A00`/`0x0B00` are structure-base addresses,
not individual flags (`../../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` §5.4).

## 5. Security-Adjacent Fields — Pointer Only

The Y181 APP reads the stored MEC at `0x0441` through NvM block `0x18` and the separate
state byte at `0x0A81` through block `0x15`. The Ea/NvM map establishes the offset of the
counter. The Ea table (Y181 APP) resolves the PLC boot counter at `0x0B60`.
See the [EEPROM layout audit](../../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting),
[`../../platform/eeprom_i2c_security.md`](../../platform/eeprom_i2c_security.md),
[`../../platform/security.md`](../../platform/security.md) (ProtoKey / ADB authentication, MEC).

## Sources

- `gm_csm_stock.bin`, `ADB_enabled.bin` — source dumps for the §3 structured-region table.
- `../../evidence/decompiled/vip_y181_eeprom_layout.tsv` — Y181 physical slot boundaries.
- `../teardown.md` — index entry for this doc.
- `../../platform/eeprom_i2c_security.md` — MEC storage (NvM blocks); cross-referenced, not duplicated.
- `../../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` — primary EEPROM layout research.

## Unverified

- `0x05A0` CVPPS value: "Serial Number" vs "Calibration file ID" naming — needs: Ea/NvM field-name
  mapping (ELA §5.3 records the conflict).
- `0x0680` shop/dealer code vs "Unit Serial" naming — needs: reconciliation against the Ea/NvM map.
- `0x0C01` single-byte flag function — needs: firmware code reading this offset.
- `0x15E0` exact `PLC_BootCounter` offset within the region — needs: Ea-table slot boundary.
- `0x1A80` 8-byte payload field purpose — needs: firmware consumer of this slot (value is
  dump-dependent; no fixed value).
- `0x1AE0` role of value `0x06` (claimed "SecurityAccess unlock bitmask") — needs: firmware code
  reading `0x1AE1` (value dump-verified, meaning not located).
- `0x1B60`/`0x1B80` interpretation (reflash/programming counters vs block CRC) — needs: firmware
  consumer identification (raw bytes dump-verified: `0x92` at `0x1B67`, `0x035A` at `0x1B86–0x1B87`).
