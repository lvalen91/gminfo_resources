"""ELK / radio-USB coordinator: pyusb/libusb + can0_elk.py work runs as a SUBPROCESS, and the
daemon YIELDS the core's exclusive can0 lease to it for any CAN-side step (ISO-TP ELK entry).

Why off-loop: elk_raw_boot.py streams tens of MB block-by-block over blocking libusb calls -- on
the core's single event loop that would freeze the keepalive and RX fan-out. So ELK is always a
subprocess (tools/bench/bench_can/can0_elk.py / elk_raw_boot.py), supervised here. The CAN ELK
entry needs tx_padding=0x00 on its ISO-TP stack (the VIP ignores unpadded single frames) -- that
fix already lives in can0_elk.py and is preserved.

The seam (what elk.check / elk.enter do):
  acquire the core's exclusive lease (`async with manager.lease(...)` -> keepalive pauses, the
  co-send lane closes, the core is SILENT) -> run can0_elk.py `--<mode> --no-lock` as a subprocess
  (it must NOT run its own exclusive_can0(): the core already owns the bus) -> parse its JSON ->
  release the lease (guaranteed by the async context manager, even on error/timeout).

Ops:
  elk.probe   non-destructive: is the radio USB (8087:09EF) enumerated? (lsusb; no lease)
  elk.check   non-destructive readiness over can0 (3E00/1003 + read the VIP gate word). Takes
              the lease; sends frames but writes nothing and does not reboot.
  elk.enter   DESTRUCTIVE: SecurityAccess (27 0D/0E) -> VIP gate write at 0xFEBD0CF8 ->
              routine 31 01 F0 00 81 80 03 -> restore the gate word. Reboots the SoC into ELK.
              Daemon-gated: energized + an explicit confirm token (it reboots the unit). The
              gate write is done and auto-restored inside can0_elk.py; this seam never touches
              flashing/erase/raw-boot paths.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from .base import Coordinator

ELK_USB = (0x8087, 0x09EF)   # gminfo37 radio in fastboot/ADB composite
ELK_IFACE_SIG = (0xFF, 0x42, 0x03)   # FF/42/03 = ELK fastboot (FF/42/01 = normal AAOS ADB)

CHECK_TIMEOUT_S = 30.0
ENTER_TIMEOUT_S = 60.0


class ElkCoordinator(Coordinator):
    name = "elk"

    def __init__(self, state, manager=None) -> None:
        super().__init__(state)
        # The CanBusManager: needed to YIELD the exclusive can0 lease to the subprocess so the
        # keepalive pauses and the core is silent during the SecurityAccess/XCP transaction.
        self.manager = manager

    def describe(self) -> str:
        return (f"probe USB {ELK_USB[0]:04X}:{ELK_USB[1]:04X}; elk.check (non-destructive can0 "
                "readiness) and elk.enter (DESTRUCTIVE: reboots the SoC into ELK) take the core's "
                "exclusive lease (keepalive pauses) and run can0_elk.py --no-lock off-loop")

    async def handle(self, op: str) -> dict:
        if op == "elk.probe":
            return await self._probe()
        return {"ok": False, "error": f"elk has no op {op!r}"}

    # ----- probe (no lease) -------------------------------------------------------------
    async def _probe(self) -> dict:
        """Non-destructive: is the radio USB present, and does it expose the ELK fastboot iface?
        Uses lsusb (no pyusb dependency in the core) -- the real libusb probe is a subprocess seam."""
        r = await self._run(["lsusb", "-d", f"{ELK_USB[0]:04x}:{ELK_USB[1]:04x}"], timeout=5.0)
        present = bool(r.get("ok") and r.get("stdout", "").strip())
        self.state.update("radio", usb_present=present)
        return {"ok": True, "usb_present": present,
                "vid_pid": f"{ELK_USB[0]:04X}:{ELK_USB[1]:04X}",
                "note": "iface-class detail (FF/42/03=ELK) needs the libusb subprocess seam; "
                        "lsusb only confirms the device is enumerated",
                "detail": r.get("stdout", "").strip() or r.get("error")}

    # ----- subprocess seam (lease-wrapped) ----------------------------------------------
    @staticmethod
    def _bench_can_dir() -> str:
        """Where can0_elk.py (and can0_radio / can0_dev, which it imports) live. Relative to this
        package by default (<repo>/tools/bench/bench_can); override with PIBENCH_BENCH_CAN_DIR."""
        env = os.environ.get("PIBENCH_BENCH_CAN_DIR")
        if env:
            return env
        return str(Path(__file__).resolve().parents[3] / "tools" / "bench" / "bench_can")

    @staticmethod
    def _elk_python() -> str:
        """The interpreter that has python-can + can-isotp + pyusb (the deploy venv). On the Pi
        the core runs under that venv, so sys.executable is it; override with PIBENCH_ELK_PYTHON."""
        return os.environ.get("PIBENCH_ELK_PYTHON") or sys.executable

    def _argv(self, mode: str, iface: str) -> list[str]:
        return [self._elk_python(), str(Path(self._bench_can_dir()) / "can0_elk.py"),
                f"--{mode}", "--no-lock", "--iface", iface]

    async def _exec_tool(self, argv: list[str], cwd: str, env: dict, timeout: float) -> dict:
        """Run can0_elk.py off-loop. Never raises; returns rc/stdout/stderr. (Patched in tests.)"""
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=cwd, env=env,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        except (FileNotFoundError, OSError) as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "argv": argv}
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            import contextlib
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
            return {"ok": False, "error": f"timeout after {timeout}s", "argv": argv}
        return {"ok": proc.returncode == 0, "rc": proc.returncode, "argv": argv,
                "stdout": out.decode(errors="replace"), "stderr": err.decode(errors="replace")}

    async def _run_tool(self, mode: str, iface: str, timeout: float, inside_lease=None) -> dict:
        """YIELD the exclusive lease to the can0_elk.py subprocess (keepalive pauses), run it,
        parse its JSON, OPTIONALLY run `inside_lease(parsed)` while the lease is STILL held, then
        release the lease (the async CM guarantees release even on error/timeout).

        `inside_lease` is the hook for work that must happen before the keepalive can resume -- on
        a successful --enter, stopping the keepalive so no stray 0x53B frame hits the rebooting
        SoC the instant the gate reopens (see enter()).

        Returns {ok, result|error, argv, stderr, leased}. `leased` is False only if we could not
        take the bus (no manager / lease failed) -- then no subprocess ran and nothing was sent."""
        if self.manager is None:
            return {"ok": False, "error": "elk coordinator has no can0 manager; cannot take the "
                    "lease", "leased": False}
        argv = self._argv(mode, iface)
        cwd = self._bench_can_dir()
        env = dict(os.environ, PIBENCH_CORE_OWNS_CAN="1")   # belt-and-suspenders with --no-lock
        parsed = None
        async with self.manager.lease(f"elk-{mode}"):
            r = await self._exec_tool(argv, cwd, env, timeout)
            if r.get("ok") and isinstance(r.get("stdout"), str):
                try:
                    parsed = json.loads(r["stdout"])
                except ValueError as e:
                    r["ok"] = False
                    r["error"] = f"could not parse can0_elk.py output as JSON: {e}"
            if inside_lease is not None:
                # runs with the lease still held (keepalive paused), so e.g. stopping the
                # keepalive here means the gate reopens on release with nothing left to transmit
                await inside_lease(parsed)
        return {"ok": bool(r.get("ok")), "result": parsed, "argv": argv,
                "error": r.get("error"), "stderr": r.get("stderr"), "rc": r.get("rc"),
                "leased": True}

    # ----- ops --------------------------------------------------------------------------
    async def check(self, iface: str = "can0") -> dict:
        """Non-destructive readiness over can0 (3E00/1003 + read the VIP gate word). Takes the
        lease so the probes do not contend with the keepalive; no write, no reboot, no lifecycle
        change."""
        r = await self._run_tool("check", iface, CHECK_TIMEOUT_S)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": False, "ready": res.get("ready"),
                "transport": res, "leased": r.get("leased"),
                "error": r.get("error"), "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    async def enter(self, iface: str = "can0") -> dict:
        """DESTRUCTIVE candidate ELK entry via the subprocess (the daemon has already enforced the
        confirm + energized + radio-responding gate). Takes the lease, runs --enter --no-lock;
        on a confirmed entry STOPS the keepalive while the lease is still held (so no stray 0x53B
        hits the rebooting SoC when the gate reopens), then releases, then a short probe to report
        whether the ELK USB enumerated. Honest state update (radio usb/mode)."""
        stopped = {"keepalive": False}

        async def _quiesce(parsed):
            # inside the lease, keepalive paused: on a confirmed entry, STOP it for good now so it
            # cannot resume transmitting to the rebooting SoC the instant the lease releases.
            if parsed and parsed.get("ok"):
                stopped["keepalive"] = await self.manager.stop_keepalive()

        r = await self._run_tool("enter", iface, ENTER_TIMEOUT_S, inside_lease=_quiesce)
        res = r.get("result") or {}
        entered = bool(r["ok"] and res.get("ok"))
        out = {"ok": entered, "destructive": True, "entry": res, "leased": r.get("leased"),
               "error": r.get("error") or (None if entered else res.get("error")),
               "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}
        if entered:
            # The SoC is rebooting into ELK; its normal CAN frames stop. Record the mode now; the
            # probe below fills usb_present once 8087:09EF (re)enumerates.
            out["keepalive_stopped_under_lease"] = stopped["keepalive"]
            self.state.update("radio", mode="elk", responding=False)
            probe = await self._probe()
            out["probe"] = probe
            out["usb_present"] = probe.get("usb_present")
        return out


def _tail(s, n: int = 800):
    """Keep subprocess stderr bounded in the IPC reply."""
    if not s:
        return None
    s = str(s)
    return s if len(s) <= n else "..." + s[-n:]
