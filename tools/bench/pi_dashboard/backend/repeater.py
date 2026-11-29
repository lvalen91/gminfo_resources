"""Server-side named periodic CAN co-sends ("repeat send").

Why this exists: the Controls tab's "Repeat send" (re-assert the selected power mode every
5/10/15 s) used to be a browser setInterval(). A tab reload, a backgrounded/throttled tab
or navigating away silently ended it, and its fetch errors were swallowed. This module
moves the loop into the backend process: each named repeat is an asyncio.Task owned by
the module-level REPEATER, independent of any HTTP request or WebSocket, so it keeps
running across browser reloads, disconnects and multiple clients, for the life of the
uvicorn process. A dashboard restart clears every repeat (no persistence, by design).

Transmission: every tick calls sequences.send_one_frame(..., pause_keepalive=False) -- the
existing CO-SEND path (one extra frame alongside the running keepalive, CAN arbitration
shares the bus). That path takes no bus lock, never calls _stop_continuous(), and never
runs systemctl: a repeat therefore never pauses, stops, starts or restarts
pibench-can-keepalive.service and never ends a running continuous sequence. This module
deliberately has no other transmit path and no way to select the pausing (single-owner)
mode -- pause_keepalive is hard-coded False below.

Safety model (unchanged): a repeat co-sends a frame exactly as POST /api/can/send with
pause_keepalive=false already permits for one frame; the UI only arms the power-mode
repeat after that mode's Tier-2 plan->execute succeeded, as before.

Names: each repeat is keyed by a short name ("power-mode" today), so several can run at
once without touching each other. Starting a name that is already running stops the old
task first (and waits for it to exit), so there is never more than one sender per name.
"""
from __future__ import annotations

import asyncio
import contextlib
import re
import time

from . import sequences

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
MIN_INTERVAL_S = 1.0     # floor: a repeat is a slow re-assert, never a bus flood
MAX_INTERVAL_S = 3600.0
MAX_REPEATS = 16
# How long stop() waits for a task to finish an in-flight send (_tx_one_frame's socket
# timeout is 2.0 s) before cancelling it outright.
_STOP_WAIT_S = 5.0


class _Entry:
    __slots__ = ("name", "label", "can_id", "data", "extended", "interval", "started_at",
                 "stop_event", "task", "sends_ok", "sends_failed", "consecutive_failures",
                 "last_result", "crashed")

    def __init__(self, name: str, label: str | None, can_id: int, data: bytes,
                 extended: bool, interval: float):
        self.name = name
        self.label = label
        self.can_id = can_id
        self.data = data
        self.extended = extended
        self.interval = interval
        self.started_at = time.time()
        self.stop_event = asyncio.Event()
        self.task: asyncio.Task | None = None
        self.sends_ok = 0
        self.sends_failed = 0
        self.consecutive_failures = 0
        self.last_result: dict | None = None
        self.crashed: str | None = None

    def as_dict(self) -> dict:
        running = self.task is not None and not self.task.done()
        return {
            "name": self.name,
            "label": self.label,
            "can_id": f"{self.can_id:08X}" if self.extended else f"{self.can_id:03X}",
            "extended": self.extended,
            "data_hex": self.data.hex(),
            "dlc": len(self.data),
            "interval_secs": self.interval,
            "started_at": self.started_at,
            "running": running,
            "sends_ok": self.sends_ok,
            "sends_failed": self.sends_failed,
            "consecutive_failures": self.consecutive_failures,
            "last_result": self.last_result,
            "error": self.crashed,
            "mode": "co-send (keepalive never paused)",
        }


class Repeater:
    """Process-lifetime manager of named periodic co-sends. One instance (REPEATER)."""

    def __init__(self) -> None:
        self._entries: dict[str, _Entry] = {}
        # Serializes start/stop bookkeeping only (two clients starting the same name at
        # once). This is NOT the bus lock: a tick never takes or waits on that.
        self._mgmt_lock = asyncio.Lock()

    async def _run(self, e: _Entry) -> None:
        try:
            while True:
                # Sleep one interval first (the initial frame was the caller's own send),
                # waking early if stop() is requested.
                try:
                    await asyncio.wait_for(e.stop_event.wait(), timeout=e.interval)
                    return  # stop requested
                except asyncio.TimeoutError:
                    pass
                at = time.time()
                try:
                    r = await sequences.send_one_frame(
                        f"repeat:{e.name}", e.can_id, e.data, e.extended, pause_keepalive=False)
                except asyncio.CancelledError:
                    raise
                except Exception as ex:  # never let one bad tick end the repeat
                    r = {"ok": False, "error": f"{type(ex).__name__}: {ex}"}
                ok = bool(r.get("ok"))
                e.last_result = {"ok": ok, "at": at, "error": r.get("error"),
                                 "note": r.get("note")}
                if ok:
                    e.sends_ok += 1
                    e.consecutive_failures = 0
                else:
                    e.sends_failed += 1
                    e.consecutive_failures += 1
        except asyncio.CancelledError:
            raise
        except Exception as ex:  # defensive: surface an unexpected loop crash in status()
            e.crashed = f"repeat loop ended unexpectedly: {type(ex).__name__}: {ex}"

    async def _stop_entry(self, e: _Entry) -> None:
        e.stop_event.set()
        task = e.task
        if task is None or task.done():
            return
        try:
            # Let an in-flight send finish so no stray frame goes out after stop returns.
            await asyncio.wait_for(asyncio.shield(task), timeout=_STOP_WAIT_S)
        except asyncio.TimeoutError:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        except Exception:
            pass  # the loop records its own failures; stopping must not raise

    async def start(self, name: str, can_id: int, data: bytes, extended: bool,
                    interval_secs: float, label: str | None = None) -> dict:
        """Start (or restart, replacing) the named repeat. Validates its own arguments
        (raises ValueError) so callers other than app.py get the same limits."""
        if not NAME_RE.match(name or ""):
            raise ValueError("repeat name must be 1-64 chars of [A-Za-z0-9_.-], starting alphanumeric")
        interval = float(interval_secs)
        if not (MIN_INTERVAL_S <= interval <= MAX_INTERVAL_S):  # also rejects NaN
            raise ValueError(f"interval_secs must be between {MIN_INTERVAL_S:g} and {MAX_INTERVAL_S:g}")
        if len(data) > 8:
            raise ValueError("classic CAN frame carries at most 8 data bytes")
        if extended and not (0 <= can_id <= 0x1FFFFFFF):
            raise ValueError("extended (29-bit) id must be <= 0x1FFFFFFF")
        if not extended and not (0 <= can_id <= 0x7FF):
            raise ValueError("standard (11-bit) id must be <= 0x7FF")
        async with self._mgmt_lock:
            old = self._entries.get(name)
            if old is None and len(self._entries) >= MAX_REPEATS:
                raise ValueError(f"at most {MAX_REPEATS} named repeats may exist at once")
            replaced = None
            if old is not None:
                await self._stop_entry(old)
                replaced = old.as_dict()
            e = _Entry(name, label, can_id, bytes(data), extended, interval)
            e.task = asyncio.create_task(self._run(e), name=f"can-repeat:{name}")
            self._entries[name] = e
            return {"ok": True, "started": e.as_dict(), "replaced": replaced}

    async def stop(self, name: str) -> dict:
        """Stop the named repeat. Idempotent: stopping a name that is not running is ok."""
        async with self._mgmt_lock:
            e = self._entries.pop(name, None)
            if e is None:
                return {"ok": True, "stopped": None, "note": f"no repeat named {name!r} was active"}
            await self._stop_entry(e)
            return {"ok": True, "stopped": e.as_dict()}

    def status(self) -> list[dict]:
        return [e.as_dict() for e in self._entries.values()]

    def get(self, name: str) -> dict | None:
        e = self._entries.get(name)
        return e.as_dict() if e is not None else None

    async def shutdown(self) -> None:
        """Dashboard exit: stop every repeat so no task outlives the app's CAN state."""
        async with self._mgmt_lock:
            entries = list(self._entries.values())
            self._entries.clear()
        for e in entries:
            await self._stop_entry(e)


REPEATER = Repeater()
