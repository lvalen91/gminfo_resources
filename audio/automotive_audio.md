# Automotive Audio Architecture

Device gminfo37, Android 12 (API 32). Canonical audio doc: [`audio_subsystem.md`](audio_subsystem.md).

Sources:
- `APC` = `/Volumes/Y181B_cleanroom/os/vendor/etc/audio_policy_configuration.xml`
- `VOL` = `/Volumes/Y181B_cleanroom/os/vendor/etc/audio_policy_engine_volumes.xml`
- `PS` = `/Volumes/Y181B_cleanroom/os/vendor/etc/audio_policy_engine_product_strategies.xml`
- `AP` = `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/dumpsys_media_audio_policy.txt`
- `DA` = `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/dumpsys_audio.txt`
- `CS` = `evidence/enumeration/Y181/apr2026/raw/car_service.txt`
- `HAC` = `/Volumes/Y181B_cleanroom/os/vendor/etc/audioConfigurations.xml` (Harman audio HAL source table; line = `<AudioSource>` block start)
- `ARC` = `/Volumes/Y181B_cleanroom/os/vendor/etc/audio_routing_configuration.xml`
- `CalDef` = `reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/caldefs/`

## Layer counts

| Layer | Count | Evidence |
|-------|-------|----------|
| CarAudioService output buses | 8 (bus0-bus7) | `CS:419-513` |
| CarAudioService CarVolumeGroups | 6 | `CS:419-513` |
| Audio-policy-engine volume groups | 11 (ids 1-11) | `AP:2891-2998` |
| Additional `AUDIO_DEVICE_OUT_BUS` outputs not in any CarVolumeGroup | 4 (bus8, bus11, bus12, bus13) | `APC:362-398`; `AP:2570-2649` |

## Output Buses

All output devicePorts: gain 0 to 6300 mB (0 to +63 dB), default 3000 mB (+30 dB) at device level (`APC:275,286,298,310,322,334,346,358,370,382,394,406`). All output mixPorts: PCM 16-bit, 48000 Hz, stereo (`APC:106-`). Output IDs: `AP:2335`, `AP:2370-2649`.

Usage lists: `DA:250-318` (AudioMix usage matches, one mix per CarAudio context); context-to-bus: `CS` (`Context: X -> Address: busN`).

| Bus | Output ID | Routed usages |
|-----|-----------|---------------|
| bus0_media_out | 13 (`AUDIO_OUTPUT_FLAG_PRIMARY`) | USAGE_UNKNOWN, USAGE_GAME, USAGE_MEDIA, USAGE_EMERGENCY, USAGE_SAFETY, USAGE_VEHICLE_STATUS, USAGE_ANNOUNCEMENT (`DA:312-318`) |
| bus1_navigation_out | 21 | USAGE_ASSISTANCE_NAVIGATION_GUIDANCE (`DA:278`) |
| bus2_voice_command_out | 29 | USAGE_ASSISTANCE_ACCESSIBILITY, USAGE_ASSISTANT (`DA:286-287`) |
| bus3_call_ring_out | 37 | USAGE_NOTIFICATION_RINGTONE (`DA:295`) |
| bus4_call_out | 45 | USAGE_VOICE_COMMUNICATION, USAGE_VOICE_COMMUNICATION_SIGNALLING (`DA:303-304`) |
| bus5_alarm_out | 53 | USAGE_ALARM (`DA:270`) |
| bus6_notification_out | 61 | USAGE_NOTIFICATION, USAGE_NOTIFICATION_COMMUNICATION_REQUEST, USAGE_NOTIFICATION_COMMUNICATION_INSTANT, USAGE_NOTIFICATION_COMMUNICATION_DELAYED, USAGE_NOTIFICATION_EVENT (`DA:250-254`) |
| bus7_system_sound_out | 69 | USAGE_ASSISTANCE_SONIFICATION (`DA:262`) |
| bus8_ecall_ring_out | 77 | not in any CarAudio context |
| bus11_mix_unduck_out | 85 | not in any CarAudio context |
| bus12_audio_cue_out | 93 | not in any CarAudio context |
| bus13_high_priority_mutex_out | 101 | not in any CarAudio context |

This table gives the Harman HAL source assignment and playback path of the four buses outside CarAudioService (`HAC`; `ARC:1141-1158`). The PCMs are `type pulse`, `device combined` in `Y181B_cleanroom/os/vendor/etc/asound.conf:75-93`. The crossbar inputs are in `pulse/crossbar.conf:74-91`.

| Bus | `audioSrcName` | `prioritySrcName` | `streamName` | `HAC` line | ALSA PCM |
|-----|----------------|-------------------|--------------|-----------|----------|
| bus8_ecall_ring_out | SOURCE_BREAK_DOWN_CALL | Onstar_Ring | ECALL_RING | 512 | `pcmEcall_p` |
| bus11_mix_unduck_out | SOURCE_CP_NAVI | Alt_Audio | CP_NAVI | 631 | `pcmUnduck_p` |
| bus12_audio_cue_out | SOURCE_CONFIRMATION_TONE | SplashScreenAudio | NATIVE_BEEP | 1200 | `pcmCue_p` |
| bus13_high_priority_mutex_out | SOURCE_EXT_SAFETY_ALERT | High_Priority_Mutex | EXT_SAFETY_ALERT | 765 | `pcmHPMutex_p` |

The Harman mix tables (`HAC:1271-3083` `CrossActionTableSettings`, `HAC:3456-7599` `MixTableSettings`) have 21 background and current sources. They have 441 cross actions (351 `MIX` + 90 `STOPPED`). The `<attenuate>`/`<canAttenuate>` value is `00000000` in 420 mix entries. It is `00085A00` in the 21 entries whose incoming source is `Onstar_Ring` (the value encoding is not decoded).

bus0 runtime output 13 profile: 8000/16000/24000/48000 Hz, mono and stereo (`AP:2335`); static `APC:106-110` mixPort declares 48000 Hz stereo.

## Input Buses

Source: `APC` devicePorts (`AUDIO_DEVICE_IN_BUS`) and mixPorts. All devicePorts: gain 0 to 6300 mB, default 3000 mB.

| Bus Address | devicePort channels | mixPort channels |
|-------------|---------------------|------------------|
| bus3_sxm_in | Stereo | — |
| bus4_lvm_in | Stereo | — |
| bus5_tcp_phone_dnlink_in | Stereo | — |
| bus6_tcp_prompt_in | Stereo | Mono |
| bus7_bt_dnlink_in | Stereo | — |
| bus8_tuner_in | Stereo | — |
| bus9_tcp_phone_emerg_dnlink_in | Stereo | — |
| bus10_tuner_am_in | Stereo | — |
| bus11_lvm_prompt_in | Mono | Mono |
| bus12_tcp_mixprompt_in | Stereo | Mono |
| bus13_dab_in | Stereo | — |
| bus14_rsi_in | Stereo | — |

bus7_bt_dnlink_in routing: see [`audio_subsystem.md`](audio_subsystem.md).

Harman HAL source per input bus (`HAC`; all `extRoutingSrc` 1, `isExternalBus` 1 at `HAC:86-148`):

| Bus | `audioSrcName` | `prioritySrcName` | `streamName` | `HAC` line |
|-----|----------------|-------------------|--------------|-----------|
| bus3_sxm_in | SOURCE_RADIO_SXM | SXM_DAB_Tuner | RADIO_SATELLITE | 1048 |
| bus4_lvm_in | SOURCE_AUX_IN | Aux | AUX_IN0 | 496 |
| bus5_tcp_phone_dnlink_in | SOURCE_EXT_VOICE_CALL | Onstar_Call | ECall | 782 |
| bus6_tcp_prompt_in | SOURCE_APP_TTS | Onstar_prompts | EXT_TTS | 462 |
| bus7_bt_dnlink_in | SOURCE_VOICE_CALL | BT_Call | AA_VOICE_CALL | 180 |
| bus8_tuner_in | SOURCE_RADIO_FM | Tuner | RADIO_FM | 1015 |
| bus9_tcp_phone_emerg_dnlink_in | SOURCE_TBM | Onstar_emergency_call | ECall | 1183 |
| bus10_tuner_am_in | SOURCE_RADIO_AM | Tuner | RADIO_AM | 915 |
| bus11_lvm_prompt_in | SOURCE_EXT_VOICE_COMMAND | LVM_Prompt | EXT_VOICE_COMMAND | 798 |
| bus12_tcp_mixprompt_in | SOURCE_EXT_NAV_GUIDANCE | Onstar_mix_prompts | EXT_NAV_GUIDANCE | 748 |
| bus13_dab_in | SOURCE_RADIO_DAB | SXM_DAB_Tuner | RADIO_DAB | 999 |
| bus14_rsi_in | SOURCE_RSI | Aux | RSE | 479 |

Bus-name abbreviations (GM module designators):

- LVM = Low Volume Module (`CalDef:GIS309_TouchLINInterface.caldef:22`).
- RSI = Rear Seat Infotainment (`CalDef:Global_Info3.caldef:122`; "Rear Audio Control Module on Ethernet Bus (RSI)", `CalDef:GIS641_DiagnosticCalDef_GlobalB.caldef:1347`).
- TCP = Telematics Communication Interface Control Module (`CalDef:GIS641_DiagnosticCalDef_GlobalB.caldef:1027`).

## Physical Amplifier & Speaker Output (T3 / UQA Bose)

Service-manual reference facts (ALLDATA, `GM_research/AllData`); per-circuit detail in [`../hardware/interfaces/audio.md`](../hardware/interfaces/audio.md#3-radio--amplifier-links-alldata-uqa-schematic--c) §3 and [§4](../hardware/interfaces/audio.md#4-amplifier-connectors-t3--c).

| Item | Value | Source |
|------|-------|--------|
| Audio data link | Ethernet bus 6, circuits 7214/7215, to T3 Audio Amplifier X3 pins 1/2 | ALLDATA BBM PDF p.171 |
| Amplifier control link | CAN 5, circuits 4984/4985 | ALLDATA UQA schematic (via `hardware/interfaces/audio.md` §3) |
| gPTP | see [`../platform/avb_audio_transport.md`](../platform/avb_audio_transport.md#2-gptp) §2 | capture |
| T3 speaker-level outputs | X1: Left/Rear Subwoofer (346/1794), Right Front Speaker 1 (200/117), Left Front Speaker 1 (201/118); X2: Left Front Midrange (1857/1957), Right Front Midrange (1853/1953), Left Rear (199/116), Right Rear (46/115), Front Center (1860/1960) | ALLDATA `Diagrams/Connector Views/Component Connector End Views/T3 Audio Amplifier X1/README.md:34-40`, `T3 Audio Amplifier X2/README.md:35-47` |
| ANC microphone 1 | T3 X3 pin 5 signal (3005), pin 13 feedback (3008) | ALLDATA `Diagrams/Connector Views/Component Connector End Views/T3 Audio Amplifier X3/README.md:38,42` |
| Speaker driver, UQA | `T3 Audio Amplifier` (X1, X2) drives the speakers; no A11 Radio object on the schematic | ALLDATA `Accessories and Optional Equipment/Diagrams/Electrical (OE)/Radio-Navigation System Schematics (IOK)/Speakers (UQA)/diagram-01.svg` (component `T3`), legend `README.md:36,49` |
| Speaker driver, U95/UQF | `A11 Radio` (X5, X6) drives the speakers; no T3 object on the schematic | ALLDATA `.../Radio-Navigation System Schematics (IOK)/Speakers (U95-UQF)/diagram-01.svg` (component `A11`), legend `README.md:24,62` |

### T3 amplifier firmware (SPS calibration set)

Source: `in-vehicle/sps-tool/sps_calibration_files/T3.tar` (sha256 `4d2ce827cc5e13b3d64022b724fc61a4c64a458cd0bd145468dd9117c888a126`). The members are gzip. Members `855*`/`856*`/`865*` have an 8-byte header (`04 02 00 00` + BE32 length) and an LZMA-alone stream. The strings below are from `strings -a` of the decompressed member `86587286` (1,334,336 B).

| Item | Value |
|------|-------|
| Application identity | `[STREAM_TASK] BOSE APP Code Drop 12.0.10` |
| Output-stage driver strings | `TAS6584` (`init_TAS6584`, `TAS6584 dev = %d amp channels = %d`); `TAS6424` (`TAS6424InitErr`, `TAS6424WrErr`); populated count per part: unknown |
| Separate DSP | present: `DSP boot wait done`, `DSPDB %d checksum`, `Can't get DSP version`, `DSP Output Cal result`, image component `DSP SW` |
| DSP part / vendor | unknown: no part string in any T3 member (`grep -i 'dirana\|tdf85\|sharc\|adau\|adsp'` over all decompressed members: 0 hits) |
| AVB input | `EAVB: Link, PTP, MCLK locked`; `Starting TI EthernetPHY Init` |
| Tuning DBs | members `85661499` (`T1CX_UQA_NoANC_Leather`), `85661501`/`85661502` (`T1CX_UQA_NoANC_Cloth`) |
| Chime set | members `85661490` (waveforms), `85661491` (`GIS631_ConfigChimeProd_*`) |

`Dirana3Plugin` (`/vendor/lib64/libhmdirana3layer.so`, loaded by `Y181B_cleanroom/os/vendor/etc/ampcontrolplugin_config/ampcontrolplugin.json:7-10`) is a radio-side HAL plugin. It does not identify the T3 amplifier DSP.

## Audio Policy Strategies

Source: `AP:2785-2998`; volume-group names `PS`.

| Strategy | ID | Volume Group ID |
|----------|----|-----------------|
| oem_traffic_anouncement | 14 | 1 |
| oem_strategy_1 | 15 | 2 |
| oem_strategy_2 | 16 | 3 |
| radio | 17 | 4 |
| ext_audio_source | 18 | 5 |
| voice_command | 19 | 7 |
| safety_alert | 20 | 8 |
| music | 21 | 6 |
| nav_guidance | 22 | 7 |
| voice_call | 23 | 9 |
| alarm | 24 | 10 |
| ring | 25 | 10 |
| notification | 26 | 10 |
| system | 27 | 8 |
| tts | 28 | 11 |

## Volume Groups (audio policy engine)

Runtime: `AP:2891-3004`. Static: `VOL`.

| Group | ID | Min (runtime) | Max (runtime) | Static `VOL` min/max | Curve Points | Streams |
|-------|----|---------------|---------------|----------------------|--------------|---------|
| oem_traffic_anouncement | 1 | 0 | 40 | 0/40 (`VOL:27-28`) | -42, -28, -14, 0 dB | — |
| oem_adas_2 | 2 | 0 | 40 | 0/40 (`VOL:62-63`) | -42, -28, -14, 0 dB | — |
| oem_adas_3 | 3 | 0 | 40 | 0/40 (`VOL:79-80`) | -24, -16, -8, 0 dB | — |
| media_car_audio_type_3 | 4 | 0 | 40 | 0/40 (`VOL:102-103`) | -42, -28, -14, 0 dB | — |
| media_car_audio_type_7 | 5 | 0 | 40 | 0/40 (`VOL:113-114`) | -24, -16, -8, 0 dB | — |
| media | 6 | 0 | 40 | 0/40 (`VOL:124-125`) | — | MUSIC |
| speech | 7 | 1 | 40 | 1/40 (`VOL:136-137`) | — | ACCESSIBILITY |
| system | 8 | 0 | 40 | 0/40 (`VOL:148-149`) | — | SYSTEM, DTMF, ENFORCED_AUDIBLE |
| phone | 9 | 0 | 40 | 1/40 (`VOL:160-161`) | — | VOICE_CALL, BLUETOOTH_SCO |
| ring | 10 | 0 | 40 | 0/40 (`VOL:172-173`) | — | ALARM, RING, NOTIFICATION |
| tts | 11 | 0 | 40 (`AP:3004`; `DA:108` STREAM_TTS max 40) | 0/15 (`VOL:184-185`) | — | TTS |

## Audio Focus

| Property | Value | Evidence |
|----------|-------|----------|
| Multi Audio Focus | false | `DA:29` |
| External focus policy | registered | `DA:14`, `DA:322` (`is focus policy= true`) |
| Focus policy registrant | `com.android.car` (uid 1000, pid 1505): `registerAudioPolicy … u/pid:1000/1505 with config:reg:751690915:ap:0`; policy `reg:751690915:ap:0` (8 AudioMix) has `is focus policy= true`, `has focus listener= true` | `DA:242`, `DA:322-325`, `DA:337`; `gm_enum_20260909_225158/raw/processes.txt:214` |

## Microphone Routing (static)

| Input device | Type | Route | Evidence |
|--------------|------|-------|----------|
| mic_for_vc | `AUDIO_DEVICE_IN_BUS`, address `Voice_Uplink` | to `mixport_mic_for_vc` | `APC:257`, `APC:567-568` |
| Built-In Mic | `AUDIO_DEVICE_IN_BUILTIN_MIC` | — | `APC:247` |

Harman HAL capture path per input source for `AUDIO_DEVICE_IN_BUILTIN_MIC` (`ARC` device table 88-145, paths 1161-1208):

| Audio source | `ecnrcase` | HAL path | Connections | `ARC` lines |
|--------------|-----------|----------|-------------|-------------|
| `AUDIO_SOURCE_VOICE_COMMUNICATION` | PhoneCall_Uplink | `Voice_Uplink` | `pcmMicRefIn_VC_c` → `connect_vc_ul` → `sse_vc_ul` (`libaudioprocessingplugin-sse.so`) → stream | 139-145, 1202-1208, 765-778 |
| `AUDIO_SOURCE_VOICE_RECOGNITION` | Projection_VR_Uplink | `GMVT_VR_Uplink_16k` / `_24k` / `_48k` | `pcmIntVRUL_16k2ch_c` / `pcmIntVRUL_24k2ch_c` / `pcmIntVRUL_16k2ch_c` → stream `GMVT_VR_Uplink` | 118-138, 1181-1195 |
| `AUDIO_SOURCE_MIC`, `AUDIO_SOURCE_DEFAULT` | — | `DefaultMic` | `pcmMic_Raw_c` → stream | 88-99, 1161-1165 |
| `AUDIO_SOURCE_UNPROCESSED` | — | `VR_Raw_Uplink` | `pcmMic_Raw_c` → stream | 100-105, 1166-1170 |

## Configuration Files

Present in `/Volumes/Y181B_cleanroom/os/vendor/etc/`:

```
/vendor/etc/audio_policy_configuration.xml
/vendor/etc/audio_policy_volumes.xml
/vendor/etc/audio_policy_engine_volumes.xml
/vendor/etc/audio_policy_engine_product_strategies.xml
/vendor/etc/audio_effects.xml
```

## System Services

Source: `evidence/enumeration/Y181/apr2026/raw/all_properties.txt` (`init.svc.*`).

| Service | Status |
|---------|--------|
| audioserver | running |
| vehicleaudiocontrol | running |
| earlyaudioalsa | stopped |
| rtpolicy_pulseaudio | stopped |

- `earlyaudioalsa` is `/vendor/bin/early_audio_alsa.sh` (oneshot, `Y181B_cleanroom/os/vendor/etc/init/hw/init.bxtp_gm.rc:723-727`). The script loops until `alsa_amixer cset name='Speaker Switch' on` succeeds. It then plays `/vendor/media/boot.wav` with `alsa_aplay -Dplug:map_1_4` (`Y181B_cleanroom/os/vendor/bin/early_audio_alsa.sh:2-8`).
- `rtpolicy_pulseaudio` is `/vendor/bin/rtpolicyd --verbose --oneshot` (oneshot, `init.full_gminfo37_gb.rc:178-186`; rc comment `Start rtpolicyd to change pulseaudio,daemon(gptp),avbstream Policy,Priority,Affinity`). `Y181B_cleanroom/os/vendor/etc/rtpolicy.conf` sets the scheduler policy, priority and CPU affinity for `daemon_cl`, `/vendor/bin/pulseaudio` and `avb_streamhandler_app` threads.

## Unverified

- An external DSP/amplifier performs mixing, ducking, EQ, gain, routing and fading — needs: HAL/DSP firmware analysis or runtime log.
- Focus priority order eCall > phone > navigation > voice assistant > alarms > notifications > media — needs: focus arbitration log or CarAudioFocus interaction matrix from firmware.
- Duck levels: bus8 active mutes all; bus4 ducks bus0 -24 dB; bus1 -12 dB; bus2 -12 dB; bus6 -6 dB — needs: DSP config or measurement.
- Audio on bus11_mix_unduck_out is never ducked — needs: DSP config or runtime measurement.
- CarPlay/Android Auto source to usage mapping (media→USAGE_MEDIA, navigation→NAVIGATION_GUIDANCE, voice assistant→ASSISTANT, call→VOICE_COMMUNICATION, notification→NOTIFICATION) — needs: projection session audio_policy dump.
- gPTP grandmaster is the IHU — needs: capture citation (see `platform/avb_audio_transport.md` §2).
