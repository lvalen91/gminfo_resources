# ELK-Linux Probe — Subsystem Bring-Up Status

**Scope.** This document is the status tracker for the custom RAM-boot probe/display Linux image.
The image is built on `macpro` (source: [`../elk-probe-builder/`](.)). It runs on the bench Harman Info 3.7 unit through ELK
RAM-boot. This document owns the pass/fail state of each subsystem over time. It also owns the known failure mechanisms behind
each open item. It does **not** own the boot-chain/trust-anchor facts (owner:
[`GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) /
[`BOOT_TRUST_ANCHOR_AND_KEYS.md`](../BOOT_TRUST_ANCHOR_AND_KEYS.md)). It also does not own the slim-loader/direct-GHS-
slot-control milestones. This document restates those facts only as far as needed to log the status of a build.
Follow the pointers for the facts themselves.

**Evidence tags** (per `research/README.md`): `[C]` confirmed by disassembly/live measurement, `[S]`
static/structural, `[I]`/`[inferred]` pattern-based, `[U]` unverified hypothesis, `[FW]`
firmware-stated, `[X]` external. The dates on entries are bench-observation dates (runtime evidence
pointers).

---

## Image/kernel revisions referenced below

| Revision | Kernel | Notes |
|---|---|---|
| `4.19.283-elk-linux-probe-r08` | Linux 4.19.283 (`upstream/`) | Earlier compact "Probe08" native build |
| `7.3.5-probe-stable01` / `stable02` | Linux 7.3.5 (`stable735/`) | Current upstream probe line; stable02 is the latest verified build |

---

## Display

- **[C] 2026-11-17 (stable02):** The packaged panel helper (`stable735/panel.c`) starts
  automatically and holds GPIO-v2 line 33 high as `probe-panel-reset`. No manual or temporary helper is
  necessary. The i915 framebuffer enumerates 2400×960 and HDMI-A-1 is enabled. A read-only read of the serializer status
  register returns `0xCD`. The owner visually confirmed active display output on hardware.
- **[C] 2026-11-17:** The helper binary is byte-identical (SHA-256
  `2eb7f924ffb7f88fd92fe20660b4f94cd055c59eab36d8545e8ae6f9e8432790`) to the temporary helper that
  first restored physical output. `stable735/panel.c` includes this helper.
- **[S] (display-init / display-panel line):** `display-panel.c`/`display-init.c` in this repo's
  `elk-probe-builder/` are the display-build-specific variants. `stable735/panel.c` is the
  current verified variant. Nobody verified the interchangeability and ordering of these variants
  (no diff performed).
- **[I] (native panel sequence):** Native `recovery_panel` analysis: `get_globalB()` opens
  `/dev/i2c-7`; `panelB_init()` issues I2C_RDWR to 7-bit addr `0x12`. 960p path = `01 01` → 300ms
  delay → `20 ff ff` (brightness). The 768p path differs (firmware-version handling).
  `probe-tools/i2creg.c`/`i2creg16.c`/`i2cscan.c`/`i2cwr.c` are the generic tools that probe
  this. A dedicated 960p-only static helper exists, but it does not run automatically.
- **[U] open:** Native `i2c-7` on the probe build is DesignWare instance 4 at PCI `00:17.0`.
  Nobody proved that this bus is equivalent to the "bus 7" of stock recovery. The two buses only share the number.
- **Status: working** on stable02 (packaged, automatic). EDID: the stock kernel embeds a checksum-valid
  128-byte 2400×960 EDID (ELF file offset `0x16ac790`, 153.98 MHz pixel clock). See
  `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` for the full EDID SHA-256. That document also has the caveat that this EDID comes from
  firmware. It is not an independent live DDC read of the physical panel.

## Networking (T1/Ethernet, VLAN 5, SSH)

- **[C]:** `display-init.c`'s `network_setup()` creates `eth0.5` (VLAN 5) and assigns `10.0.0.10/24`.
  It starts `dropbear -R` (stable baked host key) and `udhcpd` (`10.0.0.50`–`60`) automatically at
  boot. `CONFIG_IGB=y` is built into `bzImage` (no `igb.ko` module).
- **[C] 2026-11-17 (stable02):** T1 SSH independently confirmed `7.3.5-probe-stable02` alongside
  the USB shell. T1 stayed active with a volatile (non-persistent) setup.
- **Status: working** on stable02. Nobody verified which build variant bakes `display-init.c`'s `network_setup()`
  (versus the `display-artifacts` line) into the current `stable735`/upstream images.

## Wi-Fi

- **[C] 2026-11-17 (stable02):** The system created `wlan0`. The BCM4359 firmware initialization completed but
  took **~62.9 seconds**. The new kernel rejected the regulatory database
  (`cfg80211: loaded regulatory.db is malformed or signature is missing/invalid`). The standalone CMS
  check passed, but the built-in keys of the kernel did not trust the database. The team replaced it with upstream wireless-regdb
  2026.09.03 (verified SHA-256). This fixed the load-rejection but **did not** fix the startup delay.
  The startup delay is a separate firmware-init latency, and it is still unexplained.
  The team kept `CFG80211_REQUIRE_SIGNED_REGDB=y`/`CFG80211_USE_KERNEL_REGDB_KEYS=y` enabled.
  The team did not disable verification to work around this.
- **[U] open:** Wi-Fi **association** (the join to an actual AP) is still untested/open as of stable02.
- **Status: partially working** — link comes up, association unverified, ~63s startup delay
  unresolved.

## Touch

- **[U]:** the touch device/IRQ binding is unresolved as of stable02. `/dev/i2c-7` (touch, per
  VERIFICATION.md) **did not exist in a VM-based test**. It is not established if this is true only in a VM or also
  on bare metal with the current build (not re-checked on stable02).
- **Status: not working.**

## Audio

- **[U]:** audio integration unresolved as of stable02.
- **[I] reference (stock AAOS, not the probe image):** `audio/audio_subsystem.md` / `VERIFICATION.md` document the live-Y175 audio topology (uid 1041
  `audioserver`, AVB/`eavb` stack, 8 CarAudioService buses). This is not evidence of the audio path of the probe image.
- **Status: not working.**

## Camera

- **[U]:** camera integration unresolved as of stable02.
- **Status: not working.**

## Storage (eMMC)

- **[C] 2026-11-17 (stable02):** The eMMC enumerates as `mmcblk1` on PCI `00:1c.0`, 124,993,536
  sectors. The read-only first-1-MiB hash matched the saved dump. The test mounted no partition and performed no write.
  The enumeration changed from stable01. The test locates the storage by physical device, not by a
  remembered `mmcblkN` number.
- **[U]:** the stable02 summary lists the auxiliary MMC errors as open, together with touch/audio/camera.
  The errors are uncharacterized.
- **Status: working (read-only)**; this image does not exercise the write path. eMMC writes are
  exercised in `slim-loader/` and the Y175 direct-slot-control work.

## VIP link / UART / CAN power-state

- **[C] (Probe08 native build):** The tests exercised VIP HDLC Tx/Rx and CAN power-state
  processing separately, and both passed. Native MEI/CSE selector-2 plus reset entered
  ELK, and ELK RAM-booted Probe. The large graphics-bundled image failed
  (`FAILFailed to stop transport`). Compact packaging resolved the failure.
- **[C] 2026-11-17:** Cold-power CAN entry into ELK succeeded only after the stock software
  already ran. It is not a cold-power-independent path.
- **[C] 2026-11-17 (CAN-only ELK re-entry after backup):** profile `0x0D` security access +
  application-security RAM-word manipulation over CAN alone (no T1/ADB) reproducibly re-entered
  ELK. The enumeration of Intel USB `8087:09ef` interface `FF/42/03` independently confirmed the entry.
- **Tools:** `probe-tools/vip-link.c`, `vip-link-inspect.c`, `vip-uart-probe.c`, `elk-select.c`.
- **Status: working** as the primary ELK-entry mechanism; cold-power-independent entry unresolved.

## Physical-memory / low-level diagnostics (`/dev/mem`, `/dev/mei0`, MSR/FPF)

- **[C] 2026-11-17 (stable02):** `/dev/mem` and `/dev/mei0` exist. `CONFIG_DEVMEM=y` +
  `iomem=relaxed` stayed in place across builder changes. A GPIO protocol review confirmed that the chip-FD
  and the line-request-FD are independent (a close of the chip FD does not release a held line request).
  This is relevant to the panel-reset-hold design.
- **[S]:** `msr-audit/fpf-read.c` reads Apollo Lake MSRs/FPF fuse state. It is not a pass/fail
  subsystem. It is the tool that would answer the FPF-related open questions of this doc (e.g. Boot Guard enforcement mode,
  see `BOOT_TRUST_ANCHOR_AND_KEYS.md`), if run on this image.
- **Status: infrastructure present and verified**. The checks establish node presence. They do not establish arbitrary
  hardware memory access or signature-policy changes.

## GPU render path

- **[U]:** `probe-tools/gpu-render-test.c` / `drm_min.h` / `kmsinfo.c` / `kmsshow.c` are the test
  tools. No stable02 pass/fail is recorded. Framebuffer-console output (through i915) is confirmed working
  (see Display). GPU-accelerated rendering (as opposed to the console framebuffer) is unconfirmed.

---

## Open conflicts

None. Corpus-wide notes: `VERIFICATION.md`; `research/README.md` "Open conflicts (corpus-wide)".

## Open items carried from the stable02 build (still open as of 2026-11-17)

- Touch device/IRQ binding
- Audio integration
- Camera integration
- Auxiliary MMC errors (uncharacterized)
- Wi-Fi association (link comes up; association untested) and the ~63s firmware-init delay
- Cold-power-independent ELK entry (currently requires the stock software to run first)
