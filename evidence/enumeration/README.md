# Enumeration Captures

This document covers ADB / fastboot enumeration snapshots of the GM Info 3.7 (gminfo37 / A11
Radio) head unit. `scripts/gm_aaos_enum.sh` and `scripts/quick_security_check.sh` collected
them from an unprivileged shell (uid 2000, SELinux Enforcing). Each set follows the same
template: `raw/` (individual command outputs), summary files, `enumeration_report.txt`,
`pulled_files/*.cil`, and `pull_failures.txt`.

## Capture sets (chronological)

| Set | Date | Firmware | Notes |
|-----|------|----------|-------|
| `Y181/` (root) | 2025-12-20 | Y181.3.2 (`W231E-Y181.3.2-SIHM22B-499.3`, kernel 4.19.305) | First Y181 dump |
| `Y175/` | 2026-01-17 | Y175 (`W213E-Y175.5.2-SIHM22B-383.1`, kernel 4.19.283) | Earlier firmware build |
| `Y181/apr2026/` | 2026-04-07 | Y181.3.2 (same) | Adds `network_scan.txt`, `ghs_attack_surface.txt`, `vulnerability_assessment.txt`, `accounts.txt` |
| `Y181/jun2026/` | 2026-06-21 | Y181.3.2 (same) | Newest; live runtime snapshot; see `CLAIMS_VERIFICATION.md` |
| `VIP_log_2B.174.4.1_10JUL24.txt` | 2024-07-10 | — | VIP MCU UART boot log |

**Latest capture:** `Y181/jun2026/` is the newest. Its
[`CLAIMS_VERIFICATION.md`](Y181/jun2026/CLAIMS_VERIFICATION.md) cross-checks repo claims
against live evidence (GPU Mesa 21.1.5, Vulkan 1.1.0, c2.android SW decoders, listening ports).
Where capture sets disagree, the jun2026 live values are the measured ones. For repo-wide
verified values, see [`../../VERIFICATION.md`](../../VERIFICATION.md).

## Notes / caveats

- **The three Y181 sets are the same firmware** (`Y181.3.2`, build 2025-07-22), re-dumped to
  capture runtime deltas. They are *not* different builds. So the three sets duplicate the
  static-image artifacts: `raw/kernel_config.txt` (172 KB) and the pulled `plat_sepolicy.cil`
  (~1.8 MB) / `vendor_sepolicy.cil` (~458 KB) are byte-identical in all three, and about 60% of
  `raw/*` is byte-identical between the Dec-2025 and Jun-2026 sets. Only genuinely time-varying
  files differ (`processes`, `logcat`, `meminfo`, `open_ports`, `all_properties`, …).
  The three sets duplicate the static-image artifacts instead of de-duplicating them, so
  each set is self-contained.
- **Permission-limited files** (empty/stub): `dmesg.txt`, `world_writable.txt`,
  `rollback_index.txt`, and `usb_devices.txt` are empty or denied because the capture shell is
  unprivileged (uid 2000). (Most sets capture `partitions.txt` as a real
  `/dev/block/by-name` listing, but `Y181/apr2026/` denies it.) `pull_failures.txt` in each
  set records what the script could not pull. These are expected, not collection errors.
- **PII/redaction:** redaction hides the device serial and VIN (`<DEVSERIAL_REDACTED>`,
  `XXXXXXXXXXXXXXXXX`) in most files. Redaction was applied unevenly across sets. If you
  add or regenerate captures, run the redaction step over `serial.txt`, `all_properties.txt`,
  `accounts.txt`, `logcat.txt`, and `enumeration_report.txt`.

## Vehicle module inventory (GM service data — hardware side)

The captures above enumerate the **Android/software** side (ADB, props, packages) of the A11
Radio. For completeness, the **ECU inventory of the vehicle** (the modules the radio talks to over
CAN/Ethernet) comes from GM service data: ALLDATA, from the separate archive
`GM_research/AllData`, not in this repo (*SPS Control Module References* plus *Data Link
References*, 2024 Silverado 2500HD). **ALLDATA publishes no UDS/GMLAN diagnostic addresses.**
Its "Code" column is the RPO/schematic designator, not a bus address. The repo's `0x80` (A11)
and similar values come from captured DPS bus traffic, not from these docs.

**Programmable modules (SPS, 32):** A11 Radio · B174W Frontview Camera · B218L/R Side Obstacle
Detection L/R · K4 Assist Step · K9 Body Control · K17 Electronic Brake · K20 Engine Control ·
K29FV Front Seat Heater/Vent · K36 Restraints · K38A Chassis Control Aux · K40D Driver Seat
Memory · K43 Power Steering · K44 Power Take-off · K56 Serial Data Gateway · K56U Special Purpose
Vehicle · K60 Column Lock · K61 Sunroof · K67 Trailer Brake · K68 Trailer Lighting · K69 Transfer
Case · K71 Transmission · K73 Telematics · K85P Restraints OCS Passenger · K111 Fuel Pump Power ·
K157 Video Processing · K182 Parking Assist · K194 Rear Gate · K219 Lighting Control · P16 IPC
Cluster · T1 Accessory AC/DC Power · T3 Audio Amplifier · T22 Wireless Accessory Charging.

**Bus assignments (sample, from *Data Link References*):** the K56 gateway learns the CAN
module-address list (loss causes DTC U1977 / U3000-42); CAN1 is 500 kbit/s classical, …,
**CAN6 runs at 5 Mbit/s for diagnostics/programming**, and CAN7 serves assembly-plant
programming only. Ethernet is point-to-point off the A11/K56 switches; see
[`../../platform/ethernet_networking.md`](../../platform/ethernet_networking.md#physical-automotive-ethernet-bus-map)
§Physical Automotive-Ethernet bus map (Bus 6 = A11↔T3 Bose amp).

**Scan-tool (GDS2) data parameters worth noting** (ALLDATA *Scan Tool Information*):
- **A11 Radio:** per-port (0–6) **Ethernet Rx/Tx failure counts + IP addresses**, Ethernet Bus
  Master Clock, **Manufacturer Enable Counter (MEC)**, Control Module Temp 1/2, Rearview Camera
  supply V/I, Bluetooth device 1–10 status/name, GPS last-fix lat/long, AM/FM freq, Infotainment
  switch 1–8 / knob 1–2 states.
- **T3 Audio Amplifier:** ANC on/off, Mic Status + Input Level 1/2/3 (0–65535), Cylinder
  Deactivation command (8/4-cyl), Calibration Part Number 1–10, End Model P/N, Diagnostic Data
  Identifier.
- **K9 BCM:** Battery Sensor Module (SOC, current, resistance, cranking V/I), theft-deterrent
  states, full exterior-lighting command set, load-shed/RVC modes.
