"""Offline unit coverage for the steering-wheel buttons on CAN 0x526 (no bus / hardware).

Proves:
  * catalog: every 0x526 entry is verified, id 0x526 / DLC 8, the documented bit (mute b5 bit7,
    volume down b5 bit3, volume up b5 bit2, released all-zero); an unknown, non-pressable or
    unverified entry is refused and nothing is sent.
  * button.<name>.press: exactly press-then-release, once, PRESS_DWELL_S apart; no confirm, but
    energized is required (lifecycle + daemon dispatch); not queued while nothing ACKs.
  * button.mute.hold.reset: gated confirm -> energized -> radio-responding, in that order; the hold
    co-sends at HOLD_PERIOD_S for >= the measured arming interval and always ends with the release
    frame; the reset-evidence check (radio silence after responding, or a VIP UART reset line) and
    the daemon's auto-recovery run only on evidence, never without it.

A virtual clock drives the hold (12 s hold + 15 s observe run instantly).

Run: python -m unittest pibench.core.test_swc
"""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from pibench.core import daemon as daemon_mod
from pibench.core import swc
from pibench.core import vehicle_state
from pibench.core.coordinators.uart import LineRing
from pibench.core.lifecycle import Lifecycle, NotEnergized
from pibench.core.test_lifecycle_timesync import FakeDesired, FakeDoors, FakePower, FakeWake

MUTE = bytes.fromhex("0000000000800000")
VOL_DOWN = bytes.fromhex("0000000000080000")
VOL_UP = bytes.fromhex("0000000000040000")
FAV_DOWN = bytes.fromhex("0000000000400000")     # b5 bit6, C73 (owner-named)
FAV_UP = bytes.fromhex("0000000000200000")       # b5 bit5, C74 (owner-named)
PTT = bytes.fromhex("0000000000100000")          # b5 bit4, C75 (owner-named)
OWNER_NAMED = {"favorites_down": (FAV_DOWN, 6, "C73"), "favorites_up": (FAV_UP, 5, "C74"),
               "push_to_talk": (PTT, 4, "C75")}
RELEASED = bytes(8)


def run(coro):
    return asyncio.run(coro)


class FakeState:
    def __init__(self):
        self.last = {}

    def set(self, key, val):
        self.last[key] = val

    def update(self, section, **kw):
        self.last.setdefault(section, {}).update(kw)


class Clock:
    """Virtual monotonic clock; `events` are (t, fn) fired once the clock passes t."""

    def __init__(self):
        self.t = 0.0
        self.events: list = []

    def now(self):
        return self.t

    def _fire(self):
        due = [e for e in self.events if e[0] <= self.t]
        self.events = [e for e in self.events if e[0] > self.t]
        for _, fn in due:
            fn()

    async def sleep(self, d):
        self.t += max(0.0, d)
        self._fire()
        await asyncio.sleep(0)


class FakeManager:
    def __init__(self, clock, *, silent_after=None, outstanding=0, lease_holder=None,
                 fail_cosend=None):
        self.clock = clock
        self.silent_after = silent_after
        self.keepalive_running = True
        self.keepalive_outstanding = outstanding
        self.lease_holder = lease_holder
        self.fail_cosend = fail_cosend        # callable(n, frame) -> error str | None
        self.sent: list = []                  # (t, can_id, data)
        self.n = 0

    def radio_responding(self, *a, **kw):
        return self.silent_after is None or self.clock.t < self.silent_after

    def lease_status(self):
        return {"held": self.lease_holder is not None, "holder": self.lease_holder}

    def _keepalive_label(self):
        return "running" if self.keepalive_running else "off"

    async def cosend(self, frame):
        self.n += 1
        if self.fail_cosend:
            err = self.fail_cosend(self.n, frame)
            if err == "raise":
                raise RuntimeError("adapter exploded")
            if err:
                return {"ok": False, "error": err}
        self.sent.append((self.clock.t, frame.can_id, bytes(frame.data)))
        return {"ok": True}


class FakeUart:
    def __init__(self, dev="/dev/ttyS1", open_=True):
        self.dev, self.open = dev, open_
        self.ring = LineRing()

    def say(self, line):
        self.ring.feed((line + "\r\n").encode())


def buttons(clock, mgr, uart=None):
    return swc.SwcButtons(mgr, FakeState(), uart=uart, clock=clock.now, sleep=clock.sleep)


# ----------------------------------------------------------------------------------------------
class CatalogTests(unittest.TestCase):
    def test_entries_verified_consistent_and_cited(self):
        want = {"mute": MUTE, "volume_down": VOL_DOWN, "volume_up": VOL_UP, "released": RELEASED,
                **{n: v[0] for n, v in OWNER_NAMED.items()}}
        self.assertEqual(set(vehicle_state.SWC_BUTTON_STATES), set(want))
        for name, data in want.items():
            frame, spec = swc.verified_frame(name)
            self.assertTrue(spec["verified"])
            self.assertEqual(frame.can_id, 0x526)
            self.assertEqual(frame.data, data)
            self.assertIn("platform/can_network.md", spec["evidence"])
        self.assertIn("runtime/boot_timing.md", vehicle_state.SWC_BUTTON_STATES["mute"]["evidence"])

    def test_catalog_marks_pressable_and_hold_destructive(self):
        c = swc.catalog()
        pressable = {s["name"] for s in c["states"] if s["pressable"]}
        self.assertEqual(pressable, {"mute", "volume_down", "volume_up", "favorites_down",
                                     "favorites_up", "push_to_talk"})
        self.assertFalse(c["press"]["destructive"])
        self.assertTrue(c["mute_hold_reset"]["destructive"])

    def test_unknown_and_released_refused_nothing_sent(self):
        clock = Clock()
        mgr = FakeManager(clock)
        b = buttons(clock, mgr)
        with self.assertRaises(swc.SwcRefused):
            run(b.press("hangup"))
        with self.assertRaises(swc.SwcRefused):
            run(b.press("released"))
        with self.assertRaises(swc.SwcRefused):
            run(b.press(None))
        self.assertEqual(mgr.sent, [])

    def test_unverified_mute_entry_refused_for_press_and_hold(self):
        bad = {**vehicle_state.SWC_BUTTON_STATES["mute"], "verified": False,
               "reason": "test: unverified"}
        clock = Clock()
        mgr = FakeManager(clock)
        b = buttons(clock, mgr)
        with mock.patch.dict(vehicle_state.SWC_BUTTON_STATES, {"mute": bad}):
            with self.assertRaises(swc.SwcRefused):
                run(b.press("mute"))
            with self.assertRaises(swc.SwcRefused):
                run(b.hold_mute_reset())
        self.assertEqual(mgr.sent, [])

    def test_inconsistent_entry_refused(self):
        bad = {**vehicle_state.SWC_BUTTON_STATES["volume_up"], "data_hex": "0004"}
        with mock.patch.dict(vehicle_state.SWC_BUTTON_STATES, {"volume_up": bad}):
            with self.assertRaises(swc.SwcRefused):
                swc.press_frames("volume_up")


# ----------------------------------------------------------------------------------------------
class PressTests(unittest.TestCase):
    def test_mute_press_is_press_then_release_once(self):
        clock = Clock()
        mgr = FakeManager(clock)
        out = run(buttons(clock, mgr).press("mute"))
        self.assertTrue(out["ok"])
        self.assertFalse(out["destructive"])
        self.assertEqual([(i, d) for _, i, d in mgr.sent], [(0x526, MUTE), (0x526, RELEASED)])
        self.assertAlmostEqual(mgr.sent[1][0] - mgr.sent[0][0], swc.PRESS_DWELL_S)
        self.assertEqual(out["frames_sent"], 2)

    def test_volume_presses_use_their_bits(self):
        for name, data in (("volume_down", VOL_DOWN), ("volume_up", VOL_UP)):
            clock = Clock()
            mgr = FakeManager(clock)
            self.assertTrue(run(buttons(clock, mgr).press(name))["ok"])
            self.assertEqual([d for _, _, d in mgr.sent], [data, RELEASED])

    def test_dwell_is_bounded_far_below_arming_interval(self):
        self.assertLess(swc.MAX_PRESS_DWELL_S * 5, swc.ARMING_INTERVAL_S)
        clock = Clock()
        mgr = FakeManager(clock)
        b = buttons(clock, mgr)
        for bad in (0.0, 1.5, 10.0, float("nan")):
            with self.assertRaises(ValueError):
                run(b.press("mute", dwell_s=bad))
        self.assertEqual(mgr.sent, [])

    def test_not_queued_when_nothing_acks_or_lease_held(self):
        for kw in ({"outstanding": 1}, {"lease_holder": "elk"}):
            clock = Clock()
            mgr = FakeManager(clock, **kw)
            out = run(buttons(clock, mgr).press("mute"))
            self.assertFalse(out["ok"])
            self.assertFalse(out["pressed"])
            self.assertEqual(mgr.sent, [])

    def test_release_is_retried(self):
        clock = Clock()
        mgr = FakeManager(clock, fail_cosend=lambda n, f: "busy" if n in (2, 3) else None)
        out = run(buttons(clock, mgr).press("mute"))
        self.assertTrue(out["ok"])
        self.assertEqual(out["release"]["attempts"], 3)
        self.assertEqual([d for _, _, d in mgr.sent], [MUTE, RELEASED])

    def test_release_failure_is_reported_not_ok(self):
        clock = Clock()
        mgr = FakeManager(clock, fail_cosend=lambda n, f: "busy" if n > 1 else None)
        out = run(buttons(clock, mgr).press("mute"))
        self.assertFalse(out["ok"])
        self.assertTrue(out["pressed"])
        self.assertIn("warning", out["release"])


class PressGateTests(unittest.TestCase):
    """Lifecycle.button_press: no confirm, but energized only (like door_send)."""

    def _lifecycle(self, energized):
        clock = Clock()
        mgr = FakeManager(clock)
        mgr.keepalive_running = energized
        log = []
        b = buttons(clock, mgr)
        lc = Lifecycle(mgr, FakeState(), FakeWake(log), FakePower(log), FakeDoors(log),
                       FakeDesired(), lambda: None, swc=b)
        if energized:
            lc.state = "energized"
        return lc, mgr

    def test_press_refused_at_idle_nothing_sent(self):
        lc, mgr = self._lifecycle(energized=False)
        with self.assertRaises(NotEnergized):
            run(lc.button_press("mute"))
        self.assertEqual(mgr.sent, [])

    def test_press_runs_energized_without_confirm(self):
        lc, mgr = self._lifecycle(energized=True)
        out = run(lc.button_press("mute"))
        self.assertTrue(out["ok"])
        self.assertEqual(len(mgr.sent), 2)

    def test_unknown_button_refused_before_energized_check(self):
        lc, mgr = self._lifecycle(energized=False)
        with self.assertRaises(swc.SwcRefused):
            run(lc.button_press("horn"))

    def test_daemon_dispatch_press_ops(self):
        lc, mgr = self._lifecycle(energized=True)
        d = SimpleNamespace(manager=mgr, lifecycle=lc)
        out = run(daemon_mod.Daemon.dispatch(d, "button.mute.press", {}))
        self.assertTrue(out["ok"])
        out = run(daemon_mod.Daemon.dispatch(d, "button.volume_up.press", {"dwell": "0.1"}))
        self.assertTrue(out["ok"])
        self.assertEqual(out["dwell_s"], 0.1)
        out = run(daemon_mod.Daemon.dispatch(d, "button.released.press", {}))
        self.assertTrue(out["refused"])
        out = run(daemon_mod.Daemon.dispatch(d, "button.mute.press", {"dwell": "3"}))
        self.assertFalse(out["ok"])
        lc2, mgr2 = self._lifecycle(energized=False)
        out = run(daemon_mod.Daemon.dispatch(SimpleNamespace(manager=mgr2, lifecycle=lc2),
                                             "button.mute.press", {}))
        self.assertEqual(out["requires"], "energized")
        self.assertEqual(mgr2.sent, [])


# ----------------------------------------------------------------------------------------------
class OwnerNamedButtonTests(unittest.TestCase):
    """favorites_down / favorites_up / push_to_talk (b5 bits 6/5/4 = C73/C74/C75): bit position
    from the repo's firmware C72-C77 analysis, name from the owner (VIP_APP firmware), live
    evidence = VIP UART evResetLocalInfotainmentTimer only (2026-12-03). Pressable like the
    volume buttons; no hold variant."""

    def test_catalogued_byte_bit_verified(self):
        for name, (data, bit, sig) in OWNER_NAMED.items():
            spec = vehicle_state.SWC_BUTTON_STATES[name]
            self.assertTrue(spec["verified"])
            self.assertEqual(spec["can_id"], 0x526)
            self.assertEqual(spec["dlc"], 8)
            self.assertEqual(bytes.fromhex(spec["data_hex"]), data)
            self.assertEqual(data[5], 1 << bit)                  # b5, the one bit
            self.assertEqual(sum(bin(b).count("1") for b in data), 1)
            self.assertIn(f"b5 bit{bit}", spec["label"])
            self.assertIn(sig, spec["label"])
            self.assertIn(sig, spec["evidence"])

    def test_bits_fill_the_c72_c77_gap_exactly(self):
        bits = {}
        for name, spec in vehicle_state.SWC_BUTTON_STATES.items():
            b5 = bytes.fromhex(spec["data_hex"])[5]
            if b5:
                bits[b5.bit_length() - 1] = name
        self.assertEqual(sorted(bits), [2, 3, 4, 5, 6, 7])       # C77..C72, no overlap, no gap
        self.assertEqual({bits[6], bits[5], bits[4]}, set(OWNER_NAMED))

    def test_evidence_separates_bit_source_name_source_and_untested(self):
        for name in OWNER_NAMED:
            ev = vehicle_state.SWC_BUTTON_STATES[name]["evidence"]
            # bit position: the repo's own firmware analysis, cited
            self.assertIn("platform/can_network.md:172", ev)
            self.assertIn("runtime/boot_timing.md:307", ev)
            self.assertIn("runtime/boot_timing.md:339", ev)
            self.assertIn("C72-C77", ev)
            # name: the owner, from VIP_APP firmware, not a bench capture
            self.assertIn("identified by the owner", ev)
            self.assertIn("VIP_APP firmware", ev)
            self.assertIn("not from an independent bench capture", ev)
            self.assertIn("identity is not proven", ev)
            # live 2026-12-03: UART timer-reset line, causal, but not mute-level confirmation
            self.assertIn("2026-12-03", ev)
            self.assertIn("evResetLocalInfotainmentTimer", ev)
            self.assertIn("quiet 3 s control window", ev)
            self.assertIn("NOT the confirmation mute has", ev)
            self.assertIn("no adb logcat line", ev)
            self.assertIn(vehicle_state.SWC_SHARED_DISPATCH_NOTE, ev)
            self.assertIn("CORROBORATING LIVE TEST", ev)
            self.assertIn("consistent with 0x78286", ev)
            self.assertNotIn("IPC/J6", ev)
            self.assertIn("Whether AAOS reacts is not known either way", ev)
            own = ev.replace(vehicle_state.SWC_BUTTON_NOTE, "")   # minus the shared 0x526 note
            self.assertNotIn("bench-verified", own.lower())
            self.assertNotIn("verified-signal table", own)
        for name in ("mute", "volume_down", "volume_up"):
            ev = vehicle_state.SWC_BUTTON_STATES[name]["evidence"]
            self.assertIn("verified-signal table", ev)            # the bench-tested tier
            self.assertNotIn("identified by the owner", ev)
            self.assertNotIn("CORROBORATING LIVE TEST", ev)
            self.assertNotIn("identified by the owner", ev)

    def test_shared_0x78286_dispatch_cited_for_five_and_bbe00_for_volume_up_only(self):
        note = vehicle_state.SWC_SHARED_DISPATCH_NOTE
        self.assertIn("0x78286", note)
        self.assertIn("evResetLocalInfotainmentTimer", note)
        self.assertIn("owner's VIP firmware analysis", note)
        self.assertIn("no hold behavior", note)
        self.assertIn("not attributed to 0x78286", note)
        st = vehicle_state.SWC_BUTTON_STATES
        for name in (*OWNER_NAMED, "volume_down", "volume_up"):
            self.assertIn(note, st[name]["evidence"])
        for name in ("volume_down", "volume_up"):
            self.assertIn("covered favorites down / favorites up / push-to-talk only",
                          st[name]["evidence"])
            self.assertIn("verified-signal table", st[name]["evidence"])   # bench tier kept
        self.assertNotIn("0x78286", st["mute"]["evidence"])
        self.assertIn("0xBBE00", st["volume_up"]["evidence"])
        self.assertIn("signal-liveness", st["volume_up"]["evidence"])
        self.assertIn("not a held-button feature", st["volume_up"]["evidence"])
        for name in ("mute", "volume_down", *OWNER_NAMED, "released"):
            self.assertNotIn("0xBBE00", st[name]["evidence"])

    def test_no_hold_op_for_volume_buttons(self):
        lc, mgr = PressGateTests._lifecycle(None, energized=True)
        d = SimpleNamespace(manager=mgr, lifecycle=lc)
        for name in ("volume_up", "volume_down"):
            for op in (f"button.{name}.hold", f"button.{name}.hold.reset",
                       f"button.{name}.hold.press"):
                try:
                    out = run(daemon_mod.Daemon.dispatch(d, op, {"confirm": True}))
                except Exception:
                    out = {"ok": False}
                self.assertFalse(out.get("ok"), op)
        self.assertEqual(mgr.sent, [])

    def test_catalog_evidence_tier(self):
        tiers = {s["name"]: s["evidence_tier"] for s in swc.catalog()["states"]}
        for name in OWNER_NAMED:
            self.assertEqual(tiers[name], swc.TIER_OWNER_NAMED)
            self.assertIn("owner-named", tiers[name])
        for name in ("mute", "volume_down", "volume_up", "released"):
            self.assertEqual(tiers[name], swc.TIER_BENCH_TESTED)

    def test_press_is_press_then_release_once_and_reports_untested(self):
        for name, (data, _, _) in OWNER_NAMED.items():
            clock = Clock()
            mgr = FakeManager(clock)
            out = run(buttons(clock, mgr).press(name))
            self.assertTrue(out["ok"])
            self.assertFalse(out["destructive"])
            self.assertEqual([(i, d) for _, i, d in mgr.sent], [(0x526, data), (0x526, RELEASED)])
            self.assertAlmostEqual(mgr.sent[1][0] - mgr.sent[0][0], swc.PRESS_DWELL_S)
            self.assertEqual(out["frames_sent"], 2)
            self.assertEqual(out["evidence_tier"], swc.TIER_OWNER_NAMED)
            self.assertIn("evResetLocalInfotainmentTimer", out["provenance"])
            self.assertIn("No AAOS effect is claimed", out["provenance"])
            self.assertIn("0x78286", out["provenance"])
        clock = Clock()
        mgr = FakeManager(clock)
        self.assertNotIn("provenance", run(buttons(clock, mgr).press("volume_up")))

    def test_same_dwell_bounds(self):
        clock = Clock()
        mgr = FakeManager(clock)
        b = buttons(clock, mgr)
        for name in OWNER_NAMED:
            for bad in (0.0, 1.5, float("nan")):
                with self.assertRaises(ValueError):
                    run(b.press(name, dwell_s=bad))
        self.assertEqual(mgr.sent, [])
        out = run(b.press("push_to_talk", dwell_s=swc.MAX_PRESS_DWELL_S))
        self.assertTrue(out["ok"])

    def test_daemon_dispatches_press_for_each(self):
        lc, mgr = PressGateTests._lifecycle(None, energized=True)
        d = SimpleNamespace(manager=mgr, lifecycle=lc)
        for name, (data, _, _) in OWNER_NAMED.items():
            mgr.sent.clear()
            out = run(daemon_mod.Daemon.dispatch(d, f"button.{name}.press", {}))
            self.assertTrue(out["ok"], out)
            self.assertEqual([x for _, _, x in mgr.sent], [data, RELEASED])

    def test_no_hold_variant(self):
        # hold_mute_reset takes no button argument: it only ever builds the mute frame.
        import inspect
        self.assertNotIn("button", inspect.signature(swc.SwcButtons.hold_mute_reset).parameters)
        self.assertEqual([n for n in dir(swc.SwcButtons) if "hold" in n], ["hold_mute_reset"])
        lc, mgr = PressGateTests._lifecycle(None, energized=True)
        d = SimpleNamespace(manager=mgr, lifecycle=lc)
        for name in OWNER_NAMED:
            for op in (f"button.{name}.hold.reset", f"button.{name}.hold",
                       f"button.{name}.hold.press"):
                try:
                    out = run(daemon_mod.Daemon.dispatch(d, op, {"confirm": True}))
                except Exception:          # unknown-op handling may raise; either way unsent
                    out = {"ok": False}
                self.assertFalse(out.get("ok"), op)
        self.assertEqual(mgr.sent, [])


# ----------------------------------------------------------------------------------------------
class HoldTests(unittest.TestCase):
    def test_hold_runs_past_arming_interval_then_releases_no_evidence(self):
        clock = Clock()
        mgr = FakeManager(clock)
        uart = FakeUart()
        out = run(buttons(clock, mgr, uart).hold_mute_reset())
        presses = [(t, d) for t, _, d in mgr.sent if d == MUTE]
        self.assertTrue(all(i == 0x526 for _, i, _ in mgr.sent))
        self.assertEqual(mgr.sent[-1][2], RELEASED)              # always ends released
        self.assertEqual([d for _, _, d in mgr.sent].count(RELEASED), 1)
        self.assertGreaterEqual(presses[-1][0] - presses[0][0], swc.ARMING_INTERVAL_S)
        gaps = {round(b[0] - a[0], 3) for a, b in zip(presses, presses[1:])}
        self.assertEqual(gaps, {swc.HOLD_PERIOD_S})
        hold = out["steps"][0]
        self.assertEqual(hold["ended"], "duration")
        self.assertGreaterEqual(hold["held_s"], swc.DEFAULT_HOLD_S)
        self.assertTrue(hold["reached_measured_arming_interval"])
        self.assertTrue(out["ok"])
        self.assertFalse(out["reset_evidence"])
        self.assertEqual(out["verdict"], "no-reset-evidence")
        self.assertIn("NO reset evidence", out["observed"])
        self.assertEqual(out["steps"][2]["ended"], "window")

    def test_uart_detection_ends_hold_early_and_is_evidence(self):
        clock = Clock()
        mgr = FakeManager(clock)
        uart = FakeUart()
        clock.events = [(0.15, lambda: uart.say("[89527][I][SWC] Mute buttons pressed")),
                        (10.0, lambda: uart.say("[99525][I][SWC] SWC Reset Button Press detected")),
                        (19.6, lambda: uart.say("[95757][I][CSM] CSM Reset"))]
        out = run(buttons(clock, mgr, uart).hold_mute_reset())
        hold = out["steps"][0]
        self.assertEqual(hold["ended"], "uart-reset-line")
        self.assertLess(hold["held_s"], swc.DEFAULT_HOLD_S)
        self.assertEqual(mgr.sent[-1][2], RELEASED)
        self.assertEqual(out["steps"][2]["ended"], "uart-vip-reset-line")
        self.assertTrue(out["reset_evidence"])
        self.assertEqual(out["verdict"], "reset-evidence")
        ev = out["evidence"]["uart"]
        self.assertEqual(len(ev["armed"]), 1)
        self.assertEqual(len(ev["reset_requested"]), 1)
        self.assertEqual(len(ev["vip_reset"]), 1)
        self.assertIn("VIP reset", out["observed"])

    def test_radio_silence_after_release_is_evidence(self):
        clock = Clock()
        mgr = FakeManager(clock, silent_after=20.0)
        out = run(buttons(clock, mgr).hold_mute_reset())
        self.assertTrue(out["reset_evidence"])
        self.assertTrue(out["evidence"]["radio_went_silent"])
        self.assertGreaterEqual(out["evidence"]["radio_silent_at_s"], 20.0)
        self.assertEqual(out["steps"][2]["ended"], "radio-silent")
        self.assertFalse(out["evidence"]["uart"]["available"])     # no UART: silence alone
        self.assertIn("stopped transmitting", out["observed"])

    def test_timer_arming_line_alone_is_not_evidence(self):
        clock = Clock()
        mgr = FakeManager(clock)
        uart = FakeUart()
        clock.events = [(0.15, lambda: uart.say("Mute buttons pressed"))]
        out = run(buttons(clock, mgr, uart).hold_mute_reset())
        self.assertEqual(len(out["evidence"]["uart"]["armed"]), 1)
        self.assertFalse(out["reset_evidence"])

    def test_old_uart_lines_before_the_hold_are_ignored(self):
        clock = Clock()
        mgr = FakeManager(clock)
        uart = FakeUart()
        uart.say("SWC Reset Button Press detected")     # from an earlier run
        uart.say("CSM Reset")
        out = run(buttons(clock, mgr, uart).hold_mute_reset())
        self.assertFalse(out["reset_evidence"])
        self.assertEqual(out["steps"][0]["ended"], "duration")

    def test_hold_bounds(self):
        clock = Clock()
        mgr = FakeManager(clock)
        b = buttons(clock, mgr)
        self.assertGreater(swc.MIN_HOLD_S, swc.ARMING_INTERVAL_S)
        self.assertLess(swc.MAX_HOLD_S, 2 * swc.ARMING_INTERVAL_S)
        for bad in (5.0, 10.0, 16.0, 30.0):
            with self.assertRaises(ValueError):
                run(b.hold_mute_reset(hold_s=bad))
        self.assertEqual(mgr.sent, [])

    def test_hold_not_started_when_nothing_acks(self):
        clock = Clock()
        mgr = FakeManager(clock, outstanding=1)
        out = run(buttons(clock, mgr).hold_mute_reset())
        self.assertFalse(out["ok"])
        self.assertFalse(out["reset_evidence"])
        self.assertEqual(mgr.sent, [])

    def test_release_sent_even_when_a_tick_raises(self):
        clock = Clock()
        mgr = FakeManager(clock, fail_cosend=lambda n, f: "raise" if n == 5 else None)
        with self.assertRaises(RuntimeError):
            run(buttons(clock, mgr).hold_mute_reset())
        self.assertEqual(mgr.sent[-1][2], RELEASED)


# ----------------------------------------------------------------------------------------------
class DaemonHoldGateTests(unittest.TestCase):
    """Daemon._button_mute_hold_reset: confirm -> energized -> radio-responding, then the hold;
    auto-recovery (the shared Daemon._vip_reset_recovery) only on reset evidence."""

    def _daemon(self, *, energized=True, responding=True, hold_result=None):
        calls = {"hold": 0}

        class FakeSwc:
            async def hold_mute_reset(self, hold_s=swc.DEFAULT_HOLD_S):
                calls["hold"] += 1
                calls["hold_s"] = hold_s
                if not swc.MIN_HOLD_S <= hold_s <= swc.MAX_HOLD_S:
                    raise ValueError("hold_s out of range")
                return dict(hold_result or {"ok": True, "reset_evidence": False,
                                            "observed": "NO reset evidence"})

        async def fake_energize(**kw):
            calls["energize"] = True
            return {"ok": True, "already": True, "via": "already-responding"}

        async def fake_power_repeat(mode, period=None):
            calls["power_mode"] = mode
            return {"ok": True, "mode": mode}

        # the shared routine is covered in test_recovery.py; here it is a recorder (trigger only)
        async def fake_recovery(trigger):
            calls.setdefault("recovery", []).append(trigger)
            return {"ok": True, "trigger": trigger, "final": "recovered on the first attempt"}

        d = SimpleNamespace(
            args=SimpleNamespace(iface="can0"), state=FakeState(), swc=FakeSwc(),
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized, energize=fake_energize,
                                      power_repeat=fake_power_repeat),
            _vip_reset_recovery=fake_recovery)
        return d, calls

    def _hold(self, d, req):
        return run(daemon_mod.Daemon._button_mute_hold_reset(d, req))

    def test_refused_without_confirm_even_when_ready(self):
        d, calls = self._daemon()
        out = self._hold(d, {})
        self.assertEqual(out["requires"], "confirm")
        self.assertTrue(out["destructive"])
        self.assertIn("not ecu.reset", out["error"])
        self.assertEqual(calls["hold"], 0)

    def test_gate_order_confirm_then_energized_then_responding(self):
        d, calls = self._daemon(energized=False, responding=False)
        self.assertEqual(self._hold(d, {})["requires"], "confirm")
        self.assertEqual(self._hold(d, {"confirm": "true"})["requires"], "energized")
        d, calls = self._daemon(energized=True, responding=False)
        self.assertEqual(self._hold(d, {"token": "x"})["requires"], "radio-responding")
        self.assertEqual(calls["hold"], 0)

    def test_bad_hold_s_reported_not_raised(self):
        d, calls = self._daemon()
        out = self._hold(d, {"confirm": True, "hold_s": "9"})
        self.assertFalse(out["ok"])
        self.assertIn("Nothing was sent", out["error"])
        self.assertNotIn("energize", calls)

    def test_evidence_triggers_recovery(self):
        d, calls = self._daemon(hold_result={"ok": True, "reset_evidence": True,
                                             "observed": "UART reported a VIP reset"})
        out = self._hold(d, {"confirm": True})
        self.assertEqual(calls["hold"], 1)
        self.assertEqual(calls["recovery"], ["button.mute.hold.reset"])   # shared routine, once
        self.assertNotIn("energize", calls)          # no direct energize / power_repeat any more
        self.assertNotIn("power_mode", calls)
        self.assertTrue(out["recovery"]["ok"])
        self.assertIn("reset evidence observed", out["note"])

    def test_no_evidence_no_recovery_no_claim(self):
        d, calls = self._daemon()
        out = self._hold(d, {"confirm": True})
        self.assertEqual(calls["hold"], 1)
        self.assertNotIn("recovery", calls)
        self.assertIsNone(out["recovery"])
        self.assertIn("NOT claimed", out["note"])

    def test_failed_hold_without_evidence_no_recovery(self):
        d, calls = self._daemon(hold_result={"ok": False, "reset_evidence": False,
                                             "error": "bus lease held by 'elk'"})
        out = self._hold(d, {"confirm": True})
        self.assertFalse(out["ok"])
        self.assertNotIn("recovery", calls)


if __name__ == "__main__":
    unittest.main()
