# diagnosticsd: DID/DTC Sweeps

> Part of the [`diagnosticsd` Ethernet UDS bridge](ethernet_uds_diagnosticsd.md) doc set (port 49156).

---

## RH850 UART correlation with direct T1 DID reads

The owner attached an external UART adapter to the confirmed-output VIP TX
connection, reported as RH850 physical pin 52 (P1_9 / RLIN34TX). The owner kept
an existing `screen` logger in another terminal. The owner reported the adapter/probe location.
The team observed the following console events and request correlations live.
See the [hardware pinout](../hardware/module/vip_mcu.md#2-uart-rlin3-pinout).
The analysis read only newly appended portions of the existing capture of the owner.
It did not open or reconfigure the serial adapter. It did not transmit on UART.

USB ADB was available after the power cycle. Android was 6008 seconds behind
the Mac. The team set the clock and timezone explicitly from the Mac. The
post-sync discrepancy was zero seconds. The team restored TCP ADB on an unused
firewall-allowed port and verified it independently through T1. That remained
a UID-2000 shell, separate from the diagnostic daemon and VIP.

The correlation test used the F4/0x0084 custom-TCP framing on the
T1 VLAN 4 diagnostic interface. The test read each DID separately. It allowed about
11 seconds for the existing `screen` logger to flush before the next request.
No session transition, SecurityAccess, routine or ECU-reset request was used
in this read-only correlation test.

| Window / request | T1 result | Newly appended UART observation |
|---|---|---|
| Quiet baseline, about 11 seconds | No diagnostic request | No selected diagnostic event in two appended lines |
| `22 F1 81` | `62 F1 81` plus 15 data bytes, about 28 ms | No newly appended UART bytes in the observation window |
| `22 F1 A0` | Pending response followed by `62 F1 A0` plus one data byte, about 209 ms | J6_CDD reported internal `SID=0x9`, `ISID=0x0`, item `0xF1A0` |
| `22 F0 F3` | `62 F0 F3` plus 16 data bytes, about 68 ms | J6_CDD reported internal `SID=0x9`, `ISID=0x0`, item `0xF0F3` |

This document deliberately omits returned data, identifiers and ProtoKey values.
The controlled timing and matching item IDs provide live correlation between
these **external T1 DID requests and RH850/VIP processing**. The console's
`SID=0x9` belongs to its internal API/IPC naming. Do not equate it with wire
UDS SID 09 or with a similarly numbered native enum. The actual wire requests
used UDS service 22. F181 is consistent with local handling. The absence of a
UART line alone is not proof of an exclusively local path or a complete log.

F1A0/F0F3 reads have this UART correlation. It does not trace the intermediate
GHS route. It does not identify the SecurityAccess key-compare backend. It does not establish that
ECUReset, routines, programming or other DIDs use the same path. This test did not establish an externally
reachable GHS endpoint.

Startup output included CSM_Startup, `evPowerModeOn`, InfotainmentPN activation,
AnimationInit/HmiInit/Propulsion state transitions, and SoC power-level 1–4
IPC notifications. This shows the VIP-observed startup sequence. It does not
by itself identify the bench harness MCU's originating CAN frame or sender.
The bracketed console counter supplies event ordering. Nobody independently calibrated its units or an exact
Mac/Android epoch alignment.

Observed VIP RTC messages still carried a 2024 calendar date after the team set Android's
wall clock to the Mac clock. Treat the Android wall clock and this
VIP RTC feed as separate observations. A successful Android set-time is not
proof that the VIP RTC was set. It is also not evidence of its source. Use ordered
request windows and counter values to correlate the console. The final
Android check still matched the Mac within zero seconds. The team removed the temporary
host diagnostic VLAN interface. T1 ADB remained configured.

## Bounded read-only sweep and UART reset follow-up

The expanded live Y175 test covered 41 unique DIDs from the existing generic
catalog, native handler cases and explicit session/security-table entries.
It also tested 18 DTC-report subfunctions, two scaling identifiers, two timing
read selectors, a one-byte memory read and two file-service read modes. This
is a bounded known-identifier inventory. It does not cover every possible 16-bit DID,
address, file path, security level or UDS variant. The team omitted payload values that contain
identifiers, tickets, MACs or other private data from the retained
results. It recorded the positive response status and the byte counts.

### What was read, and from which component

DIDs are **logical diagnostic records**, not raw address-space reads. The TCP
endpoint is Android diagnosticsd. Native handlers serve some records locally.
Other requests go through a bridge to another component. A locally served record can
still describe software installed on the VIP or GHS. Do not confuse the subject of a
record with the component that produced the response.

- Native DID5735 reads startup-time/startup-type listeners; DID573D reads a
  boot-time listener. Their live responses were 32 data bytes each.
- F180/F181/F182 return structured part/version or calibration-identification
  records. The fresh readout below contains real build metadata and not
  an empty acknowledgment. It is not a flash or RAM dump.
- F1A0 and F0F3 have the isolated request/UART correlations described above.
  These correlations establish VIP/RH850 participation for those reads. Other routes are not
  assumed to be identical merely because they use service 22.
- The memory and file probes returned **no memory byte and no file/directory
  content**. No probe successfully read a raw AAOS, GHS or RH850 memory region.
  Nobody has established the component/address-space meaning of the memory request.

Non-sensitive readout reproduced after the sweep:

| DID | Returned structure / example |
|---|---|
| F180 | Two records: tag 47, part 85056831, version bytes 41 41; tag 48, part 85098661, version bytes 41 42 |
| F181 | Two records: tag 01, part 85759599, version bytes 43 4A; tag 15, part 85098662, version bytes 42 4D |
| F182 | 197 data bytes; leading count 28 and length consistent with 28 seven-byte records |
| F1A0 | One byte, `00`, in the in-vehicle CAN read (11× `62F1A0` all `00`; no `FF` read in F1–F3) |

The F180/F181 records have a count byte and seven-byte entries. Each entry has a
one-byte tag, a four-byte big-endian part number and two version bytes. This
record view does not establish an address in the component that a tag describes.

### DID results

**22 of 41 unique DIDs returned positive data** in at least one tested state.
All entries below except F0A7 succeeded in the default session. F0A7 required
the later validated security-level 09 or 0B state.

| DID(s) | Data bytes per positive response |
|---|---:|
| 5735, 573D | 32 |
| F081 | 6 |
| F084 | 14 |
| F0B4, F0F3 | 16 |
| F0F0 | 28 |
| F0F1, F0F2, F0FB | 2 |
| F180, F181 | 15 |
| F182 | 197 |
| F190 | 17; contents omitted |
| F198 | 10 |
| F199, F1CB, F1CC | 4 |
| F1A0, F1B0, F0A7 | 1 |
| F1E4 | 39 |

The remaining 19 unique DIDs gave:

- `7F 22 11`: F09A, F0F4, F1DB, F1DC.
- `7F 22 31`: F0AB, F0B3, F183, F186, F187, F188, F18A, F18C, F191,
  F192, F193, F194, F195, F197, F19D.

The team repeated the 17 rejected entries from the initial catalog sweep after
level-1 SecurityAccess. They remained rejected. The team discovered F0A7 separately
in the static tables. Default session gave `7F 22 7F`. Higher-level grants
09/0B then produced `62 F0 A7` plus one byte. A negative result belongs to the
requested DID and the tested state. It does not deny all reads or all other routes.

### DTC, scaling and timing reads

All 18 tested service-19 subfunctions returned positive responses: 01, 02,
03, 05, 07, 08, 0A, 0B, 0C, 0D, 0E, 0F, 11, 12, 13, 14, 15 and 16.
Explicit authenticated repeats of `19 01 FF` and `19 02 FF` reported a count
of zero and no DTC records respectively. This is the diagnostic view that
this endpoint returns. It does not prove that every VIP fault or log entry is absent.
The team sent no DTC clear, DTC-setting control or communication-control request.

`DTCRequestToResponsePipeline::processDtcReadMessage` at `0x2bb60` constructs
positive responses with zero-filled buffers that the subfunction selects. Its
recovered path contains no DTC-store/PAL/backend read. For example, the switch
at `0x14acc` selects four zero payload bytes for 01 and one for 02. Many other
selectors select an empty payload. Thus a positive 59 reply, or a returned
zero count, is not sufficient proof of a functioning fault-store query.
You must still correlate the live request with this particular handler.
The static finding does not prove that every other DTC route uses the stub.

`24 F1 81` and `24 57 35` gave `7F 24 7F` in default session and `7F 24 11`
after extended session plus level-1 SecurityAccess. Timing reads `83 01` and
`83 03` gave `7F 83 11` in both tested contexts.

The team did not fabricate DTC-number-specific queries when the returned DTC list
was empty. The team did not treat periodic-read setup, unknown-memory uploads and routine-result
requests with unverified side effects as one-shot read-only
queries. Notably, RID0249 results attempts to clear overrides.

### Memory access and additional security levels

The bounded memory request was `23 14 00 00 00 00 01`: one byte at logical
address zero, with four address bytes and one size byte. No component's
address space was assumed from the address alone.

| Context | Final result |
|---|---|
| Extended session plus level 01 grant | `7F 23 33` (securityAccessDenied), immediate |
| Extended session plus level 09 grant | Six `7F 23 78` replies, then `7F 23 25` at about 30 s |
| Extended session plus level 0B grant | Six `7F 23 78` replies, then `7F 23 25` at about 30 s |

The Y181B/Y175-matching native code explains this distinction. The map
initializer at `0x4a550` loads level/index pairs from `0x15174`. Level 09 maps
to index 4, and level 0B maps to index 5. The service-23 row in the security table at
`0x151d0` permits only those two indices. Its session row at `0x154d0` permits
extended session. `checkSecurityLevelTable` at `0x49f80` constructs NRC 33 when
an applicable row denies the active index. This is permission-table evidence.
It is not proof that the downstream memory reader is operational.

`27 09 -> 67 09 +` 31-byte seed and `27 0B -> 67 0B +` 31-byte seed were each
followed by a 12-byte key and accepted with `67 0A` and `67 0C` respectively.
The team tested no arbitrary key. The protected F0A7 DID became readable after either grant.
Memory still ended in noResponseFromSubnetComponent (NRC 25). Passing the
security gate therefore did not yield a successful memory read. The team then
positively restored the default session.

### File/directory service probes

With extended session and the validated level-1 grant:

- ReadDir `/`: `38 05 00 01 2F` returned `7F 38 11`.
- ReadFile `/proc/version`, no compression/encryption: mode 04, two-byte path
  length, path bytes and DFI 00 returned `7F 38 11`.

The team sent no AddFile, DeleteFile or ReplaceFile mode. Both read negotiations
failed before any transfer. These probes therefore produced no file contents, directory entries,
TransferData or RequestTransferExit operation.
Service 38 is a distinct file-transfer negotiation. The calibration path
that uses 34/36/37 does not establish a working service-38 filesystem interface.
The tested pathname is not proof of the namespace that a successful server would
expose. The failure also does not establish support under every possible context.

### ECUReset with the RH850 UART attached

A fresh, separately bounded UART window repeated the validated F4 extended
session and level-1 grant, then `11 01`. The request returned six pending replies and a
final **`7F 11 25` at 29.991 seconds**. Again, no `51 01` and no Android reboot occurred.
USB ADB boot-ID checks remained unchanged. Uptime increased
from about 1105 to 1157 seconds. Default restoration returned `50 01`.

The preceding approximately 11-second quiet UART baseline appended zero bytes.
The reset window plus the subsequent logger-flush allowance appended 314 bytes.
None of them was a matching SID/item-number, reset/reboot or selected power-state event.
Other UART output existed. This result does not show an inactive logger. It also does not show a demonstrated
RH850 reset. The absence of a selected console event
also does not prove that the request never reached the VIP, because nobody established
that the log coverage is complete. The final T1 response is NRC 25. The later
[concurrent-logcat correlation](diagnosticsd_protocol.md#concurrent-uart-and-usb-logcat-correlation)
locates an unknown-service conversion inside AAOS. Nobody established a received-but-unanswered
downstream request.

The radio remained operational after the read sweep and memory probes.
Android uptime was still increasing and diagnosticsd was running. The team removed the temporary
host diagnostic VLAN configuration and left the established T1
ADB configuration in place. The team sent no calibration write or firmware transfer.

## Exhaustive DID-number sweep and extended enumeration

A serialized service-22 sweep tested every 16-bit DID, 0000 through FFFF,
once in extended session with the security-level-09 grant, over the custom T1
transport. The team did not scan Wi-Fi and USB RNDIS. The team retained no raw response values or
logcat. The counts and catalog below are therefore owner-reported live
results. Nobody can verify them independently (ledger D3-018; see `## Unverified`).

The full range completed in 1501.26 seconds:

| Final response category | DID count |
|---|---:|
| Positive 62, with matching DID | 135 |
| NRC 31 / requestOutOfRange | 65376 |
| NRC 22 / conditionsNotCorrect | 21 |
| NRC 11 / serviceNotSupported | 4 |
| Transport errors or unmatched response shapes | 0 |

Five responsePending frames occurred across the sweep. The tester consumed them before
the matching final replies. Requests were serialized. The tester verified normal TesterPresent
every 256 DIDs. The tester positively restored the default session, and
Android boot identity was unchanged. The team saved no raw response values, identifying data,
new packet captures or logcat files.

The positive catalog contains **135 readable
DIDs**. The table below is the complete positive catalog for this particular
session/security state. The counts exclude the response SID and the two-byte DID.
Values and their interpretation remain separate work. A negative reply is
specific to the tested state. It does not establish absence on every route.
The largest returned data field was 3960 bytes for 4FF0.

| DID prefix | Positive DID = data-byte count |
|---|---|
| 41xx | 41D8=1, 41DA=1, 41DB=1, 41DE=1, 41E2=1, 41E4=1, 41E7=1, 41E9=1, 41EA=1, 41EB=1, 41EC=1, 41EF=1, 41F5=190 |
| 42xx | 42AA=2, 42AB=2, 42AC=2, 42AD=1, 42B1=1, 42B2=1, 42B3=60, 42B4=8, 42B5=80, 42B6=4, 42B8=8, 42BA=6, 42BB=1, 42BC=2, 42BD=1, 42BF=1, 42C0=1, 42C1=1, 42C2=1, 42C3=1, 42C4=1, 42C5=1 |
| 43xx | 4394=113, 4395=113, 4396=1, 4398=1, 43A1=1, 43A5=24, 43A8=1, 43AA=1, 43AC=2, 43BB=1, 43FC=1 |
| 44xx | 440A=1, 440B=1, 440C=1, 4424=2, 4426=2, 4478=1, 447A=102 |
| 46xx | 4609=16 |
| 47xx | 4774=1, 4776=56, 4781=1, 4785=1, 478B=8, 4791=2 |
| 48xx | 489F=2, 48A0=1, 48A1=3 |
| 4Exx | 4EA8=2 |
| 4Fxx | 4F8E=75, 4F8F=75, 4FE2=1, 4FE3=1, 4FE4=1, 4FE5=1, 4FE6=10, 4FE7=6, 4FE8=1, 4FF0=3960, 4FFA=36, 4FFB=2 |
| 51xx | 5152=8, 5171=12 |
| 57xx | 572E=2, 5730=32, 5731=32, 5732=32, 5735=32, 5738=32, 573A=1, 573B=4, 573C=32, 573D=32, 573E=32 |
| 58xx | 5812=1, 5813=2, 5814=1, 5815=5 |
| 5Fxx | 5FA7=75, 5FA8=75, 5FA9=75, 5FAA=75, 5FAB=75, 5FAC=75, 5FAD=75, 5FAE=75 |
| C0xx | C002=2, C003=2, C004=6, C005=6, C006=1, C007=12, C008=6, C009=6, C00E=16, C00F=3 |
| F0xx | F081=6, F084=14, F08C=1, F0A7=1, F0B4=16, F0F0=28, F0F1=2, F0F2=2, F0F3=16, F0F6=24, F0FA=99, F0FB=2 |
| F1xx | F180=15, F181=15, F182=197, F190=17, F198=10, F199=4, F1A0=1, F1B0=1, F1CB=4, F1CC=4, F1DE=7, F1E4=39 |

This sweep is exhaustive for the **DID-number space in one tested state**. It is not exhaustive for
all UDS payloads, routines, sessions, ECU targets or backend namespaces.
SID conversion, session/security permission rows, native factories and the
live [Java handler inventory](diagnosticsd_protocol.md#java-handler-inventory-verified-against-the-live-apk)
provide complementary coverage. The team did not substitute a blind
SID-only or routine-start sweep for valid request formats.
The team did not perform calibration erasure, DTC clearing, programming transfers or arbitrary writes.

### Cross-state and service-variant verification

The retained supplementary pass rechecked 159 static/live candidate DIDs in
default session and after each successful tested grant. These checks enumerate
the known candidate set across states. The team swept the entire 65536-number range
exhaustively only at level 09.

| Tested context | Positive DIDs among 159 candidates | Missing versus full level-09 positives |
|---|---:|---|
| default | 134 | F0A7 |
| level 01 | 134 | F0A7 |
| level 03 | 134 | F0A7 |
| level 09 | 135 | None |
| level 0B | 135 | None |
| level 0D | 135 | None |
| level 11 | 134 | F0A7 |
| level 05 | 134 | F0A7 |
| level 13 | 134 | F0A7 |
| level 15 | 134 | F0A7 |

The level-1 seed/key exchange form produced grants for levels
**01, 03, 05, 09, 0B, 0D, 11, 13 and 15**. Seed selector **5F** ended in
**7F 27 25**. The team submitted no key for that failure. F0A7 was the only newly accessible DID in
this cross-state comparison. It succeeded at 09/0B/0D. It gave NRC 7F in default
session and NRC 33 at the other granted levels.

A targeted replay of DID numbers 0000–07FF identified the two early-range
NRC-22 exceptions as **22 02 49** and **22 04 75**. These are DID requests.
Their numeric overlap with native RID IDs is not proof that routines
started or completed. Nobody has yet traced the exact dispatch accounting for those two replies.

| Additional request | Retained live result |
|---|---|
| 10 00, 10 04, 10 7F | 7F 10 12 / subFunctionNotSupported |
| 10 02 after extended session and level-01 grant | 7F 10 22 / conditionsNotCorrect; no programming transfer followed |
| 31 03 03 D8, extended / level 09 | 7F 31 22 / conditionsNotCorrect; no positive routine execution established |
| 3E 80 | No frame observed within 0.5 s |
| Following 3E 00 | 7E 00; normal keepalive still worked |
| Final 10 01 | Positive default-session restoration |

**DTC response-shape verification:** all 128 selectors 00–7F returned a 59
positive response that echoes the selector, including reserved/unspecified selectors.
Known selectors received appropriate request fields where available. Reserved
selectors, and selectors without an established request format, were header-only
probes. This was not a valid-format proof for every selector. The returned
data lengths below match the native zero-filling switch that the team recovered statically:

| Selector(s), hex | Data bytes after 59 + selector |
|---|---:|
| 01, 04, 06, 07, 10, 11, 12, 42 | 4, all zero |
| 02, 05, 08, 09, 0A, 0B, 0C, 0D, 0E, 0F, 13, 15, 16 | 1, zero |
| 17 | 2, all zero |
| 18, 19 | 5, all zero |
| 55 | 3, all zero |
| All other tested selectors, including 00 and many reserved values | 0 |

Consequently these positives do not establish 128 implemented DTC operations
or a queried/empty real fault store. The matching static stub and indiscriminate
live positive shapes support that limitation much more strongly than positive
SID classification alone. The team restored the default session after verification.
The team stopped the USB observer and left the UART logger of the owner running.

### Read-only calibration identity comparison with the supplied archive

Offline reconstruction of a retained CAN F182 response confirms 28 records.
They comprise 14 calibration IDs 02–0F and 14 other component IDs below. These are
hexadecimal IDs. Firmware manifests
usually print the corresponding decimal IDs. The mounted Y175 cleanroom
`CalSets.db` has exactly 14 `ModuleData` rows (decimal 2–15), all base part
70008/DLS00. This is an image baseline, not a fresh live database read.

| F182 ID (hex) | Component | Captured part / DLS |
|---|---|---|
| 16 | SOC_SYSTEM | 85759600 / GV |
| 17 | SOC_BOOT | 85759602 / GV |
| 18 | SOC_UTILS | 85759613 / GV |
| 1A | SOC_VENDOR | 85759604 / GV |
| 1C | SXM | 84999468 / AC |
| 1D | GPS | 0 / AA |
| 33 | TUNER | 0 / AA |
| 34 | ETH_SWITCH | 85759612 / AA |
| 35 | SOC_ANDROID_ODM | 0 / AA |
| 36 | SOC_ANDROID_ACPI | 0 / AA |
| 37 | SOC_ACPIO | 85759610 / GV |
| 38 | SOC_VBMETA | 85759606 / GV |
| 39 | SOC_PRODUCT | 85759608 / GV |
| 51 | FIDM | 84961617 / AA |

Component labels follow the [firmware module inventory](../platform/firmware_versions.md).
Zero part numbers are reported entries. They are not proof that a corresponding image
is installed. F180 separately reports boot IDs47/48 and F181 application
IDs01/15. Together the three DIDs report 32 distinct identifiers.
These additional firmware/component identifiers are not evidence of additional
CalSets feature-calibration slots. They are also not permission to program such slots through the
14-container calibration workflow. Nobody has established an additional writable calibration slot
beyond02–0F. This check sent no CAN requests or writes.


A final default-session F182 read returned 28 seven-byte part-number records.
Native F182 code at 0x2a660 obtains calibration DLS/part numbers through
GMCalibrationManager.getModuleIDDLS / getModuleIDPartNumber and includes them
in the response. A comparison of record tags with the ModuleData.ModID of the supplied update-cache DB found all 14 archive module IDs on the running radio: **13
part-number/DLS pairs matched; module 11 differed**. This is current selected
module-identity evidence. It is not a complete live CalSets.db dump or proof of
every applied row/file. It also demonstrates that the archive does not exactly
describe all current module identities. The team restored the default session afterward.

The archive contains 982 nonzero OverRiden rows and records 14 applied .cmod
paths. It omits the actual .cmod files. It is not a complete recovery backup
for erasing overrides. See the
[calibration baseline](../platform/vehicle_config.md#y181b-exported-baseline-2026-11-12).

## Unverified
- Exhaustive 0000–FFFF DID sweep counts (135 positive, 65376 NRC31, 21 NRC22, 4 NRC11; largest 4FF0=3960 bytes) and the positive catalog table — needs: retained raw sweep capture/logcat. No sweep output file exists on any evidence root (ledger D3-018); counts and catalog are owner-reported live T1 results with no retained capture.
- SecurityAccess degenerate form (all-`0xFF` seed / all-zero 12-byte key accepted) referenced for levels 09/0B — needs: retained bench pcap; the one retained SA capture (`14DA80F1`, `repo_audit/claims_verification/pass2/E1/uds_from_raw_can.md`) shows a non-FF challenge and non-zero key.
