"""The pibench core daemon: owns can0, runs the keepalive, serves the unix-socket IPC.

Run it:
  python -m pibench.core                      # real can0, bring it up, serve /run/pibench/core.sock
  python -m pibench.core --self-test          # no hardware: null bus, exercise everything, exit 0
  python -m pibench.core --null               # null bus, run until Ctrl-C (dev)

It is Type=notify: sd_notify(READY=1) once can0 is owned and the socket is served, then
WATCHDOG=1 heartbeats (promoted from can0_radio.sd_notify). One event loop; every blocking
coordinated resource (adb/T1/ELK/UART) is a thread/subprocess seam, never on this loop.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import signal
import socket as _socket
import sys
import tempfile
from pathlib import Path

from . import profile as prof
from .bus_backends import NullCanBackend, SocketCanBackend, SOCKETCAN_AVAILABLE
from .canbus import CanBusManager, LeaseBusy
from .decoder import SignalDecoder
from .wake import WakeActivity, WakeBusy
from . import powermode
from .ipc import IpcServer
from .state import StateStore
from .coordinators import build_coordinators

DEFAULT_SOCKET = "/run/pibench/core.sock"
WATCHDOG_INTERVAL = 8.0


def resolve_socket(args: argparse.Namespace) -> str:
    """Pick the IPC socket path. Precedence: --socket, then $PIBENCH_SOCKET, then a default that
    depends on the mode:
      * real daemon      -> /run/pibench/core.sock (systemd RuntimeDirectory=pibench creates it)
      * --self-test/--null (dev modes, must work with no Pi and no root) -> a per-user dir under
        $XDG_RUNTIME_DIR, else the system temp dir. /run is not writable on a dev host (and is
        read-only on macOS), so the dev modes must never depend on it.
    """
    if args.socket:
        return args.socket
    env = os.environ.get("PIBENCH_SOCKET")
    if env:
        return env
    if not (args.self_test or args.null):
        return DEFAULT_SOCKET
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    path = Path(base) / f"pibench-{os.getuid()}" / "core.sock"
    # AF_UNIX paths are short (104 bytes on macOS/BSD, 108 on Linux); macOS temp dirs are long.
    if len(str(path).encode()) > 100:
        path = Path("/tmp") / f"pibench-{os.getuid()}" / "core.sock"
    return str(path)


def sd_notify(state: str) -> None:
    """Best-effort sd_notify(3), no python-systemd dependency (promoted from can0_radio)."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with _socket.socket(_socket.AF_UNIX, _socket.SOCK_DGRAM) as s:
            s.sendto(state.encode(), addr)
    except OSError:
        pass


class Daemon:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.state = StateStore()
        self.profile: prof.Profile | None = None
        self.backend = None
        self.manager: CanBusManager | None = None
        self.decoder: SignalDecoder | None = None
        self.wake: WakeActivity | None = None
        self.power: powermode.PowerModeRepeater | None = None
        self.ipc: IpcServer | None = None
        self.coordinators: dict = {}
        self._stop = asyncio.Event()
        self._watchdog_task: asyncio.Task | None = None

    # ----- resource table for the IPC 'status' op --------------------------------------
    def _resource_table(self) -> dict:
        return {
            "can0": "owned (in-loop): bring-up, 0x53B keepalive, RX fan-out (stream + signal "
                    "decoder), exclusive TX lease, explicit radio.wake startup window, explicit "
                    "0x284 power-mode repeat on the co-send lane",
            "adb": "coordinated (subprocess): " + self.coordinators["adb"].describe(),
            "t1": "coordinated (dumpcap subprocess): " + self.coordinators["t1"].describe(),
            "elk": "coordinated (libusb subprocess); daemon YIELDS the can0 lease: "
                   + self.coordinators["elk"].describe(),
            "uart": "coordinated (RX-only reader): " + self.coordinators["uart"].describe(),
        }

    # ----- IPC dispatch ----------------------------------------------------------------
    async def dispatch(self, op: str, req: dict) -> dict:
        mgr = self.manager
        assert mgr is not None
        if op == "ping":
            return {"pong": True, "version": _version()}
        if op == "status":
            return {"state": self.state.snapshot(), "can": mgr.stats(),
                    "decode": self.decoder.summary() if self.decoder else {"enabled": False,
                                                                           "reason": "--no-decode"},
                    "power_mode": self.power.status(),
                    "profile": self._profile_info(), "resources": self._resource_table()}
        if op == "decode.snapshot":
            if self.decoder is None:
                return {"enabled": False, "reason": "--no-decode", "messages": []}
            return self.decoder.snapshot()
        if op == "can.link":
            return await mgr.refresh_link()
        if op == "radio.wake":
            # EXPLICIT only: the daemon never wakes the radio by itself.
            if self.profile is None:
                return {"ok": False, "error": "no harness profile loaded (--profile); the wake "
                                              "window is the captured cycle from that file"}
            flush = str(req.get("flush", "true")).lower() not in ("0", "false", "no")
            try:
                kw = {}
                if req.get("hold_after") is not None:
                    kw["hold_after"] = float(req["hold_after"])
                r = self.wake.start(self.profile, flush=flush,
                                    settle=float(req.get("settle", 0.0)),
                                    duration=float(req.get("duration", prof.STARTUP_WINDOW_S)),
                                    **kw)
            except (WakeBusy, ValueError) as e:
                return {"ok": False, "error": str(e)}
            if str(req.get("wait", "")).lower() in ("1", "true", "yes"):
                return {"ok": True, **r, "result": await self.wake.wait()}
            return {"ok": True, **r, "note": "running; poll radio.wake.status or state.wake"}
        if op == "radio.wake.status":
            return {"running": self.wake.running, **self.wake.last}
        # ----- engine power mode (0x284): VERIFIED frames only, EXPLICIT ops only -----------
        if op == "power.modes":
            return powermode.catalog()
        if op == "power.repeat.status":
            return self.power.status()
        if op in ("power.repeat.start", "power.send"):
            mode = req.get("mode")
            try:
                if op == "power.send":
                    return await self.power.send_once(mode)
                return await self.power.start(
                    mode, period=float(req.get("period", powermode.DEFAULT_PERIOD_S)))
            except powermode.PowerModeRefused as e:
                return {"ok": False, "refused": True, "mode": mode, "error": str(e)}
            except ValueError as e:
                return {"ok": False, "mode": mode, "error": str(e)}
        if op == "power.repeat.stop":
            return await self.power.stop()
        if op == "resources":
            return self._resource_table()
        if op == "can.cosend":
            frame = _frame_from_req(req)
            return await mgr.cosend(frame)
        if op == "can.lease.acquire":
            holder = str(req.get("holder") or "unknown")
            try:
                token = await mgr.acquire_lease(holder, timeout=req.get("timeout", 0.0))
            except LeaseBusy as e:
                return {"ok": False, "busy": True, "error": str(e)}
            return {"ok": True, "token": token, "holder": holder}
        if op == "can.lease.release":
            return mgr.release_lease(str(req.get("token") or ""))
        if op in ("adb.devices", "t1.status", "elk.probe", "uart.status"):
            name = op.split(".")[0]
            return await self.coordinators[name].handle(op)
        raise ValueError(f"unknown op {op!r}")

    def _profile_info(self) -> dict:
        if self.profile is None:
            return {"loaded": False, "note": "keepalive runs without it (0x53B is fixed); "
                                             "startup/full sequences need the profile"}
        p = self.profile
        return {"loaded": True, "path": p.path, "digest": p.digest, "frames": len(p.frames),
                "period": p.period, "bitrate": p.bitrate, "evidence": prof.PROFILE_EVIDENCE}

    # ----- lifecycle -------------------------------------------------------------------
    async def run(self) -> int:
        a = self.args
        a.socket = resolve_socket(a)
        # the keepalive needs no profile (0x53B is fixed); load + verify it if present
        if a.profile:
            try:
                self.profile = prof.load_profile(a.profile, require_digest=a.require_digest)
                self.state.update("radio", profile_digest=self.profile.digest)
            except Exception as e:  # noqa: BLE001 -- a bad/absent profile must not stop keepalive
                print(f"profile not loaded ({type(e).__name__}: {e}); keepalive-only", file=sys.stderr)

        use_null = a.null or a.self_test or not SOCKETCAN_AVAILABLE
        if a.null or a.self_test:
            self.backend = NullCanBackend(ack=not a.no_ack)
        elif not SOCKETCAN_AVAILABLE:
            print("SocketCAN unavailable on this host; refusing to pretend. Use --null for a "
                  "virtual bus.", file=sys.stderr)
            return 2
        else:
            self.backend = SocketCanBackend(a.iface, bring_up=not a.no_bring_up)

        self.manager = CanBusManager(self.backend, self.state, iface=a.iface)
        self.wake = WakeActivity(self.manager, self.state)
        self.power = powermode.PowerModeRepeater(self.manager, self.state)   # idle until asked
        self.coordinators = build_coordinators(self.state)

        try:
            info = await self.manager.start()
        except Exception as e:  # noqa: BLE001
            print(f"can0 bring-up failed: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(f"can0 owned ({self.backend.name}): {info}", file=sys.stderr)

        # Optional read-only RX subscriber: raw frames -> named signals in the state store.
        # A missing DBC / parser leaves it disabled (raw-only); it can never stop the owner.
        if not a.no_decode:
            self.decoder = SignalDecoder(self.manager, self.state, dbc_path=a.dbc)
            d = await self.decoder.start()
            print("decoder: " + (f"{d['message_count']} messages from {d['dbc']}" if d["enabled"]
                                 else f"DISABLED, raw-only ({d['reason']})"), file=sys.stderr)
        else:
            self.state.set("decode", {"enabled": False, "reason": "--no-decode"})

        self.ipc = IpcServer(a.socket, self.dispatch, manager=self.manager, state=self.state)
        try:
            await self.ipc.start()
        except OSError as e:
            # e.g. unwritable dir or an over-long AF_UNIX path: release can0 cleanly, don't
            # leave the keepalive running with no way to reach the daemon.
            print(f"IPC socket {a.socket!r} failed: {type(e).__name__}: {e}", file=sys.stderr)
            self.ipc = None
            await self._shutdown()
            return 1
        print(f"IPC serving at {a.socket}", file=sys.stderr)

        self._install_signals()
        sd_notify("READY=1")
        self._watchdog_task = asyncio.create_task(self._watchdog())

        if a.self_test:
            rc = await self._self_test()
            await self._shutdown()
            return rc

        if use_null and not (a.null or a.self_test):
            print("(running on null bus)", file=sys.stderr)
        stop = asyncio.ensure_future(self._stop.wait())
        lost = asyncio.ensure_future(self.manager.failed.wait())
        await asyncio.wait({stop, lost}, return_when=asyncio.FIRST_COMPLETED)
        for f in (stop, lost):
            f.cancel()
        if self.manager.failed.is_set() and not self._stop.is_set():
            # can0 is gone or bus-off: exit non-zero so Restart=always redoes the pinned
            # bring-up, instead of staying "alive" (and petting the watchdog) with a dead bus.
            print(f"can0 lost: {self.manager.fail_reason}; exiting for a supervised restart",
                  file=sys.stderr)
            await self._shutdown()
            return 1
        print("stop requested (signal): shutting down", file=sys.stderr)
        await self._shutdown()
        return 0

    async def _watchdog(self) -> None:
        try:
            while True:
                await asyncio.sleep(WATCHDOG_INTERVAL)
                sd_notify("WATCHDOG=1")
                if self.manager:
                    await self.manager.refresh_link()   # also republishes can.wire (ACK health)
        except asyncio.CancelledError:
            raise

    def _install_signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self._stop.set)

    async def _shutdown(self) -> None:
        sd_notify("STOPPING=1")
        if self._watchdog_task:
            self._watchdog_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watchdog_task
        # Each step is bounded and isolated: whatever happens to the IPC or the decoder, can0
        # MUST still be released (a stuck shutdown gets SIGABRTed with the link left up).
        for label, step in (("power-mode repeat", self.power.stop if self.power else None),
                            ("wake", self.wake.cancel if self.wake else None),
                            ("ipc", self.ipc.close if self.ipc else None),
                            ("decoder", self.decoder.stop if self.decoder else None)):
            if step is None:
                continue
            try:
                await asyncio.wait_for(step(), timeout=5.0)
            except Exception as e:  # noqa: BLE001
                print(f"shutdown: {label} did not stop cleanly ({type(e).__name__}: {e})",
                      file=sys.stderr)
        if self.manager:
            released = await self.manager.stop()
            print(f"can0 released: {released}; IPC socket removed", file=sys.stderr)

    # ----- offline smoke ---------------------------------------------------------------
    async def _self_test(self) -> int:
        """Exercise the owner end-to-end on the null bus; print JSON; exit 0 on success.

        Two modes with DIFFERENT pass criteria (both exit 0 when their own criteria hold):
          * ack (default)  -- a healthy bus: the keepalive must CONFIRM its 0x53B echo and the
                              observer must see it. This is the functional pass/fail gate.
          * --no-ack       -- a silent bus (radio absent/asleep/in fastboot): nothing can be
                              confirmed, so the gate is the RESILIENCE invariants instead --
                              frames are skipped (not confirmed), nothing raised, the keepalive
                              and reader tasks are still alive, and the socket still serves.
        """
        import json as _json
        mgr = self.manager
        assert mgr is not None
        no_ack = bool(self.args.no_ack)
        results: dict = {"mode": "no-ack-resilience" if no_ack else "ack", "checks": []}

        def check(name: str, ok: bool, detail=None) -> None:
            results["checks"].append({"name": name, "ok": bool(ok), "detail": detail})

        def tasks_alive() -> dict:
            return {"keepalive": mgr._keepalive_task is not None and not mgr._keepalive_task.done(),
                    "reader": mgr._reader_task is not None and not mgr._reader_task.done()}

        if no_ack:
            # 1) silent bus: the first frame must time out its echo and be SKIPPED, not confirmed
            #    (echo window is ECHO_TIMEOUT_S; allow a little over two windows).
            for _ in range(60):
                if mgr.tx_skipped >= 1:
                    break
                await asyncio.sleep(0.1)
            check("keepalive_skips_unconfirmed", mgr.tx_skipped >= 1 and mgr.tx_confirmed == 0,
                  {"tx": mgr.stats()["tx"]})
            # 2) ...and then it HOLDS: with one frame outstanding nothing more is queued (no
            #    backlog, no ENOBUFS), slot after slot.
            for _ in range(60):
                if mgr.tx_held >= 1:
                    break
                await asyncio.sleep(0.1)
            tx = mgr.stats()["tx"]
            check("keepalive_holds_at_one_outstanding",
                  tx["held"] >= 1 and tx["skipped"] == 1 and tx["outstanding"] == 1
                  and tx["dropped"] == 0, {"tx": tx})
        else:
            # 1) keepalive confirms its own 0x53B echoes on the (acking) null bus
            await asyncio.sleep(0.2)
            for _ in range(30):
                if mgr.tx_confirmed >= 1:
                    break
                await asyncio.sleep(0.1)
            check("keepalive_confirms", mgr.tx_confirmed >= 1, {"tx": mgr.stats()["tx"]})

            # 2) observer fan-out sees the keepalive frame as a TX ('T') frame
            q = mgr.subscribe()
            saw_tx = False
            with contextlib.suppress(asyncio.TimeoutError):
                for _ in range(5):
                    msg = await asyncio.wait_for(q.get(), timeout=2.5)
                    if msg.get("id") == "53B":
                        saw_tx = True
                        break
            mgr.unsubscribe(q)
            check("observer_sees_keepalive", saw_tx)

        # decoder: a wire-side RX frame (0x4DA door open) must land in the state store as a
        # NAMED, LABELLED signal; in ack mode the keepalive's own echo must decode too. A decoder
        # pointed at a missing DBC must degrade to disabled without raising (raw-only).
        if self.decoder is not None and self.decoder.enabled:
            self.backend.inject(prof.Frame(0x4DA, bytes.fromhex("0000000000000001")))
            sig = {}
            for _ in range(30):
                sig = self.state.get("signals", {}) or {}
                if "GM_DoorAndTop" in sig and (no_ack or "GM_InfotainmentActivation" in sig):
                    break
                await asyncio.sleep(0.1)
            door = sig.get("GM_DoorAndTop", {})
            ok = (door.get("dir") == "R"
                  and door.get("signals", {}).get("DriverDoorOpen") == {"raw": 1, "value": "OPEN"})
            if not no_ack:
                ka = sig.get("GM_InfotainmentActivation", {})
                ok = ok and ka.get("dir") == "T" and \
                    ka.get("signals", {}).get("InfotainmentActivationReq", {}).get("raw") == 1
            check("decoder_signals_in_state", ok, sig)
        elif self.decoder is not None:      # started but the bundled DBC did not load
            check("decoder_signals_in_state", False, self.decoder.summary())
        ghost = SignalDecoder(mgr, StateStore(), dbc_path="/nonexistent/pibench-missing.dbc")
        gs = await ghost.start()
        await ghost.stop()
        check("decoder_degrades_without_dbc", gs["enabled"] is False and bool(gs["reason"]), gs)

        # co-send one frame (admission only; on a silent bus there is no echo to see)
        cs = await mgr.cosend(prof.Frame(0x284, bytes.fromhex("000000000002")))
        check("cosend", cs.get("ok") is True, cs)

        # exclusive lease acquire -> keepalive pauses -> release -> resumes
        token = await mgr.acquire_lease("self-test")
        paused = not mgr._keepalive_gate.is_set()
        busy = False
        try:
            await mgr.acquire_lease("intruder", timeout=0.0)   # must be refused while held
        except LeaseBusy:
            busy = True
        rel = mgr.release_lease(token)
        resumed = mgr._keepalive_gate.is_set()
        check("lease_exclusive", paused and busy and rel.get("ok") and resumed,
              {"paused": paused, "second_refused": busy, "released": rel, "resumed": resumed})

        # ----- engine power-mode repeat (0x284 on the co-send lane) ----------------------
        pm = self.power

        # an unverified mode (service) and an unknown one must be REFUSED: nothing transmitted,
        # nothing started, and the refusal carries the catalog's reason
        c0 = mgr.cosends
        refusals = {}
        for bad in ("service", "bogus"):
            try:
                await pm.start(bad, period=1.0)
                refusals[bad] = "STARTED (must not happen)"
            except powermode.PowerModeRefused as e:
                refusals[bad] = str(e)
        one_shot = await self.dispatch("power.send", {"mode": "service"})
        cat = powermode.catalog()
        tx_able = sorted(m["name"] for m in cat["modes"] if m["transmittable"])
        check("power_mode_refuses_unverified",
              "no verified CAN frame" in refusals["service"]
              and "unknown power mode" in refusals["bogus"]
              and one_shot.get("refused") is True and mgr.cosends == c0 and not pm.running
              and tx_able == ["accessory", "off", "propulsion", "run"]
              and self.state.get("power_mode") == {"mode": None, "running": False},
              {"refusals": {k: v[:90] for k, v in refusals.items()}, "one_shot": one_shot.get("error", "")[:60],
               "transmittable": tx_able, "cosends_delta": mgr.cosends - c0})

        def drain(q: asyncio.Queue) -> list:
            out = []
            while not q.empty():
                out.append(q.get_nowait())
            return out

        if no_ack:
            # nothing is ACKing (one keepalive frame outstanding): every tick must be HELD, so
            # the repeat cannot rebuild a stale backlog in the adapter
            await pm.start("run", period=1.0)
            await asyncio.sleep(1.3)
            st = pm.status()
            await pm.stop()
            check("power_mode_repeat_holds_when_unacked",
                  st["sends_ok"] == 0 and st["held"] >= 2 and mgr.cosends == c0
                  and mgr.keepalive_outstanding == 1, {"status": st, "cosends_delta": mgr.cosends - c0})
        else:
            # select OFF, then RUN: RUN replaces OFF (one active mode), and its 0x284 frame is
            # co-sent at the cadence while the keepalive keeps its own 2 s cadence untouched
            tx0 = dict(mgr.stats()["tx"])
            q = mgr.subscribe()
            drain(q)                                  # discard the replay buffer
            await pm.start("off", period=1.0)
            started = await pm.start("run", period=1.0)
            await asyncio.sleep(2.4)                  # RUN at t=0, 1, 2
            st = pm.status()
            published = self.state.get("power_mode")
            token = await mgr.acquire_lease("self-test-power")
            leased_tick = await pm._tick()            # exclusive lease held -> tick is held
            mgr.release_lease(token)
            seen = drain(q)
            stopped = await pm.stop()
            await asyncio.sleep(1.3)                  # more than one period after stop
            rest = drain(q)
            late = [m for m in rest if m["id"] == "284"]
            mgr.unsubscribe(q)
            tx1 = mgr.stats()["tx"]
            run = [m for m in seen if m["id"] == "284" and m["data"] == "000000001000"]
            off = [m for m in seen if m["id"] == "284" and m["data"] == "000000000000"]
            gaps = [round(b["t"] - a["t"], 3) for a, b in zip(run, run[1:])]
            ka = [m for m in seen + rest if m["id"] == "53B"]
            ka_gaps = [round(b["t"] - a["t"], 3) for a, b in zip(ka, ka[1:])]
            sig = (self.state.get("signals", {}) or {}).get("GM_SysPowerModeAuth", {})
            unperturbed = all(tx1[k] == tx0[k] for k in ("skipped", "dropped", "held", "late",
                                                         "outstanding"))
            check("power_mode_repeat_cadence_keepalive_unperturbed",
                  started.get("replaced") == "off" and started.get("first") == "sent"
                  and len(off) == 1 and len(run) == 3
                  and all(abs(g - 1.0) < 0.2 for g in gaps) and all(m["dlc"] == 6 for m in run)
                  and st["sends_ok"] == 3 and st["sends_failed"] == 0
                  and tx1["cosends"] - tx0["cosends"] == 4
                  and unperturbed and tx1["confirmed"] > tx0["confirmed"]
                  and len(ka_gaps) >= 1 and all(abs(g - 2.0) < 0.25 for g in ka_gaps)
                  and published.get("mode") == "run" and published.get("running") is True
                  and leased_tick == "held"
                  and sig.get("signals", {}).get("SysPwrModeAuth", {}).get("value") == "RUN",
                  {"run_frames": len(run), "run_gaps_s": gaps, "off_frames": len(off),
                   "keepalive_gaps_s": ka_gaps, "tx_before": tx0, "tx_after": tx1,
                   "status": {k: st[k] for k in ("mode", "period_s", "sends_ok", "held")},
                   "leased_tick": leased_tick, "decoded": sig.get("signals")})
            check("power_mode_repeat_stops",
                  stopped.get("stopped") == "run" and not pm.running and late == []
                  and self.state.get("power_mode", {}).get("running") is False,
                  {"stopped": stopped.get("stopped"), "frames_after_stop": len(late),
                   "state": {k: self.state.get("power_mode", {}).get(k) for k in ("mode", "running")}})

        # IPC round-trip over the real unix socket (the daemon is still serving)
        ipc_ok = await self._ipc_roundtrip()
        check("ipc_roundtrip", ipc_ok.get("ok", False), ipc_ok)

        # ACK health must tell the two buses apart (an adapter echo alone is not proof)
        wire = mgr.wire_health()
        check("wire_health", wire["wire"] == ("no-ack" if no_ack else "ok"), wire)

        # nothing died along the way: both can0 tasks still running, bus still up
        alive = tasks_alive()
        check("daemon_still_running", alive["keepalive"] and alive["reader"] and mgr.up,
              {**alive, "up": mgr.up, "last_error": mgr.last_error})

        # radio.wake on the virtual bus with a tiny synthetic cycle: lease taken, link flushed,
        # the cycle replayed for the window, lease released, keepalive running again. On the
        # silent bus the window must wait on its first frame (not pile up) and report
        # no-response.
        cyc = prof.Profile(period=0.05, cycles_checked=0, bitrate=500000, digest="self-test",
                           frames=(prof.Frame(0x145, bytes(8)), prof.Frame(0x529, bytes(6)),
                                   prof.Frame(0x1F5, bytes(8))),
                           offsets=(0.0, 0.01, 0.02))
        held_before = mgr.tx_held
        self.wake.start(cyc, duration=1.0)
        await asyncio.sleep(0.3)
        mid = {"lease": mgr.lease_status(), "phase": self.wake.last.get("phase")}
        w = await self.wake.wait()
        after = {"lease": mgr.lease_status(), "gate": mgr._keepalive_gate.is_set()}
        if no_ack:
            ok = (w.get("result") == "no-response" and w.get("sent") == 1
                  and w.get("confirmed") == 0 and bool(w.get("reflushed")))
        else:
            ok = (w.get("result") == "woke" and w.get("cycles", 0) >= 15
                  and w.get("confirmed") == w.get("sent") and w.get("dropped") == 0)
        ok = ok and w.get("ended") == "cap"      # no radio frame arrived: the cap must apply
        ok = (ok and mid["lease"]["holder"] == "radio.wake" and bool(w.get("flushed"))
              and not after["lease"]["held"] and after["gate"])
        check("wake_window", ok, {"mid": mid, "after": after, "wake": w})

        if not no_ack:
            # END ON DETECTION: with a 5 s cap, a radio-originated frame arriving 0.2 s in must
            # end the window hold_after (0.3 s) later -- not at the cap -- and count as woke.
            self.wake.start(cyc, duration=5.0, hold_after=0.3)
            await asyncio.sleep(0.2)
            self.backend.inject(prof.Frame(0x267, bytes.fromhex("428f428f428f0000")))
            w2 = await self.wake.wait()
            check("wake_ends_on_detection",
                  w2.get("result") == "woke" and w2.get("ended") == "detected"
                  and w2.get("elapsed", 9) < 1.5 and w2.get("wire_frames") == 1
                  and w2.get("wire_new_ids") == ["267"] and not mgr.lease_status()["held"], w2)

        if no_ack:
            # the bus comes back: the echo of the one outstanding keepalive frame arrives late
            # -> it is settled (not re-sent), and the 2 s cadence resumes with confirmed frames.
            for _ in range(50):
                if mgr.stats()["tx"]["outstanding"] == 1 or mgr.tx_held > held_before:
                    break
                await asyncio.sleep(0.1)
            before = mgr.stats()["tx"]
            self.backend.ack = True
            self.backend.echo_late(prof.KEEPALIVE_FRAME)
            for _ in range(40):
                if mgr.tx_confirmed >= 1:
                    break
                await asyncio.sleep(0.1)
            tx = mgr.stats()["tx"]
            check("keepalive_resumes_on_late_echo",
                  before["outstanding"] == 1 and tx["late"] == 1 and tx["outstanding"] == 0
                  and tx["confirmed"] >= 1 and tx["dropped"] == 0, {"before": before, "after": tx})

        # LAST (it kills the reader): a dead socket must be fatal, not a silent task death --
        # the real daemon exits non-zero on manager.failed so systemd restarts the bring-up.
        self.backend.inject_failure(OSError(100, "Network is down (injected)"))
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(mgr.failed.wait(), timeout=2.0)
        check("dead_bus_is_fatal", mgr.failed.is_set(), mgr.fail_reason)

        results["all_ok"] = all(c["ok"] for c in results["checks"])
        results["socket"] = self.args.socket
        results["stats"] = mgr.stats()
        print(_json.dumps(results, indent=2))
        return 0 if results["all_ok"] else 1

    async def _ipc_roundtrip(self) -> dict:
        import json as _json
        try:
            reader, writer = await asyncio.open_unix_connection(self.args.socket)
        except OSError as e:
            return {"ok": False, "error": f"connect: {e}"}
        try:
            writer.write((_json.dumps({"id": 1, "op": "status"}) + "\n").encode())
            await writer.drain()
            line = await asyncio.wait_for(reader.readline(), timeout=3.0)
            resp = _json.loads(line)
            return {"ok": bool(resp.get("ok")) and "can" in resp.get("result", {}),
                    "can_state": resp.get("result", {}).get("can", {}).get("state")}
        except (OSError, ValueError, asyncio.TimeoutError) as e:
            return {"ok": False, "error": str(e)}
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


def _version() -> str:
    import pibench
    return pibench.__version__


def _frame_from_req(req: dict) -> prof.Frame:
    cid = req.get("id")
    if isinstance(cid, str):
        cid = int(cid, 16)
    data = bytes.fromhex(req.get("data", ""))
    return prof.Frame(int(cid), data, ext=bool(req.get("ext", False)))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pibench.core", description=__doc__.splitlines()[0])
    p.add_argument("--iface", default=os.environ.get("PIBENCH_CAN_IFACE", "can0"))
    p.add_argument("--socket", default=None,
                   help=f"IPC unix socket (default: $PIBENCH_SOCKET, else {DEFAULT_SOCKET}; "
                        "in --self-test/--null a per-user path under $XDG_RUNTIME_DIR or the "
                        "temp dir, so dev modes never need /run)")
    p.add_argument("--profile", default=os.environ.get("PIBENCH_HARNESS_PROFILE",
                                                        "/var/lib/pibench/harness-profile.json"))
    p.add_argument("--null", action="store_true", help="use the virtual (null) CAN bus")
    p.add_argument("--no-ack", action="store_true",
                   help="null bus: never confirm sends (simulate a silent/no-ACK radio)")
    p.add_argument("--self-test", action="store_true",
                   help="null bus: run the offline smoke checks, print JSON, exit")
    p.add_argument("--no-bring-up", action="store_true",
                   help="real bus: do not run `ip link` (interface already configured/up)")
    p.add_argument("--dbc", default=os.environ.get("PIBENCH_DBC"),
                   help="DBC for the signal decoder (default: the bundled gm_bench.dbc); a "
                        "missing/bad file just disables decoding")
    p.add_argument("--no-decode", action="store_true",
                   help="do not start the signal decoder (raw frames only)")
    p.add_argument("--no-require-digest", dest="require_digest", action="store_false",
                   help="accept a profile whose digest differs from the pinned reference")
    p.set_defaults(require_digest=True)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(Daemon(args).run())
    except KeyboardInterrupt:
        return 130
