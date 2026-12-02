"""CanBusManager: the ONE in-loop owner of can0.

It owns a single backend (one CAN_RAW socket on the real adapter), and in one asyncio task it:
  * runs the RX reader -- fans every frame out to observer subscribers (the /ws/can stream and
    the decoder) with TX/RX direction, and keeps rolling per-id counts / error stats;
  * feeds a transmitter's own-echo (MSG_CONFIRM) back to it as the transmit confirmation.

A SEPARATE task runs the default can0 activity -- the 0x53B keepalive -- using the promoted
transmit discipline from tools/bench/bench_can/can0_radio.py: a missed echo is NOT fatal (skip
the frame, keep the cadence); a full TX queue (ENOBUFS) drops the frame rather than bouncing the
interface (a down/up re-enumerates the gs_usb CANable -- bench-observed). Only bus-off aborts.

TX arbitration is ONE exclusive lease + an accounted co-send lane -- NOT a priority queue and no
frame-level preemption (that would corrupt an in-flight ISO-TP exchange). Acquiring the lease
pauses the keepalive so the holder (an in-loop sequence, or an out-of-process ELK/calibration
subprocess the daemon YIELDS the bus to) owns can0 alone; releasing it resumes the keepalive.
"""
from __future__ import annotations

import asyncio
import contextlib
import errno
import secrets
import time
from collections import defaultdict, deque

from . import profile as prof
from .bus_backends import RxItem
from .profile import Frame

ECHO_TIMEOUT_S = 2.0   # can0_radio.ECHO_TIMEOUT


class LeaseBusy(RuntimeError):
    pass


class CanBusManager:
    def __init__(self, backend, state, *, iface: str = "can0",
                 keepalive_period: float = prof.KEEPALIVE_PERIOD) -> None:
        self.backend = backend
        self.state = state
        self.iface = iface
        self.keepalive_period = keepalive_period

        self._reader_task: asyncio.Task | None = None
        self._keepalive_task: asyncio.Task | None = None
        self._stopping = False

        # observer fan-out + stats (promoted from canbus.CanObserver)
        self._subs: set[asyncio.Queue] = set()
        self._replay: deque[dict] = deque(maxlen=3000)
        self.id_counts: dict[int, int] = defaultdict(int)
        self.total = 0
        self.errors = 0
        self._recent: deque[tuple[float, bool]] = deque(maxlen=4000)
        self.last_error: str | None = None
        self.up = False

        # single pending transmit-confirmation slot (only one transmitter runs at a time)
        self._await_echo: dict | None = None

        # exclusive TX lease
        self._lease = asyncio.Lock()
        self._lease_holder: str | None = None
        self._lease_token: str | None = None
        self._keepalive_gate = asyncio.Event()   # set => keepalive may transmit
        self._keepalive_gate.set()

        # telemetry
        self.tx_confirmed = 0
        self.tx_skipped = 0
        self.tx_dropped = 0
        self.cosends = 0

    # ----- lifecycle --------------------------------------------------------------------
    async def start(self) -> dict:
        info = await self.backend.bring_up()
        self.up = True
        self.state.update("can", up=True, owner="pibench-core", keepalive="running",
                          backend=self.backend.name)
        self._reader_task = asyncio.create_task(self._reader(), name="can-reader")
        self._keepalive_task = asyncio.create_task(self._keepalive(), name="can-keepalive")
        return info

    async def stop(self) -> None:
        self._stopping = True
        for t in (self._keepalive_task, self._reader_task):
            if t is not None:
                t.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await t
        await self.backend.close()
        self.up = False
        self.state.update("can", up=False, keepalive="stopped", owner=None)

    # ----- observer fan-out -------------------------------------------------------------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=3500)
        for msg in self._replay:
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                break
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def stats(self) -> dict:
        now = time.monotonic()
        rate = sum(1 for t, _ in self._recent if now - t <= 1.0)
        err_rate = sum(1 for t, e in self._recent if e and now - t <= 1.0)
        top = sorted(self.id_counts.items(), key=lambda kv: -kv[1])[:16]
        if self._reader_task is None or self._reader_task.done():
            s = "stale"
        elif not self.up:
            s = "error"
        elif rate > 0:
            s = "ok"
        else:
            s = "zero"
        return {
            "iface": self.iface, "backend": self.backend.name, "up": self.up, "state": s,
            "total": self.total, "errors": self.errors, "error_rate": err_rate,
            "unique_ids": len(self.id_counts),
            "top_ids": [{"id": f"{cid:03X}", "count": n} for cid, n in top],
            "last_error": self.last_error,
            "tx": {"confirmed": self.tx_confirmed, "skipped": self.tx_skipped,
                   "dropped": self.tx_dropped, "cosends": self.cosends},
            "lease": self.lease_status(),
        }

    # ----- reader -----------------------------------------------------------------------
    async def _reader(self) -> None:
        try:
            while not self._stopping:
                item: RxItem = await self.backend.recv()
                self._recent.append((item.t or time.monotonic(), item.is_err))
                self.total += 1
                if item.is_err:
                    self.errors += 1
                    if item.busoff:
                        self.last_error = "bus-off"
                        self.state.update("can", keepalive="bus-off")
                    continue
                if item.is_own_echo:
                    self._resolve_echo(item.frame)
                self._fanout(item)
        except asyncio.CancelledError:
            raise
        except OSError as e:
            self.up = False
            self.last_error = f"{type(e).__name__}: {e}"
            self.state.update("can", up=False, keepalive="error", last_error=self.last_error)

    def _resolve_echo(self, frame: Frame | None) -> None:
        pend = self._await_echo
        if pend is None or frame is None:
            return
        want: Frame = pend["frame"]
        if frame.can_id == want.can_id and frame.ext == want.ext and frame.data == want.data:
            fut: asyncio.Future = pend["fut"]
            if not fut.done():
                fut.set_result(True)

    def _fanout(self, item: RxItem) -> None:
        frame = item.frame
        assert frame is not None
        self.id_counts[frame.can_id] += 1
        msg = {
            "t": round(item.t or time.monotonic(), 4),
            "wt": round(time.time(), 3),
            "dir": "T" if item.tx else "R",
            "id": f"{frame.can_id:03X}", "dlc": len(frame.data),
            "ext": frame.ext, "rtr": False, "data": frame.data.hex(),
        }
        self._replay.append(msg)
        for q in list(self._subs):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    # ----- transmit discipline (promoted from can0_radio.transmit) ----------------------
    async def _transmit_confirmed(self, frame: Frame, echo_timeout: float = ECHO_TIMEOUT_S) -> str:
        """Send one frame and await its own-echo. Returns 'confirmed' | 'skipped' | 'dropped'.
        Never raises on a no-ACK radio (skip) or a full queue (drop); only a dead socket raises."""
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._await_echo = {"frame": frame, "fut": fut}
        try:
            try:
                await self.backend.send(frame)
            except OSError as e:
                if e.errno == errno.ENOBUFS:
                    self.tx_dropped += 1
                    return "dropped"
                raise
            try:
                await asyncio.wait_for(fut, timeout=echo_timeout)
                self.tx_confirmed += 1
                return "confirmed"
            except asyncio.TimeoutError:
                self.tx_skipped += 1
                return "skipped"
        finally:
            self._await_echo = None

    # ----- keepalive (the default can0 activity) ----------------------------------------
    async def _keepalive(self) -> None:
        schedule = prof.keepalive_schedule(self.keepalive_period)
        origin = time.monotonic()
        try:
            for offset, frame in schedule:
                if self._stopping:
                    return
                # pause while an exclusive lease is held (sequence / ELK / calibration owns the bus)
                await self._keepalive_gate.wait()
                deadline = origin + offset
                wait = deadline - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                if not self._keepalive_gate.is_set():
                    continue
                await self._transmit_confirmed(frame)
        except asyncio.CancelledError:
            raise

    # ----- co-send lane -----------------------------------------------------------------
    async def cosend(self, frame: Frame) -> dict:
        """One extra frame alongside the running keepalive (CAN arbitration shares the bus).
        Takes NO lease and never pauses the keepalive -- the accounted co-send lane. Fire-and-
        count: its own echo (if any) is tolerated by the keepalive's id/data-matched confirm."""
        if not self.up:
            return {"ok": False, "error": "can0 not up"}
        try:
            await self.backend.send(frame)
        except OSError as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        self.cosends += 1
        return {"ok": True, "id": f"{frame.can_id:03X}", "data": frame.data.hex(),
                "ext": frame.ext, "note": "co-sent alongside the keepalive (not paused)"}

    # ----- exclusive lease --------------------------------------------------------------
    async def acquire_lease(self, holder: str, *, timeout: float | None = 0.0) -> str:
        """Take the exclusive TX lease: pauses the keepalive so `holder` owns can0 alone.
        Returns a token for release_lease(). Raises LeaseBusy if held and timeout==0."""
        if self._lease.locked() and timeout == 0.0:
            raise LeaseBusy(f"bus lease held by {self._lease_holder!r}")
        if timeout:
            await asyncio.wait_for(self._lease.acquire(), timeout=timeout)
        else:
            await self._lease.acquire()
        self._lease_holder = holder
        self._lease_token = secrets.token_hex(8)
        self._keepalive_gate.clear()   # pause keepalive; holder owns the bus
        self.state.update("can", lease=holder, keepalive="paused")
        return self._lease_token

    def release_lease(self, token: str) -> dict:
        if self._lease_token is None or token != self._lease_token:
            return {"ok": False, "error": "not the current lease token"}
        holder = self._lease_holder
        self._lease_holder = None
        self._lease_token = None
        self._keepalive_gate.set()     # resume keepalive
        if self._lease.locked():
            self._lease.release()
        self.state.update("can", lease=None, keepalive="running")
        return {"ok": True, "released": holder}

    @contextlib.asynccontextmanager
    async def lease(self, holder: str, *, timeout: float | None = None):
        """In-process convenience: `async with mgr.lease('elk'):` ... keepalive paused within."""
        token = await self.acquire_lease(holder, timeout=timeout)
        try:
            yield token
        finally:
            self.release_lease(token)

    def lease_status(self) -> dict:
        return {"held": self._lease.locked(), "holder": self._lease_holder}
