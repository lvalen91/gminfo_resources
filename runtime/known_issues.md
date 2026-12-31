# Known Issues

Platform: ICE, Intel Apollo Lake (gminfo3.7), AAOS 12 (API 32). EV (470, Qualcomm) not covered.

Some log corpora cited here (February 2026 3.7 GB logcat corpus, 27 files; 2026-11-10..12 Y181B gmlogger/`ghs.log` set) are not in the evidence roots. The statements that depend on them are under [Unverified](#unverified).

## SELinux mode (Y181B)

| Item | Value | Evidence |
|---|---|---|
| `getenforce` | `Enforcing` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/selinux_status.txt:1` |
| `ro.boot.selinux` | `permissive` | same capture, `all_properties.txt:390` |
| `/proc/cmdline` | `Permission denied` from shell | same capture, `cmdline.txt` |
| `/system/bin/init` | identical SHA-256 on Y181B and Y175: `a1e4e532c736e21fa437781c06c460cfee2824a31a2aefb1824214b71d9f485a` | `/Volumes/Y181B_cleanroom/os/system/bin/init`, `/Volumes/Y175_cleanroom/os/system/bin/init` |

Runtime mode is Enforcing while the boot property reads `permissive`.

## Audio: ECNR HAL

`vendor.gm.audio@1.0::IECNRControl/default` appears in `/Volumes/Y181B_cleanroom/os/vendor/etc/vintf/manifest.xml:275-276`. The label `gmhidl_hwservice` is in `vendor/etc/selinux/vendor_hwservice_contexts:3`. `vendor/lib64/libhmecnrlayer.so` is present. For the runtime registration state, see [Unverified](#unverified).

## Third-Party Media MediaSession Token Mismatch

The service can call `MediaBrowserServiceCompat.setSessionToken()` one time for each service instance. A second call throws `IllegalStateException: The session token has already been set` (AndroidX implementation). Google documentation ("Building a media browser client", https://developer.android.com/media/legacy/audio/mediabrowser) states that after session destruction "the session cannot become functional again within the lifetime of the MediaBrowserService".

## Kernel

`Linux version 4.19.305-240125T145315Z-gf1edde901aa7` (`gm_enum_20260909_225158/raw/kernel_version.txt:1`). CVE-2024-53104 and CVE-2024-36971 are Linux kernel CVEs. This document does not assess their applicability to this build.

## Unverified

- Y177 VIP security validator: ~906-byte function at 0xb67d4 (Y177), 0xb6708 (Y175), 0xb67d0 (Y181); gates ADB/seed authentication only — needs: VIP_APP image hashes and diff output (source: `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_OS_PARTITION_INVESTIGATION_AUG2026.md`).
- ECNR: `IECNRControl` lookup fails 8 times per boot at ~100 ms intervals (VAC → hwservicemanager → not registered → unable to set property → not installed); service missing from image — needs: boot logcat with the lines (none of the repo/GM_research logcats contain `IECNRControl`).
- SELinux denials: 7,811 across 25 files of the February corpus (per-file 111-662; single file logcat_20260219 = 462), mainly CBC, RVC, SXM; none USB/CarPlay — needs: February corpus.
- Y181B retained logs: 3596 `avc:` records all `permissive=0` (194 kernel + 1055 `main` auditd + 2347 `events`); kernel cmdline has `enforcing=0`/`selinux=permissive` and later `enforcing=1`/`selinux=enforcing` — needs: 2026-11-12 log set (shell `cat /proc/cmdline` is denied).
- init built with `ALLOW_PERMISSIVE_SELINUX=0` and therefore ignores `androidboot.selinux=permissive` on Y175/Y177/Y181 — needs: disassembly reference in `/system/bin/init` (hash identity is evidenced; the build flag is not).
- Volume-table XML load failure; volume handled by amp/DSP — needs: logcat line.
- Audio underruns: 1,710 `CARLINK_AUDIO [AUDIO_UNDERRUN]` across 16 files; 20 PulseAudio ALSA underruns across 8 files; factory 8 ALSA underruns / 4 Davey! vs debloated 0 — needs: February corpus.
- AVB streamhandler: 404 events across 19 files; TX worker oversleep worst 11.5 ms (limit 2 ms); ALSA engine oversleep worst 12.2 ms (limit 4 ms); correlation with PulseAudio underruns — needs: February corpus.
- Thermal HAL v2.0 zones TCPU/TGPU/TBATTERY/TSKN with boot/streaming ranges and 108 °C throttle / 109 °C shutdown; TBATTERY/TSKN fixed 25 °C — needs: `dumpsys thermalservice` capture (`enumeration_report.txt` thermal_zone listing is empty).
- iahwcomposer init: EDID 640 bytes, CRTC 35, connector 37; 3 configured displays, only display 0; explicit sync; gralloc format-conversion and wide-gamut init errors — needs: logcat lines.
- Templates Host `ForegroundServiceStartNotAllowedException` from `BootCompleteReceiver` (2 occurrences) — needs: February corpus.
- MediaSession token behaviour on GM AAOS: cluster stays bound to dead token via `GMCarMediaService` → `ClusterService` while in-dash player recovers via `MediaSessionManager`; recovery only by reinstall or reboot; applies to Info 3.x and VCU/CIP — needs: logs from a session-destruction test.
- carlink_native FATAL stack `CarlinkMediaBrowserService.updateSessionToken(CarlinkMediaBrowserService.kt:84)` ← `CarlinkManager.initialize(CarlinkManager.kt:420)` and its workaround — needs: February corpus and carlink_native source.
- VIP health telemetry `PLSS_PMPAL ... health:48 10 0 0 0 0` at 1 Hz — needs: logcat line.
- CPC200 adapter: unrecovered AirPlay packets on Siri→media transitions; clone MFi IC; Wi-Fi channel 161 — needs: adapter logs (external).
- Y181B (2026-11-12): 0 FATAL/panic/ANR; `/dev/watchdog` absent; `ShutdownReason` 0x23/0x37/0x00 counts; `platform dabr_udc.0: Unhandled Setup(-95): 80.06 v0f00 i0000 l5 DATA_IN` 813,398 lines (boot 26: 761,122; boot 27: 52,276); `Received sys.powerctl='reboot,shell' from pid: 23174 (/system/bin/reboot)` (boot 26, t=828.434) and pid 6759 (boot 27, t=76.048); rear camera `CableFault` 39 / cleared 20 / 83 sensor+IPU resets / 31 ignored; `camera_cable_fault_daemon` 12 / 5; OCBM `BOX_HEALTH` 0x59 ×4, 0x51 ×11, 0x50 ×4, 0x41 ×4, 0x40 ×6; `VHAL-STATS: Frame 0x16 not handled, count 232025` — needs: 2026-11-12 retained log set.
- Bench: Wi-Fi SoftAP (br0 192.168.5.1) stays off after `adb reboot` until a power cycle; ADB unavailable until Developer Options toggle / USB reconnect; clock reset; after toggle `adb_enabled=1`, `persist.sys.usb.config=adb` — needs: owner confirmation recorded with date, or captures.
- Native Linux 7.3.5 stable02: maXTouch input/IRQ not bound; auxiliary MMC card-detect errors; no soundcard/video integration; ~63 s Wi-Fi firmware start — needs: stable02 boot log.
- Y177 stock boots Enforcing; a permissive Y177 observation was of a modified/eng unit — needs: Y177 `getenforce` capture.
