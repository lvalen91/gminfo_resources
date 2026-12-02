"""CanBusManager: the ONE in-loop owner of can0.

IDLE BY DEFAULT: start() brings the link up and runs the reader -- observer fan-out, decoder --
and TRANSMITS NOTHING. The 0x53B keepalive is an explicit activity (start_keepalive /
stop_keepalive, driven by the lifecycle's energize / de-energize); it is never started here.

It owns a single backend (one CAN_RAW socket on the real adapter), and in one asyncio task it:
  * runs the RX reader -- fans every frame out to observer subscribers (the /ws/can stream and
    the decoder) with TX/RX direction, and keeps rolling per-id counts / error stats;
  * feeds a transmitter's own-echo (MSG_CONFIRM) back to it as the transmit confirmation.

A SEPARATE task runs the keepalive (when started) -- 0x53B -- on the transmit
discipline promoted from tools/bench/bench_can/can0_radio.py (a missed echo is NOT fatal; a full
TX queue drops the frame rather than bouncing the interface), with one deliberate change: at
most ONE keepalive frame may be outstanding (sent, un-echoed). While one is, slots are held and
the cadence resumes on its echo -- see _keepalive(). Only bus-off / a dead socket is fatal.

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
# restart_link(): how long after the raise to judge whether the adapter came up clean, and how
# many bounces to try. Nothing has been sent yet at that point, so a controller that is ALREADY
# error-passive is retransmitting a stale frame that survived the bounce (bench-observed, with
# the kernel logging "gs_usb ... Unexpected unused echo id"): with the adapter's FIFO transmit
# order that frame blocks everything queued after it, e.g. the wake frame.
FLUSH_VERIFY_S = 0.25
FLUSH_MAX_BOUNCES = 5
CLEAN_LINK_STATES = ("ERROR-ACTIVE", "VIRTUAL", None)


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
        # Set when can0 is lost for good (socket died: link lowered externally / adapter
        # unplugged or re-enumerated; or the controller went bus-off, which with restart-ms 0
        # only a link restart clears). The daemon exits non-zero on it so systemd's
        # Restart=always re-runs the pinned bring-up -- crash-only recovery, no in-place rebind.
        self.failed = asyncio.Event()
        self.fail_reason: str | None = None

        # observer fan-out + stats (promoted from canbus.CanObserver)
        self._subs: set[asyncio.Queue] = set()
        self._replay: deque[dict] = deque(maxlen=3000)
        self.id_counts: dict[int, int] = defaultdict(int)
        self.total = 0
        self.errors = 0
        self._recent: deque[tuple[float, bool]] = deque(maxlen=4000)
        self.last_error: str | None = None
        self.up = False
        self.link: dict = {}    # controller state / bit timing / error counters (ip -details)

        # single pending transmit-confirmation slot (only one transmitter runs at a time)
        self._await_echo: dict | None = None
        # frames sent whose echo never came inside the window: still OUTSTANDING in the adapter
        # (it keeps them queued / retransmitting until a peer ACKs). key -> count.
        self._unechoed: dict[tuple, int] = defaultdict(int)

        # wire-side (not-our-own) traffic: the proof that another node is alive on the bus
        self.rx_wire = 0
        self.rx_wire_ids: dict[int, int] = defaultdict(int)
        self.first_wire_t: float | None = None
        self.last_wire_t: float | None = None
        self._wire_recent: deque[float] = deque(maxlen=64)

        # exclusive TX lease
        self._lease = asyncio.Lock()
        self._lease_holder: str | None = None
        self._lease_token: str | None = None
        self._keepalive_gate = asyncio.Event()   # set => keepalive may transmit
        self._keepalive_gate.set()
        self._keepalive_kick = asyncio.Event()   # an outstanding keepalive frame just echoed

        # wire health: is anything actually ACKing the keepalive?
        self._last_outcome: str | None = None
        self._unconfirmed_run = 0        # consecutive skipped/dropped keepalive frames
        self._link_checks = 2            # eager link re-reads left (start-up / outcome change)

        # telemetry. NOTE `tx_confirmed` counts ADAPTER ECHOES. On the bench CANable (candleLight
        # gs_usb) the echo means "accepted into a TX mailbox", not "ACKed by a peer": on a silent
        # bus the first 3 frames still echo, then nothing does (bench-observed). wire_health()
        # combines the echo run with the controller state for the real answer.
        self.tx_confirmed = 0
        self.tx_skipped = 0
        self.tx_dropped = 0
        self.tx_held = 0     # keepalive slots NOT sent because one frame is still un-echoed
        self.tx_late = 0     # echoes that arrived after their window (the bus came back)
        self.cosends = 0

    # ----- lifecycle --------------------------------------------------------------------
    async def start(self) -> dict:
        info = await self.backend.bring_up()
        self.up = True
        self.state.update("can", up=True, owner="pibench-core", keepalive="off",
                          backend=self.backend.name)
        if isinstance(info.get("link"), dict):
            self._set_link(info["link"])
        else:
            await self.refresh_link()
        self._reader_task = asyncio.create_task(self._reader(), name="can-reader")
        return info       # idle: link up, observing, transmitting nothing

    # ----- keepalive on/off (explicit; the lifecycle's energize / de-energize) ----------
    @property
    def keepalive_running(self) -> bool:
        return self._keepalive_task is not None and not self._keepalive_task.done()

    def _keepalive_label(self) -> str:
        if not self.keepalive_running:
            return "off"
        return "paused" if self._lease.locked() else "running"

    def start_keepalive(self) -> bool:
        """Start the 0x53B keepalive (idempotent). Returns True if it was started now."""
        if self.keepalive_running or self._stopping or not self.up:
            return False
        self._last_outcome = None
        self._unconfirmed_run = 0
        self._link_checks = 2
        self._keepalive_task = asyncio.create_task(self._keepalive(), name="can-keepalive")
        self.state.update("can", keepalive=self._keepalive_label())
        self._publish_wire()
        return True

    async def stop_keepalive(self) -> bool:
        """Stop the keepalive (idempotent): after this returns nothing is transmitted by it.
        A frame already handed to the adapter is not recalled. Returns True if it was running."""
        task = self._keepalive_task
        self._keepalive_task = None
        was = task is not None and not task.done()
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._last_outcome = None
        self._unconfirmed_run = 0
        if not self._stopping:
            self.state.update("can", keepalive="off")
            self._publish_wire()
        return was

    def radio_responding(self, within: float = 2.0, min_frames: int = 3) -> bool:
        """Is ANOTHER node talking -- at least `min_frames` of its frames in the last `within`
        seconds? An awake radio sends tens of frames a second; a sleeping one sends none. One
        stray frame is not "responding". Needs no transmission."""
        cutoff = time.monotonic() - within
        return sum(1 for t in self._wire_recent if t >= cutoff) >= min_frames

    async def stop(self) -> dict:
        self._stopping = True
        for t in (self._keepalive_task, self._reader_task):
            if t is not None:
                t.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await t
        released = await self.backend.close() or {}
        self.up = False
        self.state.update("can", up=False, keepalive="stopped", owner=None, wire="stopped")
        return released

    # ----- controller state (observability; off-loop `ip` read) -------------------------
    async def refresh_link(self) -> dict:
        """Re-read can0's controller state (ERROR-ACTIVE/PASSIVE/BUS-OFF), bit timing and error
        counters. Called at bring-up and from the daemon's watchdog tick; never raises."""
        try:
            self._set_link(await self.backend.link_info())
        except Exception as e:  # noqa: BLE001
            self._set_link({"available": False, "error": f"{type(e).__name__}: {e}"})
        return self.link

    def _set_link(self, link: dict) -> None:
        prev = (self.link.get("state"), self.link.get("berr"))
        self.link = link
        if (link.get("state"), link.get("berr")) != prev:
            self.state.update("can", link_state=link.get("state"), berr=link.get("berr"))
        self._publish_wire()

    def wire_health(self) -> dict:
        """Is a peer acknowledging our frames? 'ok' | 'no-ack' | 'bus-off' | 'paused' | 'unknown'.
        An adapter echo alone is not proof (see tx_confirmed), so the controller state decides:
        ERROR-PASSIVE with a saturated TX error counter is the signature of an un-ACKed bus --
        on this bench that means the radio's VIP is asleep, unpowered or not wired."""
        state = self.link.get("state")
        berr_tx = (self.link.get("berr") or {}).get("tx")
        if state == "BUS-OFF" or self.last_error == "bus-off":
            return {"wire": "bus-off", "detail": "controller is bus-off; needs a link restart"}
        if self._lease.locked():
            return {"wire": "paused", "detail": f"lease held by {self._lease_holder!r}"}
        if not self.keepalive_running:
            # idle: we send nothing, so there is no ACK evidence either way. What CAN be said
            # without transmitting is whether the radio's own frames are arriving.
            return {"wire": "idle",
                    "detail": "not transmitting (keepalive off); radio frames "
                              + ("arriving" if self.radio_responding() else "not seen")
                              + f", link {state}"}
        if state == "ERROR-PASSIVE" or self._unconfirmed_run > 0:
            return {"wire": "no-ack",
                    "detail": f"no peer is ACKing (link {state}, tx berr {berr_tx}, "
                              f"{self._unconfirmed_run} keepalive frame(s) in a row unconfirmed)"}
        if self._last_outcome == "confirmed":
            return {"wire": "ok", "detail": f"keepalive echoed, link {state}, tx berr {berr_tx}"}
        return {"wire": "unknown", "detail": "no keepalive frame attempted yet"}

    def _publish_wire(self) -> None:
        w = self.wire_health()
        if self.state.get("can", {}).get("wire") != w["wire"]:
            self.state.update("can", wire=w["wire"], wire_detail=w["detail"])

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
                   "dropped": self.tx_dropped, "held": self.tx_held, "late": self.tx_late,
                   "outstanding": sum(self._unechoed.values()), "cosends": self.cosends},
            "keepalive": self._keepalive_label(),
            "rx": {"wire_frames": self.rx_wire, "wire_unique_ids": len(self.rx_wire_ids),
                   "radio_responding": self.radio_responding(),
                   "last_wire_age_s": (round(time.monotonic() - self.last_wire_t, 2)
                                       if self.last_wire_t is not None else None),
                   "wire_ids": [f"{cid:03X}" for cid in sorted(self.rx_wire_ids)][:96]},
            "lease": self.lease_status(),
            "wire": self.wire_health(),
            "link": self.link,
        }

    def _fail(self, reason: str, *, keepalive: str = "error") -> None:
        if self._stopping or self.failed.is_set():
            return
        self.fail_reason = self.last_error = reason
        self.state.update("can", keepalive=keepalive, last_error=reason, wire=keepalive)
        self.failed.set()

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
                        self._fail("bus-off", keepalive="bus-off")
                    continue
                if item.is_own_echo:
                    self._resolve_echo(item.frame)
                elif not item.tx and item.frame is not None:
                    self.rx_wire += 1
                    self.rx_wire_ids[item.frame.can_id] += 1
                    self.last_wire_t = item.t or time.monotonic()
                    self._wire_recent.append(self.last_wire_t)
                    if self.first_wire_t is None:
                        self.first_wire_t = self.last_wire_t
                self._fanout(item)
        except asyncio.CancelledError:
            raise
        except OSError as e:
            self.up = False
            self.state.update("can", up=False)
            self._fail(f"can0 receive failed ({type(e).__name__}: {e})")

    @staticmethod
    def _key(frame: Frame) -> tuple:
        return (frame.can_id, frame.ext, frame.data)

    def _resolve_echo(self, frame: Frame | None) -> None:
        if frame is None:
            return
        key = self._key(frame)
        if self._unechoed.get(key, 0) > 0:
            # the echo of a frame we gave up waiting for: it finally left the adapter, i.e. a
            # peer is ACKing again. Oldest first, so it settles the outstanding one, not a pending.
            self._unechoed[key] -= 1
            if not self._unechoed[key]:
                del self._unechoed[key]
            self.tx_late += 1
            if key == self._key(prof.KEEPALIVE_FRAME):
                self._last_outcome = "confirmed"
                self._unconfirmed_run = 0
                self._link_checks = 2
                self._keepalive_kick.set()      # resume the cadence now, not a period later
            return
        pend = self._await_echo
        if pend is not None and key == self._key(pend["frame"]):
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
    async def _send_tracked(self, frame: Frame) -> asyncio.Future:
        """Queue one frame and return the future its own-echo resolves. Raises OSError (incl.
        ENOBUFS). The caller owns the pending slot and must call _settle() when done with it."""
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._await_echo = {"frame": frame, "fut": fut}
        try:
            await self.backend.send(frame)
        except BaseException:
            self._await_echo = None
            raise
        return fut

    def _settle(self, frame: Frame, fut: asyncio.Future) -> None:
        """Close the pending slot. A frame that was sent but never echoed stays OUTSTANDING."""
        if self._await_echo is not None and self._await_echo["fut"] is fut:
            self._await_echo = None
        if not fut.done():
            self._unechoed[self._key(frame)] += 1

    async def _transmit_confirmed(self, frame: Frame, echo_timeout: float = ECHO_TIMEOUT_S) -> str:
        """Send one frame and await its own-echo. Returns 'confirmed' | 'skipped' | 'dropped'.
        Never raises on a no-ACK radio (skip) or a full queue (drop); only a dead socket raises."""
        try:
            fut = await self._send_tracked(frame)
        except OSError as e:
            if e.errno == errno.ENOBUFS:
                self.tx_dropped += 1
                return "dropped"
            raise
        try:
            await asyncio.wait_for(asyncio.shield(fut), timeout=echo_timeout)
            self.tx_confirmed += 1
            return "confirmed"
        except asyncio.TimeoutError:
            self.tx_skipped += 1
            return "skipped"
        finally:
            self._settle(frame, fut)

    # ----- keepalive (the default can0 activity) ----------------------------------------
    async def _keepalive(self) -> None:
        """One 0x53B every `keepalive_period` s while the bus ACKs.

        BACKLOG RULE (supersedes the unconditional queue lifted from can0_radio): at most ONE
        keepalive frame may be outstanding (sent, not yet echoed). While one is, the slot is
        HELD -- nothing new is queued -- and the cadence resumes on that frame's echo. Queueing
        a frame every 2 s regardless filled the adapter on a silent bus (bench-observed: 3 in the
        mailboxes, ~21 behind them, then 80 ENOBUFS drops in 4 minutes) and would bury any frame
        sent later behind stale keepalives.

        Never bursts: a slot missed while paused (lease) or held is not replayed later."""
        frame = prof.KEEPALIVE_FRAME
        key = self._key(frame)
        period = self.keepalive_period
        next_t = time.monotonic()
        try:
            while not self._stopping:
                # pause while an exclusive lease is held (wake / sequence / ELK owns the bus)
                await self._keepalive_gate.wait()
                wait = next_t - time.monotonic()
                if wait > 0:
                    # sleep to the slot, but wake early if the outstanding frame's echo arrives
                    self._keepalive_kick.clear()
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(self._keepalive_kick.wait(), timeout=wait)
                    if self._keepalive_kick.is_set():
                        # the held frame just went out: the cadence restarts FROM that echo
                        self._keepalive_kick.clear()
                        next_t = time.monotonic() + period
                        if self._link_checks > 0:
                            self._link_checks -= 1
                            await self.refresh_link()
                        continue
                if not self._keepalive_gate.is_set():
                    continue
                next_t += period
                if next_t < time.monotonic():        # resumed after a pause: no catch-up burst
                    next_t = time.monotonic() + period
                if self._unechoed.get(key, 0) > 0:
                    self.tx_held += 1
                    self._unconfirmed_run += 1
                    self._publish_wire()
                    continue
                outcome = await self._transmit_confirmed(frame)
                changed = (outcome == "confirmed") != (self._last_outcome == "confirmed")
                self._last_outcome = outcome
                self._unconfirmed_run = 0 if outcome == "confirmed" else self._unconfirmed_run + 1
                if changed:
                    self._link_checks = 2
                if self._link_checks > 0:
                    # eager controller-state read right after start-up / an outcome flip, so a
                    # silent bus shows as no-ack within one period instead of at the next
                    # watchdog tick (the `ip` read runs off-loop)
                    self._link_checks -= 1
                    await asyncio.sleep(0.2)
                    await self.refresh_link()
                else:
                    self._publish_wire()
        except asyncio.CancelledError:
            raise
        except OSError as e:
            # ENOBUFS is handled (dropped) inside _transmit_confirmed; anything else means the
            # socket is dead (ENETDOWN / ENODEV / ENXIO) -- fatal, never a silent task death.
            self._fail(f"can0 transmit failed ({type(e).__name__}: {e})")

    # ----- in-place link restart (adapter flush) ----------------------------------------
    async def restart_link(self, settle: float = 0.0) -> dict:
        """Lower and re-raise can0 at the pinned timing, WITHOUT the daemon exiting: the only way
        to empty the adapter of stale un-ACKed frames. The caller must hold the exclusive lease
        (keepalive paused). The reader is parked across the bounce so the expected ENETDOWN is
        not mistaken for losing can0. Raises if the bring-up fails.

        VERIFIED: one bounce does not always empty the adapter (see FLUSH_VERIFY_S). After each
        raise the controller state is re-read before anything is sent; if it is not clean the
        link is bounced again, up to FLUSH_MAX_BOUNCES. The result says whether it came up
        `clean` -- a caller about to send a wake frame must not trust an unclean adapter."""
        if not self._lease.locked():
            raise RuntimeError("restart_link requires the exclusive lease")
        if self._reader_task is not None:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader_task
        self._await_echo = None
        self._unechoed.clear()           # whatever was outstanding is gone with the flush
        lowered = False
        states: list = []
        for bounce in range(1, FLUSH_MAX_BOUNCES + 1):
            self.up = False
            released = await self.backend.close() or {}
            lowered = lowered or bool(released.get("link_lowered") or released.get("virtual"))
            if settle > 0:
                await asyncio.sleep(settle)      # time with the link DOWN before re-raising it
            try:
                await self.backend.bring_up()
            except Exception as e:
                self._fail(f"link restart failed ({type(e).__name__}: {e})")
                raise
            self.up = True
            await asyncio.sleep(FLUSH_VERIFY_S)  # let a surviving stale frame show itself
            link = await self.refresh_link()
            states.append(link.get("state"))
            if link.get("state") in CLEAN_LINK_STATES or not lowered:
                break                            # clean, or not our link to bounce
        self._reader_task = asyncio.create_task(self._reader(), name="can-reader")
        return {"flushed": lowered, "clean": self.link.get("state") in CLEAN_LINK_STATES,
                "bounces": len(states), "states": states, "settle_s": settle,
                "link": self.link.get("state"), "berr": self.link.get("berr")}

    # ----- co-send lane -----------------------------------------------------------------
    async def cosend(self, frame: Frame) -> dict:
        """One extra frame alongside the running keepalive (CAN arbitration shares the bus).
        Takes NO lease and never pauses the keepalive -- the accounted co-send lane. Fire-and-
        count: its own echo (if any) is tolerated by the keepalive's id/data-matched confirm."""
        if not self.up:
            return {"ok": False, "error": "can0 not up"}
        if self._lease.locked():
            # the lease is EXCLUSIVE: its holder (wake window, sequence, ELK/calibration
            # subprocess) owns can0 alone, so the co-send lane is closed for its duration
            return {"ok": False, "leased": True,
                    "error": f"bus lease held by {self._lease_holder!r}"}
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
        # let a keepalive frame that is mid-flight settle, so the holder starts with the pending
        # slot free (bounded by the echo window)
        for _ in range(int((ECHO_TIMEOUT_S + 0.5) / 0.05)):
            if self._await_echo is None:
                break
            await asyncio.sleep(0.05)
        self.state.update("can", lease=holder, keepalive=self._keepalive_label())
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
        self.state.update("can", lease=None, keepalive=self._keepalive_label())
        return {"ok": True, "released": holder}

    @contextlib.asynccontextmanager
    async def lease(self, holder: str, *, timeout: float | None = None):
        """In-process convenience: `async with mgr.lease('elk'):` ... keepalive paused within."""
        token = await self.acquire_lease(holder, timeout=timeout)
        try:
            yield token
        finally:
            self.release_lease(token)

    @property
    def keepalive_outstanding(self) -> int:
        """Keepalive frames sent but not yet echoed (0 or 1 under the backlog rule). Non-zero
        means nothing is ACKing right now, so anything queued behind it would not go out."""
        return self._unechoed.get(self._key(prof.KEEPALIVE_FRAME), 0)

    def lease_status(self) -> dict:
        return {"held": self._lease.locked(), "holder": self._lease_holder}
