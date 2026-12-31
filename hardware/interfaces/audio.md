# Audio Path

Scope: the audio path from the SoC to the external amplifier, and the radio-amplifier wiring.
Related: [`connectors.md`](connectors.md), [`../module/identity_bom.md`](../module/identity_bom.md),
[`../../platform/avb_audio_transport.md`](../../platform/avb_audio_transport.md),
[`../../audio/audio_subsystem.md`](../../audio/audio_subsystem.md) (canonical audio doc).

ALLDATA paths below are relative to `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/` (reference only).

## 1. Configuration

| Item | Value | Evidence |
|------|-------|----------|
| Amplifier address | `192.168.1.103` (`AMP_ETH`, route via `vlan5`) | `Y181B_cleanroom/os/system/bin/init_ethernet.sh:38-39` |
| Amplifier calibration | `[AMP_MGR_SWC] Ampcal = 3` | `in-vehicle/uart_2026-12-04T22-44-52Z.log:911` |
| External amp enable | `[AMP_MGR_SWC] Ext Amp Enable Driven HIGH` | `in-vehicle/uart_2026-12-04T22-44-52Z.log:913` |
| Speaker circuits | terminate at T3 X1/X2 | ALLDATA `Diagrams/Connector Views/Component Connector End Views/T3 Audio Amplifier X1`, `X2` |

## 2. Signal Chain

```
Intel A3960 SoC (AudioFlinger -> PulseAudio)
  -> Intel I210 (igb_avb, AVB)
  -> Ethernet switch (variant: Broadcom or Marvell 88Q5050)
  -> Ethernet Bus 6 (circuits 7215/7214)
  -> T3 Audio Amplifier X3 p1/p2
```

| Element | Evidence |
|---------|----------|
| I210 | `platform/avb_audio_transport.md` §1 (`Y181B:vendor/lib/modules/igb_avb.ko` PCI aliases `8086:157B`/`8086:157C`) |
| gPTP configured `-GM` | `Y181B:vendor/etc/init/daemon_cl.rc:9` |
| Switch variants | `platform/ethernet_networking.md` §2.1 (`init.bxtp_gm.rc:17-68`) |
| Bus 6 to T3 X3 | ALLDATA `A11 Radio X11 (IOK)` p8/p9; `T3 Audio Amplifier X3` p1/p2 |

| Parameter | Value | Evidence |
|-----------|-------|----------|
| Android output format | 48 kHz, PCM 16-bit stereo | `Y181B_cleanroom/os/vendor/etc/audio_policy_configuration.xml` |
| CarAudioService | 8 buses (bus0-bus7), 6 volume groups | `evidence/enumeration/Y181/apr2026/raw/car_service.txt:419-513` |
| Other output buses | bus8, bus11, bus12, bus13: audio-policy output devices not in any CarAudioService volume group | [`../../audio/README.md`](../../audio/README.md) |
| `/dev/i2c-3` | `chown audioserver audioserver`, `chmod 0660` (`init.audio.rc:8-9`); `chmod 666` (`vendor.harman.tuner-service.rc:42`). Dirana tuner bus, not a TDF8532/SAF7751 control node (SELinux `dirana3_device`; `i2cTuner12="/dev/i2c-3/38"`) | `Y181B_cleanroom/os/vendor/etc/init/hw/init.audio.rc`; `vendor/etc/init/vendor.harman.tuner-service.rc:36`; `vendor/etc/tuner/dev-tuner-amfm_options.xml:5` |

Shipped Marvell port-speed settings and port numbering:
[`platform/ethernet_networking.md` §2.3](../../platform/ethernet_networking.md#23-shipped-switch-speeds-c).

## 3. Radio ↔ Amplifier Links (ALLDATA UQA schematic) — [C]

Source: ALLDATA `Accessories and Optional Equipment/Diagrams/Electrical (OE)/Radio-Navigation System Schematics (IOK)/Audio Amplifier Power, Ground and Serial Data (UQA)`; connector end views `A11 Radio X11 (IOK)`, `A11 Radio X6 (IOK)`, `T3 Audio Amplifier X3`.

| Circuit | Wire | Radio side | Amp side |
|---------|------|-----------|----------|
| Ethernet Bus 6 [+] | 7215 YE | A11 X11 p8 | T3 X3 p1 |
| Ethernet Bus 6 [−] | 7214 GN | A11 X11 p9 | T3 X3 p2 |
| AUTOSAR CAN Bus [+] 5 Serial Data | 4985 BU/WH | A11 X6 p9 | T3 X3 p11 |
| AUTOSAR CAN Bus [−] 5 Serial Data | 4984 BU/YE | A11 X6 p10 | T3 X3 p12 |

CAN 5 naming in the DPS gateway scan: [`../../platform/vehicle_network.md`](../../platform/vehicle_network.md), Plane 1.
Amplifier power: T3 X1/X4 pin 4 Battery+ (3740 RD/YE), pin 8 signal ground (1051 BK/WH) (ALLDATA T3 X1/X4 end views).

## 4. Amplifier Connectors (T3) — [C]

Source: ALLDATA `Diagrams/Connector Views/Component Connector End Views/T3 Audio Amplifier X1` … `X4` (X4 is a separate article with the same table as X1).

| Conn | OEM P/N | Housing | Pins (circuit) |
|------|---------|---------|----------------|
| X1 | 33223792 | 8-way F 2.8 OCS (BK) | p1 Sub+ (346), p2 RF1+ (200), p3 LF1+ (201), p4 Batt+ (3740), p5 Sub− (1794), p6 RF−1 (117), p7 LF−1 (118), p8 Gnd (1051) |
| X4 | 33223792 | 8-way F 2.8 OCS (BK) | Same table as X1 |
| X2 | 15512506 | 16-way F 1.5 OCS (BK) | LF-mid ± (1857/1957), RF-mid ± (1853/1953), LR ± (199/116), RR ± (46/115), front-center ± (1860/1960) |
| X3 | 35016343 | 16-way F 0.64 OCS (BK) | Eth Bus 6 ± p1/2 (7215/7214); ANC mic 1 signal/feedback p5/13 (3005/3008); AUTOSAR CAN 5 ± p11/12 (4985/4984) |

## 5. Radio-Side Speaker Cavities

Radio X5/X6 speaker-level cavities: per-pin circuit numbers in [`connectors.md`](connectors.md) §1.1
(X5), §1.2 and §4.4 (X6).

The Radio X5/X6 cavities belong to the U95-UQF speaker variant. In the ALLDATA Speakers (U95-UQF) schematic,
the A11 Radio connectors X5 and X6 (`CONN_X5`, `CONN_X6`) drive the speakers. In the ALLDATA Speakers (UQA)
schematic, the T3 amplifier connectors X1 and X2 drive the same speaker circuits. That schematic does not
contain X5/X6. Thus the UQA truck has no wires on the Radio X5/X6 speaker outputs. The test vehicle is a 2024
Silverado 2500 HD LTZ. It has RPO UQA, the Bose premium audio system with the T3 amplifier (owner-confirmed
2026-12-30). Source: ALLDATA `Radio-Navigation System
Schematics (IOK)/Speakers (U95-UQF)/README.md:24,62-65` and `Speakers (UQA)/README.md:36,49`; connector
end views `T3 Audio Amplifier X1/README.md:35-40` and `X2/README.md:35-43`.

## Unverified

- NXP SAF7751 is the tuner + audio DSP feeding the SoC over I2S/TDM — needs: board marking photo/teardown evidence with path.
- NXP TDF8532 is inside the T3 Bose amplifier (ALSA card `broxtontdf8532` is on the radio) — needs: amplifier teardown.
- I210 link speed 1000 Mbit/s on the AVB path — needs: ethtool/link log.
- Switch is BCM89551 on the MY22/DV unit and Marvell 88Q5050 on the live Y181 radio — needs: hardwareid property from each unit mapped through `init.bxtp_gm.rc:17-68`.
- AVB streams 3 RX + 3 TX, FIFO priority 50 — needs: AVB config/firmware citation (see `platform/avb_audio_transport.md` §4).
- Ethernet Bus 6 and CAN 5 are independent so loss of one does not disable the other — needs: fault-injection test.
- T3 X4 is a second housing or the mate of X1. The Body Builder Manual shows only three T3 connectors (X1, X2, X3) and no X4 (same PDF, pages 733 to 735, T3 Audio Amplifier X1, X2 and X3) — needs: ALLDATA component-location view or amplifier inspection.
