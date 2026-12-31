# RH850/F1K VIP MCU

Scope: Renesas RH850/F1K VIP MCU package/identification, 176-pin UART (RLIN3) pinout and probe
history, VIP boot-log fields (AUTOSAR SWC modules, LEO/Ethernet-switch reset sequencing, PLC
power-level handshake, u-blox GNSS, SBAT/ProtoKey observations).
Related: [`identity_bom.md`](identity_bom.md) (module identity/BOM),
[`../interfaces/connectors.md`](../interfaces/connectors.md),
[`../../platform/security.md`](../../platform/security.md) (ProtoKey / ADB authentication,
SBAT security architecture), [`../../platform/vip_ipc_ghs.md`](../../platform/vip_ipc_ghs.md)
(VIP IPC/GHS detail), [`../../platform/boot_chain.md`](../../platform/boot_chain.md),
[`../../diagnostics/diagnosticsd_dids_and_dtc.md`](../../diagnostics/diagnosticsd_dids_and_dtc.md#rh850-uart-correlation-with-direct-t1-did-reads)
(UART/DID correlation), [`../teardown.md`](../teardown.md) (index; SBAT/ProtoKey
security-mechanism writeup in its Security Architecture sections).

Confidence tags: **[C]** confirmed · **[I]** inferred · **[FW]** firmware/kernel evidence ·
**[HW]** hardware observation · **[?]** open question.

## 1. Package and Identification

**[C]** The VIP MCU is Renesas **RH850/F1K, R7F7015873AFP** (G3KH core), **176-pin LFQFP**
(44 leads/side, 24 x 24 mm body, 0.5 mm pitch). Abbreviated board marking: **15873**.
**TM52176** is a manufacturing trace code, not the device model.

Identification basis: observed marking and pin count, the F1K product table (p. 75), and
Renesas [PCN HPLM-2024-0029, p. 4](https://www.renesas.com/en/document/pcn/addition-production-sites-and-material-changes-rh850f1k-seriespc-mcu-a034ae)
(abbreviated part-marking/trace-code layout). The board marking does not establish packaging or order suffixes beyond
R7F7015873AFP.

Source: [RH850/F1K hardware manual, Rev. 1.10](../datasheets/Renesas_RH850_F1K_HW_manual_rev110.pdf)
(R01UH0562EJ0110, 2016-11-30). Device: 2 MB code flash, 64 KB data flash, 192 KB RAM, up to
120 MHz. Table 2.3 (pp. 89-93) supplies the 176-pin assignments.

### 1.1 Memory Map (R7F7015873AFP, Table 4.1, p.262)

| Region | CPU address range | Size |
|---|---|---|
| Main code flash | `0x00000000–0x001FFFFF` | 2 MiB |
| Extended user code flash | `0x01000000–0x01007FFF` | 32 KiB |
| Local RAM | `0xFEBD0000–0xFEBEFFFF` | 128 KiB |
| Retention RAM | `0xFEBF0000–0xFEBFFFFF` | 64 KiB |
| Data flash | `0xFF200000–0xFF20FFFF` | 64 KiB |

**[?]** These are memory-map facts. They are not confirmed remotely-readable ranges. The configuration/
option/security areas, the separate external EEPROM and the update containers are distinct
from this table.

### 1.2 Serial Programming Mode (reference only)

**[C]** The hardware manual (section 6, p.290) distinguishes normal user-program execution
from serial programming. The setting FLMD0=1/FLMD1=0 at reset selects serial programming. Section
37.6 (p.2757) assigns the programming UART to **JP0_0/FPDR** and **JP0_1/FPDT**, not an
arbitrary RLIN port. For the 176-pin package, Table 2.3 identifies these as physical pins
**47** (FPDR) and **46** (FPDT), with FLMD0 on pin **63**. The board routing and access to these pins
are not verified. No mode-pin changes or programmer-mode entry were performed.

Table 37.3 (p.2753) and Table 37.4 (p.2754) of the same manual document flash-read support through
serial programming/user code. They also document the programmer authentication / connection
prohibition / read-command prohibition settings. The settings of this unit are **[?]** unknown. The
[flash hardware-interface manual](https://www.renesas.com/en/document/mah/rh850f1k-users-manual-flash-hardware-interface?language=en)
(R01UH0622EJ0130, section 5.1, p.42) distinguishes CPU-readable flash in read mode from
program/erase modes. None of this establishes that the Harman IPC dispatcher exports those
bytes. The HDLC acknowledgments in §2.2 prove transport only. No VIP firmware dump was
attempted or completed.

## 2. UART (RLIN3) Pinout

**[HW]** Owner-reported probe location for the captured VIP UART log: physical
**pin 52, P1_9 / RLIN34TX** (RLIN3 channel 4 transmit), 115200 baud, 8N1. The capture files
preserve VIP output but do not independently record the probe location. The attribution is
owner-reported. Matching RX (pin 53) is an available pin function only. Reception and command
handling are not verified.

| Physical pin | Port / alternate function | Role |
|---|---|---|
| **52** | **P1_9 / RLIN34TX / DPIN20** | Owner-reported VIP console TX |
| 53 | P1_8 / RLIN34RX / INTP14 | Matching channel 4 RX function; enabled state unverified |
| 20 | P0_2 / RLIN30TX | Channel 0 TX alternative |
| 21 | P0_3 / RLIN30RX | Channel 0 RX alternative |
| 156 | P10_10 / RLIN30TX | Channel 0 TX alternative |
| 155 | P10_9 / RLIN30RX | Channel 0 RX alternative |
| 24 | P0_5 / RLIN31TX | Channel 1 TX alternative |
| 23 | P0_4 / RLIN31RX | Channel 1 RX alternative |
| 158 | P10_12 / RLIN31TX | Channel 1 TX alternative |
| 157 | P10_11 / RLIN31RX | Channel 1 RX alternative |
| 29 | P0_14 / RLIN32TX | Channel 2 TX alternative |
| 160 | P10_14 / RLIN32TX | Channel 2 TX alternative |
| 163 | P11_3 / RLIN32TX | Channel 2 TX alternative |
| 31 | P1_1 / RLIN33TX | Channel 3 TX; no other peripheral alternatives listed |
| 165 | P11_5 / RLIN33TX | Channel 3 TX alternative |
| 170 | P12_1 / RLIN34RX / INTP14 | Alternate RX location for channel 4; firmware selection unverified |
| 171 | P12_2 / RLIN34TX | Alternate location for known console channel 4, not a new channel |
| 8 | P11_8 / RLIN35TX | Channel 5 TX alternative; owner reports CP2102 RX tapped here |
| 74 | P1_5 / RLIN35TX | Channel 5 TX alternative |
| 64 | P2_3 / RLIN28TX | RLIN2 channel 8 TX; not the console identification |
| 65 | P2_2 / RLIN28RX | RLIN2 channel 8 RX; not the console identification |

**[C]** Pin functions depend on the firmware mux configuration. The VIP console is on
RLIN34TX (pin 52, above). The u-blox
GNSS UART channel (§4.3) is not resolved. Trace it separately from this table.

### 2.1 Channel-4 RX Gating

**[C]** Physical pin 53 (P1_8) and physical pin 170 (P12_1) both provide RLIN34RX (Table 2.3,
pp. 90 and 93; port-function tables pp. 144 and 158) — alternate routes to the same channel-4
receiver, not two receivers. The MCU activates a given function on only one pin at a time
(manual pp. 102, 122). The current GM pin-mux selection is **[?]** unknown.

The UART operation-enable register `RLN34LUOER` (the n=4 instance of `RLN3nLUOER`) has
separate `UROE` (bit 1, reception) and `UTOE` (bit 0, transmission) bits (p. 907). `UROE=0`
disables reception and `UROE=1` enables it. The register resets to `00` and stays at `00` in
LIN reset mode. Reception also requires pin/input routing, a matching baud/data format,
and exit from reset (p. 949). Working TX on pin 52 therefore does not establish that RX is
enabled on pin 53 or 170. The live mux/UROE values and the RX command handling are **[?]** unverified.
No register write was performed to resolve this.

### 2.2 Probe UART vs. Renesas Programming Access

**[C]** The `/dev/ttyS1` of the Probe accesses the HDLC/IPC endpoint of the running VIP application. This is the
stock GHS `VipUART`/`SerialDev1` binding. It has a live 1 Mbps CRC-valid reset/acknowledgment,
channel-flow-control and channel-3 exchange. It is not a shell, a debugger, or an established
ROM-programmer session. See the
[native transport analysis](../../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#native-probe-to-vip-transport-and-elk-prerequisites--2026-11-17)
for the transport trace. The Linux root shell belongs to the Intel SoC and gives no direct
RH850 CPU privilege. The exact VIP-side RLIN channel/pin for this IPC wire is **[?]** not
established. Do not equate the `ttyS1` numbering of the SoC with RH850 RLIN1 or with the separate
owner-reported RLIN34 diagnostic TX.

**[C]** The G3KH software manual (§§2.1, 2.7, 5) describes supervisor/user CPU modes and MPU
restrictions on top of the 32-bit memory-mapped address space. A UART peer cannot directly
address memory only because the MCU exposes a readable address space. The PSW/MPU state of this IPC
handler was not measured.

### 2.3 VIP UART Read-Handler Trace (static analysis)

**[FW]** A trace in VIP_APP `85759599` found a fixed-record read service. It found no full-firmware
readback handler. All addresses below are signed-container **file offsets**
(`runtime = file offset + 0x27A7A` for the mapped region; RAM addresses are already runtime
addresses). This analysis transmitted no request.

- Incoming diagnostics dispatcher `0x74F14` accepts message type `0x09`. Payload byte 5 selects the operation. Operation 0 requires an 8-byte message. It combines bytes 6/7 into a
  16-bit identifier and calls `0x89D78` (queues event 7). The consumer is `0x640E4` → `0x63E6E`, which
  selects fixed DID readers: `0000`, `F08C`, `F09A`, `F0B4`, `F0F1/F0F2/F0F3/F0F4/F0F6`,
  `F190/F198/F199`, `F1A0`, `F1CB/F1CC`, `F1DB/F1DC/F1DE`. Other identifiers take the
  error/zero-length path. Reply construction at `0x63B3C` passes identifier, result length and
  fixed buffer to `0x5C506`. It is not a generic address-plus-length memory service.
- `F0F4` sets result length `0x336` (822 bytes), calls `0x62F30` and reads fixed NVM block `0x86`
  through `0xE1362`. DID `0000` calls `0x637E4`, which collects a fixed set of NVM blocks. Neither
  accepts a flash source address and neither walks arbitrary code-flash ranges.
- Message type `0x17` queues at most 33 bytes through `0x89DFC`/event 10 into `0x65398`. Its
  relocated branch table leads to security-access handling (`0x643A0` for supported even
  selectors). It does not lead to a bulk-upload operation.
- Branch encoding (per the
  [G3KH software manual](https://www.renesas.com/en/document/mas/rh850g3kh-users-manual-software?language=en),
  §7 pp.161-163, long `Bcond disp17` form): `0x74F5C` branches to `0x75538` for message `0x09`;
  `0x63E94` branches to `0x64060` for DID `0000`.

The branch semantics above come from function prologues and the encoding in the manual. The DID-reader
branch logic, the `0x336` result length, and NVM block `0x86` were not independently decompiled
(RH850 disassembler limitation) — see Unverified.

## 3. UART Probe Observations (bench log)

These are owner bench observations [HW]. The owner reported the byte/line counts and the probe pin locations. The evidence roots keep no raw
capture file.

**[HW]** Dual-adapter receive-only check: FT232R (0403:6001, pin 52) and CP2102 (10c4:ea60,
pin 8 / P11_8), 8N1, flow control disabled. 95 s pre-power: FT232R at 115200; CP2102 swept
115200, 9600, 19200, 38400, 57600, 230400, 460800, 921600, 4800, 2400, 1200, 1000000 baud.
Result: isolated nonprintable bytes (FT232R 1, CP2102 12 total) and no log lines. No boot interval
was covered.

**Powered:** after radio power-on, pin 52 at 115200/8N1 received clean output including
`[SS_LOG] st=NoCalibration` and periodic `IOC_Main_Temp`. The output matches the timestamp/severity/tag
format. 115200/8N1 is the working channel-4 console setting. CP2102 on P11_8: 0 bytes over
>70 s, and 0 bytes at every rate on a 65 s sweep while FT232R received 221 bytes. Pin 8 showed no
stream. This is not proof that RLIN35 logging is disabled.

**Pin-31:** CP2102 on pin 31 / P1_1 / RLIN33TX, both readers at 115200/8N1 for 300 s: FT232R
(pin 52) 108,012 bytes / 1,885 lines (99.9% printable, incl. `NoCalibration`); CP2102 (pin 31)
32 bytes (28 NULs, no log). The owner reports conformal coating over the MCU pins. The electrical contact on pin 31 is **[?]** unverified.

**Pin-170 RX burst:** FT232R at 115200/8N1, TX wired to channel-4 RX alternative (pin 170),
RX tap on TX52. Duration 90 s. The test sent only the pattern CR/LF/Ctrl-C (`0D 0A 03`): 781 bursts / 2,343 bytes
(host-accepted). The receiver collected 31,096 bytes of ASCII RH850 log. The log includes power-on, HMI-ready and
`NoCalibration`. There was no prompt, shell, or boot interruption. The test sent no UDS/MEC command and did not
re-read MEC. Pin 53 remains the alternate channel-4 RX candidate. Its enabled state is unverified.

**TX candidates:** Table 2.3 (pp. 89-93) and port alternate-function tables (pp. 142, 144, 153,
155, 158) identify RLIN3 channels 0-5; Table 19.9 (p. 833) maps TX/RX signal names. Pins 8/74
both select channel 5; pins 52/171 both select channel 4. These pin labels describe MCU logic
signals. No firmware evidence shows that channels 2/3/5 log.

**Live console correlation:** FT232R on pin 52 with `screen` logger; direct T1 DID reads F1A0
and F0F3 are followed by matching J6_CDD item-ID events in the RH850 output. The startup/power-state and
IPC notifications are visible. See the
[diagnostic correlation](../../diagnostics/diagnosticsd_dids_and_dtc.md#rh850-uart-correlation-with-direct-t1-did-reads).
The record excludes raw identifier/ProtoKey values. No UART transmit accompanied it.

**Calibration recovery:** MDI2 restored a cleared A11 with the pinned stock LTZ package. The
`inVehicle_Cal_Success` UART capture shows `NoCalibration` data followed by two boot sections
(counters 118, 119), calibration state `2`, HMI ready. See the
[MDI2 recovery record](../../diagnostics/diagnosticsd_routines_and_recovery.md#successful-mdi2-ltz-recovery-after-calibration-clear).
It does not establish a UART shell, MCU RX reception, or ADB restoration.

## 4. VIP Boot Log Fields (Y175)

**[C]** From `evidence/enumeration/Y175/Y175_VIP.log`:

| Field | Value |
|---|---|
| Application Version | 2B.175.1.5 (Build: 24Apr23-2202) |
| Bolo Version | B2.9C.01.01 (23Jul28-1212) |
| ARXML Version | 22.22.158 |
| IPC | v4.1.0, API 0404, HDLC window 5, IFRAME timeout 50 ms, UFRAME timeout 20 ms |
| HwVariant | 56, HwSubVariant: 0 |
| Suspend-to-RAM | `cal_suspend_to_ram_en = 1` (log L42) |
| STR SOC thresholds | `cal_str_mode_soc_min_threshold_1/2/3 = 90 / 75 / 60`; `cal_str_min_temp_threshold = -10` (log L45-48) |
| Max suspend times | `cal_max_suspend_time_1/2/3 = 84 / 24 / 16` (log L49-51) |

**[C] Live Y181 cross-check (bench radio `W231E-Y181.3.2-SIHM22B-499.3`):** module parts
`VIP_BOOT 85056831` (DLS AA, `B2.9C.01.01`, build 23Jul28-1212, image `bolo` — identical to the
Y175 Bolo Version above), `VIP_APP 86331656` (DLS CN, `2B.B5.01.01`, build 25Jun19-2209, image
`appl`), `SOC_ABL`/`SOC_BOOT 85738845` version `2344`
(`platform/firmware_versions.md:55,57,58`). `ro.boot.bootloader=2344`
(`evidence/enumeration/Y181/apr2026/raw/all_properties.txt:401`).

**[I]** The HW-variant word is ASCII `B1020260`
(`evidence/enumeration/Y181/apr2026/raw/gm_update_service.txt:247`), decoded as a hardware-option
word (`Variant: 177 Project: 2 AMP: 1 SXM: 1`, no HD/DAB/GPS bit) — an option word, not a
software build number, distinct from the Y175 `HwVariant: 56` above. The bit decode source
(recovery `last_log`) is not preserved — see Unverified.

**[C]** The firmware emits `VipBootCycle: 0x%02x` lines (`evidence/decompiled/ghs_str.txt`). The
specific cycle range observed on the bench (`0x31e..0x339`, ~800 cycles) is from `ghs.log`, which
is not preserved in the evidence roots — see Unverified.

### 4.1 AUTOSAR SWC Modules Observed in Boot Log

**[C]** `evidence/enumeration/Y175/Y175_VIP.log` tags each line with an AUTOSAR software-component name.
Modules observed across the boot trace: `SS_SWC` (system state), `PLC` (power-level control),
`LSWTCH_SWC` (LEO/Ethernet-switch control), `J6_CDD` (CAN complex device driver), `DTC`,
`PROTOKEY`, `SBAT`, `UBLOX`, `NAV`, `RTC`, `IPC_S` (IPC core).

### 4.2 LEO / Ethernet-Switch Reset Sequencing

**[C]** `LSWTCH_SWC` ("Leo switch") is the VIP-managed control path for the Ethernet switch. The
log shows that the VIP toggles `IO_IOC_LEO_RESET` (LOW/HIGH) around SoC reset and emits
`LEO_FIRMWARE is not running` / `IOC initialized switch Configuration in the absence of LEO
firmware` while the SoC has not yet come up. The VIP brings the Ethernet switch up in a default
configuration before "LEO firmware" is available. **[I]** The reset sequence around SoC bring-up
and the "LEO firmware" wording suggest that "LEO" denotes the SoC-hosted
switch-management agent (not the switch IC itself).

Source: `evidence/enumeration/Y175/Y175_VIP.log` lines 90, 94, 129-130, 192-193, 231-232.

### 4.3 PLC Power-Level Handshake / BootCounter

**[C]** `PLC` logs the VIP↔SoC power-level handshake: `IPC RX: New Power Level 1 received from
SoC` (t=732 ms), `New Power Level 2 received from SoC` (t=1285 ms), and `plc_timer_value for
SoC SOH Timeout = 1500` (ms) is the VIP watchdog window for SoC state-of-health. The same
module reads the boot counter from NVM at startup: `Rte_Pim_PLC_BootCounter_PIM is : 4067`
(`Nvm_ErrorStatus = 0`).

Source: `evidence/enumeration/Y175/Y175_VIP.log` lines 80-82, 171, 204.

The [mute-hold reset sequence](../../runtime/boot_timing.md#mute-hold-reset-and-adb-reboot-boundaries-2026-11-15)
shows that this handshake completes before the VIP uptime resets. It also distinguishes the observed
hardware-button reset from the statically traced Android reboot entry.

### 4.4 u-blox GNSS on the VIP UART

**[C]** Boot log: `UBLOX is not supported in the current hardware` (t=822 ms), followed by
repeated baud-rate probing. First, `Change the VIP UART BR to 115200 bps`. Then, after 15 failed
`UBX_CFG_PRT` polls, `Change the VIP UART BR to 9600 bps`. The probing ends in `u-blox UART BR unknown`.
**[I]** The VIP itself drives the UBX polling and baud changes. Therefore the u-blox receiver is on
a VIP UART channel (§2), not directly on the SoC. The specific channel is not identified.

Source: `evidence/enumeration/Y175/Y175_VIP.log` lines 173, 198, 270-271, 298-299.

Unverified records a Y181 APP static trace of the motion-sensor/navigation producer path (gyro/accel init,
navigation calibration, u-blox dispatch). The cited offsets do not
resolve to functions in the loaded `86331656` program.

### 4.5 SBAT Ticket Validation and ProtoKey Seed-from-BCM

**[C]** SBAT (Secure Boot Anti-Theft) module on the live boot trace:

```
keyNBID = 0x0000
appNBID = 0x0001
ECU_ID: = <ECU_ID>   (16 bytes, REDACTED — full unit identifier)
SbaTicketValidation validation failed: 0x0
```

The validation fails (the ticket is effectively unprogrammed), but the boot continues. This is the "SBAT failure is
non-blocking" finding in [`../teardown.md`](../teardown.md) ("## SBAT (Secure Boot Anti-Theft)
Status") and [`../../platform/security.md`](../../platform/security.md).

Source: `evidence/enumeration/Y175/Y175_VIP.log` lines 211-215.

**[C]** `PROTOKEY` on the same trace logs `Receives invalid seed [1] from BCM` /
`Receives invalid seed [2] from BCM` repeatedly (log L100-101, 197, 199). The full three-phase
sequence is invalid seeds, then all-zero seeds transmitted (status=3), then valid BCM seeds (status=1)
later in boot. It is documented in [`../teardown.md`](../teardown.md) ("## ProtoKey Behavior (Y175
VIP Log)") and [`../../platform/security.md`](../../platform/security.md). **[I]** On this
airgapped bench (no live BCM/vehicle network; inferred, not stated in the log), the default failure of the seed exchange
is consistent with that sequence.

Source: `evidence/enumeration/Y175/Y175_VIP.log` lines 100-101, 197, 199.

The VIP power-state machine (`SS_LOG evt=` / `st=` lines) goes through these states:
`NormalInit -> StartupDelayWait -> FullOperationStartup -> InfotainmentActive`,
`Propulsion` / `Accessory` / `OffModeActive` vehicle states,
`INFOTAINMENT_ACTIVITY_TIMEOUT -> BackgroundSleepTimeout -> Shutdown`. The door events on a
bench unit indicate that the VIP receives or synthesizes body state. The source of these events is **[?]** not
identified here. The same trace references these calibrations: VIN relearn, cluster animation,
shutdown animation failsafe (15 s).

## 5. Sources

- `evidence/enumeration/Y175/Y175_VIP.log` (lines cited inline per section above).
- Bench radio `W231E-Y181.3.2-SIHM22B-499.3`: `viplog.log`, `viplog.log.rot` (2026-11-11/12),
  `/update_cache/update/moduleinfo`, `/update_cache/update/hw.conf`, `ghs.log`, recovery
  `last_log.*`.
- [RH850/F1K hardware manual, Rev. 1.10](../datasheets/Renesas_RH850_F1K_HW_manual_rev110.pdf)
  (R01UH0562EJ0110, 2016-11-30): Table 2.3 (pp. 89-93, 176-pin assignments), Table 4.1 (p.262,
  memory map), Table 19.9 (p.833, RLIN3 TX/RX signal names), §6 p.290 / §37.6 p.2757 (serial
  programming mode), Table 37.3 p.2753 / Table 37.4 p.2754 (flash read / programmer
  authentication), register `RLN34LUOER` p.907, p.949 (reception enable gating), port
  alternate-function tables pp. 142, 144, 153, 155, 158.
- [Renesas flash hardware-interface manual](https://www.renesas.com/en/document/mah/rh850f1k-users-manual-flash-hardware-interface?language=en)
  (R01UH0622EJ0130), §5.1 p.42.
- [Renesas G3KH software manual](https://www.renesas.com/en/document/mas/rh850g3kh-users-manual-software?language=en)
  (R01US0165EJ0120), §2.1, §2.7, §5, §7 pp.161-163 (branch-encoding correction).
- Renesas [PCN HPLM-2024-0029, p. 4](https://www.renesas.com/en/document/pcn/addition-production-sites-and-material-changes-rh850f1k-seriespc-mcu-a034ae).
- VIP_APP firmware `85759599` (static trace, §2.3): file offsets `0x74F14`, `0x89D78`,
  `0x640E4`, `0x63E6E`, `0x63B3C`, `0x5C506`, `0x62F30`, `0xE1362`, `0x637E4`, `0x89DFC`,
  `0x65398`, `0x643A0`, `0x74F5C`, `0x75538`, `0x63E94`, `0x64060`, `0x8D04C`, `0x8D04A`;
  load-map offset `0x27A7A`.
- [`../../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`](../../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#native-probe-to-vip-transport-and-elk-prerequisites--2026-11-17)
  (native Probe-to-VIP transport trace).
- [`../../diagnostics/diagnosticsd_dids_and_dtc.md`](../../diagnostics/diagnosticsd_dids_and_dtc.md#rh850-uart-correlation-with-direct-t1-did-reads).
- [`../../diagnostics/diagnosticsd_routines_and_recovery.md`](../../diagnostics/diagnosticsd_routines_and_recovery.md#successful-mdi2-ltz-recovery-after-calibration-clear).
- [`../../runtime/boot_timing.md`](../../runtime/boot_timing.md#mute-hold-reset-and-adb-reboot-boundaries-2026-11-15).
- [`../teardown.md`](../teardown.md) (665 lines) — index entry for this doc (L11) and Security
  Architecture sections "## SBAT (Secure Boot Anti-Theft) Status" (L424) and "## ProtoKey Behavior
  (Y175 VIP Log)" (L470) for the SBAT/ProtoKey mechanism writeup.

## Unverified

- Y181 bench `viplog.log`/`viplog.log.rot` line counts — needs: the bench log files, absent from
  all evidence roots (`find` for `viplog.log*` returns nothing). Reported counts:
  `Receives invalid seed [n] from BCM` 7113/7114 (per-seed split reported 3556 for seed[1] /
  3557 for seed[2]); `Seed %d taken from GMLAN` 9 lines (reported in `viplog.log`, none in
  `viplog.log.rot`); `evDriverDoorOpen`/`Closed` 14/15; `evResetLocalInfotainmentTimer` 576;
  `evRemoteReflashProgrammingEnd` 15. Event names `evPowerModeOn`/`evPowerModeOff` and
  `evKeyIdentificationDeviceRemoved` are likewise from the bench log and do not appear in the Y175
  boot log (`evidence/enumeration/Y175/Y175_VIP.log`), which shows the same SBAT/ProtoKey/SS_LOG
  mechanisms but not these counts/events.
- Y181 APP (`86331656`) motion-sensor/navigation producer path — needs: a confirmed function or
  ROM task descriptor at the cited offsets; the loaded Ghidra program has no function at `0xC1186`
  or `0x9970C`. Claimed: a task descriptor resolving a motion-sensor event loop at `0xC1186` that
  inits gyro/accel once then dispatches navigation calibration and u-blox work on separate event
  bits, with wheel-tick references and receiver-write error logging.
- §2.3 DID-reader branch logic, `F0F4` result length `0x336`, and NVM block `0x86` — needs:
  independent RH850 decompilation (only function prologues and the manual's branch encoding were
  confirmed; the `85759599` file offsets and `0x27A7A` load map are stated as such).
- Y181 HW-variant bit decode (`Variant: 177 Project: 2 AMP: 1 SXM: 1` from `B1020260`) and the
  bench `VipBootCycle` range `0x31e..0x339` — needs: the recovery `last_log` / `ghs.log` files,
  not preserved in the evidence roots (raw `B1020260` is in
  `evidence/enumeration/Y181/apr2026/raw/gm_update_service.txt:247`).
