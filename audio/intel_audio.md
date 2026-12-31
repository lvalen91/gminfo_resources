# Intel Audio Subsystem

Scope: Intel audio HAL, IAS SmartX libraries, SST kernel modules, parameter-framework and ALSA config on gminfo37 (broxton), Y181B system image `W231E-Y181.3.2-SIHM22B-499.3`.

`Y181B:` is the prefix for `/Volumes/Y181B_cleanroom/os/`.

---

## Library Inventory

The sizes come from `ls -l` in the Y181B image.

### Audio HAL (`/vendor/lib64/hw/`)

| Library | Bytes |
|---------|-------|
| `audio.primary.broxton.so` | 335,440 |
| `audio.primary.default.so` | 10,128 |
| `audio.usb.default.so` | 29,232 |
| `audio.r_submix.default.so` | 26,120 |

### IAS libraries

| Library | Path | Bytes |
|---------|------|-------|
| `libias-audio-smartx.so` | `/vendor/lib64/` | 2,315,128 |
| `libias-audio-common.so` | `/vendor/lib64/` | 655,736 |
| `libias-audio-modules.so` | `/vendor/lib64/audio/plugin/` | 498,696 |
| `libias-media_transport-avb_streamhandler.so` | `/vendor/lib64/` | 1,473,192 |
| `libias-core_libraries-foundation.so` | `/vendor/lib64/` | 136,936 |
| `libias-core_libraries-base.so` | `/vendor/lib64/` | 11,520 |
| `libias-core_libraries-btm.so` | `/vendor/lib64/` | 7,824 |
| `libias-core_libraries-test_support.so` | `/vendor/lib64/` | 427,272 |
| `libias-android-pthread.so` | `/vendor/lib64/` | 6,392 |
| `libias-monitoring_and_lifecycle-watchdog_common_api-stub.so` | `/vendor/lib64/` | 19,736 |

### Route manager / HAL support (`/vendor/lib64/`)

| Library | Bytes |
|---------|-------|
| `libaudioroutemanager.so` | 404,952 |
| `libaudiohal_parameters.so` | 152,536 |
| `libaudiofallback.so` | 19,976 |

### Harman libraries present (`/vendor/lib64/`)

`libharmanaudiocontrol.so`, `libharmanaudiorouter.so`, `libaudioprocessingplugin-sse.so`, `soundfx/libharmanpreprocessing_gm.so`.

---

## Kernel Modules (SST)

Path prefix: `Y181B:vendor/lib/modules/4.19.305-240125T145315Z-gf1edde901aa7/kernel/sound/soc/intel/`.

| Module | Subdirectory |
|--------|--------------|
| `snd-soc-sst_bxt_tdf8532.ko` | `boards/` |
| `snd-soc-sst-dsp.ko` | `common/` |
| `snd-soc-sst-ipc.ko` | `common/` |
| `snd-soc-skl.ko` | `skylake/` |
| `snd-soc-skl-ipc.ko` | `skylake/` |

### Load order

`Y181B:vendor/bin/load_modules.sh:62-74` (`load_audio_modules`, run in background):

```
insmod snd-soc-acpi.ko
insmod snd-hda-core.ko
insmod snd-hda-ext-core.ko
insmod snd-soc-sst-match.ko
insmod snd-soc-sst-acpi.ko
insmod snd-soc-sst-dsp.ko
insmod snd-soc-sst-ipc.ko
insmod snd-soc-skl-ipc.ko
insmod snd-soc-skl.ko
insmod snd-soc-tdf8532.ko
insmod snd-soc-sst_bxt_tdf8532.ko
setprop vendor.modules.audio.ready true
```

The kernel loads `snd_soc_sst_bxt_tdf8532` and `snd_soc_tdf8532` at runtime (`evidence/enumeration/Y181/apr2026/raw/kernel_modules.txt:14-15`). The kernel config sets `CONFIG_SND_SOC_TDF8532=m` and `CONFIG_SND_SOC_INTEL_BXT_TDF8532_MACH=m` (`evidence/enumeration/Y181/raw/kernel_config.txt:4041,4138`). `/dev/i2c-3` is the Dirana bus (`Y181B:vendor/etc/init/vendor.harman.tuner-service.rc:36`). It is not a TDF8532 control node. See [audio_subsystem.md](audio_subsystem.md#i2c).

---

## Stack Layers

| Layer | Component | Evidence |
|-------|-----------|----------|
| Policy / mixer | AudioFlinger, AudioPolicyService; 8 CarAudioService buses bus0-bus7 | `audio_subsystem.md` |
| HAL | `audio.primary.broxton.so` (namespace `intel_audio`) | symbols below |
| SmartX | `libias-audio-smartx.so` (namespace `IasAudio`), `libias-audio-modules.so` | symbols below |
| PulseAudio | `pcm.*` devices `type pulse` | `Y181B:vendor/etc/asound.conf` |
| AVB | `libias-media_transport-avb_streamhandler.so` | file present; `../platform/avb_audio_transport.md` |
| Kernel | SST modules; ALSA card `broxtontdf8532`, default rate 48000 | `asound.conf:4-9`; `SstSubsystem-tdf8532.xml` `Mapping="Card:broxtontdf8532"` |

---

## IAS SmartX Symbols (libias-audio-smartx.so)

The names come from exported mangled symbols. The return types and the parameter types that the mangling does not encode are not established.

| Class | Members |
|-------|---------|
| `IasAudio::IasSmartX` | `create`, `destroy`, `init`, `setup`, `start`, `stop`, `processing`, `routing`, `debug`, `getNextEvent`, `getVersion`, `getMajor`, `getMinor`, `getPatch`, `isAtLeast`, `hasFeature`, `mNumberInstances`; ctor `C1Ev`/`C2Ev` |
| `IasAudio::IasSmartXPriv` | ctor |
| `IasAudio::IasSmartXClient` | ctor `(std::shared_ptr<IasAudioDeviceParams>)` |
| `IasAudio::IasAudioLogging` | `registerDltContext`, `addDltContextItem` (also in `libias-audio-common.so`) |

---

## Intel Audio HAL Symbols (audio.primary.broxton.so)

The names are demangled from exported symbols.

| Class | Members |
|-------|---------|
| `intel_audio::Parameters` | `gKeyDevices`, `gKeyMicMute`, `gKeyUseCases`, `gKeyLpalDevice`, `gKeyAndroidMode`, `gKeyVoipBandType`, `gkeyHmiBusVolume`, `gkeyNaviBusVolume`, `gkeyMediaBusVolume`, `gKeyDeviceAddresses`, `gKeyPreProcRequested`, `gKeyFlags`, `gkeyAlwaysListeningRoute{,On,Off}`, `gkeyContextAwarenessRoute{On,Off,Status}` |
| `intel_audio::Device` | `setMicMute(bool)`, `setParameters(const std::string&)`, `getMicrophones(std::vector<audio_microphone_characteristic_t>*)`, `getPatchUnsafe(const int&)`, `onPortAttached(const int&, const int&)`, `sGlobalLock` |
| `intel_audio::SampleSpec` | ctor `(unsigned, unsigned, unsigned, const std::vector<ChannelsPolicy>&)`, `setChannelsPolicy`, `setSampleSpecItem`, `isSampleSpecItemEqual` |
| `intel_audio::KeyValuePairs` | ctor `(const std::string&)`, `add`, `addLiteral(const std::string&, const std::string&)`, `remove`, `toString()`, `mPairDelimiter`, `mPairAssociator` |
| `intel_audio::CompressedStreamOut` | ctor `(Device*, int, unsigned, audio_devices_t, const std::string&)`, `setParameters`, `set(audio_config&)`, `standby()` |
| `intel_audio::Patch` | ctor `(int, PatchInterface*)`, `addPort(Port&)`, `addPorts(size_t, const audio_port_config*)`, `addPorts(size_t, const audio_port_config*, size_t, const audio_port_config*)`, `release(bool)`, `nextUniqueHandle()`, `getPatchInterface()` |
| `intel_audio::RouteManagerInstance` | `getStreamInterface()` |
| `intel_audio::AudioUtils` | `convertSrcToDstInBytes`, `convertSrcToDstInFrames` |

---

## Parameter Framework

### SstSubsystem-tdf8532.xml (abridged)

Source: `Y181B:vendor/etc/parameter-framework/Structure/Audio/SstSubsystem-tdf8532.xml:19-63`.

```xml
<Subsystem Name="sst" Type="ALSA_CUSTOM" Mapping="Card:broxtontdf8532">
    <ComponentLibrary>
        <ComponentType Name="BtHfpBandType">
            <EnumParameter Name="mode" Size="8">
                <ValuePair Literal="narrow-band" Numerical="0"/>
                <ValuePair Literal="wide-band" Numerical="1"/>
            </EnumParameter>
        </ComponentType>
        <ComponentType Name="MainMixerMatrix">
            <BooleanParameter Name="ihf_switch" Mapping="Control:'Speaker Switch'"/>
            <Component Name="bt_hfp_in" Type="BtHfpBandType"/>
            <Component Name="bt_hfp_out" Type="BtHfpBandType"/>
            <IntegerParameter Name="mic_volume" Min="0" Max="1440" ArrayLength="2"/>
            <IntegerParameter Name="voice_volume" Min="0" Max="1440"/>
        </ComponentType>
    </ComponentLibrary>
</Subsystem>
```

### SmartXSubsystem-eavb-master.xml

Source: `Y181B:vendor/etc/parameter-framework/Structure/Audio/SmartXSubsystem-eavb-master.xml` (Subsystem `Name="smartx" Type="SMARTX"`).

| Line | xi:include |
|------|------------|
| 7 | `eAVB/SmartX/SmartXSubsystem-Definitions.xml` |
| 8 | `eAVB/SmartX/AudioSourceDevicesLibrary-eavb-master.xml` |
| 9 | `eAVB/SmartX/AudioSinkDevicesLibrary-eavb-master.xml` |
| 10 | `eAVB/SmartX/ModulesLibrary.xml` |
| 11 | `eAVB/SmartX/PipelineLibrary-amp.xml` |
| 12 | `eAVB/SmartX/RoutingZonesLibrary-eavb-master.xml` |
| 13 | `eAVB/Common/LocalAudioStreams-eavb-master.xml` |

| Line | InstanceDefinition component | Type |
|------|------------------------------|------|
| 17 | audio_ports | RoutingZoneAudioPorts |
| 18 | audio_sink_ports | AudioSinkPorts |
| 19 | audio_source_ports | AudioSourcePorts |
| 20 | audio_pins | AudioPins |
| 21 | audio_source_devices | AudioSourceDevices |
| 22 | audio_sink_devices | AudioSinkDevices |
| 23 | avb_audio_source_devices | LocalAudioStreamsFromNetwork |
| 24 | avb_audio_sink_devices | LocalAudioStreamsToNetwork |
| 25 | pipelines | Pipelines |
| 26 | audio_processing_modules | AudioProcessingModules |
| 27 | audio_processing_in_place_modules | AudioProcessingInPlaceModules |
| 28 | inner_pipeline_links | InnerPipelineLinks |
| 29 | routing_zones | RoutingZones |
| 30 | derived_routing_zones | DerivedRoutingZones |

---

## ALSA Configuration (asound.conf)

Source: `Y181B:vendor/etc/asound.conf:4-103`.

```
pcm.!default {
    type hw
    card broxtontdf8532
    device 0
    rate 48000
}
```

| PCM | type | device |
|-----|------|--------|
| `pcmMedia_p` | pulse | combined |
| `pcmCommNotify_p` | pulse | combined |
| `pcmNavi_p` | pulse | combined |
| `pcmDnlnk_pro_p` | pulse | combined |
| `pcmIntPhnDL_8k_p` | pulse | bridge_8k_1 |
| `pcmIntPhnDL_16k_p` | pulse | bridge_16k_1 |
| `pcmIntPhnDL_24k_p` | pulse | bridge_24k_1 |
| `pcmPhn_ul_pro_8k_p` | pulse | bridge_8k_2 |
| `pcmPhn_ul_pro_16k_p` | pulse | bridge_16k_2 |
| `pcmPhn_ul_pro_24k_p` | pulse | bridge_24k_2 |
| `pcmEcall_p` | pulse | combined |
| `pcmCue_p` | pulse | combined |
| `pcmTTS_p` | pulse | combined |
| `pcmRingtone_p` | pulse | combined |

`pcmBTcall_dl_pro_p` is also defined in `asound.conf`.

---

## Input Bus

| Port | Type / address | Rates | Evidence |
|------|----------------|-------|----------|
| mic_for_vc | BUS, `Voice_Uplink` | 8000-24000 Hz | `Y181B:vendor/etc/audio_policy_configuration.xml` |

For other input ports, see `audio_subsystem.md` § Input Audio Devices.

---

## Unverified

- IAS SmartX is not reachable by third-party apps (below the HAL) — needs: SELinux/service-access analysis of the SmartX client interfaces.
- "IAS" = "Intelligent Audio Subsystem"; "SSE" expansion — needs: string or document citation.
- TDF8532 is a 4-channel class-D amplifier-codec. The I2C bus number of the TDF8532 codec is unverified — needs: NXP TDF8532 datasheet citation (document, section); kernel ACPI table or `dmesg` probe line.
- The local TDF8532 path is the U95/UQF output path. The test vehicle has RPO UQA ([audio_subsystem.md](audio_subsystem.md)). This path does not drive its speakers — needs: trim-specific firmware or calibration evidence.
- Per-bus use by CarPlay and Android Auto (bus0-bus4, bus6 yes; bus5, bus7 no) — needs: CarPlay/AA session logs with usage per stream.
- Stock CarPlay audio path AirPlay -> `libNmeCarPlay.so` -> `libNmeAudioAAC.so` -> AudioFlinger -> Intel HAL -> SmartX -> PulseAudio -> AVB -> amp — needs: runtime trace of a stock CarPlay session.
- Microphone path Intel SST -> Harman AEC/NS/AGC -> Intel HAL -> AudioFlinger -> `libNmeCarPlay.so` -> AirPlay — needs: runtime trace.
- Android Auto audio path below `AudioTrack` (AudioFlinger -> HAL -> SmartX -> PulseAudio -> AVB) — needs: AA session log. (App side: MediaCodec AAC + `AudioTrack`, no CINEMO: [README.md](README.md#carplay--android-auto).)
- gm_ccpa plays through `c2.android.aac.decoder` -> AudioTrack -> AudioFlinger (2026-11-12 `main` log) — needs: the retained `main` log of that session.
- Intel IAS SmartX has no public API documentation. The Intel Media SDK comparison (public API, 1.4 MB PDF, GitHub) is not firmware-derived — needs: citation of the public sources.
- Ordering of the SmartX layer relative to PulseAudio in the playback path — needs: runtime trace of PCM opens.
