# Gordon Peak & Project Celadon

**Platform:** Intel Atom x7-A3960 (Apollo Lake), Android 12 AAOS, GHS INTEGRITY IoT 2020.18.19, Linux 4.19 (bench-observed 4.19.283).
**Classification:** Supporting Research / Open Source Intelligence ([X] external).

**Scope:** Celadon/Gordon-Peak OSINT — the public Apollo-Lake analog of this platform (build commands, kernelflinger/libheci/avb/crashmode/BCB source locations, found-vs-CNDA-gated source tables, dead ends). Does not own: ELK identity/trigger payload (→ [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md), canonical, live-tested; catalog at [HARDWARE_HYPERVISOR_ATTACK_VECTORS.md](../security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md)); SELinux-enforcing finding (→ `../../platform/security.md`); GM boot-chain architecture (→ [GM_INFO37_BOOT_CHAIN_ANALYSIS.md](GM_INFO37_BOOT_CHAIN_ANALYSIS.md), [BOOT_CHAIN_ANALYSIS.txt](BOOT_CHAIN_ANALYSIS.txt)). No NDA-gated materials accessed or reproduced.

---

## Overview

Gordon Peak MRB is Intel's Apollo Lake reference design, from the APL-I silicon family (E3900/A3900 series). The Atom x7-A3960 in the GM unit is the same silicon generation. GM does not publish its device tree. Project Celadon branch `celadon/s/mr0/apollo` is the Gordon Peak lineage built for Android 12 (S/Snow Cone, MR0).

Project Celadon is Intel's open-source Android-on-x86 reference stack. It is in the `projectceladon` GitHub org, and its build manifests pin component SHAs. CiV (Celadon-in-VM) runs the Android guest inside the ACRN hypervisor. This is structurally analogous to the GHS INTEGRITY + Linux + AAOS guest architecture, but the hypervisor differs.

Constraints:
- Prebuilt images: `celadon-binary` repository and its releases API return HTTP 404 (observed 2026-11-17). No downloadable image validated for this GM board exists. Current upstream instructions target newer NUC systems. You must build all usable artifacts from source.
- Gordon Peak BSP (Android BSP Getting Started guide doc #567191; ABL Configuration guide doc #572371; FSP MR5 doc #566285) is gated behind Intel CNDA + RDC access. No public route exists.
- GM's 4.19 kernel tree: an Intel-derived 4.19.283 reference tree ([intel/linux-intel-lts](https://github.com/intel/linux-intel-lts)) exists locally. It is a platform-enablement reference. It is not the exact GM BSP, because the GM TI949 serializer module and GHS integration are distinct vendor dependencies. Celadon's own lineage skips 4.9→5.15 and has no 4.19 branch.

---

## Clone Commands

```bash
# Android 12 + Apollo Lake reference (not an exact GM BSP match)
git clone --depth=1 -b celadon/s/mr0/apollo https://github.com/projectceladon/kernelflinger.git
git clone --depth=1 -b celadon/s/mr0/apollo https://github.com/projectceladon/vendor-intel-utils.git
git clone --depth=1 -b celadon/p/mr0/master https://github.com/projectceladon/device-androidia.git
git clone --depth=1 https://github.com/projectceladon/device-intel-sepolicy.git
git clone --depth=1 https://github.com/projectceladon/manifest.git celadon-manifest

# Reference board and firmware
git clone --depth=1 https://github.com/slimbootloader/slimbootloader.git
# Platform/ApollolakeBoardPkg/Library/Stage2BoardInitLib/Stage2BoardInitLib.c
# Defines PLATFORM_ID_GPMRB, IOC IPC reset over UART, platform ID via GPIO 25/26/30

# Intel FSP Apollo Lake (sparse — binaries only)
git clone --depth=1 --filter=blob:none --sparse https://github.com/intel/FSP.git intel-FSP
cd intel-FSP && git sparse-checkout set ApolloLakeFspBinPkg

# A12 reproducible reference build
repo init -u https://github.com/projectceladon/manifest -b celadon/s/mr0/stable -m stable-build/CIV_01.22.03.32_A12.xml
repo sync -c
lunch caas-userdebug && make -j$(nproc)
```

`CIV_01.22.03.32_A12` is an Android 12-era reference candidate. Platform/version overlap does not establish compatibility with the GM radio. It also does not establish equivalence to the vendor BSP of the GM radio.

---

## kernelflinger (celadon/s/mr0/apollo)

kernelflinger is Intel's EFI bootloader for Android-on-x86. The `celadon/s/mr0/apollo` branch is the Gordon Peak / Apollo Lake variant for Android 12. It shows the boot chain in source.

### kf4abl.c — ABL Integration Layer

- HECI/CSE messaging: handshake between the Android boot environment and the CSE (TXE on Apollo Lake).
- IOC_USE_SLCAN / IOC_USE_CBC flags: compile-time flags gating the in-vehicle IOC (I/O Controller) CAN integration paths.
- ELK identity and trigger: `kf4abl.c` is the public-source upstream for GM's recovered symbol chain `OBBPELK` → `BootELKSendAblUserCommand` (`0x0087452a`) → `ConnToOTA_BootELK`. ELK identity (Intel Kernelflinger, a fastboot-class bootloader, not a Linux shell) and the live-tested VIP-side trigger (`SERIAL_IPC_CONTROL_CHANNEL`/"Channel-7", `RID=0xFF01`, `FUN_000641c2`@0x64208) are owned by [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md), catalog at [HARDWARE_HYPERVISOR_ATTACK_VECTORS.md](../security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md).

### libheci — HECI Protocol

`libheci` implements the Host Embedded Controller Interface between the Linux guest and TXE/CSE. It covers secure boot status reporting from CSE, anti-rollback version enforcement, and OTA authorization messaging. The `libheci` source maps onto GM's recovered symbol chain above. GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md has the live-tested answer on replay/spoof.

### avb/ Subtree

AVB2 verification logic integrated with Intel's boot chain, comparable to GM's vbmeta chain:
- `avb_slot_verify.c`: slot selection and verification flow
- `avb_vbmeta_image.c`: vbmeta structure parsing
- Hash descriptor handling: which partitions are verified, with what algorithm

### doc/crashmode.md — Crash ADB Mode

Crash mode entry path: a deliberate or fault-triggered boot state that enables ADB over USB before Android userspace runs. It supports EFI-variable retrieval, partition-table inspection, bounded partition retrieval via `adb pull part:PART_NAME[:START[:LENGTH]]`, and ACPI/RAM retrieval. This is bootloader ADB, not an EFI shell. Intel documents it for userdebug/eng crashmode, separate from normal Fastboot. It is a candidate recovery path, not a confirmed GM capability. [Upstream doc](https://github.com/projectceladon/kernelflinger/blob/celadon/s/mr0/apollo/doc/crashmode.md).

### misc/BCB Boot Flow

`kernelflinger.c` reads the Bootloader Control Block (BCB) at offset 0x800 within the `misc` partition. Cross-reference against GM misc (vda9): magic bytes "AB0" at offset 0x800, CRC32 polynomial 0xEDB88320 (IEEE 802.3 / zlib). The kernelflinger BCB implementation gives the field layout for interpreting GM's misc partition.

---

## vendor-intel-utils — SELinux + AAOS Patches

`vendor-intel-utils` on `celadon/s/mr0/apollo` contains the publicly available AAOS patch artifacts in the Celadon org.

- `aosp_diff/aaos_iasw/`: AAOS IVI software-stack patches (automotive system services, HALs, vehicle property bindings).
- `aosp_diff/base_aaos/`: base AAOS patches on top of AOSP before automotive customization.

A diff of these patches against the GM extracted filesystem identifies which Intel customizations GM adopted, discarded, or overrode.

### aosp_diff/*/system/sepolicy/

The Y177-permissive-vs-enforcing finding is owned by `../../platform/security.md`. Diff method: Intel's `system/sepolicy` patches on the apollo branch show which rules Intel added for AAOS. A diff of the Celadon SELinux baseline against the Y177 policy identifies the rules that GM added or tightened between the two GM builds.

### device-intel-sepolicy

This is the Celadon SELinux policy baseline for Intel AAOS platforms. It is older than the `vendor-intel-utils` patches. Three-way diff baseline: `device-intel-sepolicy` → `aosp_diff/base_aaos/system/sepolicy` → `aosp_diff/aaos_iasw/system/sepolicy`.

---

## device-androidia — Gordon Peak Config Lineage

`device-androidia` is Celadon's device configuration repository (board configs, build mixins, HAL bindings).

### Gordon Peak in the caas Target

Gordon Peak is folded into the `caas` target via the mixin system:
- `caas/mixins.spec`: references `hardware=gordon_peak` as a mixin source
- `device-androidia-mixins/`: Gordon Peak hardware-specific config fragments (swap, thermal policy, Bluetooth bindings)

The `caas-userdebug` build incorporates Gordon Peak hardware config. There is no separate `gordon_peak-userdebug` target in public sources.

### Board Revision Gate

- Board revision -401 or later is required for ABL virtualization support (ABL version 1729+).
- Earlier board revisions (e.g., J17532-400 and prior) cannot support ACRN / CiV.
- Whether GM's A3960 unit is a -401-or-later board derivative is unverified (see [Unverified](#unverified)).

---

## Slim Bootloader — GPMRB Reference

Slim Bootloader (SBL) is Intel's open-source modular firmware framework. The Apollo Lake board package contains Gordon Peak MRB support.

### Stage2BoardInitLib.c

Path: `Platform/ApollolakeBoardPkg/Library/Stage2BoardInitLib/Stage2BoardInitLib.c`
- `PLATFORM_ID_GPMRB`: the platform identifier gating Gordon Peak-specific Stage 2 init paths.
- IOC IPC reset over UART: the IOC is reset via IPC over a UART channel during Stage 2 init (same IOC the `IOC_USE_SLCAN`/`IOC_USE_CBC` flags reference).
- Platform ID detection via GPIO 25/26/30: board variant identification during early boot.

### Building SBL

```bash
python BuildLoader.py build apl
```
The command produces an Apollo Lake SBL image. The IFWI structure of this image is a public reference for the GM IFWI layout.

---

## Gordon Peak MRB — Found vs NDA-Gated

### Found — Publicly Available

| Artifact | Location / Notes |
|---|---|
| Hardware identity | APL-I, E3900/A3900 family. Product codes: GPMRBDEVKITPD, MM# 952380 |
| Board revision gate | -401 or later required for ABL virtualization (ABL 1729+); e.g., J17532-401 |
| Celadon build config | `device-androidia/caas/mixins.spec`, `hardware=gordon_peak` mixin |
| Boot/firmware stack | Slim Bootloader + Leaf Hill IFWI; Intel Platform Flash Tool (PFT) |
| ABL + kernelflinger source | Full source on `celadon/s/mr0/apollo` branch |
| SELinux policy | `device-intel-sepolicy` + `vendor-intel-utils` aosp_diff patches |
| FSP binaries | `intel/FSP` → `ApolloLakeFspBinPkg` (binaries, no source) |

### NDA-Gated — Not Obtainable Without Intel CNDA

| Artifact | Gating Mechanism |
|---|---|
| Android BSP Getting Started guide (doc #567191) | Intel CNDA + RDC access required |
| ABL Configuration Guide (doc #572371) | Intel CNDA + RDC access required |
| FSP MR5 source (doc #566285) | Intel CNDA + RDC access required |
| ACRN flashfile | `mcg-depot.intel.com` — internal Intel host, no external DNS resolution |
| `android.googlesource.com/device/intel/gordon_peak` | HTTP 404 — not published publicly |
| E3900 binary objects R71 | HTTP 403 — access restricted |
| Exact GM automotive Linux 4.19 kernel tree | Exact vendor source not established. A public Intel Linux LTS 4.19 reference tree exists (see Overview); GM-specific drivers (TI949 serializer, GHS integration) are distinct from absence of any public 4.19 source. |

---

## Celadon CiV/AAOS — Source References

### Available

- All manifest XMLs in `celadon-manifest`, including pinned-SHA stable-build manifests; every component version recoverable via `repo sync`.
- AAOS patches: `vendor-intel-utils` `aosp_diff/` directories on the `apollo` branch.
- A12 stable manifest `CIV_01.22.03.32_A12.xml` (reference candidate, not a validated GM-compatible image).
- Full source repos: kernelflinger, device-androidia, device-intel-sepolicy, supporting repos.

### Not Available

- Prebuilt images: official [CiV instructions](https://projectceladon.github.io/celadon-documentation/getting-started/on-vm.html) link `projectceladon/celadon-binary`, which returned HTTP 404 on 2026-11-17. Current instructions target newer NUC systems.
- Linux 4.19 kernel as an exact match: a public Intel-derived 4.19.283 reference tree exists but is not the exact GM BSP (TI949 serializer, GHS integration remain distinct).
- Dedicated AAOS lunch target: no `gordon_peak_aaos-userdebug`; AAOS support is patch overlays on the caas base target.

### Kernel 4.19 Config — Pull from Live Device

The GM unit's running kernel has `CONFIG_IKCONFIG_PROC=y` (user-observed):
```bash
adb shell "gzip -dc /proc/config.gz" > gm_kernel_config
```
The config is authoritative only for the specific running kernel that you pull. The Y175 bench returned 4.19.283. Use the config to identify boot-chain kernel modules, confirm the LSM stack order and SELinux enforcement mode at kernel level, and identify the enabled debug and trace facilities.

### Bench Applicability

The historical [cel_apl configuration](https://github.com/projectceladon/device-androidia/blob/celadon/p/mr0/master/cel_apl/mixins.spec) selects Gen9 graphics, a USB gadget, and an Apollo Lake boot architecture. It does not supply the GM display-serializer initialization. [Intel support](https://community.intel.com/t/gordon-peak-mbr-bsp-packages/122422) directs Gordon Peak BSP users to RDC documents 567191 and 567017. Access needs a Premier account. Live boot tests and hardware observations: [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md).

---

## Intel APL Supporting Materials

### Official Intel Documentation

- UEFI Firmware Enabling Guide for Intel Atom Processor E3900 Series — doc #671281. `https://cdrdv2-public.intel.com/671281/uefi-firmware-enabling-guide-for-the-intel-atom-processor-e3900-series.pdf` (UEFI firmware architecture, IFWI structure, platform init).
- E3900 / A3960 Datasheet Addendum — doc #336256. `https://cdrdv2-public.intel.com/336256/` (A3960 GPIO multiplexing, UART config, power-management states).

### Third-Party / Community

- TXE/IFWI Bring-Up Guide (third-party, v1.1): `https://usermanual.wiki/Document/APLIntelRTXEFWBringupGuideV11.128793216/html` (TXE firmware bring-up; TXE/CSE side of the HECI handshake).

### Open Source Firmware

- EDK2 APL Platform: `https://github.com/tianocore/edk2-platforms/tree/devel-IntelAtomProcessorE3900` (ACPI tables, PEI/DXE module structure, platform init).
- coreboot Apollo Lake SoC: `https://github.com/coreboot/coreboot/tree/master/src/soc/intel/apollolake` (GPIO pad config, PCH register layouts).

### Patent

- US Patent 12,423,197 — GHS INTEGRITY SMMU / GVM guest isolation model. `https://patents.google.com/patent/US12423197` (SMMU-based memory isolation in GHS INTEGRITY's guest VM architecture).

---

## Research Axis Mapping

| Research Vector | Best Available Source |
|---|---|
| misc partition / BCB layout | `kernelflinger.c` + `hardware-intel-bootctrl` HAL + offset 0x800; GM misc (vda9) magic "AB0" at 0x800, CRC32 poly 0xEDB88320 |
| HECI/ABL/ELK trigger chain | `kf4abl.c` + `libheci` (celadon/s/mr0/apollo) + Slim Bootloader `Stage2BoardInitLib.c`; live-tested identity/trigger owned by GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md |
| SELinux baseline vs Y177 policy | `device-intel-sepolicy` + `aosp_diff/*/system/sepolicy`, three-way diff against extracted Y177 policy; enforcing/permissive finding owned by `../../platform/security.md` |
| AVB implementation | `kernelflinger` `libkernelflinger/` + `avb/` subtree on celadon/s/mr0/apollo |
| Kernel 4.19 config | Pull from live device: `adb shell "gzip -dc /proc/config.gz"`; public Intel LTS 4.19.283 reference tree also exists (not the exact GM BSP) |
| VT-x guest isolation model | US Patent 12,423,197 (GHS INTEGRITY SMMU/GVM) |
| IFWI structure | Intel UEFI guide #671281 + `intel/FSP` → `ApolloLakeFspBinPkg` binaries |
| IOC/CAN integration | `kf4abl.c` IOC_USE_SLCAN/IOC_USE_CBC flags + `Stage2BoardInitLib.c` IOC IPC reset over UART |
| Board variant identification | GPIO 25/26/30 detection in `Stage2BoardInitLib.c` |
| Thermal / swap / BT config | `device-androidia-mixins` gordon_peak hardware mixin fragments |

---

## Dead Ends (observed inaccessible)

| Dead End | Status | Notes |
|---|---|---|
| `celadon-binary` prebuilts | HTTP 404 (2026-11-17) | Build from source |
| Gordon Peak Android BSP | CNDA-gated | Docs #567191, #572371, #566285 require Intel NDA; no public route |
| `mcg-depot.intel.com` ACRN flashfile | Internal host only | No external DNS |
| `android.googlesource.com/device/intel/gordon_peak` | HTTP 404 | Not published publicly |
| `firmware.intel.com` / `01.org` | Decommissioned | Use GitHub (`intel/` org) and `cdrdv2-public.intel.com` |
| E3900 binary objects R71 | HTTP 403 | Access restricted |
| Linux 4.19 as a Celadon lunch target | Not in Celadon | Celadon lineage skips 4.9→5.15; public Intel LTS 4.19.283 tree exists outside Celadon |
| GHS CVEs (github.com/AlixAbbasi/GHS-Bugs) | Not applicable | Target GHS INTEGRITY RTOS shell v5.0.4; none hypervisor-level or applicable to INTEGRITY IoT 2020.18.19 |
| Dedicated AAOS Celadon lunch target | Does not exist | AAOS is patch overlays on the caas target |

---

## Notes on Build Environment

The A12 reference build from `CIV_01.22.03.32_A12.xml` has these properties:
- AOSP build environment: Ubuntu 20.04 LTS, 16+ GB RAM, 300+ GB disk.
- The command `lunch caas-userdebug` pulls the gordon_peak mixins.
- Reference artifact for comparing EFI binary structure: `kernelflinger.efi`.
- Artifacts of interest: `kernelflinger.efi`, `vbmeta.img`, `boot.img`, `super.img` layout, `tos.img` (Trusty OS, if present).
- SELinux policy output: `out/target/product/caas/root/file_contexts`, `out/target/product/caas/vendor/etc/selinux/`.

---

## Unverified

- GM's A3960 unit is a -401-or-later board revision (ABL virtualization-capable) — needs: a board-revision read from the GM unit or its service documentation; currently an assumption from the AAOS/GHS architecture present.
