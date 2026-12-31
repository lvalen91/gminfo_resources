# Video System Documentation

The platform is ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). This documentation does not cover the EV (470, Qualcomm).

## Document index

| Document | Content |
|---|---|
| [video_codecs.md](video_codecs.md) | Runtime-registered video codecs (profiles, ranks, limits, vendor fps tables) |
| [media_codecs.md](media_codecs.md) | Codec XML declarations and file hashes |
| [hardware_rendering.md](hardware_rendering.md) | GPU, Mesa/Vulkan libraries, HAL modules, init settings |
| [software_rendering.md](software_rendering.md) | Codec2 / OMX.google software codecs |
| [display_subsystem.md](display_subsystem.md) | Panel, display modes, SurfaceFlinger timing |
| [carplay_video_pipeline.md](carplay_video_pipeline.md) | Native CarPlay (CINEMO/NME) video path |
| [h264_nal_processing.md](h264_nal_processing.md) | NME H.264 decoder symbols |
| [cinemo_nme_framework.md](cinemo_nme_framework.md) | `libNme*.so` inventory |
| [pts_timing_strategies.md](pts_timing_strategies.md) | Adapter PTS design note (not firmware) |
| [../projection/carplay_vs_android_auto.md](../projection/carplay_vs_android_auto.md) | Projection path comparison |

## Quick reference

### Hardware

| Item | Value | Evidence |
|---|---|---|
| CPU (guest cpuinfo) | `IoT CPU 1.0`, family 6 model 92 stepping 10, 4 logical CPUs | `evidence/enumeration/Y181/enumeration_report.txt:6750-6756` |
| GPU name string | `Intel(R) HD Graphics 505 (APL 3)` | `/Volumes/Y181B_cleanroom/os/vendor/lib64/hw/vulkan.broxton.so` strings |
| Display | 2400x960, 60.001434 Hz, panel `DD134IA-01B` (CMN) | `evidence/enumeration/Y181/jun2026/raw/display_info.txt` |
| GLES | `ro.opengles.version=196610` (3.2) | `/Volumes/Y181B_cleanroom/os/vendor/build.prop:116` |
| Mesa | `Mesa 21.1.5 (git-4bdd81676b)` | `/Volumes/Y181B_cleanroom/os/vendor/lib64/dri/gallium_dri.so` strings |
| Vulkan | feature `android.hardware.vulkan.version` 4198400 (1.1.0) | `/Volumes/Y181B_cleanroom/os/vendor/etc/permissions/android.hardware.vulkan.version.xml:20` |

For the CPU SKU and frequency, see [hardware/specs.md](../hardware/specs.md).

### Video codec presence (runtime list)

The source is `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/codecs.txt`.

| Function | Hardware (Intel OMX) | Software |
|---|---|---|
| H.264 decode | `OMX.Intel.hw_vd.h264` (+`.secure`), ≤3840x2160, ≤40 Mbit/s | `c2.android.avc.decoder` ≤4080x4080, ≤48 Mbit/s |
| H.265 decode | `OMX.Intel.hw_vd.h265` (+`.secure`), ≤3840x2160, ≤40 Mbit/s | `c2.android.hevc.decoder` ≤4096x4096, ≤10 Mbit/s |
| VP8 decode | `OMX.Intel.hw_vd.vp8` ≤3840x2160 | `c2.android.vp8.decoder` ≤2048x2048, ≤40 Mbit/s |
| VP9 decode | `OMX.Intel.hw_vd.vp9` ≤3840x2160 | `c2.android.vp9.decoder` ≤2048x2048, ≤40 Mbit/s |
| AV1 decode | none | `c2.android.av1.decoder` ≤2048x2048, ≤120 Mbit/s |
| VC-1 decode | declared in `vendor/etc/media_codecs.xml`, not registered | none |
| MPEG-2 decode | none | `c2.android.mpeg2.decoder` declared `domain="tv"` (disabled), not registered |
| H.264 encode | `OMX.Intel.hw_ve.h264` 176x144-3840x2160, ≤40 Mbit/s | `c2.android.avc.encoder` ≤2048x2048, ≤12 Mbit/s |
| H.265 encode | `OMX.Intel.hw_ve.h265` 64x64-3840x2160, ≤40 Mbit/s | `c2.android.hevc.encoder` ≤512x512, ≤10 Mbit/s |
| Secure decode | H.264, H.265 (`feature-secure-playback = 1`) | none |

All Intel HW entries declare blocks-per-second 1-972000 and `performance-point-3840x2160` 60. The result of 972000 / 32400 blocks per 3840x2160 frame is 30 frames/s.

### CarPlay video pipeline (native)

```
Protocol string:   AirPlay/320.17.8            (libNmeCarPlay.so strings)
Decoder option:    OPTION_VIDEO_HARDWARE_DECODE=TRUE (GMCinemoManager; persist.hw.decoder.cp unset, default true)
First candidate:   NmeCodecGAVD                (libNmeVideoGAVD.so, AMediaCodec_createDecoderByType)
SW candidate:      NmeCodecNvdecSW             (libNmeVideoSW.so; added when video_software_decode is set or HW is cleared)
Advertised screen: maxFPS 30, 2400x960 minus status bar, left bar and CardView (CarPlayManager.registerDisplay)
Library:           libNmeCarPlay.so 1,060,128 B
Transport:         usb0 + IPv6 link-local      (/system/bin/carplay.sh)
```

For detail and evidence, see [carplay_video_pipeline.md](carplay_video_pipeline.md).

### Recommended Settings for Third-Party Apps

No test of projection or third-party encoder/decoder settings occurred on the unit. The [Unverified](#unverified) section lists candidate settings.

## Android Auto video path (static code)

| Item | Value | Evidence |
|---|---|---|
| AA receiver process | `com.gm.domain.server.delayed:GALService` (package `/system/priv-app/DelayedWKSApp/DelayedWKSApp.apk`); CarPlay host `:CarplayService` in the same package | `evidence/enumeration/Y181/apr2026/raw/processes.txt:256-257` |
| GAL protocol library | `GalReceiver` loads `libautoreceiver_jni.so`; NEEDED: libcrypto, libssl, liblog, libc++, libc, libm, libdl (no `libNme*`) | jadx DelayedWKSApp.apk `com.google.android.projection.protocol.GalReceiver` (`System.loadLibrary("autoreceiver_jni")`); `objdump -p /Volumes/Y181B_cleanroom/os/system/priv-app/DelayedWKSApp/lib/x86_64/libautoreceiver_jni.so` |
| Video decoder creation | `ProjectionRenderer.initializeCodec()`: `MediaCodec.createDecoderByType("video/avc")` when `persist.hw.decoder.aa` is true (default `true`); otherwise or on failure `MediaCodec.createByCodecName("OMX.google.h264.decoder")`; output to a Surface | jadx DelayedWKSApp.apk `com.google.android.projection.sink.video.ProjectionRenderer.initializeCodec` |
| `persist.hw.decoder.aa` | not set → default `true` path | grep over `/Volumes/Y181B_cleanroom/os/{system/build.prop,vendor/build.prop,product/etc/build.prop}` and `evidence/enumeration/Y181/apr2026/raw/all_properties.txt`: 0 hits |
| First `video/avc` decoder in static codec list | `OMX.Intel.hw_vd.h264` | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs.xml:91` |
| CINEMO in GAL code | none: no `com.cinemo` import under `com.gm.server.gal` or `com.google.android.projection`; `com.cinemo.sdk.CinemoJNI` is used by `com.gm.server.carplay.*` | jadx DelayedWKSApp.apk, `grep -rl com.cinemo` |
| `libNmeVideoGAVD.so` | CINEMO codec component: NDK `AMediaCodec` wrapper (NEEDED `libmediandk.so`; imports `AMediaCodec_*`); registered in the `libNmeBaseClasses.so` class registry (`NmeCodecGAVD` → `create_dll NmeVideoGAVD`) and selected by `libNmeVideo.so` for the CarPlay player when `video_hardware_decode` is non-zero ([carplay_video_pipeline.md](carplay_video_pipeline.md#decoder-selection-static-code)). The presence of this file does not show use by Android Auto | `objdump -p` / `strings -a /Volumes/Y181B_cleanroom/os/system/lib64/libNmeVideoGAVD.so`; `strings -a .../libNmeBaseClasses.so`; `grep -rl -a libNmeVideoGAVD` over the image: only the file itself |
| Decoder selected at runtime in an AA session | unknown (no AA session log in evidence roots) | — |

In the static code, Android Auto video uses the Java `MediaCodec` path in GALService, not CINEMO (see the rows above).

## System properties (`/Volumes/Y181B_cleanroom/os/vendor/build.prop:44,101,114-117`)

```properties
ro.board.platform=broxton
ro.hardware.type=automotive
ro.hardware.hwcomposer=broxton
ro.hardware.gralloc=broxton
ro.opengles.version=196610
ro.hardware.vulkan=broxton
```

`ro.hardware.hwcomposer=broxton` selects `vendor/lib64/hw/hwcomposer.broxton.so`. The HIDL service is `vendor/bin/hw/android.hardware.graphics.composer.intel@2.3-service`.

## Unverified

- The Android Auto runtime decoder is `OMX.Intel.hw_vd.h264` (code path proven: [Android Auto video path](#android-auto-video-path-static-code)). This item needs: an Android Auto session log.
- The third-party app gm_ccpa decodes HEVC 2400x960 with `OMX.Intel.hw_vd.h265`. This item needs: the 2026-11-12 retained `main` log (not in the evidence roots; `gmccpa_probe_20260909_225421/logcat_main.txt` has no HEVC decode).
- The stream size and frame rate that a stock CarPlay session negotiates (advertised screen: [carplay_video_pipeline.md](carplay_video_pipeline.md#advertised-carplay-screen-static-code)). This item needs: a stock CarPlay session logcat (`Resolution(WxH):` line of `CarPlayManager.registerDisplay`, NME `resolution %dx%d` line).
- The codec that a stock CarPlay session instantiates at runtime (`NmeCodecGAVD` through MediaCodec, or `NmeCodecNvdecSW`), and the MediaCodec component that it opens. This item needs: a stock CarPlay session logcat.
- Software decode at 1080p reaches 11-32 fps in practice. This item needs: an on-device decode test. Only vendor-declared `measured-frame-rate` ranges exist.
- Third-party settings: H.264 via `OMX.Intel.hw_vd.h264`, 1920x1080 or 2400x960, 30 fps, 5-15 Mbit/s, Main/High L4.0-4.1, NV12, SurfaceView for HWC overlay. This item needs: playback tests on the unit.
- GLES 3.2 geometry/tessellation shader support and the triple-buffered display. This item needs: runtime GL extension dump (`NUM_FRAMEBUFFER_SURFACE_BUFFERS=3` is evidenced in `enumeration_report.txt:6983`).
