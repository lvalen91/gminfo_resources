# pibench — bench-control backend (can0 owner + signal decoder)

`pibench` is the Pi-host bench-control stack. Its `can0` uses the CANable clone
with `gs_usb`. The [bench test history](../hardware/bench/current_bench.md#test-history)
gives the date of the adapter change. It also links to the earlier MDI2/Python and historical GM DPS records.

Three processes, three systemd units (`pibench/deploy/pibench-{core,web,dashboard}.service`;
entry points `pibench/{core,web,dashboard}/__main__.py`):

| Process | Role | Bind / IPC | Evidence |
|---|---|---|---|
| `pibench.core` | asyncio daemon; sole in-process owner of `can0`; RX fan-out; exclusive TX lease + co-send lane; optional DBC signal decoder; starts idle (transmits nothing) | unix socket `/run/pibench/core.sock` | `core/daemon.py:47`; `deploy/pibench-core.service:27` |
| `pibench.web` | FastAPI client of the core socket | `127.0.0.1:8088` | `web/__main__.py:15-16`; `deploy/pibench-web.service:14-15` |
| `pibench.dashboard` | FastAPI + static frontend, client of the core socket | code default `127.0.0.1:8090`; shipped unit `0.0.0.0:8090` | `dashboard/__main__.py:16`; `deploy/pibench-dashboard.service:19-20` |

- `can0` bring-up timing: 500 kbit/s, 48 MHz clock, prop=1 phase1=12 phase2=2 SJW=1 BRP=6 (`core/profile.py:35-36`).
- `pibench.core` imports only the standard library. The DBC parser is vendored `core/vendor/opendbc_can` (MIT). Third-party deps (`fastapi`, `uvicorn`, `websockets`, `pydantic`; dashboard adds `python-multipart`) are for web/dashboard only (`requirements.txt`).
- Package name `pibench` (not `platform`): a `platform/__init__.py` would shadow the stdlib `platform` module.

## HTTP routes

Every `/api` route is one core IPC op (section "IPC protocol" below). The HTTP reply is the core's envelope, returned unchanged; it is 503 when the core is unreachable, and 504 on op timeout (`dashboard/app.py:1-8`). `(D)` means destructive; the dashboard forwards it with `confirm=true` only when the request body carries it.

`pibench.web` (21 routes, `web/app.py`):

| Method | Path | Code |
|---|---|---|
| GET | `/healthz` | `web/app.py:45` |
| GET | `/api/status`, `/api/resources`, `/api/decode` | `web/app.py:50,59,67` |
| GET/POST | `/api/radio/wake` | `web/app.py:96,82` |
| GET | `/api/lifecycle` | `web/app.py:112` |
| POST | `/api/lifecycle/energize`, `/deenergize`, `/ack` | `web/app.py:124,134,140` |
| GET/POST/DELETE | `/api/lifecycle/auto-restore`, `/auto-restore/saved` | `web/app.py:150,155,162` |
| GET | `/api/vehicle/doors`, `/vehicle/power-modes` | `web/app.py:168,183` |
| POST | `/api/vehicle/door` | `web/app.py:177` |
| GET/POST | `/api/vehicle/power-mode/repeat`, POST `/repeat/stop` | `web/app.py:198,206,219` |
| POST | `/api/can/cosend` | `web/app.py:233` |
| WS | `/ws/can` | `web/app.py:241` |

`pibench.dashboard` is a standalone FastAPI app (`dashboard/app.py`). It does not mount
`pibench.web`. Its vehicle controls live under `/api/power`, `/api/doors`, `/api/door`,
and `/api/lifecycle` (not the `/api/vehicle/*` paths of `pibench.web`):

| Method | Path | Code |
|---|---|---|
| GET | `/healthz`, `/api/status`, `/api/resources`, `/api/decode` | `dashboard/app.py:108,114,119,124` |
| GET/POST | `/api/lifecycle`, `/lifecycle/energize`, `/deenergize`, `/ack`, `/auto-restore` | `dashboard/app.py:130,140,145,150,159,164` |
| GET/POST | `/api/radio/wake` | `dashboard/app.py:180,185` |
| GET/POST | `/api/power/modes`, `/power/repeat`, `/power/repeat/stop` | `dashboard/app.py:191,201,206,211` |
| GET/POST | `/api/doors`, `/door` | `dashboard/app.py:216,225` |
| POST | `/api/can/cosend` | `dashboard/app.py:236` |
| GET/POST/DELETE | `/api/time`, `/time/set`, `/time/stop` | `dashboard/app.py:247,252,257` |
| GET/POST | `/api/buttons`, `/buttons/{name}/press`, `/buttons/mute/hold-reset` (D) | `dashboard/app.py:263,272,283` |
| POST/GET/DELETE | `/api/cal/upload` (multipart, `files.py`), `/cal/uploads`, `/cal/uploads/{id}` | `dashboard/app.py:289,302,308` |
| POST | `/api/cal/preview`, `/test`, `/verify`, `/write` (D), `/erase` (D) | `dashboard/app.py:347,353,358,364,377` |
| GET/POST | `/api/elk/probe`, `/elk/check`, `/elk/enter` (D) | `dashboard/app.py:383,388,393` |
| POST | `/api/ecu/reset` (D), `/factory-reset/test`, `/factory-reset` (D) | `dashboard/app.py:398,403,408` |
| GET/POST | `/api/adb/devices`, `/adb/tcp-enable` | `dashboard/app.py:413,418` |
| GET/POST | `/api/t1/status`, `/t1/vlan/up`, `/t1/vlan/down` | `dashboard/app.py:424,434,444` |
| POST/GET | `/api/t1/capture/start`, `/stop`, `/captures`, `/captures/{id}/download`, `/capture-files`, `/capture-files/{name}` | `dashboard/app.py:458,472,481,503,518,527` |
| GET/POST | `/api/avb/streams`, `/avb/analyze`, `/avb/snapshot`, `/avb/listen`, `/listen/start`, `/listen/stop`, `/avb/stream` | `dashboard/app.py:536,549,564,584,589,594,603` |
| WS | `/ws/avb/audio` (`audio.py`), `/ws/state` (`staterelay.py`) | `dashboard/app.py:628,677` |
| GET | `/api/uart/status`, `/uart/tail` | `dashboard/app.py:715,720` |
| GET/POST | `/api/plug`, `/plug/on`, `/plug/{action}` (D) | `dashboard/app.py:727,732,741` |

The app mounts the static frontend via `StaticFiles` (`dashboard/app.py:49`).

## Features

Op index. Dispatch: `core/daemon.py:196-390`. Destructive ops require `confirm=true` (or a token) and run under the exclusive `can0` lease.

| Group | Ops | Dispatch |
|---|---|---|
| Lifecycle / power | `energize`, `deenergize`, `keepalive.start`, `keepalive.stop`, `lifecycle.ack`, `lifecycle.status`, `autorestore.status/.enable/.disable/.clear`, `radio.wake`, `radio.wake.status`, `power.modes`, `power.send`, `power.repeat.start/.stop/.status` | `daemon.py:208-237,274-313` |
| CAN time-sync | `time.set`, `time.status`, `time.stop` (`0x535` UTC + `0x534` local) | `daemon.py:316-320`; `core/timesync.py:39-45` |
| Calibration | `cal.preview`, `cal.test` (613/614 dev-link check), `cal.verify` (F182 readback), `cal.write` (destructive), `cal.erase` (destructive; RID 0249, reverts all 14 slots) | `daemon.py:367-383`; `coordinators/calibration.py:223-224,707` |
| Factory reset | `factory.reset.test` (session + SecurityAccess, stops before routine), `factory.reset` (destructive, irreversible; RID `0x0247`) | `daemon.py:388-393`; `calibration.py:50-52` |
| ECU / ELK | `ecu.reset`, `elk.probe`, `elk.check`, `elk.enter` (`elk.check`/`elk.enter` run under the lease) | `daemon.py:338,361-366,385`; `coordinators/elk.py:149-190` |
| Steering-wheel buttons (`0x526`) | `button.states`; `button.{mute,volume_up,volume_down,favorites_down,favorites_up,push_to_talk}.press`; `button.mute.hold.reset` (destructive) | `daemon.py:253-267`; `core/swc.py:92` |
| Bus / diagnostics | `status`, `ping`, `decode.snapshot`, `can.link`, `can.cosend`, `can.lease.acquire/.release`, `resources`; `subscribe` (event stream; `ctl.py watch` sends it) | `daemon.py:196-206,268-272,322-335`; `core/ctl.py:93` |
| Door (`0x4DA`) | `door.states`, `door.send` | `daemon.py:240-249` |
| T1 | `t1.status`, `t1.vlan.up/.down`, `t1.capture.start/.stop/.status` | `daemon.py:341`; `coordinators/t1.py` |
| AVB | `avb.streams`, `avb.analyze`, `avb.snapshot`, `avb.listen.start/.status/.stop`, `avb.stream.start/.status/.stop` | `daemon.py:345-349`; `coordinators/avb.py:88-107` |
| UART | `uart.status`, `uart.tail` (RX-only) | `daemon.py:338,357`; `coordinators/uart.py` |
| 12 V plug | `plug.read`, `plug.on`, `plug.off`, `plug.toggle`, `plug.cycle` | `daemon.py:353-355`; `coordinators/plug.py` |
| ADB | `adb.devices`, `adb.tcp.enable` | `daemon.py:336-338`; `coordinators/adb.py` |

## Lifecycle: idle by default, energized only on request

```
            energize (explicit)                       de-energize (explicit)
   IDLE ───────────────────────────▶ ENERGIZED ───────────────────────────▶ IDLE
   link up, observing/decoding      0x53B keepalive running                 nothing transmitted
   TRANSMITS NOTHING                set-state ops accepted
   ▲                                (power mode, door)
   └── every daemon start lands here unless auto-restore is ON
```

| State / op | Behavior |
|---|---|
| idle (default after every start) | `can0` link up; observer + decoder run; the daemon transmits no frame. `can.wire` = `idle`; `can.rx.radio_responding` reports radio frames without transmitting. |
| `energize` | If the radio is not responding (≥ 3 radio frames in the last 1.0 s, probe up to 1.5 s: `core/lifecycle.py:49,134`; `core/canbus.py:169`), the daemon runs the `radio.wake` window. It then starts the keepalive and, as its first action, the automatic CAN time-sync. If the radio does not answer, the daemon returns to idle with a reason and skips the time-sync. `wake=false` (or `keepalive.start`) skips the wake step. |
| energized | Set-state ops accepted: `power.send`, `power.repeat.start` (`0x284`), `door.send` (`0x4DA`). At idle they return `{ok:false, requires:"energized"}`. |
| `deenergize` / `keepalive.stop` | Stop power-mode repeat, forget mode, cancel a wake in flight, stop keepalive → idle. |

### Automatic time-sync on keepalive start (default ON)

- On every keepalive start (`energize`, `keepalive.start`, auto-restore), the lifecycle starts a CAN time-sync window: host time, advancing `0x535` UTC + `0x534` local, 120 s window at 0.3 s (`core/timesync.py:39-45`). This runs on the co-send lane.
- Result: `energize` result and `lifecycle.status` → `last_energize.timesync`, `auto_timesync: {enabled, last}`; progress `time.status`; `time.stop` ends it.
- The daemon records a time-sync start failure (`timesync.ok:false`), and energize continues. Already-energized `energize` is a no-op. A new automatic window replaces a running one; a user `time.set` window is kept.
- To disable it, use `--no-auto-timesync` (`daemon.py:1726`) or `PIBENCH_AUTO_TIMESYNC=off` (`daemon.py:1732`); per call `timesync=false` / `timesync=true`.
- Radio preconditions: as `time.set` (`auto_time=1`, VALID calibration); see `platform/can_datetime_and_clock.md`.

### Restart / power-loss visibility

`status.summary` is a one-line state string, also published to systemd. Examples:

```
idle; UNACKNOWLEDGED restart at 2026-12-02 03:11:22 (unclean: crash / kill / power loss, host rebooted)
energized (woke); holding run every 5s; auto-restore ON
```

- `status.daemon` = `{started_wt, uptime_s, pid, systemd_unit, n_restarts, this_start, restart_unacknowledged, unacked[], last_ack_wt}` (`core/runstate.py:96-129`).
- The daemon classifies the previous run as `clean` (SIGTERM/SIGINT marker), `fault` (self-inflicted exit marker), or `unclean` (no marker); it derives `host_rebooted` from the kernel boot id change (`runstate.py:40-43,116-127`).
- Every start sets `restart_unacknowledged` and appends to `unacked[]` until `lifecycle.ack`.
- `n_restarts`: systemd counter for the unit (null outside systemd).
- State dir `/var/lib/pibench` (`StateDirectory=pibench`; `--state-dir` / `$PIBENCH_STATE_DIR`; `daemon.py:48,78-91`). Not writable → in-memory only, `daemon.persistent=false`.

### Auto-restore (opt-in, default OFF)

- `autorestore.enable` saves the current setup to `desired.json`. It updates the saved setup on every explicit change (energize/de-energize, power mode + repeat + period, door state).
- After a restart with it ON, `energize` restores the power mode/repeat and re-sends the door state. A failed restore leaves the bench idle and keeps the saved setup; it retries only at the next start.
- `autorestore.disable` turns it off and drops the saved setup. `autorestore.clear` drops the setup and keeps the setting.
- `PIBENCH_AUTO_RESTORE=off` forces it off (`daemon.py:999`).
- `systemctl restart` with auto-restore ON returns energized; an explicit `deenergize` saves "idle".

## Owned vs. coordinated resources

| Resource | Role | How |
|---|---|---|
| `can0` | owned (in-loop) | one `CAN_RAW` socket on the event loop (`loop.add_reader`): bring-up, RX fan-out, exclusive TX lease |
| adb (radio USB) | coordinated | `adb` subprocess (`asyncio.to_thread` / `create_subprocess_exec`) |
| T1 / `end0` | coordinated | `ip` for 802.1Q subinterfaces (CAP_NET_ADMIN); supervised `dumpcap` subprocess per capture (CAP_NET_RAW); only `end0` and `end0.<vlan>` touched |
| ELK / radio-USB fastboot | coordinated; daemon yields the `can0` lease | libusb subprocess (`can0_elk.py` / `elk_raw_boot.py`) under the exclusive lease (`coordinators/elk.py:114-190`) |
| UART (VIP console) | coordinated, RX-only | daemon thread, stdlib `termios`, port opened `O_RDONLY`; device from `PIBENCH_UART_DEV` (no default; unset = stub) (`coordinators/uart.py:1-17,30`) |

ELK and calibration writes take the lease, so the keepalive pauses (`daemon.py:184-187`). `cal.write` runs lease-wrapped via the calibration coordinator (`daemon.py:381-382`; `coordinators/calibration.py`) and keeps the out-of-cgroup isolation of `calibration_write_can0.py`.

## CAN TX arbitration

- **Keepalive (energized only):** `0x53B` (InfotainmentActivationRequest), data `00 00 00 00 00 00 00 08`, every 2.0 s (`core/profile.py:29-31`). This is not in the harness profile. Only `energize` / `keepalive.start` starts it. A missed transmit echo is not fatal.
- **Backlog rule:** at most one outstanding un-echoed keepalive frame. If the echo does not arrive within 2.0 s (`canbus.py:36`), the frame stays outstanding; the daemon holds the next slots (`tx.held`) and resumes cadence from the late echo (`tx.late`). Missed slots are not replayed. Only a bus-off or dead socket aborts.
- **Exclusive lease:** one holder; acquiring the lease pauses the keepalive, and a second acquire is refused (`LeaseBusy`). There is no priority queue and no frame-level preemption.
- **Co-send lane:** one extra frame alongside the keepalive, counted, no lease (power-mode repeat, door send, time-sync, `can.cosend`). Closed while the lease is held.

## Waking the radio: `radio.wake` (explicit, lease-holding)

Wake traffic is the harness-profile cycle: 32 frames, first `0x145`, period 0.320270 s (`core/profile.py:40`; `tools/bench/pi_dashboard/deploy/harness-profile.json`). This never runs automatically.

1. Take the exclusive TX lease (keepalive pauses).
2. Adapter flush: lower and re-raise the link at pinned timing, re-read controller state, bounce again up to 5 times until ERROR-ACTIVE (`canbus.py:43,479-491`).
3. Play the cycle. End it on wake detection: after radio-originated frames arrive, continue for `hold_after` s (default 3.0, `core/wake.py:47`). The `duration` cap defaults to 40 s (`profile.py:39`). The result shows `ended: "detected"` or `"cap"`. The daemon keeps one outstanding un-echoed frame at a time. The schedule slips instead of bursting. Args: `duration=`, `hold_after=`, `flush=`, `wait=`.
4. Release the lease (keepalive resumes). No answer → adapter flushed again first.

The result appears in `state.wake` / `radio.wake.status` (`phase`, `result: woke|no-response`, `ended`, `sent`, `confirmed`, `cycles`, `wire_frames`, `wire_new_ids`, `flushed.clean`, …). `woke` requires either received foreign frames or more echoes than adapter mailboxes.

## Holding a power mode: the `0x284` repeat (explicit, co-send lane)

Requires energized. VHAL signal `58A SPMP_SysPwrModeAuth` (`core/vehicle_state.py:11`).

**Driver door** (`door.states`, `door.send state=open|closed`): `0x4DA` open = `0000000000000001`, closed = `0000000000000000`, one-shot co-send (`core/vehicle_state.py:187-209`; `gm_bench.dbc` BO_ 1242 DriverDoorOpen bit 56). The daemon refuses an unknown state. One-shots (door, `power.send`) are not queued while nothing ACKs. Each send returns the risk note: a door-open edge with power mode Off leads to display off, then Sleep, then SoC off.

- `core/vehicle_state.py` = `tools/bench/pi_dashboard/backend/vehicle_state.py` plus appended `SWC_BUTTON_STATES` (lines 212-363). CAN `0x284`, DLC 6, tester→radio (`vehicle_state.py:90-144`; `gm_bench.dbc` BO_ 644):

  | mode | data | status |
  |---|---|---|
  | `off` | `000000000000` | verified |
  | `accessory` | `000000000800` | verified |
  | `run` | `000000001000` | verified |
  | `propulsion` | `000000002000` | verified |
  | `service` | — | unverified → always refused |

  Door states are transmitted by `door.send` (`daemon.py:242-249`). Gear positions in the same module are data only; no op transmits them.
- `powermode.verified_frame()` builds frames only from `verified: True` catalog entries; ops take a mode name, never id/bytes.
- Repeat uses the co-send lane, counted as `power_mode.sends_ok / sends_failed / held` and `tx.cosends`. Only one mode runs at a time; a daemon restart clears it.
- A tick is held while the lease is held or a keepalive frame is outstanding.
- Period: default 5.0 s, min 1 s, max 3600 s (`core/powermode.py:49-51`); first frame sent immediately on start.

State: `state.power_mode = {mode, label, id, data, period_s, running, sends_ok, sends_failed, held, last, evidence}`; also `status.power_mode`. Decoded on the wire as `GM_SysPowerModeAuth.SysPwrModeAuth`.

### Is anything actually ACKing? (`can.wire`)

`tx.confirmed` counts adapter echoes (TX-mailbox acceptance), not peer ACKs. The daemon reads the controller state (`ip -details link`) at bring-up, on echo-outcome flips, and on every watchdog tick:

| `can.wire` | meaning |
|---|---|
| `ok` | keepalive echoed and controller ERROR-ACTIVE |
| `no-ack` | ERROR-PASSIVE / TX error counter saturated, or frames unconfirmed |
| `paused` | exclusive lease held |
| `bus-off` | controller bus-off (fatal) |

`status.can.link` carries raw controller state, error counters, and live bit timing. Bring-up refuses to transmit if live timing differs from the pinned values (also with `--no-bring-up`).

### Losing can0 is fatal (crash-only recovery)

On socket death (`ENETDOWN`) or bus-off, the daemon logs `can0 lost: …`, releases the bus, and exits 1. The unit sets `Restart=always`, `RestartSec=4` (`deploy/pibench-core.service:59-60`). The self-test checks this as `dead_bus_is_fatal`.

### Release semantics

On SIGTERM or fatal exit, the daemon closes the socket and lowers the link if it raised the link itself. With `--no-bring-up`, the link is left as found. The daemon drops IPC clients; it does not await them.

## Steering-wheel buttons: `0x526` press and mute-hold reset

`core/swc.py`; data `vehicle_state.SWC_BUTTON_STATES` (CAN `0x526`, DLC 8, tester→radio; one bit set) (`vehicle_state.py:282-357`):

| name | data | bit | evidence |
|---|---|---|---|
| `mute` | `0000000000800000` | b5 bit7 (C72) | `gm_bench.dbc` BO_ 1318 bit 47; `platform/can_network.md` verified-signal table |
| `favorites_down` | `0000000000400000` | b5 bit6 (C73) | bit position: `platform/can_network.md` § Signal-descriptor table decode; `runtime/boot_timing.md:307,339`. Name: owner, VIP_APP firmware |
| `favorites_up` | `0000000000200000` | b5 bit5 (C74) | as above |
| `push_to_talk` | `0000000000100000` | b5 bit4 (C75) | as above |
| `volume_down` | `0000000000080000` | b5 bit3 (C76) | `gm_bench.dbc` BO_ 1318 bit 43 |
| `volume_up` | `0000000000040000` | b5 bit2 (C77) | `gm_bench.dbc` BO_ 1318 bit 42 |
| `released` | `0000000000000000` | all zero | `platform/can_network.md` verified-signal table |

- `favorites_down`, `favorites_up`, `push_to_talk` are not in `gm_bench.dbc` / `decoder.py`. Press replies carry `evidence_tier` and `provenance`, and `button.states` carries `evidence_tier` per entry.
- VIP_APP `0x78286` (ROM; Ghidra project `0x5080c`) reads handles `0xC74`–`0xC79`. On any ==1 it dispatches `evResetLocalInfotainmentTimer`; there is no press-duration branch. The volume-up signal reader is at `0xBBE00` (owner analysis; Ghidra VIP_APP). No hold op exists for these five.
- `[SS_SWC] Mute buttons pressed` belongs to mute's `0x78236` timer-arming branch (`runtime/boot_timing.md:307`).
- `powermode.frame_from_catalog` builds frames only from verified entries; it refuses unknown, unverified, or non-pressable names. Both ops use the co-send lane.

- **`button.<name>.press`** — non-destructive, energized only, no confirm. Press frame, `dwell` (default 0.05 s, bounds 0.02–1.0 s; `swc.py:98-100`), all-zero release; the daemon retries the release; it is not queued while nothing ACKs.
- **`button.mute.hold.reset`** — destructive; gated confirm → energized → radio-responding. Co-sends mute every 0.1 s for `hold_s` (default 12, bounds 11–15 s), then release; observe 15 s; silence window 1 s (`swc.py:101-108`). VIP expiry path: `evResetRequestCSM` → `SetShutdownAndResetCSM` → `IPC_ID_RequestShutdown` → SoC shutdown/unmount → `CSM Reset`, `BRR_RESET_REASON_VIP_SOFTWARE`.
  - The outcome is evidence only: (a) a radio that was responding before sends no frame on can0 for ≥ 1 s, or (b) a UART line during the op contains `SWC Reset Button Press detected` / `evResetRequestCSM` / `CSM Reset` / `BRR_RESET_REASON_VIP_SOFTWARE` (`swc.py:112-114`; needs `PIBENCH_UART_DEV`). The hold releases early on (a) or (b). Reply: `steps:[hold, release, observe]`, `evidence`, `reset_evidence`, `verdict` (`reset-evidence` / `no-reset-evidence`), `observed`.
  - VIP-reset recovery runs only when `reset_evidence` is true; otherwise `recovery:null`.

## VIP-reset recovery (shared by `cal.write`, `factory.reset`, `button.mute.hold.reset`)

`core/recovery.py` (`Daemon._vip_reset_recovery`). The reply is the op's `recovery` field; it does not change the op's `ok`.

| Trigger | Condition |
|---|---|
| `cal.write` | write `ok` and preview classified the package modified (`0x613/0x614` XCP write); genuine write → `recovery:null` |
| `factory.reset` | genuine `71 01 02 47` |
| `button.mute.hold.reset` | `reset_evidence` true |
| `ecu.reset`, `cal.erase` | never |

Stages of one attempt (first failed stage ends the attempt) (`recovery.py:68-89`):

| Stage | Action | Bound |
|---|---|---|
| `deenergize` | stop power-mode repeat and keepalive | — |
| `settle` | idle | `SETTLE_S` = 5.0 s (asserted `ECHO_TIMEOUT_S` < `SETTLE_S` < 21.3) |
| `energize` | `energize(force_wake=True)`; `already` reply fails the stage | wake cap 40 s |
| `power_mode` | `power.repeat.start mode=run` | — |
| `run_verify` | `sends_ok` ≥ 2, last tick sent, no keepalive frame outstanding | `RUN_VERIFY_TIMEOUT_S` = 3 × 5.0 s |
| `radio` | `radio_responding`, energized, last Run tick sent, no keepalive frame outstanding | `OBSERVE_S` = 30 s after energize returned |

Escalation: if attempt 1 fails, the daemon de-energizes, runs one `plug.cycle` (default 5 s off), and makes one more attempt. If `plug.cycle` is unavailable, the second attempt runs with `cold_boot:false`; if 12 V is left off, the daemon skips the second attempt. `MAX_ATTEMPTS` = 2, at most one `plug.cycle`.

Reply: `{ok, trigger, attempts:[{attempt, cold_boot, ok, failed_stage, stages:{deenergize, settle, energize, power_mode, run_verify, radio}}], escalation:{reason, deenergize, plug_cycle} | null, final, left?, took_s, bounds}`.

Not covered: the `radio` stage is CAN-side only (no UART `evHMIReady` check); the daemon does not see a VIP reset after the 30 s observation point.

## Signal decoder (optional RX subscriber)

`core/decoder.py` (derived from `tools/bench/pi_dashboard/backend/candecode.py`) is an RX fan-out consumer, with no socket and no transmit. It runs frames through the vendored `opendbc_can` `CANParser` against `core/gm_bench.dbc`:

```
decode  = {enabled, dbc, reason, message_count, frames_decoded, short_frames, errors}
signals = {"GM_DoorAndTop": {"id": "4DA", "dir": "R", "count": 1, "raw": "0000000000000001",
                             "signals": {"DriverDoorOpen": {"raw": 1, "value": "OPEN"}, ...}}}
```

- `dir`: `T` means the daemon's own confirmed transmit; `R` means received. The `0x53B` keepalive decodes as `GM_InfotainmentActivation.InfotainmentActivationReq = 1` (`gm_bench.dbc:23-24`).
- The daemon publishes value changes immediately; it coalesces count-only updates to ≤ 1 event/s.
- `decode.snapshot` returns a per-signal citation. The daemon does not decode a frame shorter than its DBC message; it counts that frame as `short`.
- If the DBC or `vendor/` is missing or unreadable, `enabled: false` with `reason`, and the daemon runs raw-only. `--dbc PATH` / `$PIBENCH_DBC` (`daemon.py:1721`; `decoder.py:131`); `--no-decode` (`daemon.py:1724`).

## IPC protocol (unix socket, newline-delimited JSON)

The default socket is `/run/pibench/core.sock` (`daemon.py:47`). One JSON object sits on each line.

Request `{"id":N,"op":"...",...}` → `{"id":N,"ok":true,"result":...}` or `{"id":N,"ok":false,"error":"..."}`:

| op | args | result |
|---|---|---|
| `ping` | — | `{pong, version}` |
| `status` | — | `{summary, lifecycle, daemon, state, can, decode, power_mode, door, timesync, profile, resources}` (`daemon.py:198-206`) |
| `lifecycle.status` | — | `{summary, state, via, keepalive, radio_responding, last_energize, auto_restore, restore, daemon}` |
| `energize` | `wake?` (default true), `duration?`, `hold_after?`, `wait?`, `timesync?`, `force?` | wake-if-needed + keepalive + auto time-sync; returns at once unless `wait=true`. `force=true` plays the wake window without the probe (needs a profile; already-energized returns `already`) |
| `deenergize` | — | stop repeat + mode + keepalive → idle |
| `keepalive.start` / `keepalive.stop` | `timesync?` (start only) | energize without wake / same as `deenergize` |
| `lifecycle.ack` | — | clear the unacknowledged-restart flag |
| `autorestore.status` / `.enable` / `.disable` / `.clear` | — | restore-after-restart setting and saved setup |
| `door.states` | — | verified `0x4DA` states, with risk note |
| `door.send` | `state` (`open`/`closed`) | one-shot co-send; energized only |
| `button.states` | — | verified `0x526` frames, press/hold limits |
| `button.mute.press` / `button.volume_up.press` / `button.volume_down.press` | `dwell?` (default 0.05, 0.02…1.0) | press → dwell → release; energized only; `{refused:true}` unknown/unverified; `{requires:"energized"}` at idle |
| `button.favorites_down.press` / `button.favorites_up.press` / `button.push_to_talk.press` | `dwell?` | same press on b5 bit6 / bit5 / bit4 (C73/C74/C75); reply adds `evidence_tier` + `provenance` |
| `button.mute.hold.reset` | `confirm=true` (or `token`), `hold_s?` (default 12, 11…15) | destructive; `{steps:[hold, release, observe], evidence, reset_evidence, verdict, observed, recovery}` |
| `decode.snapshot` | — | every DBC message: seen/dir/count/age/raw + signals with provenance |
| `can.link` | — | controller state / error counters / bit timing |
| `radio.wake` | `duration?` (default 40), `hold_after?` (default 3), `flush?`, `wait?` | start the wake window; needs `--profile` |
| `radio.wake.status` | — | `{running, phase, result, sent, confirmed, wire_frames, …}` |
| `power.modes` | — | mode catalog with `verified`, frame, evidence/`reason`, repeat limits |
| `power.repeat.start` | `mode`, `period?` (default 5, 1…3600) | start/replace repeat (energized only) |
| `power.repeat.stop` | — | stop (idempotent; never transmits) |
| `power.repeat.status` | — | current `power_mode` state |
| `power.send` | `mode` | one co-send of a verified mode frame |
| `time.set` | `utc?` / `local?` (ISO or `now`; `local=none` = UTC-only), `window?` (default 120 s), `period?` | co-send advancing `0x535` + `0x534`; held when not energized. See `platform/can_datetime_and_clock.md` |
| `time.status` / `time.stop` | — | `timesync` state / stop |
| `resources` | — | owned-vs-coordinated table |
| `can.cosend` | `id` (hex), `data` (hex), `ext?` | co-send result |
| `can.lease.acquire` | `holder`, `timeout?` | `{ok, token}` or `{ok:false, busy:true}` |
| `can.lease.release` | `token` | `{ok, released}` |
| `adb.devices` / `elk.probe` / `uart.status` | — | coordinator result |
| `elk.check` / `elk.enter` | — | ELK USB dev-mode check / entry under the lease (`coordinators/elk.py:149-190`) |
| `adb.tcp.enable` | — | `adb tcpip 9040` (`coordinators/adb.py:28`) → adbd restart → source-bound loopback relay (upstream socket bound to the `end0.5` address) → `adb connect 127.0.0.1:<relay port>`. Gated energized + radio-responding; no confirm. Preconditions: USB device in `device` state; VLAN-5 subinterface up with an address whose last octet is in `FIREWALL_VLAN5_SRC_HOSTS` = (102, 104, 106, 109, 112) (`adb.py:41`). Idempotent (`{already_connected:true}`). Reply `{endpoint, adb_serial, relay:{listen,source,target}, steps:[tcpip, relay, connect]}`. Radio firewall rule for dport 9040: `-A INPUT -i vlan5 -p tcp -s 192.168.1.104 -d 192.168.1.100 --dport 9040 -j ACCEPT` (`/Volumes/Y181B_cleanroom/os/system/etc/iptables.rules:17`); `.102/.106/.109/.112` have no 9040 accept rule there |
| `t1.status` | — | `end0` carrier / operstate / MAC + every 802.1Q subinterface (`name`, `vlan`, `link`, `addresses`) |
| `t1.vlan.up` | `id` or `vlan` (1…4094), `addr?` (default `$PIBENCH_T1_VLAN<id>_ADDR`), `ipv6?` | idempotent create + up of `end0.<id>` (+ address); `{iface, created, steps, state}` |
| `t1.vlan.down` | `id` or `vlan`, `remove?` | bring `end0.<id>` down; `remove=true` deletes it |
| `t1.capture.start` | `iface?` (default `end0`) or `vlan?`, `filter?`, `seconds?`, `maxpkts?`, `out?`, `unbounded?` | supervised `dumpcap`; `{id, out, pid, argv, …}` |
| `t1.capture.stop` | `id` (or `capture`) or `all=true` | SIGINT; final packet count / size / duration |
| `t1.capture.status` | `id?` (or `capture?`) | no id: all captures: `out`, `packets`, `dropped`, `size_bytes`, `duration_s` |
| `avb.streams` | — | firmware-derived CSM AVTP stream table (`stream_id`, `name`, `direction`, `dmac`, `channels`, 0-based `positions`, seen-on-wire). No I/O |
| `avb.analyze` | `file` (`.pcap` in T1 capture dir) or `capture` / `id`; `stream?`, `buckets?` (1…600), `max_frames?` | read-only pcap decode: per stream `kind` (`aaf` / `crf_d6`), `dmac`/`vlan`, `frames`, `pps`, `seq_gaps`, header fields + raw bytes; per AAF position `nonzero_samples`, `peak`, `first_active_s` / `last_active_s` (+ `timeline`); `gptp` summary; `presentation_lead` when gPTP present |
| `avb.listen.start` | `vlan?` or `iface?` (default `end0.2`), `positions?` (default `0,1,2,3,4,5`), `device?` (default `plughw:CARD=Headphones,DEV=0`), `seconds?` (1…86400), `stats?` (1…60, default 2), `buffer_us?`, `pipe_bytes?`, `play?` | start the `avb_listen.py` child; refused with `already_running` while one runs (`avb.py:84-86,1187,1213`) |
| `avb.listen.status` | — | `{running, listener}`: `state`, `stats`, `peaks[]`, `final`, `tail`; `handoff` |
| `avb.listen.stop` | — | SIGINT script + `aplay` (process group; leftovers SIGKILLed), `{stopped, final, listener}` |
| `avb.stream.start` | `vlan?` or `iface?`, `positions?`, `seconds?` (1…86400), `stats?` (1…60), `pipe_bytes?` (4096…1048576) | same script with `--no-play`: stereo S16_LE 48 kHz downmix into a named pipe (`stream.fifo`); a running `avb.listen` is stopped and restored when the stream ends (`avb.py:98-107`; `ctl.py:48-49`) |
| `avb.stream.status` / `avb.stream.stop` | — | as `avb.listen.status` / `.stop` for the stream (stats add `fifo_bytes_per_s`, `fifo_dropped`, `fifo_open`) |
| `avb.snapshot` | `seconds?` (1…60, default 5), `vlan?` or `iface?`, + `avb.analyze` options | capture via `t1.capture.start` (filter `ether proto 0x88f7 or vlan 2`) then `avb.analyze`; pcap kept (`avb.py:188,192,984`) |
| `plug.read` | — | `{ok, on}` from `chip-tool onoff read on-off <node> <ep>`; sets `state.bench.powered_12v` |
| `plug.on` | — | `chip-tool onoff on <node> <ep>`; no confirm |
| `plug.off` | `confirm=true` (or `token`) | destructive: cuts radio 12 V |
| `plug.toggle` | `confirm=true` (or `token`) | destructive: toggle, then read |
| `plug.cycle` | `confirm=true` (or `token`), `delay?` (default 5, 1…60) | destructive: off → wait → on; `{steps:[off,on]}` |
| `uart.tail` | `n` (default 40), `since` (seq) | last VIP console lines |
| `factory.reset.test` | — | `factory_reset_can0.py` without `--confirm`: extended session + level-1 SecurityAccess, stops before `31 01 02 47`; lease-wrapped |
| `factory.reset` | `confirm=true` (or `token`) | destructive, irreversible: RID `0x0247` (`factory_reset_can0.py --confirm`) behind modified-`0x20D` byte4 bits5-7=2 VIP gate; gated confirm + energized + radio-responding; auto-recovery on genuine `71 01 02 47`. See `research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md` |

Event subscription: `{"op":"subscribe","topics":["state","can"]}` → ack, then `{"event":"can","can":{...}}` and `{"event":"state","state":{...}}` lines.

Stdlib client: `python -m pibench.core.ctl status`, `… ctl decode.snapshot`, `… ctl watch can state [--count N]` (sends `subscribe`, `ctl.py:93`), `… ctl can.cosend id=4DA data=…` (`--socket` / `$PIBENCH_SOCKET`).

## T1: VLANs and capture

`end0` (`PIBENCH_T1_IFACE`, default `end0`, `coordinators/t1.py:60`) is the link to the radio, up, with no IP. VLAN map (`t1.py:7-12`; `platform/ethernet_networking.md` §3): VLAN 5 = `192.168.1.0/24`, VLAN 4 = `172.16.4.0/24`, VLAN 2 = AVB audio + gPTP.

- **`id` vs envelope:** a JSON-number `id` is the request envelope. A string `id` (from `ctl.py`) is an argument. JSON clients use `vlan` / `capture`.
- **Interface guard:** the daemon accepts only `end0` or `end0.<1…4094>`. It only reads or captures `end0`; it never creates, brings up or down, addresses, or deletes it. `vlan.up`/`vlan.down` verify that an existing `end0.<id>` is an 802.1Q subinterface of `end0` with that id.
- **`t1.vlan.up id=N [addr=…]`:** `ip link add link end0 name end0.N type vlan id N` (skipped if present), `ip link set dev end0.N addrgenmode none`, `ip link set dev end0.N up`, `ip addr add <addr> dev end0.N` (`t1.py:389-401`). If setting `addrgenmode none` fails, the daemon does not bring up the link (`ipv6=true` skips the step).
- **Addresses:** from `addr=` or `PIBENCH_T1_VLAN<id>_ADDR` (`t1.py:354`). VLAN 5 map: `.100` radio/IHU, `.101` ADB, `.102` TCP_ETH, `.103` AMP_ETH, `.106` IPC, `.107` CGM host, `.112` CGM_ETH (`t1.py:7-8`). The code does not check for collisions.
- **`t1.capture.start`:** `dumpcap -i <iface> -F pcap -B 16 -q -w <out> [-a duration:N] [-c N] [-f <filter>]` (`t1.py:475`), own session, argv list. Filter: one argv element, whitelist `^[A-Za-z0-9 .:/()\[\]!=<>&|+*,_-]+$` (`t1.py:74`). With no `seconds` (1…86400) or `maxpkts`, a 600 s limit applies; `unbounded=true` lifts it; at most 4 run concurrently (`t1.py:77-80`). `stop` sends SIGINT. `packets` stays `null` while running.
- **Output dir:** `out=` (absolute existing dir, `.pcap`, no overwrite); otherwise `$PIBENCH_T1_CAPTURE_DIR`; otherwise `$PIBENCH_STATE_DIR/captures`; otherwise `pibench-captures` in the system temp dir (`t1.py:174-180`).
- **dumpcap permission:** it inherits ambient `CAP_NET_RAW`. If installed `root:wireshark 0750` with file caps, the service user must be in group `wireshark` (or use `setcap cap_net_raw,cap_net_admin+eip`). On failure: `{ok:false, permission:true}`. `PIBENCH_DUMPCAP` overrides the binary (`t1.py:184`).

## AVB: decoding the audio streams

`core/coordinators/avb.py`: IEEE 1722 AVTP decode of VLAN 2 traffic; the wire format and stream table are cited in `platform/avb_audio_transport.md` §11. This is receive/analyze only: it opens no socket and builds no frame; live capture runs via `t1.capture.start`.

- **Wire format:** IEEE 1722a Draft 6 (`compatibility.audio=d6_1722a`, `avb.py:8`): AAF sample-rate code 5 = 48 kHz; the channel count sits in the last header word; subtype `0x05` = Draft 6 clock-reference stream (one 64-bit gPTP timestamp per 64 samples). The decoder reports `layout` and raw header bytes.
- **Capture point:** `end0` captures keep the 802.1Q tag; `end0.2` captures do not. The decoder detects this per frame. Only parent captures contain gPTP (untagged), which `presentation_lead` requires.
- **Positions are 0-based** in `avb.*` output (`platform/avb_audio_transport.md` §5 is 1-based).
- **`avb.analyze`:** `capture=<id>` or `file=` inside the T1 capture dir (symlinks resolved). `buckets=N` adds a per-position timeline. `max_frames` defaults to 500000; a `truncated` flag applies. The daemon refuses pcapng (`avb.py:184,267,924-926`).
- **`avb.snapshot`:** capture + decode in one call; ≤ 60 s.
- **`avb.listen.*`:** supervises `tools/bench/avb_listen.py` (AF_PACKET reader on `end0.2`, downmix position 0 → L, 1 → R, others into both at half gain, clamped, piped to `aplay`; `tools/bench/avb_listen.py:189,343`). Script path: `PIBENCH_AVB_LISTEN` (`avb.py:749`), else next to `PIBENCH_BENCH_CAN_DIR`, else package-relative. Permissions: ambient `CAP_NET_RAW` from `pibench-core.service:18`. `/dev/snd` access requires `SupplementaryGroups=audio` in a local unit drop-in; the shipped unit and `install-units.sh` do not set it (`avb.py:231`). Only one listener runs at a time. The interface must exist (`t1.vlan.up id=2`). A daemon stop also stops the listener.

## Bench 12V plug (`plug.*`)

`chip-tool` drives a Matter plug that supplies the radio 12 V. `plug.*` ops do not depend on energized / radio-responding state; `plug.off`, `plug.toggle`, `plug.cycle` need `confirm=true` (or token).

- Each call runs off-loop, one at a time, with a timeout of 40 s (`PIBENCH_PLUG_TIMEOUT`, min 5 s; `plug.py:43,97`). Only a `plug.*` op starts it.
- `plug.read` parses `OnOff: TRUE|FALSE` or `Data = true|false` (`plug.py:48-49`). `on`/`off` succeed on exit status; a read follows `toggle`.
- `plug.cycle`: if `off` fails, nothing else happens; if `on` fails, the reply states 12 V OFF.
- The last known state is `state.bench.powered_12v`; it never blocks `energize`.
- Env: `PIBENCH_CHIP_TOOL` (default `chip-tool`), `PIBENCH_PLUG_NODE` (default 315), `PIBENCH_PLUG_ENDPOINT` (default 1), `PIBENCH_CHIP_STORAGE` (`--storage-directory`) (`plug.py:41-45,92,105`). Cycle delay default 5 s, 1–60 s.

## Remote screen mirror (`tools/bench/bench_scrcpy.sh`)

This is a workstation-side script. It runs `scrcpy` over the radio's USB adb session through the Pi's adb server. Usage: `tools/bench/bench_scrcpy.sh [scrcpy args...]`.

- It uses `--force-adb-forward --tunnel-port=N` with SSH tunnels for the adb-server port and scrcpy's data port (`bench_scrcpy.sh:102`); the tunnels open idempotently.
- It calls `adb.tcp.enable` first (non-fatal).
- Env: `PIBENCH_HOST` (default `pibench`), `PIBENCH_ADB_SERVER_PORT` (default 15037), `PIBENCH_SCRCPY_PORT` (default 27183), `PIBENCH_USB_SERIAL` (no default; auto-detected when exactly one USB device) (`bench_scrcpy.sh:36-39`).

## Run it

Offline (virtual bus):

```sh
python -m pibench.core --self-test            # ack mode, exit 0 = pass
python -m pibench.core --self-test --no-ack   # no-ack-resilience mode, exit 0 = pass
python -m pibench.core --null                 # virtual bus until Ctrl-C
```

Modes: `daemon.py:1714-1717`. In dev modes, the socket defaults to a per-user path under `$XDG_RUNTIME_DIR` (or system temp dir); `--socket` / `$PIBENCH_SOCKET` override this.

| mode | simulates | checks | must hold |
|---|---|---|---|
| `ack` (default) | bus with a radio that wakes on `0x145` | 26 | `energize` wakes (ends on detection), then keepalive confirms; observer sees it as `T` |
| `no-ack-resilience` | radio absent / asleep | 20 | `energize` fails back to idle; after `keepalive.start` first frame skipped, then held at one outstanding (`held>0`, `skipped==1`, `dropped==0`); late echo resumes cadence |

Self-test (`python3 -I -B`, repo root on `sys.path`): both scenarios exit 0, with 26/26 and 20/20 checks ok.

Both modes check: idle baseline (`idle_baseline_transmits_nothing`: 1.2 s, zero frames, TX counters 0, `can.wire = idle`, `power.*` / `door.send` refused `requires: energized`), restart flag + `lifecycle.ack`, `deenergize` (2.3 s silence), injected `0x4DA` decoded as named signal, missing-DBC degrade, `can.wire` `ok` / `no-ack`, co-send, lease pause/refuse/resume, unix-socket `status` round-trip, `radio.wake` on a synthetic cycle, power-mode repeat refusals and replacement, and `dead_bus_is_fatal`. Ack mode adds door send, wake skipped when already responding, unclean/clean restart with auto-restore off, auto-restore on/off, and `wake_ends_on_detection`.

Import: the unit sets `PYTHONPATH=/opt/pibench/src` (`deploy/pibench-core.service:57`).

On the Pi:

```sh
python -m pibench.core                 # brings can0 up at pinned timing, serves the socket
python -m pibench.web                  # FastAPI client on 127.0.0.1:8088
```

Transient-unit form with the same privileges as `pibench-core.service`:

```sh
sudo systemd-run --unit=pibench-core-smoke -p Type=notify -p NotifyAccess=main -p WatchdogSec=60 \
  -p User=$USER -p "AmbientCapabilities=CAP_NET_ADMIN CAP_NET_RAW" \
  -p RuntimeDirectory=pibench -p RuntimeDirectoryMode=0750 \
  -p Environment=PYTHONPATH=$HOME/pibench-test -p Environment=PIBENCH_SOCKET=/run/pibench/core.sock \
  /usr/bin/python3 -m pibench.core
PYTHONPATH=~/pibench-test python3 -m pibench.core.ctl status
sudo systemctl stop pibench-core-smoke
```

The daemon runs `ip link` directly (root or ambient `CAP_NET_ADMIN`), with `sudo -n` as a fallback. The bring-up log line records which one ran (`privilege`).

Only one process may transmit the `can0` keepalive. Do not run `pibench-can-keepalive.service` (in `tools/bench/pi_dashboard/deploy/`) together with `pibench.core`.

## systemd units (`pibench/deploy/`)

| Unit | Settings | Evidence |
|---|---|---|
| `pibench-core.service` | `Type=notify`, `WatchdogSec=60`, `AmbientCapabilities=CAP_NET_ADMIN CAP_NET_RAW`, `RuntimeDirectory=pibench` (mode 0750), `StateDirectory=pibench`, `Wants=`/`After=sys-subsystem-net-devices-can0.device`, `Restart=always`, `RestartSec=4`; no `SupplementaryGroups` | `deploy/pibench-core.service:3-4,10,12,18-20,24,59-60` |
| `pibench-web.service` | `Wants=`/`After=pibench-core.service`; `127.0.0.1:8088` | `deploy/pibench-web.service:3-4,14-15` |
| `pibench-dashboard.service` | `Wants=`/`After=pibench-core.service`; `PIBENCH_DASHBOARD_HOST=0.0.0.0`, port 8090; no authentication; exposes destructive ops | `deploy/pibench-dashboard.service:3-4,19-20` |

`User=__PIBENCH_USER__` and the paths are placeholders; the install fills them in (`deploy/install-units.sh`).

## Host and legacy reference stack

| Item | Value | Evidence |
|---|---|---|
| OS | Fedora | user-observed |
| `tools/bench/pi_dashboard/` | legacy reference stack (backend, deploy units, dashboard); not deployed on the Fedora Pi | user-observed |
| DBC | `pibench/core/gm_bench.dbc` is the single DBC source; it is byte-identical to the legacy `tools/bench/pi_dashboard/backend/gm_bench.dbc`, sha256 `27f004fec06b1837c258590afc9dbab6744192873f415484fe42dad7ebf5277f` | `cmp`; `shasum -a 256` |

## Unverified

- `can0` down/up did not re-enumerate the gs_usb device — needs: kernel log from the Pi.
- Silent bus with unconditional keepalive queue: ~24 stale frames and 80 `ENOBUFS` drops in 4 minutes — needs: retained daemon/kernel log.
- With the one-outstanding rule a silent bus settles at `outstanding 1, dropped 0`; live bus `confirmed +1 / 2 s` — needs: retained `status` output.
- Single link bounce leaves a stale frame (`gs_usb … Unexpected unused echo id`); first 40 s wake attempt blocked behind it — needs: retained kernel log.
- `hold_after` 3 s is the amount observed to wake and hold the radio — needs: retained wake log.
- Run held the display on for 10+ minutes at the 5 s repeat default; display on 4 s after first Run frame — needs: retained log/video of that run.
- On a silent bus the first 3 keepalive frames echo, then none — needs: retained `status`/candump log.
- Bare socket close leaves the adapter retransmitting on a no-ACK bus — needs: retained capture.
- VIP asleep: keepalive alone → ERROR-PASSIVE (TX error counter 128), no foreign frames, ADB/T1 silent — needs: retained `ip -details link` and candump log.
- `radio.wake` took the bus to ERROR-ACTIVE with 40 radio-originated IDs, T1 traffic resumed, display on; keepalive then held it — needs: retained candump + T1 pcap of that run.
- Bench test 2026-12-03: favorites down/up and push-to-talk press each produced `[SS_LOG] evt=evResetLocalInfotainmentTimer` on VIP UART at send time; 3 s control window no growth; no `[SS_SWC]` line, no adb logcat line — needs: retained UART + adb logs of that test.
- Mute arming-to-reset interval 9.998–9.999 s — needs: retained UART capture with timestamps.
- After a modified `cal.write`: `power.repeat.status` `{sends_ok:0, held:27}`; VIP UART on both following boots `evSuspendFault` → `evUnmountTimeout` → `FAILURE DETECTED: Unmount Timeout` → `CSM_Sleep` at ~21.3 s VIP uptime — needs: retained bench UART log (the in-vehicle sequence at `in-vehicle/sps-tool/Driving/uart_2026-12-04T23-04-10Z.log:8764-8777` is at 30.59 s uptime, not this bench event).
- `adb forward` binds `127.0.0.1` on the server (`--tunnel-host` connection refused off-host); radio adbd serves USB and TCP simultaneously — needs: retained session log.
- chip-tool Matter session takes ~5–25 s — needs: timed log.
- Signal decoder, pinned-timing verification, `can.wire`, link-lowering release, fatal-on-can0-loss, transient-unit bring-up run on the live bus — needs: retained live run logs.
- Idle-by-default lifecycle, restart visibility, auto-restore, `0x4DA` door send, re-bounce flush and end-on-detection run on the live bus — needs: retained live run logs.
- T1 ops (`t1.*`, `avb.*`) run against live T1 — needs: retained daemon log or pcap produced by `t1.capture.start`.
