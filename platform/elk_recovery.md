# ELK and Recovery

**Scope:** this document covers alternative boot targets of the GM Info 3.7 (gminfo37, Apollo
Lake A3960) radio. It covers:
- Intel ELK (kernelflinger) and its automatic selection
- ELK lock state, Boot Guard, and TXE forensic depth
- Android recovery and recovery-fastbootd
- the "return to dealer" recovery path
- the native-Linux RAM-boot probe images (`4.19.283-*`, `7.3.5-probe-stable02`), with their
  hardware-coverage, T1 Ethernet, Wi-Fi, and eMMC-readback results

**Not here:**
- normal boot phases, AVB flow, and BCB structs ([boot_chain.md](boot_chain.md))
- the partition map ([partitions_storage.md](partitions_storage.md))
- the update engine and normal-AAOS `gm_usb_*` flag semantics ([ota_update_stack.md](ota_update_stack.md))

The recovery USB trigger-file table is in §5 here.

**Evidence legend:** `[C]` confirmed live or from binary; `[read]` / `[inferred]` as marked; `[U]` unverified/unknown; `[X]` external source. Dates are `YYYY-MM-DD`. Per-claim tags and dates are authoritative over surrounding prose. The long-form evidence and build provenance live in `../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` (cited per section below).

**Related:** [boot_chain.md](boot_chain.md) · [security.md](security.md) · [hardware_specs.md](../hardware/specs.md) · [ethernet_networking.md](ethernet_networking.md) · [can_bench_experiments.md](can_bench_experiments.md) · [can_network.md](can_network.md) · [ota_update_stack.md](ota_update_stack.md) · [emulator.md](emulator.md)

---

## 1. Boot modes and execution boundary

GHS selects boot modes via BCB (Boot Control Block) or external triggers (BCB structs: [boot_chain.md](boot_chain.md)).

| Mode | Trigger | Description |
|------|---------|-------------|
| 1. Normal A/B | Default | Standard A/B verified boot into Android |
| 2. Recovery | BCB `boot-recovery` | Recovery mode (no separate recovery partition; uses boot image) |
| 3. See-Dealer | BCB `boot-see-dealer` | Service-required screen, directs user to dealer |
| 4. ELK | GHS lifecycle recovery target | Fallback boot target for diagnostics/recovery |
| 5. Diagnostic | Service tool | Factory/dealer diagnostic mode |

**Recovery fastbootd is separate from ELK** (verified 2026-11-12): Y181B recovery recognizes
`boot-fastboot` / `--fastboot`, sets `sys.usb.config=fastboot`, and enters a persistent wait.
This establishes a protocol mode, not a developer build or root shell. [Code and init rules](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#231-recovery-fastbootd-path-verified-2026-11-12).

**Execution boundary (2026-11-12, extended 2026-11-17):**
- The VMM maps both `boot-recovery` and `boot-see-dealer` into the Linux/Android guest recovery
  flag. So ordinary recovery, dealer UI, and recovery-fastbootd are not three
  bare-metal environments.
- Traces cover the reciprocal lifecycle/OTA IPC and HECI request of ELK. The ACPI driver
  binding of lifecycle works as follows: its callback disables interrupts, flushes caches,
  synchronizes four CPUs, writes the power-control port, and halts. This is a platform
  power-state transition, not just a guest selection.
- 2026-11-17: the next boot exposes Intel ELK. USB Fastboot returned `kernelflinger-07.02-userdebug`
  after the CAN F000/8180 request (see §2). A native Probe06 test reproduced the stock HECI
  selector-2 command through MEI. The test received CSE success `20870000`. It then used Linux
  `reboot -f` to return directly to ELK without an AAOS boot. GHS residency during ELK execution
  remains unproven.
- ELK reports `unlocked=yes` across an AAOS round trip while AAOS reports locked/green. This
  does not establish disabled normal GHS verification or a globally unlocked SoC. The
  `secure=no` variable of upstream Kernelflinger is fixed. It is not a hardware secure-boot
  measurement.
- Later 2026-11-17: custom Linux kernel/initramfs execution through ELK RAM download/boot was
  confirmed by its distinct USB identity, serial shell, and NCM/SSH access. It exposes native
  HS400 eMMC as `mmcblk1`, with user and boot regions readable with no mount step. Panel
  initialization and explicit display-mode work then enabled the native framebuffer and Linux
  console (see `../video/display_subsystem.md`). None of this establishes persistent
  flash-write permission or disables normal GHS AVB checks.
- [Instruction-level evidence and limits](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#233-recovery-execution-boundary-and-mode-selection-verified-2026-11-12).

---

## 2. Intel ELK (kernelflinger)

### 2.1 Identity and entry

- SOC_ABL is kernelflinger ("ELK"). It is a 32-bit x86 ELF at container offset `0x301288`, with
  a dedicated `.oemkeys` AVB keystore [C 2026-10-08, binary SOC_ABL 85738845, SOC_VBMETA
  86331644]. ELK is not "Emergency Linux Kernel" (see [security.md](security.md) for the
  trust-layer table).
- **Entry via VIP-mediated CAN request (2026-11-17):** a distinct CAN F000/8180 request, with a
  temporary and restored application-security RAM gate, entered Intel ELK. USB identified
  `titan_gm_my22` at `8087:09EF`, and the bootloader returned `kernelflinger-07.02-userdebug`.
  This is separate from the Android fastbootd observations at `8087:4EE0` (§4). See [ELK analysis](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#vip-elk-control-selector-and-gwm-comparison-2026-11-15).
  ELK and AAOS ADB use the same VID:PID `8087:09EF`. The USB interface class identifies each
  one: ELK fastboot is `FF/42/03`, and AAOS ADB is `FF/42/01`. One ELK→AAOS→ELK round trip
  showed both classes.
- **Reconfirmed over CAN 2026-12-02 (pibench bench, `can0_elk.py --enter`) [C]:** the full gated
  sequence drove the SoC into ELK. The sequence was:
  - TesterPresent `3E00`→`7E00`
  - extended session `1003`→`5003006401F4`
  - SecurityAccess `270D`→`670D`+31×FF, then `270E`+12×00→`670E` (granted)
  - VIP gate `0xFEBD0CF8` saved `00000000`→written `01000000`→restored
  - routine `3101 F000 818003`→`7101 F000 818003` (accepted)

  USB `8087:09EF` `titan_gm_my22` (Manufacturer HARMAN, serial `CJUD4R243a5edf`) enumerated about
  3 s after the routine. It showed **interface class FF/42/03** (ELK fastboot, not FF/42/01 AAOS
  ADB). The check `can0_elk.py --probe` confirmed `elk_present:true`. ELK self-cleared via an
  idle-timeout reboot after about 101 s (enumerated→disconnected), and returned the SoC toward
  AAOS. No flash, erase, or partition write occurred. The test restored the gate write. This
  establishes the SecurityAccess-gated CAN `F000/8180` path as a bench-confirmed ELK-entry
  route, not MEI/HECI only. Scope: this is loader entry over CAN. It does not establish
  persistence, write permission, or that the bare (ungated) routines below work.
- **Direct-CAN control attempts** are owned by [can_bench_experiments.md](can_bench_experiments.md)
  (source: CN L129-145):
  - extended session / profile01 granted
  - `2F818003` -> `7F2F31`
  - `AE818003` -> `7FAE11`
  - no ELK boot established
  - 8180 absent from the 221-entry CAN DCM identifier table
  - none of the 39 I/O-control callbacks selects the ELK callback
  - no RAM-write test performed

  These bare `2F`/`AE` routines are distinct from the SecurityAccess-gated `3101 F000 818003`
  routine that did enter ELK (preceding bullet, reconfirmed 2026-12-02). Do not conflate them.
  The working path first writes the `0xFEBD0CF8` RAM gate under a granted `270D`/`270E` session.
- ELK reports unlock eligibility separately from lock state: [consolidated source §2.3.2-§2.3.3](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#232-elk-unlock-eligibility-is-a-separate-gate-verified-2026-11-12).
  There is no demonstrated unlock procedure on the locked production unit.

### 2.2 Observed state (2026-11-17, ELK via CAN)
- Initial repeated queries and an owner-requested unlock invocation timed out.
- After a USB-device reset and a raw libusb client, ELK reported `unlocked:yes`, `secure:no`,
  and positive unlock eligibility. Whether this state predated the unlock attempt is
  unverified.
- An ELK -> AAOS -> ELK round trip retained ELK `unlocked=yes`, while AAOS reported
  `verifiedbootstate=green`, `flash.locked=1`, `vbmeta.device_state=locked`,
  `oem_unlock_allowed=0`.
- Cold-power persistence and any change to actual verification enforcement are unverified.
  These state queries do not validate partition read/write operations.
- The custom RAM boot also receives a green value on the verified-boot command line, so that
  value alone does not authenticate the RAM image.

### 2.3 Lock-state backend and Boot Guard (per firmware revision)

**SOC_ABL 85738845 [C 2026-10-08, avbtool/binary]:**
- **F1: lock-state backend (CONFIRMED-FROM-BINARY).** The function `read_device_state_efi()`
  reads the device lock state from the UEFI NV variable **`OEMLock`** (GUID
  `1ac80a82-4f0c-456b-9a99-debeb431fcc1`). `USE_TPM` was NOT compiled: the 1 MB module has zero
  TPM2 NV-index constants or TPM2 calls. So the lock bit is **not fTPM/TPM2-backed and not
  RPMB**. The `ABL.rpmb=` string is only an androidboot cmdline token, not the lock store. The
  ordinary successful `OEMLock` read uses bit 0 (`0x01`), but this is not the complete state
  predicate: gated missing-state/provisioning fallbacks also exist (2026-11-12; research
  §2.3.2). The static trace does not establish live EFI contents. A secondary
  provisioning-UNLOCKED path exists (`OEMLock` NOT_FOUND + non-virtual boot + life-cycle !=
  ENDUSER). A manufacturing/SKU life-cycle fuse gates this path. It stays LOCKED on a production
  ENDUSER unit. [U] The UEFI varstore that holds `OEMLock` may be SPI-NOR-backed
  (offline-settable) or RPMB-backed (replay-protected). This layer sits below kernelflinger.
  This binary does not resolve it.
- **F2: Boot Guard (verified-capable; enforcement FPF-dependent, [U]).** The IPK (85738845) is
  a full Apollo Lake IFWI. It contains a production-signed OEM Key Manifest (`oem.key`, `$MN2`,
  vendor `0x8086`, RSA-2048). It also contains a production-signed IBB manifest (`IBBP.man`,
  `$MN2`). It contains a Boot Policy (`BPM.met`) with three SHA-256 digests. These digests
  exactly match the real boot-block bytes (IBBL, IBB, ELK/OBB). This is a verified-boot
  construction, so "SOC_ABL ... verified by/with Intel CSE secure boot" / "Hardware enforced"
  wording elsewhere understates capability. But categorical enforcement is not provable.
  Whether a hash mismatch is REJECTED (verified profile) or only measured depends on the Intel
  TXE FPF/OTP fuse state. That state is outside this package (`fitc.cfg` shows build-time
  intent only).
- **Live TXE/FPF status (2026-11-17):** Apollo Lake TXE is not decoded as desktop ME. The live
  MSR `0x13A` read returned `Input/output error`, not zero. In the standard SACM layout:
  - measured/verified flags are bits 5/6
  - bits 2:1 describe TPM type
  - bit 3 describes TPM success

  No such bits were obtained from the failed read. Platform FWSTS6 bit 30 is set. The
  hardware-source `/fpf/intel/SocCfgLock` query returned 1 (platform fuse configuration
  committed/locked). FWSTS3 reports IBB verification done/pass. The exact rejection profile and
  individual key/policy fuse contents are not established. A SPI dump alone does not recover
  the physical FPF fuses. [Live status evidence](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#live-apollo-lake-fusestatus-check--2026-11-17).
- **Corollary:** Boot Guard digests cover CODE (IBBL/IBB/OBB) only, not the UEFI NVRAM
  varstore. A change to the `OEMLock` variable would not break any Boot Guard hash.

**Revision boundary (2026-11-17):** the SOC_ABL 85738845 claims above do not generalize to the
mapped **Y175 ELK executable**. In Y175, lock-state callbacks select physical RPMB or emulation
in `teedata`. They still retain an `OEMLock` error string. Its missing-record provisioning
branch tests lifecycle-query status, not the returned lifecycle boolean. Its non-User unlock
handler continues after an eligibility refusal. The trace demonstrated no persistent unlock and
no change to IBB/GHS policy. [Y175 callback trace](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#y175-elk-lock-state-and-eligibility--callback-trace-2026-11-17).

Keep this distinct from the MEC/ADB certificate and BCM ProtoKey material in
[security.md](security.md). Those mechanisms are not the `OEMLock` boot-lock state.

**Assessment note (2026-09-10, OPEN):** this is the CSM-ownership / AOSP-replacement chain. The
device is locked (`ro.boot.verifiedbootstate=green`, `ro.boot.flash.locked=1`,
`sys.oem_unlock_allowed=0`, dm-verity RO). This is a gate description, not a solved path. Boot
Guard, signature trust, and varstore-backing questions remain owned by
[security.md](security.md).

### 2.4 Automatic selection and ELK startup (2026-11-17)

Static IBB/SMIP tracing gives the ordinary candidate order:

1. eMMC partition 1 (`ghs_isys_a`)
2. eMMC partition 2 (`ghs_isys_b`)
3. SPI ELK
4. partition 5 at offset `0x7D0000`
5. CLI

A returned load/authentication error permits the next candidate. This is evidence for an
automatic SPI-ELK fallback, not a live test with erased or failed GHS partitions. ELK startup
still has storage-initialization dependencies and enters fastboot. Autonomous storage boot of
Probe and recovery from completely erased eMMC remain [U]. [Selection trace](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#automatic-selection-and-elk-startup--2026-11-17).

Both kernel.org-based 4.19.283 and Linux `7.3.5-probe-stable02` have executed through ELK RAM
download/boot. The packaged helper of Stable02 initializes the panel automatically. Owner-visible
output, USB shell, and T1 root SSH were verified. This does not prove arbitrary unsigned
normal-storage boot or disabled hardware/IBB verification. The observed eMMC block number
varies across boots (§3.4).

---

## 3. Native Linux RAM boot (probe images)

### 3.1 Build lineage (all RAM-only, loaded through ELK download/boot)

| Image | Kernel | What was established | Source |
|---|---|---|---|
| probe03 | (4.19 tree; `CONFIG_IGB` disabled) | PCI `8086:157c` enumerated without driver; `igb.ko` and BCM4359 `brcmutil`/`brcmfmac` loaded as modules without reboot; Wi-Fi transfer succeeded | NET L97-186 |
| probe04 | `4.19.283-elk-linux-probe+` | packaged `igb.ko`, VLAN 5, Dropbear SSH as uid 0; no image rebuild, reboot or persistent radio-storage write was needed | NET L124-131 |
| upstream-probe01 | `4.19.283-upstream-probe01` (kernel.org-based, igb built in) | T1 SSH uid 0; no host network configuration or persistent radio storage changed | NET L133-141 |
| probe05 | (read-only inventory while probe06 was built) | subsystem inventory (§3.5) | HW L65-87 |
| probe06 | (build with embedded stock IPU firmware) | IPU video nodes appear (§3.6); stock regulatory DB rejected by kernel | HW L89-94 |
| stable02 | `7.3.5-probe-stable02` | automatic 2400x960 panel, USB ACM shell, igb/VLAN-5 root SSH, MEI presence, native eMMC read; upstream signed regulatory DB embedded; host configuration unchanged | NET L143-156, HW L46-63, SEC L119-124 |

Build provenance and image hashes: [boot analysis](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md); [stable02 record](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#linux-735-stable02--verified-2026-11-17).

**Stable02 runtime options:** `CONFIG_MODVERSIONS=n`, `CONFIG_MODULE_SIG=n`, `CONFIG_DEVMEM=y`,
`iomem=relaxed`; `/dev/mem` presence verified. These choices neither rewrite fuses nor
establish disabled IBB/GHS authentication or unsigned normal-storage boot.

### 3.2 T1 Ethernet test procedure and results

Procedure notes:
- This procedure is volatile. Repeat it after every RAM-image reboot.
- The driver, IP, and listener setup are not persisted.
- No persistent radio storage is written.

Steps:
1. Load `igb.ko` (built against the running kernel output and symbol versions). This reports
   unsigned-module taint, not a load rejection. Or use a kernel with igb built in.
2. Raise `eth0` (PCI `8086:157c`, Intel I210 flashless SerDes, in the standard `igb` ID table).
3. Create `vlan5` (802.1Q ID 5) on `eth0`.
4. Assign a volatile address from the bench T1 subnet. This subnet is isolated and already
   exists (`<RADIO_T1_IP>/24`; host `<HOST_T1_IP>`). The Mac already had VLAN 5 on its T1
   adapter, so this needed no host change.
5. Install the public key of the Mac in RAM. Generate a RAM-only Dropbear host key.
6. Start a password-disabled Dropbear listener bound to the T1 address.
7. Bind the host SSH client to its T1 source address. The host key changes on every fresh RAM
   boot.

Results:

| Test | Result |
|---|---|
| Carrier | 1000 Mb/s on the internal uplink; Mac physical adapter negotiated 100baseTX full-duplex |
| probe03 ping | 3 replies, 0 loss, 0.887-1.265 ms |
| probe04 ping | 2 replies, 0 loss, 0.905-1.214 ms; `id` uid/gid 0 |
| upstream-probe01 | SSH login returned UID 0 and the new kernel release |
| stable02 | USB shell and T1 SSH both report `7.3.5-probe-stable02`, UID 0 |
| 64 MiB raw eMMC read over T1 | 3.98 MiB/s including connection overhead; SHA256 `d535d439f96a44419320f3dd85b185a3b386c69b29d46b662a4304ab510af578`, matching the independently checked USB sample |

T1 readback functionality and sample integrity are established. Long-duration reliability is
not established. The path is slower than USB NCM (approximately 27-31 MiB/s), because the internal gigabit
carrier does not make the external 100 Mb/s path gigabit. The existing USB shell/SSH stayed
available. Runtime addresses and keys are intentionally omitted. For T1/VLAN 5 addressing
context, see [ethernet_networking.md](ethernet_networking.md).

### 3.3 Wi-Fi test (BCM4359, probe03)

- PCI `14e4:43ef` = BCM4359. The probe kernel has no bound driver for it. Matching `brcmutil`
  and PCIe/MSGBUF `brcmfmac` modules were built against the running kernel output and loaded
  without a reboot.
- The stock Y175 Wi-Fi HAL explicitly selects `nvram_pcie_4359_cwm_76.cal`. Its firmware, CLM
  blob, and that board calibration were staged in the RAM filesystem under the filenames
  brcmfmac requests. Without the NVRAM file, the result was `FW failed to initialize`. A reload
  with the file created `wlan0` and initialized the stock firmware.
- Alpine v3.22 x86_64 `iw` and `wpa_supplicant` (with runtime libraries) provided scan and
  association. The user-authorized home WLAN was visible at 5200 MHz (~-48 dBm RSSI; 2.4 GHz
  ~-71 dBm). WPA2 association on 5200 MHz and DHCP succeeded. Credentials and addresses were
  volatile and are omitted. Public-key-only SSH reached the Mac on its wired LAN connection.
- 64 MiB eMMC read: 27.86 MiB/s. This rate includes SSH setup. SHA256
  `d535d439f96a44419320f3dd85b185a3b386c69b29d46b662a4304ab510af578` matches the USB sample.
  Post-transfer RSSI was -47 dBm, with zero transmit failures.
- 512 MiB read: 31.16 MiB/s. This matched an independent source reread SHA256
  `fe5a0b7347b8e5ac9634123e79dc9a3726a1be2633cbaa2e773b47f77be61ff2`. This is not yet proof of
  full-image transfer reliability. The eMMC stayed read-only and unmounted. No peer-to-peer
  Wi-Fi link was needed or tested.
- **Stable02 Wi-Fi:** the upstream signed regulatory database is embedded and packaged in the
  initramfs, and signature enforcement is retained. Missing or invalid regulatory-database
  messages no longer occur. BCM4359 still completes firmware startup around 62.9 s and then
  exposes `wlan0` (a separate startup delay remains). No stable02 association or throughput
  measurement is claimed.

### 3.4 eMMC identity and readback

- eMMC is on PCI `00:1c.0`. Its name changed between `mmcblk2` and `mmcblk1` across the two
  7.3.5 boots. Identify the physical device before you use a block-device path. (ELK RAM boot
  also reported HS400 eMMC as `mmcblk1`.)
- Probe05:
  - 124,993,536 user sectors
  - 26 partitions
  - boot0/boot1: each 65,280 sectors, read-only
  - no block-device mounts
- The first 1 MiB hash matched the saved backup (stable02). No block filesystem was mounted,
  and no flash was written.
- The first 4096-byte sample SHA256
  `f9285861c75b06d2d3838ef0638f4ab90eb3e85cadec25c3f68e67e7aedfe0ac` matched the verified saved
  dump. This is not a second whole-device verification.
- Sample hashes:
  - 64 MiB sample SHA256 `d535d439f96a44419320f3dd85b185a3b386c69b29d46b662a4304ab510af578`
    (matched over USB, T1, and Wi-Fi)
  - 512 MiB sample SHA256 `fe5a0b7347b8e5ac9634123e79dc9a3726a1be2633cbaa2e773b47f77be61ff2`
- Boot0 and boot1 copies matched independent source hashes. A full user-area image Wi-Fi read
  completed all 63,996,690,432 bytes and matched the independent source/file SHA256 (full hash:
  [partitions_storage.md](partitions_storage.md) full-user-area row).
- The RPMB counter read succeeded. The first RPMB data read timed out, and no RPMB dump is
  verified. RPMB was not retried in the probe05 pass.
- These are Linux readback results, not proof of ELK flash-write permission.

### 3.5 Hardware coverage (probe05 inventory; stable02 notes)

The probe05 read-only inspection covered PCI/platform bindings, I2C clients, USB host/gadget,
DRM, input, ALSA, block devices, UARTs, SPI, GPIO, thermal, RTC, network, and kernel failures.
Enumeration is distinguished from functional testing. No blind I2C scan, GPIO toggle, device
rebind, storage write, or camera/audio stream was performed. The running display and T1
shell were preserved.

| Subsystem | Observed result | Limit / next requirement |
|---|---|---|
| CPU/RAM | Atom A3960, four cores; MemTotal 5,963,784 KiB, about 5,766,976 KiB available; no swap; intel_pstate performance, 800-2400 MHz limits | Frequency limits are driver-reported, not a sustained-load measurement |
| GPU/display | i915 8086:5a84; CRTC50 -> framebuffer106; HDMI-A-1/connector90, 2400x960@60, 153.98 MHz; physical console confirmed | Forced connector status alone is not detection evidence; serializer link and owner observation establish output |
| Display link/touch | Serializer register 5A = CD; maXTouch 16-bit-address reads begin `a4 3e 10 aa 21 40`; reset GPIO467 high | Only Power Button/event0 is registered as Linux input; maXTouch evdev/IRQ binding incomplete |
| eMMC | see §3.4 | RPMB not retried |
| T1 Ethernet | Intel I210 8086:157c bound to igb; eth0 and VLAN5 carrier up; root SSH working | End-to-end SSH verified; no new throughput/stress test |
| Wi-Fi | BCM4359 14e4:43ef enumerated, unbound in this boot | Matching modules/firmware included; probe03 transfer success is separate evidence |
| USB | xHCI host, DWC3 ACM/NCM gadget; downstream MCP2200 04d8:00df with CDC-ACM and HID bindings, ttyACM0; gadget ttyGS0 available | USB root shell works; MCP2200 is internal to the radio (see §3.7) |
| Camera capture | Intel IPU4 8086:5a88 probe attempted; missing `ipu4_cpd_b0.bin`, fallback waited from 0.266 s to 62.512 s and failed with -110; no /dev/video* or /dev/media* | IPU firmware-loading failure, not proof of an absent camera. ACPI ADV7481A/B entries are unbound declarations, not proof those chips are populated |
| Audio | HDA/SST-class 8086:5a98 enumerated without a bound PCI driver; ALSA reports no soundcards | Codec/DSP/board routing and driver/firmware unresolved; no audio output test |
| I2C | Eight DesignWare adapters plus three i915 GMBUS adapters and I801 SMBus; active display controller is PCI 00:17.3 / native i2c-10 | Other physical slave population not determined by enumeration |
| SPI/UART | Three SPI masters, no enumerated SPI slaves; four 16550A UARTs, zero recorded TX/RX in the probe05 pass | No arbitrary port opened or transmitted to; VIP/other endpoint assignment not proven |
| GPIO/PWM | Four INT3452 banks (43/47/77/78 lines), pwmchip0; GPIO467 requested/high | Controller availability does not establish every board signal's role |
| Thermal/RTC | acpitz and coretemp, both 33 C at sample; rtc_cmos present | One observation; no clock-setting or thermal stress |
| Other PCI | AHCI 8086:5ae3, three 8086:5a9a/5a9c/5a9e communications functions, and 8086:5aa2 unbound | Unbound does not mean fault: some need firmware, board services, or are unused on this variant |

**Stable02 additions (2026-11-17):** Stable02 testing verified automatic 2400x960 panel output,
USB ACM shell, igb/VLAN-5 root SSH, MEI presence, and native eMMC read. The panel helper uses
`/sys/bus/i2c/devices` and selects the physical controller. It also retains a GPIO-v2 request
for line 33 of the verified 78-line `INT3452:00` bank. Global GPIO467 is an older-kernel
mapping, not a portable number. maXTouch answers proper 16-bit-addressed reads but has no
input-device/IRQ binding. Audio/IPU/decoder integration is incomplete: this build has no
soundcards or video nodes. Auxiliary MMC card-detect/initialization errors are separate from
working eMMC. T1 counters were clean, and sampled temperatures were ~30-31 C (bounded
observations, not stress tests). [Current evidence and limits](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#linux-735-stable02--verified-2026-11-17).

### 3.6 Probe06 follow-up
Embedded stock IPU firmware removed the firmware-request timeout. PID1 began at 0.437303 s,
and 25 video nodes, nine V4L subdevices, and one media device appeared. No camera stream was
captured. Subdevice warnings remain. Probe06 shows the video nodes that were absent in the
probe05 inventory (§3.5). Camera wiring and capture status remain unverified. The kernel
rejected the stock regulatory database (fixed in stable02, §3.3). [Probe06 record](../video/display_subsystem.md#probe06-corrected-build-and-firmware-staging--2026-11-17).

### 3.7 Peripheral notes
- **USB topology (owner-confirmed 2026-11-17):** the only known externally connected radio USB
  port is wired to the host computer for ADB/USB shell. No user-attached USB peripheral
  accounts for MCP2200 `04d8:00df`. Its xHCI-side CDC-ACM/HID enumeration is an internal radio
  device. The DWC3 device/gadget connection to the host is a separate USB role/path.
- MCP2200 `04d8:00df` is an internal radio bridge associated with the SXM serial path (AAOS
  `ttyACM1`, `sxm_device`) and native `ttyACM0`. No SXM traffic was sent or captured. For full
  topology analysis, see [hardware_specs.md](../hardware/specs.md) section 10 (USB), "MCP2200
  topology".
- The native pass did not establish these as operational: Bluetooth, GNSS, AM/FM, SXM,
  external amplifiers, camera feeds, and VIP-side peripherals. Product existence does not imply
  a directly enumerated Linux device.
- Camera deserializer (TI DS90UB954, teardown board) vs SoC Intel IPU4: see
  [hardware_specs.md](../hardware/specs.md) section 7. Population on the running bench board is
  separate from teardown evidence.
- MFi diagnostic access (AAOS `/dev/i2c-2` 0x10; native bus 5 mapping did not acknowledge): see
  [hardware_specs.md](../hardware/specs.md) section 12.
- Native GPU shader rendering, Vulkan device initialization, and VA-API profile availability
  are recorded in probe runs (unverified, with no retained log): see [hardware rendering](../video/hardware_rendering.md#native-linux-gpu-acceleration-probe-runs).

---

## 4. Android fastbootd (userspace fastboot) [C live-Y175 2026-10-06]

This is not Intel ELK. It is reached on the **direct OTG bench line** (no GM receptacle hub):
HSAL-2 -> breakout with a Mac-side CC->GND `Rd` strap -> Mac. X8 is 4-wire, so CC never reaches
the radio. The role switch of the radio is software (`intel_xhci_usb_sw-role-switch` -> XDCI
`OTGD`/`SPPS` ACPI). The VBUS source and role are a register decision, not a sensed pin [FW
`dsdt_a.dsl:1290-1500`]. The Developer-Options USB-debugging toggle enters ADB (owner-confirmed
2026-10-10):
- With ADB off and Mac VBUS present, nothing enumerates.
- With the toggle on, ADB enumerates.
- This rules out VBUS-sense auto-role.

- `adb reboot fastboot` brings up fastbootd (`is-userspace:yes`). It enumerates as USB
  **`8087:4ee0`** (Intel VID + Android fastboot PID). It persists in that mode. A macOS
  `ioreg` watcher recorded it as present for about 1 min 50 s.
- This was the only alternative-boot USB interface observed: `adb reboot bootloader` (ABL),
  `recovery`, `edl`, and `dnx` all stayed USB-dark until the OS returned. This matches older
  hub-path tests. The hub never surfaced fastbootd, but the direct OTG line does.
- A return to the OS (`fastboot reboot`) auto-disables ADB. Re-enable it via Developer
  Options.

Capabilities on the locked unit:

| Probe | Result |
|---|---|
| `getvar all` | succeeds (information disclosure) |
| lock/secure | `unlocked:no`, `secure:yes` (consistent with `flash.locked=1` / `oem_unlock_allowed=0`) |
| `oem device-info`, `partition-type:*`, `oem help` | "Fastboot HAL not found" / "Unable to open fastboot HAL": no vendor command surface, no flashing backend |
| `getvar max-fetch-size` / `fastboot fetch` | FAILED "fetch not supported on user builds" (device-confirmed 2026-10-06) |
| `fastboot boot <valid-header img>` | FAILED (remote: "Download is not allowed on locked devices"); rejected at the download primitive, before AVB applies (device-confirmed 2026-10-06) |
| `fastboot flashing get_unlock_ability` | "Unrecognized command": the `flashing` group is unimplemented (device-confirmed 2026-10-06) |

Since `flash`, `stage`, and `boot` all require download, the only fastbootd capability on this
locked unit is read-only `getvar`. Any image operation first requires defeat of the lock via
the MEC/seed/AVB path.

`getvar all` discloses:
- A/B slots (`slot-count 2`, `current-slot:b`)
- dynamic `super` (0x465000000) with logical `system/vendor/product_{a,b}`
- `boot/vbmeta/bootloader_{a,b}`, `misc`, `metadata`, `data` (0x9C1800000) sizes
- `security-patch-level 2024-05-05`
- fingerprint `W213E-Y175.5.2`
- `version-bootloader 2121-1`
- `first-api-level 29`
- `version-vndk 32`
- `max-download-size` 0x10000000 (256 MB)
- `cpu-abi x86_64`
- `treble-enabled:true`
- `dynamic-partition:true`

(For the super size cross-check, see [partitions_storage.md](partitions_storage.md).)

**Assessment:** fastbootd is a privileged ramdisk/root pre-OS environment that leaks the full
partition/version map. But on a stock locked unit, it is an information-disclosure and staging
surface, not a flashing path. It is locked and has no OEM HAL. Two ADB gates are needed to
reach it. The first is the Developer-Options USB-debugging toggle. This toggle
software-switches the radio to device role via `OTGD`/`SPPS`. The Mac-side CC `Rd` strap only
makes the Mac source VBUS. The second gate is the EEPROM MEC. It is needed to issue `adb reboot
fastboot`. See [`../hardware/connectors.md`](../hardware/connectors.md) section "Bench ADB ...
receptacle MODEL".

---

## 5. Recovery, dealer screen and bench recovery tests

- **Recovery fastbootd entry:** see §1 (`boot-fastboot` / `--fastboot`, `sys.usb.config=fastboot`).
- **Error/dealer screen rendering:** **GHS**, not Android, renders the "return to dealer" and
  recovery screens. GHS has direct display access and draws the backup-camera overlay
  independently of the Android guest (the camera works during an Android reboot).
  `gm_update_engine` stages OTA packages and writes the BCB (`boot-recovery` /
  `--show_return_to_dealer`) to `misc`. GHS does the on-screen rendering. See
  `../hardware/teardown.md` section "GHS as Recovery Architecture".
- **USB trigger files** (Base64 recovery markers, PIT6209 correction, `gm_usb_*` flags): the
  full table is in [boot_chain.md](boot_chain.md#usb-trigger-files). The recovery scanner reads
  them. They do not independently enter recovery.
- **Interpretation of `--show_return_to_dealer` (2026-11-12; read vs inferred):**
  - *Read:* the retained recovery logs (counters 54/55) show `Not get boot-see-dealer
    mode, start normal update process.`. They then show `Dump log to USB` / `Saving log
    completed.`. Normal Android was up afterwards (live `sys.boot_completed=1`, uptime 11 min
    at 13:59 AKST; `moduleinfo` timestamp 13:10:49 AKST).
  - *Inferred:* these entries are the dealer-screen / USB log-export path, not a bricked or
    unflashable state. The wipe-reason boots (47-50: `bcm_replacement`, delayed GM server wipe,
    MasterClear) are separate data-wipe recoveries.
- **Bench verified 2026-11-12:** a deliberate removal of `com.gm.homescreen` for users 0 and 10
  produced incomplete startup. The operator observed automatic dealer/recovery entry after
  three failed attempts. The encoded capture marker then produced the retained USB export.
  Final recovery records show `boot-recovery` plus `--show_return_to_dealer`, not literal BCB
  `boot-see-dealer`. A later export repeats capture with recovery counter 55 vs 54. Rotated
  logs include multiple saves from one recovery run. Do not count rotations as boots.
  [Provenance and startup limits](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#221-y181b-failed-boot-threshold-verified-2026-11-12).
- **Failed-boot threshold / lifecycle** (Y181B threshold 3 at `0x200E2D`): [boot_chain.md](boot_chain.md).
- **Direct-CAN factory-reset attempt (2026-11-17)** and the ELK control candidates: [can_bench_experiments.md](can_bench_experiments.md).
- **MDI2 / post-power-cycle recovery narrative** (NoCalibration, LTZ recovery): diagnostics/bench docs, not here (see ledger).

---

## Open conflicts

- **C1: eMMC block name.** `mmcblk2` vs `mmcblk1` across 7.3.5 boots (HW L48-49). ELK RAM boot reports `mmcblk1` (BC L110). This is treated as per-boot enumeration order. Always identify by PCI `00:1c.0`.
- **C2: Display touch/reset numbering.** GPIO467 (reset, probe05 row; HW L76, L85) vs line 33 of the 78-line `INT3452:00` bank (stable02 helper, HW L54-56). The former is an older-kernel global mapping. Native display controller "native i2c-10" (HW L83) vs AAOS touch on i2c bus 7 @ 0x4B (HW L29/L168, owned by ../hardware/specs.md). Bus numbering differs by kernel. No explicit reconciliation appears in source.
- **C3: Camera.** ACPI ADV7481A/B declarations vs TI DS90UB954 on the teardown board: not reconciled. This is tracked in [hardware/specs.md](../hardware/specs.md#unreconciled-observations) Unreconciled observations item 4.
- **C4: RAM.** Probe05 MemTotal 5,963,784 KiB (HW L74) vs historical MemTotal ~5530 MiB / Y181B E820 5743 MiB (HW L24; owned by ../hardware/specs.md). Different builds, not reconciled. (5,963,784 KiB = ~5824 MiB.)
- **C5: Lock-state backend by revision.** `OEMLock` UEFI NV variable, not RPMB (SOC_ABL 85738845, 2026-10-08) vs physical RPMB or emulation in `teedata` (Y175 ELK, 2026-11-17). Each is scoped to its revision. This is not a settled generalization across revisions.
- **C6: ELK vs AAOS lock report.** ELK reports `unlocked:yes` while AAOS reports `locked/green` across a round trip ([security.md](security.md#secure-boot-chain--locked-radio-posture)). This is not reconciled. The source does not claim this shows disabled verification. Android fastbootd separately reports `unlocked:no` (this doc §4).
- **C7: Super size** from fastbootd `getvar` (0x465000000 = 18000 MiB) vs 8.6 GB in the pre-consolidation boot_chain partition table: owned by [partitions_storage.md](partitions_storage.md).

## Unverified

- Whether the UEFI varstore that holds `OEMLock` is SPI-NOR-backed (offline-settable) or RPMB-backed (replay-protected) — needs: a layer-below-kernelflinger probe. This is not resolvable from the kernelflinger binary (F1).
- Boot Guard enforcement profile: whether an IBB/ELK hash mismatch is REJECTED (verified profile) or only measured. This needs the Intel TXE FPF/OTP fuse state. That state is outside the IPK package (`fitc.cfg` shows build-time intent only) (F2).
- Exact TXE rejection profile and individual key/policy fuse contents. This needs FPF fuse recovery, not obtained from the SPI dump. The live MSR `0x13A` read returned EIO.
