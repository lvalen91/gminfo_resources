# Software Rendering Specifications

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). This document does not cover the EV (470, Qualcomm).

Evidence tags:

| Tag | Source |
|---|---|
| `LIVE` | `/Volumes/stuff/misc/research/GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/codecs.txt` (live codec list); `:N` = entry line |
| `APEX` | `/Volumes/Y181B_cleanroom/os/apex/com.android.media.swcodec/etc/media_codecs.xml` |
| `GVID` | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs_google_video.xml` |
| `PERF` | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs_performance.xml` |

[video_codecs.md](video_codecs.md) has the full per-codec detail. [media_codecs.md](media_codecs.md) has the XML declarations.

## Codec2 SW video decoders (owner `codec2::software`, rank 512)

| Codec | `LIVE` | Max size | Max bitrate | Profile/level (`LIVE`) |
|---|---|---|---|---|
| `c2.android.avc.decoder` | :526 | 4080x4080 | 48 Mbit/s | ConstrainedBaseline/Baseline/Main/ConstrainedHigh/High @ 5.2 |
| `c2.android.hevc.decoder` | :651 | 4096x4096 | 10 Mbit/s | Main, MainStill @ High 5.2 |
| `c2.android.vp8.decoder` | :795 | 2048x2048 | 40 Mbit/s | Main / V0 |
| `c2.android.vp9.decoder` | :883 | 2048x2048 | 40 Mbit/s | 0, 2, 2HDR, 2HDRPlus @ 5 |
| `c2.android.h263.decoder` | :378 | 352x288 | 384 kbit/s | Baseline 45/40, ISWV2 45/40 |
| `c2.android.mpeg4.decoder` | :715 | 2048x2048 | 384 kbit/s | Simple / 6 |
| `c2.android.av1.decoder` | :433 | 2048x2048 | 120 Mbit/s | Main8, Main10HDR10, Main10HDRPlus @ 5.3 |

The XML profile comments differ from the runtime-reported levels for two entries: `APEX:93` / `GVID:20` `ProfileSimple : Level3` (mpeg4), `APEX:103-104` / `GVID:29-30` `Level30, Level45` (h263). The alias `OMX.google.mpeg4.decoder` reports Simple/3 (`LIVE:742`). The alias `OMX.google.h263.decoder` reports Baseline/ISWV2 30/45 (`LIVE:407`).

## OMX.google SW video decoders (owner `default`, rank 528)

| Codec | `LIVE` | Max size |
|---|---|---|
| `OMX.google.h264.decoder` | :561 | 4080x4080 |
| `OMX.google.hevc.decoder` | :684 | 4096x4096 |
| `OMX.google.vp8.decoder` | :826 | 2048x2048 |
| `OMX.google.vp9.decoder` | :917 | 2048x2048 |
| `OMX.google.h263.decoder` | :407 | 352x288 |
| `OMX.google.mpeg4.decoder` | :742 | 2048x2048 |

## Codec2 SW video encoders

| Codec | `LIVE` | Max size | Max bitrate | Features |
|---|---|---|---|---|
| `c2.android.avc.encoder` | :1214 | 2048x2048 | 12 Mbit/s | intra-refresh |
| `c2.android.hevc.encoder` | :1310 | 512x512 | 10 Mbit/s | VBR, CBR, CQ |
| `c2.android.vp8.encoder` | :1400 | 2048x2048 | 40 Mbit/s | VBR, CBR |
| `c2.android.vp9.encoder` | :1464 | 2048x2048 | 40 Mbit/s | VBR, CBR |
| `c2.android.h263.encoder` | :1134 | 176x144 (min = max) | 128 kbit/s | — |
| `c2.android.mpeg4.encoder` | :1347 | 176x144 (min 16x16) | 64 kbit/s | — |

`APEX:242-323` also lists the encoder limits.

## OMX.google SW video encoders

| Codec | `LIVE` | Max size | Max bitrate |
|---|---|---|---|
| `OMX.google.h264.encoder` | :1249 | 2048x2048 | 12 Mbit/s |
| `OMX.google.vp8.encoder` | :1431 | 2048x2048 | 40 Mbit/s |
| `OMX.google.vp9.encoder` | :1494 | 2048x2048 | 40 Mbit/s |
| `OMX.google.h263.encoder` | :1160 | 176x144 | 128 kbit/s |
| `OMX.google.mpeg4.encoder` | :1374 | 176x144 | 64 kbit/s |

## Codec2 SW audio decoders (`LIVE`)

| Codec | `LIVE` | Max ch | Sample rates (Hz) | Bitrate (bit/s) |
|---|---|---|---|---|
| `c2.android.aac.decoder` | :189 | 8 | 7350-48000 (10 rates) | 8000-960000 |
| `c2.android.mp3.decoder` | :238 | 2 | 8000-48000 (9 rates) | 8000-320000 |
| `c2.android.opus.decoder` | :273 | 8 | 8000, 12000, 16000, 24000, 48000 | 6000-510000 |
| `c2.android.vorbis.decoder` | :343 | 8 | 8000-96000 | 32000-500000 |
| `c2.android.flac.decoder` | :84 | 8 | 1-655350 | 1-21000000 |
| `c2.android.amrnb.decoder` | :14 | 1 | 8000 | 4750-12200 |
| `c2.android.amrwb.decoder` | :49 | 1 | 16000 | 6600-23850 |
| `c2.android.g711.alaw.decoder` | :119 | 6 | 8000-48000 | 64000 |
| `c2.android.g711.mlaw.decoder` | :154 | 6 | 8000-48000 | 64000 |
| `c2.android.raw.decoder` | :308 | 8 | 8000-96000 | 1-10000000 |

`c2.android.aac.decoder` profile/levels (`LIVE:199-206`, level 0 for each): 2 LC, 5 HE, 29 HE_PS, 23 LD, 39 ELD, 20 ERScalable, 42 XHE. The alias entry `OMX.google.aac.decoder` lists the same seven (`LIVE:222-229`).

## Codec2 SW audio encoders (`LIVE`)

| Codec | `LIVE` | Max ch | Sample rates (Hz) | Bitrate (bit/s) | Modes |
|---|---|---|---|---|---|
| `c2.android.aac.encoder` | :1068 | 6 | 8000-48000 (9 rates) | 8000-960000 | — |
| `c2.android.amrnb.encoder` | :953 | 1 | 8000 | 4750-12200 | CBR |
| `c2.android.amrwb.encoder` | :990 | 1 | 16000 | 6600-23850 | CBR |
| `c2.android.flac.encoder` | :1027 | 2 | 1-655350 | 1-21000000 | CQ |
| `c2.android.opus.encoder` | :1113 | 2 | 8000, 12000, 16000, 24000, 48000 | 500-512000 | CBR, VBR |

The canonical audio doc is [audio/audio_codecs.md](../audio/audio_codecs.md).

## Color formats (Codec2 decoders, `LIVE`)

| Code | Name |
|---|---|
| 0x7f420888 | YUV420Flexible |
| 0x13 | YUV420Planar |
| 0x15 | YUV420SemiPlanar |
| 0x14 | YUV420PackedPlanar |
| 0x27 | YUV420PackedSemiPlanar |

The Codec2 encoders add 0x7f000789 (Surface).

## SW decoder measured-frame-rate (vendor-declared, `PERF`)

| Codec | Lines | Resolution: fps |
|---|---|---|
| `c2.android.avc.decoder` | 59-62 | 320x240: 150-180; 720x480: 60-80; 1280x720: 25-30; 1920x1080: 11-13 |
| `c2.android.hevc.decoder` | 65-69 | 352x288: 170-200; 640x360: 95-115; 720x480: 85-105; 1280x720: 43-53; 1920x1080: 27-32 |
| `c2.android.vp8.decoder` | 75-78 | 320x180: 255-285; 640x360: 105-125; 1280x720: 45-70; 1920x1080: 11-16 |
| `c2.android.vp9.decoder` | 81-84 | 320x180: 235-265; 640x360: 117-137; 1280x720: 44-64; 1920x1080: 32-37 |
| `c2.android.h263.decoder` | 55-56 | 176x144: 260-410; 352x288: 300-650 |
| `c2.android.mpeg4.decoder` | 72 | 176x144: 285-435 |
| `c2.android.av1.decoder` | — | no entry |

At 1920x1080, the declared HEVC SW range (27-32 fps) exceeds the AVC SW range (11-13 fps). The XML does not state how the vendor measured the values.

## Codec rank and attributes

| Rank | Owner | Example |
|---|---|---|
| 256 | `default` (Intel HW) | `OMX.Intel.hw_vd.h264` |
| 512 | `codec2::software` | `c2.android.avc.decoder` |
| 528 | `default` (OMX.google) | `OMX.google.h264.decoder` |

The command `dumpsys media.player` prints these `attributes` bit values (`LIVE:465-469`): encoder 0x1, vendor 0x2, software-only 0x4, hw-accelerated 0x8. The HW decoder entries show `0xa`. The HW encoders show `0xb`.

## Settings

`<Setting name="max-video-encoder-input-buffers" value="9" />` — `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs.xml:181`.

## Unverified

- RenderEngine fallback composition: SkiaGL, protected context unsupported, program cache 3, image cache 27, framebuffer cache 3. The check needs the RenderEngine section of `dumpsys SurfaceFlinger`.
- SW codec buffer counts (video decoder in 8-16 / out 8-12; video encoder 9 / 8; audio 4 / 4). The check needs a codec dump or log. Only the `max-video-encoder-input-buffers=9` setting has evidence.
- Conditions that trigger SW decode (unsupported profile, resolution limits, secure path unavailable, HW busy). The check needs MediaCodec selection logs from the unit.
- SW decode CPU use, power and thermal impact; "all 4 cores engaged". The check needs a measurement during SW decode.
