# VIP Firmware Y175 / Y177 / Y181 Comparison

**Purpose:** This doc gives a binary diff of the Harman VIP (Renesas RH850) application across
three GM builds, and the security posture of its validation function.

Companion doc `VIP_CONTROL_ANALYSIS.txt` covers the broader EEPROM/board/DPS attack surface
(8 KB EEPROM map, CRC-not-enforced-at-boot, framing bytes, world-accessible `/dev/i2c`,
IS25LP016 SPI flash, ECUID/MEC/SBAT, DPS limits). The team cross-checked EEPROM bypass values
against the shipped bins: `0x0441`/`0x0A81` value→`0xFF`, `0x0B41` value→`0x01`. The framing byte
does not always become `5A`. Stock keeps `C3 00 C3` @0x440 and `FF FF FF` @0x0A80, and a
reflashed/initialized bin shows `F0 00 F0` @0x0A80. The bypass state is `5A FF 5A FF` at both
0x440 and 0x0A80 (confirmed: external stock and ADB-enabled EEPROM dumps, xxd). The bypass
signal is the value byte 0x441/0xA81 → 0xFF, located by offset, not the framing value.

---

## Executive Summary

All three VIP_APP builds — **Y175, Y177, and Y181** — contain the **same fully-implemented**
~906-byte security validation function. **No stub exists in any build**. The VIP firmware is
**not** the mechanism for permissive SELinux on a Y177 unit.

Stock Y177 runs enforcing. Its `system/bin/init` is byte-identical to Y175's and Y181's init, and
it forces enforcing mode on a `user` build (`ALLOW_PERMISSIVE_SELINUX=0`). It ignores the
`androidboot.selinux=permissive` cmdline (see `../security/KERNEL_CVE_ANALYSIS.txt` Appendix E.8).
Init decides SELinux mode OS-side, not the EEPROM or the VIP. The shipped **Y175** `/system` is
a `user`/`release-keys` build whose init forces enforcing mode despite an
`androidboot.selinux=permissive` boot cmdline (see
`../gm_aaos/.../analysis/Y175_OS_PARTITION_INVESTIGATION_AUG2026.md`). The permissive cmdline
alone does not yield a permissive runtime.

---

## 1. Firmware Overview

| Property | Y175 | Y177 | Y181 |
|----------|------|------|------|
| **Part / File** | 85759599 | 86283151 | 86331656 |
| **Size** | 1,934,214 B | 1,934,214 B | 1,934,214 B |
| **Build Date** | 24Apr23-2202 | 25Feb28-0330 | 25Jun19-2209 |
| **VIP App Version** | 2B.175.1.5 | — | 2B.B5.01.01 (live moduleinfo, 2026-11-12) |
| **SHA-256** | d729fa4b…dd1ad239 | ed2bdff7…f81144aa | dbdbb9da…e0f87acc |

**VIP_BOOT (85056831) is byte-identical across all three** (sha256 `2792ac3a4e7d…c27f746b`).

**Y181 reconstruction.** The matching APP container maps file offset `0x586` at ROM address
`0x28000`. Reset enters at `0x28200` and branches to `0x10DBEC`. Convert its runtime addresses
with `file offset = address - 0x28000 + 0x586`. The VIP_APP Ghidra project independently verifies
the APP reset target `0x28200`→`0x10DBEC` (SHA-256 `dbdbb9da…e0f87acc`). `read_memory`
at file `0x786` (= ROM `0x28200`) shows a `JR disp32` (`e0 02 ec 59 0e 00`, disp32 `0x000E59EC`).
It reaches file `0xE6172` = ROM `0x10DBEC`. The `0x586` / `0x28000` / `0x28200` triple shared with
the BOOT UPDATER view is the common VIP container layout (same ROM base and first-record offset).
It is not a transcription from the BOOT map. The BOOT UPDATER reset instead branches to `0x46426`, and
`cmp VIP_APP VIP_BOOT` diverges at byte 11. The V850E3V5 analysis decompiled 6,261
candidates, and 380 of those produced warnings; candidate counts are specific to the decoder and
discovery method. The separate
[boot file map](VIP_BOOT_FILE_MAP_85056831.md#embedded-bootloader-and-updater) gives the mappings
for both BOOT components.

**Live Y181 confirmation (owner's bench radio `W231E-Y181.3.2-SIHM22B-499.3`):**
`/update_cache/update/moduleinfo` lists `MODULE_ID_VIP_APP` part **86331656**, DLS CN,
`2B.B5.01.01 Build date: 25Jun19-2209 Image name: appl` (matches the Y181 column: part and build
date). It also lists `MODULE_ID_VIP_BOOT` part **85056831**, DLS AA,
`B2.9C.01.01 Build date: 23Jul28-1212 Image name: bolo` (same Bolo string that the Y175 VIP log
prints; the team did not recompute the hash itself against the live module) [read]. `ghs.log`
shows `VipBootCycle: 0x31e..0x339` and a populated power-state log
(`NormalInit -> FullOperationStartup -> InfotainmentActive -> ... -> BackgroundSleepTimeout -> Shutdown`).
This shows that the validation-function-bearing image is the one that runs on this unit [inferred
from part/build match; function bytes not re-read live].

---

## 2. Security Validation Function — FULL in all three builds

`pyghidra` 3.1.0 opened each raw image (`BinaryLoader`, load base `0x0`, `analyze=False`). It
linear-disassembled the routine, its two callers-in-context, and its three named callees in all
three revisions. It used the RH850 SLEIGH module (`RH850:LE:32:default`). Every instruction below
is a live decode.

### Security-function presence (Y175/Y177/Y181)

| Build | Function entry | Body size | State |
|-------|----------------|-----------|-------|
| Y175 | `0xb6708` | ~906 bytes | **FULL** |
| Y177 | `0xb67d4` | ~906 bytes | **FULL** |
| Y181 | `0xb67d0` | ~906 bytes | **FULL** |

All three share an identical prologue and the `0xFEBD3E06` flag load, and call the same
validator set (`0xecd84`, `0xb6652`, `0xaee28`). Aligned body diffs:

- Y177 `@0xb67d4` vs Y181 `@0xb67d0` — **15 / 906 bytes** differ (relocated call operands only).
- Y175 `@0xb6708` vs Y181 `@0xb67d0` — **18 / 906 bytes** differ.
- Identical entry bytes at all three: `88 07 e3 ff 06 c8 99 00 03 3d 05 45 07 4d 83 a7`, which
  the RH850 decoder resolves as:
  `prepare {r20-r29,lp},0x4,sp` · `mov r6,r25` · `zxb r25` · `sst.w r7,0x4[ep]` ·
  `sst.w r8,0x8[ep]` · `sst.w r9,0xc[ep]` · `ld.bu 0x3c[sp],r20` — a normal C-function prologue
  that saves 10 callee-saved registers + `lp` and pulls in 4 register args + 1 stack arg
  (`r20` = an 8-bit request/command code, tested later against 0–5). This is a real, fully-bodied
  dispatcher in every build, not a stub.

### Offset alignment and the shared return-0 helper

Between recompiles the code shifts: Y181's function sits at `0xb67d0`, Y177's identical function
at `0xb67d4` (+4), Y175's at `0xb6708`. A read of Y177 at the fixed `0xb67d0` lands **4 bytes
early**, on the tail of the previous function.

At `entry-4` (`0xb67cc` in Y181, `0xb67d0` in Y177, `0xb6704` in Y175) sits:

```
dispose 0x1,{r26,r27,r28,r29,lp},[lp]     ; epilogue+return of the PRECEDING function
mov 0x0,r10                                ; <- entry of an unrelated 4-byte helper
jmp [lp]                                   ;    "return 0"
```

The "4-byte stub" is **real code** — a separate, trivial, shared `return 0` utility that sits
immediately before the validator. The validator itself calls it (`jarl 0x…67cc,lp`) once near
its tail, as a "set default/success status" helper. A naive byte compare at the fixed offset shows
863/906 bytes "different" from misalignment alone. A realignment to the true entry (`0xb67d4` for
Y177) collapses that to 15/906.

### Methodology / tooling

- Three linear disassembly passes at load base `0x0`, RH850 decoder, cross-checked with
  byte-level alignment (raw-file diff, independent of the disassembler).
- Ghidra 12.1.2 ships no RH850 module by default; a dedicated **RH850 SLEIGH module**
  (`RH850:LE:32:default`, from ZEEKRZERO/Ghidra-RH850, compiled against 12.1.2) is installed
  under `Ghidra/Processors/RH850/` and used via `pyghidra`. The decodes (`prepare`, `sst.w`, `movhi`/`movea` hi/lo
  pairs, `jarl`, `sld.bu`/`sld.hu`/`sld.w` short-form loads, `cmovne`, `setfe`/`setfnh`) are
  RH850-specific encodings the V850 module would not resolve correctly.
- The +4 / +0xc8 entry shift and the full-function-in-all-builds result hold at the raw byte
  level as well (the 15/906 and 18/906 aligned diffs above), independent of the disassembler.

### Callers

`0xb6b06` and `0xb6e82` (Y181 addressing) are **not** external call sites into the validator's
entry point (`0xb67d0`). Both are the instruction immediately after a `jarl` to the small
`return 0` helper at `entry-4` (`0xb67cc`):

- `0xb6b02: jarl 0x000b67cc,lp` → return lands at `0xb6b06`, **inside the validator's own body**
  (near its tail, storing `r10` into a status-struct field at `0xc[r29]`).
- `0xb6e7e: jarl 0x000b67cc,lp` → return lands at `0xb6e82`, inside a **structurally
  near-identical sibling function** starting around `0xb6bd0` that repeats the same
  bitmask-completeness-check / status-write pattern seen at the validator's tail.

The two "caller" addresses are self-references to the shared `return 0` helper. No outer
function invokes the validator here.

### Delta classification — every differing byte is a relocation, not a logic change

Each differing byte (raw file diff, aligned to each build's true entry) maps back to the RH850
instruction it falls inside. The team classified each as a **relocated call/data operand** or a
**genuine instruction/constant/logic change**.

**Y177 vs Y181 — 15/15 bytes are relocated call operands, 0 genuine changes:**

| # | Offset(s) | Y181 addr | Instruction (both builds) | Classification |
|---|-----------|-----------|----------------------------|-----------------|
| 1–15 | 60,268,280,342,354,402,410,418,430,438,570,708,720,874,886 | `0xb680c`…`0xb6b46` | `jarl 0x000ecd84,lp` or `jarl 0x000ecdac,lp` (low byte of the 22-bit PC-relative call displacement) | **Relocated call operand.** Same two callees (trace-enter/trace-exit, §3.3) at the same absolute addresses in both builds; only the caller-side instruction address shifted by the function's `+4` entry offset, so the PC-relative displacement's low byte drops by exactly `4` at every one of the 15 sites. No mnemonic, register, or tag-argument differs. |

Every one of the 15 differing bytes is a `jarl` operand low byte. **Tally: 15 relocated / 0 logic.**

**Y175 vs Y181 — 18 bytes across 17 instructions; 15 relocated call operands + 2 relocated data-address operands, 0 genuine changes:**

| Category | Count (instructions) | Bytes | Example |
|----------|----------------------|-------|---------|
| Relocated call operand (`jarl`) | 15 | 15 | `jarl 0x000eccb4,lp` (Y175) vs `jarl 0x000ecd84,lp` (Y181) — same trace-enter callee, callee itself relocated between the Y175→Y181 span (tag args identical at each site) |
| Relocated data-address operand (`mov <imm32>,reg`) | 2 | 3 (one 2-byte cluster) | `mov 0xfebe71dc,r29` (Y175) vs `mov 0xfebe71e4,r29` (Y181) — same struct, `+0x2f` field, same `cmp 0x1` test, base address moved 8 bytes; `mov 0x715b0,r8` (Y175) vs `mov 0x71600,r8` (Y181) — same table-index-and-load sequence, base moved `0x50` bytes |
| Genuine instruction/constant/logic change | 0 | 0 | none found |

**Tally: 17/17 differing instructions are address relocations (15 call-operand + 2 data-operand); 0/17 are logic changes.** The two flag addresses central to §3.1 (`0xFEBD3E06`, `0xFEBD4DA0`, `0xFEBD4D9C`, `0xFEBDA50E`) are **not** among the relocated operands in either diff. They are byte-identical in all three builds. The `0xFEBE71xx` struct and `0x71xxx` table bases, by contrast, drifted with the rest of the binary's data layout.

---

## 3. What the validation function actually gates

The function loads a flag from `0xFEBD3E06` and branches on seed/security polarity. This is the
**ADB / seed-auth gate** described (and CAN-corroborated) in `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`
and `VIP_CONTROL_ANALYSIS.txt`. "EEPROM/seed → ADB gate" and "ramdisk/init → SELinux mode" are
**separate** mechanisms. This function does not drive SELinux mode (OS-side, § Executive Summary).

### 3.1 Verdict: does this routine read/branch on a firmware-version value? — **NO**

The full linear disassembly covers all ~906 bytes in all three revisions, plus the routine's two
callers-in-context and its three named callees. It turns up **no comparison against a
build-number/version constant**. Every `cmp`/`andi`/branch in the function is one of four kinds
(Y181/`0xb67d0` addressing):

1. **Two single-byte security/seed flags, tested for equality to `1`, never for ordering:**
   - `movhi -0x143,r0,r9 ; ld.bu 0x3e06[r9],r9` (`0xb67ec`–`0xb67f0`) → byte at **`0xFEBD3E06`**,
     then `cmp 0x1,r9`. This byte address, and the `movhi -0x143` (→hi16 `0xfebd`) encoding that
     produces it, is **byte-identical across Y175/Y177/Y181** — not in either diff list.
   - `mov 0xfebe71e4,r29 ; ld.bu 0x2f[r29],r8` (Y181) → byte at `0xFEBE7213`, then `cmp 0x1,r8`.
     (Y175 reads the equivalent field at `0xFEBE720B` — a relocated struct base, same `+0x2f`
     field offset, same `cmp 0x1` test, not a different check.)
   - A companion status byte at a `0xFEBD3E04`-based struct (`r24`), touched via
     `ld.bu`/`st.b` at small fixed offsets (`0xa`, `0xe`, `0xf`, `0x10`, `0x2b`, `0x2c`) —
     `ld.bu`+`cmp`-against-small-constant, no ordinal test.
2. **An 8-bit request/command code** (`r20`, loaded from `0x3c[sp]` in the prologue), dispatched
   with `cmp 0x1/0x3/0x4/0x5,r20` + `bc`/`bnc`/`be`/`bne` — a `switch(cmd)` over values `0..5`,
   not a version.
3. **A completeness/bitmask check**, at the routine's tail (`0xb6b06`–`0xb6b20`):
   `movhi -0x143,r0,r7 ; ld.w 0x4da0[r7],r7` loads the 32-bit word at **`0xFEBD4DA0`**, then
   `mov 0x7ffff,r13 ; and r13,r7 ; cmp r13,r7 ; setfe r18` — AND the word with mask `0x7FFFF`
   and test **equality** to the same mask. This is the idiom for "are all 19 low bits set"
   (an all-permissions/all-features-enabled test), not a version-floor check.
4. **Small enumerated tag values** (`0x1b,0x1c,0x1d,0x1e,0x1f,0x22,0x31,0x10`, etc., loaded via
   `movea <tag>,r0,r6`) passed as arguments into the trace-wrapper calls (`0xecd84`/`0xecdac`,
   §3.3) and the table-reset helper (`0xaee28`) — log/state-phase IDs and reset codes, confirmed
   when the team walked into those callees (§3.3), not version data.

No instruction loads a 16- or 32-bit value and compares it with `bgt`/`bge`/`blt`/`ble` ordinal
logic. No address touched by the routine (`0xFEBD3E06`, `0xFEBD3E04`-struct, `0xFEBE71E4`+`0x2f`,
`0xFEBD4DA0`, `0xFEBD4D9C`, `0xFEBDA50E`, `0xFEBD38EA`) decodes as a build-number field. It is not
a version-floor check.

### 3.2 Return value and callers

The routine returns its status via `r10` (RH850's first return register). It also writes an
output status byte through pointer arguments (`r26`, `r27` — `st.b r0/r9/…,0x0[r26]` / `[r27]` at
every exit path, with values `0` = success, `0xa` = a specific error class, plus tag bytes
`0x22`/`0x31` for two other error paths). The routine calls the shared `return 0` helper at `entry-4` (§2) once
near the tail, and stores its `r10=0` result into a status-struct field. This is a
default/success sub-status; it does not gate entry.

### 3.3 The three named callees

- **`0xecd84` / `0xecdac`** — a matched **trace-enter / trace-exit** pair. Each is a thin
  wrapper: `prepare {r28,r29,lp},0x6` → call a lower-level record primitive (`0xf5cb8` for the
  "enter" wrapper, `0xf5e2a` for the "exit" wrapper) with the tag in `r6` → on non-zero
  (failure) return, format and emit a diagnostic via `0xec4be` with a fixed message-ID (`0xd8`
  enter-fail / `0xd9` exit-fail) → `dispose`. This is instrumentation/state-phase logging, not
  security logic.
- **`0xb6652`** — a small **input-range classifier/normalizer**: `zxb r6` then range-checks the
  byte against `0xff` (sentinel), `[1,10]` (→ return `input+3`), and `[0xf5,0xfe]`/`[-11,-2]`
  (→ return `input+9`); falls through to `jmp [lp]` otherwise. Its neighbors at `0xb6680` /
  `0xb6690` (reached from the same call cluster) do `cmp`-against-fixed-constant capability-bit
  tests against a small table at `0xFEBD71E0`/`0xFEBD71ED`. This is all enumerated-value logic;
  it is not version data.
- **`0xaee28`** — a **table/session-state reset utility**, dispatched by a small integer code in
  `r6` (checked against `0x10`/`0x12`/`0x13`-ish offsets). For the `0x10` case (the one the
  validator invokes), it zeroes a 65-byte array at `0xFEBDA50E` and a 32-entry × 4-byte array at
  `0xFEBD4F20` — the same `0xFEBDA50E` table that the validator populates elsewhere in its body
  (`mov 0xfebda50e,r15` + byte-copy loop). This is a "clear the session/permission table before
  repopulating (or on error)" helper. It is called on both a success path and several error paths.

---

## 4. Binary differences summary

| Pair | Bytes different | Note |
|------|-----------------|------|
| Y177 vs Y181 | 549,518 (28.4%) | mostly recompilation address/offset churn, not logic |
| Y175 vs Y177 | 762,492 | same — large shifted regions |
| Y175 vs Y181 | 760,594 | same |

The aligned function-body diffs (§2) are the meaningful signal: the security function is the
**same source recompiled**, not a semantic change, across the full Y175→Y181 span. The check
stayed present and full continuously from Y175 (Apr 2024) through Y181 (Jun 2025).

---

## 5. EEPROM address references (identical across builds)

| Pattern | Addresses found | Purpose |
|---------|-----------------|---------|
| 0x0440 | 0x248aa, 0x24b26 | Marker address of the MEC record in the Y181 storage map |
| 0x0A80 | 0x24b9e | Marker address of a separate diagnostic-state record in the Y181 storage map |
| 0x0B40 | 0x24c22 | CalGroup record base. The Y175 accessor trace identifies `0x0B41` as a member of CalGroup `0xA3`. |

---

## 6. Key strings (identical across builds)

| Address | String |
|---------|--------|
| 0x7c1a | `[AME_DIAG] ICUSB enabled and both key are provisioned.` |
| 0x7cf6 | `[AME_DIAG] ICUSB not enabled.` |
| 0xaf46 | `[PROTOKEY] ICUSB module disabled` |
| 0xaf6a | `[PROTOKEY] ICUSB module enabled` |
| 0x1658e | `[J6_CDD] J6_prv_ProtoKey:Protokey transmitted to SoC, status is %d` |

No `SELinux` / `permissive` / `enforce` strings exist anywhere in the VIP MCU image. This is
another indication that the VIP side does not decide SELinux mode.

---

## 7. VIP-to-SoC communication path

```
VIP reads EEPROM → PROTOKEY module → J6_CDD module → Serial IPC → SoC
ProtoKey data transmitted via SERIAL_IPC_PROTO_KEY_CHANNEL
```

This IPC path is unchanged across builds. The ProtoKey communicates seed/auth state. It does not
carry a "set SELinux permissive" instruction (no such string/logic on VIP).

---

## 8. Hardware architecture

### VIP MCU (Renesas RH850)

| Component | Location | Size |
|-----------|----------|------|
| VIP_BOOT | RH850 Internal Flash | ~128KB (byte-identical Y175/Y177/Y181) |
| VIP_APP | RH850 Internal Flash | ~1.9MB |
| Configuration Data | External M24C64 EEPROM | 8KB |

```
RH850 INTERNAL FLASH
├── VIP_BOOT: signature validation, flash routines, recovery
└── VIP_APP:  PROTOKEY · J6_CDD · ICUSB · security validation (FULL in all builds)

EXTERNAL M24C64 EEPROM
  0x0440 MEC record · 0x0A80 diagnostic-state record · 0x0B40 CalGroup 0xA3 · 0x05C0 VIN record
  [full map in EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md]
```

---

## 9. Downgrade / upgrade behavior

| Scenario | Result |
|----------|--------|
| Y181 Android + Y177/Y175 VIP substitution | Gated by manifest `.mnf` SHA-256 + `.smd` signature |

Downgrade/reinstall boot outcomes: see [## Unverified](#unverified).

Because the VIP security function is identical across builds, a swap to an older VIP_APP would
not re-open a SELinux bypass. There is nothing to revert to.

---

## Conclusion

The VIP security validation function is **fully implemented and materially identical in Y175,
Y177, and Y181**; no stub exists in any build. Stock Y177 runs enforcing (byte-identical init).
The OS side decides SELinux mode, not the VIP or the EEPROM/seed ADB gate. The Android-side
init scripts and `gm_protokey` binary are identical across versions.

## Unverified

- Validator's own external caller(s) across the wider VIP_APP image — needs: a `jarl`-operand search for the entry address (`0xb67d0`/`0xb67d4`/`0xb6708`) over the full image.
- Why the `0xFEBE71xx` struct and the `0x715b0`/`0x71600` table base moved between Y175 and Y181 while the `0xFEBD3Exx`/`0xFEBD4Dxx` block did not — needs: data-layout/linker-map trace.
- Y181 → Y177 full-package downgrade BLOCKED by the GHS `misc` rollback counter; Y181 → Y181 reinstall allowed — needs: the 2026-08-17 bench recovery/update-engine log of the failed downgrade and A/B fallback (not on disk). The GHS rollback counter in `misc` and `rollback_index=0` in both vbmeta images are evidenced (`platform/boot_chain.md`); the boot outcomes are not.

---

## Related documents

- `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` — EEPROM map + the 0xb67d0 validator's ADB/seed behavior
- `VIP_CONTROL_ANALYSIS.txt` — broader EEPROM/board/DPS surface
- `../security/KERNEL_CVE_ANALYSIS.txt` (Appendix E.8) — byte-identical enforcing init across builds
- `../gm_aaos/2024_Silverado_ICE/analysis/Y175_OS_PARTITION_INVESTIGATION_AUG2026.md` — Y175 shipped SELinux/adb posture
