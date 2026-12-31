# Security Architecture

**Device:** GM Info 3.7 (gminfo37) — Intel Apollo Lake (Broxton), Android 12 (API 32).
Scope: SELinux/FBE/Trusty/kernel hardening posture by firmware build, ADB/ProtoKey authentication, service-level attack-surface findings, and host firewall/network segmentation. The EEPROM memory map, I2C/GPIO tables, CAN/UDS ID tables, and ELK/OEMLock forensic traces live in their charter docs. This file carries the security verdict and links out.

**Evidence legend:** `[C]` = live-captured on a specific unit (device + date). UNVERIFIABLE-FROM-LIVE = build-time/off-SoC, not observable from the captured shell.

**Related:**
- [`boot_chain.md`](boot_chain.md) — AVB flow, A/B+BCB structs, rollback counter, signing hierarchy, GSI/DSU mechanism, OEMLock/TXE/Boot Guard detail.
- [`elk_recovery.md`](elk_recovery.md) — ELK/fastbootd/kernelflinger recovery.
- [EEPROM layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md) — EEPROM map, I2C bus, local-hardware surface.
- [`vip_ipc_ghs.md`](vip_ipc_ghs.md) — GHS `/dev/ghs/*`, VIP IPC.
- [`can_network.md`](can_network.md) — CAN address/signal; UDS service-ID table in [`vehicle_config.md`](vehicle_config.md#uds-diagnostic-services-used-by-dps).
- [`ota_update_stack.md`](ota_update_stack.md) / [`ota_programming_roles.md`](ota_programming_roles.md) — OTA signing, install/reflash reachability.
- [`gmsystemui_app_gating.md`](gmsystemui_app_gating.md) — capability gating.

---

## Android Security by Firmware Version

| Feature | Y175 | Y177 | Y181 |
|---------|------|------|------|
| SELinux | Enforcing | Enforcing | Enforcing |
| dm-verity | Enabled | Enabled | Enabled |
| FBE (File-Based Encryption) | Yes | Yes | Yes |
| Security Patch | 2024-05-05 | 2025-02-05 | 2025-06-05 |
| Kernel | 4.19.283 | 4.19.305 | 4.19.305 |

Y175/Y177/Y181 ship a byte-identical `init` that forces SELinux enforcing (`ALLOW_PERMISSIVE_SELINUX=0`). Per-build columns are CONFIRMED only on the unit captured each time (live radio = Y175 on 2026-10-05; Y181.3.2 reference on 2026-11-12). Other-build cells on a given capture date are UNVERIFIABLE-FROM-LIVE. This table scopes to stock firmware. The real-kernel hybrid emulator boots SELinux permissive by design ([`emulator.md`](emulator.md)).

**Runtime versus cmdline SELinux mode.** Every captured unit carries `ro.boot.selinux=permissive` (or an early `enforcing=0`/`androidboot.selinux=permissive` cmdline token), yet it runs Enforcing at runtime. The cmdline token is not a reliable measure of effective enforcement:
- `[C]` live-Y175 2026-10-05 (`W213E-Y175.5.2-SIHM22B-383.1`):
  - `getenforce`=Enforcing (`selinux_status.txt`).
  - Captured `avc` lines are all `permissive=0`.
  - `ro.boot.selinux=permissive` (`all_properties.txt`).
  - Denial count is in [Unverified](#unverified).
- `[C]` live-Y181.3.2 2026-11-12:
  - `getenforce`=Enforcing and `/sys/fs/selinux/enforce`=1.
  - Captured `/cache` boot-log `avc` records are all `permissive=0`; none show `granted` (record counts in [Unverified](#unverified)).
  - All 30 retained cmdlines carry an early `enforcing=0`/permissive pair and a later `enforcing=1`/enforcing pair.
  - Boot logs also carry an `ABL.secureboot=1` cmdline token. This count does not reproduce across re-reads: 386 raw hits versus ~188 in a second pass.
  - `getprop ro.boot.ABL.secureboot` is empty at runtime. This is a cmdline-only value, not a live property.
  - Full AVB chain: [`boot_chain.md`](boot_chain.md#avb-verification).
- `[C]` live-Y181B recovery export 2026-11-12:
  - `recovery/props.log` shows `ro.boot.verifiedbootstate=green`, `ro.boot.flash.locked=1`, `ro.secure=1`, `ro.debuggable=0`.
  - `recovery/last_kmsg` L679-680 records failed attempts to change the read-only `ro.boot.selinux`. Later denials carry `permissive=0`.
  - The same capture records `GM Secure ADB disabled on user build, MEC=227`. This is a certificate-gate result, separate from SELinux/UID-0/AVB-unlock state.
  - See [MEC readings](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#target-readings-root-gate-and-registration-limits-2026-11-12).

Kernel-side, duplicate `selinux=` tokens resolve last-valid-wins. The operative runtime mechanism is the Android init override (`ALLOW_PERMISSIVE_SELINUX=0` → `SelinuxSetEnforcement()` forces enforcing). This mechanism is independent of cmdline parsing (external: AOSP `system/core/init/selinux.cpp`).

---

<a name="secure-boot-chain--locked-radio-posture"></a>
## Secure Boot Chain — locked-radio posture

[`boot_chain.md`](boot_chain.md#avb-verification) owns the 5-layer trust hierarchy: Intel CSE → SOC_ABL/kernelflinger "ELK" → GHS INTEGRITY hypervisor → AVB → dm-verity. It also owns:
- the AVB verification flow
- A/B metadata + BCB structs
- the GHS rollback counter
- the signing hierarchy

[`elk_recovery.md`](elk_recovery.md) and [`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) own the OEMLock/TXE/Boot Guard detail and the ELK/kernelflinger recovery narrative. The security verdict only is here.

- `[C]` live-Y175 2026-10-05:
  - Properties: `ro.boot.verifiedbootstate=green`, `ro.boot.flash.locked=1`, `ro.boot.vbmeta.device_state=locked`, `sys.oem_unlock_allowed=0`, `ro.oem_unlock_supported=` (empty), `ro.debuggable=0`, `ro.secure=1`, `ro.adb.secure=1`, `ro.build.type=user`, tags `release-keys`.
  - AVB: `ro.boot.avb_version=1.2` / `ro.boot.vbmeta.avb_version=1.1`, `hash_alg=sha256`, digest `76b736ea…bb585`.
  - Layers 1–3 (Intel CSE OTP, SOC_ABL, GHS hypervisor internals) are UNVERIFIABLE-FROM-LIVE.
  - The GHS image is fully mapped from extracted firmware `85098662`. It has no compressed or encrypted code; only a 768 B key/signature tail is unreadable. See `GHS_FILE_MAP_85098662.md`.
  - dm-verity is CONFIRMED-INDIRECT only (dm-6/7/8 mounts, `verifiedbootstate=green`).
  - No dm-verity status text is captured.
- `[C]` live-Y181B 2026-11-12:
  - Properties: `verifiedbootstate=green`, `vbmeta.device_state=locked`, `flash.locked=1`, `ro.boot.slot_suffix=_a`, `ro.boot.product.hardware.sku=gv221`, `ro.bootloader=2344`, kernel `4.19.305-240125T145315Z`.
  - AVB pair `ro.boot.avb_version=1.2` / `ro.boot.vbmeta.avb_version=1.1` (read from gmlogger props, not the update/ tree).
  - The vbmeta header is libavb version 1.1 / avbtool 1.2.0. This is byte-confirmed ([`BOOT_TRUST_ANCHOR_AND_KEYS.md`](../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) §4).
  - `ro.boot.vbmeta.avb_version` is the bootloader (ELK) libavb 1.1. `ro.boot.avb_version` is the Android init/fs_mgr libavb 1.2.
  - This is a component-version difference, not an error. The VINTF major versions match.

**Rollback protection (security framing; mechanism in `boot_chain.md`):** GHS maintains its own rollback counter in `misc`, independent of the AVB rollback index of Android (both Y177 and Y181 `vbmeta` carry `rollback_index=0`). `"version check disabled"` in an OTA manifest affects only the write phase. GHS boot-time enforcement is independent of it. No network surface documented here can influence it (see RemoteReflash below). The behavioral downgrade-test result is in Unverified.

**ELK/fastbootd — verdict only (`elk_recovery.md`):**
- Stock Android fastbootd on a locked unit is read-only. It returns only `getvar`: `unlocked:no`, `secure:yes`. No OEM fastboot HAL exists. AVB refuses `fastboot boot`/`flash`/`fetch` before it applies.
- It is an information-disclosure and staging surface, not a flashing path.
- A VIP-mediated CAN-triggered excursion into Intel ELK (kernelflinger) reported transient `unlocked:yes`/`secure:no` and positive unlock eligibility. This followed a USB-device reset and a raw libusb client.
- A subsequent ELK→AAOS→ELK round trip retained ELK's `unlocked=yes` report. AAOS still reported `verifiedbootstate=green`/`flash.locked=1`/`vbmeta.device_state=locked`/`oem_unlock_allowed=0`.
- Cold-power persistence of that ELK-side state is unverified. Whether it predated the attempt is also unverified.
- No partition write was validated.
- RAM-only Linux boots with a custom kernel (USB serial/NCM, public-key SSH, native eMMC reads matched by independent SHA-256) are readback-only.
- A RAM-booted image carries a cmdline value for the verified-boot state. That value reads green by construction.
- See [ELK analysis](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#vip-elk-control-selector-and-gwm-comparison-2026-11-15) and [`boot_chain.md`](boot_chain.md).

**GSI/DSU (full detail in [`boot_chain.md`](boot_chain.md#gsidsu-boot-gate)):** `dontaudit gm_update_engine gsi_metadata_file` is not a GSI blocker. `dontaudit` suppresses an audit log for an already-denied action. It targets the GM OTA engine, not the DSU path. GSI/DSU is disabled by three independent non-SELinux gates:
- (a) `com.android.dynsystem` is removed from the image on Y175/Y177/Y181. The `gsid`/`gsi_tool` daemon keeps full stock policy.
- (b) `ro.build.type=user`/`ro.debuggable=0` (shell uid 2000) plus the signature-or-privileged `MANAGE_DYNAMIC_SYSTEM` permission close the direct `gsi_tool` path.
- (c) any staged GSI must pass locked verified boot. Locked verified boot trusts only the q/r/s GSI keys of Google.

---

## VIP MCU Security

- `[C]` live-Y175 2026-10-05: the VIP firmware version, the `0xb67d0`-class validator, its subroutines, and byte-diffs are off-SoC/teardown artifacts. They are UNVERIFIABLE-FROM-LIVE from a locked user shell. Corroboration: `gm_protokey` live (PID 889, root, domain `gm_protokey`). The VIP boot log (`evidence/enumeration/Y175/Y175_VIP.log`) shows `J6_prv_ProtoKey:Protokey transmitted to SoC` (recurs), `SbaTicketValidation validation failed: 0x0`, `Receives invalid seed [1/2] from BCM`.

VIP security function address: `0x000b67d0` (not a firmware version; build identities in [`firmware_versions.md`](firmware_versions.md)).

| Build | VIP_APP File ID | Security function |
|-------|------------------|--------------------|
| Y177 | 86283151 | validation body present (entry/size unverified; see Unverified) |
| Y181 | 86331656 | validation body `FUN_000b6bcc` @`0x000b6bcc` (744 B) + undefined second copy near `0x000b67d0`; calls subroutines `0x000b6652`/`0x000aee28` |

- Called subroutines: `0x000b6652`, `0x000aee28`. (`0x000ecd84` is a generic RTOS mutex primitive with 411 call sites — Ghidra get_function_xrefs on VIP_APP sha256 `dbdbb9da` — not part of a validation chain.)
- RAM flag `0xfebd3e05` is ORed with `0x80` on successful validation. It is not a processed EEPROM MEC value.
- The two validation copies invoke a 4-byte `return 0;` stub `0x000b67cc` at call sites `0x000b6b02` and `0x000b6e7e`.
- MEC/ADB certificate gate (not SELinux): this validator belongs to the ADB/certificate path. The EEPROM-stored MEC drives `gm_adb_auth_init`/`is_secure_mode` → VIP MEC response on DID `F1A0`. It does not set SELinux mode. See [ProtoKey / ADB Authentication](#protokey--adb-authentication).
- Y181 VIP_APP (Ghidra on sha256 `dbdbb9da`): the validation body resolves as `FUN_000b6bcc` (entry `0x000b6bcc`, 744 bytes). A second copy sits near `0x000b67d0`. This copy is near-identical and Ghidra-undefined. Between Y177 and Y181, 549,518 bytes (28.4%) differ in VIP firmware. These are unrelated VIP changes, not a security re-enablement. Build-specific validator addresses/sizes for Y175 and Y177 are unverified (see [`vip_ipc_ghs.md`](vip_ipc_ghs.md) Unverified).

---

<a name="protokey--adb-authentication"></a>
## ProtoKey / ADB Authentication

- `[C]` bench-unit 2026-11-12: live VIP logs carry `[PROTOKEY] Receives invalid seed [n] from BCM`. A raw grep counts 7113 (2244 + 4869). A header-stripped re-derivation counts 7114. Both `[1]` and `[2]` indices run ~3556–3558 each, off by one (cause undetermined). This is consistent with a bench unit. No real BCM answers the seed request here.
- The BCM-to-radio ProtoKey material is distinct from the MEC/ADB certificate gate and from the Ethernet UDS `$27` SecurityAccess gate below. CAN `457`/`458` supply the two 8-byte seed caches of the RH850. This correlates with the clearing of the personal-information gate. None of these changes SELinux enforcement. See [CAN signal dictionary](can_network.md#verified-a11-signal-translations).

Certificate range checks, secured/bypass behavior, Boolean inversion and historical diagnostic readings: [consolidated MEC/ADB source](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration). EEPROM programming: [EEPROM guide](../eeprom/README.md), [EEPROM layout audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md).

**CAN-side ADB-enable attempt (full log in [`can_bench_experiments.md`](can_bench_experiments.md#direct-can5-adb-enable-diagnostics--2026-11-15)):** a direct sweep on CAN5 used UDS `31 01 03 32 DD …` in enable-only mode across all 256 domains. It ran with and without a level-1 SecurityAccess grant (`67 02`). The sweep returned `7F 31 31` (NRC 31) for every domain, in both default and extended session. NRC 31 does not distinguish "unsupported routine" from "wrong domain/parameter". This result rejects the tested layout. It does not establish that no CAN-side ADB-enable routine exists.

<a name="ethernet-uds-27-securityaccess--vip-side-forwarding-off-soc-2026-09"></a>
### Ethernet UDS `$27` SecurityAccess — VIP-side forwarding, off-SoC

[`diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md) owns this topic.

**Live finding:**
- A firewall-allowed direct T1 client used the valid tester ID `0x00F4`.
- It entered extended session, then submitted an all-zero key against a 31-byte all-FF seed.
- The client then received multiple SecurityAccess levels (`67 01/02/0A/0C`). This made protected DID `F0A7` readable.
- A 65536-DID sweep at level 09 found 135 positive reads.

This finding does not establish:
- a recovered key algorithm
- the gateway routing chain
- arbitrary writes
- calibration/signature bypass
- partition writes
- Android root
- a GHS shell

Other notes:
- A `7F 27 10` result looked like "MEC inactive". It actually used an invalid tester ID (`0x0FA0`).
- A valid tester in default session returns `7F 27 7F`.
- This is not reproducible on the emulator. `IDiagnosticsObd` is unregistered, `diagnosticsd` is absent, and stock `adbd` replaces GM Secure-ADB (see [`emulator.md`](emulator.md)).

- `[C]` live-Y175 2026-10-05: the EEPROM-MEC→VIP MEC=0xFF→`is_secure_mode`→DID `0xF1A0` chain is UNVERIFIABLE-FROM-LIVE (EEPROM/VIP/DoIP, not reachable from a locked user shell). This unit is in secured operation: `ro.secure=1`, `ro.adb.secure=1`, `ro.debuggable=0`, and adb shell is normal uid 2000 (`u:r:shell:s0`). `diagnosticsd` is live as native `gm_diagnosticsd` (PID 590).

<a name="bcm-replacement-factory-wipe-code-trace-2026-11-14"></a>
### gm_protokey service (full Ghidra trace in diagnostics doc)

- Binary: `/vendor/bin/gm_protokey` (+ `gm_protokey_recovery`); init class `main`, user root, oneshot. SELinux domain `gm_protokey`. `[C]` live-Y175 2026-10-05: live PID 889, user root, domain `gm_protokey`.
- Function: this service validates received ProtoKey material against a persisted validation record and updates `vendor.gm.security.state`. On a derived-value mismatch (or an unusable existing record) it can request a BCM-replacement user-data wipe. It does not select SELinux enforcement.
- Static wipe path (x86-64 ELF): SHA-256 `627b8e22a1e318d5e4a3bc00c602f67e9a8ec857d007d66c1ee78c8c32dee88b`. The corresponding `libpal_security.so` has SHA-256 `a30e4064715e26c81871f46df05c057ddc074f381ca789d52352a4804eaa91f7`. On a validator mismatch, it logs `Protokey failed. (BCM_REPLACED)`. It sets `vendor.gm.security.state=bcm_replaced`. It writes `/update_cache/recovery/command` with:
  ```text
  --wipe_data
   --reason=bcm_replacement
  ```
  It waits 5 s, then requests a `recovery` reboot via `vendor::gm::powermode::V1_0::IPowerModing` with reason `BR`. The Android daemon holds the decision. No direct RH850 or GHS wipe handler exists in the VIP or GHS images.
- UART evidence: the two 8-byte seed halves are stable within an environment and differ across environments. In a bench boot, the recovery request came 6.03 s after accepted status. This is consistent with the 5 s wait plus processing. Attribution of a specific observed wipe to this routine needs the corresponding Android log/recovery record. Full trace: [`diagnostics/diagnosticsd_routines_and_recovery.md`](../diagnostics/diagnosticsd_routines_and_recovery.md#uart-correlation-with-the-bcm-replacement-code-path), [`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md).

<a name="mec-manufacturer-enable-counter"></a>
### MEC (Manufacturer Enable Counter)

The VIP stores the counter in EEPROM at offset `0x0441`. Offset `0x0A81` holds a separate diagnostic-state record. The VIP derives an outgoing MEC status report from its working value. `GMAuthManagerService` supplies MEC to `adbd`, which applies the certificate policy.

See [consolidated MEC source](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration) for:
- the authentication chain
- range checks
- signed-byte conversion
- historical readings
- Boolean inversion
- root/registration limits
- the distinction from failed-boot counters

For the EEPROM layout, see [EEPROM audit](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md).

`F1A0=FF` caveat: a returned MEC `F1A0=FF` lies in the 1–255 range that bypasses the client-certificate requirement for GM ADB on the SoC. It is not enforced-secure mode. The SPS host-authorization error does not prove the cause of an all-FF ECU seed. EEPROM/ADB, UDS, ProtoKey and signing gates remain separate. Evidence: [`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`](../research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md).

---

<a name="eeprom-security--pointer-only"></a>
## EEPROM Security — pointer only

The [EEPROM layout and framing reference](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md) covers the stored counter, the separate diagnostic-state record, and the I²C access. The trigger for reported changes in MEC or ADB certificate enforcement after an OTA is unverified.

---

<a name="kernel-security-mitigations"></a>
## Kernel Security Mitigations

- `[C]` live-Y175 2026-10-05: kernel string `4.19.283-PKT-230612T042614Z-ga53d763f5b0d #1 SMP PREEMPT Wed Jun 26 2024 x86_64`. The mitigation/CONFIG tables below are build-time kernel config. They are UNVERIFIABLE-FROM-LIVE (no `/proc/config.gz` or `dmesg` is in the capture set).

| Mitigation | Status |
|------------|--------|
| KASLR | Enabled |
| Stack Protector | Enabled |
| SMEP/SMAP | Enabled |
| Spectre v2 | Mitigated (IBRS/IBPB) |

### Kernel CONFIG flags

Enabled (hardening active):

| Config Flag | Purpose |
|-------------|---------|
| `CONFIG_STACKPROTECTOR_STRONG` | Stack buffer overflow detection (strong) |
| `CONFIG_STRICT_KERNEL_RWX` | Kernel text/rodata read-only, data non-executable |
| `CONFIG_STRICT_MODULE_RWX` | Same for loadable modules |
| `CONFIG_RANDOMIZE_BASE` | KASLR |
| `CONFIG_RANDOMIZE_MEMORY` | Randomize physical memory mapping |
| `CONFIG_RETPOLINE` | Spectre v2 retpoline thunks |
| `CONFIG_X86_SMAP` | Supervisor Mode Access Prevention |
| `CONFIG_X86_INTEL_UMIP` | Blocks SGDT/SIDT/SLDT/SMSW/STR from ring 3 |
| `CONFIG_X86_INTEL_MEMORY_PROTECTION_KEYS` | Hardware memory protection keys (PKU) |
| `CONFIG_SECCOMP` | Syscall filtering |
| `CONFIG_HARDENED_USERCOPY` | copy_to/from_user bounds checking |
| `CONFIG_INIT_ON_ALLOC_DEFAULT_ON` | Zero-fill heap allocations |
| `CONFIG_SLAB_FREELIST_RANDOM` | Randomize SLAB freelist order |
| `CONFIG_BPF_JIT_ALWAYS_ON` | Force BPF JIT, disables interpreter |
| `CONFIG_X86_INTEL_TSX_MODE_OFF` | TSX disabled (TAA/MDS) |

Disabled (attack-surface reduction):

| Config Flag | Significance |
|-------------|---------------|
| `CONFIG_USER_NS` not set | No unprivileged user namespaces |
| `CONFIG_MODIFY_LDT_SYSCALL` not set | No LDT modification |
| `CONFIG_LEGACY_VSYSCALL_NONE` | No legacy vsyscall page |
| `CONFIG_KVM` not set | No KVM |
| `CONFIG_NF_TABLES` not set | No nftables |
| `CONFIG_USERFAULTFD` not set | Blocks a common race primitive |
| `CONFIG_IO_URING` not set | Removes a major vulnerability source |

Missing (hardening gaps):

| Config Flag | Impact |
|-------------|--------|
| `CONFIG_SLAB_FREELIST_HARDENED` | Not set — no freelist pointer obfuscation |
| `CONFIG_SECURITY_YAMA` | Not set — no ptrace scope restrictions |

SELinux kernel support: `CONFIG_SECURITY_SELINUX_DEVELOP=y`. The kernel supports permissive mode at compile time, but stock userspace never uses it (byte-identical `init`, `ALLOW_PERMISSIVE_SELINUX=0`). The OS side (ramdisk/init) sets SELinux mode, not the VIP security function or `gm_protokey`. The VIP validator is full in all builds. It gates ADB/seed auth, not SELinux. For live confirmation, see "Runtime versus cmdline" above.

---

## File-Based Encryption (FBE)

| Property | Value |
|----------|-------|
| `ro.crypto.state` | `encrypted` |
| `ro.crypto.type` | `file` |
| Cipher | `aes-256-xts:aes-256-cts` |
| Metadata Encryption | `dm-default-key` |
| Keystore Backend | Trusty TEE via GHS (`ro.hardware.keystore=trusty`) |

- `[C]` live-Y175 2026-10-05:
  - `ro.hardware.keystore=trusty`, `ro.hardware.gatekeeper=trusty`, `ro.boot.trustyimpl=-ghs` — CONFIRMED.
  - `init.svc.keystore2=running`, `init.svc.gatekeeperd=running`.
  - `/dev/trusty-ipc-dev0` is present (`tee_device`).
  - The metadata method `dm-default-key` and `persist.sys.gm.encryption=true` are CONFIRMED.
  - The exact cipher string is UNVERIFIABLE-FROM-LIVE.
  - `/dev/trusty-ipc-dev0` is `crw-rw-rw-` (DAC-open).
  - The SELinux `tee_device` label gates access.
- `[C]` Y181.3.2-ref 2026-10-06: PARTIAL. The contents-cipher and active-FBE are not confirmable on this reference (the emulator build has Trusty/FBE disabled).
  - `ro.crypto.state=unencrypted`.
  - The `/data` line of `/vendor/etc/fstab` is `f2fs` with no `fileencryption=`/`metadata_encryption=`.
  - `ro.hardware.keystore` is unset.
  - There is no `/dev/trusty*`/`tee` node.
  - Only `ro.crypto.volume.filenames_mode=aes-256-cts` and `…metadata.method=dm-default-key` survive as build-default props.

---

## Trusty TEE

Runs under the GHS INTEGRITY hypervisor; hardware-backed key storage and crypto.

| Service | Function |
|---------|----------|
| `TEE_Keymaster` | Hardware-backed key generation, storage, operations |
| `TEE_HW_Crypto` | Hardware cryptographic acceleration |
| `TEE_Storage` | Secure storage via RPMB |

ELF sections `.tee_keymaster.text`/`.data`/`.rodata`. FW 85098662: the high-entropy TEE rodata blocks are standard AES T-tables (Te0-3/Td0-3) and SHA-256/512 constants. They are not secret and not encrypted code (`GHS_FILE_MAP_85098662.md`). HAL `keymaster@3.0` (Trusty-GHS), `init.trusty-ghs.rc`, `ro.hardware.gatekeeper=trusty`/`ro.hardware.keystore=trusty`. For the GHS `/dev/ghs/*` device table, the USB mediated-passthrough finding, and live enumerability, see [`vip_ipc_ghs.md`](vip_ipc_ghs.md).

---

## GM SELinux Domains

| Domain | Function | Notes |
|--------|----------|-------|
| `gm_vnd_IPCServer` | VIP MCU IPC | Runs as root, HDLC on `/dev/ttyS1` |
| `gm_diagnosticsd` | UDS diagnostic service | $10/$22/$27/$2E/$31/$34/$36/$37 |
| `gm_update_engine` | OTA firmware updates | GM fork of AOSP A/B update_engine; `dontaudit … gsi_metadata_file` is not a GSI blocker (see GSI/DSU) |
| `gm_vehicle_hal` | Vehicle HAL | Bridge between Android and VIP/CAN |
| `gm_protokey` | Security-state validation, BCM-replacement recovery | See gm_protokey above |

- `[C]` live-Y175 2026-10-05 (ps.txt):
  - `gm_vnd_IPCServer` (PID 386, root)
  - `gm_diagnosticsd` (590, root)
  - `gm_update_engine` (574, root)
  - `gm_vehicle_hal` (`…vehicle@2.0-service-gm`, PID 792, user vehicle_network — not root)
  - `gm_protokey` (889, root)
  - `/dev/ttyS1` is `crw------- root:root u:object_r:ipc_serial_device:s0` (0600, root-only).
- `[C]` Y181.3.2-ref 2026-10-06 (live on-device CIL, root): `IVehicle` is `u:object_r:hal_vehicle_hwservice:s0` (`plat_hwservice_contexts:16`). `find` is granted to exactly one attribute, `hal_vehicle_client` (`plat_sepolicy.cil:11213`, guarded by a neverallow at `:11223`). All five domains are members in `vendor_sepolicy.cil`/`product_sepolicy.cil` (`carservice_app` is one extra member). A single attribute-based `find` grant plus a neverallow is confirmed for Y181.3.2. It is inferred for other builds (no bootable Y175/Y177 policy).

Vehicle HAL clients: `system_server`, `gmConnectionService`, `camerad`, `plmanager`, `vehicleaudiocontrol`.

GSI/DSU status: see [Secure Boot Chain](#secure-boot-chain--locked-radio-posture); full detail in [`boot_chain.md`](boot_chain.md#gsidsu-boot-gate).

---

## Key CVEs

Y177 and Y181 both run SELinux enforcing (byte-identical init). Kernel-vulnerability exposure differs by security-patch level and kernel version, not by SELinux mode.

| CVE | CVSS | Description | Kernel status (Y177 & Y181) |
|-----|------|--------------|-------------------------------|
| CVE-2024-53104 | 7.8 | UVC vulnerability | Gated by patch level (Y177 2025-02-05 per firmware_versions.md; Y181 2025-06-05) |
| CVE-2024-36971 | 7.8 | dst_cache UAF | Gated by patch level |
| CVE-2024-53150 | 7.8 | USB out-of-bounds read (Cellebrite chain) | Gated by patch level |
| CVE-2024-53197 | 7.8 | USB ALSA out-of-bounds access (Cellebrite chain) | Gated by patch level |
| CVE-2023-2163 | 8.8 | BPF verifier range tracking | Requires `CAP_BPF`; enforcing SELinux restricts BPF to authorized domains |
| CVE-2024-1086 | 7.8 | nf_tables use-after-free | NOT APPLICABLE — `CONFIG_NF_TABLES` not set |

- `[C]` live-Y175 2026-10-05: the table scopes to Y177 & Y181 (kernel 4.19.305). Live Y175 runs kernel `4.19.283` / patch `2024-05-05`, so per-build patch cells do not transfer to Y175. `CONFIG_NF_TABLES`/`CONFIG_BPF_JIT_ALWAYS_ON` are UNVERIFIABLE-FROM-LIVE. SELinux-enforcing containment is CONFIRMED for Y175 (runtime Enforcing).

CVE-2024-53150/-53197 are part of the USB exploitation chain from Cellebrite (external: CISA KEV, April 2025). On all builds, SELinux enforcing restricts USB driver access to authorized domains. CVE-2023-2163 additionally needs `CAP_BPF`. CVE-2024-1086 is not applicable (`CONFIG_NF_TABLES` is not compiled in).

---

## Attack Surface Analysis

### IGMAuthService — `protectionLevel=normal` auth-token exposure

A static RE of decompiled Y181 APKs shows that `IGMAuthService` (host `com.gm.authtoken`, uid `system`) gates `getAuthTokenByUserID`/`setAuthTokenByUserID`/`removeAccount`/`getGuestAccountToken`. Three custom permissions (`gm.permission.authentication.{ID|CLIENT|USER}`) shipped `protectionLevel=normal` guard these calls. The system auto-grants these permissions at install to any app that declares them. It uses no signature match and no prompt. `dumpsys package permissions` confirms this live. For the full ranked findings (incl. the `com.gm.vehicle.permission.READ_*` family, a cluster/HUD display-injection surface, and two FSA UDP/multicast bugs), see [`AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`](../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md).

- `[C]` live-Y175 2026-10-05: all three permissions are `protectionLevel=normal`. Owner `com.gm.authtoken` runs as system (PID 2139). `gm_auth`/`gmBOAgent` binders are registered. The 59-member `com.gm.vehicle.permission.READ_*` normal-permission family (18 `READ_*` vehicle twins of `*_PROTECTED` sig|priv perms) is live-CONFIRMED.
- `[C]` Y181.3.2-ref 2026-10-06 (live on-device product CIL, root, Enforcing): `product_sepolicy.cil:586` is verbatim `(allow untrusted_app gm_authToken_service (service_manager (find)))`. L583-588 grant the same `find` to `untrusted_app_all`/`ephemeral_app`/`mediaprovider`/`untrusted_app`/`untrusted_app_27`/`untrusted_app_25`, plus `graphic_dump`/`platform_app`/`priv_app`/`system_app`. Both `gm_auth` and `gmBOAgent` are labeled `gm_authToken_service` and registered live. The `authtokens` DB (`/data/gmauth/gmtokens.db`) is `-rw-rw---- system:system`, MAC-gated to `system_app`.

DAC and MAC block direct file-read exfil by `untrusted_app`. The exposure is the Binder path. `untrusted_app` can `find` the service. The three `gm.permission.authentication.*` gates are `prot=normal`. As a result, `getAuthTokenByUserID` is reachable without a DB read. Y175 remains inferred only (no bootable Y175 policy).

### GMWlanService — SoftAP credential exposure, SELinux-only gate

`com.gm.server.wlanservice` (`gm.wifi.IGMWlanService`, registered on Y175/Y177/Y181) exposes `getWifiApConfiguration()` (head-unit SoftAP SSID + passphrase) with no application-level permission or uid/pid check:
- `DomainService.publishBinderService`→`ServiceManager.addService(name, service, false)` uses no permission string.
- `GMWlanServiceBinder` does not override `onTransact`.
- `GMWlanServiceImpl.getWifiApConfiguration()` returns the config with zero guard.

A package-wide grep for `enforceCall*|checkPermission|getCallingUid|getCallingPid|SecurityException|onTransact` returns nothing. (Stock `WifiManager.getSoftApConfiguration()` is signature-gated.)

- The only barrier is SELinux `service_manager:find`. The service is labeled base type `gm_domain_service`. `untrusted_app` is granted `find` only on the sibling `gm_domain_service_nav`, never on the base type (`gm_domain_service` carries a neverallow on `add`). SELinux blocks a plain sideloaded app.
- Residual: `priv_app`/`platform_app` are granted `find` on the base type. The server checks nothing. Any privileged/preinstalled app (not necessarily GM-signed) reads the SoftAP passphrase with no permission. This is confirmed on a booted Y181.3.2 image (`/system/priv-app/DelayedWKSApp/DelayedWKSApp.apk`, zero `getCallingUid`/`enforce*`/`check*Permission`/`clearCallingIdentity` in the chain, versus ~300 uses elsewhere in the APK).
- `[C]` live-Y175 2026-10-05 (`W213E-Y175.5.2-SIHM22B`, SoftAP `benchd89` up): a PoC installed as a genuine `untrusted_app` produced the predicted denial: `avc: denied { find } for … name=com.gm.server.wlanservice scontext=u:r:untrusted_app:s0:… tcontext=u:object_r:gm_domain_service:s0 tclass=service_manager permissive=0`. `ServiceManager.getService` returned null. `WifiManager.getSoftApConfiguration()` returned null to the unprivileged caller despite an active AP. The `priv_app` residual path was not exercised on-device.
- adb-grant angle: every relevant credential permission is signature-tier. None is grantable via `adb shell pm grant` (`SecurityException: … is not a changeable permission type` for `OVERRIDE_WIFI_CONFIG`, `NETWORK_SETTINGS`, `READ_WIFI_CREDENTIAL`, `LOCAL_MAC_ADDRESS`, `NETWORK_SETUP_WIZARD`). Only `ACCESS_FINE_LOCATION`/`COARSE` are adb-grantable. With location, a 3P app reads only scan-result channel/frequency/BSSID, not the passphrase.
- The reference image for the server-body confirmation is Y181.3.2. The Y175 server body is formally uninspected (identical interface descriptor + transaction map inferred). Bench PoC `~/gm_wlan_poc` (log tag `GMWLAN_POC`).

### RemoteReflash / UpdateService install path

For `RemoteReflash` (FSA `9012`), Android is the client that dials telematics `.102`. It is not a server.

- Inbound events dispatch to `IRemoteReflashServiceEvents`, unsubscribed system-wide (6 apps incl. `CriticalWKSApp`/`GMTCPS`).
- The missing permission check in `UpdateServiceImplGB.install()` is reachable only from `priv_app`/`platform_app`/`carservice_app` (SELinux `gm_domain_service` `find`). It is not reachable from `untrusted_app`/shell.
- The caller's IPC `PackageDetails` is never consumed. The pipeline accepts only an internal `Package` via `retrievePackageFromMessage()`.
- `InstallRunner.install(pkg)` uses the vehicle's own staged package.
- Effect: this forces or prematurely triggers an already-staged update (consent-bypass/DoS). It does not substitute attacker content.
- `.102` is IP-pinned with no TLS pinning.
- L2/L3 spoofing is a bench-open item.
- Rollback stays hardware-enforced (GHS misc-partition counter).
- `DevCaloverrideInstaller` (containerType 2) skips signature verification. Its only trigger (`USBUpdateSource$1.onUSBMounted`) requires physical USB media. It selects type 2 only on non-`user` builds.
- The tested Y175 is `user`. Y181's notifier and other entry points remain to be verified.

Full trace: [`ota_update_stack.md`](ota_update_stack.md), [`ota_programming_roles.md`](ota_programming_roles.md#caldef-evidence-for-the-orchestration-role), [`AE_RESEARCH_HANDOFF.md`](../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md#where-the-facts-live-now-pointers-only).

### gmsystemui capability gating — locked-radio verdict

A stock locked radio has AVB, enforcing SELinux, no root, and no bootloader unlock. No non-calibration, non-root lever to remove or hide the CardView panel. There is also no such lever to grant native Cinemo CarPlay the whitelisted/immersive capability. Both gates are hardcoded Java: a calibration-value branch and a hardcoded class-name allow-list. Neither has a resource/RRO, system-property, or Settings-key fallback in the decompiled path. Every lever that could reach that code (RRO install, `setprop`, Settings write) requires `CHANGE_OVERLAY_PACKAGES`/system/root privilege, which AVB, the locked bootloader, and enforced SELinux all deny.

On the emulator (root available), the working lever is a direct `CalSets.db` write or a root-required runtime hook. Detail: [`gmsystemui_app_gating.md`](gmsystemui_app_gating.md#verdict-summary).

### Network services

| Bind Address | Port | Notes |
|--------------|------|-------|
| `0.0.0.0` | 6363 | AVB audio daemon, init-owned text IPC bus; arbitrary input → `"ERROR"` |
| `0.0.0.0` | 7000 | AirPlay/AirTunes-class CarPlay audio bridge |
| `0.0.0.0` | 49156 | `diagnosticsd` root UDS-over-TCP bridge — full caps, no seccomp, app-layer UDS trust only (no OS peer check), `$27` SecurityAccess gate above |

- `[C]` live-Y175 2026-10-05 (`evidence/enumeration/Y175/raw/open_ports.txt`): all three listeners are CONFIRMED wildcard `0.0.0.0` LISTEN (7000 also `[::]`). The uid attribution (6363 `audioserver`/`pulseaudio`, 49156 root `gm_diagnosticsd` PID 590, 7000 `u10_system`) comes from process correlation (`processes.txt`), not the socket table's own uid column. The "br0-scoped"/"AirPlay 320.17.8" identity is UNVERIFIABLE-FROM-LIVE. The bind is wildcard.

### Host firewall & network segmentation

The authoritative ruleset is `/system/etc/iptables.rules` (Y181, applied at boot via `iptables-restore` under `netd`). It is present in Y181 capture `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/iptables_rules_file.txt`, SHA-256 `edab15097ad6e55895ca28a2774e67dd3393c2ff333a4485ed16105f13559a13` (matches the live Y181.3.2 `iptables-save`). Y175's ruleset file is not in the artifact set. Y175 statements rest on live sockets plus behavioral tests (byte-identity in [Unverified](#unverified)).

- The SoftAP client firewall does NOT confine a local on-device app. The `INPUT` default policy is `DROP`, but `-A INPUT -i lo -j ACCEPT` (`:6`) accepts all local-origin traffic. The `-i br0` allowlist (`:37-48`) governs only external-SoftAP-client ingress. Live-proven on Y175: 6363 and root `diagnosticsd` 49156 (both wildcard-bound, neither in the br0 allowlist) are reachable locally yet filtered from an external client.
- There is no `uid-owner`/`gid-owner` egress gate. The only `-m owner` rule is a uid-1029 bandwidth-accounting exemption, not access control. The `OUTPUT` policy is `ACCEPT`. `fw_OUTPUT`/`oem_out` are empty. As a result, any uid incl. `untrusted_app` (group `inet`) can originate TCP/UDP onto vlan4/vlan5 toward ECU IPs (e.g. `192.168.1.112`, `172.16.4.107`). Replies return via `RELATED,ESTABLISHED`.
- The SoftAP (`br0`) ingress allowlist is: tcp 53/7000/5000/5001/6030/30515, udp 5020/6000/6003/6011/53, DHCP 67. `[C]` RESOLVED live-Y175 2026-10-06 (active wireless CarPlay): from a Mac on `benchd89` br0, only 53+7000 were reachable (nmap). Wireless CarPlay runs on `wlan1` over IPv6 link-local, a separate AP. The external br0 surface on Y175 is DNS(53)+7000 only.
- VLAN INPUT (default DROP) is a per-flow allowlist keyed on source-ECU-IP → the VLAN IP of the radio + dport. On vlan5, `.100` accepts from `.102/.104/.106/.109/.112` plus SOME/IP-SD multicast. On vlan4, `.100` accepts from `.112`→53/443/49156 and from `.107`→49156.
- FORWARD is effectively DROP. The rules file states `ACCEPT`, but `tetherctrl_FORWARD -j DROP` applies in practice. IPv6 `FORWARD` is also `DROP`. As a result, the firewall does NOT route an external SoftAP client onto the automotive VLANs.
- ADB port-relocation (confirmed live via the Bus 2 direct-T1 tap, 2026-11-13): every `INPUT` ACCEPT rule matches only `(source IP, dest port)`, not process identity. ADB was relocated onto an allow-listed-but-unbound `(IP, port)` pair (port 9040) of a different GM service, posed as source `.104`. The firewall passed the relocated traffic. `adb tcpip 5555` succeeds over USB and binds `[::]:5555`. Inbound TCP/5555 stays firewalled (DROP) on both the Bus 2 tap and a second tap on spare pins (X11 1/2). An exhaustive sweep of all 253 source IPs × TCP 1-65535 on vlan4/vlan5 found exactly three reachable services:
  - `.100:9016` (NetworkAccessManager, from `.102`/`.112`)
  - `.100:9002` (RemoteModuleHMI, from `.106`/`.109`/`.112`)
  - `172.16.4.100:49156` (diagnosticsd, from `.107`/`.112`)

  Canonical source: `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` §9.1-§9.3, §7.1-§7.2 (external archive, not in repo), via [`vehicle_network.md`](vehicle_network.md#open-items).

Net result for "can a third-party app reach the VLANs": SELinux and service binds gate an on-device 3P app, not the SoftAP firewall. The host firewall imposes no uid restriction on egress. As a result, an on-device app can originate traffic to ECU IPs on the VLANs while in-vehicle. The bench has no ECUs to answer it. An external SoftAP client cannot (FORWARD drop). The firewall is port-keyed, not process-keyed. Therefore ADB can move onto any allow-listed-but-idle port. See [`../hardware/connectors.md`] for the ADB/USB physical side.

<a name="can--uds-diagnostic-services"></a>
### CAN / UDS diagnostic services — pointer only

The `$10/$22/$27/$2E/$31/$34/$36/$37` UDS service-ID table and the CSM (`0x80`)/CGM (`0x45`) CAN address assignments are in [`vehicle_config.md`](vehicle_config.md#uds-diagnostic-services-used-by-dps) and [`vehicle_network.md`](vehicle_network.md). These services are reachable over CAN/DPS (`../evidence/dps-logs/`) and over Ethernet via the root `diagnosticsd` on `:49156` (GM Ethernet diag address `0x0084`, 8-byte header).
- `[C]` live-Y175 2026-10-05: UNVERIFIABLE-FROM-LIVE. The UDS service IDs, seed/key, and CAN addresses are off-SoC (CAN/DoIP), not probed in a disk-only shell capture. Only the Ethernet transport endpoint is observable: `diagnosticsd` on `0.0.0.0:49156` (root) is live. `gm.obd.IOBDService` and `gm.diagnostics_service.IDiagnosticsService` binders are registered (services.txt #63/#60).

Related shell-side surface: [`SHELL_ACCESS_ESCALATION_Jun2026.md`](../research/security/SHELL_ACCESS_ESCALATION_Jun2026.md). OTA/signing gate: [`ota_update_stack.md`](ota_update_stack.md).

---

## SELinux Denial Analysis (Y181)

Captured `avc` lines are all `permissive=0` (repo `evidence/enumeration/Y175/raw/logcat.txt`: 5 lines, shell `getattr`/`search` on `metadata_file`/`linkerconfig_file`/`mnt_vendor_file`). The present artifact set cannot reproduce the per-capture denial counts and cluster breakdowns:
- 462 for the Y181 logcat window.
- 179 for Y175 2026-10-05, with dominant tuples and the GMWlanService/`oem_unlock_prop`/`gm_carplay` security-relevant set.
- 2347 for Y181.3.2 2026-11-12, over 29 boots, 116 tuples.

These counts are in [Unverified](#unverified). [GMWlanService](#gmwlanservice--softap-credential-exposure-selinux-only-gate) separately live-proves the GMWlanService `untrusted_app→gm_domain_service:service_manager find` denial.

---

## Open conflicts

There are none that are both (a) a genuine two-source disagreement and (b) owned by this document's charter. The master cross-doc conflict items belong to `vehicle_network.md`/`boot_chain.md`/`firmware_versions.md`/`../hardware/specs.md`/`gminfo3.7_tech_specs.md`:
- gateway `0x45`=CGM identity
- super-partition size/static-A-B
- FSA discovery port
- `.107`/`.112` identity
- IPC version
- cal-group count
- GPU boost clock

The "SELinux enforcing on all builds" (this doc) versus the permissive real-kernel emulator (`emulator.md`) is a scope difference (stock firmware versus a deliberately-permissive emulator build). It is not a disagreement about the same object.

---

## GHS INTEGRITY CVEs and public security research

Five CVEs are publicly assigned against GHS INTEGRITY RTOS 5.0.4, all in Interpeak networking components — CVE-2019-7711 through CVE-2019-7715 (external: opencve/NVD). No CVE is assigned to GHS INTEGRITY IoT or any automotive INTEGRITY variant. No published independent adversarial evaluation of GHS INTEGRITY IoT was located. Whether the Interpeak networking components targeted by those CVEs are present in this automotive build is unverified (see Unverified). For the full CVE table, see [`GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md` §6](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#known-cves-and-public-security-research-online-research-2026-11-21). For the cataloged GHS attack surfaces (IPC channels, A/B metadata, Keymaster IPC, `/dev/ghs/snapshot-dbg`), see [`GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md` §11](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md).

---

## Unverified

- The entry address and size of the VIP validation body in the Y175 and Y177 VIP_APP images are unverified.
  - Needs: Ghidra/RH850 disassembly of those images (only Y181 `dbdbb9da` is disassembled).
- Y181→Y177 downgrade behavioral result: partitions write, GHS rejects the older image at boot, or A/B fallback reverts the slot.
  - Y181→Y181 reinstall succeeds.
  - Needs: the bench recovery/update_engine log of the failed downgrade.
- Whether this build's GHS image contains the Interpeak networking components targeted by CVE-2019-7711..7715 is unverified.
  - Needs: component/version identification in the extracted GHS image. CVEs are external OSINT. No firmware confirmation exists.
- iptables.rules byte-identity on Y175 is unverified. The Y175 ruleset file is not in the artifact set. Y175 firewall statements rest on live sockets plus behavioral tests.
  - Needs: a Y175 root `iptables-save` to confirm byte-identity with Y181 SHA-256 `edab15097ad6e55895ca28a2774e67dd3393c2ff333a4485ed16105f13559a13`.
- SELinux `avc: denied` per-capture counts and cluster breakdowns:
  - Y181 logcat window: 462; CBC/RVC/SXM clusters, no USB/CarPlay.
  - Y175 2026-10-05: 179; dominant tuples `system_suspend→sysfs:dir read` 43, `system_server→shell:unix_stream_socket getopt` 13, `system_server→fs_bpf_tethering:dir search` 12, plus the GMWlanService/`oem_unlock_prop`/`gm_carplay` set.
  - Y181.3.2 2026-11-12: events stream 2347 over 29 boots, 116 tuples.
  - Needs: the respective full logcat-window / `/cache` boot-log capture files (the present repo `evidence/enumeration/Y175/raw/logcat.txt` carries 5 avc lines).
