# CPC200-CCPA Adapter — moved

Adapter documentation (Carlinkit A15W / CPC200-CCPA) is at https://github.com/lvalen91/CPC200-CCPA_resources. The hardware revisions WR2C and WN16 are in `documentation/01_Firmware_Architecture/hardware_revisions.md` of that repo.

Head-unit-side topics:

| Topic | Location |
|---|---|
| Streaming session resource profile | [../runtime/memory_pressure.md](../runtime/memory_pressure.md) |
| MediaSession token crash | [../runtime/known_issues.md](../runtime/known_issues.md) |
| Adapter AAC stream identifiers | [../audio/carplay_audio_pipeline.md](../audio/carplay_audio_pipeline.md) |
| VC-1 `video/x-ms-wmv` registration | [../video/video_codecs.md](../video/video_codecs.md#vc-1) |
| PTS handling, native-vs-adapter comparison | [../video/pts_timing_strategies.md](../video/pts_timing_strategies.md), [carplay_vs_android_auto.md](carplay_vs_android_auto.md) |

## Unverified

- These items are unverified: adapter firmware versions `2025.10.15.1127CAY` (Feb 2026 sessions) and `2025.12.29.1746CAY`; iMX6UL kernel; NXP IW416 WLAN; USB VID/PID 0x1314/0x1521. Adapter captures (external repo) are necessary to verify them.
