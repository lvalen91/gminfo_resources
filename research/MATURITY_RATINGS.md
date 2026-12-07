# Research Maturity Ratings

Per-document ratings for `research/`. Rating is one of Verified / Mixed / Speculative; basis
`read` (a reader read the file in full) or `regex` (mechanical tag count only — provisional).
Referenced from [INDEX.md](../INDEX.md).

Not yet rated: `calibration-map/README.md`,
`datetime/Y181_vip_can_datetime_decode.txt`, `datetime/Y181B_aaos_datetime_analysis.txt`,
`rights-and-roadmap/AAOS_GROUND_UP_EMMC_REPLACEMENT.md`,
`boot-update-recovery/VIP_APP_FILE_MAP_85759599.md`, `boot-update-recovery/VIP_BOOT_FILE_MAP_85056831.md`,
`boot-update-recovery/elk-probe-builder/README.md`, `.../SUBSYSTEM_BRINGUP_STATUS.md`.

## Read (12 Verified, 15 Mixed, 3 Speculative)

| Path | Rating | Less-established sections |
|---|---|---|
| boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md | Mixed | §0.1 CVE-candidate table; §2.3.3 VIP-ELK selector; pm_trans/S3 hypothesis |
| boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md | Mixed | §12 privacy-capability (inferred); §11 attack surfaces |
| boot-update-recovery/GHS_FILE_MAP_85098662.md | Verified | 768 B key + signature tail [U] |
| boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt | Mixed | §4.2/4.4/4.5 counter theory; §8.4 options; §2.1 2024-12-30 inactive-slot-write observation |
| boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md | Verified | §12 open questions; §1 fuse root [I] |
| boot-update-recovery/BOOT_CHAIN_ANALYSIS.txt | Mixed | §10 exploitation paths untested |
| boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md | Verified | §10.3 MEC counter [U]; §11.5 CRC32 [inferred]; Open Conflicts #1,#3 |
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
| eeprom-calibration/DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md | Verified | §5 unresolved questions; XCP command inventory mostly not live-tested |
| eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt | Speculative | Dec-2025 core is planning-stage; §8 more evidence-backed |
| eeprom-calibration/CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md | Verified | §3d status-0x12 trace; §5 removed calseal.py |
| eeprom-calibration/calibration_glossary.md | Verified | CalDef is documentation, not a behaviour test (398/404 matched) |
| security/SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md | Mixed | Y175 policy-reuse [inferred]; updater caller boundary open |
| mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md | Verified | §10.5 IOCTL/ComParam IDs runtime-assigned |
| mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md | Mixed | §3 FTPS log path [U]; keyring-table mismatch |
| mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md | Speculative | Route A refuted; calibration write NRC 72; §5 checklist unexecuted |
| mdi2-bench-sessions/AUG24_SESSION_FULL_PCAP_TIMELINE.md | Verified | Finding 5 MEC-reset trigger unidentified; DoIP responder topology |
| mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md | Speculative | open-items tracker of untried targets |
| mdi2-bench-sessions/USB_ADB_SESSION_FINDINGS_2026-10-10.md | Verified | §9 open items (xHCI PCI addr inferred; ADB boot persistence) |
| provenance/INVENTORY.md | Verified | index/manifest |
| provenance/PROVENANCE_AUDIT_AUG2026.md | Verified | rows UNSUPPORTED/INFERRED: #5,#9,#10,#16,#19,#20,#28,#30,#32,#33 |

## Regex-only (provisional, not read)

| Path | Bucket | Caveat |
|---|---|---|
| security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md | Mixed | — |
| rights-and-roadmap/GM_REMOTE_ACCESS_ANALYSIS.txt | Mixed | few tags |
| security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md | Verified | one-sided tag set |
| security/CVE_ATTACK_SURFACE_ANALYSIS.md | Verified | contains open items |
| security/SHELL_ACCESS_ESCALATION_Jun2026.md | Verified | "open" malloc item |
| security/GM_AAOS_Y181_SECURITY_ANALYSIS.txt | Unrated | <6 tags |
| security/archive/Y177_KERNEL_CVE_ANALYSIS.txt | Unrated | archived (see KERNEL_CVE_ANALYSIS.txt Appendix E) |
| security/KERNEL_CVE_ANALYSIS.txt | Unrated | no tags |
| security/DIAGNOSTICSD_UDS_WORKER_STARVATION_DOS_AUG2026.md | Unrated | no tags |
| security/RSA1024_PRIVATE_KEY_GHS_INTEGRITY.md | Unrated | no tags |
| security/Y177_KERNEL_CVE_ANALYSIS.txt | Unrated | 0.2 KB stub |
| security/UNTRIED_ATTACK_VECTORS.md | Unrated | untried vectors |
| rights-and-roadmap/AOSP_REPLACEMENT_RESEARCH.txt | Unrated | — |
| rights-and-roadmap/GM_LOCKDOWN_ANALYSIS_AND_COUNTERARGUMENTS.txt | Unrated | — |
