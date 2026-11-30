# Live-Silicon Security & Hardware Probe (Y175)

**Device:** GM Info 3.7 / Y175 Silverado ICE radio (serial `CJUD4R243a5edf`) | **Platform:** Intel Apollo Lake-P (`broxton_p`), Atom A3960 | **Method:** custom Linux RAM-booted via Intel ELK fastboot, probed live over SSH | **Probe date:** 2026-11-30

Scope: everything read *directly from the running silicon* on a single bench session — platform identity, secure-boot/fuse state, security MSRs, a full `chipsec_main` Apollo Lake assessment, and a complete hardware/bus/device inventory. This supersedes, by direct live reads, the enforcement questions that the static IFWI/eMMC dumps could only infer.

What is **not** here: the CAN→ELK entry procedure (standalone, `/tmp/elk_boot.txt`); eMMC partition *contents* and IFWI *contents* (only device IDs, GPT layout, and lock *state* appear here — no flash bytes).

Evidence tags: **[V]** verified live on this hardware (this session); **[C]** confirmed from a dated prior live/binary read; **[U]** inferred; **[X]** external/datasheet.

Related: [boot_chain.md](boot_chain.md), [elk_recovery.md](elk_recovery.md), [security.md](security.md), [firmware_versions.md](firmware_versions.md), [partitions_storage.md](partitions_storage.md), [vip_ipc_ghs.md](vip_ipc_ghs.md).

---

## 0. Access method

The probe environment is a custom Linux `boot.img` RAM-booted through the module's own **Intel ELK fastboot** (`kernelflinger-07.02-userdebug`, `max-download-size 0x08000000`) — no persistent storage touched. The image auto-starts dropbear and brings up the automotive-T1 link on **VLAN 5** (`eth0.5 = 10.0.0.10/24`); the host reaches it with a matching VLAN-5 interface (`ssh root@10.0.0.10`). Tools baked into the image: `fpf-read` (CSE fuse reader over `/dev/mei0`), `msrtool`, `lspci`, `hwdump`, and a full `chipsec` 1.10.4 + `chipsec.ko` built against the 4.19 kernel (see [§7](#7-probe-toolkit)).

ELK can RAM-boot an arbitrary unsigned kernel+ramdisk — demonstrated repeatedly this session — so the same path can boot an open AOSP kernel/initramfs. Only *persistent* flashing is gated by verified boot ([§6](#6-implications-for-os-replacement)).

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

---

## 2. Secure-boot / fuse verdict — FUSED & LOCKED [V]

The platform's verified boot is genuinely enforced at the silicon-fuse level. Confirmed **three independent ways**:

| Reading | Value | Meaning |
|---|---|---|
| CSE **SocCfgLock** fuse (MCA READ_FILE over HECI) | **`=1`** (MEI resp `0a8200000100000001`) | FPFs committed — SoC config locked, end-of-manufacturing closed |
| CSE **HFSTS6** | `0x40000000` | bit30 `fpf_soc_lock` set — corroborates the FPF commit |
| chipsec **`me_mfg_mode`** | **PASS** | ME is NOT in manufacturing mode (independent third confirmation) |
| `androidboot.verifiedbootstate` | **`green`** | AVB chain verified, device locked |
| MSR 0x3A `IA32_FEATURE_CONTROL` | `0x5` | **locked** (bit0) + VMX enabled (bit2); SMX/TXT off |

CSE HFSTS1–6 raw: `80000245 8B100000 30370608 00080000 00000000 40000000` (HFSTS1 working-state = Normal; HFSTS6 bit30 = FPF SoC lock). This is the **opposite** of the "secure boot never fused" scenario — the lock is real and cannot be defeated from software.

---

## 3. Security MSRs [V]

Read natively via `/dev/cpu/0/msr` (`CONFIG_X86_MSR=y` in the probe kernel):

| MSR | Name | Value | Note |
|---|---|---|---|
| 0x3A | IA32_FEATURE_CONTROL | `0x5` | locked, VMX on, SMX off |
| 0x8B | IA32_BIOS_SIGN_ID | `0x28<<32` | microcode rev 0x28 |
| 0x17 | IA32_PLATFORM_ID | `0x0004000000000000` | platform ID field |
| 0xCE | MSR_PLATFORM_INFO | `0x00040821f0011300` | max non-turbo ratio 0x13 → 1.9 GHz |
| 0xE2 | PKG_CST_CONFIG_CONTROL | `0x1e008477` | **bit15 set → C-state config LOCKED** |
| 0x1A0 | IA32_MISC_ENABLE | `0x810089` | normal |
| 0x10A | IA32_ARCH_CAPABILITIES | `0xc69` | **RDCL_NO + MDS_NO + IF_PSCHANGE_NO** — HW-mitigated vs Meltdown/MDS |
| 0x13A | MSR_BOOTGUARD_SACM_INFO | **#GP fault** | not implemented on this Atom SoC — the CSE/FPF path is authoritative instead |

---

## 4. chipsec Apollo Lake assessment [V]

`chipsec_main` (v1.10.4, native `apl.xml` config, kernel-module helper) — **27 modules, 0 errors**. Full report: `y175_chipsec_assessment.txt`.

**Flash/boot chain locked down (10 PASS):**

| Module | Result | Meaning |
|---|---|---|
| `spi_lock` | PASS | SPI Flash Controller locked (FLOCKDN) |
| `spi_desc` | PASS | flash descriptor is write-protected from host SW |
| `spi_fdopss` | PASS | Flash Descriptor Security Override disabled |
| `spi_access` | PASS | descriptor region permissions correct (host cannot reach ME region — this is the "7-of-8 MB" wall, confirmed as policy) |
| `bios_wp` | PASS | BIOS region write-protected |
| `me_mfg_mode` | PASS | ME out of manufacturing mode (= fused) |
| `ia32cfg` | PASS | IA32_FEATURE_CONTROL locked |
| `bios_ts`, `bios_kbrd_buffer`, `debugenabled` | PASS | top-swap lock; no pre-boot pw exposure; debug not enabled |

→ **The IFWI/flash cannot be rewritten from software.** Triple-confirmed (FPF fuse + descriptor state + ME mfg mode).

**SMM hardening gaps (2 FAIL, 2 WARN) — genuine attack surface (SMM = ring −2):**

| Module | Result | Detail |
|---|---|---|
| `smrr` | **FAIL** | "SMRR reads not blocked in non-SMM mode; protection against cache attack not configured properly" |
| `bios_smi` | **FAIL** | "not all required SMI sources are enabled and locked" |
| `smm_code_chk` | WARN | `SMM_Code_Chk_En=0` — SMM can execute code outside SMRR ranges |
| `spectre_v2` | WARN | CPU supports IBRS but not enhanced IBRS; no retpoline detected |

Not applicable (11): UEFI/SGX/memconfig/memlock/remap/rtclock/secureboot.variables/smm/smm_dma/ia_untrusted (don't apply to this SBL/APL platform).

---

## 5. Chain of trust — two nested domains [V][U]

```
Intel domain (SPI/IFWI, rooted in FPF fuses — SocCfgLock=1):
    SoC ROM ─verifies→ CSE (BPDT: RBEP/FTPR/NFTP, $CPD+.man) ─verifies→ ABL ─boots→ GHS INTEGRITY

GHS domain (inside the hypervisor, rooted in a GHS-held key — independent of Intel FPFs):
    INTEGRITY ─runs AVB→ vbmeta (SHA256_RSA2048, flags=0 ENFORCED) ─verifies→ boot/super ─launches→ AAOS guest
```

The `vbmeta → AAOS` chain is owned by **Green Hills INTEGRITY**, not the Intel CSE. For total eMMC replacement the GHS/AVB domain is discarded; the only surviving gate is the Intel ABL's willingness to boot a non-GHS payload (ELK RAM-boot: yes; persistent flash: fused/locked). See [vip_ipc_ghs.md](vip_ipc_ghs.md), [boot_chain.md](boot_chain.md).

---

## 6. Full hardware inventory [V]

From `hwdump` (full dump: `y175_hwdump.txt`). SoC-internal Apollo Lake southbridge plus the automotive carrier devices.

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
- **Touch:** Atmel maXTouch at **i2c-10 `0x4b`** (driver `atmel_mxt_ts`; not bound in the bare probe image, but live-detected by I2C scan).
- **Input devices bound:** ACPI "Power Button" only (panel buttons/touch require their drivers loaded).

### Serial / network / security
- **UARTs:** ttyS0–3, Synopsys dw-apb-uart 16550A. ttyS2 `base_baud 114825` ≈ the VIP display/control link (~115200); ttyS0/1/3 `base_baud 6250000`. `slcan` driver present.
- **Network:** eth0 = igb/I210 (`8086:157C`), MAC `02:04:00:00:01:00`, VLAN-5 subinterface `eth0.5 = 10.0.0.10`. USB gadget `usb0`.
- **TPM:** `/dev/tpm0` + `/dev/tpmrm0`, ACPI TPM2 table — firmware TPM (**TPM 2.0**), live once `TCG_CRB` is built in.

### eMMC GPT layout [C] (device IDs/sizes only — no contents)
A/B-slotted, ~64 GB: `ghs_isys_a/b` (GHS INTEGRITY, 64 MB ea), `bootloader_a/b` (30 MB), `boot_a/b` (64 MB), `vbmeta_a/b` (AVB, 2 MB), `super` (18 GB dynamic: system/vendor/product), `acpi/acpio_a/b`, `cert_a/b`, `teedata` (32 MB), `calibration` (16 MB), `config`, `persistent`, `metadata`, `misc`, `ghs_log` (640 MB), `update_cache` (2 GB), `data` (40 GB).

### IFWI structure [C] (BPDT layout — the "last 1 MB")
8 MB SPI-NOR, BPDT-based IFWI: CSE code partitions (`RBEP`/`FTPR`/`NFTP`/`PMCP`/`SMIP`/`ISHC`/`IUNP`) with `$CPD` dirs + `.man` manifests, and the OBBP/IBB boot block. The host-side memory-mapped read reaches ~7 of 8 MB; the remaining ME region is **descriptor-read-locked to the host** (confirmed live by chipsec `spi_access`/`spi_desc` PASS), so it needs an external SPI programmer. Its contents (encrypted CSE MFS/secure-storage + the already-extracted public key manifests) hold nothing that changes the verdict or provides an unlock path.

---

## 7. Probe toolkit

Reproducible deep-probe ELK image, built from the `gm-elk-builder` tree (kernel `4.19.283-elk-linux-probe-r08`):

- **Kernel config added:** `CONFIG_DEVMEM=y`, `CONFIG_X86_MSR=y`, `CONFIG_DEVPORT=y`, `CONFIG_STRICT_DEVMEM` off, `CONFIG_TCG_TPM=y`, `CONFIG_TCG_CRB=y` — enables `/dev/mem`, native MSR, port I/O, and the fTPM (all prerequisites for chipsec's native path).
- **Baked-in tools:** `fpf-read` (CSE fuse reader, `/dev/mei0`), `msrtool` (static), `lspci` (static, from pciutils with udev/kmod disabled), `hwdump` (the inventory script, [tools/bench/elk_probe/hwdump.sh](../tools/bench/elk_probe/hwdump.sh)), Python 3.11 (static musl), **chipsec 1.10.4 + `chipsec.ko`** (built against this kernel; 1.10.4 is the last release carrying `apl.xml` for DID 0x5AF0).
- **On-radio commands:** `hwdump`, `chipsec-main`, `chipsec-util platform`, `lspci -vvnn`, `msrtool <hex>...`, `fpf-read`.
- **Access:** dropbear on boot, T1/VLAN-5 `10.0.0.10`; host needs a VLAN-5 interface to reach it.

Source for the two in-repo tools: [tools/bench/elk_probe/](../tools/bench/elk_probe/).

---

## 8. Implications for OS replacement

- **Persistent open-AOSP flash is blocked.** Platform is fused + green/locked; SPI/flash is write-locked (chipsec PASS). A flashed unsigned image fails verification on normal boot.
- **ELK RAM-boot of a fully custom userspace works today** (proven repeatedly) — the userdebug kernelflinger accepts `fastboot boot` of unsigned images. An open AOSP kernel/ramdisk can be RAM-booted the same way.
- **The real walls for a working head unit** are (a) the fused verified-boot for persistence, and (b) Green Hills INTEGRITY doing the platform/hardware bring-up that bare-metal AOSP would have to reproduce (CAN↔AAOS bridge, FPD-Link, audio, RH850 comms) — vendor BSP, not open.
- **SMM gaps** (§4) are an independent, real attack surface worth noting for any security assessment of the platform.
