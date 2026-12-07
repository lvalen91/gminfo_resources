# Open Questions

Unresolved items across the repo, by area. Each item: question — `file:line` — why open — what
would resolve it.

## 1. Network topology (platform/)
- CAN `0x45` (CGM) identity vs. Ethernet `.107`/`.112`/`.102` — not established to be the same
  module. `platform/ota_programming_roles.md:337-343`, `platform/vehicle_network.md:379-405`.
- `.107` vs `.112` role: two docs give contradictory labels. `vehicle_network.md:381-396`,
  `ethernet_networking.md:364`.
- `.102` role unresolved (`[?]`). `vehicle_network.md:398`.
- Port-to-bus numbering doesn't reconcile with the VLAN 2 mask. `ethernet_networking.md:119,368`.
- Which bus actually carries the VLAN 2 AVB flood — forwarded copy, separate stream, or
  tag-multiplexed. `platform/avb_audio_transport.md:267`.
- X11 pins 1/2 recorded "not occupied" but carry live VLAN traffic — conflicts with the ALLDATA
  connector reading. `ethernet_networking.md:314`, `vehicle_network.md:407`.
- VLAN 9 is configured but never observed on the wire. `ethernet_networking.md:110-115`.
- gPTP grandmaster election was never decoded from the capture, even though the Pi-swap
  feasibility argument depends on it. `vehicle_network.md:402`, `pi_swap_feasibility.md:124`.

## 2. Boot / partition / trust chain (platform/, hardware/, evidence/)
- Y181B `super` partition size is unmeasured (doc cites an unsourced 8.6GB vs Y175's measured
  18000 MiB). `platform/partitions_storage.md:184`.
- Whether Y181B mounts via SSDT vs plain-text fstab is unresolved on real hardware (QEMU and Y175
  contradict the SSDT path). `partitions_storage.md:20,185`.
- Boot Guard enforcement depends on FPF/OTP fuse state, not confirmed from any available package.
  `platform/boot_chain.md:261`; same gap independently flagged in `hardware/teardown.md:255,280`.
- `OEMLock` UEFI variable: SPI-NOR-backed (offline-settable) vs RPMB-backed (replay-protected) —
  called "the open question" for the whole unlock-feasibility assessment. `hardware/teardown.md:239-251`.
- Bootloader lock-state disagreement: ELK says unlocked, AAOS says locked, fastbootd says
  unlocked:no. Persistence across a cold power-cycle untested. `platform/elk_recovery.md:47-49,226-227`.
- SELinux mode on the cmdline carries both `permissive` and `enforcing` tokens; "later wins" is
  only inferred, not read live. `boot_chain.md:442`.
- Whether SOC_ABL's additive checksum is the *only* integrity check on GHS, or whether a signed
  manifest / RBE hash check exists elsewhere in the untraced CSE boot path.
  `evidence/decompiled/bootloader_a/ANALYSIS.md:66-75`.
- Purpose of 4 embedded RSA-1024 public keys and 1 RSA-1024 private-key candidate in
  `ghs_integrity.elf` — never matched against known cert/key material.
  `evidence/reports/forensic_out.txt:96-146`, `evidence/session-logs/RESEARCH_STATE_MAP_JUN2026.md:99-102`.
- Rollback/downgrade-protection counter storage location (misc partition vs vda9) — hypothesis
  only, the compare routine was never disassembled.
  `research/boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt:226-288,599-679`.
- Blank-eMMC emergency recovery entry and full restore are unverified end to end.
  `hardware/teardown.md:159,663`.

## 3. Diagnostics / UDS / calibration tooling (diagnostics/, eeprom/, tools/)
- Several SecurityAccess / EEPROM-flag mechanisms described in `eeprom/` and the
  `VIP_*_AUG2026.md` series remain **static-analysis-only**: the actual dispatch/consumer code
  paths were not fully traced, and two companion documents disagree on whether a key indirect-call
  gap was ever closed. See `hardware/module/eeprom.md#5-security-adjacent-fields--pointer-only` vs `hardware/teardown.md:921,988-996`
  (same evidence, opposite "is this lead still live" conclusion), and
  `eeprom/Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md#1-eeprom-access-mechanism-generic-calgroup-cell-accessor` vs
  `eeprom/VIP_EEPROM_SBI_READ_PATH_AND_DEFAULT_RESTORE.md#1-dispatch-to-the-sbi-accessor`.
- `tools/mdi2_client`'s security/CMAC and D-PDU wire-format code is explicitly marked with
  `# GUESS:` comments throughout and has never been validated against a captured seed/response
  pair or a live D-PDU trace — the KAT test is skipped because its fixture doesn't exist.
  `tools/mdi2_client/mdi2/security_cmac.py:19-30`, `tools/mdi2_client/mdi2/dpdu.py` (multiple lines),
  `tools/mdi2_client/tests/test_security_cmac.py:165-176`.
- `open_live_programming_transport` is a permanent stub that always raises, pending resolution of
  response-attribution and teardown-cleanup questions. `tools/mdi2_client/mdi2/programming_transport.py:23,307`.
- Modified calibration packages fail with NRC `7F 36 72`; root cause (signature/hash/size) never
  isolated. `tools/mdi2_client/docs/CALIBRATION_WRITE.md`, `tools/mdi2_client/README.md:19-22`.
- `sweep_security_access.py` — the 19-level unlock-bitmask sweep has never been run against real
  hardware; its own docstring says so. `tools/mdi2_client/scripts/sweep_security_access.py:19-20`.
- Several `diagnosticsd_*.md` docs keep their own running "still open" lists (worker-starvation DoS
  internals, vndbinder probing, concurrent-handler capacity, audio DID/IOCID subclass mapping,
  tone-sweep safety prerequisites) — see `diagnostics/ethernet_uds_diagnosticsd.md:70-110` and
  `diagnostics/diagnosticsd_protocol.md:150,175-195,268`.
- EEPROM offsets with unresolved function: `0x0B60`, `0x0C01`, `0x0BA0`, `0x0C00`, `0x15C0`,
  `0x1AC0`, plus a CRC algorithm over `0x16E0`/`0x19E0`/`0x1B40` that is explicitly unknown and the
  doc warns not to attempt forging against. `hardware/module/eeprom.md#3-structured-regions-full-8kb-map-non-mec`,
  `eeprom/GM_IOK_EEPROM_DUMP_AND_CALIBRATION_TABLES.md#checksums-and-data-integrity`.

## 4. CAN / audio / video / display
- Only 17 of 277 application-slot CAN IDs have ever been driven/observed on the bench; ~260 untested.
  The in-vehicle capture observed 200 of 277 live on the radio segment (presence/format only; 77 never seen).
  `platform/can_network.md` (§Complete RX catalog, §In-vehicle capture).
- Audio: A128/A512 packing, 44.1→48kHz conversion location, SRP/MSRP requirement, speaker map,
  and several bus roles remain open. `platform/avb_audio_transport.md:216,271`.
- `CSM` acronym expansion ("Cabin Sound Manager") is tentative/unconfirmed.
  `audio/carplay_audio_pipeline.md:308`.
- Native Linux probe display findings (probe04 framebuffer paint, panel link-init, Probe06/Probe07
  graphics runtime) have retained no session log; validated in a single boot or emulation only.
  `video/display_subsystem.md` (§Unverified), `video/hardware_rendering.md` (§Unverified).

## 5. Process / documentation integrity gaps
- Five research documents cited as authoritative sources **do not exist** in the repo
  (`DPS_MASTER_REFERENCE.md`, `MDI2_LINUX_MACOS_ANALYSIS.md`, `OPENSOURCE_ECU_RESET_ANALYSIS.md`,
  `EEPROM_CALIBRATION_MAPPING.md`, `SBI_SECURITY_SCOPE_ANALYSIS.md`) — claims resting on them are
  logged as "uncited pending verification."
  `research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md:197,257,750-754`.
- 14 research files were only regex tag-counted for the maturity ratings, not read line-by-line.
  `research/MATURITY_RATINGS.md:48-65`.
- `PROVENANCE_AUDIT_AUG2026.md` leaves 10 claims UNSUPPORTED/INFERRED.
  `research/provenance/PROVENANCE_AUDIT_AUG2026.md` (per `research/MATURITY_RATINGS.md:46`).
- Y177 "VIP_APP-only difference" text to reconcile (`platform/firmware_versions.md:146,158`).
  (`fsa_protocol.md` "fully queryable" wording is session-dependent.)
- Several evidence-review scripts/tools never actually ran to completion: `reports/avb_audit.out`
  (Ghidra PyGhidra invocation failed, never re-run), `bench/ghs_probe/ghs_probe.c` (compiled
  nowhere, ioctl magics admitted guesses), `analysis-scripts/ghidra_rh850/step12_groups.py` (loop
  body is a stub).

## 6. Smaller/misc unresolved items
- USB ID `8087:09EF` recorded for both ELK and AAOS ADB — not disambiguated.
  `platform/elk_recovery.md:219`.
- Camera hardware disagreement: ACPI reports ADV7481, board inspection suggests TI DS90UB954.
  `elk_recovery.md:222`.
- `deviceid` last octet (`a0`) doesn't match the captured `wlan0` MAC (`9e`) in any Y175 capture —
  never re-checked live. `platform/ethernet_networking.md:213,367`.
- E820 total RAM vs. GHS static guest grant vs. "normal AAOS" memory map — three-way discrepancy,
  unresolved/unsourced. `hardware/specs.md:96`.
- Manufacturer Enable Counter (MEC) — increment and reset mechanisms are code-identified in
  VIP_APP `FUN_0009ee42` (file 0x9EE42): an event-gated pending-counter increment
  (`DAT_febe715d++`, capped 0xff, when event flag `DAT_febd373b == 2`) applied as a decrement
  `min(mirror, pending)` to the persisted mirror `DAT_febd83d1` via `FUN_0009ed2e` →
  `FUN_0008c85c`, with reset via `FUN_0009ec2e` (0x9ec2e). The increment mechanism itself is
  code-verified. The condition that sets `DAT_febd3725 = 2` (read by `FUN_0009ee42` via
  `FUN_0008ef88` to gate the increment) is traced to one writer, `FUN_0008d99a`, with two call
  sites: `FUN_0009c5fc` always writes 0, never 2; the other is a `jarl` call to `FUN_0008d99a`
  at VIP_APP `0x9c730` — byte-verified (raw bytes `bf ff 6a 12` carry the `bf ff` `jarl`
  signature; Ghidra tags it UNCONDITIONAL_CALL to `FUN_0008d99a`) — but which lies outside any
  defined function (gap `0x9c658`-`0x9c7e7`) with zero verified inbound references. Unverified:
  whether the `0x9c730` call site (and thus the `DAT_febd3725 = 2` write) is reachable — the
  call-instruction identity is byte-verified, but needs Ghidra function definition and
  reachability analysis at VIP_APP 0x9c730 (no function boundary defined; zero inbound
  references in current analysis). `hardware/teardown.md:361`; DPS-log reading at
  `evidence/dps-logs/A11_CSM_x80.Txt:52`.
- `eMMC` capacity field is literally "TBD" in the hardware comparison table. `hardware/teardown.md:159`.
- Two board_map.json components logged only as `"QFP (unknown)"` / `"Unknown storage."`.
  `hardware/schematics/board_map/board_map.json:268,646`.
- DPS captures: module slots 29/51/53/54 read `Module ID 00000000` in two independent sessions —
  unclear if genuinely unpopulated or a read failure. `evidence/dps-logs/A11_CSM_x80.Txt:46-50`.
- `crypto_findings.json` has 1716 raw crypto-constant hits with essentially no narrative
  cross-reference analysis — unclear how many are real implementations vs. coincidental byte
  matches. `evidence/reports/crypto_findings.json`.
