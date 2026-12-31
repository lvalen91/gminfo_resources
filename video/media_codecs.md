# Media Codec Declarations (XML)

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`. This document does not cover the EV (470, Qualcomm).

Scope: the codec declarations in the XML files of the Y181B image. [video_codecs.md](video_codecs.md) lists the codecs that register at runtime (profile/level, rank, owner). Audio codec detail is canonical in [audio/audio_codecs.md](../audio/audio_codecs.md).

## Source files

Image root `/Volumes/Y181B_cleanroom/os`.

| File | SHA-256 |
|---|---|
| `vendor/etc/media_codecs.xml` | `2eb3ea5c641f240631496a05387539d2bb44fd85e3aa8ecd9cc0b8892abe1e28` |
| `vendor/etc/media_codecs_google_video.xml` | `868db9a1f663c38c01d3525c13903f606aa0420faddd5f7cadccf13ed0c18cf7` |
| `vendor/etc/media_codecs_performance.xml` | `7a390e839eecbbf0044f001dc67286e1d2e8a8237ed31b5a59af9a99de20866b` |
| `vendor/etc/media_profiles_1080p.xml` | `fd24c3d7f690353a4e0548eb1743d5eef44b33875486304dcabe7be52ec7c910` |
| `apex/com.android.media.swcodec/etc/media_codecs.xml` | `8bf34f4300ebf9b4f405f77255e275cbba65b62be2864fe498c203e561690d37` |

`vendor/etc/media_codecs.xml:178-179` includes `media_codecs_google_video.xml` and `media_codecs_google_audio.xml`. No `media_codecs*.xml` file exists under `system/etc/`.

## Intel HW decoders (`vendor/etc/media_codecs.xml:79-153`)

| Codec | MIME | Size | Profile comment in XML |
|---|---|---|---|
| `OMX.Intel.hw_vd.vc1` | video/x-ms-wmv | 64x64-3840x2160 | `ProfileBaseline : Level51` (:80) |
| `OMX.Intel.hw_vd.h264` | video/avc | 64x64-3840x2160 | `ProfileBaseline : Level51` (:92) |
| `OMX.Intel.hw_vd.h264.secure` | video/avc | 64x64-3840x2160 | `ProfileBaseline : Level51` (:103) |
| `OMX.Intel.hw_vd.vp8` | video/x-vnd.on2.vp8 | 64x64-3840x2160 | none |
| `OMX.Intel.hw_vd.vp9` | video/x-vnd.on2.vp9 | 64x64-3840x2160 | none |
| `OMX.Intel.hw_vd.h265` | video/hevc | 64x64-3840x2160 | none |
| `OMX.Intel.hw_vd.h265.secure` | video/hevc | 64x64-3840x2160 | none |

Limits common to all seven entries: alignment 2x2, block-size 16x16, blocks-per-second 1-972000, bitrate 1-40000000, `performance-point-3840x2160` value 60, Feature `adaptive-playback`. `.secure` entries add Feature `secure-playback required="true"`.

Arithmetic on these limits: 3840x2160 = 32400 16x16 blocks, and 972000 / 32400 = 30 frames/s. The declared `performance-point-3840x2160` of 60 is more than the declared blocks-per-second ceiling allows.

`OMX.Intel.hw_vd.vc1` is declared but absent from the runtime codec list (see [video_codecs.md](video_codecs.md#vc-1)).

## Intel HW encoders (`vendor/etc/media_codecs.xml:157-177`)

| Codec | MIME | Size | Bitrate |
|---|---|---|---|
| `OMX.Intel.hw_ve.h264` | video/avc | 176x144-3840x2160 | 1-40000000 |
| `OMX.Intel.hw_ve.h265` | video/hevc | 64x64-3840x2160 | 1-40000000 |

Both encoders have block-size 16x16, blocks-per-second 1-972000, and `performance-point-3840x2160` 60.

## OMX.google video (`vendor/etc/media_codecs_google_video.xml`)

| Codec | Size | Bitrate | Profile comment | Line |
|---|---|---|---|---|
| `OMX.google.mpeg4.decoder` | 2x2-2048x2048 | 1-384000 | `ProfileSimple : Level3` | 19-27 |
| `OMX.google.h263.decoder` | 2x2-352x288 | 1-384000 | `ProfileBaseline : Level30/Level45`, `ProfileISWV2 : Level30/Level45` | 28-35 |
| `OMX.google.h264.decoder` | 2x2-4080x4080 | 1-48000000 | `ProfileHigh : Level52`; block-count 1-32768 | 36-45 |
| `OMX.google.hevc.decoder` | 2x2-4096x4096 | 1-10000000 | `ProfileMain : MainTierLevel51`; block-size 8x8 | 46-55 |
| `OMX.google.vp8.decoder` | 2x2-2048x2048 | 1-40000000 | none | 56-64 |
| `OMX.google.vp9.decoder` | 2x2-2048x2048 | 1-40000000 | none | 65-73 |
| `OMX.google.h263.encoder` | 176x144 only | 1-128000 | `ProfileBaseline : Level45` | 77-82 |
| `OMX.google.h264.encoder` | 16x16-2048x2048 | 1-12000000 | `ProfileBaseline : Level41`; Feature intra-refresh | 83-92 |
| `OMX.google.mpeg4.encoder` | 16x16-176x144 | 1-64000 | `ProfileCore : Level2` | 93-100 |
| `OMX.google.vp8.encoder` | 2x2-2048x2048 | 1-40000000 | bitrate-modes VBR,CBR | 101-110 |
| `OMX.google.vp9.encoder` | 2x2-2048x2048, block-count 1-3600 | 1-40000000 | bitrate-modes VBR,CBR | 111-120 |

## Codec2 video (`apex/com.android.media.swcodec/etc/media_codecs.xml`)

The settings block disables Domain `telephony`, Domain `tv`, and Variant `slow-cpu`. The `!slow-cpu` variant limits apply.

| Codec | Size (`!slow-cpu`) | Bitrate (`!slow-cpu`) | Line |
|---|---|---|---|
| `c2.android.mpeg4.decoder` | 2x2-2048x2048 | 1-384000 | 91-100 |
| `c2.android.h263.decoder` | 2x2-352x288 | 1-384000 | 101-109 |
| `c2.android.avc.decoder` | 2x2-4080x4080 | 1-48000000 | 110-129 |
| `c2.android.hevc.decoder` | 2x2-4096x4096 | 1-10000000 | 130-149 |
| `c2.android.vp8.decoder` | 2x2-2048x2048 | 1-40000000 | 150-166 |
| `c2.android.vp9.decoder` | 2x2-2048x2048 | 1-40000000 | 167-184 |
| `c2.android.av1.decoder` (`variant="!slow-cpu"`) | 2x2-2048x2048 | 1-120000000 | 185-193 |
| `c2.android.mpeg2.decoder` (`domain="tv"`) | 16x16-1920x1088 | 1-20000000 | 194-203 |
| `c2.android.h263.encoder` | 176x144 only | 1-128000 | 242-248 |
| `c2.android.mpeg4.encoder` | 16x16-176x144 | 1-64000 | 249-257 |
| `c2.android.avc.encoder` | 16x16-2048x2048 | 1-12000000 | 258-280 |
| `c2.android.vp8.encoder` | 2x2-2048x2048 | 1-40000000 | 281-299 |
| `c2.android.hevc.encoder` (`variant="!slow-cpu"`) | 2x2-512x512 | 1-10000000 | 300-312 |
| `c2.android.vp9.encoder` (`variant="!slow-cpu"`) | 2x2-2048x2048, block-count 1-3600 | 1-40000000 | 313-323 |

No MPEG-2 entry exists in `vendor/etc/media_codecs.xml`. `c2.android.mpeg2.decoder` is in the disabled `tv` domain. It is not in the runtime list.

## Audio (OMX.google, `vendor/etc/media_codecs_google_audio.xml`; Codec2 encoders from apex XML)

| Codec | Max ch | Sample rates (Hz) | Bitrate (bit/s) |
|---|---|---|---|
| `OMX.google.mp3.decoder` | 2 | 8000-48000 (9 rates) | 8000-320000 |
| `OMX.google.amrnb.decoder` | 1 | 8000 | 4750-12200 |
| `OMX.google.amrwb.decoder` | 1 | 16000 | 6600-23850 |
| `OMX.google.aac.decoder` | 8 | 7350-48000 (10 rates) | 8000-960000 |
| `OMX.google.g711.alaw.decoder` | 1 | 8000-48000 | 64000 |
| `OMX.google.g711.mlaw.decoder` | 1 | 8000-48000 | 64000 |
| `OMX.google.vorbis.decoder` | 8 | 8000-96000 | 32000-500000 |
| `OMX.google.opus.decoder` | 8 | 48000 | 6000-510000 |
| `OMX.google.raw.decoder` | 8 | 8000-192000 | 1-10000000 |
| `OMX.google.flac.decoder` | 8 | 1-655350 | 1-21000000 |
| `OMX.google.aac.encoder` | 6 | 8000-48000 (9 rates) | 8000-960000 |
| `OMX.google.amrnb.encoder` | 1 | 8000 | 4750-12200, CBR |
| `OMX.google.amrwb.encoder` | 1 | 16000 | 6600-23850, CBR |
| `OMX.google.flac.encoder` | 2 | 1-655350 | 1-21000000, CQ, complexity 0-8 default 5 |
| `c2.android.opus.encoder` | 2 | 8000,12000,16000,24000,48000 | 500-512000, CBR/VBR, complexity 0-10 default 5 |

At runtime, `c2.android.g711.alaw.decoder` and `.mlaw.decoder` have max-channel-count 6. `OMX.google.g711.*` has max-channel-count 1 (`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/codecs.txt` entries at :119, :154).

## Settings

```xml
<Setting name="max-video-encoder-input-buffers" value="9" />
```

`vendor/etc/media_codecs.xml:181`.

## Measured-frame-rate tables

`vendor/etc/media_codecs_performance.xml` contains `measured-frame-rate-WxH` ranges for every video codec. [video_codecs.md](video_codecs.md) and [software_rendering.md](software_rendering.md) list the values for each codec. The XML does not record how the ranges were produced.

## Unverified

- AV1 SW decode below 30 fps at 1080p — needs: a timed `c2.android.av1.decoder` decode run on the unit; `media_codecs_performance.xml` has no AV1 entry.
