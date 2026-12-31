# Aug 24 Pcap Timeline

**Scope:** this is the provenance and timeline record for the 6 pcap captures in `gm_dps/misc/Aug24_session/`.
The capture date is 2026-08-24. GM DPS/SPS and the MDI2 Manager ran against a real MDI2 (Bosch VCI) and
a 2024/2025 Chevrolet Silverado. The record covers only non-WiFi/internet traffic on the captured session.
This traffic is the device subnet, loopback IPC, USB, and multicast beacon. The record notes GM backend TLS where it participates.
It excludes generic internet/telemetry.

**Not here:**
- The MDI2 D-PDU wire-protocol mechanics (framing, mid-opcode table, bring-up
  sequences, loopback-ident resolution). [MDI2_DPDU_API_PROTOCOL_AUG2026.md](../mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md)
  (§10-11) owns them. This doc only cites findings against it.
- The MDI2 *Manager* 900x/9052 log-pull
  protocol (port bank, Blowfish-ECB, JSON session layer, Get-Log-Files container).
  [MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md](../mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md) owns it.
- The cryptographic meaning of the captured seed/key material (CMAC algorithm, gate-independence table, signature
  verifier). [GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md](../eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md) owns it.

This doc states only what each of the 6 captures independently shows. It gives those facts to the
three owners above by pointer, not by copy.

**Provenance:** tshark extracted each capture.

## Capture inventory (chronological by mtime)

| Time | File | Size | Characterization |
|---|---|---|---|
| 12:07 | `capture_attempt1.pcapng` | 506 KB | Repeated-attempt session: 7 dance cycles in ~222s, DoIP UDS work against `<DOIP_RESPONDER_IP>` with SecurityAccess seed requested 3x but never keyed, ends with an unexplained 221 KB pull over port 9052 (see Finding 7) |
| 12:09 | `capture_attempt2.pcapng` | 75 KB | First clean success: dance → 10123 opens in ~2s → DoIP session to `<DOIP_RESPONDER_IP>` → VIN read, 26-ECU scan, clean teardown |
| 12:17 | `multiple_intefaces_attempt1.pcapng` | 2.3 MB | Another full success, 3x 10123 opens, DoIP session to `<DOIP_RESPONDER_IP>` with VIN `<VIN_REDACTED>`; confirms `<MANAGER_REPORTED_IP>` is a dormant/unused entry in the Manager's own IPC response, never seen live on the wire |
| 12:34 | `DPS+SPS.pcapng` | 80 MB | Main working session — 18 full dance+10123 cycles over ~740s; bulk calibration writes (~60-63KB) and reads (~41-50KB) over D-PDU/10123; loopback 8125 IPC re-invoked at every cycle with a ~16.7KB blob each time; DoIP/13400 only 2 tiny probes near the end to `<DOIP_RESPONDER_IP>` |
| 12:45 | `SPS_radioCal_and_OS_UpdateCHeck.pcapng` | 87 MB | The actual radio SecurityAccess + flash session — two full seed/key/grant $27 unlocks (real bytes captured, Finding 4), 14-segment RequestDownload/TransferData/RequestTransferExit flash sequence, GM TLC cloud backend involved in key delivery |
| 12:57 | `postOS_download_SPS.pcapng` | 118 MB | Not a vehicle flash — SPS staging the encrypted calibration package onto a USB flash drive (Kingston DataTraveler, 140MB via SCSI WRITE(10)); MDI2 tunnel idles; surfaced the second, JSON-based loopback API on `<LOOPBACK_IP>:31000/31010` |

## Key cross-cutting findings

### Finding 1 — DoIP responder topology (see Open Conflicts)
`<DOIP_RESPONDER_IP>` appears as an observed DoIP responder in four of the six captures. The captures show UDP/13400
vehicle-announcement traffic and a TCP/13400 diagnostic exchange with the tablet. This doc keeps the observed
VIN response only as `<VIN_REDACTED>`. This capture set does not establish the hardware ownership or the forwarding topology.
The question is unresolved. It stays below under Open Conflicts, and this doc does not assume either answer.

The wire evidence supports an observed responder only. It does not prove an ownership/bypass claim.
The absence of this port in a radio-side scan does not refute the captured traffic from this responder
on a different capture path.

### Finding 2 — Port 10123 opens pre-vehicle-presence, not SecurityAccess-gated
Across `capture_attempt1/2` and `multiple_intefaces_attempt1`, TCP/10123 opens successfully
multiple times. The low-port dance and the Manager IPC alone cause this, before any vehicle is present on the
bus. This confirms that the persistent macOS-replay `ECONNREFUSED` in
[MDI2_DPDU_API_PROTOCOL_AUG2026.md](../mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md) §11 is not a
vehicle-presence issue. The cause is the missing per-installation credential that the Manager receives over
loopback (Finding 3). The mechanics of that credential exchange are in §11.5 of that doc. This doc does not restate them.

### Finding 3 — Loopback Manager IPC is per-cycle, two independent protocols
- Binary protocol on `<LOOPBACK_IP>:8125`. The opcode pairs are `0x7f2/0x7f5` (identification),
  `0x8bf/0x8c0` (capability), and `0x8d1/0x8d2` (device pairing with the 28-byte credential).
  [MDI2_DPDU_API_PROTOCOL_AUG2026.md](../mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md) §11.5 owns the mechanics.
  The contribution of this capture is behavioral, not structural. `DPS+SPS.pcapng` shows that the protocol is **re-invoked at
  every one of the 18 dance cycles**, and each time it stages a ~16.7KB blob.
- A second, separate JSON/HTTP loopback API on `<LOOPBACK_IP>:31000/31010` (seen in
  `postOS_download_SPS.pcapng`). It sends plaintext messages such as `{"messageType":"HEALTH_CHECK"}`.
  At teardown it sends `{"messageType":"SHUTDOWN"}` with a state object
  `{isDeviceConnected:false, isVehicleConnected:false, deviceSerialNumber:"", connectionVin:""}`.
  It looks like a higher-level session/health API, distinct from the 8125 device-pairing protocol.
  It is not part of the Manager's 14-port device bank (9001-9052) that
  [MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md](../mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md) owns.
  This doc records it as a capture fact. Neither of those two docs currently claims it beyond citing its existence.
  The next doc to decode it further will own it.

### Finding 4 — Real SecurityAccess seed/key pairs captured
`SPS_radioCal_and_OS_UpdateCHeck.pcapng` shows two full seed→key→grant $27 level-1 unlocks
on the radio ECU (D-PDU addr tag `f1/80`):

| Exchange | Request / seed / response / grant frames | Seed | Response | Result |
|---|---|---:|---:|---|
| Radio `0x80` #1 | 25884 / 25889 / 25946 / 25952 | 31 bytes | 12 bytes | `67 02` |
| Radio `0x80` #2 | 29381 / 29386 / 29437 / 29443 | 31 bytes | 12 bytes | `67 02` |

The fixed 16-byte prefix matches the target's DID `F0F3`. The final 15 bytes vary. This doc withholds the unit
identifiers and the captured response values. The concurrent TLS activity is consistent
with backend participation. The encrypted traffic and timing do not establish whether the backend
returned a master secret, a derived intermediate, a response, or an authorization. The exact target
response formula and a usable master secret remain unresolved.

The 31-byte seed length (16B ECUID + 15B challenge) matches the seed structure that
[GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md](../eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md) states.
The unresolved 31-vs-32-byte question is an Open Conflict that GSK owns. It cites
the doubt in `MDI2_DPDU_API_PROTOCOL_AUG2026.md` §6 against the 32-byte
claim of an earlier, now-retired source. This doc does not restate or re-adjudicate it. GSK holds the full CMAC/derivation analysis of this captured
seed/key material. This doc only supplies the frame-level provenance.

`DPS+SPS.pcapng` contains three-container amplifier `0x81` programming. Radio `0x80` in that same
capture has DID reads and seed-only DoIP probes only. It has no CAN SendKey and no
RequestDownload/TransferData/TransferExit. The 14-container radio write belongs to the
`SPS_radioCal_and_OS_UpdateCHeck.pcapng` capture above, not `DPS+SPS.pcapng`. The three
byte-identical 60,675B writes in `DPS+SPS.pcapng` cycles 8/10/13 are amplifier ECU `0x81`
programming retries (wire reconstruction).

### Finding 5 — MEC reset trigger remains unidentified

> **Terminology:** the EEPROM state investigated here is the Manufacturer Enable Counter (MEC):
> nonzero MEC = relaxed/bypassed state, zero MEC = normal/locked. (Owner-confirmed; "SBI" was a
> prior working name for the same state.)

No DID has the literal name "MEC", and no field reads back `0xFF`→default in this capture set. The capture directly shows
the two $27 seed/key/grant unlocks in Finding 4. Each unlock is followed by
`WriteDataByIdentifier (0x2E)` to `0xF190` (VIN), `0xF198` (repair-shop code, ASCII
`"9999988888"`), and `0xF199` (programming date). These observations do not isolate the trigger.
Repeated similar transfers also do not show why MEC changed. The owner reports that SPS
module-information reads, calibration updates, and OS updates reset the EEPROM bypass from
2025 onward. 2024-era updates did not reset it. EEPROM dump comparisons establish the observed change. The data does not identify a particular command, internal validation path, or inverse operation.
In subsequent testing, the module accepted SecurityAccess and the observed ADB
shell stayed up. The test did not read the EEPROM at that point, so a delayed change cannot be excluded. This capture does not demonstrate SecurityAccess
as the MEC-reset trigger. The trigger is unidentified.

### Finding 6 — Radio calibration flash sequence (full mechanics)
`SPS_radioCal_and_OS_UpdateCHeck.pcapng` shows this tester→radio sequence, all over TCP/10123:
- Radio requests in D-PDU stream 317: SecurityAccess level 1, `31 01 02 49`, then `10 02`
  programmingSession. The purpose of `02 49` is not established.
- 14x `RequestDownload (0x34)` — segment sizes 989B up to 15,284B.
- 19x `TransferData (0x36)` — up to 4095 bytes per UDS request (the count includes the service and block
  counter). The expected `7F 37/36 78` responsePending occurs mid-transfer on the matching
  `RequestTransferExit (0x37)` calls (14x). The signing/encryption status of the captured CSM containers
  is not established.
- After the transfer group: `22 F0 F0`, a second level-1 SecurityAccess, `2E F1 98`, `2E F1 99`,
  `31 01 03 9B`, `2E F1 90`, then `11 01`.
- The total is 385KB tester→device and 159KB device→tester. The write bursts occur at t≈17, 69, 79, 125,
  176-181, 207, 238s.
- SPS pulls the calibration payload from the GM backend first. `gspas-delivery.gm-cdn.com`
  (`<GM_CDN_IP>`) delivers ~84KB at t=149s, immediately before the flash bursts begin (~175s).
  "OS Update Check" is the SPS query to the TLC backend (`tlc-dmz-gateway.ext.gm.com`,
  `gsitlc.ext.gm.com`) for target software levels. This is a cloud call, not a vehicle-side call.

*Note: the ≤4095B per-request value is the UDS block-size cap. The 1460-byte TCP segments are TCP
segmentation, not the UDS block size. `31 01 03 9B` occurs during finalization, after the
transfer group. Its purpose is unestablished.*

### Finding 7 — Unexplained 221KB pull over port 9052 (`capture_attempt1.pcapng`, t=190-208s)
The traffic is one-way, MDI2→tablet, in back-to-back full-MTU segments. It uses the same encrypted low-port channel as the unlock dance.
It is not diagnostic traffic (no 10123/13400 activity at that point). Port 9052
is the same device port that
[MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md](../mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md) identifies as the
encrypted Get-Log-Files channel of the Manager (§4.3/§4.20 there: 28-byte request, Blowfish-ECB body,
JSON-session-tagged log container). The 221KB pull in this capture is consistent with a log/state pull
over that same channel. MML owns the decoding against its Blowfish-ECB key/derivation. This doc does not
re-derive it.

## Open threads

1. Correlate the two captured seed/key pairs (Finding 4) against `dllsecurity.dll`
   `FUN_10001000` and `S84.dll` AES-CMAC directly. Use a byte-level simulation against the already
   disassembled code, now that real input/output pairs exist. This differs from the
   plan in `UNTRIED_ATTACK_VECTORS.md` to hook S84.dll with Frida. That plan captures a live transform
   and does not test already-captured wire bytes offline.
2. Probe the JSON loopback API (`<LOOPBACK_IP>:31000/31010`, Finding 3) directly. It is likely much
   easier to replicate than the binary 8125 protocol for basic session/connection-state queries.

## Open conflicts

1. **DoIP-responder topology/ownership** (Finding 1 of this doc). `<DOIP_RESPONDER_IP>` is observed
   as a DoIP responder in 4 of 6 captures. This capture set does not establish whether it is a
   vehicle-owned gateway, an independent diagnostic path, or a device that shares authorization with
   the MDI2/Manager chain. The topology question is open. No
   later capture or source in this corpus settles it.
   - **Cross-tree note:** this item also touches `platform/ethernet_networking.md`. This reorg has no authority to edit that doc.
     Check that document to see whether it independently
     names or maps this responder. This doc does not try to resolve the question there. It only
     flags that the same open item crosses into that tree.

