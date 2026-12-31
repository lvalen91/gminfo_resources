# GHS INTEGRITY Hypervisor

**Binary:** SOC_HOSTOS (85098662), INTEGRITY IoT 2020.18.19, Core 23739 / Modules 11500,
GM Version MY22-026, target Intel Apollo Lake (gm-i35). Build path
`/home/mal/gm_release/MY22-026/final/iot/rtos/`.

**Format:** The ELF header claims 32-bit LSB/Intel 80386. The code is actually x86-64
(`movabs`/REX-prefixed instructions, `crt_x64.86`/`libkernel.86_x64`; disassemble as `x86:LE:64`,
not 32-bit, 2026-08-26). The binary is statically linked. Kernel symbols are retained. Task and
application symbol coverage is incomplete.

**Image identity:** All available Y175/Y177/Y181/Y181B copies of `85098662` are byte-identical.
The wrapper is 14,929,956 B, SHA-256 `317ae85ccf759476755411e66593dde9f879a43732cd342b4e101e4026535ed3`.
Removal of the 0x27c wrapper yields the analyzed `hostos.elf` byte-for-byte (SHA-256
`d900af484f466b35f4d9153ddf8adf19482f91d728b707f10fe89d326d4870df`, 14,929,320 B). The two sizes
reconcile exactly: `14,929,956 − 636 (0x27c) = 14,929,320`, not a conflict.

The saved Ghidra project
has 9,424 functions and language `x86:LE:64:default`. Its image base is `0x00200000`.
Its higher-half base is `0xffff800000000000` (kernel absolute references use this base). Addresses below omit it unless noted.

## Scope

This is the GHS INTEGRITY hypervisor's own architecture and RE inventory. It contains:

- the PCI driver table, task list and IPC `ConnTo*` map
- the VMM/VT-d/guest-memory function lists
- the `.boottable`-derived guest/VM configuration (§7A)
- `/dev/ghs/*` + SELinux labels
- the attack-surface catalog (§11)
- the consolidated privacy-capability assessment (§12, formerly split across old §13-15)

**Not here** — these topics are in other documents:

- Boot phases and special boot modes: see `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` (GBUR).
- Recovery, fastbootd and ELK privilege boundaries: see GBUR.
- The EEPROM MEC→ADB-cert bypass chain: see GBUR.
- A/B, BCB and trigger-file mechanics: see GBUR.
- Live binary-provenance and security evidence: see GBUR.
- Byte-level section/offset map of this same image: see `GHS_FILE_MAP_85098662.md` (GFM).
- EEPROM memory map and MEC-bypass mechanism: `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` (ELA).
- SecurityAccess/seed-key/calibration-signature detail: `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md` (GSK).
- Y181→Y177 downgrade/rollback mechanism: `GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt` (GDP).
- AVB/vbmeta parser fuzzing and the confirmed `avb_*` guard-function RE (in `elk_inner.elf`, not `.vmm1`): `VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md` (VPF).

This doc's §6/§11 keep only the static AVB *function-name* inventory, not that guard RE.

**Retired into this doc:** `GHS_PRIVACY_CAPABILITY_ANALYSIS.md` was a 9-line pure redirect stub
that pointed at this doc's former §15 ("privacy-capability-assessment-consolidated"). Confirmed: that
target existed. It is now folded into §12 below, with former §13/§14 (which duplicated §15, see History).
The stub is retired. Nothing else needed migration from it.

## Evidence tags

This doc reuses the platform legend:

- `[C]` confirmed live
- `[V]` verified
- `[FW]`/`[S]` static firmware
- `[inferred]` inference
- `[U]` unverified
- `[X]` external

This doc's own `[FW 85098662; 3-Opus verified 2026-10-10]` tag (independently re-derived from
firmware bytes by three Opus agents) is the `[FW]`/`[V]` tier. `[UNVERIFIED]` is this doc's `[U]`.
Only §7A carries per-claim tags in the source material.

§1, §3-§6, and §8-§11 hold an untagged
static string/symbol inventory (radare2/Ghidra). Treat these as `[FW]`-tier, but treat the
behaviour as unverified unless a tag says otherwise. §12 (privacy capability) is explicitly
capability inference, not measured behaviour. See its own caveats.

## Related

`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`, `GHS_FILE_MAP_85098662.md`,
`GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`, `VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md`,
`EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`, `USB_ADB_SESSION_FINDINGS_2026-10-10.md`,
`HARDWARE_HYPERVISOR_ATTACK_VECTORS.md` (dual-owns the VIP-IPC/ELK-trigger catalog entry),
`../../platform/boot_chain.md`, `../../platform/security.md`, `../../platform/ethernet_networking.md`,
`../../video/display_subsystem.md`, `../../runtime/boot_timing.md`.

---

## 1. System Overview

| Property | Value |
|----------|-------|
| **OS** | INTEGRITY IoT 2020.18.19 — version encoding unknown; see note below |
| **Core Version** | 23739 |
| **Modules Version** | 11500 |
| **GM Version** | MY22-026 |
| **Build Path** | /home/mal/gm_release/MY22-026/final/iot/rtos/ |
| **Vendor** | Green Hills Software |
| **Target Platform** | Intel Apollo Lake (gm-i35) |

```
┌─────────────────────────────────────────────────────────────────────┐
│                    HARDWARE LAYER                                    │
│  Intel Apollo Lake SoC (Broxton)                                     │
│  • 4x CPU cores (x86-64)                                             │
│  • Intel IPU4 (Camera)                                               │
│  • Intel HD Graphics (Gen9)                                          │
│  • Intel HECI (Management Engine)                                    │
│  • Intel LPSS (UART, I2C, SPI)                                       │
├─────────────────────────────────────────────────────────────────────┤
│                    GHS INTEGRITY HYPERVISOR                          │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │ VMM (Virtual Machine Monitor)                                │    │
│  │  • VMX (Intel VT-x)                                          │    │
│  │  • VT-d (IOMMU)                                              │    │
│  │  • EPT (Extended Page Tables)                                │    │
│  │  • Guest Memory Management                                    │    │
│  ├─────────────────────────────────────────────────────────────┤    │
│  │ Kernel Services                                              │    │
│  │  • Task/Thread Management                                    │    │
│  │  • Memory Management                                          │    │
│  │  • Interrupt Handling                                         │    │
│  │  • IPC (Inter-Process Communication)                          │    │
│  ├─────────────────────────────────────────────────────────────┤    │
│  │ Device Drivers                                               │    │
│  │  • PCI Device Drivers                                         │    │
│  │  • Passthrough Drivers                                        │    │
│  │  • I/O Device Management                                      │    │
│  ├─────────────────────────────────────────────────────────────┤    │
│  │ Security Services                                            │    │
│  │  • Trusty TEE (Keymaster, Gatekeeper)                         │    │
│  │  • Secure Boot Validation                                     │    │
│  │  • Android Verified Boot (AVB)                                │    │
│  └─────────────────────────────────────────────────────────────┘    │
├─────────────────────────────────────────────────────────────────────┤
│                    GUEST VM (Android)                                │
│  • Linux Kernel                                                      │
│  • Android Framework                                                 │
│  • GM Applications                                                   │
└─────────────────────────────────────────────────────────────────────┘
```

> **INTEGRITY IoT 2020.18.19 version encoding (external, unresolved):** No public documentation of
> the "INTEGRITY IoT" version scheme was located. The `2020.18.19`/Core 23739/Modules 11500 encoding
> is unasserted. Do not cite "2020" as a calendar year without a GHS source. INTEGRITY-178B uses an
> unrelated version format, `IN-ICR750-0101-GH01_Rel`.

Boot sequence and boot-command construction are owned by
[GBUR §1](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#1-ghs-boot-process). This doc does not duplicate them here.

### Guest-side hypervisor evidence and GHS partitions

*(Folded from retired `UPDATE_PROCESS_ANALYSIS.txt` §3.1-3.2, original analysis 2025-12-28, source
`analysis/adb_Y181/gm_enum_20251220_081558/raw/`.)*

These items confirm from the Android-guest side that it runs under GHS, independent of the hypervisor-side RE above:

- `cpuinfo`: `hypervisor` flag present on all 4 CPU cores.
- Kernel config: `CONFIG_GHS_GUEST_COMMS=y`, `CONFIG_GHS_PARAVIRTUAL_SUPPORT=y`,
  `CONFIG_GHS_VMM_BOOTLOADER_CONTROL=y`, `CONFIG_ANDROID_GM_GHS_MMC=y`, `CONFIG_SND_GHS_PCM=y`,
  `CONFIG_HYPERVISOR_GUEST=y`.
- Property `[ro.boot.trustyimpl]: [-ghs]` — Trusty is implemented via GHS (see §6 Trusty TEE below).
- VIP log (`VIP_log_2B.174.4.1_10JUL24.txt`): `[PLC] plc_timer_value for Hypervisor Startup Timeout
  = 300`.

GHS image partitions (source: `partitions.txt`):

| Partition | Device | Purpose |
|----------------|--------|----------------------------|
| `ghs_isys_a` | vda1 | GHS INTEGRITY image (A) |
| `ghs_isys_b` | vda2 | GHS INTEGRITY image (B) |
| `ghs_storage` | vda3 | GHS persistent storage |
| `ghs_abl_update` | vda4 | CSE+ABL SPI reflash capsule, not a runtime stage ([BOOT_TRUST_ANCHOR_AND_KEYS.md §3](BOOT_TRUST_ANCHOR_AND_KEYS.md#3-soc_abl--elk-kernelflinger-and-ghs_abl_update)) |
| `ghs_log` | vda24 | GHS logging |

`ghs_storage` (vda3) carries the `EARLY_CALS` record when AAOS `remote_display`
finds that `SCREEN_RESOLUTION` differs from the kernel's `edid_firmware`
selection. The 2026-12-05 trace identifies Kernelflinger as the reader of that
record. The trace also identifies the GHS GPU server as a separate consumer of
the resolution enum from GHS `Calibrations`.
[Display resolution and link initialization](../../video/display_subsystem.md#video-resolution-and-early-configuration).

---

## 3. PCI Device Drivers

| Driver | Hardware | Purpose |
|--------|----------|---------|
| `IntelIpu4` | Intel IPU4 | Camera image processing |
| `gen9` | Intel HD Graphics | GPU passthrough |
| `gmch` | Intel GMCH | Memory controller |
| `hda_mm_init` | Intel HDA | Audio controller |
| `heci` | Intel HECI | Management Engine interface |
| `LpssUart` | Intel LPSS UART | Serial ports |
| `LpssI2c` | Intel LPSS I2C | I2C bus |
| `spi` | Intel SPI | SPI bus |
| `sdhc` | SD Host Controller | eMMC/SD storage |
| `sdhc_passthru` | SD Passthrough | Storage virtualization |
| `i8254x` | Intel NIC | Ethernet controller |
| `xhc` / `xhci` | USB xHCI | USB 3.0 controller |
| `ehci` | USB EHCI | USB 2.0 controller |
| `xdci` | USB xDCI | USB device controller |
| `gpio` | Intel GPIO | GPIO controller |
| `p2sb` | Intel P2SB | Sideband interface |
| `gm_eth` | GM Ethernet | Ethernet passthrough |
| `gm_wifi` | GM WiFi | WiFi passthrough |
| `gm_audio` | GM Audio | Audio passthrough |
| `uart` | UART | Serial passthrough |
| `i2c` | I2C | I2C passthrough |

The firmware has 22 PCI driver registration records (`__ghsentry_pci_device_driver_*`, byte-verified
in FW 85098662). The table shows 21 rows, because `xhc` and `xhci` are two distinct registration
records that this table joins into one row.

---

## 4. GHS Tasks (Processes)

Server address spaces are enumerated from the boottable (§7A.1, 19 server address spaces). String-inventory entries are cross-referenced to it.

| Task | Purpose |
|------|---------|
| `VMM1_InitialTask` | Android Virtual Machine Manager |
| `Camera_InitialTask` | Camera subsystem management |
| `Audio_InitialTask` | Audio subsystem management |
| `GPU_InitialTask` | GPU/Display management |
| `Chimes_InitialTask` | Chime/alert sounds |
| `Dirana_InitialTask` | Dirana audio DSP |
| `DisplayI2C_InitialTask` | Display I2C interface |
| `VIP_InitialTask` | VIP MCU communication |
| `Lifecycle_InitialTask` | System lifecycle management |
| `OTA_InitialTask` | OTA update handling |
| `Lines_InitialTask` | Lines/graphics |
| `Calibrations_InitialTask` | Calibration data |
| `TEE_Keymaster` | Trusted keymaster |
| `TEE_HW_Crypto` | Hardware crypto |
| `TEE_Gatekeeper` | Gatekeeper server  [`.tee_gatekeeper` section confirmed GHS_FILE_MAP_85098662.md; §7A.1 boottable] |
| `TEE_Router` | TEE router — fans tipc to TEE_* servers (`TEEAtt` is a VMM1 connection here, not a separate AS; see §7A.4) |
| `TEE_Storage` | Secure storage server  [§7A.1 boottable] |
| `Audit` | Security audit log server (.audit section, GHS_FILE_MAP; §7A.1); see ghsaudit.log note below |
| `EMMC` | eMMC mux server (.emmc_mux section; GHS mediates eMMC to guest; §7A.1) |

### Y175B native calibration registry

The GHS `Calibrations` server loads 232 named entries from its native table
(version 3.5 in the Y175B dump). The registry starts at raw `ghs_isys_a.img`
offset `0xdca0ea` in `.calibrations.data`. Each compiled definition is `0x228`
bytes, with a name at `+0x00` and a type code at `+0x100`. The matching saved
value starts at `0x48 + row × 0x100` within a `CALIBRATIONS` record in
`ghs_storage`. The boot code initializes the host services below at server-local
`0x201411`, called from `0x201d61`. [Record selection and display mode](../../video/display_subsystem.md#video-resolution-and-early-configuration).

| Host consumer | Use observed in startup code |
|---|---|
| GPU (`gvtg_server`) and VMM | Separate messages carry `SCREEN_RESOLUTION` at `0x201444` and `0x201a5f`. |
| Camera | Configuration blobs and lengths, display dimensions, video and guideline availability, on/off and speed hysteresis, fault tolerance, and `CAMERA_WORKAROUNDS`. The configured packet is assembled at `0x20159e` and sent through connection `0x10`. |
| Lines | Camera geometry, parking and cross-traffic overlay positions, guideline geometry, steering parameters, and display resolution. Also receives the value derived from `RVS_PRESENT_STATUS` and `RVS_STD_VIEW_DISTORT_FACTOR` at `0x20138c`. The packet goes out at `0x201a37`. |
| Chimes | Gain, theme, driver position, routing, turn-signal level, pulse time, amplifier type, and all 161 Theme 0 event records. The `0x201545` loop copies 40 bytes per event from the saved table into the `0x19a0`-byte packet sent at `0x201563`. |
| Dirana | Receives the `FM_Antenna2Type` selector at `0x201a87`. |

The startup trace accounts for 229 unique rows. This total includes the 161 indexed chime
records. Three more are defined in the compiled registry and present in the
saved table layout. A downstream host read for those three remains unverified.
These are static code observations for this image. Vehicle equipment and
runtime state determine which configured features activate.

#### Named rows excluding Theme 0 chime event records

| Row (decimal) | Firmware name | Startup consumer |
|---:|---|---|
| 0 | `BEEP_2000_CHIME_GAIN` | Chimes |
| 1 | `BEEP_750_CHIME_GAIN` | Chimes |
| 2 | `GONG_2000_CHIME_GAIN` | Chimes |
| 3 | `GONG_750_CHIME_GAIN` | Chimes |
| 4 | `K_DEFAULT_CHIME_THEME` | Chimes |
| 5 | `K_DRIVER_POSITION` | Chimes |
| 6 | `K_REAR_CHIME_BOOST` | Chimes |
| 7 | `K_THEME_0_LEVEL_OFFSET` | Chimes |
| 8 | `K_THEME_0_VERSION` | Chimes |
| 9 | `K_THEME_1_LEVEL_OFFSET` | Chimes |
| 10 | `K_THEME_1_VERSION` | Chimes |
| 11 | `K_TURN_SIGNAL_LEVEL_DB` | Chimes |
| 12 | `RVS_CAMERA_DISTORT_COEF_1` | Lines |
| 13 | `RVS_CAMERA_DISTORT_COEF_2` | Lines |
| 14 | `RVS_CAMERA_FOCAL_LENGTH_U` | Lines |
| 15 | `RVS_CAMERA_FOCAL_LENGTH_V` | Lines |
| 16 | `RVS_CAMERA_OFFSET_X` | Lines |
| 17 | `RVS_CAMERA_OFFSET_Y` | Lines |
| 18 | `RVS_CAMERA_OFFSET_Z` | Lines |
| 19 | `RVS_CAMERA_OPTICAL_OFFSET_U` | Lines |
| 20 | `RVS_CAMERA_OPTICAL_OFFSET_V` | Lines |
| 21 | `RVS_CAMERA_ROTATION_X` | Lines |
| 22 | `RVS_CAMERA_ROTATION_Y` | Lines |
| 23 | `RVS_CAMERA_ROTATION_Z` | Lines |
| 24 | `RVS_DISABLE_HYSTERESIS_SPEED` | Camera |
| 25 | `RVS_FEATURE_AVAIL_GUIDELINES` | Camera, Lines |
| 26 | `RVS_FEATURE_AVAIL_RCTA_SYMBOLS` | Lines |
| 27 | `RVS_FEATURE_AVAIL_VIDEO` | Camera |
| 28 | `RVS_OFF_HYSTERESIS` | Camera |
| 29 | `RVS_ON_HYSTERESIS` | Camera |
| 30 | `RVS_PRESENT_STATUS` | Lines |
| 31 | `RVS_RCTA_CENTER_U_PIXEL_1` | Lines |
| 32 | `RVS_RCTA_CENTER_U_PIXEL_2` | Lines |
| 33 | `RVS_RCTA_CENTER_V_PIXEL_1` | Lines |
| 34 | `RVS_RCTA_CENTER_V_PIXEL_2` | Lines |
| 35 | `RVS_STEERING_WHEEL_DELTA` | Untraced |
| 36 | `RVS_TEXT_LOCATION` | Lines |
| 37 | `SINGLE_PULSE_ACTIVATION_TIME` | Chimes |
| 38 | `RVS_OVLAY_TRACK_WIDTH` | Lines |
| 39 | `RVS_OVLAY_LINE_OFFSET` | Lines |
| 40 | `RVS_STEER_WHEELBASE` | Lines |
| 41 | `RVS_STEER_INVERSE_FRONT_RATIO` | Lines |
| 42 | `RVS_STEER_INVERSE_REAR_RATIO` | Lines |
| 43 | `RVS_VIEW_HALF_ANGLE_OF_VIEW` | Untraced |
| 44 | `RVS_UPA_CENTER_U_PIXEL_ARRAY` | Lines |
| 45 | `RVS_UPA_CENTER_V_PIXEL_ARRAY` | Lines |
| 46 | `K_UPA_TYPE` | Lines |
| 47 | `SCREEN_RESOLUTION` | GPU, VMM, Camera, Lines |
| 48 | `RVS_OVLAY_LINE_WIDTH` | Lines |
| 49 | `RVS_OVLAY_LINE_LENGTH` | Lines |
| 50 | `RVS_GUIDELINES_TRANSPARENCY` | Lines |
| 51 | `RVS_OVLAY_DELTA_DIST_MARKS` | Lines |
| 52 | `RVS_OVLAY_NUM_DIST_MARKS` | Lines |
| 53 | `RVS_STEER_SATURATION_ANGLE` | Lines |
| 54 | `RVS_CENTLN_START_Y_OFFSET` | Lines |
| 55 | `RVS_CENTLN_HEIGHT` | Lines |
| 56 | `RVS_CENTLN_ENAB` | Lines |
| 57 | `RVS_CENTL_SHOW_VERT_BARS` | Lines |
| 58 | `AmplifierType` | Chimes |
| 59 | `RVS_STD_VIEW_DISTORT_FACTOR` | Lines |
| 60 | `RVS_Hitchview_Configuration` | Camera |
| 61 | `RVS_Image_Configuration` | Camera |
| 62 | `RVS_STEER_REAR_AXLE_OFFSET` | Lines |
| 63 | `RVS_CAMERA_DISTORT_COEF_3` | Lines |
| 64 | `RVS_CAMERA_DISTORT_COEF_4` | Lines |
| 65 | `FAULT_TOLERANCE_TIMER` | Camera |
| 66 | `FM_Antenna2Type` | Dirana |
| 67 | `RVS_STEER_CENTER_OFFSET` | Lines |
| 68 | `K_VALID_CHIME_LOCATIONS` | Chimes |
| 225 | `CAMERA_WORKAROUNDS` | Camera |
| 226 | `P_IPC_AR_CAMERA_PRESENT` | Untraced |

#### Theme 0 chime event records

Prefix each ID below with `THEME0_CHIME_ID_` to obtain the exact firmware
name. IDs are in firmware row order for rows 69–224, followed by rows 227–231.

```text
100 110 111 140 142 165 170 175 176 177 178 179 180 181 185 186 187 188 189 190 195 200 205
220 225 230 235 240 245 250 255 260 265 270 275 280 285 290 295 300 305 310 315 320 325 330
335 340 355 360 365 370 375 380 395 400 405 410 415 420 435 440 445 450 455 460 475 480 485
490 495 500 515 520 525 530 535 540 561 565 566 570 571 575 576 580 581 582 583 584 585 586
601 607 608 615 617 710 711 712 713 715 716 720 721 722 723 770 771 772 773 774 776 777 778
779 780 781 782 783 784 785 786 787 788 789 790 791 792 793 794 795 796 797 798 799 800 801
910 925 926 927 928 935 936 937 938 1461 1462 1465 1495 1496 1497 1498 1499 1500 587 146 147
588 589
```

#### ghsaudit.log format and event codes

The extracted-device file `recovery/ghsaudit.log` (not checked into this repository) contains 65,536 × 16-byte fixed-size records. Each record has the layout: `u32 (client<<16)|type`, `u32 data`, `u64 tick`. A total of 1,224 session-start slots are present. This total does not reconcile with the 29 observed boots (G3 in forensic cache). The event code names are unknown.

> **Audit-log event type codes (external, unresolved):** no public mapping of GHS INTEGRITY audit-log event-type codes was located. The INTEGRITY-178B Common Criteria Security Target describes the audit log conceptually (circular buffer in kernel memory, fixed-format records, authorized-reader access control, success/failure flags). It does not publish the event-type encoding or client/type bitfield layout (the Audit Logging extension's API is customer-only). The 65,536-record capacity with circular overwrite (consistent with the CC description) is the only structural element inferable from public material.

---

## 5. Inter-Process Connections

```
┌──────────────────────────────────────────────────────────────────┐
│                    GHS IPC CONNECTIONS                            │
├──────────────────────────────────────────────────────────────────┤
│                                                                   │
│  VMM (Android Interface)                                          │
│  ├── ConnToAndroidVMM                                             │
│  ├── ConnToVMM_Camera                                             │
│  ├── ConnToVMM_Capture                                            │
│  ├── ConnToVMM_Display                                            │
│  ├── ConnToVMM_Chime                                              │
│  ├── ConnToVMM_Cal                                                │
│  ├── ConnToVMM_OTA                                                │
│  ├── ConnToVMM_OTA_Control                                        │
│  ├── ConnToVMM_EMMCHealth                                         │
│  ├── ConnToVMM_TextLog                                            │
│  └── ConnToVMM_Audit                                              │
│                                                                   │
│  Camera Subsystem                                                  │
│  ├── ConnToCamera                                                  │
│  ├── ConnToCamera_Camera                                           │
│  ├── ConnToCamera_Capture                                          │
│  ├── ConnToCamera_Display                                          │
│  ├── ConnToCamera_I2C                                             │
│  └── ConnToCamera_RvcStatus                                       │
│                                                                   │
│  Audio Subsystem                                                   │
│  ├── ConnToChimes                                                  │
│  ├── ConnToChimes_Chime                                            │
│  └── ConnToDirana                                                 │
│                                                                   │
│  VIP MCU                                                           │
│  ├── ConnToVIP                                                     │
│  └── ConnToVip_Lifecycle_API                                      │
│                                                                   │
│  Trusted Execution Environment                                     │
│  ├── ConnToTEE_Keymaster                                          │
│  ├── ConnToTEE_Storage                                            │
│  ├── ConnToTEE_Router                                             │
│  └── ConnToTEE_TEEAtt                                             │
│                                                                   │
│  System Services                                                   │
│  ├── ConnToLifecycle                                              │
│  ├── ConnToCalibrations                                           │
│  ├── ConnToOTA                                                    │
│  ├── ConnToGPU                                                    │
│  ├── ConnToDisplayI2C                                             │
│  ├── ConnToEMMC                                                   │
│  └── ConnToAudit                                                  │
│                                                                   │
└──────────────────────────────────────────────────────────────────┘
```

The VIP IPC channel (`ConnToVIP`) coordinates EEPROM-bypass and ProtoKey transmission. ELA and GSK
own the mechanisms, respectively. This doc does not restate them (see §11 item 7).

---

## 6. Security Mechanisms

[GBUR's 2026-11-12 provenance note](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#01-y181b-binary-provenance-and-security-evidence-2026-11-12)
maintains the binary fingerprints, extraction boundaries, debugger evidence, historical CVE applicability, and
this image's live/verified security-evidence state.
What follows is this doc's own static function/string inventory only. It is an inventory of compiled
checks, not proof that any of them are live-enforced on a given boot.

<a name="known-cves-and-public-security-research-online-research-2026-11-21"></a>
### Known CVEs and public security research (external)

Five CVEs are publicly assigned against GHS INTEGRITY RTOS. All five date from 2019. All five
apply only to **INTEGRITY RTOS 5.0.4** (not IoT, not automotive, not this version):

| CVE | Component | Type | CVSS 3.0 |
|-----|-----------|------|----------|
| CVE-2019-7714 | Interpeak IPWEBS HTTP server | Stack buffer overflow (Authorization header, 60-byte fixed buffer) | 9.8 Critical |
| CVE-2019-7713 | Interpeak IPCOMShell TELNET prompt | Heap buffer overflow (prompt modifier expansion) | 9.8 Critical |
| CVE-2019-7712 | IPCOMShell `pwd` command | Format string (CWD used as `printf` arg) | 7.5 High |
| CVE-2019-7715 | IPCOMShell TELNET greeting | Format string (`ipcom.shell.greeting` env var) | 7.5 High |
| CVE-2019-7711 | IPCOMShell `prompt` command | Format string (undocumented command) | 7.5 High |

Credit: Tobias Scharnowski and Ali Abbasi (Ruhr University Bochum). Source: [github.com/AlixAbbasi/GHS-Bugs](https://github.com/AlixAbbasi/GHS-Bugs); [opencve.io](https://app.opencve.io/cve/?product=integrity_rtos&vendor=ghs).

**Relevance to this platform:** these bugs target the Interpeak IPCOM/IPWEBS network stack components of INTEGRITY RTOS 5.0.4. This build (INTEGRITY IoT 2020.18.19) is a substantially later version. It is unknown whether these Interpeak components are present, enabled, or reachable on this automotive build. The bugs chain to bypass the Interpeak IPShell jail and reach the INTEGRITY kernel. They are not direct kernel exploits.

**No public CVEs exist for GHS INTEGRITY IoT or any automotive INTEGRITY variant.** The search found
no published conference paper, security advisory, or CVE assignment for a GHS INTEGRITY IoT
hypervisor escape. The search also found none for privilege escalation.
The search also found none for an automotive-platform-specific vulnerability. The GHS INTEGRITY hypervisor itself (kernel, VMM,
address space isolation) has no public independent security evaluation in an adversarial context.
Common Criteria EAL 6+ for INTEGRITY-178B is a formal correctness evaluation, not an adversarial
pentest.

### Android Verified Boot (AVB)

```
VMM Validation Functions:
├── Load vbmeta partition
├── Verify vbmeta signing key
├── Validate vbmeta header
├── Parse vbmeta descriptors
├── Load boot partition
├── Verify boot image signature
├── Validate boot image header
├── Check kernel and ramdisk hashes
├── Verify rollback index
└── Set androidboot.verifiedbootstate

Error Messages:
• "VMM: Error: vbmeta signing key does not match known valid key"
• "VMM: vbmeta: image verification failed!"
• "VMM: ERROR: rollback index is too old"
• "VMM: Error: Android signature verification failed"
• "VMM: Failed to verify slot %s"
```

This is a name/string inventory only. VPF owns the confirmed guard-function RE (`avb_descriptor_validate_and_byteswap`,
`avb_safe_add_to`, `avb_vbmeta_image_verify`, matched to upstream libavb and located in `elk_inner.elf`,
**not** `.vmm1`). This doc does not restate it.

### Trusty TEE

```
TEE Components:
├── TEE_Keymaster - Key generation, storage, crypto
├── TEE_HW_Crypto - Hardware crypto acceleration
├── TEE_Storage - Secure storage (RPMB)
└── TEE_Attestation - Device attestation

Key Files:
├── tee_keymaster.text/data/rodata
├── tee_hw_crypto.text/data/rodata
└── rom.tee_keymaster.data

IPC Channels:
├── tipc_conns (Trusty IPC)
└── ConnToTEE_* connections
```

`TEE_Attestation` above is the IPC label used in the string inventory. §7A.4 narrows this point.
`TEEAtt` is a VMM1-side connection to `TEE_Router`, not its own address space (see §7A.4).

### Secure Boot

```
Boot Security:
├── ABL.secureboot=1
├── CRC error in FLASH, failing
├── SHA-1 hash error in FLASH, failing
├── CRC error in RAM, failing
└── SHA-1 hash error in RAM, failing
```

**History (2026-11-12):** `ABL.secureboot=1` is a cmdline token retained in kernel-log archives
(hit count ~188). It is a cmdline indicator, not a verified secure-boot *state*. The live property
`getprop ro.boot.ABL.secureboot` reads empty. Treat every occurrence of "secure boot" below
as this unverified cmdline token, not a confirmed enforcement state. This also applies to §12's
use of the term. See `../../platform/boot_chain.md`.

---

## 7. VMM (Virtual Machine Monitor)

### Intel VT-x Implementation

```
VMX Functions:
├── ASP_VMX_Init
├── ASP_VMX_InitializeOnBootCpu
├── ASP_VMX_InitVMCS
├── ASP_VMX_SetupMsrBitmap
├── ASP_VMX_MapEptHelper
├── ASP_VMX_UnmapEptHelper
├── ASP_VMX_PostInterrupt
├── ASP_VMX_GetRegister
├── ASP_VMX_SetRegister
└── VMX_Run

VT-d (IOMMU):
├── ASP_VTD_Init
├── Vtd_Initialize
├── Vtd_EnableVtdForDevice
├── Vtd_ActivateDmaRemappingUnit
└── Vtd_InvalidateAfterEnablingDevices
```

**VT-d tables are built at runtime** `[FW 85098662; 3-Opus verified 2026-10-10]`. `Vtd_EnableVtdForDevice`
(va `0x23110b`) indexes the root table by bus. It indexes the context table by `dev*8+fn`. It allocates a 4 KiB
context table on demand from `vtdFreePages`.

There is **no `.vtdpagetable` section** in the image.
That string is an error message only. The guest itself runs `intel_iommu=off` and sees no DMAR. See
§7A.4.

### Guest Memory Management

> Grant/visibility numbers (7830 MiB granted vs 5530 MiB guest-visible) are in §7A.3.

```
Memory Functions:
├── ReadGuestMemory
├── WriteGuestMemory
├── ReadGuestVirtualAddress
├── WriteGuestLMA
├── DirectCopyIntoVAS
├── VMM_GuestRamOffsetToHostPAddr
├── XhcVc_SetGuestMemoryMap
└── XhcVc_SetGuestMemoryOffset

VM Control:
├── ASP_RunGuestVM
├── ASP_ResetVCpu
├── ASP_InjectInterruptInVCpu
├── VMM_PendVCpu
├── VMM_UnpendVCpu
└── VMM_ExitVMCallback
```

---

## 7A. Guest/VM Configuration (boottable-derived)

All items `[FW 85098662; 3-Opus verified 2026-10-10]` unless marked `[UNVERIFIED]`. Source: the
`.boottable` section (section 177, 27 AddressSpace records, 23 Task records, per-AS object and
memory-map tables). Section layout: `GHS_FILE_MAP_85098662.md`. (Full byte-level derivation notes
were kept at a `/tmp` scratch path during this analysis. They are not part of this repo and are not
a resolvable link. The tables below are the durable record of that derivation.)

### 7A.1 Topology: exactly one VM

- **27 INTEGRITY address spaces** = kernel (AS0) + 19 named servers + 6 unnamed VT-d DMA domains + **Guest1 (AS25)**.
  Named servers: VIP, Lifecycle, Audit, Dirana, Chimes, Audio, Camera, Lines, OTA, Calibrations, GPU,
  DisplayI2C, TEE_Router, TEE_Keymaster, TEE_Gatekeeper, TEE_HW_Crypto, TEE_Storage, EMMC, plus **VMM1** (AS24).
- **Exactly ONE VM: Guest1 (Android).** AS25 is the only guest-flagged partition.
  - Flags: 0x4411.
  - Servers: 0x1001. VMM1: 0x1011. DMA domains: 0x2401.
  - Flag-bit meanings are `[UNVERIFIED]`. The grouping above comes from observation.
- **No QNX / cluster guest.** The VIP is an external RH850 MCU reached over `SerialDev1`.
  The GHS `VIP` server is only its peer. Every other AS is a native INTEGRITY server or an
  IOMMU domain.
- VMM1 (`pc_emul`, prio 35) is the pass-through broker and console/log sink. It holds the `Guest_VCpu0..3` links to the vCPU tasks (the GPU server holds its own `Guest1_Core0..3Task` links).

### 7A.2 vCPUs and scheduling

| Item | Value |
|---|---|
| vCPUs | **4**: `Guest1.Initial` prio 30, `Guest1.VCpu1/2/3` prio 29 |
| Priority rank | the **lowest in the system** (TEE_* 40, VMM1 35 ... VIP 100; higher number = higher priority) |
| Guest `/proc/cpuinfo` | 4 processors, "IoT CPU 1.0", family 6 model 92, 1881.6 MHz (agrees) |
| Scheduler | **pure priority; no time partitioning / ARINC-653** |

The scheduler claim rests on two facts. `__PartitionSchedulerInitPtr` (va `0x84a2a8`) = 0. Every
`BSP_Partition*` / `__PartitionScheduler*` symbol is an undefined external. Android therefore
runs in whatever CPU time the servers leave and has no time budget. The vCPU count is data-driven
(`ASP_VMX_SetVcpuQueueAddr`, `ASP_ResetVCpu` with a 0x3000-byte per-vCPU block). The static source of "4"
is the boottable task list plus the DSDT `_PR` CPU0-3.

### 7A.3 Guest memory

| Quantity | Value |
|---|---|
| Physical DRAM | 8 GiB LPDDR4 |
| **Granted to Guest1 by GHS** | **7830 MiB** (0x1_E960_0000) in five RAM regions, plus a **34 MiB read-only IPU frame window** (`Kernel_IpuFbPMR` at GPA 0x3_fde0_0000) |
| Reserved by GHS | **~362 MiB** (8192 - 7830), the kernel, servers, GVT-g/Lines/VMM buffers and DMA PMRs below 4 GiB |
| Guest-visible `MemTotal` | **5530 MiB** (5663432 kB, identical on Y175 and Y181) — this is the AAOS-reported *runtime* figure, not the static grant; see the measured E820 map below for why it differs. |

The MR table byte-confirms the 7830 MiB figure. It is **not an MMIO over-count**. The GPA hole
0x8000_0000-0xFFFF_FFFF (PCI window) is not part of any granted region. The ELF program headers under-report
(RAM0/RAM1 only; RAM2-4 are plain physical ranges), so the boottable MR table is authoritative.

**History (2026-11-12) — measured Y181B recovery map:** the
[recovery USB export](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#02-y181b-recovery-usb-capture-verified-2026-11-12)
supplies the previously unavailable kernel E820 evidence. In the first archive,
`update_cache/recovery/last_kmsg`, lines 3–10, advertises these usable ranges:

| Guest physical range, inclusive | Usable size |
|---|---:|
| `0x00000000–0x0009efff` | 0.62109375 MiB |
| `0x00100000–0x7ffeffff` | 2046.9375 MiB |
| `0x100000000–0x1e6ffffff` | 3696 MiB |
| Total | **5743.55859375 MiB** |

Line 94 reports `Memory: 5638316K/5877304K available`, which includes 238988K
reserved. The denominator is about 5739.55 MiB. Neither this early boot value
nor its available numerator is a later `/proc/meminfo` `MemTotal`. The second
export retains the same E820 ranges and denominator. Its available numerator
is 5638324K, an 8 KiB difference in this boot's reservations.

The observed map narrows the visibility gap. It does not identify why the gap differs
from the statically calculated 7830 MiB guest grant. The old 5780 MiB/RAM4-cap
proposal is a hypothesis, not the measured E820 total. Do not charge the entire
grant-to-`MemTotal` gap to GHS consumption. Do not treat emulator `-m` as an E820
reproduction. Normal-AAOS parity with this recovery map and the VMM1 builder's
range-selection logic still need verification.

The same first-archive kernel log confirms `Hypervisor detected: GHS VMM`
(line 23) and four brought-up CPUs (line 157). It also confirms Intel GVT-g virtual GPU detection
(line 392) and a 124,993,536-sector virtio block disk (line 405). This is guest
enumeration evidence. It does not expose the physical eMMC identity or prove
that every peripheral is directly assigned.

### 7A.4 Device grants (who owns what)

**Granted to Guest1 (18 IODevices):** XHCI0, XDCI, GmEth, GmWifi, GmWifi.1, I2C0, I2C1, I2C2, I2C4, I2C5,
UART0, UART3, SPI0, SPI1, SPI2, Gen9 (GVT-g mediated), DVFS_RESOURCE, PerfMon_Resource. VMM1 holds the same
IODevices. VMM1 brokers interrupts for GmEth/GmWifi.

**Kept by GHS, mediated through VMM1:**

- eMMC/SDHC (EMMC server multiplexes)
- HDA audio (Audio server)
- IPU camera (Camera server)
- I2C3 (Dirana)
- I2C6 (Camera)
- I2C7 (DisplayI2C)
- RTC
- P2SB
- SerialDev0
- The VMM1-mediated GPIO passthrough set (GPIO_0..30, 106, 203)

DMA-visible memory for the passthrough set is confined to the guest GPA map.

**History (2026-11-17):** the GPIO list above is the *VMM1-mediated passthrough set*, not literally
every GPIO pin GHS exposes. In the `display_i2c` server disassembly (`video/display_subsystem.md`), the server holds
its own `IOD_GPIO_33` (panel serializer reset/PDB) and `IOD_GPIO_15` (panel serializer interrupt)
objects directly, not through VMM1. Treat the display path as the known exception to "VMM1 owns all
GPIO." Do not treat it as evidence that the rest of the list is wrong.

**VT-d / IOMMU:** root/context tables are built at runtime (no `.vtdpagetable` section, see §7). Six unnamed
ASes are pure DMA domains: HDA, IPU, Lines, EMMC/SDHC, GPU_Dom_Gen9, GVTG_Dom. The guest runs
**`intel_iommu=off`** (verified), so any DMA isolation must be host-side. No capture shows whether the host VT-d
DMA remapping is actually *enforced at runtime*. Do not assume it (see
`research/provenance/PROVENANCE_AUDIT_AUG2026.md` #16 and `CSE_HECI_ORCHESTRATION_ANALYSIS.md` §6).
The table-building code exists, but runtime enforcement is unverified.

> **Apollo Lake A3960 VT-d errata (external; Intel SA / Red Hat), two CVEs:**
>
> The Apollo Lake Atom x7-A3960 (D0 stepping, CPUID family/model/stepping `6/92/9` = `0x506C9`) has two published VT-d-related privilege escalation CVEs:
>
> - **CVE-2020-24489** (Intel SA for June 2021 microcode): "VT-d context cache invalidation requests may not complete." This is a failure in domain-specific context cache invalidation during certain IOMMU operations. The failure allows a local authenticated attacker to escalate privileges. It affects Apollo Lake D0 (A3930/A3940/A3950/A3960). Microcode fix: **revision 0x44** minimum. Source: [Red Hat KB June 2021 microcode update](https://access.redhat.com/articles/6101171).
>
> - **CVE-2021-0146** (Intel SA for February 2022 microcode): This CVE is an additional VT-d privilege escalation. It also affects Apollo Lake D0 (A3960). Microcode fix: **revision 0x46** minimum. Source: [Red Hat KB February 2022 microcode update](https://access.redhat.com/articles/6716541).
>
> - **APLI-10 erratum** (Intel E3900 Spec Update Addendum, Doc# 612204): "VT-d domain-specific context cache invalidation requests may not complete." There is no silicon fix. A BIOS/firmware update may contain a workaround. This is the same root issue as CVE-2020-24489. Source: [Intel Doc 612204](https://cdrdv2-public.intel.com/612204/612204-002-APL-I%20Spec%20Update%20Addendum.pdf).
>
> **Relevance:** GHS relies on host-side VT-d isolation (the six DMA domains above) to confine passthrough devices. If the microcode on this unit is below rev 0x46, the VT-d context cache invalidation path may have a window. A local attacker with control of a passthrough device or DMA operation could escalate through that window.
>
> The work has **not read** the microcode revision of the actual unit. The read needs the `/proc/cpuinfo` microcode field or a low-level tool. The locked user shell captures do not provide it. This is a **microcode-patchable hardware errata**, not a GHS software bug. It qualifies the host-side IOMMU isolation claim until the microcode revision is confirmed at ≥ 0x46.

**GVT-g:** the GPU server (`gvtg_server`, AS15) mediates the Gen9 GPU (GuC/HuC firmware in the server) and maps the
whole of guest RAM. The guest sees a GVT-g vGPU (`ro.hardware.gralloc/hwcomposer=broxton`).

**TEE:** keymaster, gatekeeper, HW crypto and storage are GHS-side servers (TEE_Router fans tipc connections out to
them). The guest is told `androidboot.trustyimpl=-ghs`. (`TEEAtt` is a VMM1 connection to TEE_Router, not a separate
server. The "TEE_Attestation" box in §6 is a connection, not an address space.)

#### Ethernet initialization and guest ownership code trace (2026-11-14)

| Normalized address / function | Located logic |
|---|---|
| `0x002251b6`, `PciInit` | Sets up MSI resources, creates the legacy PCI domain and calls `PciDomain_InitializeDevices`. |
| `0x002332d1` / `0x00233209` | `pci_initialize_devices` scans PCI and allocates MSI resources; `device_init` dispatches registered driver callbacks, including the initialization callback at driver-record offset `+0x20`. |
| `0x0023c6c0`, `gm_eth_driver_match` | Checks packed PCI vendor/device IDs `157c8086`, `15338086`, `10d38086`, `105e8086`, `15318086`, then calls `Passthru_PciDeviceMatch`. The set includes `8086:1533`, consistent with the documented Intel I210. |
| `0x0023e53e`, `Passthru_PciDeviceMatch` | Matches the device's PCI path against configured passthrough paths and returns the selected binding. This is host resource matching, not an AVTP packet producer. |
| `0x0023c6f8`, `gm_eth_driver_init` | Copies a six-word IO-device descriptor naming `GmEth`, stores device properties and calls `IOAccessor_InitFromList`. A counter limits this registration path to two instances. It does not directly call the PHY/link/RX/TX setup sequence below. |
| `0x02203958`, `__ghsentry_pci_device_driver_gm_eth` | PCI-driver registration record contains the match pointer at `+0x08` and `gm_eth_driver_init` at `+0x20`, matching the generic initialization dispatch above. Their higher-half encodings were checked in the image. |
| `0x0022ec30`, native i8254x initialization routine | Disables interrupts, requests device reset, and on reset success configures link/PHY, receive ring and transmitter, then enables interrupts and sets control bits. This routine's analysis label was temporary; it is not a recovered source-level name. |
| `0x0022e7a4`, `i82544_device_reset` | Performs a bounded reset-bit polling sequence, returning failure if the bits do not clear. |
| `0x0022e95f`, `i82544_link_configure` | Updates NIC control and, for the selected device capability, acquires the PHY software flag, accesses PHY registers and releases the flag. |
| `0x0022ea40` / `0x0022eb78` | `i82544_receiver_configure` / `i82544_transmitter_configure`, with separate RX/TX ring-reset helpers. |
| `0x0022cd26` / `0x0022c9c5` | `KETH_InitializationComplete` and its helper prepare Ethernet buffer/descriptor queues and driver callbacks. This is general host Ethernet infrastructure, not proof of a particular live NIC binding. |

**What this establishes:** GHS contains concrete PCI Ethernet provisioning, generic Intel NIC
link/reset/ring logic and a named GM Ethernet passthrough driver. The current boottable analysis
grants `GmEth` to Android **Guest1**. VMM1 brokers the resource and interrupts. The presence of
the native i8254x driver does not prove that this driver owns the physical I210 on the observed boot.
The GM passthrough path could own it instead. No live driver-binding or function-execution trace was
obtained here.

**What remains unlocated:** two items. The first is an explicit GHS Audio Video Bridging / AVTP transmitter initialization
path tied to the first observed VLAN-2 frames. The second is the precise
power/reset/configuration sequence of the onboard automotive switch. The native chime/audio code and audio-DSP/SSP/TDM resources are
real, but do not alone establish a GHS-to-Bose Ethernet packet call chain.

`GmEth` is available
to the Android guest. An early network path in the AAOS kernel therefore also remains possible,
before DHCP, CarPlay or HMI readiness. The kernel-side `igb_avb` observation is maintained in
[`../../platform/ethernet_networking.md`](../../platform/ethernet_networking.md).

Do not treat a generic GHS `AVB`/verification reference as audio-network evidence. **Android
Verified Boot** is a separate use of that acronym, traced through VMM1. The
[synchronized power-on measurement](../../runtime/boot_timing.md#synchronized-rh850-uart-and-ethernet-power-on-measurement-2026-11-14)
establishes early traffic timing. It does not establish which software owns the initialization.

For the other investigation target, the work located the explicit BCM-replacement wipe decision in
Android `gm_protokey`, reached through security PAL IPC. The work did not recover a direct GHS
handler for it. See the
[validated code path](../../platform/security.md#bcm-replacement-factory-wipe-code-trace-2026-11-14).
This was static analysis only. The work used no device commands, firmware changes or runtime breakpoints.
The work rolled back temporary Ghidra inspection changes and saved no speculative function name.

**This section's relevance to §12:** it is the only targeted live-binding trace attempted against
the "GHS can independently capture/transmit" capability claim below. It found no AVTP producer
and no live driver-binding evidence. See Open Conflicts §2.

### 7A.5 Guest platform (what Linux sees)

- Emulated **i440FX** host bridge (8086:1237), **legacy CF8/CFC** PCI config access.
- **No MCFG, no HPET, no DMAR, no SPCR** table templates exist. Tables supplied: RSDP/RSDT/FACP/FACS, generated MADT, IGS_DSDT, NHLT.
- **IOAPIC with GSI 16-119** (`_PRT`: GSI = 16 + (dev*4+pin) mod 104).
- 8259 PIC and PIT emulated.
- **NHLT** audio topology: 6 SSP endpoints (SSP0 8/16 kHz mono voice, SSP2 8-slot 48 kHz TDM, SSP3 8-ch capture).
- **Two IGS_DSDT SKUs**, identical except the `_PR` P-state package.
  - A: 17 states, top **2400 MHz**.
  - B: 11 states, top **1800 MHz**.
- Both benches report `androidboot.product.hardware.sku=gv221`.
- Guest cmdline adds `no_timer_check` (boot.img) and `clocksource=tsc tsc=reliable acpi_pm_good` (VMM appendix).

---

## 8. Hardware Interfaces

### Camera (Intel IPU4)

```
Functions:
├── IntelIpu4_Initialize
├── IntelIpu4_InitializeResources
├── IntelIpu4_ReadRegister
├── IntelIpu4_WriteRegister
├── StartCapture
├── Camera Capture Expected Heartbeat
└── IpuDebugStats

Firmware: bxtB0_IPU4 (linked in kernel)
```

### Network Stack

```
Ethernet (kethernet):
├── KETH_WritePacket
├── KETH_ReadPacket
├── EtherPacketReceived
├── EtherPacketSent
├── BSP_GetTCPIPReceiveCount
├── BSP_GetTCPIPTransmitCount
└── EthernetSendARP

WiFi Passthrough:
├── gm_wifi_passthru.c
├── gm_wifi_driver_init
└── gm_wifi_driver_match
```

### Audio

```
Components:
├── HDA Audio Controller
├── Dirana Audio DSP
├── Chimes System
└── gm_audio_passthru

Functions:
├── Hda_WriteBdlsForStream
├── AudioServer: Enabled
└── Dirana_InitialTask
```

---

## 9. Android Device Interfaces (/dev/ghs/*)

| Device | Purpose | SELinux Label |
|--------|---------|---------------|
| `/dev/ghs/textlog` | GHS kernel logs | ghs_device |
| `/dev/ghs/audit` | Security audit log | ghs_device |
| `/dev/ghs/snapshot-dbg` | Debug snapshots | ghs_device |
| `/dev/ghs/ipc` | IPC channel | ghs_device |
| `/dev/ghs/cal` | Calibrations | ghs_device |
| `/dev/ghs/camera` | Camera access | ghs_camera_device |
| `/dev/ghs/chime` | Chime control | ghs_device |
| `/dev/ghs/tee-att` | TEE attestation | ghs_device |
| `/dev/ghs/emmc-health` | eMMC health | ghs_device |
| `/dev/ghs/ota-isys` | OTA interface | ghs_device |
| `/dev/ghs/gpu-dbg` | GPU debug | ghs_device |

### GPU Debug Commands

```
/dev/ghs/gpu-dbg supports:
  'd' - Print/log current display controller state
  'p' - Print PPGTT usage
  't' - Print/log TFM governor information
```

`USB_ADB_SESSION_FINDINGS_2026-10-10.md` owns the deeper USB/ADB exposure logic (XDCI/xHCI role switch, gadget/configfs, DABridge paths, the
6-condition ADB chain) that these device files sit behind. This doc does not restate it.

---

## 10. Source Files Identified

### Kernel Core

```
kernel.c, task.c, activity.c, semaphore.c, hlmutex.c
timer_pit.c, clock.c, highrestimer.c, interrupt.c
adrspace.c, memreg.c, heap.c, object.c, link.c
transfer.c, connect.c, ipc.c, suspensionio.c
schedloop.c, yield.c, setuptask.c, exittask.c
```

### VMM

```
86_x64_vmx.c, vmm.c, guest_pmu.c, vtd.c
device_memory.c, usb_onboard_vm.c
```

### Device Drivers

```
intel_ipu4.c, gen9_passthru.c, intel_heci.c
kethernet.c, indether_min.c, eth_i8254x.c
kuart.c, intel_lpss_uart.c, serial_pc16550.c
i2c_lpss.c, gpio.c, sdhc.c, xhc.c, xhc_ecm.c
```

### Passthrough Drivers

```
gm_eth_passthru.c, gm_wifi_passthru.c, gm_audio_passthru.c
sdhc_passthru.c, uart_passthru.c, i2c_passthru.c
spi_passthru.c, xdci_passthru.c, p2sb_passthru.c
passthru.c, passthru_fallback.c
```

### Security/TEE

```
keymaster_ipc.cpp, trusty_keymaster.cpp
trusty_keymaster_context.cpp, trusty_keymaster_enforcement.cpp
secure_storage.cpp, provision_keybox.cpp
attestation_record.cpp, auth_encrypted_key_blob.cpp
aes_key.cpp, rsa_key_factory.cpp, ec_key_factory.cpp
hmac_key.cpp, hmac_operation.cpp, ocb_utils.cpp
```

---

## 11. Potential Attack Surfaces

### 1. Android ↔ GHS Device Interfaces

```
Attack Vector: /dev/ghs/* devices
Risk Level: MEDIUM
Details:
  - Multiple device files exposed to Android
  - SELinux restricts access but some apps have permissions
  - Potential for IPC message injection
  - snapshot-dbg accepts commands
```

### 2. Boot/Update Validation

```
Attack Vector: A/B metadata, BCB manipulation
Risk Level: MEDIUM-HIGH
Details:
  - "VMM: Warning: A/B metatdata CRC failure!" (CRC-only; "metatdata" sic — verbatim binary string, confirmed in decompiled ghs_str.txt)
  - "VMM: Warning: A/B metadata: magic number mismatch"
  - misc partition manipulation
  - Recovery mode triggering
```

GBUR covers A/B + BCB mechanics in depth. This doc does not restate them.

### 3. VMM Guest Memory Access

```
Attack Vector: Guest memory corruption
Risk Level: HIGH (if exploitable)
Details:
  - ReadGuestMemory/WriteGuestMemory functions
  - EPT mapping vulnerabilities
  - Guest ↔ Host memory boundary issues
```

### 4. USB/PCI Passthrough

```
Attack Vector: Malicious USB/PCI devices
Risk Level: MEDIUM
Details:
  - USB passthrough to guest
  - PCI device virtualization
  - DMA attacks (mitigated by VT-d)
```

### 5. IPC Channel Manipulation

```
Attack Vector: IPC message injection/fuzzing
Risk Level: MEDIUM
Details:
  - Trusty IPC (tipc)
  - GHS internal connections (ConnTo*)
  - Message parsing vulnerabilities
```

### 6. Keymaster/TEE

```
Attack Vector: Keymaster IPC
Risk Level: HIGH (valuable target)
Details:
  - Key provisioning (provision_keybox.cpp)
  - Base64 decode vulnerabilities
  - Authorization set deserialization
```

### 7. VIP IPC Channel

```
Attack Vector: VIP ↔ GHS communication
Risk Level: MEDIUM
Details:
  - ConnToVIP connection
  - EEPROM bypass coordination
  - ProtoKey transmission
```

ELA owns the EEPROM-bypass mechanism. GSK owns the ProtoKey transmission/IPC-chain finding (`gm_protokey`→`libpal_security.so`,
zero crypto validation of the 16-byte key). GBUR owns the live-tested ELK-trigger (RID 0xFF01/`FUN_000641c2`)
that people sometimes conflate with this item. See also the catalog entry in `HARDWARE_HYPERVISOR_ATTACK_VECTORS.md`.

Both documents own it by design. GBUR holds the live-tested version. That doc keeps the catalog
entry.

### 8. INDRT Debug Interface

```
Attack Vector: Debug protocol
Risk Level: LOW (requires physical access)
Details:
  - INDRT_ServerIP, INDRT_ServerEth
  - Green Hills MULTI debugger protocol
  - Requires debug enabled
```

---

## 12. Privacy Capability Assessment (consolidated)

This section is capability inference layered on the static RE above. It is not a behavioural finding.
Each capability below is backed by a named function/driver present in the binary (`[FW]`).
Whether GHS exercises any of them independently of Android is not established (`[inferred]`).
§7A.4's Ethernet-ownership trace is the one targeted live-binding check attempted (camera→network).
It found no evidence to corroborate this (Open Conflicts §2).

### 12.1 Capability summary

| Data/Interface | GHS Access | Method | Evidence tier |
|-----------|------------|--------|---|
| Camera feeds | Capability present | Direct IPU4 driver (§8) | `[FW]` driver exists; independent-capture use `[inferred]` |
| Screen content | Capability present | GPU/Display connections (§5, §7A.4) | `[FW]` connections exist; capture-without-Android use `[inferred]` |
| Audio/Mic | Capability present | Audio passthrough (§8) | `[FW]` driver exists; independent-capture use `[inferred]` |
| Android memory | Capability present | `ReadGuestMemory`/`WriteGuestMemory` (§7) | `[FW]` functions exist; any use against a running guest `[inferred]` |
| Network traffic | Capability present | kethernet stack (§8) | `[FW]` stack exists; independent transmission `[inferred]`, see §7A.4's "what remains unlocated" |
| Storage | Capability present | SDHC passthrough (§7A.4: GHS keeps eMMC/SDHC, mediates to guest) | `[FW]` |
| USB devices | Capability present | xHCI passthrough (§3, §7A.4) | `[FW]` |
| Ethernet | Capability present | `gm_eth_passthru` (§7A.4: granted to Guest1, VMM1 brokers) | `[FW]`; no live AVTP/independent-TX binding found (§7A.4) |
| WiFi | Capability present | `gm_wifi_passthru` (§7A.4: granted to Guest1) | `[FW]` |
| Intel HECI | ME interface present | `heci` driver (§3) | `[FW]` driver exists; "covert channel" use `[inferred]`, uncorroborated — see Open Conflicts §3 |

### 12.2 Evidence strings

Camera capture functions:
```
[Recovery] StartCapture failed with Error %d, IPU status %d
Camera Capture Expected Heartbeat
Capturemsg. Id:0x%x
IpuDebugStats: polls = %d, rawFrames = %d, dewarpedFrames = %d
snapshot-dbg
SnapshotDev
```
Camera display connections:
```
ConnToCamera_Display          - Camera to display connection
ConnToVMM_Display             - VMM display passthrough
ConnToCamera_Capture          - Camera capture connection
FirstFrameToGPU               - Frame routing to GPU
```
Network functions:
```
TCPIPEntry                    - TCP/IP entry point
InitLibSocket                 - Socket initialization
EthernetSendARP               - ARP packet sending
EthernetCheckARP              - ARP checking
ProtocolWritePacket           - Protocol-level write
```
WiFi passthrough: `gm_wifi_passthru.c`, `GmWifi`, `gm_wifi_driver_init`, `gm_wifi_driver_match`.
Ethernet passthrough: `gm_eth_passthru.c`, `i82544_transmitter_configure` (Intel NIC configuration).
VMM guest memory: `ReadGuestMemory`, `WriteGuestMemory`, `ReadGuestVirtualAddress`, `WriteGuestLMA`, `DirectCopyIntoVAS`, `VMM_GuestRamOffsetToHostPAddr`, `XhcVc_SetGuestMemoryMap`, `XhcVc_SetGuestMemoryOffset`, `HandleGuestVaddrCmd`, `VMM_SetVirtioBufferAddr`.
Audio: `gm_audio_passthru.c`, `AudioServer: Enabled`, `[AUDIO] Audio DSP Firmware`, `Hda_WriteBdlsForStream`.
Display: `ConnToVMM_Display`, `ConnToDisplayI2C`, `GPU_InitialTask`, `ConnToGPU`, `SCREEN_RESOLUTION`, `DisplayI2C`, `display-dbg`.
IPC messages:
```
- Blocking Guest Temperature Request Control IPC Message
- Blocking Guest AMP Control IPC Message
Cache IPC msg: Index=%u, toVip=%u, clientMask=0x%02x
IPC Channels Opened
Got IPC msg on invalid channel: %u
Sending cached IPC message on CH%02u
```
HECI / CSE: `Intel HECI`, `GHS: Error: Failed to send connect message to HECI client`, `GHS: Error: Failed to send disconnect message to HECI client`, `cseseed_iodevice.c`, `CseSeed_Init`, `CseSeed (Intel CSE)`.
Security: `Secure Boot: Enabled`, `AttestationSeedList`, `keymaster_ipc.cpp`, `trusty/app/keymaster`.

**Security-purpose scope:** the security features above gate what Android can do to GHS.
They protect GHS code from inspection and modification. They do not gate what GHS can do to Android `[FW]`.

**Memory access:** `ReadGuestMemory`/`WriteGuestMemory` are present and privileged to read/write
any guest memory `[FW]`. There is no evidence of such use `[inferred]`.

### 12.3 Cross-boundary data-flow

Normal path: cameras → Intel IPU4 → display via Android app. The function names in §12.2 (camera capture, audio/display buffers, `ReadGuestMemory`, `KETH_WritePacket`, WiFi/Ethernet/HECI interfaces) establish that a GHS-side capture-to-network path is constructible `[FW]`. No such path is traced live `[inferred]` (§7A.4, Open Conflicts §2-3).

### 12.4 Capability vs. corroboration

| Capability | Evidence | Corroboration status |
|------------|----------|--------------|
| **Camera Capture** | Intel IPU4 driver, `StartCapture`, Heartbeat | `[FW]` driver exists; no independent-of-Android capture trace attempted |
| **Independent Networking** | kethernet TCP/IP stack, `KETH_WritePacket` | `[FW]` stack exists; §7A.4 found no AVTP producer / live binding for independent TX — **uncorroborated**, Open Conflicts §2 |
| **Guest Memory Access** | `ReadGuestMemory`, `WriteGuestMemory` | `[FW]` functions exist and are architecturally unavoidable for a Type-1 hypervisor; use against live secrets untested |
| **Audio Access** | `gm_audio_passthru`, Audio DSP | `[FW]` driver exists |
| **Screen Access** | `ConnToVMM_Display`, GPU connections | `[FW]` connections exist |
| **Covert Communication (HECI/IPC)** | Intel HECI, IPC channels | **Uncorroborated inference** — no independent trace of HECI as a covert channel exists anywhere in this corpus, Open Conflicts §3 |
| **WiFi Control** | `gm_wifi_passthru`, direct driver | `[FW]` driver exists; granted to Guest1 per §7A.4, so "direct" GHS control competes with the guest's own ownership |
| **Snapshot Capability** | `snapshot-dbg`, `SnapshotDev` | `[FW]` device exists, accepts commands (§9, §11.1) |

The original severity labels (CRITICAL/HIGH/MEDIUM) are dropped here in favor of the corroboration
column above. They were assigned without an evidence-scoring rubric. Several of them (independent
networking, HECI covert channel) are contradicted or unsupported by the only targeted trace this
corpus ran (§7A.4). Risk *ranking* for research/testing priority stays in §11, which is explicitly
a static-surface catalog, not a privacy-risk rating.

---

## Appendix A: Function Count

```
Total Functions (radare2): 8,209
Source Files Identified: 180+
PCI Device Drivers: 22
GHS Tasks: 14+
IPC Connections: 70+
```

This doc does not reconcile the function count in this appendix elsewhere. The Ghidra project
(§ Image identity, header) reports 9,424 functions against this 8,209. See Open Conflicts §1. The
"22" PCI drivers is the count of `__ghsentry_pci_device_driver_*` registration records (§3).

---

## Appendix B: Key Memory Regions

Full per-region map (Y175 `ghs_isys_a`, all 190 `.secinfo` regions with vaddr/len/type and Gate-1
self-integrity method) → [`../../evidence/decompiled/ghs_isys_a_secinfo_region_map_Y175.txt`](../../evidence/decompiled/ghs_isys_a_secinfo_region_map_Y175.txt);
interpretation in [BOOT_TRUST_ANCHOR_AND_KEYS.md §9](BOOT_TRUST_ANCHOR_AND_KEYS.md#9-ghs-self-integrity-gate-1-and-tamper-analysis).

```
.tee_keymaster.text/data/rodata
.tee_hw_crypto.text/data/rodata
.mr_r_mod_android_key
.mr_r_mod_ipu_fw
.ipumem
.boottimelog
.auditlog
.eventlog
.debugbuffer
.gipctarget
.indrt_entity
```

---

## Open conflicts

1. **Function count:** radare2 reports 8,209 total functions (Appendix A). The Ghidra project used
   for the §7A.4 address-level trace reports 9,424 (header, "Image identity"). The tools and the
   analysis passes differ. The two are not reconciled. Keep both.
2. **Independent camera-capture / independent-network-transmission capability (§12.1/§12.3-12.4)
   vs. the 2026-11-14 Ethernet-ownership trace (§7A.4):** the capability claim ("GHS can capture
   frames/transmit independently of Android") is an undated inference from function-name presence.
   §7A.4's dated, targeted RE pass found concrete PCI Ethernet provisioning and a named `GmEth`
   passthrough driver. It also reports explicitly "no live driver-binding or function-execution trace."
   It also reports no located AVTP transmitter. It states that `GmEth` is granted to the Android
   guest (not exclusively held by GHS). This narrows but does not refute the capability claim.

   Absence of a trace is not proof of absence of the behaviour. The capability claim should also not
   be read as corroborated. Keep both framings distinct. Do not cite §7A.4 as either confirmation or
   refutation of §12's inference.
3. **Intel HECI as a "covert channel" (§12.1/§12.4):** The original privacy assessment asserted
   this claim. This doc carries it forward as an explicitly uncorroborated inference. No document in
   this corpus independently traces any use of HECI by GHS as a data channel. This is distinct from
   the HECI/CSE boot-time handshake functions, which are separately and concretely traced — see
   `cseseed_iodevice.c` and `CseSeed_Init` in §12.2.

   See `CSE_HECI_ORCHESTRATION_ANALYSIS.md` for the
   actual HECI/MKHI protocol RE. That document does not address a covert-channel use. This doc flags
   it so that no other doc silently restates it as a finding.

---

## Method

This doc uses static binary analysis (radare2, Ghidra, strings). Live-hardware and firmware-derivation items carry inline evidence tags (see Evidence tags).
