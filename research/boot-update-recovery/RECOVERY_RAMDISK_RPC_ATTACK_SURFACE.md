# `ota_update` RPC Attack Surface

**Scope:** this is the RE map of the RPC protocol between the Android recovery-side updater and the GHS
`ota_update` INTEGRITY partition. It covers opcodes, parameter-validation gaps, error handling, state-machine
assumptions, and the input-validation fuzz surface.
[GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) (GBUR) is primary for binary
provenance and the verified ELK IPC/HECI path. This doc is primary for the opcode table, the parameter-validation-gaps
table, and the fuzz surface, which GBUR does not restate.

**Corpus:** `gminfo_resources/` static artifacts.
**Evidence tags:** `[C]` confirmed · `[I]` inferred · `[U]` unknown.

---

## 0. Scope and canonical evidence

This document owns the RPC/schema hypotheses and their confirmed/inferred/unknown labels. GBUR holds
the current binary provenance, the verified ELK IPC/HECI path, and the recovery behavior. A complete
guest-to-host RPC schema is unproven. The hypotheses below are not demonstrated vulnerabilities.

---

## 1. Channel topology (what talks to `ota_update`)

```
 ANDROID GUEST (recovery / gm_update_engine / rb_ua / Edify updater)
   │  gmext.write_emmc_image / extract_emmc_image / extract_logical_partition
   │  gmext.update_ecu / switch_slot / update_dynamic_partition_config
   ▼
 /dev/ghs/ota-isys        ← ghs LIP kernel shim; marshals guest calls into INTEGRITY IPC
   │   (ioctl dispatch table UNKNOWN — libghs_lip.so not reverse-engineered) [U]
   ▼
 INTEGRITY IPC:  ConnToVMM_OTA (data plane)  +  ConnToVMM_OTA_Control (control plane)  [C]
   │                                            ConnToOTA / ConnToOTA_OTA / ConnToOTA_OTA_Control
   ▼
 OTA_InitialTask  (the `ota_update` partition)                                          [C]
   ├── OtaUpdateBootArgsIod   → writes kernel/boot args for the guest                   [C]
   ├── OtaUpdateToHeciIod     → Intel CSE/ME + ABL firmware update over HECI            [C]
   ├── ConnToOTA_BootELK / ConnToLifecycle_BootELK  → ELK emergency-kernel command path [C]
   ├── ConnToEMMC / IodToEMMC → eMMC (misc / staging) access                            [C]
   └── ConnToCalibrations, ConnToTEE_Router, ConnToVMM_TextLog, Audit_*                 [C]
```

There are two planes: data (`ConnToVMM_OTA`) and control (`ConnToVMM_OTA_Control`). The task owns the HECI
path to the Intel CSE and the ABL update. `ota_update` brokers guest OTA calls into firmware-engine
actions. The `gmext.update_ecu` naming alone does not prove an external VIP UDS/CAN route. Each module
must establish its own downstream transport for peripheral updates.

The tested VIP-application CAN path rejected the stock SXM file (`PEC000A`) and a module1C
calibration-header-gate probe (`PEC000F`). Its header parser accepts only calibration IDs `02`–`0F`.
The mounted Y175 `swu_update_sxm` export returns `0B` without a write call. Owner:
[`platform/ota_programming_roles.md`](../../platform/ota_programming_roles.md).

---

## 2. Command opcodes

No opcode enumeration table is directly recoverable from the available strings. The analysis disassembled and decompiled `.ota_update.text`
(71,451 B). CFG-driven discovery from the entry point found 37
functions (generic C-runtime boilerplate). A byte-level sweep found 576 more functions (614 total, decompiled to
18,041 lines of C). The decompiled corpus has zero references to the address range of `.ota_update.rodata`
or to its string addresses (`0xdf60e8`, `0xdf610d`, `0xdf74d2`, `0xdf75e2`, `0xdf7793`). This is a cross-validated
negative result (the same pattern occurs in `.vmm1.text`, see
[`VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md`](../security/VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md)). The
dispatch table is not in `.text`/`.rodata`. `.ota_update.data` (700 B) is not yet dumped (see
[Unverified](#unverified)).

**2.1 The `ota-isys` command frame is length-prefixed / opcode-dispatched [I].**
Ingress-validation strings implying a length field:
- `"Bad command length for OTA command."`  (`ghs_str.txt:38092`)
- `"RPC channel error: %d"`                (`ghs_str.txt:38093`)
A "command length" that can be bad implies `{ opcode/cmd-id, length, payload }` framing, with a dispatch
on the id. The id space is `[U]`.

**2.2 Downstream HECI/CSE sub-commands `ota_update` issues (opcodes on the CSE/ABL side) [C].**
From `.ota_update.rodata` (`ghs_str.txt:38115-38146`):

| Sub-command (HECI/CSE) | Evidence string |
|---|---|
| **ABL update** | `Failed to send ABL update command` / `ABL update command failed: %d` / `ABL update command returned invalid length: %d` |
| **CSE prepare update** | `Failed to send HECI command to prepare CSE update` / `CSE prepare update HECI command failed: %d` / `CSE did not enter prepare update mode` |
| **CSE clear data** | `Failed to send HECI command to clear CSE data` / `CSE clear data HECI command failed: %d` / `CSE clear data HECI command accepted` |
| **GET ATTKB SIZE** | `Failed to send GET ATTKB SIZE HECI command` |
| **GET ATTKB** | `Failed to send GET ATTKB HECI command` (attestation key blob; `attkb_magic_file`, `ghs_str.txt:40679`) |
| HECI transport primitives | connect / disconnect / get-client-properties / read-property / enumeration (`38120-38132`) |

**2.3 ELK / ABL-prompt alternate command path [C].** The symbols `BootELKSendAblUserCommand` and
`BootELKWaitForRespSent` (`ghs_analysis.txt:291-292`), plus `ConnToOTA_BootELK`, show this. `ota_update` can drive
the ABL "user command" prompt. The rodata carries the ABL prompt banner (`Booted from ABL prompt.`,
`gm_part_number=`, `ABL.version=`, `ABL.secureboot=`, `ghs_str.txt:38155-38166`). This is a second
command surface into the bootloader, outside normal OTA framing (§6). The catalog lists it as attack vector #4,
"ELK via VIP J6_CDD → HECI → ABL", and notes that ELK bypasses AVB and GHS misc rollback
(`research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`, `research/security/UNTRIED_ATTACK_VECTORS.md`).

**2.4 Guest-side high-level verbs = the Edify `gmext.*` verbs [C]** (what the recovery updater
invokes; they descend into the ota-isys path). From the Y181 `.mnf`:

| Verb | Action |
|---|---|
| `gmext.write_emmc_image(mod, pn, /dev/block/by-name/X)` | raw write image → eMMC partition |
| `gmext.extract_emmc_image(mod, pn, dev)` | extract raw image → partition |
| `gmext.extract_logical_partition(mod, pn, name)` | write dynamic/super sub-partition |
| `gmext.update_ecu(mod, pn)` | target-specific update; transport requires tracing |
| `gmext.switch_slot()` | flip active A/B slot |
| `gmext.update_dynamic_partition_config()` | rewrite super partition table |
| `gmext.show_progress()` | progress UI |

**2.5 `/dev/ghs/ota-isys` ioctl numbers are UNKNOWN [U].** The repo probe notes that the ioctls are guesses
(`_IOR('g', 0x01-0x02, int)`). Recovering the dispatch table requires RE of the GHS LIP kernel module `/system/lib64/libghs_lip.so`
(`research/security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md#unverified`).

---

## 3. Parameter validation gaps

The RPC layer does almost no semantic validation; the enforcing gates are at boot time.

| Field / object | Validation present | Gap |
|---|---|---|
| **OTA command length** | length sanity check → `Bad command length for OTA command.` [C] | Length guard only; no evidence of per-field bounds/type checks on the payload after length passes. [I] |
| **Partition / image size** | none at write time — writes are raw (system 3.0 GB, product 2.5 GB, vendor 445 MB) [C] | Write phase is version-blind; the `version check disabled` manifest flag is honored. No size/hash/signature check during the write RPC. |
| **CRC / A/B metadata** | CRC32 only, no signature → `VMM: Warning: A/B metatdata CRC failure!` [C] | Metadata = `{magic, version, slot_info[2], crc32}`. CRC32 recomputable after edit. Full A/B-metadata layout/weakness: [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md §3.1](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md). |
| **Slot** | `switch_slot()` is unconditional; slot suffix trusted [C] | No binding between a completed/verified write and the slot flip. Mismatch triggers a reboot (`GHS: Android and INTEGRITY slot mismatch … Rebooting`). |
| **HECI response length (egress)** | checked → `ABL update command returned invalid length`, `Invalid response length to CSE prepare/clear`, `Read more attkb bytes (%d) than expected` [C] | Defensive on replies from CSE, not on guest ingress. Parser trusts a declared length then compares. |
| **ATTKB buffer** | size guard → `ATTKB is larger (%d bytes) than data buffer (%ld bytes)`, `Attempting to read too much data from HECI`, `Not enough free space in HECI write buffer` [C] | Declared-size-vs-fixed-buffer pattern with `%d`/`%ld` width difference (§6). |
| **Package signature** | TSS / GPD Production CA on VIP_APP, HOSTOS, SYSTEM, VENDOR [C] | Enforced at package acceptance, not in the ota-isys frame. Unsigned modules (BOOT, ABL, VBMETA, PRODUCT, ACPIo, ECUs) rely on AVB / UDS. |

The guest→hypervisor OTA RPC path has no authentication within the guest. The only runtime gate on
`/dev/ghs/ota-isys` is the SELinux domain. SELinux denies the shell domain on all GHS nodes, and the
DAC on `/dev/ghs/*` is `root:root`/`system:system`
(`research/security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md#devghs-interface-observed`). The AVB signature, the GHS rollback index, the TSS package signature,
and UDS SecurityAccess all fire after the RPC, at boot verify or on the VIP.

---

## 4. Error handling

**4.1 Per-message errors (logged, non-fatal to the host).**
- Malformed frame → `Bad command length for OTA command.` (frame discarded [I]).
- Transport fault → `RPC channel error: %d`.
- HECI layer: a discrete error string plus a `%d` result per failure. These cover send failures, invalid
  connect/disconnect/property status, enumeration failure, and timeouts on `H_IG` clear, HECI reset,
  and `IS`-to-host signaling (`ghs_str.txt:38115-38146`). HECI ops are timeout-bounded. There is no evidence of
  a bounded retry counter inside `ota_update`.
- CSE state precondition failure → `CSE did not enter prepare update mode` (aborts the update leg).

**4.2 Whole-transaction failure is caught at boot, not at write.** Live downgrade test:
1. Partition writes to the inactive slot succeed (write RPC never verifies).
2. Reboot → GHS boot verify rejects the slot (AVB and/or rollback index).
3. A/B logic falls back to the original slot (tries_remaining / priority).
4. Android renders an "Update Failed" screen (by `gm_update_engine`, not GHS).
5. Operator uses the USB exit marker to return to the unchanged prior build (current marker/handler:
   [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md §4.5](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#45-known-usb-trigger-files)).

An RPC/verification failure is recoverable and non-bricking (A/B fallback). The check catches it at boot after blind
writes. There is no write-time abort. The rollback-index rejection message is `VMM: ERROR: rollback index is too
old: %lu in image, but stored is %lu`. The rollback index is stored in `misc`/vda9, independent of vbmeta.

---

## 5. State machine assumptions — re-entry, skip, replay

Two coupled state machines:
- **Android SWU:** `mIdle → mDownloadAvailable → mUpdateAvailable → mSecureUnlock → mProgramming →
  mPostProgramming → mUpdateComplete` (owner: [`platform/ota_update_stack.md`](../../platform/ota_update_stack.md)).
  `mSecureUnlock` = UDS SecurityAccess ($27) challenge.
- **GHS boot verify:** `CheckRecoveryMode → read A/B metadata → AVB (vbmeta→boot) → rollback index →
  run guest`.

| Question | Finding |
|---|---|
| Replay commands? | The ota-isys frame shows no nonce/session token in any string; writes are raw. Re-issuing the frame appears replayable within a session. [I] (no anti-replay evidence either way; needs `.text` RE). |
| Re-enter stages? | Write and verify phases are decoupled (different components, different reboots). Nothing binds verified state to a slot before `switch_slot()`. |
| Skip verification? | At the write RPC layer, verification is absent (version-blind, `version check disabled` honored). GHS boot-time AVB + rollback cannot be skipped (separate partition; confirmed hard gate — downgrade blocked live). |
| Sequencing gaps | Edify script ordering is the only sequencing for `gmext.*`; no enforced guard that a slot was fully/validly written before the flip. GHS AVB then fails → fallback. |
| CSE leg preconditions | `prepare update → (clear data) → ABL update` is gated: `CSE did not enter prepare update mode` aborts if unmet. `CSE clear data` is a data-loss operation if issued out of sequence. |
| ELK/ABL side-channel | `BootELKSendAblUserCommand` reaches the ABL prompt outside normal OTA framing and (per catalog #4) bypasses AVB + misc rollback. Its state model is separate and under-analyzed. |

---

## 6. Input-validation fuzz surface

Fields with a known guard or known gap (status tags only; no bug is demonstrated):

| Input field | Guard evidence | Status |
|---|---|---|
| `ota-isys` command-frame length | sole ingress guard `Bad command length` | guard [C]; frame layout [U]; blocked on SELinux domain for `/dev/ghs/ota-isys` + `libghs_lip.so` RE |
| ATTKB size field | `larger than data buffer` / `read more than expected`, `%d`/`%ld` width difference | guard [C] |
| A/B metadata on `misc`/vda9 | `{magic, version, crc32}` only; CRC32 recomputable | [C] (catalog #6/#8; needs offline eMMC or ota-isys write) |
| HECI reply-length fields | multiple `invalid length: %d` checks on CSE/ABL replies | guard [C]; depends on influencing the CSE response (SA-00086 / CVE-2021-0146, catalog #4) |
| Edify `.mnf` arguments | `write_emmc_image(mod, pn, dev)` device-path arg; module-id / part-number; `switch_slot` order | [C]; gated by TSS package signature except on unsigned-module legs |
| ELK/ABL user-command channel | `BootELKSendAblUserCommand`; documented to skip AVB + rollback | symbol [C]; command format [U] |
| vbmeta/boot | all AVB error paths documented and handled (fail → fallback) | [C] |

---

## 7. Summary

These guest-reachable paths have weak or absent validation: the `ota-isys` command framing (length check only), the raw
write pipe (no write-time verify, `version check disabled` honored), the CRC32-only A/B metadata
(recomputable), and the decoupled write-then-`switch_slot` sequence. The ELK/ABL user-command channel
is a second, less-guarded entry into the bootloader.

The enforcing gates, all after the RPC, are: the GHS boot-time AVB signature; the GHS rollback index in `misc`/vda9
(blocks Y181→Y177 live); the TSS/GPD Production CA package signature; and UDS SecurityAccess on the VIP for ECU
modules. SELinux is the only runtime gate on `/dev/ghs/ota-isys` (DAC is `root:root`, so the shell domain is denied at both DAC and SELinux).

`.ota_update.text` is fully disassembled and decompiled (§2). The opcode-table gap is a missing dispatch
table, not missing RE. Outstanding work: `libghs_lip.so` ioctl-dispatch RE and any `.ota_update.data` table.
GBUR is canonical for which binaries and paths are verified.

---

## Open conflicts

None specific to this doc. Corpus-wide items (MEC semantics, module-72 naming, VMM1 bitness, EEPROM
byte identities, seed length, DoIP topology, Y181→Y177 rejection point) do not touch this doc.

---

## Appendix — evidence file paths

- `evidence/decompiled/ghs_str.txt` — OTA/HECI rodata strings (`:38092-38146`), section path (`:45605`),
  IPC connection names (`:45939-46075`), `.ota_update.*` sections (`:46261-46262`), `ota-isys`
  (`:44239`), `attkb_magic_file` (`:40679`).
- `evidence/decompiled/ghs_analysis.txt` — `.ota_update.*` section boundaries (`:37-69`),
  `BootELKSendAblUserCommand`/`WaitForRespSent` (`:291-292`), `OtaUpdateToHeciIod`/`BootArgsIod`
  (`:695-696`).
- [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) — OTA flow (§3.3), A/B
  metadata layout + CRC32 weakness (§3.1), attack-surface table (§6), USB trigger-file detail (§4.5).
- [`platform/ota_update_stack.md`](../../platform/ota_update_stack.md) — SWU state machine, package
  signing tiers, USB flags, `gmext.*` manifest verbs, raw-image confirmation.
- [`GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`](GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt) — live downgrade test,
  rollback-index string.
- [`platform/ota_programming_roles.md`](../../platform/ota_programming_roles.md) — engine chain
  (`gm_update_engine → rb_ua → VIP RH850`), SXM-attempt history.
- `research/security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md` — ota-isys node, ioctl-guess note, rollback path.
- `research/security/CVE_ATTACK_SURFACE_ANALYSIS.md` — ELK/HECI (#4) and ota-isys (#6) status.

---

## Unverified

- `/dev/ghs/ota-isys` ioctl dispatch numbers and command-frame layout (§2.1, §2.5) — this needs RE of
  `/system/lib64/libghs_lip.so`.
- The `ota_update` opcode/dispatch table (§2) — this needs a dump and an analysis of `.ota_update.data` (700 B).
- Anti-replay (nonce/session token) in the ota-isys frame (§5) — this needs `.ota_update.text`
  control-flow RE to establish its presence or absence.
