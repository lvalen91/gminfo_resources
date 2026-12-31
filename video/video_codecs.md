# Video Codec Specifications

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32). EV (470, Qualcomm) not covered.

## Evidence

| Tag | Source |
|---|---|
| `LIVE` | `/Volumes/stuff/misc/research/GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/codecs.txt` (live `dumpsys media.player` codec list, 2026-09-09); `:N` = line of the codec entry |
| `VXML` | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs.xml` |
| `PERF` | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_codecs_performance.xml` |
| `APEX` | `/Volumes/Y181B_cleanroom/os/apex/com.android.media.swcodec/etc/media_codecs.xml` |
| `PROF` | `/Volumes/Y181B_cleanroom/os/vendor/etc/media_profiles_1080p.xml` |

XML declarations and file hashes: [media_codecs.md](media_codecs.md).

`measured-frame-rate` tables below are copied from `PERF` (identical values appear in `LIVE` details). They are vendor-declared values. The image does not record the method that produced them.

Arithmetic on declared limits: all Intel HW entries declare blocks-per-second 1-972000 and `performance-point-3840x2160` 60. 3840x2160 = 32400 blocks of 16x16; 972000 / 32400 = 30 frames/s.

## Intel HW decoders

Common to all (`LIVE`, `VXML:79-153`): owner `default`, rank 256, attributes `0xa` (vendor, hw-accelerated), size 64x64-3840x2160, bitrate 1-40000000, block-size 16x16, blocks-per-second 1-972000, alignment 2x2, `performance-point-3840x2160-range` 60-60, `feature-adaptive-playback`. Color formats: 0x7f420888 (YUV420Flexible), 0x15 (YUV420SemiPlanar), 0x100.

### H.264 — `OMX.Intel.hw_vd.h264` (`LIVE:463`), `.secure` (`LIVE:496`)

| Profile | Level |
|---|---|
| Baseline | 5.1 |
| ConstrainedBaseline | 5.1 |
| Main | 5.1 |
| Extended | 5.1 |
| High | 5.1 |
| ConstrainedHigh | 5.1 |

The `.secure` variant has the same profiles and levels. It adds `feature-secure-playback = 1`.

| Resolution | fps (`PERF:87-90`) |
|---|---|
| 320x240 | 740-980 |
| 720x480 | 830-1020 |
| 1280x720 | 460-590 |
| 1920x1088 | 320-360 |

### H.265 — `OMX.Intel.hw_vd.h265` (`LIVE:594`), `.secure` (`LIVE:625`)

| Profile | Level |
|---|---|
| Main | Main 5.1 |
| Main10 | Main 5.1 |

| Resolution | fps (`PERF:93-98`) |
|---|---|
| 352x288 | 600-1000 |
| 640x360 | 450-800 |
| 720x480 | 400-700 |
| 1280x720 | 250-500 |
| 1920x1080 | 190-400 |
| 3840x2160 | 120-130 |

### VP8 — `OMX.Intel.hw_vd.vp8` (`LIVE:767`)

Profile/level: Main / V0.

Rendering: the maximum is 2400x960 at 60 FPS (user-observed; panel mode `width=2400, height=960, fps=60.001434`, `evidence/enumeration/Y181/jun2026/raw/display_info.txt:26`). The owner assumes that lower resolutions are supported (owner statement, not tested).

### VP9 — `OMX.Intel.hw_vd.vp9` (`LIVE:854`)

Profile/level: 0 / 5.2.

| Resolution | fps (`PERF:107-111`) |
|---|---|
| 320x180 | 600-1300 |
| 640x360 | 500-800 |
| 1280x720 | 400-600 |
| 1920x1080 | 350-420 |
| 3840x2160 | 100-130 |

### VC-1

`OMX.Intel.hw_vd.vc1` (video/x-ms-wmv) is declared at `VXML:79-88` and absent from `LIVE` (0 matches for `wmv|vc1`). Not registered at runtime.

### MPEG-2

No HW entry in `VXML`. `c2.android.mpeg2.decoder` is declared in `APEX:194-203` with `domain="tv"`. The `tv` domain is disabled in the `APEX` Settings block. Absent from `LIVE`.

## Intel HW encoders

Common: owner `default`, rank 256, attributes `0xb` (encoder, vendor, hw-accelerated), bitrate 1-40000000, block-size 16x16, blocks-per-second 1-972000, `performance-point-3840x2160-range` 60-60. Color formats: 0x7f420888, 0x15, 0x7f000789 (Surface). No `bitrate-modes` key in `LIVE` details.

### H.264 — `OMX.Intel.hw_ve.h264` (`LIVE:1184`)

Size 176x144-3840x2160. Profiles: Baseline 5.1, Main 5.1, Extended 5.1, High 5.1.

| Resolution | fps (`PERF:165-168`) |
|---|---|
| 320x240 | 260-300 |
| 720x480 | 140-160 |
| 1280x720 | 75-110 |
| 1920x1080 | 50-55 |

### H.265 — `OMX.Intel.hw_ve.h265` (`LIVE:1282`)

Size 64x64-3840x2160. Profile: Main / Main 5.1.

| Resolution | fps (`PERF:171-175`) |
|---|---|
| 320x240 | 100-180 |
| 720x480 | 120-160 |
| 1280x720 | 70-90 |
| 1920x1080 | 35-45 |
| 3840x2160 | 10-14 |

## Codec2 SW decoders

Common: owner `codec2::software`, rank 512. Color formats 0x7f420888, 0x13, 0x15, 0x14, 0x27.

| Codec | `LIVE` | Size | Bitrate | Profile/level (`LIVE`) | Alias |
|---|---|---|---|---|---|
| `c2.android.avc.decoder` | :526 | 2x2-4080x4080 | 1-48000000 | ConstrainedBaseline/Baseline/Main/ConstrainedHigh/High @ 5.2 | `OMX.google.h264.decoder` |
| `c2.android.hevc.decoder` | :651 | 2x2-4096x4096 | 1-10000000 | Main, MainStill @ High 5.2 | `OMX.google.hevc.decoder` |
| `c2.android.vp8.decoder` | :795 | 2x2-2048x2048 | 1-40000000 | Main / V0 | `OMX.google.vp8.decoder` |
| `c2.android.vp9.decoder` | :883 | 2x2-2048x2048 | 1-40000000 | 0, 2, 2HDR, 2HDRPlus @ 5 | `OMX.google.vp9.decoder` |
| `c2.android.av1.decoder` | :433 | 2x2-2048x2048 | 1-120000000 | Main8, Main10HDR10, Main10HDRPlus @ 5.3 | none |
| `c2.android.h263.decoder` | :378 | 2x2-352x288 | 1-384000 | Baseline 45/40, ISWV2 45/40 | `OMX.google.h263.decoder` |
| `c2.android.mpeg4.decoder` | :715 | 2x2-2048x2048 | 1-384000 | Simple / 6 | `OMX.google.mpeg4.decoder` |

`c2.android.avc.decoder` block-count 1-32768 (`APEX:110-129`, `!slow-cpu` variant).

| `c2.android.avc.decoder` resolution | fps (`PERF:59-62`) |
|---|---|
| 320x240 | 150-180 |
| 720x480 | 60-80 |
| 1280x720 | 25-30 |
| 1920x1080 | 11-13 |

## Codec2 SW encoders

| Codec | `LIVE` | Size | Bitrate | Profile/level (`LIVE`) | Features |
|---|---|---|---|---|---|
| `c2.android.avc.encoder` | :1214 | 16x16-2048x2048 | 1-12000000 | Baseline/ConstrainedBaseline/Main @ 5 | intra-refresh, qp-bounds (`APEX:258-280`) |
| `c2.android.hevc.encoder` | :1310 | 2x2-512x512 | 1-10000000 | Main, MainStill @ Main 5.2 | VBR, CBR, CQ (`APEX:300-312`) |
| `c2.android.vp8.encoder` | :1400 | 2x2-2048x2048 | 1-40000000 | Main / V0 | VBR, CBR |
| `c2.android.vp9.encoder` | :1464 | 2x2-2048x2048 | 1-40000000 | 0 / 4.1 | VBR, CBR |
| `c2.android.h263.encoder` | :1134 | 176x144 only | 1-128000 | Baseline 45/40 | — |
| `c2.android.mpeg4.encoder` | :1347 | 16x16-176x144 | 1-64000 | Simple / 2 | — |

## OMX.google SW codecs (rank 528)

Owner `default`, rank 528, color formats 0x7f420888, 0x13 (decoders); encoders add 0x15 and 0x7f000789.

| Codec | `LIVE` | Size | Bitrate | Profile/level (`LIVE`) |
|---|---|---|---|---|
| `OMX.google.h264.decoder` | :561 | 2x2-4080x4080 | 1-48000000 | CB/Baseline/Main/CH/High @ 5.2 |
| `OMX.google.hevc.decoder` | :684 | 2x2-4096x4096 | 1-10000000 | Main, MainStill @ Main 5.1 |
| `OMX.google.vp8.decoder` | :826 | 2x2-2048x2048 | 1-40000000 | none listed |
| `OMX.google.vp9.decoder` | :917 | 2x2-2048x2048 | 1-40000000 | 0, 2, 2HDR, 2HDRPlus @ 5 |
| `OMX.google.h263.decoder` | :407 | 2x2-352x288 | 1-384000 | Baseline 30/45, ISWV2 30/45 |
| `OMX.google.mpeg4.decoder` | :742 | 2x2-2048x2048 | 1-384000 | Simple / 3 |
| `OMX.google.h264.encoder` | :1249 | 16x16-2048x2048 | 1-12000000 | CB/Baseline/Main @ 4.1 |
| `OMX.google.vp8.encoder` | :1431 | 2x2-2048x2048 | 1-40000000 | Main V0-V3 |
| `OMX.google.vp9.encoder` | :1494 | 2x2-2048x2048 | 1-40000000 | 0 / 4.1 |
| `OMX.google.h263.encoder` | :1160 | 176x144 only | 1-128000 | Baseline / 45 |
| `OMX.google.mpeg4.encoder` | :1374 | 16x16-176x144 | 1-64000 | Core / 2 |

## Rank summary

| Rank | Owner | Example |
|---|---|---|
| 256 | `default` (vendor HW) | `OMX.Intel.hw_vd.h264` |
| 512 | `codec2::software` | `c2.android.avc.decoder` |
| 528 | `default` (OMX.google) | `OMX.google.h264.decoder` |

`MediaCodecList` ordering prefers the lower rank value.

## Media profile encoder caps (`PROF:497-513`)

| Codec | Frame size | Bitrate (bit/s) | Frame rate |
|---|---|---|---|
| h264 | 176x144-3840x2160 | 64000-15000000 | 15-30 |
| h263 | 176x144-352x288 | 64000-2000000 | 15-30 |
| m4v | 176x144-352x288 | 64000-8000000 | 15-30 |

## Color formats

| Code | Name | HW codecs | C2 SW codecs |
|---|---|---|---|
| 0x7f420888 | YUV420Flexible | yes | yes |
| 0x15 | YUV420SemiPlanar | yes | yes |
| 0x13 | YUV420Planar | no | yes |
| 0x14 | YUV420PackedPlanar | no | yes |
| 0x27 | YUV420PackedSemiPlanar | no | yes |
| 0x100 | (printed `??`) | decoders | no |
| 0x7f000789 | Surface | encoders | encoders |

Source: `LIVE` `colors:` blocks.

## Unverified

- Boot log line `Cannot find role for decoder of type video/x-ms-wmv` during codec enumeration — needs: a device logcat containing the line (not found in any capture under GM_research, in-vehicle or repo evidence).
- HW H.264/H.265 encoders support VBR and CBR modes — needs: `bitrate-modes` in the codec details or an encoder run; `LIVE` lists no `bitrate-modes` for `OMX.Intel.hw_ve.*`.
- Main10 HW decode produces usable 10-bit output — needs: a 10-bit HEVC decode test; only the profile declaration is evidenced.
- Recommended encode configuration (H.264 High, 1920x1080, 30 fps, 8-15 Mbps CBR) — needs: an encoder test on the unit.
