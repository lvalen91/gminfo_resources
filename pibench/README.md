# pibench — centralized bench-control backend (phase 1: the can0 owner)

A clean, consolidated replacement for the scattered `tools/bench/*` scripts and the
subprocess-spawning dashboard. **Two processes, two systemd units:**

- **`pibench.core`** — a long-lived daemon, one asyncio event loop, the **sole in-process owner
  of `can0`**: it brings the CANable up at the pinned 500 kbit/s timing, runs the `0x53B`
  keepalive as the default bus activity, fans received frames out to subscribers, and arbitrates
  transmit through **one exclusive lease + an accounted co-send lane**. It holds the observable
  state store and serves everything over a unix-domain socket. **stdlib only** — the hardware
  owner has the smallest possible dependency surface.
- **`pibench.web`** — a separate FastAPI process that is *only a client* of the core over that
  socket. A web crash, reload, or OOM never drops `can0` ownership.

> **Why `pibench/` and not `platform/`?** `platform` is both this repo's documentation directory
> (`platform/*.md`) **and** a Python standard-library module. Making it an importable package
> (`platform/__init__.py`) would shadow the stdlib `platform` and break dependencies and the
> `python -m` smoke command. `pibench` matches the rest of the stack (`pibench` host alias,
> `pibench-*` units, `/run/pibench/`, `/var/lib/pibench/`). Renaming is a one-liner if desired.

## Owned vs. coordinated resources

| Resource | Role | How | Why |
|---|---|---|---|
| **can0** | **OWNED (in-loop)** | one `CAN_RAW` socket in the event loop: bring-up, keepalive, RX fan-out, exclusive TX lease | SocketCAN RX/TX is non-blocking (`loop.add_reader`); a single owner removes the cross-process lock races the old stack had |
| adb (radio USB) | coordinated | `adb` **subprocess** (`asyncio.to_thread`/`create_subprocess_exec`) | libadb/USB is blocking; off the loop so it can't stall keepalive |
| T1 / `end0` (BroadR-Reach) | coordinated | `dumpcap` **subprocess** (CAP_NET_RAW via `wireshark` group) | pcap capture is its own process, out of the daemon's cgroup |
| ELK / radio-USB fastboot | coordinated; **daemon yields the can0 lease** | libusb **subprocess** (`can0_elk.py` / `elk_raw_boot.py`) | multi-MB blocking libusb transfers would freeze one loop; ELK takes the exclusive lease so the keepalive pauses while it owns the bus |
| UART (VIP console) | coordinated, **RX-only** | thread read / ser2net TCP client (**stubbed**: device unconfirmed) | blocking serial read off the loop; never transmits (pin 10 RXD only) |

The core **owns** only `can0`. The rest are legitimately owned by the kernel/ser2net/dumpcap/
systemd scopes; the daemon *coordinates* them (supervises a subprocess/thread) and never runs
their blocking I/O on its event loop. **ELK and calibration writes run as subprocesses and the
daemon yields them the bus** (takes the lease → keepalive pauses); a calibration write keeps the
`tools/bench/.../calibration_write_can0.py` out-of-cgroup isolation so a daemon restart can't
kill a write mid-package.

## CAN TX arbitration

- **Default:** the keepalive task transmits `0x53B` (InfotainmentActivationRequest, data
  `00 00 00 00 00 00 00 08`) every **2.0 s** — the bench-verified keepalive, which is *not* in
  the harness profile. A **missed transmit echo is not fatal** (skip the frame, keep the cadence);
  a full TX queue (ENOBUFS) **drops** the frame rather than bouncing the interface (a down/up
  re-enumerates the gs_usb CANable — bench-observed). Only **bus-off** aborts. *(Promoted from the
  hardened `tools/bench/bench_can/can0_radio.py`.)*
- **Exclusive lease:** one holder at a time. Acquiring it **pauses the keepalive** so the holder
  (an in-loop sequence, or an out-of-process ELK/cal subprocess) owns `can0` alone; releasing it
  resumes the keepalive. A second acquire while held is refused (`LeaseBusy`). **No priority
  queue, no frame-level preemption** (that would corrupt an in-flight ISO-TP exchange).
- **Co-send lane:** `can.cosend` puts one extra frame on the bus alongside the running keepalive
  (CAN arbitration shares it), counted, no lease — for periodic re-asserts.

## IPC protocol (unix socket, newline-delimited JSON)

Default socket: `/run/pibench/core.sock`. One JSON object per line.

Request/response — client writes `{"id":N,"op":"...",...}`, server replies
`{"id":N,"ok":true,"result":...}` or `{"id":N,"ok":false,"error":"..."}`:

| op | args | result |
|---|---|---|
| `ping` | — | `{pong, version}` |
| `status` | — | `{state, can, profile, resources}` |
| `resources` | — | the owned-vs-coordinated table |
| `can.cosend` | `id` (hex), `data` (hex), `ext?` | co-send result |
| `can.lease.acquire` | `holder`, `timeout?` | `{ok, token}` or `{ok:false, busy:true}` |
| `can.lease.release` | `token` | `{ok, released}` |
| `adb.devices` / `t1.status` / `elk.probe` / `uart.status` | — | coordinator result |

Event subscription — client writes `{"op":"subscribe","topics":["state","can"]}`; after an ack
the connection streams `{"event":"can","can":{...frame...}}` and `{"event":"state","state":{...}}`
lines (the web `/ws/can` and status views ride this).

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
| `ack` (default) | a healthy bus | keepalive **confirms** its `0x53B` echo; the observer sees it as a `T` frame |
| `no-ack-resilience` | radio absent / asleep / in fastboot | frames are **skipped, never confirmed** (`skipped>0`, `confirmed==0`); a later frame is still attempted (cadence survives a miss) |

Both also require: co-send admitted, the exclusive lease pauses/refuses/resumes, a real
unix-socket `status` round-trip succeeds, and the keepalive + reader tasks are still running at
the end with can0 up.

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

### Running alongside (not replacing) the old stack
The old `tools/bench/*` + dashboard stack is **not deployed** on the Fedora Pi (greenfield), so
there is no keepalive to race. If both are ever present, they do not collide by default: pibench
uses the socket `/run/pibench/core.sock` and (web) port 8088 — but **only one process may own the
`can0` keepalive at a time.** Do not run the old `pibench-can-keepalive.service` and `pibench.core`
together; `pibench.core` is the single owner.

## systemd units (`pibench/deploy/`)
- `pibench-core.service` — `Type=notify`, `WatchdogSec=60`, `AmbientCapabilities=CAP_NET_ADMIN
  CAP_NET_RAW` (brings up + binds can0 with no sudo), `RuntimeDirectory=pibench` (creates
  `/run/pibench`). `Wants=/After=` the can0 `.device` for ordered, self-healing restart on USB
  re-enumeration (not `BindsTo=`, which can leave it stopped).
- `pibench-web.service` — the FastAPI client; a soft `Wants=` of the core so a web restart never
  touches hardware.

Adjust `PYTHONPATH`/`ExecStart` paths to your deploy layout before enabling.

## Phase 1 status / seams for later
- **Done & verified (offline):** can0 owner (bring-up abstraction, keepalive, skip/drop/confirm
  discipline, observer fan-out, stats), exclusive lease + co-send, state store, unix-socket IPC
  (request/response + event stream), thin web client, two units, profile load + digest verify +
  schedule builders (keepalive/full/startup).
- **Clean seams (stubs this pass):** adb (`adb devices` live; scrcpy/install later), T1 (link
  status live; dumpcap lifecycle later), ELK (lsusb presence live; libusb entry/boot subprocess +
  lease-yield later — preserve `tx_padding=0x00` on the ISO-TP stack), UART (RX-only, **device
  mapping unconfirmed** — set `PIBENCH_UART_DEV` once the GPIO-header ttyS is identified).
- **Not yet promoted:** `candecode` + `gm_bench.dbc` signal decoder (rides the observer fan-out —
  drops in as another subscriber), the profile-driven `full`/`startup`/`vip-reset` sequences as
  lease-holding activities, calibration-write bus-yield wiring.
