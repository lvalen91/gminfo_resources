# Hardware and Hypervisor Attack Surface

**Platform:** Intel Atom x7-A3960 (Apollo Lake/Goldmont), Android 12 AAOS, GHS INTEGRITY IoT
2020.18.19, Linux 4.19.305. Renesas RH850/F1K (R7F7015873AFP) VIP MCU.

Owner docs (not duplicated):
- EEPROM map / M24C64 security-flag / MEC bypass — `../eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`
- VIP ELK-trigger mechanism and VIP-GHS IPC channels — `../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`
- Boot-Guard/FPF live-verification primary record — `../boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` (SOC_ABL row)
- Y175/Y177/Y181 firmware diff — `../boot-update-recovery/VIP_FIRMWARE_Y177_Y181_COMPARISON.md`
- Hardware component identities — `hardware/teardown.md`

## ELK identity (verified)

ELK is Intel Kernelflinger (`fastboot`-class). It is not a Linux shell. These strings come from
`evidence/decompiled/elk_strings.txt`:
| String | Line |
|---|---|
| `kernelflinger-07.02` | 852 |
| `titan_gm_my22` | 853 |
| `efiwrapper-03.02` | 1502 |
| `USB storage is unsupported` | 825 |
| `hardware/intel/kernelflinger/kf4abl.c` | 733 |
ELK implements `fastboot flash/erase` + `oem set-storage`. It links the standard libavb with AVB
verification active. The unlock is a device-state-gated code path (`Unlocking device not allowed` /
`Enable OEM Unlock`). ELK has no external-USB-rootfs boot path (`USB storage is unsupported`). Evidence:
`evidence/decompiled/elk_strings.txt` set-storage:808, `fastboot oem set-storage`:822-823,
flashing:849, `activate 'Enable OEM Unlock'`:847, libavb paths:1316,1380, :825.

## IOMMU/VT-d (firmware facts)

`CONFIG_INTEL_IOMMU=y` (kernel_config.txt:5054); `CONFIG_INTEL_IOMMU_DEFAULT_ON` not set
(kernel_config.txt:5056). The guest boot cmdline carries `intel_iommu=off`
(Y181B BOOT_MOUNT_CHAIN.md:62). That token governs the IOMMU use of the guest kernel. It does not govern
GHS platform-level VT-d.

## /dev/ghs/* interface (observed)

The INTEGRITY Multivisor kernel module exposes `/dev/ghs/*` in the Android guest. The nodes
are (hardware/teardown.md:315): `textlog, audit, snapshot-dbg, ipc, cal, camera, chime,
tee-att, emmc-health, ota-isys, gpu-dbg`, plus `/dev/trusty-ipc-dev0` (Trusty TEE IPC).
`ota-isys` owns the misc/vda9 rollback counter. SELinux denies the shell domain on all
GHS/Trusty nodes. DAC varies: `/dev/trusty-ipc-dev0` is `rw-rw-rw-`, and `/dev/ghs/*` are
`root:root` or `system:system` (tee-att) (evidence/enumeration/Y181/apr2026/ghs_attack_surface.txt:59-62;
evidence/session-logs/security_assessment_20DEC25.txt:1922). The GHS network partition at
192.168.1.1 returns `No route to host` from the Android guest netns
(ghs_attack_surface.txt:63-66).

## Hardware interfaces present (identities; see hardware/teardown.md)

| Interface | Component |
|---|---|
| SPI NOR flash | 8 MB IS25WP064A (or Winbond W25Q128.W), 1.8 V |
| eMMC | Samsung KLMCG4JEUD, BGA-153 (identity_bom.md:87, board_map.json:403) |
| VR/PMIC | discrete LT buck regulators, SoC core rails, observed (board_map.json:246-248); no single-chip PMIC part identified |
| VIP MCU | Renesas RH850/F1K, R7F7015873AFP (G3KH, 176-pin LFQFP; marking 15873, TM52176 trace code) (hardware/module/vip_mcu.md:20-22) |
| Debug UART | LPSS UART2 = Host OS Debug, guest `console=ttyS2` (hardware/specs.md:209,215) |
| Intel DCI | USB3 JTAG; HDCIEN (P2SB_DCI PCR base 0xFDB8 off 0x04 bit4), IA32_DEBUG_INTERFACE MSR 0xC80 (bit0 ENABLE, bit30 LOCK) — Intel 334819 APL Datasheet Vol3 (P2SB/DCI), Intel SDM Vol4 (MSR 0xC80) |

## External CVE/advisory references (cited facts)

| CVE / advisory | Scope |
|---|---|
| INTEL-SA-00127 ("DCI Policy Update", CVE-2018-3652) | Intel DCI debug interface |
| CVE-2021-0146 (CVSS 3.1 6.8 MEDIUM; AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H, NVD) | Apollo Lake (names x7-A3960) debug-logic activation via VFI |
| CVE-2017-5707 / SA-00086 | TXE 3.0 MFS buffer overflow (TXE 3.x has no FPF-backed SVN anti-rollback) |
| CVE-2023-28746 (RFDS) | Intel Goldmont (06_5CH) register-file data sampling |
| GHS PSA-2020-05 / Ripple20 | GHnet v2 derived from Treck TCP/IP: CVE-2020-11896 |
| CVE-2019-7711/7712/7713/7714/7715 | GHS Interpeak IPWEBS/IPCOMShell overflow/format-string (INTEGRITY IoT) |

## Unverified

These are live device-side reads. No retained register/MSR/MEI state is on disk, and the static IFWI dump holds none:
- Boot Guard FPF fused: `HFSTS6` bit30 (`fpf_committed`)=1; MKHI `READ_FILE` `/fpf/intel/SocCfgLock` over `/dev/mei0`=1; `HFSTS1` bit4=0 (Manufacturing Mode closed) — needs: bench `/dev/mei0` + HECI capture.
- MSR 0x13A (`IA32_BOOT_GUARD_SACM_INFO`) `#GP`/`-EIO` on all 4 CPUs (a client/Skylake+ MSR that Goldmont does not have) — needs: bench MSR read.
- Raw SPI-NOR controller read: host access to 0x6FFFFF (7/8 MiB); top 1 MiB Flash-Descriptor-locked (`intel_spi_locked`/`_bios_locked`/`_protected`=1, `FCERR`) — needs: external SOIC-8 programmer read.
- FIT table at `0xFFFFFFC0` all-0xFF post-boot (decode window closed) — needs: raw SPI-NOR read.
- IFWI Key Manifest content (GM production OEM key hash; whether leaked `bxt_dbg_priv_key.pem` applies) — needs: IFWI Key Manifest examination.
- Platform/hypervisor VT-d state (whether a device can DMA into GHS memory) — needs: bench DMA test (US Patent 12,423,197 describes GHS SMMU/GVM isolation).
- `/dev/ghs/*` ioctl dispatch values (current `_IOR('g',0x01-0x02,int)` are guesses) — needs: RE of `/system/lib64/libghs_lip.so`.
- `/dev/ghs/ota-isys` OTA-rollback command format — needs: GHS LIP module RE.
- GHS Interpeak/Treck CVE reachability (IPWEBS/IPCOMShell services on the 192.168.1.1 partition) — needs: GIPC/VirtIO bridge or alternate netns reach.
- DCI enable state on this unit (HDCIEN, IA32_DEBUG_INTERFACE lock) — needs: bench read.
- RH850 OCD security-fuse / serial-programming-mode (`FLMD0`) ID-code gate state on R7F7015873AFP (TM52176 marking) — needs: datasheet + PCB probing.
- External path (DoIP/MDI2 tester or uid-2000 guest) able to emit the Channel-7 ELK trigger — needs: RH850 JTAG live-signal observation during an ELK cycle.
- A voltage glitch on an integrity/CRC comparison, through transient core-rail undervoltage, is a hypothesis. No single-chip PMIC or DVS-over-I2C part is verified on this board (board_map.json records only discrete LT bucks). No CRC32-comparison target is located — needs: a verified PMIC part and a located comparison.
- Debug-UART electrical parameters (MMIO base `0x82531000`, 1.8 V, 115200 8N1) are unsourced (0 repo/datasheet hits). The role UART2 Host OS Debug is confirmed (specs.md:209,215) — needs: UART BAR / iomem capture.
