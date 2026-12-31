# Runtime Interfaces

Scope: the internal runtime interfaces of the module, as enumerated from the live device. These are the
listening network ports, internal network segments, UART interfaces, and I2C buses.
Related: [`identity_bom.md`](identity_bom.md), [`vip_mcu.md`](vip_mcu.md),
[`../../diagnostics/ethernet_uds_diagnosticsd.md`](../../diagnostics/ethernet_uds_diagnosticsd.md),
[`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md), [`../teardown.md`](../teardown.md) (index).

Confidence tags: **[C]** confirmed (schematic, label or legible marking) · **[I]** inferred ·
**[FW]** firmware or driver evidence · **[?]** open.

## 1. Listening Ports

The file `evidence/enumeration/Y175/raw/open_ports.txt` (netstat, PID column `-`) gives the ports,
addresses and LISTEN state. The notes in each row give the service identities.

| Port | Address | Service |
|------|---------|---------------|
| 53 | 127.0.0.1, 192.168.5.1, ::1, fe80:: | DNS (br0 WiFi-AP side) |
| 7000 | 0.0.0.0, [::] | phone-projection (AirPlay/CarPlay), on br0 — LISTEN |
| 6363 | 0.0.0.0 | AVB audio daemon `avb_streamhandler_app` (audioserver) — `evidence/enumeration/Y175/enumeration_report.txt:7636` |
| 49156 | 0.0.0.0 | **diagnosticsd** — GM Ethernet UDS-over-TCP bridge, root (see [`../../diagnostics/ethernet_uds_diagnosticsd.md`](../../diagnostics/ethernet_uds_diagnosticsd.md)) |
| 9016 | ::ffff:192.168.1.1 | VM↔host IPC (service name — see Unverified) |
| 9002 | ::ffff:192.168.1.1 | VM↔host IPC (service name — see Unverified) |

Ports 9002/9010/9016 are in the LISTEN state on `::ffff:192.168.1.1` (`evidence/enumeration/Y175/raw/open_ports.txt`).
The same capture shows the guest IP `192.168.1.100` (vlan5) only as a client/foreign address
(ESTABLISHED/SYN_SENT), not as a LISTEN bind.

## 2. Internal Networks

| Network | Role | Evidence |
|---------|------|----------|
| 192.168.1.100 | Guest (Android) IP on `vlan5@eth0`; LISTEN 9002/9010/9016 | `evidence/enumeration/Y175/raw/network_interfaces.txt` (vlan5 `inet 192.168.1.100/24`) |
| 192.168.5.1/24 | WiFi AP/hotspot (br0) | `evidence/enumeration/Y175/raw/open_ports.txt` (53 LISTEN on 192.168.5.1) |

The eth0 driver is `igb_avb` (custom AVB): `evidence/enumeration/Y181/apr2026/raw/kernel_modules.txt`;
`hardware/specs.md:41`.

## 3. UART Interfaces

| Device | Permissions | Notes |
|--------|------------|-------|
| /dev/ttyACM1 | crw-rw-rw- (world) | MCP2200 USB-UART — SXM-associated serial, not a generic debug console |
| /dev/ttyS0 | crw-rw---- bluetooth | Bluetooth HCI |
| /dev/ttyS1 | crw------- root | [C] VIP IPC (HDLC) — live-confirmed as `ipc_serial_device` in [`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md) |
| /dev/ttyS2 | crw------- root | [C] Console (`serial_device`) — live-confirmed in [`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md) |
| /dev/ttyS3 | crw------- root | [C] Display panel (`display_panel_device`) — live-confirmed in [`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md) |

## 4. I2C Buses

The device has 11 buses (i2c-0 through i2c-10). The owner and mode are identical in `evidence/enumeration/Y175/raw/i2c_devices.txt`
and `evidence/enumeration/Y181/raw/i2c_devices.txt`.

| Bus | Owner | Mode | Notes |
|-----|-------|------|-------|
| i2c-0 | root:root | `crw-rw-rw-` | world read/write |
| i2c-1 | root:root | `crw-rw-rw-` | world read/write |
| i2c-2 | system:system | `crw-rw-rw-` | world read/write |
| i2c-3 | audioserver:audioserver | `crw-rw-rw-` | world read/write; Dirana tuner bus (SELinux `dirana3_device`; `i2cTuner12="/dev/i2c-3/38"`) |
| i2c-4 | root:root | `crw-------` | root-only |
| i2c-5 | root:root | `crw-------` | root-only |
| i2c-6 | root:root | `crw-------` | root-only |
| i2c-7 | system:system | `crw-rw----` | group read/write (system) |
| i2c-8 | root:root | `crw-------` | root-only |
| i2c-9 | root:root | `crw-------` | root-only |
| i2c-10 | root:root | `crw-------` | root-only |

The modes come from `evidence/enumeration/Y175/raw/i2c_devices.txt`.

## 5. Sources

- `evidence/enumeration/Y175/raw/open_ports.txt`, `.../i2c_devices.txt`, `.../network_interfaces.txt`
  (and the Y181 equivalents) — ADB enumeration of the live device.
- `evidence/enumeration/Y175/enumeration_report.txt` — process list (port→process mapping).
- [`../teardown.md`](../teardown.md) (index entry for this doc; "### Network Architecture").
- [`../../diagnostics/ethernet_uds_diagnosticsd.md`](../../diagnostics/ethernet_uds_diagnosticsd.md) — port 49156 detail.
- [`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md) — UART device role confirmation.

## Unverified

- Service names for ports 9016/9002 ("NetworkAccessManager"/"RemoteModuleHMI") — needs: a
  process→port map (netstat PID column is `-`; names come from analysis docs, not the capture).
- /dev/ttyS1/ttyS2/ttyS3 roles — the SELinux device labels in
  [`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md) confirm them; that document names the raw evidence file.
