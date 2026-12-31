# OTA & Module Programming Roles

Scope: this document states which component of the A11 (gminfo37) programs which module (ProgrammingMaster / CGM / VIP). It also covers the DPS module-ID, signing and package inventory with measured sizes, CalDef evidence for the orchestration role, the SXM CAN-write attempt, and evidence status.
Other documents cover the on-radio OTA engine ([`ota_update_stack.md`](ota_update_stack.md)), the Global B external write-up ([`external_references.md`](external_references.md)) and security verdicts ([`security.md`](security.md)).

Evidence tags: **[V]** verified on this unit (live RE, port scan, on-radio file read, bench CAN test) · **[C]** CalDef static evidence (GIS-646 database) · **[P]** live-confirmed · **[U]** analysis verdict, not exhaustively verified · **[X]** external / other vehicle, not confirmed on this unit.

Related: [`ota_update_stack.md`](ota_update_stack.md) · [`firmware_versions.md`](firmware_versions.md) · [`fsa_protocol.md`](fsa_protocol.md) · [`vehicle_network.md`](vehicle_network.md) · [`vehicle_config.md`](vehicle_config.md) · [`ethernet_networking.md`](ethernet_networking.md) · [`security.md`](security.md) · [`external_references.md`](external_references.md) · [`can_bench_experiments.md`](can_bench_experiments.md)

Sources: [`../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md),
[`../research/eeprom-calibration/VIP_CONTROL_ANALYSIS.txt`](../research/eeprom-calibration/VIP_CONTROL_ANALYSIS.txt),
[`../research/rights-and-roadmap/GM_REMOTE_ACCESS_ANALYSIS.txt`](../research/rights-and-roadmap/GM_REMOTE_ACCESS_ANALYSIS.txt),
[`../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md`](../research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md); the
GIS-646 CalDef database ([`../reference/`](../reference/)); the DPS logs
([`../evidence/dps-logs/`](../evidence/dps-logs/)); the archived Y181 update package.

## Answer

Question: GM OTA can push calibration of other modules to the radio. Does a component of the A11 perform SPS/DPS-style programming itself, or does it hand off to something that can?

**Both roles exist, split by target and by architecture generation:**

1. The A11 **is** a programming coordinator. GM's CalDefs cast the infotainment as the
   **Programming Master** (Global A) / **self-programming** module (Global B). It runs the UDS
   SecurityAccess unlock. It performs SPS/DPS-style operations for **its own domain**.
2. The A11 flashes **its own sub-modules itself**: `gm_update_engine → IPC → VIP MCU (RH850) →
   UDS/CAN`.
3. **The telematics module (K73) is the cellular download conduit** (Cloud → telematics →
   `gmConnectionService` → `gm_update_engine`). It also has an independent direct-CAN command path.
   On the evidence here, it is **not** the module flasher. The gateway (CGM, K56) is a different module.
4. The CalDefs **define** the cross-module reflash of *foreign* ECUs (Programming Master / RRM
   addressing the central gateway `0x45`). No log here **captures** it. The only reflash
   traffic documented is radio-domain modules via the VIP.

**CAN gateway `0x45` = the CGM.** The GIS763 CalDef records
`GIS763_Gateway = 69 (0x45)` = "Diagnostic Address of the CGM" ([C], see
[CalDef evidence](#caldef-evidence-for-the-orchestration-role)). The DPS scan confirms `0x45`
as the diagnostic gateway. It is **not** established that this CGM, and not the radio's VIP MCU,
*executes* the foreign-ECU reflash (no live multi-module OTA capture; [Open
conflicts](#open-conflicts) #1). Each file that names the programmer names the
**radio's VIP MCU**. The telematics module and the CGM appear only as transport and as an independent
command path.

`ALLDATA BBM` = `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`
(PDF page numbers). The manual does not use the term CGM. The fuse label `CGM` identifies the K56
Serial Data Gateway Module (`ALLDATA BBM` p.215, fuse F12). The telematics module is the K73
Telematic Control Module (RPO UE1), a different module (`ALLDATA BBM` p.171, 215, 508, 526). The
proof that links CAN `0x45` to the `CGM_ETH` addresses is open item 3 in
[`vehicle_network.md`](vehicle_network.md#open-items).

### Programming machinery (summary)

Two parallel inputs (GM Cloud, and USB / DPS-TIS2WEB) both feed `gm_update_engine`. Only the
cloud leg passes through telematics.

```
GM Cloud (vtmpub.oboservices.mobi)                     ── or ──   USB / DPS-TIS2WEB
        │ HTTPS/OMA-DM                                                │
   Telematics (K73)       ── cellular download conduit ──┐            │
        │ internal Ethernet                              ▼            ▼
   gmConnectionService → Binder IPC →      gm_update_engine  (root, block-device write)
                                                 │  exec()
                                          Red Bend UA (rb_ua)  → Android/GHS partition writes
                                                 │  UDS over IPC
                                          VIP MCU (RH850)  → UDS ($10/$27/$34/$36/$37/$31/$11)
                                                 │            over CAN / IPC
                                          radio sub-modules (VIP_APP/BOOT, HostOS, ABL, TUNER,
                                                             ETH_SWITCH, GPS, SXM)
```

The AAOS-side update state machine and components are in
[`ota_update_stack.md`](ota_update_stack.md).

- **SecureUnlock** = UDS SecurityAccess (`$27`). The CSM program log
  ([`../evidence/dps-logs/A11_CSM.ProgramLog.Txt`](../evidence/dps-logs/A11_CSM.ProgramLog.Txt))
  drives it. The **VIP enforces** it (PROTOKEY / MEC / SBAT on the VIP). The GM backend supplies the key.
- The Android update stack (`gm_update_engine`, `rb_ua`, `libpal_swupdate_ecu.so`, `IECUUpdate`
  HAL, the GHS `OTA_InitialTask` + `/dev/ghs/ota-isys`) all live **on the radio**.
- The radio gets access to CAN **only through the VIP**. The CGM (K56) and the telematics module (K73) each have
  **direct** CAN pins (`ALLDATA BBM` p.508, 526).

## DPS: authentication, services, module IDs and signing

DPS (Data Protection Service):

- Uses **AES-CMAC** for authentication.
- **Server-based key provisioning** — keys are not stored locally in plaintext.
- **Cannot write EEPROM directly** — EEPROM writes go through the VIP MCU's I2C interface.
- **Calibration / diagnostic authentication are separate mechanisms:** stock calibration containers use RSA-2048/SHA-256 signatures. DPS SecurityAccess has a backend-assisted CMAC path. Reusable server-key provisioning is unproven. See [seed/key and calibration signature reference](../research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md).
- Handles license verification and calibration integrity.

The UDS service table and the CalDef/VIP-calibration tables (security calibrations such as
`GIS763_PROGRAMMING_ENABLED`, `GIS763_SigningCertificateIssuer`, the 32 VIP `cal_` values) are in
[`vehicle_config.md`](vehicle_config.md). Two separate calibration systems exist: CalDef
(Android/SoC, part of the OTA-updated system image) and VIP calibrations (RH850 firmware, updated
independently of Android OTA).

### Package inventory — the Y181 package

The last major release, **Y181** (`W231E-Y181.3.2-SIHM22B-499.3`, USB full package `86334732`),
is a **15-part** bundle (15 module-part rows in `GM_research/aaos/gm_aaos/2024_Silverado_ICE/firmware/update_packages/Y181/delivery_manifest.csv`, beside the Full-package wrapper, Manifest and Signature rows). **All parts are CSM/radio-domain** (every row's ECU field is `CSM`). None are foreign
vehicle ECUs. The 15-part package count is distinct from the radio's 18 *installed-module*
inventory ([below](#installed-module-inventory-on-radio-18-modules)). See
[`firmware_versions.md`](firmware_versions.md).

Module IDs are decimal here; the hex form (used in the size table and on the wire) is derived
(56=0x38, 55=0x37, 51=0x33, 28=0x1C, 29=0x1D, 52=0x34, etc.).

| Module ID (dec / hex) | Part # | Image | Sign |
|---|---|---|---|
| 1 / 01 | 86331656 | VIP_APP (RH850 app fw) | **TSS** |
| 21 / 15 | 85098662 | SOC_HOSTOS (GHS INTEGRITY) | **TSS** |
| 22 / 16 | 86331654 | SOC_SYSTEM (Android /system) | **TSS** |
| 23 / 17 | 86331652 | SOC_BOOT | NONE |
| 24 / 18 | 86331623 | SOC_UTILS | NONE |
| 26 / 1A | 86331650 | SOC_VENDOR (/vendor) | **TSS** |
| 28 / 1C | 85843750 | SXM | NONE |
| 29 / 1D | 85121980 | GPS | NONE |
| 51 / 33 | 85155539 | TUNER | NONE |
| 52 / 34 | 85759612 | ETH_SWITCH (switch cfg; Marvell 88Q5050 on this unit — see below) | NONE |
| 55 / 37 | 86331630 | SOC_ACPIO | NONE |
| 56 / 38 | 86331644 | SOC_VBMETA (AVB) | NONE |
| 57 / 39 | 86331636 | SOC_PRODUCT (/product) | NONE |
| 71 / 47 | 85056831 | VIP_BOOT | NONE |
| 72 / 48 | 85738845 | SOC_ABL (Intel bootloader) | NONE |

Signing summary (same data as the table, from `firmware_versions.md` DPS module list):
- **TSS-signed:** 1 VIP_APP, 21 SOC_HOSTOS, 22 SOC_SYSTEM, 26 SOC_VENDOR.
- **Unsigned:** 23 SOC_BOOT, 24 SOC_UTILS, 28 SXM, 29 GPS, 51 TUNER, 52 ETH_SWITCH, 55 SOC_ACPIO, 56 SOC_VBMETA, 57 SOC_PRODUCT, 71 VIP_BOOT, 72 SOC_ABL.

Package flags (every row): `Release Type = DEV_REL`, **`Bypass P/N & Module ID Check = TRUE`**,
`CVN = EMPTY`, `Fill/Pad = 0xFF`, signing issuer
`CN=GPD, OU=GMNA GPD PRODUCTION, O=GENERAL MOTORS LLC`. `Vit2File.vit` = ordered USB flash
descriptor. `gm_usb_ignore_battery` skips the battery check.

**Y181 vs Y177:** the whole SoC/Android side + VIP_APP were re-spun (VIP_APP rev CM→CN). HostOS,
VIP_BOOT, ABL, tuner/GPS/SXM/eth-switch are byte-identical part numbers.

**Conclusion:** "OTA that includes calibration of other modules" here = **the radio's own
multi-processor stack** (Intel SoC + Android partitions + Renesas VIP + tuner/GPS/SXM/eth-switch).
This is a whole-ECU bundle that the radio installs into itself. Foreign-ECU calibrations ship as
separate GM packages, not in this bundle.

### Installed-module inventory on radio (18 modules)

Source: live Y181B radio, `update_cache/update/moduleinfo` pulled from `/cache` (timestamp field
written 2026-11-12 13:10 AKST), directly read [V].

- **Module 52** reports `MVL88Q5050_globalB_234702AB_02_09_1003` (part 85759612, DLS AA) =
  **Marvell 88Q5050**, not BCM89551. The switch IC is board-variant (BCM89551 on MY22/DV boards,
  88Q5050 on MY23+; see [`ethernet_networking.md`](ethernet_networking.md)). The part number is
  the same across variants. Module identity is the updater's report, not a chip read. Live
  `init.svc.ethmvlctrlmgr=running` / `ethctrlmgr=stopped` (adb) agrees.
- **Not in the 15-row package table:** 53 `SOC_ANDROID_ODM` (part 0, DLS AA), 54
  `SOC_ANDROID_ACPI` (part 0, AA), 81 `FIDM` (84961617, AA, version `6`). The delivery manifest of
  every observed package (Y177, Y181, Y181B) omits module IDs 53 and 54. They ride inside another
  module's image, which agrees with their `part 0` runtime report. Module 81 reports a real part
  number. No package data establishes names/signing tiers for these three.
- **Naming:** the radio calls module 72 (85738845, DLS AB, version `2344`) `SOC_BOOT` and module
  23 (86331652) `SOC_ANDROID_BOOT`. Module 24 is `SOC_ANDROID_BOOTLOADER_UTILS`. The package-table
  labels `SOC_BOOT` (23) / `SOC_ABL` (72) / `SOC_UTILS` (24) are the package-side names.
- **Modules 28/29/51** are listed in the package table with the USB package's part numbers
  (85843750 / 85121980 / 85155539). The radio currently reports `TUNER_XM` 86404694 (DLS AC), `GPS`
  part 0, `TUNER_DIGITAL` part 0 (DLS AA each). The installed set differs from this package for
  those three. The hardware variant value `0xB1020260` has SXM 1, GPS 0, DAB 0 and HD 0
  ([`vehicle_config.md`](vehicle_config.md)). These flags agree with a valid part in slot 28 and
  part 0 in slots 29 and 51 (see [Open conflicts](#open-conflicts)).
- **Installed versions:** VIP_BOOT (71) 85056831 DLS AA `B2.9C.01.01` (build 23Jul28-1212, image
  `bolo`); VIP_APP (1) 86331656 DLS CN `2B.B5.01.01` (build 25Jun19-2209); SOC_HOSTOS (21)
  85098662 DLS BM `INTEGRITY IoT 2020.18.19 MY22-026`.

### Measured package component sizes (2026-11-17)

These are read-only file-size checks of the local Y175 and Y181B `USB_Files` packages (module ID in hex):

| Component / module ID (hex) | Y175 part / file bytes | Y181B part / file bytes |
|---|---|---|
| SOC_VBMETA / 38 | 85759606 / 1,688 | 86331644 / 1,693 |
| SOC_ACPIO / 37 | 85759610 / 2,852 | 86331630 / 2,850 |
| TUNER / 33 | 85155539 / 673,191 | 85155539 / 673,191 |
| SXM / 1C | 84999468 / 824,608 | 86404694 / 2,237,910 |
| GPS / 1D | 85121980 / 936,516 | 85121980 / 936,516 |
| ETH_SWITCH / 34 | 85759612 / 1,497,632 | 85759612 / 1,497,632 |

These are packaged file sizes, not decoded payload sizes, flash allocations, or established CAN
transfer lengths. SXM is modest relative to Android images, but distinct from the roughly 1.5 KB
slot 0C feature-calibration container. Small size does not establish suitability for an isolated
write. VBMeta belongs to verified boot, and the update route for peripheral firmware must be
traced. This size check did not attempt a firmware-component write. CAN calibration acceptance
does not establish that module 1C uses the same programming path.

## SXM stock-file CAN attempt — 2026-11-17

**Result: no SXM firmware write.** A direct-CAN attempt against the current VIP application
reached RequestDownload, but the VIP rejected the first TransferData block. This establishes
rejection on the tested application-mode calibration route, not impossibility through a different
bootloader or internal update route.

Fresh F182 identified SXM module 1C as part 84999468/DLSAC. All 14 LTZ calibration identities
matched the pinned stock set, and baseline PEC was 0000. The matching Y175 USB file is 824608
bytes, SHA-256 `d9d30c1de45fae2beb66418c9bef74788770171d69357d40f4d3cf1f5873c094`. The file
starts with zero bytes rather than a 0301 calibration header. Moria found no recognized structure
or extractable payload. Its entropy observation alone does not establish encryption.

The test retained the 32-frame CAN harness at 500 kbit/s. It used tester F1, extended session and
granted security profile 01. It then received positive FF01, 021E, 8502, 280301 and 1002 responses.
The test made no verifier-marker RAM writes.

| Test | RequestDownload | First 1022 file bytes in 36 01 | Immediate F0F1 |
|---|---|---|---|
| Exact unmodified SXM OTA file; declared 824608 bytes | `34 00 44 00000000 000C9520` → `74 20 0F FF` | `7F 36 72` | `000A` |
| Separate target-gate probe: 1457-byte stock slot 0C container with only header module ID changed 000C→001C | `34 00 44 00000000 000005B1` → `74 20 0F FF` | `7F 36 72` | `000F` |

The second input was a diagnostic gate probe, **not an SXM firmware container**. Neither test sent
further blocks or TransferExit after rejection. A positive 34 response therefore did not establish
acceptance of the file type or target.

Static correlation in VIP_APP 85759599 (RH850, Ghidra image base 0; SHA-256
`d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239`): file 56D2C requires the 0301
header and sets PEC 000A otherwise. File 56CCA accepts only module IDs 02–0F and sets PEC 000F
otherwise. 56D50 calls these gates before signature validation. First-block handler 4F174
returns NRC 72 when that parser fails, before its payload-processing call 8615C. File offsets are
not runtime addresses (runtime = file + 27A7A for this image).

Cleanup rewrote the unchanged, pinned stock slot 0C: `76 01`, `76 02`, `77`. F182 remained
byte-identical. An immediate post-restart status read timed out. Settled reads then confirmed all
14 F0F0 statuses 00 and F0F1/F0F2 both 0000.

Immediate cleanup returned `7F 10 22`, `7F 28 7F`,
`7F 85 7F`. Later 1003 and 8501 succeeded, 280001 returned `7F 28 22`, and 1001 succeeded.
Communication re-enable was not positively acknowledged. This attempt included no
power cycle or SXM audio-function test.

Separate mounted-image evidence: Y175 `libpal_swupdate_sxm.so`, SHA-256
`c4a0d8568154ac2f4b2471fb68e213b330d1fe63231f75143ed4961eca8facbf`, is x86-64 ELF. Export
`swu_update_sxm` at virtual address E4C30 consists of `mov eax,0xB; ret`. It performs no write
through that export. The meaning of return code 0B and any alternate SXM update implementation
remain unresolved. This is static image evidence, not a live call of that export.

**Full-USB result:** the normal Y175 package completed with CAN-supplied RUN
and the USB battery-ignore marker. Android changed slot B→A. The check after the mute-hold restart verified stored update status 1/99%/error 0
and clean CAN calibration status. The recovery
script scheduled SXM 28/84999468, but the per-module log was not readable. Whether the script rewrote SXM or skipped the
same version is unresolved. This is not a T1/CAN-only or SXM-only write. The owning
full-update observation is in [`ota_update_stack.md`](ota_update_stack.md) (Y175 full USB update
bench observation).

## CalDef evidence for the orchestration role

From [`../reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/caldefs/`](../reference/):

- **GIS-658 `InfotainmentProgMaster_GlobalA`** — infotainment as **"Programming Master"** over
  GMLAN: `DEREGISTER_DURATION` ("Master waits for other Networked Devices"), `WAITING_ON_GMLAN`,
  `WAITING_ON_CLIENT` ("client reset to go to boot mode"), `NO_SWITCH_PROG_MODE`,
  `PROGRAMMING_ENABLED`, signing cert. Other ECUs are "clients" it enables into programming mode
  and feeds files. [C]
- **GIS-763 `InfotainmentProg_GlobalB`** — "Infotainment self programming." Holds
  **`GIS763_Gateway` = 69 (0x45)** = "Diagnostic Address of the CGM"; SecurityAccess timers
  (`WAITING_FOR_SECURE_ACCESS`, `WAITING_ON_SESSION_KEYS`, `WAITING_FOR_SEED`),
  `WAITING_FOR_PROGRAMMING_SUPPORT`, `WAITING_FOR_ECUS_TO_WAKE`. Pared-down
  `Immobilizer1/2_Address` cals show per-ECU targeting existed. The infotainment addresses the
  **gateway** and does the seed/key unlock. [C]
- **GIS-887 `RemoteProgrammingHMI_GlobalB`** (OTA GB **Phase 2**) — introduces the **RRM (Remote
  Reflash Master)** + infotainment state **`RemoteReflashProgramming`**; infotainment (UIM)
  monitors the **RRM's FSA heartbeat** and is the **HMI/consent/scheduling/status** surface, with
  `DU_Progress = RunningInternal|RunningExternal` (flash of the infotainment itself vs external
  modules). The main programming work moves to an RRM/FSA actor. The infotainment moves to an HMI role. [C]
- **GIS-797 / GIS-787** — OTA update-check cadence + reflash-completion display timer (HMI only).
  `GIS768_Remote_Reflash_Feature = TRUE` + `IgnoreCurrentPartNumberCheck = TRUE` are the enabling
  flags. [C]

**Reading:** the orchestrator moves **infotainment Programming Master (Global A) → infotainment
self-programming addressing gateway 0x45 (Global B Phase 1) → RRM/FSA with infotainment as HMI
(Global B Phase 2)**. The FSA `ProgrammingMaster` service on the radio (`.100:9011`) and
`RemoteReflash`/`RemoteReflashUI` on other nodes match the Phase-2 RRM model.

**[P]** Live RE and a live port scan show that the FSA `ProgrammingMaster` catalog entry
(`.100:9011`, serviceId 1006) is dead code on this build. It is never instantiated, and port 9011 is never
bound. Only 9002/9010/9016 LISTEN in one scan. FSA listener state depends on the capture:
another Y175 capture found the whole FSA stack idle
with 9010 also absent (see `VERIFICATION.md`). Port 9011 is absent in both captures.

This is consistent with the Phase-2 model: Global B uses
the infotainment in an RRM/FSA HMI role, and the Programming
Master service class ships unused. The single copy of the detail is in [`fsa_protocol.md`](fsa_protocol.md).
`RemoteReflash` is FSA `9012` (Android as client dialing `.102`, telematics).

**[U] OTA reflash-trigger verdicts:** this document does not reproduce them. They cover the
network→install path analysis, the `UpdateServiceImplGB.install()` missing permission check, the
`InstallRunner` trace, the `DevCaloverrideInstaller` (containerType 2) signature-skip and
`USBNotifier` check, and the hardware-enforced GHS rollback counter. The net result relevant to the
roles question is that no unauthenticated-Ethernet-peer path to trigger a reflash on this
build is confirmed. See [`security.md`](security.md) and [`ota_update_stack.md`](ota_update_stack.md); research:
[`../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md`](../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md#where-the-facts-live-now-pointers-only),
[`../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`](../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md).

## GM dealer service programming (SPS2) — official procedure

From GM service data (ALLDATA *Control Module References → Programming and Setup*):

- **A11 Radio — USB-mediated SPS, not a straight bus push.** SPS2 generates the payload. A copy goes
  to a **USB stick** ("USB File Transfer"), and the infotainment installs it itself. The procedure requires an **EL-52100 MDI 2** (the older EL-47955 MDI **fails**). It requires a USB **FAT32 ≥16 GB** (USB
  3.x recommended). The vehicle must be OFF, in PARK, with the doors closed. A *maintainer* must keep the voltage stable. Flow: SPS →
  *A11 Radio – Programming* → USB copy → move to vehicle → ignition/infotainment ON → on-screen
  "Update" → Clear DTCs → **reset the Manufacturer Enable Counter (MEC) via GDS2** → ignition OFF,
  RAP off, fob removed, 5-min wait. First, check *Settings → Updates* for a pending OTA.
  To recover from failed programming, de-power the module ≥10 min (fuse/connector/battery). Then retry.
- **T3 Audio Amplifier — standard SPS**, no USB, no MEC: ignition OFF → SPS *T3 – Programming* →
  Clear DTCs.
- **MDI 2 relevance:** the repo's `tools/mdi2_client/` speaks to the same dealer tool family. The
  USB-SPS/MEC flow differs from a plain UDS `$34/$36` push, and MEC state matters after programming.

This dealer path is orthogonal to the GHS/`gm_update_engine` OTA machinery
([`ota_update_stack.md`](ota_update_stack.md)).

## Global B provisioning & SPS/DPS economics [X]

External write-up (Snipesy / Surreal Development, *The ABCs of Global B*, 2026-06-16, CC0 1.0) —
Global B lineage, circle of accountability / SDAC / DTC U1962, `$27` against the gateway vs
per-ECU, SPS3 pricing and bypass, cloud-auth composition — is summarized with caveats in
[`external_references.md`](external_references.md). Points that bear on this doc:

- The author's model, in which `$27` always goes against the central gateway, is Cadillac-specific / unconfirmed
  here. On this platform the DPS capture shows `$27` as a **per-ECU** exchange (seed/key direct to
  ECU `0x80` radio — `LIVE_DPS_CAPTURE_ECU80_AUG2026.md`, which captures only ECU `0x80`).
- The author's SDGM = CGM equation agrees with this vehicle: the fuse label `CGM` is on the feed of
  the K56 Serial Data Gateway Module (`ALLDATA BBM` p.215). The "SGM" part of the equation does not
  apply here. In this repo, "SGM" = Shanghai-GM (SAIC-GM regional key backend, `tisvcsv4.dll`). This
  is a name collision. CGM = CAN `0x45` per CalDef (above).
- The author's "telematics module performs the actual OTA download, radio only kicks off the
  campaign" agrees with the Cloud → telematics → `gmConnectionService` → `gm_update_engine` chain above.

## Open conflicts

1. **CAN `0x45` identity.** CAN `0x45` = CGM per GIS-763 CalDef ("Diagnostic Address of the CGM") [C], consistent with `vehicle_network.md` (Join points) and `security.md`. The CGM is the K56 Serial Data Gateway Module. The telematics module is K73, a different module (`ALLDATA BBM` p.215, 508, 526). Open: a correlated CAN and Ethernet capture that links CAN `0x45` to the `CGM_ETH` addresses. "CGM executes foreign reflash" = unverified (no live multi-module OTA capture).
2. **SXM part number across package/installed.** Package table module 28 SXM = 85843750 (`firmware_versions.md` DPS list; Y181 `delivery_manifest.csv` module 28). Y175 package SXM = 84999468 / 824,608 B and Y181B package SXM = 86404694 / 2,237,910 B (size table above). The live radio reports `TUNER_XM` 86404694 (DLS AC). 85843750 matches neither the Y175 nor Y181B measured package. Unreconciled.
3. **Module 29/51 installed vs package.** Radio reports `GPS` part 0 and `TUNER_DIGITAL` part 0, vs package GPS 85121980 / TUNER 85155539 (Y181 `delivery_manifest.csv` modules 29/51). The hardware variant flags GPS 0, DAB 0 and HD 0 show that the radio has no installed options for slots 29 and 51 ([`vehicle_config.md`](vehicle_config.md)). The A11 X2 (IOK) view shows a GPS antenna input (`ALLDATA BBM` p.236). Open: the function that slot 29 programs, because the radio has a GPS antenna input and the GPS flag is 0.
4. **Whether modules 53/54/81 ship as package parts** — not established.

## Unverified

- `moduleinfo` table (18 modules; `/cache` export timestamp): the source `/cache` export is not retained in the evidence roots — needs: the retained `/cache` moduleinfo export. (The version strings themselves match the Y181 VIP files.)
- SXM stock-file CAN attempt (34/36 requests, `74 20 0F FF`, `7F 36 72`, `F0F1 000A/000F`, cleanup NRCs; `000C9520` string): no CAN log is retained (the string appears only in this doc) — needs: the retained bench CAN capture of the attempt.
- "CGM executes foreign-ECU reflash" — needs: a live multi-module OTA capture (Open conflicts #1).
- CAN node `0x45` and the Ethernet addresses with the firmware labels `CGM_ETH` and `CGM Host Processor` are all K56 — needs: a correlated CAN + Ethernet capture.
