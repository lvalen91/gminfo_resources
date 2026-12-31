# Runtime Observations

Platform: ICE, Intel Apollo Lake (gminfo3.7), AAOS 12 (API 32). This document does not cover the EV platform (470, Qualcomm).

## Contents

| Document | Content |
|---|---|
| [boot_timing.md](boot_timing.md) | VIP mute-hold reset timer and `adb reboot` path (static); boot timing datasets (unverified) |
| [memory_pressure.md](memory_pressure.md) | `MemTotal`, swap; LMK and streaming metrics (unverified) |
| [known_issues.md](known_issues.md) | SELinux mode, ECNR HAL declaration, MediaSession token constraint; log-derived issues (unverified) |

## Evidence status

| Dataset | Location |
|---|---|
| Live ADB enumerations (Y181) | `evidence/enumeration/Y181/`, `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/` |
| February 2026 logcat corpus (3.7 GB, 27 files), metrics (4.7 MB, 30 captures), CPC200 logs (45 MB) | not in evidence roots |
| Y181B gmlogger / `ghs.log` set, 2026-11-10..12 | not in evidence roots |

## Unverified

- February corpus: 12 FATAL EXCEPTION events (3 distinct bugs); 7,811 SELinux denials (CBC, RVC, SXM); 3,700% max thrashing (`com.gm.teenmode`); 513 LMK kills; CPC200 connection success 147/155 (94.8%) — needs: February corpus.
- Y181B 2026-11-10..12: 30 boots, 0 FATAL events, 25 LMK kills, 3596 `avc:` records, all `permissive=0` (194 kernel + 1055 `main` auditd + 2347 `events`) — needs: retained log set. [known_issues.md](known_issues.md) shows `getenforce` = Enforcing as separate evidence.
