# CAN date/time and the radio clock

This document describes how the GM Info 3.7 radio (gminfo37, Y175 bench) gets and keeps its
wall clock. It gives the **bench-confirmed** result that the UTC calendar frame `0x535` can
set the AAOS date/time **over CAN alone**. It covers the four time-related CAN IDs and the
VIP→AAOS path. It covers the AAOS-side acceptance logic (`TimeVerifier`) and the preconditions.
It also covers the bench test log with the negative results.

Provenance markers follow the repo convention: **[C]** means directly verified, by bench
observation or firmware disassembly. **[?]** means inferred or unresolved. Native addresses are
ELF virtual addresses in the build named. The source material is in
[`../research/datetime/`](../research/datetime/). It holds the Y181 VIP CAN-receive decode
(`Y181_vip_can_datetime_decode.txt`, VIP_APP part `86331656`). It also holds the Y181B AAOS-side
analysis (`Y181B_aaos_datetime_analysis.txt`). The bench observations are from Y175.

---

## 0. Headline result

**A CAN frame can set the AAOS wall clock.** An injection of `0x535` (UTC vehicle calendar)
with an **advancing** timestamp drove the Android system clock. The clock moved from the
`2024-06-27` RTC default to the injected value. The clock then tracked the value second-for-second (observed
`2029-06-15 08:30:58` → `08:31:18`). The set is **strictly CAN** — no ADB and no UDS help
set the time. [C 2026-12-02, bench]

Two further results the same day [C 2026-12-02, bench]:

- **Real time + timezone set over CAN.** An injection of live host UTC on `0x535` *and* host
  local on `0x534` set the clock to the real time (`2026-12-03 02:40 UTC`, `17:40 AKST`). The
  radio then **inferred the timezone** `America/Anchorage` (UTC−9) from the `0x534 − 0x535`
  offset (`auto_time_zone=1`). The stale-`tzdata 2023a` caveat (§6) did **not** block the
  offset-inference path. The set **held** after the injection stopped, because
  `elapsedRealtime` anchors it.
- **An update to an already-verified clock needs a re-trigger.** `TimeVerifier` accepts one
  sample, then stops further updates. Re-trigger the source for a second value to take
  effect. **Toggle `auto_time` off, then on, while you inject the new advancing value**.
  A fresh boot with no verified sample takes the first value without a toggle. The toggle is an
  Android setting (ADB), not a CAN step. A CAN-only set is complete for the fresh-boot case.

The clock needs only `0x535` to set. It depends on **two preconditions that are the normal
factory state of the radio**, not on any other message:

1. **`auto_time=1`** — AAOS automatic-time ON. `SettingsProvider` ships this `true` by default. [C]
2. **Trusted-time source = the vehicle path**. Calibration selects it (`GPS_DATA_SOURCE` →
   `ExternalOnStarGPS` / TCP_GPS). This activates `GmVehicleTimeSource`. Factory calibration already
   selects this. With a wiped/empty calibration, the source is not active and 0x535 is ignored. [C]

On an untouched, factory-calibrated radio, both conditions are already satisfied. So **a 0x535
injection alone sets the clock**. When the bench radio has a wiped calibration or `auto_time=0`,
ADB and a full-calibration UDS write restore the two preconditions. Otherwise ADB serves only
to read back the clock for verification (the display shows it anyway).

### TimeVerifier requires an advancing sample

The AAOS `TimeVerifier` rejects a static (frozen) timestamp. It requires the UTC sample to
**advance consistently with monotonic time** — *"an identical timestamp does not advance the
counter"*. It needs five consistent assessments, or immediate agreement within 3000 ms of the
RTC. It rejects a frozen timestamp outright. It accepts a timestamp that ticks with real time.
[C — Y181B static analysis §3; bench-confirmed 2026-12-02]

---

## 1. Confirmed CAN time-set procedure

Requirements (all four):

1. Frame **`0x535`** (standard 11-bit, DLC 8), UTC calendar (layout in §2).
2. **Advancing timestamp** — re-encode on every send so the carried time ticks with real time, e.g.
   `inject = base_utc + (now - t0)`. Do **not** send a constant value.
3. **`auto_time=1`** (Android automatic time on — factory default).
4. **Vehicle trusted-time source active** — i.e. the real calibration, so `GmVehicleTimeSource` is
   registered. This is the factory default. A wiped/minimal calibration disables it.

Procedure:
1. Assert the advancing `0x535` frame continuously, at about 3–5 Hz.
2. Hold the signal through the verification window. The window is at most 120 s. It is
   immediate if within 3 s of the RTC.
3. To set the **real** time, set `base_utc` to the current UTC of the host.

Once `TimeVerifier` verifies a sample, the clock syncs and holds, because `elapsedRealtime`
anchors it. The source updates may then stop.

The bench encoder (Python, SocketCAN) is `~/adv_inject.py` on the Pi. The `0x535` field packer
is in §2. The pibench op `time.set` (implemented) is in §7. The op table is in
`../pibench/README.md`.

---

## 2. The four time-related CAN IDs

All four are standard 11-bit IDs with an 8-byte payload. VIP_APP has **receive** descriptors for
all four. In the 25Jun19 build (image A, VIP_APP `dbdbb9da`), the four 12-byte RX descriptors are
at these addresses:

- `0x4AC34` (`0x534` local)
- `0x4AC28` (`0x535` UTC)
- `0x4B630` (`0x26B` GPS)
- `0x4B06C` (`0x4A9` sync)

The IDs are little-endian in the struct. In the Y175 build (`85759599`,
`d729fa4b`), the same four sit `0x18` earlier (`0x4AC1C`/`0x4AC10`/`0x4B618`/`0x4B054`). B0 is the
first data byte. Bit 7 is the MSB of a byte. In the "A + B" notation, A holds the most-significant
slice. [verified: `APPLY_CORRECTIONS.tsv` D3-021]

Important: the radio **receives** `0x534`/`0x535`. They are RX slot-3 descriptors
(`0x4AC34`/`0x4AC28`), not transmitted by the VIP. The FW181 (`86331656`) TX table at `0x23D1E`
(58 entries) contains no `0x534`/`0x535`/`0x26B`/`0x4A9`. In-vehicle captures show `0x534`/`0x535`
inbound only, DLC 8, ~1000 ms median. The capture `can_2026-12-04T22-44-48Z.log` shows 768 each.
The capture `sps-tool/Driving/can_2026-12-04T23-04-09Z.log` shows 285/286. On the bench, the VIP reported its own
RTC (`[J6_CDD] RTC Date/Time : 2024/6/27 …`) and ignored the injected `0x534`/`0x535` as RTC
input. The path that consumes it is the AAOS-side decode of the received UTC (§3), not the
hardware RTC. [C]

### 2.1 `0x534` local calendar / `0x535` UTC calendar

The fields are binary. The year is relative to **2000**. The worked example `0x535 = 0F 34 59
7E A3 C8 ED 12 → 2030-03-15 21:52:44` and the successful live set confirm this on the bench.

| Component | Value bits | Conversion | Per-component status bit |
|---|---|---|---|
| Year  | B0[6:0] + B1[7] | 2000 + raw | B0[7] |
| Month | B4[3:0] | January = 1 | B4[4] |
| Day   | B3[7:3] | day of month | B2[0] |
| Hour  | B3[1:0] + B4[7:5] | binary hour | B3[2] |
| Minute| B1[5:0] | binary minute | B1[6] |
| Second| B2[6:1] | binary second | B2[7] |

- The six per-component status bits were **0** in both reference examples and in the working
  injection. The AAOS VHAL copies each bit to byte 3 of its decoded record. `computeUTCTime`
  requires an available property (status 0). The consumer policy for status 1 is unverified. [?]
- On `0x535`, **B5[7] = `CellNWDateTimeAvl`** (cellular-network date/time availability). It feeds
  the availability of the *local* source. `computeUTCTime` (the UTC trusted source) reads the
  own status of the UTC property, not this bit. It is therefore **not** required for the UTC set.
  [C — Y181B §3]
- `0x534` has no recovered VIP receive descriptor for B5–B7. On `0x535`, the 23 bits after
  B5[7] also have none.

Packer (what the bench injector sends for `0x535`):
```
B0 = (y >> 1) & 0x7F                      # y = year - 2000; B0[7]=status(0)
B1 = ((y & 1) << 7) | (minute & 0x3F)     # B1[7]=year LSB; B1[6]=status(0)
B2 = (second & 0x3F) << 1                 # B2[7],B2[0]=status(0)
B3 = ((day & 0x1F) << 3) | ((hour>>3)&3)  # B3[2]=status(0)
B4 = ((hour & 7) << 5) | (month & 0x0F)   # B4[4]=status(0)
B5 = 0x80                                 # CellNWDateTimeAvl (optional for UTC set)
B6 = B7 = 0
```

### 2.2 `0x26B` GPS navigation time

The VIP receive record is `0x4B630`. `0xB64D2` reads the group. The navigation routine `0x74E16`
computes a calendar. **The year base is 2014** (different from the calendar frames).

| Bits | Meaning |
|---|---|
| B0 + B1 + B2 + B3[7:5] | milliseconds since midnight (27-bit) |
| B3[4:0] + B4[7:6] | year − 2014 (capped at 2099) |
| B4[5:0] + B5[7:5] | day of year, Jan 1 = 0 (9-bit) |
| B5[4], B5[3], B5[2] | time / day / year qualifiers — VIP converts only when **all three are 0** |

B5[1:0], B6, and B7 are unmapped. On the bench, an injection of `0x26B` (valid, qualifiers 0) produced
**no** clock change. This is consistent with §3: on this unit, the trusted source is the UTC
vehicle property, not the GPS-nav path. The GPS path also depends on the CSM_GPS calibration
mode. [C]

### 2.3 `0x4A9` time synchronization

The VIP receive record is `0x4B06C`. `TmSyncMsg = B0–B4` (unsigned big-endian 40-bit). The
comparison VHAL multiplies it by 100. Its unit and epoch are unverified, so this field yields
no usable calendar. It is untested as a setter. Other fields on the frame are wheel-distance-per-rev and
lighting flags, not time. [?]

---

## 3. The data path (CAN → AAOS clock)

Two distinct VIP↔AAOS channels carry time. **These are different channels. Do not conflate
them.**

```
Vehicle UTC (set path, CONFIRMED):
  CAN 0x535  ->  VIP decode  ->  GM VHAL UTC property 0x2141010A  (over IPC3, /dev/ipc/ipc3)
             ->  CarPropertyManager -> GM SystemTimeHandler / GmVehicleTimeSource
             ->  TimeVerifier (5 consistent advancing samples)  ->  TimeofDayService
             ->  AlarmManager -> kernel wall clock
             ->  RemoteClockManager -> rtcd -> VIP RA8900 RTC (write-back)

Hardware RTC (read path):
  VIP RA8900 (I2C 0x32)  ->  IPC logical channel 5 (/dev/ttyS1, libpal_tod)  ->  rtcd
             ->  RTC cache; first accepted report can set the kernel wall clock
```

Key AAOS properties (Y181B VHAL):

- `UTC 0x2141010A` (vehicle→trusted UTC)
- `LOCAL_TIME 0x21410109`
- `CELLULAR_NETWORK_DATE_AND_TIME_AVAILABLE 0x21201058`
- `DATE_AND_TIME 0x2141015D` (AAOS→vehicle)
- `TIME_DISPLAY_FORMAT 0x21401059` (AAOS→vehicle)

`TimeOfDayCalibrations.getTrustedTimeSource` maps `ExternalOnStarGPS → TCP_GPS`. It maps
internal GPS → `CSM_GPS`, and none → `NONE`. The packaged `CalSets.db` joins `GPS_DATA_SOURCE=2 →
ExternalOnStarGPS` (TCP_GPS). **The bench/image `GPS_DATA_SOURCE` value is `2`** (= vehicle
property UTC), so a **properly-calibrated radio is already configured for this source**.
A wiped or minimal calibration is not. **In that mode, `GmVehicleTimeSource` registers for UTC
changes and reads property `0x2141010A`**, the consumer the set path relies on. The full
AAOS-side source-selection table is in
[`../research/calibration-map/README.md`](../research/calibration-map/README.md) ("time"
rules), and it independently corroborates this. The table covers `GPS_DATA_SOURCE` 0/1/2, the
RDS path gated by `FM_RDS_Clocktime_enabled=0`, and the `auto_time_zone` half-hour-offset
rounding that yields the zone id. [C — Y181B §3; calibration-map README]

### `TimeVerifier` acceptance

1. A valid sample opens a **120 000 ms** acceptance window. With no previously verified time,
   agreement with the RTC within **3000 ms** permits immediate acceptance.
2. Otherwise `TimeVerifier` takes a baseline and requires **five** subsequent consistent
   assessments. **An identical timestamp does not advance the counter.** A difference ≥ 3000 ms from
   the monotonic projection resets baseline and counter.
3. A verified sample carries a UTC epoch and an `elapsedRealtime` anchor. Once synced, it holds
   and source updates can stop. The 2-minute window is an acquisition rule, not a permanent poll.

This is why the injected `0x535` **must tick**. A frozen value never accrues five consistent
assessments and never matches the (2024) RTC. So `TimeVerifier` rejects it permanently.

---

## 4. Other clock writers (AAOS side, Y181B static analysis)

Several components can change wall time after boot. The vehicle-UTC CAN path above is one. The
list below is complete and comes from `Y181B_aaos_datetime_analysis.txt`:

- **rtcd** (`/vendor/bin/hw/rtcd`): reads the VIP RA8900 over IPC5. Its first accepted report can
  call `settimeofday`. A build-time floor (`ro.build.date.utc`, `/system` mtime) and
  `persist.sys.clockOffset` guard the call.
- **`NewNetworkTimeUpdateService`**: GM-modified. Its trusted-time factory returns
  **`GMTrustedTime`**. `GMTrustedTime` reads the GM **TimeofDay** Binder (`com.harman.timeofday`) and
  does not issue an NTP request. An available default network can trigger a refresh. It does
  **not** supply a network time. Wi-Fi connectivity alone does not prove that the device received an
  internet NTP sample.
- **time_detector / GNSS / telephony** suggestions: the automatic-origin priority is telephony
  → network → gnss. This governs suggestions, not direct writes by rtcd or the GM service.
- **AlarmManager** writers in device policy, provisioning, setup-wizard, GMSettings, and other
  components (gated by `SET_TIME`).
- **Manual mode**: `TimeofDayService` stores `referenceUtcMs − androidWallMs` in
  `persist.sys.clockOffset`. A drift alarm that repeats every **30 minutes** refreshes the RTC,
  and refreshes Android only if its error exceeds 1500 ms. On resume, it clears the
  trusted/verification state and re-reads the RTC cache.
- **The shipped calibrated source is `ExternalOnStarGPS`.** The Telematics/CGM controller is the vehicle time
  origin that normally broadcasts the UTC the radio consumes. It is the only in-vehicle module
  with cellular plus NTP and a shared GPS feed. The bench injection poses as that
  broadcast.

The 9-byte **IPC5** RTC report (VIP→AAOS, read path) is a different layer from the CAN frame. It
uses a different year encoding. The fields are:

- the full year as an unsigned **16-bit little-endian** value at bytes 0–1
- then month/day/hour/minute/second as one binary byte each
- byte 7 as a signed offset in 15-minute units
- byte 8 bit 0 as the 24-hour flag

The Y181 APP clears both option bytes
before it queues the report. Its EEPROM time-display preference travels in a separate status
signal.

Example IPC calendar: `EA 07 0C 02 0E 25 3A 00 00 = 2026-12-02 14:37:58`. An isolated
Y181 emulation verified these queue bytes. Physical IPC timing was outside that check. The
fallback of the Y181 RTC initializer is `2025-06-19 00:00:00`. The
`2024-06-27` date above is the Y175 bench observation.

---

## 5. Bench test log

| Attempt | Frame / conditions | Result |
|---|---|---|
| 1 | `0x535` static, `auto_time=0`, minimal cal | no change |
| 2 | `0x534`+`0x535` static, `auto_time=1`, minimal cal | no change; VIP reported its own RTC (2024/6/27) |
| 3 | `0x26B` GPS static, qualifiers 0, auto_time re-sync trigger | no change |
| 4 | `0x535` static **+ CellNWDateTimeAvl=1**, full genuine cal | no change — `GmVehicleTime` still 0 in logcat |
| 5 | **`0x535` ADVANCING**, `auto_time=1`, full genuine cal | **clock set to 2029-06-15 and tracked** ✓ |

Supporting diagnostics:
- With the **minimal (13-empty) calibration**, AAOS `TimeOfDayService` evaluated **only RDS**
  (`isRdsSourceAvailable: false`, 384 hits). `GmVehicleTime` had **0** logcat hits. The
  vehicle source was not active, because it is calibration-gated. RDS (FM) is unavailable on the
  bench, so the clock stuck at the RA8900 default `2024-06-27`.
- A restore of the **full genuine 14-slot calibration** produced `ReportCalibrationState 2
  (VALID)`, then `SystemState=Run`. The vehicle trusted-time source then becomes available.
- Note on the `GmVehicleTime` = 0 logcat count: `GmVehicleTimeSource` logs and acts only on an
  *accepted* sample. So 0 hits with the **full** cal (attempt 4) means "nothing accepted yet",
  not "source inactive". The full cal has `GPS_DATA_SOURCE=2`, so the calibration selects the
  source, and the source listens. Attempt 5 proved this. The 0 hits with the **minimal** cal is the genuine gating:
  that cal does not select the vehicle source.
- With the full calibration, one difference separates a rejected set (attempt 4) from an accepted
  set (attempt 5). The `0x535` timestamp is **static vs advancing** (the Y181B
  `TimeVerifier` rule).

Verification transport: the bench used ADB only to read the clock. USB ADB (`CJUD4R243a5edf`) and
**ADB over T1 on port 9040** (source-bound to `.104`, see
[`../diagnostics/diagnosticsd_network_topology.md`](../diagnostics/diagnosticsd_network_topology.md))
both work. Neither is part of the CAN set.

---

## 6. Status / zone caveats

- **`auto_time=0` not separately tested.** The research gates automatic sources on `auto_time`.
  It is on by default, so the CAN path probably needs it. But "does 0x535 take with
  `auto_time=0`" is an open bench item. [?]
- **Y175 vs Y181B build.** The CAN `0x535` layout and the live set are **Y175 bench-confirmed**.
  The AAOS-side names and addresses (`GmVehicleTimeSource`, `TimeVerifier`, property IDs,
  `rtcd`) are from **Y181B static analysis**. The two builds differ, but the mechanism
  reproduced on Y175. [C bench / [?] cross-build]
- **Timezone is separate.** `0x535` sets UTC, the instant. The local display equals UTC plus
  the named Android zone. GM infers a zone from `local vehicle/tuner time − trusted UTC` or from
  location. The packaged `tz_version` is `005.001|2023a|001`. The GM freshness check
  `tzdataReleaseYear + 1 ≥ currentYear` fails for a clock in 2025 or later. This can suppress
  location-zone updates.

  An old tz ruleset does not invalidate the six-field vehicle UTC value.

---

## 7. pibench feature — `time.set` over CAN (implemented)

Implemented in [`../pibench/core/timesync.py`](../pibench/core/timesync.py) (`TimeSyncInjector`),
wired into the daemon as **`time.set` / `time.status` / `time.stop`**:

- `time.set` co-sends **advancing** `0x535` (UTC) plus `0x534` (local) over the acceptance
  window (default 120 s) on the co-send lane. It then self-stops. It defaults to the current
  UTC/local of the host, which sets the real time. Use `utc=`/`local=` ISO
  `YYYY-MM-DDTHH:MM:SS` for a target. Use `local=none` for UTC-only (no timezone inference).
- It never pauses the keepalive. It HOLDS ticks in these cases:
  - when not energized
  - when a lease is held
  - when a keepalive is outstanding

  This is the same policy as the power-mode repeater. It surfaces
  the preconditions (`auto_time=1`, VALID calibration). It does not enforce them.
- Zero-guessing: the frame ids and calendar layout are the inverse of the bench-verified decode.
  There are 12 unit tests in `pibench/core/test_timesync.py`.

**Automatic on keepalive start (default ON).** The same injector also starts as the first
action whenever the keepalive of the pibench lifecycle starts. This covers `energize`, `keepalive.start`,
and the auto-restore re-energize. It sends host time, as advancing `0x535` plus `0x534`, at
the default window/period. It sends this before `energize` returns and before any power-mode or
door restore step.

It is non-fatal. pibench records a start failure, and the energize continues. It does not
start when an energize fails back to idle. It leaves an explicitly started `time.set`
window in place.

Disable it with `--no-auto-timesync` or `PIBENCH_AUTO_TIMESYNC=off`. Disable it per
call with `timesync=false`. `time.set`, `time.status`, and `time.stop` stay unchanged. Unit
tests are in `pibench/core/test_lifecycle_timesync.py`. This did not run live. Only the
virtual bus and unit tests covered it.

CAN-only time set (no USB, no T1, no UDS). ctl:
`python -m pibench.core.ctl time.set` (sync to host now) or
`time.set utc=2027-01-15T12:00:00 local=none`.

---

## 8. Provenance and sources

- **Bench, 2026-12-02** — live injection on the Y175 bench radio. Results in §0, §5. Primary [C].
- [Y181 VIP CAN receive and IPC5 trace](../research/datetime/Y181_vip_can_datetime_decode.txt)
  — static decode of the four IDs and the RA8900 path. The [37 signal descriptors](../research/datetime/vip_y181_time_can_fields.tsv)
  retain the extraction layout and comparison VHAL labels.
- [`../research/datetime/Y181B_aaos_datetime_analysis.txt`](../research/datetime/Y181B_aaos_datetime_analysis.txt)
  — AAOS-side static analysis (build `W231E-Y181.3.2-SIHM22B-499.3`): rtcd, `libpal_tod`,
  `TimeofDayService`, `GmVehicleTimeSource`, `TimeVerifier`, VHAL property IDs, the clock-writer
  inventory. SHA-256 fingerprints for `rtcd`, `libpal_tod.so`, `CriticalWKSApp.apk` are in that file.
- [`../research/calibration-map/README.md`](../research/calibration-map/README.md) — the AAOS-side
  time-source selection table and tz rules (`GPS_DATA_SOURCE`, RDS, `auto_time_zone` offset
  rounding), independently derived. It corroborates §3.
- Related: [`vehicle_network.md`](vehicle_network.md) (VLAN plane, `.112` telematics/CGM),
  [`vip_ipc_ghs.md`](vip_ipc_ghs.md) (VIP↔SoC IPC).

---

## Unverified

- The 2026-12-02 bench session is a bench observation. It covers the headline results in §0
  and the §5 attempt log. The §5 log includes the injected `2029-06-15` target and the
  real-time/`America/Anchorage` set. No capture file is retained. Needs: a saved CAN + logcat
  capture of the session.
- Whether `0x535` sets the clock with `auto_time=0` — needs: a bench run with automatic time off (§6).
- Cross-build: the CAN `0x535` layout and live set are Y175 bench-confirmed. The AAOS-side
  names/addresses (`GmVehicleTimeSource`, `TimeVerifier`, property IDs, `rtcd`) are Y181B
  static analysis. Needs: a Y181 live set that confirms the mechanism on that build (§6).
- pibench auto-timesync on keepalive start: virtual-bus + unit tests only, not run live — needs: a live bench run (§7).
