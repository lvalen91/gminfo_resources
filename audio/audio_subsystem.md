# Audio Subsystem Specifications

| Item | Value | Evidence |
|------|-------|----------|
| Device | gminfo37 | `evidence/enumeration/Y181/apr2026/raw/all_properties.txt` `ro.product.device` |
| Platform | broxton (Intel Apollo Lake) | same file, `ro.board.platform` |
| Android | 12 (API 32) | `Y181B_cleanroom/os/system/build.prop` |
| Build | `W231E-Y181.3.2-SIHM22B-499.3` | Y181B system image |
| SELinux mode (live `getenforce`, Y181) | Enforcing | `evidence/enumeration/Y181/raw/selinux_status.txt:1`; `apr2026:selinux_status.txt:1`; `evidence/enumeration/Y181/jun2026/raw/selinux_status.txt:1`; `enum0909:selinux_status.txt:1` |

Evidence path abbreviations used below:

| Abbreviation | Path |
|--------------|------|
| `Y181B:` | `/Volumes/Y181B_cleanroom/os/` |
| `apr2026:` | `evidence/enumeration/Y181/apr2026/raw/` |
| `enum0909:` | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/` |

Y177 vs Y181B: the comparison checked 100 of 100 audio/video/codec config files (`vendor/etc/{*.xml,*.conf,*.cfg,pulse/*,init/*}`, `system/etc/iptables.rules`, `system/bin/init_ethernet.sh`). All are byte-identical (cmp of `Y177_cleanroom.img` extract against `Y181B:`).

---

## Audio HAL Configuration

| Item | Value | Evidence |
|------|-------|----------|
| Registered HIDL interface | `android.hardware.audio@5.0::IDevicesFactory` | `apr2026:hal_list.txt:90` |
| Service binary | `vendor.hardware.audio@5.0-harman-custom-service` (init service `vendor.audio-hal-2-0`) | `Y181B:vendor/etc/init/vendor.hardware.audio@5.0-harman-custom-service.rc`; `apr2026:processes.txt` |
| Audio policy module halVersion | 3.0 (`<module name="primary" halVersion="3.0">`) | `Y181B:vendor/etc/audio_policy_configuration.xml` |
| Policy config | `/vendor/etc/audio_policy_configuration.xml` | same |

### Properties and policy attributes

| Key | Value | Source |
|-----|-------|--------|
| `audio.safemedia.bypass` | `true` | `Y181B:vendor/build.prop:97,119`; `Y181B:system/build.prop:67`; `apr2026:all_properties.txt:4` |
| `ro.audio.flinger_standbytime_ms` | `0` (`setprop`) | `Y181B:vendor/etc/init/hw/init.full_gminfo37_gb.rc:29` |
| `init.svc.audioserver` | `running` | `apr2026:all_properties.txt:80` |
| `init.svc.vehicleaudiocontrol` | `running` | `apr2026:all_properties.txt:174` |
| `speaker_drc_enabled` (globalConfiguration XML attribute, not a system property) | `false` | `Y181B:vendor/etc/audio_policy_configuration.xml:19` |

---

## Audio Service Init

Rows are not in a verified total boot order (see Unverified).

| Service | Binary / script | Details | Evidence |
|---------|-----------------|---------|----------|
| earlyaudioalsa | `early_audio_alsa.sh` | started `on init` | `Y181B:vendor/etc/init/hw/init.bxtp_gm.rc:694-695,723` |
| avb_streamhandler | `avb_streamhandler_app` | `-t GM3 -p CSM`, `sched.policy=fifo`, `sched.priority=50`, `local.alsa.ringbuffer=9216`; started after `vendor.gptpstate=true` | `Y181B:vendor/etc/init/avb_streamhandler_app.rc` |
| eavbmgr | eavbmgr | user `vendor_eavbmgr`; `wait_for_prop vendor.avb.streamhandler.ready true` | `Y181B:vendor/etc/init/eavbmgr.rc` |
| vendor.earlyavbaudio | `early_audio_alsa_avb.sh` | — | `init.bxtp_gm.rc:729-736` |
| vendor.audio-hal-2-0 | `vendor.hardware.audio@5.0-harman-custom-service` | user `audioserver`, ioprio `rt 4`; started on `init.svc.vendor.pulseaudio=running && vendor.pulseaudio.status=true` | harman-custom-service.rc; `Y181B:vendor/etc/init/hw/init.audio.rc:35-38` |
| rtpolicy_pulseaudio | `/vendor/bin/rtpolicyd --verbose --oneshot` | restarted when vendor.pulseaudio runs | `init.full_gminfo37_gb.rc:178-205` |
| tuning_service | `vendor.harman.audio.tuning@1.0-service` | `init.svc.tuning_service=running` | `vendor.harman.audio.tuning@1.0-service.rc`; `apr2026:all_properties.txt` |
| vehicleaudiocontrol | `/vendor/bin/vehicleaudiocontrol` | — | `Y181B:vendor/etc/init/vehicleaudiocontrol.rc` |
| vendor.gmvt | `/vendor/bin/gmvt /vendor/etc/gmvt.cfg` | separate service from vehicleaudiocontrol | `Y181B:vendor/etc/init/gmvt.rc` |

---

## AudioFlinger Primary Output

| Property | Value | Evidence |
|----------|-------|----------|
| Primary output I/O handle | 13 | `enum0909:dumpsys_media_audio_policy.txt:16` |
| Sample rate | 48000 Hz | `enum0909:dumpsys_media_audio_policy.txt:2339-2342` |
| Format | PCM_16_BIT (0x1) | same |
| Channels | 2 (mask 3) | same |
| Device | AUDIO_DEVICE_OUT_BUS (0x1000000), `bus0_media_out` | same |
| HAL latency (policy dump) | 40 ms (output 13); 44 ms for bus2/bus4 outputs | `enum0909:dumpsys_media_audio_policy.txt:2336,2395,2443` |
| ALSA period (`pcmMedia_p`) | 384 frames x 3 periods (= 1536 B per period at 2 ch x 16 bit) | `Y181B:vendor/etc/audio_routing_configuration.xml` |

---

## Output Audio Buses

CarAudioService lists 8 output buses (bus0-bus7) (`apr2026:car_service.txt:419-513`). The audio policy has 12 output bus devices with patches (bus0-bus8, bus11-bus13; see Audio Patches). bus8/11/12/13 are absent from `car_audio_configuration.xml`.

The Harman audio HAL routes bus8/11/12/13 the same way as bus0-bus7. These are `AUDIO_DEVICE_OUT_BUS` device ids 10-13 (`Y181B:vendor/etc/audio_routing_configuration.xml:64-87`). Their playback paths go to ALSA PCMs `pcmEcall_p`, `pcmUnduck_p`, `pcmCue_p`, `pcmHPMutex_p` (`audio_routing_configuration.xml:1141-1158`; `type pulse`, `device combined`, `Y181B:vendor/etc/asound.conf:75-93`). These PCMs are PulseAudio crossbar inputs (`Y181B:vendor/etc/pulse/crossbar.conf:74-91`). See [automotive_audio.md](automotive_audio.md#output-buses) for the Harman source assigned to each.

| Bus address | Usages | Evidence |
|-------------|--------|----------|
| `bus0_media_out` | MEDIA, GAME, UNKNOWN, EMERGENCY, SAFETY, VEHICLE_STATUS, ANNOUNCEMENT | [Usage to bus](#usage-to-bus) |
| `bus1_navigation_out` | ASSISTANCE_NAVIGATION_GUIDANCE | same |
| `bus2_voice_command_out` | ASSISTANT, ACCESSIBILITY | same |
| `bus3_call_ring_out` | NOTIFICATION_RINGTONE | same |
| `bus4_call_out` | VOICE_COMMUNICATION, VOICE_COMMUNICATION_SIGNALLING | same |
| `bus5_alarm_out` | ALARM | same |
| `bus6_notification_out` | NOTIFICATION variants | same |
| `bus7_system_sound_out` | ASSISTANCE_SONIFICATION | same |
| `bus8_ecall_ring_out` | not in CarAudio config | `car_audio_configuration.xml` |
| `bus11_mix_unduck_out` | not in CarAudio config | same |
| `bus12_audio_cue_out` | not in CarAudio config | same |
| `bus13_high_priority_mutex_out` | not in CarAudio config | same |

### Bus devicePort gain

| Property | Value | Evidence |
|----------|-------|----------|
| Format | AUDIO_FORMAT_PCM_16_BIT | `audio_policy_configuration.xml` |
| Gain range | 0 to 6300 mB (0 to +63 dB) | `minValueMB=0 maxValueMB=6300` on every bus devicePort |
| Step | 100 mB, 63 steps | `stepValueMB=100`; `car_service.txt` "Gain indexes 0 63" |
| Device default gain | 3000 mB (+30 dB), every bus device (device level; CarVolumeGroup defaults differ, see below) | `Y181B:vendor/etc/audio_policy_configuration.xml:275,286,298,310,322,334,346,358,370,382,394,406` `defaultValueMB="3000"` (bus0-bus8, bus11-bus13 output devicePorts); `apr2026:car_service.txt:433,436,439,452,465,478,491,508` CarAudioDeviceInfo "0 6300 3000 <current>" |
| Speaker devicePort gain | -12800 to 0 mB, default -3000, step 100 | `audio_policy_configuration.xml` Speaker gain |

### bus0_media_out profile

| Layer | Rates | Channels | Evidence |
|-------|-------|----------|----------|
| devicePort `bus0_media_out` | 8000, 16000, 24000, 48000 | MONO, STEREO | `Y181B:vendor/etc/audio_policy_configuration.xml` |
| devicePort, all other buses | 48000 | STEREO | same |
| mixPort `mixport_bus0_media_out` | 48000 | STEREO | same |
| CarAudioService | `48000 2 2` | — | `apr2026:car_service.txt:506-507` |

### ALSA period per bus

| Bus | Path | Period x count | Evidence |
|-----|------|----------------|----------|
| bus2_voice_command_out | `pcmTTS_p` | 192 x 6 (4 ms period) | `Y181B:vendor/etc/audio_routing_configuration.xml` |
| bus4_call_out | `sse_vc_dl` -> `pcmDnlnk_pro_p` | 192 x 3 (4 ms period) | same |
| other playback ports | — | 384 x 3 (8 ms period) | same |

### CarVolumeGroup gain (CarAudioService dump)

Source: `apr2026:car_service.txt:419-513`. Group default/current are CarVolumeGroup values; bus device default is 3000 mB for all.

| Bus | CarAudio VolumeGroup | AudioContext(s) | Range (mB) | Group default | At capture |
|-----|----------------------|-----------------|------------|---------------|------------|
| bus0_media_out | 5 | MUSIC, EMERGENCY, SAFETY, VEHICLE_STATUS, ANNOUNCEMENT | 0-6300 | 1200 | 1200 |
| bus1_navigation_out | 1 | NAVIGATION | 0-6300 | 1300 | 3100 |
| bus2_voice_command_out | 2 | VOICE_COMMAND | 0-6300 | 1300 | 3500 |
| bus3_call_ring_out | 3 | CALL_RING | 0-6300 | 3500 | 3500 |
| bus4_call_out | 4 | CALL | 0-6300 | 900 | 2600 |
| bus5_alarm_out | 0 | ALARM | 0-6300 | 1600 | 1600 |
| bus6_notification_out | 0 | NOTIFICATION (5 variants) | 0-6300 | 1600 | 1600 |
| bus7_system_sound_out | 0 | SYSTEM_SOUND | 0-6300 | 1600 | 1600 |

- CarAudio VolumeGroup count: 6 (`car_service.txt`; `car_audio_configuration.xml`).
- `AUDIO_USAGE_VOICE_COMMUNICATION_SIGNALLING` is in policy-engine strategy `voice_call` (stream VOICE_CALL, group `phone`) with `VOICE_COMMUNICATION` (`audio_policy_engine_product_strategies.xml`; `enum0909:dumpsys_media_audio_policy.txt`). CarAudio context: CALL → `bus4_call_out` ([Usage to bus](#usage-to-bus)).
- OEM volume curve points: `oem_traffic_anouncement` -42/-28/-14/0 dB; `oem_adas_3` -24/-16/-8/0 dB (`Y181B:vendor/etc/audio_policy_engine_volumes.xml`; `enum0909:dumpsys_media_audio_policy.txt` Volume Groups ids 1, 3).

### ECNR HAL

`Y181B:vendor/etc/vintf/manifest.xml` declares `vendor.gm.audio@1.0::IECNRControl`, and it has symbols in `vendor/lib64/vendor.gm.audio@1.0-impl.so` and `vendor.gm.audio@1.0.so`. At runtime the manifest declares it, but it "cannot be fetched from service manager" (`apr2026:hal_list.txt:57,166`).

### Harman SSE tuning files

`Y181B:vendor/etc/scd/` has 21 files (all listed names present, none extra). The `SSE_HF_GM_INFO3_` prefix is abbreviated as `…`. The Bandwidth column comes from the file name (NB/WB/SWB).

Sample rates per scenario (`Y181B:vendor/etc/sse.xml:4-159`, 13 scenarios, `DirectionType` 0 and 1 each): NB files 8000 Hz (FrameShift 128), WB files 16000 Hz (256), SWB / FT_SWB files 24000 Hz (256), `*_48khz_DL` files 48000 Hz (512, `DirectionType` 1). `ECNR_SCENARIO_AA_BT_WB` (index 10) uses `…GoogleAutoTelWB.scd` at 16000 Hz for both directions (`sse.xml:124-135`). `sse.xml` references the files under `/data/vendor/scd/`.

| File | Bandwidth | Group |
|------|-----------|-------|
| `…CarPlayTelNB.scd` | NB | CarPlay wired |
| `…CarPlayTelNB_48khz_DL.scd` | NB | CarPlay wired |
| `…CarPlayTelWB.scd` | WB | CarPlay wired |
| `…CarPlayTelWB_48khz_DL.scd` | WB | CarPlay wired |
| `…CarPlayFT_SWB.scd` | SWB | CarPlay wired (FT) |
| `…CarPlayFT_SWB_48khz_DL.scd` | SWB | CarPlay wired (FT) |
| `…WiFi_CarPlayTelNB.scd` | NB | CarPlay wireless |
| `…WiFi_CarPlayTelNB_48khz_DL.scd` | NB | CarPlay wireless |
| `…WiFi_CarPlayTelWB.scd` | WB | CarPlay wireless |
| `…WiFi_CarPlayTelWB_48khz_DL.scd` | WB | CarPlay wireless |
| `…WiFi_CarPlayTelSWB.scd` | SWB | CarPlay wireless |
| `…WiFi_CarPlayFT_SWB_48khz_DL.scd` | SWB | CarPlay wireless (FT) |
| `…BTTelNBTuningSet.scd` | NB | Bluetooth |
| `…BTTelWB.scd` | WB | Bluetooth |
| `…GoogleAutoTelWB.scd` | WB | Android Auto |
| `…DigOnstarAdvisorWB.scd` | WB | OnStar |
| `…DigOnstarECallWB.scd` | WB | OnStar |
| `SSE_TELEPHONY_WB_VoIP.scd` | WB | VoIP |
| `SSE_TELEPHONY_WB_VoIP_48khz_DL.scd` | WB | VoIP |
| `SSE_TELEPHONY_SWB_VoIP.scd` | SWB | VoIP |
| `SSE_TELEPHONY_SWB_VoIP_48khz_DL.scd` | SWB | VoIP |

The string `harman_Preprocessing` is present in `Y181B:vendor/lib64/soundfx/libharmanpreprocessing_gm.so`.

---

## Input Audio Devices

Source for this section: `Y181B:vendor/etc/audio_policy_configuration.xml` devicePorts/mixPorts/routes unless noted.

### Built-In Mic

| Property | Value |
|----------|-------|
| Device type | AUDIO_DEVICE_IN_BUILTIN_MIC |
| Address | `bottom` (`apr2026:car_service.txt:515`; no address attribute in XML) |
| Format | PCM_16_BIT |
| devicePort rates | 16000, 24000, 48000 Hz |
| mixPort `primary input` rates | 8000, 16000, 24000, 48000 Hz |
| Channel masks | Mono, Stereo, Front-Back |
| Processed masks | IN_LEFT_PROCESSED, IN_RIGHT_PROCESSED, IN_FRONT_PROCESSED |

### Input buses (all 48000 Hz)

| Bus address | devicePort channels | mixPort channels |
|-------------|---------------------|------------------|
| `bus3_sxm_in` | Stereo | Stereo |
| `bus4_lvm_in` | Stereo | Stereo |
| `bus5_tcp_phone_dnlink_in` | Stereo | Stereo |
| `bus6_tcp_prompt_in` | Stereo | Mono |
| `bus7_bt_dnlink_in` | Stereo | Stereo |
| `bus8_tuner_in` | Stereo | Stereo |
| `bus9_tcp_phone_emerg_dnlink_in` | Stereo | Stereo |
| `bus10_tuner_am_in` | Stereo | Stereo |
| `bus11_lvm_prompt_in` | Mono | Mono |
| `bus12_tcp_mixprompt_in` | Stereo | Mono |
| `bus13_dab_in` | Stereo | Stereo |
| `bus14_rsi_in` | Stereo | Stereo |

### Other input ports

| Port | Type | Rates |
|------|------|-------|
| Echo-Reference Mic | ECHO_REFERENCE | 48000 Hz |
| mic_for_vc | BUS (Voice_Uplink) | 8000, 16000, 24000 Hz |
| mic_for_raw | DEFAULT | 48000 Hz |
| TelephonyTx | TELEPHONY_TX | 8000, 16000, 24000 Hz, mono |

TelephonyTx route source: mixPort `direct output` (flags `DIRECT|VOIP_RX`). This mixPort also offers 44100/48000, mono and stereo.

---

## Audio Codecs

Sources: `Y181B:vendor/etc/media_codecs_google_audio.xml` (OMX.google.*), `/apex/com.android.media.swcodec/etc/media_codecs.xml` (c2.android.*), `enum0909:media_player.txt`. The Opus (48 kHz) and raw PCM (8-192 kHz) decoder rows are OMX.google limits. The G.711 rows (6 ch) are Codec2 limits. Codec2 gives Opus 8000/12000/16000/24000/48000 Hz and raw PCM 8000-96000 Hz (see `audio_codecs.md`).

### Decoders

| Codec | MIME | Max ch | Sample rates | Bitrate |
|-------|------|--------|--------------|---------|
| AAC | audio/mp4a-latm | 8 | 7.35-48 kHz | 8-960 kbps |
| MP3 | audio/mpeg | 2 | 8-48 kHz | 8-320 kbps |
| Opus | audio/opus | 8 | 48 kHz | 6-510 kbps |
| Vorbis | audio/vorbis | 8 | 8-96 kHz | 32-500 kbps |
| FLAC | audio/flac | 8 | 1-655 kHz | 1-21 Mbps |
| AMR-NB | audio/3gpp | 1 | 8 kHz | 4.75-12.2 kbps |
| AMR-WB | audio/amr-wb | 1 | 16 kHz | 6.6-23.85 kbps |
| G.711 A-law | audio/g711-alaw | 6 | 8-48 kHz | 64 kbps |
| G.711 u-law | audio/g711-mlaw | 6 | 8-48 kHz | 64 kbps |
| PCM raw | audio/raw | 8 | 8-192 kHz | — |

AAC decoder profiles (`enum0909:media_player.txt:196-203`): 2 AAC-LC, 5 HE-AAC, 29 HE-AAC v2, 23 AAC-LD, 39 AAC-ELD, 20 ER AAC Scalable, 42 xHE-AAC.

### Encoders

| Codec | MIME | Max ch | Sample rates | Bitrate | Evidence |
|-------|------|--------|--------------|---------|----------|
| AAC | audio/mp4a-latm | 6 | 8-48 kHz | 8-960 kbps | `enum0909:media_player.txt:1083` `8000-960000`; c2.android.aac.encoder |
| AMR-NB | audio/3gpp | 1 | 8 kHz | 4.75-12.2 kbps | media_player.txt; swcodec |
| AMR-WB | audio/amr-wb | 1 | 16 kHz | 6.6-23.85 kbps | same |
| FLAC | audio/flac | 2 | 1-655 kHz | lossless | same |
| Opus | audio/opus | 2 | 8-48 kHz | 0.5-512 kbps | `enum0909:media_player.txt:1122` `500-512000`; c2.android.opus.encoder |

---

## Audio Streams and Volume

### Stream types

Source: `enum0909:dumpsys_audio.txt:32-129`. Mute-affected bitmask `0x6f` (`dumpsys_audio.txt:129`) = bits 0,1,2,3,5,6.

| Stream | Index range | Mute affected |
|--------|-------------|---------------|
| VOICE_CALL | 1-40 | Yes |
| SYSTEM | 0-40 | Yes |
| RING | 0-40 | Yes |
| MUSIC | 0-40 | Yes |
| ALARM | 0-40 | No |
| NOTIFICATION | 0-40 | Yes |
| BLUETOOTH_SCO | 0-40 | Yes |
| SYSTEM_ENFORCED | 0-40 | No |
| DTMF | 0-40 | No |
| TTS | config 0-15; runtime max 40 | No |
| ACCESSIBILITY | 1-40 | No |
| ASSISTANT | 0-40 | No |

TTS: `Y181B:vendor/etc/audio_policy_engine_volumes.xml:183-185` declares `indexMax` 15. At runtime, `enum0909:dumpsys_audio.txt:104-110` shows STREAM_TTS Max 40, volume 40. `enum0909:dumpsys_media_audio_policy.txt:2998-3004` shows the tts group Index Max 40.

### Volume state

Source: `enum0909:dumpsys_audio.txt:188-224`.

| Property | Value |
|----------|-------|
| Ringer mode | NORMAL |
| `mSafeMediaVolumeState` | SAFE_MEDIA_VOLUME_DISABLED |
| `mUseFixedVolume` | true |

### Volume curves

Source: `Y181B:vendor/etc/audio_policy_engine_volumes.xml`; `enum0909:dumpsys_media_audio_policy.txt` Volume Groups.

| Engine volume group | Curve |
|---------------------|-------|
| media, speech, system, phone, ring | 0 dB at every point (0..100) |
| oem_traffic_anouncement | -42 dB to 0 dB |
| oem_adas_2 | -42 dB to 0 dB |
| oem_adas_3 | -24 dB to 0 dB |
| media_car_audio_type_3 | -42 dB to 0 dB |
| media_car_audio_type_7 | -24 dB to 0 dB |

---

## Audio Effects

Source: `Y181B:vendor/etc/audio_effects.xml`.

### Libraries

| Library | Path |
|---------|------|
| pre_processing | libharmanpreprocessing_gm.so |
| dynamics_processing | libdynproc.so |
| loudness_enhancer | libldnhncr.so |
| downmix | libdownmix.so |
| visualizer | libvisualizer.so |
| reverb | libreverbwrapper.so |
| bundle | libbundlewrapper.so |

### Effects

| Effect | UUID | Library |
|--------|------|---------|
| Noise Suppression | 1d97bb0b-9e2f-4403-9ae3-58c2554306f8 | pre_processing |
| Acoustic Echo Canceler | 0f8d0d2a-59e5-45fe-b6e4-248c8a799109 | pre_processing |
| Automatic Gain Control | 0dd49521-8c59-40b1-b403-e08d5f01875e | pre_processing |
| Bass Boost | 8631f300-72e2-11df-b57e-0002a5d5c51b | bundle |
| Virtualizer | 1d4033c0-8557-11df-9f2d-0002a5d5c51b | bundle |
| Equalizer | ce772f20-847d-11df-bb17-0002a5d5c51b | bundle |
| Volume | 119341a0-8469-11df-81f9-0002a5d5c51b | bundle |
| Environmental Reverb (Aux) | 4a387fc0-8ab3-11df-8bad-0002a5d5c51b | reverb |
| Environmental Reverb (Insert) | c7a511a0-a3bb-11df-860e-0002a5d5c51b | reverb |
| Preset Reverb (Aux) | f29a1400-a3bb-11df-8ddc-0002a5d5c51b | reverb |
| Preset Reverb (Insert) | 172cdf00-a3bc-11df-a72f-0002a5d5c51b | reverb |
| Visualizer | d069d9e0-8329-11df-9168-0002a5d5c51b | visualizer |
| Downmix | 93f04452-e4fe-41cc-91f9-e475b6d1d69f | downmix |
| Loudness Enhancer | fa415329-2034-4bea-b5dc-5b381c8d1e2c | loudness_enhancer |
| Dynamics Processing | e0e6539b-1781-7261-676f-6d7573696340 | dynamics_processing |

### Pre/post-processing

| Stream | Effects |
|--------|---------|
| voice_communication | AEC, NS |
| voice_recognition | AEC, NS |

There is no active `<postprocess>` element.

Bass Boost: `audio_effects.xml:50` has the comment `FIXME: Bassboost effect is causing crash (OAM-68864). Hence disabling it for now.`. Line `:51` still declares `<effect name="bassboost" library="bundle" .../>`.

---

## Audio Policy Product Strategies

Strategy names/IDs: `enum0909:dumpsys_media_audio_policy.txt:2785-2871` (the dump also lists rerouting 29, patch 30). Usages: `audio_policy_engine_product_strategies.xml`. The `car_audio_configuration.xml` contexts determine the CarAudio VolumeGroup column. It is not the policy-engine volume group (engine groups ids 1-11: oem_traffic_anouncement, oem_adas_2, oem_adas_3, media_car_audio_type_3, media_car_audio_type_7, media, speech, system, phone, ring, tts; `dumpsys_media_audio_policy.txt:2891-2998`).

| Strategy | ID | Usages | CarAudio VolumeGroup (derived) | Output bus |
|----------|----|--------|--------------------------------|------------|
| oem_traffic_anouncement | 14 | NAVIGATION_GUIDANCE | — | bus1_navigation_out |
| oem_strategy_1 | 15 | NAVIGATION_GUIDANCE | — | bus1_navigation_out |
| oem_strategy_2 | 16 | NAVIGATION_GUIDANCE | — | bus1_navigation_out |
| radio | 17 | MEDIA (car_audio_type=3) | 5 | bus0_media_out |
| ext_audio_source | 18 | MEDIA (car_audio_type=7) | 5 | bus0_media_out |
| voice_command | 19 | ASSISTANT, ACCESSIBILITY, NAVIGATION_GUIDANCE (car_audio_type=1) | 2 | bus2_voice_command_out |
| safety_alert | 20 | NOTIFICATION (car_audio_type=2) | 0 | bus6_notification_out |
| music | 21 | MEDIA, GAME | 5 | bus0_media_out |
| nav_guidance | 22 | NAVIGATION_GUIDANCE | 1 | bus1_navigation_out |
| voice_call | 23 | VOICE_COMMUNICATION, VOICE_COMMUNICATION_SIGNALLING | 4 | bus4_call_out |
| alarm | 24 | ALARM | 0 | bus5_alarm_out |
| ring | 25 | TELEPHONY_RINGTONE | 3 | bus3_call_ring_out |
| notification | 26 | NOTIFICATION | 0 | bus6_notification_out |
| system | 27 | SONIFICATION | 0 | bus7_system_sound_out |
| tts | 28 | TTS | — | unverified (`dumpsys_media_audio_policy.txt:26` "TTS output not available") |

OEM strategies use the Bundle key `oem` (values 1-3) and `car_audio_type` (values 1, 2, 3, 7) (`audio_policy_engine_product_strategies.xml`).

---

## Car Audio Zone

Single primary zone, 6 volume groups (`Y181B:vendor/etc/car_audio_configuration.xml`; `apr2026:car_service.txt`).

| Group | Contexts | Buses |
|-------|----------|-------|
| 0 | system, alarm, notification | bus7_system_sound_out, bus5_alarm_out, bus6_notification_out |
| 1 | navigation | bus1_navigation_out |
| 2 | voice_command | bus2_voice_command_out |
| 3 | call_ring | bus3_call_ring_out |
| 4 | call | bus4_call_out |
| 5 | music | bus0_media_out |

bus8_ecall_ring_out, bus11_mix_unduck_out, bus12_audio_cue_out, and bus13_high_priority_mutex_out are in no volume group.

### Harman HAL volumeGroup ids

Source: `<volumeGroup>` of each `<AudioSource>` in `Y181B:vendor/etc/audioConfigurations.xml` (line = block start). These ids are not the CarAudioService group ids given above.

| `volumeGroup` | Sources (examples) |
|---------------|--------------------|
| 1 | SOURCE_MUSIC (228), SOURCE_TTS (327), SOURCE_RADIO_FM (1015), SOURCE_RADIO_SXM (1048) |
| 2 | SOURCE_SYSTEM (196), SOURCE_CONFIRMATION_TONE (1200) |
| 3 | SOURCE_APP_TTS (462), SOURCE_CP_SIRI (664), SOURCE_NATIVE_VR (865) |
| 5 | SOURCE_VOICE_CALL (180), SOURCE_RING (212), SOURCE_CP_VOICE_CALL (681), SOURCE_EXT_VOICE_CALL (782) |
| 6 | SOURCE_NAV_GUIDANCE (882), SOURCE_CP_NAVI (631), SOURCE_EXT_VOICE_COMMAND (798) |
| 7 | SOURCE_NOTIFICATION (260) |
| 8 | SOURCE_ALARM (244), SOURCE_CHIME (597) |

### Usage to bus

| Usage (AudioAttributes int) | CarAudioContext | Output bus | Policy mix |
|---|---|---|---|
| UNKNOWN (0), MEDIA (1), GAME (14) | MUSIC | bus0_media_out | Mix 8 |
| EMERGENCY (1000), SAFETY (1001), VEHICLE_STATUS (1002), ANNOUNCEMENT (1003) | EMERGENCY, SAFETY, VEHICLE_STATUS, ANNOUNCEMENT | bus0_media_out | Mix 8 |
| ASSISTANCE_NAVIGATION_GUIDANCE (12) | NAVIGATION | bus1_navigation_out | Mix 4 |
| ASSISTANCE_ACCESSIBILITY (11), ASSISTANT (16) | VOICE_COMMAND | bus2_voice_command_out | Mix 5 |
| NOTIFICATION_RINGTONE (6) (policy name `AUDIO_USAGE_NOTIFICATION_TELEPHONY_RINGTONE`) | CALL_RING | bus3_call_ring_out | Mix 6 |
| VOICE_COMMUNICATION (2), VOICE_COMMUNICATION_SIGNALLING (3) | CALL | bus4_call_out | Mix 7 |
| ALARM (4) | ALARM | bus5_alarm_out | Mix 3 |
| NOTIFICATION (5), NOTIFICATION_COMMUNICATION_REQUEST (7), NOTIFICATION_COMMUNICATION_INSTANT (8), NOTIFICATION_COMMUNICATION_DELAYED (9), NOTIFICATION_EVENT (10) | NOTIFICATION | bus6_notification_out | Mix 1 |
| ASSISTANCE_SONIFICATION (13) | SYSTEM_SOUND | bus7_system_sound_out | Mix 2 |
| VIRTUAL_SOURCE (15), CALL_ASSISTANT (17) | INVALID (0) | none | none |

Sources: usage→context `Y181B:system/priv-app/CarService/CarService.apk` class `com.android.car.audio.CarAudioContext`, static `CONTEXT_TO_USAGES` (jadx; CALL_ASSISTANT is absent from the table, `getContextForUsage` default 0); context→bus `Y181B:vendor/etc/car_audio_configuration.xml:25-79`; live usage rules per bus `enum0909:dumpsys_media_audio_policy.txt:2711-2778` (Audio Policy Mix 1-8). `bus8_ecall_ring_out`, `bus11_mix_unduck_out`, `bus12_audio_cue_out`, and `bus13_high_priority_mutex_out` have no CarAudio context and no policy mix.

---

## Audio Patches

Source: `enum0909:dumpsys_media_audio_policy.txt:2672-2707`.

| Patch | Source | Sink |
|-------|--------|------|
| 1 | Mix ID 1 (handle 13) | bus0_media_out |
| 2 | Mix ID 5 (handle 21) | bus1_navigation_out |
| 3 | Mix ID 8 (handle 29) | bus2_voice_command_out |
| 4 | Mix ID 11 (handle 37) | bus3_call_ring_out |
| 5 | Mix ID 14 (handle 45) | bus4_call_out |
| 6 | Mix ID 17 (handle 53) | bus5_alarm_out |
| 7 | Mix ID 20 (handle 61) | bus6_notification_out |
| 8 | Mix ID 23 (handle 69) | bus7_system_sound_out |
| 9 | Mix ID 26 (handle 77) | bus8_ecall_ring_out |
| 10 | Mix ID 29 (handle 85) | bus11_mix_unduck_out |
| 11 | Mix ID 32 (handle 93) | bus12_audio_cue_out |
| 12 | Mix ID 35 (handle 101) | bus13_high_priority_mutex_out |

### Device-to-device routes

Source: `Y181B:vendor/etc/audio_policy_configuration.xml` `<routes>`.

| Sink | Sources |
|------|---------|
| `bus0_media_out` | mixport, `bus3_sxm_in`, `bus4_lvm_in`, `bus8_tuner_in`, `bus10_tuner_am_in`, `bus13_dab_in`, `bus14_rsi_in` |
| `bus1_navigation_out` | mixport, `bus12_tcp_mixprompt_in` |
| `bus2_voice_command_out` | mixport, `bus6_tcp_prompt_in`, `bus7_bt_dnlink_in` |
| `bus4_call_out` | mixport, `bus7_bt_dnlink_in`, `bus5_tcp_phone_dnlink_in`, `bus9_tcp_phone_emerg_dnlink_in` |
| `bus6_notification_out` | mixport, `bus11_lvm_prompt_in` |

---

## PulseAudio Crossbar

Source: `Y181B:vendor/etc/pulse/crossbar.conf`, `Y181B:vendor/etc/pulse/default.pa:22-23`, `Y181B:vendor/etc/asound.conf:514-555`.

| Item | Value |
|------|-------|
| Crossbar inputs | 23 streams, 34 channels total (`crossbar-inputs`, e.g. `pcmMedia_p` offset 0 ch 2 ... `pcmRse_p` offset 32 ch 2) |
| Crossbar output 0 | `alsa_output.TDM3TX`, offset 0, 8 ch |
| Crossbar output 1 | `alsa_output.avb.csm_amp`, offset 8, 6 ch |
| TDM sink | `module-alsa-sink device=pcmHwTDM3TX_p` 8 ch s32le 48000 Hz |
| Combine sink | `module-combine-sink slaves=alsa_output.TDM3TX channels=8 rate=48000` |
| AVB `csm_amp` | 6 ch s16le 48000 Hz |
| AVB `csm_tcp` | 1 ch s16le 48000 Hz |

### AVB streamhandler

| Item | Value | Evidence |
|------|-------|----------|
| Version | 3.2.7.2 (`Version -P- 3.2.7.2`) | strings `libias-media_transport-avb_streamhandler.so` / `avb_streamhandler_app` |
| Target / platform | `-t GM3 -p CSM` | `avb_streamhandler_app.rc` |
| Scheduling | SCHED_FIFO 50 | same |
| gPTP | `daemon_cl eth0 -G audio -V -GM ...` (service `vendor.gptp_a`) for `persist.vendor.eavb.mode=m` + `automotive_profile=y` | `Y181B:vendor/etc/init/daemon_cl.rc` |
| TX streams (`-p CSM` profile) | `csm_amp` 6 ch, stream ID `91e0f000fe810001`, DMAC `91:e0:f0:00:fe:02`; `csm_rsi` 4 ch, `91e0f000fe810002`, `91:e0:f0:00:fe:03`; `csm_tcp` 1 ch, `91e0f000fe810003`, `91:e0:f0:00:fe:06` | `Y181B:vendor/lib64/pluginias-media_transport-avb_configuration_reference.so` file offsets 0xf7b0, 0xf7d8, 0xf800; [../platform/avb_audio_transport.md](../platform/avb_audio_transport.md) §11.4 |
| RX streams (`-p CSM` profile) | `91e0f000fe820001` DMAC `91:e0:f0:00:fe:04` 2 ch; `91e0f000fe840001` DMAC `91:e0:f0:00:fe:05` 2 ch; `91e0f000fe850001` DMAC `91:e0:f0:00:fe:07` 4 ch | same file, offsets 0xf708, 0xf758, 0xf730; same section |
| Oversleep warnings | strings `more oversleep events occurred since the last message`, `overslept more than` are present; 0 occurrences in 4 device logcats (Y175 20260117; Y181 20251220, 20260407, 20260909) | strings of streamhandler .so; `grep -ci oversleep` |

For the physical amplifier path, links, and T3 amplifier, see `platform/avb_audio_transport.md` §7 and `hardware/interfaces/audio.md` §3-4. UQA wiring: Ethernet Bus 6 circuits 7215/7214 at T3 X3 pins 1/2; AUTOSAR CAN Bus 5 circuits 4985/4984 at T3 X3 pins 11/12 (ALLDATA `Diagrams/Connector Views/Component Connector End Views/T3 Audio Amplifier X3/README.md:35-36,40-41`; schematic `Accessories and Optional Equipment/Diagrams/Electrical (OE)/Radio-Navigation System Schematics (IOK)/Audio Amplifier Power, Ground and Serial Data (UQA)`).

Speaker system variants (`GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`, PDF pages): the RPO list defines three speaker systems. These are U95 (base, two speakers), UQF (standard audio), and UQA (premium audio with a branded amplifier) (page 14, General Information). The fuse table of the X53AF junction block assigns fuse F16DL (30 A) to the T3 Audio Amplifier for UQA (page 211, X53AF Body Wiring Harness Junction Block). Ethernet bus 6 connects only the A11 Radio and the T3 Audio Amplifier (page 171, Data Communications). The T3 connectors have no analog audio input from the radio (pages 733 to 735, T3 Audio Amplifier X1, X2 and X3). Ethernet bus 6 is therefore the only audio path from the radio to the amplifier. The test vehicle is a 2024 Silverado 2500 HD LTZ with RPO UQA, the Bose premium audio system with the T3 amplifier (owner-confirmed 2026-12-30).

### EAVB mode -> AudioParameterFramework config

Source: `Y181B:vendor/etc/init/hw/init.bxtp_gm.rc:697-708`; all four files present in `Y181B:vendor/etc/parameter-framework/`. Property set: `persist.vendor.audio.audioConf`.

| Condition | Config file |
|-----------|-------------|
| `on post-fs` (default) | `AudioParameterFramework-tdf8532-no-eavb.xml` |
| `persist.vendor.eavb.mode=m` && `persist.vendor.avb.clock.raw=y` | `AudioParameterFramework-tdf8532-eavb-master-raw.xml` |
| `persist.vendor.eavb.mode=m` && `persist.vendor.avb.clock.raw=n` | `AudioParameterFramework-tdf8532-eavb-master.xml` |
| `persist.vendor.eavb.mode=s` | `AudioParameterFramework-tdf8532-eavb-slave.xml` |

`on post-fs` also sets `persist.vendor.audio.routeConf RouteParameterFramework-tdf8532.xml`.

### SmartX ALSA plugin

```
pcm_type.smartx {
    lib "libasound_module_pcm_smartx.so"
}
```

| File | Content | Evidence |
|------|---------|----------|
| `/vendor/etc/asound.rc` | 255 B; header "ALSA library configuration file for SmartX API test"; `pcm_type.smartx` | `Y181B:vendor/etc/asound.rc` |
| `/vendor/etc/asound.conf` | 11353 B; PCM definitions (`pcm.pcmMedia_p`, ...) | `Y181B:vendor/etc/asound.conf` |
| `/vendor/lib64/libasound_module_pcm_smartx.so` | present | Y181B image |

### I2C

| Source | `/dev/i2c-3` owner / mode |
|--------|---------------------------|
| `Y181B:vendor/etc/init/hw/init.audio.rc:8-9` | `chown audioserver audioserver`, `chmod 0660` |
| `Y181B:vendor/etc/init/vendor.harman.tuner-service.rc:36-42` | comment `# I2C[0] Saturn, I2C[1] TEF Background, I2C[3] Dirana`; `chmod 666 /dev/i2c-3` |
| Runtime listing `evidence/enumeration/Y181/raw/i2c_devices.txt:5` | `audioserver audioserver`, `crw-rw-rw-` (0666) |

`/dev/i2c-3` is the Dirana bus: AM/FM tuner option `i2cTuner12="/dev/i2c-3/38"` (`Y181B:vendor/etc/tuner/dev-tuner-amfm_options.xml:5`); `Y181B:vendor/lib64/libhmdirana3layer.so` opens ``/dev/i2c-%d`` (strings `Audio DSP Error: Could not open file`, `nxp775x I2C write error`, source path `ampcontrolplugin/imp/pf/common/dirana3_interface/systemAPIs/Linux/i2c_access.c`). Kernel codec modules `snd_soc_tdf8532` and `snd_soc_sst_bxt_tdf8532` drive TDF8532 (`apr2026:kernel_modules.txt:14-15`). No config file and no binary string ties this codec to `/dev/i2c-3`.

---

## Audio Focus

Source: `enum0909:dumpsys_audio.txt`.

| Property | Value | Line |
|----------|-------|------|
| External focus policy | registered (`IAudioPolicyCallback`) | :14 |
| Multi Audio Focus | `false` | :29 |
| Focus owner | dynamic (holder at capture: `zeno.gmccpa`) | — |

`com.android.car` (uid 1000, pid 1505) registers the external focus policy: `registerAudioPolicy … u/pid:1000/1505 with config:reg:751690915:ap:0` (`enum0909:dumpsys_audio.txt:337`; `enum0909:processes.txt:214`). The policy `reg:751690915:ap:0` has `is focus policy= true` and `has focus listener= true` (`:242`, `:322-325`).

---

## Unverified

- Total boot order of the services in "Audio Service Init" — needs: boot log with per-service `init: starting service` timestamps.
- AudioFlinger mix period 8.00 ms, latency 24.00 ms, normal frame count 768, 8 fast tracks, standby delay 0 ns — needs: `dumpsys media.audio_flinger` capture.
- FastMixer 48000 Hz, 384 frames, warmup ~40.5 ms, 6 cycles — needs: `dumpsys media.audio_flinger` capture.
- Output statistics (17,405 writes, 0 delayed, 0 underruns, 0 overruns, 13,367,040 frames) and jitter (avg 0.028 ms, sd 0.181 ms, min -1.165 ms, max 1.186 ms) — needs: retained `dumpsys media.audio_flinger` capture.
- `AUDIO_OUTPUT_FLAG_FAST` denied by AudioFlinger for third-party apps; `PERFORMANCE_MODE_LOW_LATENCY` unusable — needs: AudioFlinger log/dump showing the denial.
- Names of Harman `volumeGroup` ids 0-8 (`vendor.gm.audio.control@1.0::VolumeGroupType`) and their mapping to amplifier channels — needs: enum decode from `vendor.gm.audio.control@1.0` / vehicleaudiocontrol binary analysis or log.
- `harman_Preprocessing` active during Siri sessions — needs: runtime log during a Siri session.
- Processed mic channel masks indicate Harman preprocessing at device level — needs: HAL binary analysis.
- HAL performs stereo-to-mono downmix for `bus6_tcp_prompt_in`/`bus12_tcp_mixprompt_in` — needs: HAL binary analysis.
- Flat 0 dB curves mean volume control is performed in the DSP — needs: HAL/amp volume trace.
- SmartX is the ALSA routing layer between PulseAudio and hardware — needs: runtime ALSA PCM open trace.
- The `csm_amp` stream is on the vehicle Bus 6 pair — needs: a retained Bus 6 T1 capture.
- Link speeds I210 1 Gbps, 100BASE-T1 vehicle links 100 Mbps — needs: link-state capture (`ethtool`/dmesg).
- 3596 `avc:` records all `permissive=0` in the Y181B 2026-11-10..12 log set; SELinux mode on Y177 at runtime — needs: retained log set (not in repo `evidence/` or `GM_research/`); live Y177 read.
