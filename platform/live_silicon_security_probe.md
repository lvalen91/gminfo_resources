# Live-Silicon Security & Hardware Probe (Y175)

**Device:** GM Info 3.7 / Y175 Silverado ICE radio (serial `CJUD4R243a5edf`) | **Platform:** Intel Apollo Lake-P (`broxton_p`), Atom A3960 | **Method:** custom Linux RAM-booted via Intel ELK fastboot, probed over SSH | **Probe date:** 2026-11-30

Scope: readings taken from the running radio on a single bench session — platform identity, secure-boot/fuse state, security MSRs, a `chipsec_main` Apollo Lake assessment, and a hardware/bus/device inventory.

Not here: the CAN→ELK entry procedure (standalone, `/tmp/elk_boot.txt`); eMMC partition *contents* and IFWI *contents*. Only device IDs, GPT layout, and lock *state* appear here — no flash bytes.

**Verification status:** the session capture files this doc cites (`y175_chipsec_assessment.txt`, `y175_hwdump.txt`) and the MEI `fpf-read` output are not retained in the evidence roots (`evidence/`, `GM_research`, `Y181B_cleanroom`, `SilveradoEV_470_cleanroom`, `Downloads/{VIP,in-vehicle,CAN-UDS,Intel-Apollo-Lake}`; searched by name 2026-12-06). For this reason, nobody can re-check the secure-boot/fuse/MSR/chipsec readings in §§2–4 from a retained capture. The same limit applies to the `hwdump` inventory in §6. The [## Unverified](#unverified) section carries the enforcement conclusions. The GPT in the eMMC dump corroborates the eMMC GPT layout (§6).

Evidence tags: **[V]** read live on this hardware (this session; capture not retained — see Verification status); **[C]** confirmed from a dated prior live/binary read; **[U]** inferred; **[X]** external/datasheet.

Related: [boot_chain.md](boot_chain.md), [elk_recovery.md](elk_recovery.md), [security.md](security.md), [firmware_versions.md](firmware_versions.md), [partitions_storage.md](partitions_storage.md), [vip_ipc_ghs.md](vip_ipc_ghs.md).

---

## 0. Access method

The probe environment is a custom Linux `boot.img`, RAM-booted through the module's own **Intel ELK fastboot** (`kernelflinger-07.02-userdebug`, `max-download-size 0x08000000`). The probe touches no persistent storage. The image auto-starts dropbear and brings up the automotive-T1 link on **VLAN 5** (`eth0.5 = 10.0.0.10/24`). The host reaches it with a matching VLAN-5 interface (`ssh root@10.0.0.10`). Tools baked into the image: `fpf-read` (CSE fuse reader over `/dev/mei0`), `msrtool`, `lspci`, `hwdump`, `chipsec` 1.10.4 + `chipsec.ko` built against the 4.19 kernel (see [§7](#7-probe-toolkit)).

ELK RAM-boots an arbitrary unsigned kernel+ramdisk, as this session demonstrated. The same path can therefore boot an open AOSP kernel/initramfs. Verified boot gates persistent flashing ([§8](#8-implications-for-os-replacement)).

---

## 1. Platform identity [V]

| Field | Value | Source |
|---|---|---|
| CPU | Intel Atom **A3960** @ 1.90 GHz, stepping 10, **CPUID 0x506CA** | `/proc/cpuinfo`, chipsec |
| SoC | Apollo Lake-P (`broxton_p`), host-bridge **DID 0x5AF0** | cmdline, lspci |
| Microcode | **rev 0x28** | `/proc/cpuinfo`, MSR 0x8B |
| CSE / ME firmware | **3.1.95.3140**, `dev_state=ENABLED`, HBM 2.2 | `/sys/class/mei/mei0/fw_ver` |
| Bootloader | `2121-1_kernelflinger-07_02-userdebug` (SBL/ABL, BPDT IFWI) | cmdline |
| Verified-boot state | **`green`** | cmdline `androidboot.verifiedbootstate` |
| Active slot | `_a` | cmdline |
| Boot device | eMMC at PCI `0000:00:1c.0` | cmdline |

ABL/bootloader parameters (from the kernel cmdline the on-device bootloader produced):
`ABL.name=broxton_p` · `ABL.csever=3.1.95.3140` · `ABL.oemkm=398@c1444` (OEM Key Manifest ref) · `ABL.bpdt1/2=0x000055aa,0x0` (BPDT IFWI) · `ABL.partnumber=85098661` · `ABL.hwver=54,4,1900,23ed,0,6144` · `ABL.seed_list=d4180,d4060` · `ABL.dls=AB`.

Bootloader `2121-1`, DID `0x5AF0`, `verifiedbootstate=green` and boot device `00:1c.0` match the Y175 live getprop reads in [firmware_versions.md](firmware_versions.md) and [boot_chain.md](boot_chain.md).

---

## 2. Secure-boot / fuse readings [U — capture not retained]

Readings recorded this session (supporting MEI `fpf-read` / chipsec capture not retained; conclusion in [## Unverified](#unverified)):

| Reading | Value | Field |
|---|---|---|
| CSE **SocCfgLock** fuse (MCA READ_FILE over HECI) | **`=1`** (MEI resp `0a8200000100000001`) | FPF-committed bit |
| CSE **HFSTS6** | `0x40000000` | bit30 `fpf_soc_lock` |
| chipsec **`me_mfg_mode`** | **PASS** | ME manufacturing-mode flag |
| `androidboot.verifiedbootstate` | **`green`** | cmdline |
| MSR 0x3A `IA32_FEATURE_CONTROL` | `0x5` | bit0 lock + bit2 VMX; SMX/TXT off |

CSE HFSTS1–6 raw: `80000245 8B100000 30370608 00080000 00000000 40000000` (HFSTS1 working-state = Normal; HFSTS6 bit30 = FPF SoC lock).

Whether the FPF commit implies a Boot Guard *reject-vs-measure* profile (boot-block hash mismatch rejected or only measured) stays open — see [`BOOT_TRUST_ANCHOR_AND_KEYS.md`](../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) §12. The §3 `0x13A` SACM read faulted (#GP). The probe therefore did not obtain the measured/verified SACM bits.

---

## 3. Security MSRs [U — capture not retained]

Read via `/dev/cpu/0/msr` (`CONFIG_X86_MSR=y` in the probe kernel); capture not retained:

| MSR | Name | Value | Note |
|---|---|---|---|
| 0x3A | IA32_FEATURE_CONTROL | `0x5` | locked, VMX on, SMX off |
| 0x8B | IA32_BIOS_SIGN_ID | `0x28<<32` | microcode rev 0x28 |
| 0x17 | IA32_PLATFORM_ID | `0x0004000000000000` | platform ID field |
| 0xCE | MSR_PLATFORM_INFO | `0x00040821f0011300` | max non-turbo ratio 0x13 → 1.9 GHz |
| 0xE2 | PKG_CST_CONFIG_CONTROL | `0x1e008477` | bit15 set → C-state config locked |
| 0x1A0 | IA32_MISC_ENABLE | `0x810089` | normal |
| 0x10A | IA32_ARCH_CAPABILITIES | `0xc69` | RDCL_NO + MDS_NO + IF_PSCHANGE_NO (HW-mitigated vs Meltdown/MDS) |
| 0x13A | MSR_BOOTGUARD_SACM_INFO | **#GP fault** | not implemented on this Atom SoC. A separate bench read of the same MSR reported `Input/output error`/EIO; consistent with this #GP (the Linux `msr` driver surfaces a faulting `rdmsr` as EIO) |

---

## 4. chipsec Apollo Lake assessment [U — capture not retained]

`chipsec_main` (v1.10.4, native `apl.xml` config, kernel-module helper) — 27 modules, 0 errors. Report file `y175_chipsec_assessment.txt` not retained in the evidence roots.

Flash/boot-chain modules (10 PASS):

| Module | Result | Meaning |
|---|---|---|
| `spi_lock` | PASS | SPI Flash Controller locked (FLOCKDN) |
| `spi_desc` | PASS | flash descriptor write-protected from host SW |
| `spi_fdopss` | PASS | Flash Descriptor Security Override disabled |
| `spi_access` | PASS | descriptor region permissions correct (host cannot reach ME region — the "7-of-8 MB" wall) |
| `bios_wp` | PASS | BIOS region write-protected |
| `me_mfg_mode` | PASS | ME out of manufacturing mode |
| `ia32cfg` | PASS | IA32_FEATURE_CONTROL locked |
| `bios_ts`, `bios_kbrd_buffer`, `debugenabled` | PASS | top-swap lock; no pre-boot pw exposure; debug not enabled |

SMM modules (2 FAIL, 2 WARN; SMM = ring −2):

| Module | Result | Detail |
|---|---|---|
| `smrr` | **FAIL** | "SMRR reads not blocked in non-SMM mode; protection against cache attack not configured properly" |
| `bios_smi` | **FAIL** | "not all required SMI sources are enabled and locked" |
| `smm_code_chk` | WARN | `SMM_Code_Chk_En=0` — SMM can execute code outside SMRR ranges |
| `spectre_v2` | WARN | CPU supports IBRS but not enhanced IBRS; no retpoline detected |

Not applicable (11): UEFI/SGX/memconfig/memlock/remap/rtclock/secureboot.variables/smm/smm_dma/ia_untrusted (do not apply to this SBL/APL platform).

---

## 5. Chain of trust — two nested domains [V][U]

```
Intel domain (SPI/IFWI, rooted in FPF fuses — SocCfgLock=1):
    SoC ROM ─verifies→ CSE (BPDT: RBEP/FTPR/NFTP, $CPD+.man) ─verifies→ ABL ─boots→ GHS INTEGRITY

GHS domain (inside the hypervisor, rooted in a GHS-held key — independent of Intel FPFs):
    INTEGRITY ─runs AVB→ vbmeta (SHA256_RSA2048, flags=0 ENFORCED) ─verifies→ boot/super ─launches→ AAOS guest
```

Green Hills INTEGRITY owns the `vbmeta → AAOS` chain, not the Intel CSE. A total eMMC replacement discards the GHS/AVB domain. The surviving gate is whether the Intel ABL will boot a non-GHS payload (ELK RAM-boot: yes; persistent flash: gated). The §2 verification status governs the FPF/SocCfgLock state. See [vip_ipc_ghs.md](vip_ipc_ghs.md), [boot_chain.md](boot_chain.md).

---

## 6. Full hardware inventory [V]

From `hwdump` (`y175_hwdump.txt`, not retained in the evidence roots). SoC-internal Apollo Lake southbridge plus the automotive carrier devices.

### PCI (key devices)
| BDF | ID | Device |
|---|---|---|
| 00:00.0 | 8086:5af0 | Apollo Lake host bridge |
| 00:02.0 | 8086:5a84 | HD Graphics (i915) |
| 00:03.0 | 8086:5a88 | IPU4 camera (intel-ipu4) |
| 00:0e.0 | 8086:5a98 | HD Audio |
| 00:0f.0 | 8086:5a9a | **CSE/ME HECI** (mei_me) |
| 00:15.0/.1 | 8086:5aa8/5aaa | xHCI / dwc3 USB |
| 00:1c.0 | 8086:5acc | SDHC (eMMC boot device) |
| 01:00.0 | 8086:157c | **Intel I210 (igb)** — automotive-T1 NIC |
| 02:00.0 | 14e4:43ef | Broadcom Wi-Fi (brcmfmac) |
| (several) | 8086:5a9x–5adx | intel-lpss I2C/UART/SPI, SMBus (i801), PWM |

### I2C (12 buses, live-scanned)
- **i2c-10** devices: `0x0c`, `0x12`, **`0x2c`** (FPD-Link deserializer), **`0x4b`** (**Atmel maXTouch touchscreen**)
- i2c-0: `0x3a`, `0x50` (EDID EEPROM)
- i2c-11 (SMBus I801): `0x44`
- Named: `ADV7481A`/`ADV7481B` (Analog Devices HDMI/CVBS video decoders), `crlmodule` camera sensor (3-a0e1), `INT34C3` audio.

### Display / input
- **Panel:** Harman, **2400×960**, HDMI-A-1 → FPD-Link; EDID loaded from firmware blob `edid/harman0960p.bin`.
- **Touch:** Atmel maXTouch at **i2c-10 `0x4b`** (driver `atmel_mxt_ts`; not bound in the bare probe image, live-detected by I2C scan).
- **Input devices bound:** ACPI "Power Button" only (panel buttons/touch require their drivers loaded).

### Serial / network / security
- **UARTs:** ttyS0–3, Synopsys dw-apb-uart 16550A. ttyS2 `base_baud 114825` ≈ the VIP display/control link (~115200); ttyS0/1/3 `base_baud 6250000`. `slcan` driver present.
- **Network:** eth0 = igb/I210 (`8086:157C`), MAC `02:04:00:00:01:00`, VLAN-5 subinterface `eth0.5 = 10.0.0.10`. USB gadget `usb0`.
- **TPM:** `/dev/tpm0` + `/dev/tpmrm0`, ACPI TPM2 table — firmware TPM (**TPM 2.0**), live once `TCG_CRB` is built in.

### eMMC GPT layout [C] (device IDs/sizes only — no contents)
A/B-slotted, ~64 GB: `ghs_isys_a/b` (GHS INTEGRITY, 64 MB ea), `bootloader_a/b` (30 MB), `boot_a/b` (64 MB), `vbmeta_a/b` (AVB, 2 MB), `super` (18 GB dynamic: system/vendor/product), `acpi/acpio_a/b`, `cert_a/b`, `teedata` (32 MB), `calibration` (16 MB), `config`, `persistent`, `metadata`, `misc`, `ghs_log` (640 MB), `update_cache` (2 GB), `data` (40 GB). Corroborated by the GPT in `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emmc_dump/Y175_bench/EMMC`.

### IFWI structure [C] (BPDT layout — the "last 1 MB")
8 MB SPI-NOR, BPDT-based IFWI: CSE code partitions (`RBEP`/`FTPR`/`NFTP`/`PMCP`/`SMIP`/`ISHC`/`IUNP`) with `$CPD` dirs + `.man` manifests, and the OBBP/IBB boot block. The host-side memory-mapped read reaches ~7 of 8 MB. The descriptor read-locks the remaining ME region to the host (per chipsec `spi_access`/`spi_desc`, §4 — subject to §2 verification status), so reading it needs an external SPI programmer. Its contents are the encrypted CSE MFS/secure-storage plus the extracted public key manifests.

---

## 7. Probe toolkit

ELK probe image built from the `gm-elk-builder` tree (kernel `4.19.283-elk-linux-probe-r08`):

- **Kernel config added:** `CONFIG_DEVMEM=y`, `CONFIG_X86_MSR=y`, `CONFIG_DEVPORT=y`, `CONFIG_STRICT_DEVMEM` off, `CONFIG_TCG_TPM=y`, `CONFIG_TCG_CRB=y` — enables `/dev/mem`, native MSR, port I/O, and the fTPM (prerequisites for chipsec's native path).
- **Baked-in tools:** `fpf-read` (CSE fuse reader, `/dev/mei0`), `msrtool` (static), `lspci` (static, from pciutils with udev/kmod disabled), `hwdump` (inventory script, [tools/bench/elk_probe/hwdump.sh](../tools/bench/elk_probe/hwdump.sh)), Python 3.11 (static musl), chipsec 1.10.4 + `chipsec.ko` (built against this kernel; 1.10.4 is the last release carrying `apl.xml` for DID 0x5AF0).
- **On-radio commands:** `hwdump`, `chipsec-main`, `chipsec-util platform`, `lspci -vvnn`, `msrtool <hex>...`, `fpf-read`.
- **Access:** dropbear on boot, T1/VLAN-5 `10.0.0.10`; host needs a VLAN-5 interface to reach it.

Source for the two in-repo tools: [tools/bench/elk_probe/](../tools/bench/elk_probe/).

---

## 8. Implications for OS replacement

- The platform gates persistent open-AOSP flash: it reads as fused + green/locked, and as write-locked for SPI/flash (§2/§4, subject to the Verification status above). A flashed unsigned image fails verification on normal boot.
- ELK RAM-boot of a custom userspace works, as this session observed repeatedly: the userdebug kernelflinger accepts `fastboot boot` of unsigned images. The same method can RAM-boot an open AOSP kernel/ramdisk.
- Remaining constraints for a working head unit: (a) fused verified-boot for persistence; (b) Green Hills INTEGRITY, a vendor BSP, performs platform/hardware bring-up (CAN↔AAOS bridge, FPD-Link, audio, RH850 comms).
- The `smrr`/`bios_smi` FAIL readings (§4) are an SMM (ring −2) attack surface, subject to the §4 capture-retention status.

---

## Unverified

- CSE/FPF committed & locked (SocCfgLock=1, HFSTS6 `0x40000000` bit30 set, `me_mfg_mode` PASS) and SPI/flash write-locked (chipsec `spi_lock`/`spi_desc`/`spi_access`/`bios_wp` PASS), SMM gaps (`smrr`/`bios_smi` FAIL), and the §3 MSR table — needs: the retained `y175_chipsec_assessment.txt` and the MEI `fpf-read` capture (both absent from all evidence roots as of 2026-12-06), or a re-run. Values are consistent with the static IFWI dump and analysis docs but are not backed by a retained live-register capture. CSE firmware version 3.1.95.3140 is independently cross-verified (`BOOT_TRUST_ANCHOR_AND_KEYS.md`).
- §6 `hwdump` inventory — needs: the retained `y175_hwdump.txt`; the enumeration is partly corroborated by other docs (PCI IDs, eMMC GPT) but the raw bench capture is not retained.
