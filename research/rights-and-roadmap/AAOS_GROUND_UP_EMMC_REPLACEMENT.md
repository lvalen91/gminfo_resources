# Ground-Up AAOS Replacement — eMMC Wipe

This document lists evidence-backed device facts about a full-eMMC replacement. In this replacement, no GHS and no GM code remain. Evidence tags follow `research/README.md`.

## Boot root of trust

- `[C]` Intel CSE Boot Guard is SPI/OTP-fused and enforcing (`FWSTS3`). The OBB component is Boot-Guard-signed and holds the GM "OS-Kernel" RSA-2048 key. The OBB component verifies the `ghs_isys` slot content at the IAS/`ipk.` loader stage. This verification occurs before `bootloader_a/b` or `ghs_isys_a/b` (eMMC) runs. Owner: `../boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`. The anchor is on SPI, not eMMC. An eMMC wipe does not remove the anchor.
- `[C]` The owner packed a slim-loader into the live `ghs_isys_a/b` slots. It passed the format gates (magic/MB1/size/CRC32C, all recomputable). The slot RSA-2048/SHA-256 signature check rejected it. A 1-byte signature-corruption A/B test confirmed enforcement: the check rejected slot B to fastboot, with every recomputable check passing. Owner: `../boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md` §8.
- `[C]` Only the unauthenticated ELK/Intel-fastboot RAM-boot path (volatile) transferred control into a custom shim.
- `[FW]` `sys.oem_unlock_allowed=0`. A `fastboot flashing unlock` attempt on 2026-11-17 timed out and gave no established result (`../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`).

## ELK RAM-boot

- `[C]` ELK RAM-boot accepts unsigned payloads. This is the delivery mechanism of the probe kernel. There are three entry methods: CAN routine F000/8180 RID 0xFF01, UDS profile 0x0D CAN-only re-entry, cold MEI/CSE selector-2 + reset. Owner: `../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`.

## Kernel configuration facts

- `[C]` `CONFIG_KEXEC` and `CONFIG_KEXEC_FILE` are not set in the probe-kernel configs (`kernel.config`, `probe03.config`) and in stock Y181 (`evidence/enumeration/Y181/jun2026/raw/kernel_config.txt`: `# CONFIG_KEXEC is not set`, `# CONFIG_KEXEC_FILE is not set`).
- `[C]` Local candidate kernel trees `lts` (4.19.283, Android-GKI-flavored) and `stable735` (7.3.5) carry `CONFIG_ANDROID_BINDER_IPC`, `BINDERFS`, `ASHMEM`, `CGROUPS`/`CPUSETS`/`PSI`, `F2FS_FS`, `OVERLAY_FS`. `CONFIG_SECURITY_SELINUX` is off in both probe configs.

## Subsystem bring-up (probe kernel, user-observed)

- Display: panel bring-up works on hardware (i915 framebuffer 2400×960, GPIO-reset-hold, serializer status read). The owner verified it visually. Source: `stable735/panel.c`, `display-panel.c`; status `../boot-update-recovery/elk-probe-builder/SUBSYSTEM_BRINGUP_STATUS.md`.
- Direct-VIP access tools: `probe-tools/vip-link.c`, `vip-link-inspect.c`, `vip-uart-probe.c`; a probe build exercised VIP HDLC Tx/Rx and CAN power-state handling.
- Audio, camera (LVDS), touch, and Wi-Fi association do not work at the raw driver level, per `SUBSYSTEM_BRINGUP_STATUS.md`.

## Unverified

- ELK fastboot image-acceptance for a flash (non-RAM-boot) write — needs: ELK flash-write test. `[U]`
- Any software path past `oem_unlock_allowed`/`fastboot flashing unlock` — none known; hardware-level route only (VIP JTAG/chip-off/glitch, `AOSP_REPLACEMENT_RESEARCH.txt` §7.3), unstarted. `[U]`
- eMMC kernel+initramfs hand-off mechanism without `kexec` (bare-metal eMMC block I/O shim, or minimal Linux staging kernel with `CONFIG_KEXEC` enabled) — no prototype. `[U]`
- Which kernel line AOSP/AAOS Android-12 build tooling expects (4.19 GKI vs 7.3.5 GKI ABI compatibility) — unresearched. `[U]`
- Audio/camera hardware path independent of GHS PCM passthrough — unresearched. `[U]`
