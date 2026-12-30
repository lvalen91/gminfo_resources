# Debloated vs Factory Reset

Platform: ICE, Intel Apollo Lake (gminfo3.7), AAOS 12 (API 32). This document does not include the EV platform (470, Qualcomm).

Scope: This document compares one head unit in two conditions. The debloated condition has logs from 2026-02-11 16:14 to 2026-02-13 06:12, and `zeno.carlink` operates in it. The factory-reset condition has logs from 2026-02-13 18:13 to 2026-02-14 06:10.

The log corpus is in the disk image `GM_research/carplay/potato_SBC/ext_USB_backups/20260620.dmg`. All `logcat/`, `metrics/`, `cpc200/` and `service-logs/` paths below are relative to that image. The corpus has 8 logcat, 11 metrics and 5 cpc200 files for the debloated condition. It has 9 logcat and 5 metrics files for the factory-reset condition. The section [Log Corpus](#log-corpus) gives the file lists. The items that the corpus cannot show are in [Unverified](#unverified).

## Platform constants (verified against image / live captures)

| Item | Value | Evidence |
|---|---|---|
| Panel | CMN `DD134IA-01B`, 2400x960, 60.001434 Hz, density 200 | `evidence/enumeration/Y181/jun2026/raw/display_info.txt:26` |
| HWC interfaces | `android.hardware.graphics.composer@2.1/@2.2/@2.3::IComposer` | `evidence/enumeration/Y181/apr2026/raw/hal_list.txt:128-130` |
| `dalvik.vm.heapgrowthlimit` | 288m | `/Volumes/Y181B_cleanroom/os/vendor/build.prop:109` |
| `MemTotal` | 5,663,432 kB | `evidence/enumeration/Y181/enumeration_report.txt:6855` |
| HW H.264 decoder | `OMX.Intel.hw_vd.h264` registered | `GM_research/.../gmccpa_probe_20260909_225421/codecs.txt:463` |

## Study Parameters

### Study Parameters

| Parameter | Value | Evidence |
|---|---|---|
| Device | gminfo37 (<DEVSERIAL_REDACTED>) | `logcat/20260213/logcat_20260213_051715.log:1547` (`-Xfingerprint:gm/full_gminfo37_gb/gminfo37:12/W231E-Y181.3.2-SIHM22B-499.3/231:user/release-keys`); same string at `logcat/20260214/logcat_20260214_052950.log:2400` |
| GPU | `Mesa Intel(R) HD Graphics 505 (APL 3)` | `logcat/20260213/logcat_20260213_051715.log:1818`, `logcat/20260214/logcat_20260214_052950.log:3782` |
| RAM | `MemTotal: 5663432 kB` (5,530.7 MiB) | `metrics/20260213/metrics_20260213_051730.txt:44`, `metrics/20260214/metrics_20260214_053112.txt:44` |
| Display | `name=DD134IA-01B, manufacturerPnpId=CMN`, 2400 x 960, `fps=60.001434`, `density 200` | `logcat/20260213/logcat_20260213_051715.log:8065`, `logcat/20260213/logcat_20260213_181803.log:785` |
| Audio HAL | Harman HAL (`HarmanHal.Routing`, `vendor.hardware.audio@5.0-harman-custom-service`) and `pulseaudio`; 48000 Hz, 2 channels, 384-frame period | `logcat/20260213/logcat_20260213_051715.log:4121`, `:4136`; `metrics/20260213/metrics_20260213_051730.txt:195` |
| Video codec | `OMX.Intel.hw_vd.h264` | `logcat/20260213/logcat_20260213_051715.log:47210`, `logcat/20260213/logcat_20260213_181803.log:115698` |
| HWC | `iahwcomposer`: `EXPLICIT SYNC support is enabled`, `HWC Scaling Mode High Quality`; process `android.hardware.graphics.composer.intel@2.3-service` | `logcat/20260213/logcat_20260213_051715.log:1359`, `:1361`; `logcat/20260214/logcat_20260214_052950.log:2063`, `:2065`; `metrics/20260213/metrics_20260213_051730.txt:199` |
| HeapGrowthLimit | `-XX:HeapGrowthLimit=288m` | `logcat/20260213/logcat_20260213_051715.log:1507`, `logcat/20260214/logcat_20260214_052950.log:2360` |
| Capture period | 2026-02-11 16:14:19 to 2026-02-14 06:10:51 | [Log Corpus](#log-corpus) |
| Logcat capture | `adb logcat -b all -v threadtime > file` | `service-logs/adb-capture.log:65`, `:223` |
| Metrics capture | The snapshot interval is 180 s before 2026-02-12 21:22:23, then 60 s. The measured interval between snapshots in one file is 62 s to 85 s. | `service-logs/adb-metrics.log:22`, `:61`; `METRICS CAPTURE:` headers |
| Adapter log capture | `ssh tail -f -n 0 /tmp/ttyLog`, target `root@192.168.43.1:/tmp/ttyLog` | `service-logs/ttylog-capture.log:4`, `:14` |
| Timezone | America/Anchorage (AKST) | `service-logs/adb-capture.log:1`, `:5`; `metrics/20260213/metrics_20260213_051730.txt:2` |

### Phase Definitions

- Debloated: the 8 logcat files have timestamps from 02-11 16:14:19.001 to 02-13 06:12:16.764.
- The tag `CARLINK` is in all 8 debloated logcat files. The count is 6,941 to 166,129 lines for each file (pattern ` CARLINK`).
- CarLink uses a Carlinkit USB adapter with `VID=0x1314 PID=0x1521` (`logcat/20260213/logcat_20260213_051715.log:49092`). The adapter log reports `"productType":"A15W"` (`cpc200/20260213/cpc200_20260213_051717.log:1104`).
- Factory Reset: the 9 logcat files have timestamps from 02-13 18:13:22.039 to 02-14 06:10:51.790.
- No factory-reset logcat file has an ActivityManager `Start proc` line for `zeno.carlink`, and no file has the tag `CARLINK`.
- Each factory-reset metrics snapshot reports `No process found for: zeno.carlink` (43 of 43 snapshots, for example `metrics/20260214/metrics_20260214_053112.txt:57`).
- The file `metrics/20260213/metrics_20260213_062627.txt` has 27 snapshots from 02-13 06:26:27 to 02-13 18:50:48. This document does not assign that file to a condition.

### Log Corpus

A short file name `HHMMSS` in a table column refers to the logcat file with that start time in this table. "First" and "Last" are the minimum and the maximum timestamp that do not have the boot date `11-11`. "Duration" is Last minus First.

| Phase | logcat file | Lines | Bytes | First | Last | Duration (s) | Lines/s |
|---|---|---|---|---|---|---|---|
| Debloated | `logcat/20260211/logcat_20260211_161504.log` | 309,126 | 60,466,154 | 02-11 16:14:19.001 | 16:28:57.193 | 878.2 | 352.0 |
| Debloated | `logcat/20260212/logcat_20260212_053033.log` | 221,195 | 39,440,469 | 02-12 05:29:27.000 | 05:38:51.922 | 564.9 | 391.5 |
| Debloated | `logcat/20260212/logcat_20260212_054309.log` | 824,745 | 152,344,216 | 02-12 05:41:02.000 | 06:24:11.741 | 2,589.7 | 318.5 |
| Debloated | `logcat/20260212/logcat_20260212_182314.log` | 922,162 | 180,146,244 | 02-12 18:21:45.000 | 19:02:17.712 | 2,432.7 | 379.1 |
| Debloated | `logcat/20260212/logcat_20260212_210412.log` | 78,461 | 12,233,746 | 02-12 21:03:16.000 | 21:06:55.279 | 219.3 | 357.8 |
| Debloated | `logcat/20260212/logcat_20260212_210703.log` | 432,632 | 84,613,281 | 02-12 21:03:16.000 | 21:36:10.150 | 1,974.2 | 219.1 |
| Debloated | `logcat/20260212/logcat_20260212_214558.log` | 183,297 | 30,664,343 | 02-12 21:45:14.000 | 22:00:17.620 | 903.6 | 202.8 |
| Debloated | `logcat/20260213/logcat_20260213_051715.log` | 946,479 | 195,968,000 | 02-13 05:16:22.000 | 06:12:16.764 | 3,354.8 | 282.1 |
| Factory | `logcat/20260213/logcat_20260213_181803.log` | 1,841,801 | 320,262,265 | 02-13 18:13:22.039 | 18:51:54.835 | 2,312.8 | 796.4 |
| Factory | `logcat/20260213/logcat_20260213_185210.log` | 104,654 | 14,759,236 | 02-13 18:13:22.039 | 18:52:19.121 | 2,337.1 | 44.8 |
| Factory | `logcat/20260213/logcat_20260213_185232.log` | 52,102 | 5,636,466 | 02-13 18:13:22.039 | 18:47:06.906 | 2,024.9 | 25.7 |
| Factory | `logcat/20260213/logcat_20260213_185251.log` | 176,909 | 28,025,162 | 02-13 18:13:22.039 | 18:54:40.639 | 2,478.6 | 71.4 |
| Factory | `logcat/20260213/logcat_20260213_195213.log` | 94,701 | 14,209,532 | 02-13 19:44:01.033 | 19:52:46.229 | 525.2 | 180.3 |
| Factory | `logcat/20260213/logcat_20260213_195302.log` | 489,955 | 89,645,323 | 02-13 19:44:01.033 | 20:01:46.566 | 1,065.5 | 459.8 |
| Factory | `logcat/20260214/logcat_20260214_052950.log` | 547,357 | 98,271,941 | 02-14 05:28:54.000 | 05:37:51.194 | 537.2 | 1,018.9 |
| Factory | `logcat/20260214/logcat_20260214_053807.log` | 1,010,925 | 193,131,406 | 02-14 05:28:54.062 | 05:50:19.375 | 1,285.3 | 786.5 |
| Factory | `logcat/20260214/logcat_20260214_055035.log` | 1,316,497 | 249,028,249 | 02-14 05:28:54.062 | 06:10:51.790 | 2,517.7 | 522.9 |

| Phase | Files | Total lines | Total size | Sum of durations |
|---|---|---|---|---|
| Debloated | 8 logcat, 11 metrics, 5 cpc200 | 3,918,097 | 755,876,453 bytes (755.9 MB, 720.9 MiB) | 12,917.4 s (215.3 min) |
| Factory Reset | 9 logcat, 5 metrics | 5,634,901 | 1,012,969,580 bytes (1,013.0 MB, 966.0 MiB) | 15,084.3 s (251.4 min) |

- Files that have the same First timestamp are captures of the same boot. The debloated files are from 7 boots (`210412` and `210703` share one boot). The factory-reset files are from 3 boots (`181803`, `185210`, `185232`, `185251`; then `195213`, `195302`; then `052950`, `053807`, `055035`).
- The clock time that the files cover is 211.6 min for the debloated condition and 101.0 min for the factory-reset condition.
- In the debloated files and in `052950`, the `main` buffer starts at the boot. In the other factory-reset files, the `main` buffer starts later than the boot.

| Factory file | First line of `main` buffer |
|---|---|
| `181803` | 02-13 18:17:23.826 (`logcat/20260213/logcat_20260213_181803.log:32067`) |
| `185210` | 02-13 18:51:17.694 |
| `185232` | no `main` buffer section |
| `185251` | 02-13 18:51:59.991 |
| `195213` | 02-13 19:51:40.609 |
| `195302` | 02-13 19:52:18.429 |
| `053807` | 02-14 05:31:06.294 |
| `055035` | 02-14 05:43:17.125 |

Thus the counts of `main` buffer lines (GC, Choreographer, lmkd, pulseaudio) in these factory-reset files do not include the first minutes after the boot.

The metrics files are:

| Phase | Files | Snapshots | First snapshot | Last snapshot |
|---|---|---|---|---|
| Debloated | the 10 files in `metrics/20260212/`, and `metrics/20260213/metrics_20260213_051730.txt` | 76 | 02-12 21:07:26 | 02-13 06:11:59 |
| Factory Reset | `metrics/20260213/metrics_20260213_185209.txt`, `metrics_20260213_195228.txt`, `metrics_20260213_200411.txt`, `metrics/20260214/metrics_20260214_053112.txt`, `metrics_20260214_055035.txt` | 43 | 02-13 18:52:09 | 02-14 06:09:55 |

The 5 debloated cpc200 files are the 4 files in `cpc200/20260212/` and `cpc200/20260213/cpc200_20260213_051717.log` (122,724 lines, 11,662,374 bytes).

## 1. Process & Service Inventory

### Processes Absent from the Debloated Captures (23 packages + 1 process; 36 processes)

Pattern: `ActivityManager: Start proc <pid>:<process>/<uid> for ...`. The pattern applies to the 8 debloated and the 9 factory-reset logcat files. Each process in this table has a `Start proc` line in the factory-reset files and no `Start proc` line in the debloated files.

| Category | Packages (process suffixes) | Processes |
|---|---|---|
| Google Mobile Services | `com.google.android.gms` (`.persistent`, `.ui`, `.unstable`) | 4 |
| Google Play Store | `com.android.vending` (`:background`, `:quick_launch`) | 3 |
| Google Maps | `com.google.android.apps.maps` (`:server_recovery_process`, `:server_recovery_process_scheduled`, `:vms`) | 4 |
| Google Assistant | `com.google.android.carassistant` (`:interactor`, `:search`) | 2 |
| Google Setup | `com.google.android.car.setupwizard` (`:gmscore_unstable`) | 2 |
| Amazon Alexa | `com.gm.info3.alexa` (`:tcps.service.process`) | 2 |
| GM Voice | `com.gm.vac`, `com.gm.gmvoiceassistantproxy` | 2 |
| OnStar | `com.gm.hmi.onstar` (`:gtbtService`), `com.gm.hmi.onstarui` | 3 |
| SiriusXM | `com.gm.hmi.sxm`, `com.siriusxm.svcsxedl` | 2 |
| GM CarPlay HMI | `com.gm.hmi.applecarplay` | 1 |
| GM Navigation | `com.gm.tbt.common` | 1 |
| GM Analytics | `com.gm.hmianalytics` | 1 |
| GM Infotainment | `com.gm.mybrand`, `com.gm.updater`, `com.gm.setupwizard`, `com.gm.subscriptionmanager`, `com.gm.apimanager`, `com.gm.deviceinformation`, `com.gm.vmsplugin`, `com.gm.homescreen:clock`, `com.gm.hmi.trailer` | 9 |

- One more process name is only in the factory-reset files: `com.google.android.webview:webview_service`. The total is 37 process names.
- One process name is only in the debloated files: `zeno.carlink` (`logcat/20260213/logcat_20260213_051715.log:29028`).
- The script `GM_research/aaos/icloud_gminfo/gminfo/debloat/gm_uninstall_apps.sh` has the file date 2026-02-11. It runs `pm uninstall --user 10` and `pm uninstall --user 0` for 12 of the 23 packages.
- The 12 packages are `com.google.android.car.setupwizard`, `com.google.android.carassistant`, `com.gm.hmi.applecarplay`, `com.gm.hmi.sxm`, `com.gm.hmianalytics`, `com.gm.mybrand`, `com.siriusxm.svcsxedl`, `com.gm.info3.alexa`, `com.gm.hmi.onstar`, `com.gm.hmi.onstarui`, `com.gm.subscriptionmanager`, `com.gm.vmsplugin`.
- That script has `com.android.vending` and `com.google.android.apps.maps` as comment lines.

### Process Start Comparison

| Metric | Debloated (8 files) | Factory Reset (9 files) |
|---|---|---|
| ActivityManager `Start proc` lines, sum of files | 840 | 852 |
| Different (timestamp, pid, process) values | 750 | 442 |
| `Start proc` lines for each file | 87, 94, 124, 118, 90, 108, 103, 116 | 162, 9, 5, 10, 146, 147, 118, 125, 130 |
| Different process names | 66 | 102 |
| Process names only in this phase | 1 | 37 |
| Different components in `Start proc ... for service {component}` | 45 | 69 |
| Different components in `ServiceRecord{<hash> u<user> <component>}` | 18 | 27 |
| Different (user, component) pairs in `ServiceRecord{...}` | 21 | 31 |

The file order in the "for each file" row is the order of the Log Corpus table.

### Factory-Only Services (11 `ServiceRecord` components absent from debloated)

Pattern: `ServiceRecord\{\S+ u(\d+) ([^} ]+)`. The pattern applies to all logcat lines. These 11 components are in the factory-reset files and not in the debloated files. The citation is the first line in `logcat/20260213/logcat_20260213_181803.log`.

| Service | Component | Line |
|---|---|---|
| VpaService | `com.android.vending/com.google.android.finsky.setup.VpaService` | 31383 |
| AIFService | `com.gm.hmi.onstarui/com.gm.onstarcore.services.AIFService` | 18587 |
| OnStarEarlyBootUpService | `com.gm.hmi.onstarui/com.gm.onstarcore.services.OnStarEarlyBootUpService` | 11317 |
| SxmPowerModeService | `com.gm.hmi.sxm/com.gm.sxm.api.powermode.SxmPowerModeService` | 13311 |
| SxmMediaBrowserService | `com.gm.hmi.sxm/com.gm.sxm.api.SxmMediaBrowserService` | 13266 |
| AlexaService | `com.gm.info3.alexa/.service.AlexaService` | 19002 |
| SPNService | `com.gm.subscriptionmanager/.spn.SPNService` | 9277 |
| CarEmbeddedService | `com.google.android.apps.maps/com.google.android.apps.gmm.car.embedded.service.CarEmbeddedService` | 19233 |
| NavigationService | `com.google.android.apps.maps/com.google.android.libraries.geo.navcore.service.base.NavigationService` | 16282 |
| NotificationBufferService | `com.google.android.car.setupwizard/com.google.android.libraries.automotive.notifications.buffer.NotificationBufferService` | 38516 |
| SxeDlService | `com.siriusxm.svcsxedl/.SxeDlService` | 14083 |

Two components are only in the debloated files: `zeno.carlink/com.carlink.media.CarlinkMediaBrowserService` and `com.google.android.apps.automotive.inputmethod/com.google.android.apps.inputmethod.libs.dataservice.superpacks.SuperpacksForegroundTaskService`.

## 2. CPU, Thermal, and System Load

All values in this section are from the metrics files (76 debloated snapshots, 43 factory-reset snapshots).

### System Load Average

Pattern: `Load: a / b / c`. The line is in 76 debloated snapshots and in 42 factory-reset snapshots.

| Metric | Debloated | Factory Reset |
|---|---|---|
| 1-min load avg | 0.82–8.28 | 3.04–21.66 |
| 5-min load avg | 1.19–6.41 | 3.68–9.67 |
| 15-min load avg | 0.39–5.69 | 1.95–5.68 |

- The debloated maximum 8.28 is at `metrics/20260213/metrics_20260213_051730.txt:164` (05:17:30, after the boot at 05:16:22).
- The factory-reset maximum 21.66 is at `metrics/20260213/metrics_20260213_200411.txt:93` (20:04:11).
- The value 18.07 is at `metrics/20260214/metrics_20260214_053112.txt:93` (05:31:12, after the boot at 05:28:54).

### CPU Temperature

Pattern: `CPU temperatures: [x]`, `GPU temperatures: [x]`, `Skin temperatures: [x]`, `Battery temperatures: [x]` and the related `throttling temperatures` lines. The lines are in 73 debloated snapshots and in 43 factory-reset snapshots.

| Sensor | Debloated | Factory Reset |
|---|---|---|
| CPU | 23–51°C | 31–53°C |
| GPU | 23–51°C | 31–53°C |
| Skin | 25°C | 25°C |
| Battery | 25°C | 25°C |
| Throttle threshold for CPU, GPU and Battery | 108°C | 108°C |
| Skin throttle threshold | 89°C | 89°C |

The maximum values are at `metrics/20260213/metrics_20260213_051730.txt:11840` and `metrics/20260214/metrics_20260214_055035.txt:2741`.

### CPU Consumers (Top Processes)

The table uses the first `N% <pid>/<process>:` line for each process in the `=== CPU INFO ===` section of each snapshot.

| Process | Debloated | Factory Reset |
|---|---|---|
| `zeno.carlink` | 0.2–54% (71 snapshots) | not in the list |
| `system_server` | 1.1–59% (76 snapshots) | 10–40% (42 snapshots) |
| `pulseaudio` | 16–26% (76 snapshots) | 18–29% (42 snapshots) |
| `com.gm.domain.server.delayed:CarplayService` | 0.1% (5 snapshots) | 2.7–17% (42 snapshots) |
| `kswapd0` | 0.7–10% (9 snapshots, all in `metrics_20260213_051730.txt`) | 0.2–4.4% (5 snapshots) |

- The `zeno.carlink` maximum is at `metrics/20260212/metrics_20260212_212803.txt:1708`.
- The `CarplayService` maximum is at `metrics/20260213/metrics_20260213_195228.txt:97`.
- The `kswapd0` maximum values are at `metrics/20260213/metrics_20260213_051730.txt:7167` and `metrics/20260213/metrics_20260213_195228.txt:111`.

The CarLink thread CPU values are from the `=== CARLINK THREAD CPU (per-thread) ===` section. A thread list is in 68 debloated snapshots.

| Thread | %CPU range |
|---|---|
| `USB-ReadLoop` | 0–16.6 |
| `H264-Feeder` | 3.0–11.1 |
| `CodecLooper` | 0–8.8 |
| `AudioPlayback` | 0–7.1 |
| `MediaCodec_loop` | 0–6.4 |

### Slow Operations

Pattern: `Slow dispatch|Slow delivery|Slow operation`. The pattern `Slow Looper` has 0 lines in all 17 files.

| Metric | 161504 | 053033 | 054309 | 182314 | 210412 | 210703 | 214558 | 051715 |
|---|---|---|---|---|---|---|---|---|
| Lines (debloated) | 332 | 337 | 533 | 504 | 363 | 413 | 422 | 427 |
| Max `Slow dispatch took` (ms) | 3,345 | 3,082 | 2,488 | 2,155 | 3,255 | 3,255 | 2,687 | 2,344 |

| Metric | 181803 | 185210 | 185232 | 185251 | 195213 | 195302 | 052950 | 053807 | 055035 |
|---|---|---|---|---|---|---|---|---|---|
| Lines (factory) | 751 | 28 | 23 | 33 | 645 | 645 | 654 | 665 | 672 |
| Max `Slow dispatch took` (ms) | 10,491 | none | none | none | 10,341 | 10,341 | 19,772 | 19,772 | 19,772 |

- The lines for each hour (lines divided by Duration) are: `054309` 741, `182314` 746, `051715` 458, `181803` 1,169, `055035` 961.
- The largest debloated value is at `logcat/20260211/logcat_20260211_161504.log:28212` (thread `android.fg`).
- Each factory-reset boot has one `Slow dispatch` line of 10 s or more. The thread is `android.bg` and the handler is `h=com.android.server.am.AppProfiler$BgHandler`.
- The citations are `logcat/20260213/logcat_20260213_181803.log:18188`, `logcat/20260213/logcat_20260213_195213.log:17894` and `logcat/20260214/logcat_20260214_052950.log:83908`.

## 3. Memory & Low Memory Killer

### System Memory

| Metric | Debloated | Factory Reset |
|---|---|---|
| `MemTotal` | 5,663,432 kB (74 snapshots) | 5,663,432 kB (40 snapshots); 5,663,424 kB (2 snapshots in `metrics_20260213_185209.txt`) |
| `MemAvailable`, first snapshot after a boot | 3,131,048 kB (`metrics/20260213/metrics_20260213_051730.txt:46`) | 2,467,536 kB (`metrics/20260214/metrics_20260214_053112.txt:46`) |
| `MemFree`, all snapshots | 158,244–3,441,792 kB | 161,332–367,684 kB |
| `MemAvailable`, all snapshots | 72,148–3,493,076 kB | 1,323,752–2,606,260 kB |
| Snapshots with `SERVICE 'meminfo' DUMP TIMEOUT (10000ms) EXPIRED` | 1 of 76 (`metrics/20260212/metrics_20260212_212803.txt:1558`) | 24 of 43 |

The `kswapd0` values are in section 2.

### LMK Kill Comparison

Pattern: `lowmemorykiller: Kill '<process>' (<pid>), uid <uid>, oom_score_adj <adj> to free <N>kB rss, <N>kB swap; reason: <text>`. The files that are not in this table have 0 kill lines.

| Metric | 054309 (debloated) | 182314 (debloated) | 051715 (debloated) | 181803 (factory) | 195213 (factory) | 052950 (factory) |
|---|---|---|---|---|---|---|
| Kill lines | 35 | 36 | 30 | 5 | 6 | 14 |
| Sum of `rss` (kB) | 2,151,312 | 2,326,320 | 1,822,284 | 843,232 | 814,588 | 1,680,220 |
| Lowest `oom_score_adj` | 200 | 200 | 200 | 955 | 925 | 945 |
| Highest `oom_score_adj` | 999 | 985 | 999 | 985 | 999 | 999 |
| Reason contains `thrashing (N%)` | 7 (97–156%) | 3 (106–112%) | 5 (105–115%) | 0 | 0 | 0 |
| Reason `device is not responding` | 4 | 1 | 3 | 0 | 0 | 0 |
| Kill lines for `zeno.carlink` | 0 | 0 | 0 | 0 | 0 | 0 |

- All 25 factory-reset kill lines have the reason `low watermark is breached, free_mem:<N> KB`.
- The `main` buffer of `181803` starts at 18:17:23.826, and the first kill line in that file is at 18:17:23.909.

### Distribution of LMK adj Scores (Debloated, 30 kills in primary log)

File: `logcat/20260213/logcat_20260213_051715.log`, lines 439195 to 505533.

| `oom_score_adj` | Kills |
|---|---|
| 999 | 4 |
| 995 | 2 |
| 985, 975, 965, 955, 925, 915 | 1 each (6) |
| 905 | 3 |
| 900 | 1 |
| 800 | 6 |
| 700 | 2 |
| 600 | 1 (`com.gm.homescreen`, line 485437) |
| 500 | 4 |
| 200 | 1 (`com.gm.car.media.gmcarmediaservice`, line 505533) |
| Total | 30 |

### Distribution of LMK adj Scores (Factory Reset, 5 kills in primary log)

File: `logcat/20260213/logcat_20260213_181803.log`. The values are 985 (1 kill), 965 (3 kills) and 955 (1 kill).

### Processes Killed by LMK (Debloated)

File: `logcat/20260213/logcat_20260213_051715.log`.

| Process | Kills |
|---|---|
| com.gm.hmi.settings | 4 |
| com.gm.rhmi | 3 |
| com.gm.android.gmkeychainservice | 3 |
| com.gm.spn | 2 |
| com.gm.hmi.apa | 2 |
| com.gm.favoritesprovider | 2 |
| com.gm.car.media.localmediaplayer | 2 |
| com.gm.usbmountreceiver | 2 |
| com.gm.homescreen | 1 (adj 600) |
| com.gm.car.media.gmcarmediaservice | 1 (adj 200) |
| com.google.android.apps.automotive.templates.host, com.gm.lcm, com.google.android.packageinstaller, com.google.android.tts, com.gm.teenmode, com.android.car.settings, com.gm.hmi.connection, com.android.car.developeroptions | 1 each (8) |

### Processes Killed by LMK (Factory Reset)

File: `logcat/20260213/logcat_20260213_181803.log`.

| Process | Kills | RSS freed | Line |
|---|---|---|---|
| com.gm.mybrand | 1 | 122,480 kB | 32176 |
| com.google.android.gms | 1 | 271,768 kB | 32957 |
| com.android.vending:background | 1 | 172,584 kB | 59308 |
| com.gm.hmi.settings | 1 | 184,420 kB | 106764 |
| android.process.media | 1 | 91,980 kB | 116975 |

### ActivityManager Process Kills

Pattern: `ActivityManager: Killing <pid>:<process>/<uid> (adj <N>): <reason>`.

| Metric | 161504 | 053033 | 054309 | 182314 | 210412 | 210703 | 214558 | 051715 |
|---|---|---|---|---|---|---|---|---|
| Total (debloated) | 30 | 19 | 32 | 33 | 15 | 28 | 31 | 33 |
| Reason `empty #N` | 16 | 19 | 18 | 19 | 15 | 17 | 19 | 17 |
| Reason `Unable to freeze binder interface` | 14 | 0 | 14 | 13 | 0 | 11 | 7 | 16 |
| Reason `stop zeno.carlink ...` | 0 | 0 | 0 | 1 | 0 | 0 | 5 | 0 |

| Metric | 181803 | 185210 | 185232 | 185251 | 195213 | 195302 | 052950 | 053807 | 055035 |
|---|---|---|---|---|---|---|---|---|---|
| Total (factory) | 54 | 6 | 4 | 7 | 42 | 45 | 25 | 32 | 44 |
| Reason `empty #N` | 38 | 0 | 0 | 0 | 42 | 45 | 25 | 28 | 28 |
| Reason `Unable to freeze binder interface` | 16 | 6 | 4 | 7 | 0 | 0 | 0 | 4 | 16 |

### onTrimMemory Events

Pattern: `CarPlayService onTrimMemory is called. level=<N>` (one line for each event).

| Level | 054309 (debloated) | 182314 (debloated) | 051715 (debloated) | 181803 (factory) | 195213 (factory) | 052950 (factory) |
|---|---|---|---|---|---|---|
| 5 | 0 | 2 | 0 | 3 | 1 | 5 |
| 10 | 5 | 5 | 3 | 0 | 0 | 0 |
| 15 | 5 | 4 | 4 | 0 | 0 | 0 |

- The first event in `051715` is at line 439334 (05:47:09.036).
- In `181803`, the tags `Finsky`, `Finsky:background` and `Finsky:quick_launch` log `Memory trim requested to level` 5 (5 lines), 40 (1 line), 60 (9 lines) and 80 (1 line).

### Process Death Count

Pattern: event `am_proc_died`.

| File | 161504 | 053033 | 054309 | 182314 | 210412 | 210703 | 214558 | 051715 |
|---|---|---|---|---|---|---|---|---|
| Debloated | 34 | 23 | 73 | 73 | 19 | 47 | 34 | 68 |

| File | 181803 | 185210 | 185232 | 185251 | 195213 | 195302 | 052950 | 053807 | 055035 |
|---|---|---|---|---|---|---|---|---|---|
| Factory | 70 | 70 | 68 | 71 | 53 | 56 | 39 | 46 | 58 |

The text `ActivityManager: Process <name> (pid <N>) has died` is in 35 lines in `051715`, 41 in `054309`, 16 in `181803` and 18 in `055035`.

### Memory Footprint of Google Services (Factory Reset Only)

File: `logcat/20260213/logcat_20260213_181803.log`. The line patterns are in section 11.

| Service | Log lines | RSS at lmkd kill |
|---|---|---|
| Play Store | 4,419 | 172,584 kB (`com.android.vending:background`, line 59308) |
| Google Play Services | 5,258 | 271,768 kB (`com.google.android.gms`, line 32957) |
| Google Maps | 773 | no kill line |

The sum of the two RSS values is 444,352 kB.

### CarLink Memory Progression (Debloated)

Pattern: event `am_pss` for `zeno.carlink` (pid 3468) in `logcat/20260213/logcat_20260213_051715.log`. The event gives bytes. The table gives MiB.

| Time | PSS | USS | RSS | Line |
|---|---|---|---|---|
| 05:16:49 | 76.7 | 73.9 | 160.4 | 33137 |
| 05:17:17 | 95.4 | 89.0 | 209.5 | 49087 |
| 05:26:54 | 127.2 | 119.9 | 244.1 | 237385 |
| 05:28:28 | 97.3 | 89.7 | 214.3 | 245719 |
| 05:47:09 | 38.6 | 34.7 | 87.2 | 439332 |
| 06:09:23 | 86.5 | 79.3 | 158.8 | 907273 |

- The 05:47:09 event is 0.47 s after the first lmkd kill line of that file (line 439195).
- In `metrics/20260213/metrics_20260213_051730.txt`, the `Native Heap` `Heap Alloc` value of `zeno.carlink` is 1,797 kB to 49,342 kB (lines 9759 and 604).

## 4. Garbage Collection

Pattern: ART lines `<cause> ... GC freed ... paused <p1>,<p2> total <t>`. The parser reads the units `us`, `ms` and `s`.

### GC Event Rates

| Metric | 161504 | 053033 | 054309 | 182314 | 210412 | 210703 | 214558 | 051715 |
|---|---|---|---|---|---|---|---|---|
| GC lines, all processes (debloated) | 220 | 135 | 570 | 701 | 42 | 227 | 103 | 742 |
| Tag `system_server` | 67 | 41 | 152 | 191 | 11 | 56 | 25 | 211 |
| Tag `zeno.carlink` | 84 | 42 | 224 | 279 | 0 | 78 | 32 | 329 |

| Metric | 181803 | 185210 | 185232 | 185251 | 195213 | 195302 | 052950 | 053807 | 055035 |
|---|---|---|---|---|---|---|---|---|---|
| GC lines, all processes (factory) | 237 | 3 | 0 | 9 | 20 | 64 | 160 | 125 | 123 |
| Tag `system_server` | 37 | 1 | 0 | 2 | 4 | 9 | 22 | 22 | 25 |

GC lines are in the `main` buffer. The rate is 796 for each hour in `051715` (3,354.8 s). The rate is 412 for each hour in `181803` (2,071.0 s of `main` buffer) and 268 for each hour in `055035` (1,654.7 s of `main` buffer).

### GC Time (All Processes)

| Metric (total time, ms) | 051715 (debloated) | 054309 (debloated) | 181803 (factory) | 052950 (factory) | 055035 (factory) |
|---|---|---|---|---|---|
| Median | 146.0 | 147.0 | 134.2 | 168.4 | 119.4 |
| P95 | 348.1 | 388.2 | 472.9 | 1,191.8 | 385.5 |
| Max | 9,565 | 2,343 | 1,348 | 2,867 | 643.2 |
| Average | 221.6 | 210.0 | 195.7 | 344.6 | 165.1 |

### GC Stop-The-World Pauses

Each GC line has two `paused` values. This table uses each value that is more than 1 ms.

| Metric | 051715 (debloated) | 054309 (debloated) | 181803 (factory) | 052950 (factory) | 055035 (factory) |
|---|---|---|---|---|---|
| Pause values > 1 ms | 117 | 118 | 88 | 93 | 37 |
| Median (ms) | 4.01 | 2.57 | 3.43 | 6.66 | 5.02 |
| P95 (ms) | 16.94 | 16.20 | 13.68 | 69.17 | 13.72 |
| Max (ms) | 125.69 | 25.23 | 17.62 | 114.09 | 20.09 |
| Average (ms) | 6.82 | 4.39 | 4.57 | 13.96 | 4.98 |

- The 125.686 ms pause is at `logcat/20260213/logcat_20260213_051715.log:484593` (`system_server`).
- The 114.091 ms pause is at `logcat/20260214/logcat_20260214_052950.log:90318`.
- The 17.616 ms pause is at `logcat/20260213/logcat_20260213_181803.log:32443`.

### GC Events > 1 Second (system_server)

| Phase | Count for each file | Worst |
|---|---|---|
| Debloated | 1, 1, 4, 6, 0, 0, 1, 3 | 2.855 s (`logcat/20260211/logcat_20260211_161504.log:26919`) |
| Factory Reset | 2, 0, 0, 0, 0, 0, 4, 0, 0 | 2.867 s (`logcat/20260214/logcat_20260214_052950.log:99307`) |

- The worst event in `051715` is 2.698 s (`Background concurrent copying`, `paused 23.020ms,1.285ms`, line 27654).
- The two events in `181803` are 1.348 s (`Background young concurrent copying`, line 88216) and 1.091 s (line 145103).

### CarLink GC Profile

| Metric | 161504 | 053033 | 054309 | 182314 | 210703 | 214558 | 051715 |
|---|---|---|---|---|---|---|---|
| GC lines | 84 | 42 | 224 | 279 | 78 | 32 | 329 |
| `NativeAlloc` | 84 | 42 | 218 | 279 | 60 | 16 | 284 |
| `Explicit` | 0 | 0 | 0 | 0 | 16 | 13 | 45 |
| `Background` | 0 | 0 | 6 | 0 | 2 | 3 | 0 |
| Median heap used (KB) | 4,975 | 5,058 | 5,021 | 6,635 | 6,530 | 4,898 | 6,498 |
| Median heap total (KB) | 9,951 | 10,117 | 10,043 | 12,288 | 12,288 | 9,785 | 12,288 |
| Median time between `NativeAlloc` lines (s) | 7.0 | 7.0 | 7.0 | 7.5 | 7.5 | 7.0 | 7.5 |

- In `051715`, `NativeAlloc` is 86.3% of the 329 lines, and all 329 lines report `49% free`.
- The `Explicit` GC lines of 1 s or more in `051715` are 3.606 s (line 50641), 7.779 s (line 244267) and 9.565 s (line 908094).
- These three lines report `paused 307us,25us`, `paused 99us,28us` and `paused 94us,25us`.
- These three lines report freed AllocSpace of 3675KB, 1050KB and 879KB.
- `Explicit` GC lines of 1 s or more are also in `210703` (9.358 s, 4.267 s, 4.240 s, 3.859 s) and in `214558` (7.488 s, 3.193 s).

## 5. Jank & Frame Performance

### Choreographer Frame Drops

Pattern: `Choreographer: Skipped <N> frames`. The process name is from the `Start proc` and `am_proc_start` lines of the same file.

| Metric | 161504 | 053033 | 054309 | 182314 | 210412 | 210703 | 214558 | 051715 |
|---|---|---|---|---|---|---|---|---|
| Lines (debloated) | 7 | 8 | 6 | 10 | 6 | 7 | 18 | 9 |
| Sum of frames | 731 | 971 | 587 | 857 | 805 | 1,045 | 2,165 | 720 |
| Largest value | 233 | 268 | 222 | 217 | 273 | 273 | 279 | 217 |

| Metric | 181803 | 195213 | 052950 | other 6 factory files |
|---|---|---|---|---|
| Lines (factory) | 5 | 1 | 12 | 0 |
| Sum of frames | 198 | 32 | 851 | 0 |
| Largest value | 54 | 32 | 189 | none |

- `051715`: `com.android.systemui` 217, 103, 72, 39; `zeno.carlink` 135, 39, 32, 32; `com.gm.hmi.radio` 51.
- `054309`: `com.android.systemui` 222, 87, 60; `zeno.carlink` 152, 33; `com.android.car.developeroptions` 33.
- `181803`: `com.gm.camera` 54 (line 116839); `com.android.car.developeroptions` 40, 37; `com.gm.hmi.radio` 34; `com.android.car.settings` 33.
- `052950`: the largest value is 189 for `com.android.systemui` (line 29717).

### Davey! Jank Events (>700 ms frame time)

Pattern: `Davey! duration=<N>ms`.

| Phase | File | Count | Durations (ms) |
|---|---|---|---|
| Debloated | all 8 files | 0 | none |
| Factory Reset | `181803` | 4 | 1,416 (`com.gm.homescreen`), 224,960 (`com.android.systemui`, pid 1487, line 37725), 721 (`com.android.car.developeroptions`), 1,065 (`com.gm.camera`) |
| Factory Reset | `195213` | 1 | 732 (`com.android.car.settings`) |
| Factory Reset | `195302` | 1 | 1,034,408 (`com.android.systemui`, line 482549) |
| Factory Reset | `052950` | 12 | 887 to 29,798; the largest is `com.gm.homescreen` (line 79876) |
| Factory Reset | other 5 files | 0 | none |

### ANRs

The patterns `ANR in` and `am_anr` have 0 lines in all 17 logcat files.

## 6. Audio Subsystem

### HAL Configuration

| Parameter | Value | Evidence |
|---|---|---|
| HAL | `HarmanHal.Routing`, `pulseaudio` | `logcat/20260213/logcat_20260213_051715.log:4121` |
| Sample rate, channels | `pcmMedia_p sample_rate(48000) num_channles(2) ... periodSize(384) periodCount(3)` | `logcat/20260213/logcat_20260213_051715.log:4121` |
| HAL buffer, normal sink buffer | `HAL output buffer size 384 frames, normal sink buffer size 768 frames` (10 lines for each boot) | `logcat/20260213/logcat_20260213_051715.log:4136`, `logcat/20260214/logcat_20260214_052950.log:9319` |
| Standby time | `Using 0 mSec as standby time.` | `logcat/20260213/logcat_20260213_051715.log:3521`, `logcat/20260214/logcat_20260214_052950.log:8878` |
| Mix period, latency (debloated) | `mixPeriod=8.00 ms latency=24.00 ms` (61 lines; no other value for an active thread) | `metrics/20260213/metrics_20260213_051730.txt:157` |
| Mix period, latency (factory) | `8.00 ms / 24.00 ms` (33 lines), `8.00 ms / 20.00 ms` (12), `4.00 ms / 24.00 ms` (5), `4.00 ms / 12.00 ms` (2) | `metrics/20260214/metrics_20260214_053112.txt:69`, `:534`; `metrics/20260213/metrics_20260213_195228.txt:897`; `metrics/20260214/metrics_20260214_055035.txt:2606` |

The factory-reset files that have a `main` buffer without the boot do not have the HAL buffer line and the standby line.

### Audio Health

| Metric | Debloated | Factory Reset |
|---|---|---|
| Lines `pulseaudio.*[uU]nderrun`, for each file | 0 in all 8 files | 8, 0, 0, 1, 2, 2, 9, 6, 7 |
| Lines `dead IAudioTrack` | 0 in all 8 files | 1 in `181803`, 0 in the other 8 files |
| Lines `mismatch between requested flags`, for each file | 1, 6, 6, 9, 1, 1, 6, 4 | 72, 0, 0, 0, 1, 3, 1, 0, 3 |
| AudioFlinger `writeErrors` maximum (metrics) | 0 (396 lines) | 0 (244 lines) |
| AudioFlinger `numTracks` maximum (metrics) | 1 | 2 |
| AudioFlinger `underruns` maximum (metrics) | 6 (`metrics/20260213/metrics_20260213_051730.txt:7404`) | 13 (`metrics/20260214/metrics_20260214_055035.txt:378`) |
| AudioFlinger `overruns` maximum (metrics) | 0 | 23 (`metrics/20260213/metrics_20260213_185209.txt:146`) |

- The 8 pulseaudio lines in `181803` are:
  - 5 lines `alsa-sink.c: snd_pcm_mmap_commit: Buffer underrun!` (lines 147670, 681953, 1050472, 1233612, 1732948)
  - 2 lines `Implicit underrun of '<stream>'`
  - 1 rewind line
- The two streams are `pcmMedia_p` (line 878920) and `pcmVR_ul_pro_24k2ch_p` (line 1233619).
- The `dead IAudioTrack` line is `AudioTrack: restoreTrack_l(169): dead IAudioTrack, PCM, creating a new one from obtainBuffer()` at `logcat/20260213/logcat_20260213_181803.log:287836`. The pid is 3440, and the tag `CarPlay_CarPlayService` has the same pid (line 59369).
- The 4 flag lines in `051715` are `createTrack_l(): mismatch between requested flags (00000008) and output flags (00000006)` (first line 54318).
- The 72 flag lines in `181803` are:
  - 32 lines `requested flags (00000104) and output flags (00000004)`
  - 20 lines `(00000104)` and `(00000006)`
  - 20 lines `createRecordTrack_l()` with `(00000005)` and `input flags (00000001)`

### CarLink Audio Performance (Debloated Only)

Pattern: `CARLINK_AUDIO_DEBUG: [AUDIO_PERF] Buffers: media=<N>ms nav=<N>ms | Packets: media=<N> nav=<N> | Underruns: <N>`. The app writes one line each 30 s. The table uses the last line of each file.

| Metric | Session 1 (`051715`, pid 3468) | Session 2 (`210703`, pid 3226) |
|---|---|---|
| Media packets | 43,384 | 27,703 |
| Underruns | 98 | 47 |
| Underruns / packets | 0.226% | 0.170% |
| Underruns for each minute | 1.81 (54.0 min) | 1.52 (31.0 min) |
| `media=` level, most frequent | 50 ms (77 lines) | 50 ms (63 lines) |
| `media=` level, maximum | 110 ms | 50 ms |
| Nav packets | 0 | 0 |
| Last line | `logcat/20260213/logcat_20260213_051715.log:944441` | `logcat/20260212/logcat_20260212_210703.log:430449` |

- The logs give the stream configuration: `Created MEDIA AudioTrack: 48000Hz 2ch buffer=24640B usage=1` and `usage=USAGE_MEDIA` (`logcat/20260213/logcat_20260213_051715.log:54321`, `:54323`).
- In session 1, the underrun count goes from 62 to 98 between two `AUDIO_PERF` lines (lines 917256 and 921675).
- In session 1, the first underrun is at 05:24:54.891 (line 197005). The packet before it is `Packet #7078` (line 197002). `Packet #1` is at 05:17:50.196 (line 53147).
- The AudioFlinger thread counters for the debloated condition are in the Audio Health table.

This table gives the last `AUDIO_PERF` line of the other debloated files:

| File | Media packets | Nav packets (maximum) | Underruns |
|---|---|---|---|
| `161504` | 11,772 | 0 | 9 |
| `053033` | 8,271 | 295 | 55 |
| `054309` | 44,819 | 469 | 224 |
| `182314` | 40,698 | 190 | 86 |

### AVB Transport (Platform Level)

| Metric | Value | Evidence |
|---|---|---|
| AVB Streamhandler version | `Create Streamhandler *** Version -P- 3.2.7.2` | `logcat/20260213/logcat_20260213_051715.log:86` |
| Parameter of the ALSA ring buffer | `-k local.alsa.ringbuffer=9216` | `logcat/20260213/logcat_20260213_051715.log:87` |
| Schedule parameters | `-k sched.policy=fifo -k sched.priority=50`; `ReceiveEngineThread set to policy 1 / prio 50` | `logcat/20260213/logcat_20260213_051715.log:87`, `:101` |
| Ethernet | `GPTP: Switching to Master`; `Link Speed: 1000000 kb/sec` | `logcat/20260213/logcat_20260213_051715.log:82`, `:84` |
| RX streams | 3 lines `createReceiveAudioStream` | `logcat/20260213/logcat_20260213_051715.log:90`, `:92`, `:94` |
| TX streams | 3 different stream IDs in the reset lines | `logcat/20260213/logcat_20260213_051715.log:505479-505481` |
| Largest sleep time with a 2 ms limit | `slept for: 18.4237 ms, limit was 2 ms` (9.2 times the limit) | `logcat/20260212/logcat_20260212_054309.log:629538` |
| Largest sleep time, all limits | `slept for: 20.909 ms, limit was 4.00051 ms` | `logcat/20260212/logcat_20260212_054309.log` |

| Pattern | Debloated, for each file | Factory Reset, for each file |
|---|---|---|
| `slept for: <x> ms, limit was <y> ms` | 1, 0, 4, 0, 0, 0, 1, 4 | 23, 0, 0, 2, 5, 7, 15, 12, 9 |
| `TX worker thread slept too long!` | 1, 0, 1, 0, 0, 0, 0, 1 | 11, 0, 0, 1, 2, 4, 10, 6, 5 |
| `reset due to launch time lag` | 0, 0, 6, 0, 0, 0, 0, 6 | 3, 0, 0, 0, 0, 0, 3, 0, 0 |

In `051715`, the 6 reset lines are two groups of 3 streams at 05:50:08.207 and 05:50:08.943 (lines 505479 to 505481 and 505632 to 505634).

## 7. Video & Display Subsystem

### Display Configuration (Identical Both States)

| Parameter | Value | Evidence |
|---|---|---|
| Panel | `name=DD134IA-01B, manufacturerPnpId=CMN` | `logcat/20260213/logcat_20260213_051715.log:8065`, `logcat/20260213/logcat_20260213_181803.log:785` |
| Resolution, refresh rate, density | `2400 x 960`, `fps=60.001434`, `density 200` | same lines |
| HWC | `iahwcomposer: EXPLICIT SYNC support is enabled` | `logcat/20260213/logcat_20260213_051715.log:1359`, `logcat/20260214/logcat_20260214_052950.log:2063` |
| GPU | `Mesa Intel(R) HD Graphics 505 (APL 3)`; kernel parameters `i915.*` | `logcat/20260213/logcat_20260213_051715.log:1818`, `:2301` |
| Gralloc | `android.hardware.graphics.allocator@4.0-service.minigbm`; `[minigbm:CrosGralloc4Utils.cc(458)]` | `logcat/20260213/logcat_20260213_051715.log:1333`, `:15779` |
| Content type support | `HWComposer: getSupportedContentTypes failed for display ...: Unsupported (8)` | `logcat/20260213/logcat_20260213_051715.log:1876` |

### Display Health

| Pattern | Debloated, for each file | Factory Reset, for each file |
|---|---|---|
| `getSupportedContentTypes` (tag `HWComposer`, level E) | 12, 13, 13, 12, 10, 10, 14, 13 | 10, 0, 0, 0, 3, 2, 9, 1, 1 |
| `Failed to convert descriptor by convertToDrmFormat` | 11, 20, 22, 11, 11, 88, 0, 42 | 29, 0, 0, 0, 30, 0, 35, 0, 11 |
| `wide gamut` (`Device claims wide gamut support, cannot find matching config`) | 0 in all 8 files | 10, 0, 0, 0, 3, 2, 8, 1, 1 |
| `gpu hang`, `i915.*(error|reset)`, `GPU.*(throttl|error)` (no case, without the `LibBpfLoader` line) | 0 in all 8 files | 0 in all 9 files |

The 10 `wide gamut` lines in `181803` are from 10 processes: `com.android.car.settings`, `com.gm.updater`, `com.android.car.developeroptions`, `com.gm.hmi.radio`, `com.gm.hmi.trailer`, `com.gm.homescreen:clock`, `com.gm.hmi.settings`, `com.gm.hmi.connection`, `com.gm.camera`, `com.gm.hmi.hvac`. The first line is 37509.

### MediaCodec / Intel VPU

| Metric | Debloated | Factory Reset |
|---|---|---|
| Decoder | `CARLINK: [ADAPTR] [H264_RENDERER] Using decoder: OMX.Intel.hw_vd.h264` (`logcat/20260213/logcat_20260213_051715.log:47210`) | `MediaCodec: [OMX.Intel.hw_vd.h264]` from pid 3440 (`logcat/20260213/logcat_20260213_181803.log:115698`) |
| Middleware | CarLink (`zeno.carlink`) | tag `CinemoMediaEngine` in pid 3440 (`logcat/20260213/logcat_20260213_181803.log:106867`) |
| Lines `Requesting keyframe after codec reset`, for each file | 3, 4, 3, 2, 6, 14, 17, 11 | 0 in all 9 files |
| Lines `CodecException|MediaCodec.*[eE]rror|ACodec.*[eE]rror|signalError|OMX.*EventError`, for each file | 0, 0, 0, 0, 0, 4, 383, 0 | 0 in all 9 files |
| Lines `UnsupportedIndex`, for each file | 30, 38, 30, 28, 35, 50, 102, 48 | 4, 0, 0, 0, 4, 0, 26, 0, 2 |

- The 4 lines in `210703` include `ACodec: OMX/mediaserver died, signalling error!` and `signalError(omxError 0x8000100d, internalError -32)` (lines 431373 and 431374).
- CarLink then logs `[VIDEO_CODEC] ERROR: android.media.MediaCodec.error_1101` (line 431440).
- The 383 lines in `214558` are `MediaCodec: nativeWindowConnect returned an error: Invalid argument`.

## 8. USB Subsystem

### USB Events

| Metric | Debloated, for each file | Factory Reset, for each file |
|---|---|---|
| Lines that contain `usb` (no case) | 31,042; 22,853; 119,623; 103,708; 6,292; 51,892; 9,499; 111,947 | 6,918; 348; 51; 775; 681; 2,776; 14,092; 16,472; 6,588 |
| Tag with the most such lines | `CARLINK` in all 8 files (78,438 in `051715`) | `BinderAdapter` in `181803` (5,685) |
| Lines `CARLINK: [USB] [USB] Device detached broadcast received` | 1, 1, 1, 1, 3, 4, 25, 49 | 0 in all 9 files |
| Lines `Reconnection failed: StandaloneCoroutine was cancelled` | 0, 1, 0, 0, 2, 3, 1, 7 | 0 in all 9 files |

### USB Errors (Both States)

| Error line | Debloated, for each file | Factory Reset, for each file |
|---|---|---|
| `UsbDeviceManager: failed to write to /sys/class/android_usb/android0/f_rndis/ethaddr` | 1 in each of the 8 files | 1, 0, 0, 0, 1, 1, 1, 1, 1 |
| `android.hardware.usb@1.0-service: Failed to open /sys/class/dual_role_usb` | 2 in each of the 8 files | 0, 0, 0, 0, 0, 0, 2, 0, 0 |
| `UsbPortManager: port status enquiry failed` | 1 in each of the 8 files | 1, 0, 0, 0, 1, 1, 1, 1, 1 |

Evidence: `logcat/20260213/logcat_20260213_051715.log:10726`, `:10757`, `:11774`; `logcat/20260213/logcat_20260213_181803.log:2930`, `:3843`; `logcat/20260214/logcat_20260214_052950.log:19111`.

## 9. Logcat Infrastructure

### Buffer Configuration

Pattern: event `sysui_multi_action` with `select_logd_size,1089,<bytes>`.

| Phase | Files | logd buffer size | Evidence |
|---|---|---|---|
| Debloated | all 8 files (14 lines) | 8388608 | `logcat/20260213/logcat_20260213_051715.log:38090` |
| Factory Reset, 02-13 | `181803`, `185210`, `185232`, `185251`, `195213`, `195302` | 1048576 | `logcat/20260213/logcat_20260213_181803.log:57918` (18:17:47.885), `logcat/20260213/logcat_20260213_195302.log:484968` (20:01:40.634) |
| Factory Reset, 02-14 | `052950`, `053807`, `055035` | 8388608 | `logcat/20260214/logcat_20260214_052950.log:59341` (05:29:31.827) |

The captures `185210`, `185232` and `185251` start at 18:52:10, 18:52:32 and 18:52:51. Their First timestamp is 18:13:22.039, thus their Lines/s values are 44.8, 25.7 and 71.4.

### Chatty / Rate Limit

The pattern `chatty` has 0 lines in all 17 logcat files.

### Log Throughput

| Phase | Total lines / sum of durations | Average of the Lines/s values | Range of the Lines/s values |
|---|---|---|---|
| Debloated | 303.3 | 312.9 | 202.8–391.5 |
| Factory Reset | 373.6 | 434.1 | 25.7–1,018.9 |

### Log Level Distribution

The table uses the lines in the `threadtime` format from all files of each phase.

| Level | Debloated, all files | Debloated, range for each file | Factory Reset, all files | Factory Reset, range for each file |
|---|---|---|---|---|
| V | 0 | 0 | 0 | 0 |
| D | 87.65% | 67.68–91.36% | 72.89% | 65.91–81.00% |
| I | 7.94% | 5.77–17.67% | 14.57% | 13.10–19.63% |
| W | 2.07% | 1.39–6.66% | 11.44% | 0.52–18.37% |
| E | 2.34% | 1.48–8.85% | 1.10% | 0.71–3.01% |
| F | 0 lines | 0 | 8 lines | 0–0.0007% |

- `051715` has D 91.36%, I 5.77%, W 1.39% and E 1.48%.
- `181803` has D 65.91%, I 14.78%, W 18.37%, E 0.94% and 4 F lines.
- The 8 F lines have the tag `/Cinemo/transport/AndroidTransport` (`logcat/20260213/logcat_20260213_181803.log:88181`, `:88182`, `:96413`, `:96414`; `logcat/20260214/logcat_20260214_052950.log:47687`, `:47688`, `:51046`, `:51047`).
- Each F line starts with `Create url from : android://bluetooth/wcp/` or `Create option from :`.

### Top 10 Noisiest Tags

Debloated, `logcat/20260213/logcat_20260213_051715.log`:

| Rank | Tag | Lines |
|---|---|---|
| 1 | MediaServiceProvider | 236,721 |
| 2 | CARLINK | 98,138 |
| 3 | BinderAdapter | 86,841 |
| 4 | MediaJson | 53,881 |
| 5 | SourceControllerSRep-567414773@fdfc79 | 43,561 |
| 6 | SRReceiverManager | 32,726 |
| 7 | ActivityManager | 29,541 |
| 8 | CARLINK_AUDIO_DEBUG | 23,545 |
| 9 | NotificationService | 21,972 |
| 10 | SystemListener | 21,785 |

Factory Reset, `logcat/20260213/logcat_20260213_181803.log`:

| Rank | Tag | Lines | Lines in `051715` |
|---|---|---|---|
| 1 | pulseaudio | 307,734 | 118 |
| 2 | VHAL-STATS | 168,785 | 0 |
| 3 | CPECallbackController | 87,653 | 0 |
| 4 | TunerCommon | 86,192 | 0 |
| 5 | CarPlay_RouteGuidanceManager | 84,963 | 0 |
| 6 | GnssLocationProvider | 63,434 | 1 |
| 7 | MediaServiceProvider | 63,329 | 236,721 |
| 8 | GM_LOCATION | 61,981 | 0 |
| 9 | SafetyCamera_VehicleProxy | 45,847 | 0 |
| 10 | BinderAdapter | 45,463 | 86,841 |

The 7 tags `pulseaudio`, `VHAL-STATS`, `CPECallbackController`, `TunerCommon`, `CarPlay_RouteGuidanceManager`, `GnssLocationProvider` and `GM_LOCATION` have a sum of 860,742 lines in `181803` and 119 lines in `051715`.

### Unique Tags and PIDs

The tag is the `threadtime` tag field without the spaces at the end.

| Metric | Debloated, for each file | Factory Reset, for each file |
|---|---|---|
| Unique tags | 1,692; 1,756; 1,756; 1,757; 1,699; 1,784; 1,810; 1,785 | 1,553; 385; 236; 524; 1,117; 991; 2,251; 849; 982 |
| Unique PIDs | 223, 224, 259, 256, 221, 288, 248, 292 | 194, 148, 139, 152, 167, 172, 280, 187, 205 |

- `051715` has 785 tags that are not in `181803`. `181803` has 553 tags that are not in `051715`.
- All 8 debloated files together have 646 tags that are not in the factory-reset files. All 9 factory-reset files together have 887 tags that are not in the debloated files.

## 10. Binder & IPC

| Pattern | Debloated, for each file | Factory Reset, for each file |
|---|---|---|
| `DCSM: Binder call failed` | 1 in each of the 8 files | 0, 0, 0, 0, 0, 0, 1, 0, 0 |
| `DeferredRebinder: Failed to bound to render service` | 11, 11, 11, 10, 11, 11, 11, 11 | 0 in all 9 files |
| `TransactionTooLarge` | 0 in all 8 files | 0 in all 9 files |
| `service_manager_slow` | 26, 30, 37, 41, 18, 23, 32, 28 | 75, 75, 75, 76, 54, 57, 57, 57, 60 |

- The `DCSM` line is a `java.lang.NullPointerException` for `gm.connection.IDeviceConnectionManager.getDCMState()`.
- The citations are `logcat/20260213/logcat_20260213_051715.log:16019` and `logcat/20260214/logcat_20260214_052950.log:26089`.
- In `051715`, the 11 `DeferredRebinder` lines are at lines 18190 to 30921 (pid 1597, one line each second).
- The line `E DeferredRebinder: Failed to rebind with cluster rendering service` (line 30922) and an `am_wtf` event (line 30923) follow them.

## 11. Google Services Footprint (Factory Reset Only)

| Pattern | `051715` (debloated) | `181803` (factory) | Factor | Debloated, for each file | Factory Reset, for each file |
|---|---|---|---|---|---|
| Play Store: `finsky\|vending` (no case) | 15 | 4,419 | 295 | 75, 15, 15, 15, 15, 15, 15, 15 | 4,419; 303; 216; 306; 1,410; 521; 3,256; 1,580; 460 |
| Google Maps: `com.google.android.apps.maps` | 9 | 773 | 86 | 9 in each of the 8 files | 773, 96, 91, 114, 313, 395, 367, 251, 279 |
| Google Play Services: `com.google.android.gms` | 133 | 5,258 | 40 | 72, 73, 94, 136, 112, 147, 120, 133 | 5,258; 621; 471; 707; 2,065; 3,087; 4,232; 3,000; 2,860 |

The debloated files have no `Start proc` line for these three packages (section 1).

## Unverified

- The name "Intel Atom x7" for the SoC is not in the corpus. This entry needs the `model name` line of `/proc/cpuinfo` from the head unit.
- The value "8 GiB LPDDR4" for the physical RAM is from `hardware/specs.md`. This entry needs the evidence of that document, because the corpus gives only `MemTotal`.
- The adapter model name "CPC200-CCPA" is not in the corpus. This entry needs a record that relates `"productType":"A15W"` to that model name.
- The corpus does not show the package condition (disabled or removed) of the 23 packages in the debloated unit. The script `gm_uninstall_apps.sh` does not list 11 of them: `com.google.android.gms`, `com.android.vending`, `com.google.android.apps.maps`, `com.gm.vac`, `com.gm.gmvoiceassistantproxy`, `com.gm.tbt.common`, `com.gm.updater`, `com.gm.setupwizard`, `com.gm.apimanager`, `com.gm.deviceinformation`, `com.gm.hmi.trailer`. This entry needs the output of `pm list packages -d` and `pm list packages -u` from the debloated unit on 2026-02-11 to 2026-02-13.
- The category names for the `oom_score_adj` values (for example "Visible process" for 200 and "Home" for 600) are not in the logs. This entry needs the `ProcessList` constants of this AAOS 12 build.
- The level names for `onTrimMemory` (RUNNING_MODERATE for 5, RUNNING_LOW for 10, RUNNING_CRITICAL for 15) are not in the logs. This entry needs the `ComponentCallbacks2` constants of this AAOS 12 build.
