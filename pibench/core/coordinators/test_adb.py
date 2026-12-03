"""Offline unit coverage for the adb coordinator and the adb.tcp.enable seam (no adb binary, no
USB, no T1, no hardware; every subprocess and the T1 status surface are mocked, and the relay's
upstream connector is a test seam -- no traffic ever leaves loopback).

Proves:
  * the daemon gate (Daemon._adb_tcp_enable) refuses when NOT energized and when the radio is not
    responding, in that order, and runs nothing until both hold -- no confirm is required (the op
    is non-destructive / reversible).
  * the coordinator refuses, running nothing, when there is no USB adb device in "device" state,
    and when there is no usable T1 VLAN-5 interface up with an allow-listed source address, each
    with a specific error.
  * a successful sequence runs `adb -s <serial> tcpip 9040`, settles, starts a source-bound
    loopback relay, then `adb connect 127.0.0.1:<relay port>` (NOT the radio directly), and
    reports all three steps.
  * a failed `tcpip` step does NOT start the relay or attempt the connect.
  * the idempotent case: a live transport already reaching the radio -> tcpip/relay/connect not run.
  * the relay binds its upstream socket to the selected allow-listed VLAN-5 source before
    connecting to the radio.

Run: python -m unittest pibench.core.coordinators.test_adb   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from pibench.core import daemon as daemon_mod
from pibench.core.coordinators import adb as adb_mod
from pibench.core.coordinators.adb import (ADB_TCP_ENDPOINT, ADB_TCP_PORT, RADIO_T1_ADDR,
                                           AdbCoordinator, _SourceBoundRelay)


def run(coro):
    return asyncio.run(coro)


class FakeState:
    def __init__(self):
        self.updates = []

    def update(self, section, **kw):
        self.updates.append((section, kw))


class FakeAdb:
    """Stands in for Coordinator._run: records every argv and returns scripted results keyed by the
    adb verb (devices / tcpip / connect). Never spawns a process."""

    def __init__(self, devices_stdout="List of devices attached\n", devices_ok=True,
                 tcpip=None, connect=None):
        self.devices_stdout = devices_stdout
        self.devices_ok = devices_ok
        self.tcpip = tcpip or {"ok": True, "rc": 0, "stdout": "restarting in TCP mode port: 9040\n",
                               "stderr": ""}
        # adb connect echoes back whatever endpoint it dialed; filled in from argv so the success
        # banner matches the ephemeral relay port the coordinator chose.
        self.connect = connect
        self.calls: list[list[str]] = []

    def ran(self, verb):
        return any(verb in c for c in self.calls)

    def connect_target(self):
        for c in self.calls:
            if "connect" in c:
                return c[c.index("connect") + 1]
        return None

    async def __call__(self, argv, timeout=10.0):
        self.calls.append(list(argv))
        if "devices" in argv:
            if not self.devices_ok:
                return {"ok": False, "rc": 1, "stdout": "", "stderr": "no permissions"}
            return {"ok": True, "rc": 0, "stdout": self.devices_stdout, "stderr": ""}
        if "tcpip" in argv:
            return dict(self.tcpip)
        if "connect" in argv:
            if self.connect is not None:
                return dict(self.connect)
            target = argv[argv.index("connect") + 1]
            return {"ok": True, "rc": 0, "stdout": f"connected to {target}\n", "stderr": ""}
        raise AssertionError(f"unexpected argv {argv}")


def t1_status(*, present=True, vlan5_up=True, vlan5_addrs=("192.168.1.104/24",), vlans=None):
    """A fake T1 coordinator whose handle('t1.status') returns a status dict shaped like the real
    one (vlans: [{name, vlan, operstate, addresses}])."""
    if vlans is None:
        vlans = []
        if vlan5_up is not None:
            vlans = [{"name": "end0.5", "vlan": 5,
                      "operstate": "UP" if vlan5_up else "DOWN",
                      "addresses": list(vlan5_addrs)}]

    class FakeT1:
        def __init__(self):
            self.calls = []

        async def handle(self, op, req=None):
            self.calls.append(op)
            if not present:
                return {"ok": False, "iface": "end0", "present": False, "vlans": []}
            return {"ok": True, "iface": "end0", "present": True, "vlans": vlans}

    return FakeT1()


def usb_line(serial="ZY223BENCH", state="device"):
    return f"{serial}             {state} usb:1-1.2 product:radio model:IHU device:csm\n"


# --------------------------------------------------------------------------------------------
# Coordinator-level: preconditions, success sequence (with relay), failed tcpip, idempotency.
# --------------------------------------------------------------------------------------------
class CoordinatorTests(unittest.TestCase):
    def _coord(self, fake_adb):
        c = AdbCoordinator(FakeState())
        c._run = fake_adb            # type: ignore[assignment]
        self.addCleanup(lambda: run(c.shutdown()))   # stop any relay the test leaves running
        return c

    def setUp(self):
        # Never actually sleep the adbd-restart settle window in tests.
        patcher = mock.patch.object(adb_mod.asyncio, "sleep",
                                    new=mock.AsyncMock(return_value=None))
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_no_usb_device_refuses_and_runs_nothing(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n")  # no devices
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status()))
        self.assertFalse(out["ok"])
        self.assertIn("USB adb device", out["error"])
        self.assertFalse(fake.ran("tcpip"))     # nothing switched
        self.assertFalse(fake.ran("connect"))
        self.assertIsNone(coord._relay)

    def test_unauthorized_usb_device_is_not_accepted(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line(state="unauthorized"))
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status()))
        self.assertFalse(out["ok"])
        self.assertIn("USB adb device", out["error"])
        self.assertFalse(fake.ran("tcpip"))

    def test_no_t1_vlan5_refuses_and_runs_nothing(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line())
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status(vlan5_up=None)))   # no vlan-5 subinterface at all
        self.assertFalse(out["ok"])
        self.assertIn("VLAN-5", out["error"])
        self.assertIn("t1.vlan.up", out["error"])
        self.assertFalse(fake.ran("tcpip"))
        self.assertFalse(fake.ran("connect"))

    def test_t1_vlan5_up_but_no_address_refuses(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line())
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status(vlan5_addrs=())))   # up but unaddressed
        self.assertFalse(out["ok"])
        self.assertIn("no IPv4 address", out["error"])
        self.assertFalse(fake.ran("tcpip"))

    def test_t1_vlan5_address_not_allowlisted_refuses(self):
        # end0.5 is up and addressed, but with an address NOT in the documented firewall allow-list:
        # a direct connect from it would be dropped, so the op refuses before running anything.
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line())
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status(vlan5_addrs=("192.168.1.50/24",))))
        self.assertFalse(out["ok"])
        self.assertIn("allow-list", out["error"])
        self.assertIn("192.168.1.50/24", out["error"])
        self.assertFalse(fake.ran("tcpip"))

    def test_t1_vlan5_down_refuses(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line())
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status(vlan5_up=False)))
        self.assertFalse(out["ok"])
        self.assertIn("not up", out["error"])
        self.assertFalse(fake.ran("tcpip"))

    def test_source_selected_from_allowlisted_address_among_several(self):
        # Mirrors the live bench: end0.5 carries .50, .101 and .104; only .104 is allow-listed, so
        # that is the source the relay must bind.
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line())
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status(
            vlan5_addrs=("192.168.1.50/24", "192.168.1.101/24", "192.168.1.104/24"))))
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["relay"]["source"], "192.168.1.104")

    def test_success_tcpip_relay_then_connect(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line(serial="ZY223BENCH"))
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status()))
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["endpoint"], ADB_TCP_ENDPOINT)       # logical radio endpoint
        self.assertEqual(out["usb_serial"], "ZY223BENCH")
        names = [s["step"] for s in out["steps"]]
        self.assertEqual(names, ["tcpip", "relay", "connect"])
        self.assertTrue(all(s["ok"] for s in out["steps"]))
        # tcpip bound to the USB serial on port 9040.
        self.assertIn([coord.adb, "-s", "ZY223BENCH", "tcpip", str(ADB_TCP_PORT)], fake.calls)
        # relay step: loopback listener, bound source, radio target.
        relay_step = out["steps"][1]
        self.assertTrue(relay_step["listen"].startswith("127.0.0.1:"))
        self.assertEqual(relay_step["source"], "192.168.1.104")
        self.assertEqual(relay_step["target"], ADB_TCP_ENDPOINT)
        # connect dials the LOCAL relay, not the radio directly.
        self.assertEqual(fake.connect_target(), out["adb_serial"])
        self.assertTrue(out["adb_serial"].startswith("127.0.0.1:"))
        self.assertNotEqual(fake.connect_target(), ADB_TCP_ENDPOINT)
        self.assertTrue(coord._relay is not None and coord._relay.running)  # left up for the session
        self.sleep.assert_awaited()          # the adbd-restart settle window was honored

    def test_failed_tcpip_does_not_start_relay_or_connect(self):
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line(),
                       tcpip={"ok": False, "rc": 1, "stdout": "", "stderr": "error: no devices"})
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status()))
        self.assertFalse(out["ok"])
        self.assertEqual([s["step"] for s in out["steps"]], ["tcpip"])
        self.assertFalse(fake.ran("connect"))    # connect never attempted
        self.assertIsNone(coord._relay)          # relay never started

    def test_connect_failure_banner_stops_relay(self):
        # adb connect can exit 0 while printing "unable to connect"; that is not success, and the
        # relay must not be leaked.
        fake = FakeAdb(devices_stdout="List of devices attached\n" + usb_line(),
                       connect={"ok": True, "rc": 0, "stdout": "unable to connect\n", "stderr": ""})
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status()))
        self.assertFalse(out["ok"])
        self.assertEqual([s["step"] for s in out["steps"]], ["tcpip", "relay", "connect"])
        self.assertFalse(out["steps"][2]["ok"])
        self.assertIsNone(coord._relay)          # stopped after the failed connect

    def test_idempotent_already_connected_direct(self):
        # A live network transport straight to the radio already present (e.g. established out of
        # band): tcpip/relay/connect are not re-run.
        fake = FakeAdb(devices_stdout=(
            "List of devices attached\n"
            + usb_line()
            + f"{ADB_TCP_ENDPOINT}     device product:radio model:IHU device:csm\n"))
        coord = self._coord(fake)
        out = run(coord.tcp_enable(t1_status()))
        self.assertTrue(out["ok"])
        self.assertTrue(out["already_connected"])
        self.assertEqual(out["adb_serial"], ADB_TCP_ENDPOINT)
        self.assertFalse(fake.ran("tcpip"))      # not re-run
        self.assertFalse(fake.ran("connect"))

    def test_adb_devices_still_reports_transport(self):
        fake = FakeAdb(devices_stdout=(
            "List of devices attached\n"
            + usb_line(serial="ZY223BENCH")
            + f"{ADB_TCP_ENDPOINT}     device product:radio\n"))
        coord = self._coord(fake)
        out = run(coord.handle("adb.devices"))
        self.assertTrue(out["ok"])
        self.assertEqual(out["count"], 2)
        transports = {d["serial"]: d["transport"] for d in out["devices"]}
        self.assertEqual(transports["ZY223BENCH"], "usb")
        self.assertEqual(transports[ADB_TCP_ENDPOINT], "network")


# --------------------------------------------------------------------------------------------
# Relay: the upstream socket is bound to the selected source before connecting to the radio.
# --------------------------------------------------------------------------------------------
class RelayTests(unittest.TestCase):
    def test_upstream_bound_to_selected_source(self):
        class FakeWriter:
            def __init__(self):
                self.closed = False

            def write(self, data):
                pass

            async def drain(self):
                pass

            def close(self):
                self.closed = True

        class RecordingConnector:
            def __init__(self):
                self.calls = []

            async def __call__(self, *, host, port, local_addr):
                self.calls.append({"host": host, "port": port, "local_addr": local_addr})
                reader = asyncio.StreamReader()
                reader.feed_eof()          # upstream has no data; the relay's pipe ends at once
                return reader, FakeWriter()

        async def go():
            conn = RecordingConnector()
            relay = _SourceBoundRelay("192.168.1.104", RADIO_T1_ADDR, ADB_TCP_PORT, connector=conn)
            await relay.start()
            try:
                _, w = await asyncio.open_connection("127.0.0.1", relay.port)
                w.close()                  # trigger the handler, then let it drain to EOF
                for _ in range(20):
                    await asyncio.sleep(0)
                    if conn.calls:
                        break
            finally:
                await relay.stop()
            return conn

        conn = run(go())
        self.assertEqual(len(conn.calls), 1)
        call = conn.calls[0]
        self.assertEqual(call["local_addr"], ("192.168.1.104", 0))     # bound to the chosen source
        self.assertEqual((call["host"], call["port"]), (RADIO_T1_ADDR, ADB_TCP_PORT))


# --------------------------------------------------------------------------------------------
# Daemon gate: energized + radio-responding, in order; no confirm. Mirrors test_elk's gate tests.
# --------------------------------------------------------------------------------------------
class DaemonGateTests(unittest.TestCase):
    """The energized + radio-responding gate lives in Daemon._adb_tcp_enable; drive it with a bound
    method and fakes, exactly like the factory.reset / elk.enter gate tests."""

    def _daemon(self, *, energized, responding=True, result=None):
        calls = {}

        class FakeAdbCoord:
            async def tcp_enable(self, t1):
                calls["tcp_enable_t1"] = t1
                return result or {"ok": True, "endpoint": ADB_TCP_ENDPOINT, "steps": []}

        t1_marker = object()
        d = SimpleNamespace(
            state=FakeState(),
            coordinators={"adb": FakeAdbCoord(), "t1": t1_marker},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized),
        )
        return d, calls, t1_marker

    def test_refused_when_not_energized(self):
        d, calls, _ = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._adb_tcp_enable(d, {}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("tcp_enable_t1", calls)      # coordinator never reached

    def test_refused_when_radio_not_responding(self):
        d, calls, _ = self._daemon(energized=True, responding=False)
        out = run(daemon_mod.Daemon._adb_tcp_enable(d, {}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("tcp_enable_t1", calls)      # nothing run

    def test_runs_when_gated_no_confirm_required(self):
        d, calls, t1_marker = self._daemon(energized=True, responding=True)
        out = run(daemon_mod.Daemon._adb_tcp_enable(d, {}))   # no confirm token at all
        self.assertTrue(out["ok"])
        self.assertIs(calls["tcp_enable_t1"], t1_marker)      # T1 coordinator handed in for the check
        self.assertNotIn("requires", out)


if __name__ == "__main__":
    unittest.main()
