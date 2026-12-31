# CarPlay Video Pipeline

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). EV (470, Qualcomm) not covered.

Scope: stock GM CarPlay through Harman CINEMO/NME libraries. The sources are static analysis of `/Volumes/Y181B_cleanroom/os/system/lib64/libNme*.so` (`strings`, disassembly) and `DelayedWKSApp.apk` (jadx), plus live ADB captures in `evidence/enumeration/Y181/`. The same tree is under `/os` in `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y181B/mountables/Y181B_cleanroom.img` (ext4, volume name `Y181B_cleanroom`).

`NvdecSW`, `Cinemo/nvdec/H264DEC`, `NmeCreateCodecNvdecSW` and `NvdecError_*` are symbol/module names inside `libNmeVideoSW.so`. The unit has no NVIDIA hardware (GPU string `Intel(R) HD Graphics 505 (APL 3)`, `vendor/lib64/hw/vulkan.broxton.so`).

## Library chain

Sizes: `ls -l /Volumes/Y181B_cleanroom/os/system/lib64/`. Strings: `strings -a` of the named library.

| Stage | Library | Size (B) | Strings present |
|---|---|---|---|
| AirPlay receiver | `libNmeCarPlay.so` | 1,060,128 (1.01 MiB) | `AirPlay/320.17.8`; `_airplay._tcp.`; `AirPlayReceiverServer`; `AirPlayReceiverSessionScreen`; `AirPlayReceiverSessionForceKeyFrame`; `OnFrame() invalid nalu_size`; `OnFrame() corrupt video data`; `OnFrame() received video frame: %d (nalu_size:%u, header_len:%d)`; `OnFrame() -> syncframe`; `OnFrame() append of data failed`; source path `NmeCarPlay/r14/src/NmeCarPlayVideo.cpp` |
| Video codec abstraction | `libNmeVideo.so` | 123,680 (120.8 KiB) | options `video_hardware_decode`, `video_software_decode`, `video_max_h264_level`, `video_extra_surfaces`, `video_frame_drop_threshold`; `SwitchClock`; `OnClockChange`; `OnSurface() - discard surface with no PTS!`; `non-monotonic video timestamps %T-%T -> %T-%T` |
| H.264 decoder through MediaCodec (`NmeCodecGAVD`) | `libNmeVideoGAVD.so` | 210,864 (205.9 KiB) | RTTI `NmeCodecNvdecGAVD`; import `AMediaCodec_createDecoderByType`; `video/avc`; `is-zero-display-delay`; `Cinemo/nvdechw/H264HWDEC`; `Cinemo/nvdechw/vutilities/GAVD`; source paths `NmeLibs/NvdecHW/vdec/vdec264.cpp`, `vrbsp_sequence.cpp`, `vrbsp.cpp`, `vdpb.cpp` |
| SW H.264 decoder (`NmeCodecNvdecSW`) | `libNmeVideoSW.so` | 661,016 (645.5 KiB) | `abce2648-0ba7-11ea-8d71-362b9e155667#F_VIDEO_H264*SW`; `Cinemo/nvdec/H264DEC`; `Cinemo/NmeVideo/Codec/NvdecSW`; `NmeCreateCodecNvdecSW`; `H264Create`; `H264DeliverAnnexB`; `H264Free`; `FinishCurrentFrame`; `OnSurfaceAllocate() returned %e, using decoder allocation`; source paths `NmeLibs/Nvdec/vdec/vdec264.cpp`, `vrbsp_sequence.cpp`, `vrbsp.cpp` |
| Surface / EGL | `libNmeVideoDevice.so` | 406,456 (396.9 KiB) | `NmeCreateDeviceANW`; `NmeCreateSwapChain`; `ANativeWindow_fromSurface`; `eglCreateWindowSurface`; `eglCreatePbufferSurface` |
| Renderer (VMR) | `libNmeVideoRenderer.so` | 284,128 (277.5 KiB) | `NmeCreateVmr`; `NmeCreateVmrClone`; `DecideRenderFPS() -> initial npts=%T time=%T`; `DecideRenderFPS() -> npts=%T diff=%T dropped!`; `DecideRenderQuality() -> npts=%T streamtime=%T dropped!`; `OnSurfaceAllocate`; `OnSurfaceFreeze`; `SignalOutputPreviousFrame`; `Native surface allocation successful`; `Video device based HW decoder opened`; `Video device based HW decoder not available, %e!` |
| iAP2 | `libNmeIAP.so` | 3,001,488 (2.86 MiB) | — |
| Apple auth | `libNmeAppleAuth.so` | 80,392 (78.5 KiB) | — |
| Base | `libNmeBaseClasses.so` | 5,046,008 (4.81 MiB) | — |

Full inventory of 27 `libNme*.so`: [cinemo_nme_framework.md](cinemo_nme_framework.md).

### SW decoder error and SEI strings (`libNmeVideoSW.so`)

`NvdecError_BitDepth`, `NvdecError_ChromaFormat`, `NvdecError_Profile`, `NvdecError_MaxVxdFileMemory`, `NvdecError_MaxVxdTotalMemory`.

`rbsp_sei_full_frame_freeze`, `rbsp_sei_full_frame_freeze_release`, `rbsp_sei_full_frame_snapshot`, `rbsp_sei_deblocking_filter_display_preference`, `rbsp_sei_dec_ref_pic_marking_repetition`, `rbsp_sei_scene_info`, `rbsp_sei_stereo_video_info`, `rbsp_sei_user_data_registered_itu_t_t35`.

## Decoder selection (static code)

| Item | Value | Evidence |
|---|---|---|
| Hardware-decode property | `SystemProperties.getBoolean("persist.hw.decoder.cp", true)` | APK `com.gm.server.carplay.service.internals.GMCinemoManager` (config setup, error log prefix `setupCinemoConfig():`) and `PlayerManager.startPlayer()` |
| `persist.hw.decoder.cp` on the unit | not set (default `true` applies) | 0 hits for `hw.decoder` in `/Volumes/Y181B_cleanroom/os/{system/build.prop,vendor/build.prop,product/etc/build.prop}` and in every `all_properties.txt` under `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/` and `evidence/enumeration/` |
| CINEMO config option | `Cinemo.OPTION_VIDEO_HARDWARE_DECODE` = `"TRUE"` when the property is true, `"FALSE"` otherwise | APK `GMCinemoManager` |
| Video device plugin | `CinemoConstants.OPTION_PLUGIN_VIDEO_DEVICE` = `"NmeDeviceANW"` | APK `GMCinemoManager` |
| Player options | `Cinemo.OPTION_VIDEO_FRAME_DROP_THRESHOLD` = `"0"`; when the property is true: log `HW decoder property detected. set player option is_zero_display_delay=1` and `Cinemo.OPTION_VIDEO_CODEC_PARAMETERS` = `"?is_zero_display_delay=1"` | APK `PlayerManager.startPlayer()` |
| Codec candidate list | function at `libNmeVideo.so` VA 0x116b0: HW flag = `INmeOptions::video_hardware_decode()`; when non-zero it is cleared if the device capability word (vtable slot 0x48) has bit 0x10000 set and the format fields at +0x0c ≤ 639 and +0x10 ≤ 479, or has bit 0 set, or the format byte at +0x39 has bit 3 set. SW flag = `INmeOptions::video_software_decode()` ≠ 0 or HW flag = 0. `NmeCodecGAVD` is appended when the HW flag is set (0x117ab), then `NmeCodecNvdecSW` when the SW flag is set (0x117f7); `NmeCodecNullVideo` replaces the list when a device query (vtable slot 0x28) returns a non-zero flag (0x11853). The list is then filtered by `INmeOptions::video_codec_parameters()` | r2 disassembly, `libNmeVideo.so` SHA-256 `67f1f5e26b31b6714d2c1d0e6568d4ba235f8c0b2a0d5f1dc02b680c2c6f042b` |
| Codec class registry | `NmeCodecNvdecSW` → `NmeVideoSW`; `NmeCodecGAVD` → `NmeVideoGAVD`; `NmeCodecNvdecHW` → `NmeVideoHW`, `NmeCodecOMX` → `NmeVideoOMX`, `NmeCodecAMC` → `NmeVideoAMC` (no `libNmeVideoHW.so`, `libNmeVideoOMX.so` or `libNmeVideoAMC.so` in `system/lib64`) | `strings -a libNmeBaseClasses.so` (`<class_id>` / `<create_dll>` entries) |
| First `video/avc` decoder in the codec list | `OMX.Intel.hw_vd.h264` (rank 256) | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs.xml:91`; [video_codecs.md](video_codecs.md) |

APK = jadx `/Volumes/Y181B_cleanroom/os/system/priv-app/DelayedWKSApp/DelayedWKSApp.apk` (SHA-256 `8a4fd60db9d0cb7e7cd0037d2f4059cb78bf3d0d8b9577833728430f3e78cfb9`).

With the stock default (`persist.hw.decoder.cp` unset), the CarPlay player requests hardware decode. In this case, `libNmeVideo.so` lists `NmeCodecGAVD` (MediaCodec through `libNmeVideoGAVD.so`) ahead of `NmeCodecNvdecSW`.

## Advertised CarPlay screen (static code)

APK `com.gm.server.carplay.service.internals.CarPlayManager`:

| Step | Code |
|---|---|
| Base size | `Display.getRealMetrics()` `widthPixels` × `heightPixels` |
| Height | minus the status-bar dimension when > 0 (log `Top Status bar: <n> Left navigation bar: <n>`) |
| Width | minus the left-navigation-bar dimension when > 0; when `CarPlayConfiguration.getDisplayType()` is 4 (log `13' screen, display type: 4`), minus `TypedValue.applyDimension(COMPLEX_UNIT_DIP, 636.0f, metrics)` (log `Card view width in pixel: <n>`) |
| Result log | `Resolution(WxH): <w> x <h>` |
| Frame rate | `registerScreen()` sets `Cinemo.CARPLAY_DISPLAY_MAXFPS` = 30 (constant); log `initializeCarPlay() HU fps=<n>but we are using 30` |
| Metadata | `Cinemo.CARPLAY_DISPLAYS` entry with features, maxFPS, pixel height/width, physical height/width (mm), UUID, primary input device |

Arithmetic with the live values: 636 dp × density 1.25 = 795 px; 2400 − 189 − 795 = 1416; 960 − 118 = 842. The panel is 2400×960 and the bar sizes are 189 and 118 ([display_subsystem.md](display_subsystem.md#system-ui-layout)). The jadx output does not resolve the two bar dimension resources by name.

## CarPlay service layer (live)

| Item | Value | Evidence |
|---|---|---|
| Process | `com.gm.domain.server.delayed:CarplayService` (user `u10_system`) | `evidence/enumeration/Y181/raw/processes.txt:226` |
| Binder | `com.gm.carplay.service.BINDER: [gm.carplay.ICarPlayService]` | `evidence/enumeration/Y181/jun2026/raw/service_list.txt:58` |
| Binder | `com.gm.phoneprojection.service.BINDER: [gm.phoneprojection.IPhoneProjectionService]` | same, :60 |
| Binder | `com.gm.server.screenprojection.RDMSADBHandler: [gm.connection.IRDMSADBHandler]` | same, :68 |
| Log line | `CarPlay_PlayerManager: onCinemoEvent(): CINEMO_EC_GRAPH_STATUS` | `evidence/enumeration/Y181/raw/logcat.txt:2`; `jun2026/raw/logcat.txt:187` |

## USB transport (`/Volumes/Y181B_cleanroom/os/system/bin/carplay.sh`)

```sh
#! /system/bin/sh

ifconfig usb0 up
ip -6 route flush table local_network
ip -6 route add fe80::/64 dev usb0 proto static table local_network
# ip -6 route add fe80::/64 dev usb0 proto static table local
```

The USB gadget functions for CarPlay (`ffs.iAPClient`, `ncm.usb0`, VID 0x0451 PID 0xD101) are in `init.carplay.rc`. See [analysis/platform_faq.md](../analysis/platform_faq.md).

Aptiv USB devices attached to the unit (VID 10646 = 0x2996), `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/logcat_main.txt`:

| Device node | PID | Class | Product string | Version | Line |
|---|---|---|---|---|---|
| `/dev/bus/usb/001/006` | 306 | 9 (hub) | `GM V10  E2 PD` | 41.22 | :789 |
| `/dev/bus/usb/001/005` | 261 | 255 | `H2H Bridge` | 21.02 | :809 |

## Intel HW H.264 decoder

`/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs.xml:91-100`: `OMX.Intel.hw_vd.h264`, size 64x64-3840x2160, bitrate 1-40000000, `performance-point-3840x2160` 60, adaptive-playback. Vendor-declared fps 1280x720 460-590, 1920x1088 320-360 (`vendor/etc/media_codecs_performance.xml:89-90`). Detail: [video_codecs.md](video_codecs.md).

A POTATO CarPlay session confirms the hardware decode path at runtime. The log line `CarPlay_PlayerManager: HW decoder property detected. set player option is_zero_display_delay=1` (CarplayService PID 3440) and the line `MediaCodec: [OMX.Intel.hw_vd.h264] setting surface generation` in the same PID both appear. The `mediasdk_omx` lines show the component `OMX.Intel.hw_vd.h264` created and destroyed across the session. This session uses the `NmeCodecGAVD` hardware path, not the `NmeCodecNvdecSW` software path. Source: `GM_research/carplay/potato_SBC/ext_USB_backups/20260620.dmg` `logcat/20260213/logcat_20260213_181803.log:56829,115686,115698`.

## Display target

Panel `DD134IA-01B` (CMN), 2400x960, 60.001434 Hz, VSYNC period 16666268 ns, presentation deadline 14666268 ns (`evidence/enumeration/Y181/enumeration_report.txt`, dumpsys display / SurfaceFlinger). Detail: [display_subsystem.md](display_subsystem.md).

## Kernel config (`evidence/enumeration/Y181/jun2026/raw/kernel_config.txt`)

```
3359: CONFIG_VIDEO_INTEL_IPU=y
3360: CONFIG_VIDEO_INTEL_IPU4=y
3362: CONFIG_VIDEO_INTEL_IPU_SOC=y
3363: CONFIG_VIDEO_INTEL_IPU_FW_LIB=y
3411: CONFIG_VIDEOBUF2_CORE=y
3412: CONFIG_VIDEOBUF2_V4L2=y
3414: CONFIG_VIDEOBUF2_DMA_CONTIG=y
```

## User accounts (`/Volumes/Y181B_cleanroom/os/vendor/etc/passwd`)

```
7:  vendor_iap2::2994:2994::/:/bin/sh
10: vendor_carplay::2997:2997::/:/bin/sh
```

## AirPlay configuration file

`libNmeCarPlay.so` contains the path string `/etc/airplay.conf` (`strings -a`). No `airplay*.conf` exists under `/system` or `/vendor` in the Y181B image (`find`). The files `system/etc/airplay.conf`, `vendor/etc/airplay.conf` and `product/etc/airplay.conf` are absent (`debugfs stat` on `Y181B_cleanroom.img`).

## MFi authentication I2C path — 2026-11-17

`/Volumes/Y175_cleanroom/os/vendor/lib64/vendor.harman.hardware.ame@1.0-hal.so`, SHA-256 `36c769fd7c2c856e63dc08bcc31ac563bc7f9eac1ed6ff4557321709904a941b`:

| Item | Value |
|---|---|
| Symbol | `vendor::harman::hardware::ame::V1_0::DiagnosticsHal::readAppleAuthChipId()` at ELF VA 0x24d0 (Ghidra 0x1024d0) |
| Device string | `/dev/i2c-2` at file offset 0x122a |
| `ioctl` calls | `ioctl(fd, 0x703 /*I2C_SLAVE*/, 0x10)` at 0x2521-0x252d and 0x25b2-0x25be |

AAOS guest I2C bus 2, 7-bit address 0x10, is the Apple authentication chip-ID diagnostic path in this HAL.

## Unverified

- Stream size and frame rate negotiated in a stock CarPlay session (advertised screen: [Advertised CarPlay screen](#advertised-carplay-screen-static-code)) — needs: a stock CarPlay session logcat (`Resolution(WxH):` line, NME `resolution %dx%d` line).
- Value returned by `INmeOptions::video_software_decode()` in the stock configuration (the APK does not set the option) — needs: decompilation of the option defaults in `libNmeBaseClasses.so` or a session log.
- gm_ccpa (`android.car.usb.handler`, classes `zeno.gmccpa.*`) decodes HEVC 2400x960 via `OMX.Intel.hw_vd.h265` (NETPROBE `video-decoder UP OMX.Intel.hw_vd.h265 video/hevc 2400x960 csd-0=105B`, `59100 frames rendered (332735539 B in)`, `62953 frames rendered, 0 AUs dropped`; 25/25 h265 create/destroy lines) — needs: the 2026-11-12 retained `main` log (not in evidence roots).
- `QualityControl(...) -> %T late ... reference frames only` / `QualityControl(...) catching up finished` strings present in `libNmeVideo.so` (10) and `libNmeVideoRenderer.so` (5) (`strings -a`, Y181B `system/lib64`); the decision flow needs decompilation.
- Pseudo-code control flow for `OnFrame()`, `QualityControl()`, `OnSurface()`, `OnSurfaceAllocate()`, `DecideRenderFPS()` — needs: decompilation of the functions (current basis is string presence only).
- Decoder error recovery actions per `NvdecError_*` (skip frame, request format change, reduce buffers, restart) — needs: decompilation of the error handlers.
- SEI function purposes (pause rendering, capture frame, scene-change detection) — needs: decompilation; names are from strings only.
- USB path that carries a stock CarPlay session (role of the Aptiv `H2H Bridge`) — needs: USB topology capture during a CarPlay session.
- Unit of `video_frame_drop_threshold` (stock value `"0"`); `video_extra_surfaces` is additional surface buffers — needs: decompilation of option parsing.
- Latency budget (transport 1-5 ms, NAL parse <1 ms, decode 5-10 ms, surface copy 1-2 ms, SF 0-16 ms, scanout 8 ms, total ~20-40 ms) — needs: on-device latency measurement.
- Android Auto runtime decoder is `OMX.Intel.hw_vd.h264` (MediaCodec code path proven: [README.md](README.md#android-auto-video-path-static-code)) — needs: an Android Auto session log.
- Native Linux probe06: DesignWare I2C instance 2 at PCI 00:16.2 is `/dev/i2c-5`. A transfer that selects 0x00 at 0x10 on bus 5 returned `i2ctransfer: I2C_RDWR: Remote I/O error`. Native i2c-2 is the i915 GMBUS misc adapter — needs: probe06 session log.
