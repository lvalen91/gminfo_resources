"""Offline unit coverage for the ELK entry seam (no CAN / USB / hardware; subprocess mocked).

Proves:
  * elk.enter is REFUSED when not energized, and REFUSED without a confirm token (daemon gate).
  * with both satisfied, the coordinator acquires THEN releases the exclusive lease -- even when
    the subprocess errors or raises -- and constructs the correct `--enter --no-lock` argv.
  * elk.check routes, is non-destructive, and is also lease-wrapped.

Run: python -m unittest pibench.core.coordinators.test_elk   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import unittest
from types import SimpleNamespace

from pibench.core import daemon as daemon_mod
from pibench.core.coordinators.elk import ElkCoordinator


class FakeState:
    def __init__(self):
        self.updates = []

    def update(self, section, **kw):
        self.updates.append((section, kw))


class FakeManager:
    """Just enough CanBusManager surface for the seam: an exclusive lease CM that records
    acquire/release ordering, stop_keepalive(), and radio_responding()."""

    def __init__(self, keepalive_running=True, responding=True):
        self.events = []        # ("acquire"|"release"|"stop_keepalive", holder?)
        self.held = 0
        self.max_held = 0
        self._keepalive_running = keepalive_running
        self._responding = responding

    @contextlib.asynccontextmanager
    async def lease(self, holder, *, timeout=None):
        self.events.append(("acquire", holder))
        self.held += 1
        self.max_held = max(self.max_held, self.held)
        try:
            yield "tok-" + holder
        finally:
            self.held -= 1
            self.events.append(("release", holder))

    async def stop_keepalive(self):
        self.events.append(("stop_keepalive",))
        was = self._keepalive_running
        self._keepalive_running = False
        return was

    def radio_responding(self, *a, **kw):
        return self._responding

    def acquired_then_released(self):
        return [e[0] for e in self.events].count("acquire") == 1 \
            and [e[0] for e in self.events].count("release") == 1 and self.held == 0

    def event_names(self):
        return [e[0] for e in self.events]


def run(coro):
    return asyncio.run(coro)


class CoordinatorSeamTests(unittest.TestCase):
    def setUp(self):
        self.state = FakeState()
        self.mgr = FakeManager()
        self.elk = ElkCoordinator(self.state, manager=self.mgr)
        # keep the argv deterministic + hermetic (no real repo path / interpreter resolution)
        self._env = dict(os.environ)
        os.environ["PIBENCH_BENCH_CAN_DIR"] = "/opt/pibench/tools/bench/bench_can"
        os.environ["PIBENCH_ELK_PYTHON"] = "/opt/pibench/venv/bin/python"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def test_check_argv_and_lease_nondestructive(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout):
            seen["argv"], seen["cwd"], seen["env"], seen["timeout"] = argv, cwd, env, timeout
            return {"ok": True, "rc": 0, "argv": argv,
                    "stdout": json.dumps({"ready": True, "vip_gate": {"word": "00000000"}}),
                    "stderr": ""}

        self.elk._exec_tool = fake_exec
        out = run(self.elk.check("can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], False)
        self.assertTrue(out["ready"])
        # correct --check --no-lock argv, correct interpreter/script/iface, PIBENCH_CORE_OWNS_CAN set
        self.assertEqual(seen["argv"][0], "/opt/pibench/venv/bin/python")
        self.assertTrue(seen["argv"][1].endswith("can0_elk.py"))
        self.assertIn("--check", seen["argv"])
        self.assertIn("--no-lock", seen["argv"])
        self.assertEqual(seen["argv"][-2:], ["--iface", "can0"])
        self.assertNotIn("--enter", seen["argv"])
        self.assertEqual(seen["env"]["PIBENCH_CORE_OWNS_CAN"], "1")
        self.assertEqual(seen["cwd"], "/opt/pibench/tools/bench/bench_can")
        # lease taken and released exactly once; never held twice
        self.assertTrue(self.mgr.acquired_then_released())
        self.assertEqual(self.mgr.max_held, 1)
        # non-destructive: no radio mode flipped to elk
        self.assertNotIn(("radio", {"mode": "elk", "responding": False}), self.state.updates)

    def test_enter_argv_and_success_probe(self):
        async def fake_exec(argv, cwd, env, timeout):
            return {"ok": True, "rc": 0, "argv": argv,
                    "stdout": json.dumps({"ok": True, "log": ["ELK reboot routine accepted"]}),
                    "stderr": ""}

        async def fake_probe():
            self.state.update("radio", usb_present=True)
            return {"ok": True, "usb_present": True}

        self.elk._exec_tool = fake_exec
        self.elk._probe = fake_probe
        out = run(self.elk.enter("can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], True)
        self.assertEqual(out["usb_present"], True)
        self.assertIn("--enter", out["argv"])
        self.assertIn("--no-lock", out["argv"])
        self.assertTrue(self.mgr.acquired_then_released())
        # the keepalive is stopped INSIDE the lease, before it is released, so no stray 0x53B
        # can resume on a rebooting SoC when the gate reopens
        self.assertEqual(self.mgr.event_names(), ["acquire", "stop_keepalive", "release"])
        self.assertTrue(out["keepalive_stopped_under_lease"])
        # honest state: radio mode flagged elk
        self.assertIn(("radio", {"mode": "elk", "responding": False}), self.state.updates)

    def test_enter_failure_does_not_stop_keepalive(self):
        async def fake_exec(argv, cwd, env, timeout):
            # subprocess ran but the entry itself was rejected (ok:false)
            return {"ok": True, "rc": 0, "argv": argv,
                    "stdout": json.dumps({"ok": False, "error": "ELK routine rejected"}),
                    "stderr": ""}

        self.elk._exec_tool = fake_exec
        out = run(self.elk.enter("can0"))
        self.assertFalse(out["ok"])
        # no reboot happened -> the keepalive must NOT have been stopped under the lease
        self.assertEqual(self.mgr.event_names(), ["acquire", "release"])
        self.assertNotIn(("radio", {"mode": "elk", "responding": False}), self.state.updates)

    def test_lease_released_even_when_subprocess_errors(self):
        async def failing_exec(argv, cwd, env, timeout):
            return {"ok": False, "rc": 1, "argv": argv, "stdout": "", "stderr": "boom"}

        self.elk._exec_tool = failing_exec
        out = run(self.elk.enter("can0"))
        self.assertFalse(out["ok"])
        self.assertTrue(self.mgr.acquired_then_released())   # released despite the failure
        # a failed entry must NOT flag radio.mode=elk
        self.assertNotIn(("radio", {"mode": "elk", "responding": False}), self.state.updates)

    def test_lease_released_even_when_subprocess_raises(self):
        async def raising_exec(argv, cwd, env, timeout):
            raise RuntimeError("subprocess blew up")

        self.elk._exec_tool = raising_exec
        with self.assertRaises(RuntimeError):
            run(self.elk.enter("can0"))
        self.assertTrue(self.mgr.acquired_then_released())   # the async CM still released

    def test_no_manager_takes_no_bus(self):
        elk = ElkCoordinator(self.state, manager=None)
        out = run(elk.check("can0"))
        self.assertFalse(out["ok"])
        self.assertIs(out["leased"], False)


class DaemonGateTests(unittest.TestCase):
    """The energized + confirm gate lives in Daemon._elk_enter; drive it with a bound method."""

    def _daemon(self, *, energized, responding=True, enter_result=None):
        calls = {}

        class FakeElk:
            async def enter(self, iface):
                calls["enter_iface"] = iface
                return enter_result or {"ok": False}

        async def fake_deenergize():
            calls["deenergized"] = True
            return {"ok": True, "stopped": {"keepalive": True}}

        return SimpleNamespace(
            args=SimpleNamespace(iface="can0"),
            state=FakeState(),
            coordinators={"elk": FakeElk()},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized, deenergize=fake_deenergize),
        ), calls

    def test_refused_without_confirm(self):
        d, calls = self._daemon(energized=True)
        out = run(daemon_mod.Daemon._elk_enter(d, {}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "confirm")
        self.assertNotIn("enter_iface", calls)   # subprocess never reached

    def test_refused_when_not_energized(self):
        d, calls = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._elk_enter(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("enter_iface", calls)

    def test_refused_when_radio_not_responding(self):
        d, calls = self._daemon(energized=True, responding=False)
        out = run(daemon_mod.Daemon._elk_enter(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("enter_iface", calls)   # subprocess never reached, nothing sent

    def test_confirmed_and_energized_runs_and_transitions_to_idle(self):
        d, calls = self._daemon(energized=True,
                                enter_result={"ok": True, "destructive": True, "entry": {"ok": True}})
        out = run(daemon_mod.Daemon._elk_enter(d, {"confirm": "true", "iface": "can0"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["enter_iface"], "can0")
        self.assertTrue(calls.get("deenergized"))            # energized -> idle on success
        self.assertIn("energized->idle", out["lifecycle"]["transition"])
        self.assertIn(("radio", {"mode": "elk"}), d.state.updates)

    def test_confirmed_token_accepts_string(self):
        d, _ = self._daemon(energized=True, enter_result={"ok": False})
        out = run(daemon_mod.Daemon._elk_enter(d, {"token": "abc"}))
        # token accepted past the confirm gate (energized ok); enter ran and returned ok False
        self.assertFalse(out["ok"])
        self.assertNotEqual(out.get("requires"), "confirm")


if __name__ == "__main__":
    unittest.main()
