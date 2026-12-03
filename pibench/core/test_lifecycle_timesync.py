"""Offline unit coverage for the automatic time-sync on keepalive start (no bus / hardware).

Proves: energize / keepalive.start (energize(wake=False)) starts a host-time TimeSyncInjector
window as the FIRST action after the keepalive is started -- before energize returns and before any
restore step (power mode, door); a failed energize (radio never answers, no profile, keepalive did
not come up) starts none; auto_timesync=False (configured or per call) disables it; a time-sync
start failure never fails the energize; an explicit time.set window already pending is kept while
an earlier automatic window is replaced; and the frames are the injector's own 0x535 / 0x534.

Run: python -m unittest pibench.core.test_lifecycle_timesync
"""
from __future__ import annotations

import asyncio
import datetime
import unittest

from pibench.core import timesync
from pibench.core.lifecycle import Lifecycle


def run(coro):
    return asyncio.run(coro)


class FakeState:
    def __init__(self):
        self.last = {}

    def set(self, key, val):
        self.last[key] = val


class FakeManager:
    """Minimal CanBusManager surface the lifecycle and the injector touch."""

    def __init__(self, log, *, responding=True, up=True):
        self.log = log
        self.responding = responding
        self.up = up
        self.keepalive_running = False
        self.keepalive_outstanding = 0
        self.sent = []   # list of (can_id, data)

    def radio_responding(self, *_a):
        return self.responding

    def _keepalive_label(self):
        return "running" if self.keepalive_running else "idle"

    def start_keepalive(self):
        if self.keepalive_running or not self.up:
            return False
        self.keepalive_running = True
        self.log.append("keepalive.start")
        return True

    async def stop_keepalive(self):
        was, self.keepalive_running = self.keepalive_running, False
        self.log.append("keepalive.stop")
        return was

    def lease_status(self):
        return {"held": False, "holder": None}

    async def cosend(self, frame):
        self.sent.append((frame.can_id, bytes(frame.data)))
        return {"ok": True}


class FakeWake:
    def __init__(self, log, woke=False):
        self.log, self.woke = log, woke

    def start(self, profile, **kw):
        self.log.append("wake.start")

    async def wait(self):
        return {"woke": self.woke, "result": "woke" if self.woke else "no-response"}

    async def cancel(self):
        return None


class FakePower:
    def __init__(self, log):
        self.log = log
        self.running = False
        self._mode = None

    def status(self):
        return {"running": self.running, "mode": self._mode, "period_s": 5.0}

    async def start(self, mode, period=5.0):
        self.log.append(f"power.repeat:{mode}")
        self.running, self._mode = True, mode
        return {"ok": True}

    async def send_once(self, mode):
        self.log.append(f"power.send:{mode}")
        return {"ok": True}

    async def clear(self):
        self.running, self._mode = False, None
        return {"cleared": True}


class FakeDoors:
    def __init__(self, log):
        self.log = log
        self.last = {}

    async def send(self, state):
        self.log.append(f"door.send:{state}")
        self.last = {"state": state}
        return {"ok": True}

    def clear(self):
        self.last = {}


class FakeDesired:
    def __init__(self, desired=None):
        self.active = desired is not None
        self.desired = desired or {}
        self.recorded = []

    def record(self, snap):
        self.recorded.append(snap)

    def status(self):
        return {"auto_restore": self.active}


class LoggingInjector(timesync.TimeSyncInjector):
    """The real injector; start() is only recorded in the shared sequence log."""

    def __init__(self, manager, state, log):
        super().__init__(manager, state)
        self.log = log
        self.start_kwargs = []

    async def start(self, **kw):
        self.log.append("timesync.start")
        self.start_kwargs.append(kw)
        return await super().start(**kw)


class FailingInjector:
    def __init__(self, exc=None):
        self.exc = exc or RuntimeError("boom")

    def status(self):
        return {"running": False}

    async def start(self, **kw):
        raise self.exc


def build(*, responding=True, up=True, woke=False, profile=object(), desired=None,
          injector="real", **lc_kw):
    log: list[str] = []
    mgr = FakeManager(log, responding=responding, up=up)
    state = FakeState()
    inj = LoggingInjector(mgr, state, log) if injector == "real" else injector
    lc = Lifecycle(mgr, state, FakeWake(log, woke), FakePower(log), FakeDoors(log),
                   FakeDesired(desired), lambda: profile, timesync=inj, **lc_kw)
    return lc, mgr, inj, log


class AutoTimeSyncOnKeepaliveStartTests(unittest.TestCase):
    def test_energize_auto_starts_timesync_first(self):
        async def go():
            lc, mgr, inj, log = build()
            before = datetime.datetime.utcnow().replace(microsecond=0)
            r = await lc.energize(probe=0.0)
            running = inj.running
            await inj.stop()
            return lc, mgr, inj, log, r, running, before
        lc, mgr, inj, log, r, running, before = run(go())
        self.assertTrue(r["ok"])
        self.assertEqual(log[:2], ["keepalive.start", "timesync.start"])   # first action
        self.assertTrue(running)                     # already running when energize returned
        self.assertEqual(inj.start_kwargs, [{}])     # host time + the injector's own defaults
        ts = r["timesync"]
        self.assertTrue(ts["ok"] and ts["started"])
        self.assertEqual(ts["first"], "sent")
        self.assertEqual(ts["ids"], ["535", "534"])
        self.assertEqual(ts["window_s"], timesync.DEFAULT_WINDOW_S)
        self.assertEqual(ts["period_s"], timesync.DEFAULT_PERIOD_S)
        got = datetime.datetime.strptime(ts["utc"], "%Y-%m-%dT%H:%M:%S")
        self.assertLess(abs((got - before).total_seconds()), 5)             # host UTC
        self.assertEqual([cid for cid, _ in mgr.sent[:2]], [timesync.UTC_ID, timesync.LOCAL_ID])
        self.assertEqual(lc.last_energize["timesync"], ts)
        self.assertEqual(lc.status()["auto_timesync"], {"enabled": True, "last": ts})

    def test_keepalive_start_auto_starts_timesync(self):
        # keepalive.start == energize without the wake step
        async def go():
            lc, mgr, inj, log = build(responding=False)
            r = await lc.energize(wake=False)
            await inj.stop()
            return log, r
        log, r = run(go())
        self.assertEqual(r["via"], "keepalive-only")
        self.assertEqual(log[:2], ["keepalive.start", "timesync.start"])
        self.assertTrue(r["timesync"]["ok"])

    def test_failed_energize_does_not_start_timesync(self):
        async def go(**kw):
            lc, mgr, inj, log = build(responding=False, **kw)
            r = await lc.energize(probe=0.0)
            return lc, mgr, inj, log, r
        for kw in ({"woke": False}, {"profile": None}):       # no answer / cannot be woken
            lc, mgr, inj, log, r = run(go(**kw))
            self.assertFalse(r["ok"])
            self.assertEqual(lc.state, "idle")
            self.assertNotIn("timesync.start", log)
            self.assertNotIn("keepalive.start", log)
            self.assertEqual(inj.status(), {"running": False})
            self.assertEqual(mgr.sent, [])
            self.assertIsNone(lc.last_timesync)

    def test_keepalive_that_did_not_come_up_starts_no_timesync(self):
        async def go():
            lc, mgr, inj, log = build(up=False)                 # start_keepalive() is a no-op
            r = await lc.energize(wake=False)
            return mgr, log, r
        mgr, log, r = run(go())
        self.assertNotIn("timesync.start", log)
        self.assertIsNone(r["timesync"])
        self.assertEqual(mgr.sent, [])

    def test_auto_timesync_false_disables_it(self):
        async def go():
            lc, mgr, inj, log = build(auto_timesync=False)
            r = await lc.energize(probe=0.0)
            return lc, mgr, inj, log, r
        lc, mgr, inj, log, r = run(go())
        self.assertTrue(r["ok"])
        self.assertEqual(log, ["keepalive.start"])
        self.assertIsNone(r["timesync"])
        self.assertFalse(inj.running)
        self.assertEqual(mgr.sent, [])
        self.assertEqual(lc.status()["auto_timesync"], {"enabled": False, "last": None})

    def test_per_call_override(self):
        async def go(default, override):
            lc, mgr, inj, log = build(auto_timesync=default)
            await lc.energize(probe=0.0, auto_timesync=override)
            await inj.stop()
            return log
        self.assertNotIn("timesync.start", run(go(True, False)))
        self.assertIn("timesync.start", run(go(False, True)))

    def test_no_injector_is_a_noop(self):
        lc, mgr, inj, log = build(injector=None)
        r = run(lc.energize(probe=0.0))
        self.assertTrue(r["ok"])
        self.assertIsNone(r["timesync"])
        self.assertFalse(lc.status()["auto_timesync"]["enabled"])

    def test_timesync_failure_does_not_fail_energize(self):
        lc, mgr, inj, log = build(injector=FailingInjector(ValueError("year out of range")))
        r = run(lc.energize(probe=0.0))
        self.assertTrue(r["ok"])
        self.assertTrue(lc.energized)
        self.assertFalse(r["timesync"]["ok"])
        self.assertIn("year out of range", r["timesync"]["error"])
        self.assertEqual(lc.last_energize["timesync"], r["timesync"])

    def test_already_energized_does_not_restart_timesync(self):
        async def go():
            lc, mgr, inj, log = build()
            await lc.energize(probe=0.0)
            r2 = await lc.energize(probe=0.0)
            await inj.stop()
            return log, r2
        log, r2 = run(go())
        self.assertTrue(r2["already"])
        self.assertEqual(log.count("timesync.start"), 1)

    def test_reenergize_replaces_earlier_automatic_window(self):
        async def go():
            lc, mgr, inj, log = build()
            await lc.energize(probe=0.0)
            await lc.deenergize()
            still = inj.running          # de-energize leaves the injector alone (it holds)
            r = await lc.energize(probe=0.0)
            await inj.stop()
            return log, still, r
        log, still, r = run(go())
        self.assertTrue(still)
        self.assertEqual(log.count("timesync.start"), 2)
        self.assertTrue(r["timesync"]["started"])

    def test_explicit_time_set_window_is_kept(self):
        async def go():
            lc, mgr, inj, log = build()
            # time.set while idle: the window holds until the bench is energized
            await timesync.TimeSyncInjector.start(
                inj, utc=datetime.datetime(2027, 1, 15, 12, 0, 0), with_local=False)
            r = await lc.energize(probe=0.0)
            st = inj.status()
            await inj.stop()
            return log, r, st
        log, r, st = run(go())
        self.assertNotIn("timesync.start", log)
        self.assertTrue(r["timesync"]["ok"])
        self.assertFalse(r["timesync"]["started"])
        self.assertIn("explicit", r["timesync"]["kept"])
        self.assertEqual(st["utc"], "2027-01-15T12:00:00")
        self.assertEqual(st["ids"], ["535"])

    def test_restore_runs_timesync_before_power_and_door(self):
        want = {"energized": True, "door": "open",
                "power": {"mode": "run", "repeat": True, "period": 5.0}}

        async def go():
            lc, mgr, inj, log = build(desired=want)
            rr = await lc.restore(probe=0.0)
            await inj.stop()
            return log, rr
        log, rr = run(go())
        self.assertTrue(rr["applied"])
        self.assertEqual(log[:4], ["keepalive.start", "timesync.start",
                                   "power.repeat:run", "door.send:open"])


if __name__ == "__main__":
    unittest.main()
