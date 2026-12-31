# Hardware Rendering Specifications

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). EV (470, Qualcomm) not covered.

Evidence tags:

| Tag | Source |
|---|---|
| `IMG` | `/Volumes/Y181B_cleanroom/os` (Y181B image) |
| `ENUM` | `evidence/enumeration/Y181/enumeration_report.txt` (live ADB enumeration) |
| `JUN` | `evidence/enumeration/Y181/jun2026/raw/` |
| `LIVE` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/codecs.txt` |
| `PROPS` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/all_properties.txt` |

## Native Linux GPU acceleration (probe runs)

These are native (non-AAOS) Linux probe images on the same hardware. The test tool source is `research/boot-update-recovery/elk-probe-builder/probe-tools/gpu-render-test.c` (256×256 FBO, 256 draws, `glReadPixels(64,192)`, expected `64,192,64,255` tolerance 1, :29-43). The evidence roots contain no output log or capture of these runs. The search covered GM_research, in-vehicle, Intel-Apollo-Lake, and repo `evidence/` for `gpu-render-test` and the probe07 SHA-256. [Unverified](#unverified) lists all run results.

## CPU

| Property | Value | Evidence |
|---|---|---|
| vendor_id | GenuineIntel | `ENUM:6750` |
| model name | `IoT CPU 1.0` | `ENUM:6753` |
| cpu family / model / stepping | 6 / 92 / 10 | `ENUM:6751-6754` |
| Logical CPUs | 4 | `ENUM` (4 cpuinfo blocks) |
| cpu MHz (guest-visible) | 1881.600 | `ENUM:6755` |
| cache size | 1024 KB | `ENUM:6756` |
| address sizes | 39 bits physical, 48 bits virtual | `ENUM:6772` |
| Selected flags | sse sse2 ssse3 sse4_1 sse4_2 aes pclmulqdq sha_ni rdrand rdseed movbe hypervisor; no `avx` | `ENUM:6767` |
| ABI | x86_64; dalvik ISA variant silvermont | `IMG/vendor/build.prop:35,37` |

For the SKU name (Atom x7-A3960) and frequency limits, see [hardware/specs.md](../hardware/specs.md).

## GPU and driver stack

| Item | Value | Evidence |
|---|---|---|
| Device name string | `Intel(R) HD Graphics 505 (APL 3)` | `IMG/vendor/lib64/hw/vulkan.broxton.so` strings |
| Mesa version | `Mesa 21.1.5 (git-4bdd81676b)` | `IMG/vendor/lib64/dri/gallium_dri.so` (16,551,008 B) strings; same string in `vulkan.broxton.so` |
| DRI driver | `iris_dri.so` (14-byte entry next to `gallium_dri.so`) | `IMG/vendor/lib64/dri/` |
| EGL/GLES loader | `vendor/lib64/egl/libGLES_mesa.so` (143,000 B) | `IMG` |
| `ro.opengles.version` | 196610 (0x30002, GLES 3.2) | `IMG/vendor/build.prop:116`; `PROPS:483` |
| Vulkan ICD | `vulkan.broxton.so` 9,854,496 B (9.40 MiB); string `Intel open-source Mesa driver` | `IMG/vendor/lib64/hw/` |
| `android.hardware.vulkan.version` | 4198400 (0x401000 = 1.1.0) | `IMG/vendor/etc/permissions/android.hardware.vulkan.version.xml:20` |
| `android.hardware.vulkan.level` | 1 | `.../android.hardware.vulkan.level.xml:20` |
| `android.hardware.vulkan.compute` | 0 | `.../android.hardware.vulkan.compute.xml:20` |
| `android.software.vulkan.deqp.level` | 132383489 | `.../android.software.vulkan.deqp.level.xml:20` |
| `android.software.opengles.deqp.level` | 132383489 and 132449025 (two files) | `.../android.software.opengles.deqp.level-2020-03-01.xml:20`, `-2021-03-01.xml:20` |

## HAL modules (`IMG/vendor/lib64/hw/`, `IMG/vendor/bin/hw/`)

| Component | File | Size (B) |
|---|---|---|
| Gralloc 0.x/1.x module | `gralloc.broxton.so` (symbols `android::CrosGralloc1::*`) | 96,952 |
| Gralloc fallback | `gralloc.default.so` | 14,624 |
| Mapper 4.0 | `android.hardware.graphics.mapper@4.0-impl.minigbm.so` (symbols `CrosGralloc4Mapper::*`) | — |
| Allocator 4.0 service | `android.hardware.graphics.allocator@4.0-service.minigbm` | — |
| HWC module | `hwcomposer.broxton.so` | 600,080 |
| HWC service | `android.hardware.graphics.composer.intel@2.3-service` | — |

The file `evidence/enumeration/Y181/apr2026/raw/hal_list.txt` (lines ~128-130) declares the HWC interfaces `android.hardware.graphics.composer@2.1/@2.2/@2.3::IComposer`.

Properties (`IMG/vendor/build.prop:44,101,114-117`):

```
ro.board.platform=broxton
ro.hardware.type=automotive
ro.hardware.hwcomposer=broxton
ro.hardware.gralloc=broxton
ro.opengles.version=196610
ro.hardware.vulkan=broxton
```

`ro.boot.product.hardware.sku=gv221` (`PROPS:389`).

## SurfaceFlinger (live, `ENUM:6981-7030`)

```
Build configuration: [sf PRESENT_TIME_OFFSET=0 FORCE_HWC_FOR_RBG_TO_YUV=0 MAX_VIRT_DISPLAY_DIM=0 RUNNING_WITHOUT_SYNC_FRAMEWORK=0 NUM_FRAMEBUFFER_SURFACE_BUFFERS=3]
Display 4615537251352926243 (HWC display 0): port=35 pnpId=CMN displayName="DD134IA-01B"
Device has wide color built-in display: 0
Device uses color management: 1
ColorMode::NATIVE (0)
Sync configuration: [using: EGL_ANDROID_native_fence_sync EGL_KHR_wait_sync]
app phase: 2500000 ns   SF phase: 3000000 ns
app duration: 17166268 ns   SF duration: 13666268 ns
present offset: 0 ns   VSYNC period: 16666268 ns
```

`dumpsys SurfaceFlinger` prints these EGL extensions (`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/sf_composition.txt:50`):

```
EGL_ANDROID_front_buffer_auto_refresh
EGL_ANDROID_get_frame_timestamps
EGL_ANDROID_get_native_client_buffer
EGL_ANDROID_presentation_time
EGL_EXT_surface_CTA861_3_metadata
EGL_EXT_surface_SMPTE2086_metadata
EGL_KHR_get_all_proc_addresses
EGL_KHR_swap_buffers_with_damage
EGL_ANDROID_image_native_buffer
EGL_ANDROID_native_fence_sync
EGL_ANDROID_recordable
EGL_EXT_buffer_age
EGL_EXT_pixel_format_float
EGL_IMG_context_priority
EGL_KHR_config_attribs
EGL_KHR_create_context
EGL_KHR_create_context_no_error
EGL_KHR_fence_sync
EGL_KHR_gl_colorspace
EGL_KHR_gl_renderbuffer_image
EGL_KHR_gl_texture_2D_image
EGL_KHR_gl_texture_3D_image
EGL_KHR_gl_texture_cubemap_image
EGL_KHR_image
EGL_KHR_image_base
EGL_KHR_no_config_context
EGL_KHR_reusable_sync
EGL_KHR_surfaceless_context
EGL_KHR_wait_sync
```

For panel, mode, and HDR data, see [display_subsystem.md](display_subsystem.md).

## HWC display configuration (`IMG/vendor/etc/hwc_display.ini`)

```
PHYSICAL_DISPLAY="0:1:2"
LOGICAL_DISPLAY="0:3"
MOSAIC_DISPLAY="0+1+2"
CLONE_DISPLAY="1+2"
FLOAT_DISPLAY="0:320+180+1600+900"
DRM_PLANE_RESERVED="0:0+1+2+3;1:0+1+2+3"
LOGICAL="false" MOSAIC="false" CLONE="true" FLOAT="false" PLANE_RESERVED="false" ROTATION="false"
```

Live, the system has one display device (`Display Devices: size=1`, `ENUM`, dumpsys display).

## OMX service (`IMG/vendor/etc/init/android.hardware.media.omx@1.0-service.rc:1-6`)

```
service vendor.media.omx /vendor/bin/hw/android.hardware.media.omx@1.0-service
    class main
    user mediacodec
    group camera drmrpc mediadrm
    ioprio rt 4
```

## HW video decode measured-frame-rate (vendor-declared)

`IMG/vendor/etc/media_codecs_performance.xml`; also in `LIVE` details.

| Codec | Resolution: fps |
|---|---|
| `OMX.Intel.hw_vd.h264` (:87-90) | 320x240: 740-980; 720x480: 830-1020; 1280x720: 460-590; 1920x1088: 320-360 |
| `OMX.Intel.hw_vd.h265` (:93-98) | 352x288: 600-1000; 640x360: 450-800; 720x480: 400-700; 1280x720: 250-500; 1920x1080: 190-400; 3840x2160: 120-130 |
| `OMX.Intel.hw_vd.vp9` (:107-111) | 320x180: 600-1300; 640x360: 500-800; 1280x720: 400-600; 1920x1080: 350-420; 3840x2160: 100-130 |

`OMX.Intel.hw_vd.vp8`: Rendering: maximum 2400x960 at 60 FPS (user-observed; panel mode `width=2400, height=960, fps=60.001434`, `evidence/enumeration/Y181/jun2026/raw/display_info.txt:26`). The owner states that lower resolutions are supported. This is not tested.

## Display services (live, `JUN/init_services.txt`)

| Service | State | Line |
|---|---|---|
| `automotive_display` | running | :10 |
| `remote_display` | stopped | :82 |

The `remote_display` service uses `/vendor/bin/remote_display`, `class main`, `user system`, `group system`, `seclabel u:r:remote_display:s0`, `oneshot`, `disabled` (`IMG/vendor/etc/init/init.remote_display.rc:8-14`).

Display flags (live): `FLAG_DEFAULT_DISPLAY, FLAG_ROTATES_WITH_CONTENT, FLAG_SECURE, FLAG_SUPPORTS_PROTECTED_BUFFERS` (`ENUM`, dumpsys display `DisplayDeviceInfo`).

## Boot-time GPU/CPU settings (`IMG/vendor/etc/init/hw/init.bxtp_gm.rc`)

| Line | Statement | Trigger / mixin |
|---|---|---|
| 567 | `export INTEL_DEBUG heur32` | `on early-init`, mixin `graphics/mesa` |
| 568 | `export MESA_LOADER_DRIVER_OVERRIDE iris` | same |
| 611 | `write /sys/class/drm/card0/gt_min_freq_mhz 300` | `on post-fs`, mixin `camera/ipu4` |
| 442-453 | `cpuidle/state1..3/disable 1` for cpu0-3 | `on init`, mixin `kernel/gmin64` |
| 456-467 | `cpuidle/state1..3/disable 0` for cpu0-3 | `on property:sys.boot_completed=1` |
| 1334 | `write /sys/power/wake_lock nosleeptillbrooklyn` | `on boot`, mixin `suspend/never` |

GPIO exports (same file):

| GPIO | Comment in rc | Lines |
|---|---|---|
| 466 | `# Dirana Reset OUT GP 32 (434 + 32)` | 223-233 |
| 460 | `# Dirana Bootstate IN 26 (434 + 26)` | 236-245 |
| 458 | `# Saturn Reset OUT GP 24 (434 + 24)` | 260-269 |
| 464 | `# Saturn Bootmode OUT GP 30 (434 + 30)` | 272-280 |

## Ethernet switch hardware ID

`IMG/vendor/etc/init/hw/init.bxtp_gm.rc:17-69`: `on property:persist.vendor.harman.hardwareid=<id>` triggers set `vendor.harman.ethernetswitch` to `bcm` for ED, DV1, DV2, DV4, DV6, PV1, MY22PV01-MY22PV05, PV1BCMX28, MY22PV07, MY22PV08. They set it to `mrvl` for MY23DV0, MY23DV1, PV1MVLX28, MY24DV1. Canonical: [platform/ethernet_networking.md](../platform/ethernet_networking.md).

## Unverified

- Native Linux probe06: i915 bound to PCI 8086:5a84 with card0 and renderD128 — needs: retained dmesg/sysfs capture from the probe run.
- Native Linux probe06: Mesa 23.2.1, iHD 22.3.1, libva 2.14.0, Vulkan loader 1.3.204 staged under `/opt/graphics` — needs: build manifest or file listing.
- Native Linux probe06: EGL 1.5, renderer `Mesa Intel(R) HD Graphics 505 (APL 3)`, OpenGL ES 3.2 Mesa 23.2.1; 256-draw FBO readback pixel (64,192)=RGBA 64,192,64,255; render sequence 2 to 0xD, reset count 0 — needs: `gpu-render-test` output log.
- Native Linux probe06: Vulkan device 8086:5a84 API 1.3.255; VA-API iHD API 1.14 with MPEG2/H264/JPEG/VP8/HEVC/VP9 decode profiles — needs: `vulkaninfo --summary` and `vainfo` output.
- Native Linux probe07: kernel `4.19.283-elk-linux-probe-r07`, boot image 97,849,344 B, SHA-256 `197098cd51b0f76d87d5f6ca1f797a7a965b440aa365cbe14fd344c6340b8666`, QEMU checks passed, not booted on radio — needs: the image file and QEMU log.
- Native Linux 7.3.5-probe-stable02 i915 framebuffer output with automatic panel init — needs: stable02 boot log.
- EGL version `1.4 Android META-EGL`; GLES vendor `Intel`; GLES version string `OpenGL ES 3.2 Mesa 21.1.5` reported at runtime — needs: `dumpsys SurfaceFlinger` GLES section (Mesa 21.1.5 is evidenced only by library strings).
- GLES extension list (s3tc, rgtc, bptc, astc_ldr, ETC1, geometry/tessellation shader, `GL_INTEL_conservative_rasterization`, etc.) — needs: runtime GL extension dump.
- Vulkan not used by any runtime component; SurfaceFlinger uses GLES only — needs: `dumpsys SurfaceFlinger` RenderEngine line / process maps.
- RenderEngine type SkiaGL; protected context unsupported; program cache 3; image cache 27; framebuffer cache 3 — needs: `dumpsys SurfaceFlinger` RenderEngine section.
- Max graphics buffer producers 4096; ~129 visible layers — needs: `dumpsys SurfaceFlinger` capture.
- HWC overlay capabilities (multiple overlays, YUV-to-RGB, HW scaling/rotation/alpha blending) and HWC flags "explicit sync, high quality scaling" — needs: iahwcomposer log lines or `dumpsys SurfaceFlinger --hwc`.
- Gralloc buffer format list (RGBA_8888 ... 0x100) as gralloc-supported formats — needs: gralloc/mapper capability dump.
- Decode/encode engine naming (`VPU` in logcat) and decode-path step list — needs: logcat lines.
- GL driver loading time ~45 ms; ANGLE not used — needs: `dumpsys gpu` capture.
- `gt_min_freq_mhz 300` is required for IPU camera integration — needs: source rationale; the rc only places it in mixin `camera/ipu4`.
- C-state disable is for deterministic init timing — needs: source rationale.
- System never enters kernel suspend at runtime — needs: full-uptime kernel log; the `nosleeptillbrooklyn` wake_lock write is evidenced, the runtime outcome is not.
- Recommended playback settings (H.264/H.265 HW, 1080p60, NV12, SurfaceView over TextureView) — needs: playback tests on the unit.
- Triple-buffer latency and shared-memory (no VRAM) statements — needs: measurement; Apollo Lake shared memory is a datasheet fact not cited here.
