# Vehicle Network Topology

CAN diagnostic addressing, ECU census, Ethernet VLAN addressing and CAN↔SoC join points for the
A11 radio and the test vehicle. Message tables: [can_network.md](can_network.md).

**Related:** [ethernet_networking.md](ethernet_networking.md) · [can_network.md](can_network.md) ·
[fsa_protocol.md](fsa_protocol.md) · [security.md](security.md) · [ota_programming_roles.md](ota_programming_roles.md) ·
[avb_audio_transport.md](avb_audio_transport.md) · [pi_swap_feasibility.md](pi_swap_feasibility.md) ·
[qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md) · [emulator.md](emulator.md) ·
[`../diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md) ·
[`../hardware/connectors.md`](../hardware/connectors.md)

**Evidence:** DPS = [`../evidence/dps-logs/A11_CSM_x80.Txt`](../evidence/dps-logs/A11_CSM_x80.Txt) (line numbers
given; the log contains the VIN, not reproduced). ARP = `../evidence/enumeration/Y181/apr2026/raw/arp_table.txt`.
ENUM = [`../evidence/enumeration/Y181/enumeration_report.txt`](../evidence/enumeration/Y181/enumeration_report.txt).
PROBE = `../evidence/enumeration/Y181/jun2026/claims_probe.txt`. F1–F3 = in-vehicle CAN logs
([can_network.md](can_network.md#evidence-and-capture-notation)).

---

## Plane 1 — CAN (from the DPS scan)

| Item | Value | Evidence |
|---|---|---|
| Tool | DPS 4.56.0000 | DPS:1 |
| Subnet | LS-CAN, link `CAN7: LS-CAN (L)` | DPS:83–84 |
| Tester address | `F2` for every ECU (ReqCANId `14DA{ecu}F2`) | DPS:146–169 |
| ECUs enumerated | 24: `0x11 0x18 0x1A 0x28 0x31 0x40 0x41 0x45 0x58 0x59 0x60 0x68 0x6D 0x75 0x80 0x81 0x97 0xA4 0xA8 0xB9 0xBA 0xBD 0xBE 0xBF` | DPS:146–169 |
| Gateway `0x45` | ReqCANId `0x14DA45F2`, RspCANId `0x14DAF245` (all other ECUs respond on `141AF2xx`/`142AF2xx`/`144AF2xx`/`145AF2xx`); `Gateway Wake-up Enabled!` precedes the ECU scan | DPS:153, DPS:106–107 |
| Radio `0x80` | ReqCANId `0x14DA80F2`, RspCANId `0x145AF280` (DPS-declared); the F1 wire response is `0x14DAF180` (raw logs); the F2 wire response would be `0x14DAF280` by the F-byte rule but is not observed (no F2 session captured on the wire; see `can_network.md` Unverified and `identity_bom.md`); ECUID `004B41DC0000160006104145610114AC` | DPS:160, DPS:60 |

Response-ID groups (DPS:146–169):

| RspCANId prefix | ECUs |
|---|---|
| `141AF2` | `0x31 0x58 0x59 0x6D 0xBF` |
| `142AF2` | `0x11 0x18 0x1A 0x28 0x40 0x41 0xBD` |
| `144AF2` | `0x75 0xA4 0xA8 0xB9 0xBA` |
| `145AF2` | `0x60 0x68 0x80 0x81 0x97 0xBE` |
| `14DAF2` | `0x45` |

These are DPS-enumerated 29-bit response IDs; no `141A…/142A…/144A…/145A…` ID occurs on the F1–F3 wire capture (`id=145a` count 0 in all three in-vehicle logs — the radio segment uses `14DAF{tester}{ecu}`).

On the radio's local CAN segment (F1–F3) the radio receives `14DA80F1`/`F3`/`F5`,
`10DBFEF1`/`F3`/`F5`, `14DAF645` and transmits `14DAF180`/`F380`/`F580`, `14DA45F6`
([can_network.md](can_network.md#in-vehicle-capture-test-vehicle-2026-12-04)). The VIP_APP
RX/TX diagnostic routes are listed in [can_network.md](can_network.md#firmware-receivetransmit-configuration).

Diagnostic addresses: radio (CSM) `0x80`; gateway `0x45`. Ethernet UDS to the radio: root
`diagnosticsd`, TCP 49156 listening on `0.0.0.0` (ENUM:7382); protocol detail in
[`../diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md).
SecurityAccess: [security.md](security.md#mec-manufacturer-enable-counter). UDS service table:
[vehicle_config.md](vehicle_config.md#uds-diagnostic-services-used-by-dps).

Cadillac VIN IDs `0x712`, `0x75F` ([qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md))
do not occur in F1–F3; `0x49B` occurs without VIN characters.

---

## Plane 1a — SecOC (CAN frame authentication)

External source [S2] (Lyriq captures) describes
`MAC = CMAC_AES128_k(data_id(u8) ‖ BE32(can_id) ‖ BE64(freshness) ‖ payload)`, truncated to 27
bits on the wire.

Frame layout on the test vehicle's radio segment (F1–F3; [can_network.md](can_network.md#frame-classes-on-the-vehicle-segment)):
37 of 328 standard IDs carry a 4-byte prefix — b0, b1, b2 and b3 bits 5–7 = 27 high-entropy
bits, b3 bits 0–4 = 5-bit freshness LSBs (+1 or +2 per frame). 33 IDs are companion
freshness-counter frames (32-bit little-endian counter in b0–b3, b4–b7 = 0); 16 of them track
an identified authenticated ID. The FW181 COM descriptor for `229` defines a 27-bit field. CMAC
algorithm, data IDs and keys: not tested. No companion ID is in the VIP_APP RX table.

Power mode: [S2] describes a `0x370` field (`bit37:3`, Off=1, Accessory=2, Run=3, Crank=4,
Propulsion=5). `0x370` does not occur in F1–F3; power mode on the radio segment is `0x284`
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

All other ARP entries use locally administered `02:xx` MACs (bit 1 of the first octet set).

### Reachable services and host firewall (topology summary; findings: security.md)

Listening sockets on the Y181 radio (ENUM:7375–7395; netstat truncates IPv4-mapped addresses
to `192.168.1.1`):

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

- **Radio** — CAN `0x80` via the VIP MCU; Ethernet `.100` on vlan5/vlan4. VIP↔SoC HDLC IPC is
  the CAN↔Android path ([vip_ipc_ghs.md](vip_ipc_ghs.md), [emulator.md](emulator.md)).
- **Gateway `0x45`** — DPS wake-up and gateway reads route through `0x45` (DPS:95–107, 153).

---

## Open items

1. Per-pair capture of Ethernet buses 4/5/6/14 ↔ IP segment.
2. CAN address → function map for the ECUs in the DPS scan other than `0x45` and `0x80`.
3. Whether CAN `0x45` and the Ethernet nodes `.102`, `.107`, `.112` are the same physical module.
4. SecOC on this vehicle: CMAC construction, data IDs, keys, and whether the VIP verifies any MAC.
5. VLAN-502 CAN-over-Ethernet mirror on the vehicle side.

## Open conflicts

1. vlan5 `.112` and vlan4 `.107` share MAC `02:05:00:00:02:00` (ARP); vlan4 `.112` has a
   different, universally administered MAC. Node labels for these addresses differ between
   repository documents (`.107` CGM host vs RTOS/GHS partition; `.112` CGM).

## Unverified

- ECU census of 27 from a live MDI2 DoIP read (`dps_readx80`, F1B0 broadcast), adding `0x6B` `0x84` `0x96` as Ethernet/DoIP nodes — needs: the `dps_readx80` log (not found on any evidence root).
- Segmented buses behind `0x45`: HS-CAN + LS-CAN + "SER DATA 5"; "SER DATA 5" = "AUTOSAR CAN 5" = circuits 4984/4985, radio X6 p9/10, also carrying the Bose amp control link — needs: ALLDATA section/page citation.
- `0x45` = CGM (Central Gateway Module) per GIS763 CalDef `GIS763_Gateway = 69` — needs: CalDef file and offset.
- Ethernet diagnostic address `0x0084`, 8-byte header, validated tester `0x00F4`, F4 + extended session yields 31-byte `0xFF` seed and `67 02` — needs: retained TCP capture.
- Radio SecurityAccess: 31-byte seed (16-byte fixed + 15-byte varying), 12-byte key, `67 02`; MEC `F1A0=FF` bypasses the SoC ADB client-certificate requirement — needs: retained UDS capture / firmware pointer.
- SecOC freshness is a 64-bit BE counter; Central Gateway forwards selectively and sometimes checks the MAC; SecOC key provisioning via RoutineControl using the SHE KDF (M1/M2/M3) — needs: validation on this vehicle (source [S2] only).
- Switch IC Broadcom BCM89551 (MY22/DV) vs Marvell 88Q5050 (MY23+) selected by `persist.vendor.harman.hardwareid`; bench hardwareid `MY23DV1`; Y181 bench `ethmvlctrlmgr: Marvell firmware version: 02_09_1003, config version: 234702AB`, part 85759612 — needs: log file pointer.
- Three automotive-Ethernet connections to the switch in the vehicle trim — needs: user-observed record or ALLDATA citation.
- Bench SOME/IP-SD silent: IGMP joins mDNS `224.0.0.251`/`ff02::fb` and `224.0.0.1` but not `239.192.0.1`; 25 s / 20 s listens returned 0 packets (2026-10-06) — needs: retained `/proc/net/igmp` output and listener log.
- SOME/IP-SD multicast `239.192.0.1` UDP 30490 — needs: capture or config pointer.
- vlan5 labels: `.102` Ethernet gateway/router `TCP_ETH` (DNS, SOME/IP-SD, shares MAC with `172.16.4.1`); `.103` AMP_ETH Bose amplifier; `.104`/`.105` RSI1/RSI2; `.106` IPC (Visteon); `.107` CGM host; `.108`/`.110` LOWRADIO/PDR; `.112` CGM_ETH/CGM_OTA; `.101` ADB; `.109` allow-listed source — needs: FSA DeviceInformation / config file pointer.
- vlan4 labels: `.1` router, `.14` ACP, `.12/.13/.15` EOCM, `.107` RTOS/GHS partition (TTL 255), `.112` external CGM (TTL 64); other subnets `192.168.118.x`, `172.16.5.x` code-referenced — needs: capture/config pointer.
- OUI `10:66:50` = Robert Bosch — needs: IEEE/nmap OUI registry copy on an evidence root (`../evidence/enumeration/Y181/apr2026/network_scan.txt`:32 says "possibly Harman/Samsung", :42 "OUI unknown").
- Physical bus map: Bus 2 4757/4758 A11↔K56; Bus 4 7210/7211 ↔K73; Bus 5 7212/7213 ↔P22F; Bus 6 7214/7215 ↔T3 Bose amp; Bus 14 7230/7231 ↔P29 HUD — needs: ALLDATA "Data Link Communications" page citation.
- Bus 2 carries VLAN 2 (PCP 2, AVTP ~2,900 pps, 3 AAF + 1 TSCF/ACF streams), VLAN 5 (PCP 1), VLAN 4 (PCP 1) and untagged traffic; a switch in the tap path stripped 802.1Q tags — needs: retained T1 pcap (tap notes `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` (external archive, not in repo) are not raw captures).
- 146 gPTP frames from the radio MAC to `01:80:c2:00:00:0e`; configured grandmaster `daemon_cl -GM` — needs: retained pcap and init-script pointer.
- Radio SYNs every ~4 s toward 9005/9012 — needs: retained pcap.
- X11 pins 1/2 live with the same VLAN trunk and opposite PHY master/slave role — needs: retained pcap.
- Allow-listed sources: `192.168.1.100:9016` ← `.102`, `.112`; `:9002` ← `.106`, `.109`, `.112`; `172.16.4.100:49156` ← `.107`, `.112`; no other allow-listed identity or listening port in either /24 — needs: retained sweep output / iptables dump.
- `INPUT` default DROP, `OUTPUT` ACCEPT, rules keyed on (source IP, dest port) only; ADB relocated to an allow-listed port passes; inbound TCP/5555 dropped — needs: iptables dump and test log.
- FSA services by port (9002 RemoteModuleHMI, 9005 OnStarFunctions, 9010 DeviceInformation, 9011 ProgrammingMaster not instantiated, 9012/9018 RemoteReflash, 9016 NAM, 9020 DisplaysCoordination); header magic `0x5AA5`; no authentication; NAM brokers EAP-AKA — needs: decompiled-source pointer and capture.
- CGM / telematics has direct CAN access and a cellular link to `vtmpub.oboservices.mobi` — needs: capture or config pointer.
- VLAN 502 CAN-over-Ethernet mirror (UDP 59200, `172.16.50.207→239.192.0.9`), element framing per [S2] below; bench negatives (30.019 s capture, 89,385 frames, 0 VLAN-502; `radio-en12-20261114.pcapng` 615,366 frames, 0 matches) — needs: retained bench pcaps; vehicle-side capture.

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
