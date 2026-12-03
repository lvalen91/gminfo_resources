"""CAN time-sync: set the radio's AAOS wall clock (and timezone) over CAN alone.

BENCH-PROVEN 2026-12-02 (platform/can_datetime_and_clock.md): injecting the UTC calendar frame
0x535 with an ADVANCING timestamp drives the AAOS system clock to the injected time; adding the
local calendar frame 0x534 lets GM infer the timezone offset. No ADB and no UDS are part of the
set. Live-verified: UTC and local time set to the host's real time, timezone resolved to
America/Anchorage (-9), and the clock HELD after injection stopped.

Why this module and not can.cosend: the AAOS TimeVerifier requires the UTC sample to ADVANCE
consistently with monotonic time (five consistent assessments; "an identical timestamp does not
advance the counter"). A single/static frame is rejected. So the sync must RE-ENCODE the frame on
every tick with a ticking timestamp, and hold through the acceptance window (<=120 s). That is what
TimeSyncInjector does, on the CO-SEND lane (shared with the keepalive, never pausing it), exactly
like powermode.PowerModeRepeater.

ZERO-GUESSING: the two frame ids and the calendar bit-layout below are bench-confirmed (the live set
above, and decode of the worked example 0x535=0F34597EA3C8ED12 -> 2030-03-15 21:52:44). The
encoder is the inverse of that verified decode; nothing here is inferred from another platform.

Preconditions (the radio's normal factory state; NOT set by this op):
  * auto_time=1 (AAOS automatic time). SettingsProvider default is true.
  * the trusted-time source selected to the vehicle path (calibration VALID / GmVehicleTimeSource
    active). A wiped/minimal calibration leaves only RDS and this op has no consumer.
On a radio that already holds a VERIFIED time, a new value is consumed only after the source is
re-triggered (toggle auto_time) -- that step is ADB, out of scope for this CAN-only op; it is not
needed on a fresh boot with no verified sample. See the doc.

Ops (daemon): time.set (start the advancing injection), time.status, time.stop.
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime
import time

from .profile import Frame

UTC_ID = 0x535          # UTC vehicle calendar (VIP receive 0x4AC28; AAOS VHAL UTC 0x2141010A)
LOCAL_ID = 0x534        # local vehicle calendar (VIP receive 0x4AC34) -> timezone-offset inference

DEFAULT_WINDOW_S = 120.0   # the AAOS TimeVerifier acceptance window
MIN_WINDOW_S = 5.0
MAX_WINDOW_S = 600.0
DEFAULT_PERIOD_S = 0.3     # ~3 Hz: well under the window; the value must change every tick
MIN_PERIOD_S = 0.1
MAX_PERIOD_S = 2.0


def encode_calendar(dt: datetime.datetime) -> bytes:
    """Pack a datetime into the 8-byte 0x534/0x535 calendar payload (shared layout). Year is
    relative to 2000. Bench-verified inverse of the decode in platform/can_datetime_and_clock.md:
      year  = 2000 + ((B0[6:0] << 1) | B1[7]);  month = B4[3:0];  day = B3[7:3]
      hour  = (B3[1:0] << 3) | B4[7:5];  minute = B1[5:0];  second = B2[6:1]
    B5[7] = CellNWDateTimeAvl on 0x535 (harmless on 0x534); per-component status bits left 0."""
    if not 2000 <= dt.year <= 2127:
        raise ValueError(f"year {dt.year} out of range 2000..2127 for the 0x534/0x535 layout")
    y = dt.year - 2000
    b = bytearray(8)
    b[0] = (y >> 1) & 0x7F
    b[1] = ((y & 1) << 7) | (dt.minute & 0x3F)
    b[2] = (dt.second & 0x3F) << 1
    b[3] = ((dt.day & 0x1F) << 3) | ((dt.hour >> 3) & 0x03)
    b[4] = ((dt.hour & 0x07) << 5) | (dt.month & 0x0F)
    b[5] = 0x80
    return bytes(b)


def decode_calendar(payload: bytes) -> tuple[int, int, int, int, int, int]:
    """Inverse of encode_calendar (for tests / status). Returns (year, month, day, h, m, s)."""
    b = payload
    year = 2000 + (((b[0] & 0x7F) << 1) | (b[1] >> 7))
    month = b[4] & 0x0F
    day = (b[3] >> 3) & 0x1F
    hour = ((b[3] & 0x03) << 3) | ((b[4] >> 5) & 0x07)
    minute = b[1] & 0x3F
    second = (b[2] >> 1) & 0x3F
    return (year, month, day, hour, minute, second)


class TimeSyncInjector:
    """Co-send advancing 0x535 (UTC) [+ 0x534 (local)] for an acceptance window, then stop.

    Bounded, not an indefinite repeater: once AAOS verifies a sample the clock holds (anchored to
    elapsedRealtime), so the injection self-stops at `window_s`. Explicit only; a daemon restart
    clears it. Co-send lane: never pauses the keepalive. A tick is HELD (counted, not sent) while
    the exclusive TX lease is held, the keepalive is not running (not energized), or the keepalive
    has an un-echoed frame outstanding -- identical policy to powermode.PowerModeRepeater."""

    def __init__(self, manager, state) -> None:
        self.manager = manager
        self.state = state
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._mgmt = asyncio.Lock()
        self._cur: dict | None = None
        self.state.set("timesync", self.status())

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        if self._cur is None:
            return {"running": False}
        return {**self._cur, "running": self.running}

    def _publish(self) -> None:
        self.state.set("timesync", self.status())

    # ----- the two frames for the current instant --------------------------------------
    def _frames(self, base_utc: datetime.datetime, base_local: datetime.datetime | None,
                elapsed: float) -> list[Frame]:
        d = datetime.timedelta(seconds=elapsed)
        frames = [Frame(UTC_ID, encode_calendar(base_utc + d))]
        if base_local is not None:
            frames.append(Frame(LOCAL_ID, encode_calendar(base_local + d)))
        return frames

    async def _tick(self, base_utc, base_local, t0) -> str:
        cur, mgr = self._cur, self.manager
        assert cur is not None
        lease = mgr.lease_status()
        if lease["held"]:
            cur["held"] += 1
            cur["last"] = {"ok": False, "held": f"bus lease held by {lease['holder']!r}"}
            return "held"
        if not mgr.keepalive_running:
            cur["held"] += 1
            cur["last"] = {"ok": False, "held": "bench not energized (keepalive off)"}
            return "held"
        if mgr.keepalive_outstanding:
            cur["held"] += 1
            cur["last"] = {"ok": False, "held": "nothing is ACKing (keepalive frame outstanding)"}
            return "held"
        ok = True
        for frame in self._frames(base_utc, base_local, time.monotonic() - t0):
            r = await mgr.cosend(frame)
            ok = ok and bool(r.get("ok"))
        if ok:
            cur["sends_ok"] += 1
            cur["last"] = {"ok": True, "at": round(time.time(), 3)}
            return "sent"
        cur["sends_failed"] += 1
        cur["last"] = {"ok": False, "error": "cosend failed"}
        return "failed"

    async def _run(self, base_utc, base_local, period, window_s, t0) -> None:
        deadline = t0 + window_s
        next_t = time.monotonic()
        try:
            while not self._stop.is_set() and time.monotonic() < deadline:
                next_t += period
                wait = next_t - time.monotonic()
                if wait > 0:
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(self._stop.wait(), timeout=wait)
                    if self._stop.is_set():
                        break
                try:
                    await self._tick(base_utc, base_local, t0)
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001 -- one bad tick never ends the window
                    self._cur["sends_failed"] += 1
                    self._cur["last"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                self._publish()
        finally:
            if self._cur is not None:
                self._cur["finished"] = True
            self._publish()

    async def start(self, *, utc: datetime.datetime | None = None,
                    local: datetime.datetime | None = None, with_local: bool = True,
                    window_s: float = DEFAULT_WINDOW_S, period: float = DEFAULT_PERIOD_S) -> dict:
        """Begin injecting an advancing calendar. `utc`/`local` default to the host's current UTC /
        local time (so the sync sets the real time); pass explicit datetimes to set a target.
        with_local=False sends only 0x535 (UTC, no timezone inference). Replaces any running sync.
        Validates the first frame encodes before starting (so a bad arg never half-sends)."""
        window_s = float(window_s)
        period = float(period)
        if not MIN_WINDOW_S <= window_s <= MAX_WINDOW_S:
            raise ValueError(f"window_s must be {MIN_WINDOW_S:g}..{MAX_WINDOW_S:g}")
        if not MIN_PERIOD_S <= period <= MAX_PERIOD_S:
            raise ValueError(f"period must be {MIN_PERIOD_S:g}..{MAX_PERIOD_S:g}")
        base_utc = utc or datetime.datetime.utcnow()
        base_local = (local or datetime.datetime.now()) if with_local else None
        encode_calendar(base_utc)                       # validate before any send
        if base_local is not None:
            encode_calendar(base_local)
        async with self._mgmt:
            await self._halt()
            self._cur = {
                "utc": base_utc.strftime("%Y-%m-%dT%H:%M:%S"),
                "local": base_local.strftime("%Y-%m-%dT%H:%M:%S") if base_local else None,
                "ids": [f"{UTC_ID:03X}"] + ([f"{LOCAL_ID:03X}"] if base_local else []),
                "window_s": window_s, "period_s": period, "advancing": True,
                "started_wt": round(time.time(), 3), "sends_ok": 0, "sends_failed": 0,
                "held": 0, "last": None, "finished": False,
                "lane": "co-send (keepalive never paused)",
                "note": ("advancing UTC"
                         + (" + local (timezone inference)" if base_local else "")
                         + "; needs auto_time=1 and a VALID calibration (vehicle time source). To "
                         "re-sync a radio that already holds a verified time, re-trigger the source "
                         "(toggle auto_time) -- that step is ADB, not this op."),
                "evidence": "bench-proven 2026-12-02 (platform/can_datetime_and_clock.md)",
            }
            self._stop = asyncio.Event()
            t0 = time.monotonic()
            first = await self._tick(base_utc, base_local, t0)     # first frame now, in order
            self._task = asyncio.create_task(self._run(base_utc, base_local, period, window_s, t0),
                                             name="timesync")
            self._publish()
            return {"ok": True, "first": first, **self.status()}

    async def stop(self) -> dict:
        async with self._mgmt:
            was = self.running
            await self._halt()
            self._publish()
            return {"ok": True, "was_running": was, **self.status()}

    async def _halt(self) -> None:
        self._stop.set()
        task = self._task
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=5.0)
            except asyncio.TimeoutError:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            except Exception:  # noqa: BLE001 -- stopping must not raise
                pass
        self._task = None
