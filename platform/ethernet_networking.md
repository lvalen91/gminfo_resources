# Ethernet and Networking

Scope: the network architecture of the radio (gminfo37, Intel Apollo Lake, Android 12). The topics are:
- interfaces and addressing
- the backbone Ethernet switch
- VLAN 4/5 address maps
- listening ports and network ADB
- mDNS
- WiFi/Bluetooth
- USB identifiers and gadget
- the UART device table
- the physical Automotive-Ethernet bus map (X11/X84)

Out of scope (pointers only): AVB/gPTP/AAF audio transport, ELK RAM-Linux network tests, UDS/MDI2 diagnostics, IPC
channel detail, FSA wire protocol, and host-firewall findings.

Related: [hardware_specs.md](../hardware/specs.md), [vehicle_network.md](vehicle_network.md),
[avb_audio_transport.md](avb_audio_transport.md), [fsa_protocol.md](fsa_protocol.md), [elk_recovery.md](elk_recovery.md),
[security.md](security.md), [firmware_versions.md](firmware_versions.md), [ota_programming_roles.md](ota_programming_roles.md),
[vip_ipc_ghs.md](vip_ipc_ghs.md). Bench host: [../hardware/bench/current_bench.md](../hardware/bench/current_bench.md),
[../hardware/bench/bench_setup.md](../hardware/bench/bench_setup.md).

Evidence pointer abbreviations:

| Abbreviation | Path |
|---|---|
| `Y181B:` | `/Volumes/Y181B_cleanroom/os/` (build `W231E-Y181.3.2-SIHM22B-499.3`, `system/build.prop:29`) |
| `Y175-ENUM` | repo `evidence/enumeration/Y175/raw/` (build `W213E-Y175.5.2-SIHM22B-383.1`, `fingerprint.txt`) |
| `Y181-JUN` | repo `evidence/enumeration/Y181/jun2026/raw/` |
| `Y181-0909` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/` |
| `ETHSW` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y175/USB_Files/85759612` (1,497,632 bytes; byte-identical copy in `Y181B/USB_Files/`, sha256 `89505f43...`) |
| `T1-IV` | in-vehicle T1 pcaps `in-vehicle/t1_2026-12-04T{21-21-33,22-29-42,22-44-52,22-55-52}Z.pcap`, `.../sps-tool/Driving/t1_2026-12-04T{23-09-04,23-15-36}Z.pcap` (10,485,397 frames total across the 6 pcaps); tap = the unused automotive-Ethernet port used on the bench (`in-vehicle/SESSION_TIMELINE_2026-12-04.md`), which `ALLDATA BBM` identifies as X11 pins 1/2 "Not Occupied" |
| `ALLDATA BBM` | `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`. All `ALLDATA BBM` page numbers are PDF pages. Data Communications: PDF p.170/171 |

---

## 1. Interfaces and addressing

| Interface | Purpose | Address | Evidence |
|---|---|---|---|
| eth0 | Intel I210 (PCI `8086:157c`), driver `igb_avb` | MAC `02:04:00:00:01:00`; Y181 configured `192.168.1.100/24`; IPv6 link-local `fe80::4:ff:fe00:100` | `Y181B:system/bin/init_ethernet.sh:3`; `Y181B:vendor/etc/init/hw/init.bxtp_gm.rc:596`; `T1-IV` |
| vlan4 | VLAN 4 on eth0, `egress-qos-map 0:1` | `172.16.4.100/24` | `init_ethernet.sh:8`; `Y175-ENUM/network_interfaces.txt:23-37`; `T1-IV` ARP |
| vlan5 | VLAN 5 on eth0, `egress-qos-map 0:1` | `192.168.1.100/24` | `init_ethernet.sh:5`; `Y175-ENUM/network_interfaces.txt:23-37`; `T1-IV` ARP |
| br0 | WiFi hotspot bridge | `192.168.5.1/24` | `Y175-ENUM/network_interfaces.txt:23-37` |
| wlan0 | - | `NO-CARRIER`, state `DORMANT`, MAC `58:e4:03:47:d8:9e` | `Y175-ENUM/network_interfaces.txt:41-42` |
| wlan1 | br0 member | IPv6 link-local `...fe87:d89e` (shared with br0) | `Y175-ENUM/network_interfaces.txt:39,43,45` |
| wlan2 | br0 member | IPv6 link-local `...fee7:d89e` | `Y175-ENUM/network_interfaces.txt:47,49` |

- `init.svc.hostapd_bcm=running`, `init.svc.hostapd=stopped`: `Y175-ENUM/all_properties.txt:123-124`.
- `persist.sys.wifi.only2g=1`: `Y175-ENUM/all_properties.txt:208`.
- `net.hostname=myChevrolet`: `Y175-ENUM/all_properties.txt:184`.
- `# CONFIG_IGB is not set`: `Y181-JUN/kernel_config.txt:2049`. `igb_avb.ko` PCI alias `8086:157C`.
- VIP-to-SoC UART IPC: [vip_ipc_ghs.md](vip_ipc_ghs.md).

## 2. Backbone Ethernet switch

### 2.1 Variants (board-variant, not a discrepancy)

`Y181B:vendor/etc/init/hw/init.bxtp_gm.rc:17-68` sets `vendor.harman.ethernetswitch` from
`persist.vendor.harman.hardwareid`. `init.bxtp_gm.rc:1324-1328` and `ethmvlctrlmgr.rc:9-13` start the manager on that
property.

| Variant | hardwareid values (`init.bxtp_gm.rc:17-68`) | `ethernetswitch` | Manager |
|---|---|---|---|
| Broadcom | ED, DV1, DV2, DV4, DV6, PV1, MY22PV01-05, PV1BCMX28, MY22PV07, MY22PV08 | `bcm` | `ethctrlmgr` |
| Marvell 88Q5050 | MY23DV0, MY23DV1, PV1MVLX28, MY24DV1 | `mrvl` | `ethmvlctrlmgr` |

- `ETHSW` is package `ethernet_gb_combined`. It contains two switch images: the Broadcom image `BCM89530B0_globalB_22484A_3.1.3` (fwversion string at offset 173672) and the Marvell file `MVL88Q5050_globalB_234702AB_02_09_1003.bin` (offset 186597).
- Y181 runtime: `init.svc.ethmvlctrlmgr=running`, `init.svc.ethctrlmgr=stopped` (`Y181-JUN/all_properties.txt:105-106`;
  also `Y181-0909/all_properties.txt`); `ethmvlctrlmgr.rc` user `vendor_ethctrlmgr`.
- Y175 runtime: `ethctrlmgr` running, `ethmvlctrlmgr` stopped (`Y175-ENUM/all_properties.txt:104-105`).
- `Y181B:vendor/etc/ethmvlctrl_globalB.cfg`: switch name `marvell_88q5050` (:3), RMU interface `eth0` (:8).
- hardwareid-to-driver map in the video stack: [../video/hardware_rendering.md](../video/hardware_rendering.md).

### 2.2 Switch-port labels

`ETHSW` `msrpCfg.streamCfg` (key at byte offset 180453) connects each VLAN 2 multicast stream to an egress
port set. Each `mask` is a decimal bitmask. It uses the same port numbers as
[section 2.4](#24-configured-vlans-and-port-numbering-reconciliation):

| Stream DMAC | Stream | `mask` | Port bit(s) | Switch port |
|---|---|---:|---|---|
| `91:e0:f0:00:fe:03` | `csm_rsi` TX | 1 | 0 | RSI leaf |
| `91:e0:f0:00:fe:02` | `csm_amp` TX | 2 | 1 | AMP leaf (Bose T3, Ethernet bus 6) |
| `91:e0:f0:00:fe:06` | `csm_tcp` TX | 8 | 3 | TCP leaf |
| `91:e0:f0:00:fe:01` | clock reference | 11 | 0, 1, 3 | the three audio-sink leaves |
| `91:e0:f0:00:fe:04`, `:05`, `:07` | RX streams | 32 | 5 | I210 uplink |

Port bit 1 is the Bose T3 amplifier (`csm_amp` = `AMP_ETH`, Ethernet bus 6; [avb_audio_transport.md](avb_audio_transport.md)).
Port bit 5 is the gigabit uplink to the I210. The RX streams (endpoint-to-radio) come back on this port. The
audio table does not give labels for port bits 2 and 4.

### 2.3 Shipped switch speeds [C]

`ETHSW` `portCfg.intfCfg` (key at byte offset 182627):

| Config `intf` | `mode` (enabled) | `br` | `speed` |
|---|---|---|---|
| 0, 1 | true | slave | `100` |
| 2 | true | master | `100` |
| 3, 4 | true | slave | `100` |
| 5 | true | auto | `1000` |
| 6, 8 | false | auto | `auto` |
| 100, 101 | false | slave | `100` |

`Y181B:vendor/etc/ethmvlctrl_globalB.cfg` (second numbering domain):

| `portname` | `mode` | `speed` | Lines |
|---|---|---|---|
| port1 | slave | 100 | 11-18 |
| port2 | master | 100 | 21-28 |
| port3 | slave | 100 | 31-38 |
| port4 | slave | 100 | 41-48 |
| port7 | slave | 1000 | 51-58 |

- `ETHSW` offset 164019: CLI help `avb port speed set <port> <auto|100|1000>`.
- `portCfg intf 5` (1000) = `ethmvlctrl_globalB.cfg` `port7` (1000) = the I210 uplink (= stream-mask bit 5,
  section 2.2). The other `intf` / `portN` indices are the 100BASE-T1 leaf ports. Only the AMP leaf has a known
  physical connector (port bit 1 = Ethernet bus 6, section 2.2). No map from the other leaves to physical
  connectors exists.

### 2.4 Configured VLANs and port-numbering reconciliation

`ETHSW` `dot1qCfg.vlanCfg` (key at byte offset 182024), decimal bitmasks in the config's own numbering domain:

| VLAN | `tag` | `untag` | Tagged bit positions |
|---|---|---|---|
| 1 | 0 | 511 | none; bits 0-8 untagged |
| 2 | 43 | 0 | 0, 1, 3, 5 |
| 4 | 47 | 0 | 0, 1, 2, 3, 5 |
| 5 | 47 | 0 | 0, 1, 2, 3, 5 |
| 6 | 13 | 0 | 0, 2, 3 |
| 9 | 10 | 0 | 1, 3 |

- The VLAN 2 tagged member mask 43 (bits 0, 1, 3, 5) is equal to the union of the stream egress masks in
  [section 2.2](#22-switch-port-labels) (`csm_rsi` 1 | `csm_amp` 2 | `csm_tcp` 8 | clock reference 11 | RX 32 = 43).
  The union is the three audio-sink leaves and the I210 uplink. The VLAN 2 mask and the port-to-stream map agree.
- The VLAN IDs observed in `T1-IV` are untagged, 2, 4, and 5. VLAN 6 and VLAN 9 are configured in the switch but not observed. The switch masks give VLAN 6 ports {0,2,3} and VLAN 9 ports {1,3}. Neither mask includes the I210 uplink, so the radio SoC cannot receive them. Their function is unknown.
- VLAN 2: [avb_audio_transport.md](avb_audio_transport.md). Physical bus map:
  [Physical Automotive-Ethernet bus map](#physical-automotive-ethernet-bus-map); connector detail `../hardware/connectors.md`.

## 3. VLAN address maps

The firmware labels are the comment lines in `Y181B:system/bin/init_ethernet.sh` (static routes on vlan5 and vlan4).

### 3.1 VLAN 5 - Vehicle LAN (192.168.1.x/24)

| Address | Firmware label (`init_ethernet.sh` line) | `T1-IV` |
|---|---|---|
| 192.168.1.100 | CSM_ETH (:23) | ARP/IP from `02:04:00:00:01:00` |
| 192.168.1.101 | ADB (:28) | not seen |
| 192.168.1.102 | TCP_ETH (:33) | ARP from `02:04:00:00:02:00` |
| 192.168.1.103 | AMP_ETH (:38) | not seen |
| 192.168.1.104 | RSI_ETH1a (:43) | not seen |
| 192.168.1.105 | RSI_ETH1b (:48) | not seen |
| 192.168.1.106 | IPC (:53) | ARP/SYN from `02:04:00:00:04:00` |
| 192.168.1.107 | CGM Host Processor (:58) | not seen |
| 192.168.1.108 | RadioLow_ETH (:63) | not seen |
| 192.168.1.109 | HUD_ETH (:68) | not seen |
| 192.168.1.110 | PDR_ETH (:73) | not seen |
| 192.168.1.112 | CGM_ETH (:78) | from `02:05:00:00:02:00` |

- FSA DeviceInformation instance map: [fsa_protocol.md](fsa_protocol.md).
- Firewall: `Y181B:system/etc/iptables.rules:3` `:INPUT DROP`; VLAN 5 sources `.102`, `.104`, `.106`, `.109`, `.112`
  to `192.168.1.100` (`iptables.rules:12-30`). Detail: [security.md](security.md).

### 3.2 VLAN 4 - VCS / EOCM network (172.16.4.x/24)

| Address | Firmware label (`init_ethernet.sh` line) | `T1-IV` |
|---|---|---|
| 172.16.4.100 | CSM_ETH (:23) | ARP from `02:04:00:00:01:00` |
| 172.16.4.1 | TCP_ETH (:33) | ARP from `02:04:00:00:02:00` (same MAC as `192.168.1.102`) |
| 172.16.4.14 | HDLM (:94-97): static route + permanent neighbor `lladdr 02:02:00:00:04:00` | not seen |
| 172.16.4.107 | CGM Host Processor (:58-61) | live at `02:05:00:00:02:00` (same MAC as `192.168.1.112`); SYN to `.100:49156` x180, `.1:49152` x171, `.109:49157` x8,800, `.104:49159` x8,800; data to `.112:49153` 228,955 segments |
| 172.16.4.112 | CGM_ETH (:78-81) | live at `10:66:50:0c:ed:d3`; UDP to `239.192.0.2:49280` (29,624), to `.100:49281` (163) |
| 172.16.4.12 | EOCM_HCP_SECONDARY (:91) | not seen |
| 172.16.4.13 | EOCM_HCB (:83) | not seen |
| 172.16.4.15 | EOCM_HCP_HOST (:87) | not seen |
| 172.16.4.104 | RSI_ETH1a (:43-46) | SYN target of `.107`, no reply on tap |
| 172.16.4.109 | HUD_ETH (:68-71) | SYN target of `.107`, no reply on tap |
| 172.16.4.110 | PDR_ETH (:73-76) | not seen |

- `iptables.rules:35-36`: ACCEPT `172.16.4.112` and `172.16.4.107` to `172.16.4.100:49156`.
- Diagnostics over T1 (SecurityAccess, ECUReset, DID sweep, calibration clear):
  [diagnosticsd_security_access.md](../diagnostics/diagnosticsd_security_access.md),
  [diagnosticsd_protocol.md](../diagnostics/diagnosticsd_protocol.md),
  [diagnosticsd_dids_and_dtc.md](../diagnostics/diagnosticsd_dids_and_dtc.md),
  [diagnosticsd_routines_and_recovery.md](../diagnostics/diagnosticsd_routines_and_recovery.md).
- VCU/CIP inter-VM topology: [`../projection/cluster_navigation.md`](../projection/cluster_navigation.md).

## 4. Listening ports and network ADB

### 4.1 Radio listeners

Sources: `Y175-ENUM/open_ports.txt`, `Y181-JUN/open_ports.txt`, `Y181-0909/netstat_tulpn.txt`, `ss_listen.txt`. The `uid` column is the configured Android user of each service (from its init `.rc` / known AOSP uid: `audioserver`=1041, `system`=1000, `root`=0, `dnsmasq`=1052). It is not a netstat socket-to-pid mapping (the captures show PID `-`).

| Bind address | Port | Proto | uid | Service | Evidence |
|---|---|---|---|---|---|
| `0.0.0.0` | 6363 | TCP | 1041 (audioserver) | `vendor.gmvt` (`/vendor/bin/gmvt /vendor/etc/gmvt.cfg`) | `Y175-ENUM/open_ports.txt:6`; `Y181-JUN/open_ports.txt:7`; `Y181B:vendor/etc/gmvt.cfg:5` `Port = 6363;`; `Y181B:vendor/etc/init/gmvt.rc` user `audioserver`; `vendor/bin/gmvt_client` contains 6363 |
| `0.0.0.0`, `:::7000` | 7000 | TCP | - | AirPlay (mDNS SRV `Android.local:7000`, TXT `srcvers=320.17.8`) | `Y181-0909/netstat_tulpn.txt`; `T1-IV` mDNS (section 5) |
| `0.0.0.0` | 49156 | TCP | 0 (root) | diagnosticsd UDS-over-TCP | `Y175-ENUM/open_ports.txt:7`; `Y181-JUN/open_ports.txt:3`; `iptables.rules:35-36`; [ethernet_uds_diagnosticsd.md](../diagnostics/ethernet_uds_diagnosticsd.md) |
| `::ffff:192.168.1.100` | 9002 | TCP | 1000 | FSA RemoteModuleHMI (serviceId 1007) | `Y175-ENUM/open_ports.txt:15-17`; `Y181-JUN/open_ports.txt:12,13,17`; `T1-IV` SYN `.106`->`.100:9002` |
| `::ffff:192.168.1.100` | 9010 | TCP | 1000 | FSA DeviceInformation (serviceId 1001) | same |
| `::ffff:192.168.1.100` | 9016 | TCP | 1000 | FSA NetworkAccessManager (serviceId 1026) | same; `T1-IV` SYN `.112`->`.100:9016` |
| `127.0.0.1`, `192.168.5.1` | 53 | TCP/UDP | 1052 (dnsmasq) | DNS | `Y175-ENUM/open_ports.txt:3-4` |

- Additional loopback listeners are `127.0.0.1:9112` and `::ffff:127.0.0.1:9001-9004` (`Y181-0909/netstat_tulpn.txt`,
  `ss_listen.txt`, 2026-09-09). That capture has no socket-to-pid mapping.
- In `T1-IV`, ports 6363, 7000, and 9040 are not present on the tap.
- FSA wire protocol and service catalog: [fsa_protocol.md](fsa_protocol.md).

### 4.2 FSA client-side targets (IHU as client, VLAN 5)

`T1-IV`:

| Flow | Count |
|---|---|
| radio ARP who-has `.102`, `.106`, `.112` | present (PCP 1) |
| `192.168.1.112` -> `192.168.1.102:9012` SYN | 280 |
| `192.168.1.112` -> `192.168.1.100:9016` SYN | 231 (1 RST) |
| `192.168.1.112` sport 9010 / 9018 -> `192.168.1.100` | 4 / 4 |
| `192.168.1.106` -> `192.168.1.100:9002` SYN | 54 |

### 4.3 Network ADB

- `Y181B:system/etc/iptables.rules:17`: `-A INPUT -i vlan5 -p tcp -s 192.168.1.104 -d 192.168.1.100 --dport 9040 -j ACCEPT`.
  No rule for 5555.
- The bench ADB port in code is `pibench/core/coordinators/adb.py:28` `ADB_TCP_PORT = 9040`. The source-bound loopback relay
  from the Pi is at `adb.py:211`.
- Firewall and SoftAP: [security.md](security.md).

## 5. CarPlay mDNS fingerprint

In `T1-IV` (files 1, 2, 3, 6), `192.168.1.100` (untagged) and `172.16.4.100` (vlan4) answer `CarPlay._airplay._tcp.local`.
The SRV port is 7000 and the target is `Android.local`. The A records are `192.168.1.100` / `172.16.4.100`. The AAAA record is `fe80::4:ff:fe00:100`. A PTR query
`_carplay-ctrl._tcp.local` is also present.

| TXT key | Value |
|---|---|
| `deviceid` | `<AIRPLAY_DEVICE_MAC>` |
| `features` | `0x4040280,0x61` |
| `flags` | `0x4` |
| `model` | `myChevrolet` |
| `pi` | `<AIRPLAY_PERSISTENT_UUID>` |
| `srcvers` | `320.17.8` |

`model=myChevrolet` equals `net.hostname` (section 1). The `deviceid` is a dedicated AirPlay identifier
with a different OUI. It does not come from a vehicle interface MAC. Thus it is not equal to the `wlan0` MAC or to
the Ethernet MACs (`T1-IV` files 1, 2). The `pi` persistent identifier does not change between announcements
(`T1-IV` files 1, 2). For the boot-time capture context, see
[Ethernet boot timing](../runtime/boot_timing.md#y175-ethernet-capture-boot-timing-2026-11-13).

## 6. WiFi and Bluetooth

| Interface | State (`Y175-ENUM/network_interfaces.txt`) |
|---|---|
| wlan0 | `NO-CARRIER`, `DORMANT` |
| wlan1 | UP, br0 member |
| wlan2 | UP, br0 member |

- Chip: `Y181-0909/dumpsys_wifi.txt:710` `Chip: 4359 Rev 5 Pkg 2`; `:711` Dongle Host Driver 1.363.74, FW wl0 9.40.117.30. The
  module is `Y181B:vendor/lib/modules/bcmdhd.ko`.
- `persist.sys.wifi.only2g=1` (section 1).
- ELK native-Linux WiFi results: [elk_recovery.md](elk_recovery.md). SoftAP exposure: [security.md](security.md).

## 7. Bench connectivity and automatic time

No ping, dumpsys, or DHCP session log is retained. The results are listed under [Unverified](#unverified).
gPTP: [avb_audio_transport.md](avb_audio_transport.md).

## 8. Related runtime discriminators

- `sys.dabridge.dev.portnum` / `sys.dabridge.host.portnum`: Y175 `1-12.3` / `1-12.0` (`Y175-ENUM/all_properties.txt:466-467`);
  Y181 `1-6.3` / `1-6.0` (`Y181-JUN/all_properties.txt:478-479`; same value in all four retained Y181 sets).
- Ethernet manager (`ethctrlmgr` vs `ethmvlctrlmgr`): section 2.1.

## USB Identifiers and Gadget

`Y181-0909/dumpsys_usb.txt`:

| VID:PID | Decimal | Product string | Lines |
|---|---|---|---|
| `0x2996:0x0132` | 10646:306 | `GM V10 E2 PD` | 26-32 |
| `0x2996:0x0105` | 10646:261 | `H2H Bridge` | 61-67 |
| `0x2996:0x0120` | 10646:288 | `Vendor` | 242-248 |
| `0x1314:0x2D00` | 4884:11520 | `Magic Communication Tec.` / `Auto Box` | 457-463 |
| `0x1314:0x1521` | product_id 5409 | - | 715 |

### USB Gadget

| Item | Value | Evidence |
|---|---|---|
| UDC | `sys.usb.controller=dabr_udc.0` | `Y175-ENUM/all_properties.txt:480-482` |
| Kernel | `CONFIG_USB_GADGET=y` | `kernel_config.txt:4522` |
| FunctionFS mounts | `iAPClient /dev/ffs`, `adb /dev/usb-ffs/adb`, `mtp /dev/usb-ffs/mtp`, `ptp /dev/usb-ffs/ptp` | `Y175-ENUM/mounts.txt:60-63` |

ADB-over-H2H path: [`../research/security/SHELL_ACCESS_ESCALATION_Jun2026.md`](../research/security/SHELL_ACCESS_ESCALATION_Jun2026.md);
USB hardware: [hardware_specs.md](../hardware/specs.md).

## UART Devices

| Device | Owner / mode | SELinux label | Evidence |
|---|---|---|---|
| /dev/ttyACM1 | root, `crw-rw-rw-` | `sxm_device` | `Y175-ENUM/uart_devices.txt:1-5`; `Y181B:product/etc/selinux/product_file_contexts:20` |
| /dev/ttyS0 | bluetooth:bluetooth | `bluetooth_serial_device` | `uart_devices.txt`; `Y181B:vendor/etc/selinux/vendor_file_contexts:141,303,304` |
| /dev/ttyS1 | root:root | `ipc_serial_device` (VIP IPC) | same |
| /dev/ttyS2 | root:root | `serial_device`; guest console (`console=ttyS2`) | same; `console=ttyS2` at byte 13605032 of `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emmc_dump/Y175_bench/EMMC/Y175B_partitions/ghs_isys_a.img` |
| /dev/ttyS3 | root:root | `display_panel_device` | same; function not traced |

IPC link: [vip_ipc_ghs.md](vip_ipc_ghs.md).

## Physical Automotive-Ethernet bus map

`ALLDATA BBM` PDF p.170/171 (Ethernet Bus Description): the bus is point-to-point single twisted pair, 100/1000 Mbit, with no terminating
resistors. The switch hosts the A11 Radio and the K56 Serial Data Gateway Module. The other nodes are leaves. For the shipped switch speeds, see
[section 2.3](#23-shipped-switch-speeds-c).

Vehicle: 2024 Silverado 2500 4WD, radio RPO IOK (`GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/`).
`A11 Radio X11 (IOK)` end view (`.../Diagrams/Connector Views/Component Connector End Views/A11 Radio X11 (IOK)/README.md`)
populates only pins 3/4, 8/9, and 11/12 (buses 2, 6, 4).

**Radio (A11) Ethernet buses** (connector X11, `12-Way F 050 CTS Series (BK)`, service connector 13529935, OEM 35068239):

| Bus | Circuits | Endpoints | X11 pins (IOK) |
|---|---|---|---|
| Ethernet 2 | 4757 / 4758 | A11 Radio <-> K56 Serial Data Gateway | 4 / 3 |
| Ethernet 4 | 7210 / 7211 | A11 Radio <-> K73 Communication Interface Module (IOR radio variant: K56 <-> K73) | 11 / 12 |
| Ethernet 5 | 7212 / 7213 | A11 Radio <-> P22F Video Display - Right Front Seat Back | not populated |
| Ethernet 6 | 7214 / 7215 | A11 Radio <-> T3 Audio Amplifier (T3 X3 pins 1/2) | 9 / 8 |
| Ethernet 14 | 7230 / 7231 | A11 Radio <-> P29 Head-Up Display | not populated |

**Other Ethernet buses (via K56):** Eth 3 (7208/7209) K56 <-> K179 Auto-Driving Mapping Module; Eth 7 (7216/7217)
K56 <-> P16 IPC Cluster / K190 Off-Board Charger; Eth 11 (7224/7225) K124 Image Processing <-> K179; Eth 15 (7232/7233)
K56 <-> K161 Perf Data Recorder <-> P22F passenger seat back display.

- Amplifier CAN: AUTOSAR CAN 5 (4985/4984), radio X6 pins 9/10 <-> T3 X3 pins 11/12 (`ALLDATA BBM` A11 Radio X6 (IOK),
  T3 X3). Radio Ethernet is on X11, not X6. Detail: [`../hardware/connectors.md`](../hardware/connectors.md).
- X11 pins 1/2: the A11 X11 (IOK) view shows these pins as not occupied (`ALLDATA BBM` PDF p.250). The K56 X3 view
  shows two Ethernet bus 2 pairs on an IOK vehicle: pins 9/10 and pins 7/8 (`ALLDATA BBM` PDF p.512). The manual
  does not show the radio end of the second pair. The `T1-IV` tap on X11 pins 1/2 carries the VLAN 2 membership of
  switch port bit 0 (`csm_rsi` + clock reference; section 2.2). It also carries VLAN 4/5 and untagged traffic. The switch
  leaf port is thus active. Hypothesis: X11 pins 1/2 are the second bus 2 pair from K56 X3 pins 7/8 (see
  [Unverified](#unverified)).

### Ethernet 1 - service diagnostics / programming (X84 DLC <-> K56)

`ALLDATA BBM` PDF p.170/171: Ethernet 1 = 1R (4972/4973) + 1T (4974/4975), X84 Data Link Connector <-> K56; Ethernet
enable circuit 7207.

X84 (16-cavity) pinout: T1 CAN 7 [+], T2 PP-CAN 1 [+], T3 Eth 1R [+], T4 scan-tool ground, T5 signal ground, T6 CAN 6
[+], T7 PP-CAN 2 [+], T8 Eth 1 enable, T9 CAN 7 [-], T10 PP-CAN 1 [-], T11 Eth 1R [-], T12 Eth 1T [+], T13 Eth 1T [-],
T14 CAN 6 [-], T15 PP-CAN 2 [-], T16 scan-tool B+ (`ALLDATA BBM` PDF p.171, X84 Data Link Connector).

- X11 mating plug datasheet (Delphi/Aptiv drawing 33283033):
  [`../hardware/datasheets/Delphi_33283033_TAXI_12way_F_CTS050_A11-X11_mate.pdf`](../hardware/datasheets/Delphi_33283033_TAXI_12way_F_CTS050_A11-X11_mate.pdf).

## GM Cloud Endpoints and Service Architecture

For the cloud endpoint list, see [Unverified](#unverified). For the update libraries (`libpal_swupdate_ecu.so`,
`libpal_swupdate_hostos.so`, `vendor.gm.swupdate@1.0.so`), see [ota_update_stack.md](ota_update_stack.md). For power mode and
IPC, see [vip_ipc_ghs.md](vip_ipc_ghs.md). For calibration / diagnostic authentication, see
[GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md](../research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md).

## CAN Bus

The audio amplifier Ethernet endpoint is `192.168.1.103` `AMP_ETH` (`init_ethernet.sh:38-39`; not observed in `T1-IV`).
For the CAN mechanism and signal dictionary, see [can_network.md](can_network.md).

The K9 Body Control Module is the Power Mode Master. The K56 Serial Data Gateway Module is the backup master.
The power modes are Off, Accessory, Run, Propulsion and Start (`ALLDATA BBM` PDF p.1012, Power Mode Description
and Operation). The VIP reads the power mode from CAN ([can_network.md](can_network.md), `284`).

## Pointers (content owned elsewhere)

| Topic | Owner |
|-------|-------|
| gPTP, VLAN 2 AVB audio, AAF layout, usage-to-bus mapping | [avb_audio_transport.md](avb_audio_transport.md) |
| ELK RAM-Linux T1 and WiFi tests, probe kernels | [elk_recovery.md](elk_recovery.md) |
| UDS/MDI2 over T1 | `../diagnostics/diagnosticsd_security_access.md`, `diagnosticsd_protocol.md`, `diagnosticsd_dids_and_dtc.md`, `diagnosticsd_routines_and_recovery.md` |
| IPC channels / HDLC link | [vip_ipc_ghs.md](vip_ipc_ghs.md) |
| USB identifiers and gadget, UART table | held here; other USB hardware detail [hardware_specs.md](../hardware/specs.md) |
| FSA wire format, service catalog | [fsa_protocol.md](fsa_protocol.md) |
| Host firewall, SoftAP exposure | [security.md](security.md) |
| Physical Ethernet bus map, X84/X11 | held here ([Physical Automotive-Ethernet bus map](#physical-automotive-ethernet-bus-map)); summary in [vehicle_network.md](vehicle_network.md) |
| Update libraries | [ota_update_stack.md](ota_update_stack.md) |

## Open conflicts

1. **Y175 switch package vs running manager.** `ETHSW` (Marvell) is in the Y175 package, but the Y175 runtime runs
   `ethctrlmgr`. The `persist.vendor.harman.hardwareid` property selects the manager (section 2.1). The hardwareid
   value of the Y175 bench unit is not captured.
2. **Port-numbering domains.** The gigabit uplink agrees in the three domains (`ETHSW` `intf` 5 =
   `ethmvlctrl_globalB.cfg` `port7` = stream-mask bit 5 = the I210 uplink; section 2.2). A full map from the other
   leaf indices (`intf` 0-4/6/8/100/101 and `port1-4`) to physical connectors does not exist.

## Unverified

- eth0 on Y175 (2026-10-05): IPv6 link-local only `fe80::6865:676d:2f1:e689/64`, no IPv4 — needs: retained `net_ifaces.txt`.
- wlan0 absent on Y175 (2026-10-05) — needs: retained 2026-10-05 capture; `Y175-ENUM` (2026-01-17) shows wlan0 present.
- Y175 routes `172.16.4.0/24 dev vlan4`, `192.168.1.0/24 dev vlan5`, `192.168.5.0/24 dev br0`, no default route — needs: route table pointer.
- SSID `myChevrolet 32D4` (per-unit); bench SoftAP `benchd89` — needs: `dumpsys wifi` capture.
- Interface roles wlan0 = STA, wlan1 = AP, wlan2 = P2P — needs: hostapd/wpa_supplicant configuration pointer.
- ELK native-Linux: I210 binds mainline `igb`, eth0/VLAN5 carrier up, root SSH — needs: ELK log pointer.
- Live Y181 `persist.vendor.harman.hardwareid=MY23DV1` (29 of 30 gmlogger snapshots), `persist.vendor.veh.variant=GB`, `persist.vendor.hw.variant=0xB1020260` — needs: retained gmlogger props snapshots.
- Y175 `ethctrlmgr` PID 918 — needs: retained `ps` capture.
- `UpdateService-ModuleVersionUtil module=52` in Y181 `main.log` — needs: log file + line.
- SPI NOR IS25LP016D (16 Mbit, SOIC8, week 43/2022) holds the switch firmware on the MY22/DV teardown unit — needs: teardown photo / NOR dump pointer.
- Marvell 88Q5050: 8 ports, 4 fixed 100BASE-T1 PHYs, configurable set (1x 100BASE-T1, 1x 100BASE-TX, 2x MII/RMII/RGMII, 1x GMII, 1x SGMII), no 1000BASE-T1 PHY, AEC-Q100, Cortex-M7 250 MHz, 128-pin LQFP 14x20 mm — needs: Marvell datasheet (document, page).
- `intf 5` (1000) is the SGMII/GMII uplink to the I210 — needs: Marvell register map or board schematic.
- `172.16.4.14` = ACP (Application Control Processor); FSA catalog `Device.ACP` = `172.16.4.14` (`VehicleDataHubACPFunctions` 9001), see [`fsa_protocol.md`](fsa_protocol.md); firmware label HDLM.
- `172.16.4.112` TTL 64, Bosch JuP1 Linux — needs: capture frame pointer.
- `172.16.4.1` (2026-07-01, cellular antenna connected) accepts TCP 9010 (DeviceInformation) and 9012 (RemoteReflash); other ports silently dropped; accept-then-close single-client behaviour — needs: retained scan log.
- Code-referenced VCU-variant subnets `192.168.118.1` = VCU_AGVM, `192.168.118.2` = IPC, `172.16.5.x` — needs: code file:line.
- Port 7000 uid 1001000 (`u10_system`); `GET /` returns `404`, `Server: AirTunes/320.17.8`; Cinemo `libNmeCarPlay` r14 — needs: retained socket table with uid and HTTP response capture.
- 49156 owner process `gm_diagnosticsd` PID 590 (Y175) — needs: socket-to-pid capture.
- Listeners 7011, 36103, 41365 and ownership of 9112/9001-9004 by `zeno.gmccpa` (uid 1010120 / 1010123) — needs: socket-to-pid capture.
- Y175 (2026-10-05) uid 1000 SYN_SENT to `192.168.1.112:9010/9018`; loopback pair `192.168.1.100:9016 <-> 192.168.1.100:58814` — needs: retained `net_sockets.txt`.
- IHU client targets `192.168.1.102:9005/9012/9018` — needs: socket capture.
- Radio ADB listener 9040 reachable over T1; macOS bench relay on 19040 — needs: retained bench log.
- USB ADB and T1 ADB on 9040 operational following the MDI2 recovery — needs: retained bench log.
- Post-factory-reset capture `radio-en12-20261114.pcapng`: CarPlay-control queries, no mDNS responses, DHCP Discover, `_adb*` queries from another source — needs: retained pcapng.
- WiFi PCI ID `14e4:43ef` (BCM4359, ELK) — needs: raw device log.
- WiFi 802.11a/b/g/n/ac 2.4 + 5 GHz — needs: driver/dumpsys pointer.
- Tech-specs snapshot (Y177): `current_ssid`, RSSI -39 dBm, WiFi/BT MACs — needs: tech_specs file + line.
- Bluetooth 5.0; profiles HFP, A2DP, AVRCP, PBAP, MAP, HID; name `myChevrolet`; one paired iPhone — needs: `dumpsys bluetooth_manager` pointer.
- Wireless CarPlay on wlan1 over IPv6 link-local; br0 SoftAP surface DNS 53 + 7000 — needs: capture pointer.
- Bench 2026-11-15: VLAN-5 ICMP RTT 0.47-0.54 ms; `EthernetTracker` tracks `eth0` (`INTERNET`, `NOT_RESTRICTED`, `TRUSTED`), `networkAgent` null, `Active default network: none`; Ethernet API `UNASSIGNED`; no DHCP packets in 35 s; `setConfiguration()` requires `NETWORK_STACK`/`MAINLINE_NETWORK_STACK` — needs: retained session log.
- Automatic time: `time_detector` enabled, priorities `[telephony,network,gnss]`, empty suggestions; no NTP sample; `config_ntpServer` = `time.android.com`; global `ntp_server` unset; clock ~871 days behind — needs: retained dumpsys + framework-res pointer.
- Live Y175 2026-10-05 `sys.dabridge.dev.portnum=1-6.3` / `host.portnum=1-6.0` (props.txt:482-483) — needs: retained capture; `Y175-ENUM` shows `1-12.3` / `1-12.0`.
- Y175 2026-10-05: `sys.usb.configfs=1`, `sys.usb.config=adb`, `persist.sys.usb.config=adb` — needs: retained props.
- `0x2996:0x0120` is the iAP2 USB role; `0x2996:0x0100`-`0x0105` match table — needs: driver match-table pointer.
- `dabridge` kernel driver bridges a host-side port to a device-side port via `/sys/bus/usb/drivers/dabridge/bridgeport`; `RDMSADBHandler` writes `1-6.3` on `ADB_Enable`; PD hub `0x0132` blocks `ADB_Disable` — needs: driver/service disassembly pointer.
- VID `0x2996` = Aptiv / Delphi Technologies — needs: USB-IF vendor list citation.
- No UV6/HUD and no rear-seat video RPO on the test vehicle — needs: RPO list (VIN-specific; not in repo).
- GM cloud endpoints: `vtmpub.oboservices.mobi:443` (OTA/OMA-DM), `vehicle.api.gm.com:443` (registration), `:20445` (security logging), `:20647` (auth/personalization) — needs: firmware string/config pointer.
- IPC: 20 channels on `/dev/ttyS1`, HDLC v16, 1 Mbps — needs: pointer (owned by vip_ipc_ghs.md).
- X11 pins 1/2 are the second Ethernet bus 2 pair from K56 X3 pins 7/8 — needs: a continuity test.
- CAN: 24 ECUs (inventory owned by CAN docs); CSM address `0x80`; VIP RH850/F1K is CAN gateway — needs: pointer (owned by CAN docs).
