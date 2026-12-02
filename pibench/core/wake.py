"""radio.wake: play the captured harness cycle as a timed startup window to wake a sleeping radio.

A keepalive cannot wake the radio: with the VIP asleep nothing on the bus ACKs (can0 sits
ERROR-PASSIVE, bench-observed and in platform/can_bench_experiments.md). What wakes it is the
traffic the stock harness MCU sends at power-on -- the 32-frame cycle in the harness profile,
first frame 0x145 (the one with the observed wake effect).

This is an EXPLICIT, lease-holding activity (never automatic):
  1. take the exclusive TX lease            -> the 0x53B keepalive pauses
  2. restart the link (lower + pinned raise) -> flushes the adapter: after a silent period it
     holds stale un-ACKed keepalive frames, and a wake frame queued behind them never reaches
     the wire. The flush is VERIFIED (CanBusManager.restart_link): one bounce does not always
     empty the adapter -- bench-observed, the first live wake sat 40 s behind a survivor -- so
     the link is re-bounced until the controller comes up clean, and `flushed.clean` is reported
  3. play the WHOLE profile cycle (all frames at their captured in-cycle offsets, period
     0.320270 s) repeatedly, and END EARLY ON WAKE DETECTION: once radio-originated frames are
     arriving the cycle is kept up for `hold_after` more seconds (default 3 -- the amount that
     was live-observed to be enough) and the window ends. `duration` (default 40, the old
     startup window) is the CAP: a radio that never answers gets the whole of it
  4. release the lease                       -> the keepalive resumes and holds the radio awake

Transmit discipline inside the window (same rule as the keepalive): ONE outstanding un-echoed
frame at a time. While the radio is still asleep the first three frames sit in the adapter's
mailboxes (0x145 first, retransmitted continuously -- that IS the wake stimulus) and the fourth
never echoes; the window then WAITS on that echo instead of piling more frames behind it. When
the radio wakes and ACKs, the echo arrives, and the schedule SLIPS (re-bases) rather than
replaying the missed slots as a burst.

If nothing ever ACKed, the adapter is flushed again before the lease is released, so the
keepalive restarts from a clean adapter and no stale wake frames keep retransmitting.
"""
from __future__ import annotations

import asyncio
import contextlib
import errno
import time

from . import profile as prof

STALL_AFTER_S = 0.25       # no echo for this long => the frame is stuck: wait, don't queue more
SLIP_TOLERANCE_S = 0.05    # later than this vs. the schedule => re-base instead of bursting
MIN_DURATION_S, MAX_DURATION_S = 1.0, 120.0
# Wake detection = frames from ANOTHER node arriving (an adapter echo cannot fake that). After
# the first one the cycle keeps playing this long, then the window ends early. 3 s is what woke
# and held the radio on the bench; a shorter tail is untested.
HOLD_AFTER_DETECT_S = 3.0
STALL_POLL_S = 0.25        # while waiting on a stuck frame, how often to re-check for detection
# The adapter echoes the first frames from its TX mailboxes even on a silent bus, so a handful
# of echoes proves nothing; well past the mailbox count does.
ACKED_MIN_CONFIRMED = 16


class WakeBusy(RuntimeError):
    pass


class WakeActivity:
    def __init__(self, manager, state) -> None:
        self.manager = manager
        self.state = state
        self._task: asyncio.Task | None = None
        self.last: dict = {"phase": "idle"}

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, profile: prof.Profile, *, duration: float = prof.STARTUP_WINDOW_S,
              flush: bool = True, settle: float = 0.0,
              hold_after: float = HOLD_AFTER_DETECT_S) -> dict:
        """Begin the wake in the background; progress/result land in state['wake'].
        `duration` is the cap; the window ends `hold_after` s after wake is detected."""
        if self.running:
            raise WakeBusy("a wake is already running")
        duration = float(duration)
        if not MIN_DURATION_S <= duration <= MAX_DURATION_S:
            raise ValueError(f"duration must be {MIN_DURATION_S:g}..{MAX_DURATION_S:g} s")
        if not profile.frames:
            raise ValueError("the harness profile has no frames")
        hold_after = float(hold_after)
        if hold_after < 0.0:
            raise ValueError("hold_after must be >= 0")
        hold_after = min(hold_after, duration)     # the cap always wins
        self._task = asyncio.create_task(
            self._run(profile, duration, flush, float(settle), hold_after), name="radio-wake")
        return {"started": True, "duration_cap": duration, "hold_after": hold_after,
                "flush": flush,
                "frames_per_cycle": len(profile.frames), "period": profile.period,
                "first_id": f"{profile.frames[0].can_id:03X}"}

    async def wait(self) -> dict:
        if self._task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        return self.last

    async def cancel(self) -> None:
        if self.running:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _publish(self, **fields) -> None:
        self.last = {**self.last, **fields}
        self.state.set("wake", dict(self.last))

    async def _run(self, profile: prof.Profile, duration: float, flush: bool,
                   settle: float = 0.0, hold_after: float = HOLD_AFTER_DETECT_S) -> None:
        mgr = self.manager
        t0 = time.monotonic()
        wire0, confirmed = mgr.rx_wire, 0
        ids0 = set(mgr.rx_wire_ids)
        sent = dropped = slips = cycles = 0
        stalled_s = 0.0
        first_ack_s = first_wire_s = None
        detected_at = None           # monotonic time of the first radio-originated frame
        ended = "cap"
        self.last = {}
        self._publish(phase="lease", started_wt=round(time.time(), 3), duration_cap=duration,
                      hold_after=hold_after, result=None)
        token = None
        try:
            token = await mgr.acquire_lease("radio.wake", timeout=5.0)
            flushed = None
            if flush:
                self._publish(phase="flush")
                flushed = await mgr.restart_link(settle)
            self._publish(phase="window", flushed=flushed)

            def wire_seen() -> None:
                nonlocal first_wire_s, detected_at
                if detected_at is None and mgr.rx_wire > wire0:
                    detected_at = time.monotonic()
                    first_wire_s = round(detected_at - t0, 3)

            def done_early() -> bool:
                """Wake detected and the cycle has been kept up for hold_after since."""
                wire_seen()
                return detected_at is not None and time.monotonic() - detected_at >= hold_after

            origin = time.monotonic()
            end = origin + duration
            last_pub = origin
            for offset, frame in prof.full_schedule(profile):
                now = time.monotonic()
                if now >= end:
                    break
                if done_early():
                    ended = "detected"
                    break
                deadline = origin + offset
                if deadline >= end:
                    break
                if deadline > now:
                    await asyncio.sleep(deadline - now)
                elif now - deadline > SLIP_TOLERANCE_S:
                    origin += now - deadline       # slip the schedule; never burst to catch up
                    slips += 1
                try:
                    fut = await mgr._send_tracked(frame)
                except OSError as e:
                    if e.errno != errno.ENOBUFS:
                        raise
                    dropped += 1
                    await asyncio.sleep(0.01)
                    continue
                sent += 1
                try:
                    try:
                        await asyncio.wait_for(asyncio.shield(fut), timeout=STALL_AFTER_S)
                    except asyncio.TimeoutError:
                        # Stuck behind the mailboxes: nothing is ACKing yet. Hold here -- the
                        # adapter keeps retransmitting 0x145 -- until this frame's echo (the
                        # radio woke), the early end, or the cap.
                        s0 = time.monotonic()
                        self._publish(phase="window", waiting_for_ack=True, sent=sent,
                                      confirmed=confirmed)
                        while not fut.done() and time.monotonic() < end and not done_early():
                            with contextlib.suppress(asyncio.TimeoutError):
                                await asyncio.wait_for(
                                    asyncio.shield(fut),
                                    timeout=min(STALL_POLL_S, max(0.0, end - time.monotonic())))
                        stalled_s += time.monotonic() - s0
                    if fut.done():
                        confirmed += 1
                        if first_ack_s is None and confirmed >= ACKED_MIN_CONFIRMED:
                            first_ack_s = round(time.monotonic() - t0, 3)
                finally:
                    mgr._settle(frame, fut)
                if frame is profile.frames[-1]:
                    cycles += 1
                wire_seen()
                now = time.monotonic()
                if now - last_pub >= 1.0:
                    last_pub = now
                    self._publish(phase="window", waiting_for_ack=False,
                                  elapsed=round(now - t0, 1), sent=sent, confirmed=confirmed,
                                  cycles=cycles, wire_frames=mgr.rx_wire - wire0,
                                  first_wire_s=first_wire_s)

            wire_seen()
            link = await mgr.refresh_link()
            wire_frames = mgr.rx_wire - wire0
            new_ids = sorted(set(mgr.rx_wire_ids) - ids0)
            acked = confirmed >= ACKED_MIN_CONFIRMED
            woke = acked or wire_frames > 0
            reflushed = None
            if not woke and flush:
                # nothing answered: don't leave wake frames retransmitting in the mailboxes
                reflushed = await mgr.restart_link(settle)
            self._publish(
                phase="done", result="woke" if woke else "no-response", woke=woke, acked=acked,
                ended=ended,     # "detected" = ended early on wake detection; "cap" = ran out
                elapsed=round(time.monotonic() - t0, 2), sent=sent, confirmed=confirmed,
                dropped=dropped, cycles=cycles, slips=slips, stalled_s=round(stalled_s, 2),
                first_ack_s=first_ack_s, first_wire_s=first_wire_s, wire_frames=wire_frames,
                wire_new_ids=[f"{i:03X}" for i in new_ids][:96], link=link.get("state"),
                berr=link.get("berr"), reflushed=reflushed, waiting_for_ack=False)
        except asyncio.CancelledError:
            self._publish(phase="done", result="cancelled", woke=False,
                          elapsed=round(time.monotonic() - t0, 2), sent=sent, confirmed=confirmed)
            raise
        except Exception as e:  # noqa: BLE001 -- report it; the lease is released below
            self._publish(phase="done", result="error", woke=False,
                          error=f"{type(e).__name__}: {e}",
                          elapsed=round(time.monotonic() - t0, 2), sent=sent, confirmed=confirmed)
        finally:
            if token is not None:
                mgr.release_lease(token)       # keepalive resumes and holds the radio awake
