# CANable Calibration Bench Trials

The live calibration trials used a CANable clone with `gs_usb` on the A11 bench.
GM DPS and Type4 appear here only as application and file-format references.
The DPS logs (not bundled: `evidence/dps-logs`) record historical DPS application runs.
The bench test history (not bundled: `hardware/bench/current_bench.md`)
records the change from MDI2/Python to CANable on 2026-11-15.

This document does not describe these topics:
- Seed and key exchange, CMAC, the signed-container RSA/SHA verification trace, and the SBA-ticket
  NVM-storage trace. See [`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md) ("GSK").
- CAN session and profile mechanics, and the stock-rewrite campaign. See `../../platform/can_network.md`
  and `../../platform/can_bench_experiments.md`.
- Byte-level checksum and container-format mechanics. See
  [`CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md`](CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md) ("CHS").
- The 404-entry slot04 glossary. See [`calibration_glossary.md`](calibration_glossary.md).

## Current installed state

Slot 0C has `SXM_Enabled` disabled (true→false) via the CAN613/614 driver. This reproduces the
2026-11-16 edit. The other 13 slots are stock LTZ (restored 2026-11-17); the 2026-11-17 pre-test
`F182` byte-for-byte readback confirmed this. Owner confirmed SXM is absent from AAOS Radio. No
dedicated cold-power-cycle test of this specific rewrite exists.

## 1. Type4 workflow files and calibration data are different artifacts

A Type4 application is a PE32 diagnostic-driving DLL plus a `.cfx` XML workflow. The `.cfx` carries
action IDs and UI text, not the `SCREEN_RESOLUTION` value. Tool-catalog selection, diagnostic
SecurityAccess, signed-container authenticity, inner integrity, and calibration application are
distinct checks. See `DPS_ARCHIVE_CREATOR_ANALYSIS.md` and `SPS_TO_DPS_TYPE4_CONVERSION.md` (external) for
archive-format references. See CANBUS_RESET_ANALYSIS.txt
(not bundled: `research/eeprom-calibration/canbus_reset/CANBUS_RESET_ANALYSIS.txt`) for the reset
application.

## 2. The calibration value

`SCREEN_RESOLUTION` is an enum in SoC-side `CalSets.db`, not a VIP EEPROM byte or Type4 action:

| Field | Value |
|---|---|
| CalID | `__-Jk4IQIEeWHkIX-EVZFdA` |
| CalDef | `GIS738_RVCVIDEOROBUSTNESSREQUIREMENT`, version 7 |
| CalType | 4, enumeration |
| Recorded CalValue | 2 |
| EnumID | `_PWvKYIQHEeWHkIX-EVZFdA` |

Enum members: `0=800x480`, `1=1280x720`, `2=1280x768`, `3=1920x1080`, `4=2400x960`. Enum-member
existence does not establish that a selected member changes panel timing or UI. Store:
`/mnt/vendor/calibration/database/CalSets.db`; override application and direct DB access require
filesystem and SELinux access.

## 3. Signed-container facts (pointer)

A payload digest, a two-tier RSA-2048/SHA-256 signature, and a production-CA signer record protect
the stock container, each over defined byte ranges. All 14 stock containers pass offline. GSK gives
the offset map, the verifier implementation, and a Python re-implementation. The trial log follows
this constraint: if a user recomputes the transport checksum or digest after a payload edit, the
system still rejects the custom package, because the edited payload invalidates the header-byte
signature.

## 4. Trial results

### stock write succeeds, modified package rejected

Stock LTZ write used the MEC-dependent all-FF seed and a 12-byte zero response; transferred all 14
containers, finalized, reset, passed metadata readback (stock programming sequence under that
security state, not arbitrary-payload acceptance or a real-seed CMAC). Same-day modified-package
attempts rejected with `7F 36 72` after a user recomputed the payload digest; a stale-digest
edit failed at transfer exit. NRC `0x72` is not signature-specific on its own.

### direct CAN5 repeat and header-signature rejection confirmed

Slot0C/part 85102312 reconstructed in memory: only `SXM_Enabled` (`_ysOddU1AEeO3UM5MzM17kw`) changed
true→false. Stock header RSA, edited payload digest, and production-CA signer record verified; edited
header RSA did not. Candidate SHA-256 `58ea702ae33c99543e75f1395da224c068bea9fb8d196746871aea48e7cf0e83`.

With known-good CAN5 preparation, `34 → 74 20 0F FF`; first `36 01` (1022 bytes) → `7F 36 72`; no
custom exit sent. In the same session the genuine 1457-byte slot0C container negotiated, both blocks
`76`, exit `77`; readback matched all 14 HC identities, statuses 00, F0F1/F0F2 `0000`.
CAN campaign (not bundled: `platform/can_bench_experiments.md`).

Control: a stock 1457-byte slot0C with one signature bit flipped reproduced `7F 36 72` and PEC
`0015` (candidate SHA-256 `e822a9f83d93d44b8e4939018be7696d12ebb6a91ae09fdb022c25c7a467479c`);
genuine restoration in the same session passed cleanly. Ghidra trace for this verification path:
wrapper file/runtime address `564D0`/`7DF4A`, parser runtime `7E7CA`, PEC `0015` setter `86302`
writing RAM `FEBF0002`, boot crypto API pointer `0x844`. F0F1 is the programming-error code (PEC).

Marker-pair exception: the verifier accepts a failed header-signature check if VIP RAM
`FEBF0BF8`/`FEBF0BFC` holds the validated SBA-ticket marker pair `A5163829`/`5AE9C7D6`. A dedicated
ticket validator sets that pair only after its own ticket/signature checks; distinct from a UDS `27`
grant, not established by the all-FF seed exchange; the signer-record check (§3) precedes it. No one supplied or
activated a valid SBA ticket. NVM/RAM-flag storage/revalidation trace: NVM-block-86 reader
offset `61AD2`, error string `DIDF0F4`; handler `61B72` (descriptor size `0x336`); flag-setter `56C8C`
(sets RAM `FEBF0C00`); consumer `56C48` (init state 7, reads block 86 into `FEBF0050`); validator
`5667A` on `FEBF0052`; success value `80` stored at `FEBF0C01`; logging routine `56B76`; helpers
`563DA`, `56C98`. An NVM write acknowledgment is not proof of ticket acceptance.

Pinned Y175 VIP_APP 85759599 SHA-256 `d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239`.
Live CAN F181: module 01 = 85759599/DLS CJ; F180: VIP_BOOT 85056831/AA (module identity, not a
full flash-byte readback).

### additional CAN security-profile trials

Candidate changing only `SXM_Enabled` true→false, 1448 bytes, SHA-256
`4653a2e36754f0d1d6e2ef8f13a75d5d9d2688aaa0f285006c09537199c8fa84`:

| CAN security profile | Custom outcome | Recovery |
|---|---|---|
| 03 | Grant, `FF01`, `021E`, programming session accepted; `34 → 74 20 0F FF`; `36 01 → 7F 36 72`; F0F1 `0015`. | Pinned genuine slot0C: `76 01`, `76 02`, `77`; F182 unchanged. |
| 05 | Same preparation and first-block rejection; F0F1 `0015`. | Pinned genuine slot0C: `76 01`, `76 02`, `77`; F182 unchanged. |
| 09 (Engineering enum) | SecurityAccess granted; `FF01` positive; `31 01 02 1E → 7F 31 33`. | No download sent; F182 unchanged. Not a signature-acceptance test. |

Readback: all 14 slots status 00, F0F1/F0F2 `0000`. Immediate cleanup not uniformly accepted:
communication re-enable `7F 28 22`; a delayed sequence `7F 28 7F`/`7F 85 7F`; a fresh extended session
accepted `C5 01` and default session but communication enable still returned NRC22. Profiles 01/03/05
alone do not establish a signature exemption.

### successful custom SXM calibration through CAN613/614

The 1448-byte candidate (`4653a2e36754f0d1d6e2ef8f13a75d5d9d2688aaa0f285006c09537199c8fa84`) was
accepted; owner observed SXM gone from AAOS Radio. Stock recovery source: pinned 1457-byte slot0C,
SHA-256 `c8c36547fa2292b5aed6bb58b063e34da8b4490c60747dee5c40e50f6edf532e`. Only documented successful
custom-calibration write path in this corpus.

Development-interface memory route: receive ID 613 (11-bit CAN, DLC 8), callback slot 4, compiled
callback `10DA5A` = file offset `E5FE0` in pinned VIP_APP 85759599; replies ID 614. Connect `FF 00` →
`FF 0C 00 08 08 00 01 01`; status `FD` → `FF 20 00 08 00 00 01 01`. Worked without an Engineering-09
grant. Command dispatch `E5348` indexes table `73524`: `F6` set transfer address, `F5` read, `F0`
write; address helper `E4A76`, read helper `E4970`, write helper `E49F6` (alignment-sensitive); no
SecurityAccess check in this traced path. Live reads of the two verifier words and the
validation-status byte returned zero.

Scoped intervention: after profile-01 preparation, saved the two zero words at `FEBF0BF8`/`FEBF0BFC`,
wrote `A5163829`/`5AE9C7D6` little-endian via the development-memory route, verified by readback.
Temporary RAM condition, not a provisioned/validated SBA ticket; no ticket NVM write, EEPROM edit,
flash patch, or calibration-clear used.

| Step | Result |
|---|---|
| Profile-01 grant; `FF01`; `021E`; DTC/comm prep; programming session | Accepted |
| Temporary verifier words | Written and read back |
| Custom RequestDownload | `74 20 0F FF` |
| Custom TransferData blocks 01, 02 | `76 01`, `76 02` |
| Custom RequestTransferExit | `77` |
| Restore verifier words | Both restored to zero and verified; dev connection disconnected |
| Immediate PEC | `62 F0 F1 00 00` |
| F182 | Unchanged (part identity retained) |
| Runtime | Owner confirmed SXM no longer offered |

Limits at this checkpoint: no post-write reboot/value readback (cold-cycle below). Immediate cleanup
`7F 10 22`; comm/DTC cleanup `7F 28 7F`/`7F 85 7F`; default-session accepted; a later status request
timed out.

### development-interface (XCP-style) command inventory

Pinned VIP_APP 85759599 dispatch at file offset `E5348` indexes the 64-entry table at runtime `73524`
by `(~command)&0xff` for `C0`–`FF`. 24 entries with non-default targets (file offsets; names follow
[Vector XCP definitions](https://raw.githubusercontent.com/vectorgrp/XCPlite/master/src/xcp.h)):

| Command | Function | File offset | Evidence/limit |
|---|---|---|---|
| FF | CONNECT | E4B3C | Live verified |
| FE | DISCONNECT | E4BC0 | Live verified |
| FD | GET_STATUS | E4BC6 | Live verified |
| FC | SYNCH | E4BE4 | Mapped; not live tested |
| FB | GET_COMM_MODE_INFO | E4BEC | Mapped; not live tested |
| FA | GET_ID | E4C34 | Static response, zero identifier length |
| F6 | SET_MTA | E4C06 | Live address-selection verified |
| F5 | UPLOAD | E4C44 | Live reads at selected RAM addresses verified |
| F4 | SHORT_UPLOAD | E4C9C | Mapped; not live tested |
| F2 | TRANSPORT_LAYER_CMD | E4D10 | Empty return/no-op handler |
| F0 | DOWNLOAD | E4D42 | Scoped live RAM writes/readback verified |
| EE | DOWNLOAD_MAX | E4D92 | Static memory-write path; not live tested |
| E2 | SET_DAQ_PTR | E4DD6 | Mapped; not live tested |
| E1 | WRITE_DAQ | E4E1E | Mapped; not live tested |
| E0 | SET_DAQ_LIST_MODE | E4EAA | Mapped; not live tested |
| DF | GET_DAQ_LIST_MODE | E4F08 | Mapped; not live tested |
| DE | START_STOP_DAQ_LIST | E4F4E | Mapped; not live tested |
| DD | START_STOP_SYNCH | E4FE0 | Mapped; not live tested |
| DA | GET_DAQ_PROCESSOR_INFO | E50C0 | Static info response |
| D9 | GET_DAQ_RESOLUTION_INFO | E50E0 | Static info response |
| D6 | FREE_DAQ | E5102 | Static state reset |
| D5 | ALLOC_DAQ | E5118 | Mapped; not live tested |
| D4 | ALLOC_ODT | E514E | Static bounded allocation bookkeeping |
| D3 | ALLOC_ODT_ENTRY | E51C0 | Static bounded allocation bookkeeping |

All remaining 40 entries map to `E4B32` (error 20, command unknown): `F9`/`F8`/`F7`/`F3`/`F1`/`EF`/`ED`
/`EC`/`EB`/`EA`/`E9`/`E8`/`E7`/`E6`/`E5`/`E4`/`E3`, `DC`/`DB`/`D8`/`D7`, `D2`–`C0`. `GET_SEED`/`UNLOCK`,
`USER_CMD`, `BUILD_CHECKSUM`, calibration-page controls, and flash-programming commands are not
implemented through these entries. No execute-function or boot-ELK command identified. The supported
RAM `DOWNLOAD` is not a flash-programming facility. Bytes below `C0` enter a distinct data-buffer path;
DAQ/STIM not live-tested. This interface worked without a `27 09` grant.

### SXM cold-power persistence verified

Bench supply physically toggled off, application CAN TX stopped, 10.505 s off before power-on; no
radio CAN frames during the off interval, ADB absent. After power-on, with the captured harness
schedule and existing VIN inputs, at ~30 s F182 matched the pre-cycle baseline, all 14 F0F0 statuses
00, F0F1/F0F2 `0000`. Owner confirmed SXM still disabled. No custom container retransferred, no
verifier markers re-applied. ADB had not returned at 30 s. One cold-cycle retention, not repeated-cycle
reliability.

### CarPlay and Android Auto custom calibration accepted

Slot0C rebuilt: SXM-false retained; two feature-enable Booleans not in the stock slot added at version 3:

| Feature | CalID | Value |
|---|---|---|
| Apple CarPlay | `Enable_Application_Apple_Carplay` / `_vZTHQMZZEeOEzdA9o_rOxw` | false |
| Android Auto | `Enable_application_google_Automotive_link` / `_1pZzYMZZEeOEzdA9o_rOxw` | false |

GIS513_DeviceProjection.caldef identifies these as feature enables, distinct from GIS501 home-screen
visibility (no visibility override changed). Container 1478 bytes, SHA-256
`d58d353bbd11f945fe839be204dc2acadf23c2b67a796b50473f064bfe5c403f`. With profile-01 and the temporary
CAN613/614 verifier-word intervention: `74 20 0F FF`; blocks `76 01`/`76 02`; exit `77`; PEC `0000`;
verifier words restored and read back; F182 unchanged. Owner confirmed CarPlay and Android Auto absent
from the UI. No attached-phone projection-session test; no cold-cycle test for this candidate. Cleanup
`7F 10 22`, `7F 28 7F`/`7F 85 7F`; a later check accepted extended session, `C5 01`, default session;
comm enable still `7F 28 22`; all 14 statuses 00, F0F1/F0F2 `0000`.

### process-state verification — UI disappearance is not process shutdown

Read-only ADB after the projection write: user 10 active; `com.gm.hmi.sxm` and
`com.gm.domain.server.delayed:CarplayService` still running; ActivityManager listed
SxmMediaBrowserService, SXMService, CarPlayService, CarPlayConnectionService, RemoteDeviceService;
PackageManager showed SXM/CarPlay/Android Auto packages installed with default enabled state
(`enabled=0`). UI disappearance is confirmed; package/process shutdown and CPU/RAM savings are not.

GIS501 defines version-1 home-screen/app-tray visibility flags for Assistant
(`_vzMekQTMEeuhM_xpS7qcsA`), Maps (`_7p18cQTMEeuhM_xpS7qcsA`), Play Store (`__jFe4QTMEeuhM_xpS7qcsA`);
`LauncherIconCalibrationHelper` consumes these as visibility gates, Maps also checks
`ENABLE_APPLICATION_NAVIGATION`. No Google-Play-Services process-disable calibration identified.

### GMBrand zero follow-up

The CAN613/614 method accepted a custom slot04/part 85045386 with only GMBrand 3→0: all 13 data blocks
and exit accepted, PEC `0000`, verifier words restored, F182 unchanged; slot0C untouched. Live property
readback `GM_Brand_None`, model Silverado; owner observed a theme change. Brand-0 physical cold-cycle
untested. Candidate hash/baseline/scope in the
[theme trial](CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md#3e-standalone-xml-loader-themeui-inventory-and-gmbrandscreen_resolution-live-trials).

### full stock LTZ restoration after feature trials

Replaced the custom HC-based set with all 14 stock LTZ containers (slots 02–0F), validated against
LTZ_REFERENCE, 46162 bytes. All downloads, blocks, and 14 exits accepted; F182 matched all 14 pinned
LTZ identities; 14 F0F0 statuses 00, F0F1/F0F2 `0000`. Temporary verifier words checked zero before
programming and not modified; no clear/identity-write routine used. Cleanup `7F 10 22` for `1003`,
`7F 28 7F` for `28 00 01`, `7F 85 7F` for `85 01`; settled readback showed the LTZ identities, 14
statuses 00, F0F1/F0F2 `0000`; `1003` and `85 01` succeeded, comm enable `28 00 01` still `7F 28 22`.
ADB unavailable after restart.

### subsequent screen-resolution trial

Slot08 changed only `SCREEN_RESOLUTION` 4 (2400×960) → 2 (1280×768). Both blocks and exit accepted,
PEC `0000`, F182 unchanged, verifier words restored. Owner reported display tearing. Stock slot08
restored (both blocks + exit accepted, PEC `0000`, no verifier-RAM modification); owner confirmed
normal output. Hashes/scope in the
[display trial](CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md#screen_resolution-1280x768-can-trial).

### Google visibility and recorder follow-ups

Google trial: slot04/85045386 retained Brand-0 and set Assistant/Maps/Play Store visibility false;
slot02/87846412 set only `ENABLE_APPLICATION_NAVIGATION` false. Both transfers/exits accepted, PEC
`0000`, verifier words restored, F182 unchanged. Icons remained visible; Assistant/Maps/Play Store/Play
Services packages enabled with live processes. Slot04 candidate 13241 bytes, SHA-256
`c8c8e5889be80c1fcb27701552bbeada23aa87c9d259d11237cfd4f6906649aa`; slot02 candidate 1421 bytes,
SHA-256 `d32fa1982954de45e5e4a988dedd0bfb6a3d3fd04b8b49e64a975c656b236f4d`. Transfer acceptance did not
establish consumer behavior. `Navigation_Zone_Enabled` unchanged.

Recorder trial: added `APPLICATION_HOMESCREEN_VIDEORECORDERLVM_ENABLED=true`
(`_Mes-0Dz6EeaGEeA8k3J6-w`, version 3) to the accepted slot04. One added override, all existing
records preserved. Candidate 13266 bytes, SHA-256
`d02a1188c5ec054d7a721ad3abd6834c8a1869b6e1e4bec8e318da8bf1f2db99`. 13 blocks + exit accepted; PEC
`0000`, verifier words restored, F182 unchanged; 14 statuses 00, F0F1/F0F2 `0000`; owner observed no
recorder entry. `RVS_PRESENT_STATUS` (`_ysAbAE1AEeO3UM5MzM17kw`) = 2 in stock slot08/87846432 (source
evidence, not live readback; slot08 not rewritten). `LauncherIconCalibrationHelper` requires recorder
visibility=true and `RVS_PRESENT_STATUS`=2.

### explicit porch-view enable trial

Added `Porch_View_Enabled=true` (`_sIt3cGkUEeSgh9VY6ZvAyA`, version 2) to the recorder-enabled slot04,
all existing overrides preserved. Candidate 13290 bytes, SHA-256
`3e471ee507d2055652a0fe5aa69fd074b14f885ad25c361eeed4a5193866d7af`. 14 blocks + exit `77` accepted;
PEC `0000`, verifier words restored, F182 unchanged. Visual effect and cold-cycle untested.
HomeScreen `PorchViewService` (`T/X.java:a`) requires the Boolean and a display-support check
(`T/C0129w.java:a` allows only `SIZE_1920_BY_1080`/`SIZE_1280_BY_768`; `T/A.java:b` derives it from
`SCREEN_RESOLUTION`); source slot08 specifies 2400×960.

### full 14-slot custom package rejected (first full-package custom test)

Input: owner-supplied `LTZ_CustomCAL.zip`, 14 files by part number. All 14 decompress to valid CSM
containers with correct slot bytes, all differing byte-for-byte from the pinned stock LTZ containers:

| Slot | Part | Stock len | Custom len | Custom SHA-256 |
|---|---|---|---|---|
| 02 | 87863250 | 1421 | 1415 | `8e47a6507b4f9b1f6dd5734498d73c0dfa4966d69ba8512ee9e166b562bcabd0` |
| 03 | 84517309 | 989 | 989 | `d446168131bc095ac6276cce93a333cf497cb167550b192897f057a707d89d8a` |
| 04 | 85045371 | 15284 | 13242 | `6ddf00208fe3e3141d87300817c19bf948fbd1dc7cc0ab15ce4305c6306eee5a` |
| 05 | 87846416 | 3740 | 3597 | `f1b12418f9ad4fb9175717cfa4ed8edfc224ff18e54e11883cec5cfbe1fd67fe` |
| 06 | 87846371 | 7895 | 7637 | `464bd9daade0834eaf5997ca3948f6fc169014a378653e947d49f542990c29a1` |
| 07 | 85783460 | 4285 | 4197 | `bc3fee02939c21a48b11c22c28be9b5129c172184c4a6985517e7a14854e539d` |
| 08 | 87846432 | 1563 | 1545 | `4516a83c0b578b9fbbe07f1a7eaeaec0419371d105f9e54ba20ceaea19b2c186` |
| 09 | 87846376 | 1725 | 1714 | `7827078dbfdc63b28970821890b77a73e3b51b17f36eca74892020a6d2e9b39e` |
| 0A | 87846368 | 1421 | 1411 | `9171474a3d79b5d25d4554e7910e50bea064015a58873ca9a4227a5c53baeea9` |
| 0B | 86292118 | 1724 | 1712 | `aac06dedbcffa0c41bbbb861d2f2dbd6d4d9139f599a2b1ca223c27c9f26f262` |
| 0C | 85102312 | 1457 | 1445 | `966d96bc1833eb37890906d3253e55897bccf7f54a5f1aaec3b3a28c09377061` |
| 0D | 87846384 | 1434 | 1423 | `cb70efcce940bcabf821d2c0bda800bb17da484c10bd6623db15896af9194b40` |
| 0E | 84517418 | 989 | 989 | `3f31886155e795206e404d97d65b2248db58b8555dbe169c27449c65f7f7f1f4` |
| 0F | 87846380 | 2235 | 2187 | `bf8b6eaf0b7bc44d262e372960f738d2470b29a05b24c7c31cbf98d0a884f6d0` |

Method: `tools/bench/bench_can/calibration_write_can5.py` (not bundled: `tools/bench/bench_can/calibration_write_can5.py`)
package mode `--modified` (CAN613/614 scoped-RAM-write path), single-session (one
`enter_programming_session(genuine=False)`, `transfer_one()` over 14 slots, one
`exit_programming_session()`). Override applied/verified once before slot 02, restored once after slot
0F.

Result: rejected on every slot. `34 → 74 20 0F FF` for all 14; every first `36` block → `7F 36 72`; no
exit sent, no data written. (A later analysis found that the marker byte-order bug affected this
write; see 2026-11-25 resolution below.) Live `F182` readback immediately after matched all 14 stock LTZ
containers byte-for-byte; the attempt wrote nothing.

### recompression alone triggers rejection, not the edit

Diagnostics against slot03/`84517309` (989-byte container, empty `<calovride:CalOvrideFile/>`
override):

1. The marker pair `A5163829`/`5AE9C7D6` at `FEBF0BF8`/`FEBF0BFC` still held after the full
   `10 01`→`10 02` session-open sequence; nothing in `10 03`/SecurityAccess/`FF01`/`021E`/`85 02`/
   `28 03 01`/`10 02` resets them.
2. PEC at failure `0015` (captured immediately; the PEC register does not persist past subsequent
   session activity).
3. Zero-edit repack rejected identically: the "custom" slot03 decompressed XML is byte-for-byte
   identical to stock; only the header digest field (`[30:62]`) and the inner gzip stream differ
   (stock inner-gzip header `1f 8b 08 00 00 00 00 00 00 00`, `XFL=00`/`OS=00`; repack
   `1f 8b 08 00 00 00 00 00 02 ff`, `XFL=02`/`OS=0xFF` — Python `gzip` fingerprint). The VIP rejected
   a pure-repack of genuine stock slot03 via `caltool/container.reseal()`: `34 → 74 20 0F FF`;
   `36 01 → 7F 36 72`; PEC `0015`.
4. Byte-range isolation on the zero-edit repack: the signer record `[62:344]` and the CA signature
   over it `[344:600]` are byte-for-byte untouched; only `[30:62]` (header digest) and the inner
   gzip stream (differing by exactly the 2 `XFL`/`OS` header bytes) change. Per-slot repack deltas
   on edited slots are larger (up to 2042 bytes on slot04).
5. The rejecting flash still reset the ECU: a fresh `RstRsn=0x33` / incremented boot-counter line
   appeared in the VIP console UART.

(The marker-pair write in this test used the wrong byte order; see the next section.)

### marker-pair values must be sent in wire byte order

Session transcript
`rollout-2026-11-16T22-54-24-01a1e87f-fc2c-7100-a170-80ccb6790305.jsonl` logs a successful write. It
wrote the marker pair via CAN613 `DOWNLOAD` (`F0`) as `F0 04 29 38 16 A5` (for `FEBF0BF8`) and
`F0 04 D6 C7 E9 5A` (for `FEBF0BFC`) — `0xA5163829`/`0x5AE9C7D6` little-endian (RH850 is little-endian;
the verifier does a native 32-bit load). `MARKER_VALUES` sent big-endian (`F0 04 A5 16 38 29`) lands the wrong 32-bit value in RAM;
`read_word()` reads back the same raw bytes and compares against the same wrong constant, so an
override+verify check self-verifies a broken write. The marker override must be written after `10 02`,
and `TransferData` must use the block size matching the write type (1022 for `genuine=False`, 4093 for
`genuine=True`); these two are non-causal for the byte-order failure (line-712 control). With
`MARKER_VALUES` packed little-endian (`struct.pack('<I', ...)`), the override written after `10 02`,
and `transfer_one()` taking a `block` parameter, the tester rewrote the SXM-disable candidate
(slot 0C, `_ysOddU1AEeO3UM5MzM17kw` true→false) through the fixed driver. The driver accepted it:
`34 → 74 20 0F FF`; `36 01 → 76 01`; `36 02 → 76 02`; `37 → 77`; PEC `62 F0 F1 00 00`. On-wire override bytes read back
`29 38 16 A5`/`D6 C7 E9 5A`, matching the 2026-11-16 transcript. Owner confirmed SXM absent from AAOS
Radio.

## 5. Other paths

Type4 custom DLL → arbitrary UDS service ID: a custom Type4 PE32 DLL (exporting
`Launch`/`GetResult`/`SetInternal`/`CMessage`, per the real `GbPowerModeList.dll`) imports
`tisvcsv4.dll`'s `CBuildService::BuildRequestedService(eProtocol, uint16_t serviceID, long*)`, which
accepts an arbitrary 16-bit UDS service ID — so a custom Type4 DLL could inject arbitrary diagnostic
commands (including `$27 02`) through DPS's authenticated session and local builder. Distinct from the
CAN613/614 path (§4) and from `tisvcsv4.dll`'s SecurityAccess dispatch role
([GSK §2.1](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md#21-tisvcsv4dll--multi-oem-securityaccess-dispatch-architecture)).

CAN bus data reset recovery (2026-01-01, Y175): with the EEPROM MEC all-`0xFF` the `$27` seed returns
all-`0xFF` and SPS refuses the connection; with the EEPROM locked (seed = ECUID+challenge) SPS connects.
Recovery for a UI bricked via `wm density`/`wm size`: (1) restore EEPROM MEC and diagnostic-state bytes
(`0x0441`/`0x0A81`) to locked; (2) verify the seed shows ECUID, not `0xFF`; (3) apply SPS Type4 PIC6630
/ Cal `10017909` ("Reset ECU"); (4) post-reset the unit re-enters OOBE with ADB locked. Files
`10017909.cfx`, `10017908.dll` (Security DLL, AES-CMAC), log
`module_dumps/10017909_canbus_reset/A11_sps_datareset_log.Txt`. Circular dependency: ADB requires the
EEPROM bypassed; this SPS recovery requires the EEPROM locked.

A local `calserviced` override/database write is a different access path from UDS; `OVERRIDE_BACKDOOR`
strings do not prove usability on a production build; a MEC-enabled ADB shell is uid 2000 without
`vendor_cald` access. Standalone XML loader traced through `calserviced_main` and its per-row SQL
parser:
[loader analysis](CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md#3e-standalone-xml-loader-themeui-inventory-and-gmbrandscreen_resolution-live-trials).

## 6. Trim comparison

Cached LTZ/High Country comparison: slot04 `85045371`/`85045386` with `GMTrim=16/1` and
`P_HUD_MENU_AVAILABLE=false/true`; slot02 differs in fuel values and GCWR; slot05 adds an Alexa
setting. These are also different model-year/vehicle configurations, so not all changes are trim-driven.
`calibration_prototypes/a11_ltz_gmtrim_highcountry.calovride.xml` is standalone editable override XML,
not a signed CSM container.

## 7. Calibration-key glossary

Full 404-entry A11 LTZ slot04 catalog: [`calibration_glossary.md`](calibration_glossary.md).

## Unverified

- It is not known if the 14-slot package rejection (first attempt) would persist with a correctly
  byte-ordered marker write. The attempt ran under the byte-order bug. This needs a re-run of the
  14-slot modified package through the fixed driver.
- It is not known if the marker-pair exemption is a stateful, one-time (NVM-backed) condition or a
  per-session condition. This needs a binary-level trace of the exemption trigger (verifier `56D50`,
  PEC-setter `86302`).
- The SBA ticket activation path (CAN/T1) is not verified; no one supplied a valid ticket. This
  needs a documented ticket issuance.
- Cold-cycle persistence of CarPlay/AA, GMBrand-0, recorder, and porch-view is not verified.
  Projection-session rejection with a phone attached is not verified. Live calibration-provider
  readback for the Google, recorder, and porch trials is not verified. This needs physical
  supply-off tests and ADB provider readback.
- The named Signature-Bypass Ticket wire mapping, authorization, and target-verifier effect are not
  verified. This needs proof.
