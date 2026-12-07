# VIP-SoC IPC & GHS Hypervisor

Scope: the dual-processor architecture of the GM Info 3.7 (gminfo37) radio, the Renesas RH850 VIP MCU and its PLC/calibration data, the VIP-SoC IPC link and channel map, and the GHS INTEGRITY Type-1 hypervisor (binary, `/dev/ghs`, GHS-Android connection map, VP crash decode).
Boot ordering and GHS init tasks live in [boot_chain.md](boot_chain.md); component specs in [hardware_specs.md](../hardware/specs.md).

Evidence tags (as used in the sources): [C] live-confirmed on a running unit, [FW] firmware/static extraction, [INF] inferred, [X] external source, [UNVERIFIED] not established. "UNVERIFIABLE-FROM-LIVE" = not observable from a locked Y175 user shell.

Related: [boot_chain.md](boot_chain.md), [hardware_specs.md](../hardware/specs.md), [security.md](security.md), [fsa_protocol.md](fsa_protocol.md), [ethernet_networking.md](ethernet_networking.md), [can_network.md](can_network.md), [firmware_versions.md](firmware_versions.md), [ota_programming_roles.md](ota_programming_roles.md), [vehicle_config.md](vehicle_config.md), [emulator.md](emulator.md), [eeprom_i2c_security.md](eeprom_i2c_security.md), [../hardware/teardown.md](../hardware/teardown.md) (owns the IPC Channel Map), [../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md).

---

## 1. Dual-Processor Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│ Intel Atom x7-A3960 (SoC)                                      │
│ ┌─────────────────────────────────────────────────────────────┐ │
│ │ GHS INTEGRITY IoT 2020.18.19 MY22-026 (Type-1, bare-metal) │ │
│ │ ┌───────────────────┐  ┌──────────────────────────────────┐ │ │
│ │ │ GHS Tasks (14+)   │  │ Android 12 (Guest VM)            │ │ │
│ │ │ AVB verify        │  │ AAOS + Harman + GM services      │ │ │
│ │ │ kethernet TCP/IP  │  │ CarPlay (CINEMO/NME)             │ │ │
│ │ │ IPU4 camera       │  │ Android Auto (AOSP)              │ │ │
│ │ │ TEE keymaster     │  │ OnStar / Diagnostics             │ │ │
│ │ │ GHS cal service   │  │                                  │ │ │
│ │ │ GHS logger        │  │                                  │ │ │
│ │ └───────────────────┘  └──────────────────────────────────┘ │ │
│ └─────────────────────────────────────────────────────────────┘ │
└─────────────────┬───────────────────────────────────────────────┘
                  │ HDLC over UART /dev/ttyS1 (19 IPC lchannel entries, protocol v16)
┌─────────────────▼───────────────────────────────────────────────┐
│ Renesas RH850/F1K (R7F7015873AFP) — VIP MCU                     │
│ Power management, CAN gateway, early boot, EEPROM, PLC timers  │
└─────────────────────────────────────────────────────────────────┘
```

The Intel Atom x7-A3960 SoC handles all application-level processing under a GHS INTEGRITY Type-1 hypervisor. The Renesas RH850/F1K VIP MCU manages power sequencing, the CAN bus gateway, early boot, EEPROM access and PLC timers. The two communicate over HDLC on UART `/dev/ttyS1`; `/vendor/etc/ipc4.cfg` defines 19 IPC lchannel entries (indices 0, 2–17, 19, 20; indices 1 and 18 absent), protocol version 16. Observed channel roles: `hardware/teardown.md` IPC Channel Map. The GHS hypervisor runs bare-metal on the SoC; Android 12 runs as a guest VM alongside 14+ native GHS tasks (AVB verification, Ethernet networking, camera, TEE keymaster, calibration services, logging). The GHS task list and init order are in [boot_chain.md](boot_chain.md).

### 1.1 Functions that survive an Android reboot

Basis: the GHS camera bypass (§1.2) and the GHS/VIP task split in [boot_chain.md](boot_chain.md).

GHS/VIP-dependent (operate at hypervisor/VIP level; remain functional while Android is rebooting or crashed):

- Turn signal chimes
- Door chimes
- Seatbelt chimes
- Reverse backup camera
- 360 surround view

Android-dependent (require the guest VM):

- Climate display
- Steering wheel button processing
- Navigation
- Audio playback / media
- CarPlay / Android Auto

### 1.2 GHS camera bypass

The backup camera works **during Android reboot**. GHS receives CAN gear position and directly controls the display overlay, independent of the Android guest. The `earlyEvs_harman` module exists but is **commented out** in the configuration; GHS handles the camera directly without it. GHS also renders the "return to dealer" / recovery error screens (see [boot_chain.md](boot_chain.md), Error Screen Architecture).

---

## 2. VIP MCU (Renesas RH850/F1K)

Identification: **R7F7015873AFP**, marking **15873**, 176-pin LFQFP. **TM52176 is a trace code.** Owner-reported VIP console TX is **pin 52 / P1_9 / RLIN34TX**; pin 53 provides the matching RX function, with reception unverified. Package evidence, manual and full UART table: [hardware teardown](../hardware/module/vip_mcu.md#2-uart-rlin3-pinout).

Pin-map discrepancy vs. owner bench identification: Renesas RH850/F1KH and F1KM 176-pin LQFP datasheet (Table 2A.1, renesas.com/document/dst/rh850f1kh-rh850f1km-datasheet) lists pin 52 as P1_9 / DPIN20 / INTP21 only, with no RLIN alternate function; it places RLIN34TX at pin 88 (P8_9) primary and pin 171 (P12_2) alternate, RLIN34RX at pin 87 (P8_8) primary / pin 170 (P12_1) alternate, RLIN35TX at pin 8 (P11_8) primary / pin 74 (P1_5) alternate. The R7F7015873AFP is RH850/F1KM-S4; the public datasheet covers F1KH/F1KM, and alternate-function assignments can differ between sub-families. The pin-52 RLIN34TX identification is bench-observed, not from the F1KM datasheet.

Role: power, CAN gateway, early boot, EEPROM. The VIP manages the power-state machine (VIP `SS_LOG` `st=` states incl. `Propulsion`/`Accessory`/`OffModeActive`; [`../hardware/module/vip_mcu.md`](../hardware/module/vip_mcu.md) §4.5).

Low-power sleep [X, external — different platform, not measured on this A11 unit]: a Cadillac
RH850-VIP deep-sleep/sub-mA report is cited in [qualcomm_cadillac_platform.md](qualcomm_cadillac_platform.md); not applied as evidence here.

Power/lifecycle independence of AAOS: VIP firmware and bench CAN tests establish that power/lifecycle processing runs independently of AAOS. The driver-door/off sequence can initiate SoC shutdown; a mute-hold CAN sequence can request reset. Not replaced by a physical measurement of individual supply rails. See [can_network.md](can_network.md) and the VIP lifecycle evidence in `hardware/teardown.md`.

### 2.1 VIP firmware identity and security function

Summary only; the full security analysis is chartered to [security.md](security.md) and EEPROM/MEC to [eeprom_i2c_security.md](eeprom_i2c_security.md). Version/part tables: [firmware_versions.md](firmware_versions.md).

- VIP_APP part numbers/builds: Y177 86283151 (build 25Feb28-0330); Y181 86331656 (build 25Jun19-2209, live Y181 bench radio VIP_APP module 1 version `2B.B5.01.01`). VIP_BOOT 85056831, SOC_HOSTOS 85098662 and SOC_ABL 85738845 are identical across Y177/Y181 (`firmware_versions.md:116,153`).
- Y175 radio's own VIP_APP is `2B.175.1.5` (build 24Apr23-2202, `evidence/enumeration/Y175/Y175_VIP.log:6-7`). The July 2024 UART capture `evidence/enumeration/VIP_log_2B.174.4.1_10JUL24.txt` is `2B.174.4.1` (Build 24Mar22-0256), an older VIP_APP.
- VIP seed/key validation body (Y181 VIP_APP, Ghidra on sha256 `dbdbb9da`): one copy resolves as `FUN_000b6bcc` (entry `0x000b6bcc`, 744 bytes); a near-identical second copy begins near `0x000b67d0` and is left undefined by Ghidra. Each copy calls helper subroutines `0x000b6652` and `0x000aee28`, and invokes a 4-byte `return 0;` stub `0x000b67cc` at call sites `0x000b6b02` and `0x000b6e7e`. `0x000ecd84` is a generic RTOS mutex primitive (411 call sites; Ghidra get_function_xrefs on VIP_APP sha256 `dbdbb9da`), not part of a validation chain. On successful validation RAM flag `0xfebd3e05` is OR'd with `0x80`.
- Y177 vs Y181 VIP firmware differs by 549,518 bytes (28.4% of the image) — unrelated VIP changes, not a security re-enablement. The hypervisor layer is unchanged between them.
- The validator belongs to the ADB/MEC certificate path: SoC-side `gm_adb_auth_init` / `is_secure_mode` is driven by the EEPROM-stored MEC → VIP MEC response on DID `F1A0`; it does not set SELinux mode ([`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md) §2.3.7; [security.md](security.md)).
- Live evidence [C live-Y175 2026-10-05]: VIP internals are UNVERIFIABLE-FROM-LIVE, but the VIP boot log (evidence/enumeration/Y175/Y175_VIP.log) shows the RH850 side of the handshake: `J6_prv_ProtoKey:Protokey transmitted to SoC` (repeating), `SbaTicketValidation validation failed: 0x0`, `Receives invalid seed [1/2] from BCM`. `gm_protokey` is live on the SoC (root, domain `gm_protokey`; `evidence/enumeration/Y175/enumeration_report.txt:7716`, PID capture-specific).
  - PROTOKEY module (repo RE, `research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` §4.3): VIP security key management module, initialized before SBAT in the VIP module init order (`... -> PROTOKEY -> SBAT -> ...`, §3). Normal mode (MEC=0x00): the VIP requests a seed from the BCM over GMLAN, validates the seed/key exchange, and transmits the result to the SoC via IPC channel `SERIAL_IPC_PROTO_KEY_CHANNEL`. Bypass mode (MEC=0xFF): a fixed 0xFF seed is returned and BCM communication is skipped. SoC-side `/vendor/bin/gm_protokey` receives the seed over GHS IPC (`/dev/ghs/ipc`); the result affects ADB shell access. The bench log line `Receives invalid seed [n] from BCM` with no BCM present is consistent with normal-mode seed requests going unanswered. `gm_protokey` runs as root on the SoC (`evidence/enumeration/Y175/enumeration_report.txt:7716`; PID is capture-specific).
  - No GM publication, TSB, or NHTSA filing uses the name "PROTOKEY"; no public source names CAN IDs `0x457`/`0x458` or identifies the MY22-24 Silverado 2500HD BCM supplier. Global B DBC files are not publicly available.
- MEC = Manufacturer Enable Counter (see [security.md](security.md#mec-manufacturer-enable-counter)).
- PLC = power-level control / VIP-SoC power handshake.

### 2.2 PLC Timers

Source: `evidence/enumeration/Y175/Y175_VIP.log:82-88` (`plc_timer_value for ...`).

| Timer | Duration |
|-------|----------|
| SoC SOH Timeout | 1500 ms |
| Shutdown Timeout | 3500 ms |
| Startup Timeout | 6000 ms |
| Unmount Timeout | 800 ms |
| Emergency Unmount Timeout | 100 ms |
| Hypervisor Startup Timeout | 300 ms |

### 2.3 VIP Calibration Values

`cal_` values stored in EEPROM/NVM, applied at every boot (controls power management, CAN parameters, timing; updated independently from Android OTA). The values below are from `evidence/enumeration/Y175/Y175_VIP.log:18-49`. The total count ("31") is in Open items / Unverified. Full CalDef/VIP-cal tables belong to [vehicle_config.md](vehicle_config.md).

**Power:**
- `cal_background_sleep_timeout_sec` = 10
- `cal_sleep_fault_timeout_sec` = 900
- `cal_startup_fault_timeout_sec` = 15
- `cal_suspend_to_ram_en` = 1
- `cal_str_min_temp_threshold` = -10

**Infotainment:**
- `cal_veh_initiated_local_infotainment_timeout_sec` = 600
- `cal_user_initiated_local_infotainment_timeout_sec` = 600

**Display:**
- `cal_cluster_animation_ignore` = 0
- `cal_rsi_animation_ignore` = 1

**Debug:**
- `cal_vin_relearn_en` = 1
- `cal_maximum_flush_fault_time` = 36000

### 2.4 VIP Calibration Index System

Indexed groups sent VIP→SoC at every boot (4 listed below; full set — see Unverified):

| Index | Size | Description |
|-------|------|-------------|
| 0 | 154 B | System config |
| 1 | 128 B | Audio/chime |
| 2 | 17 B | Mic |
| 3 | 21 B | DTC mask |

### 2.5 Calibration-write pipeline is VIP-orchestrated but SoC-collaborative [C 2026-12-02, bench]

A full 14-slot custom calibration write (`cal.write`, `0x613/0x614` XCP header-verifier RAM-write
for modified containers) was captured on an RX-only VIP debug UART at 115200 8N1 over the whole
operation. Evidence: [`../research/eeprom-calibration/vip_uart_cal_write_20261202.log`](../research/eeprom-calibration/vip_uart_cal_write_20261202.log)
(filtered from the 2723-line raw capture). The capture file's own header labels the port
`/dev/ttyS1 pin 10, 115200`; that label conflicts with §3.1 (`/dev/ttyS1` = 1 Mbps HDLC IPC,
root-only) and the pin-52/115200 RLIN34 console in [`../hardware/module/vip_mcu.md`](../hardware/module/vip_mcu.md) — see Unverified. The write is **not** a VIP-local store operation — the
VIP is the CAN diagnostic front-end and orchestrator, but it streams the calibration to the SoC
over **SPI-IPC** and the SoC is an active participant.

**Terminology (VIP_APP):** **J6** is VIP_APP's name for the SoC-side peer, so the `J6_CDD` log tags
are the VIP's complex-device driver for that SoC peer (the `Protokey transmitted to SoC` and
`Calibrations … sent to SOC` lines come from J6_CDD). **SPI-IPC** = the SPI bus carrying
interprocessor communication (IPC) to the SoC, so `evSpiIpcTx` is a VIP→SoC transmit over SPI-IPC.

- **Diagnostic engine:** the VIP `EXT_DIAG` state machine services the UDS programming sequence
  (`$34` RequestDownload -> `$36` TransferData -> `$37`). Per slot: `WAIT_FOR_SERVICE_$34` ->
  `WAIT_FOR_FIRST_SERVICE_$36`, then per block `evt=evMode36` -> `CAL_UPDATE_INIT_QUEUED` (slot's
  first block) / `CAL_UPDATE_DATA_QUEUED` -> **`evSpiIpcTx`** -> `WAIT_FOR_NEXT_SERVICE_$36`.
- **VIP -> SoC forwarding:** every queued cal block is transmitted to the SoC (J6) over SPI-IPC
  (`evSpiIpcTx`). For the 14-slot write the capture shows 28 programming sub-sessions (~2/slot),
  51 `evMode36` events, 340 `CAL_UPDATE_DATA_QUEUED` blocks and **198 `evSpiIpcTx`** forwards.
- **Finalize handshake:** the write does not complete VIP-locally. `CAL_UPDATE_WAIT_FOR_FINALIZE_RESPONSE`
  -> `evSpiIpcTx` -> the SoC answers with `evCalUpdateStatus`, then `EXT_DIAG` returns to `WAIT_FOR_SERVICE_$34`.
- **Coordinated apply/reset:** after the last slot the VIP sends `IPC_ID_RequestEmergencyUnmount`
  to the SoC and waits for the SoC's `Received Emergency Unmount Ack SOC` before issuing
  `ShutdownType: 2` and a VIP software reset (`BRR_RESET_REASON_VIP_SOFTWARE`, boot counter
  increments). On reboot the VIP re-reads the indexed groups (observed `GetCal Index 0..14` =
  15 groups, corroborating §2.4) and syncs them to the SoC (`Calibrations download response
  successfully sent to SOC` / `Calibrations synced message successfully sent to SOC`).

A calibration write requires the SoC booted and responsive on the IPC: it participates in every
block, the finalize response, and the unmount ack. The `0x284` precondition holds system power-mode
*off* during programming, but the SoC is awake (held by the keepalive) and in the loop. The ProtoKey
seed exchange is also transmitted VIP->SoC during this window (`PROTOKEY` / `J6_prv_ProtoKey:Protokey
transmitted to SoC`), consistent with §2.1.

**Transport note:** the VIP log names the VIP→SoC transport for this path `SPI-IPC` (`evSpiIpcTx`
events), whereas §3.1 documents the VIP-SoC IPC link as HDLC-over-UART on `/dev/ttyS1`. The RX-only
debug UART shows the VIP's own `evSpiIpcTx` events, not the wire. Reconciliation — see Unverified.

---

### VIP calibration checks (Y181 APP, static, 2026-12-03)

Source: static trace of the Y181 VIP_APP (`86331656`); specific function offsets are not recorded
in this doc — see Unverified.

The VIP validates the initial calibration header on the RH850 before it authorizes
SoC initialization. It hashes the calibration payload as blocks arrive and checks the
digest at transfer exit. The final transfer result also depends on the SoC's reply to
the VIP finalization request. That reply completes a separate stage from the VIP's
local validation. The new trace corroborates the direction of the handoff in §2.5.

### AAOS calibration file checks (Y181B, static)

Source: static analysis of the named binaries on `/Volumes/Y181B_cleanroom` (`diagnosticsd`,
`calserviced`, `DelayedWKSApp.apk`); function offsets not recorded here — see Unverified.

| Component and function | Observed result |
|---|---|
| `diagnosticsd` · `CalibrationProgrammer::handleFinalize()` | Hashes the received module with SHA-256 and compares the expected digest. A mismatch reports `Message Digest Failure for Module ID`. Success reaches `addNewAvailableModule()`, which calls `GMCalibrationManager::setNewModuleIDAvailable()`. |
| `calserviced` · `processZippedModFile()` | A zero header length returns before decompression or a database write. A short header read has a separate error. On success the routine reaches `storeModData()` and `apply_overrides()`. |
| `DelayedWKSApp.apk`, `classes2.dex` · `Envelop.SignedCalibration.verify()` | When signature checking is active, the Java verifier checks the signed header using SHA256withRSA. On failure it prints `mCalSignedHeader verified failed` and returns false before checking the payload digest. |

The trace records 14 `evCalUpdateStatus` events. It does not identify the Java verifier as their source or as a participant in that transfer. The examined mismatch branches contain no request to the VIP for an XCP verdict. The diagnostic receiver's digest comparison alone does not establish who authenticated the expected digest.

### Startup calibration status (Y181, static, 2026-12-02)

At startup `calserviced` evaluates the recorded override state of the 14 expected
module slots and reports it to the VIP. The VIP System State component (`SS_SWC`)
uses the report to update its calibration-valid flag.

| SoC report | Recorded programming state | VIP flag |
|---|---|---|
| `0` (`GREEN_BOX`) | Query succeeds and all 14 slots lack overrides | Clear |
| `1` (`INVALID`) | Only some slots have overrides, or the query cannot determine the state | Clear |
| `2` (`VALID`) | Query succeeds and every expected slot has an override | Set |

On the startup-fault path, a clear flag can lead to `SystemState=NoCalibration (0xe)`.
The VIP can also restore the flag from a checksum-valid saved system-state record.
The report describes recorded programming completeness. Individual parameter validity
is a separate check. The [Y175 recovery log](vehicle_config.md#4-calsets-clear--recovery)
records the corresponding bench symptom.

## 3. VIP-SoC IPC

### 3.1 Link parameters

| Parameter | Value |
|-----------|-------|
| Transport | HDLC over UART `/dev/ttyS1` |
| Channels | 19 lchannel entries in `/vendor/etc/ipc4.cfg` (indices 0, 2–17, 19, 20; 1 and 18 absent); observed roles: `hardware/teardown.md` IPC Channel Map |
| Protocol | Version 16 (`protocol_version=0x10` in `/vendor/etc/ipc4.cfg`) |
| IPC version / API | 4.1.0 / API 0404 |
| Framing | HDLC |
| Window size | 5 |
| IFRAME timeout | 50 ms |
| UFRAME timeout | 20 ms |
| Line rate | 1 Mbps (VIP `IPCServer` on /dev/ttyS1; confirmed: `hardware/teardown.md`). |

**Module init order:** SS_SWC -> PLC -> J6_CDD -> IPC_S -> AMP_MGR_SWC -> PROTOKEY -> SBAT -> IOHWAB_MIC -> NAV

The channels carry power management commands, CAN messages, calibration data and vehicle state between the two processors.

### 3.2 Channel assignments

Source: UART-derived channel map ([../hardware/teardown.md](../hardware/teardown.md#ipc-channel-map-from-vip-uart-log)).

| Channel | Observed role |
|---------|---------------|
| 2, 16 | PlayAnimation events |
| 5 | Ethernet state |
| 6 | Diagnostics (UDS SID/DID) |
| 8 | Calibration download |
| 9 | ProtoKey |
| 13 | OTA / remote reflash |
| 14 | Boot reason |
| Others | Initialization/XON observed; no complete service assignment established |

Android-side channel 3 = vehicle signals (`/dev/ipc/ipc3`), see 3.3.

### 3.3 Android-side userspace stack

- **No N_HDLC in the guest kernel.** Confirmed 2026-09 from the real Y181B kernel `.config`: no `N_HDLC` line discipline is compiled into the Android guest kernel. The VIP/RH850 HDLC framing terminates below the Android guest (GHS-side `VIP_InitialTask`); on the Android side the link is a **userspace** protocol. Not a kernel driver dependency.
- `IPCServer` ("GhsComms", `GhsCommsRx/TxThread`) multiplexes numbered logical channels over the UART-backed link and exposes them as `/dev/ipc/ipcN` sockets; `libipc.so` (ipcLib 3.0) clients connect to those per-channel Unix sockets (not a `/dev/ipc` char-dev client; [emulator.md](emulator.md)).
- `/vendor/etc/ipc4.cfg`: `com_device=/dev/ttyS1`, `com_speed=1000000`, `protocol_version=0x10`, `socket_prefix=/dev/ipc/ipc`, control interface `/dev/ipc/ctrlif_s` (gid `vehicle_network`), **19 lchannel entries, indices 0, 2–17, 19, 20** (indices 1 and 18 absent; `/Volumes/Y181B_cleanroom/os/vendor/etc/ipc4.cfg:14-32`). `IPCServer` strings also reference `/dev/ghs/ipc` and `/dev/ttyS4`; the authoritative backing device per config is `/dev/ttyS1`. [FW]
- The GM VHAL (`android.hardware.automotive.vehicle@2.0-service-gm`, runs as user `vehicle_network`) opens **`/dev/ipc/ipc3`** = lchannel index 3, gid `vehicle_network`: the vehicle-signal channel. The Android guest sees only cooked signals over channel 3; the far end of `/dev/ttyS1` owns the physical CAN. Far-end "VIP MCU" identity is prior project analysis, [INF]/[GM] for this build. [FW for guest half]
- `/vendor/bin/ghs_set_is_virt.sh`: `is_virt=true` iff `/dev/ghs` exists.
- The guest has no CAN interface at all (no CAN driver modules, no CAN netdev, no CAN symbols in the vehicle stack; kernel `CONFIG_CAN=y` is built in but inert). Full evidence: [pi_swap_feasibility.md](pi_swap_feasibility.md). `gmvt` is GM Voice, not a vehicle transport.
- Device nodes/SELinux (live Y175 2026-10-05, dev_listing.txt): `/dev/ttyS1` owner `root:root`, label `ipc_serial_device`, mode `crw-------` (0600, root-only), so the IPC link to the VIP is DAC-closed (1 Mbps/HDLC-v16/20-channel detail UNVERIFIABLE-FROM-LIVE). `ttyS0` = bluetooth, `ttyS2` = `serial_device`/guest console (`console=ttyS2`), `ttyS3` = `display_panel_device`; `/dev/ttyACM1` is `crw-rw-rw-` with label `sxm_device` (SiriusXM tuner serial, MCP2200 hardware identity). Full UART table: [hardware_specs.md](../hardware/specs.md).
- SELinux domains: `gm_vnd_IPCServer`/`IPCServer` runs as **root** (`evidence/enumeration/Y175/enumeration_report.txt:7641`, PID capture-specific), handles HDLC on `/dev/ttyS1`; `gm_vehicle_hal` runs as `vehicle_network`, not root. Domain table: [security.md](security.md).
- `ttyS1` is reserved for IPCServer's real VIP serial link in the emulator and must not be repurposed (emulator.md L76-79). Emulator behaviour (no VIP peer -> IPCServer `Uframe timer expired` / `Sending Uframe RESET` loop; `pal_calibrations` "Timeout is expired in IPC Calibrations channel"; ipc3 frame injection wire format) is owned by [emulator.md](emulator.md) and [vehicle_config.md](vehicle_config.md).
- Real-radio `/dev/ipc/*` nodes also exist on the Y181.3.2 reference VM (e.g. `ipc10`-`ipc15` `srw-rw---- system`, `ctrlif_s` `vehicle_network`) even though `/dev/ghs` does not ([security.md](security.md)); different interface family from `/dev/ghs/*`.

### 3.4 Native Probe08 follow-up (2026-11-17)

With stock AAOS/GHS absent, `/dev/ttyS1` on PCI `00:18.1` exchanged CRC-valid HDLC traffic with the VIP at 1 Mbps. The bounded tool received a protocol-`0x10` channel-0 flow-control message (21 entries), then six channel-3 messages, with zero bad CRCs. The short channel-3 payloads were `E1 02 10 00 01`, `E1 03 10 00 01`, `E1 01 10 00 01`, followed by the same three variants ending in `02`. Application semantics remain unresolved; they are not yet decoded vehicle-property values.

During that test, changing the bench's CAN `284` candidate from value 2 to 4 and back to 2 produced VIP diagnostic state changes to `Propulsion` then `Run`; the original value was restored. No corresponding new vehicle signal payload was decoded by the native receiver. This confirms that the VIP continues CAN power-state processing without AAOS, while the SoC application handshake/subscription requirements remain unresolved. The confirmed CAN `4DA` driver-door path is documented in [can_network.md](can_network.md); engine RPM and turn-signal UART forwarding were not newly tested. The link exposes binary IPC, not a VIP shell, and does not establish unrestricted CAN injection, raw bus capture or unrestricted memory access.

Source: native Probe08 bounded-tool run; transport trace in [`../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#native-probe-to-vip-transport-and-elk-prerequisites--2026-11-17). The specific channel-0 "21 entries" flow-control message and the channel-3 payloads are from that run (no separate capture file retained) — see Unverified.

---

## 4. GHS INTEGRITY Hypervisor

### 4.1 Identity and binary format

Source for this subsection: [`../research/boot-update-recovery/GHS_FILE_MAP_85098662.md`](../research/boot-update-recovery/GHS_FILE_MAP_85098662.md) and [`../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md) (static analysis of SOC_HOSTOS 85098662). [FW]

- Version: INTEGRITY IoT 2020.18.19 MY22-026, Type-1 bare-metal; identical between Y177 and Y181.
- SOC_HOSTOS (part 85098662): 14.9 MB GHS INTEGRITY ELF, statically linked. The ELF header claims 32-bit LSB (Intel 80386) but the code is **x86-64** (`movabs`/REX, `crt_x64.86`; disassemble as `x86:LE:64`).
- VMM uses Intel VT-x with 64-bit EPT for the Android guest.
- Build path: `/home/mal/gm_release/MY22-026/final/iot/rtos/`.
- Rollback is enforced by a GHS rollback counter in `misc` (Y181 -> Y177 blocked); see [boot_chain.md](boot_chain.md).
- Memory grant (static guest grant 7830 MiB, E820 etc.) is a hardware/memory topic: [hardware_specs.md](../hardware/specs.md), [../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#7a3-guest-memory).

### 4.2 USB mediation [FW 85098662 `.vmm1`/`.boottable`/`IGS_DSDT`; 2026-10-10]

GHS performs a *mediated (para-virtual) PCI passthrough* of the real Intel xHCI (`8086:5AA8`) and XDCI (`8086:5AAA`) to the Android guest: an emulated PCI function (`usb_passthru_emul.c`) plus RPC register verbs `UsbRdReg`/`UsbWrReg`/`UsbPoll`/`UsbIrq` (`system_usb_passthru.c`), and supplies the guest ACPI `IGS_DSDT` whose XDCI `OTGD` OpRegion the Android `intel_xhci_usb_sw` role-switch driver uses. GHS contains **no** role-switch, gadget or dabridge logic (0 hits for `dabridge`/`dabr_udc`/`usb_otg_switch`/`cbc-signals`/`dwc3`/`gadget`); the role decision is made in the Android guest, in software. The XDCI is dual-role (`_ADR 0x00150001`); role and port power are commanded through the `OTGD` `_DSM` `SPPS` method (writes `PUPS` port-power / `UXPE` enable, reads `U2CP`/`U3CP` connect), a register/ACPI decision, not a sensed pin [FW decoded `dsdt_a.dsl:1290-1500`; CONFIRMED x2]. The android ACPIO (`86331630`) is only the `ANDR0001` fstab/vbmeta descriptor (no USB config); USB governance is the GHS `IGS_DSDT`. The only unreadable bytes are the 768 B tail (256 B RSA-2048 Android key + 512 B RSA-4096 signature); high-entropy regions are chime PCM, camera/overlay images, IPU/DSP/GuC/HuC firmware and AES/SHA constant tables. Full map: `GHS_FILE_MAP_85098662.md`.

### 4.3 `/dev/ghs/` device interfaces

Device names from [`../research/boot-update-recovery/GHS_FILE_MAP_85098662.md`](../research/boot-update-recovery/GHS_FILE_MAP_85098662.md) / `evidence/decompiled/ghs_str.txt`. [FW]

| Device | Purpose |
|--------|---------|
| ipc | Inter-processor / inter-VM communication |
| cal | Calibration service |
| chime | Turn signal/seatbelt/door chime generation |
| camera (ghs_camera_device) | Backup camera bypass / camera subsystem bridge |
| tee-att | TEE attestation |
| audit | Security audit log |
| textlog | Text/hypervisor logging |
| snapshot-dbg | Debug snapshots |
| emmc-health | eMMC health monitoring |
| ota-isys | OTA update interface (ISYS) |
| gpu-dbg | GPU debug |

Live status:
- [C] live-Y175 2026-10-05: `/dev/ghs` exists as a directory (`drwxr-xr-x root root u:object_r:device:s0`) and `/dev/ghscamerafb` (`crw------- root`) is present, but the capture did not enumerate the children; the individual interface names are UNVERIFIABLE-FROM-LIVE.
- [C] Y181.3.2-ref 2026-10-06: GHS is absent from the emulator; `/dev/ghs` does not exist and there are no `/dev/ghs*` or `/dev/trusty*` nodes (QEMU/HVF VM, no GHS INTEGRITY, no TEE). The table is not confirmed by this reference and needs a live GHS-backed unit. The sibling `/dev/ipc/*` sockets do exist (see 3.3).

### 4.4 GHS-Android IPC map (GHS connection names)

Inter-process channels between GHS tasks and Android (connection names from `evidence/decompiled/ghs_str.txt` / [`../research/boot-update-recovery/GHS_FILE_MAP_85098662.md`](../research/boot-update-recovery/GHS_FILE_MAP_85098662.md)). GHS task inventory and init sequence: [boot_chain.md](boot_chain.md).

| Group | Connection | Purpose |
|-------|-----------|---------|
| VMM | `ConnToAndroidVMM` | Primary VMM control channel |
| VMM | `ConnToVMM_Camera` | Camera pipeline coordination |
| VMM | `ConnToVMM_Display` | Display/framebuffer management |
| VMM | `ConnToVMM_Chime` | Chime audio routing |
| VMM | `ConnToVMM_Cal` | Calibration data access |
| VMM | `ConnToVMM_OTA` | OTA update coordination |
| VMM | `ConnToVMM_TextLog` | Log forwarding to GHS |
| Camera | `ConnToCamera` | Camera connections, IPU4 pipeline (count — see Unverified) |
| Audio | `ConnToChimes` | Chime audio task |
| Audio | `ConnToDirana` | Dirana tuner/DSP |
| VIP MCU | `ConnToVIP` | Primary VIP communication |
| VIP MCU | `ConnToVip_Lifecycle_API` | Lifecycle/shutdown coordination |
| TEE | `ConnToTEE_Keymaster` | Hardware keymaster operations |
| TEE | `ConnToTEE_Storage` | Secure storage (RPMB) |
| TEE | `ConnToTEE_Router` | TEE message routing |
| TEE | `tipc_conns` | Trusty IPC connections for TEE |

### 4.5 Virtual Processor crash decode (IPC ECUResetInfo, fn4, instanceId=6)

Obtained via an FSA DeviceInformation-style query to the IPC partition (protocol: [fsa_protocol.md](fsa_protocol.md)).

Raw response payload (63 bytes):
```
0a 3b 12 13 31 39 37 30 2d 30 31 2d 30 31 20 30 30 3a 30 33 3a 31 39
1a 24 56 50 20 46 61 69 6c 75 72 65 20 49 44 3a 20 30 30 37 2c 20 45
72 72 6f 72 20 49 44 3a 20 30 78 30 43 30 33 10 01
```

Decoded `ReadECUResetInfo_status`: field 1 `eCUResetInfo` { 2 timestamp `"1970-01-01 00:03:19"` (epoch+199 s, clock unset at crash); 3 reason **`"VP Failure ID: 007, Error ID: 0x0C03"`** }; field 2 = `1`.

"VP" = Virtual Processor in the GHS INTEGRITY hypervisor. The IPC partition logs GHS partition (VP) crashes; VP 007 failed with `0x0C03`. See [GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md). The partition name for VP 007 is not identified; `0x0C03` has no public mapping and is undecoded.

### 4.6 GHS ShutdownReason codes

The GHS firmware emits log entries of the form `"ShutdownReason: 0x%02x"` (format string confirmed in decompiled strings from SOC_HOSTOS 85098662, `evidence/decompiled/ghs_str.txt`). Codes `0x00`, `0x23` and `0x37` have been observed in forensic captures; no public mapping found, meanings unknown. The per-code occurrence counts are not verifiable here and differ between sources — see Unverified.

---

## Unverified

- IPC version scheme: wire protocol is `protocol_version=0x10` (=16; `ipc4.cfg:8`), IPC library/API is `4.1.0 / API 0404` — needs: confirmation whether 4.1.0/API 0404 is a library revision distinct from the wire protocol (both values kept).
- Channel numbering: `ipc4.cfg` defines 19 lchannel entries (indices 0, 2–17, 19, 20; `ipc4.cfg:14-32`), channel 0 carries flow control (Probe08) — needs: a source stating the application-vs-control split and the role of each index.
- Calibration index groups: 4 listed (indices 0–3); the cal-write reboot observed `GetCal Index 0..14` (§2.5) — needs: the roles/sizes of indices 4–14.
- VIP `cal_` value total on the Y175 build: 11 are listed here from `Y175_VIP.log`; the Y181 `VIP_APP` has 32 distinct `[SS_SWC] cal_<name> = %d` strings — needs: the Y175 `VIP_APP` string count to confirm the same set on that build.
- VIP validation body in the Y175 and Y177 images (build-specific entry addresses, byte count, and whether both copies are present) — needs: Ghidra/RH850 disassembly of the Y175 and Y177 VIP_APP images (only Y181 `dbdbb9da` disassembled; §2.1).
- Exact entry and size of the second (Ghidra-undefined) validation copy near `0x000b67d0`, and the role split between the two copies and the `0x000b67cc` stub — needs: a clean RH850 disassembly defining the region.
- IPC peer identity on `/dev/ttyS1`: Probe08 (§3.4) shows CRC-valid HDLC with the VIP — needs: exclusion of a GHS intermediary on the stock path (VIP identity otherwise [INF]).
- `/dev/ghs` children (table §4.3): firmware/static only — needs: a live GHS-backed unit (UNVERIFIABLE on Y175 live and the Y181.3.2 emulator reference).
- SPI-IPC vs HDLC transport (§2.5): the cal-write log names the VIP→SoC path `SPI-IPC`, §3.1 documents HDLC-over-UART on `/dev/ttyS1` — needs: a wire capture establishing whether a distinct SPI IPC link exists.
- Cal-write capture port label (§2.5): the capture header labels the port `/dev/ttyS1 pin 10, 115200`, conflicting with `/dev/ttyS1` = 1 Mbps HDLC (§3.1) and the pin-52 RLIN34 console (`../hardware/module/vip_mcu.md`) — needs: the true probe pin/port for that 115200 debug stream.
- GHS `ShutdownReason` per-code occurrence counts (§4.6) — needs: `ghs.log` (absent from evidence roots); `runtime/boot_timing.md:53` gives different counts (0x00 ×22 / 0x23 ×10 / 0x37 ×24).
- Probe08 (§3.4) channel-0 "21 entries" flow-control message and channel-3 payloads — needs: the retained bounded-tool capture (not preserved as a file).
- `ConnToCamera` instance count (§4.4) — needs: a source for "6"; only the connection name is in `ghs_str.txt`.
- `earlyEvs_harman` "commented out in the configuration" (§1.2) — needs: the configuration file/line.
- Static-trace function offsets (§2.5 "VIP calibration checks", §"AAOS calibration file checks") — needs: the function offsets in the named binaries (only function names/behaviors are recorded here).
