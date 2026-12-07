# Research State Map

Platform: GM Info 3.7 (gminfo37). Build enumerated: W231E-Y181.3.2-SIHM22B-499.3.

## Platform summary

| Field | Value |
|---|---|
| SoC | Intel Atom x7-A3960 (Apollo Lake) |
| OS | Android 12 AAOS — W231E-Y181.3.2-SIHM22B-499.3 |
| Hypervisor | GHS INTEGRITY IoT 2020.18.19 |
| Linux kernel | 4.19.305 |
| VIP MCU | Renesas RH850/F1K (device R7F7015873AFP; TM52176 is a trace/lot mark, not the model) |
| ADB shell | uid=2000 after EEPROM MEC edit (not root) |

## misc partition (vda9) layout

- 0x000: BCB (`command[32]`/`status[32]`/`recovery[768]`/`stage[32]`).
- 0x800: A/B metadata (magic `AB0`, version, `slot_info[2]{priority, tries_remaining, successful_boot, verity_corrupted}`, crc32). CRC32 polynomial 0xEDB88320, CRC32-only, no signature.

Canonical owner: `research/boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`, `platform/boot_chain.md`.

## GHS binary (SOC_HOSTOS, file 85098662)

- SOC_HOSTOS byte-identical between Y177 and Y181 (file 85098662). Canonical owner: `research/boot-update-recovery/GHS_FILE_MAP_85098662.md`.
- ELK trigger functions: BootELKSendAblUserCommand (0x0087452a), BootELKWaitForRespSent, ConnToOTA_BootELK, ConnToLifecycle_BootELK. Owner: `research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`.
- Keymaster string `"VMM reported green boot state but device is not locked. Treating as unverified boot"` at offset 0x00eecdd8.
- Android signing key embedded in the GHS IPK payload (name @0xe3ca7c, modulus @0xe3ca90), byte-identical to the active vbmeta key. Owner: `research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md` §6/§13.
- Build path string: `/home/mal/gm_release/MY22-026/final/iot/cust-build_sb/gm-i35/rel/gm_i35_my22_gb/gm-i35-kernel`.

## Listening ports (jun2026 capture)

Evidence: `evidence/enumeration/Y181/jun2026/raw/open_ports.txt`.

| Address | Service |
|---|---|
| 0.0.0.0:49156 | diagnosticsd (PID 599, uid=0) |
| 0.0.0.0:7000 | present during active CarPlay/projection session only |
| 0.0.0.0:6363 | `vendor.gmvt` (uid audioserver; `/vendor/bin/gmvt /vendor/etc/gmvt.cfg`, Port = 6363). No NDN/NFD strings in the binary; see `platform/ethernet_networking.md` §4.1 |
| 192.168.1.100:9002 | RemoteModuleHMI (FSA) |
| 192.168.1.100:9010 | DeviceInformation (serviceId 1001) |
| 192.168.1.100:9016 | NetworkAccessManager (serviceId 1026) |

## Partition map (virtio-blk guest view, vda1–vda26)

| Partition | Label | | Partition | Label |
|---|---|---|---|---|
| vda1 | ghs_isys_a | | vda14–17 | acpi/acpio A/B |
| vda2 | ghs_isys_b | | vda18–19 | cert A/B |
| vda3 | ghs_storage | | vda20 | persistent |
| vda4 | ghs_abl_update | | vda21 | teedata |
| vda5 | bootloader_a | | vda22 | config |
| vda6 | bootloader_b | | vda23 | calibration |
| vda7 | boot_a | | vda24 | ghs_log |
| vda8 | boot_b | | vda25 | update_cache |
| vda9 | misc | | vda26 | data |
| vda10 | vbmeta_a | | | |
| vda11 | vbmeta_b | | | |
| vda12 | metadata | | | |
| vda13 | super | | | |

Not mounted in Android: ghs_isys_a/b, ghs_storage, ghs_abl_update, ghs_log, teedata, cert_a/b.

## Kernel configuration

Evidence: `evidence/enumeration/Y181/jun2026/raw/kernel_config.txt`.

- `CONFIG_TITAN_X86_BROXTON_PROGRAM=y`, `CONFIG_APL_MY22_ANDROID=y`.
- Hardening: KASLR, STACKPROTECTOR_STRONG, RETPOLINE, MODULE_SIG_FORCE.
- `KALLSYMS_ALL=y`, `IKCONFIG_PROC=y` (`/proc/config.gz` accessible).
- CAN built in: CAN_RAW, CAN_BCM, CAN_GW, CAN_SLCAN, CAN_8DEV_USB. No CAN driver `.ko` in the image (see `platform/pi_swap_feasibility.md`).
- `INTEL_IOMMU=y` (built in; runtime enable state not captured).
- USER_NS not set, KEXEC not set, EFI not set.

## Observations

- EEPROM MEC edit (0x0441→0xFF, 0x0A81→0xFF) yields ADB shell uid=2000, not root; reset by OTA. Owner: `platform/eeprom_i2c_security.md`.
- EEPROM VIN bytes 0x05C0–0x05D1 wiped to 0xFF; module booted normally (CRC not enforced at boot, user-observed).
- fstab comments out `/tos` and `/multiboot` ("Commented out tos and multiboot for disabling trusty"), yet `[kworker/0:1-trusty-timer-wq]` runs; teedata (vda21) present, not mounted from Android.

## Unverified

- A/B metadata CRC32 failure is a warning (`"VMM: Warning: A/B metatdata CRC failure!"`, ghs_str.txt:43973) rather than a hard abort — needs: boot test with corrupted misc CRC.
- RSA-1024 private-key candidate in ghs_integrity.elf (decimal offset 12924442, 609 bytes, sha1 78d9a50f) — needs: DER parse and public-key match; see `research/security/RSA1024_PRIVATE_KEY_GHS_INTEGRITY.md`.
- VIP `J6_CDD` string `"Diag Elk Reboot Req"` SID/DID — needs: VIP_APP disassembly of the dispatch path.
- INTEL_IOMMU runtime enable state at boot — needs: `/proc/cmdline` or runtime capture (shell access was denied).
- diagnosticsd (PID 599) capabilities `0x3fffffffff`, no seccomp, `NoNewPrivs=0`, no OS-level peer-credential check — needs: a retained `/proc/599/status` capture (none present; the only process-capabilities block in `evidence/enumeration/Y181/jun2026/enumeration_report.txt:8286-8288` is the shell uid-2000 process, CapEff 0).
- `ghs_probe.c` (`tools/bench/ghs_probe/ghs_probe.c`) probes 12 `/dev/ghs/*` nodes, brute-forces GHS ioctls `_IOR('g', 0x00-0x20, int)`, and tries 10 Trusty service names via `TIPC_IOC_CONNECT`; ioctl magic values are admitted in-source guesses. Results — needs: the tool compiled and run (never compiled/deployed; no output files exist).
