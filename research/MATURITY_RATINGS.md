# Research Maturity Ratings

This document gives per-document ratings for `research/`. Each rating is one of Verified / Mixed / Speculative. The basis is
`read` (a reader read the file in full) or `regex` (mechanical tag count only — provisional).
[INDEX.md](../INDEX.md) references this document.

Not yet rated: `calibration-map/README.md`,
`datetime/Y181_vip_can_datetime_decode.txt`, `datetime/Y181B_aaos_datetime_analysis.txt`,
`rights-and-roadmap/AAOS_GROUND_UP_EMMC_REPLACEMENT.md`,
`boot-update-recovery/VIP_APP_FILE_MAP_85759599.md`, `boot-update-recovery/VIP_BOOT_FILE_MAP_85056831.md`,
`boot-update-recovery/elk-probe-builder/README.md`, `.../SUBSYSTEM_BRINGUP_STATUS.md`.

## Read (17 Verified, 21 Mixed, 5 Speculative)

| Path | Rating | Less-established sections |
|---|---|---|
| boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md | Mixed | §0.1 CVE-candidate table; §2.3.3 VIP-ELK selector; pm_trans/S3 hypothesis |
| boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md | Mixed | §12 privacy-capability (inferred); §11 attack surfaces |
| boot-update-recovery/GHS_FILE_MAP_85098662.md | Verified | 768 B key + signature tail [U] |
| boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt | Mixed | §4.2/4.4/4.5 counter theory; §8.4 options; §2.1 2024-12-30 inactive-slot-write observation |
| boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md | Verified | §12 open questions; §1 fuse root [I] |
| boot-update-recovery/BOOT_CHAIN_ANALYSIS.txt | Mixed | §10 exploitation paths untested |
| boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md | Verified | §10.3 MEC counter [U]; §11.5 CRC32 [inferred] |
| boot-update-recovery/CSE_HECI_ORCHESTRATION_ANALYSIS.md | Mixed | §5 fuzz targets; §6 reachability (inferred); §7 open RE |
| boot-update-recovery/RECOVERY_RAMDISK_RPC_ATTACK_SURFACE.md | Mixed | §2 opcode table; §5 state machine; §6 fuzz targets |
| boot-update-recovery/GORDON_PEAK_CELADON_INTELLIGENCE.md | Mixed | GM-unit equivalence (board rev, BSP/kernel) unverified |
| boot-update-recovery/VIP_FIRMWARE_Y177_Y181_COMPARISON.md | Verified | validator external callers not identified; §9 "Unknown" row |
| security/VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md | Mixed | §1-4 fuzz targets untested; 32-vs-64-bit task-code conflict |
| eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md | Mixed | §5.4 trim bytes [U]; §5.8 untested offsets; §6 unsolved CRC; §7 marker taxonomy [U] |
| eeprom-calibration/EEPROM_SECURITY_FLAG_TEST_PROTOCOL.md | Mixed | Tests 3,4,5 unexecuted (unknown DIDs) |
| eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md | Mixed | Open Conflicts (MEC semantics); §9 RSA-1024 note |
| eeprom-calibration/CALDEF_VIP_CALIBRATION_ANALYSIS.txt | Mixed | §7 attack vectors; §8 research priorities (unexecuted) |
| eeprom-calibration/VIP_CONTROL_ANALYSIS.txt | Mixed | §3.2, §3.3, §6.1 unexecuted; §7 SUSPECTED rows |
| eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md | Verified | §5 unresolved questions; XCP command inventory mostly not live-tested |
| eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt | Speculative | Dec-2025 core is planning-stage; §8 more evidence-backed |
| eeprom-calibration/CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md | Verified | §3d status-0x12 trace; §5 removed calseal.py |
| eeprom-calibration/calibration_glossary.md | Verified | CalDef is documentation, not a behaviour test (398/404 matched) |
| security/SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md | Mixed | Y175 policy-reuse [inferred]; updater caller boundary open |
| mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md | Verified | §10.5 IOCTL/ComParam IDs runtime-assigned |
| mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md | Mixed | §3 FTPS log path [U]; keyring-table mismatch |
| mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md | Speculative | Route A refuted; calibration write NRC 72; §5 checklist unexecuted |
| gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md | Verified | Finding 5 MEC-reset trigger unidentified; DoIP responder topology |
| mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md | Speculative | open-items tracker of untried targets |
| ../hardware/interfaces/USB_ADB_SESSION_FINDINGS_2026-10-10.md | Verified | §9 open items (xHCI PCI addr inferred; ADB boot persistence) |
| provenance/INVENTORY.md | Verified | index/manifest |
| provenance/PROVENANCE_AUDIT_AUG2026.md | Verified | rows UNSUPPORTED/INFERRED: #5,#9,#10,#16,#19,#20,#28,#30,#32,#33 |
| security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md | Mixed | §Unverified live MEI/MSR/SPI-NOR reads; voltage-glitch + `/dev/ghs/*` ioctl-dispatch hypotheses |
| security/CVE_ATTACK_SURFACE_ANALYSIS.md | Verified | §Unverified FPF/MEI/MSR bench reads; uid=2000 reachability of CVE-2024-36971 / CVE-2023-6931 |
| security/SHELL_ACCESS_ESCALATION_Jun2026.md | Mixed | §4 KASLR-slide ESTIMATE (self-marked); unretained binder per-method OPEN/Blocked verdicts |
| security/GM_AAOS_Y181_SECURITY_ANALYSIS.txt | Verified | §Unverified VIP MEC-counter / 3-boot-failure behavior; internal 192.168.1.x listener confirmation |
| security/KERNEL_CVE_ANALYSIS.txt | Verified | Appendix E.8 `IsEnforcing()` binary proof pending (no init disasm on disk); live Y177 `getenforce` |
| security/DIAGNOSTICSD_UDS_WORKER_STARVATION_DOS_AUG2026.md | Mixed | §Unverified black-box DoS latency/VmRSS/starvation (no retained capture); `:49156` external reachability |
| security/RSA1024_PRIVATE_KEY_GHS_INTEGRITY.md | Verified | false-positive refutation, byte-verified; no open items |
| security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md | Mixed | §Unverified in-code guards/SQLi, binder caller-gap, VHAL OOB — depend on decompiles not on disk |
| security/UNTRIED_ATTACK_VECTORS.md | Speculative | founding premise refuted; items 1–17 explicitly untried downgrade/escalation hypotheses |
| security/archive/Y177_KERNEL_CVE_ANALYSIS.txt | Speculative | permissive-mode premise REFUTED (archival); §4–6 exploitability matrix rests on it |
| rights-and-roadmap/GM_REMOTE_ACCESS_ANALYSIS.txt | Mixed | §Unverified CGM-independent CAN exec [inferred]; rb_ua forced-update [U]; camera/display path [inferred] |
| rights-and-roadmap/AOSP_REPLACEMENT_RESEARCH.txt | Mixed | partition-signing "unknown" rows; §Unverified OEMLock varstore (SPI vs RPMB); GSI-under-locked-VB |
| rights-and-roadmap/GM_LOCKDOWN_ANALYSIS_AND_COUNTERARGUMENTS.txt | Verified | §Unverified FMVSS 111 camera-display applicability (needs legal sourcing) |

`security/Y177_KERNEL_CVE_ANALYSIS.txt` is a 1-line redirect stub to the archived
`security/archive/Y177_KERNEL_CVE_ANALYSIS.txt` (above). It is not separately rated.
