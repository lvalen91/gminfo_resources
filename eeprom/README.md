# GM INFO3.7–3.8 EEPROM and ADB Access

The GM INFO3.7–3.8 IOK radio uses an ST M24C64, an 8 KiB I²C EEPROM, to retain
unit identification and configuration data across power cycles.
The VIP microcontroller reads and writes this data.

The documented release range is GM INFO3.7 Y171 through Y181B.

## EEPROM reference

EEPROM offset `0x0441` stores the **Manufacturer Enable Counter (MEC)**. It is
the one-byte payload of NvM block `0x18`. The VIP (RH850) loads it into RAM and uses the
working counter to produce its MEC status report. A separate EEPROM field can
affect the reported value. The stored counter and the reported value describe
different stages of the same process.

The two framing bytes surround the payload in each record.

`..` denotes the independent diagnostic-state payload.

```text
            MEC record          Diagnostic-state record
EEPROM      0440 0441 0442      0A80 0A81 0A82
MEC   0       F0   00   F0        C3   ..   C3
MEC 255       5A   FF   5A        5A   ..   5A
```

The [EEPROM layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)
identifies the counter and describes the separate diagnostic-state
record. The dumps in `bins/` have vehicle and unit identifiers redacted.

## ADB certificate authentication

`GMAuthManagerService` supplies the MEC value to Android’s ADB daemon (`adbd`).
When `adbd` receives MEC 255, it skips GM’s ADB client-certificate check.

## Resetting MEC back to Zero

General Motors GDS Tool has a function that resets the MEC back to Zero. Their SPS Programming Tool automatically resets the MEC anytime it reads the A11 module. This is their quick fix for customer complaints about the radio.

Non-zero removes ADB certificate checks allowing normal ADB Shell without "GM Secure Client" requirement. An MEC value thats not 0 or 255 will disable wireless projection.
