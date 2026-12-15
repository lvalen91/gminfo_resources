# Index: where to find things

Routing page for the whole repository. Paths are the current layout; [PATH_MAP.md](PATH_MAP.md) maps old paths to new ones. [README.md](README.md) describes the project and directory layout.

## Top-level map

| Directory | Contents |
|---|---|
| [platform/](platform/README.md) | Logical device reference: hardware specs, partitions, firmware versions, networks, CAN, vehicle config, boot, OTA, security posture, emulator |
| [hardware/](hardware/) | Physical device: teardown, connectors, bench setup, interfaces, modules, datasheets, schematics and board map |
| [eeprom/](eeprom/README.md) | EEPROM analysis docs, `bins/` (EEPROM dumps), `config_tool/` (editor; must stay next to `bins/`) |
| [diagnostics/](diagnostics/) | UDS, diagnosticsd and CAN reference docs |
| [audio/](audio/README.md), [video/](video/README.md), [projection/](projection/README.md), [runtime/](runtime/README.md), [analysis/](analysis/) | Subsystem and cross-cutting docs. Media codec specs: [video/video_codecs.md](video/video_codecs.md) (capabilities); XML declarations and hashes in [video/media_codecs.md](video/media_codecs.md) |
| [research/](research/README.md) | Deep-dive research grouped by topic, including `eeprom-calibration/`, `mdi2-bench-sessions/`, and historical capture provenance in `gm-dps/` |
| [evidence/](evidence/) | Raw captures and generated output, including [bench traces](evidence/bench/) and [DPS logs](evidence/dps-logs/) |
| [tools/](tools/) | Executable code: `mdi2_client/`, `enumeration/`, `analysis-scripts/`, `bench/` |
| [pibench/](pibench/README.md) | Bench-control backend: `pibench.core` (can0 owner + signal decoder), `pibench.web`, `pibench.dashboard` (FastAPI) |
| [reference/](reference/) | GM CalDef database (GIS-646) and [GM DPS/SPS programming reference files](reference/gm-programming/) |

## Where does X live?

| Question | Start here |
|---|---|
| What are the SoC, RAM, storage, display and UART map? | [hardware/specs.md](hardware/specs.md) |
| What ports does the radio listen on? VLANs, switch, ADB over network | [platform/ethernet_networking.md](platform/ethernet_networking.md) |
| Which CAN IDs were captured? | [platform/can_network.md](platform/can_network.md), [diagnostics/GM_CAN_UDS_REFERENCE.md](diagnostics/GM_CAN_UDS_REFERENCE.md), [in-vehicle ID inventory](evidence/reports/can_invehicle_id_inventory.tsv) |
| Vehicle network topology, ECU census, SecOC | [platform/vehicle_network.md](platform/vehicle_network.md) |
| Boot phases, A/B slots, AVB flow | [platform/boot_chain.md](platform/boot_chain.md) |
| Recovery, ELK, fastbootd, lock state | [platform/elk_recovery.md](platform/elk_recovery.md) |
| Partition map, `super`, filesystems | [platform/partitions_storage.md](platform/partitions_storage.md) |
| Y175 / Y177 / Y181 build differences | [platform/firmware_versions.md](platform/firmware_versions.md), [research/boot-update-recovery/VIP_FIRMWARE_Y177_Y181_COMPARISON.md](research/boot-update-recovery/VIP_FIRMWARE_Y177_Y181_COMPARISON.md) |
| OTA update stack and programming roles | [platform/ota_update_stack.md](platform/ota_update_stack.md), [platform/ota_programming_roles.md](platform/ota_programming_roles.md) |
| Security posture (SELinux, FBE, Trusty) | [platform/security.md](platform/security.md) |
| Live-silicon secure-boot/fuse/MSR probe verdict | [platform/live_silicon_security_probe.md](platform/live_silicon_security_probe.md) |
| Radio wall clock, date/time over CAN | [platform/can_datetime_and_clock.md](platform/can_datetime_and_clock.md) |
| Trust anchors and verification keys | [research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md](research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md) |
| GHS hypervisor, downgrade protection, boot/update/recovery | [research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) |
| EEPROM layout, flags, MEC | [EEPROM layout audit](research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md), [Y181 physical layout](evidence/decompiled/vip_y181_eeprom_layout.tsv) |
| Where are the EEPROM dumps? | [eeprom/bins/](eeprom/bins/) |
| SecurityAccess seed/key | [diagnostics/diagnosticsd_security_access.md](diagnostics/diagnosticsd_security_access.md), [research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md](research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md) |
| diagnosticsd protocol, DIDs, routines | [diagnostics/diagnosticsd_protocol.md](diagnostics/diagnosticsd_protocol.md), [diagnostics/diagnosticsd_dids_and_dtc.md](diagnostics/diagnosticsd_dids_and_dtc.md), [diagnostics/diagnosticsd_routines_and_recovery.md](diagnostics/diagnosticsd_routines_and_recovery.md) |
| CANable calibration bench trials and CalSets | [CANable calibration bench trials](research/eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md), [CalSetsDB analysis](research/eeprom-calibration/CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md) |
| Historical GM DPS application, captures, and logs | [DPS capability reference](research/eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt), [August capture timeline](research/gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md), [DPS logs](evidence/dps-logs/) |
| How to actually perform a calibration write (stock full-package or custom single-slot via CAN613/614) | [platform/can_bench_experiments.md](platform/can_bench_experiments.md#calibration-write-mechanism-can613614), [tools/bench/bench_can/calibration_write_can5.py](tools/bench/bench_can/calibration_write_can5.py) |
| UDS calibration slot (02–0F) → part number → content map | [research/eeprom-calibration/CALIBRATION_SLOT_MAP.md](research/eeprom-calibration/CALIBRATION_SLOT_MAP.md) |
| Which calibration parameters are safe to customize vs. avoid | [research/eeprom-calibration/CALIBRATION_CUSTOMIZATION_GUIDE.md](research/eeprom-calibration/CALIBRATION_CUSTOMIZATION_GUIDE.md) |
| Full 404-key slot04 calibration catalog | [research/eeprom-calibration/calibration_glossary.md](research/eeprom-calibration/calibration_glossary.md) |
| MDI2 protocol and local Python testing | [August MDI2 protocol research](research/mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md), [MDI2 Python client](tools/mdi2_client/README.md) |
| Bench test history and current setup (Pi host, CANable clone, T1 converter, UART, ADB) | [Test history](hardware/bench/current_bench.md#test-history), [current setup](hardware/bench/current_bench.md) |
| Bench setup — macOS-host variant (OPU harness, T1/VLAN, CAN, UART acceptance checks) | [hardware/bench/bench_setup.md](hardware/bench/bench_setup.md) |
| USB hardware and ADB findings | [USB topology](hardware/interfaces/usb.md), [USB/ADB findings](hardware/interfaces/USB_ADB_SESSION_FINDINGS_2026-10-10.md) |
| Connectors, teardown, board map | [hardware/teardown.md](hardware/teardown.md), [hardware/interfaces/connectors.md](hardware/interfaces/connectors.md), [hardware/schematics/board_map/README.md](hardware/schematics/board_map/README.md) |
| CVEs, attack surface, escalation | [research/security/CVE_ATTACK_SURFACE_ANALYSIS.md](research/security/CVE_ATTACK_SURFACE_ANALYSIS.md), [research/security/KERNEL_CVE_ANALYSIS.txt](research/security/KERNEL_CVE_ANALYSIS.txt), [research/security/SHELL_ACCESS_ESCALATION_Jun2026.md](research/security/SHELL_ACCESS_ESCALATION_Jun2026.md) |
| CarPlay video decode | [video/carplay_video_pipeline.md](video/carplay_video_pipeline.md) |
| CarPlay vs Android Auto | [projection/carplay_vs_android_auto.md](projection/carplay_vs_android_auto.md) |
| Audio buses, HAL, effects | [audio/audio_subsystem.md](audio/audio_subsystem.md); zones/policies/focus in [audio/automotive_audio.md](audio/automotive_audio.md) |
| Boot timing, memory pressure, known issues | [runtime/README.md](runtime/README.md) |
| What third-party apps can access | [analysis/third_party_access.md](analysis/third_party_access.md), [analysis/platform_faq.md](analysis/platform_faq.md) |
| Exported-component inventory of Y181 system/product APKs (static, 279 APKs) | [analysis/y181_component_inventory.md](analysis/y181_component_inventory.md); data in [evidence/reports/y181_component_inventory/](evidence/reports/y181_component_inventory/) |
| ADB/fastboot enumeration data by build | [evidence/enumeration/README.md](evidence/enumeration/README.md); scripts in [tools/enumeration/](tools/enumeration/) |
| Decompiled output and Ghidra data | [evidence/decompiled/](evidence/decompiled/), `evidence/ghidra-projects/` (gitignored), scripts in [tools/analysis-scripts/](tools/analysis-scripts/) — these read firmware/project paths from the `GM_RESEARCH_ROOT` and `GMINFO_REPO_ROOT` environment variables (unset by default; set them to your own checkout/working-tree locations before running) |
| Corpus-wide open conflicts, retired docs, evidence-tag convention | [research/README.md](research/README.md) |
| Provenance and verification | [research/provenance/INVENTORY.md](research/provenance/INVENTORY.md), [research/provenance/PROVENANCE_AUDIT_AUG2026.md](research/provenance/PROVENANCE_AUDIT_AUG2026.md), [VERIFICATION.md](VERIFICATION.md) |

## Research maturity

Per-document maturity ratings for `research/` are in [research/MATURITY_RATINGS.md](research/MATURITY_RATINGS.md).

## External sources, not included in this repository

A separate external working directory (not mirrored here) holds raw captures, vendor
installers/tools, and RE workspaces. ALLDATA-sourced material is the separate archive
`GM_research/AllData` (not in-repo), cited as reference only. Category map:

| Category | Distilled into (this repo) |
|---|---|
| Pre-repo project workspace for this exact vehicle/radio (session logs, bench handoffs, firmware analysis drafts) | `research/`, `platform/`, `diagnostics/` generally |
| Research tree for a **different vehicle platform** (Qualcomm SA8155P + QNX host, AAOS guest) | `platform/qualcomm_cadillac_platform.md` only (flagged `[X] external`, unverified on this hardware) |
| Licensed ALLDATA/GM service manuals and captures | Cited as reference throughout; never copied in, per this repo's provenance policy |
| The original RE project this repo grew from, plus an early command-line precursor tool | `platform/pi_swap_feasibility.md` |
| Unrelated side tooling / an opaque device backup | Not cited; not relevant to this repo's scope |
| Historical GM DPS application research (docs, disassembly, extracted installers, captures) | [DPS capability reference](research/eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt) and [August capture provenance](research/gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md) |
| Historical GM DPS application logs | Retained examples in [evidence/dps-logs/](evidence/dps-logs/) |
| Captures and scripts behind the August 2026 MDI2 work | [MDI2 protocol research](research/mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md), [August capture timeline](research/gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md) |
| Stock module firmware, programming packages, data-wipe and CAN-bus-reset source material | `research/eeprom-calibration/canbus_reset/`, `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`, cited by name |
| Vendor installers (a DPS archive-creation tool, a VCAP interpreter, a GM dealer-tool installer) and the original CalDef database archive | `reference/` holds the CalDef database and the [SPS bridge inventory and TIS2Web part list](reference/gm-programming/) |
| Raw EEPROM dumps (stock, modified, debugging, a third ADB-enabled variant) and a glitch-tooling note | `eeprom/bins/` holds 2 (`Y181_ADB_enabled_HC.bin`, `Y181_ADB_enabled_LTZ.bin`); the others kept external — see note below |

**Notes:**
- Additional external EEPROM variants (a third ADB-enabled variant, a "debugging" variant) are not copied in; their byte-level differences from the in-repo variants are not re-verifiable here (compared files external).
- No VIN in this repo. Some external-tree items carry a real VIN or unit serial in name or content; redact before citing or copying.
