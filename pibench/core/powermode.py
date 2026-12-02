"""Engine power-mode control: catalog, one-shot send, and a REPEAT that holds a mode.

Why: after a wake the bare 0x53B keepalive holds the SoC awake, but the system does not stay in
a power mode by itself (the display sleeps). Re-asserting an engine power-mode frame alongside
the keepalive holds it there (e.g. Run -> display stays on). Ported from the old dashboard:
tools/bench/pi_dashboard/backend/vehicle_state.py (the data), backend/repeater.py (the
server-side repeat) and the /api/vehicle/power-mode endpoints in backend/app.py.

ZERO-GUESSING, enforced here and nowhere bypassable: the ONLY frames this module can transmit
are the ones spelled out in vehicle_state.POWER_MODES with `verified: True` -- each carries its
bench-evidence citation. This module builds no byte pattern of its own and takes no raw id/data
from a caller. An unverified mode (today: `service`) or an unknown name is REFUSED with its
reason and nothing is sent. vehicle_state.py is a byte-identical copy of the dashboard's module;
its doors (verified) and gear (unverified) tables are carried as data only and are not wired to
any transmit path in this pass.

How it transmits: the CO-SEND lane (CanBusManager.cosend) -- one extra frame next to the running
keepalive, sharing the bus by CAN arbitration. It takes no lease and never pauses, delays or
re-times the 0x53B keepalive, and it is counted separately (its own sends_ok / sends_failed /
held here; the manager's `tx.cosends`). Exactly one mode is repeated at a time: starting another
replaces it. It is EXPLICIT only -- nothing here starts by itself, and a daemon restart clears it.

A tick is HELD (not sent, counted) while
  * the exclusive TX lease is held (radio.wake, a sequence, ELK own the bus alone), or
  * the keepalive has an un-echoed frame outstanding, i.e. nothing is ACKing: queueing more
    behind it would only rebuild the stale-frame backlog the keepalive's own rule removed.

CADENCE. No period is pinned anywhere in the retained evidence: platform/ota_update_stack.md
only says "Repeating CAN284/DLC6 payload 00 00 00 00 10 00 alongside the 32-frame harness
changed SystemPowerMode to RUN" -- no interval -- and 0x284 is not in the harness profile, so
the 0.32027 s cycle period is not evidence for it either. The old dashboard is the only
precedent: its "Repeat send" offered 5 s / 10 s / 15 s, with a server-side floor of 1 s ("a
slow re-assert, never a bus flood") and a ceiling of 3600 s. Those limits are kept, and the
DEFAULT is 5.0 s -- the dashboard's shortest option. That default is a CHOICE, not a measured
requirement: whether 5 s is short enough to hold the display on has not been bench-tested.
One difference from the dashboard: its repeat waited one interval before the first co-send
because the UI had just sent the frame through a separate execute step; here `start` IS the
explicit action, so the first frame goes out immediately and then every period.
"""
from __future__ import annotations

import asyncio
import contextlib
import math
import time

from . import vehicle_state
from .profile import Frame

DEFAULT_PERIOD_S = 5.0      # the old dashboard's shortest "Repeat send" option (see CADENCE)
MIN_PERIOD_S = 1.0          # backend/repeater.py MIN_INTERVAL_S
MAX_PERIOD_S = 3600.0       # backend/repeater.py MAX_INTERVAL_S
DASHBOARD_OPTIONS_S = (5.0, 10.0, 15.0)
_STOP_WAIT_S = 5.0


class PowerModeRefused(ValueError):
    """The mode is unknown or has no verified frame; nothing was transmitted."""


def catalog() -> dict:
    """Every known engine power mode, verified or not, exactly as vehicle_state carries it."""
    modes = []
    for name, spec in vehicle_state.POWER_MODES.items():
        entry = {"name": name, **spec}
        if "can_id" in spec:
            entry["id_hex"] = f"{spec['can_id']:03X}"
        entry["transmittable"] = bool(spec.get("verified")) and "data_hex" in spec
        modes.append(entry)
    return {
        "modes": modes,
        "can_id": f"{vehicle_state.POWER_MODE_CAN_ID:03X}", "dlc": vehicle_state.POWER_MODE_DLC,
        "repeat": {"default_period_s": DEFAULT_PERIOD_S, "min_period_s": MIN_PERIOD_S,
                   "max_period_s": MAX_PERIOD_S, "dashboard_options_s": list(DASHBOARD_OPTIONS_S),
                   "lane": "co-send (keepalive never paused)",
                   "cadence_note": "no period is pinned in the bench evidence; the default is "
                                   "the old dashboard's shortest option, not a measured value"},
        "source": "vehicle_state.POWER_MODES (see that module's docstring for the evidence)",
    }


def frame_from_catalog(table: dict, name, *, kind: str, can_id: int, dlc: int,
                       refused: type[ValueError]) -> tuple[Frame, dict]:
    """THE one way a vehicle-state frame is built (power mode, door): straight from a
    `verified: True` entry of a vehicle_state table. Unknown name, unverified entry, or an entry
    that disagrees with its table's id/DLC -> `refused`, and nothing can be transmitted."""
    spec = table.get(name) if isinstance(name, str) else None
    if spec is None:
        raise refused(f"unknown {kind} {name!r}; known: {', '.join(table)}")
    if not spec.get("verified"):
        raise refused(f"{kind} {name!r} has no verified CAN frame on this platform "
                      f"({spec.get('reason', 'unverified')}) -- refusing to transmit")
    try:
        data = bytes.fromhex(spec["data_hex"])
        got_id, got_dlc = int(spec["can_id"]), int(spec["dlc"])
    except (KeyError, TypeError, ValueError) as e:
        raise refused(f"{kind} {name!r} catalog entry is incomplete ({e})") from e
    # the catalog must agree with itself; a mismatch means the data module was edited wrongly
    if got_id != can_id or got_dlc != dlc or len(data) != dlc:
        raise refused(f"{kind} {name!r} catalog entry is inconsistent "
                      f"(id {got_id:03X}, dlc {got_dlc}, {len(data)} data bytes)")
    return Frame(got_id, data), spec


def verified_frame(mode: str) -> tuple[Frame, dict]:
    """A power-mode frame, from a verified catalog entry only. Raises PowerModeRefused."""
    return frame_from_catalog(vehicle_state.POWER_MODES, mode, kind="power mode",
                              can_id=vehicle_state.POWER_MODE_CAN_ID,
                              dlc=vehicle_state.POWER_MODE_DLC, refused=PowerModeRefused)


class PowerModeRepeater:
    def __init__(self, manager, state) -> None:
        self.manager = manager
        self.state = state
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._mgmt = asyncio.Lock()     # serializes start/stop bookkeeping only (not the bus)
        self._cur: dict | None = None
        self._frame: Frame | None = None
        self.state.set("power_mode", self.status())

    # ----- status -----------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        if self._cur is None:
            return {"mode": None, "running": False}
        return {**self._cur, "running": self.running}

    def _publish(self) -> None:
        self.state.set("power_mode", self.status())

    # ----- one tick ---------------------------------------------------------------------
    async def _tick(self) -> str:
        """Co-send the current mode's frame once, or hold. Returns 'sent'|'held'|'failed'."""
        cur, frame, mgr = self._cur, self._frame, self.manager
        assert cur is not None and frame is not None
        lease = mgr.lease_status()
        if lease["held"]:
            cur["held"] += 1
            cur["last"] = {"ok": False, "held": f"bus lease held by {lease['holder']!r}",
                           "at": round(time.time(), 3)}
            return "held"
        if not mgr.keepalive_running:
            # belt and braces: the lifecycle stops the repeat on de-energize, but a repeat
            # must never be the only thing transmitting on an idle bench
            cur["held"] += 1
            cur["last"] = {"ok": False, "held": "bench is not energized (keepalive off)",
                           "at": round(time.time(), 3)}
            return "held"
        if mgr.keepalive_outstanding:
            cur["held"] += 1
            cur["last"] = {"ok": False, "held": "nothing is ACKing (keepalive frame outstanding)",
                           "at": round(time.time(), 3)}
            return "held"
        r = await mgr.cosend(frame)
        if r.get("ok"):
            cur["sends_ok"] += 1
            cur["last"] = {"ok": True, "at": round(time.time(), 3)}
            return "sent"
        cur["sends_failed"] += 1
        cur["last"] = {"ok": False, "error": r.get("error"), "at": round(time.time(), 3)}
        return "failed"

    async def _run(self, period: float) -> None:
        # start() has already sent (or held) the first frame; this loop does the re-asserts
        next_t = time.monotonic() + period
        try:
            while not self._stop.is_set():
                wait = next_t - time.monotonic()
                if wait > 0:
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(self._stop.wait(), timeout=wait)
                    if self._stop.is_set():
                        return
                try:
                    await self._tick()
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001 -- one bad tick never ends the repeat
                    self._cur["sends_failed"] += 1
                    self._cur["last"] = {"ok": False, "error": f"{type(e).__name__}: {e}",
                                         "at": round(time.time(), 3)}
                self._publish()
                next_t += period
                if next_t < time.monotonic():        # never burst to catch up
                    next_t = time.monotonic() + period
        except asyncio.CancelledError:
            raise

    # ----- explicit operations ----------------------------------------------------------
    async def start(self, mode: str, period: float = DEFAULT_PERIOD_S) -> dict:
        """Repeat `mode`'s verified frame every `period` s (first frame now), replacing any
        repeat already running. Raises PowerModeRefused / ValueError without transmitting."""
        frame, spec = verified_frame(mode)           # refuses unverified/unknown FIRST
        period = float(period)
        if not (math.isfinite(period) and MIN_PERIOD_S <= period <= MAX_PERIOD_S):
            raise ValueError(f"period must be between {MIN_PERIOD_S:g} and {MAX_PERIOD_S:g} s")
        async with self._mgmt:
            replaced = self._cur["mode"] if self.running and self._cur else None
            await self._halt()
            self._frame = frame
            self._cur = {
                "mode": mode, "label": spec["label"], "id": f"{frame.can_id:03X}",
                "dlc": len(frame.data), "data": frame.data.hex(), "period_s": period,
                "started_wt": round(time.time(), 3), "sends_ok": 0, "sends_failed": 0,
                "held": 0, "last": None, "lane": "co-send (keepalive never paused)",
                "evidence": spec["evidence"],
            }
            self._stop = asyncio.Event()
            first = await self._tick()               # the first frame goes out NOW, in order
            self._task = asyncio.create_task(self._run(period), name="power-mode-repeat")
            self._publish()
            return {"ok": True, "replaced": replaced, "first": first, **self.status()}

    async def stop(self) -> dict:
        """Stop the repeat (idempotent). An in-flight co-send finishes first, so no frame from
        it goes out after this returns. Never transmits."""
        async with self._mgmt:
            was = self._cur["mode"] if self.running and self._cur else None
            await self._halt()
            self._publish()
            return {"ok": True, "stopped": was, **self.status()}

    async def clear(self) -> dict:
        """Stop the repeat AND forget the selected mode (de-energize: no active mode)."""
        async with self._mgmt:
            was = self._cur["mode"] if self._cur else None
            await self._halt()
            self._cur = None
            self._frame = None
            self._publish()
            return {"ok": True, "cleared": was, **self.status()}

    async def _halt(self) -> None:
        self._stop.set()
        task = self._task
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=_STOP_WAIT_S)
            except asyncio.TimeoutError:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            except Exception:  # noqa: BLE001 -- stopping must not raise
                pass
        self._task = None

    async def send_once(self, mode: str) -> dict:
        """One co-send of `mode`'s verified frame; does not start or change a repeat."""
        frame, spec = verified_frame(mode)
        lease = self.manager.lease_status()
        if lease["held"]:
            return {"ok": False, "mode": mode, "error": f"bus lease held by {lease['holder']!r}"}
        if self.manager.keepalive_outstanding:
            return {"ok": False, "mode": mode, "label": spec["label"],
                    "error": "nothing is ACKing (keepalive frame outstanding); not queued"}
        r = await self.manager.cosend(frame)
        return {**r, "mode": mode, "label": spec["label"], "evidence": spec["evidence"]}
