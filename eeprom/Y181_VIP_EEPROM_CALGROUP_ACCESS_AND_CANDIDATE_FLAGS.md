# Y181 VIP EEPROM CalGroup Access and Candidate Flags

`0x0441` is the stored Manufacturer Enable Counter; `0x0A81` is a separate diagnostic-state byte.
[EEPROM layout audit §2](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)

**Binary:** `vip_app.bin` (VIP_APP, GM part 86331656, Y181), Ghidra project `vip_app_proj`
(external, not in this repo); `vip_boot.bin` (`vip_boot_proj`) where noted.
**Method:** headless Ghidra 12.1.3, `-noanalysis` (project's pre-existing analysis). Scripts scan
every instruction operand for candidate EEPROM offsets and batch-decompile functions of interest.

**Address note (D1-023):** function addresses from `vip_app_proj` are `0x27c` below the true
offsets in the dbdbb9da VIP_APP image (`FUN_ram_00091938` = `0x91bb4`; `0x91f82` = `0x921fe`;
`0x93e42` = `0x940be`; `0xc8db6` = `0xc9032`). Cell IDs, CalGroup IDs and RAM constants match
between projects. SecurityAccess/IPC addresses (`0xb67d0`, `0xecd84`) are identical in both.
Verified: Ghidra/radare2 decompile at the true offsets (ledger D1-002/003/004/005).

`[C]` = confirmed from decompiled code/disassembly quoted here; `[O]` = open (not resolved).

---

## 1. EEPROM access mechanism: generic "CalGroup cell" accessor

`vip_app.bin` reads EEPROM through one generic dispatcher, not inline I²C calls:

```
FUN_ram_000c8db6 @ ram:000c8db6   (true 0xc9032)
void FUN_ram_000c8db6(uint param_1)
{
  (*(code *)((uint)*(byte *)((param_1 & 0xffff) * 0x18 + 0x4fbae) * 4 + 0xf0ae2))();
  return;
}
```

`param_1` is a 16-bit cell ID. The function reads a type/handler byte from a metadata table at
`0x4fbae` (stride `0x18`) and jumps through a second table at `0xf0ae2` (stride 4) into a
type-specific accessor. The call sites number **1,302**, across **170 distinct caller functions**.
They use **1,050 distinct literal cell-ID values** (`0x1e`–`0xe20`). `[C]`

Each caller calls `FUN_ram_000c8f10(uint calGroupId)` at its top: this checks
`DAT_ram_febd3db8` (programming-session-active flag) and calls a non-returning trap if set. Each
of the 170 callers is one CalGroup — a compile-time-unrolled sequence of `FUN_ram_000c8db6`
calls that packs and unpacks one CalGroup's EEPROM fields into and out of a local buffer. The
corpus contains the string `[CAL] EEPROM Write Failure for CalGroup-%d` (15 instances). `[C]`

Cell ID equals the EEPROM byte offset: the MEC block (§2) cell-ID range `0x43a`–`0x447`
straddles EEPROM `0x0440`/`0x0441`. `[C]`

---

## 2. MEC block — CalGroup 0x3b, cells 0x43a–0x447

```
FUN_ram_00091938 @ ram:00091938   (true 0x91bb4)
char FUN_ram_00091938(int param_1)
{
  thunk_FUN_ram_000edd96();              // disable IRQ
  FUN_ram_000c8f10(0x3b);                // CalGroup guard, group ID 0x3b (59)
  FUN_ram_000c8db6(0x43a,param_1);
  FUN_ram_000c8db6(0x43b,param_1 + 1);
  FUN_ram_000c8db6(0x43c,param_1 + 2);
  FUN_ram_000c8db6(0x43d,param_1 + 4);
  FUN_ram_000c8db6(0x43e,param_1 + 6);
  FUN_ram_000c8db6(0x43f,param_1 + 7);
  FUN_ram_000c8db6(0x440,param_1 + 8);   // MEC marker/data byte
  FUN_ram_000c8db6(0x443,param_1 + 9);
  FUN_ram_000c8db6(0x441,param_1 + 10);  // MEC data byte
  FUN_ram_000c8db6(0x442,param_1 + 0xb);
  FUN_ram_000c8db6(0x444,param_1 + 0xc);
  FUN_ram_000c8db6(0x445,param_1 + 0xd);
  FUN_ram_000c8db6(0x446,param_1 + 0xe);
  FUN_ram_000c8db6(0x447,param_1 + 0xf);
  if ((DAT_ram_febd3b8b & 0x20) == 0) { DAT_ram_febd3b8b = DAT_ram_febd3b8b & 0xef; }
  else { DAT_ram_febd3b8b = DAT_ram_febd3b8b | 0x10; }
  thunk_FUN_ram_000eddb6();              // re-enable IRQ
  return ((DAT_ram_febd3b00 & 4) != 0) * '@';
}
```

`[C]`:
- Cells `0x43a`–`0x447` = CalGroup `0x3b` (59). This is the only function touching cell `0x440`
  or `0x441` (exhaustive literal-operand scan; grep of all 1,302 accessor call sites — one hit
  each, both inside this function).
- Buffer ordering is not sequential with EEPROM offsets (`0x440`→buf+8, `0x441`→buf+10,
  `0x442`→buf+0xb, `0x443`→buf+9; interleaved).
- The function packs/unpacks; it does not branch on the MEC value. It returns a bit from status
  byte `DAT_ram_febd3b00 & 4`.

A direct `jarl` from a 106-entry switch dispatcher (`ram:000b9c5e`, SBI dispatch ordinal `0x45`)
reaches `FUN_ram_00091938`, in a region that Ghidra's default analysis left as undefined bytes
(`VIP_EEPROM_SBI_READ_PATH_AND_DEFAULT_RESTORE.md`). The resolved read path is read-only. The
[layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md) identifies
physical-record consumers outside this accessor path via NvM handles. This static pass did not
locate the code that consumes the packed MEC buffer. `[O]`

---

## 3. 0x04C0 — CalGroup 0x44, cells 0x4b8–0x4c5

```
FUN_ram_00091f82 @ ram:00091f82   (true 0x921fe)
char FUN_ram_00091f82(int param_1)
{
  thunk_FUN_ram_000edd96();
  FUN_ram_000c8f10(0x44);                // CalGroup guard, group ID 0x44 (68)
  FUN_ram_000c8db6(0x4b8,param_1);
  FUN_ram_000c8db6(0x4b9,param_1 + 1);
  FUN_ram_000c8db6(0x4ba,param_1 + 2);
  FUN_ram_000c8db6(0x4bb,param_1 + 4);
  FUN_ram_000c8db6(0x4bc,param_1 + 6);
  FUN_ram_000c8db6(0x4bd,param_1 + 7);
  FUN_ram_000c8db6(0x4be,param_1 + 8);
  FUN_ram_000c8db6(0x4c1,param_1 + 9);
  FUN_ram_000c8db6(0x4bf,param_1 + 10);
  FUN_ram_000c8db6(0x4c0,param_1 + 0xb); // candidate 0x04C0
  FUN_ram_000c8db6(0x4c2,param_1 + 0xc);
  FUN_ram_000c8db6(0x4c3,param_1 + 0xd);
  FUN_ram_000c8db6(0x4c4,param_1 + 0xe);
  FUN_ram_000c8db6(0x4c5,param_1 + 0xf);
  if ((DAT_ram_febd3b8d & 8) == 0) { DAT_ram_febd3b8d = DAT_ram_febd3b8d & 0xfb; }
  else { DAT_ram_febd3b8d = DAT_ram_febd3b8d | 4; }
  thunk_FUN_ram_000eddb6();
  return ((DAT_ram_febd3b01 & 2) != 0) * '@';
}
```

`[C]`:
- Code references `0x04C0`, with the same 14-byte marker/data form and interleaved layout as the MEC
  block, under a different CalGroup ID (`0x44` vs `0x3b`) and different status bytes
  (`DAT_ram_febd3b8d`/`DAT_ram_febd3b01` vs `DAT_ram_febd3b8b`/`DAT_ram_febd3b00`). Distinct
  CalGroup from the MEC.
- No statically-resolved callers. What `0x04C0` gates: `[O]`. The `[IPC_S]` strings
  (`ram:0001adfe`–`0001be06`) are in a different region from this handler (`ram:00091f82`); no
  code link found.

---

## 4. 0x04A0 — no genuine reference

Exhaustive scalar scan: one hit for `0x4a0` as an absolute address, plus one as a struct-relative
store offset:

```
ram:00074ec2  ld.hu 0x4a0[r10],r0     ; inside FUN_ram_00074d56
ram:000e2030  st.b r10,0x4a0[r29]     ; inside FUN_ram_000ba2ec (r29 = frame/struct base;
                                        companion hit st.b r12,0x440[r29] in same function)
```

`FUN_ram_00074d56` is a message/service dispatcher (first param byte checked against `{0,1,2,0x2f}`,
builds a fixed 8-byte-header service record); `0x4a0[r10]` is an offset within that local record,
not EEPROM `0x04A0`. Caller `FUN_ram_000755a8` builds a 14-byte local record containing bytes
`0x80`/`0x81` (not `0xA80`/`0xA81`). `[C]` negative: no genuine EEPROM-offset reference to `0x04A0`.

---

## 5. 0x0A40, 0x0A80/0x0A81, 0x0BE0 — no code reference

Two methods agree:
1. Exhaustive instruction operand scan of `vip_app.bin` and `vip_boot.bin` for `0x0A40`, `0x0A80`,
   `0x0A81`, `0x0BE0`: zero hits in either binary.
2. Every literal cell-ID passed to `FUN_ram_000c8db6` (1,302 sites / 1,050 distinct, `0x1e`–`0xe20`):
   none of the four values appear.

Real CalGroup blocks flanking each gap:

| Region | Real cell IDs (CalGroup) | Gap to target |
|---|---|---|
| below `0x0A40` | `0xa26` (`FUN_ram_00093cd0`) | next real cell `0xa5e`; `0xa40` in the gap |
| around `0x0A80`/`0x0A81` | `0xa5e` … `0xabd–0xac1` (CalGroup `0x9b`, `FUN_ram_00093e42`) | `0xa80`/`0xa81` in the gap |
| around `0x0BE0` | `0xaf7–0xb00`, `0xb40–0xb44`, `0xb5c`, `0xb71–0xb74`, `0xbdd` | `0xbe0` past last real cell `0xbdd` |

```
FUN_ram_00093e42 @ ram:00093e42   (true 0x940be)
char FUN_ram_00093e42(int param_1)
{
  thunk_FUN_ram_000edd96();
  FUN_ram_000c8f10(0x9b);
  FUN_ram_000c8db6(0xabd,param_1 + 6);
  FUN_ram_000c8db6(0xabe,param_1 + 4);
  FUN_ram_000c8db6(0xabf,param_1 + 7);
  FUN_ram_000c8db6(0xac0,param_1);
  FUN_ram_000c8db6(0xac1,param_1 + 2);
  ...
}
```

`[C]` negative: the confirmed EEPROM-cell mechanism does not read or write `0x0A40`, `0x0A80`,
`0x0A81`, `0x0BE0`, and they do not appear as literal addresses in either binary.
This analysis does not establish whether a non-code-generated mechanism (bulk/page read with
runtime-computed offset) validates the diagnostic-state record, whether a component outside these
binaries validates it, or whether this build leaves it unused. `[O]`

---

## 6. PROTOKEY/seed strings

`strings` on part `86331656` (matching `vip_app.bin`), all present verbatim `[C]`:

```
[PROTOKEY] No Seed %d received or cached
[PROTOKEY] Seed %d taken from GMLAN
[PROTOKEY] Seed %d taken from cache
[PROTOKEY] In GetSeed for Seed %d release failed for Bis_Seed_Cache_Lock
[PROTOKEY] Cache Seed %d failed checksum calculation, zeroing cache
[PROTOKEY] In GetSeed for Seed %d lock of Bis_Seed_Cache_Lock failed with code %d
[PROTOKEY] Receives invalid seed [%d] from BCM
[PROTOKEY] Updated cache for seed %d
[PROTOKEY] Bis_Seed_Cache_Lock release failed for seed %d update
[PROTOKEY] Bis_Seed_Cache_Lock lock for seed %d update failed with code %d
[PROTOKEY] ICUSB module enabled / disabled
[OTA_DIAG] Get Seed request failed / successful
[OTA_DIAG] Invalid Challenge length
[OTA_DIAG] Invalid subfunction received with the security Access request
[J6_CDD] J6_prv_ProtoKey:Protokey transmit to SoC Failed. SERIAL_IPC_PROTO_KEY_CHANNEL not available
[J6_CDD]  unknown security Access request received, hence not processed
```

The `%d` seed-number parameter indicates that a numeric seed/slot ID parameterizes the PROTOKEY
GetSeed/seed-cache (multi-slot cache). `[C]`

`getReferencesTo()` on each string address returns zero cross-references; an operand scan also
finds zero. The traced function `FUN_ram_000ecb08`/`FUN_ram_000ecb30` (§7) shows the logger is
ID-indexed, not string-pointer-indexed (`thunk_FUN_ram_000f2406(0xd8, ...)` passes an integer ID,
not the string address). No decompiled code links the SBI CalGroup (`0x3b`) to the seed-cache
mechanism. `[O]`

---

## 7. 0xecd84 — generic RTOS mutex primitive

```c
uint FUN_000ecd84(undefined4 param_1)
{
  uint uVar1; undefined4 local_24 [6];
  uVar1 = FUN_000f5cb8();
  if (uVar1 != 0) { local_24[0] = param_1; thunk_FUN_000f2682(0xd8,uVar1,local_24); }
  return uVar1 & 0xff;
}
```

Same pattern, constant `0xd8`, at `FUN_ram_000ecb08`; paired counterpart `FUN_ram_000ecb30`
(constant `0xd9`), called as an acquire/release pair around a critical section:

```c
FUN_ram_000ecb08(uint param_1)  // acquire; logs 0xd8 on failure
{ uVar1 = FUN_ram_000f5a3c(); if (uVar1 != 0) thunk_FUN_ram_000f2406(0xd8,uVar1,local_24); return uVar1 & 0xff; }

FUN_ram_000ecb30(uint param_1)  // release; logs 0xd9 on failure
{ uVar1 = FUN_ram_000f5bae(); if (uVar1 != 0) thunk_FUN_ram_000f2406(0xd9,uVar1,local_24); return uVar1 & 0xff; }
```

Both take a small integer (mutex/semaphore ID; `0x10`, `0x12`). Caller `FUN_ram_000a6524` uses the
pair to guard an amplifier MUTE-event state machine (called from `FUN_ram_000543fc`, sibling string
`s__EXT_DID__Amp_manager_MUTE_Event`):

```c
FUN_ram_000a6524(uint param_1, byte param_2)
{ ...
  FUN_ram_000ecb08(0x10);   // lock mutex 0x10
  ... /* amp-mute state flags */ ...
  FUN_ram_000ecb30(0x10);   // unlock mutex 0x10
  ... }
```

`[C]`: `0xecd84` (and sibling instances) is a generic RTOS mutex acquire wrapper, reused across
subsystems (confirmed in audio-amp-mute logic); not part of a seed/PROTOKEY/security validation
chain. Call sites: 411 (`0xecd84`), 428 (`0xecdac`); Ghidra get_function_xrefs on VIP_APP sha256
dbdbb9da.

---

## 8. vip_boot.bin

Instruction scan of `vip_boot_proj`/`vip_boot.bin` for all 8 target addresses: 2 raw hits, both
`st.w r2,0x440[ep]` (element-pointer-relative local store, same false-positive pattern as §4). No
`SEED`/`PROTOKEY`/`ICUSB`/`SBI` strings as Ghidra-typed data. `[C]` negative: none of the 8 target
addresses, nor the seed/MEC logic, appear in `vip_boot.bin` via the instruction scan.

---

## 9. Summary map

| EEPROM offset | Code reference | Mapping | Status |
|---|---|---|---|
| `0x0440` (MEC marker) | CalGroup `0x3b`, cells `0x43a–0x447`; Y175 `FUN_00091AEC` (file `85759599` @ `0xBA316`) | Dispatcher-A read/validate; marker framing | `[C]` |
| `0x0441` (MEC data) | same block | Dispatcher-A read/validate; `0xFF` yields non-zero MEC and permits ADB without the GM client | `[C]` |
| `0x04A0` | one false positive (struct-relative offset) | Not established | `[C]` negative |
| `0x04C0` | CalGroup `0x44`, cells `0x4b8–0x4c5`; Y175 `FUN_00092136` (file `85759599` @ `0xBA05E`) | Dispatcher-A read/validate; meaning unknown | `[C]` real / `[O]` meaning |
| `0x0A40` | none | Not established | `[C]` negative |
| `0x0A80` (diag-state marker) | none | Not established via this mechanism | `[C]` negative |
| `0x0A81` (diag-state data) | none | Not established via this mechanism | `[C]` negative |
| `0x0BE0` | none | Not established | `[C]` negative |

The CalGroup/accessor level isolates the MEC storage: no other CalGroup shares cells
`0x43a–0x447`, and no other code references cell `0x440`/`0x441`. This static pass did not reach the code that consumes the MEC buffer; this analysis neither confirms nor rules out a second
consumer. `[O]`

No code evidence supports a `0x0A00`/`0x0B00` base-address framing, a calibration-file mechanism,
or a stub validator for cells `0x04A0`, `0x04C0`, `0x0A40`, or `0x0BE0`. `[C]` negative
