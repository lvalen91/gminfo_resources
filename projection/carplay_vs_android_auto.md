# CarPlay vs Android Auto

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). This document does not cover the EV platform (470, Qualcomm).

Paths compared: native CarPlay (CINEMO/NME), CarPlay via CPC200-CCPA adapter (third-party app `zeno.carlink`), Android Auto. Adapter internals: separate repo `CPC200-CCPA_resources`. Quick table: [README.md § Quick Comparison](README.md#quick-comparison).

`NvdecSW` / "NVDEC" = CINEMO symbol names for its software H.264 decoder (`libNmeVideoSW.so`); see [../video/carplay_video_pipeline.md](../video/carplay_video_pipeline.md).

## Video pipeline comparison

### CarPlay video (native)

```
iPhone → usb0 (NCM, IPv6 link-local) → AirPlay → libNmeCarPlay.so
       → libNmeVideo.so codec list: NmeCodecGAVD (MediaCodec, libNmeVideoGAVD.so), then NmeCodecNvdecSW (libNmeVideoSW.so)
       → libNmeVideoRenderer.so (VMR)
       → ANativeWindow + EGL (libNmeVideoDevice.so) → SurfaceFlinger → panel
```

Decoder selection (static code): the CarPlay service requests hardware decode by default.
`SystemProperties.getBoolean("persist.hw.decoder.cp", true)` sets
`Cinemo.OPTION_VIDEO_HARDWARE_DECODE` = `"TRUE"` (jadx of
`system/priv-app/DelayedWKSApp/DelayedWKSApp.apk`, SHA-256
`8a4fd60db9d0cb7e7cd0037d2f4059cb78bf3d0d8b9577833728430f3e78cfb9`, classes
`com.gm.server.carplay.service.internals.GMCinemoManager`, `PlayerManager.startPlayer()`). The
unit does not set the property (0 hits for `hw.decoder` in
`evidence/enumeration/Y181/{raw,apr2026/raw,jun2026/raw}/all_properties.txt`). `libNmeVideo.so`
lists `NmeCodecGAVD` ahead of `NmeCodecNvdecSW` (function at VA 0x116b0). Detail:
[../video/carplay_video_pipeline.md](../video/carplay_video_pipeline.md#decoder-selection-static-code).
No stock CarPlay session capture exists, so the codec used in a running session is unknown. The default
of `video_software_decode` is unknown. So whether `NmeCodecNvdecSW` is in the stock candidate
list is also unknown.

Library strings and sizes: [../video/carplay_video_pipeline.md](../video/carplay_video_pipeline.md). `libNmeVideoSW.so` entry points `H264Create`, `H264DeliverAnnexB`, `H264Free`; source paths `vrbsp.cpp`, `vrbsp_sequence.cpp` (`libNmeVideoSW.so` strings). Keyframe request symbol `AirPlayReceiverSessionForceKeyFrame` (`libNmeCarPlay.so`).

### CarPlay video (via CPC200-CCPA adapter)

The evidence roots hold no capture of adapter-side behavior or host measurements from the February 2026 CPC200 + `zeno.carlink` rig. See [Unverified](#unverified).

### Android Auto video

Decoder path (static code): GALService `ProjectionRenderer.initializeCodec()` calls
`MediaCodec.createDecoderByType("video/avc")` (fallback `OMX.google.h264.decoder`). GAL code
has no CINEMO reference. Detail and evidence:
[../video/README.md](../video/README.md#android-auto-video-path-static-code). The decoder
selected at runtime is unknown (no Android Auto session capture in the evidence roots).

## Video codec availability

Runtime HW decoders (live codec list `GM_research/.../gmccpa_probe_20260909_225421/codecs.txt`):

| Codec | Component | Size | Profiles (runtime) |
|---|---|---|---|
| H.264 | `OMX.Intel.hw_vd.h264` | 64x64-3840x2160 | Baseline, CB, Main, Extended, High, CH @ 5.1 |
| H.265 | `OMX.Intel.hw_vd.h265` | 64x64-3840x2160 | Main, Main10 @ Main 5.1 |
| VP8 | `OMX.Intel.hw_vd.vp8` | 64x64-3840x2160 | Main / V0 |
| VP9 | `OMX.Intel.hw_vd.vp9` | 64x64-3840x2160 | 0 / 5.2 |

The declared blocks-per-second of 1-972000 limits 3840x2160 to 30 frames/s (972000 / 32400).
Detail: [../video/video_codecs.md](../video/video_codecs.md).

`libNmeVideoSW.so` (661,016 B) is the CINEMO software decoder library. It decodes H.264 only
(`F_VIDEO_H264*SW` UUID string). It is second in the `libNmeVideo.so` codec list, after the
MediaCodec path `NmeCodecGAVD`
([../video/carplay_video_pipeline.md](../video/carplay_video_pipeline.md#decoder-selection-static-code)).

## Android Auto resolution configuration

### Display

Panel 2400×960 (2.5:1), 60.001434 Hz, density 200 (1.25), 192.911 × 193.523 dpi, `DD134IA-01B` (CMN), manufactured week 36 2020 (`evidence/enumeration/Y181/jun2026/raw/display_info.txt:26`). Owning reference: `hardware/specs.md` §6.

### Configuration search result

The Y181B image has no Android Auto video or UI resolution configuration file under
`/vendor/etc/`, `/system/etc/`, or `/product/etc/`, and no resolution calibration in the
GIS-646 CalDef database. Present: `/system/etc/security/androidauto/` (certificates),
`/system/system_ext/app/AndroidAutoIMEPrebuilt`, `/system/app/GMGALSrc/GMGAL.apk`
(39,886,105 B).

Binder services (live, `evidence/enumeration/Y181/jun2026/raw/service_list.txt`):

```
:60 com.gm.phoneprojection.service.BINDER: [gm.phoneprojection.IPhoneProjectionService]
:68 com.gm.server.screenprojection.RDMSADBHandler: [gm.connection.IRDMSADBHandler]
```

AAP video-resolution enumeration (external protocol definition, `android-auto` 0.3.8 crate
`protobuf/Wifi.proto`, https://docs.rs/crate/android-auto/latest/source/protobuf/Wifi.proto):
`video_resolution` enum `NONE=0, _480p=1, _720p=2, _1080p=3, _1440p=4` (plus portrait variants),
`video_fps` `NONE=0, _30=1, _60=2`, plus `margin_width`, `margin_height`, `dpi`. That definition
has no 2400×960 enum value.

| Standard AA resolution | Aspect |
|---|---|
| 800×480 | 1.67:1 |
| 1280×720 | 1.78:1 |
| 1920×1080 | 1.78:1 |
| Panel 2400×960 | 2.5:1 |

## Audio pipeline comparison

### CarPlay audio (native)

`libNmeCarPlay.so` strings: `NmeCarPlayAudioDecoderConfigAAC`, `NmeCarPlayAudioDecoderConfigAACELD`, `NmeCarPlayAudioDecoderConfigOpus`; `libNmeAudioAAC.so` (329,776 B), `libNmeAudioDevice.so` (474,712 B) present in `/system/lib64`.

Bus configuration: 8 output bus devices at 48000 Hz, 2 ch (`evidence/enumeration/Y181/apr2026/raw/car_service.txt:419-513`, `48000 2 2` ×8). Canonical per-bus table: `audio/audio_subsystem.md`.

| Audio type | Bus |
|---|---|
| Media | bus0_media_out |
| Navigation | bus1_navigation_out |
| Voice command | bus2_voice_command_out |
| Phone call | bus4_call_out |
| Notification | bus6_notification_out |

CarPlay telephony SCD files (`/Volumes/Y181B_cleanroom/os/vendor/etc/scd/`):

```
SSE_HF_GM_INFO3_CarPlayFT_SWB.scd
SSE_HF_GM_INFO3_CarPlayFT_SWB_48khz_DL.scd
SSE_HF_GM_INFO3_CarPlayTelNB.scd
SSE_HF_GM_INFO3_CarPlayTelNB_48khz_DL.scd
SSE_HF_GM_INFO3_CarPlayTelWB.scd
SSE_HF_GM_INFO3_CarPlayTelWB_48khz_DL.scd
SSE_HF_GM_INFO3_WiFi_CarPlayFT_SWB_48khz_DL.scd
SSE_HF_GM_INFO3_WiFi_CarPlayTelNB.scd
SSE_HF_GM_INFO3_WiFi_CarPlayTelNB_48khz_DL.scd
SSE_HF_GM_INFO3_WiFi_CarPlayTelSWB.scd
SSE_HF_GM_INFO3_WiFi_CarPlayTelWB.scd
SSE_HF_GM_INFO3_WiFi_CarPlayTelWB_48khz_DL.scd
```

SCD sample rates (`/Volumes/Y181B_cleanroom/os/vendor/etc/sse.xml:4-159`): NB scenarios 8000
Hz, WB 16000 Hz, FT / SWB 24000 Hz, `*_48khz_DL` files 48000 Hz (`DirectionType` 1). The Android
Auto telephony scenario `ECNR_SCENARIO_AA_BT_WB` uses `SSE_HF_GM_INFO3_GoogleAutoTelWB.scd` at
16000 Hz in both directions (`sse.xml:124-135`). The Harman source `SOURCE_VOICE_CALL` (stream
name `AA_VOICE_CALL`, priority `BT_Call`) is on `bus7_bt_dnlink_in`
(`vendor/etc/audioConfigurations.xml:180-195`).

## Protocol comparison

### CarPlay (native)

| Aspect | Value | Evidence |
|---|---|---|
| Protocol string | `AirPlay/320.17.8` | `libNmeCarPlay.so` strings |
| Service discovery | `_airplay._tcp.` | `libNmeCarPlay.so` strings |
| Wired transport | `usb0` + `fe80::/64` route, table `local_network` | `/system/bin/carplay.sh` |
| USB gadget | `ffs.iAPClient` + `ncm.usb0`, VID 0x0451 PID 0xD101 | `init.carplay.rc` (see [../analysis/platform_faq.md](../analysis/platform_faq.md)) |

| Library | Bytes |
|---|---|
| `libNmeCarPlay.so` | 1,060,128 (1.01 MiB) |
| `libNmeIAP.so` | 3,001,488 (2.86 MiB) |
| `libNmeAppleAuth.so` | 80,392 (78.5 KiB) |

### Android Auto

| Aspect | Value | Evidence |
|---|---|---|
| GM GAL APK | `/system/app/GMGALSrc/GMGAL.apk` | Y181B image |
| `android.car.usb.handler` on the bench Y181B | gm_ccpa (classes `zeno.gmccpa.*`), userId 10123, UID 1010123 as user 10 | `GM_research/.../gmccpa_probe_20260909_225421/pkg_detail.txt:34` |

Certificates (`/Volumes/Y181B_cleanroom/os/system/etc/security/androidauto/`, `ls -l`):

```
a1467e3a.0           1285 B
a1467e3a_nxp.0       1285 B
dc3d1471.0           3837 B
dc3d1471_nxp.0       4387 B
privatecert.txt      1704 B
privatecert_nxp.txt  1704 B
```

## Feature calibrations

Source: `reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/caldefs/` (tracked in git; copies in `tools/calibration_toolkit/data/caldefs/`). Values are the CalDef default `<Value>`; vehicle overrides not included.

### GIS-337 (`GIS337_ConsumerDeviceProjection.caldef`)

| Calibration | Line | Type | Default |
|---|---|---|---|
| `Android_Auto_VEC_Whitelist` | 46 | StringArray | — |
| `Apple_CarPlay_Location` | 205 | Boolean | true |
| `AndroidAuto_enableWireless` | 219 | Boolean | false |
| `Apple_CarPlay_enableWireless` | 239 | Boolean | false |
| `Apple_CarPlay_touchFidelity` | 259 | Enumeration | 1 |
| `Apple_CarPlay_softKeypad` | 280 | Boolean | false |
| `Apple_CarPlay_softKeyboard` | 300 | Boolean | true |
| `Apple_CarPlay_nonMusicLists` | 320 | Boolean | true |
| `Apple_CarPlay_MusicLists` | 340 | Boolean | true |
| `Apple_CarPlay_japanMaps` | 360 | Boolean | false |
| `Android_Auto_no_video_playback` | 380 | Boolean | true |
| `Android_Auto_no_text_input` | 400 | Boolean | true |
| `Android_Auto_no_voice_input` | 420 | Boolean | false |
| `Android_Auto_no_setup_config` | 440 | Boolean | true |
| `Android_Auto_limit_disp_msg_length` | 460 | Boolean | true |

### GIS-513 (`GIS513_DeviceProjection.caldef`)

| Calibration | Line | Default |
|---|---|---|
| `ENABLE_APPLICATIONBAIDU_CARLIFE` | 34 | false |
| `Enable_Application_MirrorLink` | 54 | false |
| `Enable_mirrorlink_Notification` | 80 | false |
| `Default_mirrorlink_notification_setting` | 100 | false |
| `Enable_Application_Apple_Carplay` | 126 | true |
| `Enable_application_google_Automotive_link` | 146 | true |

## Architecture summary (native CarPlay)

| Layer | Component | Size (B) |
|---|---|---|
| APK | `/system/app/GMCarPlaySrc/GMCarPlay.apk` | 36,297,336 (34.6 MiB) |
| Protocol | `libNmeCarPlay.so`, `libNmeIAP.so` | 1,060,128; 3,001,488 |
| Codec | `libNmeVideoGAVD.so` (MediaCodec, requested by default), `libNmeVideoSW.so`, `libNmeAudioAAC.so` | —; 661,016; 329,776 |
| Base | `libNmeBaseClasses.so` | 5,046,008 (4.81 MiB) |

27 `libNme*.so` total 20,390,008 B (19.45 MiB): [../video/cinemo_nme_framework.md](../video/cinemo_nme_framework.md).

## Unverified

- Native CarPlay renders 1416x842 @ 30 fps windowed; HU reports fps=60 — needs: capture cited by `hardware/specs.md` §6 or NME log of negotiated size/rate.
- Codec instantiated in a stock CarPlay session (`NmeCodecGAVD` / `OMX.Intel.hw_vd.h264` vs `NmeCodecNvdecSW`) — needs: stock CarPlay session log.
- Default of `INmeOptions::video_software_decode()` — needs: decompile of the INmeOptions implementation.
- CPC200 path: adapter terminates AirPlay/iAP2, decodes AAC to PCM, passes H.264 with a 36-byte header (20 B video header + framing) over USB bulk VID 0x1314 PID 0x1521; host decodes with `OMX.Intel.hw_vd.h264` color format 256 at 2400x960 @ 30 fps; High (100) L5.0; 1.2-5.3 Mbit/s; SPS 25 B / PPS 8 B; PTS at header offset 12 (ms LE); ~248 ms first-packet-to-first-frame; ~30 ms decode latency; zero drops — needs: February 2026 CPC200 rig logs (external, `CPC200-CCPA_resources`).
- CPC200 adapter strips AirPlay SEI; WebRTC AEC/NS/AGC on adapter; adapter downlink 48 kHz stereo media / 16 kHz mono Siri — needs: adapter firmware analysis or captures.
- Android Auto runtime decoder `OMX.Intel.hw_vd.h264` (MediaCodec code path proven: [../video/README.md](../video/README.md#android-auto-video-path-static-code)); use of `CarService`, `CarAudioService`, `media_projection`, `companiondevice`; AA error recovery via `MediaCodec.Callback.onError()` — needs: an Android Auto session log.
- `com.gm.hmi.androidauto` with `ui.activities.AndroidAutoProjectionActivity`; wired AA via AOA `accessoryAttached()` not gated by `config_UsbDeviceConnectionHandling_component` — needs: decompile output cited by file/line (`com.gm.hmi.androidauto` not found in the apr2026 package list or Y181B app directories).
- `com.google.android.embedded.projection` referenced and holds AA resolution config — needs: package listing / APK extraction.
- AAP negotiation details beyond the enum (phone accepts HU-offered indices only; `InputChannel.TouchConfig` independent of video; widescreen mode from AA 4.1 via GAS opt-in; ZLink/Crankshaft #403 behaviour) — needs: protocol capture on this unit; external sources only.
- Consequences of missing AA config (default 720p/1080p, touch misalignment, letterboxing) — needs: Android Auto session on the unit.
- Log label "Android Auto" in Y181B gmlogger belongs to `GM GALMediaBrowserService`, not an AA session — needs: the 2026-11-12 gmlogger capture (not in evidence roots).
- CarPlay codecs AAC-LC 44.1/48 kHz, AAC-ELD 16/24 kHz, Opus 8-48 kHz, PCM; uplink AEC/NS/AGC in Harman HAL then AAC-ELD/Opus encode — needs: NME session log or decompilation.
- Siri source rate 16-48 kHz, phone call 8-16 kHz — needs: call/Siri session capture.
- Android Auto audio codecs (AAC, MP3, Opus, Vorbis, FLAC, AMR, G.711) used for AA; SCD loaded during an AA call — needs: AA session log.
- Wireless CarPlay transport Wi-Fi + Bluetooth pairing; FairPlay (AES-128) encryption; AA wireless Wi-Fi Direct + BT; AA SSL/TLS; Google certificate authentication — needs: session captures or binary analysis.
- Decode latency (native 10-15 ms, CPC200 ~30 ms, AA ~5 ms), audio latency (50-90 / 50-90 / 40-60 ms), memory usage (85-100 / 50-60 / 50-60 MB) — needs: on-device measurement.
- gm_ccpa via OCBM box decodes HEVC 2400x960 with `OMX.Intel.hw_vd.h265`, AAC-LC 48 kHz playback — needs: 2026-11-12 retained `main` log (not in evidence roots).
- gm_ccpa traffic is CarPlay (`_airplay`/`_carplay-ctrl`, iAP); media label "GM CCPA" — needs: capture cited by line.
