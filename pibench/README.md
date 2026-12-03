# pibench — centralized bench-control backend (the can0 owner + signal decoder)

A clean, consolidated replacement for the scattered `tools/bench/*` scripts and the
subprocess-spawning dashboard. **Two processes, two systemd units:**

- **`pibench.core`** — a long-lived daemon, one asyncio event loop, the **sole in-process owner
  of `can0`**: it brings the CANable up at the pinned 500 kbit/s timing, fans received frames
  out to subscribers, and arbitrates transmit through **one exclusive lease + an accounted
  co-send lane**. It starts **idle — transmitting nothing**; waking the radio, the `0x53B`
  keepalive and every vehicle-state frame are explicit ops (see *Lifecycle*). An optional read-only
  **signal decoder** rides the same fan-out and publishes named signals into the observable
  state store. Everything is served over a unix-domain socket. **stdlib only** — the hardware
  owner has the smallest possible dependency surface (the decoder's DBC parser is vendored
  pure Python, not a pip dependency).
- **`pibench.web`** — a separate FastAPI process that is *only a client* of the core over that
  socket. A web crash, reload, or OOM never drops `can0` ownership.

> **Why `pibench/` and not `platform/`?** `platform` is both this repo's documentation directory
> (`platform/*.md`) **and** a Python standard-library module. Making it an importable package
> (`platform/__init__.py`) would shadow the stdlib `platform` and break dependencies and the
> `python -m` smoke command. `pibench` matches the rest of the stack (`pibench` host alias,
> `pibench-*` units, `/run/pibench/`, `/var/lib/pibench/`). Renaming is a one-liner if desired.

## Features

A categorized index of every op the core supports today (full details, args and reply shapes
are in the IPC protocol's op table below and the sections each row links to; `cal.*`/`ecu.reset`/
`factory.*` usage is also summarized at the top of `core/ctl.py`). Every destructive op requires
`confirm=true` (or a token) and runs under the exclusive can0 lease; every CAN id/byte value any
op sends traces to a cited bench doc (zero-guessing — nothing here is inferred).

- **Lifecycle / power** — `energize` / `deenergize` / `keepalive.start` / `keepalive.stop`
  (idle ↔ energized: wake-if-needed + the `0x53B` keepalive holding the SoC; see *Lifecycle*);
  `power.repeat.start` / `.stop` / `.status`, `power.send`, `power.modes` (hold or one-shot a
  verified `0x284` power mode, e.g. Run; see *Holding a power mode*); `radio.wake` / `.status`
  (the explicit startup window; see *Waking the radio*); `autorestore.status` / `.enable` /
  `.disable` / `.clear`, `lifecycle.ack`, `lifecycle.status` (restart/crash-recovery bookkeeping;
  see *Restart / power-loss visibility* and *Auto-restore*).
- **CAN time-sync** — `time.set` / `time.status` / `time.stop`: sets the AAOS clock + timezone
  over CAN alone (advancing `0x535` UTC + `0x534` local; bench-proven), and now **auto-starts as
  the first action whenever the keepalive starts** (energize or restore) — see *Automatic
  time-sync on keepalive start* and `platform/can_datetime_and_clock.md`.
- **Calibration** — non-destructive: `cal.preview` (genuine-vs-modified classification, no bus),
  `cal.test` (613/614 VIP dev-link check), `cal.verify` (F182 readback). Destructive: `cal.write`
  (package dir or a single header-routed file; an `ok` write on the modified `0x613/0x614` path
  is followed by the shared *VIP-reset recovery*), `cal.erase` (RID 0249, reverts all 14 slots;
  no recovery, stays energized).
- **Factory reset** — `factory.reset.test` (non-destructive dry run: session + SecurityAccess
  only, stops before the routine); `factory.reset` (**destructive + irreversible**: RID `0x0247`
  full AAOS user-data wipe behind the modified-`0x20D` VIP gate, followed by the shared
  *VIP-reset recovery*). See the IPC
  op table and `research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md`.
- **ECU / ELK** — `ecu.reset` (UDS ECUReset → VIP reboot, SoC drops to idle); `elk.probe` /
  `elk.check` / `elk.enter` (ELK USB dev-mode entry).
- **Steering-wheel buttons (`0x526`)** — `button.states` (catalog); `button.mute.press`,
  `button.volume_up.press`, `button.volume_down.press` (**non-destructive** short press: press
  frame, 50 ms, all-zero release; energized, no confirm); `button.favorites_down.press`,
  `button.favorites_up.press`, `button.push_to_talk.press` (same short press; bit position from
  the repo's firmware C72–C77 analysis, button name identified by the owner from VIP_APP
  firmware; VIP action = `0x78286` → `evResetLocalInfotainmentTimer` (owner analysis), live UART-corroborated,
  no named SWC log line, no adb event, AAOS effect undocumented; no hold variant); `button.mute.hold.reset`
  (**destructive**: holds the mute input past the VIP's ~10 s timer → VIP software reset and SoC
  restart; a raw CAN input, not the UDS `ecu.reset`; confirm + energized + radio-responding; reset
  claimed and auto-recovered only on observed evidence). See *Steering-wheel buttons*.
- **Bus / diagnostics** — `status`, `ping`, `decode.snapshot` (every DBC signal with provenance),
  `can.link`, `can.cosend`, `can.lease.acquire` / `.release`, `watch` (streamed event subscription).
- **Bench peripherals** — `door.send` / `door.states` (`0x4DA`); `t1.status`, `t1.vlan.up` /
  `.down`, `t1.capture.start` / `.stop` / `.status` (T1 Ethernet, 802.1Q VLANs, supervised
  `dumpcap`; see *T1: VLANs and capture*); `avb.streams`, `avb.analyze`, `avb.snapshot`
  (receive/analyze-only IEEE 1722 AVTP decode of T1 VLAN 2 captures: stream inventory, AAF
  per-position activity, clock-reference / gPTP timing; see *AVB: decoding the audio streams*);
  `avb.listen.start` / `.status` / `.stop` (supervised receive-only `tools/bench/avb_listen.py`
  child: `csm_amp` out the Pi's 3.5 mm jack, no sudo);
  `uart.status` / `.tail` (RX-only VIP console reader);
  `plug.read` / `.on` / `.off` / `.toggle` / `.cycle` (bench 12V Matter plug; see *Bench 12V
  plug*); `adb.devices`, `adb.tcp.enable` (switch the USB-authorized radio adbd into TCP mode on
  its verified T1 listener — port `9040` — then connect over the Vehicle LAN through a source-bound
  loopback relay; energized + radio-responding, no confirm).

## Lifecycle: idle by default, energized only on request

```
            energize (explicit)                       de-energize (explicit)
   IDLE ───────────────────────────▶ ENERGIZED ───────────────────────────▶ IDLE
   link up, observing/decoding      0x53B keepalive running                 nothing transmitted
   TRANSMITS NOTHING                set-state ops accepted                  radio may sleep
   radio may sleep                  (power mode, door)
   ▲
   └── every daemon start lands here (boot, restart, crash) unless auto-restore is ON
```

| state / op | what happens |
|---|---|
| **idle** (default, and after every start) | The daemon owns `can0` (link UP) and runs the observer + decoder. **No keepalive, no frame of any kind.** `can.wire` reads `idle`; `can.rx.radio_responding` still tells you — without transmitting — whether the radio's own frames are arriving. |
| **`energize`** | If the radio is not already responding (≥ 3 of its frames in the last second, listened for up to 1.5 s), wake it with the `radio.wake` startup window (ends on detection, `duration` = cap). Then **start the keepalive** and, as its **first action**, the **automatic CAN time-sync** (see below). If the radio does not answer, nothing is left transmitting: back to idle with the reason (and no time-sync is started). `wake=false` (or `keepalive.start`) skips the wake step. |
| **energized** | The keepalive holds the SoC. Only now are the **set-state** ops accepted: `power.send` / `power.repeat.start` (`0x284`) and `door.send` (`0x4DA`) — verified frames only. At idle they come back `{ok:false, requires:"energized"}`, nothing sent. |
| **`deenergize`** | Stop the power-mode repeat and forget the mode, cancel a wake in flight, stop the keepalive → idle. `keepalive.stop` is the same op: *energized* **is** *the keepalive is running*, so there is no state in which a repeat transmits with the keepalive off. |

### Automatic time-sync on keepalive start (default ON)
Whenever the keepalive starts — `energize`, `keepalive.start`, or the auto-restore re-energize —
the lifecycle's first action is to start a CAN time-sync window, exactly what a bare `time.set`
does: host time, **advancing** `0x535` UTC + `0x534` local, the injector's default 120 s window at
0.3 s. It runs before `energize` returns and before any set-state op or restore step (power mode,
door). It is the same `TimeSyncInjector` on the co-send lane, so it never pauses the keepalive (a
tick is held while a keepalive frame is outstanding or the lease is held).

- The outcome is in the `energize` result and `lifecycle.status` → `last_energize.timesync` /
  `auto_timesync: {enabled, last}`; progress is `time.status` as usual, `time.stop` ends it early.
- **Never fatal:** a time-sync that cannot be started is recorded (`timesync.ok:false`) and the
  energize carries on. A failed energize (back to idle) starts none. An `energize` on an
  already-energized bench is a no-op and does not re-trigger it.
- An earlier automatic window still running is replaced; a window you started yourself with
  `time.set` (e.g. a target time set while idle, held until energized) is **kept**, not replaced.
- **Disable:** `--no-auto-timesync` on the daemon, or `PIBENCH_AUTO_TIMESYNC=off` in the unit; per
  call, `energize timesync=false` / `keepalive.start timesync=false` (`timesync=true` forces it
  for one call when the default is off).
- The radio-side preconditions are those of `time.set` (`auto_time=1`, VALID calibration); see
  `platform/can_datetime_and_clock.md`.

### Restart / power-loss visibility
A restart drops the bench back to idle, so it must be impossible to miss. `status.summary` is the
one-line answer, also published to systemd (`systemctl status` shows it):

```
idle; UNACKNOWLEDGED restart at 2026-12-02 03:11:22 (unclean: crash / kill / power loss, host rebooted)
energized (woke); holding run every 5s; auto-restore ON
```
- `status.daemon` = `{started_wt, uptime_s, pid, systemd_unit, n_restarts, this_start, restart_unacknowledged, unacked[], last_ack_wt}`.
- **Clean vs. unclean:** on SIGTERM/SIGINT the daemon writes a clean-stop marker into
  `run.json`; a self-inflicted exit (can0 lost / bus-off) writes a fault marker. At the next start
  the previous record is classified **`clean`**, **`fault`**, or — no marker at all —
  **`unclean`** (crash, `kill -9`, watchdog abort, or the power went away). `host_rebooted`
  (kernel boot id changed) separates a power loss / hard reset from a daemon-only crash.
- **Every start is flagged** (`restart_unacknowledged`) and stays flagged, accumulating in
  `unacked[]`, until **`lifecycle.ack`**. The flag survives further restarts.
- `n_restarts` is systemd's own counter for the unit (null outside systemd).
- Files live in the state dir (`/var/lib/pibench`, `StateDirectory=pibench`; `--state-dir` /
  `$PIBENCH_STATE_DIR`). If it is not writable the records are in-memory only and
  `daemon.persistent` is `false`; the can0 owner runs regardless.

### Auto-restore (opt-in, default OFF)
The **only** automation that transmits without a per-action human step, and only once the user
has turned it on:

- `autorestore.enable` — saves the current setup to `desired.json` and keeps it up to date on
  every explicit change (energize / de-energize, power mode + repeat + period, door state).
- After a restart with it ON: `energize` (wake if needed) → restore the power mode / repeat →
  re-send the door state. A failed restore leaves the bench idle and **keeps** the saved setup
  (it is retried at the next start, not periodically).
- `autorestore.disable` — off again **and the saved setup is dropped**, so OFF always means: a
  restart lands at idle. `autorestore.clear` forgets the saved setup but keeps the choice.
- `PIBENCH_AUTO_RESTORE=off` in the unit forces it off regardless of what is saved.
- Stopping the daemon is not "the user changing the setup": a `systemctl restart` with
  auto-restore ON comes back energized; an explicit `deenergize` is what saves "idle".

## Owned vs. coordinated resources

| Resource | Role | How | Why |
|---|---|---|---|
| **can0** | **OWNED (in-loop)** | one `CAN_RAW` socket in the event loop: bring-up, RX fan-out, exclusive TX lease; keepalive / wake / set-state frames only on explicit ops | SocketCAN RX/TX is non-blocking (`loop.add_reader`); a single owner removes the cross-process lock races the old stack had |
| adb (radio USB) | coordinated | `adb` **subprocess** (`asyncio.to_thread`/`create_subprocess_exec`) | libadb/USB is blocking; off the loop so it can't stall keepalive |
| T1 / `end0` (BroadR-Reach) | coordinated | `ip` for the 802.1Q subinterfaces (CAP_NET_ADMIN); a supervised `dumpcap` **subprocess** per capture (CAP_NET_RAW, see [T1](#t1-vlans-and-capture)) | pcap capture is its own process (own session), never in the loop; only `end0` and its own `end0.<vlan>` subifs are ever touched |
| ELK / radio-USB fastboot | coordinated; **daemon yields the can0 lease** | libusb **subprocess** (`can0_elk.py` / `elk_raw_boot.py`) | multi-MB blocking libusb transfers would freeze one loop; ELK takes the exclusive lease so the keepalive pauses while it owns the bus |
| UART (VIP console) | coordinated, **RX-only** | thread read / ser2net TCP client (**stubbed**: device unconfirmed) | blocking serial read off the loop; never transmits (pin 10 RXD only) |

The core **owns** only `can0`. The rest are legitimately owned by the kernel/ser2net/dumpcap/
systemd scopes; the daemon *coordinates* them (supervises a subprocess/thread) and never runs
their blocking I/O on its event loop. **ELK and calibration writes run as subprocesses and the
daemon yields them the bus** (takes the lease → keepalive pauses); a calibration write keeps the
`tools/bench/.../calibration_write_can0.py` out-of-cgroup isolation so a daemon restart can't
kill a write mid-package.

## CAN TX arbitration

- **Keepalive (only while energized):** the keepalive task transmits `0x53B`
  (InfotainmentActivationRequest, data `00 00 00 00 00 00 00 08`) every **2.0 s** — the
  bench-verified keepalive, which is *not* in the harness profile. It is started by `energize` /
  `keepalive.start` and never by itself. A **missed transmit echo is not fatal**. *(Promoted from the hardened
  `tools/bench/bench_can/can0_radio.py`, with one deliberate change:)*
- **Backlog rule — at most ONE outstanding un-echoed keepalive frame.** If a frame's echo does
  not arrive inside the 2 s window it stays *outstanding* (the adapter still holds it); the next
  slots are **held** (`tx.held`) instead of queueing more, and the cadence resumes from that
  frame's late echo (`tx.late`). The original unconditional queue filled the adapter on a silent
  bus — live-observed: ~24 stale frames and 80 `ENOBUFS` drops in 4 minutes — and buried anything
  sent later behind them. With the rule a silent bus settles at `outstanding 1, dropped 0`, and a
  live bus runs `confirmed +1 / 2 s`, `skipped 0`. Slots missed while held or paused are never
  replayed as a burst. Only **bus-off** / a dead socket aborts.
- **Exclusive lease:** one holder at a time. Acquiring it **pauses the keepalive** so the holder
  (an in-loop sequence, or an out-of-process ELK/cal subprocess) owns `can0` alone; releasing it
  resumes the keepalive. A second acquire while held is refused (`LeaseBusy`). **No priority
  queue, no frame-level preemption** (that would corrupt an in-flight ISO-TP exchange).
- **Co-send lane:** one extra frame on the bus alongside the running keepalive (CAN arbitration
  shares it), counted, no lease — what the power-mode repeat and the door send use. It is closed
  while the exclusive lease is held. (`can.cosend` is the raw, low-level form of it.)

## Waking the radio: `radio.wake` (explicit, lease-holding)

A keepalive cannot wake a sleeping radio (nothing ACKs it). What wakes it is the traffic the stock
harness MCU sends at power-on: the captured **32-frame harness-profile cycle** (first frame
`0x145`, period 0.320270 s). `radio.wake` plays that whole cycle, repeated, as a timed startup
window. It is **never automatic** — the daemon's default behaviour is unchanged.

1. take the exclusive TX lease → keepalive pauses;
2. **verified adapter flush** — lower and re-raise the link at the pinned timing, re-read the
   controller state before sending anything, and bounce again (≤ 5) until it comes up
   ERROR-ACTIVE. One bounce does *not* always empty the CANable: a stale frame can survive it
   (kernel: `gs_usb … Unexpected unused echo id`), the controller is error-passive again at once,
   and with the adapter's in-order transmit that survivor blocks the wake frame — live-observed,
   the first 40 s wake attempt sat entirely behind one;
3. play the full cycle and **end early on wake detection**: once radio-originated frames are
   arriving, the cycle is kept up for `hold_after` more seconds (default 3 — the amount
   live-observed to wake and hold the radio; a shorter tail is untested) and the window ends.
   `duration` (default 40) is the **cap**: a radio that never answers gets the whole window
   (`ended: "detected"` vs `"cap"`). One outstanding un-echoed frame at a time: while the radio
   is still asleep the window waits on that echo (the adapter keeps retransmitting `0x145`)
   rather than piling frames up, then *slips* the schedule instead of bursting to catch up.
   Args: `duration=`, `hold_after=`, `flush=`, `wait=`;
4. release the lease → the `0x53B` keepalive resumes and holds the radio awake. If nothing
   answered, the adapter is flushed again first.

Progress and the result are published as `state.wake` (`phase`, `result: woke|no-response`,
`ended`, `sent`, `confirmed`, `cycles`, `wire_frames`, `wire_new_ids`, `flushed.clean`, …) and returned by
`radio.wake.status`. `woke` requires real evidence: foreign frames received, or far more echoes
than the adapter's mailboxes can fake.

## Holding a power mode: the `0x284` repeat (explicit, co-send lane)

After a wake the bare `0x53B` keepalive holds the SoC awake, but the system does not stay in a
power mode by itself (the display sleeps). Re-asserting an engine power-mode frame alongside the
keepalive holds it (e.g. **Run → display stays on** — live-verified: display on 4 s after the
first Run frame and held for 10+ minutes at the 5 s default). Ported from the old dashboard's
power-mode control + "Repeat send". **Requires the bench to be energized.**

**Driver door** (`door.states`, `door.send state=open|closed`): the verified `0x4DA` frames from
the same data module (`open` = `0000000000000001`, `closed` = `0000000000000000`), sent as a
**one-shot** co-send — an edge, not a repeat. Energized only; an unknown state is refused. A
one-shot (door or `power.send`) is **not queued** while nothing is ACKing, so it can never go
out late. Risk carried from the bench notes and returned with every send: a door-open edge while
the power mode is Off drives display-off → Sleep → SoC off; in Run/Propulsion it does not.

- **Data:** `pibench/core/vehicle_state.py` is a copy of
  `tools/bench/pi_dashboard/backend/vehicle_state.py` — the verified control-surface module with
  every evidence citation — plus one pibench-only table appended at the end
  (`SWC_BUTTON_STATES`, CAN `0x526`; see *Steering-wheel buttons*). CAN `0x284`, DLC 6, tester→radio (VHAL `58A SPMP_SysPwrModeAuth`):

  | mode | data | status |
  |---|---|---|
  | `off` | `000000000000` | verified |
  | `accessory` | `000000000800` | verified |
  | `run` | `000000001000` | verified |
  | `propulsion` | `000000002000` | verified |
  | `service` | — | **unverified → always refused**, with its reason |

  The same module also carries the door states (`0x4DA`, verified) and the gear positions
  (unverified); they are **data only** in this pass — nothing transmits them yet.
- **Zero-guessing is structural:** `powermode.verified_frame()` is the only place a power-mode
  frame is built, and it builds it straight from a `verified: True` catalog entry. The ops take a
  mode *name*, never an id or bytes, so an unverified or unknown mode cannot reach the bus.
- **Lane:** the repeat uses the **co-send lane** — it takes no lease and never pauses, delays or
  re-times the keepalive. It is counted separately (`power_mode.sends_ok / sends_failed / held`,
  and the manager's `tx.cosends`). **One mode at a time**: starting another replaces it. Nothing
  starts it automatically, and a daemon restart clears it.
- **A tick is held, not sent,** while the exclusive lease is held (the co-send lane is closed for
  the lease's duration — `can.cosend` is refused then too) or while the keepalive has a frame
  outstanding (nothing is ACKing; queueing behind it would rebuild the stale backlog).
- **Cadence — a choice, flagged:** no period is pinned in the bench evidence
  (`platform/ota_update_stack.md` says only "Repeating CAN284/DLC6 payload `00 00 00 00 10 00`
  alongside the 32-frame harness changed SystemPowerMode to RUN"), and `0x284` is not in the
  harness profile, so the 0.32 s cycle period is not evidence for it either. The old dashboard is
  the only precedent: 5 s / 10 s / 15 s options, server floor 1 s, ceiling 3600 s. Those limits
  are kept and the **default is 5.0 s** (its shortest option). Whether 5 s holds the display on
  is **not bench-tested**; pass `period=` (1…3600) to change it. The first frame goes out
  immediately on `start`, then every period.

State: `state.power_mode = {mode, label, id, data, period_s, running, sends_ok, sends_failed,
held, last, evidence}` (`{mode: null, running: false}` when idle); also in `status.power_mode`.
The decoder shows the effect on the wire as `GM_SysPowerModeAuth.SysPwrModeAuth`.

### Is anything actually ACKing? (`can.wire`)
`tx.confirmed` counts **adapter echoes**, and on the bench CANable (candleLight `gs_usb`) an echo
means *accepted into a TX mailbox*, **not** *acknowledged by a peer*: on a completely silent bus
the first **3** keepalive frames still echo, then nothing does (live-observed twice, and
`hardware/bench/bench_setup.md` already says "TX echoes are adapter records, not independent
proof of peer acceptance"). So the daemon reads the controller state (`ip -details link`, off the
loop: at bring-up, right after an echo-outcome flip, and on every watchdog tick) and publishes

| `can.wire` | meaning |
|---|---|
| `ok` | keepalive echoed **and** the controller is ERROR-ACTIVE |
| `no-ack` | ERROR-PASSIVE / TX error counter saturated, or frames going unconfirmed — no peer is acknowledging (radio VIP asleep, unpowered, or not wired) |
| `paused` | the exclusive lease is held |
| `bus-off` | controller bus-off (fatal, see below) |

`status.can.link` carries the raw controller state, error counters and live bit timing. Bring-up
**refuses to transmit** if the live timing differs from the pinned 500 kbit/s values (this also
guards `--no-bring-up` against an interface someone else configured).

### Losing can0 is fatal (crash-only recovery)
If the socket dies (link lowered externally, adapter unplugged/re-enumerated → `ENETDOWN`) or the
controller goes **bus-off** (with `restart-ms 0` only a link restart clears it), the daemon logs
`can0 lost: …`, releases the bus and **exits 1** so `Restart=always` redoes the pinned bring-up.
It never stays "alive" petting the watchdog with a dead bus, and there is no in-place rebind.

### Release semantics
On a clean stop (SIGTERM) or a fatal exit the daemon closes its socket **and lowers the link if
it was the one that raised it**. A bare socket close leaves the adapter UP and auto-retransmitting
whatever is stuck in its TX mailboxes — on a no-ACK bus, forever (live-observed). With
`--no-bring-up` the link is left exactly as found. Attached IPC clients (the web relay, a
`ctl watch`) are dropped rather than waited for, so a connected subscriber can never hold the
daemon in shutdown.

## Steering-wheel buttons: `0x526` press and mute-hold reset

`pibench/core/swc.py`, data in `vehicle_state.SWC_BUTTON_STATES` (CAN `0x526`, DLC 8,
tester→radio; synthetic frames, one bit set, all others zero):

| name | data | bit | evidence |
|---|---|---|---|
| `mute` | `0000000000800000` | b5 bit7 (C72) — mute-hold reset input | bench-tested (`platform/can_network.md` verified-signal table); in `gm_bench.dbc` |
| `favorites_down` | `0000000000400000` | b5 bit6 (C73) | bit position: firmware analysis; name: owner, VIP_APP firmware; VIP action `0x78286` → `evResetLocalInfotainmentTimer` (owner analysis), live UART-corroborated; no hold |
| `favorites_up` | `0000000000200000` | b5 bit5 (C74) | bit position: firmware analysis; name: owner, VIP_APP firmware; VIP action `0x78286` → `evResetLocalInfotainmentTimer` (owner analysis), live UART-corroborated; no hold |
| `push_to_talk` | `0000000000100000` | b5 bit4 (C75) | bit position: firmware analysis; name: owner, VIP_APP firmware; VIP action `0x78286` → `evResetLocalInfotainmentTimer` (owner analysis), live UART-corroborated; no hold |
| `volume_down` | `0000000000080000` | b5 bit3 (C76) | bench-tested (verified-signal table); in `gm_bench.dbc`; also `0x78286` timer reset (owner analysis) |
| `volume_up` | `0000000000040000` | b5 bit2 (C77) | bench-tested (verified-signal table); in `gm_bench.dbc`; also `0x78286` timer reset and `0xBBE00` signal-liveness reader (owner analysis) |
| `released` | `0000000000000000` | all-zero release | bench-tested (verified-signal table) |

`favorites_down` / `favorites_up` / `push_to_talk`: the bit positions come from the repo's own
firmware analysis — `Com_ReceiveSignal` direct indexing maps button inputs C72–C77 to `0x526` b5
bits 7–2 (`platform/can_network.md:172`), function `0x78236` reads `0xC72`–`0xC77`
(`runtime/boot_timing.md:307`), C72 = b5 bit7 is live-validated (`runtime/boot_timing.md:339`).
With C72/C76/C77 already named, bits 6/5/4 were the unnamed gap; these three fill it exactly.
The button names were identified by the owner from the radio's VIP_APP firmware (its CAN
known-button table) directly; no bench observation proves which physical button each one is.

**Shared VIP action (owner's VIP firmware analysis, 2026-12-03; not otherwise documented in this
repo):** VIP firmware function `0x78286`, on a press of any of favorites down, favorites up,
push-to-talk, volume down or volume up, dispatches `evResetLocalInfotainmentTimer`, which resets
the inactivity countdown. The handler does not measure press duration and has no different
action for a held press, so this VIP handler gives none of these five a hold behavior and no hold
op exists for them. (The bench record's "longer holds repeated" for the volume bits is not
attributed to `0x78286`.) The named `[SS_SWC] Mute buttons pressed` log belongs to mute's `0x78236` timer-arming
branch (`runtime/boot_timing.md:307`). Volume up also has a separate reader at `0xBBE00` whose
timeout tracks whether the CAN signal is still being received (signal-liveness watchdog), not how
long the button is held; it is not a held-button feature and no op is built on it (same
owner analysis).

Corroborating live test 2026-12-03 (favorites down / favorites up / push-to-talk only): a press +
all-zero release of each produced
`[SS_LOG] evt=evResetLocalInfotainmentTimer` on the VIP UART at the send timestamp; a quiet 3 s
control window with no CAN sent showed zero UART line growth, so the line is caused by the
frame — the observable output of the `0x78286` dispatch. It is not the confirmation `mute` has:
none produced a named `[SS_SWC] ... buttons pressed` line (expected, since `0x78286` has no
button-specific action), and no adb logcat line specific to any of the three was seen; nothing
SoC/AAOS-side was independently observed to react, and whether AAOS reacts is not known either
way. They are not in `gm_bench.dbc` / `decoder.py`. `verified: True` here means
only that the frame may be built and sent; a press of one of them returns `evidence_tier` and a
`provenance` string saying the above, and `button.states` carries `evidence_tier` per entry.

Frames are built only by `powermode.frame_from_catalog` from verified entries; unknown,
unverified or non-pressable names are refused untransmitted. Both ops use the co-send lane.

- **`button.<mute|volume_up|volume_down|favorites_down|favorites_up|push_to_talk>.press`** —
  non-destructive, energized only, no confirm
  (like `door.send`). One press frame, `dwell` (default 0.05 s — the bench's "separate 50 ms
  presses"; bounded 0.02–1.0 s), one release frame; not a repeat, not queued while nothing ACKs;
  the release is retried and a failed release is reported. Why no confirm for `mute`: the VIP
  mute logic is a sustained-condition timer, not a press counter — a false predicate cancels the
  active flag and remaining ticks (`runtime/boot_timing.md`, *Mute-hold reset and adb reboot
  boundaries*), and the measured arming→reset interval is 9.998–9.999 s, so a press released
  within 1 s cannot expire it. The AAOS-side effect of a short mute press is not bench-documented.
  The favorites down / favorites up / push-to-talk presses use the same frame shape and dwell
  rules; their live evidence is the UART timer-reset line only (see above). There is no hold op
  for them or for the volume buttons: `0x78286` has no press-duration branch, and only `mute` has
  the documented reset-timer behavior.
- **`button.mute.hold.reset`** — **destructive**; gated `confirm` → energized → radio-responding
  (same order as `ecu.reset` / `factory.reset`). Co-sends the mute frame every 0.1 s ("~100 ms
  repetition") for `hold_s` (default 12 s, bounded 11–15 s: floor = the 11 s OTA post-install
  hold, `platform/ota_update_stack.md`; ceiling below the 20 s trial ceiling and below twice the
  arming interval, since a still-held input re-arms after expiry), then always sends the release.
  On expiry the VIP runs `evResetRequestCSM` → `SetShutdownAndResetCSM` → `IPC_ID_RequestShutdown`
  → SoC shutdown/unmount → `CSM Reset`, `BRR_RESET_REASON_VIP_SOFTWARE` — the reset reason of
  `ecu.reset`, by a different trigger. The 10 s figure is a measurement; the configured count is
  not statically proven.
  - **Outcome = evidence only** (no UDS response exists): after release the op observes up to
    15 s. Reset evidence is either (a) the radio, responding before, sending no frame on can0
    for ≥1 s, or (b) a UART line received during the op (RX-only reader, needs
    `PIBENCH_UART_DEV`) containing `SWC Reset Button Press detected` / `evResetRequestCSM` /
    `CSM Reset` / `BRR_RESET_REASON_VIP_SOFTWARE`; the hold also releases early on (a) or (b).
    `Mute buttons pressed` is reported as timer arming only. Reply: `steps:[hold, release,
    observe]`, `evidence`, `reset_evidence`, `verdict` (`reset-evidence` / `no-reset-evidence`),
    `observed` (plain statement).
  - **Auto-recovery** (the shared *VIP-reset recovery*, below) runs only when
    `reset_evidence` is true; otherwise `recovery:null`, the reset is not claimed, and the reply
    says to re-assert Run manually if the radio did restart.

## VIP-reset recovery (shared by `cal.write`, `factory.reset`, `button.mute.hold.reset`)

One routine, `core/recovery.py` (`Daemon._vip_reset_recovery`), runs after every op that makes
the VIP reset itself. Its reply is the op's `recovery` field; it never changes the op's own `ok`.

| Trigger | Condition |
|---|---|
| `cal.write` | write `ok` **and** the preview classified the package modified (`0x613/0x614` XCP write). A genuine/stock write is **not** auto-recovered (`recovery:null`): the apply-reset capture (`platform/vip_ipc_ghs.md` 2.5) and the bench incident are both modified writes; no genuine write has been captured either way |
| `factory.reset` | genuine `71 01 02 47` |
| `button.mute.hold.reset` | `reset_evidence` true |
| `ecu.reset`, `cal.erase` | never (by design: `ecu.reset` lands at idle, `cal.erase` stays energized without a reboot) |

Why the immediate replies of `energize` / `power.repeat.start` are not used as the result:

- `energize` returns `{ok, already}` without probing or waking while the lifecycle is still
  energized, and none of the triggering ops stops the keepalive. From idle, its 1.5 s probe
  (`radio_responding`) passes on the frames the VIP sends around its own reset and the wake
  window is skipped (`via:"already-responding"`).
- `power.repeat.start` returns `ok` once the repeat task exists. Bench diagnostic after a modified
  `cal.write`: `power.repeat.status` = `{sends_ok:0, held:27, last:{ok:false, held:"nothing is
  ACKing (keepalive frame outstanding)"}}` — no Run frame was ever sent. VIP UART on both boots
  that followed: `evSuspendFault` → `evUnmountTimeout` → `FAILURE DETECTED: Unmount Timeout` →
  `CSM_Sleep` at ~21.3 s VIP uptime. An outstanding keepalive frame is dropped only by its late
  echo or by the wake window's adapter flush (`restart_link`); stopping the keepalive keeps it.

Stages of one attempt (the first failed stage ends the attempt):

| Stage | What | Bound / constant |
|---|---|---|
| `deenergize` | stop the power-mode repeat and the keepalive, whatever the lifecycle reports | — |
| `settle` | idle, transmitting nothing | `SETTLE_S` = 5.0 s: above the 2.0 s keepalive echo window (`canbus.ECHO_TIMEOUT_S`), well below the ~21.3 s VIP sleep point; a choice within those bounds (the manual procedure's gap was not timed) |
| `energize` | `energize(force_wake=True)`: the wake window is played without the probe short-circuit (adapter flush + wake); an `already` reply fails the stage | wake cap 40 s |
| `power_mode` | `power.repeat.start mode=run` | — |
| `run_verify` | poll the repeater: `sends_ok` ≥ 2 (first frame + one re-assert), last tick sent (not held/failed), no keepalive frame outstanding | `RUN_VERIFY_TIMEOUT_S` = 15 s (3 repeat periods); stuck `held` past it is a failure |
| `radio` | `radio_responding`, lifecycle energized, last Run tick sent, no keepalive frame outstanding | judged `OBSERVE_S` = 30 s after the energize returned (past 21.3 s + one 5 s repeat period + one 2 s echo window) |

Escalation: if attempt 1 fails, the routine de-energizes, runs **one** `plug.cycle` (hard 12V
cycle, default 5 s off-time; no further confirm — the triggering op was confirm-gated) and makes
**one** more attempt. If `plug.cycle` could not run (no chip-tool, `off` failed) the second
attempt is still made, marked `cold_boot:false`; if it left 12V off, the second attempt is
skipped. A second failure leaves the bench idle and reports `ok:false`. At most 2 attempts and 1
`plug.cycle`; no loop. Worst case is roughly 80 s per attempt plus the `plug.cycle` (about a
minute).

Reply: `{ok, trigger, attempts:[{attempt, cold_boot, ok, failed_stage, stages:{deenergize,
settle, energize, power_mode, run_verify, radio}}], escalation:{reason, deenergize, plug_cycle}
| null, final, left?, took_s, bounds}`.

Not covered: the `radio` stage is CAN-side only (no UART `evHMIReady` check), and a VIP reset
that lands after the 30 s observation point is not seen by it.

## Signal decoder (optional RX subscriber)

`pibench/core/decoder.py` (promoted from `tools/bench/pi_dashboard/backend/candecode.py`) is just
another consumer of the RX fan-out: it never opens a socket and never transmits. It runs frames
through the vendored `opendbc_can` `CANParser` (`pibench/core/vendor/`, MIT, **pure stdlib** — no
`cantools`, no numpy) against the hand-written, bench-verified `pibench/core/gm_bench.dbc` and
publishes into the state store:

```
decode  = {enabled, dbc, reason, message_count, frames_decoded, short_frames, errors}
signals = {"GM_DoorAndTop": {"id": "4DA", "dir": "R", "count": 1, "raw": "0000000000000001",
                             "signals": {"DriverDoorOpen": {"raw": 1, "value": "OPEN"}, ...}}}
```
- `dir` is `T` for our own confirmed transmit and `R` for a frame off the wire. The bench DBC is
  mostly tester→radio inputs, so most decoded messages are the daemon's own TX (e.g. the `0x53B`
  keepalive decodes as `GM_InfotainmentActivation.InfotainmentActivationReq = 1`).
- A value change is published immediately; count-only updates are coalesced to ≤ 1 state event/s.
- **Zero-guessing** is preserved: only BENCH-VERIFIED signals are in the DBC (`decode.snapshot`
  returns the per-signal citation), and a frame *shorter* than its DBC message is not decoded
  (counted as `short`) rather than reading the missing bytes as 0.
- **Graceful:** a missing/unreadable/empty DBC, or a missing `vendor/` dir, leaves the decoder
  `enabled: false` with a `reason`; the can0 owner runs raw-only regardless. `--dbc PATH` /
  `$PIBENCH_DBC` select another DBC; `--no-decode` skips it.

## IPC protocol (unix socket, newline-delimited JSON)

Default socket: `/run/pibench/core.sock`. One JSON object per line.

Request/response — client writes `{"id":N,"op":"...",...}`, server replies
`{"id":N,"ok":true,"result":...}` or `{"id":N,"ok":false,"error":"..."}`:

| op | args | result |
|---|---|---|
| `ping` | — | `{pong, version}` |
| `status` | — | `{summary, lifecycle, daemon, state, can, decode, power_mode, door, profile, resources}` |
| `lifecycle.status` | — | `{summary, state, via, keepalive, radio_responding, last_energize, auto_restore, restore, daemon}` |
| `energize` | `wake?` (default true), `duration?` (wake cap, s), `hold_after?`, `wait?`, `timesync?` (default: the daemon's auto-timesync setting, ON), `force?` | wake-if-needed + start the keepalive + auto time-sync (first action of the keepalive start); returns at once unless `wait=true`. `force=true` plays the wake window without the already-responding probe (needs a profile; an already-energized bench still returns `already` — `deenergize` first) |
| `deenergize` | — | stop repeat + mode + keepalive → idle |
| `keepalive.start` / `keepalive.stop` | `timesync?` (start only) | energize without the wake step (auto time-sync included) / same as `deenergize` |
| `lifecycle.ack` | — | clear the unacknowledged-restart flag |
| `autorestore.status` / `.enable` / `.disable` / `.clear` | — | the opt-in restore-after-restart setting and its saved setup |
| `door.states` | — | catalog of the verified `0x4DA` door states, with the risk note |
| `door.send` | `state` (`open`/`closed`) | one-shot co-send; energized only; refused if unknown |
| `button.states` | — | catalog of the verified `0x526` steering-wheel button frames, press/hold limits, hold risk |
| `button.mute.press` / `button.volume_up.press` / `button.volume_down.press` | `dwell?` (s, default 0.05, 0.02…1.0) | **non-destructive**: press frame → dwell → all-zero release, once; energized only, no confirm; `{refused:true}` for unknown/unverified, `{requires:"energized"}` at idle |
| `button.favorites_down.press` / `button.favorites_up.press` / `button.push_to_talk.press` | `dwell?` (as above) | same press as above on b5 bit6 / bit5 / bit4 (C73/C74/C75); bit position from the repo's firmware C72–C77 analysis, name identified by the owner from VIP_APP firmware; VIP action `0x78286` → `evResetLocalInfotainmentTimer`, no duration branch (owner firmware analysis); live 2026-12-03: that UART line per press (causal vs. quiet control), no named SWC log line, no adb event, AAOS effect undocumented; reply adds `evidence_tier` + `provenance`; no hold op |
| `button.mute.hold.reset` | `confirm=true` (or `token`), `hold_s?` (default 12, 11…15) | **DESTRUCTIVE**: hold `0x526` b5 bit7 at 0.1 s past the VIP's ~10 s mute timer → VIP software reset + SoC restart (raw CAN input, not UDS `ecu.reset`); gated confirm + energized + radio-responding; always releases; `{steps:[hold, release, observe], evidence, reset_evidence, verdict, observed, recovery}`; auto-recovery (*VIP-reset recovery*) only when `reset_evidence` |
| `decode.snapshot` | — | every DBC message: seen/dir/count/age/raw + signals with their provenance notes |
| `can.link` | — | re-read the controller state / error counters / bit timing now |
| `radio.wake` | `duration?` (cap in s, default 40), `hold_after?` (s after detection, default 3), `flush?`, `wait?` | start the explicit wake window; ends early once the radio answers; needs `--profile` |
| `radio.wake.status` | — | `{running, phase, result, sent, confirmed, wire_frames, …}` |
| `power.modes` | — | catalog: every mode with `verified`, frame, evidence (or `reason`), plus the repeat limits |
| `power.repeat.start` | `mode`, `period?` (s, default 5, 1…3600) | start/replace the repeat (energized only); `{ok:false, refused:true}` for an unverified/unknown mode, `{requires:"energized"}` at idle |
| `power.repeat.stop` | — | stop it (idempotent; never transmits) |
| `power.repeat.status` | — | the current `power_mode` state |
| `power.send` | `mode` | one co-send of a verified mode's frame; same refusal + energized rule |
| `time.set` | `utc?` / `local?` (ISO or `now`; `local=none` for UTC-only), `window?` (s, default 120), `period?` | CAN time-sync: co-send **advancing** `0x535` UTC + `0x534` local to set the AAOS clock + timezone (bench-proven). Defaults to host time. Co-send lane; held when not energized. Also started automatically (host time, defaults) whenever the keepalive starts — see *Automatic time-sync on keepalive start*. See `platform/can_datetime_and_clock.md` |
| `time.status` / `time.stop` | — | the current `timesync` state / stop the injection |
| `resources` | — | the owned-vs-coordinated table |
| `can.cosend` | `id` (hex), `data` (hex), `ext?` | co-send result |
| `can.lease.acquire` | `holder`, `timeout?` | `{ok, token}` or `{ok:false, busy:true}` |
| `can.lease.release` | `token` | `{ok, released}` |
| `adb.devices` / `elk.probe` / `uart.status` | — | coordinator result |
| `adb.tcp.enable` | — | switch the USB-authorized radio adbd into TCP mode on its verified T1 listener and connect from the Pi over VLAN-5: `adb tcpip 9040` → ~2s adbd restart → start a **source-bound loopback relay** (upstream socket bound to an allow-listed VLAN-5 source) → `adb connect 127.0.0.1:<relay port>`. The connect is relayed, not direct: `adb connect` cannot pick its outbound source and the radio firewall is source-gated, so the relay preserves an allow-listed VLAN-5 source (`platform/ethernet_networking.md` 4.3 documents the source-bound loopback relay as the working host setup). **Non-destructive** (adbd restarts in TCP mode; reversible via `adb usb` / USB reconnect / power cycle), so **no confirm**; gated energized + radio-responding. Preconditions (each `{ok:false, error}`, nothing run until met): a USB device in `device` state, and a VLAN-5 subinterface up with an address in the documented firewall allow-list (`.102/.104/.106/.109/.112`; `t1.vlan.up id=5 addr=<allowed>/24` first). Idempotent: a live transport already reaching the radio (the coordinator's own relay endpoint, or `192.168.1.100:9040`) → `{already_connected:true}`, not re-run. Reply `{endpoint, adb_serial, relay:{listen,source,target}, steps:[tcpip, relay, connect]}`. The relay is owned by the coordinator and lives for the adb session (torn down on daemon shutdown or when superseded). Port/target: `platform/ethernet_networking.md` 4.3 |
| `t1.status` | — | `end0` carrier / operstate / MAC plus every 802.1Q subinterface on it (`name`, `vlan`, `link`, `addresses`) |
| `t1.vlan.up` | `id` or `vlan` (1…4094), `addr?` (`<ip>/<prefix>`; default `$PIBENCH_T1_VLAN<id>_ADDR`), `ipv6?` | idempotent create + up of `end0.<id>` (+ address); `{iface, created, steps, state}` |
| `t1.vlan.down` | `id` or `vlan`, `remove?` | bring `end0.<id>` down; with `remove=true` delete it |
| `t1.capture.start` | `iface?` (default `end0`) **or** `vlan?`, `filter?` (BPF), `seconds?`, `maxpkts?`, `out?`, `unbounded?` | starts a supervised `dumpcap`; `{id, out, pid, argv, …}` |
| `t1.capture.stop` | `id` (or `capture`) or `all=true` | SIGINT the capture(s); final state with packet count / size / duration |
| `t1.capture.status` | `id?` (or `capture?`) | no id: every known capture, running + finished: `out`, `packets`, `dropped`, `size_bytes`, `duration_s` |
| `avb.streams` | — | the firmware-derived CSM AVTP stream table: `stream_id`, `name`, `direction`, `dmac`, `channels`, known 0-based `positions`, and whether each id has been seen on the bench wire. No I/O |
| `avb.analyze` | `file` (a `.pcap` inside the T1 capture dir) **or** `capture` / `id` (a finished `t1.capture.*` id); `stream?` (16 hex), `buckets?` (1…600), `max_frames?` | read-only decode of one pcap in a worker thread: per stream `kind` (`aaf` / `crf_d6`), `dmac`/`vlan`, `frames`, `pps`, `seq_gaps`, header fields + raw bytes, firmware cross-check; per AAF position (0-based) `nonzero_samples`, `peak`, `first_active_s` / `last_active_s` (+ `timeline` with `buckets`); timestamp cadence; `gptp` summary and, when the pcap holds gPTP, `presentation_lead` |
| `avb.listen.start` | `vlan?` **or** `iface?` (default `end0.2`), `positions?` (0-based comma list, default `0,1,2,3,4,5`), `device?` (ALSA PCM, default `plughw:CARD=Headphones,DEV=0`), `seconds?` (1…86400, default unbounded), `stats?` (1…60 s, default 2), `buffer_us?`, `pipe_bytes?`, `play?` (`false` = decode/count only) | start the one `avb_listen.py` child (own session, exec, no sudo). Refused with `already_running` + the running listener's view while one is running. `{running, listener:{state,pid,argv,…}}`; an immediate failure returns `ok:false` with the script's last lines (`permission:true` + the fix when it was a permission) |
| `avb.listen.status` | — | `{running, listener}`: `state` (`running` / `stopped` / `finished` / `failed` / `killed`), `stats` (last periodic line: `rx_per_s`, `match_per_s`, `out_bytes_per_s`, `matched`, `other`, `bad_len`, `seq_gaps`, `seq_lost`, `dropped_chunks`, `underruns`, `peak[]`, `cpu_pct`, `rss_kb`, `age_s`), `peaks[]` per selected position (`peak` last interval, `peak_max` since start, firmware `label`), `final`, `tail` |
| `avb.listen.stop` | — | SIGINT, wait for the script and its `aplay` (whole process group; leftovers are SIGKILLed and reported in `listener.group`), `{stopped, final:{elapsed_s,rx,matched,bytes_out,dropped_chunks,underruns,…}, listener}`. `ok` with `stopped:false` when nothing is running |
| `avb.snapshot` | `seconds?` (1…60, default 5), `vlan?` **or** `iface?`, + the `avb.analyze` options | one bounded receive-only capture through `t1.capture.start` (parent `end0` by default, filter `ether proto 0x88f7 or vlan 2`), then `avb.analyze` on it; the pcap is kept. `{capture:{id,out,…}, streams, gptp}` |
| `plug.read` | — | `{ok, on}` from `chip-tool onoff read on-off <node> <ep>`; sets `state.bench.powered_12v` |
| `plug.on` | — | `chip-tool onoff on <node> <ep>`; restorative, no confirm |
| `plug.off` | `confirm=true` (or `token`) | **DESTRUCTIVE**: hard-cuts the radio's 12V; `{requires:"confirm"}` without it |
| `plug.toggle` | `confirm=true` (or `token`) | **DESTRUCTIVE candidate**: toggle, then a read for the resulting `on` |
| `plug.cycle` | `confirm=true` (or `token`), `delay?` (s, default 5, 1…60) | **DESTRUCTIVE** recovery: off → wait → on; `{steps:[off,on]}` |
| `uart.tail` | `n` (default 40), `since` (seq) | last captured VIP console lines (RX-only reader on `PIBENCH_UART_DEV`) |
| `factory.reset.test` | — | **NON-destructive** dry run: `factory_reset_can0.py` **without** `--confirm` — opens the extended session + level-1 SecurityAccess and stops **before** `31 01 02 47`; `{dry_run:true, steps:[…]}`. Lease-wrapped; no confirm |
| `factory.reset` | `confirm=true` (or `token`) | **DESTRUCTIVE + IRREVERSIBLE**: RID `0x0247` full AAOS user-data wipe (`factory_reset_can0.py --confirm`) behind the modified-`0x20D` byte4 bits5-7=2 VIP gate; gated confirm + energized + radio-responding. On a genuine `71 01 02 47` the VIP self-reboots, so the op **auto-recovers** (*VIP-reset recovery*); reply carries `recovery:{ok, attempts, escalation, final}`. Routine/gate/sequence: `research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md` |

Event subscription — client writes `{"op":"subscribe","topics":["state","can"]}`; after an ack
the connection streams `{"event":"can","can":{...frame...}}` and `{"event":"state","state":{...}}`
lines (the web `/ws/can` and status views ride this).

A stdlib client is included for spot checks: `python -m pibench.core.ctl status`,
`… ctl decode.snapshot`, `… ctl watch can state [--count N]`, `… ctl can.cosend id=4DA data=…`
(`--socket` / `$PIBENCH_SOCKET`, default `/run/pibench/core.sock`).

## T1: VLANs and capture

`end0` (the Pi's built-in Ethernet, `PIBENCH_T1_IFACE`) is the BroadR-Reach link to the radio: UP
with carrier and **no IP by design**. The radio runs 802.1Q VLANs over it (address maps:
`platform/ethernet_networking.md` section 3): VLAN 5 = vehicle LAN `192.168.1.0/24`, VLAN 4 =
VCS/EOCM `172.16.4.0/24`, VLAN 2 = AVB audio + gPTP. The `t1.*` ops are host-side / observe-only:

- **`id` vs the IPC envelope.** Every request carries a numeric envelope `id`, so a JSON-number
  `id` is never taken as an argument; `id=5` typed at `ctl.py` (a string) is. Clients that build
  JSON themselves should send `vlan` / `capture` instead. Without this a bare `t1.capture.status`
  looked up capture "1" and a bare `t1.vlan.up` would have meant VLAN 1.
- **Interface guard.** Every op accepts only `end0` itself or `end0.<1…4094>`; anything else
  (`can0`, WiFi, the USB LAN, …) is refused before a command is built. `end0` is only ever read
  and captured on: it is never created, brought up/down, addressed or deleted. `vlan.up` /
  `vlan.down` also check an existing `end0.<id>` really is an 802.1Q subinterface of `end0` with
  that id before changing it.
- **`t1.vlan.up id=N [addr=…]`** runs, in order, `ip link add link end0 name end0.N type vlan id N`
  (skipped if present; "File exists" tolerated), `ip link set dev end0.N addrgenmode none`,
  `ip link set dev end0.N up`, and with an address `ip addr add <addr> dev end0.N` (already-assigned
  tolerated). `addrgenmode none` stops the kernel autoconfiguring an IPv6 link-local address, so
  the host sends nothing unsolicited (router solicitations / DAD / MLD) onto the vehicle network;
  with an address it does only the normal IP/ARP for that address. If it cannot be set the link is
  not brought up (`ipv6=true` skips the step).
- **Addresses are never in the repo.** The host address comes from `addr=` or, as a default, from
  `PIBENCH_T1_VLAN<id>_ADDR` in the unit's environment (e.g. `PIBENCH_T1_VLAN5_ADDR`). On VLAN 5
  pick a `192.168.1.x` that is not in the device map (`.100`–`.103`, `.106`, `.107`, `.112` are
  taken); the code does not check this for you.
- **`t1.capture.start`** launches
  `dumpcap -i <iface> -F pcap -B 16 -q -w <out> [-a duration:N] [-c N] [-f <filter>]` as its own
  process (own session, exec'd with an argv list, never a shell). Capturing `end0` sees every VLAN
  tag; `vlan=5` captures `end0.5` (untagged view of that VLAN). The filter is one argv element and
  must match a BPF character whitelist (no quotes, `;`, `$`, backticks, …). With neither `seconds`
  (1…86400) nor `maxpkts` a 600 s limit is applied; `unbounded=true` lifts it. At most 4 captures
  run at once. `t1.capture.stop` sends SIGINT so the pcap is finalized; the daemon does the same
  for every running capture when it stops. Packet counts come from dumpcap's exit summary, so
  `packets` is `null` while a capture is still running (`size_bytes` is live).
- **Where pcaps go.** `out=` (absolute, existing directory, `.pcap`, never overwrites), else
  `$PIBENCH_T1_CAPTURE_DIR`, else `$PIBENCH_STATE_DIR/captures` (`/var/lib/pibench/captures` under
  the unit), else `pibench-captures` under the system temp dir.
- **dumpcap permission (no sudo at run time).** A dumpcap without file capabilities inherits the
  daemon's ambient `CAP_NET_RAW` and just works. Where the distro installs it `root:wireshark 0750`
  with file capabilities, the service user must be in the `wireshark` group
  (`sudo usermod -aG wireshark <user>`, then restart `pibench-core` so it picks the group up);
  alternatively `sudo setcap cap_net_raw,cap_net_admin+eip "$(command -v dumpcap)"`. A permission
  failure comes back as `{ok:false, permission:true}` with that fix in `error`.
  `PIBENCH_DUMPCAP` overrides the binary path.

## AVB: decoding the audio streams

`avb.*` (`core/coordinators/avb.py`) turns a T1 capture into a structured description of the
radio's IEEE 1722 AVTP traffic on VLAN 2. Wire format, stream table and every constant are cited
in `platform/avb_audio_transport.md` section 11. It is **receive / analyze only**: it opens no
socket and builds no frame, reads pcaps read-only, and its live capture op goes through
`t1.capture.start` (same interface guard and bounds). No CAN, calibration or power op is
reachable from it. `avb.listen.*` adds local playback: one supervised receive-only child.

- **Wire format.** The radio sends the IEEE 1722a *Draft 6* layout (`compatibility.audio=d6_1722a`),
  not IEEE 1722-2016: in the AAF header the byte pair a generic dissector shows as "5 channels"
  is the sample-rate code (5 = 48 kHz) and the channel count is the last header word; subtype
  `0x05` is a Draft 6 clock-reference stream (one 64-bit gPTP timestamp per 64 samples), not TSCF.
  The decoder reports `layout` and always returns the raw header bytes.
- **Capture point.** `end0` captures keep the 802.1Q tag, `end0.2` captures do not; the decoder
  detects this per frame, so both work. Only a parent capture also contains gPTP (untagged), which
  `presentation_lead` needs.
- **Positions are 0-based** everywhere in `avb.*` output (`platform/avb_audio_transport.md`
  section 5 uses 1-based numbers: its position 1 is `position: 0` here).
- **`avb.analyze`** accepts `capture=t1c3` (or `id=t1c3` from `ctl.py`) for a finished capture of
  this daemon run, or `file=` for a `.pcap` inside the T1 capture directory (symlinks resolved;
  anything else is refused). `buckets=N` adds a per-position timeline of N equal time slices,
  which is how to see when a usage started playing. `max_frames` (default 500000) bounds the walk;
  `truncated` says if it was hit. pcapng is not accepted (`t1.capture.start` writes classic pcap).
- **`avb.snapshot seconds=5`** is the one-call form: capture, wait, decode. It blocks its IPC
  reply for the capture duration, which is why it is limited to 60 s; use `t1.capture.start` +
  `avb.analyze capture=<id>` for longer windows.
- **`avb.listen.start` / `.status` / `.stop`** play `csm_amp` out the Pi's 3.5 mm jack by
  supervising `tools/bench/avb_listen.py` (receive-only `AF_PACKET` reader on `end0.2`, stereo
  downmix: position 0 → L, 1 → R, other selected positions into both at half gain, clamped,
  piped to `aplay`). It is a child process, not daemon code: the per-packet decode is continuous
  pure-Python work that must not share the event loop with the can0 keepalive. The script is
  located by `PIBENCH_AVB_LISTEN`, else next to the `PIBENCH_BENCH_CAN_DIR` directory
  (`<checkout>/tools/bench/avb_listen.py`), else relative to the package. Permissions come from
  the unit, not sudo: ambient `CAP_NET_RAW` (AF_PACKET) and `SupplementaryGroups=audio`
  (`/dev/snd`). One listener at a time; a second `start` is refused until `stop`. The interface
  must be the T1 parent or one of its subinterfaces and must already exist (`t1.vlan.up id=2`).
  `status` peaks are per selected position: `peak` is the script's last stats interval,
  `peak_max` the maximum since start. `stop` returns the script's totals after the script and
  `aplay` have both exited. A daemon stop/restart stops the listener.

## Bench 12V plug (`plug.*`)

The radio's 12V supply is on a Matter smart plug driven by `chip-tool`. It powers the **radio**,
not the Pi, so the daemon stays up across a cut. It is the last-resort recovery when a wake or a
reset will not bring the radio back, so the `plug.*` ops do **not** depend on the energized /
radio-responding state: `plug.off`, `plug.toggle` and `plug.cycle` need only `confirm=true` (or a
token); `plug.read` and `plug.on` need nothing.

- chip-tool is slow (a Matter session takes roughly 5–25 s) and verbose: each call runs off the
  loop with a 40 s timeout (`PIBENCH_PLUG_TIMEOUT`), one at a time. It is started **only** by a
  `plug.*` op, never by `status`. `plug.cycle` therefore takes about a minute end to end.
- `plug.read` parses the `OnOff: TRUE|FALSE` (or `Data = true|false`) result line. `on` / `off`
  succeed on chip-tool's exit status; `toggle` is followed by a read to learn the result.
- `plug.cycle`: if the `off` fails nothing else is done; if the `on` fails the reply says that
  12V is OFF and to run `plug.on`.
- The last known state is `state.bench.powered_12v` (shown in `status`; the summary line says so
  while it is known-off). It is only as fresh as the last `plug.*` op and never blocks `energize`.
- Config is environment-only: `PIBENCH_CHIP_TOOL` (default `chip-tool` on `PATH`; it must be the
  chip-tool of the account that commissioned the plug), `PIBENCH_PLUG_NODE` (default 315),
  `PIBENCH_PLUG_ENDPOINT` (default 1), and optionally `PIBENCH_CHIP_STORAGE` (passed as
  `--storage-directory` when the daemon user is not the commissioning account). Set them in a
  local drop-in, not in the repo.

## Remote screen mirror (`tools/bench/bench_scrcpy.sh`)

A workstation-side (not pibench-core) convenience script that mirrors the radio's screen with
`scrcpy`, over the radio's **USB** adb session reached through the Pi's real adb server — not
the T1/0x613-style `adb.tcp.enable` path. One command: `tools/bench/bench_scrcpy.sh [scrcpy
args...]`.

- `adb forward` (what scrcpy's data channel uses) binds its listening socket on whichever
  machine runs the adb **server** — the Pi here, not the workstation — so a plain
  `ANDROID_ADB_SERVER_PORT` tunnel (for `adb devices`/`shell`) is not enough: scrcpy's own
  video-stream port also needs its own fixed, tunneled port (`--force-adb-forward
  --tunnel-port=N`), since a random port in scrcpy's default 27183-27199 range can't be
  pre-tunneled. A direct connection to the Pi's real LAN address instead of a tunnel
  (`--tunnel-host`) does not work: `adb forward` binds `127.0.0.1` on the server, not its
  external interface (bench-confirmed: connection refused from off-host).
- The script also calls `adb.tcp.enable` first (best-effort, non-fatal) so the T1/TCP adb path
  is live alongside the USB session — this radio's adbd serves both simultaneously
  (bench-confirmed) — but the scrcpy mirror itself does not depend on that call succeeding.
- Both SSH tunnels (the adb-server control port and scrcpy's fixed data port) are opened
  idempotently; a second run reuses them if already up.
- Env overrides: `PIBENCH_HOST` (ssh alias, default `pibench`), `PIBENCH_ADB_SERVER_PORT`
  (default 15037), `PIBENCH_SCRCPY_PORT` (default 27183), `PIBENCH_USB_SERIAL` (no default --
  auto-detected when exactly one USB adb device is attached; set it only to disambiguate
  when more than one is, since a specific unit's serial is hardware-instance-specific, not
  a repo-wide constant).

## Run it

**Offline smoke (no Pi, no hardware — virtual bus):**
```sh
# from a directory where `pibench` is importable (the repo root works; see note below)
python -m pibench.core --self-test            # healthy-bus gate: prints JSON checks, exit 0 = pass
python -m pibench.core --self-test --no-ack   # silent-bus resilience gate: exit 0 = pass
python -m pibench.core --null                 # virtual bus, run until Ctrl-C
```
No flags or environment are needed: in these dev modes the socket defaults to a per-user path
under `$XDG_RUNTIME_DIR` (or the system temp dir), never `/run` (not writable on a dev host,
read-only on macOS). `--socket` or `$PIBENCH_SOCKET` still override. The real daemon keeps
`/run/pibench/core.sock`, which systemd's `RuntimeDirectory=pibench` creates.

The two self-tests are separate gates with **different pass criteria**; each exits 0 when its own
criteria hold (the JSON carries `"mode"`):

| mode | simulates | must hold |
|---|---|---|
| `ack` (default) | a healthy bus with a radio that wakes on `0x145` | `energize` wakes it (window ends on detection) and only then starts the keepalive, which **confirms**; the observer sees it as a `T` frame |
| `no-ack-resilience` | radio absent / asleep / in fastboot | `energize` **fails back to idle**; after an explicit `keepalive.start` the first frame is **skipped, never confirmed**, then the keepalive **holds at one outstanding frame** (`held>0`, `skipped==1`, `dropped==0`); a late echo settles it and the cadence resumes |

**Both start from the idle baseline** (`idle_baseline_transmits_nothing`: 1.2 s with zero frames
handed to the bus, every TX counter 0, `can.wire = idle`, the observer still decoding an injected
frame, and `power.*` / `door.send` refused with `requires: energized`), check that this start is
flagged and that `lifecycle.ack` clears it, and end with `deenergize` (2.3 s of silence
afterwards, mode cleared). Ack mode adds: the door send (verified-only), `energize` skipping the
wake when the radio is already responding, a simulated **unclean** and a **clean** restart with
auto-restore off (both land idle, classified correctly, flagged until acked), and auto-restore
on (setup saved, restart, radio asleep → woken, keepalive + Run repeat + door re-applied), then
off again (lands idle).

Both also require: an injected wire frame (`0x4DA`) lands in the state store as a named,
labelled signal (and, in ack mode, so does the keepalive's own echo); a decoder pointed at a
missing DBC degrades to disabled without raising; `can.wire` reads `ok` / `no-ack` respectively;
co-send admitted; the exclusive lease pauses/refuses/resumes; a real unix-socket `status`
round-trip succeeds; a `radio.wake` window on a synthetic cycle takes the lease, flushes, plays
to its cap (ack: every frame echoed, ≥ 15 cycles in 1 s; no-ack: waits on its first frame and
reports `no-response`), and hands back to the keepalive; in ack mode a second window with a 5 s
cap must end ~0.3 s after an injected radio frame (`wake_ends_on_detection`); the power-mode
repeat refuses `service` and an unknown mode without transmitting, co-sends `0x284` Run at its
1 s test cadence while every keepalive counter except `confirmed` stays put and the keepalive's
own 2 s gap is intact, is replaced by a second selection, holds its ticks under a lease, and
stops cleanly (no-ack: every tick is held instead); the keepalive + reader tasks are still
running with can0 up; and finally an injected socket failure is reported as fatal
(`dead_bus_is_fatal`). 25 checks in ack mode, 19 in no-ack mode.

> **Import note:** run from a location where `import pibench` resolves but the repo's `platform/`
> docs dir is not promoted to a package. Running from the repo root is fine today (the stdlib
> `platform` module wins over the `__init__.py`-less `platform/` directory). The systemd unit sets
> `PYTHONPATH` to a src dir that contains only `pibench`, sidestepping the question entirely.

**On the Pi (real can0):**
```sh
python -m pibench.core                 # brings can0 up at pinned timing, serves the socket
python -m pibench.web                  # FastAPI client on 127.0.0.1:8088 (needs requirements.txt)
```
`pibench.core` deps: **none** (stdlib). `pibench.web` deps: `pip install -r pibench/requirements.txt`.

Live smoke without installing anything (what phase 2 was verified with) — a transient unit with
the same privileges as `pibench-core.service`, package rsynced to `~/pibench-test/`:
```sh
sudo systemd-run --unit=pibench-core-smoke -p Type=notify -p NotifyAccess=main -p WatchdogSec=60 \
  -p User=$USER -p "AmbientCapabilities=CAP_NET_ADMIN CAP_NET_RAW" \
  -p RuntimeDirectory=pibench -p RuntimeDirectoryMode=0750 \
  -p Environment=PYTHONPATH=$HOME/pibench-test -p Environment=PIBENCH_SOCKET=/run/pibench/core.sock \
  /usr/bin/python3 -m pibench.core
PYTHONPATH=~/pibench-test python3 -m pibench.core.ctl status     # no sudo: socket is the user's
sudo systemctl stop pibench-core-smoke                           # can0 lowered, socket removed
```
`ip link` is run directly first (root, or the unit's ambient `CAP_NET_ADMIN`); `sudo -n` is only
a fallback for an interactive non-root run. The bring-up log line records which (`privilege`).

### Running alongside (not replacing) the old stack
The old `tools/bench/*` + dashboard stack is **not deployed** on the Fedora Pi (greenfield), so
there is no keepalive to race. If both are ever present, they do not collide by default: pibench
uses the socket `/run/pibench/core.sock` and (web) port 8088 — but **only one process may own the
`can0` keepalive at a time.** Do not run the old `pibench-can-keepalive.service` and `pibench.core`
together; `pibench.core` is the single owner.

## systemd units (`pibench/deploy/`)
- `pibench-core.service` — `Type=notify`, `WatchdogSec=60`, `AmbientCapabilities=CAP_NET_ADMIN
  CAP_NET_RAW` (brings up + binds can0 with no sudo), `RuntimeDirectory=pibench` (creates
  `/run/pibench`), `StateDirectory=pibench` (`/var/lib/pibench`, owned by the service user, for
  `run.json` / `desired.json`). `Wants=/After=` the can0 `.device` for ordered, self-healing restart on USB
  re-enumeration (not `BindsTo=`, which can leave it stopped).
- `pibench-web.service` — the FastAPI client; a soft `Wants=` of the core so a web restart never
  touches hardware.

Adjust `PYTHONPATH`/`ExecStart` paths to your deploy layout before enabling.

## Live-bus findings (phase 2, Fedora Pi, real CANable)
- **A keepalive alone does not wake a sleeping radio.** With the VIP asleep nothing ACKs: can0
  comes up ERROR-ACTIVE at the pinned timing, goes ERROR-PASSIVE (TX error counter 128, never
  bus-off) within a second, no foreign frame is received, ADB and T1 stay silent. This matches
  `platform/can_bench_experiments.md` ("VIP asleep … can0 went ERROR-PASSIVE (no ACK)"). The old
  stack's wake path was never the keepalive: it was `can0_radio.py`'s **startup window** (the
  captured harness profile, first frame `0x145`, 40 s, then keepalive) behind a one-shot flag.
  That activity is **not promoted yet** (see below).
- **Stale frames clog the adapter on a silent bus.** The original skip/drop discipline queued a
  new `0x53B` every 2 s: a few sat in the adapter retransmitting, ~20 more queued behind them,
  then `ENOBUFS` drops began. Fixed by the one-outstanding backlog rule above.
- **The wake works, from a clean adapter.** `radio.wake` (the full harness cycle) took the bus
  from no-ACK / ERROR-PASSIVE to ERROR-ACTIVE with 40 radio-originated ids arriving, T1 traffic
  resuming and the display coming on; the `0x53B` keepalive then held it (`confirmed` +1 every
  2 s, `skipped`/`dropped` not moving). The first live attempt failed for 40 s behind a stale
  frame that survived a single link bounce — hence the verified flush.
- On this kernel (7.3.6) a can0 down/up did **not** re-enumerate the gs_usb device (same USB
  device number, no kernel log), unlike the earlier bench observation.

## Status / seams for later
- **Done & verified (offline):** can0 owner (bring-up abstraction, keepalive, skip/drop/confirm
  discipline, observer fan-out, stats), exclusive lease + co-send, state store, unix-socket IPC
  (request/response + event stream), thin web client, two units, profile load + digest verify +
  schedule builders (keepalive/full/startup).
- **Clean seams (stubs this pass):** adb (`adb devices` + `adb.tcp.enable` live; scrcpy/install later), T1 (link + VLAN
  subinterface ops and the dumpcap capture lifecycle implemented, offline-tested only), ELK (lsusb presence live; libusb entry/boot subprocess +
  lease-yield later — preserve `tx_padding=0x00` on the ISO-TP stack), UART (RX-only, **device
  mapping unconfirmed** — set `PIBENCH_UART_DEV` once the GPIO-header ttyS is identified).
- **Done & verified (phase 2, live):** signal decoder as an RX subscriber, pinned-timing
  verification, `can.wire` ACK health, link-lowering release, fatal-on-can0-loss, shutdown that
  cannot be held by IPC clients, ambient-capability bring-up under a transient systemd unit.
- **Done & verified (live):** `radio.wake` startup window as a lease-holding activity, the
  one-outstanding keepalive backlog rule. *(The verified re-bounce flush and the
  end-on-detection default were added after the live wake and are so far exercised on the
  virtual bus only.)*
- **Done & verified (live):** the `0x284` power-mode repeat (Run held the display on).
- **Done, virtual bus only (not yet run live):** the idle-by-default lifecycle (energize /
  de-energize), restart visibility, opt-in auto-restore, the `0x4DA` door send.
- **Carried as data, not wired:** gear positions (unverified — nothing can transmit them).
- **Not yet promoted:** the continuous `full` and the `vip-reset` sequences as lease-holding
  activities, and the calibration-write bus-yield wiring.
