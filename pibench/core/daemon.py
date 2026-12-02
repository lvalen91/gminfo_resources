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
        self.ipc: IpcServer | None = None
        self.coordinators: dict = {}
        self._stop = asyncio.Event()
        self._watchdog_task: asyncio.Task | None = None

    # ----- resource table for the IPC 'status' op --------------------------------------
    def _resource_table(self) -> dict:
        return {
            "can0": "owned (in-loop): bring-up, 0x53B keepalive, RX fan-out, exclusive TX lease",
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
                    "profile": self._profile_info(), "resources": self._resource_table()}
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
        # profile is optional for keepalive-only phase-1; load + verify if present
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
        self.coordinators = build_coordinators(self.state)

        try:
            info = await self.manager.start()
        except Exception as e:  # noqa: BLE001
            print(f"can0 bring-up failed: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(f"can0 owned ({self.backend.name}): {info}", file=sys.stderr)

        self.ipc = IpcServer(a.socket, self.dispatch, manager=self.manager, state=self.state)
        await self.ipc.start()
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
        await self._stop.wait()
        await self._shutdown()
        return 0

    async def _watchdog(self) -> None:
        try:
            while True:
                await asyncio.sleep(WATCHDOG_INTERVAL)
                sd_notify("WATCHDOG=1")
                if self.manager:
                    self.state.update("can", **{"keepalive_health": self.manager.stats()["state"]})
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
        if self.ipc:
            await self.ipc.close()
        if self.manager:
            await self.manager.stop()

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
            # 2) ...and it keeps going: a later frame is attempted too (cadence survives a miss)
            first = mgr.tx_skipped
            for _ in range(60):
                if mgr.tx_skipped > first:
                    break
                await asyncio.sleep(0.1)
            check("keepalive_keeps_cadence", mgr.tx_skipped > first, {"tx": mgr.stats()["tx"]})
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

        # IPC round-trip over the real unix socket (the daemon is still serving)
        ipc_ok = await self._ipc_roundtrip()
        check("ipc_roundtrip", ipc_ok.get("ok", False), ipc_ok)

        # nothing died along the way: both can0 tasks still running, bus still up
        alive = tasks_alive()
        check("daemon_still_running", alive["keepalive"] and alive["reader"] and mgr.up,
              {**alive, "up": mgr.up, "last_error": mgr.last_error})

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
