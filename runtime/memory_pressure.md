# Memory Pressure

Platform: ICE, Intel Apollo Lake (gminfo3.7), AAOS 12 (API 32). This document does not cover the EV (470, Qualcomm).

## System memory

| Item | Value | Evidence |
|---|---|---|
| `MemTotal` | 5,663,432 kB (5530.7 MiB) | `evidence/enumeration/Y181/enumeration_report.txt:6855` |
| `SwapTotal` | 0 kB | `evidence/enumeration/Y181/enumeration_report.txt:6869` |
| gm_ccpa package `android.car.usb.handler` | userId 10123; UID 1010123 as user 10 | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/pkg_detail.txt:34` |

Physical DRAM, GHS guest grant and E820 data: [hardware/specs.md](../hardware/specs.md), [research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#7a3-guest-memory).

Debloat comparison: [analysis/debloat_vs_factory_analysis.md](../analysis/debloat_vs_factory_analysis.md). That analysis of the POTATO February corpus gives LMK kills per session of 35, 36, 30 (debloated) and 5, 6, 14 (factory). All other corpus files have 0 kill lines. No kill line names `zeno.carlink`. All 25 factory kill lines give the reason `low watermark is breached`. The debloated condition removes 36 process names. These names come from 23 packages and 1 other process, because many packages have more than one process each. The corpus size is 755.9 MB (debloated) and 1,013.0 MB (factory).

The docs cited above set the physical DRAM, the GHS guest grant, and the E820 usable figure. The values are: 8 GiB LPDDR4 (4× 2 GiB Micron MT53E512M32D2DS-053), GHS guest grant 7830 MiB + 34 MiB IPU window, ~362 MiB reserved below 4 GiB ([hardware/specs.md](../hardware/specs.md)). For the Y181B recovery export: E820 usable is 5743.55859375 MiB. The early boot log shows `Memory: 5638316K/5877304K available` (the second export shows 5638324K) ([GHS analysis](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#7a3-guest-memory)).

## Unverified

- Available memory at boot ~3.1 GB debloated vs ~2.5 GB factory; load average ~5-7 — needs: February metrics captures.
- LMK uses PSI monitors, `threshold_ms=100` for levels 1 and 2 — needs: logcat line `Using psi threshold_ms=100`.
- Y181B retained `main` (2026-11-11 18:11 → 2026-11-12 13:10): 25 `lowmemorykiller: Kill` lines (23 low watermark, 2 device not responding), oom_score_adj 975-999, victims `onetimeinitializer`, `configupdater`, `car.setupwizard`, Maps `server_recovery_process`, Templates Host, `com.gm.hmi.settings`; `MemAvailable` ~3.1 GB at uptime ~13 min — needs: retained log set and meminfo capture.
- gm_ccpa runs in process `android.car.usb.handler/u10a123` — needs: process listing cite.
- Debloat vs factory footprints: Google services ~443 MB; CarLink 76.6 MB idle / 127.2 MB peak / 38.6 MB post-trim, never LMK-killed; factory 8 ALSA underruns / 4 Davey! (worst 225 s) vs debloated 0 — needs: February corpus.
- Streaming profile (`zeno.carlink`, iPhone 18,4, iOS 26.4 beta 23E5207q, CarPlay 940.19.1): threads AudioPlayback RT1 nice −19 3.8%, USB-ReadLoop RT10 −10 5.7%, H264-Feeder 16 −4 3.8%, MediaCodec_loop RT10 −10 1.9%, CodecLooper 4 −16 1.9%; 58 MB PSS / 178 MB RSS, oom_adj 0, 33-39 threads; AudioFlinger `bus0_media_out` write latency avg 69.6 ms (std 3.0, min 57.4, max 118.5); CPU system_server 51%, pulseaudio 21%, surfaceflinger 16%, avb_streamhandler 14%; 147/155 connections (94.8%), ~4 s connect, ~75 ms video latency, CPU 31-33 °C — needs: February metrics captures.
- Crash analysis: 12 FATAL EXCEPTION (configupdater PendingIntent FLAG_IMMUTABLE ×8; `zeno.carlink` `setSessionToken` double-set ×2; Templates Host `ForegroundServiceStartNotAllowedException` ×2) — needs: February corpus.
