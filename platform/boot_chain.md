# Boot Chain

**Device:** GM Info 3.7 (gminfo37) | **Platform:** Intel Apollo Lake (Broxton) | **Android:** 12 (API 32)

Scope of this document:
- boot phases from VIP power-on to AAOS
- GHS init tasks and lifecycle
- boot modes
- guest cmdline
- AVB flow
- A/B + BCB structures
- rollback
- signing/trust hierarchy
- boot timing
- GHS-guest connection map
- update engine and manifest command sequence
- recovery USB trigger files
- GSI/DSU boot gate

Other docs own the ELK/Probe/recovery evidence and partitions (pointers below).

Evidence tags: **[V]** verified on hardware/live read, **[C]** confirmed (dated live/binary observation), **[U]** unverified/inferred, **[X]** external-sourced. Dates are the observation date.

Related: [elk_recovery.md](elk_recovery.md), [partitions_storage.md](partitions_storage.md), [ota_update_stack.md](ota_update_stack.md), [ota_programming_roles.md](ota_programming_roles.md), [vip_ipc_ghs.md](vip_ipc_ghs.md), [security.md](security.md), [firmware_versions.md](firmware_versions.md), [hardware_specs.md](../hardware/specs.md), [emulator.md](emulator.md), [qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md), [`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md), [`../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md`](../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md).

---

## Boot Phases

5-phase sequence from VIP MCU power-on through Android verified boot:

```
1. VIP MCU (RH850) — power sequencing, CAN init, SoC power-on
2. Intel CSE — hardware root of trust, measured boot
3. SOC_ABL — Intel bootloader, loads GHS
4. GHS INTEGRITY — hypervisor init, AVB verification of Android images
5. Android AVB — verified boot into AAOS
```

Phase 2 detail ([X] Intel 336256-004US as quoted in [hardware_specs.md](../hardware/specs.md) §4 "Boot Guard / IFWI"). Boot Guard + TXE/CSE (HECI) is the pre-GHS trust stage on the Intel compute-module side. It lives in the module's ISSI SPI-NOR IFWI, separate from the carrier eMMC that holds GHS + Android. The eMMC boot device is PCI `00:1c.0` (matches `androidboot.diskbus=1c.0`, see [Boot Configuration](#boot-configuration)). [hardware_specs.md](../hardware/specs.md) owns the HSUART assignment (UART1 GNSS repurposed by GM for VIP IPC, UART2 = Host OS Debug).

### GHS Kernel Init Sequence (Phase 4 detail)

On the boot CPU, before any task launches:

```
BSP_InitializeOnBootCpu
  → ASP_PreCrtInitializeBootstrap
  → ASP_VMX_InitializeOnBootCpu       (VT-x enable, VMCS setup, EPT page tables)
  → ASP_VTD_Init                      (IOMMU init, DMA remapping)
  → BSP_Initialize
  → BSP_BootSecondaryCpus             (cores 1-3 via INIT-SIPI sequence)
  → SetupBootTables
  → RunInitialTasks                   (launch all GHS tasks)
```

### GHS Task Inventory (RunInitialTasks)

**Core**
- `VMM1_InitialTask` — Android virtual machine manager (guest VM); performs AVB (see [AVB Verification](#avb-verification))
- `Lifecycle_InitialTask` — Android health monitoring, shutdown coordination (see [Lifecycle Management](#lifecycle-management))
- `VIP_InitialTask` — VIP MCU communication (HDLC over `/dev/ttyS1`). **[C] 2026-09, Y181B kernel `.config` extraction: no `N_HDLC` line discipline is compiled into the Android guest kernel.** HDLC framing terminates below the Android guest (GHS-side task). On the Android side, the link is a userspace protocol. `IPCServer` fans the channel into per-channel Unix sockets (`/vendor/etc/ipc4.cfg`). `libipc.so` clients connect to these sockets (see [emulator.md](emulator.md)). This is not a kernel-driver dependency. Channel/protocol detail: [vip_ipc_ghs.md](vip_ipc_ghs.md). (Which side owns `ttyS1`: see [Open conflicts](#open-conflicts) #3.)
- `OTA_InitialTask` — over-the-air update coordination

**Hardware**
- `Camera_InitialTask` — IPU4 camera pipeline
- `Audio_InitialTask` — HDA (High Definition Audio) controller
- `GPU_InitialTask` — Gen9 GPU (i915)
- `Chimes_InitialTask` — chime/alert audio playback
- `Dirana_InitialTask` — Dirana tuner/audio DSP
- `DisplayI2C_InitialTask` — display controller via I2C

**Security**
- `TEE_Keymaster` — hardware-backed key generation/storage
- `TEE_HW_Crypto` — hardware cryptographic operations
- `TEE_Storage` — secure storage via RPMB (Replay Protected Memory Block)
- `TEE_Gatekeeper` — gatekeeper server (`.tee_gatekeeper` section, GHS_FILE_MAP_85098662.md §7A.1 boottable-derived)
- `TEE_Router` — fans tipc connections to TEE_* servers. `TEEAtt` is a VMM1-side connection to this server, not a separate AS (GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md §7A.4)

**Other**
- `Calibrations_InitialTask` — vehicle calibration data
- `Lines_InitialTask` — guideline/overlay rendering
- `Audit` — security audit log (`.audit` section; GHS_FILE_MAP_85098662.md, §7A.1)
- `EMMC` — eMMC mux server (`.emmc_mux` section). GHS keeps eMMC/SDHC and mediates to the guest via this server

### Guest-kernel coupling to GHS (boot-relevant facts)

Source: Y181B (gminfo37 CSM) boot image, extracted from the firmware package. The image is cross-checked byte-identical against the live device `.config` ([C] 2026-09-27; `emulator.md` L29-87). Full per-dependency table: `../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` Appendix G. Full kernel-config evidence: [Appendix F, kernel configuration / GHS coupling (2026-09)](../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md#appendix-e-kernel-configuration--ghs-coupling). QEMU portability: [Appendix G](../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md#appendix-f-qemu-portability--dependency-classification).

- `CONFIG_PARAVIRT` is **not set**. `CONFIG_HYPERVISOR_GUEST=y` enables only optional detection (no `KVM_GUEST`/`XEN`/`HYPERV`/`PVH`/`JAILHOUSE_GUEST`). Core MMU/timekeeping/IRQ/scheduling is bare-metal x86_64 although the kernel runs as a GHS INTEGRITY guest.
- GHS coupling is at the device-driver layer:
  - `ghs_comms` — PCI driver bound to a GHS-presented virtual PCI function (vendor `0x1B95`, device `0xA000`). It uses BAR-mapped rings, MSI-X, and a host/guest version handshake.
  - `ghs_vmm_bc` — A/B slot / boot-control; delivers guest TSC frequency from the VMM.
  - `gm_ghs_mmc`, `snd_ghs_pcm`, `ghs_camera_memory_map` — paravirtual MMC/audio/camera drivers.
  - All are ordinary probe()-based PCI/platform drivers. They stay unbound (no panic) when the backing GHS device is absent (e.g. `Unable to open file: /dev/ghs/emmc-health`).
- virtio is present but narrow. `VIRTIO_PCI=y` (legacy), `VIRTIO_BLK`, and `VIRTIO_CONSOLE` back Trusty TEE only. The kernel has no `VIRTIO_MMIO`, `VIRTIO_NET`, `VIRTIO_INPUT`, or `VIRTIO_BALLOON`. Thus the kernel is incompatible with goldfish/ranchu by construction. `CONFIG_E1000`/`E1000E=y` and `DRM_BOCHS=y` (alongside `DRM_I915=y`) are compiled in.
- Timebase: no TSC override needed (`tsc: Refined TSC clocksource calibration: 2693.33 MHz` → `Switched to clocksource tsc`, observed on the emulated boot).
- First-stage fstab: the ramdisk `first_stage_ramdisk/fstab.full_gminfo37_gb` marks partitions `logical,first_stage_mount`. On the emulator boot, the working fstab patch drops `logical`/`avb`. The patch points each `first_stage_mount` entry (system/vendor/product) at `/dev/block/pci/pci0000:00/0000:00:1c.0/by-name/<partition>` with `slotselect`. First-stage init on this kernel never creates the flat `/dev/block/by-name/...`. Dynamic-partition vs static-A/B conclusion: [partitions_storage.md](partitions_storage.md).
- Serial labels (vendor `file_contexts`):
  - `ttyS0` = `bluetooth_serial_device`
  - `ttyS1` = `ipc_serial_device` (VIP/libipc channel; reserved for IPCServer, `/vendor/etc/ipc4.cfg`)
  - consoles are `ttyS2`+ (`serial_device`)
- Boot-control resolves partitions with `androidboot.slot_suffix=_a` + `slotselect` with no GHS VMM bootctrl present. AVB verity-off path works on the emulator. Hardware keymaster/attestation/RPMB (Trusty + GHS) remain hard blockers there. GHS is a service-layer blocker (vendor daemons/HALs stay dead), not a boot-layer one.

---

## Special Boot Modes

GHS selects the mode from BCB (Boot Control Block) or external triggers:

| Mode | Trigger | Description |
|------|---------|-------------|
| 1. Normal A/B | Default | Standard A/B verified boot into Android |
| 2. Recovery | BCB `boot-recovery` | Recovery (no separate recovery partition — uses the boot image) |
| 3. See-Dealer | BCB `boot-see-dealer` | Service-required screen, directs user to dealer |
| 4. ELK | GHS lifecycle recovery target | Fallback boot target for diagnostics/recovery |
| 5. Diagnostic | Service tool | Factory/dealer diagnostic mode |

Execution boundary ([V] 2026-11-12): VMM maps both `boot-recovery` and `boot-see-dealer` into the Linux/Android guest recovery flag. As a result, ordinary recovery, the dealer UI and recovery-fastbootd are not three bare-metal environments. Recovery fastbootd is separate from ELK. Y181B recovery recognizes `boot-fastboot`/`--fastboot` and sets `sys.usb.config=fastboot`. Observed: the recovery log of a see-dealer entry shows `boot-recovery` + `--show_return_to_dealer`. It does not show literal BCB `boot-see-dealer` (see [elk_recovery.md](elk_recovery.md)).

**[elk_recovery.md](elk_recovery.md) owns these topics (pointer only):**
- recovery fastbootd path
- ELK reciprocal lifecycle/OTA IPC + HECI request
- lifecycle ACPI power-state handler
- Probe06/Probe08 RAM boot
- custom Linux (4.19.283, `7.3.5-probe-stable02`) via ELK RAM download/boot
- eMMC `mmcblk1`
- native framebuffer
- ELK unlocked-vs-AAOS-locked observation
- the automatic boot-candidate order (eMMC `ghs_isys_a` → `ghs_isys_b` → SPI ELK → partition 5 @ `0x7D0000` → CLI)

Evidence: [`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) §2.3.1-§2.3.3. Display bring-up: `video/display_subsystem.md`.

---

## Boot Timing

Kernel start to screen (~24.5 s total), approximate:

| Milestone | Time |
|-----------|------|
| Kernel → zygote | ~8 s |
| System server ready | ~15 s |
| Screen enabled | ~24.5 s |

- 13 `Davey!` events during boot (all SystemUI), none during streaming.
- System-server initialization and GM service startup dominate this time.

---

## Boot Configuration

Kernel cmdline (set by GHS via `ASP_VMX_SetGuestKernelAddr`):

```
clocksource=tsc tsc=reliable
acpi_pm_good
i915.avail_planes_per_pipe=0x000003
i915.enable_pvmmio=0
androidboot.diskbus=1c.0
androidboot.boot_devices=pci0000:00/0000:00:1c.0
androidboot.trustyimpl=-ghs
androidboot.product.hardware.sku=gv221
```

Added during AVB verification: `slot_suffix`, `verifiedbootstate`, `vbmeta.avb_version=1.1`, `hash_alg=sha256`.

Further tokens appear in Y181B boot-log / recovery `last_kmsg*` cmdlines ([C] 2026-11-12):

- `ABL.secureboot=1`: ~188 occurrences per archive, 376 if the duplicate export is counted twice. It is present only in retained kernel-log cmdlines. Live `getprop ro.boot.ABL.secureboot` is empty, so the flag is cmdline-only.
- `androidboot.selinux=permissive` / `enforcing=0` (early tokens), followed by a later `enforcing=1` / `androidboot.selinux=enforcing` pair.
- `androidboot.trustyimpl=-ghs`
- `androidboot.force_normal_boot=1`
- `androidboot.bootreason=cold|reboot`

Runtime is Enforcing. "Later pair wins" is inferred [U]. On Y175, `ro.boot.selinux=permissive` appears in the cmdline, but all 179 captured avc lines show `permissive=0` (runtime Enforcing). SELinux posture: [security.md](security.md). The stock Y175 cmdline carries no `androidboot.android_dt_dir` (kf4abl appends none), so `fs_mgr` never reads the SSDT fstab ([partitions_storage.md](partitions_storage.md)).

**Static GHS-slot corroboration [C] 2026-11-18:** extraction from a complete eMMC backup found `ghs_isys_a` at sectors 2048–133119 and `ghs_isys_b` at 133120–264191, both 64 MiB. They are byte-identical (`SHA-256 13e168dd9ff073f2c40ef1fb42ed44627474554dbf9d4a2f23879a8c77f525a0`) IPK-style containers. Each carries board/part metadata. A 14,924,936-byte stripped, statically linked 32-bit x86 ELF (entry `0x200000`) follows it at offset `0x5c`. Its `.bootargs`, `.boottable`, `.vmm1`, `Guest1_VM_Memory_RAM*`, and Android-key sections are present. The `BootargsDev`, `OtaUpdateBootArgsIod`, `KeymasterBootArgsIod`, `kernel_boot_params`, and `parse_cmdline` symbols/string evidence are also present. Together they corroborate that GHS builds the guest boot inputs and runs a VMM guest.

This static result does not by itself recover every cmdline field or establish its runtime dataflow. The concrete AAOS cmdline and `ASP_VMX_SetGuestKernelAddr` behavior above are the controlling evidence. Code for console logs and Ethernet/ARP is present. No interactive GHS shell daemon (`ssh`, `dropbear`, `telnet`, or `inetd`) is demonstrated.

---

## AVB Verification

GHS `VMM1_InitialTask` performs AVB, not Android:

```
1. CheckRecoveryMode()          — reads BCB from misc partition
2. A/B slot selection            — misc@0x800, CRC32 only (no crypto signature)
3. Load vbmeta                   — AVB0 magic, header required_libavb_version 1.0
                                   (bytes 4-11 = `00000001 00000000`; the `1.1` is the
                                   `androidboot.vbmeta.avb_version` cmdline token, not the
                                   header field), avbtool 1.2.0
                                   (byte-confirmed stock upstream libavb —
                                   offset 0 = `41 56 42 30` = `AVB_MAGIC`, RSA2048/SHA256,
                                   flags=0x00000000 i.e. verification NOT disabled, zero
                                   GM-specific fields)
4. Verify signing key            — RSA-2048 `current_android_key`, embedded in the GHS
                                   image (not SOC_ABL `.oemkeys`;
                                   research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md §5-6)
5. Check rollback index          — GHS independent counter in misc
6. Load boot partition           — verify hash against vbmeta descriptor
7. Set kernel cmdline            — slot_suffix, verifiedbootstate,
                                   vbmeta.avb_version=1.1, hash_alg=sha256
8. ASP_VMX_SetGuestKernelAddr   → ASP_RunGuestVM (launch Android)
```

### Live runtime posture (end-state of the chain)

**[C] Y175, 2026-10-05** — `W213E-Y175.5.2-SIHM22B-383.1`, capture `/tmp/radio_audit/20261005_232227/raw/`:

- `ro.boot.verifiedbootstate=green`, `ro.boot.flash.locked=1`, `ro.boot.vbmeta.device_state=locked`, `sys.oem_unlock_allowed=0`, `ro.oem_unlock_supported=` (empty).
- `ro.debuggable=0`, `ro.secure=1`, `ro.adb.secure=1`, `ro.build.type=user`, tags `release-keys`.
- vbmeta: `ro.boot.avb_version=1.2` / `ro.boot.vbmeta.avb_version=1.1`, `hash_alg=sha256`, `size=3328`, `digest=76b736eaf87d186de5f03f08176b67ae2cdcf91130b4350b328b0876c00bb585`.
- SELinux Enforcing at runtime (all 179 avc lines `permissive=0`).
- **Unverifiable from a shell uid 2000:** steps 1-6 internals (the GHS-embedded `current_android_key` RSA-2048 key, AVB0/vbmeta parse, CRC32 slot metadata, GHS rollback counter in `misc`).
- `verity.txt` captured only `green`/`1` and an empty `===VERITY` section. Thus that capture does not independently evidence the runtime dm-verity state.

**[C] Y181B, 2026-11-12** (adb getprop, directly read) — `W231E-Y181.3.2-SIHM22B-499.3`:

- Android 12/SDK 32, patch `2025-06-05`, `ro.bootloader=2344`.
- `ro.boot.verifiedbootstate=green`, `ro.boot.vbmeta.device_state=locked`, `ro.boot.flash.locked=1`.
- `ro.boot.slot_suffix=_a`, `ro.boot.product.hardware.sku=gv221`.
- `ro.boot.vbmeta.avb_version=1.1`, `ro.boot.avb_version=1.2` (the "AVB 1.1" shorthand applies only to the vbmeta-side token).
- Kernel `4.19.305-240125T145315Z-gf1edde901aa7`.

**Slot history** (Y181B radio, 2026-11-12):
- Retained recovery kernel logs (31 boots, `last_kmsg`..`.30`), oldest → newest: A x2, B x5, A x7, B x5, A x12. The radio alternated slots (two B episodes in the window). The 2026-09-28 recovery install changed the active slot from 1 to 0. The current slot is A, with `slot_switched=N`.
- Update-engine logs (`rg -n 'Loaded metadata from source slot' ~/Desktop/gminfo37_update_cache_FORENSIC_LLM.txt`): A (from 02-03) → B 02-10 10:45:17 → A 04-30 20:46:48 → B 08-25 07:09:17 → A 09-28 17:33:45 → still A at 11-12 13:10. The four changes match the four USB installs. The retained recovery logs alone cover only 31 boots.

### A/B Metadata Structure

Located in `misc` (`vda9`) at offset `0x800`. **CRC32-only** (no crypto signature on slot metadata).

```c
// A/B metadata at misc+0x800
struct ab_metadata {
    uint8_t  magic[4];          // "\0AB0" (misc/BCB slot-metadata magic — distinct from
                                 // the "AVB0" vbmeta magic above; GitHub issue #1 @DymOK93,
                                 // confirmed by vbmeta.img byte analysis: offset 0 =
                                 // 41 56 42 30 = stock libavb AVB_MAGIC)
    uint8_t  version;           // metadata version
    uint8_t  reserved[3];
    struct {
        uint8_t  priority;
        uint8_t  tries_remaining;
        uint8_t  successful_boot;
        uint8_t  reserved;
    } slot_info[2];             // slot A, slot B
    uint32_t crc32;             // CRC32 of above fields
};
```

**BCB (Boot Control Block)** at `misc` offset `0x000`:

```c
struct bootloader_message {
    char command[32];    // "boot-recovery", "boot-see-dealer", etc.
    char status[32];
    char recovery[768];
    char stage[32];
};
```

GHS contains a typo in its error string, `"metatdata"` (sic), when referring to this structure.

### Rollback Protection

- GHS keeps an independent rollback counter in `misc`. GHS enforces it at the hypervisor level, independent of Android AVB's rollback index.
- Both Y177 and Y181 `vbmeta` images have `rollback_index=0`; the GHS counter is separate.
- `"version check disabled"` in the OTA manifest only affects the write phase. GHS enforcement at boot stays independent of this setting.
- OTA-side view of the same counter: [ota_update_stack.md](ota_update_stack.md).

---

## Signing Hierarchy and Secure-Boot Trust Layers

### Signing hierarchy

| Level | Component | Signer |
|-------|-----------|--------|
| 1 | VIP (RH850 firmware) | GM |
| 2 | Intel ABL (SOC_ABL bootloader) | Intel / GM |
| 3 | GHS INTEGRITY (hypervisor) | Green Hills / GM |
| 4 | Android AVB (vbmeta keys, GSI keys q/r/s) | GM (RSA-2048 vbmeta key = GHS-embedded `current_android_key`, not `.oemkeys`; [`../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`](../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) §5-6) |

### Module signing status (package level)

Package-level TSS signing tier (DPS package signing, from the DPS package inventory). This is distinct from image-level Boot-Guard/IFWI signing and is not a per-image signature claim:

| Status | Modules |
|--------|---------|
| TSS-signed (package tier) | VIP_APP, SOC_HOSTOS, SOC_SYSTEM/VENDOR |
| Not TSS-signed (package tier) | SOC_BOOT, SOC_UTILS, SXM, GPS, TUNER, ETH_SWITCH, SOC_ACPIO, SOC_VBMETA, SOC_PRODUCT, VIP_BOOT, SOC_ABL |

The earlier boot stages (Intel CSE measured boot, GHS AVB) cover package-tier-unsigned modules (including SOC_BOOT, SOC_VBMETA, SOC_ABL), not a package-level TSS signature. This does not assert the presence or absence of image-level signatures. DPS package inventory: [ota_programming_roles.md](ota_programming_roles.md). See [Open conflicts](#open-conflicts) #1 on SOC_ABL.

### 5-layer trust hierarchy

| Layer | Component | Mechanism | Details |
|-------|-----------|-----------|---------|
| 1 | Intel CSE | Hardware root of trust | OTP fuses, immutable, first code executed |
| 2 | SOC_ABL (SoC Application Boot Loader) | Intel IPK format | ~6 MB signed image; `.oemkeys` holds the RSA-2048 public key for chain validation |
| 3 | GHS INTEGRITY hypervisor | RSA-2048/SHA-256 (ABL→GHS); Gate-1 self-integrity (CRC32+SHA-1 internally) | GHS image carries an appended RSA-2048/SHA-256/PKCS#1-v1.5 signature (256-byte sig @ `0xE3CE20` in extracted file `85098662`, = `0xe3cc00` in the on-eMMC `ghs_isys` partition; +0x220 wrapper delta); signing OEM "OS Kernel" key is embedded in the Boot-Guard-authenticated OBB/ELK (@ `0x114000`) and hashed in the CSE FTPR Key Manifest. The 1-byte sig-corrupt reject-to-fastboot boot test is unverified (see `## Unverified`). `BSP_CRCCheck`/`BSP_SHA1Check` are GHS's own Gate-1 self-integrity checks over its in-memory image, a distinct and subordinate layer. Owned: [`../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`](../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) §8 |
| 4 | AVB | RSA-2048 / SHA-256 | `vbmeta` signature verified by GHS VMM1 before Android kernel loads |
| 5 | dm-verity | Runtime block integrity | Protects system, vendor, product; hash tree verified on read |

**[C] live-Y175 2026-10-05:** layers 1-3 are unverifiable from a locked user shell. The GHS image is fully mapped from extracted firmware `85098662` ([FW 85098662; 2026-10-10], `GHS_FILE_MAP_85098662.md`). It has no compressed/encrypted code, and the opaque payload is 0 B. The 768 B tail is the 256 B `current_android_key` modulus @ `0xE3CCB0` plus a 512 B signature/modulus block @ `0xE3CE20`. The exponents 65537 are @ `0xE3CDB0`/`0xE3D020`.

The props listed under [Live runtime posture](#live-runtime-posture-end-state-of-the-chain) support layer 4. The dm-6/7/8 device-mapper mounts of `/`, `/vendor`, `/product` (all `ro,seclabel`) support layer 5. No dm-verity *status* text was captured.

### Boot-lock state and Boot Guard (SOC_ABL / kernelflinger analysis)

**Revision boundary:** the SOC_ABL 85738845 findings below do not generalize to the mapped Y175 ELK executable. Y175's lock-state callbacks select physical RPMB or emulation in `teedata`. The executable still retains an `OEMLock` error string. Its missing-record provisioning branch tests lifecycle-query status, not the returned lifecycle boolean. Its non-User unlock handler continues after an eligibility refusal. No persistent unlock or change to IBB/GHS policy was demonstrated. Trace: [`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#y175-elk-lock-state-and-eligibility--callback-trace-2026-11-17).

**[C] 2026-10-08, avbtool/binary on SOC_ABL 85738845 and SOC_VBMETA 86331644:**
- **F1 — ABL lock-state backend (confirmed from binary).** SOC_ABL is kernelflinger ("ELK"; 32-bit x86 ELF at container offset `0x301288`, dedicated `.oemkeys` AVB keystore). It reads lock state from the UEFI NV variable **`OEMLock`** (GUID `1ac80a82-4f0c-456b-9a99-debeb431fcc1`) via `read_device_state_efi()`. `USE_TPM` was NOT compiled (zero TPM2 NV-index constants/calls in the 1 MB module). So the lock bit is NOT fTPM/TPM2-backed and NOT RPMB (`ABL.rpmb=` is only an androidboot cmdline token). An ordinary successful `OEMLock` read uses bit 0 (`0x01`). This is not the complete state predicate. Gated missing-state/provisioning fallbacks exist (`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` §2.3.2). A manufacturing/SKU life-cycle fuse gates a secondary provisioning-UNLOCKED path (`OEMLock` NOT_FOUND + non-virtual boot + life-cycle != ENDUSER). A production ENDUSER unit stays LOCKED. The static trace does not establish the live EFI contents. **Unknown from files:** whether the varstore physically holding `OEMLock` is SPI-NOR-backed (offline-settable) or RPMB-backed.
- **F2 — Boot Guard (verified-capable; enforcement FPF-dependent, unknown from files).** The IPK (85738845) is a full Apollo Lake IFWI. It contains a production-signed OEM Key Manifest (`oem.key`, `$MN2`, vendor `0x8086`, RSA-2048). It also contains a production-signed IBB manifest (`IBBP.man`, `$MN2`). It also contains a Boot Policy (`BPM.met`). It has three SHA-256 digests that exactly match the real boot-block bytes (IBBL, IBB, ELK/OBB). This is a verified-boot construction. Reject-vs-measure depends on the Intel TXE FPF/OTP fuse state, outside this package (`fitc.cfg` shows build-time intent only). Boot Guard digests cover CODE (IBBL/IBB/OBB) only, NOT the UEFI NVRAM varstore. Thus flipping `OEMLock` would not break any Boot Guard hash.
  - Apollo Lake TXE is not decoded as desktop ME. The live MSR `0x13A` read returned `Input/output error` (not a zero value).
  - In the standard SACM layout, the measured/verified flags are bits 5/6. Bits 2:1 describe TPM type. Bit 3 is TPM success. The failed read gave none of these bits.
  - Platform FWSTS6 bit 30 is set. Hardware-source `/fpf/intel/SocCfgLock` returned 1 (platform fuse configuration committed/locked). FWSTS3 reports IBB verification done/pass.
  - The exact rejection profile and individual key/policy fuse contents are not established. Dumping SPI does not recover physical FPF fuses. Evidence: [live status](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#live-apollo-lake-fusestatus-check--2026-11-17).
- **Probe update:** kernel.org 4.19.283 and 7.3.5 images have executed through ELK RAM boot. Stable02 uses `CONFIG_MODVERSIONS=n`, `CONFIG_MODULE_SIG=n`, `CONFIG_DEVMEM=y`, and `iomem=relaxed`. The `/dev/mem` presence is verified. These runtime choices neither rewrite fuses nor establish disabled IBB/GHS authentication or unsigned normal-storage boot. Evidence: [stable02](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#linux-735-stable02--verified-2026-11-17). Selection-order trace: [elk_recovery.md](elk_recovery.md).
- Upstream Kernelflinger's `secure=no` variable is fixed, not a hardware secure-boot measurement. ELK reports unlocked=yes across an AAOS round trip. AAOS reports locked/green. This establishes neither disabled GHS verification nor a globally unlocked SoC ([elk_recovery.md](elk_recovery.md)).
- The MEC/ADB certificate and BCM ProtoKey material ([security.md](security.md)) are not the `OEMLock` boot-lock state.

---

## Lifecycle Management

GHS `Lifecycle_InitialTask` manages Android guest health and shutdown.

### Health monitoring

| Condition | GHS log message |
|-----------|-----------------|
| SoH heartbeat lost | `"Lost Android SoH - rebooting"` |
| Boot failure tracking | `"Android failed to boot (count=%lu)"` |
| Panic recovery failure | `"Guest failed to reboot after panic"` |
| Slot mismatch | `"Android and INTEGRITY slot mismatch. INTEGRITY: %s Android: %s"` |

**Y181B threshold ([V] 2026-11-12):** the failed-Android-boot handler increments its count and compares it with **3** at task address `0x200E2D` (`.lifecycle.text+0xE2D`). A count >=3 takes the see-dealer branch. This threshold is separate from VIP's three-failure timer suppression and from recovery's boot-cycle file. [Code and SPS provenance](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#221-y181b-failed-boot-threshold-verified-2026-11-12).

### Shutdown sequence

```
SendShutdownRequest
  → WaitForAck          (Android acknowledges)
  → PreparationDone     (Android finishes cleanup)
  → WaitForGuestOff     (Android VM halted)
  → DoACPIShutdown      (hardware power-off)
```

### Reboot triggers

Property-based:

| Property value | Reboot reason |
|----------------|---------------|
| `boot.reason=warm` | Warm reboot (software-initiated) |
| `boot.reason=watchdog` | Watchdog timeout |

Critical service failures that trigger automatic reboot: `boringssl-self-check-failed`, `bpfloader-failed`, `vold-failed`, `apexd-failed`.

GHS-initiated:

- SoH heartbeat failure
- A/B slot mismatch between GHS and Android
- VIP MCU reset request

### USB Trigger Files

[GM PIT6209](https://static.nhtsa.gov/odi/tsbs/2024/MC-11007670-0001.pdf) prescribes the encoded reboot filename below, without `.txt`. Y181B recovery Base64-encodes the source label before matching. Plain-name equivalence is not established. Other listed update controls are not additional bulletin-backed Base64 procedures. [Handler and evidence](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#45-known-usb-trigger-files).

When recovery reaches its USB scanner, the encoded markers below select recovery actions. They do not independently enter recovery. The normal-AAOS flags have separate consumers.

| Filename | Action |
|----------|--------|
| `Z21fcmVib290X25vcm1hbA==` | Dealer recovery normal reboot; label `gm_reboot_normal` |
| `Z21fY2FwdHVyZV9sb2c=` | Recovery log capture under USB-root `update_cache/`; existing output files may be cleared |
| `gm_usb_ignore_battery` | Normal-AAOS updater flag; discovery/copy confirmed, full battery-bypass path not traced (Y175 bench result: [ota_update_stack.md](ota_update_stack.md)) |
| `gm_usb_auto_install` | Normal-AAOS updater flag; discovery/copy confirmed, full automatic-install path not traced (Y175 bench result: [ota_update_stack.md](ota_update_stack.md)) |

[elk_recovery.md](elk_recovery.md) holds the `--show_return_to_dealer` read/inferred interpretation. It also holds the homescreen-removal bench test. In that test, the removal of `com.gm.homescreen` for users 0 and 10 leads to automatic dealer/recovery entry after three failed attempts (counters 54/55). Provenance: [`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#45-known-usb-trigger-files).

### Error-screen rendering

**GHS**, not Android, renders the "return to dealer" / recovery screens. GHS has direct display access. GHS also draws the backup-camera overlay independently of the guest (the camera works during an Android reboot). `gm_update_engine` stages OTA packages and writes the BCB (`boot-recovery` / `--show_return_to_dealer`) to `misc`. GHS renders the screen. See `hardware/teardown.md` §GHS as Recovery Architecture.

---

## GHS-Android Connection Map

Channels between GHS tasks and the Android guest (static RE of GHS strings).

| Group | Connection | Purpose |
|-------|------------|---------|
| VMM | `ConnToAndroidVMM` | Primary VMM control channel |
| VMM | `ConnToVMM_Camera` | Camera pipeline coordination |
| VMM | `ConnToVMM_Display` | Display/framebuffer management |
| VMM | `ConnToVMM_Chime` | Chime audio routing |
| VMM | `ConnToVMM_Cal` | Calibration data access |
| VMM | `ConnToVMM_OTA` | OTA update coordination |
| VMM | `ConnToVMM_TextLog` | Log forwarding to GHS |
| Camera | `ConnToCamera` (×4) | 4 exact `ConnToCamera` strings in `85098662`, plus 8 `ConnToCamera_*` variants (IPU4 pipeline) |
| Audio | `ConnToChimes` | Chime audio task |
| Audio | `ConnToDirana` | Dirana tuner/DSP |
| VIP | `ConnToVIP` | Primary VIP communication |
| VIP | `ConnToVip_Lifecycle_API` | Lifecycle/shutdown coordination |
| TEE | `ConnToTEE_Keymaster` | Hardware keymaster operations |
| TEE | `ConnToTEE_Storage` | Secure storage (RPMB) |
| TEE | `ConnToTEE_Router` | TEE message routing |
| TEE | `tipc_conns` | Trusty IPC connections for TEE |

VIP-side IPC channel numbering/protocol versions: [vip_ipc_ghs.md](vip_ipc_ghs.md).

---

## Update Engine

- **Primary:** `gm_update_engine` + Red Bend UA (`/vendor/bin/rb_ua`)
- **Image format:** Raw partition images (all RAW, not delta)
- **Extension functions:** `gmext` functions for GM-specific update logic
- A/B slot switching is coordinated between GHS and the Android boot control HAL

### Manifest Command Sequence

Updates are executed in 5 phases via `gmext` extension functions:

```
Phase 1 - Direct eMMC writes:
  gmext.write_emmc_image("23", boot)     # partition 23 = boot image
  extract vbmeta, acpio, bootloader      # from update package

Phase 2 - ECU updates via VIP MCU:
  gmext.update_ecu("71", VIP_BOOT)
  gmext.update_ecu("1",  VIP_APP)
  gmext.update_ecu("21", HOSTOS)
  gmext.update_ecu("72", ABL)

Phase 3 - Slot switch:
  gmext.switch_slot()                    # A<->B toggle in misc metadata

Phase 4 - Dynamic partition extraction:
  gmext.extract_logical_partition(system  ~3.0GB)
  gmext.extract_logical_partition(vendor  ~445MB)
  gmext.extract_logical_partition(product ~2.5GB)

Phase 5 - Peripheral firmware:
  TUNER, ETH_SWITCH, GPS, SXM
```

Red Bend UA (`/vendor/bin/rb_ua`) handles OTA delivery from GM Cloud. Broader update stack, flag files and programming roles: [ota_update_stack.md](ota_update_stack.md), [ota_programming_roles.md](ota_programming_roles.md).

---

<a name="gsidsu-status"></a>

## GSI/DSU Boot Gate

App removal disables GSI (Generic System Image) and DSU (Dynamic System Updates). A SELinux rule is not the cause (`dontaudit gm_update_engine gsi_metadata_file` does not block GSI installs).

**Consistent across Y175, Y177, Y181.** All three USB full packages ship the stock `gsid`/`gsi_tool` daemon. They keep the `com.android.dynsystem` entry in `privapp-permissions-platform.xml`. None include the `com.android.dynsystem` APK in any app dir. The removal predates the oldest sampled build (Y175). Y177 also lacks the app (it runs enforcing), so a Y177 downgrade does not restore DSU.

- **DSU daemon retained.** `gsid.rc` is in init. `gsid`/`gsi_tool` are on the image. The `dynamic_system` service is registered. `gsid` has its full stock SELinux policy (~50 allow rules in `plat_sepolicy.cil`). It can:
  - create/write `gsi_metadata_file`, `gsi_data_file`, `ota_image_data_file`
  - drive `dm_device`/loop devices
  - touch `userdata_block_device`
  - hold `sys_admin`
  - set `gsid_prop`
  - add/find `gsi_service`
- **Front-end app removed.** `com.android.dynsystem` is absent from the live package set (89 packages on a Y181 Apr-2026 dump). `am start-activity -n com.android.dynsystem/…VerificationActivity -a android.os.image.action.START_INSTALL` fails with *activity-does-not-exist*, not a policy denial.
- **`dontaudit` scope.** `dontaudit` only suppresses the audit log of a denial that already exists from the absence of an allow rule. It targets `gm_update_engine` (GM's OTA A/B engine), not the DSU path, and has no effect on `gsid`. The rule exists in `vendor_sepolicy.cil`; it is not a GSI blocker.
- **Direct `gsi_tool` path is closed by other walls.** `ro.build.type=user` and `ro.debuggable=0` apply (shell is uid 2000). `gsid` requires `MANAGE_DYNAMIC_SYSTEM` (signature-or-privileged). The shell lacks this permission.
- **Locked verified boot gates GSI boot:** `ro.boot.flash.locked=1`, `ro.boot.vbmeta.device_state=locked`, `ro.boot.verifiedbootstate=green`, `sys.oem_unlock_allowed=0`. fstab trusts only Google GSI keys (`avb_keys=/avb/q-gsi.avbpubkey:/avb/r-gsi.avbpubkey:/avb/s-gsi.avbpubkey`). Only a Google-signed GSI could pass AVB, and no one can disable verification on a locked unit.
- No dedicated recovery partition (recovery embedded in the boot image); all updates are A/B only.
- CSM-ownership / AOSP-replacement chain: the unit is locked (green, `ro.boot.flash.locked=1`, `sys.oem_unlock_allowed=0`, dm-verity RO). This is a gate description, not a solved path. ELK eligibility/provisioning checks and transition limits: [`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#232-elk-unlock-eligibility-is-a-separate-gate-verified-2026-11-12). No unlock procedure is demonstrated. Boot Guard/signature trust/varstore questions: see [Boot-lock state and Boot Guard](#boot-lock-state-and-boot-guard-soc_abl--kernelflinger-analysis) and [security.md](security.md).

**Confirmed at firmware-image level ([C] Sep 2026).** Unpacked Y181 USB full package (SOC_SYSTEM 86331654, SOC_VENDOR 86331650, SOC_PRODUCT 86331636):
- `com.android.dynsystem` is absent from every app dir across all three images (`system/app`, `system/priv-app`, `system/system_ext/priv-app`, `product/app`, `product/priv-app`). No GM-renamed variant exists.
- Stock DSU daemon set present and unmodified: `system/bin/gsid`, `gsi_tool`, `snapshotctl`, `lpdump`/`lpdumpd`, `libgsi.so`, byte-stock `gsid.rc` (creates `/metadata/gsi/dsu`, `/data/gsi/dsu`, etc.). The block is the missing app.
- The Developer Options DSU Loader (`CarDeveloperOptions.apk`, `DSUTermsOfServiceActivity.installDSU()`) calls `setClassName("com.android.dynsystem","…VerificationActivity")` + `startActivity`, so the button throws ActivityNotFound. Not a GM reimplementation.
- The only other "replace /system" path is `gm_update_engine` (GM fork of A/B update_engine, `/vendor/bin/hw/`). It has zero GSI/dynamic-system/dev-signed/unsigned strings. It has mandatory RSA+SHA+FCID verify (`SignatureVerifier.cpp`, OpenSSL `EVP_DigestVerify`). It accepts only GM-signed packages. `GMSWUpdater.apk` is a UI shell with no DSU/GSI code.
- Cross-checked against the 2024 Silverado ICE OS dump (live `packages.txt`, `all_properties.txt`, `plat_sepolicy.cil`/`vendor_sepolicy.cil`, plus unpacked Y181 images decompiled with 7z + jadx).

---

## Pointers to other owners

| Topic (source range) | Owner |
|----------------------|-------|
| Update engine, Red Bend UA, 5-phase manifest sequence | This doc ([Update Engine](#update-engine)); wider stack in [ota_update_stack.md](ota_update_stack.md), [ota_programming_roles.md](ota_programming_roles.md) |
| USB trigger files (Base64 recovery markers, `gm_usb_*`) | This doc ([USB Trigger Files](#usb-trigger-files)); `--show_return_to_dealer` and bench test in [elk_recovery.md](elk_recovery.md) |
| 26-partition map (vda1-26), critical partitions, dynamic partitions/`super`, SSDT static-A/B question | [partitions_storage.md](partitions_storage.md) |
| ELK/Probe/recovery fastbootd, boot-candidate order, bench recovery tests | [elk_recovery.md](elk_recovery.md) |
| Qualcomm Cadillac boot/VIN gate (VIN is the only boot gate, CAN IDs `0x712`/`0x75F`/`0x49B`, "Theft Locked" overlay, locked bootloader/efuses) — compare Intel unit's `Theftlocked Active` / `evTheftlockedCleared` VIP states | [qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md), [vehicle_network.md](vehicle_network.md) |
| SELinux posture, kernel mitigations, FBE, Trusty | [security.md](security.md) |

---

## Open conflicts

1. **SOC_ABL signed vs unsigned.** The "Module signing status (package level)" table lists SOC_ABL as package-tier not-TSS-signed. The trust table calls it a "~6MB signed image" in Intel IPK format. The 85738845 IPK contains production-signed `oem.key` and `IBBP.man` manifests (this doc, "Boot-lock state and Boot Guard (SOC_ABL / kernelflinger analysis)" → F2; [`BOOT_TRUST_ANCHOR_AND_KEYS.md`](../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) §3). The two refer to different layers (package-level TSS vs image-level Intel IFWI signing).
2. **Super size / static-A/B** — an `8.6GB` figure vs Y175 measured 18000 MiB. Single conclusion owned by [partitions_storage.md](partitions_storage.md); Y181B hardware resolution via the SSDT is unconfirmed.
3. **Owner of `ttyS1` / VIP HDLC.** Here the GHS-side `VIP_InitialTask` terminates HDLC. The guest uses a userspace `IPCServer` protocol via `ipc4.cfg`. [`emulator.md`](emulator.md) describes the guest's `/dev/ttyS1` (`ipc_serial_device`) as the HDLC link used by `IPCServer`. This is unreconciled. Owner: [vip_ipc_ghs.md](vip_ipc_ghs.md).
4. **SELinux mode on cmdline vs runtime.** Retained Y181B cmdlines carry both `permissive` and later `enforcing` tokens. "Later pair wins" is inferred [U]. `emulator.md` real-kernel build boots permissive by its own cmdline (`emulator.md` L48-87), while the goldfish hybrid enforces. This is not a hardware contradiction. See [security.md](security.md) / [emulator.md](emulator.md).
5. **BCB `boot-see-dealer` (modes table) vs observed `boot-recovery` + `--show_return_to_dealer`** in retained recovery records of a see-dealer entry (see [elk_recovery.md](elk_recovery.md) §5, recovery counters 54/55). This doc keeps both. The table is from static RE. The latter is from bench observation.
6. **`ABL.secureboot=1` hit count**: ~188 (archive) vs 376 (duplicate-export double count).

## Unverified

- Y181 → Y177 downgrade FAILS (GHS misc counter rejects at boot, A/B fallback reverts to the previous slot). Y181 → Y181 reinstall SUCCEEDS. Needs: the 2026-08-17 bench recovery/update-engine log of the failed downgrade and the A/B fallback (not on disk). The GHS rollback counter in `misc` and `rollback_index=0` in both vbmeta images are evidenced. A retained log does not back the downgrade/reinstall boot outcomes.
- Layer-3 GHS 1-byte sig-corrupt boot test rejected to fastboot (stock→AAOS). Needs: preserved runA/runB USB-enum captures or a cold-boot UART of a flipped-byte GHS flash (absent across all roots). GHS appended-signature cryptographic validity is separately evidenced (`BOOT_TRUST_ANCHOR_AND_KEYS.md` §8).
- SELinux cmdline precedence ("later `enforcing=1`/`androidboot.selinux=enforcing` pair wins" over the earlier `permissive`/`enforcing=0` tokens) is inferred [U]. Needs: the init/ABL cmdline-parse order or a runtime trace tying the enforced mode to token precedence. Runtime Enforcing is independently evidenced (avc `permissive=0`).
