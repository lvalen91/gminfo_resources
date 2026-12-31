# CINEMO / NME Framework

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`. EV (470, Qualcomm) not covered.

Source: `/Volumes/Y181B_cleanroom/os/system/lib64/libNme*.so`; sizes from `ls -l`, strings from `strings -a` of the library named in each row. KiB = 1024 B, MiB = 1024 KiB.

`NvdecSW`, `Cinemo/nvdec/H264DEC`, `NmeCreateCodecNvdecSW`, `NvdecError_*` are symbol/module names of the CINEMO software H.264 decoder. The decoder is `libNmeVideoSW.so` (SONAME `libNmeVideoSW.so`, SHA-256 `8eae7a8905a5855f3b7bca3b9bed41b2d7e509e4c5e1e557d144bc68a74224da`). The unit's GPU is `Intel(R) HD Graphics 505 (APL 3)` (`vendor/lib64/hw/vulkan.broxton.so` strings).

## Library inventory (27 files)

| Library | Bytes | KiB / MiB |
|---|---|---|
| `libNme.so` | 235,440 | 229.9 KiB |
| `libNmeAndroidTransport.so` | 69,184 | 67.6 KiB |
| `libNmeAppleAuth.so` | 80,392 | 78.5 KiB |
| `libNmeAppleAuthImpl.so` | 161,992 | 158.2 KiB |
| `libNmeAudio.so` | 332,696 | 324.9 KiB |
| `libNmeAudioAAC.so` | 329,776 | 322.0 KiB |
| `libNmeAudioDevice.so` | 474,712 | 463.6 KiB |
| `libNmeAudioMisc.so` | 47,208 | 46.1 KiB |
| `libNmeAudioRenderer.so` | 162,840 | 159.0 KiB |
| `libNmeBaseClasses.so` | 5,046,008 | 4.81 MiB |
| `libNmeCarPlay.so` | 1,060,128 | 1.01 MiB |
| `libNmeEncoder.so` | 851,712 | 831.8 KiB |
| `libNmeIAP.so` | 3,001,488 | 2.86 MiB |
| `libNmeImage.so` | 748,448 | 730.9 KiB |
| `libNmeNav.so` | 208,936 | 204.0 KiB |
| `libNmeNavCopier.so` | 152,776 | 149.2 KiB |
| `libNmeRedSource.so` | 311,760 | 304.5 KiB |
| `libNmeSDK.so` | 3,124,328 | 2.98 MiB |
| `libNmeSubtitle.so` | 364,296 | 355.8 KiB |
| `libNmeTransport.so` | 201,072 | 196.4 KiB |
| `libNmeUsbTransport.so` | 45,896 | 44.8 KiB |
| `libNmeVfs.so` | 1,692,776 | 1.61 MiB |
| `libNmeVideo.so` | 123,680 | 120.8 KiB |
| `libNmeVideoDevice.so` | 406,456 | 396.9 KiB |
| `libNmeVideoGAVD.so` | 210,864 | 205.9 KiB |
| `libNmeVideoRenderer.so` | 284,128 | 277.5 KiB |
| `libNmeVideoSW.so` | 661,016 | 645.5 KiB |

Total: 20,390,008 B = 19.45 MiB (20.39 MB decimal).

## Build identification

| String | Library |
|---|---|
| `androidndk_GMHarman_CSM_Info3_MY24` | 26 of the 27 libraries (`grep -l -a`); absent from `libNmeUsbTransport.so` |
| `scm/pm/cinemo-1031-harman-info38-my24.git` | same 26 libraries |
| `Info3.8 MY24`, `release_2022.w30`, `2022.w30.000.p001031.def71a2f`, `Aug  5 2022` | `libNmeVideo.so` |
| `www.cinemo.com` | `libNmeEncoder.so` |

## Module identifiers

| String | Library |
|---|---|
| `Cinemo/VideoDevice/Device`, `.../Composite`, `.../Null`, `.../SwapChain` | `libNmeVideoDevice.so` |
| `Cinemo/Window/Android` | `libNmeVideoDevice.so` |
| `Cinemo/NmeVideo/Codec/NvdecSW` | `libNmeVideoSW.so` |
| `Cinemo/nvdec/H264DEC` | `libNmeVideoSW.so` |
| `Cinemo/nvdec/vdisplay` | `libNmeVideoSW.so` |
| `Cinemo/Vmr` | `libNmeVideoRenderer.so` |

## Factory functions

| Library | Strings |
|---|---|
| `libNmeVideo.so` | `NmeCreateVideo`, `NmeCreateCodecNullVideo` |
| `libNmeVideoSW.so` | `NmeCreateCodecNvdecSW` |
| `libNmeVideoDevice.so` | `NmeCreateDeviceANW`, `NmeCreateDeviceConsole`, `NmeCreateDeviceGAVR`, `NmeCreateDeviceInputEvent`, `NmeCreateDeviceNullVideo`, `NmeCreateDeviceSoftVideo`, `NmeCreateSwapChain`, `NmeCreateVideoCaptureNull` |
| `libNmeVideoRenderer.so` | `NmeCreateVmr`, `NmeCreateVmrClone`, `NmeCreateVmrNull` |
| `libNmeCarPlay.so` | `NmeCreateCinemoCarPlay`, `NmeModuleInfo` |

## Interface / class names

| Library | Strings |
|---|---|
| `libNmeVideo.so` | `INmeDecode`, `INmeVideoDecode`, `INmeVideoDecodeQuality`, `NmeVideoCodec`, `SwitchClock`, `OnClockChange` |
| `libNmeVideoRenderer.so` | `INmeVideoRenderer`, `NmeVmr`, `OnSurfaceAllocate`, `OnSurfaceFreeze`, `SignalOutputPreviousFrame` |
| `libNmeVideoDevice.so` | `ANativeWindow_fromSurface`, `ANativeWindow_acquire`, `ANativeWindow_getWidth`, `eglCreateWindowSurface`, `eglCreatePbufferSurface`, `(Landroid/graphics/SurfaceTexture;)V` |

## Class hierarchy (RTTI)

This table comes from the `__si_class_type_info` / `__vmi_class_type_info` objects and their relocations in each library (derived ← base).

| Library | Classes |
|---|---|
| `libNmeVideo.so` | `ICinemoUnknown` ← `INmeUnknown` ← `INmeDecode` ← `INmeVideoDecode`; `INmeVideoDecodeQuality`, `INmeVideoCodecCallback`, `INmeVideoAcceleratorConfig` ← `INmeUnknown`; `NmeVideo` ← `INmeVideoDecode`, `INmeVideoDecodeQuality`, `INmeVideoCodecCallback`, `INmeVideoAcceleratorConfig`, `NmeFilter`; `NmeCodecNullVideo` ← `NmeVideoCodec` |
| `libNmeVideoSW.so` | `NmeCodecNvdecSW` ← `NmeCodecNvdec` ← `NmeVideoCodec` |
| `libNmeVideoGAVD.so` | `NmeCodecNvdecGAVD` ← `NmeCodecNvdec` ← `NmeVideoCodec`; `NvdecGAVD::v_dxva` ← `NvdecDXVA` |
| `libNmeVideoDevice.so` | `NmeVideoDevice` ← `NmeDeviceClass`, `INmeVideoDevice`, `INmeWindowCallback`, `INmeVideoTasks`; `NmeDeviceANW`, `NmeDeviceConsole`, `NmeDeviceInputEvent` ← `NmeVideoDevice`; `NmeDeviceSwapChain` ← `NmeVideoDevice`, `INmeSwapChainCallback`, `INmeVideoPainter`; `NmeDeviceSoftVideo` ← `NmeDeviceSwapChain`; `NmeSwapChain` (no base); `NmeSwapChainAutoResize`, `NmeSwapChainDummy`, `NmeSwapChainPainter` ← `NmeSwapChain`; `NmeLayerANW` ← `NmeVideoLayer`; `NmeWindowAndroid` ← `NmeWindow` ← `INmeWindow` |
| `libNmeVideoRenderer.so` | `NmeVmr` ← `NmeVmrBase`, `INmeWindowCallback`, `INmeTimer`; `NmeVmrBase` ← `NmeFilter`, `INmeVideoRenderer`; `NmeVmrBasePin` ← `NmeInputPin`, `INmeVideoAccelerator` |

`NmeVideoCodec`, `NmeFilter`, `NmeDeviceClass`, `NmeInputPin` are imported typeinfo symbols (defined outside these five libraries).

## Video codec registry (`libNmeBaseClasses.so`)

`<class_id>` → `<create_dll>` entries with interface `INmeVideoCodec` (`strings -a`):

| Class ID | Create function | DLL | Library in `system/lib64` |
|---|---|---|---|
| `NmeCodecNvdecSW` | `NmeCreateCodecNvdecSW` | `NmeVideoSW` | `libNmeVideoSW.so` |
| `NmeCodecGAVD` | `NmeCreateCodecGAVD` | `NmeVideoGAVD` | `libNmeVideoGAVD.so` |
| `NmeCodecNvdecHW` | `NmeCreateCodecNvdecHW` | `NmeVideoHW` | none |
| `NmeCodecOMX` | `NmeCreateCodecOMX` | `NmeVideoOMX` | none |
| `NmeCodecAMC` | `NmeCreateCodecAMC` | `NmeVideoAMC` | none |

`libNmeVideo.so` builds the candidate list from `video_hardware_decode` / `video_software_decode`: `NmeCodecGAVD` first when hardware decode is enabled, then `NmeCodecNvdecSW`. The stock CarPlay service sets `video_hardware_decode` to `TRUE` by default. Detail: [carplay_video_pipeline.md](carplay_video_pipeline.md#decoder-selection-static-code).

## AirPlay (`libNmeCarPlay.so`)

| Item | Strings |
|---|---|
| Server | `AirPlayReceiverServer`, `AirPlayReceiverServerCreate`, `AirPlayReceiverServerStop`, `AirPlayReceiverServerControl` |
| Session | `AirPlayReceiverSessionCreate`, `AirPlayReceiverSessionSetup`, `AirPlayReceiverSessionScreen`, `ProcessFrames`, `ProcessFrame`, `ForceKeyFrame` |
| Protocol | `AirPlay/320.17.8`, `_airplay._tcp.`, `com.apple.airplay.pairing`, `AirPlay-Receiver-Device-ID` |

Session log formats:

```
AirPlay session started: From=%s D=0x%012llx A=%##a T=%s C=%s L=%u ms Bonjour=%u ms Conn=%u ms Auth=%u ms Ann=%u ms Setup=%u ms %s%?u%sRec=%u ms: %#m
AirPlay session ended: Dur=%u seconds Reason=%#m
```

## Video options (`libNmeVideo.so`)

`video_hardware_decode`, `video_software_decode`, `video_max_h264_level`, `video_extra_surfaces`, `video_frame_drop_threshold`, `video_codec_parameters` (imported `INmeOptions::<name>() const` accessors).

Values set by the stock CarPlay service (`DelayedWKSApp.apk`, `GMCinemoManager` / `PlayerManager.startPlayer()`): `Cinemo.OPTION_VIDEO_HARDWARE_DECODE` `TRUE` (when `persist.hw.decoder.cp` is true, the default), `Cinemo.OPTION_VIDEO_FRAME_DROP_THRESHOLD` `0`, `Cinemo.OPTION_VIDEO_CODEC_PARAMETERS` `?is_zero_display_delay=1`. The code reads the Java constants through JNI getters (`getDynamic_CINEMO_OPTION_VIDEO_*`). They correspond to the accessors above by name.

## Error strings

```
libNmeVideo.so:          failed to create codec %s with error %e
libNmeVideoDevice.so:    %s(): Failed to create ANativeWindow
                         %s(): Failed to create EGL surface (%04x)
                         %s(): Failed to activate EGL context (%04x)
                         %s(): Surfaceless context requested, but EGL does not support it
libNmeVideoRenderer.so:  Video device based HW decoder not available, %e!
                         Video device based HW decoder open failed with %e!
                         GetNativeSurfaces() failed with %e!
libNmeVideoSW.so:        NvdecDeliverHeaders() returned NvdecError_BitDepth
                         NvdecDeliverHeaders() returned NvdecError_ChromaFormat
                         NvdecDeliverHeaders() returned NvdecError_Profile
                         NvdecDeliverHeaders() returned NvdecError_MaxVxdFileMemory
libNmeCarPlay.so:        OnFrame() corrupt video data
                         OnFrame() invalid nalu_size
                         OnFrame() wrong video data len
                         AirPlayReceiverSessionForceKeyFrame failed: %d
```

## CarPlay audio (`libNmeCarPlay.so`)

Class strings: `NmeCarPlayAudioDecoder`, `NmeCarPlayAudioDecoderConfigAAC`, `NmeCarPlayAudioDecoderConfigOpus`, `NmeCarPlayAudioDecoderConfigAACELD`.

Log formats:

```
OnAudioFrame(): (Input %u Hz, %u channels, %u bits per sample), (Output %u Hz, %u channels, %u bits per sample)
OnAudioFrame() could not create resampler
WarmUpResampler() resampler delay %d frames
```

## Source paths in binaries

| Path | Library |
|---|---|
| `../../NmeLibs/Nvdec/vdec/vdec264.cpp` | `libNmeVideoSW.so` |
| `../../NmeLibs/Nvdec/vdec/vrbsp.cpp` | `libNmeVideoSW.so` |
| `../../NmeLibs/Nvdec/vdec/vrbsp_sequence.cpp` | `libNmeVideoSW.so` |
| `../../NmeLibs/Nvdec/vutilities/vdisplay.cpp` | `libNmeVideoSW.so` |
| `../../NmeVideo/src/codecs/codec_nvdec.cpp` | `libNmeVideoSW.so`, `libNmeVideoGAVD.so` |
| `../../NmeVideoRenderer/src/NmeVmr*` | `libNmeVideoRenderer.so` |
| `../../NmeCarPlay/r14/src/NmeCarPlayVideo.cpp` | `libNmeCarPlay.so` |
| `../../NmeCarPlay/r14/src/NmeCarPlayAudioDecoder*` | `libNmeCarPlay.so` |

`libNmeVideoGAVD.so` has NEEDED `libmediandk.so` and imports `AMediaCodec_*` (NDK MediaCodec wrapper). The file name occurs in no other file of the image (`grep -rl -a libNmeVideoGAVD` over `/Volumes/Y181B_cleanroom/os`). The `libNmeBaseClasses.so` class registry entry `NmeCodecGAVD` → `create_dll NmeVideoGAVD` loads it, and `libNmeVideo.so` requests class `NmeCodecGAVD` (`objdump -p`, `strings -a`). Android Auto video does not use it. See [README.md](README.md#android-auto-video-path-static-code).

## Unverified

- Library purposes beyond the name/strings (e.g. `libNmeSDK.so` "main SDK interface", `libNmeVfs.so` virtual filesystem, `libNmeRedSource.so` media source) — needs: export/symbol analysis per library.
- Expansion of the `Nme` prefix — needs: vendor documentation; no expansion string exists in the 27 libraries (`strings -a`).
- `QualityControl()` decision flow (reference-frames-only mode, catch-up) — needs: decompilation; the `QualityControl(...)` strings are present in `libNmeVideo.so` (10) and `libNmeVideoRenderer.so` (5) (`strings -a`, Y181B `system/lib64`).
- Option value types, defaults, and the unit of `video_frame_drop_threshold` — needs: decompilation of the `INmeOptions` implementation.
- Decode path latency (MediaCodec HW ~5 ms vs NvdecSW ~10-15 ms) and CPU usage — needs: on-device measurement.
- Codec instantiated at runtime in a stock CarPlay session (`NmeCodecGAVD` or `NmeCodecNvdecSW`) — needs: a stock CarPlay session logcat.
- gm_ccpa decodes HEVC 2400x960 through `OMX.Intel.hw_vd.h265` — needs: the 2026-11-12 retained `main` log (not in evidence roots).
