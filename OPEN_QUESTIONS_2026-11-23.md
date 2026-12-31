# Open Questions

Unresolved items across the repo, by area. Each item: question — `file:line` — why open — what
would resolve it.

## 1. Network topology (platform/)
- The `.112` address on vlan4 is the K56 Serial Data Gateway Module. Its MAC equals the DoIP
  gateway logical address `0x0C45`, and CAN device `0x45` and DoIP entity `0x0C45` return the same
  identity bytes. The separate node with MAC `02:05:00:00:02:00` (vlan4 `.107`, vlan5 `.112`) answers
  no diagnostic identity request. Its membership in K56 is open. `platform/vehicle_network.md:168-176,185-186`.
- `.107` and vlan5 `.112` are one dual-homed node (a shared MAC). The firmware label is
  `CGM Host Processor`. A direct identity read of this node does not exist. `vehicle_network.md:192-194`,
  `ethernet_networking.md:166-167`.
- `.102` has the firmware label `TCP_ETH` (telematics, K73). The node is dual-homed. No capture
  shows a frame forwarded between vlan4 and vlan5, so the router role is unproven. `vehicle_network.md:206`.
- VLAN 6 and VLAN 9 are configured in the switch. VLAN 9 uses ports {1,3} and VLAN 6 uses ports
  {0,2,3}. Neither mask includes the I210 uplink, so the radio SoC cannot receive them. No capture
  shows either VLAN, and no file names their function. `ethernet_networking.md:125,130`.

## 2. Boot / partition / trust chain (platform/, hardware/, evidence/)
- The size of the Y181B `super` partition is not measured. The doc cites an unsourced 8.6GB. The
  measured size for Y175 is 18000 MiB. `platform/partitions_storage.md:184`.
- Two sources disagree on the Y181B first-stage mount. The extracted Y181B package is static A/B and
  mounts through a populated ACPI SSDT. The live update-engine logs name a dynamic `super`
  partition. `partitions_storage.md:20,185`.
- Boot Guard enforcement depends on the FPF/OTP fuse state. No available package confirms this state.
  A bench read of the SACM MSR faulted and retained no capture. `platform/boot_chain.md:261`; same gap
  independently flagged in `hardware/teardown.md:181,659`.
- The `OEMLock` UEFI variable uses the plain EFI-variable branch, not the TPM or RPMB branch. The
  physical store behind that variable (SPI-NOR or RPMB) is not dumped, so offline-settable versus
  replay-protected is open. `hardware/teardown.md:172,660`.
- The bootloader lock states disagree. ELK says unlocked, AAOS says locked, and fastbootd says
  unlocked:no. No test shows if the state persists across a cold power-cycle. `platform/elk_recovery.md:47-50,189`.
- The cmdline for the SELinux mode has both `permissive` and `enforcing` tokens. The rule "later
  wins" is inferred. No live read confirms it. `boot_chain.md:442`.
- The downgrade-protection compare is the libavb `avb_slot_verify` rollback-index check. It rejects
  an image when its rollback index is below the stored index. The stored index reads with the A/B
  metadata from the `misc` partition (vda9); this is inferred, not disassembled. The routine address
  is not recoverable from the packaged `hostos.elf`, because the string-to-code binding materializes
  only at the GHS `.boottable` fixup. A post-fixup image, a live VMM RAM capture, or the decoded
  `.boottable` relocation entries would locate the routine.
  `research/boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt:226-288,599-679`.
- No test verifies the blank-eMMC emergency recovery entry and the full restore end to end.
  `hardware/teardown.md:159,662`.

## 3. Diagnostics / UDS / calibration tooling (diagnostics/, eeprom/, tools/)
- Some SecurityAccess / EEPROM-flag mechanisms in `eeprom/` and the `VIP_*_AUG2026.md` series
  are **static-analysis-only**. Nobody fully traced the dispatch and consumer code paths.
  `hardware/module/eeprom.md#5-security-adjacent-fields--pointer-only`.
- The security/CMAC and D-PDU wire-format code of `tools/mdi2_client` has `# GUESS:` comments
  throughout. One real `$27` seed/response pair is captured, but the bytes are redacted and no
  known-answer test exists, so the implementation is not validated end to end.
  `tools/mdi2_client/mdi2/security_cmac.py:19-30`, `tools/mdi2_client/mdi2/dpdu.py` (multiple lines),
  `tools/mdi2_client/tests/test_security_cmac.py:165-176`.
- `open_live_programming_transport` is a permanent stub that always raises. It acts as an interlock.
  The response-attribution and teardown-cleanup questions are open. `tools/mdi2_client/mdi2/programming_transport.py:23,307`.
- `sweep_security_access.py` — nobody ran the 19-level unlock-bitmask sweep against real
  hardware. Its own docstring says so. `tools/mdi2_client/scripts/sweep_security_access.py:19-20`.
- Some `diagnosticsd_*.md` documents keep their own lists of open items. The vndbinder call grant to
  `gm_diagnosticsd` is confirmed in the vendor sepolicy. The concurrent-handler capacity, the map of
  audio DID/IOCID subclasses and the safety prerequisites for the tone sweep stay open. See
  `diagnostics/ethernet_uds_diagnosticsd.md:70-110` and `diagnostics/diagnosticsd_protocol.md:150,175-195,268`.
- The function of these EEPROM offsets is unresolved: `0x0C01`, `0x0C00`, `0x15C0`, `0x1AC0`. The
  CRC algorithm over `0x16E0`/`0x19E0`/`0x1B40` is explicitly unknown. The doc warns not to attempt
  forging against it. `hardware/module/eeprom.md#3-structured-regions-full-8kb-map-non-mec`,
  `eeprom/GM_IOK_EEPROM_DUMP_AND_CALIBRATION_TABLES.md#checksums-and-data-integrity`.

## 4. CAN / audio / video / display
- The firmware VHAL signal-descriptor table and an emulator frame readback name 125 of the 277
  application-slot CAN IDs at the signal level. The evidence is firmware-static and
  emulator-readback, not in-vehicle-observed. The bench drove or observed 17 of 277 on the wire, and
  the in-vehicle capture saw 200 of 277 live (presence/format only; 77 never seen). An in-vehicle
  capture with a decoder would confirm the layout of the remaining IDs.
  `platform/can_network.md` (§Complete RX catalog, §In-vehicle capture).
- Audio: two items are open. They are the A128 on-wire packing (no retained capture holds the
  stream) and the AVTP-position→speaker map (the map lives in the Bose amplifier firmware).
  `platform/avb_audio_transport.md`.
- Native Linux probe display findings (probe04 framebuffer paint, panel link-init, Probe06/Probe07
  graphics runtime) have no retained session log. A single boot or emulation validated them.
  `video/display_subsystem.md` (§Unverified), `video/hardware_rendering.md` (§Unverified).

## 5. Process / documentation integrity gaps
- `PROVENANCE_AUDIT_AUG2026.md` leaves several claims INFERRED or open. The outside-air-temp count
  is inherently approximate and not reproducible byte-for-byte. The `0x0E13` value `900` is
  byte-verified, but its "display width" label is inferred. The `02:04:00:00:02:00` to `172.16.4.1`
  identity is capture-dependent and unresolved: the raw ARP table ties that MAC to `.107`, not `.1`.
  `research/provenance/PROVENANCE_AUDIT_AUG2026.md` (per `research/MATURITY_RATINGS.md:46`).
- The DSU/`gsid` dynamic-system-update path is present. The claim that sepolicy blocks it is not
  supported: `gsid` carries stock rules and shell may set `dynamic_system_prop`. Whether the path is
  functional on this build is open. `research/provenance/PROVENANCE_AUDIT_AUG2026.md`.
- The platform VT-d/IOMMU state is confirmed only from an emulator cmdline echo, not a hardware
  register read. `research/provenance/PROVENANCE_AUDIT_AUG2026.md`.
- The "fully queryable" text in `fsa_protocol.md` holds for one client within a session. A
  concurrent second-client case is untested. `platform/fsa_protocol.md`.
- Two evidence-review tools never ran to completion:
  - `bench/ghs_probe/ghs_probe.c` (compiled, never run on hardware; the ioctl magics are admitted
    guesses).
  - `analysis-scripts/ghidra_rh850/step12_groups.py` (the loop body is a stub; the group scan was
    never computed).

## 6. Smaller/misc unresolved items
- Three values disagree: E820 total RAM, the GHS static guest grant, and the "normal AAOS" memory
  map. The live `MemTotal` is a stable ~5530 MiB across captures. The MR-table record schema that
  would decode the 7830 MiB grant is not documented, so the three-way reconciliation is open.
  `hardware/specs.md:94`.
- Manufacturer Enable Counter (MEC): the increment-gate consumer is `FUN_0009ee42` (file 0x9EE42).
  It reads `DAT_febd3725` through `FUN_0008ef88` to gate the increment. The writer of
  `DAT_febd3725 = 2` is `FUN_0008d99a`, and its `jarl` call site at VIP_APP `0x9c730` is reachable
  (see `hardware/teardown.md#eeprom-mec-and-diagnostic-state-records`). The remaining gap: the
  specific increment site inside `FUN_0009ee42` that reads `0x3725` is not matched byte-for-byte,
  because that address decodes mid-instruction. DPS-log reading at `evidence/dps-logs/A11_CSM_x80.Txt:52`.
- The center-right QFP marked `"QFP (unknown)"` has a blank, abraded lid. No legible marking exists
  under magnification on the highest-resolution photo, so the identity rests on teardown and firmware
  inference, not a photo. `hardware/schematics/board_map/board_map.json:268`.
- `crypto_findings.json` has 1716 raw crypto-constant hits and no narrative cross-reference analysis.
  No triaged version exists in any archive. It is unclear how many hits are real implementations and
  how many are coincidental byte matches. `evidence/reports/crypto_findings.json`.
- The RF module (`7685H.G05` / `40488847`) identity needs a schematic, a firmware/driver match, or a
  legible photo. None exists. `hardware/module/identity_bom.md:150`.
- The GPU "Intel iHD 2.0.0" VAAPI driver string appears nowhere. The runtime renderer is Mesa
  21.1.5 GLES. `hardware/specs.md:321`.
