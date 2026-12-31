# Pi-Swap Feasibility

Scope: whether a Raspberry Pi 4/5 (or CM4/CM5) running custom AAOS could replace the OEM A11 radio and reuse the existing vehicle wiring. This document covers: CAN audit of the head unit, wake/status path, radio-removal consequences, audio and panel/touch interconnects, open capture items.
The evidence base is the Y181B clean-room firmware, owner real-vehicle tests, and GM service data. All Pi-side statements are inferred; no Pi hardware has been tested.

Evidence tags (this doc):
- CAN audit and capture plan: **[FW]** confirmed in firmware, **[INF]** inferred from firmware structure, **[VEH]** confirmed by the owner's real-vehicle test, **[GM]** general GM-platform knowledge, **[C]** confirmed (live capture), **[X]** external (other vehicle).
- Audio/panel sections: **[confirmed-fw]**, **[confirmed-vehicle]**, **[confirmed-service]** (GM ALLDATA / prior repo docs), **[inferred]**, **[general]**.

Related: [vehicle_network.md](vehicle_network.md) (topology, bus map, vlan tables), [can_network.md](can_network.md), [vip_ipc_ghs.md](vip_ipc_ghs.md), [avb_audio_transport.md](avb_audio_transport.md), [vehicle_config.md](vehicle_config.md), [ethernet_networking.md](ethernet_networking.md), [hardware_specs.md](../hardware/specs.md), [fsa_protocol.md](fsa_protocol.md), [ota_programming_roles.md](ota_programming_roles.md), [../hardware/connectors.md](../hardware/connectors.md).

## Summary of conclusions

- A Pi does not need to speak CAN. The radio presents to the vehicle as an automotive-Ethernet node (FSA/SOME-IP on vlan4/vlan5, AVB audio) and as CAN ECU 0x80 only across the GHS/VIP IPC boundary inside the radio's own SoC. A Pi cannot reproduce this boundary. [INF]
- The integration problems are Ethernet/FSA, AVB audio (including all chimes) and the GHS-hosted camera compositing, not CAN.
- Audio: the analog/USB-DAC fallback is the simplest path. Real AVB requires a bench capture of the A11-T3 stream first. [inferred]
- Panel: use a commodity touchscreen that the Pi drives natively, unless dash fit is mandatory. The OEM panel needs bespoke FPD-Link III bridge hardware.

## 1. CAN feasibility audit (firmware-grounded)

Image: `.../update_packages/Y181B/mountables/Y181B_cleanroom.img`, build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12, kernel **4.19.305**, x86_64 Intel Gen8 CSM, read via `7z` (no ext4 mount on this host).

### 1.1 The Android/AAOS guest has no CAN interface

- **No CAN driver anywhere.** Zero `can`/`socketcan`/`vcan`/`flexcan`/`slcan`/`j1939` kernel modules in either module set: the generic `os/vendor/lib/modules/` blob (**313 `.ko`** recursive; `find /Volumes/Y181B_cleanroom/os/vendor/lib/modules -name '*.ko' | wc -l` = 313, an upstream x86 collection: `bcmdhd`, `ath3k`, `dell-smm-hwmon`, etc., not all loaded) and the actually-loaded first-stage set in `boot/ramdisk_root/vendor/lib/modules/` (**11 modules**: `igb_avb, dwc3[-pci], xhci-{hcd,pci}, ti949_serdes, faceplate, atmel_mxt_ts, mei[-me], dynamic_spi_node`). [FW]
- **No CAN netdev is ever brought up.** No `ip link ... type can`, `slcan`, `ifup can*`, or `/dev/can*` in any `.rc` or shell script in system/vendor. [FW]
- **No CAN symbols in the vehicle stack.** `strings` on `gmvt`, `gmvt_client`, `android.hardware.automotive.vehicle@2.0-service-gm` (the GM VHAL), `IPCServer`, `vehicleaudiocontrol` shows no `socketcan`/`AF_CAN`/`gmlan`/`can0`/arbitration-ID handling. [FW]
- **Kernel `CONFIG_CAN` is settled.** Live `/proc/config.gz` is captured in every gm_enum run (Y175 and Y181): `CONFIG_CAN=y`, `CONFIG_CAN_RAW=y`, `CONFIG_CAN_BCM=y`, `CONFIG_CAN_GW=y`, `CONFIG_CAN_SLCAN=y`, `CONFIG_CAN_DEV=y`; `CONFIG_CAN_VCAN`/`CONFIG_CAN_VXCAN` explicitly unset. The CAN subsystem is built in but inert: no transceiver driver, no netdev bringup, no consumer, matching the modules/netdev/strings evidence. **[C GM_research .../analysis/adb/Y175/gm_enum_20260117_081801/raw/kernel_config.txt:1376 (+ Y181 gm_enum captures); FW for the modules/netdev/strings.]**
- **`gmvt` caveat.** `gmvt` (runs as `audioserver`, cap `NET_RAW`) is **GM Voice** (VA/VR; see `/vendor/etc/gmvt.cfg`: PCM nodes, VTC voice-tuning configs), not "GM Vehicle Transport." Its `NET_RAW` is for a voice stream socket, not vehicle CAN. Do not cite it as a vehicle-network daemon. [FW]

### 1.2 How the guest reaches the vehicle

Two paths exist, and both are confirmed from the guest side. [vip_ipc_ghs.md](vip_ipc_ghs.md) describes the full IPC/GHS architecture. [vehicle_network.md](vehicle_network.md) describes the topology.

1. **GHS hypervisor IPC mux.** The box runs Android as a Green Hills INTEGRITY guest (`/vendor/bin/ghs_set_is_virt.sh`: `is_virt=true` iff `/dev/ghs` exists). `IPCServer` ("**GhsComms**", `GhsCommsRx/TxThread`) multiplexes numbered logical channels over a UART-backed link and exposes them as `/dev/ipc/ipcN` sockets. Config `/vendor/etc/ipc4.cfg`: `com_device=/dev/ttyS1`, `com_speed=1000000`, `protocol_version=0x10`, `socket_prefix=/dev/ipc/ipc`, control iface `/dev/ipc/ctrlif_s` (gid `vehicle_network`), **lchannels index 0-20**. The GM VHAL opens **`/dev/ipc/ipc3`** = lchannel index 3, gid `vehicle_network`, the vehicle-signal channel. (`IPCServer` strings also reference `/dev/ghs/ipc` and `/dev/ttyS4`; the authoritative backing device per config is `/dev/ttyS1`.) [FW]
   - This confirms and refines the vehicle_network Join-points note ("VIP-SoC HDLC IPC `/dev/ttyS1`, 20 channels 1-20 ... Android never sees raw CAN"): same UART, same channel count. The peer at the far end of `/dev/ttyS1` (VIP MCU / a GHS partition) owns the physical CAN. The guest sees only cooked signals over IPC channel 3. [FW for the guest half; the far-end "VIP MCU" identity is prior project analysis, [INF]/[GM] for this build.]
   - **Power sequencing:** VIP firmware and bench CAN tests now establish power/lifecycle processing independently of AAOS. The driver-door/off sequence can initiate SoC shutdown; a mute-hold CAN sequence can request reset. It does not replace a physical measurement of individual supply rails. See [can_network.md](can_network.md) and the VIP lifecycle evidence in `../hardware/teardown.md`.

   **Native Probe08 follow-up.** With stock AAOS/GHS absent, `/dev/ttyS1` on PCI `00:18.1` exchanged CRC-valid HDLC traffic with VIP at 1 Mbps. The bounded tool received a protocol-`0x10` channel-0 flow-control message (21 entries), then six channel-3 messages, with zero bad CRCs. The short channel-3 payloads were `E1 02 10 00 01`, `E1 03 10 00 01`, `E1 01 10 00 01`, followed by the same three variants ending in `02`. Their application semantics remain unresolved. Repetition may indicate negotiation/retry, but the payloads are not yet decoded vehicle-property values.

   During that test, a change of the bench's CAN `284` candidate from value 2 to 4 and back to 2 produced VIP diagnostic state changes to `Propulsion` then `Run`. The test restored the original value. The native receiver decoded no corresponding new vehicle signal payload. This confirms that VIP continues CAN power-state processing without AAOS, while the SoC application handshake/subscription requirements remain unresolved. The already-confirmed CAN `4DA` driver-door path is documented in [can_network.md](can_network.md). Engine RPM and turn-signal UART forwarding were not newly tested here. The link exposes binary IPC, not a VIP shell, and does not establish unrestricted CAN injection, raw bus capture, or unrestricted memory access.

2. **Automotive Ethernet.** `igb_avb.ko` (Intel IGB + AVB/TSN) on **`eth0`**, brought up by `/system/bin/init_ethernet.sh`: `vlan5` = `192.168.1.100/24`, `vlan4` = `172.16.4.100/24` ("legacy_network"), static routes/neighbors to the peer ECUs. `daemon_cl` runs gPTP/802.1AS (invoked with `-GM`, `audio` group) and TSN Tspec, i.e. AVB audio + FSA/SOME-IP, the plane-2 topology in [vehicle_network.md](vehicle_network.md). Switch is Marvell (`vendor.harman.ethernetswitch=mrvl`). [FW] Note: the `-GM` flag is a command-line fact. The automotive gPTP profile gives the grandmaster role by static configuration (no BMCA/Announce). Thus the radio is the grandmaster by configuration (see §5).

### 1.3 Answer to Q1

For a Pi replacement, **you do not need to make the Pi speak CAN.** The OEM radio node presents to the rest of the vehicle as (a) an automotive-Ethernet node (FSA/SOME-IP on vlan4/vlan5, AVB audio) and (b) a CAN ECU (`0x80`) only via the far side of the GHS/VIP IPC boundary. This boundary lives inside the OEM radio's own SoC. A Pi cannot reproduce it. The realistic Pi integration surface is the Ethernet/FSA plane (largely reverse-engineered in [vehicle_network.md](vehicle_network.md) and [fsa_protocol.md](fsa_protocol.md)), not CAN. [INF from FW + existing doc]

## 2. Wake-up and vehicle-status signalling (guest view)

- Power/ignition state arrives as a HIDL service, not CAN NM frames: `vendor.gm.powermode@1.0` (`IPowerModing`, `IPowerModeListener`, `ISystemStateListener`). The VHAL registers for power-mode updates ("Failed to register for power mode updates from Power Moding service"), logs "Current system state: %s power mode: %s", and runs an acknowledge handshake (`acknowledgePowerModeChanged`, "power mode change complete acknowledged"). It carries an explicit `BPMM_START_STOP_IGNITION_SWITCH_PRESSED_REPORT` and an `IGNITION` state. [FW]
- `ALLDATA BBM` = `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf` (PDF page numbers). The K9 Body Control Module is the Power Mode Master (PMM). The K56 Serial Data Gateway Module is the Back-Up Power Mode Master. The power modes are Off, Accessory, Run, Propulsion and Start (`ALLDATA BBM` p.1012, Power Mode Description and Operation; p.1016 for the abbreviation PMM). The prefix `BPMM` in the firmware string agrees with the Back-Up Power Mode Master. The manual does not use the abbreviation BPMM. [GM/INF]
- Power mode timeouts: the Accessory mode stops after approximately 5 minutes. The Run mode stops after approximately 40 minutes with the transmitter in range, or 20 minutes out of range. The Propulsion mode stops after approximately 30 minutes with the transmitter in range, or 15 minutes out of range. The Run and Propulsion timers operate only in the conditions that the manual lists (`ALLDATA BBM` p.1013–1014, Automatic Power Mode Timeouts). [GM]
- Retained Accessory Power (RAP): the BCM controls RAP. RAP stays on for approximately 10 minutes after the Off mode if no door opens. Only the driver door stops the radio RAP. If an OnStar call is active, the Vehicle Communication Interface Module (VCIM) keeps the radio in RAP until the call stops (`ALLDATA BBM` p.1016, Retained Accessory Power). [GM]
- The A11 (IOK) connectors have battery positive voltage and ground only. They have no ignition, accessory or wake circuit (`ALLDATA BBM` p.236–250, A11 Radio X2 to X11 (IOK)). The radio gets the power mode from serial data on CAN 5. [GM]
- The far (GHS/VIP) side makes the network-management/wake decision. It delivers the decision to Android as discrete power-mode transitions over IPC channel 3. The guest neither sees nor generates CAN NM traffic. [FW for the guest interface; INF that NM lives on the far side.]
- The on-wire GM power-mode frame is an **[X] Cadillac capture** (`0x370`, `bit37:3` = Off/Acc/Run/Crank/Propulsion), not confirmed on this Silverado. The CAN/VIP side consumes it, not the guest. [can_network.md](can_network.md) lists it in the published-candidate comparison, which records `0x370` as absent in F1–F3 on this radio. The on-wire power-mode field actually observed is `284` b4 bits 3–5, raw `0`=Off, `1`=Accessory, `2`=Run, `4`=Propulsion (`can_network.md` Unverified). Do not merge it with Global A `0x1F1`.
- Vehicle-status signals (speed, gear, doors, accessory) reach apps through the standard AAOS VHAL property model, sourced over `/dev/ipc/ipc3`. The raw-to-property mapping is the bus-frame decode already in progress (Y181 emulator VHAL write path = bus-frame injection via `/dev/ipc/ipc3`; see [emulator.md](emulator.md)). [FW/INF]

## 3. Risk of physically removing the OEM radio node (summary)

[vehicle_config.md](vehicle_config.md) owns the full behaviour (removal-risk). This summary lists what drives the Pi design:

- **[VEH] measured** with the radio module removed: no rear/360 camera (compositing runs on the GHS partition of the radio's SoC; EVS HALs `android.hardware.automotive.evs@1.0/1.1` are present in the guest); no vehicle audio at all, including turn-signal ticks, door chimes and safety dings (radio is the whole-vehicle audio hub feeding the Bose T3 amp over the bus 6 `A11<->T3` AVB pair, `.103 = AMP_ETH`; `vehicleaudiocontrol` registers a "chime-playback-status" callback gated on `vendor.gm.powermode ISystemStateListener`; `libgmaudiopowermode.so` exists); cluster gauges and safety info unaffected (cluster `.106` Visteon IPC runs its own RTOS; only radio-fed cluster cards go blank).
- **[INF]/[GM] expected, not observed:** "lost communication with radio / IVI" U-code DTCs from modules expecting CAN ECU `0x80` (via gateway `0x45`) and Ethernet node `.100`; SOME/IP-SD peers lose `172.16.4.100`; driver-visible warning vs silent DTC untested. On an IOK vehicle, the only Ethernet pair of the K73 Telematic Control Module (bus 4) connects to the radio (`ALLDATA BBM` p.171, 250, 527). Radio removal thus disconnects the K73 Ethernet link. K73 stays on CAN 5 (`ALLDATA BBM` p.526). The effect on OnStar functions is not tested.
- **SecOC** is a replacement risk, not a removal risk: critical-control frames use OEM-held keys and there is no aftermarket provisioning path (SecOC section in [vehicle_network.md](vehicle_network.md)). A Pi cannot forge SecOC-protected frames. This is irrelevant if the Pi stays on the Ethernet/FSA plane. [X to INF]
- **Pi-design consequence:** a Pi must source ALL vehicle audio (chimes, turn-signal, seatbelt, safety dings), not just media, and drive the Bose amp over AVB/TSN. Safety-critical function (cluster RTOS) is independent of the radio. The radio is the camera compositor and the whole-vehicle audio hub. Both use transports (GHS, AVB Ethernet) that a Pi does not natively reproduce. CAN is not the integration problem. The integration problems are Ethernet/FSA + AVB audio + GHS-hosted camera.

## 4. Capture status and open items

Executed: a direct T1 tap on Ethernet Bus 2/4 (gateway/telematics) (BUELEC 100/1000Base-T1-TX-L media
converter, Marvell 88Q2112 + Realtek RTL8211FI at 100M, direct to a USB-GbE NIC; an intervening
switch silently strips 802.1Q tags). The tap confirmed the VLAN 2 (AVB) / VLAN 5 (service) / VLAN 4
(internal) tag structure and the port/allowlist map (Open items #1, #7 in
[vehicle_network.md](vehicle_network.md)). [V, bench]

Unverified (open capture items):
- Bus 6 (amp/AVB) T1 tap; power-mode/ignition-transition capture (FSA `0x5AA5` exchange consumed by
  `vendor.gm.powermode`); which SOME/IP-SD services vanish when the radio is pulled; VLAN-502 CAN
  mirror on this unit — needs: bench pcap across power-on / ignition transitions.
- `/dev/ipc/ipc3` (lchannel 3) raw-frame-to-VHAL-property map — needs: bench log correlated to
  ignition/gear/speed.
- Gateway `0x45` NM/wake + status frames; removal-DTC survey (U-codes before/after radio removal) —
  needs: USB-CAN capture / GM scan tool.
- Whether T3 amp is a pure AVB-Ethernet sink with no local chime generator — needs: AVB stream proof.

See also [../hardware/connectors.md](../hardware/connectors.md) (physical harness carrying these buses) and [ota_programming_roles.md](ota_programming_roles.md) (module programming over this network).

## 5. Audio: transport and Pi feasibility

[avb_audio_transport.md](avb_audio_transport.md) owns the wire layout, streams, usage-to-bus mapping, and replacement-endpoint gaps. Its VLAN 2 reference contains the measured AAF PCM packing, VLAN/priority, and public usage map. The Pi reasoning rests on the firmware/vehicle facts below. This document keeps the evidence so the argument is self-contained:

**Two amp paths exist in firmware; this vehicle uses the Ethernet-AVB one.**

- [confirmed-fw] On-SoC audio is Intel SST DSP -> I2S/TDM -> **NXP TDF8532** 4-ch class-D amplifier-codec. Driver `snd-soc-tdf8532.ko` (`sound/soc/codecs/tdf8532.c`, `alias=i2c:tdf8532`) + Intel machine driver `snd-soc-sst_bxt_tdf8532.ko`. These kernel codec drivers control the TDF8532. The control path is not `/dev/i2c-3`. `/dev/i2c-3` is the Dirana tuner bus (`i2cTuner12="/dev/i2c-3/38"`; SELinux `dirana3_device`), not a TDF8532 control node (see [hardware/specs.md](../hardware/specs.md)).
- [confirmed-fw] A full automotive Ethernet AVB audio stack gates audio bring-up:
  - `vendor/lib/modules/igb_avb.ko`: Intel I210 GbE driver with AVB/TSN extensions (mainline `igb` disabled per ../hardware/specs.md).
  - AVB StreamHandler service (COVESA/GENIVI-style, IEEE 1722/AVTP). `init.audio.rc` blocks on `init.svc.vendor.avbstreamhandler=running` and `vendor.avb.streamhandler.ready=true` before starting PulseAudio and the audio HAL.
  - `service vendor.earlyavbaudio /vendor/bin/early_audio_alsa_avb.sh`: early-boot AVB audio, before Android is fully up; candidate carrier for safety-relevant early chimes [inferred].
  - Route/param configs select transport: default `persist.vendor.audio.audioConf = AudioParameterFramework-tdf8532-no-eavb.xml` (local I2S to TDF8532), alternates `...-eavb-master-raw.xml`, `...-eavb-master.xml`, `...-eavb-slave.xml`, keyed on `persist.vendor.eavb.mode` and AVB profile names `MRB_Master_Audio` / `MRB_Slave_Audio` (IEEE 1722a compatibility flag `d6_1722a`). Same SST DSP, switchable output route.
- [confirmed-service] For this vehicle the active path is Ethernet AVB to an **external Bose T3 amplifier**: GM ALLDATA Data Link Communications data records physical Ethernet **bus 6 (ports 7214/7215) = A11<->T3 Bose amp.** The Intel I210 of the A11 is the gPTP grandmaster by static configuration (`-GM`, `daemon_cl.rc:9`). The automotive profile uses static assignment, not BMCA election ([avb_audio_transport.md](avb_audio_transport.md) §2). The default `no-eavb` config in the generic image is a base-trim/build fallback; the LTZ-with-Bose truck streams IEEE-1722 audio over Ethernet to T3. The local TDF8532 I2S path is the base-audio, no-Bose variant [inferred].
- [confirmed-vehicle] **Scope increase: the radio is the whole vehicle's audio hub.** With the A11 removed the owner had no audio at all, no media, no turn-signal ticks or door chimes. A body/chime module elsewhere generates the chime/turn-signal audio. The radio renders it to the speakers. This is consistent with both firmware facts. The radio is either the mixer/source of that audio or the AVB gPTP grandmaster. If you remove it, the AVB clock domain collapses and T3 goes silent regardless of who sourced the stream. A Pi cannot just "play infotainment audio". To preserve today's behaviour, it must also (i) act as the static gPTP grandmaster for the audio domain, and (ii) carry/relay the chime/turn-signal audio path to the speakers. If the Pi omits (ii), the turn-signal and seatbelt/door chime audio is lost.

**Audio feasibility (Pi):**

- **AVB reuse is plausible and is the same physical network already decoded (FSA), just a different pair/protocol. [inferred, medium confidence]** Linux has the pieces: a TSN-capable NIC (Intel I210/I225/I226, or a USB/HAT with TSN), `linuxptp` for 802.1AS/gPTP (the Pi would need to be grandmaster), kernel `AF_PACKET`/ETF/TAS qdiscs + `libavtp`, and the open-source COVESA AVB StreamHandler, the component this firmware runs. The Pi 4/5 on-board NIC is not TSN/AVB-capable, so this route needs an add-on TSN NIC. A CM4/CM5 + carrier with an I210/I226 over PCIe is one route. Hard parts: matching Bose T3's exact AVTP stream format, admission/control, and gPTP timing. The VLAN 2 reference ([avb_audio_transport.md](avb_audio_transport.md)) measures the active AAF PCM packing, VLAN/priority, and public usage map. Bose admission, presentation timing and control remain unresolved. The switch has static reservations for the streams (`msrpCfg`), and no SRP/MSRP frames are on the wire at runtime ([avb_audio_transport.md](avb_audio_transport.md) §11.7). A replacement talker does not need SRP messages. However, a stream with a new multicast DMAC needs a change to the switch configuration.
- **The local-I2S TDF8532 path is a poor Pi target. [inferred]** It presumes a directly wired NXP amp with proprietary I2C control. A Pi's I2S/TDM link to a foreign amp is fragile, and the amp of this truck is external over AVB anyway.
- **Pragmatic fallback [general]:** do not preserve the OEM amp bus. Feed the existing speakers from a Pi audio out (analog line-out via USB/HAT DAC, or the Pi driving a simple aftermarket class-D amp). This loses the Bose DSP tuning. Critically, arrange the chime/turn-signal audio some other way, or accept its loss (with the safety caveat above).

## 6. Panel and touch

Platform note: Intel Apollo Lake / "broxton", x86_64, kernel 4.19.305, Android 12 under the GHS hypervisor, not ARM/Qualcomm. Audio and display blocks are Intel-SoC peripherals (Intel SST/SOF DSP, i915 display), so a Pi (ARM, VideoCore/DSI) is a different silicon family at both ends. Firmware evidence: `Y181B_cleanroom.img` (ext4, read via `7z`; not mountable on macOS, no `debugfs`).

- [confirmed-service] Panel is **Chimei Innolux DD134IA-01B, 2400x960 @ 60 Hz, ~13.4"** ([hardware_specs.md](../hardware/specs.md); system `lcd_density=200`, physical ~193 dpi).
- [confirmed-fw] The display link is **TI FPD-Link III, not raw LVDS from the SoC.** Driver `ti949_serdes.ko` (`drivers/video/gm-serdes/ti-949.c`) is a TI **DS90UB949** serializer; its recovery routine `reinit_ti949_948` names the partner **DS90UB948** deserializer at the panel. Signal chain (TI device documentation): i915 HDMI -> DS90UB949 serializer -> single FPD-Link III coax/STQ -> DS90UB948 deserializer at the panel -> LVDS into the panel TCON. "LVDS" is the last hop only, downstream of the deserializer. Serializer control is I2C: `init.bxtp_gm.rc` chmods `/dev/i2c-7` and `insmod`s `ti949_serdes.ko`. The `949-errata-fix` service (`vendor/bin/949-errata-fix`) runs alongside (serdes init lives in the EVS/camera mixin). The firmware driver names the parts `ti949`/`ti948` (`ti949_serdes.ko`, `ti-949.c`, `reinit_ti949_948`). The full TI part numbers `DS90UB949`/`DS90UB948` are from TI device documentation, not firmware strings. The `earlyEvs` and `evs_app` service definitions in `init.bxtp_gm.rc` (L976, L1018) are commented out and the `earlyEvs_harman`/`evs_broxton_app_harman` binaries are not present in the Y181B image.
- [confirmed-fw] Touch = **Atmel maXTouch** (`atmel_mxt_ts.ko`, `insmod` at `init.bxtp_gm.rc:73`), on **I2C bus 7 at 0x4B** (`.../atmel_mxt_ts/7-004b/reinit_mxt`; matches ../hardware/specs.md "Atmel maXTouch, I2C-7 @ 0x4B"). The "16-point multitouch" figure is from the Y177 snapshot only. ../hardware/specs.md marks it UNVERIFIED on Y181 (no `getevent -p` capture).
- [inferred, high confidence] **Touch I2C is tunneled back over FPD-Link III.** The maXTouch and DS90UB949 share the same i2c-7 bus, and `reinit_mxt` is paired with `reinit_ti949_948` (re-init serdes, then re-init touch after a link drop). In FPD-Link III the DS90UB948 bridges a remote I2C segment back over the coax to appear as a local bus on the head unit. The display is an integrated module (LVDS panel + DS90UB948 + Atmel maXTouch) joined to the radio by one FPD-Link III coax that carries forward video + a bidirectional back-channel I2C (touch + serdes + backlight control).
- [confirmed-vehicle] With the radio removed there is no rear/360-camera overlay on the display: camera compositing runs on the radio's own Intel SoC/GHS. (The EVS HAL libraries `android.hardware.automotive.evs@1.0/1.1.so` are present in `system/lib64`; the `evs_app`/`earlyEvs` services are commented out in `init.bxtp_gm.rc` in this image and the `949-errata-fix` service is active.) This independently confirms the radio's SoC drives the panel directly, with no separate video ECU in the path. (Owner also confirms the instrument cluster is a separate independent RTOS, unaffected; out of scope.)

**Panel/touch feasibility (Pi):**

- **Video: a bridge-chip problem, not raw LVDS. [inferred/general]** A Pi has no LVDS or FPD-Link III output. To drive this OEM panel the Pi must originate FPD-Link III, i.e. drive the panel's DS90UB948 from a Pi source. Practical route: Pi HDMI -> a compatible DS90UB949 serializer -> the panel's 948; or replace the panel-side deserializer board. Serializer input interfaces are not interchangeable. The design is buildable from catalog TI FPD-Link III parts, but it needs bespoke integration (link training, I2C-passthrough mapping, backlight/PWM, exact DS90UB948 strap config). It is not plug-in. Panel timing for the 2400x960 mode must be matched (not fully enumerated in firmware; **open**).
- **Touch: the tractable half. [inferred, high confidence]** If video is otherwise solved, the maXTouch is a standard I2C device (0x4B) with a mainline `atmel_mxt_ts` driver. A Pi can read it directly on one of its I2C buses (plus the maXTouch CHG/interrupt line), independent of the FPD-Link back-channel, if the controller can be wired to the Pi's I2C rather than trapped behind the deserializer. If it must stay behind the 948, the Pi gets it via the serializer's I2C passthrough, the same bridge work as video.

## 7. Recommendation

- **Audio:** the OEM path rides the already-mapped automotive Ethernet: a CM4/CM5 + TSN NIC that runs linuxptp + the open COVESA AVB StreamHandler would re-originate the bus-6 AVB stream to the Bose T3 and act as gPTP grandmaster. Stream-format/SRP details and the chime/turn-signal relay are unproven (see Unverified). The analog/USB-DAC-into-amp fallback does not require matching the AVB stream. A bench capture of the A11-T3 stream is a prerequisite for the AVB path.
- **Panel/touch:** to reuse the OEM FPD-Link III panel, you need bespoke serializer integration. The panel is dash-integrated (~13.4" 2400x960 shaped module). A commodity touchscreen driven natively by the Pi (DSI/HDMI + USB/I2C touch) does not use the OEM panel interconnect. The maXTouch controller is a standard I2C device with a mainline driver; the FPD-Link III video origination is unproven on a Pi (see Unverified).
- **CAN / vehicle signals:** stay on the Ethernet/FSA plane; do not originate SecOC-protected CAN. Wake/ignition handling, camera compositing and the IPC channel-3 payload remain unreplicated (capture plan items 1-3).

**Confidence summary:** chip identities, buses and transport mechanisms are [confirmed-fw]; the amp topology of this vehicle (AVB -> Bose T3) is [confirmed-service]; the radio-as-audio-hub and local-panel-compositing facts are [confirmed-vehicle]. All Pi-side feasibility statements are [inferred]/[general]; no Pi hardware was tested.

## Open conflicts

1. **CGM identity `.107` vs `.112`.** Whether `.107` (RTOS, 172.16.4.107) and `.112` (CGM_ETH, 192.168.1.112) are one dual-homed node is unresolved ([vehicle_network.md](vehicle_network.md) vlan4/vlan5 sections and Open conflicts). The CGM is the K56 Serial Data Gateway Module. The telematics module is K73, a different module (`ALLDATA BBM` p.215).
2. **Gateway 0x45 = CGM?** This document uses "gateway `0x45`" as the source does. The proof on the wire that CAN `0x45` is K56 is open item 3 in [vehicle_network.md](vehicle_network.md#open-items). This open item applies to capture-plan items 4-5.

## Unverified

All Pi-side feasibility statements are inferred; no Pi hardware has been tested.

- Pi re-origination of the bus-6 AVB stream to the Bose T3 (stream format, admission, presentation timing, static gPTP-grandmaster role) — needs: a bench pcap of the A11–T3 AVB stream and a Pi + TSN-NIC bench test.
- Pi origination of FPD-Link III to drive the OEM panel's DS90UB948 (link training, I2C-passthrough mapping, backlight/PWM, DS90UB948 strap config, 2400x960 panel timing) — needs: bench integration with a DS90UB949-class serializer.
- Whether the T3 amp is a pure AVB sink with no local chime generator — needs: AVB stream proof.
- Open capture items (bus-6 AVB tap; power-mode/ignition transition capture; SOME/IP-SD service survey on radio removal; VLAN-502 CAN mirror; `/dev/ipc/ipc3` raw-frame-to-VHAL-property map; gateway `0x45` NM/wake + removal-DTC survey) — needs: the bench pcap / scope / USB-CAN captures listed in §4.
