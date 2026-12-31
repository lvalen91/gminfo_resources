# ELK-Linux probe/display bench — build tooling

Custom source for the owner's bench RAM-boot Linux image. The image drives the display/GPU and
probes the VIP/ABL/GHS boot chain directly on the bench Harman Info 3.7 unit (see
[GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](../GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) for the boot-chain
context).

**Scope — only the custom/project code, not the base kernel.** The actual build pulls and
extracts Linux kernel source (version strings `4.19.283` and `7.3.5`) and a BusyBox 1.37.0 tarball.
That source is **not** checked in here. `4.19.283` is a kernel.org 4.19 LTS point release. BusyBox 1.37.0 is from busybox.net. `linux-7.3.5.tar.xz` is the kernel.org 7.3.5 stable release.
Its archive SHA-256 `8f293f83d54f0b7b9be56863ebc5e4ea79d73e530b4ae55c572be97ef39f0990` matches the
`linux-7.3.5.tar.xz` entry in `https://cdn.kernel.org/pub/linux/kernel/v7.x/sha256sums.asc`.
The fetch date for this match was 2026-12-06. The PGP signature on that file is not verified. The build scripts carry no fetch URL
(`stable735/build-kernel.sh`: `cd "$root/linux-7.3.5"`). This repo excludes build artifacts, boot images, firmware blobs, and raw research dumps from the same
workstation.

## Layout

- `init.c`, `display-init.c`, `display-panel.c` — custom PID-1 / display-bringup init for the RAM
  boot image. `display-init.c` is the current version. It brings up `eth0.5` (VLAN 5), assigns
  `10.0.0.10/24`, and starts `dropbear -R` and `udhcpd` automatically at boot.
- `build-display.sh`, `build-native.sh`, `display-build-inside.sh`, `display-tools-build.sh`,
  `rebuild-inside.sh`, `elk_linux_native_build.sh`, `mei-build-r06.sh` — build drivers/scripts for
  the various image variants (display, native, MEI probe).
- `package.py`, `display-package.py`, `display-qemu-check.py` — image packaging and a QEMU-based
  sanity check before the flash to real hardware.
- `kernel.config`, `probe03.config`, `busybox.config` — the kernel/BusyBox `.config` files that build the images. Apply them on top of the pristine tarballs above.
- `probe-tools/` — standalone bench diagnostic tools that run from the probe image: I2C
  (`i2creg*.c`, `i2cscan.c`, `i2cwr.c`), KMS/DRM (`kmsinfo.c`, `kmsshow.c`, `drm_min.h`,
  `gpu-render-test.c`), PCI/MMIO (`pcimem.c`), and VIP UART/link inspection
  (`vip-link.c`, `vip-link-inspect.c`, `vip-uart-probe.c`, `elk-select.c`).
- `ifwi-window-ro/` — kernel module source that exposes a read-only IFWI SPI window.
- `msr-audit/` — `fpf-read.c`, a small tool to read Apollo Lake MSRs/FPF fuse state.
- `slim-loader/` — the custom IAS/`ipk.` loader shim and the tooling that tests direct GHS-slot
  boot control: `boot.S`/`boot_min.S` + `linker.ld` (the shim itself, 64-bit long-mode entry per
  the loader-handoff finding), `pack_ipk.py` (ELF → `ipk.` container packer, CRC32C header/body),
  `verify_ipk.py` (replays the ABL loader's acceptance gates). The GHS image carries an appended
  RSA-2048/SHA-256 signature. Its cryptographic validity is verified
  ([BOOT_TRUST_ANCHOR_AND_KEYS.md §8](../BOOT_TRUST_ANCHOR_AND_KEYS.md)). The controlled A/B boot experiment does not verify runtime enforcement (see Unverified).
- `stable735/`, `upstream/` — the build driver scripts and init variants for each kernel version.
  They cover the two kernel lines tested (Linux 7.3.5 "stable735" and Linux 4.19.283 "upstream"). The
  matching kernel source trees are not included (see Scope above).

## Unverified

- Runtime enforcement of the GHS RSA-2048/SHA-256 signature via the controlled A/B boot experiment
  (`slim-loader/`) — needs: preserved `runA`/`runB` USB-enum/ioreg captures or a cold-boot UART of a
  flipped-signature-byte GHS flash (ledger D2a-008). The signature cryptographic validity itself is
  verified (BOOT_TRUST §8).
