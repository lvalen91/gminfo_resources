# Current bench: Raspberry Pi host (Fedora, `pibench/` stack)

## Test history

The bench owner confirmed the tooling timeline on 2026-12-06.

| Period | Test tooling and evidence |
|---|---|
| In use by late September 2026, through 2026-11-14 | Local testing used Python scripts through the Bosch MDI2. See the [MDI2 Python client](../../tools/mdi2_client/README.md) and its [November 14 bench record](../../tools/mdi2_client/docs/PROTOCOL.md#verified-path-user-observed-2026-11-14). |
| From 2026-11-15 | All CAN bench testing used the CANable clone with `gs_usb`. See the [November 15–16 validation campaign](../../platform/can_bench_experiments.md#adapter-status-and-bench-validation-campaign--2026-11-1516). |

The GM DPS Windows application has its own [historical records](../../evidence/dps-logs/)
and [capability reference](../../research/eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt).
MDI2 identifies the adapter. For the current Pi setup, `pibench` identifies the
bench-control software and `gs_usb` identifies the CANable clone's driver.

## Host

Raspberry Pi 4, Fedora (user-observed). Bench control stack: [pibench/](../../pibench/README.md).
Units in [pibench/deploy/](../../pibench/deploy/):

| Unit | ExecStart | Bind / IPC | Evidence |
|---|---|---|---|
| `pibench-core.service` | `/opt/pibench/venv/bin/python -m pibench.core` | owns `can0`; unix socket `/run/pibench/core.sock` | `pibench/deploy/pibench-core.service:27,58` |
| `pibench-web.service` | `/opt/pibench/venv/bin/python -m pibench.web` | `127.0.0.1:8088` | `pibench/deploy/pibench-web.service:14,15,17` |
| `pibench-dashboard.service` | `/opt/pibench/venv/bin/python -m pibench.dashboard` | `0.0.0.0:8090` (code default `127.0.0.1`, `pibench/dashboard/__main__.py:16`) | `pibench/deploy/pibench-dashboard.service:19,20,24` |

This repo does not record the enabled or active state of each unit on the Pi.

## Adapters and wiring

| Function | Adapter | Connection | Evidence |
|---|---|---|---|
| CAN 5 | CANable clone (`gs_usb`, SocketCAN `can0`) | USB to the Pi; `can0` owned by `pibench.core` | user-observed; `pibench/deploy/pibench-core.service:3-4` |
| Automotive Ethernet (T1) | T1-to-RJ45 media converter | Pi onboard Ethernet `end0` (default `PIBENCH_T1_IFACE=end0`) | user-observed; `pibench/core/coordinators/t1.py:60` |
| VIP console (UART) | Pi GPIO UART, RX-only | VIP UART TX to GPIO-header pin 10 (GPIO15), mini-UART `/dev/ttyS1`, 115200 8N1; no built-in default device, set via `PIBENCH_UART_DEV`; port opened `O_RDONLY` | `pibench/core/coordinators/uart.py:3-13,30-31` |
| ADB | USB cable | Pi USB to radio | user-observed |
| Home-lab network | separate Ethernet adapter | Pi to owner's network (SSH/dashboard) | user-observed |

The table below shows the T1 traffic at this tap point. The source files are the in-vehicle T1 pcaps `t1_2026-12-04T{21-21-33,22-29-42,22-44-52,22-55-52}Z.pcap`,
`sps-tool/Driving/t1_2026-12-04T{23-09-04,23-15-36}Z.pcap` under `in-vehicle/`.

| Traffic | Tagging | Subnet |
|---|---|---|
| AVTP (AVB) | VLAN 2 | — |
| gPTP | untagged | — |
| Diagnostics | VLAN 4 | 172.16.4.0/24 |
| Radio ADB | VLAN 5 | 192.168.1.0/24 |

## Related

- [bench_setup.md](bench_setup.md) — adapter acceptance checks and CAN/UART settings.
- [pibench/README.md](../../pibench/README.md) — bench control stack.
- [module/vip_mcu.md](../module/vip_mcu.md) — radio-side VIP UART pin.
- [platform/can_network.md](../../platform/can_network.md), [platform/can_bench_experiments.md](../../platform/can_bench_experiments.md).
- [CANable calibration bench trials](../../research/eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md).

## Unverified

- The model numbers and part identities of the CANable, the T1 converter, and the home-lab adapter. This item needs: adapter `lsusb`/`ethtool -i` output or photographs.
- The physical wiring as listed above (beyond the T1 capture evidence and the UART probe in `uart.py:3`). This item needs: a continuity test or photographs.
- The interface name and addressing of the home-lab network adapter. This item needs: `ip addr` output from the Pi.
- The deployment status of `tools/bench/pi_dashboard/` on the Fedora host. This item needs: owner decision O1 Q5 and `systemctl list-units` output from the Pi.
