# Untried Attack Vectors: Y181→Y177 Downgrade

Status tracker for Y181→Y177 downgrade vectors. Vector entries are untried hypotheses (listed
under Unverified). This document states verified facts and owner-doc pointers first.

Owner docs:
- ELK trigger (live-tested): `../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`
- Y175/Y177/Y181 firmware diff: `../boot-update-recovery/VIP_FIRMWARE_Y177_Y181_COMPARISON.md`
- EEPROM map: `../eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`
- ABL/GHS image authentication: `../boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`
- UDS/SecurityAccess: `../../diagnostics/diagnosticsd_security_access.md`,
  `diagnosticsd_routines_and_recovery.md`, `diagnosticsd_protocol.md`

## Founding premise (refuted)

A Y181→Y177 downgrade does not yield a permissive SELinux posture. Primary extraction of the
Y177 system image `86283152` and boot image `86283154` (Y177 `delivery_manifest.csv`) shows
stock Y177 boots Enforcing. The boot cmdline trailing tokens `enforcing=1 androidboot.selinux=enforcing
buildvariant=user` win. `ro.build.type=user`/`ro.secure=1`/`ro.debuggable=0` apply because init forces
enforcing on user builds. Y177 `plat_sepolicy.cil` is byte-identical to Y181/Y181B (SHA-256
a8c699899f0d1703272293855477b081c87fcff041d6287b48510806ebf8ae36). All four CIL sources have 0
permissive domains. GM has no `setenforce` hook: `adbd`/`gmauth`/`is_secure_mode` do not touch SELinux,
and byte-identical init forces enforcing (`KERNEL_CVE_ANALYSIS.txt` Appendix E.8).
`KERNEL_CVE_ANALYSIS.txt` Appendix E.8 and `VIP_FIRMWARE_Y177_Y181_COMPARISON.md` §2 own this finding.

## Verified facts

- `VMM: Warning: A/B metatdata CRC failure!` at `evidence/decompiled/ghs_str.txt:43973`
  (classified "Warning", typo "metatdata" verbatim).
- `ghs_abl_update` (vda4): firmware-reflash capsule, IPK payload 6 MiB (0x600000), header CRC
  0x3597d84c, `0x55aa` marker, no signature; byte-identical to IFWI/SPI top 6 MiB
  (0x200000..0x800000). Owned by `../boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md` §3/§8.

## Resolved items (owned elsewhere)

- ELK trigger via J6_CDD: Y175 VIP_APP has a descriptor/branch for selector 0x8180 logging the ELK
  request and sending byte `E0` via IPC selector 0x0C; outer authorization gates unverified. Owner:
  `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`. GWM `FDF0` / GM `2F 81 80 03` over Android diagnosticsd at
  level-1 SecurityAccess returned NRC 31 (missing DID/IOCID handler, not CAN rejection).
- diagnosticsd UDS session sequence: tester F4, target 0x0084, 8-byte `>HHI` header; `10 03`,
  `27 01` (31×0xFF), `27 02` (12×0x00) → `67 02`. Application SecurityAccess only (no root,
  calibration-write, or GHS-shell). Owner: `../../diagnostics/diagnosticsd_security_access.md`.

## Unverified (untried vectors)
1. Return-to-dealer screen runs ADB/SELinux under a less-restricted context (elevated UID or reduced enforcement) and exposes misc/vda9 or `/dev/ghs/*`. This needs a reproduction of the screen (`pm disable`/`PACKAGE_NEEDS_VERIFICATION`) and a probe of `id`/`getenforce`/misc access in that state.
2. A/B metadata CRC32 failure is warn-and-continue: the boot proceeds with the incorrect CRC, and it does not need to recalculate the CRC to lower the rollback counter. This needs a boot with a corrupted misc/AB0 CRC (requires vector 16 or a vda9 write path).
3. RH850 VIP JTAG (OCD fuse unblown) yields full VIP firmware dump and live observation of the `0xb67d0` ADB/seed validator and the J6_CDD/OBBPELK format. This needs E10A-USB + QFP-176 JTAG probing (patch-to-Y177-stub premise void: no stub exists).
4. J6_CDD ELK selector outer session/security/mode gates and resulting boot environment. This needs direct CAN adapter validation (owner: GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md).
5. `/dev/ghs/*` ioctl surface (nodes incl. `ota-isys`, `tee-att`, `ipc`; `/dev/trusty-ipc-dev0`). This needs build/deploy `tools/bench/ghs_probe` (NDK r25+) and RE of the GHS LIP kernel module for real ioctl values.
6. `androidboot.bootreason=warm` makes `gm_protokey` skip seed-to-key validation (boot-time proto-key/disk-encryption gate only; does not unlock UDS `$27`). This needs an on-device probe of `ro.boot.bootreason` and the gm_protokey cmdline/property read path.
7. Deletion of `/data/vendor/gm/security/.validation` triggers TOFU re-provisioning with a researcher PAL key (does not unlock UDS `$27`). This needs shell access to the path + boot observation.
8. `/data/gmprotokey/trigger/` writable oracle alters gm_protokey behavior. This needs trigger-file writes and an observation of gm_protokey state.
9. diagnosticsd `readHeader()` malloc-before-bounds-check heap corruption (UID 0, all caps, no seccomp, port 49156): negative. The body-read bound ≤0x3fffff matches the fixed 4 MB member buffer. The 128 KB (`0x20008`) stack buffer in `SockAdaptor::sendResponse` (vaddr 0x467b6, the binary's only ≥128 KB stack frame) has three guards: a `payload+9 > 0x20000` reject, an `__memcpy_chk` destlen `0x1fff7`, and a stack canary. There is no overflow. Both are confirmed-clean in `AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md` NATIVE-1.
10. diagnosticsd source-address/logical-tester trust-tier spoofing. This needs bench. (The live F4/extended-session sequence above is the accepted path; FA/0001 tester invalid.)
11. 3 consecutive boot failures escalate the GHS lifecycle to ELK mode and bypass the rollback check. This needs a map of GHS lifecycle state transitions. It is destructive; do not attempt it blind.
12. EEPROM developer flag (`0x0B40`/`0x0B41`, `69 00 xx`→`69 FF xx`) alters VIP ADB/seed evaluation. This needs XGecu flip + boot observation (address conflict owned by VIP_CONTROL_ANALYSIS.txt).
13. EEPROM `0x0A00` Backup Security Block structure gating. This needs Ghidra mapping of VIP `0x9ce22` (loads RAM address `0x714f`, branches to init at `0x97d78`; the 871 VIP firmware references reflect struct-member access patterns, not a single critical field) against the 0x0A00 layout before any modification (risk-rating conflict with hardware/teardown.md open).
14. `/dev/ttyACM1` (MCP2200) passive data during active device operation. This needs `cat` during navigation/audio/CAN activity (SELinux blocks shell write; injection needs the 74LVC08A AND-gate control pin, physical).
15. Whether vda4 reflash is authenticated at next boot (CSE/Boot Guard/updater). This needs updater and CSE behavior (not recoverable from the dump; owner BOOT_TRUST §3/§8).
16. Offline eMMC dump (Samsung KLMCG4JEUD, BGA-153) for offline misc/AB0 write, GHS host_os and vbmeta analysis. This needs XGecu T48 + BGA-153 ISP adapter (does not decrypt FBE `/data`).
17. `IDiagnosticsInternalService` via vndbinder methods/trust model. This needs a vendor SELinux domain (post-escalation); `lshal debug` could not connect (missing service/permission). Not required for the F4 sequence (vector 10).
- No Y177 runtime `getenforce` capture exists (static evidence conclusive). This needs an emulator or live-unit readout.
- Binary-scan basis for "no setenforce lever" (reported: across 2093 system+vendor binaries the only `setenforce 0` caller is a manual Intel gfx-debug script behind an opt-in `--selinux_disable` flag). This needs the retained binary-scan artifact (not on disk; conclusion otherwise rests on the byte-identical-init result of Appendix E.8).
