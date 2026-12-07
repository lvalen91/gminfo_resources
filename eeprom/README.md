# GM INFO3.7–3.8 EEPROM and ADB Access

The GM INFO3.7–3.8 IOK radio uses an ST M24C64, an 8 KiB I²C EEPROM, to retain
unit identification and configuration data across power cycles.
The VIP microcontroller reads and writes this data.

The documented OEM release range is GM INFO3.7 Y171 through Y181B (owner-stated
release range; no primary source for the Y171 start is held in this repo, and
the reverse-engineering here focuses on the Y175/Y177/Y181 builds for which
dumps exist).

## EEPROM reference

EEPROM offset `0x0441` stores the **Manufacturer Enable Counter (MEC)**. It is
the one-byte payload of NvM block `0x18`. The VIP (RH850) loads it into RAM and uses the
working counter to produce its MEC status report. A separate EEPROM field can
affect the reported value. The stored counter and the reported value describe
different stages of the same process.

The two framing bytes surround the payload in each record.

```text
            MEC record          Diagnostic-state record
EEPROM      0440 0441 0442      0A80 0A81 0A82
MEC   0       F0   00   F0        C3   00   C3
MEC 255       5A   FF   5A        5A   FF   5A
```

Framing bytes vary per read/write of the same EEPROM; cause unknown. The payload
bytes (`0x0441`, `0x0A81`) are the data. In the ADB-enabled dumps in `bins/`, the
data byte is `0xFF` at both `0x0441` and `0x0A81` (`Y181_ADB_enabled_LTZ.bin` reads
`5A FF 5A` at `0x0440` and `0x0A80`; `Y181_ADB_enabled_HC.bin` reads `5A FF 5A` at
`0x0440` and `69 FF 69` at `0x0A80`). The surrounding marker bytes (`5A`/`69`/`C3`/`F0`)
are unit-varying framing, not fixed values.

The [EEPROM layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)
identifies the counter and describes the separate diagnostic-state
record. The dumps in `bins/` have vehicle and unit identifiers redacted.

## ADB certificate authentication

`GMAuthManagerService` supplies the MEC value to Android’s ADB daemon (`adbd`).
When `adbd` receives any non-zero MEC (1–255), it skips GM’s ADB
client-certificate check. MEC 0, a query failure, and an out-of-range value
(≥256) all fail closed, so the certificate check remains in force. MEC 255 is
not special for the certificate decision; it is only significant for wireless
projection (see below).

Evidence: static `is_secure_mode` boolean, `MEC ∈ [1,255]` bypass condition,
`MEC==0`/`≥256`/query-failure fail-closed — [MEC, ADB certificate authentication §2.3.7](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration).
Live: GM_research logcat `.../adb/Y181/gmccpa_probe_20260909_225421/logcat_main.txt:1088` records `GM Secure ADB disabled on user build, MEC=241`. Per-unit MEC readings (including a Y181B export reading 227) are catalogued in [GHS_BOOT §2.3.6](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#236-boot-authorities-seed-inputs-and-mec-reporting-evidence-reconciled-2026-11-12).

## Resetting MEC back to Zero

Owner-reported (trigger unverified, not independently confirmed from a dump or
tool capture): GM's GDS tool is reported to include a function that resets the
MEC to zero, and the SPS programming tool is reported to reset the MEC when it
reads the A11 module.

## Unverified

- MEC value other than 0 or 255 disables wireless projection — needs: firmware/log evidence of the projection gate reading the MEC value (no evidence pointer; owner-reported).
