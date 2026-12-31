# Video PTS Timing Strategies

Scope: design note for a third-party Android MediaCodec projection client (`carlink_native`). The client works with the CPC200-CCPA adapter. It is not firmware of the head unit. The `carlink_native` source (`H264Renderer.java`, `UsbDeviceWrapper.kt`) is not present in the repo or evidence roots (`find` over GM_research and in-vehicle: no match).

Platform context: ICE, Intel Apollo Lake (gminfo3.7). EV (470, Qualcomm) not covered.

## Methods compared

| Method | PTS passed to `MediaCodec.queueInputBuffer()` |
|---|---|
| Source PTS | Value read from the adapter's per-frame video header, ms × 1000 → µs |
| Synthetic monotonic | Counter incremented by `frameDurationUs` per input buffer (`1_000_000 / fps`) |
| Hybrid | Source PTS when present and ≥ 0, else synthetic counter |

## Arithmetic

| Quantity | Value |
|---|---|
| 32-bit unsigned ms counter wrap | 2^32 ms = 4,294,967,296 ms = 49.71 days |
| Frame period at 30 fps | 33,333 µs |
| Frame period at 60 fps | 16,667 µs (value of `DEFAULT_FRAME_DURATION_US` in the design note) |
| `(int)(gap / 33) - 1` for gap = 50 ms | 0 |
| `(int)(gap / 33) - 1` for gap = 100 ms | 2 |

## Unverified

- CPC200-CCPA video header is 20 bytes: width @0, height @4, encoderState @8, PTS (ms, LE) @12, flags @16 — needs: adapter USB capture or adapter firmware analysis (adapter repo `CPC200-CCPA_resources`).
- The adapter PTS reflects iPhone capture time and increases monotonically. Large gaps indicate WiFi/USB loss — needs: timestamped adapter captures.
- `OMX.Intel.hw_vd.h264` requires a PTS that increases monotonically. It performs no PTS-based reordering. It outputs in decode order with the PTS preserved — needs: decoder test on the unit.
- The thresholds `FRAME_DROP_THRESHOLD_MS = 50`, `IDR_REQUEST_GAP_THRESHOLD_MS = 500`, and the 60 fps synthetic default as used in `carlink_native` — needs: the `carlink_native` source.
- Comparative properties of source vs synthetic PTS (A/V sync accuracy, drift, VFR handling, CPU overhead) — needs: measurements on the unit.
