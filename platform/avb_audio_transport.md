# AVB Audio Transport

Scope: the radio-to-amplifier audio path: gPTP, IEEE 1722 AVTP AAF streams and TSCF control on VLAN 2, the
AAOS usage-to-bus-to-wire-position mapping, the firmware audio stack (AVB StreamHandler, early AVB audio, local
TDF8532 I2S alternative), and what a replacement endpoint still lacks.
Not here: VLAN 4/5 tables, switch config, physical bus map ([ethernet_networking.md](ethernet_networking.md)); panel, touch, serdes
display chain ([hardware_specs.md](../hardware/specs.md), [pi_swap_feasibility.md](pi_swap_feasibility.md)).

Evidence tags: **[confirmed-fw]** seen in extracted Y181B firmware; **[confirmed-vehicle]** owner's real radio-removal
test; **[confirmed-service]** GM ALLDATA / prior repo docs; **[inferred]** / **[general]** platform knowledge, not
vehicle-specific. Measured wire results carry their capture date (2026-11-15 unless noted; section 9's bench rewire
and position-mapping reconfirmation is dated 2026-12-03); "configuration evidence" means policy/config text, not a
measured playback. Section 11 (2026-12-03) uses 0-based position numbers; sections 3-9 use 1-based.

Related: [ethernet_networking.md](ethernet_networking.md), [vehicle_network.md](vehicle_network.md),
[hardware_specs.md](../hardware/specs.md), [pi_swap_feasibility.md](pi_swap_feasibility.md),
[vehicle_config.md](vehicle_config.md), [emulator.md](emulator.md), [fsa_protocol.md](fsa_protocol.md),
[AAOS Audio Probe](../tools/bench/aaos_audio_probe/README.md),
[UDS live-control reference](../diagnostics/diagnosticsd_protocol.md#live-bench-controls-2026-11-15).

## 1. Summary and inventory

Audio recovery and usage-mapping measurements are dated 2026-11-15. Hardware/software inventory and earlier
captures retain their own dates; not every item below was freshly measured on that date.

- **NIC:** Intel I210, 1 Gbps (only `I210` appears in artifacts; `WGI210CL` marking is prose-only; "I211" was an unverified near-twin reading, see `hardware/teardown.md`).
- **gPTP role:** configured grandmaster; wire transmission observed, elected role not independently decoded (see 2).
- **AVB streamhandler:** v3.2.7.2 (GM3/CSM).
- **External audio endpoint:** Bose amplifier (`.103 = AMP_ETH`, owner-confirmed; vlan5 table in [ethernet_networking.md](ethernet_networking.md)). Physical speaker count and the correspondence between AVTP sample positions and speaker outputs are unverified; the earlier four-speaker claim was not supported by the capture.
- **Physical pair:** Ethernet bus **6** (circuits 7214/7215) = A11 to T3 Bose amp, "the AVB audio pair"
  [confirmed-service]; live-confirmed 2026-12-03 by recapturing A768 after moving the bench's T1 converter
  onto Bus 6 (section 9) [confirmed-vehicle]. Full bus map: [ethernet_networking.md](ethernet_networking.md) (Physical Automotive-Ethernet bus map).
- **Audio-output buses (live `media.audio_policy`, 2026-11-15):** 12 (numbers 0-8 and 11-13). `audio_zones` is unverified: logical buses do not establish zone count. Occupant zones: driver_only. (TS L266-294 `android_automotive` block.)

## 2. gPTP

Firmware configures the IHU as gPTP grandmaster for the AVB domain feeding the external Bose amplifier
(`igb_avb.ko`; `daemon_cl -GM`, `audio` group; TSN Tspec; see [vehicle_network.md](vehicle_network.md) Automotive Ethernet). Captured gPTP frames prove
transmission, but packet presence alone does not establish elected grandmaster status (corrected evidence scope, 2026-11-15).

**Live confirmation of transmission (2026-11-13).** The configured role was previously grounded in firmware structure,
not a direct capture. A live Bus 2 T1 tap capture saw **146 frames** from the radio's own MAC to the IEEE 802.1 PTP
multicast address `01:80:c2:00:00:0e`, confirming gPTP transmission. The same session decoded the VLAN 2 AVB flood
as **3 IEEE-1722 AAF audio streams + 1 TSCF/ACF control stream**, not a generic "4 audio channels." Source:
`source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` section 5 in the `Y175_2026-11-02` analysis tree.
Bus 2 (A11 to K56 gateway, circuits 4757/4758) tag-multiplexes VLAN 2 (PCP 2, AVB/TSN audio, ~2,900 pps flood, harmless
bench artifact) with VLAN 5 (PCP 1) and VLAN 4 (PCP 1) plus untagged native traffic ([vehicle_network.md](vehicle_network.md) open item 1).

gPTP frames are **untagged**, EtherType `0x88f7`, seen alongside tagged audio.

## 3. Live AVTP player audio recovery (2026-11-15)

**Audio payload recovered and matched to a known source.** While the owner looped `sample-55s.mp3` in the radio's Audio
Player, a 70-second live T1 observation decoded VLAN-2 IEEE-1722 AAF payloads in memory. Source MP3: stereo **44.1 kHz**,
duration **54.949887 s**. No raw packet file, Ethernet addresses or stream identifiers were saved with the audio artifacts.

Three AAF streams were present. The **768-byte-payload stream** had 52,448 packets over approximately 69.930 s;
51,745 packets contained nonzero data. The 512- and 128-byte-payload streams were entirely zero-filled during this
observation. All three streams had zero observed sequence discontinuities.

The active payload is **six interleaved signed 16-bit big-endian PCM positions at 48 kHz**, with **64 sample frames
per packet**, consistent with approximately 750 packets/s. Positions **1 and 2** carried the player audio; positions
3-6 were zero-filled. This describes payload positions, not a verified Bose speaker-position map. The generic
dissector's user-specified sample-rate / channel-count fields were insufficient: packing and rate were checked
against packet cadence and the decoded reference waveform.

**Sample-rate scope (2026-11-15).** The extracted audio policy configures the media output mix port and other named
output mix ports as 48 kHz PCM16; some device-port profiles also list lower rates. The 44.1 kHz source reaching T1 as
48 kHz confirms conversion somewhere inside the radio, but does not isolate the converting component. Higher-rate
media downsampling has not been tested. Neither the active transport rate nor the policy establishes the Bose
amplifier's maximum accepted rate or internal DSP/DAC rate. Source: extracted Y181 `pulled_files/audio_policy_configuration.xml`
in the existing `analysis/adb` enumeration tree.

**Waveform match.** The MP3 was decoded/resampled to 48 kHz for comparison. Aligned half-second windows at recovered
times **0, 10 and 30 s** had normalized waveform correlations **0.999960, 0.999923 and 0.999959**. This confirms the
player's audio reaches the external T1 stream; it is not merely an idle audio-format advertisement. It does not
establish which component originally brought up the transport or prove amplifier playback. A further half-second
comparison at recovered time **60 s**, after the player's loop transition, correlated **0.999939** after allowing an
additional **0.938104 s** timing offset, consistent with a short player loop delay; the AVTP sequence remained
continuous, so no transport packet loss was observed at that transition.

**Artifacts.** Audio-only outputs were created in the owner's `Downloads/T1_audio` directory: a 12-second stereo WAV
preview, a 69.930667-second stereo WAV, the full six-position WAV, individual active-position mono WAVs and the
unwrapped six-position `.s16be.pcm` payload. WAVs use 48 kHz signed 16-bit little-endian PCM for macOS playback;
amplitude was not normalized. macOS `afinfo` recognized the preview as a valid stereo Int16 WAVE file. The raw PCM file
contains sample payloads only, not Ethernet/AVTP headers or a directly replayable Bose wire stream. No exact physical
speaker-channel assignment or amplifier control/SRP procedure was recovered in this step.

## 4. VLAN, stream inventory and packet layout

| Captured traffic | Encapsulation | Measured content / limitation |
|---|---|---|
| AAF audio, subtype `0x02` | 802.1Q **VID 2, PCP 2**, EtherType `0x22f0` | Three distinct stream IDs; continuous PCM, including silence |
| TSCF, subtype `0x05` | 802.1Q **VID 2**, EtherType `0x22f0` | Small control frames; payload semantics unresolved |
| gPTP | **Untagged**, EtherType `0x88f7` | Clock traffic observed alongside tagged audio |

VLAN 2 audio is raw Ethernet AVTP, **not IP/UDP/RTP**. A UDP listener on the service VLAN cannot receive/decode it.
Stream IDs and destination MACs must be learned from the actual link; the size labels below are local aliases, not
fixed protocol-assigned stream numbers. Classification must include subtype, stream ID and declared payload length.

| Local stream alias | AAF payload bytes | Cadence | Packing evidence |
|---|---:|---|---|
| A768 | 768 | Approximately 750 packets/s | Validated 64 frames x 6 positions x 2 bytes, 48 kHz PCM16 BE |
| A512 | 512 | Approximately 750 packets/s | Silent; 64 x 4 x 2 is an **inference**, not validated channel packing |
| A128 | 128 | Approximately 750 packets/s | Silent; 64 x 1 x 2 is an **inference**, not validated channel packing |

Tagged A768 frame (offsets exclude preamble, start at destination MAC):

| Byte offset | Bytes | Field / observed value |
|---:|---:|---|
| 0 | 6 | `<AUDIO_DESTINATION_MAC>` |
| 6 | 6 | `<RADIO_SOURCE_MAC>` |
| 12 | 2 | TPID `81 00` |
| 14 | 2 | TCI `40 02`: PCP 2, DEI 0, VID 2 |
| 16 | 2 | EtherType `22 f0` |
| 18 | 1 | AAF subtype `02` |
| 19 | 1 | Observed flags `81`: stream-ID valid, timestamp valid |
| 20 | 1 | Sequence number, modulo 256 |
| 21 | 1 | Timestamp-uncertain/reserved byte; observed `00` |
| 22 | 8 | `<STREAM_ID>` |
| 30 | 4 | AVTP timestamp; wrap and validity must be handled |
| 34 | 1 | Format `04` (PCM16) |
| 35 | 2 | Raw rate/channel word `00 05` |
| 37 | 1 | Bit depth `10` (16 decimal) |
| 38 | 2 | Stream data length `03 00` (768) |
| 40 | 2 | Observed tail `00 06` |
| 42 | 768 | Interleaved PCM sample bytes |

The corresponding format/length/tail bytes (offsets 34-41) were `04 00 05 10 02 00 00 04` for A512 and
`04 00 05 10 00 80 00 01` for A128. A generic AAF dissector reports user-specified sample rate and five channels from
`00 05` **for all three**. That header interpretation conflicts with empirically validated A768 packing. Do not silently
rewrite the header as six channels or assume the final byte is a standardized channel count merely because its value
matches the observed packing. Preserve the raw bytes when implementing compatibility and resolve this vendor convention
before transmitting to an amplifier.

A768 payload addressing is `payload[2 * (6 * frame + position)]`, zero-based `frame=0..63`, `position=0..5`. Each signed
sample is big-endian. Illustrative **synthetic** sample frame:

```text
03 e8  fc 18  00 00  00 00  00 00  00 00
 +1000  -1000      0      0      0      0
   P1     P2     P3     P4     P5     P6
```

After removing Ethernet/VLAN/AVTP headers, concatenate complete payloads by stream ID and decode with this
interleaving. Do not include padding/FCS as PCM. A768's tagged frame is 810 captured bytes without FCS (18 + 24 + 768).
Sequence gaps require explicit handling; concatenation without gap handling shortens audio and corrupts timing. The
example is a payload decoding recipe, not sufficient instructions for a synchronized AVTP talker.

The TSCF dissector's suggested LIN/ACF interpretation previously reported a length mismatch (`expected: 1024 bytes,
available: 12 bytes`). **Resolved 2026-12-03 (section 11.2):** the subtype `0x05` stream is an IEEE 1722a Draft 6
clock-reference stream, not TSCF; the 12 bytes are a type/frequency/interval word and one 64-bit gPTP timestamp.
The `00 05` word and the header tail above are resolved in section 11.1 (rate code 5 = 48 kHz; tail = channel
count), and the A512 stream is identified in section 11.3.

## 5. Public AAOS usage to AVTP mapping (2026-11-15)

The lightweight [AAOS Audio Probe](../tools/bench/aaos_audio_probe/README.md) exercised **all 16 public Android 12
usage IDs**, including UNKNOWN and the four deprecated notification variants. Each two-second probe received focus;
requested/effective usage IDs remained equal in the retained log observations. Live decoding inspected all three AAF
streams. Positions below are one-based within the **768-byte stream**, not physical speaker labels.

| Usage ID | AudioAttributes usage | Actual AudioTrack bus | Nonzero PCM positions |
|---:|---|---|---|
| 0 | UNKNOWN | `bus0_media_out` | 1, 2 |
| 1 | MEDIA | `bus0_media_out` | 1, 2 |
| 2 | VOICE_COMMUNICATION | `bus4_call_out` | 1, 2 |
| 3 | VOICE_COMMUNICATION_SIGNALLING | `bus4_call_out` | 1, 2 |
| 4 | ALARM | `bus5_alarm_out` | 4 |
| 5 | NOTIFICATION | `bus6_notification_out` | 4 |
| 6 | NOTIFICATION_RINGTONE | `bus3_call_ring_out` | 1, 2 |
| 7 | NOTIFICATION_COMMUNICATION_REQUEST (deprecated) | `bus6_notification_out` | 4 |
| 8 | NOTIFICATION_COMMUNICATION_INSTANT (deprecated) | `bus6_notification_out` | 4 |
| 9 | NOTIFICATION_COMMUNICATION_DELAYED (deprecated) | `bus6_notification_out` | 4 |
| 10 | NOTIFICATION_EVENT (deprecated) | `bus6_notification_out` | 4 |
| 11 | ASSISTANCE_ACCESSIBILITY | `bus2_voice_command_out` | 1, 2 |
| 12 | ASSISTANCE_NAVIGATION_GUIDANCE | `bus1_navigation_out` | 3 |
| 13 | ASSISTANCE_SONIFICATION | `bus7_system_sound_out` | 4 |
| 14 | GAME | `bus0_media_out` | 1, 2 |
| 16 | ASSISTANT | `bus2_voice_command_out` | 1, 2 |

Media **left-only** isolated position 1; **right-only** isolated position 2. The 128- and 512-byte AAF streams remained
zero-filled throughout these tests; positions 5/6 in the 768-byte stream remained zero. Alarm/notification/system
results establish another logical mix position, not a center/rear/chime speaker. Earlier four-second tests independently
confirmed media/navigation/assistant/call. The call path changed amplitude relative to the source, so source amplitude
is not a direct predictor of amplifier gain. Real call state, simultaneous mixing, volume groups, balance/fade and
proprietary tags remain separate experiments.

The live policy exposes **12 output buses**, numbered 0-8 and 11-13: `media`, `navigation`, `voice_command`, `call_ring`,
`call`, `alarm`, `notification`, `system_sound`, `ecall_ring`, `mix_unduck`, `audio_cue`, `high_priority_mutex` (each
named `busN_<name>_out`). The final four have not been driven by a verified application-to-wire test. Bus count is not
zone count.

The device also reports five supported **system** usages: CALL_ASSISTANT (17), EMERGENCY (1000), SAFETY (1001),
VEHICLE_STATUS (1002), ANNOUNCEMENT (1003). The live dynamic-policy criteria list 1000-1003 on `bus0_media_out`, but
this is **configuration evidence only**, not a measured privileged playback result. Android 12 defines these using
`setSystemUsage`; public `setUsage` is not an interchangeable way to test them. The probe attempted all five via
`setSystemUsage`: each returned `focus_result=0` (not granted), so no tone or wire route was produced. These are
attempted but **unmapped** system paths. The normal probe does not grant itself privileged routing permission or change
hidden-API policy. Usage 15 is not a public playback usage in this SDK; no route is asserted for it. See the
[Android 12 AudioAttributes source](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/android12-release/media/java/android/media/AudioAttributes.java)
and [AAOS audio configuration](https://source.android.com/docs/automotive/audio/audio-policy-configuration).

## 6. Diagnostic tone correlation follow-up (2026-11-15)

The [UDS live-control reference](../diagnostics/diagnosticsd_protocol.md#live-bench-controls-2026-11-15) records four
speaker selectors requesting 475 Hz. Two memory-only T1 correlation captures (74,126 and 59,045 captured frames, zero
kernel drops) found all three AAF payloads zero in their selected LF/RF/RR/LR windows. However, their same-run 440 Hz
AAOS media-probe windows were also zero. These experiments therefore do not establish missing tone transport or a
speaker map: the required known-signal positive control was not observed. Probe logs separately showed focus granted
and `bus0_media_out`, which is Android-side admission, not proof of the downstream wire route.

A separate 35,176-frame/zero-drop capture after source/tuner activation found nonzero A768 bytes, with A128/A512 still
zero; it did not independently identify 440 Hz. Changing source/backend state and restarting the probe were not isolated
variables, so no single cause for the differing result is established. No raw packets or new audio files were saved.
Earlier known-source/usage mappings above retain their original measurement scope.

Current Java tracing shows tone frequency and channel-mute readbacks come from `Settings.Global` even though setters also
forward toward GMAudioService and vendor IGMAudioControl. This reinforces why a positive UDS response plus readback
cannot establish acoustic output. A later three-second capture again showed three AAF sizes plus 60-byte subtype 5 TSCF
frames; the generic ACF decoder reported type 3 with an invalid 1024-byte length. This remains an unresolved
vendor-control format, not a demonstrated LIN/CAN record.

## 7. Firmware audio stack (Y181B, kernel 4.19.305, Intel Apollo Lake "broxton", Android 12 under GHS)

Evidence base: `Y181B_cleanroom.img` (ext4, read via `7z`; not mountable on macOS, no `debugfs`). Audio and display
blocks are Intel-SoC peripherals (Intel SST/SOF DSP, i915 display), not ARM/Qualcomm. (Added 2026-09-27.)

**Two amp paths exist in firmware; this vehicle uses the Ethernet-AVB one.**

- **Local path [confirmed-fw]:** Intel SST DSP to I2S/TDM to **NXP TDF8532** 4-ch class-D amplifier-codec. Driver `snd-soc-tdf8532.ko` (`sound/soc/codecs/tdf8532.c`, `alias=i2c:tdf8532`) + Intel machine driver `snd-soc-sst_bxt_tdf8532.ko`. Amp control is I2C: `init.audio.rc` chowns `/dev/i2c-3` to `audioserver` (matches [hardware_specs.md](../hardware/specs.md): "i2c-3 = TDF8532 codec control").
- **AVB path [confirmed-fw]:** a full automotive Ethernet AVB audio stack is present and gates audio bring-up:
  - `vendor/lib/modules/igb_avb.ko`: Intel I210 GbE driver with AVB/TSN extensions (mainline `igb` is disabled per [hardware_specs.md](../hardware/specs.md)).
  - **AVB StreamHandler** service (COVESA/GENIVI-style, IEEE 1722/AVTP). `init.audio.rc` blocks on `init.svc.vendor.avbstreamhandler=running` and `vendor.avb.streamhandler.ready=true` before starting PulseAudio and the audio HAL.
  - `service vendor.earlyavbaudio /vendor/bin/early_audio_alsa_avb.sh`: **early-boot AVB audio**, i.e. audio over AVB before Android is fully up; likely carrier for safety-relevant early chimes [inferred].
  - Route/param configs select transport: default `persist.vendor.audio.audioConf = AudioParameterFramework-tdf8532-no-eavb.xml` (local I2S to TDF8532), with alternates `...-eavb-master-raw.xml`, `...-eavb-master.xml`, `...-eavb-slave.xml`, keyed on `persist.vendor.eavb.mode` and AVB profile names `MRB_Master_Audio` / `MRB_Slave_Audio` (IEEE 1722a compatibility flag `d6_1722a`). Same SST DSP, switchable output route.
- **Active path for this vehicle [confirmed-service]:** Ethernet AVB to an **external Bose T3 amplifier**. GM ALLDATA *Data Link Communications*: physical Ethernet **bus 6 (ports 7214/7215) = A11 to T3 Bose amp, "the AVB audio pair."** The A11's Intel I210 is configured as gPTP grandmaster for that AVB domain (see 2 and Open conflicts). The default `no-eavb` config in the generic image is therefore a base-trim/build fallback; the LTZ-with-Bose truck streams IEEE-1722 audio over Ethernet to T3. The local TDF8532 I2S path is almost certainly the base-audio, no-Bose variant [inferred].
- **Radio is the whole-vehicle audio hub [confirmed-vehicle]:** with the A11 radio physically removed the owner had no audio at all: no media, no turn-signal ticks, no door chimes. Chimes/turn-signal audio are generated by a body/chime module elsewhere but are rendered to the speakers through the radio. Consistent with both firmware facts: the radio is either the mixer/source of that audio **or** the AVB gPTP grandmaster (remove it and the AVB clock domain collapses and T3 goes silent regardless of who sourced the stream); not distinguished. Removal-risk behaviour and chime-callback firmware evidence (`vehicleaudiocontrol` "chime-playback-status", `libgmaudiopowermode.so`): [vehicle_config.md](vehicle_config.md) (VN L464-507 content).

## 8. What a replacement endpoint still needs

A replacement amplifier can already extract the verified audio payloads. A replacement radio must additionally produce
the expected wire headers, stream identity, sequence and presentation timing, and compatible control. Neither direction
is a verified drop-in replacement yet. Missing evidence:

- Bose output-speaker routing, EQ/crossover, gain/limiter and balance/fade behavior.
- A128 stream id on the wire (A512 = `csm_rsi`, A128 = `csm_tcp` by channel count: section 11.3), a runtime
  trigger for A768 positions 5/6, and proprietary audio buses/tags.
- Clock recovery on the listener side. Header layout, presentation offset (15 ms configured, 14.85 ms
  measured) and the clock-reference stream format are in sections 11.1, 11.2 and 11.6.
- Whether the actual amplifier needs anything beyond gPTP and the static streams. The radio itself runs no
  SRP/MSRP (section 11.7).
- Amplifier wake/power/mute and vehicle/CAN sideband dependencies.

The measured flow is AAOS usage, logical bus, shared transport positions, external amplifier. Final physical speaker
processing is expected downstream, but the captured traffic alone does not establish how much processing Bose performs
or exclude additional speaker-specific streams in other vehicle modes.

Pi-based replacement feasibility (TSN NIC, `linuxptp`, COVESA StreamHandler, TDF8532 not a Pi target, chime relay,
analog fallback) and the panel/touch/serdes chain: [pi_swap_feasibility.md](pi_swap_feasibility.md); serdes/touch
hardware: [hardware_specs.md](../hardware/specs.md).

## 9. Bus 6 rewire and live position-mapping confirmation (2026-12-03)

**Physical correction.** The T1 converter had been on a pair never wired in the vehicle (Bus 2/4/6 were not
connected to it), so the earlier AVB captures (sections 2-6) were all taken on **Bus 2** (A11 to K56 gateway),
not the amp pair. The owner moved the converter onto **Bus 6** (A11 X11 pins 8/9 to T3 Bose amp X3 pins 1/2,
circuits 7214/7215, per [ethernet_networking.md](ethernet_networking.md)). Post-move, `end0`/`end0.2`/`end0.4`/`end0.5`
all showed carrier up. **This resolves Open conflict #2 below**: the Bus 2 VLAN 2 flood was gateway-forwarded
traffic, a separate copy of the domain, not the amp-pair capture itself; Bus 6 is the live amp pair.

**Live reconfirmation of A768 on Bus 6.** A 30-second Bus 6 capture during media playback captured **22,494**
A768 frames; **21,092 (93.8%)** had nonzero payload. Positions 1 and 2 (left/right media) were continuously
active across the full capture; positions 3-6 stayed zero. This is the first A768 observation taken on the
correct physical pair, superseding the Bus 2 (gateway-forwarded) observations in section 3.

**Capture-method note.** `t1.vlan.up id=2` creates a Linux VLAN subinterface (`end0.2`); the kernel strips the
802.1Q tag before it reaches the capture, so AVTP frames captured on `end0.2` are untagged (EtherType `22 f0`
at byte offset 12, AVTP header starting at offset 14) rather than the tagged layout in section 4 (TPID/TCI at
offset 12-15, EtherType at 16-17, AVTP header starting at offset 18). Capturing on the bare parent `end0`
retains the tag. Any parsing script must branch on which interface was captured.

**Usage-to-position tests repeated on Bus 6 (synthetic probe and real apps):**

- **Notification (synthetic probe, `bus6_notification_out`).** 15 s capture, 11,246 A768 frames. Position 4
  activated at approximately **t=7.5 s** and held through the end of the capture. Matches the section 5 table
  (NOTIFICATION to position 4), now confirmed on the correct physical pair.
- **Real phone call (VOICE_COMMUNICATION, not the synthetic probe).** 60 s capture, 44,994 A768 frames.
  Positions 1 and 2 (the media bus) activated at approximately **t=18 s** and remained active through the end
  of the call, confirming the section 5 table's prediction that VOICE_COMMUNICATION "may fall back to the
  media bus" — it does, on real hardware. Two anomalies, neither explained by this test: a brief position-3
  (navigation bus) activation coincident with call connect (**t=18-24 s**, 19,432 nonzero sample bytes), and a
  brief position-4 (notification bus) activation mid-call (**t=36-48 s**, 4,406 nonzero sample bytes). Possible
  causes (connect tone routed via another bus, an unrelated system notification) were not isolated.
- **Navigation (synthetic probe, reconfirmation).** 15 s capture, 11,247 A768 frames. Position 3 activated at
  approximately **t=6 s** and held through the end of the capture, reconfirming the section 5 table entry on
  Bus 6.
- **Real CarPlay navigation prompt (not the synthetic probe).** 30 s capture, 22,497 A768 frames. Position 3
  was the only position to activate, starting at approximately **t=21 s** (silent for the first ~70% of the
  capture) and holding to the end, peak sample magnitude 25,499. Confirms that a real third-party navigation
  app, not just the AAOS Audio Probe synthetic test, routes guidance audio to position 3.

These four tests used the per-position parser in [aaos_audio_probe](../tools/bench/aaos_audio_probe/README.md)'s
test methodology: decode the 768-byte AAF payload as 64 frames x 6 interleaved signed 16-bit BE PCM positions
(section 4), then bucket nonzero-sample counts over the capture to find when each position activated.

## 10. Emulator audio

The emulator treats this transport as a physical-network dependency with no libipc fix (EM L356-365; build-level
status lives in [emulator.md](emulator.md)).

- Real audio HAL = `vendor.hardware.audio@5.0-harman-custom-service` on a real **AVB (802.1BA)** network (`daemon_cl` / `avb_streamhandler` / `eavbmgr`). It stays stubbed permanently; the emulator substitutes stock Google `audio@6.0`.
- **Update (2026-09-26):** `-no-audio` removed from `boot.sh`; live PRIMARY mixer output now reaches host CoreAudio (confirmed via `dumpsys media.audio_flinger` `AudioOut_D`).
- Guest **mic** pipeline PASSES (`AudioRecord` captures at correct real-time pacing, not muted; consumers include `carassistant`, `com.gm.car.input`, `gmaudio.tuner`, BT-HFP).
- Host delivery is still **blocked** over headless SSH: the Mac Pro has no hardware audio input (a BlackHole 2ch virtual loopback was installed to give it one), and macOS mic-privacy (TCC) denies mic to SSH-launched processes and cannot be granted over SSH. Closing it needs a GUI/Screen-Sharing console session on the Mac Pro to grant the emulator mic permission (as was done for CT5's mic). Not an emulator defect.

## 11. Wire format, stream identity and transmit chain from firmware (2026-12-03)

Sources: radare2 disassembly / `.data` reads of the Y181B cleanroom image (`/vendor` paths below), and three
bench pcaps taken with `t1.capture.start` (receive-only): `t1c11` (`end0.2`, 30 s, 44,989 frames, 0 dropped),
`t1c12` (`end0` parent, 12 s, 18,910 frames, 0 dropped), both 2026-12-03 on Bus 6, and `t1c1` (`end0` parent,
10 s, 2026-12-02T20:20Z, before the section 9 rewire). **Positions in this section are 0-based** (section 5's
position N is position N-1 here). The decoder used is `pibench/core/coordinators/avb.py` (`avb.analyze`).

### 11.1 AAF header is IEEE 1722a Draft 6, not IEEE 1722-2016 (resolves the `00 05` question)

`avb_streamhandler_app.rc` passes `-k compatibility.audio=d6_1722a`; the CSM profile registry sets the same key
(11.4) [confirmed-fw]. In `libias-media_transport-avb_streamhandler.so`:

- `IasAvbAudioStream::getCompatibilityModeAudio()` (0x62b10) returns 0 for no value, 1 for `"SAF"`, 2 for
  `"d6_1722a"` [confirmed-fw].
- `IasAvbAudioStream::getSampleFrequencyCode(rate)` (0x61750) returns 5 for 48000 in `d6_1722a` mode;
  `sampleRateTable` (0x1681d0) is `0, 8000, 16000, 32000, 44100, 48000, 88200, 96000, 176400, 192000, 24000`
  [confirmed-fw].
- `prepareAllPackets()` (0x64bd0) writes, when the mode is nonzero, the rate code to AVTP offset 18 and the
  constant `0x10` to offset 19; `writeToAvbPacket()` (0x67700) writes, when the mode is nonzero, the channel
  count as a big-endian 16-bit word at AVTP offsets 22-23 and the payload length at 20-21. Only in mode 0 does it
  write the IEEE 1722-2016 form (`(rate code << 4) | channels[9:8]` at offset 17, `channels[7:0]` at offset 18)
  [confirmed-fw].

So the format words decode as below (AVTP offsets; add 18 for a tagged frame, 14 for an `end0.2` frame):

| AVTP offset | Bytes | Draft 6 field | csm_amp | csm_rsi | A128 (section 4 bytes) |
|---:|---:|---|---|---|---|
| 16 | 1 | format | `04` (INT16) | `04` | `04` |
| 17 | 1 | zero | `00` | `00` | `00` |
| 18 | 1 | nominal sample rate code | `05` = 48 kHz | `05` | `05` |
| 19 | 1 | bit depth | `10` | `10` | `10` |
| 20 | 2 | stream data length | `03 00` | `02 00` | `00 80` |
| 22 | 2 | channel count | `00 06` | `00 04` | `00 01` |

The section 4 "raw rate/channel word `00 05`" is therefore `zero, rate code 5`, and its "observed tail `00 06`"
is the channel count. A 1722-2016 dissector reading offset 17-18 as `nsr | channels` reports "user-specified
rate, 5 channels" for every stream regardless of its real channel count. **This corrects section 4's caution**
that the final byte must not be assumed to be a channel count: firmware writes the channel count there. The
CSM TX table (11.4) carries `maxNumChannels` 6 / 4 / 1 and no field with value 5 [confirmed-fw].

### 11.2 The subtype `0x05` stream is a Draft 6 clock reference, not TSCF (resolves the TSCF payload question)

`IasAvbClockReferenceStream::prepareAllPackets()` (0x743f0), Draft 6 branch (`getCompatibilityMode() == 2`),
builds this PDU [confirmed-fw]; every one of the 22,494 + 8,996 + 7,497 captured frames matches it byte for
byte outside the sequence number and timestamp (measured 2026-12-03):

| AVTP offset | Bytes | Firmware source | Wire |
|---:|---:|---|---|
| 0 | 2 | constant `05 80` (subtype 5, stream-ID valid) | `05 80` |
| 2 | 1 | sequence number | increments, 0 gaps |
| 3 | 1 | constant 0 | `00` |
| 4 | 8 | stream id | `91e0f000fe810000` |
| 12 | 8 | zeroed | `00 x 8` |
| 20 | 2 | `4 + 8 x timestampsPerPdu` | `00 0c` |
| 22 | 2 | clock reference type | `00 01` |
| 24 | 2 | constant word `0x0007` stored little-endian | `07 00` |
| 26 | 2 | timestamp interval (media-clock events per timestamp) | `00 40` (64) |
| 28 | 8 x n | 64-bit big-endian timestamps | one per PDU |

Tagged frame length is 54 bytes, padded to the 60-byte Ethernet minimum (56 on `end0.2`); the 6 trailing
bytes are padding. `decodeNominalFreq()` (0x76ee0, table at 0x44590: codes 1-9 = 8000, 16000, 32000, 44100,
88200, 176400, 48000, 96000, 192000) maps code 7 to 48000, and `readFromAvbPacket()` reads the byte at
packet offset 0x18 [confirmed-fw]; that byte 24 is the nominal-frequency code is [inferred] from those two
facts. IEEE 1722-2016 reassigned subtype `0x05` to TSCF, so a current dissector parses bytes 24-25 (`07 00`) as an
ACF header: 7-bit type 3, 9-bit length 0x100 quadlets = 1024 bytes. That is the "type 3, invalid 1024-byte
length" of section 6; no ACF, LIN or CAN payload is present. The CSM clock-reference TX entry (11.4) holds
the values 1, 64 and 48000 [confirmed-fw]; reading them as stamps per PDU, timestamp interval and base
frequency is [inferred] from the wire (one timestamp per PDU, interval field 64, 750 PDU/s).

The timestamps are gPTP time in nanoseconds: `t1c12` contains the radio's untagged Sync/Follow_Up pairs,
and the Follow_Up `preciseOriginTimestamp` values (1.3210117e18 ns) are in the same range and advance at
the same rate as the clock-reference timestamps (measured 2026-12-03).

### 11.3 Stream inventory on the wire versus the firmware table (A512 identified; A128 not capture-verified)

| Capture | Stream id | DMAC | Subtype | Payload | Frames | pps | Seq gaps | Nonzero frames |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `t1c11` Bus 6, `end0.2` | `91e0f000fe810000` | `91:e0:f0:00:fe:01` | 5 | 12 | 22,494 | 750.00 | 0 | n/a |
| `t1c11` Bus 6, `end0.2` | `91e0f000fe810001` | `91:e0:f0:00:fe:02` | 2 | 768 | 22,495 | 750.00 | 0 | 12,285 |
| `t1c1` 2026-12-02, `end0` | `91e0f000fe810000` | `91:e0:f0:00:fe:01` | 5 | 12 | 7,497 | 750.00 | 0 | n/a |
| `t1c1` 2026-12-02, `end0` | `91e0f000fe810002` | `91:e0:f0:00:fe:03` | 2 | 512 | 7,496 | 750.00 | 0 | 0 |

All are VLAN 2, PCP 2, source MAC `02:04:00:00:01:00`. No other AVTP stream id, subtype or payload length
was present in any of the three captures (measured).

- **A768 = `csm_amp`**: id `...fe810001`, DMAC `...fe:02`, 6 channels: matches the CSM TX table entry
  exactly [confirmed-fw] + measured.
- **A512 = `csm_rsi`**: id `...fe810002`, DMAC `...fe:03`, channel word `00 04`: matches the CSM TX table
  entry exactly [confirmed-fw] + measured on `t1c1`. The physical pair `t1c1` was taken on is not
  recorded in the pcap; it predates the section 9 rewire.
- **A128 = `csm_tcp`**: [inferred]. The only 1-channel TX entry in the table is `csm_tcp` (id
  `...fe810003`, DMAC `...fe:06`), and section 4's recorded A128 header bytes carry channel word `00 01`,
  but no retained capture contains a 128-byte stream, so its stream id / DMAC are not capture-verified.
- **Bus 6 carries only the clock reference and `csm_amp`** (measured, all Bus 6 captures of 2026-12-03).
  `csm_rsi` and `csm_tcp` are absent there. Whether that is switch forwarding by DMAC or streams disabled by
  calibration (`eavbmgr`, 11.5) is not resolved.
- `t1c11` activity: positions 0 and 1 active from t=6.30 s (peak 32,767), position 2 active t=12.13-19.96 s
  (peak 10,285), positions 3, 4, 5 zero throughout (measured; no playback source was controlled for this
  capture).

### 11.4 CSM profile tables (`pluginias-media_transport-avb_configuration_reference.so`)

Read from `.data` with relocations applied [confirmed-fw]. The service runs `-t GM3 -p CSM`; target `GM3`
(0x11cd0) holds the value `0x0001157c` (low word `0x157c` is one of the PCI device ids in the `igb_avb.ko`
alias list) and interface name `eth0`.

| Table (`.data`) | Class | Channels | Rate | Stream id | DMAC | Local stream | Name |
|---|---|---:|---:|---|---|---:|---|
| TX 0x127a0 | `L` | 6 | 48000 | `91e0f000fe810001` | `91:e0:f0:00:fe:02` | 1 | `csm_amp` |
| TX 0x127c8 | `L` | 4 | 48000 | `91e0f000fe810002` | `91:e0:f0:00:fe:03` | 2 | `csm_rsi` |
| TX 0x127f0 | `L` | 1 | 48000 | `91e0f000fe810003` | `91:e0:f0:00:fe:06` | 3 | `csm_tcp` |
| RX 0x12700 | `L` | 2 | 48000 | `91e0f000fe820001` | `91:e0:f0:00:fe:04` | 4 | `rsi_csm` |
| RX 0x12728 | `L` | 4 | 48000 | `91e0f000fe850001` | `91:e0:f0:00:fe:07` | 5 | `amp_csm` |
| RX 0x12750 | `L` | 2 | 48000 | `91e0f000fe840001` | `91:e0:f0:00:fe:05` | 6 | `tcp_csm` |
| Clock ref TX 0x12840 | `L` | n/a | 48000 | `91e0f000fe810000` | `91:e0:f0:00:fe:01` | n/a | entry also holds `1` and `64` |

Stream names for the RX rows and the name-to-row pairing come from the ALSA table the static initializer
builds (earlier 2026-12-03 firmware read, not re-derived here); the TX names are corroborated by
`asound.conf` (`avb:csm_amp` 6 ch, `avb:csm_rsi` 4 ch, `avb:csm_tcp` 1 ch). All TX rows have `activate` = 1 and
clock id `0x21`.

CSM profile registry (0x12210) [confirmed-fw]: `tspec.interval.low` 1333000, `tspec.vlanid.low` 2,
`tspec.vlanprio.low` 3 (overridden to 2 by the `.rc` command line; wire PCP is 2),
`tspec.presentation.time.offset.low` 15000000, `tx.maxbandwidth.low` 50000, `compatibility.audio`
`d6_1722a`, `local.alsa.ringbuffer` 9216, `local.alsa.baseperiod` 192, `transmit.window.width` 6000000,
`transmit.window.pitch` 4000000, `receive.idlewait` 50000000, `clockdomain.raw.xtstamp` 1.

The same plugin ships an `AMP` profile (name pointer at 0x11e18), the listener-side counterpart
[confirmed-fw]: RX 6 ch `91e0f000fe810001` / `...fe:02`; TX 4 ch `91e0f000fe850001` / `...fe:07`;
clock-reference RX `91e0f000fe810000` / `...fe:01` with trailing field `0x80864711`; same registry. Whether the Bose T3 runs this
stack is not known.

Stream roles from configuration text [confirmed-fw]:

- `csm_tcp` (TX, 1 ch) is the **OnStar uplink**: `asound.conf` `pcm.pcmOnstar_ul_pro_p` ("Onstar uplink,
  mono") is `type pulse, device alsa_output.avb.csm_tcp`, fed by `audio_routing_configuration.xml` paths
  `common_onstar_advisor_uplink_path_p` / `common_onstar_ecall_uplink_path_p` (`sse_onstar_*_ul` to
  `pcmOnstar_ul_pro_p`). This is the processed uplink leaving the radio toward the telematics module,
  separate from how the microphone reaches the radio.
- `tcp_csm` (RX, 2 ch): `asound.conf` comment "Onstar downlink, 2 channels, slot 0: DOWN LINK, slot 1:
  PROMPT"; `libhm_lproj_crossbar.so` loops `alsa_input.avb.tcp_csm` into `combined` as `pcmTcpPrompt_p`.
  The AAOS input buses `bus6_tcp_prompt_in` ("onstar prompts"), `bus12_tcp_mixprompt_in` ("onstar mix
  prompts") and `bus5_tcp_phone_dnlink_in` in `audioConfigurations.xml` are `_in` buses and belong to this
  receive direction, not to `csm_tcp`.
- `rsi_csm` (RX, 2 ch): looped into `combined` as `pcmRse_p`; `audioConfigurations.xml` source id 18
  `SOURCE_RSI`, `bus14_rsi_in`, "This source is used for RSE in GM".
- `csm_rsi` (TX, 4 ch): `asound.conf` defines `avb_csm_rsi`, but the only `module-alsa-sink ...
  device=avb_csm_rsi` line is commented out in `pulse/default.pa` and no such string exists in
  `libhm_lproj_crossbar.so` (which holds the `avb_csm_amp` and `avb_csm_tcp` sink strings). That nothing
  feeds it is [inferred] from this; it is consistent with A512 being silent in every capture.

Positions 4 and 5 of `csm_amp`: the earlier 2026-12-03 firmware read (`libharmancrossbar.so`
`zone0_InputChanAssignment`, `libhm_lproj_crossbar.so` `translateEAVBSinkIDforCrossBar`) reported them as
crossbar EAVB sink 7, fed only by StreamType 33 (chime, `pcmChime_p`), with no runtime trigger found. Not
re-derived in this pass; they were zero in every capture.

### 11.5 Transmit chain: AAOS bus to wire

All components below are native vendor executables or shared libraries started by `init`; none is an APK
or a Java service.

| Stage | Component | Evidence [confirmed-fw] |
|---|---|---|
| 1. HAL | `vendor.audio-hal-2-0` = `/vendor/bin/hw/vendor.hardware.audio@5.0-harman-custom-service` (user `audioserver`) | links `gm_audio_hidl.so`, which links `libharmanaudiorouter.so` (imports `snd_pcm_open`, reads `audio_routing_configuration.xml`) |
| 2. Bus to PCM name | `audio_routing_configuration.xml` | path `bus0_media_out`: `[stream]:bus0_media_out` to `[device]:pcmMedia_p` |
| 3. ALSA to PulseAudio | `asound.conf` + `libasound_module_pcm_pulse.so` | `pcm.pcmMedia_p { type pulse; device combined }` (same for the other `pcm*_p` playback names) |
| 4. Mixer / crossbar | `vendor.pulseaudio` = `/vendor/bin/pulseaudio` (user `audioserver`); `lib64/pulse/module-combine-sink.so` (contains `crossbar_config_parse`, `crossbar-inputs`, `crossbar_output_match`) and `lib64/pulse/libharmancrossbar.so` beside it | `pulse/crossbar.conf`: inputs by `media.name` (`pcmMedia_p` offset 0 x2, `pcmCommNotify_p` 2, `pcmNavi_p` 3, ...); output devices id 0 `alsa_output.TDM3TX` (offset 0, 8 ch) and id 1 `alsa_output.avb.csm_amp` (offset 8, 6 ch) |
| 5. AVB sinks loaded at run time | `libhm_lproj_crossbar.so` `CrossbarPluginImp::loadingEAVBModules(bool)`, plugin `Crossbarplugin` in `ampcontrolplugin_config/ampcontrolplugin.json`, which `lib64/routingPlugin/libhmampcontrol.so` references; `routingPlugin` is referenced by `libharmanaudiocontrol_gm.so`, a dependency of the HAL service | waits for `vendor.harman.eavb.status` = `EAVB_INITIALIZED`, then four `handlePaModules` calls; strings `module-alsa-sink device=avb_csm_amp sink_name=alsa_output.avb.csm_amp ... channels=6 ... format=s16le`, `device=avb_csm_tcp`, `module-alsa-source device=avb_tcp_csm`, `device=avb_rsi_csm`. The same lines are commented out in `pulse/default.pa` |
| 6. PulseAudio to streamhandler | `asound.conf` `pcm.avb_csm_amp` (`type syncdump`) to `avb:csm_amp`; `usr/share/alsa/alsa.conf.d/50-smartx.conf` `pcm.avb = pcm.smartx`; `libasound_module_pcm_smartx.so` (`IasAlsaSmartXConnector`) | shared-memory ALSA ioplug; streamhandler side is `IasAlsaVirtualDeviceStream` / `IasAlsaEngine` (`shm_open`, `libshm_posix.so`), `-k alsa.groupname=audio` |
| 7. AVTP packetizer | `vendor.avbstreamhandler` = `/vendor/bin/avb_streamhandler_app -s pluginias-media_transport-avb_configuration_reference.so -t GM3 -p CSM -n eth0 ...` (user `audioserver`, caps `NET_ADMIN NET_RAW SYS_NICE`); engine `libias-media_transport-avb_streamhandler.so` | `IasAvbAudioStream::writeToAvbPacket`, `IasAvbClockReferenceStream::writeToAvbPacket`, `IasAvbTransmitSequencer` (launch-time scheduling) |
| 8. NIC access | libigb compiled into the engine library; `/vendor/lib/modules/igb_avb.ko` | exported `igb_attach`, `igb_attach_tx`, `igb_dma_malloc_page`, `igb_xmit`, `igb_set_class_bandwidth`, `igb_get_wallclock`; string `/dev/igb_avb`. Module `version=5.3.2_AVB`, `misc_register` / `igb_mmap`, PCI aliases incl. `8086:157C`; loaded by `/vendor/bin/load_modules.sh` (`insmod igb_avb.ko tx_size=2048`, then `vendor.modules.eth.ready`) |
| gPTP | `vendor.gptp_a` = `daemon_cl eth0 -G audio -V -GM -INITPDELAY 127 -INITSYNC -5 -OPERSYNC -1 -OPERPDELAY 127` (started when `persist.vendor.eavb.mode` = `m` and `persist.vendor.gptp.automotive_profile` = `y`) | streamhandler reads time through `IasLibPtpDaemon` (`/ptp` shared memory, `/dev/ptp`) |
| Control | `eavbmgr` = `/vendor/bin/eavbmgr` (user `vendor_eavbmgr`) | vndbinder client of `media_transport.avb_streamhandler_app.IasAvbControlApp.IasAvbControl`; string `vendor.harman.eavb.status = EAVB_INITIALIZED`; calibration-driven stream disable (strings `Cal: Disabling CsmTcp Stream`, `Disabling CsmAmp Stream`, `Disabling CsmRsi Stream`, `cal: Going for default configuration(TCP/RSI/AMP streams are active)`); suspend/resume and VIP status reporting |

Start order [confirmed-fw]: `load_modules.sh` (igb_avb), then gPTP (`vendor.gptpstate`), then
`vendor.avbstreamhandler` (`avb_streamhandler_app.rc`: `wait_for_prop vendor.gptpstate true`), then `eavbmgr`
(`wait_for_prop vendor.avb.streamhandler.ready true`) and `vendor.pulseaudio` (`init.audio.rc`: waits for the
streamhandler), then `vendor.audio-hal-2-0` (restarted when PulseAudio is running and
`vendor.pulseaudio.status=true`).

Scope of this evidence: the table is established from init scripts, configuration text, ELF dependencies,
exported symbols and strings. Individual call paths inside the HAL and the crossbar were not traced
instruction by instruction, and the eavbmgr calibration identifiers were not decoded.

**Android (Java/APK) involvement.** The frames are built and handed to the NIC by `avb_streamhandler_app`
alone. Everything from the audio HAL downward is native. A string search of every file under
`system/app`, `system/priv-app`, `system/framework`, `product/app`, `product/priv-app` and `system_ext` for
`IasAvbControl`, `avb_streamhandler`, `vendor.harman.eavb`, `eavbmgr`, `EAVBBinderService` returned no match
[confirmed-fw]; compressed dex inside APKs is not visible to that search, so this shows no reference in
uncompressed code, not a proof of absence. Applications and framework services (AudioTrack clients,
`audioserver`/AudioFlinger, car audio policy) choose the bus and supply PCM to the HAL; they do not touch the
network path.

### 11.6 Timestamp and gPTP behaviour (measured 2026-12-03)

- **gPTP on Bus 6** (`t1c12`, 12 s): 384 Sync + 384 Follow_Up, untagged, source MAC `02:04:00:00:01:01`,
  clockIdentity `02:04:00:ff:fe:00:01:01`, `logMessageInterval` -5 (32/s, the `-INITSYNC -5` value). Zero
  Announce and zero Pdelay frames. `t1c1` shows the same pattern. The radio therefore transmits Sync as a
  master port with no BMCA traffic on this link; no listener was attached, so no slave-side behaviour was
  observed.
- **AAF `avtp_timestamp`** (`t1c11`, 22,494 intervals): `tv` set on every frame; advances monotonically
  modulo 2^32 (7 wraps in 30 s, one per 4.295 s); per-packet step min 1,329,261, max 1,337,434, mean
  **1,333,443.03 ns** against a nominal 1,333,333.33 ns for 64 samples at 48 kHz: **+82.3 ppm**. No jumps and
  no sequence gaps.
- **Clock-reference timestamps**: same mean step (1,333,443.03 ns), strictly increasing 64-bit values.
- **Rates**: by the capture host's clock both streams arrive at 750.00 packets/s, while the radio's gPTP
  time (Follow_Up) advances 1.0000806 s per capture-host second. The 82 ppm is therefore the offset
  between the radio's gPTP timescale and its audio sample clock (the quantity the clock-reference stream
  conveys), not packet-rate drift. The capture host clock is not a calibrated reference.
- **Presentation lead**: `avtp_timestamp` minus gPTP time at the moment the frame was captured
  (interpolated from the Sync/Follow_Up pairs in `t1c12`, 8,958 frames): min 14.589 ms, median
  **14.848 ms**, max 14.979 ms; clock-reference timestamps: median 14.902 ms. This matches the configured
  `tspec.presentation.time.offset.low` = 15,000,000 ns [confirmed-fw] less transmit lead time; the
  figure includes capture-host receive latency.
- **Phase between the two streams**: `csm_amp` timestamp minus the preceding clock-reference timestamp is
  1,229,268 ns (min 1,225,637, max 1,232,587), i.e. 104,175 ns earlier than the next one, about 5 sample
  periods. For `csm_rsi` (`t1c1`) the same quantity is 20,835 ns, about 1 sample period. Cause not
  investigated.

### 11.7 SRP / MSRP

No `mrpd`, MSRP, MVRP or MAAP executable exists in `/vendor/bin`, and no SRP/MSRP/MRP string exists in
`libias-media_transport-avb_streamhandler.so`, `avb_streamhandler_app` or `eavbmgr` [confirmed-fw]. Streams
are created from the static profile table with `activate` = 1 and fixed multicast DMACs. `t1c12` (unfiltered
parent capture) contains only AVTP on VLAN 2, gPTP, VLAN 4/5 ARP/IP and the capture host's own untagged
IPv6/DHCP frames; no MRP EtherType (measured). The radio does not negotiate stream reservations. Whether the
Bose amplifier needs anything beyond gPTP and the static streams remains untested (no amplifier on the bench).

## Open conflicts

1. **gPTP grandmaster status.** vehicle_network.md L435 ("`-GM` grandmaster") and L598-599, L607-611 ("I210 is gPTP grandmaster", "AVB gPTP grandmaster" as removal mechanism) assert the role as fact. retired `networking.md` L641-644 (successor `ethernet_networking.md`) and vehicle_network.md L305-307 (corrected 2026-11-15) state firmware configures GM and gPTP transmission is observed, but elected role is not decoded. This doc follows the 2026-11-15 correction; the VN assertions are stale unless re-measured (e.g. BMCA/announce decode). Measured 2026-12-03 (section 11.6): on Bus 6 the radio sends Sync/Follow_Up at 32/s with zero Announce and zero Pdelay frames, i.e. it acts as a master port and there is no BMCA exchange to decode on this link.
2. **Resolved 2026-12-03.** The VLAN 2 AAF/gPTP captures through section 8 were taken on a **Bus 2** T1 tap
   (A11 to K56 gateway; retired `networking.md` L648; vehicle_network.md L288-300) because the bench's T1
   converter was on a pair never wired in the vehicle. Moving the converter to **Bus 6** (A11 to T3 Bose amp;
   vehicle_network.md L285, L598) and recapturing confirmed Bus 6 is the live amp pair (section 9); the Bus 2
   traffic was a gateway-forwarded copy of the same domain, not a separate stream. The ~2,900 pps VLAN 2 flood
   (VN L290) vs 3 x ~750 pps AAF streams (+ TSCF) (section 3) discrepancy is unaffected by this and remains open.
3. **Radio as chime source vs gPTP grandmaster.** vehicle_network.md L605-608 offers both mechanisms for "no chimes when radio removed" without choosing; see 7.

Open questions (not conflicts; unresolved evidence): A128 stream id / DMAC not capture-verified (section 11.3); why Bus 6 carries only the clock reference and `csm_amp` (switch forwarding vs `eavbmgr` calibration); the eavbmgr calibration identifiers that disable streams; phase offset between `csm_amp` and clock-reference timestamps (section 11.6); runtime trigger for `csm_amp` positions 4/5 (0-based); sample-rate conversion location (44.1 to 48 kHz); whether the amplifier requires more than gPTP + static streams; physical speaker map; buses 8/11/12/13 (`ecall_ring`, `mix_unduck`, `audio_cue`, `high_priority_mutex`) and system usages 1000-1003 unmapped on the wire.

Resolved 2026-12-03 (section 11): `00 05` word (11.1); subtype `0x05` payload format (11.2); A512 identity (11.3); presentation offset and timestamp cadence (11.6); SRP/MSRP on the radio side (11.7).

## History

- 2026-12-03: section 11 added from firmware disassembly and three bench captures: AAF header is the
  1722a Draft 6 layout (`00 05` = 48 kHz rate code, tail = channel count); subtype `0x05` is a Draft 6
  clock-reference stream; A512 = `csm_rsi` confirmed on the wire; CSM/AMP profile tables and registry;
  native transmit chain HAL to `igb_avb`; timestamp, presentation-lead and gPTP measurements; no SRP on
  the radio. Section 4 caution on the header tail and the section 8 / open-question lists updated.
- 2026-12-03: T1 converter moved from Bus 2 to Bus 6 (the actual amp pair); A768 reconfirmed live on Bus 6
  (93.8% nonzero frames); notification/navigation position mapping reconfirmed and real phone-call and
  real-CarPlay-navigation tests added; Open conflict #2 resolved.
- 2026-09-27: firmware audio-path analysis (Plane 3a) added.
- 2026-09-26: emulator `-no-audio` removed.
- 2026-11-13: gPTP transmission confirmed on live Bus 2 tap (146 frames).
- 2026-11-15: AVTP audio recovery, usage mapping, tone follow-up; gPTP role evidence scope corrected (configured vs elected); four-speaker claim withdrawn.
