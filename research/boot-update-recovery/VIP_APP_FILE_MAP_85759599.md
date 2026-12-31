# VIP_APP File Map `85759599`

## Scope
This is a structural map of the Renesas RH850/F1K `VIP_APP` application firmware (Y175 pinned
reference, part `85759599`). It covers the memory layout, function-density distribution, named-function
inventory, largest functions, security/protocol-string cross-reference, entry-point trace, and
the address-level location of the CAN613/614 debug interface. `CANABLE_CALIBRATION_BENCH_TRIALS.md`
cites that interface by file-offset. This document does not restate the
calibration-signature/SBA-ticket bypass mechanism itself (`CANABLE_CALIBRATION_BENCH_TRIALS.md`,
`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`) or the RH850 hardware facts
(`../../hardware/module/vip_mcu.md`). Instead it cites them by address.

## Evidence legend
- `[C]`: a live Ghidra REST query against the pre-analyzed program database confirms this.
- `[D]`: decompilation/disassembly of the function body confirms this.
- `[U]`: unverified / open question.

Unless noted, every address/size below is `[C]`. The source is
`evidence/ghidra-projects/85759599_rh850` (program `VIP_APP_85759599`).

## Related
- `CANABLE_CALIBRATION_BENCH_TRIALS.md`: the SBA-ticket RAM-exception finding this doc's
  CAN613/614 section supports.
- `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`: SBA ticket, signature verifier, ProtoKey
  chain — central reference.
- `VIP_BOOT_FILE_MAP_85056831.md`: the bootloader that hands off to this image.
- `../../hardware/module/vip_mcu.md`: RH850 silicon memory map.
- `../../platform/vip_ipc_ghs.md`: VIP role in the dual-processor architecture.

## Module identity
The USB delivery-package file `85759599` (`…/Y175/USB_Files/85759599`) is a 1,934,214 B
container.

The unwrapped program `VIP_APP_85759599` has these properties:
- Format: RH850:LE:32
- Processor variant: `Zeekr-RH850`
- Image base: `0x00000000`
- Address range: `0x00000000`–`0x001d8385`
- **12,932 functions**
- 7 external imports
- One marked entry point: `0x000e5924`
- SHA-256: `d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239` (matches the
  pinned reference hash cited throughout `CANABLE_CALIBRATION_BENCH_TRIALS.md` and
  `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`)

## Memory layout
One flat `ram` segment spans `0x00000000`–`0x001d8385` (1,934,214 B, rwx, fully initialized). It
is a raw flash dump. The Ghidra block level has no separate code or data partition.

**Function density** (20 buckets, ~`0x179c6` B each): essentially all code lives in
`0x00000000`–`0x00103b81` (~12,880 functions, 99.6%), with a peak around `0x0008daa4`–`0x000bce2f`.
Everything above ~`0x00104000` (the top 55% of the image, ~870 KB) is almost entirely
calibration/const data tables, with only ~50 stub functions (≈68 B).

## Named functions — none; this is a fresh-analysis baseline
This program database contains zero human-renamed functions. All 12,932 names are Ghidra
or compiler defaults (`FUN_<addr>`, `thunk_FUN_<addr>`, `switchD_<addr>::caseD_<n>`). Of those,
667 are non-`FUN_<addr>`-pattern names, but still auto-generated:
- 506 `thunk_FUN_*` (354 distinct targets — compiler jump/veneer thunks)
- 154 `switchD_*::caseD_*`/`::default` (Ghidra switch-table stubs)
- 7 `thunk_EXT_FUN_*` (veneers to the 7 external imports at `0x0003e3c0`–`0x0003f47c`)

This `.gpr` does not persist the signature verifier, the
SBA-ticket chain, or CAN613/614 as renames. The address citations below do not rename the
functions in the project.

## Largest functions (top of the size distribution)
- Median function size: 18 B
- Mean function size: 44 B
- Functions over 68 B: 1,820
- Functions that are `is_thunk`: 523

| Size | Address |
|---|---|
| 7,932 B | `0x000f5f02` |
| 5,964 B | `0x00086a1c` |
| 4,580 B | `0x0001e556` |
| 3,470 B | `0x000211a4` (non-contiguous body) |
| 2,664 B | `0x000b7bc6` |
| 2,442 B | `0x0001076a` |
| 2,080 B | `0x0003d404` |
| 2,064 B | `0x0004758c` (non-contiguous body) |
| 1,856 B | `0x000fd916` |
| 1,834 B | `0x000a9416` |

Full top-30 via `/functions` re-query against the live project. See Provenance.

## CAN613/614 debug interface — located and structurally confirmed

This section resolves two file-offset citations from `CANABLE_CALIBRATION_BENCH_TRIALS.md`
against this live program. That document says: "dispatch at file offset `E5348` indexes the
compiled table at runtime `73524`". It also says: "its compiled callback at `10DA5A` maps to
file offset `E5FE0`".

| Cited address | Status |
|---|---|
| `0x000e5348` | `[D]` `FUN_000e5348`, 64 B. Reads the command byte from `*param_2`, checks mode flag `DAT_febd5d2d`, and for values `< 0xC0` does a 4-byte function-pointer lookup at `uVar1*4 - 0x142a310` (RAM `0xFEBD5CF0`) and tail-calls through it. The XCP-style command dispatcher. |
| `0x000e5fe0`–`0x000e6050` | `[D]` The receive handler. Filters the incoming CAN ID against a runtime-configured 16-bit word at RAM `0x710b0`, copies ≤8 payload bytes into RAM buffer `0xFEBEBAE4`, then at `0x0e604a` tail-calls the dispatcher above with that buffer. |
| `0x0010da5a` | `[D]` Not connected to CAN613/614. Sits inside an 888,976-byte run of unprogrammed flash (`0xFF`, spanning `0x0FF2F2`–`0x1D8381`); a decompiler can mis-render `0xFFFFFFFF` as a plausible-looking instruction. |

**Serviced CAN ID:** the RX filter value at RAM `0x710b0` is runtime-provisioned (loaded from
`.data`, not a hard-coded literal in the static image). The identification as `613` comes from
prior research's external correlation, not from a value in this trace.

Two adjacent RAM config words (`0x710b2`, `0x710b4`) feed a sibling leaf function. They also feed
the TX/poll handler `FUN_000e5f78`. This handler operates on the adjacent struct `0xFEBEBADC`.
The cyclic scheduler at `0x99080` calls it — the response/"614" side. RX is callback-driven. TX
is scheduler-polled.

**Unresolved:** this review did not locate the call that installs the RX handler's address into
the CAN driver's RAM callback table. The handler's address (`0xe5fe0`) never appears as a static
literal anywhere in the image (checked: no `mov imm32`, no `movhi`/`movea` pair, no
`jarl`/`jr`). This is consistent with runtime installation via a `.data` ROM-to-RAM copy, rather
than a static reference.

**Opcode semantics:** the dispatcher is structurally confirmed, but it carries no human-readable
name in this project. The XCP opcode meanings (`SET_MTA`/`DOWNLOAD`/etc.) exist only as prose
cross-referenced against Vector's open-source XCPlite header, not as Ghidra renames.

### Can CAN613/614 produce a *persistent* (reboot-surviving) calibration change?

**Single-command persistent write: no.** `[D]` Zero call sites inside the CAN613/614 module
(`0xe3800`–`0xe6300`) target any write-path trigger. The write-path triggers are the
per-CalGroup wrappers at `0x558ba+`, `FUN_0005540c`, `FUN_00096900`, and `FUN_00072d00`. The
module's outbound calls go only to generic helpers. 613/614 is an XCP-style arbitrary-RAM
read/write (`DOWNLOAD`/`UPLOAD`, the byte-copy loop at `0xe53c8`–`0xe53fc`). It cannot persist a
calibration by one command.
A callback registry populates the `cmd<0xC0` handler table at `0xFEBD5CF0` at runtime.
No one can statically enumerate the handler set. 613/614 handlers take a raw CAN buffer
(`param_2 = byte*`). Every write-path function instead takes a CalGroup-ID/struct wired to the
calibration subsystem.

**The real per-CalGroup EEPROM writer, located.** `[D]` The chain is:
`"[CAL] EEPROM Write Failure for CalGroup-%d"` (15 copies) → 15 near-identical wrappers at
`0x558ba`–`0x55e60` (+ a 16th at `0x55fba`) → `FUN_0005540c` (retry ≤3, emits the failure log)
→ `FUN_0005bf68` → `FUN_00072d00`. The writer does not bit-bang I2C. Instead, it writes a
2-byte job record (`DAT_febe196c = 0x10` opcode, `DAT_febe196d = group`). It then polls an
NvM-engine-ready event-flag (`FUN_00076272(8)`).

Physical persistence is asynchronous. The writer queues the job to the NvM/MemIf engine. A
background task then performs the medium access. No `0x50`/`0xA0` slave-address constant or
RIIC register write appears in this writer's call tree.

**Background commit task.** `[D]` A periodic scheduler task (`FUN_000a32ec` MainFunction →
`FUN_000d218e` → `FUN_00096900`) scans a per-CalGroup dirty/pending table (indices `0x49fb2`/
`0x49fb3`, records `0x49d3c`). For any group marked pending, it calls every CalGroup wrapper in
sequence and submits the write jobs. Write gate in `FUN_0005540c`:
`DAT_febd0bbc != 0 && group < 0xf && DAT_febd0bba != group`.

`[U]` Unresolved, strong-inference not end-to-end-proven. A 613/614 RAM-write could overwrite a
CalGroup's RAM shadow and set its dirty/pending flag. The background task would then persist
this to EEPROM without SecurityAccess. This review did not prove the dirty-flag/shadow forge
end-to-end.

`[D]` The firmware-intended UDS path (SecurityAccess `$27` → `$2E`/`$31`/`$36`-`$37` → the same
per-CalGroup writer) also reaches EEPROM. It requires a real seed/key.

## Security / protocol strings — present, but not auto-cross-referenced

A `/strings` search found: checksum(5), signature(2), SBA(27), Ticket(19), ProtoKey(15),
CONNECT(9), DOWNLOAD(3), UDS(2), seed(18), unlock(3). It found zero hits for Harman, digest,
XCP, SET_MTA, UPLOAD, SecurityAccess. This is consistent with an XCP interface that dispatches
by raw numeric opcode, not descriptive strings.

This firmware loads log/format strings indirectly (pointer-table driven). Of 1,731 defined
strings, only 21 carry a Ghidra-resolved `/xrefs_to` reference. Almost none of the security
strings below bind to a function that consumes them automatically.

| Subsystem (log tag) | Representative string address(es) | Resolved function | Purpose |
|---|---|---|---|
| `[SBAT]` SBA ticket validation | `0x000065fa`–`0x00006c02` (27 strings) | none real | ECU_ID + app/key NBID (anti-rollback) version checks — the SBA-ticket mechanism exploited via the RAM-exception finding |
| `[PROTOKEY]` GMLAN seed/key caching | `0x0000af46`–`0x0000b212` (15) | none | Fetches/caches seeds from BCM over GMLAN, checksum-validates, gated by `Bis_Seed_Cache_Lock` |
| `[OTA_DIAG]` OTA seed request | `0x0000a4f2`–`0x0000a5fe` (5) | none | SecurityAccess seed request for OTA; includes a test-only seed override |
| `[AME_DIAG]` ICUSB unlock | `0x00007bbe`–`0x00007d16` | **`FUN_000b9e12`** (420 B) | Master/Unlock key provisioning + checksum for the ICUSB (USB) feature enable — the one subsystem here with a resolved consuming function |
| `[EXT_DIAG]`/`[J6_CDD]` calibration download | `0x0000269e`, `0x000135e2`, `0x0001362a` | none | UDS `RequestDownload` (`0x34`) calibration transfer to the SoC |
| `[J6_CDD]` ProtoKey forwarding | `0x0001658e`, `0x000165d2` | none | Forwards ProtoKey to the SoC over `SERIAL_IPC_PROTO_KEY_CHANNEL` |
| `[PLC]` DCM session-state signature | `0x0000918a`–`0x000091e6` | none | 32-bit "Signature" guarding persisted DCM/session state across resets |

## Entry point (`0x000e5924`)

`[D]` This is not a cold-boot reset vector. It is 38 B (`0x000e5924`–`0x000e5949`), referenced
from a data pointer slot at `0x00000788` (low vector-table region).

Its disassembly conditionally adjusts a global accumulator at on-chip SRAM address
`0xFEBD5D30` (outside the 0–`0x1d8385` image — real silicon address space). It stores a
register through a pointer. It then tail-calls `thunk_FUN_000ede90`. This thunk reads the
RH850 **EIWR** (exception-level working register). It decrements a context counter.

This is an exception/interrupt-level handler reached through the vector table, not startup
code. Ghidra labels it the entry point because it is the sole exported symbol. The reset
vector sits elsewhere near address 0.

## CAN-received signal fate

Classification of what happens to a signal after CAN reception. Five outcomes exist. Every
RX-table entry falls into exactly one.

| # | Outcome | Example ID(s) | Mechanism | Evidence |
|---|---|---|---|---|
| 1 | Not received | `0C1`, `0C9`, `0F1` | Absent from the 299-entry CanIf table and outside the `0x100`–`0x1FF` NM range | `[D]` |
| 2 | Received, NM-only | `1E5`, `1F1` | Matches the slot-1 range entry only; treated as bus-active/partial-network keep-alive; zero payload bytes copied | `[D]` |
| 3 | Received, decoded, consumed locally | `4DA` (door), `4BE` (valet), `40B`/`264` (gear) | Reaches `Com_ReceiveSignal` (`FUN_000c8f6a`) via one of its 162 Ghidra-resolved callers; drives the SystemState HSM or a dedicated SRAM flag | `[D]` |
| 4 | Received, decoded, pushed to SoC | Gear/PRNDL (channel 4), accel/gyro/temp/wheeltick (`FUN_0009902e`) | A dedicated function reads the decoded SRAM value and transmits it over one fixed IPC channel | `[D]` |
| 5 | Received, decoded, never read by anything | `4D8`, `49B`, `561`, `492`, `4D4` (~250 signals total) | Decoded into shadow storage at `0xfebdaae2 + signal-offset`; zero consumers found, no SoC pull path exists (below) | `[D]` |

`[U]` Unresolved: outcome 5 is the largest bucket by signal count. The current explanation is a
single firmware image shared across multiple vehicle trims/configurations (consistent with the
CalDef/calibration architecture elsewhere in this corpus). Under this explanation, these
signals apply to another trim. This review did not verify that against another trim's firmware.

Outcome is per-signal, not per-ID. A whole-image scan covered 1,069 distinct consumed signal
IDs across 1,309 consumer sites. The scan confirmed 7 of the 9 richest unnamed IDs as fully
outcome-5: `492`, `495`, `496`, `497`, `49A`, `49B`, `561`. None of their 42–64 signals is
consumed anywhere.

Two exceptions exist. **`4D8`** is mixed. Signal `0xB05` (its door-position bit) is outcome-3.
Its other 48 signals are outcome-5. **`4D4`** has one signal (`0x15D`) read into a local
variable and discarded without use — a read-and-drop, functionally outcome-5.

### No SoC pull-access to the Com shadow buffer

This section asks whether the SoC reads outcome-5 signals on demand. The alternative is that
VIP pushes them to the SoC.

| Check | Result | Evidence |
|---|---|---|
| Callers of `Com_ReceiveSignal` (1,309 call sites) | 162 resolved to a Ghidra function; 1,147 unattributed (`from_function: null`). One resolved caller, `FUN_00066ce4` (reads signals `0xDA0`/`0xDA1`), sits inside the `0x56e00`–`0x84000` IPC-code range. It has zero reachable callers anywhere in the image (every branch and every 32-bit pointer word scanned for its address and its two entry-wrapper addresses — none found). Dead/vestigial code; its internal shape is one-way push (read Com buffer → SRAM → mailbox notify), not request/response. | `[D]` |
| Incoming IPC dispatch (J6_CDD control channel) | Fixed command switch (display, animation, valet, power-level, RTC, cal-download); unknown IDs rejected and logged | `[D]` |
| Channel-7 UDS/DID proxy | Serves only a fixed identity/calibration DID list from NvM/EEPROM — not the Com shadow buffer | `[D]` |
| UDS `ReadMemoryByAddress` (service `0x23`) | Not present anywhere in this firmware — no string, no handler | `[D]` |

`[D]` Outcome-5 signals are write-only. No read path exists in either direction, for all 1,309
`Com_ReceiveSignal` call sites.

## SystemState HSM and the audio-cue mechanism

`0xfebd22e8` is a hierarchical state machine built on the QP framework ("SystemState").
`FUN_00085cfe` dispatches it synchronously (run-to-completion, not a queue). `[D]` Its
vocabulary covers power/lifecycle/activation only. It has about 115 `ev*` strings. Its states
include `HmiInactive`, `Propulsion`, `Accessory`, `LocalInfotainment`, `LocalValet`,
`TheftLocked`, and `RemoteVehicleProgramming`.

No chime event exists in it. Door open/close (`4DA` → `FUN_0006f48c`) posts into this
machine as a wake/activation input, not a chime signal.

| Fact | Status |
|---|---|
| No chime/tone/beep string anywhere in the image | `[D]` |
| `PlayAudioCue` (`FUN_00089b3e`, thunk `0x50fbe`) has exactly 3 call sites, hardcoded cue IDs 2/3/4 | `[D]` |
| Seatbelt/turn-signal chime support does not exist in this firmware | `[D]` |
| Every cue is sent as a 2-byte IPC message (opcode `0x42`, channel 2) to the SoC — VIP never renders audio | `[D]` |
| VIP's direct audio-hardware authority is the amplifier (TAS6424L: mute/enable/routing) plus relaying GMLAN chime-config fields (`ChimSnkLvl`, speaker position) | `[D]` |

`0xfebd22e8` is statically initialized from ROM at file `0xf98ee`. This ROM data has four
parts:
- A 242-state table at `0x11232`, 28 B/entry
- 12 B transition records
- A 302-entry array at `0xF9916`
- State 125 cross-validates as `HmiInactive`

`[D]` No state uses `PlayAudioCue` as an entry or exit action. All three cue
sites are attached to transition records, confirmed across all 5 HSM instances in the image.

Unresolved: two passes dispute the `0xF9916` byte-layout. One reads it as a
302-entry state-name table (state 125 = `HmiInactive` cross-validates). The other reads it as
an array of 32-bit values that point into code (`0x36xxx`–`0x38xxx`). This is not adjudicated.
The state-125 behavioral match cross-validates the door/chime HSM conclusions below,
independently of the table-format question.

Door event, from the rest state `HmiInactive` (state 125):
- `evDriverDoorOpen` (15) → internal transition (no state change), action `0x705ac`
  (sets a wake flag) — plays no cue.
- `evDriverDoorClosed` (14) → internal transition, action `0x7053a` = `PlayAudioCue(2)`,
  guarded by `0x70454`.

Door-open is silent. Door-close plays cue 2. The other two cue call sites (3 and 4) are on HMI
wake/sleep-animation-junction transitions unrelated to the door:
- `Start`/`AnimationInit` entry junctions → cue 3/2
- `LocalInfotainment`/`ValetMode`/`LocalPhone` exit-to-inactive junctions → cue 4

Neither is tied to shutdown or suspend.

`[U]` Unresolved: chimes might survive an AAOS/Android reboot, as documented elsewhere in this
corpus. If so, the consistent explanation is a GHS-hosted audio domain outside the Android VM.
This domain would render the cue.

`[D]` The GHS HostOS binary (`85098662`) has a standalone `Chimes_InitialTask`. It holds 71
embedded PCM clips. It drives the Dirana-3 DSP and blocks the amp/DSP control messages from the
Android guest (`GHS_FILE_MAP_85098662.md`). Unresolved: the channel/opcode match to VIP's
`channel 2`/`0x42` is not byte-confirmed on either side.

## SoC power-on and the ELK boot-mode trigger

Whether vehicle CAN state (gear, Park, ignition) gates SoC power-on or the CAN-reachable
ELK/Fastboot trigger (`../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`'s
cold-entry selector trace). No, for both.

| Claim | Status | Evidence |
|---|---|---|
| Gear SRAM value has exactly one consumer (channel-4 SoC transmitter) | `[D]` | No power-sequencing, shutdown, reset-reason, or ELK function reads it |
| SoC power-on preconditions are wake-factor/power-button/battery-SOC/EEPROM-timer-driven (`cal_startup_delay_wait_timeout_msec`, `cal_startup_fault_timeout_sec`, `cal_str_mode_soc_min_threshold_1..3`) | `[D]` | 2026-11-17 cold-power bench test: SoC reached `evSoC_StartupComplete` (~5.5s) with zero CAN frames on the bus |
| ELK trigger reachable only via UDS RoutineControl `31 01 F0 00 81 80 03` on the diagnostic interface | `[D]` | Not one of the 299 application RX IDs; absent from the 221-entry I/O-control DID table |
| ELK dispatcher `FUN_000571e8` enforces diagnostic SecurityAccess + a separate app-security SRAM word (`_DAT_febd0cf8`) — no vehicle-state check | `[D]` | Scans 131 descriptors at `DAT_0002e700`, matches selector `0x8180` |
| On success: `FUN_000757d4` → `FUN_00075794` sends IPC byte `0xE0` to the SoC on channel 12, then VIP controlled-reset, steering SoC boot into `kernelflinger`/ELK | `[C]` live-tested | Forcing the app-security word produced `Diag Elk Reboot Req` → `Elk Reboot Response 0` → controlled reset → SoC re-enumerated in `kernelflinger-07.02-userdebug`/ELK |

**SoC power rail.** `[D]` VIP asserts SoC power via direct RH850 GPIO/port-register
writes — not a PMIC/I2C transaction. Register base `0xFFC10100`+4×port (PSRn,
set/reset) / `0xFFC10200`+4×port (PPRn, read). A two-stage sequence: `0x71c04` gates purely
on battery-voltage ADC (~9–16 V window, no vehicle-CAN-state check), then `0x71d64` asserts the
SoC-side rails and sets flag `0xFEBD2A04`. The `"[Power]MCU power On and resume Soc"` log string
belongs only to the S2R-resume pulse (`0x71ce6`), not the cold-boot path.

**No VIP influence over the SoC's own platform firmware (IFWI/BIOS/ME).** `[D]` VIP's only
SoC-facing actions are:
- Power/reset GPIO gating
- The `SoCReqType` reset-reason record
- The ELK/`0xE0` trigger above

The `SoCReqType` record governs VIP's own next boot stage only: shutdown, controlled-reset,
VIP-bootloader-reentry, or over-temp. It does not govern the SoC's boot target. See
`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`'s "Boot Reason Record" section.

None of these write into a storage medium the Atom's own firmware loads from. Ruled out: both
VIP_APP and VIP_BOOT give zero hits for
`IFWI`/`BIOS`/`UEFI`/`capsule`/`ME_RST`/`PLTRST`/`RTCRST`/`flash descriptor`. There is no eSPI/LPC
controller. The only SPI master found (`CSIH`, `0xFFCA`/`0xFFCB`) drives VIP's own `[SFLASH]`
serial-NOR chip and an automotive Ethernet switch from Marvell ("Leo"). It shares neither
device with the SoC.

No GPIO pin beyond the documented power/reset/amp/Ethernet-switch set resembles a
BIOS-recovery or ME-disable strap. The Remote Reflash (SWDL) and UDS 0x34/0x36/0x37 download
paths move VIP calibration data, never an SoC firmware image. VIP_BOOT's own flash-update
strings show the SoC drives VIP's bootloader update, not the reverse. One string reads:
"Waiting for the SOC to intiate a reset to complete the bootloader update". VIP's profile
matches a companion/gateway MCU on a UART/CAN link. It has neither the code nor the hardware
interface of an EC/BMC-class supervisor with access to a host's BIOS flash.

### `[SFLASH]` — VIP's own serial-NOR

`[D]` A complete generic SPI-NOR driver sits on CSIH channel 6 (file `0x6d490`–`0x6d930`). This
review independently re-derived the string base-delta `K=0x27A7A`, because Ghidra's
auto-analysis of this region is wrong. `/xrefs_to` was non-functional for it.

The driver's command set:
- WREN `0x06`
- RDSR `0x05`
- WRSR `0x01`
- 4 KB sub-sector erase `0x20`
- 256 B page program `0x02`
- 256 B page read `0x03`
- 24-bit addressing (≤16 MB)
- 5000-retry busy-poll

This is a generic command set for SPI-NOR, not a proprietary device. The shared CSIH bus's
other channels are the Marvell/Leo Ethernet switch (CS4/5), not another storage device (16-bit
register-swap traffic, no NOR command set).

Physical ground truth: the owner confirmed only one TSSOP-8 storage IC on the board, beside the
VIP: the ST M24C64 I2C EEPROM mapped in `../../hardware/module/eeprom.md`. There is no second
discrete storage chip.

- `FUN_000e1258`/`FUN_000e13b2`/`FUN_000e040e` manipulate RAM block-status tables only. They
  never call into the SPI-NOR driver's transfer functions. The cal write path is
  `FUN_000558ba` → `FUN_000e13b2`. The cal read path is `FUN_0004f6ba` → `FUN_000555b0`. Both
  are RAM-shadow-only. The M24C64 I2C EEPROM backs that RAM shadow (per
  `hardware/module/eeprom.md`'s physically-confirmed byte-offset map), not this SPI driver.
- CSIH is not I2C and cannot address the M24C64. CSIH is clocked SPI (WREN/RDSR/WRSR/erase/program/
  read is a SPI-NOR command set, electrically incompatible with an I2C part). The on-chip RIIC
  (I2C) peripheral (`0xFFCA0000`) is disabled: one reset-only write at init, its register table
  otherwise unreferenced.
- The SPI-NOR driver is real compiled-in code. Its handler sits in a live, populated dispatch
  table alongside other live NvM/SWC handlers. CSIH is brought up and used for the Marvell/Leo
  Ethernet switch. But on this board variant, the driver has no populated storage chip. The
  best explanation is a generic MemStack backend, compiled in for a hardware configuration
  this board does not use.

Calibrations/SBAT/BootCounter/PIM live on the M24C64 (consistent with
`hardware/module/eeprom.md`'s offset map), reached through the RAM-shadow CalGroup/NvM layer
above — not through this `[SFLASH]` SPI-NOR driver.

Unresolved: how the RAM shadow reaches the physical M24C64 (the last-mile bus). This review
found no bit-banged I2C transaction to the EEPROM's slave address. The one confirmed
bit-banged I2C in this image targets an unrelated `[ELMOS_IC]` sensor/lighting device.

There are two candidates for this last-mile bus. Neither is confirmed:
- A GPIO-bit-banged I2C path in an undisassembled region
- Calibration data proxied through the SoC over the VIP↔SoC IPC link, with the SoC as the I2C
  master

The `TrySendCalUpdateData`/`CalUpdateStatus from J6` strings confirm that calibration updates
arrive this way.

## Idle/sleep timer system

This review tested Network Management as the source of an idle-to-sleep timer, and ruled it
out.

| Claim | Status | Evidence |
|---|---|---|
| NM module (`FUN_0009b03a`, `FUN_000c2a06`–`FUN_000c37f2`, 38 functions) has no timer | `[D]` | Fully decompiled; only decrement found is an unrelated loop index; globals `_DAT_febd56a0/a4/a8` hold only state codes 0–5 |

The mechanism is a generic timer service. It has 16 numbered slots across three parallel RAM
arrays:
- Deadline: `u32 @ 0xFEBDD978[id*4]`
- Configured duration: `u32 @ 0xFEBD0A88[id*4]`
- Active flag: `u8 @ 0xFEBDD9B4[id]`

The duration array is an NvM/cal RAM mirror. No instruction in the static image writes it. A
runtime block copy populates it instead, and live values cannot be read from this image.

Primitives: `FUN_000514ba` Start, `FUN_000514a4` Stop, `FUN_000514de` Restart (Stop then
Start). Restart has exactly 5 call sites in the whole image: slots **2, 3, 11, 12, 13** only.
Slot 5 (below) uses Start only, no Restart.

**Timer slot 2 = "local infotainment activity."**

| Claim | Status | Evidence |
|---|---|---|
| Reset action: `mov 2,r6; jarl FUN_000514de` at `0x7058a`/`0x7058c` (`0x70576` is the preceding log-setup instruction, not the restart itself) | `[C]` ground-truth disasm (`r2`, `v850`, raw image) | Unconditional — no branch between the preceding log call and the restart |
| Reset is triggered by CAN `0x53B` (`InfotainmentActivationRequest`) | `[C]` ground-truth disasm | Signal 0x84B consumer at `0x5051e`/`0x6f64a` |
| The consumer dispatches an event only on value change — not on every frame reception | `[C]` ground-truth disasm | `FUN_0006f64a`: compares new value against cached byte at `0xFEBE0924+2`; returns immediately with no dispatch if unchanged |
| On change, dispatches event 19 (`evInfoActivationRequest`) or 20 (`...Clear`) into the SystemState HSM (`0xfebd22e8`) | `[C]` ground-truth disasm | `cmov z,20,19,r7` then `jr FUN_00085cfe` |

No `evInfotainmentActivity` enum exists. The real infotainment event names are
`evINFOTAINMENT_ACTIVITY_TIMEOUT`, `evInfoActivationRequest`,
`evUSER_INITIATED_LOCAL_INFOTAINMENT_TIMEOUT`. Signal 21 exists, but it targets a different HSM
instance (`0xfebd2184`) via a UI-notification path with no Start/Stop/Restart call. Events
19/20 alone drive the slot-2 restart.

`[C]` A repeated `0x53B` frame with an unchanged payload does nothing after the first frame.
The consumer requires an actual value transition, not repetition.

`0x4fc40`–`0x4fc94` is not slot-2's duration loader. That block belongs to `FUN_0004f564`
(base `0xFEBD0A0C`). Its writes land at `0xFEBD0A0C`–`0xFEBD0A6B`, below the timer-duration
array. (Unrelated date/alarm code independently uses `0xFEBD0A50`.) The "default 30s, range
0–120s" figure was config param-ID 170 (it writes `0xFEBD0A44`), not slot-2. Slot-2's default
and range are unresolved (the same NvM-mirror problem as all other slots).

## Timer slot 5 — "OffModeActive"

Timer slot 5 starts (not restarts) at `0x70600` (`mov 5,r6; jarl FUN_000514ba`). A function
pointer from the statechart action table reaches it — `FUN_000705f4`, the
`"StartOffModeActiveTimer"` action. `[C]` ground-truth disasm.

Two distinct off-mode-active calibrations govern this or a closely related slot:

| Calibration (exact ROM string) | Unit | Expiry event |
|---|---|---|
| `cal_offmode_active_timeout_sec` | seconds | `evOFF_MODE_ACTIVE_TIMEOUT` |
| `cal_master_offmode_active_timeout_min` | **minutes** | `evMASTER_OFF_MODE_ACTIVE_TIMEOUT` |

`[U]` Unresolved: the minutes-unit calibration (`cal_master_offmode_active_timeout_min`) is a
structural fit for an ~11-minute idle-to-sleep timer. This is not proven.

Exact default value: this image does not statically recover it, for three reasons:
1. The duration array is an NvM/cal RAM mirror with no writer anywhere in the static image.
2. No pointer in code ever references the human-readable cal-name strings. This firmware uses
   a tokenized/binary logging format, and the strings exist only for a host-side log decoder.
3. This review did not locate the tick-rate/unit-conversion handler.

The default requires the EEPROM/NvM default block, a host-side log dictionary, or a live RAM
read at `0xFEBD0A9C` (slot 5's duration slot).

Expiry chain for slot 2 (to the SoC shutdown request): timeout → event 22
(`evINFOTAINMENT_ACTIVITY_TIMEOUT`) → `FUN_0006fc66` → `FUN_000513de(3)` (`"HMIInactive:
Requesting Shutdown"` or `"...Requesting S2R"` if under the max-suspend-hours cal) →
`SoCReqType` write at `0xFEBF0BC0` (`FUN_00074452`/`FUN_000741a4`/`FUN_00080ae4`). `[D]`
This review did not trace slot 5's own expiry chain.

Stored firmware pointers in log/event tables are link addresses: file-offset + `0x27A7A` (this
offset is confirmed and used throughout this doc). Two passes dispute the `0xF9916` region's
usability as a flat event/state name table. See the SystemState HSM section. This is
unresolved.

## VIP↔SoC communication map

Transport: HDLC over UART `/dev/ttyS1`, 21 logical channels (index `0`–`0x14`), each a 24 B
entry in the RAM channel table (`*_DAT_febd0cf0`).
- TX: `FUN_000570fe(channel,buf,len)` → `FUN_000837fc`
- RX: `FUN_0008374a`, wrapped by `FUN_00056e8c`/`FUN_00057138`

Both primitives are SoC-facing (IPC), not vehicle-CAN. `FUN_000570fe` writes the same
per-channel HDLC endpoints the RX path reads. There is no path from it to the vehicle bus.

Channel-up gate `FUN_00076272(ch)` asserts `ch ≤ 0x14` and ANDs per-channel status bytes at
`0xfebd3000`/`0xfebd3018`. Confirmed on the AAOS side: `IPCServer` (`/dev/ipc/ipc0`–`20`,
`ipc4.cfg`, protocol v16) demultiplexes this link, and the Vehicle HAL reads `/dev/ipc/ipc3`
directly.

### VIP → SoC (push), by channel — 88 TX call sites traced

| Ch | Traffic | Mechanism |
|---|---|---|
| 2 | Audio/HMI: `PlayAudioCue` (opcode `0x42`) + broader HMI-request scheduler | `FUN_0004bec8` periodic scheduler, bitmap `0xfebdd6f4` |
| 3, 8, 9, 11, 13, 14, 15 | Small state flags, a 17 B state snapshot, a heartbeat (`0x85`), multi-opcode commands | Various single-purpose senders |
| 4 | Sensor telemetry: accel/gyro/temp/wheeltick, gear/PRNDL (`0x0C`/`0x05`) | Cyclic task `FUN_0009902e` |
| 5, 10 | Additional cyclic telemetry (indexed records) | `FUN_000730e2`+ (ch5); `0x56xxx` cluster, scheduler `0x99378` (ch10) |
| **7** | **Vehicle-signal/status broadcast — 22 distinct message IDs**, largest single channel | `0x74c…0x762` cluster (`[PLC]`-adjacent); numeric candidate for the OBD/diagnostic proxy, not proven |
| 12 | Lifecycle/power/boot control: ELK-reboot (`0xE0`), two power-state opcodes (`0xA8`, `0x3D`) | `FUN_00075794`, `FUN_0005c59e`, `FUN_0007d0b8` |
| 0, 1, 6, 16–20 | No push sender found — RX-only or reserved | — |

### SoC → VIP (commands), primarily the J6_CDD control channel — 35 named handlers catalogued

The dispatcher lives in a Ghidra-unanalyzed region (`0x73000`–`0x77000`). Handler names come
from the (pointer-free, catalog-only) log-string table, not from a resolved jump table, and
this review did not recover exact numeric message IDs. The dispatcher logs and drops unknown IDs/SIDs (`"RECEIVED UNSUPPORTED SID"`, `"unknown custom
request... not processed"`). This is a fixed allow-list, not a generic command interpreter.

`[U]` Adjacent raw disassembly, unattributed. A standalone RH850 disassembly snippet at
[`evidence/decompiled/vip_app_85759599_disasm_0x77e20.txt`](../../evidence/decompiled/vip_app_85759599_disasm_0x77e20.txt)
addresses `0x77e20`–`~0x77e5e`, just past this dispatcher region's cited upper bound (`0x77000`).
A structural read of the raw bytes shows the first 11 words form a jump table. Six of them
(`jr 0x1fffecce`, every other entry) point at an identical shared default stub. The other five
point at four distinct handlers spaced `0x22` bytes apart (`0x4e92`/`0x4eb4`/`0x4ed6`/`0x4ef8`).

This is consistent with entry stubs of fixed size, one per interrupt source. This review did
not match it to a named function, and did not confirm it inside or adjacent to the J6_CDD
dispatcher. Verification needs `get_function_by_address`/`disassemble_function` at `0x77e20`
against the `85759599_rh850` Ghidra project.

| Category | Commands | Effect |
|---|---|---|
| Power/lifecycle | `RequestSuspendToRAMFeature`, `RequestDisplayOnOff`, `RequestOffModeActivation`, `ShutdownRequest6`, `ReportPowerLevel` | SystemState HSM events, S2R/power-level flags |
| HMI/display | `ReportAnimationState`, `ReportCenterStackHMIReady`, `LVDSPowerButtonPress`, `ReportDevScreenButtonPress` | HSM events, display/LVDS control |
| Valet/calibration | `ReportValetStateChange`, `ReportCalibrationState`, `Calibration Available Notice` | State flags into HSM |
| Audio/display hardware | AMP mute/unmute, Leo-switch control | Direct hardware control (amp, Leo display switch) |
| RTC | Set/Cancel Alarm, Set RTC time | RTC_CDD programming |
| Remote reflash | `RemoteReflashStatusDisplayOn/UpdateStatus/ProgrammingCPID_*/ReflashReminderStatus`, `ScheduledUpdateInactive` | Posts `evRemoteReflashProgramming*` to HSM |
| Diagnostics/health | `SendLastBootReason`, `SOH6` (SoC heartbeat — loss triggers reset reason `SoC_LOSS_OF_SOH`) | Status reply / reset-reason recording |
| **Network state** | `ControlPartialNetwork` (`IPC_ID_ControlPartialNetowrk`) | **Activates/deactivates a CAN partial network** — the one command with real vehicle-bus effect |

Separately, a UDS/DID diagnostic proxy (channel 7, a fixed list of NvM DIDs) is confirmed
elsewhere in this doc. The ELK boot trigger (UDS RoutineControl only, not a direct IPC
command) is also confirmed elsewhere in this doc.

### Can AAOS reach anything CAN-bus/safety-adjacent through this surface?

No arbitrary CAN injection exists. Only a narrow, mediated set of network-state effects
exists.

- The AUTOSAR CanSM/Nm stack drives the vehicle CAN controller (RS-CANFD, register base
  `0xffd00000`), and no IPC payload can address it directly.
- `ControlPartialNetwork` can start or stop a CAN partial network (NM keep-alive traffic,
  bus-sleep gating): a narrow, mediated vehicle-network effect.
- Power-level/shutdown/S2R commands drive CanSM controller mode and NM timing
  (`"NM Active after Shutdown Sent to SoC with CANSMMode"`). AAOS can influence bus
  wake/sleep, not bus content.
- `[J6_CDD]` does transmit onto CAN (`"Transmit CAN ID: 0x%X"`), but only through a fixed,
  compile-time signal set via Com/PduR. No evidence shows any IPC message that supplies the
  CAN ID or payload.
- A CAN-RX callback feeds the arbitrary-command dispatcher (`FUN_000e5348`, the CAN613/614
  interface), which is gated behind UDS RoutineControl/SecurityAccess. The normal AAOS IPC
  control channel cannot reach it.

The AAOS→VIP surface is a fixed, allow-listed command set. Its effects are VIP-internal state,
SoC-facing replies, and local hardware (display, amp, Leo switch, RTC, power), plus one narrow,
mediated vehicle-network control (`ControlPartialNetwork`). No path from AAOS reaches arbitrary
CAN transmission or the diagnostic command dispatcher.

## Provenance
Live Ghidra REST queries (`/functions`, `/function`, `/decompile_function`,
`/disassemble_function`, `/strings`, `/xrefs_to`, `/segments`, `/read_memory`) against a
headless-loaded `evidence/ghidra-projects/85759599_rh850` project (program `VIP_APP_85759599`).
The Ghidra project is the source of truth for the full function list (12,932 rows) and the
named/largest-function dumps. Re-run the same REST queries for a fresh export.
