# Vehicle Network Topology

CAN diagnostic addresses, ECU census, Ethernet VLAN addresses and CAN↔SoC join points for the
A11 radio and the test vehicle. Message tables: [can_network.md](can_network.md).

**Related:** [ethernet_networking.md](ethernet_networking.md) · [can_network.md](can_network.md) ·
[fsa_protocol.md](fsa_protocol.md) · [security.md](security.md) · [ota_programming_roles.md](ota_programming_roles.md) ·
[avb_audio_transport.md](avb_audio_transport.md) · [pi_swap_feasibility.md](pi_swap_feasibility.md) ·
[qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md) · [emulator.md](emulator.md) ·
[`../diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md) ·
[`../hardware/connectors.md`](../hardware/connectors.md)

**Evidence:** DPS = [`../evidence/dps-logs/A11_CSM_x80.Txt`](../evidence/dps-logs/A11_CSM_x80.Txt) (this document
gives line numbers). The log contains the VIN. This document does not reproduce the VIN. ARP = `../evidence/enumeration/Y181/apr2026/raw/arp_table.txt`.
ENUM = [`../evidence/enumeration/Y181/enumeration_report.txt`](../evidence/enumeration/Y181/enumeration_report.txt).
PROBE = `../evidence/enumeration/Y181/jun2026/claims_probe.txt`. F1–F3 = in-vehicle CAN logs
([can_network.md](can_network.md#evidence-and-capture-notation)).
`ALLDATA BBM` = `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf` (PDF page numbers).
It is licensed manufacturer service documentation in an external archive.

---

## Plane 1 — CAN (from the DPS scan)

| Item | Value | Evidence |
|---|---|---|
| Tool | DPS 4.56.0000 | DPS:1 |
| Subnet | LS-CAN, link `CAN7: LS-CAN (L)`. This name is a DPS tool label. The manual has no low-speed bus (see [Serial data buses](#serial-data-buses-manual)) | DPS:83–84 |
| Tester address | `F2` for every ECU (ReqCANId `14DA{ecu}F2`) | DPS:146–169 |
| ECUs enumerated | 24: `0x11 0x18 0x1A 0x28 0x31 0x40 0x41 0x45 0x58 0x59 0x60 0x68 0x6D 0x75 0x80 0x81 0x97 0xA4 0xA8 0xB9 0xBA 0xBD 0xBE 0xBF` | DPS:146–169 |
| Gateway `0x45` | ReqCANId `0x14DA45F2`, RspCANId `0x14DAF245`. All other ECUs respond on `141AF2xx`/`142AF2xx`/`144AF2xx`/`145AF2xx`. `Gateway Wake-up Enabled!` precedes the ECU scan | DPS:153, DPS:106–107 |
| Radio `0x80` | ReqCANId `0x14DA80F2`, RspCANId `0x145AF280` (DPS-declared). The F1 wire response is `0x14DAF180` (raw logs). The F2 wire response would be `0x14DAF280` by the F-byte rule. It is not observed: the wire capture has no F2 session (see `can_network.md` Unverified and `identity_bom.md`). ECUID `004B41DC0000160006104145610114AC` | DPS:160, DPS:60 |

Response-ID groups (DPS:146–169):

| RspCANId prefix | ECUs |
|---|---|
| `141AF2` | `0x31 0x58 0x59 0x6D 0xBF` |
| `142AF2` | `0x11 0x18 0x1A 0x28 0x40 0x41 0xBD` |
| `144AF2` | `0x75 0xA4 0xA8 0xB9 0xBA` |
| `145AF2` | `0x60 0x68 0x80 0x81 0x97 0xBE` |
| `14DAF2` | `0x45` |

These are DPS-enumerated 29-bit response IDs. No `141A…/142A…/144A…/145A…` ID occurs on the F1–F3 wire capture (`id=145a` count 0 in all three in-vehicle logs). The radio segment uses `14DAF{tester}{ecu}`.

On the radio's local CAN segment (F1–F3), the radio receives `14DA80F1`/`F3`/`F5`,
`10DBFEF1`/`F3`/`F5` and `14DAF645`. The radio transmits `14DAF180`/`F380`/`F580` and `14DA45F6`
([can_network.md](can_network.md#in-vehicle-capture-test-vehicle-2026-12-04)). The VIP_APP
RX/TX diagnostic routes are in [can_network.md](can_network.md#firmware-receivetransmit-configuration).

Diagnostic addresses:

- Radio (CSM): `0x80`.
- Gateway: `0x45`.

Ethernet UDS to the radio uses the root `diagnosticsd`. It listens on TCP 49156 on `0.0.0.0` (ENUM:7382).
Protocol detail: [`../diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md).
SecurityAccess: [security.md](security.md#mec-manufacturer-enable-counter). UDS service table:
[vehicle_config.md](vehicle_config.md#uds-diagnostic-services-used-by-dps).

Cadillac VIN IDs `0x712`, `0x75F` ([qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md))
do not occur in F1–F3. `0x49B` occurs without VIN characters.

### Serial data buses (manual)

The K56 Serial Data Gateway Module connects CAN 1, CAN 2, CAN 3, CAN 4 and CAN 5. CAN 6 and CAN 7 connect
the X84 Data Link Connector to K56 only. CAN 6 is the bus for service diagnostics. CAN 7 is the bus for
assembly plant programming, on X84 terminals 1 and 9. The manual does not use the names HS-CAN or LS-CAN.
CAN 2 operates at 2 Mbit/s. CAN 6 and CAN 7 operate at 5 Mbit/s. The other four buses operate at 500 kbit/s
(`ALLDATA BBM` p.169–171, Data Link Communications; p.508–510, K56 X1 and X2; p.774, X84).

The radio is on CAN 5 (circuits 4984/4985) at A11 X6 pins 9/10 (`ALLDATA BBM` p.243, A11 Radio X6 (IOK)).
The other CAN 5 nodes are A26, K56, K73, P16, T3 and T22 (`ALLDATA BBM` p.263, 508, 526, 618, 735, 760).
The fuse tables show K73 with RPO UE1, T3 with RPO UQA and T22 with RPO K4C (`ALLDATA BBM` p.211, 215).
The test vehicle has these RPOs ([`../hardware/module/identity_bom.md`](../hardware/module/identity_bom.md)).

---

## Plane 1a — SecOC (CAN frame authentication)

External source [S2] (Lyriq captures) describes
`MAC = CMAC_AES128_k(data_id(u8) ‖ BE32(can_id) ‖ BE64(freshness) ‖ payload)`.
The wire carries the MAC truncated to 27 bits.

Frame layout on the test vehicle's radio segment (F1–F3; [can_network.md](can_network.md#frame-classes-on-the-vehicle-segment)):
37 of 328 standard IDs carry a 4-byte prefix. In the prefix, b0, b1, b2 and b3 bits 5–7 hold 27 high-entropy
bits. The b3 bits 0–4 hold the 5-bit freshness LSBs (+1 or +2 per frame).

33 IDs are companion
freshness-counter frames. Each has a 32-bit little-endian counter in b0–b3, and b4–b7 = 0. 16 of them track
an identified authenticated ID. The FW181 COM descriptor for `229` defines a 27-bit field. The tests did not cover the CMAC
algorithm, data IDs and keys. No companion ID is in the VIP_APP RX table.

Power mode: [S2] describes a `0x370` field (`bit37:3`, Off=1, Accessory=2, Run=3, Crank=4,
Propulsion=5). `0x370` does not occur in F1–F3. On the radio segment, power mode is in `0x284`
b4 bits 3–5 (VHAL `SPMP_SysPwrModeAuth`).

[S2]: https://surrealdev.com/rooting-the-cadillac-part-2-secoc/

---

## Plane 2 — Automotive Ethernet (VLAN 4 / 5)

Radio interfaces (PROBE:101–109; ENUM:7167–7173):

| Interface | Address |
|---|---|
| `eth0` | `192.168.1.100/24` |
| `vlan5` | `192.168.1.100/24` |
| `vlan4` | `172.16.4.100/24` |
| `br0` | `192.168.5.1/24` |

### vlan5 · `192.168.1.0/24`

| IP | MAC (ARP) | Label |
|----|------|------|
| .100 | — (radio) | CSM / IVI |
| .102 | `02:04:00:00:02:00` | see [§Unverified](#unverified) |
| .106 | `02:04:00:00:04:00` | see [§Unverified](#unverified) |
| .112 | `02:05:00:00:02:00` | see [§Unverified](#unverified) |

### vlan4 · `172.16.4.0/24`

| IP | MAC (ARP) | Label |
|----|------|------|
| .100 | — (radio) | IVI |
| .14 | `02:02:00:00:04:00` | see [§Unverified](#unverified) |
| .107 | `02:05:00:00:02:00` (same MAC as vlan5 `.112`) | see [§Unverified](#unverified) |
| .112 | `10:66:50:0c:ed:d3` (only universally administered MAC in the table) | see [§Unverified](#unverified) |

All other ARP entries use locally administered `02:xx` MACs. These MACs have bit 1 of the first octet set.

### Physical Ethernet buses (manual)

Ethernet bus 2 (circuits 4757/4758) connects A11 to K56. On an IOK vehicle, Ethernet bus 4 (7210/7211)
connects A11 to K73. Ethernet bus 6 (7214/7215) connects A11 to T3. Ethernet bus 7 (7216/7217) connects K56
to P16. Ethernet bus 1 connects the X84 Data Link Connector to K56 (`ALLDATA BBM` p.170–171, Ethernet Bus
Description). The manual describes bus 5 (A11 to P22F) and bus 14 (A11 to P29), but no connector view
contains their circuits.

The A11 X11 (IOK) connector has three Ethernet pairs:

- Bus 2 on pins 3/4.
- Bus 6 on pins 8/9.
- Bus 4 on pins 11/12.

The view shows pins 1/2 as not occupied (`ALLDATA BBM` p.250). The K56 X3 view shows two
pairs of Ethernet bus 2 on an IOK vehicle: pins 9/10 and pins 7/8 (`ALLDATA BBM` p.512). The manual does not
show the radio end of the second pair. Per-pin detail: [ethernet_networking.md](ethernet_networking.md#physical-automotive-ethernet-bus-map).

### Reachable services and host firewall (topology summary; findings: security.md)

Sockets in LISTEN state on the Y181 radio (ENUM:7375–7395). Netstat truncates IPv4-mapped addresses
to `192.168.1.1`.

| Port | Bind | Service |
|---|---|---|
| 49156/tcp | `0.0.0.0` | `diagnosticsd` |
| 9016/tcp | `192.168.1.1xx` (vlan5) | — |
| 9002/tcp | `192.168.1.1xx` (vlan5) | — |
| 9010/tcp | `192.168.1.1xx` (vlan5) | — |
| 53/tcp | `127.0.0.1`, `192.168.5.1` | DNS |
| 7000/tcp, 6363/tcp | `0.0.0.0` | — |

Firewall rules and allow-listed sources: [security.md](security.md) and [§Unverified](#unverified).

### Service / protocol layer

FSA wire format: [fsa_protocol.md](fsa_protocol.md). `diagnosticsd` protocol:
[`../diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md).

---

## Join points

- **Radio** — CAN `0x80` is via the VIP MCU. Ethernet `.100` is on vlan5/vlan4. VIP↔SoC HDLC IPC is
  the CAN↔Android path ([vip_ipc_ghs.md](vip_ipc_ghs.md), [emulator.md](emulator.md)).
- **Gateway `0x45`** — DPS wake-up and gateway reads route through `0x45` (DPS:95–107, 153). The
  vlan4 `.112` Ethernet node is K56. Its MAC equals the DoIP gateway logical address `0x0C45`. CAN
  device `0x45` and DoIP entity `0x0C45` return the same identity bytes. ALLDATA places only K56 on
  the DLC Ethernet and CAN. `[C]`
- **Module names**
  - The fuse label `CGM` identifies the K56 Serial Data Gateway Module.
  - The fuse label `TCP` identifies the K73 Telematic Control Module (`ALLDATA BBM` p.215, fuse F12).
  - The label of fuse F32 contains `CSM` (`ALLDATA BBM` p.215).
  - Fuse F32 supplies the A11 Radio (`ALLDATA BBM` p.215).
  - K56 and K73 are different modules with different connectors (`ALLDATA BBM` p.508–512, 526–529).
  - K56 is on CAN 1 to CAN 5 and on Ethernet buses 1, 2 and 7.
  - K73 is on CAN 5 and on Ethernet bus 4.
  - K73 has two cellular antenna connectors (`ALLDATA BBM` p.528–529).
- **Firmware labels** — The firmware label `TCP_ETH` uses the abbreviation that the fuse table uses for
  K73. The labels `CGM_ETH` and `CGM Host Processor` use the abbreviation for K56. The label `AMP_ETH`
  agrees with T3 on Ethernet bus 6. The label `IPC` agrees with P16 on Ethernet bus 7, which is on the K56
  switch. The manual does not give an IP address for a module.

---

## Open items

1. Per-pair capture of Ethernet buses 4 and 6 ↔ IP segment.
2. CAN address → function map for the ECUs in the DPS scan other than `0x45` and `0x80`.
3. Proof that the `02:05:00:00:02:00` node (firmware label `CGM Host Processor`, vlan4 `.107` /
   vlan5 `.112`) is part of K56. It answers no diagnostic identity request. The vlan4 `.112` node is
   already identified as K56 (see Join points).
4. SecOC on this vehicle: CMAC construction, data IDs, keys, and whether the VIP verifies any MAC.
5. VLAN-502 CAN-over-Ethernet mirror on the vehicle side.

## Open conflicts

1. vlan5 `.112` and vlan4 `.107` share MAC `02:05:00:00:02:00` (ARP). vlan4 `.112` has a
   different, universally administered MAC. Node labels for these addresses differ between
   repository documents:
   - `.107`: CGM host (CGM_OTA) `[I]`. The RTOS/GHS label is not supported. It rests on one
     unretained TTL=255 note, and the service catalog's RTOS device is `.101`.
   - `.112`: CGM.

## Unverified

- ECU census of 27 from a live MDI2 DoIP read (F1B0 broadcast). The read adds `0x6B` `0x84` `0x96` as Ethernet/DoIP nodes. An archive DoIP capture holds the 27 F1B0 replies. The named `dps_readx80` log is not in this repo.
- `0x45` = CGM (Central Gateway Module). The DPS scan and the EcuID table confirm it. The GIS763 CalDef `GIS763_Gateway = 69` (= `0x45`) agrees, but that CalDef entry is a default.
- Ethernet diagnostic address `0x0084`, 8-byte header and validated tester `0x00F4`. Tester F4 + extended session yields a 31-byte `0xFF` seed and `67 02` — needs: retained TCP capture.
- Radio SecurityAccess: 31-byte seed (16-byte fixed + 15-byte variable), 12-byte key, `67 02`. MEC `F1A0=FF` bypasses the SoC ADB client-certificate requirement — needs: retained UDS capture / firmware pointer.
- SecOC claims — needs: validation on this vehicle (source [S2] only):
  - SecOC freshness is a 64-bit BE counter.
  - Central Gateway forwards selectively and sometimes checks the MAC.
  - SecOC keys are provisioned by RoutineControl with the SHE KDF (M1/M2/M3).
- Switch IC:
  - Broadcom BCM89551 (MY22/DV) vs Marvell 88Q5050 (MY23+).
  - `persist.vendor.harman.hardwareid` selects the IC.
  - The switch blob carries `MVL88Q5050_globalB_234702AB_02_09_1003`, and live adb shows
    `ethmvlctrlmgr` running. The Y181 bench reports `Marvell firmware version: 02_09_1003, config
    version: 234702AB`, part 85759612.
  - Bench hardwareid `MY23DV1` — needs: a source (not in the property dump).
- Bench SOME/IP-SD is silent. IGMP joins mDNS `224.0.0.251`/`ff02::fb` and `224.0.0.1`, but not `239.192.0.1`. The 25 s / 20 s listens returned 0 packets (2026-10-06) — needs: retained `/proc/net/igmp` output and listener log.
- SOME/IP-SD multicast `239.192.0.1` UDP 30490 — needs: capture or config pointer.
- vlan5 labels — needs: FSA DeviceInformation / config file pointer:
  - `.102` `TCP_ETH` with an Ethernet gateway/router role (DNS, SOME/IP-SD, shares MAC with `172.16.4.1`)
  - `.103` AMP_ETH Bose amplifier
  - `.104`/`.105` RSI1/RSI2
  - `.106` IPC (Visteon)
  - `.107` CGM host
  - `.108`/`.110` LOWRADIO/PDR
  - `.112` CGM_ETH/CGM_OTA
  - `.101` ADB
  - `.109` allow-listed source
- vlan4 labels — needs: capture/config pointer:
  - `.1` router
  - `.14` ACP
  - `.12/.13/.15` EOCM
  - `.107` RTOS/GHS partition (TTL 255)
  - `.112` external CGM (TTL 64)
  - The code references other subnets `192.168.118.x` and `172.16.5.x`.
- OUI `10:66:50` = Robert Bosch. The raw `../evidence/enumeration/Y181/apr2026/network_scan.txt` guesses (`possibly Harman/Samsung` at :32, `OUI unknown` at :42) are stale.
- Bus 2 traffic — needs: retained T1 pcap (tap notes `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` (external archive, not in repo) are not raw captures):
  - Bus 2 carries VLAN 2 (PCP 2, AVTP ~2,900 pps, 3 AAF + 1 TSCF/ACF streams).
  - Bus 2 carries VLAN 5 (PCP 1) and VLAN 4 (PCP 1).
  - Bus 2 carries untagged traffic.
  - A switch in the tap path stripped 802.1Q tags.
- 146 gPTP frames from the radio MAC to `01:80:c2:00:00:0e`. The configured grandmaster is `daemon_cl -GM` — needs: retained pcap and init-script pointer.
- Radio SYNs every ~4 s toward 9005/9012 — needs: retained pcap.
- X11 pins 1/2 are the second pair of Ethernet bus 2 from K56 X3 pins 7/8 — needs: a continuity test. X11 pins 1/2 are active. They have the same VLAN trunk and the opposite PHY master/slave role — needs: retained pcap.
- Allow-listed sources — needs: retained sweep output / iptables dump:
  - `192.168.1.100:9016` ← `.102`, `.112`
  - `:9002` ← `.106`, `.109`, `.112`
  - `172.16.4.100:49156` ← `.107`, `.112`
  - No other allow-listed identity or port in LISTEN state in either /24.
- Host firewall — needs: iptables dump and test log:
  - `INPUT` default DROP, `OUTPUT` ACCEPT.
  - Rules key on (source IP, dest port) only.
  - ADB relocated to an allow-listed port passes.
  - Inbound TCP/5555 is dropped.
- FSA — needs: decompiled-source pointer and capture:
  - Services by port: 9002 RemoteModuleHMI, 9005 OnStarFunctions, 9010 DeviceInformation, 9011 ProgrammingMaster not instantiated, 9012/9018 RemoteReflash, 9016 NAM, 9020 DisplaysCoordination.
  - Header magic: `0x5AA5`.
  - No authentication.
  - NAM brokers EAP-AKA. decompiled-source pointer and capture.
- The telematics module (K73) has a cellular link to `vtmpub.oboservices.mobi` — needs: capture or config pointer.
- VLAN 502 CAN-over-Ethernet mirror (UDP 59200, `172.16.50.207→239.192.0.9`). The element frame format is per [S2] below. Bench negatives: 30.019 s capture, 89,385 frames, 0 VLAN-502; `radio-en12-20261114.pcapng` 615,366 frames, 0 matches — needs: retained bench pcaps; vehicle-side capture.

  Frame encapsulation per [S2] (little-endian `element_id`):
  ```
  element header (7B):  type=0x02(CAN/CAN-FD) | body_len(2B BE) | element_id(4B LE = CAN ID)
  type-0x02 body:       extended(1B: 0=11-bit,1=29-bit) | dlc(1B) | actual_len(1B)
    metadata[5]:  [0]=controller mirror(==[2]) [1]=FD marker(0x30) [2]=channel fca0..fca9
                  [3]=flags (0x01/0x09 dominant; 0x04/0x0A/0x0B rare) [4]=reserved
    rolling[4]    timestamp-like counter
    data[actual_len]
    trailer[4]    = rolling byte-reversed (integrity check)
  ```
- No IPsec/MACsec on the in-vehicle Ethernet of the [S2] vehicles — needs: validation on this vehicle.
