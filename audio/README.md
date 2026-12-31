# Audio System Reference

| Item | Value | Evidence |
|------|-------|----------|
| Device | gminfo37 | `evidence/enumeration/Y181/apr2026/raw/all_properties.txt` (`ro.product.device`) |
| Platform | broxton (Intel Apollo Lake) | same (`ro.board.platform`) |
| Android | 12 (API 32) | `Y181B_cleanroom/os/system/build.prop:20-36` |

## Document Index

| Document | Description |
|----------|-------------|
| [audio_subsystem.md](audio_subsystem.md) | AudioFlinger, buses, timing |
| [audio_codecs.md](audio_codecs.md) | Audio codecs |
| [audio_effects.md](audio_effects.md) | Audio effects (Harman preprocessing, NXP bundle) |
| [automotive_audio.md](automotive_audio.md) | AAOS zones, policies, focus |
| [carplay_audio_pipeline.md](carplay_audio_pipeline.md) | CarPlay/AirPlay audio (CINEMO/NME) |
| [intel_audio.md](intel_audio.md) | Intel IAS SmartX + SST |
| [../projection/carplay_vs_android_auto.md](../projection/carplay_vs_android_auto.md) | CarPlay vs Android Auto |

## Quick Reference

### Hardware Summary

| Component | Value | Evidence |
|-----------|-------|----------|
| Audio HAL | `android.hardware.audio@5.0` (Harman custom service) | `Y181B_cleanroom/os/vendor/etc/init/vendor.hardware.audio@5.0-harman-custom-service.rc`; `evidence/enumeration/Y181/apr2026/raw/hal_list.txt:90` |
| Sample rate | 48000 Hz (12 bus output mixPorts; the XML also has one `direct output` source mixPort, 13 `role="source"` total) | `Y181B_cleanroom/os/vendor/etc/audio_policy_configuration.xml`; `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/dumpsys_media_audio_policy.txt:2335-2342` |
| Format | PCM 16-bit | same |
| Channels | Stereo | same |
| ALSA buffer (`pcmMedia_p`) | periodsize 384, periodcount 3 = 1152 frames = 24 ms at 48 kHz (config-derived) | `Y181B_cleanroom/os/vendor/etc/audio_routing_configuration.xml:155-161` |
| Output latency reported by audio policy | 40 ms (output 13); 44 ms (bus2, bus4) | `dumpsys_media_audio_policy.txt:2336` (gm_enum_20260909_225158) |
| CarAudioService output buses | 8 (bus0-bus7) | `evidence/enumeration/Y181/apr2026/raw/car_service.txt:419-513`; `Y181B_cleanroom/os/vendor/etc/car_audio_configuration.xml` |
| Input buses | `AUDIO_DEVICE_IN_BUS` devicePorts: mic_for_vc, bus3_sxm_in, bus4_lvm_in, bus5_tcp_phone_dnlink_in, bus6_tcp_prompt_in, bus7_bt_dnlink_in, bus8_tuner_in, bus9_tcp_phone_emerg_dnlink_in, bus10_tuner_am_in, bus11_lvm_prompt_in, bus12_tcp_mixprompt_in, bus13_dab_in, bus14_rsi_in | `audio_policy_configuration.xml:257-530` |
| Effects | Harman preprocessing + NXP bundle | `Y181B_cleanroom/os/vendor/etc/audio_effects.xml` |
| `Titan` | Harman platform/program name, not a HAL name: kernel config section `Titan Kernel Configurations` with `CONFIG_TITAN_X86_BROXTON_PROGRAM=y`; SELinux types `hal_bluetooth_titan_harman*`; tuner trace config `Mercury/Dirana5/Titan variant` | `evidence/enumeration/Y181/raw/kernel_config.txt:288-290`; `evidence/enumeration/Y181/pulled_files/vendor_sepolicy.cil:800-807`; `Y181B_cleanroom/os/vendor/etc/tuner/platformTunerApp.hbtc:12-14` |

### Audio Bus Overview

CarAudioService buses (`car_audio_configuration.xml`; `car_service.txt:419-513`; usage mapping per `audio_policy_engine_product_strategies.xml`):

| Bus | Purpose | Usage |
|-----|---------|-------|
| bus0_media_out | Media playback | MEDIA, GAME |
| bus1_navigation_out | Navigation | NAV_GUIDANCE |
| bus2_voice_command_out | Voice assistant | ASSISTANT |
| bus3_call_ring_out | Call ringtone | RINGTONE |
| bus4_call_out | Voice calls | VOICE_COMMUNICATION |
| bus5_alarm_out | Alarms | ALARM |
| bus6_notification_out | Notifications | NOTIFICATION |
| bus7_system_sound_out | System sounds | SONIFICATION |

Additional `AUDIO_DEVICE_OUT_BUS` devicePorts have mixPorts and routes. They open as AudioFlinger outputs 77/85/93/101 (patches 9-12). No CarAudioService volume group or context includes them (`audio_policy_configuration.xml:362-398`; `dumpsys_media_audio_policy.txt:2570-2649`; absent from `car_audio_configuration.xml`):

| Bus | devicePort line |
|-----|-----------------|
| bus8_ecall_ring_out | 362 |
| bus11_mix_unduck_out | 374 |
| bus12_audio_cue_out | 386 |
| bus13_high_priority_mutex_out | 398 |

### Audio Codec Support

Source: `gm_enum_20260909_225158/raw/media_player.txt` (decoders lines 10-339, encoders 949-1135). For every audio codec, the values are `software-only: 1` and `hw-accelerated: 0`. The AAC profiles are 2, 5, 29, 23, 39, 20, 42 (xHE-AAC) (`media_player.txt:196-203`).

| Category | Formats |
|----------|---------|
| Decode | AAC, MP3, Opus, Vorbis, FLAC, AMR-NB, AMR-WB, G.711, PCM |
| Encode | AAC, AMR-NB/WB, FLAC, Opus |

### Audio Effects

Source: `Y181B_cleanroom/os/vendor/etc/audio_effects.xml` (15 effects).

| Type | Effects |
|------|---------|
| Preprocessing | AEC, NS, AGC (Harman) |
| Playback | EQ, Bass Boost, Virtualizer, Reverb (NXP) |
| Utility | Downmix, Loudness Enhancer, Visualizer |

### Audio policy state

| Item | Value | Evidence |
|------|-------|----------|
| External focus policy | registered (`IAudioPolicyCallback`) | `gm_enum_20260909_225158/raw/dumpsys_audio.txt:14` |
| Fixed volume | `mUseFixedVolume=true`, `mFixedVolumeDevices=0x1000,0x800,0x200000,0x40000,0x40001` | `dumpsys_audio.txt:224-225` |
| HAL ducking signals | `Use hal ducking signals true` | `evidence/enumeration/Y181/apr2026/raw/car_service.txt:409` |
| Echo reference input | `Echo-Reference Mic` (`AUDIO_DEVICE_IN_ECHO_REFERENCE`), route to `mixport_EchoRef` | `audio_policy_configuration.xml:252,565-566` |
| Mix period | 384 frames / 48 kHz = 8 ms (config-derived, not measured) | `audio_routing_configuration.xml:159` |

## CarPlay / Android Auto

| Aspect | CarPlay | Evidence |
|--------|---------|----------|
| Framework / library | CINEMO/NME, `libNmeAudioAAC.so` (329776 B) | `Y181B_cleanroom/os/system/lib64/libNmeAudioAAC.so` |
| Telephony tuning | `SSE_HF_GM_INFO3_CarPlay*.scd`, `SSE_HF_GM_INFO3_WiFi_CarPlay*.scd` | `Y181B_cleanroom/os/vendor/etc/scd/` |

`/vendor/etc/scd/` also contains `SSE_HF_GM_INFO3_GoogleAutoTelWB.scd`, `SSE_HF_GM_INFO3_BTTelNBTuningSet.scd`, `SSE_HF_GM_INFO3_BTTelWB.scd`.

The observed focus for uid 1010123 (`zeno.gmccpa.av.AacPlayer`) is `USAGE_MEDIA`, `GAIN` (`dumpsys_audio.txt:16,26`).

Android Auto audio (static code, jadx DelayedWKSApp.apk `com.google.android.projection.sink.audio.AudioPlayer`): `MediaCodec.createDecoderByType("audio/mp4a-latm")` decodes the AAC. `new AudioTrack(AudioAttributes.setUsage(audioUsage), …)` plays the PCM audio. The GAL code has no CINEMO reference ([../video/README.md](../video/README.md#android-auto-video-path-static-code)). No evidence root contains a runtime AA session log.

Android Auto telephony (static config): the ECNR scenario `ECNR_SCENARIO_AA_BT_WB` (index 10) loads `SSE_HF_GM_INFO3_GoogleAutoTelWB.scd` at 16000 Hz in both directions (`Y181B_cleanroom/os/vendor/etc/sse.xml:124-135`). The Harman source `SOURCE_VOICE_CALL` (priority `BT_Call`, stream name `AA_VOICE_CALL`) is on the input bus `bus7_bt_dnlink_in` (`Y181B_cleanroom/os/vendor/etc/audioConfigurations.xml:180-195`).

See [carplay_audio_pipeline.md](carplay_audio_pipeline.md).

## Below-HAL Audio Architecture

| Layer | Component | Detail | Evidence |
|-------|-----------|--------|----------|
| HAL | HarmanAudioControl | `android.hardware.audio@5.0`; Dirana3 plugin `libhmdirana3layer.so` (radio-side HAL plugin; not the T3 amplifier DSP, see [automotive_audio.md](automotive_audio.md#t3-amplifier-firmware-sps-calibration-set)) | `Y181B_cleanroom/os/vendor/lib64/libhmdirana3layer.so` strings `Dirana3`, `HarmanAudioControl` |
| Mixing | PulseAudio | combine sink; channel count: see `audio_subsystem.md` | `Y181B_cleanroom/os/vendor/etc/pulse/default.pa` |
| Transport (I2S/TDM) | `pcmHwTDM3TX_p` | 8ch s32le 48 kHz, card `broxtontdf8532` | `default.pa:22`; `asound.conf` |
| Transport (AVB) | `avb_csm_amp` | 6ch s16le | `default.pa:72` (commented in static file); `asound.conf:514-555`; `crossbar.conf:129-131` |
| Transport (AVB) | `avb_csm_tcp` | 1ch s16le | `default.pa:73` (commented in static file); `asound.conf:514-555` |
| Physical (AVB) | T3 Audio Amplifier | Ethernet bus 6 | ALLDATA BBM PDF p.171; [../platform/avb_audio_transport.md](../platform/avb_audio_transport.md) §1, §7 |

AVB stream name tokens (`csm_amp`, `csm_tcp`, `csm_rsi`):

- `csm` = Center Stack Module, the A11 Radio itself (ALLDATA `ALL Diagnostic Trouble Codes ( DTC )/Testing and Inspection/Diagnostic Trouble Code Descriptions/Diagnostic Trouble Code (DTC) List - Vehicle/B1B79 - Cellular, Entertainment, and Navigation/README.md:39` "A11 Radio (Center Stack Module)").
- `tcp` = GM module designator TCP, "Telematics Communication Interface Control Module on Ethernet Bus (TCP)" (`reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/caldefs/GIS641_DiagnosticCalDef_GlobalB.caldef:1027`).
- `rsi` = Rear Seat Infotainment (`caldefs/Global_Info3.caldef:122`; "Rear Audio Control Module on Ethernet Bus (RSI)", `GIS641_DiagnosticCalDef_GlobalB.caldef:1347`).

See [intel_audio.md](intel_audio.md).

## System Properties

Source: `evidence/enumeration/Y181/apr2026/raw/all_properties.txt:4,80,174`.

```properties
audio.safemedia.bypass=true
init.svc.audioserver=running
init.svc.vehicleaudiocontrol=running
```

## Data Sources

| Source | Location |
|--------|----------|
| ADB enumeration (`dumpsys media.audio_policy`, `dumpsys audio`, `dumpsys media.player`) | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/` |
| Vendor configs (`audio_policy_configuration.xml`, `audio_effects.xml`, `scd/*.scd`, `pulse/default.pa`, `audio_routing_configuration.xml`) | `/Volumes/Y181B_cleanroom/os/vendor/etc/` |
| NME libraries (`libNmeAudio*.so`, `libNmeCarPlay.so`) | `/Volumes/Y181B_cleanroom/os/system/lib64/` |
| In-repo enumeration | `evidence/enumeration/Y181/{apr2026,jun2026}/raw/` (`car_service.txt`, `all_properties.txt`; apr2026 `hal_list.txt`) |

No evidence root contains `dumpsys media.audio_flinger` output.

## Unverified

- NXP TDF8532 is a local I2S/TDM 4-ch class-D amplifier-codec. It is used on the base-trim path — needs: board inspection or trim-specific config/firmware evidence.
- T3 amplifier map from the six `csm_amp` AVTP positions to the eight speaker output pairs, and the DSP part number (speaker-level outputs: [automotive_audio.md](automotive_audio.md#physical-amplifier--speaker-output-t3--uqa-bose); DSP presence and `TAS6584`/`TAS6424` driver strings: [automotive_audio.md](automotive_audio.md#t3-amplifier-firmware-sps-calibration-set)) — needs: amplifier teardown or T3 tuning-DB decode.
- CarPlay and Android Auto share the same AudioFlinger bus routing and Harman preprocessing — needs: projection session audio_policy dump.
- Focus types: Navigation and Voice Assistant `GAIN_TRANSIENT_MAY_DUCK`, Phone Call `GAIN_TRANSIENT` — needs: focus log for each source.
- External DSP performs mixing and ducking — needs: HAL/DSP firmware analysis or runtime log.
- The system uses Opus for low-latency VoIP and G.711 for telephony — needs: runtime codec selection log.
- gm_ccpa 2026-11-12 `main` log: 10 `requestAudioFocus` from uid 1010123 (7 `USAGE_ASSISTANT`, 2 `USAGE_VOICE_COMMUNICATION`, 1 `USAGE_MEDIA`); Siri sink `AudioTrack(usage=16)` AAC-ELD 16 kHz mono; mic `VOICE_COMMUNICATION` 16 kHz mono — needs: the 2026-11-12 gmlogger `main` log (not found in GM_research/, in-vehicle/, repo evidence/).
