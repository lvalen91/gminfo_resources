# Display Subsystem Specifications

Platform: ICE, Intel Apollo Lake (gminfo3.7). AAOS runtime data from Y181B (build `W231E-Y181.3.2-SIHM22B-499.3`); static display-link analysis from Y175 images. EV (470, Qualcomm) not covered.

Evidence tags:

| Tag | Source |
|---|---|
| `ENUM` | `evidence/enumeration/Y181/enumeration_report.txt` (live dumpsys SurfaceFlinger/display) |
| `DINFO` | `evidence/enumeration/Y181/jun2026/raw/display_info.txt` |
| `DISP` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/dumpsys_display.txt` |
| `SFC` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/sf_composition.txt` |
| `Y175` | `/Volumes/Y175_cleanroom/os` |
| `Y175B` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emmc_dump/Y175_bench/EMMC/Y175B_partitions/` |
| `OTA` | GHS OTA part `85098662`, `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y181/85098662` (identical SHA-256 in Y175, Y177, Y181B folders) |
| `VIP` | VIP application `85759599`, `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y175/USB_Files/85759599` |
| `TI` | TI DS90UB949-Q1 datasheet SNLS452B (vendor document) |

## Y175 panel ownership and initialization — verified 2026-11-17, extended 2026-11-17

### Evidence and address conventions

| Source | SHA-256 |
|---|---|
| `OTA` 85098662 (14,929,956 B) | `317ae85ccf759476755411e66593dde9f879a43732cd342b4e101e4026535ed3` |
| `Y175/vendor/bin/remote_display` | `51e50927ed5bd216bdd43e012ceb4bb0376d09b7a1ce077f1c8726547f323e9a` |
| `Y175/vendor/lib64/hw/lvds_input.default.so` | `003f377c840a4ad96fae97b8d96713eb15c0576c839829ea3889eb0c56d7e014` |
| `Y175/vendor/calibrations/CalSets.db` | `15d22e32b6a7efd55ead4441c54fc42bb32c8855ae1abdde78cf121235822737` |
| `Y175/vendor/lib/modules/ti949_serdes.ko` | `31c6e80a48a572ec6f5ada60db7e05f0a5b3ea46a3dd6923eaac6f83f22b63e8` |
| `Y175B/ghs_isys_a.img` | `13e168dd9ff073f2c40ef1fb42ed44627474554dbf9d4a2f23879a8c77f525a0` |
| `Y175B/calibration.img` | `5b4eea2f31b5974390e1cb327b539f6d234f69e049b3be7707c541a09955e7ad` |
| `VIP` 85759599 | `d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239` |

The GHS display-server addresses below are server-local (bases `0x200000/0x400000/0x600000` of the reconstructed `.display_i2c` sections). They are not raw OTA offsets.

### Video, resolution and early configuration

Physical chain: Intel video → HDMI → DS90UH949-Q1 serializer → FPD-Link III → DS90UB948 deserializer → OpenLDI/LVDS panel. For part identification, see `hardware/teardown.md`. Per `TI`, the 949 is an HDMI-input serializer.

| Component | Finding | Evidence |
|---|---|---|
| Y175B calibration | `calibration.img` contains `87846432.AA.08.cmod` (34 occurrences); `/database/CalSets.db` (2,752,512 B, SHA-256 `f387e1d89b1f68cbea51bba4dabaef08b71156c247740b7133e0dc22ea7233f0`) `AllCalSets` row `CalName=SCREEN_RESOLUTION`: `CalValue=4`, `OverRiden=8`, `CalType=4`, `CalDefFileName=GIS738_RVCVIDEOROBUSTNESSREQUIREMENT`; `ModuleData` row `ModID=8`: part 87846432, DLS `AA`, `/mnt/vendor/calibration/applied_overrides/87846432.AA.08.cmod` | `Y175B/calibration.img` (`debugfs dump`, `sqlite3 -readonly`) |
| GHS native calibration table | `ghs_storage.img` has `CALIBRATIONS` records at 0x10000 and 0x50000; selector byte at record offset `0x48 + 0x2f × 0x100`: 4 at 0x12f48, 2 at 0x52f48; `EARLY_CALS` sector (offset 0) is zero | `Y175B/ghs_storage.img` (read) |
| GHS `Calibrations` server | loads table at 0x201021; reads row 0x2f (`SCREEN_RESOLUTION`) as s32 at 0x201424; sends 8-byte message at 0x201444; geometry case 4 = 2400×960 at 0x201614; copy selection by higher sequence at 0x200f9e | `OTA` disassembly (server-local) |
| GHS `gvtg_server` | `ConnToCalibrations_GPU`; reads 8-byte message at 0x200074; EDID index use at 0x2054ff; port 2 indices 2/3/4 = 1280×768 / 1920×1080 / 2400×960 | `OTA` disassembly (server-local) |
| GHS EDIDs | 128-byte EDIDs at `ghs_isys_a.img` offsets 0xde9fae (1280×768, 69.05 MHz), 0xdea02e (1920×1080, 138.08 MHz), 0xdea0ae (2400×960, 153.98 MHz); checksums valid | `Y175B/ghs_isys_a.img` (read) |
| `remote_display` | strings `SCREEN_RESOLUTION`, `CAMERA_RESOLUTION`, `/sys/module/drm/parameters/edid_firmware`, `/dev/block/by-name/ghs_storage`; started by `init.remote_display.rc` | `Y175/vendor/bin/remote_display` |
| Kernelflinger | `bootloader_a.img` contains `harman0960p.bin`, `harman1080p.bin`, `harman0768p.bin` (2 each) and `drm.edid_firmware=HDMI-A-1:edid/` (6); selector parse at `ghs_storage` +0x60; case 4 → 0960p, 3 → 1080p, other → 0768p; ELF offsets 0x301288 and 0x7d022c | `Y175B/bootloader_a.img` (strings read; branch logic from disassembly) |
| AAOS composer | `android.hardware.graphics.composer.intel@2.3-service`, `hwcomposer.broxton.so` | `/Volumes/Y181B_cleanroom/os/vendor/` |

Live Y181B mode: single 2400×960 mode at 60.001434 Hz (`DINFO:26`).

### Link initialization and panel commands

GHS display context at 0x600000: serializer 0x0c, deserializer 0x2c, faceplate/panel controller 0x12 (7-bit). The serializer reinit is at 0x2009e2. Main is at 0x201189. The link-mode readback at 0x20081f checks `0x5A` bits 0x80 and 0x04. The delay helper at 0x203f07 divides by 1,000,000 (µs units). Source: `OTA` disassembly (server-local).

Register tables (read from binaries):

| Table | Bytes (reg:val) | Location |
|---|---|---|
| Serializer, 9 pairs | `07:96 08:96 71:50 78:50 03:da 0d:0f 0e:77 72:24 79:24` | `ti949_serdes.ko` file offset 11680 (0x2DA0); `OTA` offset 14601390 (0xDECBAE) |
| Serializer, 2 further pairs | `c2:aa 16:02` | `OTA` offset 0xDECBC0 (follows the 9 pairs); not in the `.ko` table |
| Deserializer, 5 pairs | `1d:23 1e:33 21:11 26:20 27:20` | `OTA` offset 14601412 (0xDECBC4) |

Reset/interrupt GPIO: 467 (PDB/reset) and 449 (interrupt), from the guest kernel `ti949_serdes_pdata` at `vmlinux` file offset 0x2231a60. GHS objects `IOD_GPIO_33` / `IOD_GPIO_15` are the corresponding server-local objects.

Register names (`TI`, short cited facts):

| Reg | `TI` name | Decoded value in table |
|---|---|---|
| 0x03 | General Configuration (default 0xD2) | 0xDA |
| 0x07/0x08 | Slave ID[0] / Alias[0] | 0x96 → 7-bit 0x4B (touch controller) |
| 0x71/0x78 | Slave ID[2] / Alias[2] | 0x50 → 7-bit 0x28 |
| 0x72/0x79 | Slave ID[3] / Alias[3] | 0x24 → 7-bit 0x12 (faceplate) |
| 0x0C | General Status | — |
| 0x16 | BCC Watchdog Control | 0x02 |
| 0x1E | Transmitter Port Select | — |
| 0x20 | Deserializer Capabilities 1 | — |
| 0x5A | DUAL_STS: b7 FPD3_LINK_RDY, b6 FPD3_TX_STS, b5:4 FPD3_PORT_STS, b3 TMDS_VALID, b2 HDMI_PLL_LOCK, b1 NO_HDMI_CLK, b0 FREQ_STABLE | — |
| 0x5B | DUAL_CTL1 | — |
| 0xC6/0xC7 | ICR / ISR | — |

0xC2 and 0xC4: `TI` table text has no entry for these registers. Their function is unknown.

Recovery faceplate init (stock recovery `panelB_init()`): it opens `/dev/i2c-7`, slave 0x12, sends `01 01`, waits 300 ms, and sends `20 ff ff` (960p path). `lvds_input.default.so` references `/dev/i2c-7` and `vendor.ghs.is_virt`.

### Brightness ownership

| Item | Finding | Evidence |
|---|---|---|
| GHS brightness write | 0x200196 emits `20 <lo> <hi>` to 0x12; main writes 0 initially | `OTA` disassembly |
| GHS IPC brightness | callback 0x20045a: length ≥ 9, byte0 ∈ {0x02, 0x11}, byte1 = 0xb1, value = `(byte[5] << 8) \| byte[6]` | `OTA` disassembly |
| Recovery latch | state value 3 from `lifecycle` (`CheckRecoveryMode` non-zero) latches brightness 0x8fc0 and stops the temperature poll; latch is not cleared | `OTA` disassembly |
| Android HAL | `LvdsDevice::init()` reads `vendor.ghs.is_virt`; `setDispBrightness` / `setBacklightLevel` skip direct I2C when true | `Y175/vendor/lib64/hw/lvds_input.default.so` |
| GHS guest-I2C filter | handler 0x200c0d drops guest faceplate writes to 0x20/0x21/0x2a (returns success), drops serializer 0x0c writes and plain reads, allows deserializer writes to 0x1d-0x21 (0x26/0x27 only with recovery latch), does not filter write-pointer-then-read | `OTA` disassembly |
| GHS filter bound width | end register computed in 8 bits (`r15b = (len & 0xff) + reg − 2`) while request `len` is 16-bit | `OTA` disassembly |

### Brightness curve location

`VIP` file offsets (little-endian u16):

| Offset | Content |
|---|---|
| 0xf8338 | 4587, 19068, 17039 (read) |
| 0xf8342 | 21-point table, first values 0, 3277, 5898, 8520, 11141 (read) |
| 0xf8386 | 21-point output table |
| 0xf836e | 11-point control-output table |
| 0xf83de, 0xf8402, 0xf841a | input axes |
| 0x7e6e | `[BCTL] Failed to load calibration for calID %d` (read) |

The `OTA` image has no Global-B tables.

### Actual LTZ/HC calibration overrides

The team decoded the CSM files (gzip, inner XML at 0x368) and joined `CalID` to the base database names.

| Calibration | LTZ part/slot | HC part/slot | Override |
|---|---|---|---|
| SCREEN_RESOLUTION | 87846432 / 08 | 87846432 / 08 | 4 = 2400×960 |
| DISPLAY_BRIGHTNESS_INPUT_TABLE_GLOBALB | 85045371 / 04 | 85045386 / 04 | identical 21-point input curve |
| DISPLAY_BRIGHTNESS_OUTPUT_TABLE_GLOBALB | 85045371 / 04 | 85045386 / 04 | identical 21-point output curve |

Inputs: `0,5,9,13,17,21,25,29,33,37,40,55,60,65,70,75,80,85,90,95,100`.
Outputs: `66,328,655,983,1311,1966,2621,3932,6554,9830,13107,65535,65535,65535,65535,65535,65535,65535,65535,65535,65535`.
The base-definition Global-B failsoft brightness is 17039. These two packages do not override that field.

CAN trial: the unit accepted a change of slot08 `SCREEN_RESOLUTION` from 4 to 2. The owner observed visible tearing. When the owner restored the stock value, the output returned to normal (user-observed). Record: [CALSETSDB trial](../research/eeprom-calibration/CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md#screen_resolution-1280x768-can-trial).

### Native Linux result and live link bring-up

These are native Linux probe images, not AAOS. User-observed results: probe04 showed a blank screen. After the team replayed the stock serdes sequence, display output became visible. On stable02, the display was active after boot with no manual initialization. The tool outputs from these sessions have no retained log; the [Unverified](#unverified) section lists them.

### Probe05 console and diagnostic tooling — 2026-11-17

BusyBox 1.37.0 source archive SHA-256 `3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4` (upstream tarball). User-observed: output became visible after the corrected panel helper ran. The [Unverified](#unverified) section lists the remaining probe05 statements.

### Probe06 corrected build and firmware staging — 2026-11-17

Embedded firmware inputs (from the AAOS cleanroom): `ipu4_cpd_b0.bin` 4,861,952 B, `regulatory.db` 1,412 B, `regulatory.db.p7s` 1,198 B. The [Unverified](#unverified) section lists the Probe06 boot results. For the Probe07 graphics runtime, see [hardware_rendering.md](hardware_rendering.md#native-linux-gpu-acceleration-probe-runs).

## Display panel (live Y181B)

| Property | Value | Evidence |
|---|---|---|
| Panel name | DD134IA-01B | `DINFO:26` |
| manufacturerPnpId | CMN | `DINFO:26` |
| productId | 41268 | `DINFO:26` |
| manufactureDate | week 36, 2020 | `DINFO:26` |
| Address | port=35, model=0x400daead0a7958 | `DINFO:26` |
| Physical display ID | 4615537251352926243 (`local:4615537251352926243`, HWC display 0) | `ENUM` SurfaceFlinger |
| Resolution | 2400 × 960 (2.5:1) | `DINFO:26` |
| Physical size (EDID) | 316 × 126 mm (detailed-timing image size; bytes 21/22 = 32 × 13 cm); diagonal √(316² + 126²) = 340.2 mm = 13.39 in; descriptor strings `DD134IA-01B`, `GM_13.43_CL27` | 2400×960 EDID at `Y175B/ghs_isys_a.img` offset 0xdea0ae (firmware EDID, not a DDC read of the panel) |
| Refresh | 60.001434 Hz; single mode (modeId 1; SF mode id 0) | `DINFO:26,51-52` |
| VSYNC period | 16,666,268 ns | `ENUM` SurfaceFlinger |
| Presentation deadline | 14,666,268 ns | `DINFO:26` |
| App VSYNC offset | 2,500,000 ns | `DINFO:26` |
| DPI | 192.911 × 193.523; density 200 (scale 1.25) | `DINFO:26`; `ENUM` (`density=1.25`) |
| HDR | `mSupportedHdrTypes=[]`; max luminance 500.0, max average 500.0, min 0.0 | `DINFO:26` |
| Color modes | `[0]` (ColorMode::NATIVE); wide color built-in display 0; color management 1 | `ENUM` |
| Flags | `FLAG_DEFAULT_DISPLAY, FLAG_ROTATES_WITH_CONTENT, FLAG_SECURE, FLAG_SUPPORTS_PROTECTED_BUFFERS` (+`FLAG_TRUSTED` in DisplayInfo) | `DINFO:26,75` |
| App area | `app 1416 x 960`; `largest app 1416 x 2116`, `smallest app 960 x 865` | `DISP:75` |
| minimalPostProcessingSupported | false | `DISP:75` |

## SurfaceFlinger (live)

```
Build configuration: [sf PRESENT_TIME_OFFSET=0 FORCE_HWC_FOR_RBG_TO_YUV=0 MAX_VIRT_DISPLAY_DIM=0 RUNNING_WITHOUT_SYNC_FRAMEWORK=0 NUM_FRAMEBUFFER_SURFACE_BUFFERS=3]
Sync configuration: [using: EGL_ANDROID_native_fence_sync EGL_KHR_wait_sync]
Touch timer: off
Content detection: off LayerHistory{size=115, active=0}      (jun2026: size=121)
app phase 2500000 ns, SF phase 3000000 ns, app duration 17166268 ns, SF duration 13666268 ns
HWC min duration 0 ns, present offset 0 ns
mScreenAcquired=1 mPrimaryHWVsyncEnabled=0 mHWVsyncAvailable=1
```

Source: `ENUM:6983-7030`; `evidence/enumeration/Y181/jun2026/enumeration_report.txt:7111`. `SFC:7` gives `HWC missed frame count: 63` (2026-09-09 capture).

This is the composition state in the 2026-09-09 capture (`SFC`, a `grep`-filtered `dumpsys SurfaceFlinger`, with gm_ccpa `CarPlayActivity` in the foreground):

| Item | Value | Line |
|---|---|---|
| Display composition state | `usesClientComposition=true usesDeviceComposition=true flipClientTarget=false reusedClientComposition=false` | `SFC:24` |
| HWC support | `wideColorGamut=false hdr10plus=false hdr10=false hlg=false dv=false metadata=0` | `SFC:26` |
| HWC layers | 10; composition 9 `CLIENT`, 1 `DEVICE` (requested type `DEVICE` for all 10, `SFC:9-18`) | `SFC:53-62` |
| Layer frames | `0 0 2400 960`; `0 0 1605 960`; `1605 118 2400 960` (×2); `2370 457 2400 621`; `2362 118 2400 960`; `0 0 2400 118`; `0 0 189 960`; `0 0 2400 95`; `0 865 2400 960` (the `DEVICE` layer) | `SFC:53-62` |

## Display manager (live, `DISP`, `ENUM`)

| Item | Value |
|---|---|
| Display adapters | LocalDisplayAdapter, VirtualDisplayAdapter, OverlayDisplayAdapter (`mOverlays: size=0`) |
| Display devices | 1 |
| `mBrightnessDefault` / `mScreenBrightnessRangeDefault` | 0.39763778 |
| `mBacklightMinimum` / maximum | 0.035433073 / 1.0 |
| Dim config | 0.05 |
| VR range / default | 0.307087-1.0 / 0.33464 (`DISP:116-118`) |
| `mUseSoftwareAutoBrightnessConfig` | true (`DISP:119`) |
| `mAllowAutoBrightnessWhileDozingConfig` | false (`DISP:120`) |
| `mLightSensor` | null (`DISP:103`) |
| `useAutoBrightness` (power request) | false (`DISP:107`) |
| `mMinimumBrightnessCurve` | (0.0, 0.0), (2000.0, 50.0), (4000.0, 90.0) (`ENUM`) |
| `SimpleMappingStrategy` `mSpline` (lux → brightness) | (0.0, 0.23228346), (50.0, 0.38976377), (300.0, 0.5472441), (720.0, 0.78346455), (2000.0, 0.98031497); `mMaxGamma=3.0` (`DISP:241-243`) |
| `remote_display` service | stopped (`evidence/enumeration/Y181/jun2026/raw/init_services.txt:82`) |

## System UI layout

Source: code-derived sizes in [`../analysis/platform_faq.md`](../analysis/platform_faq.md#16-display-geometry-windowed-mode-vs-immersive) §16 (GMSystemUI and framework dimens at density 200; `services.jar` `DisplayPolicy`); live `app 1416 x 960` (`DISP:75`).

| Region | Position | Size |
|---|---|---|
| Dock (`LeftBar`, left) | (0, 0) | 189 × 960 |
| Status bar (top) | y 0 | height 118 |
| App content (CardView shown) | (189, 118) | 1416 × 842 |
| CardView (right) | (1605, 118) | 795 × 842 |
| Immersive app (status and navigation bars hidden) | (0, 0) | 2400 × 960 |

Non-whitelisted and third-party apps render in 1416 × 842. Whitelisted apps can overlay the CardView. Apps that request the standard Android immersive overlay SystemUI render at 2400 × 960 — user-verified (logs, code analysis, screenshots). Enforcement: `services.jar` `DisplayPolicy.layoutCardView` / `getNonDecorDisplaySize` / `needHideCardView` ([platform_faq.md §19](../analysis/platform_faq.md#19-window-modes-and-cardview-bounds-enforcement)).

## Unverified

- Render intent Colorimetric; dataspace Unknown (0); frame-rate override not supported; idle timer off — needs: dumpsys SurfaceFlinger lines.
- Layer names for the HWC layer frames (Wallpaper BBQ wrapper, `zeno.carlink/MainActivity`, LeftBar, ScreenDecorOverlay) and "129 visible layers" — needs: unfiltered `dumpsys SurfaceFlinger` layer capture (`SFC:53-62` lists frames without layer names).
- Buffer-queue configuration (max acquired 2, dequeued 1, RGBA_8888, stride 2432, slot states) — needs: SurfaceFlinger buffer-queue dump.
- Missed frames 566 HWC / 536 GPU and static-screen percentage table — needs: the capture they came from (`SFC` shows 63 HWC missed).
- RenderEngine: EGL 1.4 Android META-EGL, GLES vendor Intel, `OpenGL ES 3.2 Mesa 21.1.5`, protected context unsupported, caches 3/27/3 — needs: `dumpsys SurfaceFlinger` RenderEngine section.
- Status-bar/left-bar inset values beyond the cited §6/§16 sources — needs: WindowManager insets dump.
- Optimal surface configuration recommendations (SurfaceView, DEVICE composition, opaque layers) — needs: tests on the unit.
- GHS server-local addresses (0x201021, 0x201424, 0x201444, 0x201614, 0x200074, 0x2054ff, 0x200f9e, 0x2009e2, 0x201189, 0x20081f, 0x203f07, 0x200196, 0x20045a, 0x200c0d) and their described behaviour — needs: saved disassembly listing of the reconstructed `.display_i2c`/`gvtg_server`/`Calibrations` servers (not re-run for this revision).
- Kernelflinger read-call addresses 0x12801186 / 0x12801105 and SPI ELK read call 0x128011e5 — needs: saved disassembly.
- GPIO 467/449 from `vmlinux` offset 0x2231a60 — needs: saved read of `ti949_serdes_pdata`.
- Stock `ti949_serdes.ko` sequence: PDB low 10 ms / high 100 ms; read 0x5A, write 0x5B = 3 or 4 from bits [5:4]; 9-pair table; 10 ms; 5-pair deserializer table; clear 0x5B bit 5 ("errata #3"); delayed `apply_errata1` (500 jiffies) writing indirect regs 0x40/0x41/0x42; `set_mode_ctrl`; `enable_intb` (0xC4=0x00, read 0xC7, 0xC2=0xAA, 0xC6=0x41) — needs: saved disassembly listing of the module.
- `ti949_serdes.ko` concurrency/teardown observations (shared `i2c_client` address field without `serdes_mutex` in IRQ/errata paths; probe-failure resource leak; `remove()` not cancelling delayed work) — needs: saved disassembly listing.
- Remote slave alias 0x28 does not ack after link bring-up — needs: retained bus-scan output.
- Live serializer 0x03 read 0xD2 before writes; 0x5A read 0xCD before and after tables; deserializer 0x1C read 0x3B; 0xC7 read 0x60 — needs: retained probe session log.
- Post-bring-up scan acks 0x0c, 0x12, 0x2c, 0x4b on `/dev/i2c-10` (`i2c_designware.7`, PCI 0000:00:17.3); faceplate reg 0x0F changed 0x07→0x02 — needs: retained probe session log.
- maXTouch info block at 0x0000 `a4 3e 10 aa 21 40 28 75 fa 00 f2 17 00 25 c2 17` (family 0xA4, variant 0x3E, 33×64 matrix, 40 objects); T5 at 0x1845 size 11; T100 report IDs 0x3a-0x5d; touch coordinates (2135,41), (2399,657), (2271,97), (2394,782) with DETECT bit clear — needs: retained probe session log.
- Probe04: `inteldrmfb` 2400×960 stride 9600 32 bpp; the PID1 `paint()` loop overwrote fbdev each second (source: `research/boot-update-recovery/elk-probe-builder/init.c:85-101,184,209`); `kmsshow` (`probe-tools/kmsshow.c`) on CRTC 50 / connector 90 held image; fb 106 → 105 — needs: probe session log.
- Probe05: kernel options (logo, SUN12x22, debugfs, 4 MiB printk), 403 BusyBox applets, `panel-stock --init-link` behaviour, image 24,244,224 B SHA-256 `f4a2816c5dadf91518effb2eb66320497f297157e3024034d5bf48b7ba1499cc`, first-boot `*** buffer overflow detected ***` in helper and PATH_MAX fix, `PANEL: stock link initialization complete on /dev/i2c-10, status=cd` — needs: the image and session logs.
- Probe06: kernel `4.19.283-elk-linux-probe-r06`; embedded firmware SHA-256 `120f0434…c420f` / `eb6f74de…76b0` / `0a0351e7…b28c`; images 25,653,248 B SHA-256 `282944532855e71be8ea2f2b8f4f64b33541f6e0db422e84db06c5113404c4a1` and `a80cf231ee30535fbe8dc70078ae0480b232aa4152559aca895ab0262be70bab`; CAN ELK entry response `7101f000818003`; USB 8087:09ef; IPU firmware 20181222 with 25 video nodes / 9 subdevs / 1 media device; regulatory.db rejected; `/init` at 0.437303 s; fb0 at 1.159639 s; link status 92 then CD — needs: images and boot logs.
- Linux 7.3.5 stable images: occurrence of the helper errors `PANEL: display I2C controller missing or ambiguous` (message source: `research/boot-update-recovery/elk-probe-builder/stable735/panel.c:90`) and `PANEL: reset line 33 identity differs; refusing reset` (not in the retained `stable735/panel.c`, whose line-33 identity check at :38-49 prints `PANEL: reset pin identity not verified`); pinctrl `pin 33 (GPIO_33)` on `INT3452:00`, gpiochip0 78 lines; r01 image SHA-256 `34a92caf9eea8cc488531d47ecbca9f0b5fddf3eefbca663d5ae96ab14c220d6`; helper SHA-256 `2eb7f924ffb7f88fd92fe20660b4f94cd055c59eab36d8545e8ae6f9e8432790`; stable02 image SHA-256 `f9977c166122b86d0839cb253779dba2eb26166938624513d34b966fc886d885`; serializer 0xCD on stable02; only power-button input registered — needs: images and boot logs.
- Native i2c bus numbering (native bus 10 = DesignWare 7 at 00:17.3, guest bus 7) — needs: retained sysfs listing.
