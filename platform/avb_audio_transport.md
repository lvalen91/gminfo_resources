# AVB Audio Transport

Scope: the radio-to-amplifier audio path. It covers gPTP, IEEE 1722 AVTP AAF streams and the subtype-5 clock-reference
stream on VLAN 2, the AAOS usage-to-bus mapping, and the firmware audio stack (AVB StreamHandler, early AVB audio, local
TDF8532 I2S path).
Not in this document: VLAN 4/5 tables, switch config and the physical bus map ([ethernet_networking.md](ethernet_networking.md)). Also not here: the panel,
touch and serdes display chain ([hardware_specs.md](../hardware/specs.md), [pi_swap_feasibility.md](pi_swap_feasibility.md)).

Related: [ethernet_networking.md](ethernet_networking.md), [vehicle_network.md](vehicle_network.md),
[hardware_specs.md](../hardware/specs.md), [pi_swap_feasibility.md](pi_swap_feasibility.md),
[vehicle_config.md](vehicle_config.md), [emulator.md](emulator.md), [fsa_protocol.md](fsa_protocol.md),
[AAOS Audio Probe](../tools/bench/aaos_audio_probe/README.md),
[UDS live-control reference](../diagnostics/diagnosticsd_protocol.md#live-bench-controls).

Evidence pointer abbreviations:

| Abbreviation | Path |
|---|---|
| `Y181B:` | `/Volumes/Y181B_cleanroom/os/` (Y181B firmware image, mounted) |
| `ENGINE` | `Y181B:vendor/lib64/libias-media_transport-avb_streamhandler.so` |
| `PLUGIN` | `Y181B:vendor/lib64/pluginias-media_transport-avb_configuration_reference.so` |
| `T1-IV` | in-vehicle T1 pcaps `in-vehicle/t1_2026-12-04T{21-21-33,22-29-42,22-44-52,22-55-52}Z.pcap`, `.../sps-tool/Driving/t1_2026-12-04T{23-09-04,23-15-36}Z.pcap` (10,485,397 frames total across the 6 pcaps). Tap = unused radio T1 port; different radio unit than the bench unit. |
| `ALLDATA BBM` | `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`. All `ALLDATA BBM` page numbers are PDF pages. Data Communications: PDF p.171 |

No evidence root retains the bench T1 captures `t1c1`, `t1c11`, `t1c12` and the 2026-11-13 / 2026-11-15 bench captures. The measurements that come only from
those captures are in [Unverified](#unverified).

## 1. Summary and inventory

| Item | Value | Evidence |
|---|---|---|
| NIC | Intel I210 | `Y181B:vendor/lib/modules/igb_avb.ko` PCI aliases `8086:157B`/`8086:157C`; `PLUGIN` 0x11cd8 = `0x0001157c` |
| gPTP role | configured grandmaster (`-GM`) | `Y181B:vendor/etc/init/daemon_cl.rc:9` |
| AVB StreamHandler version | 3.2.7.2 | `Y181B:vendor/bin/avb_streamhandler_app` string `Version -P- 3.2.7.2` (offset 0x10822) |
| External audio endpoint | `192.168.1.103` = `AMP_ETH` | `Y181B:system/bin/init_ethernet.sh:38-39`; not observed in `T1-IV` |
| Physical amp pair | Ethernet bus 6, circuits 7214/7215: A11 X11 pins 8/9 to T3 Audio Amplifier X3 pins 1/2 | `ALLDATA BBM` PDF p.171 and connector end views |
| Audio output buses | 12: `bus0`-`bus8`, `bus11`-`bus13` | `Y181B:vendor/etc/audio_policy_configuration.xml` devicePort list |

The T3 Audio Amplifier has eight speaker output pairs (`ALLDATA BBM` PDF p.733 and p.734, T3 Audio Amplifier X1
and X2). The outputs are: left front door, right front door, left rear door, right rear door, left front midrange,
right front midrange, front center and subwoofer. The `csm_amp` stream has six positions. Thus, the map from
positions to speaker outputs is not one-to-one. The map from each AVTP position to each speaker output is unknown.

## 2. gPTP

| Item | Value | Evidence |
|---|---|---|
| Daemon command | `daemon_cl eth0 -G audio -V -GM -INITPDELAY 127 -INITSYNC -5 -OPERSYNC -1 -OPERPDELAY 127` | `Y181B:vendor/etc/init/daemon_cl.rc:9` |
| Start condition | `persist.vendor.eavb.mode=m` and `persist.vendor.gptp.automotive_profile=y` | `daemon_cl.rc:49-56` |
| StreamHandler PTP options | `-k ptp.pdelaycount=0 -k ptp.synccount=0` | `Y181B:vendor/etc/init/avb_streamhandler_app.rc:10` |
| Encapsulation | untagged, EtherType `0x88f7`, DMAC `01:80:c2:00:00:0e` | `T1-IV` (403,338 gPTP frames) |
| Message types | Sync + Follow_Up only, equal counts; 0 Announce, 0 Pdelay, 0 Signaling | `T1-IV` |
| Source MAC / clockIdentity | `02:00:00:00:00:03` / `02:00:00:ff:fe:00:00:03` port 4 | `T1-IV`; first frame `t1_2026-12-04T22-55-52Z.pcap` frame 9 |
| `logMessageInterval` | -5 (matches `-INITSYNC -5`); measured 30.24 Sync/s | `T1-IV` files 2, 3 |

The automotive gPTP profile (`persist.vendor.gptp.automotive_profile=y`) disables BMCA. It assigns the grandmaster
role by static configuration. `T1-IV` contains 0 Announce frames, which is the on-wire signature of that profile.
The radio I210 is the configured grandmaster (`daemon_cl ... -GM`, `daemon_cl.rc:9`). The backbone switch is a
time-aware relay and is a slave of the radio I210.

The switch configuration is in `dot1asCfg`, byte offset 178281, of the switch firmware package (part 85759612;
`ETHSW` in [ethernet_networking.md](ethernet_networking.md)):

- `avnuClockState` is `slave`.
- `intf 5` (the I210 uplink) has `avnuRole` `slave`.
- All leaf ports have `avnuRole` `master`.

Thus a relay port sends the on-wire Sync/Follow_Up frames. The source MAC is `02:00:00:00:00:03`, the clockIdentity
is `02:00:00:ff:fe:00:00:03` and the port is 4. This MAC is not the radio AVTP MAC `02:04:00:00:01:00`. Only
Announce frames carry the grandmasterIdentity. This profile does not send Announce frames, so the
grandmasterIdentity is not on the wire.

Bus 2 (A11 X11 pins 3/4 to K56, circuits 4758/4757; `ALLDATA BBM` PDF p.171) VLAN/PCP on the T1 tap (`T1-IV`):

| Traffic | VLAN | PCP |
|---|---|---|
| AVTP, radio `02:04:00:00:01:00` | 2 | 2 (9,797,394 / 9,797,394 frames) |
| Radio ARP, mDNS, ICMPv6 RS | 4, 5 | 1 |
| Radio IGMP (`224.0.0.22`), MLD | 4, 5 | 0 |
| CGM-side hosts `02:05:00:00:02:00`, `10:66:50:0c:ed:d3` | 4, 5 | 0 |

Radio egress QoS map `0:1`: `Y181B:system/bin/init_ethernet.sh:5,8`.

On the `T1-IV` tap, VLAN 2 contains only the clock-reference stream (`91:e0:f0:00:fe:01`) and `csm_rsi`
(`91:e0:f0:00:fe:03`). Each stream has 750 pps (section 11.3). The backbone switch uses the multicast DMAC to
forward each VLAN 2 stream to a different egress port. The source is the switch package `msrpCfg.streamCfg`, byte
offset 180453 ([ethernet_networking.md §2.2](ethernet_networking.md#22-switch-port-labels)):

- `csm_rsi` → port bit 0
- `csm_amp` → bit 1
- `csm_tcp` → bit 3
- clock reference → bits 0/1/3

The tap sees exactly the bit-0 membership (`csm_rsi` + clock reference). This membership identifies the tap port
as the RSI leaf port. The switch forwards `csm_amp` (bit 1) and `csm_tcp` (bit 3) to other ports, and they are
absent from `T1-IV`. The 2026-11-02 BUS2 direct tap (external source notes, not retained) saw all four talker
streams because the tap was on the talker/uplink side.

## 3. Live AVTP player audio recovery

No evidence root retains the capture and audio artifacts. The results are in [Unverified](#unverified).

Policy sample rate: `mixport_bus0`-`mixport_bus7` profiles are `AUDIO_FORMAT_PCM_16_BIT`, `samplingRates=48000`
(`Y181B:vendor/etc/audio_policy_configuration.xml:106-144`). The sample-rate conversion runs in the
AOSP AudioFlinger mixer inside the AAOS guest, before the HAL. The media bus is a non-direct mix
port with a 48000-only profile, so a 44.1 kHz track resamples at the mixer. A runtime dump shows a
44.1 kHz track on a 48 kHz output. PulseAudio (`resample-method = copy`, all sinks 48000), ALSA (the
playback PCMs are `type pulse`) and the AVB ASRC (a clock-drift controller only) do not perform it.
Amplifier maximum accepted rate: unknown.

## 4. VLAN, stream inventory and packet layout

| Traffic | Encapsulation | Evidence |
|---|---|---|
| AAF audio, subtype `0x02` | 802.1Q VID 2, PCP 2, EtherType `0x22f0` | `T1-IV` |
| Clock reference, subtype `0x05` (section 11.2) | 802.1Q VID 2, PCP 2, EtherType `0x22f0`, 60-byte frames | `T1-IV` |
| gPTP | untagged, EtherType `0x88f7` | `T1-IV` |

VLAN 2 audio is raw Ethernet AVTP (EtherType `0x22f0`), not IP/UDP/RTP. The size aliases below are local labels.
The classification uses subtype, stream ID and stream data length.

| Alias | Stream (section 11.4) | AAF payload bytes | Channels | Packing | Evidence |
|---|---|---:|---:|---|---|
| A768 | `csm_amp` | 768 | 6 | 64 frames x 6 x 2 bytes, PCM16 BE, 48 kHz | `PLUGIN` 0x127a0 (6 ch, 48000); 768/(6x2) = 64; 48000/64 = 750 pps |
| A512 | `csm_rsi` | 512 | 4 | 64 x 4 x 2 | `PLUGIN` 0x127c8; `T1-IV` 512 B payload, 554 B frame, 750.0 pps (files 2-4) |
| A128 | `csm_tcp` | 128 | 1 | 64 x 1 x 2 | `PLUGIN` 0x127f0 only |

Tagged AAF frame layout (offsets from destination MAC). Measured values are from every `csm_rsi` frame in `T1-IV`
(4,898,660 frames, one header variant); the `csm_amp` column is derived from `PLUGIN` 0x127a0 and the section 11.1 writer.

| Byte offset | Bytes | Field | `csm_rsi` (measured) | `csm_amp` (derived) |
|---:|---:|---|---|---|
| 0 | 6 | destination MAC | `91:e0:f0:00:fe:03` | `91:e0:f0:00:fe:02` |
| 6 | 6 | source MAC | `02:04:00:00:01:00` | same |
| 12 | 2 | TPID | `81 00` | same |
| 14 | 2 | TCI (PCP 2, DEI 0, VID 2) | `40 02` | same |
| 16 | 2 | EtherType | `22 f0` | same |
| 18 | 1 | subtype | `02` | same |
| 19 | 1 | flags (stream-ID valid, timestamp valid) | `81` | same |
| 20 | 1 | sequence number, mod 256 | increments | same |
| 21 | 1 | reserved | `00` | same |
| 22 | 8 | stream ID | `91e0f000fe810002` | `91e0f000fe810001` |
| 30 | 4 | AVTP timestamp | 32-bit, wraps | same |
| 34 | 1 | format | `04` (INT16) | `04` |
| 35 | 1 | zero | `00` | `00` |
| 36 | 1 | nominal sample rate code | `05` (48 kHz) | `05` |
| 37 | 1 | bit depth | `10` | `10` |
| 38 | 2 | stream data length | `02 00` | `03 00` |
| 40 | 2 | channel count | `00 04` | `00 06` |
| 42 | n | interleaved PCM | 512 B | 768 B |

Frame length without FCS: 18 + 24 + payload (554 B measured for `csm_rsi`; 810 B for `csm_amp`).

A768 payload addressing: sample at `payload[2 * (6 * frame + position)]`, `frame = 0..63`, `position = 0..5`, signed
16-bit big-endian. Synthetic example frame:

```text
03 e8  fc 18  00 00  00 00  00 00  00 00
 +1000  -1000      0      0      0      0
   P1     P2     P3     P4     P5     P6
```

To decode the payload:

1. Strip the Ethernet/VLAN/AVTP headers.
2. Concatenate the payloads for each stream ID.
3. Handle the sequence gaps explicitly.
4. Exclude the padding and the FCS.

This procedure decodes the payload. It is not a talker implementation.

## 5. Public AAOS usage to AVTP mapping

Context-to-bus mapping (`Y181B:vendor/etc/car_audio_configuration.xml:30-62`):

| Context | Bus |
|---|---|
| `music` | `bus0_media_out` |
| `navigation` | `bus1_navigation_out` |
| `voice_command` | `bus2_voice_command_out` |
| `call_ring` | `bus3_call_ring_out` |
| `call` | `bus4_call_out` |
| `alarm` | `bus5_alarm_out` |
| `notification` | `bus6_notification_out` |
| `system_sound` | `bus7_system_sound_out` |

Output bus names (`Y181B:vendor/etc/audio_policy_configuration.xml`): `media`, `navigation`, `voice_command`,
`call_ring`, `call`, `alarm`, `notification`, `system_sound`, `ecall_ring`, `mix_unduck`, `audio_cue`,
`high_priority_mutex` (`busN_<name>_out`, N = 0-8, 11-13). The bus count is not the zone count.

No evidence root retains the probe logs for the usage-to-A768-position results and the system-usage (`setSystemUsage`) results.
The results are in [Unverified](#unverified).

## 6. Diagnostic tone correlation follow-up

Four speaker selectors requested 475 Hz for LF/RF/RR/LR (DIDs `41E2`/`440A`/`440B`/`440C`; `GMAudioManager.enableSineGenerator((short)0,475)`) per [diagnosticsd_protocol.md](../diagnostics/diagnosticsd_protocol.md) (§ routine `0x0475`). No evidence root retains the correlation captures that the team took against those tones. They are in [Unverified](#unverified). Section 11.2 explains the ACF "type 3, 1024-byte length" decode of subtype-5 frames.

## 7. Firmware audio stack (Y181B, kernel 4.19.305, Intel Apollo Lake "broxton", Android 12 under GHS)

Evidence base: `Y181B:`. The kernel is `4.19.305-240125T145315Z-gf1edde901aa7` (`Y181B:vendor/lib/modules/`);
`ro.build.version.release=12` (`Y181B:system/build.prop`).

Two amplifier paths exist in firmware:

- **Local path:** Intel SST to I2S/TDM to NXP TDF8532. Drivers `snd-soc-tdf8532.ko` (strings `sound/soc/codecs/tdf8532.c`,
  `alias=i2c:tdf8532`) and `snd-soc-sst_bxt_tdf8532.ko` (`Y181B:vendor/lib/modules/`). `init.audio.rc:8-9` changes the owner of
  `/dev/i2c-3` to `audioserver` (`Y181B:vendor/etc/init/hw/init.audio.rc`).
- **AVB path:**
  - `Y181B:vendor/lib/modules/igb_avb.ko` (I210 driver with AVB extensions); `# CONFIG_IGB is not set`
    (`evidence/enumeration/Y181/jun2026/raw/kernel_config.txt:2049`).
  - `init.audio.rc:35-45`: PulseAudio waits for `init.svc.vendor.avbstreamhandler=running` and
    `vendor.avb.streamhandler.ready=true`. The audio HAL restarts after PulseAudio is running.
  - `service vendor.earlyavbaudio /vendor/bin/early_audio_alsa_avb.sh`, started on `vendor.avb.streamhandler.ready=true`
    (`Y181B:vendor/etc/init/hw/init.bxtp_gm.rc:729,735`). The script body is
    `sleep 0.5 && alsa_aplay -vv -Dplug:avb:eavb_early_media -d5 /vendor/media/boot.wav`. The script plays the
    early chime `/vendor/media/boot.wav` through the AVB early-media ALSA device
    (`Y181B:vendor/bin/early_audio_alsa_avb.sh:3`).
  - Default `persist.vendor.audio.audioConf = AudioParameterFramework-tdf8532-no-eavb.xml`; alternates
    `...-eavb-master-raw.xml`, `...-eavb-master.xml`, `...-eavb-slave.xml` keyed on `persist.vendor.eavb.mode`
    (`init.bxtp_gm.rc:698-708`; files in `Y181B:vendor/etc/parameter-framework`).
  - `init.bxtp_gm.rc` sets `persist.vendor.avb.profile.name` to `MRB_Master_Audio_Raw` (`eavb.mode=m`, `avb.clock.raw=y`),
    `MRB_Master_Audio` (`m`, `n`) or `MRB_Slave_Audio` (`s`) (`init.bxtp_gm.rc:1131-1138`; the build.prop default
    `MRB_Master_Audio`, `Y181B:vendor/build.prop:149`). No rc file or binary reads `avb.profile.name`.
    The StreamHandler runs `-t GM3 -p CSM` (`avb_streamhandler_app.rc:10`).
  - `compatibility.audio=d6_1722a`: `avb_streamhandler_app.rc:17`; `init.bxtp_gm.rc:1126`.
- **Physical path in this vehicle:** Ethernet bus 6 to T3 Audio Amplifier (`ALLDATA BBM` PDF p.171).
- **Radio removal (user-observed):** with the A11 radio removed, the vehicle has no media audio, no turn-signal ticks and no door chimes.
  The mechanism (radio as mixer/source or loss of the gPTP/AVB domain) is not determined. Related firmware strings:
  [vehicle_config.md §7](vehicle_config.md#7-removal-risk-behaviour-oem-radio-node).

## 8. What a replacement endpoint still needs

Not determined from available evidence:

- Bose output-speaker routing, EQ/crossover, gain/limiter, balance/fade.
- A128 (`csm_tcp`) on the wire; runtime trigger for A768 positions 5/6 (1-based).
- Listener-side clock recovery behaviour.
- Amplifier requirements beyond gPTP and the static streams (radio runs no SRP/MSRP: section 11.7).
- Amplifier wake/power/mute and CAN sideband dependencies.

For the Pi-based replacement and the serdes/touch path, see [pi_swap_feasibility.md](pi_swap_feasibility.md),
[hardware_specs.md](../hardware/specs.md).

## 9. Bus 6 rewire and live position-mapping confirmation

No evidence root retains the Bus 6 captures. The results are in [Unverified](#unverified).

Capture interface layout (code):

| Interface | 802.1Q tag in captured bytes | EtherType offset | AVTP header offset | Evidence |
|---|---|---:|---:|---|
| `end0` (parent) | present | 16 | 18 | `pibench/core/coordinators/avb.py:316-328`; `tools/bench/avb_listen.py:198-207` |
| `end0.2` (VLAN subinterface from `t1.vlan.up id=2`) | stripped by kernel | 12 | 14 | same; `tools/bench/avb_listen.py:10` |

## 10. Emulator audio

The real audio HAL is `vendor.hardware.audio@5.0-harman-custom-service`
(`Y181B:vendor/etc/init/vendor.hardware.audio@5.0-harman-custom-service.rc`). `Y181B:vendor/bin/` contains `daemon_cl`,
`avb_streamhandler_app` and `eavbmgr`. Emulator configuration: [emulator.md](emulator.md).

## 11. Wire format, stream identity and transmit chain from firmware

Positions in this section are 0-based (section 5 position N = position N-1 here). The pcap decoder is
`pibench/core/coordinators/avb.py` (`avb.analyze`, `analyze_pcap` at :454).

### 11.1 AAF header is IEEE 1722a Draft 6, not IEEE 1722-2016

`avb_streamhandler_app.rc:17` passes `-k compatibility.audio=d6_1722a`; the CSM profile registry holds the same key
(11.4). In `ENGINE`:

| Function | Address (`nm -D`) | Behaviour |
|---|---|---|
| `IasAvbAudioStream::getCompatibilityModeAudio()` | 0x62b10 | returns 2 for `"d6_1722a"`; other return values: see Unverified |
| `IasAvbAudioStream::getSampleFrequencyCode(rate)` | 0x61750 | index into `sampleRateTable` |
| `sampleRateTable` | 0x1681d0 | `0, 8000, 16000, 32000, 44100, 48000, 88200, 96000, 176400, 192000, 24000` (48000 = code 5) |
| `prepareAllPackets()` | 0x64bd0 | mode != 0: rate code at AVTP offset 18, `0x10` at 19 |
| `writeToAvbPacket()` | 0x67700 | mode != 0: payload length at AVTP 20-21, channel count (BE16) at 22-23 |

Wire bytes on all `T1-IV` `csm_rsi` frames (`04 00 05 10 02 00 00 04` at AVTP 16-23) match this layout.

| AVTP offset | Bytes | Draft 6 field | `csm_amp` (derived) | `csm_rsi` (`T1-IV`) |
|---:|---:|---|---|---|
| 16 | 1 | format | `04` (INT16) | `04` |
| 17 | 1 | zero | `00` | `00` |
| 18 | 1 | nominal sample rate code | `05` = 48 kHz | `05` |
| 19 | 1 | bit depth | `10` | `10` |
| 20 | 2 | stream data length | `03 00` | `02 00` |
| 22 | 2 | channel count | `00 06` | `00 04` |

For AVTP offsets, add 18 for a tagged frame and 14 for an `end0.2` frame. A 1722-2016 dissector reads offsets 17-18
(`00 05`) as `nsr | channels` and reports "user-specified rate, 5 channels" for every stream. The Wireshark/TShark
`ieee1722` AAF dissector reproduces this on `T1-IV`: `Nominal Sample Rate: User specified (0x0)`,
`Channels per Frame: 5`. The CSM TX table
`maxNumChannels` = 6 / 4 / 1 (`PLUGIN` 0x127a0 / 0x127c8 / 0x127f0); no field with value 5.

### 11.2 The subtype `0x05` stream is a Draft 6 clock reference, not TSCF

`IasAvbClockReferenceStream::prepareAllPackets()` (`ENGINE` 0x743f0), Draft 6 branch. Wire: identical header on
4,898,734 `T1-IV` CRF frames (subtype `0x05`, VLAN 2, stream-ID `91e0f000fe810000`, 60-byte frames; count over the 6 `T1-IV` pcaps). The paired `csm_rsi` AAF stream (subtype `0x02`, stream-ID `91e0f000fe810002`) carries 4,898,660 frames.

| AVTP offset | Bytes | Field | Wire (`T1-IV`) |
|---:|---:|---|---|
| 0 | 2 | subtype 5, stream-ID valid | `05 80` |
| 2 | 1 | sequence number | increments |
| 3 | 1 | constant 0 | `00` |
| 4 | 8 | stream ID | `91e0f000fe810000` |
| 12 | 8 | zeroed | `00 x 8` |
| 20 | 2 | `4 + 8 x timestampsPerPdu` | `00 0c` |
| 22 | 2 | clock reference type | `00 01` |
| 24 | 2 | constant word `0x0007` stored little-endian | `07 00` |
| 26 | 2 | timestamp interval | `00 40` (64) |
| 28 | 8 x n | 64-bit BE timestamps | one per PDU |

Frame: 60 bytes on wire, last 6 bytes zero padding (`T1-IV`). `IasAvbClockReferenceStream::decodeNominalFreq(unsigned char)`
at `ENGINE` 0x77ee0; table at 0x44590: codes 1-9 = 8000, 16000, 32000, 44100, 88200, 176400, 48000, 96000, 192000
(code 7 = 48000). IEEE 1722-2016 assigns subtype `0x05` to TSCF. A current dissector parses bytes 24-25 (`07 00`)
as ACF type 3, length 0x100 quadlets = 1024 bytes. CSM clock-reference TX entry (`PLUGIN` 0x12840) holds 64, 1 and
48000.

Timescale: `T1-IV` Follow_Up `preciseOriginTimestamp` 1.321009892e18-1.321011464e18 ns; CRF timestamp example
`0x12552b84e6c72f89` = 1.32100989e18 ns.

### 11.3 Stream inventory on the wire versus the firmware table (A512 identified; A128 not capture-verified)

`T1-IV` (VLAN 2, PCP 2, source MAC `02:04:00:00:01:00`):

| Stream ID | DMAC | Subtype | Payload | Frame | pps (files 2-4) | Nonzero payload frames |
|---|---|---:|---:|---:|---:|---|
| `91e0f000fe810000` | `91:e0:f0:00:fe:01` | 5 | 12 | 60 | 750.0 | n/a |
| `91e0f000fe810002` | `91:e0:f0:00:fe:03` | 2 | 512 | 554 | 750.0 | 0 of 4,898,660 |

Not present in `T1-IV`: `fe810001` (`csm_amp`), any 128-byte stream, any RX stream.

- `csm_amp`: `fe810001`, DMAC `fe:02`, 6 ch (`PLUGIN` 0x127a0-0x127c0).
- `csm_rsi`: `fe810002`, DMAC `fe:03`, 4 ch (`PLUGIN` 0x127c8-0x127e8); matches `T1-IV`.
- `csm_tcp`: `fe810003`, DMAC `fe:06`, the only 1-ch TX entry (`PLUGIN` 0x127f0-0x12810). Not in a retained capture.

### 11.4 CSM profile tables (`pluginias-media_transport-avb_configuration_reference.so`)

`.data` with relocations applied. Service runs `-t GM3 -p CSM` (`avb_streamhandler_app.rc:10`); target `GM3`
(0x11cd0) holds `0x0001157c` (low word `0x157c` is in the `igb_avb.ko` PCI alias list) and interface `eth0` (0x11ce0).

| Table (`.data`) | Class | Channels | Rate | Stream ID | DMAC | Local stream | Name |
|---|---|---:|---:|---|---|---:|---|
| TX 0x127a0 | `L` | 6 | 48000 | `91e0f000fe810001` | `91:e0:f0:00:fe:02` | 1 | `csm_amp` |
| TX 0x127c8 | `L` | 4 | 48000 | `91e0f000fe810002` | `91:e0:f0:00:fe:03` | 2 | `csm_rsi` |
| TX 0x127f0 | `L` | 1 | 48000 | `91e0f000fe810003` | `91:e0:f0:00:fe:06` | 3 | `csm_tcp` |
| RX 0x12700 | `L` | 2 | 48000 | `91e0f000fe820001` | `91:e0:f0:00:fe:04` | 4 | `rsi_csm` |
| RX 0x12728 | `L` | 4 | 48000 | `91e0f000fe850001` | `91:e0:f0:00:fe:07` | 5 | `amp_csm` (name pairing unverified) |
| RX 0x12750 | `L` | 2 | 48000 | `91e0f000fe840001` | `91:e0:f0:00:fe:05` | 6 | `tcp_csm` |
| Clock ref TX 0x12840 | `L` | n/a | 48000 | `91e0f000fe810000` | `91:e0:f0:00:fe:01` | n/a | entry also holds `1` and `64` |

TX names: `Y181B:vendor/etc/asound.conf:510-555` (`avb:csm_amp` 6 ch, `avb:csm_rsi` 4 ch, `avb:csm_tcp` 1 ch).
`avb:tcp_csm` and `avb:rsi_csm` (2 ch) are defined in `asound.conf`; `amp_csm` is not. All TX rows: `activate` = 1,
clock id `0x21` (`PLUGIN` 0x127a8/0x127d0/0x127f8, 0x127c0/0x127e8/0x12810).

CSM profile registry (`PLUGIN` 0x12210-0x12388) and `.rc` overrides (`avb_streamhandler_app.rc:16-19`):

| Key | Registry | `.rc` override |
|---|---|---|
| `tspec.interval.low` | 1333000 | - |
| `tspec.vlanid.low` | 2 | - |
| `tspec.vlanprio.low` | 3 | 2 (`tspec.vlanprio.high=2` also passed); wire PCP 2 |
| `tspec.presentation.time.offset.low` | 15000000 | - |
| `tx.maxbandwidth.low` | 50000 | - |
| `compatibility.audio` | `d6_1722a` | `d6_1722a` |
| `local.alsa.ringbuffer` | 9216 | 9216 |
| `local.alsa.baseperiod` | 192 | - |
| `transmit.window.width` | 6000000 | - |
| `transmit.window.pitch` | 4000000 | - |
| `receive.idlewait` | 50000000 | - |
| `clockdomain.raw.xtstamp` | 1 | 2 |

`AMP` profile (name pointer 0x11e18; registry pointer 0x11e60 -> 0x12210): RX 6 ch `91e0f000fe810001` / `fe:02`;
TX 4 ch `91e0f000fe850001` / `fe:07`; clock-reference RX `91e0f000fe810000` / `fe:01`, trailing field `0x80864711`
(0x128a0, 0x128f0, 0x12940-0x12960). Whether the Bose T3 runs this stack: unknown.

Stream roles from configuration text:

- `csm_tcp` (TX, 1 ch): `asound.conf:225-229` `pcm.pcmOnstar_ul_pro_p` ("Onstar uplink, mono"), `type pulse`,
  `device alsa_output.avb.csm_tcp`; fed by `audio_routing_configuration.xml:1261-1271`
  (`common_onstar_advisor_uplink_path_p`, `common_onstar_ecall_uplink_path_p`).
- `tcp_csm` (RX, 2 ch): `asound.conf:211-217` comment "Onstar downlink, 2 channels, slot 0: DOWN LINK, slot 1: PROMPT";
  `libhm_lproj_crossbar.so` string `source=alsa_input.avb.tcp_csm sink=combined ... media.name=pcmTcpPrompt_p`.
  Input buses `bus6_tcp_prompt_in`, `bus12_tcp_mixprompt_in`, `bus5_tcp_phone_dnlink_in`
  (`Y181B:vendor/etc/audioConfigurations.xml:131-143,464-468,750-754,787`).
- `rsi_csm` (RX, 2 ch): `libhm_lproj_crossbar.so` string `media.name=pcmRse_p`; `audioConfigurations.xml:480-485`
  source id 18 `SOURCE_RSI`, `bus14_rsi_in`, "This source is used for RSE in GM".
- `csm_rsi` (TX, 4 ch): `asound.conf` defines `avb_csm_rsi`; `module-alsa-sink ... device=avb_csm_rsi` is commented
  out (`Y181B:vendor/etc/pulse/default.pa:74`); `libhm_lproj_crossbar.so` contains `avb_csm_amp` and `avb_csm_tcp`
  (1 each), no `avb_csm_rsi`. `T1-IV`: 0 nonzero `csm_rsi` payloads.

### 11.5 Transmit chain: AAOS bus to wire

All components are native vendor executables or libraries started by `init`.

| Stage | Component | Evidence |
|---|---|---|
| 1. HAL | `vendor.audio-hal-2-0` = `/vendor/bin/hw/vendor.hardware.audio@5.0-harman-custom-service` (user `audioserver`) | HAL `.rc`; `NEEDED` chain `gm_audio_hidl.so` -> `libharmanaudiorouter.so` (imports `snd_pcm_open`, string `audio_routing_configuration.xml`) |
| 2. Bus to PCM name | `audio_routing_configuration.xml` | `:1100-1103` `[stream]:bus0_media_out` -> `[device]:pcmMedia_p` |
| 3. ALSA to PulseAudio | `asound.conf` + `libasound_module_pcm_pulse.so` | `asound.conf:11-14` `pcm.pcmMedia_p { type pulse; device combined }` |
| 4. Mixer / crossbar | `vendor.pulseaudio` = `/vendor/bin/pulseaudio` (user `audioserver`); `lib64/pulse/module-combine-sink.so` (strings `crossbar_config_parse`, `crossbar-inputs`, `crossbar_output_match`), `lib64/pulse/libharmancrossbar.so` | `pulse/crossbar.conf:4-16,120-131`: inputs `pcmMedia_p` offset 0 x2, `pcmCommNotify_p` 2, `pcmNavi_p` 3; outputs id 0 `alsa_output.TDM3TX` (offset 0, 8 ch), id 1 `alsa_output.avb.csm_amp` (offset 8, 6 ch) |
| 5. AVB sinks loaded at run time | `libhm_lproj_crossbar.so` `CrossbarPluginImp::loadingEAVBModules(bool)`; plugin `Crossbarplugin` in `ampcontrolplugin_config/ampcontrolplugin.json`, referenced by `lib64/routingPlugin/libhmampcontrol.so`; `routingPlugin` referenced by `libharmanaudiocontrol_gm.so` | strings: `vendor.harman.eavb.status`, `EAVB_INITIALIZED`, `module-alsa-sink device=avb_csm_amp sink_name=alsa_output.avb.csm_amp ... channels=6 ... format=s16le`, `device=avb_csm_tcp`, `module-alsa-source device=avb_tcp_csm`, `device=avb_rsi_csm`; same lines commented in `pulse/default.pa` |
| 6. PulseAudio to StreamHandler | `asound.conf:510-521` `pcm.avb_csm_amp` (`type syncdump`) -> `avb:csm_amp`; `usr/share/alsa/alsa.conf.d/50-smartx.conf` `pcm.avb = pcm.smartx`; `libasound_module_pcm_smartx.so` (`IasAlsaSmartXConnector`) | StreamHandler side `IasAlsaVirtualDeviceStream` / `IasAlsaEngine` (`shm_open`, `libshm_posix.so`); `-k alsa.groupname=audio` (`avb_streamhandler_app.rc:17`) |
| 7. AVTP packetizer | `vendor.avbstreamhandler` = `/vendor/bin/avb_streamhandler_app -s pluginias-media_transport-avb_configuration_reference.so -t GM3 -p CSM -n eth0 ...` (user `audioserver`, caps `NET_ADMIN NET_RAW SYS_NICE`); `ENGINE` | `avb_streamhandler_app.rc:8-23`; symbols `IasAvbAudioStream::writeToAvbPacket`, `IasAvbClockReferenceStream::writeToAvbPacket`, `IasAvbTransmitSequencer` |
| 8. NIC access | libigb in `ENGINE`; `Y181B:vendor/lib/modules/igb_avb.ko` | `ENGINE` exports `igb_attach`, `igb_attach_tx`, `igb_dma_malloc_page`, `igb_xmit`, `igb_set_class_bandwidth`, `igb_get_wallclock`; string `/dev/igb_avb`. Module `version=5.3.2_AVB`, `misc_register` / `igb_mmap`, alias `8086:157C`; `Y181B:vendor/bin/load_modules.sh:27-44` `insmod igb_avb.ko tx_size=2048`, then `vendor.modules.eth.ready` |
| gPTP | `vendor.gptp_a` (section 2) | StreamHandler time via `IasLibPtpDaemon` (`/ptp` shared memory, `/dev/ptp`) |
| Control | `eavbmgr` = `/vendor/bin/eavbmgr` (user `vendor_eavbmgr`) | vndbinder client of `media_transport.avb_streamhandler_app.IasAvbControlApp.IasAvbControl`; strings `vendor.harman.eavb.status = EAVB_INITIALIZED`, `Cal: Disabling CsmTcp Stream`, `Disabling CsmAmp Stream`, `Disabling CsmRsi Stream`, `cal: Going for default configuration(TCP/RSI/AMP streams are active)` |

Start order: `load_modules.sh` (igb_avb) -> gPTP (`vendor.gptpstate`) -> `vendor.avbstreamhandler`
(`avb_streamhandler_app.rc:32-34` `wait_for_prop vendor.gptpstate true`) -> `eavbmgr` (`eavbmgr.rc:7-9`
`wait_for_prop vendor.avb.streamhandler.ready true`) and `vendor.pulseaudio` (`init.audio.rc:40-45`) ->
`vendor.audio-hal-2-0` (`init.audio.rc:35-38`, restart when PulseAudio running and `vendor.pulseaudio.status=true`).

Evidence type for this table: init scripts, configuration text, ELF dependencies, exported symbols and strings. The analysis did not trace the call paths
inside the HAL and the crossbar. It did not decode the `eavbmgr` calibration identifiers.

Java/APK references: `grep -rl -a` for `IasAvbControl`, `avb_streamhandler`, `vendor.harman.eavb`, `eavbmgr`,
`EAVBBinderService` under `system/app`, `system/priv-app`, `system/framework`, `product/app`, `product/priv-app`,
`system_ext`: 0 files. Compressed dex inside APKs is not covered by this search.

### 11.6 Timestamp and gPTP behaviour (measured)

Configured presentation offset: `tspec.presentation.time.offset.low` = 15,000,000 ns (`PLUGIN` registry 0x12270).
`T1-IV` gPTP: section 2. Bench timestamp measurements: [Unverified](#unverified).

### 11.7 SRP / MSRP

- `Y181B:vendor/bin`: no `mrpd`, MSRP, MVRP or MAAP executable.
- `ENGINE`: one MRP-related symbol, `IasAvbStreamHandlerEnvironment::createMrpProxy()` (0xafbd0); no `msrp`, `srp`,
  `maap`, `mvrp` strings. None in `avb_streamhandler_app` or `eavbmgr`.
- Streams are created from the static profile table (`activate` = 1, fixed multicast DMACs; 11.4).
- `T1-IV` EtherTypes: `0x22f0`, `0x88f7`, `0x0800`, `0x86dd`, `0x0806`, `0x9101` (40 frames); no `0x22ea` (MSRP),
  `0x88f5` (MVRP), `0x88f6` (MMRP).
- The backbone switch has a static stream-reservation table (switch package `msrpCfg.streamCfg`, byte offset 180453).
  The table has nine entries. The entries set the VLAN, the multicast DMAC and the egress port mask of each stream.
  The configuration also gives the SR-class bandwidth for each interface (`bwA.rate`). The configuration makes the
  reservation. The radio sends no MSRP messages at runtime.

The bench Bus 6 tap showed the clock reference and `csm_amp`. The `T1-IV` tap showed the clock reference and
`csm_rsi`. The switch forwards each stream by its DMAC (section 2), and this causes the difference. A Bus 6
tap is on port bit 1 (`csm_amp`). The `T1-IV` tap is on port bit 0 (`csm_rsi`).

## Unverified

- Bench gPTP capture 2026-11-13, Bus 2: 146 frames from the radio MAC to `01:80:c2:00:00:0e` — needs: retained pcap; `T1-IV` gPTP source is `02:00:00:00:00:03`.
- VLAN 2 flood ~2,900 pps on Bus 2 — needs: retained Bus 2 pcap.
- Player recovery 2026-11-15: source `sample-55s.mp3` stereo 44.1 kHz, 54.949887 s; 70 s observation; A768 52,448 packets over 69.930 s, 51,745 nonzero; A512/A128 zero; 0 sequence discontinuities — needs: retained pcap and `Downloads/T1_audio` artifacts.
- A768 positions 1/2 carried player audio, 3-6 zero; waveform correlations 0.999960 / 0.999923 / 0.999959 at 0/10/30 s, 0.999939 at 60 s with 0.938104 s offset — needs: retained pcap/WAV.
- 44.1 kHz source reached T1 as 48 kHz (conversion inside the radio) — needs: retained pcap.
- A128 header bytes 34-41 = `04 00 05 10 00 80 00 01` — needs: capture containing a 128-byte stream.
- A768 tagged frame header values (flags `81`, length `03 00`, tail `00 06`) on wire — needs: capture containing `fe810001`.
- Usage-to-A768-position map (1-based): usages 0,1,2,3,6,11,14,16 -> positions 1,2; 12 -> 3; 4,5,7,8,9,10,13 -> 4; media left-only -> 1, right-only -> 2; positions 5/6 zero; A128/A512 zero — needs: retained AAOS Audio Probe logs + Bus 6 pcap.
- Probe: all 16 public usages received focus; requested/effective usage IDs equal — needs: retained probe logs.
- System usages 17, 1000-1003: `setSystemUsage` returned `focus_result=0`; dynamic-policy criteria list 1000-1003 on `bus0_media_out` — needs: retained probe log / `dumpsys car_service` capture.
- Call path changed amplitude relative to source — needs: retained capture.
- Tone-correlation captures (74,126 and 59,045 frames, zero drops) found all AAF payloads zero in LF/RF/RR/LR windows and in the 440 Hz positive-control windows; 35,176-frame capture after source/tuner activation had nonzero A768 — needs: retained pcaps.
- Tone frequency and channel-mute readbacks come from `Settings.Global`; setters forward to GMAudioService / IGMAudioControl — needs: decompiled class + method pointer.
- Occupant zones: `driver_only` — needs: `dumpsys car_service` line pointer.
- Audio blocks are Intel SST/SOF; display is i915 — needs: module/driver file pointers.
- Default `no-eavb` config is a base-trim fallback; TDF8532 local path is the no-Bose variant — needs: trim-specific firmware/calibration evidence.
- `getCompatibilityModeAudio()` returns 0 for no value, 1 for `"SAF"` — needs: disassembly of `ENGINE` 0x62b10 (no standalone `SAF` string found).
- Mode 0 writes IEEE 1722-2016 form (`(rate << 4) | channels[9:8]` at offset 17) — needs: disassembly of `ENGINE` 0x67700.
- Byte 24 of the CRF PDU is the nominal-frequency code; `readFromAvbPacket()` reads packet offset 0x18 — needs: disassembly pointer.
- CRF entry values 1 / 64 / 48000 = stamps per PDU / timestamp interval / base frequency — needs: field-layout disassembly.
- RX row names `amp_csm` and the RX name-to-row pairing — needs: re-derivation from the ALSA table initializer.
- `csm_amp` positions 4/5 (0-based) = crossbar EAVB sink 7, fed only by StreamType 33 (chime, `pcmChime_p`) via `libharmancrossbar.so` `zone0_InputChanAssignment` / `libhm_lproj_crossbar.so` `translateEAVBSinkIDforCrossBar` — needs: disassembly pointer.
- Bus 6 rewire 2026-12-03 (T1 converter moved from an unwired pair to Bus 6; `end0`, `end0.2`, `end0.4`, `end0.5` carrier up) — needs: bench log.
- Bus 6 30 s media capture: 22,494 A768 frames, 21,092 nonzero; positions 1/2 active, 3-6 zero — needs: retained pcap.
- Bus 6 notification probe: 11,246 frames, position 4 from t=7.5 s — needs: retained pcap.
- Bus 6 real phone call: 44,994 frames, positions 1/2 from t=18 s; position 3 t=18-24 s (19,432 nonzero bytes); position 4 t=36-48 s (4,406 nonzero bytes) — needs: retained pcap.
- Bus 6 navigation probe: 11,247 frames, position 3 from t=6 s — needs: retained pcap.
- Bus 6 CarPlay navigation prompt: 22,497 frames, position 3 only from t=21 s, peak 25,499 — needs: retained pcap.
- Bench captures `t1c11` (`end0.2`, 30 s, 44,989 frames), `t1c12` (`end0`, 12 s, 18,910 frames), `t1c1` (`end0`, 10 s, 2026-12-02T20:20Z), 0 dropped — needs: retained pcaps.
- `t1c11`: `fe810000` 22,494 frames; `fe810001` 22,495 frames, 12,285 nonzero; 750.00 pps; 0 gaps. `t1c1`: `fe810000` 7,497; `fe810002` 7,496, 0 nonzero — needs: retained pcaps.
- A768 nonzero-frame counts 21,092 (Bus 6 media capture) vs 12,285 (`t1c11`) for near-equal frame totals — needs: retained pcaps identifying whether these are distinct captures.
- CRF byte-identity across 22,494 + 8,996 + 7,497 bench frames — needs: retained pcaps.
- `t1c11` activity: positions 0/1 from t=6.30 s (peak 32,767); position 2 t=12.13-19.96 s (peak 10,285); 3-5 zero — needs: retained pcap.
- Bench Bus 6: radio Sync/Follow_Up 384 + 384 in 12 s, source MAC `02:04:00:00:01:01`, clockIdentity `02:04:00:ff:fe:00:01:01`, 0 Announce/Pdelay — needs: retained `t1c12`.
- AAF `avtp_timestamp` step min 1,329,261 / max 1,337,434 / mean 1,333,443.03 ns (+82.3 ppm vs 1,333,333.33); 7 wraps in 30 s; gPTP advances 1.0000806 s per host second — needs: retained `t1c11`/`t1c12`.
- Presentation lead min 14.589 / median 14.848 / max 14.979 ms (CRF median 14.902 ms) — needs: retained `t1c12`.
- Phase `csm_amp` minus preceding CRF timestamp 1,229,268 ns (min 1,225,637, max 1,232,587); `csm_rsi` 20,835 ns — needs: retained pcaps.
- `t1c12` contains only AVTP, gPTP, VLAN 4/5 ARP/IP and host IPv6/DHCP — needs: retained pcap.
- Emulator: `-no-audio` removed from `boot.sh`; PRIMARY mixer output reaches host CoreAudio (`AudioOut_D`); guest mic pipeline captures; host mic delivery blocked by macOS TCC over SSH — needs: emulator log pointers.
