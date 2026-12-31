# Boot Chain Analysis

**Module:** A11 CSM (Central Stack Module) | **Vehicle:** 2024/2025 Chevrolet Silverado 2500 HD
(T1XX platform) | **Firmware:** Y181 primary, Y175/Y177 compared where relevant.

**Scope:** This is an architectural binary-RE walkthrough of one boot: power-on through VIP, Intel
CSE/ABL, GHS INTEGRITY, AVB, and AAOS init. It also covers the security-boundary table, and the
QEMU-portability dependency table that `platform/emulator.md` points back into.

**Companion docs (pointer only, not restated here):**
- Byte-level forensic evidence base (hashes, hex dumps, string offsets, `cmp` diffs): `BOOT_CHAIN_ANALYSIS.txt` (BCA).
- GHS hypervisor architecture (PCI driver table, task/IPC maps, `.boottable`, `/dev/ghs/*`+SELinux labels, attack-surface catalog): `GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md` (GIC).
- Recovery/ELK/update privilege boundaries, EEPROM MEC→ADB-cert chain, A/B+BCB+trigger-file mechanics: `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` (GBUR).
- EEPROM map: `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` (ELA).
- Seed-key/SecurityAccess/ProtoKey crypto: `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md` (GSK).
- AVB/vbmeta parser fuzz-target RE: `VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md` (VPF).
- QEMU bring-up status, Y175/Y177/Y181(B) firmware identity: `platform/emulator.md`, `platform/firmware_versions.md`.

**Evidence tags** (from `platform/README.md`): `[C]` confirmed live, `[V]` verified, `[FW]`/`[S]`
static firmware, `[X]` external.

---

## Table of Contents

1. [Hardware Architecture Overview](#1-hardware-architecture-overview)
2. [Boot Sequence Timeline](#2-boot-sequence-timeline)
3. [Phase 0: Power On](#3-phase-0-power-on)
4. [Phase 1: VIP (Renesas RH850) Boot](#4-phase-1-vip-renesas-rh850-boot)
5. [Phase 2: Intel SoC Boot](#5-phase-2-intel-soc-boot)
6. [Phase 3: GHS INTEGRITY Hypervisor Boot](#6-phase-3-ghs-integrity-hypervisor-boot)
7. [Phase 4: Android Verified Boot (AVB)](#7-phase-4-android-verified-boot-avb)
8. [Phase 5: Android AAOS Boot](#8-phase-5-android-aaos-boot)
9. [Complete Boot Chain Diagram](#9-complete-boot-chain-diagram)
10. [Security Boundaries](#10-security-boundaries)
11. [Key Findings](#11-key-findings)
12. [Files Analyzed](#12-files-analyzed)
13. [Appendix A: Error Messages](#appendix-a-error-messages)
14. [Appendix B: Timing Specifications](#appendix-b-timing-specifications)
15. [Appendix C: IPC Protocol](#appendix-c-ipc-protocol)
16. [Appendix D: Binary Evidence (pointer)](#appendix-d-binary-evidence-pointer)
17. [Appendix E: Kernel Configuration + GHS Coupling](#appendix-e-kernel-configuration--ghs-coupling)
18. [Appendix F: QEMU Portability — Dependency Classification](#appendix-f-qemu-portability--dependency-classification)
19. [Open Conflicts](#open-conflicts)
20. [Unverified](#unverified)

---

## 1. Hardware Architecture Overview

The module uses two processors: Renesas VIP (power, vehicle interfaces) and Intel Atom SoC (GHS hypervisor + Android guest VM).

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     A11 CSM (Central Stack Module)                           │
├─────────────────────────────────────────────────────────────────────────────┤
│   ┌─────────────────────────┐         ┌─────────────────────────────────┐   │
│   │  RENESAS VIP             │◄══════►│  INTEL ATOM x7-A3960 (J6/SoC)   │   │
│   │  R7F7015873AFP           │  HDLC   │  Apollo Lake (Broxton)          │   │
│   │  RH850/F1K, G3KH core    │   IPC   │                                  │   │
│   │  (trace marking TM52176) │         │  • SOC_ABL (bootloader)         │   │
│   │  • VIP_BOOT (~128KB)     │         │  • GHS INTEGRITY hypervisor      │   │
│   │  • VIP_APP (~1.9MB)      │         │  • Android AAOS (guest VM)       │   │
│   │  • EEPROM access (I2C)   │         │  • 8GB LPDDR4 / 64GB eMMC        │   │
│   │  • CAN/LIN interface     │         │                                  │   │
│   └────────────┬────────────┘         └──────────────┬──────────────────┘   │
│   ┌────────────▼────────────┐         ┌──────────────▼──────────────────┐   │
│   │  M24C64 EEPROM (8KB)    │         │  Samsung eMMC (64GB)            │   │
│   │  Security flags, VIN,   │         │  A/B partitions, boot_a/b,      │   │
│   │  calibrations, ProtoKey │         │  system, vendor, vbmeta, misc   │   │
│   └─────────────────────────┘         └─────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

| Component | Chip | Function |
|-----------|------|----------|
| **Main SoC** | Intel Atom x7-A3960 | 4-core CPU, GPU, runs GHS + Android |
| **VIP MCU** | Renesas R7F7015873AFP (RH850/F1K; trace marking TM52176) | Power control, CAN/LIN, security |
| **RAM** | LPDDR4, 8192 MiB physical | Guest grant / visible-memory split: `GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md §7a3` |
| **Storage** | Samsung KLMCG4JEUD | 64GB eMMC |
| **EEPROM** | ST M24C64 | 8KB configuration storage |
| **CAN Transceiver** | NXP TJA1145T/FDJ | CAN with partial networking |
| **Ethernet PHY** | TI DP83TC811 | 100BASE-T1 automotive Ethernet (see [Unverified](#unverified)) |

---

## 2. Boot Sequence Timeline

| Phase | Component | Time | Description |
|-------|-----------|------|-------------|
| 0 | Power On | T=0ms | Vehicle battery applied |
| 1 | VIP Boot | T=0-50ms | Renesas MCU initialization |
| 2 | Intel SoC Boot | T=50-200ms | CSE + ABL execution |
| 3 | GHS Hypervisor | T=200-500ms | INTEGRITY kernel + tasks |
| 4 | Android AVB | T=500-1500ms | Verified boot validation |
| 5 | Android AAOS | T=1500-15000ms | Full Android boot |

Phase times are estimates derived from the timer values in Appendix B, not an independent trace (see [Unverified](#unverified)).

---

## 3. Phase 0: Power On

```
Vehicle Battery → A11 Power Supply
         ├── VIP MCU receives power first (always-on domain)
         ├── VIP monitors GMLAN for wake signals
         └── VIP controls SoC power rails via GPIO
```

### VIP Power Level Control (PLC) Timers

| Timer | Default Value | Purpose |
|-------|---------------|---------|
| `cal_soc_soh_timeout_msec` | 1500ms | State-of-Health check |
| `cal_hypervisor_startup_timeout_ms` | 300ms | GHS boot timeout |
| `cal_shutdown_timeout_msec` | 3500ms | Graceful shutdown |
| `cal_startup_fault_timeout_sec` | 15 sec | Full boot timeout |

### Wake Sources

- GMLAN CAN message (network wake)
- Door ajar signal
- Remote start command
- Scheduled wake (OnStar)

---

## 4. Phase 1: VIP (Renesas RH850) Boot

**Duration:** T=0-50ms
**Processor:** Renesas R7F7015873AFP (RH850/F1K, G3KH core; trace marking TM52176)

### 4.1 VIP_BOOT Execution

VIP bootloader in internal RH850 flash (~128KB):

```
VIP_BOOT Sequence:
├── Hardware initialization (RH850 core)
├── Clock configuration
├── Internal signature validation (Harman checksum)
└── Jump to VIP_APP
```

### 4.2 VIP_APP Initialization

| Property | Value | Source |
|----------|-------|--------|
| **VIP_APP version (Y181B, live `moduleinfo`)** | `2B.B5.01.01`, build `25Jun19-2209`, image `appl`, part 86331656 | `update_cache/update/moduleinfo`, direct read |
| **VIP_BOOT version** ("Bolo") | `B2.9C.01.01`, build `23Jul28-1212`, part 85056831 | Same across Y175/Y177/Y181B; part identical, `platform/firmware_versions.md` |
| **SOC_ABL (part 85738845)** | version `2344` | Live-read, module slot 72. Name `SOC_ABL` per GM `delivery_manifest.csv` (Y177/Y181/Y181B) and `OTA_MODULE_PROGRAMMING_ROLES`; the DPS read reports only the part number, no symbolic name |
| **FIDM** | version `6`, part 84961617 | module 81 |
| **ARXML Version** | 22.22.158 | — |
| **IPC Version** | 4.1.0 | — |
| **HwVariant** | 56 | — |

Y177 VIP_APP (part 86283151, build `25Feb28-0330`) has no confirmed version string in this repo
(`VIP_FIRMWARE_Y177_Y181_COMPARISON.md §1` lists `—`).

### 4.3 VIP Module Initialization Sequence

```
VIP_APP Module Init:
├── SS_SWC      - System State Controller (sleep/wake/shutdown)
├── PLC         - Power Level Control (SoC power sequencing)
├── J6_CDD      - Intel Atom (J6) Communication Driver
├── IPC_S       - Inter-Processor Communication Server
├── AMP_MGR_SWC - Audio Amplifier Manager
├── PROTOKEY    - Security key management
├── SBAT        - SbaTicketValidation: keyNBID/appNBID anti-rollback generation numbers
├── IOHWAB_MIC  - Microphone Hardware Abstraction
└── NAV         - Navigation/GNSS interface
```

The VIP firmware names this subsystem `SbaTicketValidation` (log tag `[SBAT]`). It validates a
secure-boot authorization ticket against NVM blocks F0F3/F0F4 and the `keyNBID`/`appNBID`
anti-rollback generation IDs (`[SBAT] SbaTicketValidation:` strings, §6; VIP UART boot log). No
firmware string spells out the leading "SBA" further than "Sba Ticket".
SBAT/ProtoKey gate-independence: `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`.

### 4.4 EEPROM Read (M24C64)

Y181 APP, embedded bootloader and updater have local I²C access to the ST M24C64. Both BOOT views
read payload at `0x0061–0x0396`. The APP resolves NvM block jobs through Ea. Field map:
[EEPROM layout audit](../eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#1-device--reader-facts).

### 4.5 Security Validation Function (@ 0xb67d0)

A three-way VIP_APP diff (Y175/Y177/Y181) finds the full ~906-byte function in all three builds,
with no stub (`VIP_FIRMWARE_Y177_Y181_COMPARISON.md §2`; ledger D2a-033 flags the ~906 B semantic
as pending RH850 disasm, see [Unverified](#unverified)).

| Version | Function entry | Function Size | Behavior |
|---------|----------------|---------------|----------|
| **Y175** | `0xb6708` | ~906 bytes | Full validation |
| **Y177** | `0xb67d4` | ~906 bytes | Full validation |
| **Y181** | `0xb67d0` | ~906 bytes | Full validation |

```
Validation function (Y181 @0x000b67d0; Y177 @0xb67d4; Y175 @0xb6708):
    ├── Load security/seed flag from memory 0x3e06 (0xFEBD3E06)
    ├── Compare against expected value
    ├── Multiple conditional branches
    ├── Calls to validation functions: 0xecd84, 0xb6652, 0xaee28
    └── Returns error codes on failure
```

Entry bytes identical across all three builds: `88 07 e3 ff 06 c8 99 00 03 3d 05 45 07 4d 83 a7`.
Aligned body diffs: 15/906 bytes (Y177↔Y181), 18/906 bytes (Y175↔Y181). SOC_HOSTOS (GHS) and SOC_ABL
are MD5-identical between Y177 and Y181 packages; only VIP_APP differs build-to-build (§Appendix D).
A read of Y177 at the fixed offset `0xb67d0` lands 4 bytes early, on the tail of the preceding
function (`00 52 7f 00 …`). The function begins at `0xb67d4`.

This function is a `$27`/seed-access validator, not the ADB gate and not SELinux. No
`selinux`/`enforce`/`permissive` strings exist in the VIP image. ADB-gate resolution:
[Open Conflicts #1](#open-conflicts).

### 4.6 ProtoKey Processing

```
ProtoKey Flow:
├── If MEC = 0x00 (normal mode):
│   ├── Request seed from BCM via GMLAN
│   ├── Validate seed/key exchange
│   └── Transmit result to SoC
├── If MEC = 0xFF (bypass mode):
│   ├── Return 0xFF seed (bypass)
│   └── Skip BCM communication
└── Channel: SERIAL_IPC_PROTO_KEY_CHANNEL
```

Downstream crypto/IPC chain (`gm_protokey` → `libpal_security.so`, 16-byte-key handling):
`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`.

### 4.7 SoC Power Enable

```
Power Sequence:
├── Assert power enable GPIO to Intel SoC
├── Start Hypervisor Startup Timer (300ms default)
├── Wait for SOC_READY signal
└── Begin IPC communication with GHS
```

### 4.8 Key Calibration Values

| Variable | Default | Purpose |
|----------|---------|---------|
| `cal_background_sleep_timeout_sec` | 10 | Background sleep delay |
| `cal_sleep_fault_timeout_sec` | 900 | Sleep fault timeout (15 min) |
| `cal_startup_fault_timeout_sec` | 15 | Boot timeout |
| `cal_suspend_to_ram_en` | 1 | S2R enabled |
| `cal_str_min_temp_threshold` | -10 | Min temp for S2R |
| `cal_hypervisor_startup_timeout_ms` | 300 | GHS boot timeout |
| `cal_vin_relearn_en` | 0 | VIN relearn mode |
| `cal_local_infotainment_cancel_mode` | 0 | Cancel infotainment |

---

## 5. Phase 2: Intel SoC Boot

**Duration:** T=50-200ms
**Processor:** Intel Atom x7-A3960 (Apollo Lake / Broxton)

### 5.1 Intel CSE (Converged Security Engine)

```
CSE Initialization:
├── ME (Management Engine) firmware load from SPI flash
├── Hardware key derivation from OTP fuses
├── CSE boot policy enforcement
├── Measured boot (if enabled)
└── Prepare for ABL handoff
```

### 5.2 SOC_ABL (Automotive Bootloader)

| Property | Value |
|----------|-------|
| **File** | 85738845 |
| **Size** | ~6MB (signed) |
| **Secure Boot** | `ABL.secureboot=1` |

SOC_ABL is kernelflinger ("ELK"). The lock-state backend, Boot Guard/FPF fuse status, and the `OEMLock`
UEFI variable mechanism are covered in `platform/elk_recovery.md §2.3` and `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`.
§10.1 gives a summary.

```
ABL Execution:
├── Secure Boot validation against hardware root of trust
├── Load GHS INTEGRITY from eMMC partition
├── (GHS image carries appended RSA-2048/SHA-256 signature; OEM key OBB-rooted — §below)
├── Configure kernel command line
└── Transfer control to GHS kernel
```

Intel Slim Bootloader hands off to SOC_ABL (kernelflinger), which loads GHS INTEGRITY. GHS's VMM1
task — not ABL directly — performs AVB and launches the Android guest VM (§7-§8).

GHS image authentication: the GHS image carries an appended RSA-2048/SHA-256/PKCS#1-v1.5 signature
in its tail (sig @ `0xe3cc00`, modulus @ `0xe3cd00`, exp 65537) over `image[0:0xe3cb98]`. The
Boot-Guard-authenticated SPI OBB/ELK embeds the signing OEM "OS Kernel" key (fp `e99d2f48…`) (@
`0x114000`), and the CSE FTPR Key Manifest hashes it (@ `0x60354`); the mutable eMMC ABL does not
hold it. The IPK checksum (`0x5fffc6f3`, not a signature) and Gate-1 self-integrity are integrity
layers beneath the OBB-rooted signature. Owner:
[BOOT_TRUST_ANCHOR_AND_KEYS.md §8](BOOT_TRUST_ANCHOR_AND_KEYS.md#8-ghs-image-authentication-is-the-verifier-itself-verified).
Runtime enforcement by sig-corrupt boot test: see [Unverified](#unverified).

### 5.3 ABL Boot Parameters

```
clocksource=tsc tsc=reliable
acpi_pm_good
i915.avail_planes_per_pipe=0x000003
i915.enable_pvmmio=0
androidboot.diskbus=1c.0
androidboot.boot_devices=pci0000:00/0000:00:1c.0
androidboot.trustyimpl=-ghs
androidboot.product.hardware.sku=gv221
androidboot.slot_suffix=%s
androidboot.verifiedbootstate=%s
androidboot.vbmeta.avb_version=1.1
```

---

## 6. Phase 3: GHS INTEGRITY Hypervisor Boot

**Duration:** T=200-500ms
**OS:** Green Hills INTEGRITY IoT 2020.18.19

### 6.1 GHS Version Information

| Property | Value |
|----------|-------|
| **OS** | INTEGRITY IoT 2020.18.19 |
| **Core Version** | 23739 |
| **Modules Version** | 11500 |
| **GM Version** | MY22-026 |
| **Build Path** | `/home/mal/gm_release/MY22-026/final/iot/rtos/` |
| **Vendor** | Green Hills Software |
| **Target** | Intel Apollo Lake (gm-i35) |
| **File** | SOC_HOSTOS (85098662) — 14.9MB |

### 6.2 GHS Architecture (summary)

VMM (VMX/VT-d/EPT/guest memory) → kernel services (task/thread, memory, interrupts, IPC) → device
drivers (PCI, passthrough, I/O) → security services (Trusty TEE, secure boot, AVB). Full PCI driver
table, `.boottable` guest/VM config, per-layer function lists: `GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`.

### 6.3 Stage A: CPU Initialization

```
1. BSP_InitializeOnBootCpu       — x86-64 feature detection, memory controller init
2. ASP_PreCrtInitializeBootstrap — C runtime init, stack setup, global constructors
3. ASP_VMX_InitializeOnBootCpu   — enable VMX, init VMCS, ASP_VMX_SetupMsrBitmap, setup EPT
4. ASP_VTD_Init                  — Vtd_Initialize, enable DMA remapping, per-device Vtd_EnableVtdForDevice
5. BSP_BootSecondaryCpus         — wake CPU cores 1-3 via INIT-SIPI, AP boot, multi-core sync barrier
```

### 6.4 Stage B: GHS Kernel Tables

```
6. SetupBootTables
   ├── InitializeTheAddressSpaceTable
   ├── InitializeTheTaskTable
   └── InitializeTheODGTable (Object Directory Group)
```

### 6.5 Stage C: GHS Tasks Launch

```
7. RunInitialTasks — starts all GHS tasks in parallel: VMM1 (primary, Android VM manager),
   Lifecycle, VIP, OTA, plus hardware tasks (Camera, Audio, GPU passthrough, Chimes, Dirana,
   DisplayI2C), security tasks (TEE Keymaster/HW-Crypto/Storage), and Calibrations/Lines.
```

Full task list and GHS IPC connection map (`ConnToAndroidVMM`, `ConnToVIP`, `ConnToTEE_*`):
`GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`. Downstream, the relevant task is **VMM1_InitialTask**
(AVB + Android guest launch, §7).

### 6.6 GHS Device Interfaces

`/dev/ghs/{textlog,audit,snapshot-dbg,ipc,cal,camera,chime,tee-att,emmc-health,ota-isys,gpu-dbg}`,
SELinux-labeled `ghs_device` (camera: `ghs_camera_device`). Full device/label table:
`GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`.

---

## 7. Phase 4: Android Verified Boot (AVB)

**Duration:** T=500-1500ms
**Task:** VMM1_InitialTask

### 7.1 Check Recovery Mode

```
CheckRecoveryMode():
├── Read BCB (Bootloader Control Block) from misc partition
├── Parse command field:
│   ├── "boot-recovery"    → Recovery mode
│   ├── "boot-see-dealer"  → Dealer mode
│   └── Empty              → Normal boot
└── Determine boot target
```

Trigger-file/USB-marker mechanics behind these BCB states and the dealer-recovery write path:
`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`.

### 7.2 A/B Slot Selection

A/B metadata stored in `misc` at offset 0x800:

```c
struct ABMetadata {
    uint32_t magic;           // Expected: specific magic number
    uint8_t  version;
    uint8_t  reserved[3];
    struct {
        uint8_t priority;
        uint8_t tries_remaining;
        uint8_t successful_boot;
        uint8_t reserved;
    } slot_info[2];           // Slot A and B
    uint32_t crc32;           // CRC32 checksum
};
```

```
A/B Selection:
├── Read A/B metadata from misc @ 0x800
├── Validate magic number
│   └── Error: "VMM: Warning: A/B metadata: magic number mismatch"
├── Validate CRC32 (CRC only, no cryptographic signature)
│   └── Error: "VMM: Warning: A/B metatdata CRC failure!"
├── Check slot priority and tries_remaining
├── Select active slot (_a or _b)
└── Log: "A/B Boot Slot: boot%s"
```

A/B metadata uses only CRC32 for integrity, not a cryptographic signature (§11.5). This is distinct
from the vbmeta signature gate (§7.3-7.4).

### 7.3 Load and Verify vbmeta

```
vbmeta Verification:
├── Read vbmeta_a or vbmeta_b from eMMC
│   └── Error: "VMM: ERROR: no vbmeta partition found (slot %s)"
├── Parse vbmeta header:
│   ├── Magic: "AVB0"
│   ├── required_libavb_version: 1.0 (header field)
│   ├── Authentication block offset/size
│   └── Auxiliary block offset/size
├── Extract hash/hashtree descriptors
└── Prepare for signature verification
```

`"AVB0"` is the stock upstream `libavb` `AVB_MAGIC` (`vbmeta.img` offset 0 = `41 56 42 30`). The
header is upstream (RSA2048/SHA256, `avbtool 1.2.0`, flags=`0x00000000`, verification NOT
disabled), with zero GM-specific fields. The header `required_libavb_version` field is major=1
minor=0. The `1.1` value in the ABL cmdline (§5.3) and `androidboot.vbmeta.avb_version` is the
runtime property, not the header field (ledger D2a-010; BOOT_TRUST §4). This magic is distinct
from the `\0AB0` magic that guards the misc/BCB A/B-slot-metadata structure (§7.2). Parser-level RE
(guard functions, fuzz targets against `.vmm1`): `VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md`.

### 7.4 Verify vbmeta Signature

```
Signature Verification (RSA-2048 / SHA-256):
├── Load embedded public key from GHS
├── Compare vbmeta signing key against known valid key
│   └── Error: "VMM: Error: vbmeta signing key does not match known valid key"
├── Verify RSA signature over vbmeta
│   └── Error: "VMM: vbmeta: image verification failed!"
└── Parse and validate all descriptors
```

### 7.5 Check Rollback Index

```
Rollback Protection:
├── Read stored rollback counter from secure storage
├── Compare vbmeta rollback index against stored value
│   └── Error: "VMM: ERROR: rollback index is too old"
└── Blocks firmware downgrade
```

Y181→Y177 downgrade-block mechanism (rollback counter vs `vbmeta.rollback_index`, OEM RSA pubkey
extraction): `GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`.

### 7.6 Load and Verify boot Image

```
boot Image Verification:
├── Read boot_a or boot_b from eMMC
│   └── Error: "VMM: A/B: no boot image for slot %s"
├── Parse Android boot image header (kernel/ramdisk offset+size, command line)
├── Verify boot image signature
│   └── Error: "VMM: Error: Android signature verification failed"
├── Hash kernel and ramdisk
└── Compare against vbmeta hash descriptors
```

### 7.7 Configure Android Kernel Command Line

```
Command Line Additions:
├── androidboot.slot_suffix=%s       ← "_a" or "_b"
├── androidboot.verifiedbootstate=%s ← green/yellow/orange/red
├── androidboot.vbmeta.avb_version=1.1
├── androidboot.trustyimpl=-ghs
└── [All ABL parameters passed through]
```

### 7.8 Launch Android Guest VM

```
VM Launch:
├── ASP_VMX_SetGuestKernelAddr — Set kernel entry point
├── Configure guest memory map via EPT
├── Setup virtio devices for guest
├── Initialize guest CPU state
└── ASP_RunGuestVM — Start Android kernel execution
```

---

## 8. Phase 5: Android AAOS Boot

**Duration:** T=1500-15000ms
**OS:** Android Automotive 12 (API 32)
**Kernel:** Linux 4.19.305 (Broxton)

### 8.1 Linux Kernel Boot

```
Kernel Boot:
├── Decompress kernel from boot image
├── Initialize memory management
├── Start kernel threads
├── Probe device drivers
├── Mount rootfs (dm-verity protected)
└── Execute /init
```

### 8.2 Android Init (First Stage)

```
Init Execution:
├── Parse /init.rc and imported scripts
├── Mount filesystems (fstab.full_gminfo37_gb)
│   ├── /system (dm-verity)
│   ├── /vendor (dm-verity)
│   └── /product (dm-verity)
├── Create device nodes
├── Start ueventd
└── Set initial properties
```

First-stage mount chain (ACPI SSDT `ANDR0001` static-A/B facts, emulator-only fstab patch):
`platform/boot_chain.md`, `platform/partitions_storage.md`; see also Appendix E.

### 8.3 Key Init Scripts

| Script | Purpose |
|--------|---------|
| `init.bxtp_gm.rc` | Main GM initialization |
| `init.trusty-ghs.rc` | GHS Trusty integration |
| `init.protokey.rc` | ProtoKey security service |
| `init.audio.rc` | Audio subsystem |
| `init.crashlogd.rc` | Crash logging |

### 8.4 GHS Trusty Integration (`init.trusty-ghs.rc`)

```
on early-init
   setprop ro.hardware.gatekeeper trusty
   setprop ro.hardware.keystore trusty
```

### 8.5 ProtoKey Service (`init.protokey.rc`)

```
on post-fs-data
    mkdir /data/vendor/gm 0771 system system
    mkdir /data/vendor/gm/security 0771 system system
    setprop vendor.gm.security.state init

service gmprotokey /vendor/bin/gm_protokey
    class main
    user root
    group root system cache
    oneshot
```

### 8.6 Critical Services Start Order

```
class core:  vold, apexd, servicemanager, hwservicemanager, watchdogd
class hal:   android.hardware.automotive.vehicle@2.0-service-gm, android.hardware.boot@1.1-service,
             vendor.harman.hardware.ame@1.0-service, camera provider, audio HAL, keymaster@3.0 (Trusty-GHS)
class main:  gmprotokey, GHSCalibrations, gm_update_engine, surfaceflinger, audioserver, bootanimation
```

`vold`/`apexd` both set `reboot_on_failure` on crash.

### 8.7 GM Security Services

```
gmprotokey (/vendor/bin/gm_protokey):
├── Receives seed from VIP via GHS IPC (/dev/ghs/ipc)
├── Validates seed/key exchange
├── Creates /data/vendor/gm/security/
├── Sets vendor.gm.security.state property
└── Affects ADB shell access (uid=2000 vs root)

GHSCalibrations (/vendor/bin/GHSCalibrations):
├── Reads calibration data from GHS via /dev/ghs/cal
└── Applies runtime calibrations

gm_update_engine:
├── Monitors USB for update trigger files
├── Communicates with GHS OTA task
└── Manages A/B slot switching
```

### 8.8 Boot Animation

```
/system/bin/bootanimation:
├── Plays GM boot animation
├── Runs until sys.boot_completed=1
└── Transition to launcher
```

### 8.9 Boot Completed

```
on property:sys.boot_completed=1
├── sys.boot_completed=1
├── vendor.boot_completed=1
├── Enable CPU frequency governors
├── Enable cpuidle states
└── GHS Sign-of-Health monitoring active

GHS monitors Android heartbeat:
└── Failure: "GHS: [LIFECYCLE] Lost Android SoH - rebooting"
```

---

## 9. Complete Boot Chain Diagram

```
POWER ON (T=0ms)
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: VIP (RENESAS RH850) BOOT                            T=0-50ms       │
│   VIP_BOOT → VIP_APP → Read EEPROM → Security Check (§4.5, FULL in all     │
│   builds) → Enable SoC Power                                                │
└────────────────────────────────────────────┬────────────────────────────────┘
                                             ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: INTEL SOC BOOT                                     T=50-200ms      │
│   Intel CSE (ME) → SOC_ABL (kernelflinger) → Load+verify GHS INTEGRITY      │
└────────────────────────────────────────────┬────────────────────────────────┘
                                             ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: GHS INTEGRITY HYPERVISOR                           T=200-500ms     │
│   BSP_Init → VMX_Init → VT-d Init → Boot CPUs 1-3 → Start all GHS tasks      │
│   (VMM1 = primary Android VM manager; Lifecycle/VIP/OTA/Camera/Audio/GPU/   │
│   TEE tasks run alongside)                                                  │
└────────────────────────────────────────────┬────────────────────────────────┘
                                             ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: ANDROID VERIFIED BOOT (AVB)                        T=500-1500ms    │
│   Check BCB → Select A/B slot (misc@0x800, CRC32 only) → Load vbmeta        │
│   (AVB0 magic, RSA-2048/SHA-256) → Verify sig → Check rollback → Load boot  │
│   → Configure cmdline → ASP_RunGuestVM                                     │
└────────────────────────────────────────────┬────────────────────────────────┘
                                             ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ PHASE 5: ANDROID AAOS                                       T=1500-15000ms  │
│   Linux Kernel → init (dm-verity rootfs) → gmprotokey/GHSCalibrations/      │
│   gm_update_engine/keymaster@3.0 → Zygote → system_server → CarService →   │
│   HMI Ready                                                                 │
│   GHS monitors Android Sign-of-Health heartbeat; failure → reboot           │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 10. Security Boundaries

### 10.1 Security Layer Summary

| Layer | Mechanism | Bypassable? | Notes |
|-------|-----------|-------------|-------|
| **VIP_BOOT** | Harman checksum | Requires RE | Internal RH850 flash |
| **VIP_APP Security** | Function @ 0xb67d0 | Requires RE | Full ~906B in all builds (§4.5) — `$27`/seed-access validator, not SELinux, not the ADB gate ([Open Conflicts #1](#open-conflicts)) |
| **EEPROM MEC** | None (no CRC) | Yes (hardware) | I2C accessible — `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` |
| **Intel CSE** | Hardware root of trust | No | OTP fuses |
| **SOC_ABL / Boot Guard** | Intel Boot Guard, FPF fuses | Unknown (rejection profile not established) | FPF fuse configuration committed (`SocCfgLock`=1); FWSTS3 IBB verification done/pass (`platform/elk_recovery.md §2.3`). Whether a hash mismatch is rejected (Verified profile) vs only measured is open: MSR 0x13A absent on this Apollo Lake core, FIT pointer window closed post-boot, top 1 MiB SPI-NOR (KM/BPM) hardware Protected-Range-blocked (`FLOCKDN`). Full detail: `platform/elk_recovery.md §2.3`, `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`. |
| **SOC_ABL lock state (`OEMLock`)** | UEFI NV variable, GUID `1ac80a82-4f0c-456b-9a99-debeb431fcc1` | Open (SPI-backed vs RPMB varstore) | kernelflinger; `USE_TPM` not compiled in, so lock is not fTPM/TPM2-backed and not RPMB. Detail: `platform/elk_recovery.md §2.3 (F1)`. |
| **AVB vbmeta** | RSA-2048/SHA-256 | No (without signing key) | |
| **A/B Metadata** | CRC32 only | Potentially | Weak integrity (§11.5) |
| **Rollback Index** | Secure storage | No | Cannot decrement |
| **dm-verity** | Hash tree | Conditional | Active in enforcing |
| **SELinux** | MAC policy | OS-side only | Statement below |

The OS side (init/ramdisk) decides SELinux mode, not the VIP. Y175, Y177, and Y181 share a
byte-identical init that forces enforcing (`research/security/KERNEL_CVE_ANALYSIS.txt` Appendix E.8).

### 10.2 VIP Security Control

```
EEPROM Read (0x0440, 0x0A80)
         │
    ┌────┴────┐
    │ MEC=0x00│──→ Request seed from BCM ──→ Validate seed/key ──→ IPC to SoC: "normal mode"
    │(Normal) │
    └─────────┘
    ┌─────────┐
    │ MEC=0xFF│──→ Security function @0xb67d0 (FULL ~906B, same Y175/Y177/Y181, §4.5) ──→ IPC: seed/auth state to SoC
    │(Bypass) │
    └─────────┘
         │
         ▼
SELinux mode decided OS-side (ramdisk/init) — independent of this function and of MEC state.
```

### 10.3 MEC Counter Behavior

```
[PLC] MEC is %d. Ignoring Hypervisor Startup Timeout
[PLC] MEC is 0. Processing Hypervisor Startup Timeout
```

- **MEC = 0** (normal): VIP monitors GHS startup, resets on failure.
- **MEC ≠ 0**: VIP ignores hypervisor-startup issues for that boot cycle.

The ADB-gate semantics are settled: nonzero MEC in `[1,255]` = bypass; 0, query failure, or ≥256 =
cert check enforced (code-verified). The earlier "bypassed/unlocked vs production/locked" framing
was a misframing, and "244 = production/locked" is wrong. The hypervisor-startup-timeout suppression
here (MEC ≠ 0 → ignore) is a distinct consumer of the same byte. The increment/decrement mechanism
is code-identified (VIP_APP `FUN_0009ee42`). The only open item is the condition that writes
`DAT_febd3725 = 2` (the increment trigger), in a Ghidra-unanalyzed region at VIP_APP `0x9c730`.
See `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`,
`EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` Open Conflicts.

### 10.4 Three Consecutive Reset Behavior

This section describes VIP reset-timer suppression, not the GHS lifecycle failed-Android-boot
counter. Y181B lifecycle address `0x200E2D` compares that separate counter with 3 and takes the
dealer branch at >=3 — `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md §2.2.1`.

```
[PLC] ****There have been 3 Consecutive SoC Startup Failures****
[PLC] ****Hypervisor Startup Timer will not be active for this boot cycle****

[SS_SWC] ****There have been 3 Consecutive SoC-Only resets****
[SS_SWC] ****CSM reset for SoC-Only reset will not be active for this boot cycle****
```

After 3 consecutive failures, the hypervisor startup timer is disabled and the CSM reset is
disabled; the system continues to boot without those two checks.

---

## 11. Key Findings

### 11.1 Dual-Processor Architecture

The module has two processors: VIP (always-on MCU; power, CAN, security) and Intel Atom x7-A3960
(GHS hypervisor + Android guest). VIP boots first and controls SoC power sequencing.

### 11.2 VIP Does Not Control SELinux Posture

The VIP security function is a full validator in every build and contains no SELinux logic (§4.5);
SELinux mode is an OS-side property (§10.1).

### 11.3 GHS Hypervisor is Mandatory

Android runs as a guest VM under GHS INTEGRITY: VMX (VT-x), VT-d (IOMMU) device isolation, EPT memory
management.

### 11.4 AVB Enforced by GHS

The GHS VMM1 task implements this: vbmeta signature verification (RSA-2048), boot-image hash
verification, rollback-index checking.

### 11.5 A/B Metadata Uses Only CRC32

The A/B slot metadata in `misc` has no cryptographic signature. `[inferred]` this could be a
manipulation vector that forces slot switching or boot failures; this is not demonstrated (see
[Unverified](#unverified)).

### 11.6 MEC Counter Affects Behavior

When MEC ≠ 0, VIP ignores the hypervisor startup timeout. Whether this allows modified boot paths is
unverified (§10.3; [Unverified](#unverified)).

### 11.7 Failure Recovery Mode

After 3 consecutive boot failures, the hypervisor timer is disabled and the CSM reset is disabled;
the boot continues without those checks (§10.4).

---

## 12. Files Analyzed

### Primary Firmware Files

| File | Size | Component |
|------|------|-----------|
| `85098662` | 14.9 MB | SOC_HOSTOS (GHS INTEGRITY) |
| `85738845` | 6.0 MB | SOC_ABL (Intel Bootloader) |
| `86331656` | 1.9 MB | VIP_APP (Y181 Renesas firmware) |
| `86331636` | 1.4 GB | SOC_PRODUCT (Android /product image) |
| `86331654` | 1.5 GB | SOC_SYSTEM (Android /system image) |
| `86331650` | 467 MB | SOC_VENDOR (Android /vendor image) |

Android image roles come from `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y181B/USB_Files/delivery_manifest.csv` (modules 57/22/26). File hashes (SHA-256/MD5) are in `BOOT_CHAIN_ANALYSIS.txt`, except the §4.5 comparison in Appendix D.

### Documentation Files Consulted

| Path | Content |
|------|---------|
| `GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md` | GHS hypervisor analysis |
| `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` | Boot/recovery flow |
| `VIP_CONTROL_ANALYSIS.txt` | VIP boot control research |
| `VIP_FIRMWARE_Y177_Y181_COMPARISON.md` | Y177 vs Y181 differences |

### Init Scripts Analyzed

| Path | Purpose |
|------|---------|
| `vendor_extracted/etc/init/hw/init.bxtp_gm.rc` | Main GM init |
| `vendor_extracted/etc/init/hw/init.trusty-ghs.rc` | GHS Trusty integration |
| `vendor_extracted/etc/init/init.protokey.rc` | ProtoKey service |
| `vendor_extracted/etc/init/hw/init.audio.rc` | Audio subsystem |

---

## Appendix A: Error Messages

### VIP Error Messages

```
[PLC] MEC is 0. Processing Hypervisor Startup Timeout
[PLC] ****There have been 3 Consecutive SoC Startup Failures****
[J6_CDD] Reboot to BOLO
[SS_SWC] Theftlocked Active
[SBAT] SbaTicketValidation: Loading keyNBID NVM with default value
```

### GHS/VMM Error Messages

```
VMM: Error: vbmeta signing key does not match known valid key
VMM: vbmeta: image verification failed!
VMM: ERROR: rollback index is too old
VMM: Error: Android signature verification failed
VMM: Failed to verify slot %s
VMM: A/B Boot: ERROR: no valid boot slot
VMM: ERROR: failed to read A/B metadata from 'misc'
VMM: Warning: A/B metadata CRC failure!
VMM: Warning: A/B metadata: magic number mismatch
VMM: I/O error loading boot slot: %d
VMM: A/B Boot: No more remaining attempts for slot %d
GHS: [LIFECYCLE] Lost Android SoH - rebooting
```

### Android Error Messages

```
vold: failed to mount
apexd: activation failed
keymaster: failed to initialize
init: critical process died, rebooting
```

---

## Appendix B: Timing Specifications

| Event | Typical Time | Timeout |
|-------|--------------|---------|
| VIP Boot Complete | 50ms | N/A |
| Intel CSE Init | 100ms | N/A |
| ABL Execution | 100ms | N/A |
| GHS Kernel Init | 200ms | 300ms |
| GHS Tasks Ready | 300ms | 1500ms |
| AVB Verification | 500ms | N/A |
| Android Kernel | 1000ms | N/A |
| Android Init | 3000ms | 6000ms |
| Boot Complete | 10000-15000ms | 120000ms |

The typical-time column is estimated, not from an independent timing trace (see [Unverified](#unverified)). The timeout column comes from PLC cal values (§3, §4.8).

---

## Appendix C: IPC Protocol

### VIP ↔ SoC Communication

| Parameter | Value |
|-----------|-------|
| **IPC Version** | 4.1.0 |
| **API Version** | 0404 |
| **Framing** | HDLC |
| **Window Size** | 5 |
| **IFRAME Timeout** | 50ms |
| **UFRAME Timeout** | 20ms |
| **Physical** | UART `/dev/ttyS1`, 1,000,000 baud (`/vendor/etc/ipc4.cfg` `com_speed=1000000`, read from the SOC_VENDOR image `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y181/86331650`; `platform/vip_ipc_ghs.md` §3.3). |

This HDLC/IPC framing is the VIP↔SoC link at the GHS-task level. On the Android guest side there
is no `N_HDLC` line discipline in the kernel (kernel `.config` extraction). The guest never owns
`/dev/ttyS1` as a kernel HDLC device. The link surfaces to Android guest userspace through
`IPCServer`, which fans the channel into per-channel Unix sockets (`/vendor/etc/ipc4.cfg`) that
`libipc.so` clients (VHAL, powermode, rtcd, gmlocation) connect to. Wire format:
`platform/boot_chain.md`, `platform/emulator.md`.

### GHS IPC Channels

```
tipc_conns (Trusty IPC)
ConnToVIP
ConnToVMM_*
ConnToCamera_*
ConnToTEE_*
ConnToLifecycle
ConnToCalibrations
ConnToOTA
```

Full channel enumeration: `GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`.

---

## Appendix D: Binary Evidence (pointer)

Byte-level proof that underlies this walkthrough — file hashes, hex dumps, string offsets with
addresses, `cmp -l` diff counts, init-script captures, reproduction commands — lives in
`BOOT_CHAIN_ANALYSIS.txt`.
The §4.5 security-function evidence is kept here:

**Region @ 0xb67ce (security function), Y177 vs Y181, byte-for-byte:**

```
Y177 (86283151): 000b67ce: ff30 0052 7f00 8807 e3ff 06c8 9900 033d  .0.R...........=
Y181 (86331656): 000b67ce: 7f00 8807 e3ff 06c8 9900 033d 0545 074d  ...........=.E.M
```

Shared function bytes `7f 00 88 07 e3 ff …` appear at `0xb67ce` in Y181 but at `0xb67d2` in Y177.
The leading `ff 30 00 52` in Y177 is the tail of the preceding function (§4.5).

Hashes: SOC_HOSTOS (85098662) and SOC_ABL (85738845) are MD5-identical between the Y177 and Y181
update packages; only VIP_APP (86283151 vs 86331656) differs. SHA-256:
Y181/85098662 (SOC_HOSTOS/GHS) `317ae85ccf759476755411e66593dde9f879a43732cd342b4e101e4026535ed3`;
Y181/85738845 (SOC_ABL) `77b866c6492aa0e8fd2aab8d986182bdef597820a63e0d688a06a12a67f4aed8`;
Y181/86331656 (VIP_APP) `dbdbb9da3dc14f93e37b94c0e1c5a42921c46fc6e89911159872a6e9e0f87acc`.
MD5: `ded73e3f9026fc8f802bd7485837fc45` (85098662, both builds, identical),
`61efd392e75660c3eafa92b01be8ed7b` (85738845, both builds, identical), VIP_APP
`680b0e61aa6c39a28badbd73e5356af2` (Y177/86283151) vs `e47928d9f409834083abc9a068ce65e0`
(Y181/86331656, different). The build-to-build difference is confined to VIP_APP, and is the
15-18 recompiled-source bytes of §4.5, not a disabled check.

---

## Appendix E: Kernel Configuration + GHS Coupling

The team extracted this from the Y181B boot image, and cross-checked it byte-identical against
the live device `.config`. Material already stated in `platform/emulator.md` and `platform/boot_chain.md` is
pointered; only boot-image/kernel-identity evidence unique to this tier is kept.

### E.1 Boot Image (Y181 build 86331652)

Android boot header v2, page size 2048. Kernel: x86_64 bzImage, 15,364,688 bytes, LZ4-compressed
vmlinux, load addr `0x10008000`. Ramdisk: 20,984,589 bytes, LZ4-legacy, load `0x11000000`. The
"Second" 8061-byte blob is an Intel NHLT audio-DSP ACPI table wrapper, not boot code. `dtb` size 0
(no device tree — pure ACPI). Evidence: `firmware/update_packages/Y181/86331652` header (python
struct read, ledger D2a-028). Format and load addrs also match Y175 boot_a.img, but the two
byte-sizes are build-scoped: Y175 boot_a.img
(`emmc_dump/Y175_bench/EMMC/Y175B_partitions/boot_a.img`) has kernel_size=15,348,304 and
ramdisk_size=19,752,549.

### E.2 Kernel Identity (unique)

`Linux version 4.19.305-240125T145315Z-gf1edde901aa7 ... SMP PREEMPT ... Tue Jul 22 07:52:16 EDT
2025`, clang 12.0.7 (Android r416183b1), x86_64, SMP, `NR_CPUS=32`, `HZ=1000`, X2APIC, KASLR on.
This is the Android Common Kernel 4.19 base, GM/Intel-patched (GHS drivers, Titan/Broxton Apollo
Lake program, IPU4 camera, Trusty TEE).

### E.3 GHS Coupling, Platform, Storage, virtio, Cmdline, First-Stage Mount (pointer)

`platform/emulator.md` and `platform/boot_chain.md` state in full: `CONFIG_PARAVIRT` off / no
pv-ops contract, the `ghs_comms` PCI driver (vendor `0x1B95`, device `0xA000`) and sibling
GHS-coupled drivers, the Apollo-Lake platform config, the virtio-pci-legacy-only storage/console
posture (no `VIRTIO_MMIO`/`VIRTIO_NET`; incompatible with goldfish/ranchu), the full boot cmdline
(base `enforcing=0 androidboot.selinux=permissive` tokens followed by a later `enforcing=1
androidboot.selinux=enforcing` pair that wins), and the ACPI SSDT (`ANDR0001`)/static-A/B
first-stage-mount chain.

---

## Appendix F: QEMU Portability — Dependency Classification

`platform/emulator.md` owns the current status (real GM kernel boots to a themed AAOS home screen
on `qemu-system-x86_64`/q35): live state, native-VHAL/no-shim finding, software-rendering graphics
stack. The one table `platform/emulator.md` points back into this doc for:

### F.1 Per-Dependency Classification

(providable = QEMU supplies natively; patchable = needs a cmdline/config/ACPI tweak; stubbable = needs
a software shim; hard-blocker = absent, stays dead)

| Dependency | Class | Notes |
|---|---|---|
| CPU/entry/ACPI-fstab/storage(virtio-blk)/console/e1000e-networking/AVB | Providable/patchable | q35+virtio-pci+ACPI-SSDT-injection, no kernel source changes |
| Display (i915 expects real Gen9 GPU) | Stubbable / GPU-accelerable | `DRM_BOCHS` software path; hardware-accelerated virtio-gpu build — `platform/emulator.md` |
| VIP/IPC (ttyS1 userspace protocol) | Stubbable | `libipc_shim.c`/frame-injection tooling, kernel-agnostic; native IPCServer finding in `platform/emulator.md` |
| GHS transport (`ghs_comms` PCI device, `/dev/ghs/*`) | Stubbable/absent | driver never binds; no panic |
| A/B boot-control (`GHS_VMM_BOOTLOADER_CONTROL`) | Stubbable | `androidboot.slot_suffix` on cmdline + static/software `IBootControl` HAL |
| Hardware keymaster/attestation/RPMB (Trusty TEE, requires GHS) | Hard blocker | software-keymaster stub |
| Harman AVB audio (802.1BA + NXP TDF8532 codec) | Hard blocker | Google `audio@6.0` stub |
| GHS cal/chime/camera/emmc-health overlay tasks | Stubbable/absent | |

---

## Open Conflicts

1. **VIP-vs-SoC-side ADB gate.** The VIP function (§4.5) is a `$27`/seed-access validator; the ADB
   unlock decision is SoC-side (MEC/`is_secure_mode` via DID 0xF1A0), owned by
   `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md §0.9/§0.10`, `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`.

---

## Unverified

- TI DP83TC811 Ethernet PHY identity — needs: direct part read or schematic citation (currently "likely").
- Phase-time estimates (§2, Appendix B typical-time column) — needs: an independent boot timing trace (UART/logic-analyzer timestamps).
- SBAT acronym: the firmware names the subsystem `SbaTicketValidation` (§4.3/§6), so SBAT = "Sba Ticket". No firmware string or GM doc spells out the leading "SBA" yet. Needs: a GM doc that defines the acronym.
- VIP security validator ~906-byte size/semantics (@Y175 0xb6708 / Y177 0xb67d4 / Y181 0xb67d0) — needs: RH850 disassembly of 85759599 (D1 Ghidra project `85759599_rh850`). The image and offset are present; the function boundary/size is not re-derived (ledger D2a-033).
- GHS-image signature runtime enforcement via one-byte sig-corrupt A/B boot test (§5.2) — needs: preserved `runA_capture.txt`/`runB_capture.txt` ioreg/USB-enum captures or a cold-boot UART of a flipped-byte GHS flash. Sig cryptographic validity is verified (BOOT_TRUST §8); the reject-to-fastboot behavior is not on disk (ledger D2a-008).
- A/B-metadata CRC32 manipulation vector (§11.5) and MEC≠0 "modified boot path" (§11.6) — needs: a bench demonstration or runtime capture; currently `[inferred]`.
