# Open Questions

Unresolved items across the repo, by area. Each item: question — `file:line` — why open — what
would resolve it.

## 1. Network topology (platform/)
- Some Ethernet addresses have the firmware labels `CGM_ETH` and `CGM Host Processor`. No capture
  shows that CAN `0x45` and these addresses are all the K56 Serial Data Gateway Module. The
  telematics module is K73, a different module. `platform/ota_programming_roles.md:331,341`, `platform/vehicle_network.md:168-176,185-186`.
- `.107` vs `.112`: the two addresses have CGM firmware labels. It is not known if they are one dual-homed node. `vehicle_network.md:192-194`,
  `ethernet_networking.md:166-167`.
- `.102` has the firmware label `TCP_ETH` (telematics, K73). Its router role is not proven. `vehicle_network.md:206`.
- VLAN 9 is configured but never observed on the wire. `ethernet_networking.md:125,130`.
## 2. Boot / partition / trust chain (platform/, hardware/, evidence/)
- The size of the Y181B `super` partition is not measured. The doc cites an unsourced 8.6GB. The
  measured size for Y175 is 18000 MiB. `platform/partitions_storage.md:184`.
- It is not known if Y181B mounts through SSDT or through a plain-text fstab on real hardware. QEMU
  and Y175 contradict the SSDT path. `partitions_storage.md:20,185`.
- Boot Guard enforcement depends on the FPF/OTP fuse state. No available package confirms this state.
  `platform/boot_chain.md:261`; same gap independently flagged in `hardware/teardown.md:181,659`.
- The `OEMLock` UEFI variable is either SPI-NOR-backed (offline-settable) or RPMB-backed
  (replay-protected). The document calls this "the open question" for the whole unlock-feasibility
  assessment. `hardware/teardown.md:172,660`.
- The bootloader lock states disagree. ELK says unlocked, AAOS says locked, and fastbootd says
  unlocked:no. No test shows if the state persists across a cold power-cycle. `platform/elk_recovery.md:47-50,189`.
- The cmdline for the SELinux mode has both `permissive` and `enforcing` tokens. The rule "later
  wins" is inferred. No live read confirms it. `boot_chain.md:442`.
- It is not known if the CSE `$MN2` / RBE SHA-256 hash list applies to `ghs_isys` or only to the
  IBB/OBB/CSE stages. `evidence/decompiled/bootloader_a/ANALYSIS.md`.
- The purpose of the 4 embedded RSA-1024 public keys in `ghs_integrity.elf` is not known. The keys
  were never matched against known certificate or key material.
  `evidence/reports/forensic_out.txt:96-146`.
- The storage location of the rollback/downgrade-protection counter (misc partition or vda9) is a
  hypothesis only. Nobody disassembled the compare routine.
  `research/boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt:226-288,599-679`.
- No test verifies the blank-eMMC emergency recovery entry and the full restore end to end.
  `hardware/teardown.md:159,662`.

## 3. Diagnostics / UDS / calibration tooling (diagnostics/, eeprom/, tools/)
- Some SecurityAccess / EEPROM-flag mechanisms in `eeprom/` and the `VIP_*_AUG2026.md` series
  are **static-analysis-only**. Nobody fully traced the dispatch and consumer code paths.
  `hardware/module/eeprom.md#5-security-adjacent-fields--pointer-only`.
- The security/CMAC and D-PDU wire-format code of `tools/mdi2_client` has `# GUESS:` comments
  throughout. No captured seed/response pair or live D-PDU trace validates it. The KAT test is
  skipped because its fixture does not exist.
  `tools/mdi2_client/mdi2/security_cmac.py:19-30`, `tools/mdi2_client/mdi2/dpdu.py` (multiple lines),
  `tools/mdi2_client/tests/test_security_cmac.py:165-176`.
- `open_live_programming_transport` is a permanent stub that always raises. The
  response-attribution and teardown-cleanup questions are open. `tools/mdi2_client/mdi2/programming_transport.py:23,307`.
- Modified calibration packages fail with NRC `7F 36 72`. Nobody isolated the root cause
  (signature/hash/size). `tools/mdi2_client/docs/CALIBRATION_WRITE.md`, `tools/mdi2_client/README.md:19-22`.
- `sweep_security_access.py` — nobody ran the 19-level unlock-bitmask sweep against real
  hardware. Its own docstring says so. `tools/mdi2_client/scripts/sweep_security_access.py:19-20`.
- Some `diagnosticsd_*.md` documents keep their own lists of open items. The items are the
  vndbinder probes, the concurrent-handler capacity, the map of audio DID/IOCID subclasses and the
  safety prerequisites for the tone sweep. See `diagnostics/ethernet_uds_diagnosticsd.md:70-110` and
  `diagnostics/diagnosticsd_protocol.md:150,175-195,268`.
- The function of these EEPROM offsets is unresolved: `0x0B60`, `0x0C01`, `0x0BA0`, `0x0C00`, `0x15C0`,
  `0x1AC0`. The CRC algorithm over `0x16E0`/`0x19E0`/`0x1B40` is explicitly unknown. The
  doc warns not to attempt forging against it. `hardware/module/eeprom.md#3-structured-regions-full-8kb-map-non-mec`,
  `eeprom/GM_IOK_EEPROM_DUMP_AND_CALIBRATION_TABLES.md#checksums-and-data-integrity`.

## 4. CAN / audio / video / display
- The bench drove or observed only 17 of 277 application-slot CAN IDs. About 260 are untested.
  The in-vehicle capture observed 200 of 277 live on the radio segment (presence/format only; 77 never seen).
  `platform/can_network.md` (§Complete RX catalog, §In-vehicle capture).
- Audio: three items are open. They are the A128/A512 on-wire packing, the location of the
  44.1→48kHz conversion, and the AVTP-position→speaker map. `platform/avb_audio_transport.md`.
- Native Linux probe display findings (probe04 framebuffer paint, panel link-init, Probe06/Probe07
  graphics runtime) have no retained session log. A single boot or emulation validated them.
  `video/display_subsystem.md` (§Unverified), `video/hardware_rendering.md` (§Unverified).

## 5. Process / documentation integrity gaps
- `PROVENANCE_AUDIT_AUG2026.md` leaves 10 claims UNSUPPORTED/INFERRED.
  `research/provenance/PROVENANCE_AUDIT_AUG2026.md` (per `research/MATURITY_RATINGS.md:46`).
- The "fully queryable" text in `fsa_protocol.md` depends on the session. `platform/fsa_protocol.md`.
- Several evidence-review scripts/tools never ran to completion:
  - `reports/avb_audit.out` (the Ghidra PyGhidra invocation failed and nobody re-ran it).
  - `bench/ghs_probe/ghs_probe.c` (compiled nowhere; the ioctl magics are admitted guesses).
  - `analysis-scripts/ghidra_rh850/step12_groups.py` (the loop body is a stub).

## 6. Smaller/misc unresolved items
- Camera deserializer: ACPI reports ADV7481, and the board shows TI DS90UB954. The vehicle harness
  gives the radio one coax video input (X9, from K157).
  `elk_recovery.md:222`.
- Three values disagree: E820 total RAM, the GHS static guest grant, and the "normal AAOS" memory
  map. The discrepancy is unresolved and unsourced. `hardware/specs.md:94`.
- Manufacturer Enable Counter (MEC): the code identifies the increment and reset mechanisms in
  VIP_APP `FUN_0009ee42` (file 0x9EE42).
  - The code increments a pending counter (`DAT_febe715d++`, capped 0xff) when event flag
    `DAT_febd373b == 2`. The code then applies a decrement `min(mirror, pending)` to the persisted
    mirror `DAT_febd83d1` through `FUN_0009ed2e` → `FUN_0008c85c`.
  - The reset goes through `FUN_0009ec2e` (0x9ec2e).
  - The code verifies the increment mechanism itself.
  - The trace of the condition that sets `DAT_febd3725 = 2` ends at one writer, `FUN_0008d99a`.
    `FUN_0009ee42` reads `DAT_febd3725` through `FUN_0008ef88` to gate the increment.
  - `FUN_0008d99a` has two call sites. `FUN_0009c5fc` always writes 0, never 2.
  - The other call site is a `jarl` call to `FUN_0008d99a` at VIP_APP `0x9c730`. A byte check
    verified it. The raw bytes `bf ff 6a 12` carry the `bf ff` `jarl` signature. Ghidra tags it
    UNCONDITIONAL_CALL to `FUN_0008d99a`.
  - This call site lies outside any defined function (gap `0x9c658`-`0x9c7e7`). It has zero
    verified inbound references.
  - Unverified: it is not known if the `0x9c730` call site (and thus the `DAT_febd3725 = 2` write)
    is reachable. A byte check verifies the call-instruction identity. The check needs a Ghidra
    function definition and a reachability analysis at VIP_APP 0x9c730. No function boundary is
    defined there, and the current analysis shows zero inbound references.
  - `hardware/teardown.md#eeprom-mec-and-diagnostic-state-records`; DPS-log reading at
    `evidence/dps-logs/A11_CSM_x80.Txt:52`.
- FPD-Link part markings: `hardware/module/identity_bom.md` §4.3 gives legible markings from the
  top of the DS90UH949-Q1 / DS90UB954-Q1 chips. §5 says that the DS90UB954 lid text is not legible
  in any photo. A clear photo of the center-right QFP is necessary.
- Two board_map.json components have only the entries `"QFP (unknown)"` / `"Unknown storage."`.
  `hardware/schematics/board_map/board_map.json:268,646`.
- DPS captures: module slots 29/51/53/54 read `Module ID 00000000` in two sessions. For slots 29
  (GPS) and 51 (digital tuner), the variant flags show that the options are not installed. The module
  identity of slots 53 and 54 is not known. `evidence/dps-logs/A11_CSM_x80.Txt:46-50`.
- `crypto_findings.json` has 1716 raw crypto-constant hits and essentially no narrative
  cross-reference analysis. It is unclear how many hits are real implementations and how many are
  coincidental byte matches. `evidence/reports/crypto_findings.json`.
