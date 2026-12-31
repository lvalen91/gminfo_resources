# `diagnosticsd` Worker-Starvation DoS

**Device:** GM Info 3.7 (gminfo37), Y181 `W231E-Y181.3.2-SIHM22B-499.3`
**Component:** `/vendor/bin/diagnosticsd`

## Component (verified)

| Field | Value | Evidence |
|---|---|---|
| Binary | `/vendor/bin/diagnosticsd`, x86-64 ELF, stripped | /Volumes/Y181B_cleanroom/os/vendor/bin |
| Size | 426,824 B | /Volumes/Y181B_cleanroom/os/vendor/bin (sha256 03aace3b) |
| SELinux domain | `gm_diagnosticsd` | vendor_sepolicy |
| Process profile | UID 0, no seccomp filter, `NoNewPrivs=0` | diagnostics/ethernet_uds_diagnosticsd.md |
| Listener | TCP `0.0.0.0:49156` LISTEN | evidence/enumeration/Y181/jun2026/raw/open_ports.txt; Y175/raw/open_ports.txt |

`AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md` owns the function bounds in diagnosticsd
(NATIVE-1: body-read length bound ≤0x3fffff at
vaddr 0x463d3 after `gm::diag::eth::SockAdaptor.readHeader`).

Binary provenance: a `debugfs` extraction took the binary from the SOC_VENDOR ext4 partition
`86331650` (TSS-signed; delivery_manifest.csv:10). Y181 Enforcing SELinux denies a live `adb pull`/`cat`
from `shell` (`diagnostics/ethernet_uds_diagnosticsd.md:23`).

## Wire protocol (context)

8-byte header, no session token (source: `diagnostics/ethernet_uds_diagnosticsd.md`):
```
[SRC_ADDR : 2 BE] [TGT_ADDR : 2 BE] [PAYLOAD_LEN : 4 BE] [UDS payload : PAYLOAD_LEN bytes]
```
The dispatcher does not validate the target address. The receive path blocks while it reads the raw frame,
before UDS-layer logic runs. No UDS session/SecurityAccess (`$27`) state gates that code path
(`readHeader` at 0x46260 runs before UDS dispatch; `diagnostics/diagnosticsd_protocol.md`; AAOS
NATIVE-1 body-read bound). Example well-formed frame: `SRC` arbitrary (unvalidated),
`TGT=0x0084`, `PAYLOAD_LEN=0x00000010`, payload `10 03` (ExtendedDiagnosticSession). The
worker-starvation variant sends the 8-byte header and withholds the declared payload (DoS
measurements in Unverified below).

## Dispatcher structure (verified, static)

The dispatcher is single-threaded and `select()`-multiplexed. Disassembly of the byte-identical
binary confirms this fact (sha256 03aace3b; `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/extracted_artifacts/vendor_binaries_real/diagnosticsd`):
- `gm::diag::TCPServer::poll` (vaddr 0x422c0) builds an fd_set through `ConnectionManager::getReadFDSet`
  and calls libc `select` over all client descriptors. One loop services every connection. The
  only socket imports are `accept`/`select`/`recvfrom`. There is no per-connection worker thread.
- `SockAdaptor::pollRequest` (0x46370) reads the 8-byte header (`readHeader` 0x46260), then calls
  `TCPConnection::readData` (0x41b20) inline for the full declared body length. `readData` is a
  loop that blocks while it accumulates data (`readAvailableData` + `usleep`). It exits only when
  it reaches the requested byte count, or when it exceeds an accumulated-idle budget (`[conn+0x10]`).
- The body goes into a fixed per-adaptor member buffer (`[adaptor+0x28]`, the 4 MB receive
  buffer), not into a per-request heap allocation.

So under stalled header-only connections, the single dispatch loop blocks in `readData`. This loop is the
resource that limits service, not OS thread count or heap.

## Related documents
- `diagnostics/ethernet_uds_diagnosticsd.md` — primary source: wire protocol, process profile, black-box test results.
- `platform/ethernet_networking.md` — VLAN/firewall reachability for `:49156`.
- `platform/security.md#can--uds-diagnostic-services` — SELinux domain and UDS SID.
- `research/security/UNTRIED_ATTACK_VECTORS.md` — items #9/#10 (malloc-before-check heap exhaustion; source-address trust-tier spoofing), both negative.

## Unverified
All DoS-behavior measurements below are live black-box (Jul 2026 test); no retained capture is on disk.
- No read timeout: header-only connection held ≥8 s with no server abort — needs: bench re-run with retained capture.
- No pre-allocation on declared length: `VmRSS` flat at 9524 kB across 3 connections declaring up to 1 GiB `PAYLOAD_LEN` with zero payload sent (`/proc/<pid>/status`) — needs: bench re-run with retained capture.
- Latency ramp with N stalled header-only connections: N=1 → 1.32 s, N=2 → 2.55 s, N=3 → ≥3 s (no response in test window), baseline ~20 ms — needs: bench re-run with retained capture.
- 3 concurrent header-only connections stall all clients including the RTOS bridge on VLAN 4 — needs: bench re-run with retained capture.
- OS thread count 10, unchanged under load — needs: bench re-run with retained capture. (The section above gives the dispatcher structure: a single `select()` loop. So the loop blocked in `readData` is the resource that limits service, not OS threads or heap.)
- Immediate recovery to ~20 ms on connection close; no crash/PID/VmRSS change — needs: bench re-run with retained capture.
- Reachability of `:49156` from VLAN 4/5 hosts (RTOS bridge `172.16.4.107`, `172.16.4.112`) beyond loopback uid=2000 — needs: test from an external network position.
- Starvation of sibling HIDL services (`vendor.gm.diagnostics.{bridge,obd,internal}@1.0`, `vendor.gm.powermode@1.0`) — needs: bench test.
