# CarPlay Audio Pipeline

Scope: stock GM CarPlay path (CINEMO/NME libraries) on gminfo37, Android 12 (API 32), build `W231E-Y181.3.2-SIHM22B-499.3`.

Evidence path abbreviations:

| Abbreviation | Path |
|--------------|------|
| `Y181B:` | `/Volumes/Y181B_cleanroom/os/` |
| `lib64:` | `Y181B:system/lib64/` |

---

## Components

| Layer | Component | Evidence |
|-------|-----------|----------|
| AirPlay receiver / decode config | `libNmeCarPlay.so` (1,060,128 B); classes `NmeCarPlayAudioDecoderConfigAAC`, `NmeCarPlayAudioDecoderConfigAACELD`, `NmeCarPlayAudioDecoderConfigOpus` | `lib64:libNmeCarPlay.so`; strings (4/2/2 hits) |
| NME audio device | `libNmeAudioDevice.so` (AAudio: 81 string hits; SLES: 22) | strings |
| NME renderer | `libNmeAudioRenderer.so` | file present |
| NME core | `libNmeAudio.so` | file present |
| Audio HAL | `audio.primary.broxton.so`, `soundfx/libharmanpreprocessing_gm.so`, `libaudiocontrol_gm.so` | `Y181B:vendor/lib64/` |
| PulseAudio | `module-combine-sink`; sink `alsa_output.avb.csm_amp` | `Y181B:vendor/etc/pulse/default.pa`; `pulse/crossbar.conf:129` |

`audio_subsystem.md` describes AudioFlinger, the bus layout, and the PulseAudio crossbar. `../platform/avb_audio_transport.md` describes the AVB transport and the amplifier.

In `alsa_output.avb.csm_amp`, `csm` means CSM, the Center Stack Module. CSM is the A11 Radio itself and the AVB talker. `amp` is the listener. Evidence: ALLDATA `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/ALL Diagnostic Trouble Codes ( DTC )/Testing and Inspection/Diagnostic Trouble Code Descriptions/Diagnostic Trouble Code (DTC) List - Vehicle/B1B79 - Cellular, Entertainment, and Navigation/README.md:39` ("A11 Radio (Center Stack Module)"). The GMHomeScreen string `updater_11_2_message_csm` reads "CSM Radio ECU Infotainment Licenses" (`GM_research/aaos/gm_aaos/2024_Silverado_ICE/emu/hy/re/GMHomeScreen.jadx/resources/res/values/strings.xml:8231`; `values-tr-rTR/strings.xml:7055` reads "Center Stack Module - CSM").

### NME library sizes

| Library | Bytes |
|---------|-------|
| `libNmeAudio.so` | 332,696 |
| `libNmeAudioAAC.so` | 329,776 |
| `libNmeAudioDevice.so` | 474,712 |
| `libNmeAudioRenderer.so` | 162,840 |
| `libNmeAudioMisc.so` | 47,208 |

---

## Format IDs in libNmeCarPlay.so

Source: `strings lib64:libNmeCarPlay.so`.

| Codec | Format IDs |
|-------|------------|
| AAC-LC | `AAC-LC/44100/2`, `AAC-LC/48000/2` |
| AAC-ELD | `AAC-ELD/16000/1`, `AAC-ELD/24000/1`, `AAC-ELD/44100/1`, `AAC-ELD/44100/2`, `AAC-ELD/48000/1`, `AAC-ELD/48000/2` |
| Opus | `OPUS/16000/1`, `OPUS/24000/1`, `OPUS/48000/1` |
| PCM (16 IDs) | `PCM/{8000,16000,24000,32000,44100,48000}/16/{1,2}`, `PCM/{44100,48000}/24/{1,2}` |

---

## Output Routing

Source: `Y181B:vendor/etc/audio_policy_engine_product_strategies.xml`, `Y181B:vendor/etc/car_audio_configuration.xml`.

| Android usage | Destination bus |
|---------------|-----------------|
| USAGE_MEDIA | bus0_media_out |
| USAGE_ASSISTANCE_NAVIGATION_GUIDANCE | bus1_navigation_out |
| USAGE_ASSISTANT | bus2_voice_command_out |
| USAGE_NOTIFICATION_TELEPHONY_RINGTONE | bus3_call_ring_out |
| USAGE_VOICE_COMMUNICATION | bus4_call_out |
| USAGE_NOTIFICATION | bus6_notification_out |

bus0 mixPort (`Y181B:vendor/etc/audio_policy_configuration.xml`):

```xml
<mixPort name="mixport_bus0_media_out" role="source"
         flags="AUDIO_OUTPUT_FLAG_PRIMARY">
    <profile format="AUDIO_FORMAT_PCM_16_BIT"
             samplingRates="48000"
             channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
</mixPort>
```

---

## Microphone Uplink

### Input devices

Source: `Y181B:vendor/etc/audio_policy_configuration.xml`; address from `evidence/enumeration/Y181/apr2026/raw/car_service.txt:515`.

| Device | Type | Address | Sample rates |
|--------|------|---------|--------------|
| Built-In Mic | BUILTIN_MIC | bottom | 16000, 24000, 48000 Hz |
| Echo-Reference | ECHO_REFERENCE | — | 48000 Hz |
| mic_for_vc | BUS | Voice_Uplink | 8000, 16000, 24000 Hz |
| mic_for_raw | DEFAULT | — | 48000 Hz |

### HAL capture path (static)

Source: `Y181B:vendor/etc/audio_routing_configuration.xml`.

| Audio source on `AUDIO_DEVICE_IN_BUILTIN_MIC` | `ecnrcase` | Path | Lines |
|---|---|---|---|
| `AUDIO_SOURCE_VOICE_COMMUNICATION` | PhoneCall_Uplink | `Voice_Uplink`: `pcmMicRefIn_VC_c` → `connect_vc_ul` → `sse_vc_ul` (`/vendor/lib64/libaudioprocessingplugin-sse.so`, 24000 Hz, 4 ch) → stream | 139-145, 1202-1208, 765-778 |
| `AUDIO_SOURCE_VOICE_RECOGNITION` | Projection_VR_Uplink | `GMVT_VR_Uplink_16k` / `_24k` / `_48k`: `pcmIntVRUL_*_c` → stream `GMVT_VR_Uplink` | 118-138, 1181-1195 |

### Encoder / transmit symbols (libNmeCarPlay.so)

`NmeCarPlayAudioEncoderConfigAACELD`, `NmeCarPlayAudioEncoderConfigOpus`, `NmeEncodeOpus`, `_AirPlayReceiver_SendAudio`.

### Session input-mode strings (libNmeCarPlay.so)

| String |
|--------|
| `OnSessionSetInputMode(%s)`, `OnSessionSetInputMode() callback enter` |
| `Set HIDInputMode` (log text; no `SetHIDInputMode` symbol) |
| `InitAudioCapture()`, `InitAudioCapture() done`, `InitAudioCapture cannot access options` |

---

## Jitter Buffer and Latency Strings (libNmeCarPlay.so)

```
"%s RTPJitterBuffer %3d ms (+) ts %u seq %u"
"%s RTPJitterBuffer %3d ms (-)"
"Jitter Buffer Discard Excess, prevSize=%d(%dms) newSize=%d(%dms)"
"Audio Latency Offset %u, Sender %d, Relative %d"
"Device period %dms is bigger than required latency %dms"
```

- Log rate string: `AirPlayJitterBuffer:rate=3;1000`
- Parameter names: `inputLatencyMicros`, `outputLatencyMicros`, `audioLatencyMs`

---

## Decoder and Resampler Symbols

| Symbol | Library |
|--------|---------|
| `NmeCreateCodecAAC` | `libNmeAudioAAC.so` |
| `SetPrimaryConfig` | `libNmeAudioAAC.so` |
| `NmeResample` (23 hits) | `libNmeAudioDevice.so` |

---

## Effects

Source: `Y181B:vendor/etc/audio_effects.xml`.

| Effect | UUID | Library |
|--------|------|---------|
| AEC | `0f8d0d2a-59e5-45fe-b6e4-248c8a799109` | pre_processing (`libharmanpreprocessing_gm.so`) |
| NS | `1d97bb0b-9e2f-4403-9ae3-58c2554306f8` | pre_processing |
| AGC | `0dd49521-8c59-40b1-b403-e08d5f01875e` | pre_processing |

```xml
<preprocess>
    <stream type="voice_communication">
        <apply effect="aec"/>
        <apply effect="ns"/>
    </stream>
    <stream type="voice_recognition">
        <apply effect="aec"/>
        <apply effect="ns"/>
    </stream>
</preprocess>
```

The declared output effects are Bass Boost, Virtualizer, Equalizer, and Volume (library `bundle`), and Environmental/Preset Reverb (library `reverb`). `audio_subsystem.md` § Audio Effects lists the UUIDs.

---

## CarPlay SCD Files

The CarPlay set has 12 of the 21 files in `Y181B:vendor/etc/scd/` (full list: `audio_subsystem.md` § Harman SSE tuning files).

ECNR scenarios (`Y181B:vendor/etc/sse.xml:4-39,88-123`; first file `DirectionType` 0, second `DirectionType` 1 at 48000 Hz): `ECNR_SCENARIO_CARPLAY_WB` 16000 Hz, `ECNR_SCENARIO_CARPLAY_NB` 8000 Hz, `ECNR_SCENARIO_CARPLAY_FT` 24000 Hz, `ECNR_SCENARIO_CARPLAY_WIFI_WB` 16000 Hz, `ECNR_SCENARIO_CARPLAY_WIFI_NB` 8000 Hz, `ECNR_SCENARIO_CARPLAY_WIFI_FT` 24000 Hz.

| File |
|------|
| `SSE_HF_GM_INFO3_CarPlayTelNB.scd` |
| `SSE_HF_GM_INFO3_CarPlayTelNB_48khz_DL.scd` |
| `SSE_HF_GM_INFO3_CarPlayTelWB.scd` |
| `SSE_HF_GM_INFO3_CarPlayTelWB_48khz_DL.scd` |
| `SSE_HF_GM_INFO3_CarPlayFT_SWB.scd` |
| `SSE_HF_GM_INFO3_CarPlayFT_SWB_48khz_DL.scd` |
| `SSE_HF_GM_INFO3_WiFi_CarPlayTelNB.scd` |
| `SSE_HF_GM_INFO3_WiFi_CarPlayTelNB_48khz_DL.scd` |
| `SSE_HF_GM_INFO3_WiFi_CarPlayTelWB.scd` |
| `SSE_HF_GM_INFO3_WiFi_CarPlayTelWB_48khz_DL.scd` |
| `SSE_HF_GM_INFO3_WiFi_CarPlayTelSWB.scd` |
| `SSE_HF_GM_INFO3_WiFi_CarPlayFT_SWB_48khz_DL.scd` |

---

## PulseAudio / AVB

### pulseaudio.rc

The service is defined in `Y181B:vendor/etc/init/pulseaudio.rc`. It starts from `Y181B:vendor/etc/init/hw/init.audio.rc:40-45` after `init.svc.vendor.avbstreamhandler running`, `vendor.avb.streamhandler.ready true`, `vendor.pulseaudio-fs-prepared 1`.

```rc
service vendor.pulseaudio /vendor/bin/pulseaudio
    class hal
    user audioserver
    group system audio
    ioprio rt 7
    capabilities SYS_NICE
    disabled
```

### avb_streamhandler_app process

`evidence/enumeration/Y181/raw/processes.txt:103`: user `audioserver`, PID 337, RSS 11560 kB (other captures: PID 338/339/342).

### Crossbar log

`evidence/enumeration/Y181/raw/logcat.txt:69-72` (12-20 08:16:31.564, pid 497):

```
pulseaudio: [combine] module-combine-sink.c: debug: current 9 streams into crossbar 8,dumping state=0.
pulseaudio: [combine] module-combine-sink.c: stream[8:pcmChime_p] Channel start 6 Channels 2.
pulseaudio: [combine] module-combine-sink.c: channel [6] RMS [0.00] samples [384000] in past 8 seconds
pulseaudio: [combine] module-combine-sink.c: channel [7] RMS [0.00] samples [384000] in past 8 seconds
```

---

## Error Strings

### libNmeCarPlay.so

```
"configure() of decoder failed"
"OnAudioFrame() could not create resampler"
"OnAudioFrame() could not write to resampler"
"nme_carplay_audio_prepare() wrong bit count"
"nme_carplay_audio_prepare() wrong format flags"
"nme_carplay_audio_prepare() wrong packet count"
"Start(): Failed to init capture: %e"
"InitAudioCapture Create device failed: %e"
"### Alt audio start failed: %#m"
"### Main audio start failed: %#m"
"### General audio setup failed: %#m"
```

### libNmeAudio.so

```
"DeliverPCM() - drop %zu samples (before range)"
"DeliverPCM() - drop %zu samples (after range)"
"ReceivePCM() -> large gap %T at %T"
"ReceivePCM() -> large overlap %T at %T"
"ReceivePCM() -> small gap %T at %T"
"ReceivePCM() - drop S/PDIF frame"
```

### libNmeAudioRenderer.so

```
"OnTimerCheckDriftPCM(), time: %T s, drift: %T ms
    (playback %s of stream clock), ival: %.0f ppm,
    qval: %.3f ms, adjust: %d ppm %s"
```

---

## Configuration Option Names

Source: `grep -a` over `lib64:libNme*.so`.

| Option | Libraries containing the string |
|--------|---------------------------------|
| `audio_delay_ms` | libNmeAudio, libNmeAudioRenderer |
| `audio_jitter_threshold_ms` | libNmeAudio |
| `audio_error_fadein_ms` | libNmeAudio |
| `audio_error_fadeout_ms` | libNmeAudio |
| `audio_device_buffer_ms` | libNmeAudioDevice, libNmeCarPlay, libNmeAudioRenderer |
| `audio_device_period_ms` | libNmeAudioDevice, libNmeCarPlay, libNmeAudioRenderer |
| `audio_capture_device_buffer_ms` | libNmeAudioDevice |
| `audio_capture_device_period_ms` | libNmeAudioDevice |
| `audio_renderer_buffer_ms` | libNmeAudioRenderer |
| `audio_http_prefetch_buffer_ms` | libNmeAudioRenderer |
| `buffer_livestream_prebuffer_ms` | libNmeAudioRenderer |
| `buffer_low_latency_prebuffer_ms` | libNmeAudioRenderer, libNmeIAP |

---

## Volume Ramp Strings (libNmeCarPlay.so)

`"Ducking audio to %f within %f seconds"`, `OnAudioRampVolume`.

---

## Audio Dump

| Item | Value | Evidence |
|------|-------|----------|
| Dump filename format | `AsyncAAudioSink_%lld_%uhz_%uchannels_%ubits.dump` | strings `lib64:libNmeAudioDevice.so` (0 hits in libNmeCarPlay.so) |
| Dump error string | `Failed to open %s (%e) for audio dumping` | strings `lib64:libNmeCarPlay.so` |
| Trigger | `setprop vendor.audiodump.status start` -> service `audio_dump` `/vendor/bin/Onekey_audio_dump.sh 30` | `Y181B:vendor/etc/init/hw/init.audio.rc:50-57` |

---

## Related Documentation

- [audio_subsystem.md](audio_subsystem.md)
- [audio_codecs.md](audio_codecs.md)
- [audio_effects.md](audio_effects.md)
- [automotive_audio.md](automotive_audio.md)
- [../video/carplay_video_pipeline.md](../video/carplay_video_pipeline.md)
- [../video/cinemo_nme_framework.md](../video/cinemo_nme_framework.md)

---

## Unverified

- Codec-to-use mapping (AAC-LC = media, AAC-ELD = telephony/FaceTime, Opus = Siri; per-format use cases) on the stock NME path — needs: runtime log of a stock CarPlay session showing negotiated formats per stream type.
- Codec the stock NME path negotiates for Siri on this radio — needs: stock CarPlay session log.
- gm_ccpa session measurements (media AAC-LC 48 kHz stereo via `c2.android.aac.decoder`; AudioTrack buffer 144000 B requested, 36000 frames granted, `getMinBufferSize` 6160 B; Siri AAC-ELD 16 kHz mono usage=16; 10 `requestAudioFocus` calls from uid 1010123 (7 ASSISTANT, 2 VOICE_COMMUNICATION, 1 MEDIA); mic `VOICE_COMMUNICATION 16000Hz 1ch, 640B/chunk`; `[aac]` underrun counts) — needs: the gmlogger `main` log of that session (not found under `in-vehicle/`, `GM_research/`, repo `evidence/`; `GM_research/.../gmccpa_probe_20260909_225421/logcat_main.txt` contains only the AacPlayer focus-holder line).
- Third-party CarPlay-adapter stream identifiers (media `type 102` / `audioFormat 8388608`; Siri `aot=39` 16 kHz mono 480 frames/packet) — needs: adapter session log.
- Priority column (Normal/High/Urgent/Critical) per CarPlay audio type — needs: focus/ducking config or log.
- Duck levels (eCall mutes all; call -24 dB; nav -12 dB; assistant -12 dB; notification -6 dB on media) — needs: amp/HAL ducking config or measured capture.
- System latency budget (jitter buffer 20-50 ms, decoder 5-10 ms, AudioFlinger 8 ms, HAL 8 ms, PulseAudio/AVB 2-5 ms, DSP 5-10 ms, total ~50-90 ms) — needs: end-to-end latency measurement.
- The external amplifier performs per-bus mixing, ducking, EQ, fading, and speaker routing; T3 DSP part number (DSP presence proven: [automotive_audio.md](automotive_audio.md#t3-amplifier-firmware-sps-calibration-set)) — needs: amp tuning-DB decode or capture.
- Audio source and device `libNmeCarPlay.so` opens for capture; AEC/NS/AGC stages active inside `sse_vc_ul`; encoder order up to AirPlay RTP; mic array processing — needs: HAL/NME runtime trace.
- NME decode call sequence beyond `NmeCreateCodecAAC`/`SetPrimaryConfig` (`Initialize`, `Write`, `ConsumePTS`, `NormalizeBuffer`, `DeliverPCM` order) — needs: disassembly of `libNmeAudioAAC.so`/`libNmeAudio.so`.
- `NmeResample` converts any input rate to 48 kHz — needs: disassembly or runtime log.
- AVB output to amplifier is PTP-synchronized for the CarPlay path — needs: gPTP/AVTP capture during CarPlay playback.
