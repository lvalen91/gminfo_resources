# CSM Module Hardware Teardown

The topic-specific documents below contain the hardware reference content. This file contains the Security Architecture section onward (VIP firmware analysis, SecurityAccess, IFWI/TXE, GHS hypervisor, SBAT, ProtoKey).

| Topic | Now at | Covers |
|---|---|---|
| Module identity, board architecture, BOM | [`module/identity_bom.md`](module/identity_bom.md) | Identity fields, VIN/RPO, CAN addressing, three-processor board diagram, PCB/fab identity, full BOM (compute/storage, networking, audio/display, power), photo-derived BOM cross-check |
| Audio signal chain | [`interfaces/audio.md`](interfaces/audio.md) | Tuner/DSP → SoC → AVB Ethernet → external amp signal chain |
| Display signal chain | [`interfaces/display.md`](interfaces/display.md) | GPU → HWC → FPD-Link III serializer → A22 Radio Control / panel signal chain, camera input |
| Network/UART/I2C enumeration | [`module/runtime_buses.md`](module/runtime_buses.md) | Listening ports, internal networks, UART interfaces, I2C buses |
| RH850/F1K VIP MCU | [`module/vip_mcu.md`](module/vip_mcu.md) | Package identification, 176-pin UART/RLIN pinout, Probe-vs-Renesas-programming-access and VIP UART read-handler probing notes, VIP application/boot-log versions, AUTOSAR SWC boot modules, LEO/Ethernet-switch sequencing, PLC power-level handshake, u-blox GNSS on the VIP UART, SBAT/ProtoKey-seed boot trace |
| EEPROM 8KB map | [`module/eeprom.md`](module/eeprom.md) | Framing protocol, structured regions beyond the MEC-related flags, Structure-Base Regions and Candidate Offsets (§4) |
| Rear-panel connectors | [`interfaces/connectors.md`](interfaces/connectors.md) | Full connector map (see [`connectors.md`](connectors.md) index) |

---

## Software Stack

| Layer | Details |
|-------|---------|
| OS | Android 12 (API 32), AAOS |
| Hypervisor | Green Hills Software (GHS) |
| Y175 Build | W213E-Y175.5.2-SIHM22B-383.1, kernel 4.19.283, patch 2024-05-05 |
| Y181 Build | W231E-Y181.3.2-SIHM22B-499.3, kernel 4.19.305, patch 2025-06-05 |
| SELinux | Enforcing (both builds) |
| Verified Boot | Green, locked |
| Bootloader | Version 2344, A/B slots (_a active) |
| Key Services | gmprotokey (CSE), gm_vehicle_hal, gm_update_engine, gmcrashlogd |

Build strings, kernel versions, patch levels and bootloader 2344 are owned and byte-verified in [`../platform/firmware_versions.md`](../platform/firmware_versions.md) §§1,3 (Y175 build ×4 in `vbmeta_a.img`; Y181 kernel/bootloader from recovery ring buffer and `ro.build.display.id`). Partition byte offsets/sizes are owned by [`../platform/partitions_storage.md`](../platform/partitions_storage.md) §4 (Y175 GPT parse, 2026-11-20).

### Partition Layout (26 physical + 6 logical, virtio /dev/vda)

The partitions use classic A/B, not virtual A/B. There are no COW snapshots. `ro.build.ab_update=true`, `ro.boot.dynamic_partitions=true`.

**Physical A/B** (7 pairs):

| Partition | Devices | Notes |
|---|---|---|
| ghs_isys | vda1/vda2 | GHS hypervisor — labels swap based on active slot |
| bootloader | vda5/vda6 | SoC bootloader |
| boot | vda7/vda8 | Android boot image |
| vbmeta | vda10/vda11 | AVB metadata (3,328 bytes each) |
| acpi | vda14/vda15 | ACPI tables |
| acpio | vda16/vda17 | ACPI overlays |
| cert | vda18/vda19 | Certificate store |

**Logical A/B** (6 logical partitions = 3 per slot, inside single `super` vda13 — 18000 MiB on Y175, measured twice (`platform/partitions_storage.md` §4.1: GPT/LP dump + fastbootd `getvar` `0x465000000`); Y181B size unmeasured — `lp_metadata` / `dm-linear`; `super.img` LP metadata magic 0x414c5030 @12288 = 6 logical; fstab has 3 logical mounts with slotselect):

| Partition | Size | Mount |
|---|---|---|
| system_{a,b} | ~3.0 GiB | / (ext4, ro, avb → dm-6) |
| vendor_{a,b} | ~445 MiB | /vendor (ext4, ro, avb → dm-7) |
| product_{a,b} | ~2.5 GiB | /product (ext4, ro, avb → dm-8) |

**Single** (12): misc (vda9), data (vda26, ~39GB f2fs encrypted), metadata (vda12), config (vda22), calibration (vda23), persistent (vda20), teedata (vda21), update_cache (vda25), ghs_storage (vda3), ghs_log (vda24), ghs_abl_update (vda4), super (vda13, container)

**GHS is the A/B decision maker.** The VMM reads the AB0 metadata from misc. It selects the slot, loads boot and verifies vbmeta. If both Android slots fail, GHS still runs. GHS can then enter ELK, see-dealer or recovery. While ghs_isys boots (it has its own A/B), the radio is recoverable. There is no recovery partition. GHS is the recovery mechanism.

---

## Security Architecture

### VIP firmware analysis (VIP_APP 86331656; Y177 86283151)

Binary: 1.9MB, Renesas RH850. Disassemble it with the **RH850:LE:32** SLEIGH module. RH850 function counts run ~10,350–12,939 across passes (see `research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`).

**Cryptographic primitives in VIP_APP:**

| Check | Result | Evidence |
|-------|--------|----------|
| SHA-256 round constants | **present** | 64 LE words 0x428a2f98..0xc67178f2 at file offset 0x1c902; H0 words 0x6a09e667/0xbb67ae85 at 0x861dc/0x861e2 (VIP_APP 86331656, same in Y177 86283151) |
| AES S-box / inverse S-box / Te0 | not found | python3 -I byte search |
| MD5 T-table | not found | python3 -I byte search |
| CRC32 table | not found | python3 -I byte search |

### UDS SecurityAccess Flow ($27)

```
DPS/Tester                    VIP (RH850)                   SoC (A3960 CSE)
    |                            |                              |
    |-- RequestSeed ($27 01) --> |                              |
    |                            |-- IPC: Request seed -------->|
    |                            |<- IPC: ECUID(16)+Seed(32) --|
    |                            |   Store in RAM @ 0xfebda50f  |
    |<-- ECUID+Seed response ---|                              |
    |                            |                              |
    |-- SendKey ($27 02) -----> |                              |
    |                            |-- IPC: Forward key --------->|
    |                            |                     CSE does |
    |                            |                     AES-CMAC |
    |                            |                     verify   |
    |                            |<- IPC: Accept/Reject -------|
    |                            |   State: 0->1->4->5          |
    |<-- Success/Failure -------|                              |

4 independent security channels: Levels 0x10, 0x11, 0x12, 0x13
ECUID (constant): $004B41DC0000160006104145610114AC
```

### DPS Behavior Comparison

| Aspect | Y177 (gateway, LS-CAN) | Y181 (direct, HS-CAN, no gateway) |
|--------|------------------------|-----------------------------------|
| Module ID | 86283151 (AC=CM) | 86331656 (AC=CN) |
| Seed | Real random (different each time) | All 0xFF (33 bytes, deterministic) |
| Outcome | "Security validation facility failed" | GCI read completed |
| MEC | 0 | varies across captures: 207 (undated bench read), 241 (2026-09-09), 227 (2026-11-12 gmlogger main.log RegistrationService MEC_counter / `getMECValue`). Cause of variation unknown (owner question Q3). |

All 4 DPS read sessions for Y181 returned identical results in bench/BSOB mode. The all-0xFF seed maps to VIP function FUN_000b021e. This function fills the seed buffer at 0xfebe7220 with 0xFF. It does this when the SoC is not available.

### EEPROM MEC and diagnostic-state records

The Y181 VIP APP stores the Manufacturer Enable Counter at `0x0441` (NvM block `0x18`).
Offset `0x0A81` is a separate diagnostic-state record in NvM block `0x15`. The reported marker values are `F0` (MEC record) and `C3` (diagnostic-state record). The markers vary across dumps. [EEPROM layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)

#### 0x0B41 — CalGroup byte

A write of `0x00`, `0x01` and `0xFF` to `0x0B41` produced no observed change in ADB availability, SELinux mode, UI or logs [`../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`]. It is a CalGroup byte, not a debug-mode or MEC-mirror control.

### IFWI/TXE Boot Flash (IS25WP064A-JHLA3)

The board inventory identifies an 8MB ISSI IS25WP064A-JHLA3 SPI NOR. This agrees with the Apollo Lake early-firmware architecture. The live firmware-window readback below establishes the mapped IFWI contents. By itself, it does not verify the chip wiring, the package adapter requirements, or the complete physical flash layout.

#### Live firmware-window readback — 2026-11-17

Probe08 read the fixed physical window `0xFF800000–0xFFFFFFFF`
through a temporary kernel misc device. The module used `ioremap` and
`memcpy_fromio`. It exposed only read/seek operations with mode `0400`. The team unloaded it
after verification. The probe issued no flash programming, erase, controller-command
or flash-status-register write. The running kernel lacks both
`CONFIG_MTD` and `CONFIG_DEVMEM`. The existing `intel-spi` platform device
advertises controller resources at `0xFED01000–0xFED01FFF`.

The readback is **8,388,608 bytes**, SHA-256
`9eaeaf92fa6e747d6887af0e4fc00d3faf5ab9e798d4801b2df8e0d7a8c12221`.
A second complete read hashed on the radio matched the transferred file.
The backup is `ifwi_mapped_ff800000_8MiB.bin`, next to the Y175 bench eMMC
backup. This is a **CPU-visible firmware-window backup**. It is not yet a certified
whole-chip SPI backup. The team found no Intel flash-descriptor signature. The
first 4 KiB reads as `FF`. Later regions contain structured firmware.

| Component | Readback file offset | Physical address | Verification |
|---|---:|---:|---|
| First BPDT | `0x200000` | `0xFFA00000` | BPDT signature |
| IBBL container | `0x28C440` | `0xFFA8C440` | Exact 16,384-byte match to staged IBBL |
| IBB container | `0x290440` | `0xFFA90440` | Exact 225,280-byte match to staged IBB |
| Second BPDT | `0x500000` | `0xFFD00000` | BPDT signature |
| OBBP CPD | `0x501000` | `0xFFD01000` | Directory containing ELK |
| ELK container | `0x501040` | `0xFFD01040` | Exact 1,130,756-byte match to staged ELK |
| ELK executable | `0x50126C` | `0xFFD0126C` | Exact 1,122,304-byte match to extracted ELF |

The comparison source is the 8 MiB `ghs_abl_update` eMMC staging partition,
SHA-256 `43e73da0adf8a08c3d1f7af6cea096e9baeedee06ec23c64469c1d2720276c88`.
ELK ELF SHA-256:
`3acbf174207a2c621d24ba5a1278c3b214b11c88e580228599057b4ad3a8951c`.
This establishes ELK in the live firmware mapping and in the eMMC
update package. It does not prove that ELK can be selected from cold power
with blank eMMC. It also does not prove that all its initialization paths tolerate missing media.

A physical SPI readback is still necessary to establish the regions that the CPU mapping does not expose. See the [expanded audit](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#expanded-readback-audit-and-coverage--2026-11-17).

#### Readback findings

1. ELK lock state and early image authentication are separate records (probe reports inherited `ABL.secureboot=1`; ELK reported `secure=no`).
2. Both stock GHS eMMC slots carry valid RSA-2048 signatures matching the firmware's OS Kernel key usage. IBB contains a policy-gated rejection path for unsigned/unauthenticated images.
3. IBBL, IBB and ELK hashes match the signed boot-policy manifest; CSE partitions and key manifests validate cryptographically.
4. The readback establishes the accessible firmware contents. It does not establish the physical fuse state, a blanket EEPROM security bypass, automatic recovery after flash changes, or recovery of private keys/hardware secrets.

#### Device lock-state store (SOC_ABL 85738845, binary-derived)

SOC_ABL is kernelflinger ("ELK"). It reads device lock state from the UEFI NV variable `OEMLock` (GUID `1ac80a82-4f0c-456b-9a99-debeb431fcc1`) via `read_device_state_efi()`. The ordinary successful read derives state from `OEMLock` bit 0. Gated missing-state/provisioning fallbacks exist in the same getter (see `research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` §2.3.2). `USE_TPM` is not compiled in (not fTPM/TPM2, not RPMB). The upstream kernelflinger source corroborates this branch: `read_device_state_efi()` calls the generic UEFI `GetVariable` wrapper, not the `RPMB_STORAGE`/Trusty lock-state path that kernelflinger also supports. Boot Guard Boot Policy (`BPM.met`) hashes cover IBBL/IBB/OBB code only, not the UEFI NVRAM varstore. Thus the `OEMLock` bit is outside the Boot Guard hash chain. Whether the varstore is SPI-NOR-backed or RPMB-backed is unverified (see Unverified). IS25WP064A-JHLA3 is a 1.8 V part (program/read at 1.8 V).

#### Boot Guard chain (Intel design, CDI 336256 / TXE FW Bring-Up Guide)

```
A3960 OTP Fuses → TXE ROM (mask ROM in die) → TXE FW (SPI flash IS25WP064A)
    → IFWI/BIOS (OEM RSA signature) → GHS Hypervisor → Android Verified Boot (vbmeta) → Android OS
```

A signature or hash binds each link to the link above it. This text describes Intel Boot Guard as documented. This document does not verify whether this unit's FPF/OTP fuses are blown into the enforcing profile (hash mismatch rejected vs only measured; see Unverified). The package's BPM digests match the boot blocks (verified-capable).

#### TXE integrity (binary-derived)

The team extracted the CSE modules as uncompressed, LZMA or Huffman-coded content. The recorded hashes validated. Eight partition manifest signatures and both key-manifest signatures validate. The team did not flash a modified IFWI.

#### Observed access methods

| Method | Access level | Survives OTA? |
|--------|-------------|---------------|
| EEPROM MEC bypass (M24C64) | ADB shell, uid 2000 | No — OTA resets to 0x00 |
| Sideload APKs via ADB | App-level, sandboxed | Yes (if installed to /data) |
| Debug interfaces (ttyACM1, I2C) | Hardware-level, limited | Yes |
| IFWI dump + analysis | Read-only | N/A |

#### Partition image analysis (Y177 + Y181)

- No bootloader unlock tokens, engineering flags, or debug keys found in any eMMC partition.
- vbmeta is signed and chained; replacing it without the signing key triggers verified-boot failure.
- GHS hypervisor partitions (ghs_isys_a/b) are signed independently of Android.

### VIP→SoC MEC data flow

Verified data flow: an externally-writable EEPROM value influences Android runtime security state.

```
EEPROM (M24C64)          VIP (RH850)              SoC (Android)
    |-- MEC flag (0xFF) ---->|                        |
    |                        |-- IPC: MEC state ----->|
    |                        |                        |-- ADB auth disabled (runtime config)
```

The VIP reads the EEPROM at boot and forwards the state to the SoC over HDLC IPC (protocol v4.1.0, API 0404). The SoC acts on the MEC state as a runtime setting. The VIP IPC to the SoC starts after the TXE → IFWI → GHS → Android verification completes. Thus the MEC flag affects an Android runtime setting, not a boot-time check.

`ghs_abl_update` partition: firmware-reflash capsule, not a runtime boot stage. Its 6 MiB IPK payload is byte-identical to the top 6 MiB of the IFWI/SPI flash (`0x200000..0x800000`), the `$CPD`/FTPR/ABL-ELF updatable firmware block; the capsule is CRC-wrapped only. See [`../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`](../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) §3.

---

## Y177 vs Y181 Security Difference

A ~906-byte VIP validation function exists in all builds — Y175 @0xb6708, Y177 @0xb67d4, Y181 @0xb67d0 (byte-level confirmed, VIP_APP three-way diff). It gates ADB/seed authentication only. It does not set SELinux mode or AVB. The ADB/seed bypass gate is SoC-side (MEC / `is_secure_mode`, `gm_adb_auth_init`). SELinux mode is OS-side (ramdisk/init).

| | Y177 (86283151) | Y181 (86331656) |
|---|---|---|
| FUN_000b67d0 (validator) | ~906 bytes, full — @0xb67d4 | ~906 bytes, full — @0xb67d0 |
| MEC | 0 | varies across captures: 207 (undated), 241 (2026-09-09), 227 (2026-11-12); cause unknown (Q3) |
| Bootloader | 2121-1 | 2344 |
| MEC/VIP-fn effect | ADB/seed auth gate only | ADB/seed auth gate only |
| Kernel | 4.19.283 | 4.19.305 |

---

## GHS Hypervisor Analysis (SOC_HOSTOS: 85098662)

Binary: 14.9MB, INTEGRITY IoT 2020.18.19, core 23739
Build path: `/home/mal/gm_release/MY22-026/final/iot/rtos/`

### GHS Tasks (19 named server address spaces)
VMM1, Camera, Audio, GPU, Chimes, Dirana, DisplayI2C, VIP, Lifecycle, OTA, Lines, Calibrations, TEE_Keymaster, TEE_HW_Crypto, TEE_Gatekeeper, TEE_Router, TEE_Storage, Audit, EMMC (eMMC mux). Confirmed in the `.boottable` section and FILE_MAP (GHS_FILE_MAP_85098662.md). Full topology: GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md §7A.1.

### VMM Capabilities
- `ReadGuestMemory`, `WriteGuestMemory`, `ReadGuestVirtualAddress`
- `ASP_RunGuestVM`, `ASP_ResetVCpu`
- Uses Intel VT-x (VMX) and VT-d (IOMMU)
- Provides virtio block devices, virtio console, GHS PCM audio to Android guest

### GHS HOSTOS is IDENTICAL Between Y177 and Y181

Same SHA-256 (`317ae85c...`). The hypervisor, VMM, kernel and all RTOS modules are **unchanged**. Every difference between Y177 and Y181 is in the Android guest partitions only. Both builds use the same binary for the `AB0` metadata format. Both builds also use the same binary for the rollback enforcement logic.

### A/B Metadata Format (Decoded from GHS VMM1 Binary)

**Magic: `"AB0"` (3 bytes) — NOT AOSP's `BABC`/`0x42414342`.** This is a GHS/GM-specific bootloader_control format.

| Field | Value |
|---|---|
| Magic | `"AB0"` (3 bytes, null-terminated) |
| Version | 1 (max supported) |
| CRC32 | Standard ISO 3309 (polynomial `0xEDB88320`, init `0xFFFFFFFF`, final XOR `~crc`) |
| Slot suffixes | `_a`, `_b` |
| Rollback check | `"rollback index is too old: %lu in image, but stored is %lu"` |

**Validation sequence** (from VMM1 rodata string ordering):
1. Read A/B metadata from `misc` partition
2. Check magic = `"AB0"`
3. **CRC32 validation** — NO cryptographic signature
4. Check version ≤ 1
5. Select slot by priority + remaining attempts
6. Load boot image for selected slot
7. Load + parse vbmeta (AVB 1.1, SHA-256)
8. Check rollback index (`%lu in image, but stored is %lu`)
9. Verify slot → on failure sets `ghs_androidboot.altsloterror={verify_failed|bad_image|no_remaining|rollback_error}`
10. Write updated metadata back to misc (`"VMM: A/B metadata updated"`)
11. If GHS and Android slot disagree: `"GHS: Android and INTEGRITY slot mismatch... Rebooting..."`

**4 CRC32 instances** in the binary (all software, no HW CRC32 instructions):

| Offset | Polynomial | Module | Purpose |
|---|---|---|---|
| 0x00B552AE | 0xEDB88320 | BSP/OTA | BSP checksum |
| 0x00CC9E96 | 0xEDB88320 | **VMM1** | **A/B metadata + GPT validation** |
| 0x00D25194 | 0xEDB88320 | Additional | GPT validation |
| 0x00024928 | 0x04C11DB7 | Early boot | Boot header verification |

### Boot Modes (from GHS binary strings)
- **Normal A/B**: Standard boot with slot selection
- **Recovery**: `boot-recovery` BCB command (no recovery partition — GHS IS the recovery mechanism)
- **See-Dealer**: `GHS: [LIFECYCLE] Booting 'see-dealer' mode` — dealer diagnostic/service mode
- **ELK**: `GHS: [LIFECYCLE] Got request to boot to ELK` — the Intel Kernelflinger fastboot environment (ELK entry in the bootloader package, AVB active), reached on catastrophic boot failure. It is **not** a Linux kernel or shell — it exposes fastboot commands (`flash`/`erase`/`getvar`, `oem set-storage`) and reports `USB storage unsupported`. Triggered via `ConnToOTA_BootELK` or `ConnToLifecycle_BootELK` IPC. State machine: `BootELKWaitForRespSent` → `BootELKSendAblUserCommand` (sends HECI command to ABL).
- **Diagnostic**: `Diagnostic channel active`

**There is NO recovery partition.** GHS itself is the recovery mechanism. It always runs as the hypervisor. It has direct display access (camera overlays, error screens). It can rewrite any Android partition through its OTA module. While `ghs_isys` boots (it has its own A/B redundancy), the radio is recoverable.

### GHS as Recovery Architecture

```
GHS INTEGRITY Hypervisor (always running, bare metal on A3960)
    ├── VMM1: A/B boot selection, AVB verification, rollback enforcement
    ├── Camera: Direct display overlay (independent of Android guest)
    ├── OTA: ota-isys partition rewrite capability
    ├── Lifecycle: Boot failure detection → ELK / see-dealer / recovery
    ├── GPU/Display: Can render independently of Android guest
    └── Android Guest VM (may be broken/absent — GHS still runs)
         ├── plmanager → writes BCB to misc ("boot-recovery")
         ├── gm_update_engine → downloads/stages OTA packages
         └── ... (everything else)
```

GHS uses the BCB state to select the boot/recovery flow. Y181B Android recovery recognizes `boot-see-dealer` and selects its dealer-screen path.

### 3x failure handling
Two distinct mechanisms apply here. The VIP logs three startup/SoC-only reset failures and suppresses reset timers. GHS lifecycle separately increments its Android failed-boot counter and compares it with 3 at task address `0x200E2D`. A count of 3 or more takes the see-dealer branch (verified against Y181B SPS bytes; see [code and provenance](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#221-y181b-failed-boot-threshold-verified-2026-11-12)).

### GHS Device Interfaces (from ADB)
`/dev/ghs/{textlog, audit, snapshot-dbg, ipc, cal, camera, chime, tee-att, emmc-health, ota-isys, gpu-dbg}`

---

## plmanager & misc Partition Analysis

### plmanager — Power Lifecycle Manager (NOT boot_control HAL)

**PID 590, runs as root**, SELinux type: `hal_bootctl` + `hal_bootctl_server`
Binary: 288KB ELF x86-64, **Y177 and Y181 versions are byte-identical** (same MD5: `ba7c73ca8c50206604af9c0be9317c7b`)
HARMAN PAL SWUpdate SysState v22 (2018-05-29), HIDL service: `vendor.gm.powermode@1.0::IPowerModing`

**plmanager is NOT an Android boot_control HAL.** It has zero references to `IBootControl`, `markBootSuccessful`, `getCurrentSlot`, `setActiveBootSlot`, or any standard A/B slot API. It is a **P**ower **L**ifecycle **Manager**.

| Capability | Detail |
|---|---|
| **misc partition** | `read write open` — writes **boot failure counter** and **BCB recovery commands** only (NOT rollback counters) |
| **GHS device** | `/dev/ghs/ota-isys` — coordinates reboot mode with GHS hypervisor |
| **VIP IPC** | `/dev/ipc/ipc` — PM + PLC channels to VIP MCU |
| **Intel MEI** | `/dev/mei` — Management Engine Interface |
| **Power control** | `sys.powerctl` — reboot/shutdown |
| **SysRq trigger** | `/proc/sysrq-trigger` — emergency kernel operations |
| **Safe mode** | `persist.vendor.safemode` / `ro.vendor.safemode` |
| **SWUpdate** | `swu_sysstate_enter_remote_reflash_programming_state` — OTA coordination |

**What plmanager writes to misc** (`/dev/block/by-name/misc`): Boot failure counter (`saveBootFailureCount`, `persist.vendor.pm.bfc`) and BCB commands (`boot-recovery` + `--show_return_to_dealer`). Error strings: "Cannot open/seek/write otafd misc !" — raw open→seek→write, no CRC32 validation.

**Boot failure flow**: checkBootFailure → verify GM image (`ro.build.display.id`) → watchdog timer → on timeout: increment counter → at threshold: "BOOT FAILURE!!! TOTAL FAILURE" → write `boot-recovery` to BCB → `set_boot_target` recovery → reboot → GHS enters see-dealer mode

### misc Partition (vda9) — No Integrity Protection

**Mounted with `defaults` only — NO AVB, NO dm-verity, NO encryption per fstab.**

| Property | Value |
|---|---|
| Device | `/dev/block/vda9` |
| Filesystem | Raw block (no filesystem, direct structure) |
| Mount flags | `defaults` — no integrity, no encryption |
| AVB | NOT applied to misc (only to boot, system, vendor) |
| dm-verity | `CONFIG_DM_VERITY_AVB` is **NOT set** in kernel config |
| SELinux label | `misc_block_device` |

The GHS rollback counter stored in misc uses CRC32-only validation; the partition itself has no AVB, dm-verity, or encryption.

### abl-user-cmd_vendor — IFWI Flash Update Tool

9KB ELF x86-64, symlinked as `cmd_fw_update_vendor`. SELinux: `u:object_r:drmrpc_exec:s0` (drmrpc domain, NOT fw_update). Y177 and Y181 versions byte-identical.

**Usage**: `abl-user-cmd_vendor -i <device><partnum>:<path> [-s]`
- `-i` / `--ifwi-update`: IFWI update package path (format: `m1:@0` = mmcblk partition 1, default capsule)
- `-s` / `--store-in-cse`: Send command to Intel CSE via HECI (without this flag, just outputs to stdout)

**How it works**: Builds a CRC32C-protected command buffer (Castagnoli polynomial `0x82F63B78`), sends it to Intel Management Engine via `/dev/mei` using MKHI protocol (GUID `8e6a6715-9abc-4043-88ef-9e39c6f63e0f`, group 0x4D = ABL). The ME firmware orchestrates the actual SPI flash (IS25WP064A) update.

**Two IFWI update paths** (from `init.bxtp_gm.rc`):
1. **HECI path** (`vendor.ota.update.fw={a|b}`): `abl-user-cmd_vendor -s -i m1:@0` — live flash while system runs
2. **Capsule path** (`vendor.ota.recovery.fw={a|b}`): Write to `/sys/kernel/capsule/capsule_name` → reboot → ABL flashes during early boot

**BPDT signature**: `0x000055aa` — Intel Boot Partition Descriptor Table magic. Invalid signature triggers capsule recovery.

**IFWI error codes** (from `fw_update.sh`, set by ABL via `ABL.ifwifail`): 07=CSE error, 08=BIOS reg read fail, 09=SPI init fail, 0A=SPI write, 0B=SPI read, 0C=SPI erase, 0D=SPI verify

### GHS Partition Swap Mechanism

```
Active Slot _a:                    Active Slot _b:
  vda1 = ghs_isys_a (active)        vda1 = ghs_isys_b (active)
  vda2 = ghs_isys_b (inactive)      vda2 = ghs_isys_a (inactive)
```

GHS manages its own A/B slot. This is independent of the Android boot_control HAL. The slot metadata in misc controls which ghs_isys partition boots.

### AVB Rollback Index

**vbmeta.rollback_index = 0** for both Y177 and Y181 in userspace. The actual rollback protection is managed below Android by GHS/ABL, stored in misc partition with CRC32-only integrity.

### SELinux Boot Parameter Anomaly

`ro.boot.selinux = permissive` appears in boot parameters, but runtime state is Enforcing on both Y177 and Y181. The boot parameter is overridden. Enforcing is set OS-side (ramdisk/init). The VIP validation function does not control it.

### SELinux: Shell CANNOT Access misc (Confirmed)

**`neverallow` at `system/sepolicy/public/domain.te:632`** explicitly blocks shell from `misc_block_device`:
```
(neverallow base_typeattr_238 misc_block_device (blk_file (ioctl read write lock relabelfrom append link rename open)))
```

`base_typeattr_238` = every domain EXCEPT: `hal_bootctl_server`, `fastbootd`, `init`, `recovery`, `ueventd`, `uncrypt`, `update_engine`, `vendor_init`, `vendor_misc_writer`, `vold`. **Shell is NOT exempted.**

Shell can only `getattr` (stat) block devices — `ls -l /dev/block/vda9` works, but `dd`/`cat`/any read will fail with `avc: denied`.

**Who CAN access misc_block_device:**

| Domain | Permissions |
|---|---|
| `hal_bootctl_default` | Full (ioctl, read, write, getattr, lock, append, map, open) |
| `plmanager` | read, write, open |
| `update_engine_common` | Full |
| `init` | write, lock, append, map, open, relabelto |
| `uncrypt` | write, lock, append, map, open |
| `vendor_init` | write, lock, append, map, open |
| `vendor_misc_writer` | write, lock, append, map, open |
| `vold` | write, lock, append, map, open |
| `gm_update_engine` | **getattr ONLY** (cannot read or write!) |

`gm_update_engine` has getattr only on misc. `update_engine_common` (AOSP update_engine SELinux type) has full access, but no binary runs in that domain on this platform.

---

## SBAT (Secure Boot Anti-Theft) Status

From Y175 VIP UART log:
```
keyNBID = 0x0000
appNBID = 0x0001
ECU_ID = <ECU_ID>   (16 bytes, REDACTED — full unit identifier; see "VIP MCU Details" above)
First 10 bytes of SBAT = 00 00 00 00 00 00 00 00 00 00
SbaTicketValidation validation failed: 0x0
```

**The SBAT ticket is all zeros. Validation FAILED, but boot continues normally.** The SBAT failure does not block boot. SBA verification does not gate firmware replacement on this unit.

---

## IPC Channel Map (from VIP UART Log)

| Channel | Time (ms) | Role |
|---------|-----------|------|
| 12 | 688 | Early init |
| 14 | 690 | Boot reason (`SendLastBootReason`, BRR) |
| 17, 18 | 690-691 | Early init |
| 1-11, 13, 15, 16, 19, 20 | 4110-4115 | All channels XON together |
| 2 | 5628 | PlayAnimation |
| 16 | 5636 | PlayAnimation secondary |
| 5 | 5660 | Ethernet state |
| 8 | 5894 | **Calibration download** |
| 9 | 7428 | **ProtoKey** |
| 6 | 7519 | **Diagnostics (UDS SID/DID)** |
| 13 | 21733 | **OTA/Remote Reflash** (frequent connect/disconnect) |

### SoC Power Levels (VIP→SoC lifecycle)
| Level | Time | Meaning |
|-------|------|---------|
| 1 | 729ms | Kernel/hypervisor up |
| 2 | 1284ms | Secondary init |
| 3 | 5633ms | Services starting |
| 4 | 5637ms | **SoC fully booted (StartupComplete)** |

### Boot Reason Record (BRR)
`RstRsn=0x33, SoCReqType=0, RetRsn=0, UnqBtCnt=4066, RstFctr=0x201`

The reset/shutdown handlers record `SoCReqType`. They report it as boot-reason metadata. The observed value is zero during normal boot. The team traced no consumer that uses this field to select recovery or ELK. See the [cold-entry selector trace](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#cold-entry-selector-trace--2026-11-17).

---

## ProtoKey Behavior (Y175 VIP Log)

Three-phase sequence during boot:
1. **t=0-18s**: BCM seeds INVALID (CAN not ready)
2. **t=7-58s**: All-zero seeds transmitted to SoC, **status=3** (unauthenticated). **Boot continues normally** — ProtoKey is soft security.
3. **t=67s**: BCM seeds become valid (`1a 6a 09 41...`, `10 7d 9e 16...`), status=1 (authenticated)

---

## MEC Counter Variation Across Units

The consolidated MEC source has the reading contexts, the source distinctions and the counter/registration limits:
[the consolidated MEC source](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration).


---

## Vendor binaries and tools

### Vendor Binaries of Interest
| Binary | Purpose |
|--------|---------|
| `plmanager` | **Power Lifecycle Manager** — root, 288KB, writes boot failure counter + BCB to misc, GHS ota-isys, VIP IPC, MEI, power control. NOT a boot_control HAL. |
| `abl-user-cmd_vendor` | **IFWI flash tool** — 9KB, sends CRC32C commands to Intel MEI/HECI for SPI flash updates. `-s -i m1:@0` = live HECI flash. drmrpc domain. |
| `IPCServer` | VIP IPC server daemon (runs as root on /dev/ttyS1 at 1Mbps) |
| `diagnosticsd` | UDS diagnostic daemon |
| `gm_protokey` | ProtoKey (CSE security) daemon |
| `gm_update_engine` | **GM proprietary OTA engine** — 667KB, HIDL HAL (vendor.gm.swupdate@1.0), replaces AOSP update_engine entirely. Red Bend rb_ua for delta patching. SHA-256+RSA signature verification. getattr-only on misc (delegates to hal_bootctl). No anti-rollback logic. |
| `rb_ua` | **Red Bend Update Agent** — 930KB, statically linked, scout_update mode. Actual delta-patching engine used by gm_update_engine. |
| `calserviced` | Calibration service (central authority) |
| `GHSCalibrations` | GHS hypervisor calibration service |
| `fw_update.sh` | Firmware update script |
| `svn-commit_vendor` | Firmware versioning tool |

### gm_update_engine — GM Proprietary OTA Engine

667KB ELF x86-64, runs as root, HIDL HAL at `/vendor/bin/hw/gm_update_engine`. No standard AOSP update_engine binary is present on this platform. gm_update_engine is the sole OTA engine. Source: `gmplatform/system/update_engine/impl/`. Y177/Y181 are slightly different builds (48-byte difference).

**HIDL services:**
- Provides: `vendor.gm.swupdate@1.0::IECUUpdate`, `IECUInformation`
- Consumes: `vendor.gm.powermode@1.0::IPowerModing`, `vendor.gm.diagnostics.internal@1.0`, `android.hardware.boot@1.0::IBootControl`

**Update flow:** libcurl download → SHA-256+RSA manifest verification (against `/etc/security/{development,production}/signingCA.cer`) → Red Bend `rb_ua` scout delta patching → A/B slot switch via hal_bootctl → reboot

**ECU update types:** HostOS (0x15), VIP Bootloader (0x47), VIP App (0x01), SoC Bootloader (0x48), Digital Tuner (0x33), Ethernet Switch (0x34), GPS (0x1D), SXM (0x1C)

**SELinux limitation:** `gm_update_engine` has **getattr only** on misc_block_device. Cannot read or write misc. Delegates slot operations to `hal_bootctl_default` (which IS plmanager by type attribution).

**No anti-rollback in this binary.** Zero references to "downgrade", "rollback", or version comparison logic. All rollback enforcement is in GHS VMM.

**GHS/IPC connections:**
- `ipc_serverd` — GHS hypervisor IPC
- `gm_vnd_IPCServer` — VIP MCU link
- `ghs_device` — `/dev/ghs/*` ioctl access (includes `ota-isys`)
- `display_panel_device` — direct display access
- `ethctrlmgr` / `ethctrlswdlclient_socket` — Ethernet OTA delivery

**Red Bend config** (`/vendor/etc/swupdate/rb_ua.conf`):
```
work_dir=/update_cache/update/redbend
exec_path=/update_cache/update/redbend/rb
update_operation=scout_update
update_flavor=std
no_reboot=1
```

**Signing certificates**: `/etc/security/{development,production}/signingCA.cer` — SHA-256+RSA manifest verification

**GM power modes** (gates update operations): SLEEP(0x00), ANIMINIT(0x01), HMIINIT(0x02), START(0x04), RUN(0x05), PROPULSION(0x06), ACCESSORY(0x07), LOCALINFOTAINMENT(0x08), **REMOTEREFLASH(0x10)**

**Triggered by:** `gmConnectionService`, `gm_diagnosticsd` (not shell — no binder allow rule for shell)

### Who Writes What to misc (vda9)

```
misc partition layout (conceptual):
┌─────────────────────────────────────────────┐
│ AB0 metadata (magic, version, slot data,    │ ← Written by GHS VMM ONLY
│ rollback counter, CRC32)                    │   (hypervisor level, before/after Android)
├─────────────────────────────────────────────┤
│ BCB (Bootloader Control Block)              │ ← Written by plmanager
│ ("boot-recovery", "--show_return_to_dealer")│   (Android level, boot failure handler)
├─────────────────────────────────────────────┤
│ Boot failure counter                        │ ← Written by plmanager
│ (saveBootFailureCount, persist.vendor.pm.bfc)│  (Android level)
├─────────────────────────────────────────────┤
│ hal_bootctl slot selection                  │ ← Written by hal_bootctl_default
│ (via IBootControl HAL)                      │   (called by gm_update_engine)
└─────────────────────────────────────────────┘
```

**GHS manages the AB0 rollback counter.** No Android process writes to it. To modify it from Android, a process with write access (plmanager, hal_bootctl_default or the phantom AOSP update_engine type) must write the correct offset in misc directly, byte for byte.

### ELK

**What it is:** GHS boot mode for catastrophic Android failure. It is the **Intel Kernelflinger fastboot** environment (ELK entry in the bootloader package). It is **not a Linux kernel or shell**. It exposes fastboot commands (`flash`/`erase`/`getvar`, `oem set-storage`). It reports `USB storage unsupported` and keeps **AVB active**. It boots through a different path than normal Android. This path bypasses the misc/BCB boot chain entirely.

**Boot path:** SoC software can select ELK through HECI/CSE and reset (a native probe reproduced this). This document does not verify entry after complete eMMC corruption/erasure without a working SoC OS. `OBBP` and `ELK` are adjacent CPD directory names, not a decoded literal boot-target identifier.

**Three trigger paths:**
1. **CAN diagnostic** — VIP J6_CDD module: `"[J6_CDD] Control Chan: Diag Elk Reboot Req"` → VIP forwards to GHS lifecycle → HECI/CSE selection → ELK. **Confirmed live 2026-11-17:** a CAN routine-ID F000 / selector-8180 RAM-assisted request produced UART `Elk Reboot Response 0` and a controlled reset into ELK; USB identified `titan_gm_my22` at `8087:09EF` and the bootloader responded `kernelflinger-07.02-userdebug`. Candidate frame `31 01 F0 00 81 80 03`; callback chain `57BC8`→`4E08A`→`5C0C0`→`757D4`→`75794`→`7F642`. See [the owning ELK analysis](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#vip-elk-control-selector-and-gwm-comparison-2026-11-15).
2. **GHS lifecycle state machine** — Last resort after shutdown fails. State progression: `BootELKWaitForRespSent` → `BootELKSendAblUserCommand`. Triggers after repeated boot failure escalation.
3. **OTA IPC** — `ConnToOTA_BootELK` / `ConnToLifecycle_BootELK` IPC within GHS task architecture.

**ELK image location:** The Y175 SoC bootloader update blob contains CPD partition `OBBP`, entry `ELK`, at file `0x30105C`, length `0x114104`. This document does not verify the executing storage location and the complete cold-boot dependencies. See the owning recovery analysis.

| Property | Known | Evidence |
|---|---|---|
| Packaged component | CPD partition `OBBP`, entry `ELK` | Adjacent directory names; not a literal target selector |
| Trigger (CAN) | VIP J6_CDD diagnostic channel; F000/8180 frame **confirmed live 2026-11-17** (`kernelflinger-07.02-userdebug`) | VIP firmware: "Diag Elk Reboot Req"; live observation |
| Trigger (GHS) | Lifecycle state machine last-resort | State: BootELKSendAblUserCommand |
| Trigger (OTA) | ConnToOTA_BootELK IPC | GHS OTA task can trigger it |
| Boot mechanism | HECI → CSE → ABL (NOT BCB/misc) | Bypasses normal boot chain |
| Packaged image location | Y175 SoC bootloader blob, CPD `OBBP` / `ELK` | Entry at `0x30105C`, length `0x114104`; executing copy unverified |

ELK is the Intel Kernelflinger fastboot environment (`flash`/`erase`/`getvar` + `oem set-storage`; strings `"USB storage is unsupported"`; libavb-linked with AVB active; unlock device-state-gated), not a general-purpose Linux shell. The ELK RAM `download`/`boot` command can load a custom kernel+initramfs into RAM and boot it. The team executed native Linux `7.3.5-probe-stable02` this way with a USB ACM shell and T1 root SSH. The RAM-booted image is not signed storage. It does not establish persistent flash-write permission and does not disable GHS AVB checks.

**Package-disable boot failure [user-observed]:** `pm disable --user` of `com.gm.homescreen` for users 0 and 10 from ADB shell caused boot failure. After three failed boot attempts, the radio entered dealer/recovery automatically. Recovery used a datawipe update package through USB (resets `/data/`). The encoded recovery trigger-file marker triggered the wipe. The team did not check the ADB/USB exposure during that state. The setting from `pm disable --user 0 <critical-package>` persists across reboot, in `/data/system/users/0/package-restrictions.xml`. See [`platform/elk_recovery.md`](../platform/elk_recovery.md) §5.

### /dev/ghs/ota-isys — GHS Hypervisor Interface

**Device:** `/dev/ghs/ota-isys` — paravirtualized char device via `ghs_vmm_bc.ko` (CONFIG_GHS_VMM_BOOTLOADER_CONTROL=y)

**Two usage patterns:**
1. **Firmware streaming** — `libpal_swupdate_hostos.so` (9KB) implements write-chunk/read-ACK protocol for HostOS (GHS) and ABL firmware updates. Opens ota-isys, writes firmware chunks, reads ACK after each.
2. **Reboot mode control** — plmanager sends "GHS next reboot mode" commands. Sets reboot target for GHS decision-making at next boot.

**Who can access ota-isys:**
| Process | Access | SELinux Domain |
|---|---|---|
| gm_update_engine | ioctl, read, write, open | gm_update_engine |
| plmanager | read, write, open | hal_bootctl_server |
| vendor_init | read, write, open | vendor_init |
| ame_hal_service | ioctl, read, write, open | ame_hal_service |

AB0 metadata is GHS VMM internal state; the ota-isys interface is the Android-to-GHS channel for reboot-mode and firmware-streaming commands.

**libpal_swupdate_hostos.so protocol:**
```
swu_update_hostos(device, firmware_chunks)
  → open(/dev/ghs/ota-isys)
  → write(chunk_data)     // firmware data
  → read(ack_response)    // wait for GHS ACK
  → repeat until complete
  → close()
```

### USB Trigger Files (gm_update_engine)
- `gm_reboot_normal` — Exit failed/dealer screen
- `gm_usb_ignore_battery` — Skip battery check
- `gm_usb_auto_install` — Auto-install without prompt

### ProtoKey Recovery Files
- `/data/gmprotokey/trigger/.protokey_recovery`
- `/data/gmprotokey/trigger/.protokey_recovery_validation`
- `/data/gmprotokey/trigger/.protokey_recovery_salt`

### Network Architecture
```
eth0:       192.168.1.100/24   -- guest (Android) IP, driver igb_avb
vlan4@eth0: 172.16.4.100/24    -- VLAN 4 (Enhanced OnStar/EOCM diagnostics)
vlan5@eth0: 192.168.1.100/24   -- VLAN 5 (AVB/media / service)
br0:        192.168.5.1/24     -- WiFi bridge (AP mode)
192.168.1.1: VM<->host IPC endpoint (90xx ports) -- NOT a networked GHS bridge/companion VM
```

### OEM Signing Certificate
- **Issuer**: `CN=GPD, OU=GMNA GPD PRODUCTION, O=GENERAL MOTORS LLC`
- **Subject**: `CN=GM Code Signature Server, OU=GM NA INFOTAINMENT, O=GM`
- **RSA-2048 public key extracted** from bootloader `.oemkeys` ELF section (can verify, cannot sign)

### Security DLL (S84.dll)
- 83,456 bytes PE32, Crypto++ 8.x
- Exports: `generate27Response` (RVA 0x59d8), `generateMAC` (RVA 0x58eb)
- PDB: `hz5m7m/Desktop/Work/GlobalB/Service84/AESCMAC`
- AES S-box at offset 0xdbb0; master key not in static data (dynamically loaded)

### CalDef variables (names as found in firmware)
- `DEVICE_REGISTRATION_ENABLE_CHECK_OVERRIDE`
- `GIS763_PROGRAMMING_ENABLED`
- `cal_vin_relearn_en`
- `cal_local_infotainment_cancel_mode`
- `cal_suspend_to_ram_en`

---

## Unverified

- Boot Guard FPF/OTP fuse enforcement state on this unit (hash mismatch rejected vs only measured) — needs: physical TXE FPF/OTP fuse read (BPM digests match the boot blocks, so verified-capable; enforcement not established).
- `OEMLock` varstore backing — SPI-NOR-resident (offline-settable) vs eMMC RPMB (replay-protected) — needs: physical ISSI IS25WP064A SPI dump.
- MEC counter variation (207/241/227 across captures) cause — needs: new dumps tied to known programming events (owner question Q3).
- ELK cold-boot entry after complete eMMC corruption/erasure without a working SoC OS — needs: a reproduction from blank eMMC.
- A3960 cross-platform deployment comparison (Fisker Ocean, Polestar 2) — external FCC/teardown references only; not firmware-verifiable for this unit.
- ELK display output, OTA/update capability, ADB/shell, SELinux applicability, and network capability — needs: a runtime observation from within ELK; only the fastboot command set, `OBBP`/`ELK` CPD naming, and `ConnToOTA_BootELK` IPC name are established.
