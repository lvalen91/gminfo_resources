# Audio Codec Specifications

Device gminfo37, Android 12 (API 32).

Sources:
- `SW` = `/Volumes/Y181B_cleanroom/os/apex/com.android.media.swcodec/etc/media_codecs.xml` (Codec2 entries)
- `OMX` = `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs_google_audio.xml` (legacy OMX entries)
- `MP` = `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/media_player.txt`

All audio codecs have owner `codec2::software`, `software-only: 1`, and `hw-accelerated: 0` (`MP`). Each codec is a Codec2 (C2) implementation with legacy OMX aliases (`SW` `<Alias>` entries).

## Audio Decoders

### AAC Decoder

Source: `MP:186-208`.

| Property | `c2.android.aac.decoder` |
|----------|--------------------------|
| MIME Type | audio/mp4a-latm |
| Aliases | OMX.google.aac.decoder |
| Owner | codec2::software |
| Rank | 8 (software) |
| Max Channels | 8 |
| Sample Rates | 7350, 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000 Hz |
| Bitrate Range | 8 - 960 Kbps |

**AAC decoder profiles** (`MP:196-203`):

| Profile ID | Profile Name | Description |
|------------|--------------|-------------|
| 2 | AAC-LC | Low Complexity |
| 5 | HE-AAC | SBR |
| 29 | HE-AAC v2 | SBR + Parametric Stereo |
| 23 | AAC-LD | Low Delay |
| 39 | AAC-ELD | Enhanced Low Delay |
| 20 | ER AAC Scalable | Error Resilient Scalable |
| 42 | xHE-AAC | Extended High Efficiency |

---

### MP3 Decoder

Source: `SW` `c2.android.mp3.decoder`.

| Property | `c2.android.mp3.decoder` |
|----------|--------------------------|
| MIME Type | audio/mpeg |
| Aliases | OMX.google.mp3.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 2 (Stereo) |
| Sample Rates | 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000 Hz |
| Bitrate Range | 8 - 320 Kbps |

---

### Opus Decoder

Source: `SW`; `OMX`.

| Property | `c2.android.opus.decoder` |
|----------|---------------------------|
| MIME Type | audio/opus |
| Aliases | OMX.google.opus.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 8 |
| Sample Rates | 8000, 12000, 16000, 24000, 48000 Hz |
| Bitrate Range | 6 - 510 Kbps |

**Layer note:** the limits above come from the Codec2 entry (`/apex/com.android.media.swcodec/etc/media_codecs.xml`, Y181B system image). The separate legacy `OMX.google.opus.decoder` entry in `/vendor/etc/media_codecs_google_audio.xml` declares `sample-rate ranges="48000"` only.

---

### Vorbis Decoder

Source: `SW`.

| Property | `c2.android.vorbis.decoder` |
|----------|------------------------------|
| MIME Type | audio/vorbis |
| Aliases | OMX.google.vorbis.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 8 |
| Sample Rates | 8000 - 96000 Hz |
| Bitrate Range | 32 - 500 Kbps |

---

### FLAC Decoder

Source: `SW`.

| Property | `c2.android.flac.decoder` |
|----------|---------------------------|
| MIME Type | audio/flac |
| Aliases | OMX.google.flac.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 8 |
| Sample Rates | 1 - 655,350 Hz |
| Bitrate Range | 1 - 21,000 Kbps |

---

### AMR-NB Decoder

Source: `SW`.

| Property | `c2.android.amrnb.decoder` |
|----------|----------------------------|
| MIME Type | audio/3gpp |
| Aliases | OMX.google.amrnb.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 1 (Mono) |
| Sample Rate | 8000 Hz |
| Bitrate Range | 4.75 - 12.2 Kbps |

---

### AMR-WB Decoder

Source: `SW`.

| Property | `c2.android.amrwb.decoder` |
|----------|----------------------------|
| MIME Type | audio/amr-wb |
| Aliases | OMX.google.amrwb.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 1 (Mono) |
| Sample Rate | 16000 Hz |
| Bitrate Range | 6.6 - 23.85 Kbps |

---

### G.711 A-law Decoder

Source: `SW`.

| Property | `c2.android.g711.alaw.decoder` |
|----------|--------------------------------|
| MIME Type | audio/g711-alaw |
| Aliases | OMX.google.g711.alaw.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 6 |
| Sample Rates | 8000 - 48000 Hz |
| Bitrate | 64 Kbps (per channel) |

The legacy OMX G.711 entries (A-law and μ-law) support 1 channel (`OMX`).

---

### G.711 μ-law Decoder

Source: `SW`.

| Property | `c2.android.g711.mlaw.decoder` |
|----------|--------------------------------|
| MIME Type | audio/g711-mlaw |
| Aliases | OMX.google.g711.mlaw.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 6 |
| Sample Rates | 8000 - 48000 Hz |
| Bitrate | 64 Kbps (per channel) |

---

### Raw PCM Decoder

Source: `SW`.

| Property | `c2.android.raw.decoder` |
|----------|--------------------------|
| MIME Type | audio/raw |
| Aliases | OMX.google.raw.decoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 8 |
| Sample Rates | 8000 - 96000 Hz |
| Bitrate Range | 1 - 10,000 Kbps |

**Layer note:** the limits above come from the Codec2 entry (`/apex/com.android.media.swcodec/etc/media_codecs.xml`, Y181B system image). The separate legacy `OMX.google.raw.decoder` entry in `/vendor/etc/media_codecs_google_audio.xml` declares `sample-rate ranges="8000-192000"`.

---

## Audio Encoders

### AAC Encoder

Source: `MP:1075-1083`.

| Property | `c2.android.aac.encoder` |
|----------|--------------------------|
| MIME Type | audio/mp4a-latm |
| Aliases | OMX.google.aac.encoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 6 (5.1 surround) |
| Sample Rates | 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000 Hz |
| Bitrate Range | 8 - 960 Kbps (`MP:1083`; `SW`, `OMX` 8000-960000) |

**AAC encoder profiles** (`MP:1075-1080`): 2 (AAC-LC), 5 (HE-AAC), 29 (HE-AAC v2), 23 (AAC-LD), 39 (AAC-ELD).

---

### AMR-NB Encoder

Source: `SW`.

| Property | `c2.android.amrnb.encoder` |
|----------|----------------------------|
| MIME Type | audio/3gpp |
| Aliases | OMX.google.amrnb.encoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 1 (Mono) |
| Sample Rate | 8000 Hz |
| Bitrate Range | 4.75 - 12.2 Kbps |
| Bitrate Mode | CBR (Constant) |

**AMR-NB modes** (3GPP TS 26.071 codec-standard values; device XML gives range 4750-12200 only):

| Mode | Bitrate |
|------|---------|
| 0 | 4.75 Kbps |
| 1 | 5.15 Kbps |
| 2 | 5.90 Kbps |
| 3 | 6.70 Kbps |
| 4 | 7.40 Kbps |
| 5 | 7.95 Kbps |
| 6 | 10.2 Kbps |
| 7 | 12.2 Kbps |

---

### AMR-WB Encoder

Source: `SW`.

| Property | `c2.android.amrwb.encoder` |
|----------|----------------------------|
| MIME Type | audio/amr-wb |
| Aliases | OMX.google.amrwb.encoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 1 (Mono) |
| Sample Rate | 16000 Hz |
| Bitrate Range | 6.6 - 23.85 Kbps |
| Bitrate Mode | CBR (Constant) |

**AMR-WB modes** (3GPP TS 26.171 codec-standard values; device XML gives range 6600-23850 only):

| Mode | Bitrate |
|------|---------|
| 0 | 6.60 Kbps |
| 1 | 8.85 Kbps |
| 2 | 12.65 Kbps |
| 3 | 14.25 Kbps |
| 4 | 15.85 Kbps |
| 5 | 18.25 Kbps |
| 6 | 19.85 Kbps |
| 7 | 23.05 Kbps |
| 8 | 23.85 Kbps |

---

### FLAC Encoder

Source: `SW`.

| Property | `c2.android.flac.encoder` |
|----------|---------------------------|
| MIME Type | audio/flac |
| Aliases | OMX.google.flac.encoder |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 2 (Stereo) |
| Sample Rates | 1 - 655,350 Hz |
| Bitrate | Lossless (1-21 Mbps) |
| Bitrate Mode | CQ (Constant Quality) |
| Complexity | 0-8 (default: 5) |

---

### Opus Encoder

| Property | `c2.android.opus.encoder` |
|----------|---------------------------|
| MIME Type | audio/opus |
| Aliases | none (`MP:1110-1111` `aliases: []`; no `<Alias>` in `SW`; absent from `OMX`) |
| Owner | codec2::software |
| Rank | 8 |
| Max Channels | 2 (Stereo) |
| Sample Rates | 8000, 12000, 16000, 24000, 48000 Hz |
| Bitrate Range | 0.5 - 512 Kbps (`MP:1125`; `SW` 500-512000) |
| Bitrate Modes | CBR, VBR (`MP:1126-1128`) |
| Complexity | 0-10 (default 5) (`SW`) |

---

## Legacy OMX Aliases

Source: `SW` `<Alias>` entries. `SW` also contains an alias for `c2.android.gsm.decoder`. The runtime dump (`MP`) does not contain this codec.

| C2 Codec | OMX Alias |
|----------|-----------|
| c2.android.aac.decoder | OMX.google.aac.decoder |
| c2.android.mp3.decoder | OMX.google.mp3.decoder |
| c2.android.opus.decoder | OMX.google.opus.decoder |
| c2.android.vorbis.decoder | OMX.google.vorbis.decoder |
| c2.android.flac.decoder | OMX.google.flac.decoder |
| c2.android.amrnb.decoder | OMX.google.amrnb.decoder |
| c2.android.amrwb.decoder | OMX.google.amrwb.decoder |
| c2.android.g711.alaw.decoder | OMX.google.g711.alaw.decoder |
| c2.android.g711.mlaw.decoder | OMX.google.g711.mlaw.decoder |
| c2.android.raw.decoder | OMX.google.raw.decoder |
| c2.android.aac.encoder | OMX.google.aac.encoder |
| c2.android.amrnb.encoder | OMX.google.amrnb.encoder |
| c2.android.amrwb.encoder | OMX.google.amrwb.encoder |
| c2.android.flac.encoder | OMX.google.flac.encoder |
