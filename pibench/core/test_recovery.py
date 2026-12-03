"""Offline unit coverage for the shared VIP-reset recovery (no bus / hardware / plug).

recovery.vip_reset_recovery is driven with a fake clock (`sleep` advances it, nothing waits) and
either scripted fakes or the REAL Lifecycle + PowerModeRepeater on a fake manager. Proves:
  * stage order: deenergize -> SETTLE_S idle -> energize(force_wake=True) -> power_repeat("run"),
    with nothing touching the bus during the settle;
  * a stale energized / "already-responding" state is not trusted (explicit stop first; the wake
    window is played despite a responding radio);
  * "Run started" is not "Run transmitting": a repeat whose start says ok but whose ticks are held
    behind an outstanding keepalive frame (sends_ok 0, the bench diagnostic) FAILS the attempt;
  * plug.cycle fires only after a failed, fully bounded first attempt, exactly once, followed by
    exactly one more attempt; a second failure ends at idle with a failure verdict (no loop);
  * the daemon wiring: cal.write / factory.reset / button.mute.hold.reset reach the routine (their
    trigger conditions are in coordinators/test_calibration.py and test_swc.py); ecu.reset and
    cal.erase never do.

Run: python -m unittest pibench.core.test_recovery
"""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace

from pibench.core import daemon as daemon_mod
from pibench.core import powermode
from pibench.core import recovery
from pibench.core.lifecycle import Lifecycle
from pibench.core.test_lifecycle_timesync import (FakeDesired, FakeDoors, FakeManager, FakeState,
                                                  FakeWake, build)


def run(coro):
    return asyncio.run(coro)


class Clock:
    """Fake monotonic clock; `sleep` advances it and records the request."""

    def __init__(self, log):
        self.t = 1000.0
        self.log = log

    def now(self):
        return self.t

    async def sleep(self, d):
        self.log.append(("sleep", round(d, 3)))
        self.t += d


class Bench:
    """Scripted lifecycle + manager + power + plug. Per-attempt behaviour is indexed by how many
    energize calls have been made, so "fails, then works after the cold boot" can be expressed."""

    def __init__(self, *, sends=(True,), responding=(True,), energize_ok=(True,),
                 start_energized=True, plug_result=None, has_plug=True):
        self.log: list = []
        self.clock = Clock(self.log)
        self._sends, self._responding, self._energize_ok = sends, responding, energize_ok
        self.energize_calls = 0
        self.energized = start_energized          # stale "still energized" out of the VIP reset
        self.keepalive_outstanding = 1 if start_energized else 0
        self._power_t0 = None
        self.plug_cycles = 0
        self._plug_result = plug_result or {"ok": True, "on": True, "delay_s": 5.0,
                                            "steps": [{"step": "off", "ok": True},
                                                      {"step": "on", "ok": True}]}
        self.plug_cycle = self._plug_cycle if has_plug else None

    def _pick(self, seq):
        return seq[min(max(self.energize_calls, 1), len(seq)) - 1]

    # ----- lifecycle surface -----
    async def deenergize(self):
        self.log.append("deenergize")
        was, self.energized, self._power_t0 = self.energized, False, None
        return {"ok": True, "was": "energized" if was else "idle",
                "stopped": {"keepalive": was, "power_mode": None}}

    async def energize(self, **kw):
        self.log.append(("energize", kw))
        if self.energized:
            return {"ok": True, "already": True, "via": "already-responding"}
        self.energize_calls += 1
        if not self._pick(self._energize_ok):
            return {"ok": False, "error": "the radio did not answer the wake window "
                                          "(no-response)"}
        self.energized = True
        # the wake window's adapter flush drops the outstanding frame; a bus that then does not
        # ACK (sends scripted False) leaves the new keepalive outstanding again
        self.keepalive_outstanding = 0 if self._pick(self._sends) else 1
        return {"ok": True, "via": "woke", "wake": {"result": "woke"}}

    async def power_repeat(self, mode, period=powermode.DEFAULT_PERIOD_S):
        self.log.append(("power_repeat", mode))
        if not self.energized:
            raise RuntimeError("not energized")
        self._power_t0 = self.clock.now()
        sending = self._pick(self._sends)
        return {"ok": True, "first": "sent" if sending else "held"}   # ALWAYS ok, like the real one

    # ----- power surface -----
    def status(self):
        if self._power_t0 is None:
            return {"mode": None, "running": False}
        ticks = 1 + int((self.clock.now() - self._power_t0) // powermode.DEFAULT_PERIOD_S)
        if self._pick(self._sends):
            return {"mode": "run", "running": True, "sends_ok": ticks, "held": 0,
                    "sends_failed": 0, "last": {"ok": True}}
        return {"mode": "run", "running": True, "sends_ok": 0, "held": ticks, "sends_failed": 0,
                "last": {"ok": False,
                         "held": "nothing is ACKing (keepalive frame outstanding)"}}

    # ----- manager surface -----
    def radio_responding(self, *a, **k):
        return self._pick(self._responding)

    async def _plug_cycle(self):
        self.log.append("plug.cycle")
        self.plug_cycles += 1
        return dict(self._plug_result)

    def recover(self, trigger="test"):
        return run(recovery.vip_reset_recovery(self, self, self, self.plug_cycle, trigger=trigger,
                                               sleep=self.clock.sleep, clock=self.clock.now))

    def names(self):
        return [e if isinstance(e, str) else e[0] for e in self.log]


class StageOrderTests(unittest.TestCase):
    def test_order_deenergize_settle_forced_energize_then_run(self):
        b = Bench()
        out = b.recover("factory.reset")
        self.assertTrue(out["ok"])
        self.assertEqual(out["trigger"], "factory.reset")
        # the first four events, exactly: stop, the settle, the fresh energize, Run
        self.assertEqual(b.log[:4], ["deenergize", ("sleep", recovery.SETTLE_S),
                                     ("energize", {"force_wake": True}), ("power_repeat", "run")])
        self.assertEqual(list(out["attempts"][0]["stages"]),
                         ["deenergize", "settle", "energize", "power_mode", "run_verify", "radio"])
        self.assertTrue(all(s["ok"] for s in out["attempts"][0]["stages"].values()))

    def test_stale_energized_state_is_stopped_first_not_trusted(self):
        # the lifecycle still says energized (the false "already" that incident 1 hit): the
        # routine must not call energize while it does, or it would get `already` back
        b = Bench(start_energized=True)
        out = b.recover()
        self.assertTrue(out["ok"])
        self.assertLess(b.names().index("deenergize"), b.names().index("energize"))
        st = out["attempts"][0]["stages"]
        self.assertEqual(st["deenergize"]["was"], "energized")
        self.assertFalse(st["energize"]["already"])
        self.assertEqual(st["energize"]["via"], "woke")

    def test_settle_is_the_named_constant_and_nothing_runs_inside_it(self):
        b = Bench()
        b.recover()
        i = b.log.index(("sleep", recovery.SETTLE_S))
        self.assertEqual(b.log[i - 1], "deenergize")
        self.assertEqual(b.log[i + 1][0], "energize")
        self.assertEqual(recovery.SETTLE_S, 5.0)
        # inside its two cited bounds: the keepalive echo window and the ~21.3 s VIP sleep point
        self.assertGreater(recovery.SETTLE_S, recovery.canbus.ECHO_TIMEOUT_S)
        self.assertLess(recovery.SETTLE_S, 21.3)

    def test_already_reply_from_energize_is_not_a_fresh_energize(self):
        b = Bench(has_plug=False)

        async def no_stop():                       # a stop that leaves the lifecycle energized
            b.log.append("deenergize")
            return {"ok": True, "was": "energized", "stopped": {}}
        b.deenergize = no_stop
        out = b.recover()
        self.assertFalse(out["ok"])
        self.assertEqual(out["attempts"][0]["failed_stage"], "energize")
        self.assertIn("not a fresh", out["attempts"][0]["stages"]["energize"]["error"])
        self.assertNotIn("power_repeat", b.names())

    def test_radio_is_judged_past_the_observed_vip_sleep_uptime(self):
        b = Bench()
        out = b.recover()
        radio = out["attempts"][0]["stages"]["radio"]
        self.assertGreaterEqual(radio["observed_at_s"], recovery.OBSERVE_S)
        self.assertGreater(recovery.OBSERVE_S, 21.3)
        self.assertTrue(radio["radio_responding"])


class RunVerifyTests(unittest.TestCase):
    def test_started_but_never_sending_is_a_failure_not_success(self):
        # power_repeat says ok; every tick is held behind an outstanding keepalive frame
        b = Bench(sends=(False,), has_plug=False)
        out = b.recover("cal.write (modified)")
        self.assertFalse(out["ok"])
        a = out["attempts"][0]
        self.assertTrue(a["stages"]["power_mode"]["ok"])        # the start call's own ok ...
        self.assertEqual(a["stages"]["power_mode"]["first"], "held")
        rv = a["stages"]["run_verify"]
        self.assertFalse(rv["ok"])                              # ... is not trusted
        self.assertEqual(a["failed_stage"], "run_verify")
        self.assertEqual(rv["sends_ok"], 0)
        self.assertGreaterEqual(rv["held"], 3)
        self.assertEqual(rv["keepalive_outstanding"], 1)
        self.assertIn("keepalive frame outstanding", rv["last"]["held"])
        self.assertNotIn("radio", a["stages"])                  # stops at the failed stage

    def test_verify_is_bounded_by_its_timeout(self):
        b = Bench(sends=(False,), has_plug=False)
        out = b.recover()
        rv = out["attempts"][0]["stages"]["run_verify"]
        self.assertGreaterEqual(rv["waited_s"], recovery.RUN_VERIFY_TIMEOUT_S)
        self.assertLess(rv["waited_s"], recovery.RUN_VERIFY_TIMEOUT_S + 1.0)
        self.assertEqual(recovery.RUN_VERIFY_TIMEOUT_S, 3 * powermode.DEFAULT_PERIOD_S)

    def test_first_frame_alone_is_not_enough_a_reassert_is_required(self):
        b = Bench()
        out = b.recover()
        rv = out["attempts"][0]["stages"]["run_verify"]
        self.assertTrue(rv["ok"])
        self.assertGreaterEqual(rv["sends_ok"], recovery.RUN_VERIFY_MIN_SENDS)
        self.assertEqual(rv["held"], 0)
        self.assertGreaterEqual(rv["waited_s"], powermode.DEFAULT_PERIOD_S)   # one full period

    def test_real_lifecycle_and_repeater_held_behind_outstanding_keepalive(self):
        """The REAL Lifecycle.energize(force_wake) + REAL PowerModeRepeater on a fake manager
        whose keepalive frame stays outstanding: start() replies ok, zero frames are co-sent,
        and the routine reports failure and leaves the bench idle."""
        async def go():
            log: list = []
            mgr = FakeManager(log, responding=True)
            mgr.keepalive_outstanding = 1               # nothing is ACKing; never clears
            state = FakeState()
            power = powermode.PowerModeRepeater(mgr, state)
            lc = Lifecycle(mgr, state, FakeWake(log, woke=True), power, FakeDoors(log),
                           FakeDesired(), lambda: object(), timesync=None)
            await lc.energize()                         # the pre-reset, still-energized state
            self.assertEqual(lc.via, "already-responding")
            clock = Clock(log)
            out = await recovery.vip_reset_recovery(lc, mgr, power, None, trigger="t",
                                                    sleep=clock.sleep, clock=clock.now)
            return out, log, mgr, lc

        out, log, mgr, lc = run(go())
        self.assertFalse(out["ok"])
        first = out["attempts"][0]
        self.assertEqual(first["failed_stage"], "run_verify")
        self.assertTrue(first["stages"]["power_mode"]["ok"])    # the real start() said ok
        self.assertEqual(first["stages"]["run_verify"]["sends_ok"], 0)
        self.assertGreaterEqual(first["stages"]["run_verify"]["held"], 1)
        self.assertEqual([f for f in mgr.sent if f[0] == 0x284], [])   # no Run frame went out
        # the real energize was a forced wake despite the responding radio
        self.assertEqual(first["stages"]["energize"]["via"], "woke")
        self.assertIn("wake.start", log)
        self.assertFalse(lc.energized)                           # left idle
        self.assertFalse(mgr.keepalive_running)

    def test_real_lifecycle_and_repeater_success_path(self):
        async def go():
            log: list = []
            mgr = FakeManager(log, responding=True)
            state = FakeState()
            power = powermode.PowerModeRepeater(mgr, state)
            lc = Lifecycle(mgr, state, FakeWake(log, woke=True), power, FakeDoors(log),
                           FakeDesired(), lambda: object(), timesync=None)
            await lc.energize()
            clock = Clock(log)

            async def sleep(d):                          # each fake second also runs real ticks
                await clock.sleep(d)
                if power.running:
                    await power._tick()
            out = await recovery.vip_reset_recovery(lc, mgr, power, None, trigger="t",
                                                    sleep=sleep, clock=clock.now)
            energized = lc.energized
            await lc.deenergize()                        # stop the real repeat task
            return out, mgr, energized

        out, mgr, energized = run(go())
        self.assertTrue(out["ok"])
        self.assertIsNone(out["escalation"])
        self.assertTrue(energized)
        self.assertTrue([f for f in mgr.sent if f[0] == 0x284])  # Run frames really co-sent


class EscalationTests(unittest.TestCase):
    def test_no_plug_cycle_when_the_first_attempt_recovers(self):
        b = Bench()
        out = b.recover()
        self.assertTrue(out["ok"])
        self.assertEqual(b.plug_cycles, 0)
        self.assertIsNone(out["escalation"])
        self.assertEqual(len(out["attempts"]), 1)

    def test_plug_cycle_fires_once_after_the_bounded_first_attempt_then_recovers(self):
        b = Bench(sends=(False, True))                   # stuck, then fine after the cold boot
        out = b.recover()
        self.assertTrue(out["ok"])
        self.assertEqual(b.plug_cycles, 1)
        self.assertEqual(len(out["attempts"]), 2)
        self.assertFalse(out["attempts"][0]["ok"])
        self.assertTrue(out["attempts"][1]["ok"])
        self.assertTrue(out["attempts"][1]["cold_boot"])
        self.assertIn("after plug.cycle", out["final"])
        # only after the first attempt ran its whole bounded verification ...
        i = b.log.index("plug.cycle")
        waited = sum(e[1] for e in b.log[:i] if isinstance(e, tuple) and e[0] == "sleep")
        self.assertGreaterEqual(waited, recovery.SETTLE_S + recovery.RUN_VERIFY_TIMEOUT_S)
        # ... with the bench stopped before 12V is cut, and a full (a)-(d) pass after it
        self.assertEqual(b.log[i - 1], "deenergize")
        self.assertEqual(b.log[i + 1:i + 5],
                         ["deenergize", ("sleep", recovery.SETTLE_S),
                          ("energize", {"force_wake": True}), ("power_repeat", "run")])

    def test_escalates_when_the_radio_is_not_up_at_the_observe_deadline(self):
        b = Bench(responding=(False, True))              # Run sending, but the radio went down
        out = b.recover()
        self.assertEqual(out["attempts"][0]["failed_stage"], "radio")
        self.assertEqual(b.plug_cycles, 1)
        self.assertTrue(out["ok"])

    def test_escalates_when_the_wake_window_gets_no_answer(self):
        b = Bench(energize_ok=(False, True))
        out = b.recover()
        self.assertEqual(out["attempts"][0]["failed_stage"], "energize")
        self.assertEqual(b.plug_cycles, 1)
        self.assertTrue(out["ok"])

    def test_never_loops_second_failure_gives_up_idle(self):
        b = Bench(sends=(False,))                        # stuck forever
        out = b.recover()
        self.assertFalse(out["ok"])
        self.assertEqual(b.plug_cycles, 1)               # exactly one hard cycle
        self.assertEqual(len(out["attempts"]), 2)        # exactly two attempts
        self.assertEqual(b.energize_calls, 2)
        self.assertEqual(recovery.MAX_ATTEMPTS, 2)
        self.assertIn("FAILED", out["final"])
        self.assertIn("no further retries", out["final"])
        self.assertEqual(out["left"]["state"], "idle")
        self.assertFalse(b.energized)                    # nothing left transmitting
        self.assertEqual(b.log[-1], "deenergize")
        self.assertEqual(out["bounds"]["max_plug_cycles"], 1)

    def test_plug_cycle_that_leaves_12v_off_skips_the_second_attempt(self):
        b = Bench(sends=(False,), plug_result={
            "ok": False, "on": False, "error": "12V is OFF: ...; run plug.on",
            "steps": [{"step": "off", "ok": True}, {"step": "on", "ok": False}]})
        out = b.recover()
        self.assertFalse(out["ok"])
        self.assertEqual(len(out["attempts"]), 1)
        self.assertEqual(b.energize_calls, 1)
        self.assertIn("12V OFF", out["final"])
        self.assertIn("not run", out["escalation"]["second_attempt"])

    def test_unavailable_plug_still_bounds_to_one_more_attempt(self):
        for bench in (Bench(sends=(False,), has_plug=False),
                      Bench(sends=(False,), plug_result={
                          "ok": False, "on": None, "error": "off failed, power left as it was",
                          "steps": [{"step": "off", "ok": False}]})):
            out = bench.recover()
            self.assertFalse(out["ok"])
            self.assertEqual(len(out["attempts"]), 2)
            self.assertFalse(out["attempts"][1]["cold_boot"])
            self.assertFalse(out["escalation"]["plug_cycle"]["ok"])
            self.assertIn("plug.cycle did not run", out["final"])

    def test_stage_exceptions_are_recorded_never_raised(self):
        b = Bench(has_plug=False)

        async def boom(**kw):
            raise RuntimeError("wake exploded")
        b.energize = boom
        out = b.recover()
        self.assertFalse(out["ok"])
        self.assertIn("wake exploded", out["attempts"][0]["stages"]["energize"]["error"])
        self.assertEqual(len(out["attempts"]), 2)


class ForceWakeEnergizeTests(unittest.TestCase):
    """Lifecycle.energize(force_wake=True): the probe short-circuit is what recovery must avoid."""

    def test_default_energize_skips_the_wake_for_a_responding_radio(self):
        lc, _mgr, _inj, log = build(responding=True, woke=True, injector=None)
        r = run(lc.energize())
        self.assertEqual(r["via"], "already-responding")
        self.assertNotIn("wake.start", log)
        self.assertFalse(r["forced_wake"])

    def test_force_wake_plays_the_window_even_when_responding(self):
        lc, _mgr, _inj, log = build(responding=True, woke=True, injector=None)
        r = run(lc.energize(force_wake=True))
        self.assertTrue(r["ok"])
        self.assertEqual(r["via"], "woke")
        self.assertTrue(r["forced_wake"])
        self.assertLess(log.index("wake.start"), log.index("keepalive.start"))

    def test_force_wake_with_no_answer_fails_and_stays_idle(self):
        lc, mgr, _inj, _log = build(responding=True, woke=False, injector=None)
        r = run(lc.energize(force_wake=True))
        self.assertFalse(r["ok"])
        self.assertFalse(mgr.keepalive_running)

    def test_force_wake_without_a_profile_falls_back_to_the_probe(self):
        lc, _mgr, _inj, log = build(responding=True, profile=None, injector=None)
        r = run(lc.energize(force_wake=True))
        self.assertTrue(r["ok"])
        self.assertEqual(r["via"], "already-responding")
        self.assertFalse(r["forced_wake"])
        self.assertNotIn("wake.start", log)

    def test_already_energized_still_returns_already(self):
        lc, _mgr, _inj, log = build(responding=True, woke=True, injector=None)
        run(lc.energize())
        r = run(lc.energize(force_wake=True))
        self.assertTrue(r["already"])
        self.assertNotIn("wake.start", log)


class DaemonWiringTests(unittest.TestCase):
    """Daemon._vip_reset_recovery hands the daemon's own lifecycle / manager / power / plug to
    the routine; ecu.reset and cal.erase never reach it."""

    def test_wrapper_passes_components_and_plug_cycle(self):
        seen = {}

        async def fake_routine(lifecycle, manager, power, plug_cycle, *, trigger):
            seen.update(lifecycle=lifecycle, manager=manager, power=power, trigger=trigger)
            seen["plug"] = await plug_cycle()
            return {"ok": True, "trigger": trigger}

        class FakePlug:
            @staticmethod
            async def _guarded(coro):
                return await coro

            async def cycle(self, delay=None):
                return {"ok": True, "on": True, "delay": delay}

        d = SimpleNamespace(lifecycle=object(), manager=object(), power=object(),
                            coordinators={"plug": FakePlug()})
        orig = recovery.vip_reset_recovery
        recovery.vip_reset_recovery = fake_routine
        try:
            out = run(daemon_mod.Daemon._vip_reset_recovery(d, "factory.reset"))
        finally:
            recovery.vip_reset_recovery = orig
        self.assertTrue(out["ok"])
        self.assertIs(seen["lifecycle"], d.lifecycle)
        self.assertIs(seen["power"], d.power)
        self.assertEqual(seen["trigger"], "factory.reset")
        self.assertEqual(seen["plug"], {"ok": True, "on": True, "delay": None})  # default delay

    def test_wrapper_is_non_fatal(self):
        async def boom(*a, **k):
            raise RuntimeError("nope")
        d = SimpleNamespace(lifecycle=None, manager=None, power=None, coordinators={})
        orig = recovery.vip_reset_recovery
        recovery.vip_reset_recovery = boom
        try:
            out = run(daemon_mod.Daemon._vip_reset_recovery(d, "x"))
        finally:
            recovery.vip_reset_recovery = orig
        self.assertFalse(out["ok"])
        self.assertIn("nope", out["error"])

    def _spy_daemon(self, cal):
        calls = []

        async def recovery_spy(trigger):
            calls.append(trigger)
            return {"ok": True}

        async def deenergize():
            return {"ok": True, "stopped": {}}

        async def energize_spy(**kw):
            calls.append("energize")
            return {"ok": True}

        async def power_spy(mode, period=None):
            calls.append("power_repeat")
            return {"ok": True}

        d = SimpleNamespace(
            args=SimpleNamespace(iface="can0"),
            state=SimpleNamespace(update=lambda *a, **k: None),
            coordinators={"cal": cal},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: True),
            lifecycle=SimpleNamespace(energized=True, deenergize=deenergize,
                                      energize=energize_spy, power_repeat=power_spy),
            _vip_reset_recovery=recovery_spy)
        return d, calls

    def test_ecu_reset_success_runs_no_recovery(self):
        class Cal:
            async def reset(self, iface):
                return {"ok": True, "destructive": True}
        d, calls = self._spy_daemon(Cal())
        out = run(daemon_mod.Daemon._ecu_reset(d, {"confirm": True}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls, [])                     # no recovery, no energize, no Run
        self.assertNotIn("recovery", out)
        self.assertIn("idle", out["note"])

    def test_cal_erase_success_runs_no_recovery(self):
        class Cal:
            async def erase(self, iface):
                return {"ok": True, "destructive": True}
        d, calls = self._spy_daemon(Cal())
        out = run(daemon_mod.Daemon._cal_erase(d, {"confirm": True}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls, [])
        self.assertNotIn("recovery", out)

    def test_old_naive_recovery_is_gone(self):
        self.assertFalse(hasattr(daemon_mod.Daemon, "_factory_recovery"))


if __name__ == "__main__":
    unittest.main()
