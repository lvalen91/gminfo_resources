# all_disasm.txt

| Item | Value | Evidence |
|------|-------|----------|
| Content | Flat linear disassembly of VIP_BOOT | `all_disasm.txt` |
| Lines | 82,689 | `wc -l all_disasm.txt` |
| Unique `FUN_` labels | 3,024 | `grep -o 'FUN_[0-9a-fA-F_a-z]*' all_disasm.txt \| sort -u \| wc -l` |
| Split-image Ghidra project | 3,193 functions, VIP_BOOT SHA-256 `2792ac3a…c27f746b` | [`VIP_BOOT_FILE_MAP_85056831.md`](../../../../research/boot-update-recovery/VIP_BOOT_FILE_MAP_85056831.md) |

The label count differs (3,024 flat and 3,193 project). Linear disassembly does not reproduce the
function boundaries of the project. The Ghidra project is the reference for function boundaries.
