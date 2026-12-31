# EEPROM Layout Audit

**Platform:** GM IOK/Harman INFO3.7-3.8 CSM. ST Microelectronics M24C64 (64-Kbit/8KB, I2C, TSSOP8,
typical address `0x50`), read by the Renesas RH850/F1K VIP MCU (`R7F7015873AFP`). VIP firmware
images: VIP_APP (Y175 `85759599`; later builds `86331656`), VIP_BOOT (`85056831`, byte-identical
across builds). Sample ECUID `004B41DC0000160006104145610114AC`.

**Scope — what lives here:** this document covers:
- the complete EEPROM address/parameter map
- MEC storage and reporting on the VIP side
- the VIP's CalGroup read/dispatch pipeline
- the limits of static RE against it
- the EEPROM-adjacent half of the trim/theme calibration channel
- the I2C bus/hardware attack surface for this chip
- checksum/CRC status per block
- the AUTOSAR NvM descriptor-table structure the firmware uses

**What does NOT live here (pointers only):**
- The guest-side ADB/MEC/certificate chain (`GMAuthManagerService`, `gm_adb_auth_init`,
  `is_secure_mode`, MEC per-unit readings, root/registration limits) →
  [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md §2.3.7](../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration).
- The live T1/Ethernet SecurityAccess (`$27`) result for the calibration gate →
  [`../../diagnostics/diagnosticsd_security_access.md`](../../diagnostics/diagnosticsd_security_access.md#live-t1-securityaccess).
- `SIGNATURE_BYPASS_TICKET` / `SECURE_UNLOCK_LEVEL` / dev-signed VIP firmware installs: kept in
  §10.1 below. `../../platform/ota_update_stack.md` and `../../platform/ota_programming_roles.md` are
  the more natural OTA-topic owners, but they do not currently carry this level of detail.
- CalGroup/CalDef calibration-value catalogs and the VIP boot-log calibration-index table →
  `CALDEF_VIP_CALIBRATION_ANALYSIS.txt`.
- UDS `$27`/SecurityAccess seed-key algorithm, CMAC, signature-trust chain → `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`.
- VIP IPC channel catalog, PLC messages, the VIP-feature context of the ADB bypass, CRC-protection boundary table (as a VIP-control topic), DPS capabilities/limits → `VIP_CONTROL_ANALYSIS.txt`. (This document absorbs the EEPROM-specific §2/§3/§8/Appendix A content of that document. VCA keeps the rest. It should point back here for the address map, CRC map, and I2C table it used to carry.)
- Step-by-step bench test tiers/procedure (Tier 0-3), backup/rollback, the 5 live UDS/DID test
  recipes → `EEPROM_SECURITY_FLAG_TEST_PROTOCOL.md` (methodology only). This document answers "which byte." That document answers "how to test it."
- Deep RE/attack-surface content for the EEPROM is owned here. `../../platform/eeprom_i2c_security.md` holds a pointer plus its own live `[C]` device-node capture citations.

## Evidence legend
- `[C]` confirmed (disassembly + CAN/empirical corroboration, or byte-exact match to an external log/firmware constant)
- `[S]` static/structural (firmware- or spec-derived, not independently byte-matched)
- `[I]` inferred (pattern/heuristic, not code- or byte-confirmed)
- `[U]` unverified/untested hypothesis
- `[inferred]` same as `[I]`

Tags follow each claim.

**Related:** `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`, `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`,
`VIP_CONTROL_ANALYSIS.txt`, `CALDEF_VIP_CALIBRATION_ANALYSIS.txt`, `EEPROM_SECURITY_FLAG_TEST_PROTOCOL.md`,
`HARDWARE_HYPERVISOR_ATTACK_VECTORS.md`, `../../platform/eeprom_i2c_security.md`,
`../../diagnostics/diagnosticsd_security_access.md`.

---

## 1. Device & reader facts

- Chip: ST M24C64, 8192×8 bit, I2C, typical bus address `0x50`, 5ms write cycle, 4M write-cycle
  endurance `[S]` (compendium §3.3).
- **VIP_APP, BOOTLOADER, and UPDATER all access the external EEPROM** `[C, static, 2026-12-02]`.
  The Y181 APP (`86331656`) uses AUTOSAR NvM jobs and the EEPROM Abstraction (Ea) layer to
  reach the device at seven-bit address `0x50`. Its addressed read, write, and page-step
  routines sit at `0x103268`, `0x10335C`, and `0x1033A2` in the mapped APP. Both views of
  `VIP_BOOT` (`85056831`) open the I²C driver and have local read and compare/update callers.
  See the [boot file map](../boot-update-recovery/VIP_BOOT_FILE_MAP_85056831.md#embedded-bootloader-and-updater)
  for their address bases.
- Transfers use a two-byte word address, high byte first. The device uses 32-byte pages.
  The APP page writer preserves untouched bytes during partial-page updates. Examined
  J6 handlers consume cached values or request NvM jobs. A generic remote EEPROM read
  service remains unverified, because indirect dispatch was only partly resolved.
- The UDS `$27` SecurityAccess SendKey handler is a full function of about 906 bytes (not a stub) in Y175/Y177/Y181 alike. See `VIP_FIRMWARE_Y177_Y181_COMPARISON.md` §2 (cited, not restated). Its
  entry sits at Ghidra/file-offset `0xb6708` (Y175), `0xb67d4` (Y177), and `0xb67d0` (Y181). This is the file-offset space of the per-build VIP_APP images. It is distinct from the mapped-APP ROM addresses (`0x103268`/`0x10335C`/`0x1033A2`) in the device-facts bullet above. ROM = file offset + 0x27A7A.
  **It validates the CAN `$27` seed/key. It does not gate ADB** (see §2 and §9).

## 2. Y181 MEC storage and reporting

The documented GM INFO3.7 release range runs from Y171 through Y181B. The descriptor and APP
trace in this section come from Y181.

The original VIP firmware reconstruction identifies the **Manufacturer Enable Counter (MEC)**
at EEPROM offset `0x0441`. It is the one-byte payload of NvM block `0x18`, mapped by Ea key
`0x0020`. The recovered Y181 APP map has one physical payload for that block. At initialization,
the VIP loads the counter from its NvM RAM mirror into a working value, and it updates the counter
through NvM. Manufacturing and power-lifecycle logic use the stored byte as a counter.

| Y181 record | Firmware evidence |
|---|---|
| `0x0441`, NvM block `0x18` | Stored MEC. The surrounding bytes at `0x0440` and `0x0442` frame the record. |
| `0x0A81`, NvM block `0x15` | Separate state byte. APP uses it in status reporting and diagnostic session eligibility. The OEM field name remains unverified. |

The APP builds an outgoing MEC status value from the working counter and a separate NvM
reporting input. A received MEC value identifies the report. The stored counter needs an
independent observation. The trace covers the APP-side report to J6. Its receipt by the Android
service, and its relationship to the diagnostic MEC read, need end-to-end confirmation.
[The ADB authentication analysis](../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration)
covers Android's certificate decision.

Source: VIP firmware reconstruction (External EEPROM access, 2026-12-02/03) and its reconstructed
Ea/NvM address map. The reconstruction dump is byte-identical to `Y181_ADB_enabled_LTZ.bin`. The
`0x0441` (block `0x18`) and `0x0A81` (block `0x15`) records are separate NvM blocks with separate
uses. The descriptor map and APP consumers do not establish a mirrored counter or a shared
authentication gate.

## 3. VIP read/dispatch pipeline (CalGroup) — what static RE did and didn't find

A PyGhidra analysis of the signed Y175 VIP_APP module `85759599` (payload SHA-256 `c6b214a75b2139e344e796da46fb6a6ca23f2ca91a8a6b2ee9cf33fda389be55`) examined the generic accessor at `0xC8F6A`. It found 1,301 direct references, from 170 caller functions. Decompilation resolves 1,300 literal accesses, which cover 1,060 distinct EEPROM cell IDs. The sole non-literal call is `FUN_00066CE4`. It chooses cell `0xDA0` or `0xDA1` from its Boolean parameter. With those two cells, the total reaches **1,062 directly recovered cells**.

The table beginning at `0x2475A` has **181 valid 12-byte EEPROM descriptors**
in this module. The two following 12-byte records are not EEPROM descriptors.
The valid records describe 2,377 of the 8,192 EEPROM bytes. This descriptor coverage is metadata. It is not proof that every covered byte is consumed at runtime. The current static coverage is:
- Direct reader map: 1,062 bytes
- Descriptor-only: 1,519 bytes
- Neither a direct-reader nor a valid-descriptor ownership result: 5,611 bytes

These categories must stay distinct until the computed read/write dispatch is resolved.

Raw RH850 disassembly
recovers Dispatcher A: **106 direct `jarl` cases** from `0xB9FDA` through
`0xBA494`. These cases invoke 106 recovered accessors and cover **989 byte-cells**.
For example, the dispatcher calls the MEC CalGroup-`0x3B` accessor
`FUN_00091AEC` at `0xBA316`; CalGroup `0x44` at `0xBA05E`; CalGroup `0x01` at
`0xBA46C`; and the `0x0B41`-containing CalGroup `0xA3` at `0xBA48A`.

The dispatcher is an all-CalGroup read/validate/reconcile path. Direct entry
into it proves that those cells load into a group scratch buffer. It does
not establish a field meaning, a writer, or an external effect. The verified
per-cell static result is currently:

| Evidence class | Cells | What is proven | What is not proven |
|---|---:|---|---|
| Dispatcher A direct reader | 989 | EEPROM cell → direct `jarl` case → accessor loader | field meaning; writer; external effect |
| Other named accessor reader | 73 | EEPROM cell is read by a recovered loader outside Dispatcher A | complete invocation context or field meaning |
| Valid descriptor only | 1,519 | descriptor metadata covers the cell | live read, write, or field meaning |
| Neither result | 5,611 | no assertion | unused versus indirect/bulk access |

This is the complete static evidence classification for all 8,192 addresses
of the supplied EEPROM size. It is not a semantic field map. A claim that assigns
an action to any class other than a traced consumer would overstate the binary
evidence. To resolve the remaining semantic consumers, the analysis needs dataflow from
the group scratch buffers and passive I2C observations during each operating
mode. It must not use inferred labels from EEPROM value differences to fill the gap.

- VIP_APP's calibration accessor is a table-driven dispatcher, `FUN_000C8F6A` at `0xc8f6a`. It reads a 24-byte descriptor table at `0x4FB8C` (type byte at `entry+0xA`). It jumps into handler bodies at `0xF0A1A + type*4` `[C]`. **`calItemId == raw EEPROM byte offset` is proven** — unrolled loaders at
  `0x91800+` walk every byte `0x40F-0x45A` through this call `[C]`.
- VIP_APP's *entire live* CalItem set is `0xB4-0xB5`, `0xF9-0x103`, `0xDC1-0xDC9` (20/20 call
  sites, exhaustive) — handlers are width-tags, `divqu` value-scaling, list-node reassembly,
  marker-rotation copy: ordinary calibration plumbing. **None of the 8 flagged security offsets
  are in the live set.** The `$27` validator (`FUN_000b67d0`) and the CalGroup accessor are
  **structurally independent** (direct negative xref — neither calls the other) `[C]`.
- `0x0440/0x0441/0x0442` **are read** through this pipeline (verified at `0x91B48/0x91B60/0x91B6C`,
  type-tag 5) `[C]` — but the type-5 handler (`0xF0A2E`) is a generic session/pointer validity check,
  and the call site that reads this specific range (`FUN_00091AEC`) **discards every result**
  (`mov rX,r0`). This accessor does not consume the returned value. The distinct NvM path in §2
  establishes how APP loads and uses the counter.
- The `$27` gate byte `DAT_febd3e06` has an exhaustive 47-reference, 2-writer static profile. Both
  writers are hardcoded `0`/`1` constants (`0xB7A10`, `0xAF1BE`) — **no EEPROM-derived writer exists
  on any reachable path** `[C]`.
- The write/commit machinery (`0xC812E/C6CB0/C73F0`, the 15 `[CAL] EEPROM Write Failure` string
  emitters) has **zero recoverable callers** by static analysis. Code reaches it only through a second,
  nested computed-jump dispatch layer (`FUN_C73F0`'s own table at `0xEEEC8`), and recursive-descent
  disassembly cannot fully resolve that layer `[C]`. This gap, not a missing mechanism, is why no single
  instruction linking "read `0x0441`" to "set the gate" was ever found.
- Refuted/dead-end leads kept so nobody re-chases them:
  - Separate 2-byte calId catalogs at `0x3D998`/`0x3F6DE`/`0x3E0CA` (plus a mirror backup page) are the group-membership-list structure. This structure is complementary to the CalGroup descriptor table, not a distinct security mechanism.
  - `0x400780E0` is a plain RTOS event-flag/EIWR bitmask constant reached via `FUN_EF0D0`'s interrupt-disabled masked RMW, not a device register.
  - The `0x77A00` `jr` jump-table dead end (`FUN_000778EA` has zero callers) has its real, statically-unreachable computed-jump targets at `0x9F3A2`/`0x9F466`/`0x9F540`. The 15 `[CAL] EEPROM Write Failure` string copies live at `0x60A6` through `0x630E` with zero code xrefs.
- The MEC-consuming path is the NvM path in §2. These CalGroup traces do not establish
  that UDS SecurityAccess changes the counter or drives Android’s ADB certificate decision.

**Write-path scope.** The CalGroup accessor is read-only. It performs a bulk restore of
defaults into the calibration shadow. The Y181 Ea/NvM trace reaches additional readers and
a managed update of a separate diagnostic state record.
The new trace distinguishes stored state, the working value, and the effective
value reported to the SoC. Neither trace establishes the exact trigger for the
observed reversion after SPS operations.

- Calibration file `85783460` does not target or reset the MEC cells: those bytes live inside a
  gzip-compressed CalOvride XML stream. The file does not establish a targeted EEPROM writer `[X]`.
  Content of `85783460`, consistent with that refutation: 34 `OverrideValue` entries (12 Boolean, 1 Integer, 21 `BinaryFile`). `[X]` byte-level extraction, source: external calibration-file extraction notes, §2.
  The XML carries no names. **All 34 CalIDs resolve by exact CalID match** in the local GIS-646 CalDef database (11 in `BluetoothFeatureEnables`, 2 in `BluetoothHMIPerformance`, 21 in `HandsFree`). So the Bluetooth-profile and hands-free-tuning names are **extracted from GM's CalDef files, not inferred**; none is opaque. The CalDef description of the 21 `.scd` BinaryFile payloads is "Default voice parameters for app based VoIP calling" / "Tuning Parameter for SSE_HF_GM_INFO3_<use case>". The stronger "echo-cancellation (SSE, Speech Signal Enhancement)" gloss is **not** in the CalDef text, and this document does not rely on it. Full per-entry catalog and slot context: [`CALIBRATION_SLOT_MAP.md`](CALIBRATION_SLOT_MAP.md) (slot 07) and the external `module_map/85783460.md`.

**Candidate MEC-carrying DIDs (read-attempt result, not a confirmed mapping):** the analysis
probed four DIDs for MEC content, and all four failed in a read-only GCI session: `F0F4` ->
`7F 22 22` conditionsNotCorrect; `F0F8`, `E0B2`, `E0B5` -> `7F 22 31` requestOutOfRange `[U]`.
The NRCs mean these DIDs need a higher session/security context than a plain GCI read provides.
This is not evidence either way that any of the four actually carries MEC content.

## 4. EEPROM utilization map — what the VIP actually reads the EEPROM for

The older string inventory identified 34 candidate items `[S]`. The Y181 descriptor and
caller trace now confirms several physical field assignments. See §5 for verified offsets
and values, and §7 for allocation coverage. The remaining names keep their string-level
evidence:

- **`[SS_SWC]` × 32 — power/sleep/offmode vehicle-lifecycle configuration:** sleep/suspend/offmode/
  startup/flush timeouts, `cal_max_suspend_time_{1,2,3}`, `cal_str_mode_soc_min_threshold_{1,2,3}`,
  `cal_str_min_temp_threshold`, `cal_suspend_to_ram_en`, `cal_vin_relearn_en`,
  `cal_critical_state_of_charge_ignore`, `cal_cluster_animation_ignore`/`cal_rsi_animation_ignore`/
  `*_hmiready_ignore`, `cal_local_valet_timeout_sec`, `cal_master_offmode_active_timeout_min`,
  `cal_remote_reflash_programming_complete_timeout_sec`, etc. This is the EEPROM's primary VIP role.
- **`[J6_CDD]` × 2 — HMI/display:** `LngSelSignal` and `TimeDispFormat` use NvM blocks
  `0x97` and `0x98`. The APP startup path checks the job status and consumes the
  RAM mirrors. See §5.4 for the record and payload offsets `[C, static]`.
- **Security region:** the MEC and diagnostic-state records (§2) plus the `0x40F-0x45A` calItem block (empirically the
  ADB-adjacent gate region).
- **Write path:** 15 string copies of `[CAL] EEPROM Write Failure for CalGroup-%d` — all with zero
  recoverable code xrefs (§3).

A candidate 8KB ring at `0xFEBDDE28` is a trace/log buffer, **not** the EEPROM shadow (recorded here so no
one mistakes it again) `[C]`.

## 5. Complete address/parameter table

This table consolidates this document's code audit and empirical dump diffs with `EEPROM_MAPPING_FABLE_REPORT.md`,
`VIP_CONTROL_ANALYSIS.txt` §2/Appendix A, `GM_AAOS_SECURITY_RESEARCH_COMPENDIUM.txt` §3.3/§7, and
`AOSP_REPLACEMENT_RESEARCH.txt` Appendix B. Each row carries its own evidence tag.

### 5.1 Boot/init (0x0000-0x03FF)
| Address | Field | Evidence |
|---|---|---|
| 0x0000 | Boot complete flag, `0x69` marker + `0x01` data | `[I]` |
| 0x0001 | Boot state byte (absorbed from platform doc, 2026-11-21): `0x00`=virgin, `0x01`=normal, `0xFF`=corrupted | `[U]` — unsourced in the originating doc, not independently byte-matched here |
| 0x0020 | Secondary boot flag, `0x69` marker | `[I]` |
| `0x0060–0x0397` | 824-byte Ea record: two management bytes around an 822-byte payload at `0x0061–0x0396` | `[C, 2026-12-03]` Both BOOT views read the entire payload. The tracked LTZ dump has 822 zero payload bytes. The tracked HC dump differs. The cause of the earlier patterned read remains unverified. |
| 0x03A0-0x03B1 | ECU-ID, 16 bytes, `0x69`-framed | `[C]` byte-exact vs SPSVCS.LOG `ECUID`, confirmed in two independent SPS sessions |

### 5.2 Security configuration (0x0400-0x04FF)
| Address | Field | Evidence |
|---|---|---|
| **0x0441** (markers 0x0440/0x0442) | **Manufacturer Enable Counter**, NvM block `0x18`, one byte | `[C]` — see §2 |
| 0x0460-0x0465 | HW part number (`ssecuhn`), BE u32 `85086705` | `[C]` byte-exact vs SPSVCS.LOG `ssecuhn` |
| 0x0480 | A second part-number-shaped BE u32 (`84999439`) | `[U]` — not found in any available source log |
| 0x04A0, 0x04C0 | Ordinary calibration-group bytes; **not security flags** | `[C]` `[IPC_S]` is the IPC *serial-transport* HDLC log tag ("IFRAME Rx", "HDLC: CRC Failed"); instruction-level firmware refs: 2-3. |

**0x0400-0x045F as a whole:** this range is the
security-configuration region, and it is deliberately outside CRC protection. The CRC mechanism
(already not boot-enforced, §8) does not detect modifications within it `[I]`.

### 5.3 Device identification / manufacturing (0x0500-0x06FF, plus 0x14A0)
| Address | Field | Evidence |
|---|---|---|
| 0x0500 | MTC traceability-code tail (last 9 of 16-digit MTC) — **not** "Part Number" | `[C]` digit-exact vs SPSVCS.LOG `mtc`/`infokey` |
| 0x0580 | Programming date (manufacture) | `[S]` |
| 0x05A0-0x05AF | CVPPS value (e.g. `7310500000000X`) | `[C]` bytes read from dump; **meaning unresolved** — "Serial Number" vs "Calibration File ID" naming conflict across source docs, not settled here |
| 0x05C0-0x05D1 | VIN, 17 bytes | `[C]` |
| 0x0680-0x0689 | Shop/dealer code (UDS DID F198, `shopcode`) | `[C]` = `9999988888`, a 10-char truncation of the logged 11-digit value |
| 0x06A0-0x06A5 | Reprogram date (UDS DID F199), BCD | `[S]` e.g. `2026-09-28`; can post-date the most recently *logged* SPS session, implying a later unlogged reprogram |
| 0x06E0-0x06E5 | Second HW part-number word, `60 02 02 B1` | `[C]` matches VIP boot-log line "Send HW Partnum 0x60 0x2 0x2 0xb1" — unidentified in every earlier pass |
| 0x14A0 | VIN-tail residual — **not** a "Firmware ID" | `[S]` mirrors whichever VIN was active when its NvM block was last written; can go stale (retain a *previous* vehicle's VIN tail) after a re-VIN/reprogram event — proven by comparing two SPS sessions on one ECUID where the module changed vehicles |

### 5.4 Diagnostic state & feature flags (0x0A00-0x0BFF)
| Address | Field | Evidence |
|---|---|---|
| 0x0A00 | Structure base address — **not a flag** | `[C]` no reproducible xref to a flag at this address |
| **0x0A81** (markers 0x0A80/0x0A82) | **Diagnostic-state byte**, NvM block `0x15` | `[C]` — see §2 |
| 0x0A40, 0x0AC0, 0x0BE0 | Not a feature-enable/lock flag | `[C]` 3-byte reads across `eeprom/bins/Y181_ADB_enabled_LTZ.bin` (= `VIP_co-EEPROM.bin`, sha256 `f6d6e57f…`), `Y181_ADB_enabled_HC.bin`, and `GM_research csm_eeprom/EEPROM/gm_csm/Y181/ADB_enabled.bin`: 0x0A40 = `FF FF FF` in all three; 0x0AC0 = `00 00 00` in all three; 0x0BE0 = `FF FF FF` in LTZ/GM_research, `00 00 00` in HC. Constant across stock vs ADB-enabled; no 28/14/24 xref counts reproduce. Not OTP, not a lock, not a flag. |
| 0x0AA0, 0x0AE5 | Candidate trim/model byte pair (channel (b), §9) — HC=`0xF0`, LTZ=`0xC3`, stock=`0x69` | `[U]` unconfirmed bench hypothesis; not a clean verbatim 1/16 GMTrim-enum decode, possibly obfuscated. Weak independent corroboration: a separate stock-vs-ADB-enabled diff recorded `0x0AA0: 69 00 xx → C3 00 xx` ("frame type change") in a different dump pair — consistent with a non-security, unit-varying byte at this offset, not confirmation of the trim hypothesis. |
| 0x0B00 | Feature structure base — **not a flag** | `[C]` no reproducible xref to a flag at this address |
| **0x0B41** (marker 0x0B40) | Member of five-cell CalGroup `0xA3` (`0x0B3E–0x0B42`), not a “Debug Mode” field | `[C]` raw Y175 Dispatcher A calls `FUN_0009414A` at `0xBA48A`; that function copies `0x0B41` to a temporary group buffer at `param+6` and returns a generic validity status. The per-group reconciliation path then writes that status to VIP RAM `0xFEBD39BF` (Dispatcher B case `0xBAA6A`). `FUN_000BB0FE` consumes it through ordinal→status accessor `FUN_000B866C`, compares generic validity states, and invokes generic validation/repair dispatchers. No instruction in the traced path branches on the byte or maps it to debug/ADB/SELinux; no export of this RAM status to eMMC-side software was recovered. `[O]` tests at `0x00`/`0x01`/`0xFF` observed no ADB, UI, or logged change. Its semantic field purpose remains unknown; its demonstrated end result is CalGroup read/validation/repair-state handling only. |

The Y181 reconstruction resolves the following records `[C, static, 2026-12-02]`.
Offsets are zero-based. The tracked LTZ dump provides the snapshot values.

| Field | Ea record base | Payload | NvM block | Ea key | LTZ value |
|---|---:|---:|---:|---:|---:|
| PLC boot counter | `0x0B60` | `0x0B61–0x0B64` | `0x96` | — | 791 |
| Language selection | `0x0B80` | `0x0B81` | `0x97` | `0x015A` | `0x00` |
| Time-display format | `0x0BA0` | `0x0BA1` | `0x98` | `0x015C` | `0x00` |

The APP packs seven bits of the language selector and one bit of the time-format
preference into J6 status signals. The time preference has a path separate from the
[RTC calendar report](../../platform/can_datetime_and_clock.md#4-other-clock-writers-aaos-side-y181b-static-analysis).

### 5.5 Display/UI & power-thermal struct (0x0E00-0x0EAF)
These bytes form a struct with about 34 fields. Its **last seven**
fields match named VIP_APP firmware constants (`cal_str_min_temp_threshold`, `soc_min_threshold_1-3`, `max_suspend_time_1-3` @
`0xf8126-0xf8141`) `[C]`. This means the struct is at least partly power/thermal/suspend-timer
calibration. The Y181 trace adds the two lifecycle fields below. The proposed screen,
brightness, and gesture mappings still lack code or test support `[I]`. A bench
test refuted the proposed `cal_startup_delay_wait_timeout_msec` mapping.

- `0x0E0F–0x0E12`: background-sleep timeout. The APP uses 10 seconds if the
  read fails or the value exceeds 1,800 seconds `[C, static, Y181]`.
- `0x0E2C`: suspend-to-RAM eligibility input. A nonzero value admits the remaining
  eligibility checks `[C, static, Y181]`.
- `0x0E5D–0x0E60`: HMI-inactive suspend/flush limit. The LTZ value is 24. The APP
  scales it by 360,000 for comparison with its running counter `[C, static, Y181]`.
- `0x0E65–0x0E70` and `0x0E71–0x0E7C`: three little-endian battery-charge thresholds
  and three duration values, respectively. The LTZ pairs are 90/84 h, 75/24 h and
  60/16 h. The APP compares processed battery charge against these thresholds and
  sets zero hours below the lowest one `[C, static, Y181]`. Exact raw sensor cutoffs
  and intermediate durations remain unverified.
- `0x0E80–0x0EAF`: mixed settings. Y181 traces identify `0x0E81` as amplifier
  mode, and `0x0E82` and `0x0E83` as microphone 1 and microphone 2 monitoring modes,
  respectively. The firmware checks the complete mode values. In the LTZ snapshot,
  mode 1 skips the microphone 1 monitoring path and selects the microphone 2
  monitoring path. Audio capture activity remains unverified. Code does not support the
  display-mode, touch, and haptic assignments at these three offsets `[U]`.
  The UI guesses for `0x0E84–0x0E88` remain unverified `[U]`.

### 5.6 Display calibration tables (0x0EC0-0x0F7F)
| Address | Field | Evidence |
|---|---|---|
| 0x0F00-0x0F3F | Brightness LUT (11-point) | `[S]` |
| 0x0F40-0x0F7F | Color/ambient calibration | `[S]` |

### 5.7 Backlight/display-dimming calibration tables (0x0FE0-0x12DF)
This table byte-matches in *shape* (not byte-identical, because of different numeric
encoding) against VIP_APP firmware LUT defaults at `0xf8414-0xf8500`: 4 channels share one input-%
axis, and each has its own output gamma curve (0-65535) `[S]`.

| Address range | Was labeled | Actually |
|---|---|---|
| 0x0FE0-0x103F | "Volume Curve" | Backlight dimming curve (11-point) |
| 0x1040-0x109F | "Fade/Balance Tables" | Backlight dimming curve (22-point) |
| 0x10A0-0x12DF | "EQ/DSP Calibration" | Backlight dimming curve, 4-channel, 576 bytes |

### 5.8 Other untested/unconfirmed offsets (completeness only)
`AOSP_REPLACEMENT_RESEARCH.txt` Appendix B lists `0x0BC0` (frame `0x69`) as not individually tested. See §5.4 for the resolved
language and time-format records. The Y181 trace also identifies `0x1500` as a
record base for persistent diagnostic-reporting state. Its originating writer
remains unresolved and is not a priority. §5.2/§5.4 resolve `0x04A0`/`0x04C0`/`0x0A40`/`0x0BE0` from the same
source as non-flag bytes.

Additional untested offsets: `0x0040` ("Hardware revision marker"), `0x0C00` ("Unknown, ACTIVE in sample dump"),
`0x1A00` ("Tertiary Security" — bypass value never specified, locked value `[M] 00 [M]`) — same
status: no code or empirical confirmation `[U]`.

## 6. Checksums & integrity fields (0x16E0-0x1FFF)

| Address | Name | Sample | Status |
|---|---|---|---|
| 0x16E0 | Primary integrity block | — | See structure note below |
| 0x19E0 | Secondary integrity block | — | See structure note below |
| 0x1A80 | "Config CRC" (uint24 LE, sample `0x000107`) | — | `[U]` coverage scope unclear; a separate source doc reads this address as a MEC-related NVM value instead — interpretation conflict, unresolved here |
| 0x1B40 | Third integrity block | — | See structure note below |
| 0x1B60, 0x1B80 | "Block CRC #1/#2" vs. "reflash/programming counters" | sample `0x00000001` both | `[U]` interpretation conflict between source docs, unresolved |
| 0x1DC0-0x1DD3 | Two 32-bit timestamp-shaped fields + CRC-16 | — | `[C]` for the CRC, `[I]` for the timestamp semantics — see below |

**Structure (0x16E0/0x19E0/0x1B40, confirmed 2026-10-15):** each decodes as `[00][2-byte version/
generation word][2-byte hash word]`. This is not a flat 32-bit CRC, as first guessed `[S]`. This 5-byte
integrity-at-a-different-address structure is **not** an AUTOSAR NvM construct. AUTOSAR appends CRC
to the *same* NV slot as its payload (SWS_NvM_00522). The origin is undetermined vendor Fee/Ea bookkeeping
or an application-level SWC.

- **Algorithm — split verdict.**
  - `0x1DC0`: **CONFIRMED** CRC-16/CCITT-FALSE (poly `0x1021`, init `0xFFFF`, no reflect, no output XOR, little-endian) by byte-match. The result is independently reproduced across 5 images. `EEPROM_MAPPING_FABLE_REPORT.md` independently re-verified it the same day (stored `0xBFD4` = computed `0xBFD4` on payload `0130000000016abb1116016abb12bb01`) `[C]`.
  - `0x16E0`/`0x19E0`/`0x1B40`: algorithm and input-byte-range are **UNRESOLVED**. The evidence proves this is *not* CRC-16/CCITT-FALSE of the version word alone. `0x16E0` and `0x1B40` can share the same version word (for example, bytes `00 58`). Yet they carry *different* stored hash bytes, `0x9896` vs `0xAD9B`. One CRC input cannot produce two outputs `[C]` by refutation.
  - This is the **highest-priority open item that blocks safe edits** to anything these three blocks cover.
  - The only known-safe approach is template preservation. Edit a known-good dump. Touch only the MEC data bytes. Leave these fields byte-for-byte as shipped. This approach is known to work for the single-byte `0x0441` flip.
  - Note: the shared version word above is the same two bytes (`00 58`), readable as `0x5800` or `0x0058`. The reading depends on endianness. The structural conclusion holds under either reading: `0x16E0` and `0x1B40` share the word, and `0x19E0` differs. This document standardizes on `0x5800` (big-endian-of-storage reading) to match its own §5.7-adjacent conventions. A reader should treat the two labels as the same evidence.
- **Version/generation word:** this word clusters tightly across blocks but not in exact lockstep (±1 drift
  observed in 2 of 5 images checked). It stepped `0x0013→0x0104` across one reflash. It is plausibly a
  shared calibration-generation counter, but its meaning is not pinned down `[I]`.
- **0x1DC0-0x1DD3 timestamps:** the gap between the two 32-bit fields is **not** a fixed Δ=1. An
  independent brute-force check across 5 real EEPROM images found the gap varies 11-13799 seconds. One
  unit's dump happened to show Δ=1, which is not representative `[C]`. The two fields are not a
  fixed-offset "sequence pair".

## 7. AUTOSAR NvM block-descriptor structure (firmware-side, governs how the EEPROM is organized)

The Y175 flat offset table in §3 and the Y181 reconstruction use different builds
and coverage methods. The Y181 view resolves the Ea partition and
physical-slot tables separately from the logical NvM descriptors
`[C, static, 2026-12-02]`. Ea selects a partition by key, and it adds the partition base
to the relative offset of the descriptor. The join associates 161 of 183 Ea keys with
logical NvM descriptors. The trace of runtime consumers is partial.

| APP partition | Dump range | Ea descriptors | Physical slots |
|---:|---|---:|---:|
| 0 | `0x0000–0x03FF` | 5 | 5 |
| 1 | `0x0400–0x0BFF` | 55 | 56 |
| 2 | `0x0C00–0x1F3F` | 121 | 121 |
| 3 | `0x1F40–0x1FFF` | 2 | 2 |

The [physical layout table](../../evidence/decompiled/vip_y181_eeprom_layout.tsv)
lists 839 consecutive inclusive ranges. It accounts for 3,167 payload bytes,
10 NvM check bytes, 368 management bytes, 4,487 bytes of slot padding, and 160 bytes
outside the recovered slots. The layout describes allocation only. A slot can contain erased
bytes, or it can lack a recovered caller. The table is a structural projection of the Y181 VIP
reconstruction. The
[boot chain analysis](../boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md#appendix-d-binary-evidence-pointer)
records the source APP hash.

The 184 physical slots include one two-copy descriptor. The APP Ea reader interprets the leading and trailing
management bytes together. The reconstructed
classifier distinguishes erased, recognized, and unrecognized pairs. The payload
path depends on the resulting class and the recovery checks that precede it. The marker values
do not establish the application meaning of a field.

- **AUTOSAR defines no numeric values** for `NvMBlockManagementType` (ECUC_NvM_00062). It defines only symbolic literals `NVM_BLOCK_NATIVE`/`REDUNDANT`/`DATASET`. There is no "SINGLE" literal (the term is NATIVE).
- **AUTOSAR defines no C struct** for the descriptor table. `NvM_BlockDescriptorType` is implementation-defined. The 12-byte layout's *size* (not its field semantics) is consistent with Renesas CC-RH natural struct packing (R20UT2846EJ ABI).
- **The `[marker][payload][marker]` EEPROM record framing is not an AUTOSAR NvM concept.** AUTOSAR NvM defines only an optional leading Static Block ID header (`NvMStaticBlockIDCheck`) and an optional *appended* per-block CRC. It never defines leading and trailing markers together. This framing belongs to the Fee/Ea layer below NvM, or it is Harman-custom.
- **The 0x0400/0x0420 pair is the one and only `copies=2` descriptor entry.** This is standard AUTOSAR
  `NVM_BLOCK_REDUNDANT` behavior (both physical copies kept in sync, backup used on read failure).
  The MEC and diagnostic-state byte are separate NvM blocks (§2).
- **Melching Toyota-header hypothesis: REFUTED.** Willem Melching's (DEF CON 30) Toyota RH850 NvM
  research describes a 2-byte block-ID-first header. A test against all 183 entries here found that every
  `rel_addr` has high 16 bits `0x0000`: a flat address with no embedded block ID. This does not transfer to
  this unit.
- **Candidate marker-byte "type" mapping (absorbed from platform doc, 2026-11-21):** the originating
  doc proposed a per-byte type taxonomy for the four observed marker values: `0x5A`=Security, `0x69`=
  Configuration, `0xF0`=Data, `0xC3`=Calibration. This is **unsourced/untested** in the originating
  doc `[U]`. Code does not confirm it, and readers should not treat it as more than a naming
  convention someone applied to the observed marker quartet. §2 records that marker values are not a fixed signature (they vary by unit and CalGroup). It is consistent with, but it adds no
  independent confirmation to, the marker-framing quartet finding below.
- **MEC `0x00`/`0xFF` polarity is a cross-platform RH850 convention, not Harman-specific.** It matches
  the Nissan Leaf RH850 Virgin status byte (RAM `0xFEDE0C03`, same `0x00`=locked/`0xFF`=bypass)
  documented in CVE-2025-32058 (Black Hat Asia 2025). Four instruction
  sites in VIP_BOOT independently confirm the INC-protocol port map (base `0xc700`,
  `NET_BROADCAST=0xc70f`, `DOWNLOAD=0xc70b`) (`ori 0xc700,r0,r1` at `0x0001b6c2`/`0x0001b9ac`/`0x00083510`/`0x000837fa`), and it also appears in the CVE slides. The marker-framing quartet (`0x69`/`0xF0`/`0x5A`/`0xC3`) and the CalGroup dispatch table are original to this research. No published Harman byte-level documentation covers them.

## 8. I2C bus access & hardware attack surface

**Bus permissions** (from `/dev` enumeration, absorbed from `VIP_CONTROL_ANALYSIS.txt` §3.1):

| Device | Permissions | Owner | Access |
|---|---|---|---|
| `/dev/i2c-0` | `crw-rw-rw-` | root:root | **WORLD READABLE/WRITABLE**; general purpose. The M24C64 is read/written by the RH850 VIP only; Android requests EEPROM content from the VIP (owner-observed). This guest node is not a confirmed in-band SoC path to the M24C64; its physical slave population is unknown `[U]` |
| `/dev/i2c-1` | `crw-rw-rw-` | root:root | **WORLD READABLE/WRITABLE**; general purpose, ELMOS antenna controller |
| `/dev/i2c-2` | `crw-rw-rw-` | system:system | system access; system bus |
| `/dev/i2c-3` | `crw-rw-rw-` | audioserver:audioserver | audio access; Dirana tuner bus (SELinux `dirana3_device`; `i2cTuner12="/dev/i2c-3/38"`) |
| `/dev/i2c-4/5/6/8/9/10` | `crw-------` | root | root only; reserved |
| `/dev/i2c-7` | `crw-rw----` | system | system access; Atmel maXTouch (`0x4B`) touchscreen |

**SELinux labels and live confirmation** (absorbed from platform doc, `[C]` live-Y175 2026-10-05, `dev_listing.txt`):
- `i2c-0`: `u:object_r:saturnhd_device:s0`
- `i2c-1/2`: `i2c_device`
- `i2c-3`: `dirana3_device`
- `i2c-7`: `display_panel` (**not** `i2c_device`)

Confirmed modes:
- `i2c-0/1/2/3`: mode `0666`
- `i2c-4/5/6/8/9/10`: `crw-------` root
- `i2c-7`: `crw-rw---- system`

**Additional device:** a faceplate controller at `0x12` sits on `i2c-7`, the same bus as the touchscreen. No GYRO/ACCEL sensors are present on this platform.

**Live-capture limits:** the EEPROM-at-`0x50` contents, CRC-not-enforced, and MEC-flag claims in this document remain **UNVERIFIABLE-FROM-LIVE**. The originating disk-only audit did not, and must not, i2c-probe the live device. The `[C]` live-Y175 evidence in this document covers only device-node modes and labels, Android properties and shell context, and world-writable-node enumeration. It does not cover EEPROM contents or the VIP/MEC chain.

**Bus master (owner-observed):** the RH850 VIP alone reads and writes the M24C64. Android
requests EEPROM content from the VIP, not over a guest I²C bus. VIP_APP (SHA-256 `dbdbb9da…e0f87acc`) performs addressed M24C64 I²C transfers via `FUN_000db7ee`/`FUN_000db8e2`/`FUN_000de4f4`. The device-address byte at file `0x4B706` is `0xA0` (7-bit `0x50`). The firmware
and enumeration show no positive evidence of a direct SoC-to-M24C64 bus.

**Still open:** what the world-accessible guest node `/dev/i2c-0` physically connects to (its slave
population, including whether `0x50` is present). No `i2cdetect`/`0x50`-probe artifact exists in the
evidence roots `[U]`. Per the master layout above, only the VIP reaches the M24C64. The evidence does
not support the "world-accessible bus" framing in `VIP_CONTROL_ANALYSIS.txt` §8.2, in `HARDWARE_HYPERVISOR_ATTACK_VECTORS.md`'s
EEPROM-I2C table, and in `T1_NETWORK_AND_EEPROM_CAL_CONVERGENCE_AUG2026.md` §4.

**SELinux mode:** no
stock build runs SELinux permissive. Y177 and Y181 both run **ENFORCING** (`security/KERNEL_CVE_
ANALYSIS.txt` Appendix E.8, carried by the kernel-CVE security tree outside this corpus). SELinux gates I2C device access on all stock builds. The system is expected to deny `i2cdetect`/`i2cget`/`i2cset` from a shell, regardless of the world-writable device-node permissions above. World-accessible node
permissions are therefore **necessary but not sufficient** for a software-only bypass.

**CRC is not boot-time-enforced (empirical, `VIP_CONTROL_ANALYSIS.txt` §2.3):** a test set the VIN field (`0x05C0-0x05D1`) to all `0xFF`. The unit still booted into AAOS normally, with no factory reset, no boot failure, and no observable behavior change. If CRC validation exists at all for that region, the system does not check it at boot. It may only apply during OTA/SPS programming or dealer service modes. This is consistent with the §2 finding that the single-byte `0x0441` MEC flip needed no CRC recompute. It also corroborates that finding.

**EEPROM-I2C attack-vector catalog** (absorbed from `HARDWARE_HYPERVISOR_ATTACK_VECTORS.md`'s EEPROM I2C table. That document keeps a pointer here and keeps its own priority-matrix/tool-shopping-list framing):

| Attack | Difficulty | Value |
|---|---|---|
| Passive I2C sniff (logic analyzer on SDA/SCL) | Low | Directly observes which offsets the VIP reads at boot — resolves which structure-base region (§5.4) is actually touched |
| Active interposer (dual-bus, transparent proxy) | Medium | Injects modified bytes on read; VIP receives attacker-controlled data without desoldering the M24C64 |
| Full EEPROM emulation (RP2040 replaces M24C64) | Medium | Pre-loaded with modified image, all flags pre-flipped, USB interface for hot-update |
| Write-blocking interposer (suppress EEPROM writes) | Medium | Prevents the VIP from re-asserting lock bytes after a session — persistent unlock across reboots |
| Byte-mutation profiling of structure-base regions | Medium | Systematically mutate one byte per session via emulator to map the `0x0A00`/`0x0B00` structure-base regions (§5.4) without firmware source |

Note: `0x0A00`/`0x0B00` are structure-base addresses, not single flags (§5.4). The sniff/profiling
value above holds against the goal of mapping the structure, not the goal of finding a single-byte flag.

**Physical reference:** the chip sits near the VIP MCU on the PCB. A Pomona-clip-class programmer
(for example, XGecu) is enough for offline read/write without a logic-analyzer tap.

### 8.1 GPIO, serial, and kernel attack-surface findings

This subsection lists GPIO/serial/kernel findings for the DAC-level local hardware attack surface (I2C/GPIO/serial). All
examined builds (Y175/Y177/Y181) run SELinux **enforcing**. The DAC-level (file-mode) exposures below
exist on all builds regardless of SELinux mode. SELinux mode instead constrains which SELinux *domains* may reach them.

**GPIO (MCU reset/boot-mode control, `gpio458/460/464/466`):** the GPIO char devices `/dev/gpiochip0-3` are
`crw-------` root (0600): root-only, not world-writable. The `gpio458/459/460/463/464/466`
entries under `/sys/class/gpio/` are themselves **symlinks** (`lrwxrwxrwx`). Symlink mode bits
are always `0777` and carry no access meaning. `world_writable.txt` enumerates exactly two
world-writable nodes on the live unit: both are stock memcg `cgroup.event_control`, and neither is a GPIO
path. A direct capture closed the remaining gap: `ls /sys/class/gpio/gpio{458,460,464,466}/` returns
`Permission denied` to shell (uid 2000), and `export`/`unexport` read back as `?` (root-only). The
value/direction nodes are not stat-able, let alone writable, by a non-root process. A non-root
process cannot toggle these pins. A second agent confirmed this on 2026-10-05 (14-flip ledger).

**IPC/Serial:**
- `/dev/ttyS1` (1 Mbps, HDLC v16, 20 IPC channels to the VIP MCU — the channel-count/speed detail itself is `[U]`/unverifiable-from-live): owner `root:root`, SELinux `ipc_serial_device` confirmed, but the mode is **`crw-------` (0600, root-only)** `[C]` live-Y175 2026-10-05. It is **not** world-accessible. The IPC link to the VIP is DAC-closed.
- `/dev/ttyACM1`: `crw-rw-rw-` (0666, world-rw) confirmed, owner root, but the SELinux label is
  **`sxm_device`** (SiriusXM tuner serial) `[C]` live-Y175 2026-10-05. It is not a "Debug UART".
  This unit has no `/dev/ttyACM0`.

**Kernel exploitation surface (pointer only — the Key CVEs section of `../../platform/security.md` owns this. It is not restated here):** unpatched-kernel exposure (CVE-2024-53104, -36971, -53150, -53197)
tracks the kernel version/patch level of the build, not SELinux mode. SELinux enforcing on all builds
means MAC containment (neverallow rules) applies equally regardless of build. CAP_BPF plus SELinux
domain restrictions apply to the BPF verifier bypass (CVE-2023-2163) on all builds.
`CONFIG_SECURITY_YAMA` is not set, so ptrace scope is unrestricted at the YAMA layer on all builds.
SELinux domain rules still apply on top of that.

**Persistence:** §2 already covers EEPROM MEC state persistence (the bulk restore-to-ROM-defaults
path can re-lock the cells after re-validation), and §5.4 already covers the non-debug-mode disposition
of `0x0B41`. This section does not restate them.

## 9. Trim/theme calibration channel (channel b) — SoC side, code-verified

A second, independent EEPROM-adjacent channel exists alongside the MEC/ADB channel (a): the vehicle's
trim, model, and brand drive the AAOS boot animation and UI theme. The code-traced SoC chain is: `calserviced`
(HIDL `vendor.gm.calibrations@1.0::ICalibrationService`, backed by `VIPCALPAL` over IPC — **it gets
GMTrim/GMModel/GMBrand from the VIP, not from this EEPROM directly**) → `/system/bin/animengine` computes an integer AnimFlavor from the three IDs (log format `GMTrim: %d, GMModel: %d, GMBrand: %d -> AnimFlavor:%d`) → loads `/product/ro/anim/<N>/{graphics,audio}/…` → caches in `persist.sys.anim.flavor`. `/vendor/bin/hw/plmanager` triggers playback. Brand RRO overlays key on
GMBrand only (make-level: High Country and LTZ share the Chevrolet theme) `[C]`.

Enum values (from `/vendor/calibrations/CalSets.db`):
- GMTrim: HighCountry=1, LTZ=16
- GMModel: Silverado=4
- GMBrand: Chevrolet=3 `[S]`

**If the EEPROM-to-GMTrim translation exists, it is on the VIP side.** Its
input-to-output mapping remains unverified (§3). The SoC only receives the already-resolved GMTrim over IPC, and a raw `(1,16)` GMTrim byte
pair appears nowhere in an 8KB dump. This confirms the enum is not stored verbatim here `[C]`. The
candidate offset pair `0x0AA0`/`0x0AE5` (§5.4) remains an unconfirmed bench hypothesis for this
channel.

**Observation harness** (for flip-and-observe bench work once ADB is live via §2):

| Check | Shows |
|---|---|
| `adb logcat \| grep -i AnimFlavor` | Live `GMTrim/GMModel/GMBrand → AnimFlavor` at boot — reveals whether a flipped byte changed what the VIP reports |
| `getprop persist.sys.anim.flavor` | Active AnimFlavor index |
| `adb logcat -s calserviced`; `lshal \| grep -i calibrations` | VIP-sourced calibration values |
| `cmd overlay list` | Brand RRO (GMBrand) state |
| `ls /product/ro/anim` | Shipped flavor folders |

**Data-quality note:** one source dump (`Y181_ADB_enabled_HC.bin`) is valid only through `0x0B43`. Past that point, it is flat zero-fill (about 65% blank). Re-dump the full 8KB before you trust any offset past `0x0B43` in material sourced from that specific dump.

## 10. Guest-side ADB / MEC / reflash-security chain (pointer)

`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md §2.3.7` owns the complete SoC-side chain: `GMAuthManagerService`, the GM-cloud-signed ADB policy,
`gm_adb_auth_init`/`is_secure_mode`, MEC per-unit boot-log readings (Y175 stock `0x0`, bench-bypassed
`0xFF`), and the DID `0xF1A0` transmission/root/registration-limit analysis. See
[GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md §2.3.7](../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration).
This document continues to own only EEPROM layout and VIP binary analysis. It does not restate that chain here.

One EEPROM-relevant fact is worth stating at this seam: the VIP's DID `0xF1A0` (the MEC value it
transmits) does **not** appear in the extracted `vip_app_strings.tsv` INT_DID list (which runs
`F0F3/F0F4/F190/F198/F199/F1CB/F1CC/F1DB/F1DC/F0AB/41EB/4782/4787/F09A/F0B4`). The "`0xF1A0` =
Manufacturer Enable Counter" binding rests on the RH850 boot-UART log evidence cited at
GBUR §2.3.7, not on this firmware string export.

### 10.1 `SIGNATURE_BYPASS_TICKET` / `SECURE_UNLOCK_LEVEL` reflash-security primitives

The VIP issues `SIGNATURE_BYPASS_TICKET` (DID CUSTOM 18, CAN) via `VIPRequestManager`, and
the OTA installer trusts it on **presence alone**: `isSignatureBypassTicketPresent()` returns
`payload > 0` with no signature, nonce, or MAC check. `DelayedWKSApp`'s `ModulePart.verify()`
accepts a development-signed `VIP_APP` (module ID 1) or `VIP_BOOT` (module ID 71) package on
that basis alone (Java, paraphrased from the decompile):
```
if (moduleId == 1 || moduleId == 71) {
    if (isSignatureBypassTicketPresent()) return VERIFIED; // presence-only, no crypto check
}
```
`SECURE_UNLOCK_LEVEL` (DID CUSTOM 17, Ethernet) is dead code:
`DiagnosticDispatcher.getSecurityLevel()` has no caller. It exposes a graded enum ladder
(`None=0` ... `EndOfLife=95`) that no reachable path ever reads. `AllowDevSignedVIP` is
a debug-build-only SQLite flag. It is a separate mechanism from `UpdateService`'s own unrelated dev-signing flag of the same name. Do not conflate the two.

Empirically (`ecu80_READ.Txt`): the CSM's own `$27` seed comes back all-`0xFF` in the MEC-bypass
state. This closes the loop: the EEPROM MEC flip (§2) trivializes the VIP's `$27` response, so the
ticket-present check passes with no cryptographic gate, and the OTA installer accepts a
development-signed `VIP_APP`/`VIP_BOOT` package.

## 11. Calibration `$27` gate — open question (pointer)

Whether the ADB MEC flip (§2) also opens the calibration/diagnostic UDS `$27` SecurityAccess gate
(the lever behind calibration writes such as `SCREEN_RESOLUTION`) remains **open**. The following is
established:

- ADB path: VIP PROTOKEY module, reads EEPROM MEC, returns all-`0xFF` seed when MEC=bypass — confirmed
  by disasm + CAN capture (§2).
- Calibration path: SoC `diagnosticsd`'s own SecurityAccess handler — **a different code path**, not
  proven to share a single EEPROM-stored flag with the ADB path (`CALDEF_VIP_CALIBRATION_ANALYSIS.txt`
  §6.1 independently confirms the ADB-side mechanism and corroborates that CalDef calibrations
  (`DEVICE_REGISTRATION_ENABLE_CHECK_OVERRIDE`, `EXPIRATION_ENFORCEMENT`, `GIS763_PROGRAMMING_ENABLED`,
  `SECURITY_EVENT_LOGGING_ENABLED`) do **not** affect ADB authentication — a one-way confirmation, not
  a mechanism-sharing proof).
- The "different flag" candidates for the calibration gate (`0x04A0`, `0x04C0`, `0x0A40`, `0x0BE0`)
  are the four addressed in §5.2/§5.4: they hold no stored feature data (§5.4), so they are not the
  gate.
- The live-T1 Ethernet result for this specific gate (31-byte all-FF seed, 12-zero-byte response
  accepted with `67 02`) is owned by
  [`../../diagnostics/diagnosticsd_security_access.md`](../../diagnostics/diagnosticsd_security_access.md#live-t1-securityaccess) —
  do not restate it here.
- In-band path if proven: if either world-writable I2C bus (§8) reaches the M24C64, an ADB shell
  (obtained via the §2 MEC flip) could probe for a separate calibration-gate flag without a hardware
  programmer — contingent entirely on the unresolved bus-mapping question in §8.

**Practical implication:** do not assume the ADB MEC flip opens the calibration gate. The two paths share the VIP/EEPROM anchor layer. They do not share one proven flag.

## 13. Appendix: marker-rotation and `$27`/ICUSB raw data

This appendix holds raw data that has
no other home in this corpus: marker-rotation sample tables (§13.1) and VIP `$27`/ICUSB subroutine
addresses (§13.2). The live conclusions for these offsets are in §2, §5.2, §5.4, §5.8 and in
`eeprom/Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md`.

### 13.1 Marker-rotation raw data (Feb 2026, Y181 USB reflash of identical firmware PN `86331656`)

These are observed marker-byte samples per address, across three dump states (stock pre-reflash,
post-Y181-reflash, and ADB_enabled). The marker/framing bytes changed at 31+ addresses while all data values stayed identical:

| Address | Stock (pre-reflash) | Post-Y181 Reflash | ADB_enabled |
|---------|--------------------|--------------------|-------------|
| 0x0440 | `0xC3` | `0x69` | `0x5A` |
| 0x0A80 | `0xFF` (empty) | `0xF0` | `0x5A` |
| 0x0B40 | `0x69` | `0x5A` | `0x69` |
| 0x1A00 | `0x69` | `0x69` | — |

Marker transition map — marker-pair transitions observed across the same reflash (`SBI` term
normalized to MEC), with occurrence counts and affected regions:

| Marker transition | Count | Affected regions |
|-----------|-------|-----------------|
| `0xC3` → `0x69` | 4 | Primary MEC, display/color calibration |
| `0x5A` → `0xF0` | 8 | VIN, display settings, brightness, volume, VIN suffix |
| `0x69` → `0x5A` | 3 | Secondary serial, debug mode, touch version |
| `0xF0` → `0x5A` | 4+ | Unknown toggle, all audio tables (0x1040-0x1280) |
| `0x69` → `0xC3` | 1 | Feature toggle (0x0BC0) |
| `0x69` → `0xF0` | 1 | CRC #1 (0x16E0) |

This is not a consistent permutation. Individual addresses map to different new markers.

These markers stayed unchanged across the same reflash: boot/init flags `0x0000`/`0x0020`/`0x0040` (always
`0x69`); security configs `0x0400`/`0x0420` (always `0x69`); HW part number / unidentified
`0x0460`/`0x0480` (always `0xF0`); device ID strings `0x0500-0x05A0` (always `0xF0`); tertiary
security `0x1A00` (always `0x69`); secure boot hash `0x1F60` (always `0x69`).

These are CRC version-counter raw samples (stock versus post-reflash). §6 above already states the upper-word step `0x0013→0x0104` generically. These are the specific per-block byte values behind it:

| CRC | Stock | Post-Reflash | Delta |
|-----|-------|-------------|-------|
| CRC #1 (0x16E0) | `00 0013 1531` | `00 0104 9F67` | Upper: 0x0013→0x0104 |
| CRC #2 (0x19E0) | `00 0013 0DB5` | `00 0104 17F8` | Upper: 0x0013→0x0104 |
| Data CRC (0x1B40) | `00 0013 189D` | `00 0104 A314` | Upper: 0x0013→0x0104 |

USB update package manifest (Y181, no SPS calibration files present):

| File | Module | Size | Identical to Previous Y181 |
|------|--------|------|---------------------------|
| 86331656 | VIP_APP | 1.84 MB | Yes (byte-for-byte) |
| 85056831 | VIP_BOOT | 1.84 MB | Yes (byte-for-byte) |
| 86331654 | SOC_SYSTEM | 1.45 GB | — |
| 86331636 | SOC_PRODUCT | 1.32 GB | — |
| 86331650 | SOC_VENDOR | 145 MB | — |
| 86331652 | SOC_BOOT | 64 MB | — |
| 85098662 | SOC_HOSTOS | 14 MB | — |
| + 8 more | GPS, Tuner, SXM, etc. | — | — |

**CRC-block sample, clean-room triple read of `dump.bin` (a `26_HC_A11` session dump)** — raw 5-byte blocks: `00 00 58 96 98` (`0x16E0`), `00 00 57 F2 74` (`0x19E0`), `00 00 58 9B AD` (`0x1B40`). The upper words (stored bytes `58 00`/`57 00`/`58 00`, LE u16 = `0x0058`/`0x0057`/`0x0058`) cluster tightly with ±1 drift. This matches the `[00][upper version word][lower hash/CRC word]` structure in §6.

### 13.2 VIP `$27`/ICUSB subroutine addresses

- `0xb6652`: level-range mapping/validation, called from the `$27` validator at `0xb67d0`.
- `0xaee28`: slot/state clear, called from the same validator.
- `0xb6680`: feature-state check — loads RAM `0x71e0`, compares against `3`.
- `0xb6690`: debug-state check — loads RAM `0x71ed`, checks if zero.
- ICUSB enable logic in VIP_APP at `0x9ce22`: loads RAM `0x714f`, compares to `1`, and on match
  calls ICUSB init at `0x97d78`. RAM `0x714f` is described as the register that holds the processed ICUSB-enable state fed by the MEC value plus the `0xb67d0` validation result.

These addresses are not independently re-verified. §1 defers VIP `$27`-validator subroutine detail to `VIP_FIRMWARE_Y177_Y181_COMPARISON.md`/`VIP_SECURITYACCESS_SEED_KEY_STATE_MACHINE.md`. This ICUSB-chain detail is not present in either of those or in `Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md`.

## Open conflicts

1. **MEC value semantics — ADB gate settled; increment trigger open.** The ADB-gate
   condition is code-verified: any nonzero MEC in `[1,255]` makes `adbd` skip GM's ADB
   client-cert check (bypass). MEC 0, a query failure, or MEC ≥256 fail closed (the system
   enforces the cert check). Static evidence `../../eeprom/README.md:42-51`. Code-verified 2026-08-26 in
   `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` §2.3.7. It is a binary condition, not a graded one, so the
   "MEC 244 = production/locked" label is wrong per this evidence (ADB is accessible at MEC 244),
   and this is not a live contradiction. This document, `VIP_CONTROL_ANALYSIS.txt` (§7 bypass table),
   the §10 Y181 boot-log evidence (`0xFF` = MEC-set bench unit), and
   the per-unit table in `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` §2.3.6-7 (207/227/241/244/0 across
   Y175/Y181/Y181B) are all consistent with it. §10's binary consumer behavior confirms no
   grading exists downstream. Code also identifies the value's rate of change (VIP_APP
   `FUN_0009ee42`, file 0x9EE42): when event flag `DAT_febd373b == 2`, mirror
   `DAT_febd83d1 != 0`, and pending `DAT_febe715d != 0xff`, it increments the pending counter
   (`DAT_febe715d++`, capped 0xff). It then applies that amount as a decrement
   `min(mirror, pending)` to the persisted mirror `DAT_febd83d1` via `FUN_0009ed2e` →
   `FUN_0008c85c`, with reset via `FUN_0009ec2e` (0x9ec2e). The increment mechanism itself is code-verified. The trace follows the condition that sets `DAT_febd3725 = 2`. `FUN_0009ee42` reads this condition via `FUN_0008ef88` to gate the increment. The condition traces to one writer function, `FUN_0008d99a`, with two call sites. `FUN_0009c5fc` always writes 0, never 2. The other call site is a `jarl` call to `FUN_0008d99a` at VIP_APP `0x9c730`. This call site is byte-verified. Raw bytes `bf ff 6a 12` carry the `bf ff` `jarl` signature. Ghidra tags it UNCONDITIONAL_CALL to `FUN_0008d99a`. However, the call site lies outside any defined function (gap `0x9c658`-`0x9c7e7`), with zero verified inbound references. Its reachability is therefore unestablished in current analysis.
   ## Unverified: whether the `0x9c730` call site (and thus the `DAT_febd3725 = 2` write) is reachable. The call-instruction identity (`jarl` → `FUN_0008d99a`) is byte-verified. The reachability question needs a Ghidra function definition and reachability analysis at VIP_APP 0x9c730. No function boundary is defined, and there are zero inbound references in current analysis.
   The per-unit values reflect each unit's accumulated increment-then-decrement count.

## External sources / references

- **AUTOSAR_SWS_NVRAMManager R22-11**, Chapter 10 (ECUC) — `NvMBlockManagementType` (ECUC_NvM_00062,
  symbolic enumeration only) and `NvMNvBlockNum` (ECUC_NvM_00480, the REDUNDANT/NATIVE discriminator).
- **AUTOSAR_SWS_CRCLibrary** — `Crc_CalculateCRC16()`, seed `0xFFFF`, poly `0x1021`.
- **Renesas Application Note R01AN2296EJ** — RH850 Flash Self-Programming Library, same CRC-16/
  CCITT-FALSE for flash-block CRC verification.
- **Renesas R20UT2846EJ (CC-RH ABI)** — natural struct packing explaining the 12-byte descriptor size.
- **CVE-2025-32058 / Black Hat Asia 2025** — Nissan Leaf RH850 Virgin status byte and INC-protocol port
  map, cross-platform corroboration for the MEC 0x00/0xFF convention.
- **Willem Melching, DEF CON 30 Automotive Village (2022)** — Toyota EPS RH850 NvM header research. The
  block-ID-first hypothesis was tested and refuted against this platform's descriptor table.
