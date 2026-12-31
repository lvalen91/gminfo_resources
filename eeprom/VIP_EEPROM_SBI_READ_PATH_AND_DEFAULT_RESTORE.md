# VIP EEPROM SBI Read Path and Default Restoration

`0x0441` is the stored MEC; `0x0A81` is a separate diagnostic-state byte. SBI/mirror terminology
below is from the CalGroup investigation.
[EEPROM layout audit §2](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)

**Binary:** `vip_app.bin` (GM part 86331656, Y181), Ghidra project `vip_app_proj`, Ghidra 12.1.3
(12.1.2 fails to load the project's V850 language version). Raw V850 disassembly; the project's
decompiler fails on these functions.

**Address note (D1-023):** `ram:` addresses below are `vip_app_proj` file offsets. They are
uniformly `0x27c` below the true offsets in the dbdbb9da VIP_APP image (`0x91938` = true `0x91bb4`).

## Cross-version lead

The local archive holds Y175 VIP_APP part 85759599 (build Apr 2023) and Y177/Y181 parts
86283151/86331656 (2025). A raw-byte search of the Y181 candidate regions found 16-byte matching
chunks in both earlier images. For Y175 the matches in the re-initializer (`0xa35dc`), restore
loop (`0xc6564`), SBI accessor (`0x91938`) and dispatcher (`0xba15e`) map 200 bytes earlier. For
Y177, they map 4 bytes later. Exact matches: 6/16, 3/16, 14/16, 16/16 (Y175); 13/16, 5/16, 14/16,
16/16 (Y177). These are similarity leads, not proof of function boundary or behavior.

Owner report: SPS reads/updates did not reset the bypass in 2024, but do reset it from 2025 onward
(EEPROM dump confirmation). The installed VIP and SPS/tool versions at each observation are not
established.

## 1. Dispatch to the SBI accessor

`FUN_ram_00091938` does not appear as a stored pointer anywhere in the image (full memory scan).
Dispatcher A, entry `ram:000b9c5e`, invokes it. The entry allocates a scratch buffer. It reads a
CalGroup ordinal (0–105, `zxb r6`). Then it jumps through a 106-entry `jr` trampoline table at
`0xb9c7a`. Each case does `movea <bufoff>,sp,r6; jarl <handler>`.

SBI case `ram:000ba15e`: `movea 0x11c,sp,r6; jarl 0x00091938` (`@0xba162`) — the only reference to
`0x91938` in the binary. SBI dispatch ordinal is `0x45`, distinct from its EEPROM CalGroup ID `0x3b`.

## 2. The accessor is read-only

`FUN_ram_00091938` calls the generic getter `FUN_ram_000c8db6(cellID, bufPtr)` per cell
`0x43a`–`0x447`. The getter looks up per-cell metadata (`0x4fba4 + cellID*0x18`), reads a type
byte, and dispatches to one of 9 type handlers. All handlers do
`sld.* [ep=<RAM-shadow-bank>+cellOffset], rX; st.* rX, [buffer]` (RAM-shadow → caller buffer). Its
epilogue checks a per-cell validity byte (`0xfebdbf6a + cellOffset == 0x80`) and returns a status.

A full-image scan for code that loads cell id `0x440` found one hit: this getter call inside
`FUN_ram_00091938`. A cell-ID search located no call to the write-side accessor. Physical-record
consumers via NvM handles are in the
[layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#3-vip-readdispatch-pipeline-calgroup--what-static-re-did-and-didnt-find).

## 3. Call chain to the SBI accessor

```
RTOS event-driven task (~ram:00098700)
  └ tst1 0x2,0xb[sp]; jarl 0xbb0a0            ; runs only when a specific event-flag bit is set
FUN_bb0a0 (ram:000bb0a0) — reconcile all CalGroups
  ; gated by *(byte)0xfebd3e07==1 && *(byte)0xfebe7721==1
  └ for r29=0..0x69: jarl FUN_baf4a(r29)      ; loops all 106 CalGroups, incl. SBI ordinal 0x45
FUN_baf4a — per-CalGroup validity state machine
  └ jarl FUN_ba8ca (orchestrator)
      ├ jarl 0xb9c5e (Dispatcher A = READ/validate) → jarl 0x91938  (SBI getter)
      └ jarl 0xba2ec / 0xba96c (Dispatchers B/C)     → st.b to 0xfebd3941 / 0xfebd3940
                                                        (per-CalGroup RAM dirty/valid bytes)
```

Dispatchers B/C write only RAM state bytes, not EEPROM. The chain is an event-driven validity
monitor (internal RTOS flag, not a diagnostic message). It reads and validates every CalGroup,
including SBI, and records validity state in RAM. There is no `$2E` write and no unsolicited
message.

## 4. Bulk restore-to-ROM-defaults

`FUN_ram_000c6564` iterates a cal-descriptor table (`0x68280`, stride `0x16`). Per entry it copies
the factory ROM default over the RAM shadow (`0xfebdaabe`):
`ld.bu <ROM 0x5xxxx>, r16; sst.b r16, [shadow+cellOffset]`. This also covers the SBI cells.

Its only caller is `FUN_ram_000a35dc`, a re-initialization sequence. This sequence operates on
state at `0xfebe716c` — the same `0xfebe71xx` security/NvM state pool as
`VIP_SECURITYACCESS_SEED_KEY_STATE_MACHINE.md` (seed state `0xfebe71e0+`). A computed jump reaches
`FUN_ram_000a35dc`. The scan did not locate its dispatch-table base. So its exact entry condition
(power-on/reset vs. a diagnostic/RoutineControl transition) is not statically pinned.

## 5. Corroborating strings (persist layer)

- `[CAL] Retrying calibration Request:%4d`, `[CAL] EEPROM Write Failure for CalGroup-%d` (11
  copies) — a per-CalGroup shadow→EEPROM writer with retry, downstream of the restore-defaults step.
- `[INT_DID] DID41EB NvM ReadError Status:%d`, `[INT_DID] DID4787 NvM ReadError Status:%d` —
  application log strings that use a mixed-case app-level prefix, not the AUTOSAR `NvM_*` API prefix.
  The AUTOSAR RTE evidence is the `Rte_Pim_PLC_BootCounter_PIM` prefix (RTE-generated PIM accessor).

## 6. Empirical dump

A direct hex read of `gm_aaos/2024_Silverado_ICE/hardware/EEPROM/gm_csm/Y181/ADB_enabled.bin`
shows that `0x0440-0x0443` and `0x0A80-0x0A83` hold byte-identical `5A FF 5A FF` in an ADB-enabled
unit. A paired/mirrored write from the generic offset-computed accessor would produce this
signature. The literal constant `0x0A80` need not appear in the code. This write matches the
`0x400`/`0x420` identical-mirror-pair finding.

## Methodology

The VIP MCU is RH850/F1K; the authoritative SLEIGH is RH850:LE:32. The `vip_app_proj` V850
language is an approximation (V850 and RH850 share the movhi/movea + branch encodings that the
raw-byte scans rely on). Ghidra 12.1.3 is required. Scripts (scratch, not in repo): `ScanAddr.java`
(V850-aware movhi/movea + branch-target scan across raw bytes, plus undefined regions),
`Dump.java` (range pseudo-disassembler), `SBIScan.java` (pointer-value scan), `ScanImm.java`
(immediate/shadow-bank scan).

## Unverified

- The observed SBI reset after an SPS operation is produced by a CRC/validity-fail → restore-ROM-
  defaults path (`FUN_ram_000c6564`) — needs: the branch from a failed CRC/validity check to the
  restore call, and the exact trigger of `FUN_ram_000a35dc`. The restore routine and its
  reachability from the re-init handler are confirmed (§4); the triggering branch is not.
- The `0x0440`/`0x0A80` mirror pair is part of the NvM CRC/validity check (two copies must agree) —
  needs: the redundancy/CRC-scheme code; this trace resolved the write mechanism, not the check.
- A raw SPI write to `0x0440`/`0x0441` (or the mirror pair) reverts on the next ECU
  init/calibration cycle unless it satisfies the validity/CRC check — needs: the validity check and
  the restore trigger condition, neither reached by this trace.
