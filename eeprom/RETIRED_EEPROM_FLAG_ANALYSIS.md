# EEPROM Candidate-Flag References

Candidate undocumented EEPROM flags, checked by Ghidra decompilation of VIP_APP against
the EEPROM-access mechanism:

| Offset | Code reference | Stored value | Evidence |
|--------|----------------|--------------|----------|
| `0x04A0` | none | `0xFF` (unwritten) in stock and ADB-enabled dumps | `Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md` §4 |
| `0x0A40` | none | `0xFF` (unwritten) in both dumps | same, §5 |
| `0x0BE0` | none | `0xFF` (unwritten) in both dumps | same, §5 |
| `0x04C0` | CalGroup `0x44` handler (`FUN_ram_00091f82`) | cell `0xFF` (unwritten) | same, §3 |

No code evidence supports a `0x0A00`/`0x0B00` "base address" framing, a calibration-file
mechanism, or a stub validator for these cells.

Live conclusions:
- [`research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md)
  §2 (Y181 MEC storage and reporting), §5.2/§5.4 (security-region address table), §5.8
  (untested offsets), §13 (marker-rotation raw data, VIP `$27`/ICUSB subroutine addresses).
- [`Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md`](Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md)
  — Ghidra decompilation of the CalGroup access mechanism.
