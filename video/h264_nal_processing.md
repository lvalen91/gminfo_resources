# H.264 NAL Processing (CINEMO NvdecSW)

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`. EV (470, Qualcomm) not covered.

Scope: this document covers the strings of the CINEMO software H.264 decoder (`NmeCodecNvdecSW`) and its callers. When hardware decode is enabled, `libNmeVideo.so` lists this decoder after the MediaCodec-based `NmeCodecGAVD` ([carplay_video_pipeline.md](carplay_video_pipeline.md#decoder-selection-static-code)). The source is `/Volumes/Y181B_cleanroom/os/system/lib64/` with `libNmeVideoSW.so` (661,016 B), `libNmeVideo.so` (123,680 B) and `libNmeCarPlay.so` (1,060,128 B). The command was `strings -a`. `NvdecSW`/`NvdecError_*` are CINEMO symbol names for its software decoder.

ITU-T H.264 §7.3.1 and Annex B define the H.264 bitstream structure. This includes Annex B start codes, NAL header F/NRI/type fields, NAL types 1/5/6/7/8/9 and emulation-prevention byte removal. This document does not restate it.

## Decoder entry points (`libNmeVideoSW.so`)

```
H264Create
H264DeliverAnnexB
H264Free
FinishCurrentFrame
NmeCreateCodecNvdecSW
```

## Source paths (`libNmeVideoSW.so`)

```
../../NmeLibs/Nvdec/vdec/vdec264.cpp
../../NmeLibs/Nvdec/vdec/vrbsp.cpp
../../NmeLibs/Nvdec/vdec/vrbsp_sequence.cpp
../../NmeLibs/Nvdec/vutilities/vdisplay.cpp
```

## SEI handler names (`libNmeVideoSW.so`)

```
rbsp_sei_filler_payload
rbsp_sei_dec_ref_pic_marking_repetition
rbsp_sei_deblocking_filter_display_preference
rbsp_sei_scene_info
rbsp_sei_sub_seq_info
rbsp_sei_sub_seq_layer_characteristics
rbsp_sei_sub_seq_characteristics
rbsp_sei_full_frame_freeze
rbsp_sei_full_frame_freeze_release
rbsp_sei_full_frame_snapshot
rbsp_sei_progressive_refinement_segment_start
rbsp_sei_progressive_refinement_segment_end
rbsp_sei_motion_constrained_slice_group_set
rbsp_sei_stereo_video_info
rbsp_sei_spare_pic
rbsp_sei_user_data_registered_itu_t_t35
```

The binary does not establish the payloadType for which each handler is dispatched.

## Validation and error strings

```
libNmeCarPlay.so:  OnFrame() invalid nalu_size
                   OnFrame() corrupt video data
                   OnFrame() wrong video data len
                   OnFrame() received video frame: %d (nalu_size:%u, header_len:%d)
                   OnFrame() -> syncframe
                   OnFrame() append of data failed
                   AirPlayReceiverSessionForceKeyFrame failed: %d
libNmeVideoSW.so:  NvdecDeliverHeaders() returned NvdecError_BitDepth
                   NvdecDeliverHeaders() returned NvdecError_ChromaFormat
                   NvdecDeliverHeaders() returned NvdecError_Profile
                   NvdecDeliverHeaders() returned NvdecError_MaxVxdFileMemory
                   NvdecError_MaxVxdTotalMemory
libNmeVideo.so:    OnSurface() - discard surface with no PTS!
                   non-monotonic video timestamps %T-%T -> %T-%T
                   video_extra_surfaces
                   video_frame_drop_threshold
```

## Unverified

- SEI payloadType numbers per handler — needs: decompilation of the SEI dispatch in `libNmeVideoSW.so`.
- CarPlay video arrives as Annex B byte stream — needs: decompilation of `OnFrame()` or a capture of the AirPlay screen stream.
- `OnFrame()` control flow (size check, corruption check triggering keyframe request, length check) and IDR handling (reset decoder state, clear DPB) — needs: decompilation. The basis is string presence only.
- `NvdecDeliverHeaders()` handling per error (skip for 10/12-bit, 4:2:2/4:4:4, High 10; reduce buffers on memory errors) — needs: decompilation.
- SPS/PPS fields parsed (`profile_idc`, `level_idc`, `pic_width_in_mbs_minus1`, `chroma_format_idc`, `entropy_coding_mode_flag`, ...) — needs: decompilation of `vrbsp_sequence.cpp` code.
- DPB frame-state enum (UNUSED/SHORT_TERM_REF/LONG_TERM_REF/NON_REF/DISPLAYED) — needs: decompilation. No such enum strings were located.
- Late-frame dropping decision flow in `QualityControl()` — needs: decompilation. The `QualityControl(...)` strings are present in `libNmeVideo.so` (10) and `libNmeVideoRenderer.so` (5) (`strings -a`, Y181B `system/lib64`).
- CarPlay IDR interval 1-2 s; ~80% P-frames — needs: stream capture.
- Decode times (IDR 8-15 ms, P 3-8 ms, B 5-10 ms at 1080p) and memory usage (~75-90 MB) — needs: on-device measurement.
- `video_extra_surfaces` default 3-4 — needs: decompilation of option defaults.
- NvdecSW supports Baseline/Main/High 3.0-5.1 up to 4K — needs: decompilation of profile/level checks or a decode test.
- CarPlay stream Main/High L4.0/4.1, 1416x842, 30 fps, 4:2:0 8-bit — needs: SPS capture from a CarPlay session.
- Error recovery table (corrupt NAL → IDR request, timestamp discontinuity → clock reset, profile mismatch → reconfigure) — needs: decompilation.
