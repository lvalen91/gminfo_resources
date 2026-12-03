"""The bench lifecycle: IDLE by default, ENERGIZED only by an explicit op.

  idle        the daemon owns can0 (link up) and observes/decodes, and TRANSMITS NOTHING. No
              keepalive. The radio is free to sleep. This is the state after every start --
              boot, restart, crash recovery -- unless the user opted in to auto-restore.

  energize    explicit. If the radio is not already responding (its own frames arriving), wake
              it with the radio.wake startup window (ends on detection, capped; force_wake plays
              it regardless -- the post-VIP-reset path, see recovery.py); then START the
              0x53B keepalive, which holds the SoC awake. -> energized. If the radio does not
              answer, nothing is left transmitting: back to idle, with the reason.
              The FIRST action once the keepalive is started is the automatic CAN time-sync
              (auto_timesync, default ON): a host-time timesync.TimeSyncInjector window on the
              co-send lane (it never pauses the keepalive). It is part of the keepalive start,
              so it runs before energize returns and before any set-state op or restore step.
              A time-sync that cannot be started never fails the energize.

  energized   the keepalive is running. Only now are the set-state ops accepted: engine power
              mode (one-shot or repeat, 0x284) and driver door (one-shot, 0x4DA) -- verified
              frames only, built from vehicle_state by powermode.frame_from_catalog. The
              steering-wheel button press (0x526, press + release) has the same energized gate
              but is an input event, not part of the saved setup.

  de-energize explicit. Stop the power-mode repeat and forget the mode, stop the keepalive,
              cancel a wake in flight -> idle. The radio is allowed to sleep.

"Energized" IS "the keepalive is running": keepalive.start is energize without the wake step
and keepalive.stop is de-energize. There is deliberately no state in which a set-state repeat
transmits while the keepalive is off.

AUTO-RESTORE (opt-in, default OFF) is the ONE piece of automation that transmits without a
per-action human step. When the user has turned it on, every explicit change of the setup is
saved (runstate.DesiredStore), and after a restart restore() re-applies it: energize (wake if
needed) -> power mode / repeat -> door. When it is off -- the default -- nothing is saved and a
restart always lands at idle. A failed restore leaves the bench idle and keeps the saved setup.
"""
from __future__ import annotations

import asyncio
import contextlib
import time

from . import doors as doors_mod
from . import powermode
from . import swc as swc_mod
from . import profile as prof

IDLE, ENERGIZING, ENERGIZED = "idle", "energizing", "energized"
PROBE_S = 1.5        # how long energize listens for the radio's own frames before waking it


class NotEnergized(RuntimeError):
    """A set-state op was asked for while the bench is idle; nothing was transmitted."""


class Lifecycle:
    def __init__(self, manager, state, wake, power, doors, desired, get_profile,
                 on_change=None, *, timesync=None, auto_timesync: bool = True,
                 swc=None) -> None:
        self.manager = manager
        self.state_store = state
        self.wake = wake
        self.power = power
        self.doors = doors
        self.desired = desired
        self.get_profile = get_profile
        self.on_change = on_change
        self.timesync = timesync              # TimeSyncInjector, or None (no auto time-sync)
        self.swc = swc                        # swc.SwcButtons, or None (no button ops)
        self.auto_timesync = bool(auto_timesync)
        self.last_timesync: dict | None = None  # outcome of the last automatic time-sync start
        self._auto_timesync_wt: float | None = None   # started_wt of the window WE started

        self.state = IDLE
        self.since_wt = round(time.time(), 3)
        self.via: str | None = None           # how the bench got energized
        self.last_energize: dict | None = None
        self.restore_result: dict | None = None
        self._oneshot_mode: str | None = None  # last power.send since energize (not a repeat)
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._restoring = False
        self._publish()

    # ----- views ------------------------------------------------------------------------
    @property
    def energized(self) -> bool:
        return self.state == ENERGIZED and self.manager.keepalive_running

    def snapshot(self) -> dict:
        """The current explicit setup, in the shape auto-restore saves and re-applies."""
        power = None
        ps = self.power.status()
        if ps.get("running"):
            power = {"mode": ps["mode"], "repeat": True, "period": ps["period_s"]}
        elif self._oneshot_mode:
            power = {"mode": self._oneshot_mode, "repeat": False, "period": None}
        return {"energized": self.energized, "power": power if self.energized else None,
                "door": self.doors.last.get("state") if self.energized else None}

    def status(self) -> dict:
        return {"state": self.state, "since_wt": self.since_wt, "via": self.via,
                "keepalive": self.manager._keepalive_label(),
                "radio_responding": self.manager.radio_responding(),
                "last_energize": self.last_energize,
                "auto_timesync": {"enabled": self.auto_timesync and self.timesync is not None,
                                  "last": self.last_timesync},
                "auto_restore": self.desired.status(), "restore": self.restore_result}

    def _publish(self) -> None:
        self.state_store.set("lifecycle", self.status())
        if self.on_change:
            with contextlib.suppress(Exception):
                self.on_change()

    def _set(self, state: str, via: str | None = None) -> None:
        if state != self.state:
            self.since_wt = round(time.time(), 3)
        self.state, self.via = state, via
        self._publish()

    def _changed(self) -> None:
        """An explicit change of the setup happened: save it (only if auto-restore is ON)."""
        if not self._restoring:
            self.desired.record(self.snapshot())
        self._publish()

    # ----- energize ---------------------------------------------------------------------
    async def _probe(self, listen: float) -> bool:
        """Is the radio already awake? Listens only -- transmits nothing."""
        mgr = self.manager
        end = time.monotonic() + listen
        while True:
            if mgr.radio_responding(1.0):       # several of its frames within the last second
                return True
            if time.monotonic() >= end:
                return False
            await asyncio.sleep(0.05)

    async def _keepalive_started(self, auto_timesync: bool | None) -> dict | None:
        """The keepalive has just been started: kick off the automatic time-sync FIRST, before
        anything else is layered on top of it. Host time, the injector's own window/period
        defaults, co-send lane (a tick is held while a keepalive frame is outstanding, so the
        keepalive is never disturbed). An earlier AUTOMATIC window still running is replaced
        (injector semantics); a window the user started explicitly with time.set (it holds at
        idle until the bench is energized) is left as it is -- time.set keeps doing what it did.
        Never fatal: any failure is recorded and returned, the energize carries on."""
        want = self.auto_timesync if auto_timesync is None else bool(auto_timesync)
        if not want or self.timesync is None:
            self.last_timesync = None
            return None
        at = round(time.time(), 3)
        try:
            cur = self.timesync.status()
            if cur.get("running") and cur.get("started_wt") != self._auto_timesync_wt:
                out = {"ok": True, "at_wt": at, "started": False,
                       "kept": "an explicit time.set window is already running",
                       **{k: cur[k] for k in ("utc", "local", "ids", "window_s", "period_s")
                          if k in cur}}
                self.last_timesync = out
                return out
            r = await self.timesync.start()
            self._auto_timesync_wt = r.get("started_wt")
            out = {"ok": bool(r.get("ok")), "at_wt": at, "started": bool(r.get("ok")),
                   **{k: r[k] for k in ("first", "utc", "local", "ids", "window_s", "period_s")
                      if k in r}}
            if not out["ok"]:
                out["error"] = r.get("error") or "time-sync not started"
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 -- a time-sync failure never fails the energize
            out = {"ok": False, "at_wt": at, "error": f"{type(e).__name__}: {e}"}
        self.last_timesync = out
        return out

    async def energize(self, *, wake: bool = True, duration: float = prof.STARTUP_WINDOW_S,
                       hold_after: float | None = None, probe: float = PROBE_S,
                       auto_timesync: bool | None = None, force_wake: bool = False) -> dict:
        """Wake the radio if it is not responding, then start the keepalive and, as its first
        action, the automatic time-sync (auto_timesync=None follows the configured default;
        True/False overrides it for this call). Runs to the end.

        force_wake=True (with wake=True and a harness profile loaded) skips the probe and always
        plays the wake window. The probe is a false positive right after a VIP-driven reset: the
        radio's frames around its own reset satisfy radio_responding, the window is skipped
        (via "already-responding"), and the radio then goes down with nothing waking it. The
        window also runs the verified adapter flush (CanBusManager.restart_link), the only thing
        besides a late echo that drops an outstanding keepalive frame. On a radio that is awake
        the window ends on detection after its hold_after tail. Used by recovery.py; without a
        profile it falls back to the probe (a window cannot be played). An already-energized
        lifecycle still returns `already` -- de-energize first."""
        mgr = self.manager
        async with self._lock:
            if self.energized:
                return {"ok": True, "already": True, **self.status()}
            self._set(ENERGIZING)
            t0 = time.monotonic()
            how, wake_result, forced = "keepalive-only", None, False
            try:
                if wake:
                    profile = self.get_profile()
                    forced = bool(force_wake) and profile is not None
                    if not forced and await self._probe(probe):
                        how = "already-responding"
                    else:
                        if profile is None:
                            return self._energize_failed(
                                "the radio is not responding and no harness profile is loaded "
                                "(--profile), so it cannot be woken", t0)
                        kw = {} if hold_after is None else {"hold_after": hold_after}
                        try:
                            self.wake.start(profile, duration=duration, **kw)
                        except (ValueError, RuntimeError) as e:
                            return self._energize_failed(f"wake not started: {e}", t0)
                        wake_result = await self.wake.wait()
                        if not wake_result.get("woke"):
                            return self._energize_failed(
                                "the radio did not answer the wake window "
                                f"({wake_result.get('result')})", t0, wake_result)
                        how = "woke"
                mgr.start_keepalive()
                # FIRST action of a running keepalive; skipped if it did not come up (e.g. the
                # link is down), and never reached on any of the failure returns above.
                ts = await self._keepalive_started(auto_timesync) \
                    if mgr.keepalive_running else None
            except asyncio.CancelledError:
                await mgr.stop_keepalive()
                self._set(IDLE)
                raise
            self.last_energize = {"ok": True, "via": how, "at_wt": round(time.time(), 3),
                                  "took_s": round(time.monotonic() - t0, 2),
                                  "forced_wake": forced,
                                  "wake": _brief(wake_result), "timesync": ts}
            self._set(ENERGIZED, via=how)
            self._changed()
            return {"ok": True, "via": how, "forced_wake": forced,
                    "wake": _brief(wake_result), "timesync": ts, **self.status()}

    def _energize_failed(self, why: str, t0: float, wake_result: dict | None = None) -> dict:
        self.last_energize = {"ok": False, "error": why, "at_wt": round(time.time(), 3),
                              "took_s": round(time.monotonic() - t0, 2),
                              "wake": _brief(wake_result)}
        self._set(IDLE)                 # nothing is left transmitting
        self._changed()
        return {"ok": False, "error": why, "wake": _brief(wake_result), **self.status()}

    def energize_start(self, **kw) -> dict:
        """Background variant for the IPC op: returns at once; poll lifecycle.status."""
        if self._task is not None and not self._task.done():
            return {"ok": False, "error": "an energize is already in progress", **self.status()}
        if self.energized:
            return {"ok": True, "already": True, **self.status()}
        self._task = asyncio.create_task(self.energize(**kw), name="energize")
        return {"ok": True, "started": True, "note": "running; poll lifecycle.status"}

    async def wait(self) -> dict | None:
        if self._task is None:
            return None
        with contextlib.suppress(asyncio.CancelledError):
            return await self._task
        return None

    # ----- de-energize ------------------------------------------------------------------
    async def deenergize(self) -> dict:
        """Back to idle: no repeat, no mode, no keepalive, no wake in flight. Idempotent."""
        was = self.state
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
        await self.wake.cancel()
        async with self._lock:
            cleared = await self.power.clear()
            self.doors.clear()
            self._oneshot_mode = None
            keepalive_was_on = await self.manager.stop_keepalive()
            self._set(IDLE)
            self._changed()
            return {"ok": True, "was": was,
                    "stopped": {"keepalive": keepalive_was_on,
                                "power_mode": cleared.get("cleared")}, **self.status()}

    # ----- set-state ops (energized only) -----------------------------------------------
    def _require_energized(self, what: str) -> None:
        if not self.energized:
            raise NotEnergized(f"the bench is {self.state}: {what} needs it energized "
                               "(run `energize` first); nothing was transmitted")

    async def power_repeat(self, mode: str, period: float = powermode.DEFAULT_PERIOD_S) -> dict:
        powermode.verified_frame(mode)           # refuse unverified/unknown before anything else
        self._require_energized("a power-mode repeat")
        r = await self.power.start(mode, period=period)
        self._oneshot_mode = None
        self._changed()
        return r

    async def power_send(self, mode: str) -> dict:
        powermode.verified_frame(mode)
        self._require_energized("a power-mode send")
        r = await self.power.send_once(mode)
        if r.get("ok") and not self.power.running:
            self._oneshot_mode = mode
        self._changed()
        return r

    async def power_stop(self) -> dict:
        r = await self.power.stop()              # never transmits; allowed in any state
        self._oneshot_mode = None
        self._changed()
        return r

    async def door_send(self, door_state: str) -> dict:
        doors_mod.verified_frame(door_state)
        self._require_energized("a door send")
        r = await self.doors.send(door_state)
        self._changed()
        return r

    async def button_press(self, button: str,
                           dwell_s: float = swc_mod.PRESS_DWELL_S) -> dict:
        """NON-destructive steering-wheel button press (0x526): press -> dwell -> release, once.
        No confirm (a press released within 1 s cannot reach the VIP's ~10 s mute-reset interval,
        see swc.py); energized only, like door_send. Not part of the saved setup."""
        swc_mod.press_frames(button)             # refuse unknown/unverified/non-pressable first
        self._require_energized("a steering-wheel button press")
        if self.swc is None:
            raise RuntimeError("no SWC button control is configured")
        return await self.swc.press(button, dwell_s=dwell_s)

    # ----- auto-restore -----------------------------------------------------------------
    def set_auto_restore(self, on: bool) -> dict:
        r = self.desired.set_enabled(on, self.snapshot() if on else None)
        self._publish()
        return r

    def clear_saved(self) -> dict:
        r = self.desired.clear()
        self._publish()
        return r

    async def restore(self, **energize_kw) -> dict:
        """After a (re)start: re-apply the saved setup -- ONLY if auto-restore is ON."""
        at = round(time.time(), 3)
        if not self.desired.active:
            self.restore_result = {"applied": False, "at_wt": at,
                                   "reason": "auto-restore is off: a restart lands at idle"}
            self._publish()
            return self.restore_result
        want = dict(self.desired.desired)
        if not want.get("energized"):
            self.restore_result = {"applied": False, "at_wt": at, "wanted": want,
                                   "reason": "the saved setup is idle"}
            self._publish()
            return self.restore_result
        steps: list[dict] = []
        self._restoring = True          # do not overwrite the saved setup while re-applying it
        try:
            e = await self.energize(**energize_kw)
            steps.append({"step": "energize", "ok": bool(e.get("ok")),
                          "via": e.get("via"), "error": e.get("error")})
            if e.get("ok"):
                pw = want.get("power")
                if pw:
                    try:
                        if pw.get("repeat"):
                            r = await self.power_repeat(
                                pw["mode"], period=float(pw.get("period")
                                                         or powermode.DEFAULT_PERIOD_S))
                        else:
                            r = await self.power_send(pw["mode"])
                        steps.append({"step": "power", "ok": bool(r.get("ok")), **pw})
                    except (ValueError, NotEnergized) as ex:   # incl. an unverified mode
                        steps.append({"step": "power", "ok": False, "error": str(ex), **pw})
                if want.get("door"):
                    try:
                        r = await self.door_send(want["door"])
                        steps.append({"step": "door", "ok": bool(r.get("ok")),
                                      "state": want["door"]})
                    except (ValueError, NotEnergized) as ex:
                        steps.append({"step": "door", "ok": False, "error": str(ex),
                                      "state": want["door"]})
        finally:
            self._restoring = False
        ok = all(s["ok"] for s in steps)
        self.restore_result = {"applied": ok, "at_wt": at, "wanted": want, "steps": steps,
                               "reason": None if ok else "a restore step failed; the saved "
                                                         "setup is kept"}
        self._publish()
        return self.restore_result


def _brief(w: dict | None) -> dict | None:
    if not w:
        return None
    return {k: w.get(k) for k in ("result", "ended", "elapsed", "sent", "confirmed",
                                  "wire_frames", "first_wire_s") if k in w}
