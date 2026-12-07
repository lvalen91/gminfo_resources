# Audio Effects Specifications

Device gminfo37, Android 12 (API 32).

Sources:
- `FX` = `/Volumes/Y181B_cleanroom/os/vendor/etc/audio_effects.xml`
- `SFX` = `/Volumes/Y181B_cleanroom/os/vendor/lib64/soundfx/`

## Effect Libraries

### Loaded Libraries

Source: `FX:18-24`; all files present in `SFX`.

| Library Name | Path | Description |
|--------------|------|-------------|
| pre_processing | `/vendor/lib64/soundfx/libharmanpreprocessing_gm.so` | Harman preprocessing (string `Harman Audio Preprocessing Library`) |
| bundle | `/vendor/lib64/soundfx/libbundlewrapper.so` | NXP effects bundle |
| reverb | `/vendor/lib64/soundfx/libreverbwrapper.so` | NXP reverb |
| visualizer | `/vendor/lib64/soundfx/libvisualizer.so` | AOSP visualizer |
| downmix | `/vendor/lib64/soundfx/libdownmix.so` | AOSP multichannel downmix |
| loudness_enhancer | `/vendor/lib64/soundfx/libldnhncr.so` | AOSP loudness enhancer |
| dynamics_processing | `/vendor/lib64/soundfx/libdynproc.so` | AOSP dynamics processing |

`libharmanpreprocessing_gm.so` exists only in `/vendor/lib64/soundfx/` (not `/vendor/lib/soundfx/`).

### Present in `SFX`, not referenced by active `FX` entries

| Library |
|---------|
| libaudiopreprocessing.so |
| libeffectproxy.so |
| libhapticgenerator.so |
| liblpepreprocessing.so |

## Preprocessing Effects (Input)

Implementation UUIDs: `FX:63-65`. Names and vendor string: `strings SFX/libharmanpreprocessing_gm.so` (`Harman Audio effects`, `Noise Suppression`, `Acoustic Echo Canceler`, `Automatic Gain Control`).

| Effect | Name | Vendor string | UUID |
|--------|------|---------------|------|
| ns | Noise Suppression | Harman Audio effects | 1d97bb0b-9e2f-4403-9ae3-58c2554306f8 |
| aec | Acoustic Echo Canceler | Harman Audio effects | 0f8d0d2a-59e5-45fe-b6e4-248c8a799109 |
| agc | Automatic Gain Control | Harman Audio effects | 0dd49521-8c59-40b1-b403-e08d5f01875e |

### Preprocessing Configuration

Source: `FX:84-93`.

| Stream Type | Applied Effects |
|-------------|-----------------|
| voice_communication | AEC, NS |
| voice_recognition | AEC, NS |

Only `voice_communication` and `voice_recognition` have `<preprocess>` `<stream>` entries;
no `<stream>` entry exists for `mic` or `camcorder`. AGC is not in any `<preprocess>` stream entry.

## Post-Processing Effects (Output)

Implementation UUIDs: `FX:51-62`. Names and vendor strings: `strings` of the library in `SFX`.

| Effect | Name | Vendor string | Library | UUID |
|--------|------|---------------|---------|------|
| bassboost | Dynamic Bass Boost | NXP Software Ltd. | libbundlewrapper.so | 8631f300-72e2-11df-b57e-0002a5d5c51b |
| virtualizer | Virtualizer | NXP Software Ltd. | libbundlewrapper.so | 1d4033c0-8557-11df-9f2d-0002a5d5c51b |
| equalizer | Equalizer | NXP Software Ltd. | libbundlewrapper.so | ce772f20-847d-11df-bb17-0002a5d5c51b |
| volume | Volume | NXP Software Ltd. | libbundlewrapper.so | 119341a0-8469-11df-81f9-0002a5d5c51b |
| reverb_pre_ins | Insert Preset Reverb | NXP Software Ltd. | libreverbwrapper.so | 172cdf00-a3bc-11df-a72f-0002a5d5c51b |
| reverb_pre_aux | Auxiliary Preset Reverb | NXP Software Ltd. | libreverbwrapper.so | f29a1400-a3bb-11df-8ddc-0002a5d5c51b |
| reverb_env_ins | Insert Environmental Reverb | NXP Software Ltd. | libreverbwrapper.so | c7a511a0-a3bb-11df-860e-0002a5d5c51b |
| reverb_env_aux | Auxiliary Environmental Reverb | NXP Software Ltd. | libreverbwrapper.so | 4a387fc0-8ab3-11df-8bad-0002a5d5c51b |
| downmix | Multichannel Downmix To Stereo | The Android Open Source Project | libdownmix.so | 93f04452-e4fe-41cc-91f9-e475b6d1d69f |
| visualizer | Visualizer | The Android Open Source Project | libvisualizer.so | d069d9e0-8329-11df-9168-0002a5d5c51b |
| loudness_enhancer | Loudness Enhancer | The Android Open Source Project | libldnhncr.so | fa415329-2034-4bea-b5dc-5b381c8d1e2c |
| dynamics_processing | Dynamics Processing | The Android Open Source Project | libdynproc.so | e0e6539b-1781-7261-676f-6d7573696340 |

## Unverified

Effect descriptor values below (type UUID, API version, flags) are not in device config; source would be `dumpsys media.audio_flinger` effect list (not retained on any evidence root).

- ns: type 58b4b260-8e06-11e0-aa8e-0002a5d5c51b, API 2.0, flags 0x00020203 — needs: dumpsys media.audio_flinger effect descriptor.
- aec: type 7b491460-8d4d-11e0-bd61-0002a5d5c51b, API 2.0, flags 0x00020203 — needs: dumpsys media.audio_flinger effect descriptor.
- agc: type 0a8abfe0-654c-11e0-ba26-0002a5d5c51b, API 2.0, flags 0x00020203 — needs: dumpsys media.audio_flinger effect descriptor.
- bassboost: type 0634f220-ddd4-11db-a0fc-0002a5d5c51b, API 2.0, flags 0x00000248 — needs: dumpsys media.audio_flinger effect descriptor.
- virtualizer: type 37cc2c00-dddd-11db-8577-0002a5d5c51b, API 2.0, flags 0x00000250 — needs: dumpsys media.audio_flinger effect descriptor.
- equalizer: type 0bed4300-ddd6-11db-8f34-0002a5d5c51b, API 2.0, flags 0x00000048 — needs: dumpsys media.audio_flinger effect descriptor.
- volume: type 09e8ede0-ddde-11db-b4f6-0002a5d5c51b, API 2.0, flags 0x00000050 — needs: dumpsys media.audio_flinger effect descriptor.
- reverb_pre_ins: type 47382d60-ddd8-11db-bf3a-0002a5d5c51b, API 2.0, flags 0x00000048 — needs: dumpsys media.audio_flinger effect descriptor.
- reverb_pre_aux: type 47382d60-ddd8-11db-bf3a-0002a5d5c51b, API 2.0, flags 0x00000001 — needs: dumpsys media.audio_flinger effect descriptor.
- reverb_env_ins: type c2e5d5f0-94bd-4763-9cac-4e234d06839e, API 2.0, flags 0x00000048 — needs: dumpsys media.audio_flinger effect descriptor.
- reverb_env_aux: type c2e5d5f0-94bd-4763-9cac-4e234d06839e, API 2.0, flags 0x00000001 — needs: dumpsys media.audio_flinger effect descriptor.
- downmix: type 381e49cc-a858-4aa2-87f6-e8388e7601b2, API 2.0, flags 0x00000008 — needs: dumpsys media.audio_flinger effect descriptor.
- visualizer: type e46b26a0-dddd-11db-8afd-0002a5d5c51b, API 2.0, flags 0x00000008 — needs: dumpsys media.audio_flinger effect descriptor.
- loudness_enhancer: type fe3199be-aed0-413f-87bb-11260eb63cf1, API 2.0, flags 0x00000008 — needs: dumpsys media.audio_flinger effect descriptor.
- dynamics_processing: type 7261676f-6d75-7369-6364-28e2fd3ac39e, API 2.0, flags 0x00000050 — needs: dumpsys media.audio_flinger effect descriptor.
- Harman preprocessing is tuned for GM cabin acoustics — needs: tuning data or firmware evidence.
- Total effect CPU 0.00 MIPS, memory 0 KB — needs: dumpsys media.audio_policy "Total Effects CPU/Memory" with capture date.
- Multichannel content is automatically downmixed to stereo on output — needs: runtime capture of a multichannel track's effect chain.
- Music playback chain Decoder → Equalizer → Bass Boost → Virtualizer → Loudness Enhancer → Volume — needs: dumpsys media.audio_flinger effect chain during playback.
- Effects load on demand and unload when not in use — needs: runtime log of effect create/release.
