# diagnosticsd: SecurityAccess & Trust

> Part of the [`diagnosticsd` Ethernet UDS bridge](ethernet_uds_diagnosticsd.md) doc set (port 49156).

Seed profiles `01/03/05/09/0B/0D/11/13/15` granted on direct CAN5/F1 and T1 (known profiles tested, not an inventory of all OEM levels). Session/power-mode matrices and LTZ/HC writes: [CAN campaign](../platform/can_bench_experiments.md#expanded-validation-campaign--2026-11-16).

Package authentication is a separate check from SecurityAccess. The Level-01 CAN5 grant entered programming. An edited header and a signature-only control were rejected at block 01 with PEC0015 (VIP signed-header verification failure branch). CAN03/05 reproduced PEC0015. Engineering 09 granted access but rejected 021E before download. A custom SXM write succeeded through separate CAN613/614 temporary VIP RAM writes (the words were restored). No grant is a signature bypass. Record: [DPS Type4 workflow](../research/eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md#direct-can5-repeat-and-header-signature-rejection-confirmed).

---

## Engineering selector 09: scope and limits

27 09/27 0A selects an independent authorization profile. It is not a universal
superuser/development mode. Known special permissions in the recovered native
T1 table are read `F0A7` (also `0B`/`0D`), service `23` (also `0B`), and write `E010` (also `0D`).
The exhaustive T1 DID sweep under `09` had 135 positive identifiers, versus 134 in
the default comparison. The additional identifier was `F0A7`. This is a complete
result for that sweep. It is not an exhaustive inventory of all profile-enabled
services across builds and transports.

Memory service `23` passed the `09` security gate but ended `7F2325` after pending
responses. No successful memory read through that route was established.
0248 favorites actions were exercised under 09 (audio reset and no-op accepted;
phone/navigation reset attempts rejected). Shared/default-access diagnostics
are not capabilities unique to 09. Programming-session 10 02 and routine 021E
belong to profiles 01/03/05 in the recovered permissions. Direct CAN 09 granted
access, but 021E returned 7F3133. No signature exemption, ADB persistence, root access,
ELK entry, or full engineering capability catalog follows from the grant.

**E010 clarification:** `2E E0 10 <payload>` denotes WriteDataByIdentifier for
E010. Only its 09/0D permission row has been recovered. The pinned VIP CAN
221-identifier table does not contain E010. The mounted Y175 cleanroom
DelayedWKSApp dex files contain no DID E010-named handler. No payload format,
semantic effect, or successful write is established. No E010 write was sent.
Do not describe it as an ADB/debug-enable or ELK boot control.

The separate CAN613/614 memory/development interface has its own
[command inventory](../research/eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md#development-interface-xcp-style-command-inventory).

**F000/8180:** Engineering `09` alone returned `7F3133` for
`31 01 F000 8180 03`. Profile `0D` satisfied the DCM security mask of that routine,
but an independent application-security word remained 0. A bounded, restored
RAM change of that word to 1 enabled a positive routine response and a UART ELK
request/response, followed by a reset. USB fastboot then returned
`kernelflinger-07.02-userdebug`, which confirms ELK entry. This was not an
Engineering 09 grant effect. No ELK flash/unlock permission was tested. See the
[ELK dispatcher analysis](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#vip-elk-control-selector-and-gwm-comparison-2026-11-15).

## Live T1 SecurityAccess

**Live target:** Y175 `W213E-Y175.5.2-SIHM22B-383.1`, owner's isolated bench,
with MEC modification reported by the owner. **Static reference:** Y181B
`W231E-Y181.3.2-SIHM22B-499.3`, processed `os/vendor/bin/diagnosticsd`.
The builds differ; the Y181B binary has not been byte-matched to the live Y175
executable. Its address checks (tester low bytes `F4`/`F5`) match the live result.

The direct T1 client used a firewall-allowed VLAN 4 source identity and tester
`0x00F4`, target `0x0084`, on one TCP connection. This exchange needed no controlling Android app,
root shell, MDI2, or separately registered tester:

| Step | UDS request | Final response / observation |
|---|---|---|
| Software-identification read | `22 F1 81` | `62 F1 81 <software data>` |
| TesterPresent | `3E 00` | `7E 00` |
| Enter extended session | `10 03` | `50 03 00 64 01 F2` |
| Request level-1 seed | `27 01` | `67 01` + 31-byte seed |
| Submit level-1 key | `27 02` + 12-byte key | `67 02` |
| Restore default session | `10 01` | `50 01 00 64 01 F2` |

Seed field = 31 bytes (16-byte ECU-ID + 15-byte challenge); key field = 12 bytes (see `repo_audit/claims_verification/pass2/E1/uds_from_raw_can.md`; raw capture `sps-tool/Driving/can_2026-12-04T23-04-09Z.log`). The all-`0xFF` seed / all-zero key degenerate form claimed in earlier bench notes is unverified (see `## Unverified`).

Two extended-session/seed exchanges were performed. Both restored the default session. Basic
requests with tester `0x00F5` also returned positive software/TesterPresent
responses. Its default-session `27 01` returned `7F 27 7F`
(`serviceNotSupportedInActiveSession`). `22 F1 86` returned `7F 22 31`. This
is a DID-specific rejection, not a blanket denial of diagnostic access.

**Tester `0x0FA0` rejection:** tester `0x0FA0` returned `7F <SID> 10`
for DID reads, TesterPresent, and requestSeed. In the Y181B binary,
`UDSAddressCheckRequestHandler::handleUDSRequest` at `0x49350` accepts tester
low bytes `F4`/`F5`. Its invalid-tester branch constructs NRC `0x10`. The
big-endian decoding is in `SockAdaptor::readHeader` at `0x46260`. Thus the
`0x0FA0` rejections do not establish a missing app, a MEC-inactive state, or a
universal SecurityAccess barrier. Changing the TCP source IP alone did not fix the
incorrect logical tester address. Extended-session entry was also necessary
for the tested seed request.

**Scope:** `67 02` proves acceptance of this exact level-1 response. It does
not prove arbitrary-key acceptance, programming-session entry, calibration or
partition writes, relaxed signature verification, Android UID 0, or a GHS
shell. No download/transfer/routine/reset request was sent during that
SecurityAccess validation. The separate ECUReset follow-up is documented below. The Android
UpdateService dump reported `SBI=false`, `MEC=-1` despite the accepted
exchange. Those application values are not an authoritative VIP-state reading.

The MDI2/CAN reference reports the same seed/response shape, but its
transport attribution is qualified, because an MDI2 attempt lacked external 12 V.
The independent direct-CAN5 validation below establishes the shared exchange
on that physical pair. The custom TCP framing is not MDI2 transport, CAN ISO-TP,
or DoIP. Identical payloads and overlapping
service names do not prove the complete route from the OBD connector, through the
gateway, to the A11. They also do not identify the component that performs the key comparison.

Separate reachability checks on both external T1 adapters received replies
from the Android guest on both tagged networks. No ARP reply came from the
documented GHS candidate addresses. Targeted candidate connections did
not complete. This bounds external reachability under the tested switch
configuration. It does not show that GHS is absent or stopped. Temporary host
VLAN interfaces were removed. No packet-capture file was created.

---

## Live direct CAN5 SecurityAccess validation

The powered CANable connected directly to the radio's CAN5 pair at 500 kbit/s,
with the harness MCU absent. It exchanged ISO-TP on request ID `0x14DA80F1`
and response ID `0x14DAF180` (wire-confirmed; the DPS-declared `0x145AF180`/`0x145AF280`
IDs do not appear on the wire). TesterPresent returned `7E 00`, and
extended-session entry returned `50 03 00 64 01 F4`. The level-1 seed request
`27 01` returned a 31-byte seed. The response `67 02` accepted the level-1 key.
This is a physical CAN5 result, independent of T1.

Seed/key payloads were handled in memory. Redacted CAN/UART exchange
metadata was retained instead of raw seed/key bytes. After the grant, TesterPresent
kept the same extended session active. All 256 domains of the enable-only
candidate `31 01 03 32 DD 42 10 01` returned **`7F 31 31`**. No other final
response or timeout occurred. Default session was restored with
`50 01 00 64 01 F4`. The passive ADB observer remained disconnected.

This validates only the observed level-1 grant on direct CAN5. It does not
grant other security profiles or programming access, validate the ADB routine,
or identify the firmware component that performs the comparison. No disable,
ECU reset, download, EEPROM write, or calibration change was requested.
The [CAN reference](../platform/can_bench_experiments.md#direct-can5-adb-enable-diagnostics--2026-11-15)
owns the complete physical-path and candidate-test comparison.

---

## Live T1 ECUReset validation

A separate follow-up tested whether the direct T1 path can perform the radio
hard reset used by the MDI2 workflow. It used the same live Y175 bench target,
firewall-allowed VLAN 4 identity, logical tester F4, and ECU target 0x0084.
Extended-session entry and the documented SecurityAccess exchange both
succeeded before the test sent `11 01`.

| Stage | Observed response |
|---|---|
| Extended session `10 03` | `50 03 00 64 01 F2` |
| Seed `27 01` | `67 01` plus 31-byte seed |
| `27 02` plus 12-byte key | `67 02` |
| Hard reset `11 01`, while processing | Repeated `7F 11 78`, approximately every 5 seconds |
| Final hard-reset result | **`7F 11 25` at approximately 30 seconds** |
| Restore default session `10 01` | `50 01 00 64 01 F2` |

NRC `0x78` is responsePending, not an acceptance acknowledgment. NRC `0x25`
is noResponseFromSubnetComponent. No `51 01` positive reset reply was received.
The boot ID of the Android guest stayed unchanged, and its uptime increased from
about 4806 to 5072 seconds across the setup and observations. diagnosticsd
stayed running with the same PID. The test did not show an Android reboot or a completed radio hard
reset. The checks did not independently observe VIP/GHS partition state,
so they do not exclude an unobserved partial-component effect.

The first attempt stopped waiting after 15 seconds of pending replies. An
immediate default-session request received `7F 10 21` (busyRepeatRequest).
After the channel again answered TesterPresent/default-session requests, one
repeat allowed up to 90 seconds and obtained the final `7F 11 25` at 30 seconds.
Thus the reported result is the final wire response, not the shorter client's
timeout. Default session was then positively restored, and the test removed the temporary host
VLAN interface. No reset was substituted through ADB. ADB was used
only to observe boot identity, uptime, daemon state, and existing logs. A later
UART-instrumented repeat is recorded in the
[bounded read-sweep section](diagnosticsd_dids_and_dtc.md#bounded-read-only-sweep-and-uart-reset-follow-up).

**MDI2 comparison:** successful session/SecurityAccess traffic proves that
some UDS services work through the custom T1 transport. This reset result
neither proves that `0x11` is unsupported, nor demonstrates a working reset or
a drop-in MDI2 replacement. At this stage the cause was unresolved. The later
[concurrent UART/logcat test](diagnosticsd_protocol.md#concurrent-uart-and-usb-logcat-correlation)
identifies an unmapped AAOS converter service for both reset and memory read. The NRC alone did not prove downstream receipt. This reset
test did not attempt a programming transfer, partition write, firmware replacement, or UID-0 shell.

---

## Trust Model (binary-confirmed)

**Live socket access and UDS authorization are separate.** An unprivileged
client can connect to the daemon. With logical tester ID `F4`/`F5`
and the session sequence above, the client can obtain positive UDS responses and `67 02`. Root
ownership of the daemon does not give the client a root shell. The absence of
credential functions from the import table alone does not prove that every authorization
check is absent.

The inspected application checks include:

1. **Logical source/target validation:** `UDSAddressCheckRequestHandler` accepts tester low byte `F4`/`F5`;
   the old `0x0FA0` fails here.
2. **Active tester/session checks:** `UDSSessionControlCheckHandler` at
   `0x4a7c0` compares tester IDs and evaluates a mismatched tester in the
   default session. This does not prove that only an RTOS client can establish
   a session. The live external client entered the extended session successfully.
3. **Session and security level:** the successful order is `10 03`, `27 01`,
   `27 02` + 12-byte key. Keep the exchange serialized on one connection,
   and explicitly restore `10 01`. The test did not try connection closure alone as
   a session-reset mechanism. The static service uses shared active-tester/
   session state, so do not describe it as proven purely per-connection state.

**Per-level allowed-SID table:** `UDSSecurityLevelCheckRequestHandler::checkSecurityLevelTable(int,int,int)` at `0x49f80` (references string `checkSecurityLevelTable` at `0x13f87`) iterates a 16-byte-stride table at `0x151d0`. The table is keyed by SID (`0x10,11,14,19,22,23,28,2a...`) with per-index 00/01 allowed flags. It is the per-level allowed-service lookup. The lookup shows which SIDs a level may call once granted. It is not a MEC/seed-key gate. See [memory-access security table](diagnosticsd_dids_and_dtc.md#memory-access-and-additional-security-levels). Evidence: `repo_audit/claims_verification/APPLY_CORRECTIONS.tsv` D3-009.

**Access-scope categories (VIP / ETHERNET / NOTIFICATION):** `diagnosticsd` defines a
`gm::diag::MessageAccess` class. Its static members name three access scopes for the gated
services. `nm -D` confirms these `.dynsym` (BSS) exports:

- `MESSAGE_SECURITY_ACCESS_VIP` (`0x69648`), `MESSAGE_SECURITY_ACCESS_ETHERNET` (`0x69618`),
  `MESSAGE_SECURITY_ACCESS_NOTIFICATION` (`0x69630`).
- DTC-scoped `MESSAGE_DTC_READ_VIP` (`0x696f0`), `MESSAGE_DTC_READ_ETHERNET`,
  `MESSAGE_DTC_CLEAR_ETHERNET`, `MESSAGE_DTC_CONTROL_ETHERNET`.
- Format helpers `reqDtcMsgFmtVip`/`reqDtcMsgFmtEth`.

So the SecurityAccess request carries one of three named scopes (VIP, ETHERNET, NOTIFICATION), and
the DTC services carry VIP/ETHERNET scopes. Evidence: `nm -D` over
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/extracted_artifacts/vendor_binaries_real/diagnosticsd`.
The symbol set does not fix the privilege ordering among the three (see `## Unverified`).

**gm_protokey:** `gm_protokey` is the boot-time proto-key / disk-encryption
(`DATA_LOCKED`) state validator (`init.protokey.rc`, kernel-netlink `setKey`,
sets `vendor.gm.security.state`). It is unrelated to UDS SecurityAccess. See
[`platform/security.md`](../platform/security.md#protokey--adb-authentication)
(ADB/seed-auth state, not `$27`).

**Backend-location limit:** the binary contains in-process `libuds` address,
session, and allowed-security-level handlers. A handler or table name does not by
itself identify the component that performs the seed/key comparison. The
`ProxyOfExtComp` symbol and direct RTOS-forwarding claims are unverified; see
[network topology](diagnosticsd_network_topology.md#vlan4--internal-ghs-fabric-diagnosticsd-forwarding-target-bench-reachability-of-the-vipuds-path).
The live level-1 seed/key/`67 02` exchange
establishes the observable Ethernet behavior. It does not establish the exact VIP/SoC/GHS call
chain or the seed-to-key algorithm.

---

## Unverified
- SecurityAccess level-1 degenerate form: a 31-byte all-`0xFF` seed returned and an all-zero 12-byte key accepted → `67 02` — needs: a retained bench pcap of the FF-seed/zero-key exchange. No such capture exists on any evidence root. The one retained SA capture (`14DA80F1`, `repo_audit/claims_verification/pass2/E1/uds_from_raw_can.md`) shows a non-FF 15-byte challenge and a non-zero 12-byte key. This contradicts a degenerate all-FF/all-zero path.
- Privilege ordering among the access scopes (whether VIP outranks ETHERNET outranks NOTIFICATION) — needs: a traced grant/precedence check. The three scope names are present (`gm::diag::MessageAccess::MESSAGE_SECURITY_ACCESS_{VIP,ETHERNET,NOTIFICATION}`, see Trust Model). The symbol set alone does not establish their relative precedence. The per-level allowed-SID table at `0x151d0` is confirmed, but it is a per-SID lookup, not a scope-ordering table.
