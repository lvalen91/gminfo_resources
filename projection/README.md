# Projection Systems

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). EV (470, Qualcomm) not covered.

## Documents

| Document | Content |
|---|---|
| [carplay_vs_android_auto.md](carplay_vs_android_auto.md) | Native CarPlay, CPC200 adapter path and Android Auto: libraries, codecs, certificates, GIS-337/GIS-513 calibrations |
| [cluster_navigation.md](cluster_navigation.md) | Turn-by-turn data paths to the instrument cluster |
| [cluster_maneuver_mapping.md](cluster_maneuver_mapping.md) | Maneuver-type mapping tables (external-source design note) |
| [cpc200_integration.md](cpc200_integration.md) | Redirect stub to `CPC200-CCPA_resources` |

## Quick Comparison

| Aspect | CarPlay (native) | CarPlay (via CPC200) | Android Auto |
|---|---|---|---|
| Framework | CINEMO/NME (`libNme*.so`, 27 files, 20,390,008 B = 19.45 MiB) | third-party app, MediaCodec | GALService (`DelayedWKSApp.apk`), `libautoreceiver_jni.so`; no CINEMO ([../video/README.md](../video/README.md#android-auto-video-path-static-code)) |
| Video decoder | hardware decode requested by default (`persist.hw.decoder.cp` default true → `Cinemo.OPTION_VIDEO_HARDWARE_DECODE` `"TRUE"`); `libNmeVideo.so` lists `NmeCodecGAVD` (MediaCodec, `libNmeVideoGAVD.so`) ahead of `NmeCodecNvdecSW` (`libNmeVideoSW.so`); runtime codec unknown ([../video/carplay_video_pipeline.md](../video/carplay_video_pipeline.md#decoder-selection-static-code)) | unverified | `MediaCodec.createDecoderByType("video/avc")` (static code); runtime component unknown |
| Protocol string | `AirPlay/320.17.8` (`libNmeCarPlay.so`) | CPC200 USB protocol | AAP |
| Transport | `usb0` NCM + IPv6 link-local (`carplay.sh`); gadget VID 0x0451 PID 0xD101 (`init.carplay.rc`) | USB VID 0x1314 PID 0x1521 (unverified) | unknown |
| Audio libraries | `libNmeAudioAAC.so`, `libNmeAudioDevice.so` | — | — |

Evidence per row: [carplay_vs_android_auto.md](carplay_vs_android_auto.md), [../video/cinemo_nme_framework.md](../video/cinemo_nme_framework.md).

## Unverified

- The native CarPlay resolution is 1416x842 @ 30 fps windowed — needs: capture cited by `hardware/specs.md` §6 or NME log.
- The CPC200 path decodes with `OMX.Intel.hw_vd.h264` at 2400x960 @ 30 fps fullscreen. It uses AudioFlinger direct audio. The adapter handles MFi — needs: February 2026 CPC200 rig logs.
- The Android Auto runtime decoder is `OMX.Intel.hw_vd.h264` (MediaCodec code path proven: [../video/README.md](../video/README.md#android-auto-video-path-static-code)). The transport is USB AOA and Wi-Fi. Google certificate authentication and resolution negotiation also apply — needs: Android Auto session log.
- Bench radio runs gm_ccpa (package `android.car.usb.handler`, CarPlay-only) with wireless CarPlay via OCBM box (`ocbmd`). It uses HEVC 2400x960 via `OMX.Intel.hw_vd.h265`, AAC-LC 48 kHz playback, and a 16 kHz mono `VOICE_COMMUNICATION` uplink. The "Android Auto" label in the GM media-source list is `GALMediaBrowserService` — needs: 2026-11-12 retained `main` log (not in evidence roots).
