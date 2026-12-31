# diagnosticsd — UDS-over-TCP Bridge

**Device:** GM Info 3.7 (gminfo37), Y181 `W231E-Y181.3.2-SIHM22B-499.3`
**Binary:** `/vendor/bin/diagnosticsd` (x86-64 ELF, stripped, 426,824 bytes)
**SELinux:** `gm_diagnosticsd_exec:s0` → domain `gm_diagnosticsd`

This document covers the **Ethernet** diagnostic channel: the root daemon `diagnosticsd`
listens on TCP `0.0.0.0:49156`, and it bridges GM Ethernet Diagnostics (UDS / ISO 14229) into
Android diagnostic handlers. No evidence confirms a complete live forwarding path to a
separate RTOS diagnostic endpoint. This is distinct from the **CAN/DPS** diagnostic path
captured in [`evidence/dps-logs/`](../evidence/dps-logs/) (ECU 0x80, DPS 4.56) and from the
FSA service layer ([`platform/fsa_protocol.md`](../platform/fsa_protocol.md)).
[`platform/security.md`](../platform/security.md#can--uds-diagnostic-services--pointer-only)
summarizes the `gm_diagnosticsd` SELinux domain and its UDS SID list; this document adds the
live Ethernet wire format and trust model.

Y175: a shell that ran as UID 1000 in `system_app` connected to the UID 0 listener on port
49156, with no protocol data sent. This confirms TCP reachability from that domain. It does
not confirm service identity, request authorization, or calibration-write access.

We obtained the binary by extracting `/bin/diagnosticsd` from vendor ext4 image `86331650`
(`debugfs -R 'dump ...'`). SELinux blocks a live pull from the `adbd` context.

In the live Y175 disk capture (`W213E-Y175.5.2-SIHM22B-383.1`,
`/tmp/radio_audit/20261005_232227/raw/`), `diagnosticsd` runs
(`init.svc.diagnosticsd=running`), as PID 590, root, SELinux domain `gm_diagnosticsd`
(`ps.txt:132`; the PID is capture-specific), and listens on `0.0.0.0:49156` (net_sockets.txt
TCP row `00000000:C004`, `st=0A`, `uid=0`, inode 13683; `0xC004`=49156), bound to INADDR_ANY,
not loopback. This capture (shell uid 2000) confirms only that the listener exists, its root
ownership, and the `0.0.0.0` bind. It does not re-exercise the UDS wire format, the `0x27`
seed/key gate, the VIP-tier relay, privilege tiers, or the worker-starvation DoS.

---

## Contents

This content is split by subject matter. Each destination file is self-contained, with its own
section headings and anchors. Links target those files.

| File | Covers |
|---|---|
| [`diagnosticsd_protocol.md`](diagnosticsd_protocol.md) | Process profile, 8-byte wire header, SID/DID/RID service tables, native Java handler inventory, the native wire-SID↔enum bimap (root cause of the `11`/`23` NRC-25 failures), legacy service labels, HIDL interfaces, source structure/symbols, OBD-via-Binder |
| [`diagnosticsd_security_access.md`](diagnosticsd_security_access.md) | Live T1 SecurityAccess (31-byte seed / 12-byte key → `67 02`), live ECUReset validation, binary-confirmed trust model (tester/session checks, per-level allowed-SID table) |
| [`diagnosticsd_dos.md`](diagnosticsd_dos.md) | Oversized-payload behavior and the confirmed unauthenticated worker-starvation DoS |
| [`diagnosticsd_dids_and_dtc.md`](diagnosticsd_dids_and_dtc.md) | RH850/UART DID correlation, the bounded read-only sweep (DTC/memory/file probes), the exhaustive 0x0000–0xFFFF DID sweep, cross-state verification, and the calibration-identity archive comparison |
| [`diagnosticsd_routines_and_recovery.md`](diagnosticsd_routines_and_recovery.md) | RoutineControl outcomes (0249/0475/0260/0248/FF01/etc.), the full calibration-clear → NoCalibration fault → MDI2 LTZ recovery incident, the BCM-replacement/factory-wipe investigation, and the AVTP pcap/audio side-findings |
| [`diagnosticsd_network_topology.md`](diagnosticsd_network_topology.md) | The Android→diagnosticsd→CAN UDS surface, the direct-T1/DoIP bench approach, and the vlan4 internal-GHS-fabric topology finding |

### Follow-up findings

- [Working T1 ADB](diagnosticsd_network_topology.md#working-t1-adb-follow-up):
  radio TCP 9040, source-bound host relay 19040.
- [UART checksum scope](diagnosticsd_routines_and_recovery.md#uart-checksum-scope):
  logged seed-buffer checksums match Adler-32; does not recover UDS seed/key math.
- [Audio follow-up](diagnosticsd_routines_and_recovery.md#audio-usage-follow-up):
  16 public usages mapped to live PCM positions; five system usages refused focus.
  Wire reference: [avb_audio_transport.md](../platform/avb_audio_transport.md#4-vlan-stream-inventory-and-packet-layout).

---

## Open Questions

Resolved items: there is no pre-allocation DoS (RSS stays flat up to the declared 1 GiB), but
there is a confirmed worker-starvation DoS; `readHeader` is at `0x46260`; tester `0x00F4` was
live-validated through a level-1 SecurityAccess grant; and the device rejects
`DIAG_CUSTOM (0x15)` (`7F 15 10`). See [DoS](diagnosticsd_dos.md#oversized-payload-behavior) and [T1
SecurityAccess](diagnosticsd_security_access.md#live-t1-securityaccess).

Open:
- `readHeader` exact worker-starvation call flow/loop structure — needs: binary trace.
- Concurrent-handler mechanism (serialized dispatcher vs fixed-size pool) — needs: binary trace; N=1 0.02→1.32 s, N=2 0.02→2.55 s, N=3 full timeout (≥3 s) is consistent with either.
- `IDiagnosticsInternalService` via vndbinder — needs: vendor SELinux domain.
- Whether worker-starvation affects sibling `vendor.gm.diagnostics.*` HIDL services (`bridge`, `obd`, `internal`, `powermode`) or `IDiagnosticsEthernetService` is isolated — needs: per-service accept-loop test.
- Android permission gate on the `diagnosticsd` CAN UDS `$22` surface (permission name, grant path, uid=2000 reachability) — see [CAN UDS surface](diagnosticsd_network_topology.md#android--diagnosticsd--can-uds-surface-non-mdi2).
- ELK control path: VIP selector `8180` traced statically; GWM FDF0 and GM IOCID 8180 rejected by missing Android handlers on the Ethernet route; CAN acceptance, outer gates and ELK entry — needs: CAN-route test. See [live test](diagnosticsd_routines_and_recovery.md#gwm-boot-target-and-gm-8180-follow-up), [firmware trace](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#vip-elk-control-selector-and-gwm-comparison-2026-11-15).

## GM service-data note (ALLDATA)

The GM ALLDATA documentation for this vehicle publishes **no UDS/GMLAN diagnostic addresses**. The "Code"
column (A11, T3, K9…) is the RPO/schematic designator, not a bus address. So request/response
IDs like `0x14DA80F1` come from **captured bus traffic** (`../evidence/dps-logs/`), not from GM
docs. The dealer-side scan-tool (**GDS2**) *data-parameter* lists for A11 Radio, T3 Amp, and
K9 BCM — Ethernet per-port Rx/Tx fail counters plus IPs, MEC, ANC/mic levels, battery-sensor
stream, and so on — are catalogued in
[`../evidence/enumeration/README.md`](../evidence/enumeration/README.md) §Vehicle module
inventory. The diagnostics/programming CAN bus is **CAN6 (5 Mbit/s)**, per
[`../platform/ethernet_networking.md`](../platform/ethernet_networking.md#can-bus).

> **Tester-ID note:** the generic OBD tester (F1) request to ECU 0x80 is `0x14DA80F1`; the
> dedicated tester (F2) request is `0x14DA80F2`. The response IDs `0x145AF180` (F1) /
> `0x145AF280` (F2) are the **DPS/`A11_CSM_x80.Txt`-declared** values and do **not** occur on
> the wire. The on-wire response of the radio to the F1 request is `0x14DAF180` (passive capture
> `sps-tool/Driving/can_2026-12-04T23-04-09Z.log`, 955 frames; `id=145a` count 0 in all three
> in-vehicle logs). The bench F2 response is `0x14DAF280`.

**UART RX:** a CR/LF/Ctrl-C burst test on MCU RX pin 170 at 115200/8N1 produced no recognizable
prompt or shell. Pin-52 logs remained readable and included NoCalibration. This did not verify
MCU reception or the RX mux. See [UART
findings](../hardware/module/vip_mcu.md#2-uart-rlin3-pinout).
