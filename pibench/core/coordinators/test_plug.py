"""Offline unit coverage for the bench 12V plug coordinator (chip-tool mocked; no hardware).

Proves:
  * plug.read parses TRUE and FALSE (both the `OnOff:` and the `Data =` line) and records it.
  * on / off / toggle / cycle build exactly `chip-tool onoff <verb> <node> <ep>`.
  * off / toggle / cycle are REFUSED by the daemon without a confirm token (nothing is run), and
    need no energized / radio-responding state with one.
  * cycle runs off -> delay -> on in that order, and reports a failed step honestly.
  * binary / node / endpoint come from the environment.

Run: python -m unittest pibench.core.coordinators.test_plug   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest import mock

from pibench.core import daemon as daemon_mod
from pibench.core.coordinators import build_coordinators
from pibench.core.coordinators import plug as plug_mod
from pibench.core.coordinators.plug import PlugCoordinator, parse_onoff

READ_TRUE = """\
[1700000000.100][4242:4244] CHIP:DMG: ReportDataMessage =
[1700000000.100][4242:4244] CHIP:DMG:           Data = true,
[1700000000.101][4242:4244] CHIP:TOO: Endpoint: 1 Cluster: 0x0000_0006 Attribute 0x0000_0000 DataVersion: 12345
[1700000000.101][4242:4244] CHIP:TOO:   OnOff: TRUE
"""
READ_FALSE = READ_TRUE.replace("Data = true", "Data = false").replace("OnOff: TRUE", "OnOff: FALSE")
INVOKE_OK = "[1700000000.200][4242:4244] CHIP:DMG: status = 0x00 (SUCCESS),\n"
FAILURE = ("[1700000000.300][4242:4244] CHIP:TOO: Run command failure: "
           "src/app/OperationalSessionSetup.cpp:500: CHIP Error 0x00000032: Timeout\n")


class FakeState:
    def __init__(self):
        self.data = {}

    def update(self, section, **kw):
        self.data.setdefault(section, {}).update(kw)

    def get(self, key, default=None):
        return self.data.get(key, default)


class FakeChip:
    """Stands in for Coordinator._run: records argv + timeout, replies per onoff verb."""

    def __init__(self, replies=None):
        self.replies = replies or {}
        self.calls: list[list[str]] = []
        self.timeouts: list[float] = []
        self.events: list = []

    async def __call__(self, argv, timeout=10.0):
        self.calls.append(list(argv))
        self.timeouts.append(timeout)
        verb = argv[2]
        self.events.append(verb)
        r = self.replies.get(verb, READ_TRUE if verb == "read" else INVOKE_OK)
        if isinstance(r, dict):
            return r
        if r is FAILURE:
            return {"ok": False, "rc": 1, "stdout": r, "stderr": ""}
        return {"ok": True, "rc": 0, "stdout": r, "stderr": ""}


def run(coro):
    return asyncio.run(coro)


class PlugTestBase(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("PIBENCH_")]:
            del os.environ[k]
        self.state = FakeState()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def make(self, replies=None):
        plug = PlugCoordinator(self.state)
        chip = FakeChip(replies)
        plug._run = chip
        return plug, chip

    def daemon(self, plug):
        # no lifecycle / manager attributes at all: the gate must not consult them
        return SimpleNamespace(manager=object(), coordinators={"plug": plug},
                               _plug_destructive=lambda op, req: daemon_mod.Daemon._plug_destructive(
                                   self._d, op, req))

    def dispatch(self, plug, op, req=None):
        self._d = self.daemon(plug)
        return daemon_mod.Daemon.dispatch(self._d, op, {"id": 1, "op": op, **(req or {})})


class ParseTests(unittest.TestCase):
    def test_parse(self):
        self.assertIs(parse_onoff(READ_TRUE), True)
        self.assertIs(parse_onoff(READ_FALSE), False)
        self.assertIs(parse_onoff("CHIP:DMG:   Data = false,"), False)
        self.assertIs(parse_onoff("CHIP:TOO:   OnOff: TRUE"), True)
        self.assertIsNone(parse_onoff(INVOKE_OK))
        self.assertIsNone(parse_onoff(""))


class ReadOnTests(PlugTestBase):
    def test_read_true_and_false(self):
        async def go():
            plug, chip = self.make({"read": READ_TRUE})
            out = await self.dispatch(plug, "plug.read")
            self.assertEqual((out["ok"], out["on"], out["destructive"]), (True, True, False))
            self.assertEqual(chip.calls, [["chip-tool", "onoff", "read", "on-off", "315", "1"]])
            self.assertEqual(chip.timeouts, [40.0])
            self.assertIs(self.state.data["bench"]["powered_12v"], True)
            plug, chip = self.make({"read": READ_FALSE})
            out = await self.dispatch(plug, "plug.read")
            self.assertEqual((out["ok"], out["on"]), (True, False))
            self.assertIs(self.state.data["bench"]["powered_12v"], False)
        run(go())

    def test_read_failure_and_unparseable_do_not_touch_state(self):
        async def go():
            for reply in (FAILURE, "nothing useful\n",
                          {"ok": False, "error": "timeout after 40.0s", "argv": []},
                          {"ok": False, "error": "FileNotFoundError: chip-tool", "argv": []}):
                plug, _ = self.make({"read": reply})
                out = await self.dispatch(plug, "plug.read")
                self.assertFalse(out["ok"], reply)
                self.assertIsNone(out["on"])
                self.assertTrue(out["error"])
            self.assertNotIn("bench", self.state.data)
            plug, _ = self.make({"read": FAILURE})
            self.assertIn("CHIP Error 0x00000032", (await plug.read())["error"])
            plug, _ = self.make({"read": {"ok": False, "error": "FileNotFoundError: x"}})
            self.assertIn("PIBENCH_CHIP_TOOL", (await plug.read())["error"])
        run(go())

    def test_on_needs_no_confirm(self):
        async def go():
            plug, chip = self.make()
            out = await self.dispatch(plug, "plug.on")
            self.assertEqual((out["ok"], out["on"]), (True, True))
            self.assertEqual(chip.calls, [["chip-tool", "onoff", "on", "315", "1"]])
            self.assertIs(self.state.data["bench"]["powered_12v"], True)
            plug, chip = self.make({"on": FAILURE})
            self.state.data.clear()
            out = await self.dispatch(plug, "plug.on")
            self.assertFalse(out["ok"])
            self.assertNotIn("bench", self.state.data)
        run(go())


class GateTests(PlugTestBase):
    def test_destructive_ops_refused_without_confirm_and_nothing_runs(self):
        async def go():
            plug, chip = self.make()
            for op in ("plug.off", "plug.toggle", "plug.cycle"):
                for req in ({}, {"confirm": "false"}, {"confirm": ""}, {"token": "  "},
                            {"delay": "5"}):
                    out = await self.dispatch(plug, op, req)
                    self.assertEqual((out["ok"], out["requires"], out["destructive"]),
                                     (False, "confirm", True), (op, req))
            self.assertEqual(chip.calls, [])
            self.assertNotIn("bench", self.state.data)
        run(go())

    def test_confirm_or_token_is_the_only_gate(self):
        async def go():
            plug, chip = self.make()
            out = await self.dispatch(plug, "plug.off", {"confirm": "true"})
            self.assertEqual((out["ok"], out["on"], out["destructive"]), (True, False, True))
            self.assertEqual(chip.calls, [["chip-tool", "onoff", "off", "315", "1"]])
            self.assertIs(self.state.data["bench"]["powered_12v"], False)
            out = await self.dispatch(plug, "plug.off", {"token": "abc"})
            self.assertTrue(out["ok"])
        run(go())

    def test_off_failure_leaves_state_alone(self):
        async def go():
            plug, _ = self.make({"off": FAILURE})
            out = await self.dispatch(plug, "plug.off", {"confirm": True})
            self.assertFalse(out["ok"])
            self.assertNotIn("bench", self.state.data)
        run(go())


class ToggleCycleTests(PlugTestBase):
    def test_toggle_then_read_reflects_result(self):
        async def go():
            plug, chip = self.make({"read": READ_FALSE})
            out = await self.dispatch(plug, "plug.toggle", {"confirm": "true"})
            self.assertEqual((out["ok"], out["on"]), (True, False))
            self.assertEqual(chip.calls, [["chip-tool", "onoff", "toggle", "315", "1"],
                                          ["chip-tool", "onoff", "read", "on-off", "315", "1"]])
            self.assertIs(self.state.data["bench"]["powered_12v"], False)
            # toggle ok but the read fails: honest unknown, state untouched
            self.state.data.clear()
            plug, chip = self.make({"read": FAILURE})
            out = await self.dispatch(plug, "plug.toggle", {"confirm": "true"})
            self.assertTrue(out["ok"])
            self.assertIsNone(out["on"])
            self.assertIn("unknown", out["note"])
            self.assertNotIn("bench", self.state.data)
            # toggle itself fails: no read
            plug, chip = self.make({"toggle": FAILURE})
            out = await self.dispatch(plug, "plug.toggle", {"confirm": "true"})
            self.assertFalse(out["ok"])
            self.assertEqual(len(chip.calls), 1)
        run(go())

    def test_cycle_off_delay_on_in_order(self):
        async def go():
            plug, chip = self.make()
            real_sleep = asyncio.sleep

            async def fake_sleep(d):
                chip.events.append(("sleep", d, self.state.data["bench"]["powered_12v"]))
                await real_sleep(0)
            with mock.patch.object(plug_mod.asyncio, "sleep", fake_sleep):
                out = await self.dispatch(plug, "plug.cycle", {"confirm": "true"})
                self.assertEqual(chip.events, ["off", ("sleep", 5.0, False), "on"])
                self.assertEqual(chip.calls, [["chip-tool", "onoff", "off", "315", "1"],
                                              ["chip-tool", "onoff", "on", "315", "1"]])
                self.assertEqual((out["ok"], out["on"], out["delay_s"]), (True, True, 5.0))
                self.assertEqual([(s["step"], s["ok"]) for s in out["steps"]],
                                 [("off", True), ("on", True)])
                self.assertIs(self.state.data["bench"]["powered_12v"], True)
                chip.events.clear()
                out = await self.dispatch(plug, "plug.cycle", {"confirm": "true", "delay": "12.5"})
                self.assertEqual(chip.events[1][:2], ("sleep", 12.5))
        run(go())

    def test_cycle_delay_bounds(self):
        async def go():
            plug, chip = self.make()
            for bad in ("0", "0.5", "61", "-3", "abc", "nan", "inf"):
                out = await self.dispatch(plug, "plug.cycle", {"confirm": "true", "delay": bad})
                self.assertTrue(out.get("refused"), bad)
            self.assertEqual(chip.calls, [])
        run(go())

    def test_cycle_failures(self):
        async def go():
            async def no_sleep(d):
                return None
            with mock.patch.object(plug_mod.asyncio, "sleep", no_sleep):
                plug, chip = self.make({"off": FAILURE})
                out = await self.dispatch(plug, "plug.cycle", {"confirm": "true"})
                self.assertFalse(out["ok"])
                self.assertEqual(chip.events, ["off"])              # never sends `on` blindly
                self.assertNotIn("bench", self.state.data)
                plug, chip = self.make({"on": FAILURE})
                out = await self.dispatch(plug, "plug.cycle", {"confirm": "true"})
                self.assertFalse(out["ok"])
                self.assertIs(out["on"], False)
                self.assertIn("12V is OFF", out["error"])
                self.assertIs(self.state.data["bench"]["powered_12v"], False)
        run(go())

    def test_commands_are_serialized(self):
        async def go():
            plug, chip = self.make()
            active = {"n": 0, "max": 0}
            inner = chip.__call__

            async def slow(argv, timeout=10.0):
                active["n"] += 1
                active["max"] = max(active["max"], active["n"])
                await asyncio.sleep(0.01)
                active["n"] -= 1
                return await inner(argv, timeout)
            plug._run = slow
            await asyncio.gather(plug.read(), plug.on(), plug.read())
            self.assertEqual(active["max"], 1)
        run(go())


class EnvTests(PlugTestBase):
    def test_binary_node_endpoint_storage_timeout_from_env(self):
        async def go():
            os.environ.update(PIBENCH_CHIP_TOOL="/opt/matter/bin/chip-tool",
                              PIBENCH_PLUG_NODE="4660", PIBENCH_PLUG_ENDPOINT="2",
                              PIBENCH_PLUG_TIMEOUT="55")
            plug, chip = self.make()
            await plug.read()
            await plug.on()
            await plug.off()
            await plug.toggle()
            self.assertEqual(chip.calls[:4], [
                ["/opt/matter/bin/chip-tool", "onoff", "read", "on-off", "4660", "2"],
                ["/opt/matter/bin/chip-tool", "onoff", "on", "4660", "2"],
                ["/opt/matter/bin/chip-tool", "onoff", "off", "4660", "2"],
                ["/opt/matter/bin/chip-tool", "onoff", "toggle", "4660", "2"]])
            self.assertEqual(set(chip.timeouts), {55.0})
            os.environ["PIBENCH_CHIP_STORAGE"] = "/var/lib/pibench/chip"
            await plug.on()
            self.assertEqual(chip.calls[-1][-2:], ["--storage-directory", "/var/lib/pibench/chip"])
        run(go())

    def test_bad_env_refused_without_running(self):
        async def go():
            for k, v in (("PIBENCH_PLUG_NODE", "315; reboot"), ("PIBENCH_PLUG_NODE", "0"),
                         ("PIBENCH_PLUG_ENDPOINT", "-1"), ("PIBENCH_PLUG_ENDPOINT", "x")):
                os.environ[k] = v
                plug, chip = self.make()
                for op, req in (("plug.read", {}), ("plug.on", {}),
                                ("plug.off", {"confirm": "true"}),
                                ("plug.cycle", {"confirm": "true"})):
                    out = await self.dispatch(plug, op, req)
                    self.assertTrue(out.get("refused"), (k, v, op))
                self.assertEqual(chip.calls, [])
                del os.environ[k]
        run(go())

    def test_registered(self):
        self.assertIsInstance(build_coordinators(FakeState())["plug"], PlugCoordinator)
        self.assertIn("chip-tool", PlugCoordinator(FakeState()).describe())


if __name__ == "__main__":
    unittest.main()
