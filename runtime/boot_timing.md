# Boot Timing

Platform: ICE, Intel Apollo Lake (gminfo3.7), AAOS 12 (API 32); VIP RH850 application firmware. EV (470, Qualcomm) not covered.

This document cites these timing datasets: the February 2026 logcat corpus, the 2026-11-10..12 Y181B gmlogger/`ghs.log` rotation set, and the 2026-11-13/14 Ethernet and UART captures. The evidence roots do not contain them. The search covered GM_research, in-vehicle, and repo `evidence/` for `ghs.log*`, `all_events*`, `bootup.log*`, `*inVehicle_Cal_Success*`, `radio-en12*`. Therefore, this document lists all timing figures under [Unverified](#unverified).

## Synchronized RH850 UART and Ethernet power-on measurement (2026-11-14)

No raw UART or packet capture exists for this observation. The values are under [Unverified](#unverified).

## Y175 Ethernet-capture boot timing (2026-11-13)

No capture file was located. The values are under [Unverified](#unverified).

## Mute-hold reset and adb reboot boundaries (2026-11-15)

### VIP firmware (static)

The image is VIP application `85759599`, `/Volumes/stuff/misc/research/GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y175/USB_Files/85759599`, SHA-256 `d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239`. Payload SHA-256 `c6b214a75b2139e344e796da46fb6a6ca23f2ca91a8a6b2ee9cf33fda389be55`; the payload begins at file offset 0x586. RH850 is little-endian with base 0x28000. The runtime address equals file offset + 0x27A7A.

| String | File offset | Runtime address |
|---|---|---|
| `Mute buttons pressed` | 0x4a1b | 0x2c495 |
| `SWC Reset Button Press detected` | 0x4aaf | 0x2c529 |

| Runtime function | Behaviour (disassembly) |
|---|---|
| 0x78236 | reads input signals 0xC72-0xC77; if predicate true and timer3 inactive, logs `Mute buttons pressed` and arms the timer; while active, samples do not reload it; false predicate clears active flag and remaining ticks |
| 0x76FBA | loads configured countdown, sets active flag |
| 0x78214 / 0x78220 | read active state / clear active state and remaining ticks |
| 0x7861E | decrements active countdowns; expiry clears active state and calls the timer callback |
| 0x785AA (index 3) | logs `SWC Reset Button Press detected`, calls 0xB1558(2) |

The analysis did not recover the initializer/calibration source of the countdown value and the tick period.

### Android `adb reboot` path (static)

| Binary (Y175 cleanroom) | SHA-256 |
|---|---|
| `/Volumes/Y175_cleanroom/os/apex/com.android.adbd/bin/adbd` | `6bfa2ba86ab2fe2a0ca0e2eb588139bc6402f687822b72b9c6d2efecda0de713` |
| `/Volumes/Y175_cleanroom/os/system/bin/reboot` | `d5f442bb26432f4c9abb1a5072131e81b8fde23ee25efe3ade9f02d422b8375c` |

adbd `daemon_service_to_fd` matches `reboot:` at VA 0xB5334. It builds `/system/bin/reboot` + suffix at 0xB54DC. It calls `StartSubprocess` at 0xB555A. `reboot` `main` (0x17D0) selects default reason `shell` (0x1895). It calls `property_set("sys.powerctl", ...)` at 0x18B7-0x18C3. The test did not measure the reset domains (Android, GHS, VIP) that restart after `sys.powerctl=reboot,shell`.

## Unverified

- Y181B pre-kernel phases: VIP boot 0-50 ms, CSE+ABL 50-200 ms, GHS init 200-500 ms (`cal_hypervisor_startup_timeout_ms=300`), AVB 500-1500 ms (`cal_soc_soh_timeout_msec=1500`); total power-on to screen ~25.5 s — needs: synchronized UART + AAOS boot log (estimates only).
- February 2026 5-boot sample (ms from kernel start): boot_progress_start 4273-4458, preload_start 5341-5675, preload_end 8609-8977, system_run 9206-9595, pms_start 10105-10594, pms_system_scan_start 11064-11718, pms_data_scan_start 12081-12618, pms_scan_end 12100-12652, pms_ready 12468-12993, ams_ready 15682-16531, enable_screen 22026-24149 — needs: logcat 20260212/20260218 files.
- Zygote preload 13,900 classes in ~2,900 ms, 64 resources in ~42 ms; zygote→system_server fork ~140 ms; 13 Davey! events during boot; service start order; 513 LMK kills; pressure settles after ~30 s; GM services stable after ~45 s — needs: February 2026 corpus.
- Y181B 29-boot sample (2026-11-10..12): boot_progress_start 4417-4700 (median ~4490), pms_ready 12147-13143 (n=28), ams_ready 15464-16799 (n=28), enable_screen 22088-25142 (26 steady-state boots; median 23510), first post-flash boot enable_screen 59795 ms; BOOT_COMPLETED latency min 19.7 s / median 20.5 s / max 56.8 s — needs: `events`/`bootup.log` rotation set.
- `lowmemorykiller` PSI `threshold_ms=100` for levels 1 and 2 starts before `system_server` — needs: boot logcat.
- `watchdogd: Failed to open /dev/watchdog: No such file or directory` every boot; `/dev/watchdog*` absent live; `carwatchdogd` running — needs: kernel log / `ls /dev` capture.
- `ghs.log` `Lifecycle: ShutdownReason` counts (0x00 ×22, 0x23 ×10, 0x37 ×24 lines) and their relation to the previous boot's ending. The meaning of 0x23 / 0x37 is unknown — needs: `ghs.log`.
- No `FATAL EXCEPTION`, kernel panic or `ANR in` in retained Y181B logs; 8 collector files 0 bytes; `tombstones/` empty — needs: retained log set.
- Dirana DSP firmware load: `Failed DSP Firmware Prepare` ×57 vs 28 `DSP Firmware loading successful` — needs: `ghs.log`.
- Homescreen removal: `ActivityManager: Force stopping com.gm.homescreen appid=1000 user=10: deletePackageX` at 13:04:07 and 13:04:48; `CarPackageManagerService: com.gm.homescreen not installed! User Id: 0`; `WindowManager: No home screen found for Intent`; caller unlogged — needs: 2026-11-12 `system`/`main` logs.
- Native Linux 7.3.5 stable02: BCM4359 firmware init at ~62.9 s after kernel start — needs: stable02 boot log.
- 2026-11-14 synchronized power-on: UART 115200 8N1; 258.823 s baseline; 709,383 frames (709,352 from radio source); 30,902 UART bytes / 537 lines; event offsets from first UART byte: VIP banner `2B.175.1.5` +0.006 s, `OnEntry_Startup`/`CSM_Startup` +0.387, `evPowerModeOn` +0.761, SoC power level 1 +0.966, level 2 +1.286, first IPv6 VLAN 4 frame +3.085, first PTP +3.645, first VLAN 2 AVTP 0x05 +3.901, AVTP 0x02 +3.906, levels 3/4 +5.665/+5.671, `CSM_On` +5.701, `ReportCalibrationState- 2` +5.872, VLAN 4 ARP +5.905, `SystemState=HmiInit` +8.326, DHCP `android-dhcp-12` +20.519, VLAN 5 ARP +20.578, `evHMIReady` +21.172, `SystemState=Propulsion (0x6)` +21.199, CarPlay-control discovery +28.191 — needs: UART and packet capture files (none written).
- Native INTEGRITY image contains `Chimes_InitialTask`, `.chime_requester` and 71 embedded PCM WAV chime assets — needs: offsets in the GHS image (see `research/boot-update-recovery/GHS_FILE_MAP_85098662.md`).
- Partial post-reset capture `radio-en12-20261114.pcapng`: 391.771 s total, first radio frame at 186.628 s, DHCP `android-dhcp-12` +44.211 s, CarPlay-control mDNS +55.183 s — needs: the pcapng file.
- Y175 2026-11-13 capture: first radio frame T+2.25 s, first VLAN 2/AVB frame T+3.08 s from computed guest-kernel start (`boot_epoch = now − /proc/uptime`); only the Android-guest MAC and two tap-adapter MACs seen — needs: capture file and uptime reading.
- `inVehicle_Cal_Success` UART: mute event at VIP 76.122 s (line 3619), `SWC Reset Button Press detected` at 86.121 s (line 3753, Δ 9.999 s); `evResetRequestCSM` → `SetShutdownAndResetCSM` → `IPC_ID_RequestShutdown` (3754-3756); power level 1, `SoC_ShutdownComplete`, unmount (3788-3798); power level 0, `SoC_UnmountComplete` (3818-3827); `CSM Reset`, uptime 95.757→0.120 s, `BRR_RESET_REASON_VIP_SOFTWARE` (3841-3853) — needs: the UART capture file.
- Live CAN validation 2026-11-16: signal C72 = CAN `526` (radix as written in the source record), DLC 8, byte 5 bit 7; held at ~100 ms produced `Mute buttons pressed` at VIP 89.527 s and `SWC Reset Button Press detected` at 99.525 s (Δ 9.998 s), SoC shutdown completion 100.385 s — needs: CAN and UART logs (see [platform/can_bench_experiments.md](../platform/can_bench_experiments.md#expanded-validation-campaign--2026-11-16)).
- Repeated 300 ms IOCID 41DB taps have no cumulative effect on this timer — needs: test log.
