# CarPlay Video Pipeline

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). EV (470, Qualcomm) not covered.

Scope: stock GM CarPlay through Harman CINEMO/NME libraries, from static analysis of `/Volumes/Y181B_cleanroom/os/system/lib64/libNme*.so` (`strings`) plus live ADB captures in `evidence/enumeration/Y181/`.

`NvdecSW`, `Cinemo/nvdec/H264DEC`, `NmeCreateCodecNvdecSW` and `NvdecError_*` are symbol/module names inside `libNmeVideoSW.so`. The unit has no NVIDIA hardware (GPU string `Intel(R) HD Graphics 505 (APL 3)`, `vendor/lib64/hw/vulkan.broxton.so`).

## Library chain

Sizes: `ls -l /Volumes/Y181B_cleanroom/os/system/lib64/`. Strings: `strings -a` of the named library.

| Stage | Library | Size (B) | Strings present |
|---|---|---|---|
| AirPlay receiver | `libNmeCarPlay.so` | 1,060,128 (1.01 MiB) | `AirPlay/320.17.8`; `_airplay._tcp.`; `AirPlayReceiverServer`; `AirPlayReceiverSessionScreen`; `AirPlayReceiverSessionForceKeyFrame`; `OnFrame() invalid nalu_size`; `OnFrame() corrupt video data`; `OnFrame() received video frame: %d (nalu_size:%u, header_len:%d)`; `OnFrame() -> syncframe`; `OnFrame() append of data failed`; source path `NmeCarPlay/r14/src/NmeCarPlayVideo.cpp` |
| Video codec abstraction | `libNmeVideo.so` | 123,680 (120.8 KiB) | options `video_hardware_decode`, `video_software_decode`, `video_max_h264_level`, `video_extra_surfaces`, `video_frame_drop_threshold`; `SwitchClock`; `OnClockChange`; `OnSurface() - discard surface with no PTS!`; `non-monotonic video timestamps %T-%T -> %T-%T` |
| SW H.264 decoder | `libNmeVideoSW.so` | 661,016 (645.5 KiB) | `abce2648-0ba7-11ea-8d71-362b9e155667#F_VIDEO_H264*SW`; `Cinemo/nvdec/H264DEC`; `Cinemo/NmeVideo/Codec/NvdecSW`; `NmeCreateCodecNvdecSW`; `H264Create`; `H264DeliverAnnexB`; `H264Free`; `FinishCurrentFrame`; `OnSurfaceAllocate() returned %e, using decoder allocation`; source paths `NmeLibs/Nvdec/vdec/vdec264.cpp`, `vrbsp_sequence.cpp`, `vrbsp.cpp` |
| Surface / EGL | `libNmeVideoDevice.so` | 406,456 (396.9 KiB) | `NmeCreateDeviceANW`; `NmeCreateSwapChain`; `ANativeWindow_fromSurface`; `eglCreateWindowSurface`; `eglCreatePbufferSurface` |
| Renderer (VMR) | `libNmeVideoRenderer.so` | 284,128 (277.5 KiB) | `NmeCreateVmr`; `NmeCreateVmrClone`; `DecideRenderFPS() -> initial npts=%T time=%T`; `DecideRenderFPS() -> npts=%T diff=%T dropped!`; `DecideRenderQuality() -> npts=%T streamtime=%T dropped!`; `OnSurfaceAllocate`; `OnSurfaceFreeze`; `SignalOutputPreviousFrame`; `Native surface allocation successful`; `Video device based HW decoder opened`; `Video device based HW decoder not available, %e!` |
| iAP2 | `libNmeIAP.so` | 3,001,488 (2.86 MiB) | — |
| Apple auth | `libNmeAppleAuth.so` | 80,392 (78.5 KiB) | — |
| Base | `libNmeBaseClasses.so` | 5,046,008 (4.81 MiB) | — |

Full inventory of 27 `libNme*.so`: [cinemo_nme_framework.md](cinemo_nme_framework.md).

### SW decoder error and SEI strings (`libNmeVideoSW.so`)

`NvdecError_BitDepth`, `NvdecError_ChromaFormat`, `NvdecError_Profile`, `NvdecError_MaxVxdFileMemory`, `NvdecError_MaxVxdTotalMemory`.

`rbsp_sei_full_frame_freeze`, `rbsp_sei_full_frame_freeze_release`, `rbsp_sei_full_frame_snapshot`, `rbsp_sei_deblocking_filter_display_preference`, `rbsp_sei_dec_ref_pic_marking_repetition`, `rbsp_sei_scene_info`, `rbsp_sei_stereo_video_info`, `rbsp_sei_user_data_registered_itu_t_t35`.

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

USB gadget functions for CarPlay (`ffs.iAPClient`, `ncm.usb0`, VID 0x0451 PID 0xD101): `init.carplay.rc`, see [analysis/platform_faq.md](../analysis/platform_faq.md).

## Intel HW H.264 decoder (available, not used by the NME SW path)

`/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs.xml:91-100`: `OMX.Intel.hw_vd.h264`, size 64x64-3840x2160, bitrate 1-40000000, `performance-point-3840x2160` 60, adaptive-playback. Vendor-declared fps 1280x720 460-590, 1920x1088 320-360 (`vendor/etc/media_codecs_performance.xml:89-90`). Detail: [video_codecs.md](video_codecs.md).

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

No `airplay*.conf` under `/system` or `/vendor` in the Y181B image (`find`). A path `/etc/airplay.conf` is unverified.

## MFi authentication I2C path — 2026-11-17

`/Volumes/Y175_cleanroom/os/vendor/lib64/vendor.harman.hardware.ame@1.0-hal.so`, SHA-256 `36c769fd7c2c856e63dc08bcc31ac563bc7f9eac1ed6ff4557321709904a941b`:

| Item | Value |
|---|---|
| Symbol | `vendor::harman::hardware::ame::V1_0::DiagnosticsHal::readAppleAuthChipId()` at ELF VA 0x24d0 (Ghidra 0x1024d0) |
| Device string | `/dev/i2c-2` at file offset 0x122a |
| `ioctl` calls | `ioctl(fd, 0x703 /*I2C_SLAVE*/, 0x10)` at 0x2521-0x252d and 0x25b2-0x25be |

AAOS guest I2C bus 2, 7-bit address 0x10, is the Apple authentication chip-ID diagnostic path in this HAL.

## Unverified

- iPhone stream is H.264 1416x842 @ 30 fps on the stock path — needs: capture cited by `hardware/specs.md` §6 or an NME log line with the negotiated size.
- Stock CarPlay always decodes with `libNmeVideoSW.so` rather than `OMX.Intel.hw_vd.h264` — needs: runtime log of NME codec selection; `libNmeVideo.so` exposes `video_hardware_decode` and `libNmeVideoRenderer.so` contains `Video device based HW decoder opened`.
- Stock player logs `CarPlay_PlayerManager: HW decoder property detected. set player option is_zero_display_delay=1` — needs: the 2026-11-12 retained `main` log (not in evidence roots).
- Reasons for SW decode (AirPlay timing, SEI handling, latency control) — needs: code analysis of NME decoder selection.
- gm_ccpa (`android.car.usb.handler`, classes `zeno.gmccpa.*`) decodes HEVC 2400x960 via `OMX.Intel.hw_vd.h265` (NETPROBE `video-decoder UP OMX.Intel.hw_vd.h265 video/hevc 2400x960 csd-0=105B`, `59100 frames rendered (332735539 B in)`, `62953 frames rendered, 0 AUs dropped`; 25/25 h265 create/destroy lines) — needs: the 2026-11-12 retained `main` log (not in evidence roots).
- `QualityControl(...) -> %T late ... reference frames only` / `QualityControl(...) catching up finished` strings present in `libNmeVideo.so` (10) and `libNmeVideoRenderer.so` (5) (`strings -a`, Y181B `system/lib64`); the decision flow needs decompilation.
- Pseudo-code control flow for `OnFrame()`, `QualityControl()`, `OnSurface()`, `OnSurfaceAllocate()`, `DecideRenderFPS()` — needs: decompilation of the functions (current basis is string presence only).
- Decoder error recovery actions per `NvdecError_*` (skip frame, request format change, reduce buffers, restart) — needs: decompilation of the error handlers.
- SEI function purposes (pause rendering, capture frame, scene-change detection) — needs: decompilation; names are from strings only.
- Aptiv USB bridges VID 10646 (0x2996) carry the CarPlay connection — needs: `usb_devices.txt` entry or USB descriptor capture.
- `video_frame_drop_threshold` unit is ms; `video_extra_surfaces` is additional surface buffers — needs: decompilation of option parsing.
- Latency budget (transport 1-5 ms, NAL parse <1 ms, decode 5-10 ms, surface copy 1-2 ms, SF 0-16 ms, scanout 8 ms, total ~20-40 ms) — needs: on-device latency measurement.
- Android Auto runtime decoder is `OMX.Intel.hw_vd.h264` (MediaCodec code path proven: [README.md](README.md#android-auto-video-path-static-code)) — needs: an Android Auto session log.
- Native Linux probe06: DesignWare I2C instance 2 at PCI 00:16.2 is `/dev/i2c-5`; transfer selecting 0x00 at 0x10 on bus 5 returned `i2ctransfer: I2C_RDWR: Remote I/O error`; native i2c-2 is the i915 GMBUS misc adapter — needs: probe06 session log.
