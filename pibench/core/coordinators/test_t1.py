"""Offline unit coverage for the T1 coordinator (no network / hardware; every subprocess mocked).

Proves:
  * t1.status parses the parent + its 802.1Q subinterfaces from `ip -d -j link` / `ip -j addr`.
  * t1.vlan.up builds the exact `ip link add ... type vlan id` / `ip addr add` argv, is idempotent
    (existing subif skipped, EEXIST tolerated), and takes its address only from args / env.
  * t1.vlan.down / remove build the exact argv and never act on a foreign interface.
  * the interface guard refuses everything but the T1 parent and its own .<vlan> subifs.
  * t1.capture.start builds the dumpcap argv (bounded auto-stop, filter as ONE argv element, no
    shell), reports permission failures with the fix, and stop/status track the process.

Run: python -m unittest pibench.core.coordinators.test_t1   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pibench.core.coordinators import t1 as t1_mod
from pibench.core.coordinators.t1 import T1Coordinator, T1Refused, _guard_iface

BENCH_ADDR = "192.0.2.50/24"     # RFC 5737 documentation address: not a real bench address


class FakeState:
    def __init__(self):
        self.updates = []

    def update(self, section, **kw):
        self.updates.append((section, kw))


def link(name, flags=("BROADCAST", "MULTICAST", "UP", "LOWER_UP"), operstate="UP",
         mac="02:00:00:00:00:01", parent=None, vlan=None, kind=None):
    d = {"ifname": name, "flags": list(flags), "operstate": operstate, "address": mac,
         "mtu": 1500}
    if parent:
        d["link"] = parent
    if kind or vlan is not None:
        d["linkinfo"] = {"info_kind": kind or "vlan",
                         "info_data": {"protocol": "802.1Q", "id": vlan}}
    return d


class FakeIp:
    """Stands in for Coordinator._run: records every argv and emulates just enough of `ip`."""

    def __init__(self, links=None, addrs=None, fail=None):
        self.links = {l["ifname"]: l for l in (links or [])}
        self.addrs = dict(addrs or {})
        self.fail = dict(fail or {})        # argv-prefix tuple -> stderr
        self.calls: list[list[str]] = []

    @property
    def mutations(self):
        return [c for c in self.calls if "-j" not in c and "-br" not in c]

    async def __call__(self, argv, timeout=10.0):
        self.calls.append(list(argv))
        assert argv[0] == "ip", argv
        for prefix, err in self.fail.items():
            if tuple(argv[:len(prefix)]) == prefix:
                return {"ok": False, "rc": 2, "stdout": "", "stderr": err}
        if argv[:5] == ["ip", "-d", "-j", "link", "show"]:
            if len(argv) == 5:
                return self._ok(json.dumps(list(self.links.values())))
            name = argv[6]
            if name not in self.links:
                return {"ok": False, "rc": 1, "stdout": "",
                        "stderr": f'Device "{name}" does not exist.'}
            return self._ok(json.dumps([self.links[name]]))
        if argv[:4] == ["ip", "-j", "addr", "show"]:
            return self._ok(json.dumps([
                {"ifname": n, "addr_info": [{"local": a.split("/")[0],
                                             "prefixlen": int(a.split("/")[1])} for a in al]}
                for n, al in self.addrs.items()]))
        if argv[:3] == ["ip", "link", "add"]:
            name, vid = argv[argv.index("name") + 1], int(argv[-1])
            self.links[name] = link(name, flags=("BROADCAST", "MULTICAST"), operstate="DOWN",
                                    parent=argv[argv.index("link", 2) + 1], vlan=vid)
            return self._ok()
        if argv[:4] == ["ip", "link", "set", "dev"]:
            l = self.links[argv[4]]
            if argv[5] == "up":
                l["flags"], l["operstate"] = ["BROADCAST", "MULTICAST", "UP", "LOWER_UP"], "UP"
            elif argv[5] == "down":
                l["flags"], l["operstate"] = ["BROADCAST", "MULTICAST"], "DOWN"
            return self._ok()
        if argv[:4] == ["ip", "link", "delete", "dev"]:
            del self.links[argv[4]]
            return self._ok()
        if argv[:3] == ["ip", "addr", "add"]:
            self.addrs.setdefault(argv[5], []).append(argv[3])
            return self._ok()
        raise AssertionError(f"unexpected ip invocation: {argv}")

    @staticmethod
    def _ok(out=""):
        return {"ok": True, "rc": 0, "stdout": out, "stderr": ""}


class FakeProc:
    """A dumpcap stand-in: emits `lines`, then stays alive until signalled (or exits at once)."""

    def __init__(self, pid=4242, lines=(), exit_rc=None, summary=None):
        self.pid = pid
        self.returncode = None
        self.signals: list[int] = []
        self.killed = False
        self._q: asyncio.Queue = asyncio.Queue()
        self._done = asyncio.Event()
        self._summary = summary or []
        self.stdout = self
        for l in lines:
            self._q.put_nowait((l + "\n").encode())
        if exit_rc is not None:
            self._finish(exit_rc)

    def _finish(self, rc):
        if self.returncode is None:
            for l in self._summary:
                self._q.put_nowait((l + "\n").encode())
            self.returncode = rc
            self._q.put_nowait(b"")
            self._done.set()

    async def readline(self):
        return await self._q.get()

    def send_signal(self, sig):
        self.signals.append(sig)
        self._finish(0)

    def kill(self):
        self.killed = True
        self._finish(-9)

    async def wait(self):
        await self._done.wait()
        return self.returncode


def run(coro):
    return asyncio.run(coro)


class T1TestBase(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("PIBENCH_")]:
            del os.environ[k]
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["PIBENCH_T1_CAPTURE_DIR"] = self.tmp.name
        os.environ["PIBENCH_DUMPCAP"] = "/usr/bin/dumpcap"
        p = mock.patch.object(t1_mod, "T1_IFACE", "end0")
        p.start()
        self.addCleanup(p.stop)
        self.state = FakeState()
        self.t1 = T1Coordinator(self.state)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.clear()
        os.environ.update(self._env)

    def use_ip(self, **kw) -> FakeIp:
        ip = FakeIp(**kw)
        self.t1._run = ip
        return ip

    def use_spawn(self, proc=None, exc=None):
        seen = {"argv": [], "procs": []}

        async def fake_spawn(argv):
            seen["argv"].append(list(argv))
            if exc is not None:
                raise exc
            p = proc if proc is not None and not seen["procs"] else FakeProc(pid=5000 + len(seen["procs"]))
            seen["procs"].append(p)
            return p

        self.t1._spawn = fake_spawn
        return seen


class StatusTests(T1TestBase):
    def test_status_parses_parent_and_vlan_subifs(self):
        ip = self.use_ip(
            links=[link("lo", mac="00:00:00:00:00:00"), link("can0"),
                   link("end0", mac="02:aa:bb:cc:dd:ee"),
                   link("end0.5", parent="end0", vlan=5),
                   link("end0.4", parent="end0", vlan=4, operstate="DOWN",
                        flags=("BROADCAST", "MULTICAST")),
                   link("other0.5", parent="other0", vlan=5),          # a vlan on another NIC
                   link("br0", kind="bridge")],
            addrs={"end0.5": [BENCH_ADDR], "can0": []})
        out = run(self.t1.handle("t1.status"))
        self.assertTrue(out["ok"])
        self.assertEqual((out["iface"], out["operstate"], out["carrier"], out["mac"]),
                         ("end0", "UP", True, "02:aa:bb:cc:dd:ee"))
        self.assertEqual(out["addresses"], [])                         # parent: no IP by design
        self.assertEqual([(v["name"], v["vlan"], v["link"], v["addresses"]) for v in out["vlans"]],
                         [("end0.4", 4, "DOWN", []), ("end0.5", 5, "UP", [BENCH_ADDR])])
        self.assertIn(("radio", {"t1_link": "UP"}), self.state.updates)
        self.assertEqual(ip.calls, [["ip", "-d", "-j", "link", "show"],
                                    ["ip", "-j", "addr", "show"]])     # read-only

    def test_status_absent_interface_and_no_json_fallback(self):
        self.use_ip(links=[link("lo")])
        out = run(self.t1.handle("t1.status"))
        self.assertFalse(out["ok"])
        self.assertFalse(out["present"])

        async def old_ip(argv, timeout=10.0):
            if "-j" in argv:
                return {"ok": False, "rc": 255, "stdout": "", "stderr": 'Option "-j" is unknown'}
            self.assertEqual(argv, ["ip", "-br", "link", "show", "dev", "end0"])
            return {"ok": True, "rc": 0, "stdout": "end0  UP  02:aa:bb:cc:dd:ee <UP>\n",
                    "stderr": ""}
        self.t1._run = old_ip
        out = run(self.t1.handle("t1.status"))
        self.assertTrue(out["ok"] and out["up"])
        self.assertIsNone(out["vlans"])


class VlanTests(T1TestBase):
    def test_vlan_up_creates_with_exact_argv_and_assigns_addr(self):
        ip = self.use_ip(links=[link("end0")])
        out = run(self.t1.handle("t1.vlan.up", {"id": "5", "addr": BENCH_ADDR}))
        self.assertTrue(out["ok"], out)
        self.assertEqual(ip.mutations, [
            ["ip", "link", "add", "link", "end0", "name", "end0.5", "type", "vlan", "id", "5"],
            ["ip", "link", "set", "dev", "end0.5", "addrgenmode", "none"],
            ["ip", "link", "set", "dev", "end0.5", "up"],
            ["ip", "addr", "add", BENCH_ADDR, "dev", "end0.5"]])
        self.assertTrue(out["created"])
        self.assertEqual((out["iface"], out["vlan"], out["addr"]), ("end0.5", 5, BENCH_ADDR))
        self.assertEqual((out["state"]["vlan"], out["state"]["link"], out["state"]["addresses"]),
                         (5, "UP", [BENCH_ADDR]))

    def test_vlan_up_without_addr_assigns_nothing_and_env_default(self):
        ip = self.use_ip(links=[link("end0")])
        out = run(self.t1.handle("t1.vlan.up", {"vlan": 4}))
        self.assertTrue(out["ok"])
        self.assertIsNone(out["addr"])
        self.assertFalse(any(c[:3] == ["ip", "addr", "add"] for c in ip.calls))
        os.environ["PIBENCH_T1_VLAN5_ADDR"] = BENCH_ADDR
        out = run(self.t1.handle("t1.vlan.up", {"vlan": 5}))
        self.assertIn(["ip", "addr", "add", BENCH_ADDR, "dev", "end0.5"], ip.calls)

    def test_vlan_up_is_idempotent(self):
        ip = self.use_ip(links=[link("end0"), link("end0.5", parent="end0", vlan=5)],
                         fail={("ip", "addr", "add"): "RTNETLINK answers: File exists"})
        out = run(self.t1.handle("t1.vlan.up", {"vlan": 5, "addr": BENCH_ADDR}))
        self.assertTrue(out["ok"], out)
        self.assertFalse(out["created"])
        self.assertFalse(any(c[:3] == ["ip", "link", "add"] for c in ip.calls))   # already there
        self.assertTrue(out["steps"][-1]["already"])                               # EEXIST ok

    def test_vlan_up_tolerates_link_add_race_eexist(self):
        ip = self.use_ip(links=[link("end0")],
                         fail={("ip", "link", "add"): "RTNETLINK answers: File exists"})
        orig = ip.__call__

        async def racy(argv, timeout=10.0):
            r = await orig(argv, timeout)
            if argv[:3] == ["ip", "link", "add"]:
                ip.links["end0.5"] = link("end0.5", parent="end0", vlan=5)
            return r
        self.t1._run = racy
        out = run(self.t1.handle("t1.vlan.up", {"vlan": 5}))
        self.assertTrue(out["ok"], out)
        self.assertFalse(out["created"])

    def test_vlan_up_fails_closed_when_ipv6_quiet_cannot_be_set(self):
        ip = self.use_ip(links=[link("end0")],
                         fail={("ip", "link", "set", "dev", "end0.5", "addrgenmode"): "nope"})
        out = run(self.t1.handle("t1.vlan.up", {"vlan": 5, "addr": BENCH_ADDR}))
        self.assertFalse(out["ok"])
        self.assertNotIn(["ip", "link", "set", "dev", "end0.5", "up"], ip.calls)
        self.assertFalse(any(c[:3] == ["ip", "addr", "add"] for c in ip.calls))

    def test_vlan_up_bad_args_refused_before_any_command(self):
        ip = self.use_ip(links=[link("end0")])
        for req in ({}, {"id": "0"}, {"id": "4095"}, {"id": "5; reboot"}, {"id": "abc"},
                    {"vlan": 5, "addr": "192.0.2.50"},              # no prefix
                    {"vlan": 5, "addr": "192.0.2.0/24"},            # network address
                    {"vlan": 5, "addr": "192.0.2.255/24"},          # broadcast
                    {"vlan": 5, "addr": "192.0.2.50/24 dev can0"},
                    {"vlan": 5, "addr": "$(reboot)"}):
            out = run(self.t1.handle("t1.vlan.up", req))
            self.assertFalse(out["ok"], req)
            self.assertTrue(out.get("refused"), req)
        self.assertEqual(ip.calls, [])

    def test_vlan_up_refuses_foreign_device_with_that_name(self):
        ip = self.use_ip(links=[link("end0"), link("end0.5", kind="bridge")])
        out = run(self.t1.handle("t1.vlan.up", {"vlan": 5, "addr": BENCH_ADDR}))
        self.assertFalse(out["ok"])
        self.assertEqual(ip.mutations, [])

    def test_vlan_down_and_remove(self):
        ip = self.use_ip(links=[link("end0"), link("end0.5", parent="end0", vlan=5)])
        out = run(self.t1.handle("t1.vlan.down", {"vlan": 5}))
        self.assertTrue(out["ok"] and out["present"] and not out["removed"])
        self.assertEqual(ip.mutations, [["ip", "link", "set", "dev", "end0.5", "down"]])
        ip.calls.clear()
        out = run(self.t1.handle("t1.vlan.down", {"id": "5", "remove": "true"}))
        self.assertTrue(out["ok"] and out["removed"])
        self.assertEqual(ip.mutations, [["ip", "link", "set", "dev", "end0.5", "down"],
                                        ["ip", "link", "delete", "dev", "end0.5"]])
        self.assertIn("end0", ip.links)                           # the parent is never touched
        ip.calls.clear()
        out = run(self.t1.handle("t1.vlan.down", {"vlan": 5, "remove": True}))   # already gone
        self.assertTrue(out["ok"])
        self.assertEqual(ip.mutations, [])

    def test_vlan_down_never_touches_a_non_vlan_or_other_parent(self):
        ip = self.use_ip(links=[link("end0"), link("end0.5", parent="other0", vlan=5)])
        out = run(self.t1.handle("t1.vlan.down", {"vlan": 5, "remove": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(ip.mutations, [])

    def test_no_mutation_ever_names_the_parent_or_another_iface(self):
        ip = self.use_ip(links=[link("end0"), link("can0"), link("wlan0")])
        run(self.t1.handle("t1.vlan.up", {"vlan": 5, "addr": BENCH_ADDR}))
        run(self.t1.handle("t1.vlan.down", {"vlan": 5, "remove": True}))
        for c in ip.mutations:
            target = c[c.index("name") + 1] if "name" in c else c[c.index("dev") + 1]
            self.assertEqual(target, "end0.5", c)


class EnvelopeIdTests(T1TestBase):
    """ctl.py and the web client send {"id": 1, "op": ...}: that numeric envelope id must never
    be read as a capture id or a VLAN id (the live `no capture '1'` bug)."""

    def test_capture_status_without_id_lists_all_despite_envelope_id(self):
        async def go():
            seen = self.use_spawn()
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                a = await self.t1.handle("t1.capture.start", {"id": 1, "seconds": 5})
                b = await self.t1.handle("t1.capture.start", {"id": 1, "vlan": "5", "seconds": 5})
            seen["procs"][0]._summary = ["Packets captured: 7"]
            seen["procs"][0]._finish(0)
            await asyncio.sleep(0.01)
            st = await self.t1.handle("t1.capture.status", {"id": 1, "op": "t1.capture.status"})
            self.assertTrue(st["ok"], st)
            self.assertEqual([c["id"] for c in st["captures"]], [a["id"], b["id"]])
            self.assertEqual([c["state"] for c in st["captures"]], ["finished", "running"])
            for c in st["captures"]:
                for k in ("id", "state", "out", "packets", "size_bytes", "duration_s", "rc"):
                    self.assertIn(k, c)
            self.assertEqual((st["captures"][0]["packets"], st["captures"][0]["rc"]), (7, 0))
            self.assertEqual(st["running"], 1)
            # one capture by id: the ctl string form and the unambiguous capture= form
            for req in ({"id": b["id"]}, {"id": 1, "capture": b["id"]}):
                one = await self.t1.handle("t1.capture.status", req)
                self.assertEqual([c["id"] for c in one["captures"]], [b["id"]])
            self.assertFalse((await self.t1.handle("t1.capture.status", {"id": "t1c99"}))["ok"])
            # a bare stop is still refused (the envelope id is not a target) and stops nothing
            self.assertTrue((await self.t1.handle("t1.capture.stop", {"id": 1})).get("refused"))
            self.assertEqual(seen["procs"][1].signals, [])
            stop = await self.t1.handle("t1.capture.stop", {"id": 1, "capture": b["id"]})
            self.assertEqual(stop["stopped"][0]["state"], "stopped")
        run(go())

    def test_empty_status_lists_nothing(self):
        st = run(self.t1.handle("t1.capture.status", {"id": 1}))
        self.assertEqual((st["ok"], st["captures"], st["running"]), (True, [], 0))

    def test_vlan_ops_never_take_the_envelope_id_as_vlan_1(self):
        ip = self.use_ip(links=[link("end0")])
        for op in ("t1.vlan.up", "t1.vlan.down"):
            out = run(self.t1.handle(op, {"id": 1, "op": op}))
            self.assertTrue(out.get("refused"), op)
        self.assertEqual(ip.calls, [])
        out = run(self.t1.handle("t1.vlan.up", {"id": 1, "vlan": "5"}))
        self.assertEqual(out["iface"], "end0.5")


class GuardTests(T1TestBase):
    def test_guard_accepts_only_parent_and_its_subifs(self):
        self.assertEqual(_guard_iface("end0"), "end0")
        self.assertEqual(_guard_iface("end0.5"), "end0.5")
        self.assertEqual(_guard_iface("end0.4094"), "end0.4094")
        for bad in ("can0", "wlan0", "eth0", "usb0", "lo", "any", "end1", "end0.0", "end0.4095",
                    "end0.05", "end0.5.4", "end0.x", "end0 -i can0", "can0.5", "", "end0.５",
                    "-i", "end0;reboot", "../end0"):
            with self.assertRaises(T1Refused, msg=bad):
                _guard_iface(bad)

    def test_parent_env_cannot_point_at_non_t1_devices(self):
        for bad in ("can0", "vcan0", "wlan0", "wlp1s0", "lo", "usb0", "enx0011223344ff",
                    "br0", "end0.5", "end0 x", ""):
            with mock.patch.object(t1_mod, "T1_IFACE", bad):
                ip = self.use_ip(links=[link("end0")])
                for op, req in (("t1.status", {}), ("t1.vlan.up", {"vlan": 5}),
                                ("t1.vlan.down", {"vlan": 5}), ("t1.capture.start", {})):
                    out = run(self.t1.handle(op, req))
                    self.assertTrue(out.get("refused"), (bad, op))
                self.assertEqual(ip.calls, [], bad)

    def test_capture_refuses_non_t1_iface_without_spawning(self):
        seen = self.use_spawn()
        for bad in ("can0", "wlan0", "eth0", "any", "end0.5 -i can0"):
            out = run(self.t1.handle("t1.capture.start", {"iface": bad, "seconds": 1}))
            self.assertTrue(out.get("refused"), bad)
        out = run(self.t1.handle("t1.capture.start", {"iface": "end0", "vlan": 5}))
        self.assertTrue(out.get("refused"))
        self.assertEqual(seen["argv"], [])


class CaptureTests(T1TestBase):
    def test_start_default_argv_bounded_and_out_under_capture_dir(self):
        async def go():
            seen = self.use_spawn()
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                out = await self.t1.handle("t1.capture.start", {})
            argv = seen["argv"][0]
            self.assertTrue(out["ok"], out)
            self.assertEqual(argv[:8], ["/usr/bin/dumpcap", "-i", "end0", "-F", "pcap",
                                        "-B", "16", "-q"])
            self.assertEqual(argv[8], "-w")
            self.assertEqual(argv[9], out["out"])
            self.assertEqual(Path(out["out"]).parent, Path(self.tmp.name))
            self.assertTrue(Path(out["out"]).name.startswith("t1-end0-"))
            self.assertTrue(out["out"].endswith(f"-{out['id']}.pcap"))
            self.assertEqual(argv[10:], ["-a", f"duration:{t1_mod.DEFAULT_CAPTURE_S}"])
            self.assertEqual((out["pid"], out["state"], out["iface"]), (5000, "running", "end0"))
            await self.t1.shutdown()
        run(go())

    def test_start_vlan_seconds_maxpkts_filter_exact_argv(self):
        async def go():
            seen = self.use_spawn()
            out_path = str(Path(self.tmp.name) / "x.pcap")
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                out = await self.t1.handle("t1.capture.start", {
                    "vlan": "5", "seconds": "30", "maxpkts": "1000",
                    "filter": "arp or (udp port 319 and not host 192.0.2.1)", "out": out_path})
            self.assertTrue(out["ok"], out)
            self.assertEqual(seen["argv"][0], [
                "/usr/bin/dumpcap", "-i", "end0.5", "-F", "pcap", "-B", "16", "-q",
                "-w", out_path, "-a", "duration:30", "-c", "1000",
                "-f", "arp or (udp port 319 and not host 192.0.2.1)"])
            self.assertEqual(out["bounds"], {"seconds": 30, "maxpkts": 1000})
            await self.t1.shutdown()
        run(go())

    def test_unbounded_only_when_asked(self):
        async def go():
            seen = self.use_spawn()
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                await self.t1.handle("t1.capture.start", {"unbounded": "true"})
            self.assertNotIn("-a", seen["argv"][0])
            self.assertNotIn("-c", seen["argv"][0])
            await self.t1.shutdown()
        run(go())

    def test_filter_cannot_inject(self):
        async def go():
            seen = self.use_spawn()
            for evil in ("arp; reboot", "arp && rm -rf /x", "arp | sh", "$(reboot)", "`reboot`",
                         "arp' -w /etc/x '", 'arp" -i can0 "', "arp\n-i can0", "arp\x00",
                         "arp > /x", "a" * 600, "arp\\"):
                out = await self.t1.handle("t1.capture.start", {"filter": evil, "seconds": 1})
                # '|', '&', '>' are legal BPF operators: such a string is accepted ONLY as one
                # inert argv element (checked below); everything else is refused outright.
                if out.get("ok"):
                    argv = seen["argv"][-1]
                    self.assertEqual(argv[argv.index("-f") + 1], evil)
                    self.assertEqual(argv.count("-i"), 1)
                    self.assertEqual(argv.count("-w"), 1)
                    self.assertEqual(argv[-2], "-f")          # the filter is the LAST element
                else:
                    self.assertTrue(out.get("refused"), evil)
            refused = {"arp; reboot", "$(reboot)", "`reboot`", "arp' -w /etc/x '",
                       'arp" -i can0 "', "arp\n-i can0", "arp\x00", "a" * 600, "arp\\"}
            spawned_filters = {a[a.index("-f") + 1] for a in seen["argv"]}
            self.assertFalse(refused & spawned_filters)
            # a filter that merely LOOKS like options stays one argv element after -f
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                out = await self.t1.handle("t1.capture.start",
                                           {"filter": "-i can0 -w /x", "seconds": 1})
            argv = seen["argv"][-1]
            self.assertEqual(argv[-2:], ["-f", "-i can0 -w /x"])
            self.assertEqual(argv[2], "end0")
            await self.t1.shutdown()
        with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
            run(go())

    def test_spawn_uses_exec_not_shell(self):
        async def go():
            with mock.patch("asyncio.create_subprocess_exec") as ex, \
                    mock.patch("asyncio.create_subprocess_shell") as sh:
                ex.return_value = FakeProc()
                async def aexec(*a, **kw):
                    aexec.args, aexec.kw = a, kw
                    return ex.return_value
                ex.side_effect = aexec
                await self.t1._spawn(["/usr/bin/dumpcap", "-i", "end0", "-f", "arp | sh"])
                self.assertEqual(aexec.args, ("/usr/bin/dumpcap", "-i", "end0", "-f", "arp | sh"))
                self.assertTrue(aexec.kw["start_new_session"])
                sh.assert_not_called()
        run(go())

    def test_bad_bounds_and_out_refused(self):
        seen = self.use_spawn()
        existing = Path(self.tmp.name) / "have.pcap"
        existing.write_bytes(b"")
        for req in ({"seconds": "0"}, {"seconds": "-5"}, {"seconds": "1e9"}, {"maxpkts": "0"},
                    {"seconds": str(t1_mod.MAX_CAPTURE_S + 1)}, {"vlan": "9999"},
                    {"out": "relative.pcap"}, {"out": "/nonexistent-dir-xyz/a.pcap"},
                    {"out": str(Path(self.tmp.name) / ".." / "a.pcap")},
                    {"out": str(Path(self.tmp.name) / "a.txt")}, {"out": str(existing)}):
            out = run(self.t1.handle("t1.capture.start", req))
            self.assertTrue(out.get("refused"), req)
        self.assertEqual(seen["argv"], [])

    def test_stop_status_track_the_process(self):
        async def go():
            proc = FakeProc(pid=777, lines=["Capturing on 'end0'", "File: x.pcap"], summary=[
                "Packets captured: 42",
                "Packets received/dropped on interface 'end0': 42/3 (pcap:0/dumpcap:0/flushed:3/"
                "ps_ifdrop:0) (93.3%)"])
            self.use_spawn(proc=proc)
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                out = await self.t1.handle("t1.capture.start", {"seconds": 60})
            cid = out["id"]
            Path(out["out"]).write_bytes(b"\0" * 1234)        # what dumpcap would have written
            st = await self.t1.handle("t1.capture.status", {})
            self.assertEqual((st["running"], len(st["captures"])), (1, 1))
            c = st["captures"][0]
            self.assertEqual((c["id"], c["pid"], c["state"], c["size_bytes"], c["packets"]),
                             (cid, 777, "running", 1234, None))
            self.assertEqual(st["capture_dir"], self.tmp.name)
            self.assertEqual((await self.t1.handle("t1.status") or {}).get("ok"), False)  # no ip here
            stop = await self.t1.handle("t1.capture.stop", {"id": cid})
            self.assertTrue(stop["ok"])
            self.assertEqual(proc.signals, [signal.SIGINT])
            self.assertFalse(proc.killed)
            s = stop["stopped"][0]
            self.assertEqual((s["state"], s["rc"], s["packets"], s["dropped"], s["size_bytes"]),
                             ("stopped", 0, 42, 3, 1234))
            self.assertGreaterEqual(s["duration_s"], 0)
            st = await self.t1.handle("t1.capture.status", {"id": cid})
            self.assertEqual((st["running"], st["captures"][0]["state"]), (0, "stopped"))
            # stopping again is a no-op; unknown ids and a bare stop are errors
            self.assertTrue((await self.t1.handle("t1.capture.stop", {"id": cid}))["ok"])
            self.assertEqual(proc.signals, [signal.SIGINT])
            self.assertFalse((await self.t1.handle("t1.capture.stop", {"id": "nope"}))["ok"])
            self.assertTrue((await self.t1.handle("t1.capture.stop", {})).get("refused"))
        self.t1._run = FakeIp(links=[])
        run(go())

    def test_auto_stop_finishes_and_stop_all(self):
        async def go():
            seen = self.use_spawn()
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                a = await self.t1.handle("t1.capture.start", {"maxpkts": 5})
                b = await self.t1.handle("t1.capture.start", {"vlan": 5, "seconds": 5})
                c = await self.t1.handle("t1.capture.start", {"vlan": 4, "seconds": 5})
            self.assertEqual(len({a["id"], b["id"], c["id"]}), 3)
            self.assertEqual(len({a["out"], b["out"], c["out"]}), 3)
            seen["procs"][0]._summary = ["Packets captured: 5"]
            seen["procs"][0]._finish(0)                        # dumpcap hit -c on its own
            await asyncio.sleep(0.01)
            st = await self.t1.handle("t1.capture.status", {})
            by = {x["id"]: x for x in st["captures"]}
            self.assertEqual((by[a["id"]]["state"], by[a["id"]]["packets"]), ("finished", 5))
            self.assertEqual(st["running"], 2)
            stop = await self.t1.handle("t1.capture.stop", {"all": "true"})
            self.assertEqual({s["id"] for s in stop["stopped"]}, {b["id"], c["id"]})
            self.assertEqual(seen["procs"][0].signals, [])     # the finished one is not signalled
            self.assertEqual((await self.t1.handle("t1.capture.status", {}))["running"], 0)
        run(go())

    def test_hung_dumpcap_is_killed(self):
        async def go():
            proc = FakeProc()
            proc.send_signal = lambda sig: proc.signals.append(sig)   # ignores SIGINT
            self.use_spawn(proc=proc)
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01), \
                    mock.patch.object(t1_mod, "STOP_WAIT_S", 0.05):
                out = await self.t1.handle("t1.capture.start", {"seconds": 5})
                stop = await self.t1._stop_one(self.t1.captures[out["id"]], wait=0.05)
            self.assertTrue(proc.killed)
            self.assertEqual(stop["state"], "killed")
        run(go())

    def test_concurrency_cap(self):
        async def go():
            self.use_spawn()
            with mock.patch.object(t1_mod, "START_GRACE_S", 0.01):
                for _ in range(t1_mod.MAX_RUNNING):
                    self.assertTrue((await self.t1.handle("t1.capture.start", {"seconds": 5}))["ok"])
                out = await self.t1.handle("t1.capture.start", {"seconds": 5})
            self.assertTrue(out.get("refused"))
            await self.t1.shutdown()
            self.assertEqual((await self.t1.handle("t1.capture.status", {}))["running"], 0)
        run(go())

    def test_permission_failures_name_the_fix(self):
        # 1) the binary is not executable by the daemon user (root:wireshark 0750)
        self.use_spawn(exc=PermissionError(13, "Permission denied"))
        out = run(self.t1.handle("t1.capture.start", {"seconds": 5}))
        self.assertFalse(out["ok"])
        self.assertTrue(out["permission"])
        self.assertIn("wireshark", out["error"])
        self.assertIn("setcap", out["error"])
        self.assertNotIn("sudo -n", out["error"])
        # 2) it runs but may not open the interface
        proc = FakeProc(exit_rc=2, lines=[
            "dumpcap: The capture session could not be initiated on interface 'end0' "
            "(You don't have permission to capture on that device)."])
        self.use_spawn(proc=proc)
        out = run(self.t1.handle("t1.capture.start", {"seconds": 5}))
        self.assertFalse(out["ok"])
        self.assertTrue(out["permission"])
        self.assertIn("usermod -aG wireshark", out["error"])
        self.assertEqual(out["rc"], 2)
        # 3) not installed
        self.use_spawn(exc=FileNotFoundError(2, "No such file"))
        out = run(self.t1.handle("t1.capture.start", {"seconds": 5}))
        self.assertFalse(out["ok"])
        self.assertFalse(out.get("permission"))
        self.assertIn("installed", out["error"])
        # 4) a non-permission early failure (bad filter) is reported as itself
        self.use_spawn(proc=FakeProc(exit_rc=2, lines=["dumpcap: Invalid capture filter \"x\""]))
        out = run(self.t1.handle("t1.capture.start", {"seconds": 5, "filter": "x"}))
        self.assertFalse(out["ok"])
        self.assertFalse(out["permission"])
        self.assertIn("Invalid capture filter", out["error"])


class DaemonRoutingTests(unittest.TestCase):
    def test_daemon_routes_t1_ops_with_args(self):
        from types import SimpleNamespace
        from pibench.core import daemon as daemon_mod
        seen = []

        class Rec:
            async def handle(self, op, req=None):
                seen.append((op, req))
                return {"ok": True}

        d = SimpleNamespace(manager=object(), coordinators={"t1": Rec()})
        for op in ("t1.status", "t1.vlan.up", "t1.vlan.down", "t1.capture.start",
                   "t1.capture.stop", "t1.capture.status"):
            req = {"op": op, "id": "5"}
            self.assertEqual(run(daemon_mod.Daemon.dispatch(d, op, req)), {"ok": True})
            self.assertEqual(seen[-1], (op, req))

    def test_unknown_op(self):
        out = run(T1Coordinator(FakeState()).handle("t1.nope", {}))
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
