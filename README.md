 Canonical reference for the **GM Info 3.7** (`gminfo37`) infotainment system — 2024 Chevrolet ICE vehicles (Silverado).

**Hardware:** Harman/Samsung · Intel Atom x7-A3960 (Apollo Lake) · Android 12 AAOS · GHS INTEGRITY IoT hypervisor
**Research builds:** Y175 (Jun 2024) · Y177 (Mar 2025) · Y181 (Jul 2025, baseline)

Start here:
- **[INDEX.md](INDEX.md)** — "where does X live?" routing page for the whole repo.
- **[research/README.md](research/README.md)** — the research corpus index and current investigation status.
- **[research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md)** — the consolidated Y181B investigation.

---

## Directory Layout

```
gminfo_resources/
├── platform/          Logical device reference: hardware, boot/partitions/recovery, networks and protocols, CAN, OTA, security, vehicle config, emulator (index: platform/README.md)
├── hardware/          Physical device: teardown, BOM, bench setup, module/ and interfaces/ docs, datasheets, schematics + board map
├── eeprom/            EEPROM mod guide, analysis reports, undocumented flags, .bin dumps
├── diagnostics/       Ethernet UDS, CAN/UDS reference, security access, DTC/DID docs
├── research/          Deep-dive analysis docs by topic (index: research/README.md)
│   ├── boot-update-recovery/   GHS hypervisor, boot chain, trust anchors/keys, OTA recovery, VIP firmware comparison
│   ├── security/               CVE and threat analyses, attack-vector catalogs, fuzz/
│   ├── eeprom-calibration/     EEPROM layout, seed-key, CalDef/CalSets, DPS history, CANable calibration trials
│   ├── mdi2-bench-sessions/    MDI2 protocol research and Python testing
│   ├── gm-dps/               Historical DPS/SPS capture provenance
│   ├── rights-and-roadmap/     AOSP replacement, lockdown and remote-access analyses
│   └── provenance/             Corpus inventory and provenance audit
├── evidence/          Raw captures and generated artifacts: bench/, enumeration/, decompiled/, reports/, session-logs/, dps-logs/, archives/
├── tools/             Executable code: analysis-scripts/, bench/, enumeration/, mdi2_client/
├── pibench/           Bench-control backend: core (can0 owner + decoder), web, dashboard (FastAPI); index: pibench/README.md
├── reference/         GM CalDef GIS-646 database and GM DPS/SPS reference files
├── audio/  video/  projection/  runtime/  analysis/   Android-side subsystem docs
└── PATH_MAP.md        Old path to new path for every moved file
```

---

## Quick Reference

| Field | Value |
|-------|-------|
| Module name | `gminfo37` (GM Info 3.7) |
| ECU address | `0x80` (A11 Radio) |
| Manufacturer | Harman/Samsung |
| SoC | Intel Atom x7-A3960, Apollo Lake, 4-core |
| OS | Android 12 (API 32) AAOS, guest VM under GHS INTEGRITY IoT |
| VIP MCU | Renesas RH850/F1K |

Full specs (RAM, storage, display, GPU, audio, kernel, firmware-build table) and the evidence
for the identity values above: [VERIFICATION.md](VERIFICATION.md),
[hardware/specs.md](hardware/specs.md), [platform/firmware_versions.md](platform/firmware_versions.md).

The [current bench](hardware/bench/current_bench.md) uses a Raspberry Pi, a CANable
clone with `gs_usb`, a T1 media converter, UART, and ADB. The
[bench test history](hardware/bench/current_bench.md#test-history) records the MDI2/Python
period, the November 15 CANable changeover, and the sources for historical GM DPS activity.
The [macOS-host bench baseline](hardware/bench/bench_setup.md) covers the OPU harness,
VLAN/ADB access, and adapter checks. The [CAN message reference](platform/can_network.md)
catalogs captured IDs.
