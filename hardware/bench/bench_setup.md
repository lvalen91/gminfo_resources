# Bench hardware setup: adapters, CAN/UART settings, harness emulator

See the [current Pi host configuration](current_bench.md) and the [test history](current_bench.md#test-history).

## Hardware and wiring

| Component | Identity | Connection / configuration | Evidence |
|---|---|---|---|
| Radio | A11 GM Info 3.7 | bench 12 V supply; USB ADB; automotive Ethernet | user-observed |
| Harness | OPU Wiring Tester + Emulator, GM 85633185, HMI 3.7–3.8 | X5 p1/p3 power/ground, X6 p9/p10 CAN 5, X7 FPD-Link display, X11 not populated | [interfaces/connectors.md §1.5](../interfaces/connectors.md#15-as-wired-datasets-vehicle-vs-bench) |
| CAN adapter | CANable clone (`gs_usb`), USB `1d50:606f` | CAN 5 (X6 p9/p10, SER DATA 5), classic CAN 500,000 bit/s | `tools/bench/can_bench_emulator.py:257`; `pibench/core/profile.py:35` |

CAN 5 bus mapping: [vehicle_network.md](../../platform/vehicle_network.md#plane-1--can-from-the-dps-scan).
Harness cavity assignments: [interfaces/connectors.md §1.5](../interfaces/connectors.md#15-as-wired-datasets-vehicle-vs-bench).

## CAN adapter settings

| Parameter | Value | Evidence |
|---|---|---|
| Adapter clock | 48 MHz | `pibench/core/profile.py:36` |
| Bit rate | 500,000 bit/s (48e6 / 6 / 16 tq) | `pibench/core/profile.py:35` |
| Segments | prop=1, phase1=12, phase2=2, SJW=1, BRP=6 | `pibench/core/profile.py:35` |
| Sample point | 87.5 % ((1+1+12)/16) | `pibench/core/profile.py:34` |
| Keepalive (current stack) | ID `0x53B`, data `00 00 00 00 00 00 00 08`, period 2.0 s | `pibench/core/profile.py:29-31` |

`tools/bench/can_bench_emulator.py` uses these gs_usb control requests (it claims USB interface 0, `:262`):

| Request | bRequest | Payload (little-endian) | Code |
|---|---|---|---|
| HOST_FORMAT | 0 | `0x0000beef` | `:271` |
| MODE START | 2 | mode=1, flags=timestamp flag | `:279` |
| MODE START (silent internal loopback drain) | 2 | mode=1, flags=timestamp flag \| 3 | `:208` |
| MODE RESET | 2 | `0, 0` | `:224` |

## UART settings

| Parameter | Value | Evidence |
|---|---|---|
| Line | 115200 8N1, RX-only | `pibench/core/coordinators/uart.py:3,31` |
| Radio-side pin | RH850 physical pin 52, P1_9/RLIN34TX (owner-reported) | [module/vip_mcu.md](../module/vip_mcu.md#2-uart-rlin3-pinout) |

## T1 Ethernet and ADB

| Item | Value | Evidence |
|---|---|---|
| Network ADB listener | TCP 9040 on `vlan5`, INPUT accept only source `192.168.1.104` → `192.168.1.100` | `/Volumes/Y181B_cleanroom/os/system/etc/iptables.rules:17` |
| USB ADB shell UID | 2000 | user-observed |

See [ethernet_networking.md](../../platform/ethernet_networking.md#4-listening-ports-and-network-adb).

## Harness replacement candidate

CAN ID dictionary and harness isolation evidence: [can_network.md](../../platform/can_network.md).

[can_bench_emulator.py](../../tools/bench/can_bench_emulator.py):

| Item | Value | Evidence |
|---|---|---|
| Actions | `inspect`, `replay`, `export-profile` | `tools/bench/can_bench_emulator.py:354` |
| Options | `--capture`, `--profile`, `--duration` (0 = until Ctrl-C), `--ack-timeout` (2 s), `--retry-delay` (1 s), `--status-interval` (5 s) | `tools/bench/can_bench_emulator.py:355-360` |
| Default profile path | `~/.local/share/gminfo-bench/harness-profile.json`, written mode 0600 | `tools/bench/can_bench_emulator.py:21,144-146` |
| Stale TX drain | silent internal loopback before replay | `tools/bench/can_bench_emulator.py:197-222,278` |
| Launcher | [run_can_bench.sh](../../tools/bench/run_can_bench.sh): runs `can_bench_emulator.py replay` with `~/.local/share/gminfo-bench/venv/bin/python` | `tools/bench/run_can_bench.sh:5,10` |
| Offline tests | 19 test functions (not executed here) | `tools/bench/test_can_bench_emulator.py` |

The repo tracks the harness profile `tools/bench/pi_dashboard/deploy/harness-profile.json`. It has 32 frames, 32 unique 11-bit IDs,
period 0.32027 s, `cycles_checked` 3806, and first frame `0x145`. `pibench/core/profile.py:40` pins `DOCUMENTED_PERIOD = 0.320270`.
The emulator source embeds no captured payloads.

```sh
./tools/bench/run_can_bench.sh
~/.local/share/gminfo-bench/venv/bin/python tools/bench/can_bench_emulator.py export-profile --capture /path/to/harness-only.jsonl
```

## Python environments

| Venv | Host | Packages / users | Evidence |
|---|---|---|---|
| `/opt/pibench/venv` | Pi deploy host (`PREFIX=/opt/pibench`) | python-can, can-isotp, pyusb, libusb-package (`bench_can/requirements.txt`) | `tools/bench/bench_can/requirements.txt:1`; `tools/bench/pi_dashboard/deploy/redeploy-debian.sh:22,87-90` |
| `~/.local/share/gminfo-bench/venv` | user home of the machine running the emulator; same directory holds `harness-profile.json` | `run_can_bench.sh`, `bench_can/boot_radio_elk.py`, `bench_can/bench_can_validation.py` | `tools/bench/run_can_bench.sh:5-7`; `tools/bench/can_bench_emulator.py:21`; `tools/bench/bench_can/boot_radio_elk.py:4`; `tools/bench/bench_can/bench_can_validation.py:16,18` |

## Unverified

- Realtek USB Gigabit Ethernet `0bda:8153` as T1 host adapter, link 100baseTX full-duplex — needs: retained `lsusb`/`ethtool` output.
- CP2102 USB-to-UART `10c4:ea60` as UART adapter — needs: retained `lsusb` output.
- CANable GND wired to radio X5 pin 3 (signal ground) — needs: continuity measurement or photograph.
- 60 ohm across CAN H/L with CANable termination switch at E — needs: retained measurement record.
- UART flow control disabled; DTR/RTS low before open — needs: adapter configuration record.
- UART sample 35 s, 138 bytes, 3 newlines, 100 % ASCII — needs: retained UART log.
- gs_usb feature mask `0xf3`; listen-only mode flags `0x11` — needs: device-config dump or listener code.
- CAN acceptance sample 60 s, 8,458 frames, 70 unique IDs, zero errors/overflows, 10 s bins 1409/1410 — needs: retained capture.
- `gs-usb` 0.3.1 `start()` fails with `USBError [Errno 13]` on macOS — needs: retained error log.
- T1 diagnostic exchanges `3E00 → 7E00`, `22F181 → 62F181…`, `22F0F1 → 62F0F10000` over source-bound client — needs: pcap of that session.
- The BUELEC 100/1000Base-T1-TX-L converter must be forced to 100M on Y175 Bus 2 — needs: capture or link log.
- Harness-only power cycle: 23.17 s quiet gap, then same 32 IDs, no startup command — needs: retained capture.
- Listen-only CANable (no ACK): harness repeats `0x458` ~3,800 frames/s; ACK restores ~100 frames/s loop — needs: retained capture.
- 40 IDs absent when radio CAN disconnected are radio-originated — needs: radio-only RX capture.
- `0x529` keepalive run sustained >12 h; b1 bit 7 On/Off selector; `4DA` b7 bit 0 DriverDoorOpen — needs: retained capture/log (see [can_bench_experiments.md](../../platform/can_bench_experiments.md#door-wake-and-explicit-shutdown-paths--2026-11-16)).
- Timeout shutdown ~694 s after TX stopped (LocalInfotainment → HmiInactive → Sleep, SoC power-level 0) — needs: retained UART/CAN log.
- The radio ran through the launcher with CANable GND on X5 pin 3 — needs: retained run log.
- Radio native kernel `7.3.5-probe-stable02` with USB ACM shell and T1/VLAN-5 SSH — needs: `uname -r` output / boot log (see [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](../../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#linux-735-stable02--verified-2026-11-17)).
