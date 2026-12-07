"""Offline unit coverage for the calibration write seam (no CAN / hardware; subprocess mocked).

Proves:
  * cal.write is REFUSED without a confirm token, when not energized, when the radio is not
    responding, and when the package_dir is missing or does not load (daemon gate, in that order).
  * with all satisfied, the coordinator acquires THEN releases the exclusive lease -- even when the
    subprocess errors or raises -- and constructs the correct `package --no-lock` argv, with
    `--modified` ONLY when the loaded package is modified and NOT when it is genuine.
  * cal.test / cal.verify route, are non-destructive, and are also lease-wrapped.
  * cal.preview is non-destructive, takes NO bus/lease, and classifies real containers genuine vs
    modified via the proven cw5.load_container + the pinned stock SHA.
  * a cal.write success does NOT deenergize / stop the keepalive (the SoC is not rebooted).

Run: python -m unittest pibench.core.coordinators.test_calibration   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import contextlib
import gzip
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pibench.core import daemon as daemon_mod
from pibench.core.coordinators import calibration as cal_mod
from pibench.core.coordinators.calibration import CalCoordinator

REAL_BENCH_CAN = str(Path(cal_mod.__file__).resolve().parents[3] / "tools" / "bench" / "bench_can")


class FakeState:
    def __init__(self):
        self.updates = []
        self.data = {}

    def set(self, section, value):
        self.updates.append((section, dict(value)))
        self.data[section] = dict(value)

    def update(self, section, **kw):
        self.updates.append((section, kw))
        self.data[section] = {**self.data.get(section, {}), **kw}


class FakeManager:
    """Just enough CanBusManager surface for the seam: an exclusive lease CM that records
    acquire/release ordering and radio_responding()."""

    def __init__(self, responding=True):
        self.events = []        # ("acquire"|"release", holder)
        self.held = 0
        self.max_held = 0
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
        return True

    def radio_responding(self, *a, **kw):
        return self._responding

    def event_names(self):
        return [e[0] for e in self.events]

    def acquired_then_released(self):
        names = [e[0] for e in self.events]
        return names.count("acquire") == 1 and names.count("release") == 1 and self.held == 0


def run(coro):
    return asyncio.run(coro)


def _csm(payload: bytes, slot: int = 0x02) -> bytes:
    """A minimal valid CSM container (cw5.load_container checks b'CSM\\x00' at [6:10]); the routing
    slot lives in the header at offset 3 (data[3]), the same byte discover_containers reads."""
    return bytes([0x00, 0x00, 0x00, slot, 0x00, 0x00]) + b"CSM\x00" + payload


def _write_container(pdir: Path, name: str, inner: bytes) -> str:
    """Write a gzip-wrapped CSM container under `name` (the filename is only a label; routing is by
    the header slot inside `inner`); return the inner SHA-256."""
    (pdir / name).write_bytes(gzip.compress(inner))
    return hashlib.sha256(inner).hexdigest()


class CoordinatorSeamTests(unittest.TestCase):
    def setUp(self):
        self.state = FakeState()
        self.mgr = FakeManager()
        self.cal = CalCoordinator(self.state, manager=self.mgr)
        # Hermetic argv (no real repo path / interpreter resolution) for the subprocess tests.
        self._env = dict(os.environ)
        os.environ["PIBENCH_BENCH_CAN_DIR"] = "/opt/pibench/tools/bench/bench_can"
        os.environ["PIBENCH_CAL_PYTHON"] = "/opt/pibench/venv/bin/python"
        os.environ.pop("PIBENCH_HARNESS_PROFILE", None)
        os.environ.pop("PIBENCH_ELK_PYTHON", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    # ----- cal.test / cal.verify (lease-wrapped, non-destructive) -----------------------
    def test_test_argv_and_lease_nondestructive(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"], seen["cwd"], seen["env"] = argv, cwd, env
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True, "mode": "test613"}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        out = run(self.cal.test("can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], False)
        self.assertEqual(seen["argv"][0], "/opt/pibench/venv/bin/python")
        self.assertTrue(seen["argv"][1].endswith("calibration_write_can0.py"))
        self.assertIn("test613", seen["argv"])
        self.assertIn("--no-lock", seen["argv"])
        self.assertNotIn("--modified", seen["argv"])
        self.assertEqual(seen["env"]["PIBENCH_CORE_OWNS_CAN"], "1")
        self.assertEqual(seen["cwd"], "/opt/pibench/tools/bench/bench_can")
        self.assertTrue(self.mgr.acquired_then_released())
        self.assertEqual(self.mgr.max_held, 1)

    def test_verify_argv_and_lease(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"] = argv
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        out = run(self.cal.verify("/pkg", slots=["02", "0a"], iface="can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], False)
        self.assertIn("verify", seen["argv"])
        self.assertIn("--no-lock", seen["argv"])
        self.assertIn("--package-dir", seen["argv"])
        self.assertEqual(seen["argv"][seen["argv"].index("--package-dir") + 1], "/pkg")
        self.assertIn("--only", seen["argv"])
        self.assertEqual(seen["argv"][seen["argv"].index("--only") + 1], "02,0A")
        self.assertNotIn("--modified", seen["argv"])
        self.assertTrue(self.mgr.acquired_then_released())

    # ----- cal.write argv: --modified ONLY when the package is modified -----------------
    def test_write_genuine_has_no_modified_flag(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"] = argv
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True, "results": []}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        self.cal._classify = lambda package_dir, only=None: {
            "ok": True, "genuine": True, "write_path": cal_mod.GENUINE_PATH,
            "slots": ["02"], "modified_slots": [], "members": [], "error": None}
        out = run(self.cal.write("/pkg", slots=["02"]))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], True)
        self.assertEqual(out["write_path"], cal_mod.GENUINE_PATH)
        self.assertIn("package", seen["argv"])
        self.assertNotIn("--modified", seen["argv"])   # genuine: NO override
        self.assertNotIn("vip_override", out)
        self.assertTrue(self.mgr.acquired_then_released())

    def test_write_modified_passes_modified_flag(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"] = argv
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True, "results": []}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        self.cal._classify = lambda package_dir, only=None: {
            "ok": True, "genuine": False, "write_path": cal_mod.MODIFIED_PATH,
            "slots": ["02"], "modified_slots": ["02"], "members": [], "error": None}
        out = run(self.cal.write("/pkg", slots=["02"]))
        self.assertTrue(out["ok"])
        self.assertIn("--modified", seen["argv"])      # modified: VIP ASAM XCP RAM-write path
        self.assertEqual(out["write_path"], cal_mod.MODIFIED_PATH)
        self.assertIs(out["vip_override"], True)
        self.assertIn("XCP RAM-write path", out["note"])

    # ----- cal.erase (RID 0249): destructive, lease-wrapped, no package ------------------
    def test_erase_argv_and_lease_destructive(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"] = argv
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True, "routine": "clearAllOverrides (RID 0249)",
                               "note": "boots to NoCalibration(0xE)"}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        out = run(self.cal.erase("can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], True)
        self.assertIn("erase", seen["argv"])
        self.assertIn("--no-lock", seen["argv"])
        self.assertNotIn("--modified", seen["argv"])
        self.assertIn("clearAllOverrides", out["routine"])
        self.assertTrue(self.mgr.acquired_then_released())
        self.assertTrue(self.mgr.acquired_then_released())

    def test_lease_released_even_when_subprocess_errors(self):
        async def failing_exec(argv, cwd, env, timeout, out_path):
            return {"ok": False, "rc": 1, "argv": argv, "result": None,
                    "error": "boom", "stdout": "", "stderr": "boom"}

        self.cal._exec_tool = failing_exec
        self.cal._classify = lambda package_dir, only=None: {
            "ok": True, "genuine": True, "write_path": cal_mod.GENUINE_PATH,
            "slots": ["02"], "modified_slots": [], "members": [], "error": None}
        out = run(self.cal.write("/pkg"))
        self.assertFalse(out["ok"])
        self.assertTrue(self.mgr.acquired_then_released())   # released despite the failure

    def test_lease_released_even_when_subprocess_raises(self):
        async def raising_exec(argv, cwd, env, timeout, out_path):
            raise RuntimeError("subprocess blew up")

        self.cal._exec_tool = raising_exec
        self.cal._classify = lambda package_dir, only=None: {
            "ok": True, "genuine": True, "write_path": cal_mod.GENUINE_PATH,
            "slots": ["02"], "modified_slots": [], "members": [], "error": None}
        with self.assertRaises(RuntimeError):
            run(self.cal.write("/pkg"))
        self.assertTrue(self.mgr.acquired_then_released())   # the async CM still released

    def test_no_manager_takes_no_bus(self):
        cal = CalCoordinator(self.state, manager=None)
        cal._classify = lambda package_dir, only=None: {
            "ok": True, "genuine": True, "write_path": cal_mod.GENUINE_PATH,
            "slots": ["02"], "modified_slots": [], "members": [], "error": None}
        out = run(cal.write("/pkg"))
        self.assertFalse(out["ok"])
        self.assertIs(out["leased"], False)

    # ----- cal.preview: non-destructive classification, NO bus, real loader ------------
    def test_preview_genuine_no_bus(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN   # so cw5.load_container is importable
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            part, _sha = "87863250", None  # slot 02's part
            inner = _csm(b"stock-payload-02")
            real_sha = _write_container(pdir, part, inner)
            # Pin the stock SHA to our crafted container's real hash -> genuine.
            self._patch_stock("02", part, real_sha)
            out = run(self.cal.preview(str(pdir), slots=["02"]))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], False)
        self.assertIs(out["leased"], False)
        self.assertTrue(out["genuine"])
        self.assertEqual(out["slots"], ["02"])
        self.assertEqual(out["modified_slots"], [])
        self.assertEqual(self.mgr.events, [])          # NO lease / no bus
        self.assertIn("genuine/stock", out["note"])

    def test_preview_modified_no_bus(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            part = "87863250"
            _write_container(pdir, part, _csm(b"EDITED-custom-payload"))
            # Pin a DIFFERENT stock SHA -> the crafted container does not match -> modified.
            self._patch_stock("02", part, "00" * 32)
            out = run(self.cal.preview(str(pdir), slots=["02"]))
        self.assertTrue(out["ok"])
        self.assertFalse(out["genuine"])
        self.assertEqual(out["modified_slots"], ["02"])
        self.assertEqual(out["write_path"], cal_mod.MODIFIED_PATH)
        self.assertEqual(self.mgr.events, [])
        self.assertIn("0x613/0x614", out["note"])

    def test_preview_missing_dir(self):
        out = run(self.cal.preview("/no/such/package/dir"))
        self.assertFalse(out["ok"])
        self.assertIs(out["exists"], False)
        self.assertEqual(self.mgr.events, [])

    # ----- header routing: the slot comes from data[3], NOT the filename ----------------
    def test_preview_routes_by_header_not_filename(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            inner = _csm(b"stock-payload-05", slot=0x05)   # header says slot 05
            real_sha = _write_container(pdir, "ARBITRARY_NAME.bin", inner)  # filename is NOT the part#
            self._patch_stock("05", "87846416", real_sha)
            out = run(self.cal.preview(str(pdir), slots=["05"]))
        self.assertTrue(out["ok"])                       # found despite the non-part-number filename
        self.assertEqual(out["slots"], ["05"])
        self.assertTrue(out["genuine"])
        member = next(m for m in out["members"] if m["slot"] == "05")
        self.assertEqual(member["file"], "ARBITRARY_NAME.bin")

    def test_preview_skips_non_container_file(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            real_sha = _write_container(pdir, "cal_02", _csm(b"p02", slot=0x02))
            (pdir / "README.txt").write_bytes(b"not a container")   # must be skipped, not routed
            self._patch_stock("02", "87863250", real_sha)
            out = run(self.cal.preview(str(pdir), slots=["02"]))
        self.assertTrue(out["ok"])
        self.assertEqual(out["slots"], ["02"])
        self.assertIn("README.txt", [s["name"] for s in out["skipped"]])

    def test_preview_duplicate_header_slot_refused(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            _write_container(pdir, "a.bin", _csm(b"one", slot=0x02))
            _write_container(pdir, "b.bin", _csm(b"two", slot=0x02))   # same header slot -> ambiguous
            out = run(self.cal.preview(str(pdir)))
        self.assertFalse(out["ok"])
        self.assertIn("header slot 02", out["error"])
        self.assertEqual(self.mgr.events, [])

    # ----- individual file writes: a single container, no full package needed ----------
    def test_preview_single_file_no_package(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "just_one_cal"       # a lone file, not in a package dir of 14
            inner = _csm(b"only-slot-0d", slot=0x0D)
            f.write_bytes(gzip.compress(inner))
            self._patch_stock("0D", "87846384", hashlib.sha256(inner).hexdigest())
            out = run(self.cal.preview(container=str(f)))
        self.assertTrue(out["ok"])                 # one file is enough
        self.assertEqual(out["slots"], ["0D"])
        self.assertTrue(out["genuine"])
        self.assertEqual(out["container"], str(f))
        self.assertEqual(self.mgr.events, [])      # still no bus/lease

    def test_single_file_write_argv_stages_and_leases(self):
        os.environ["PIBENCH_BENCH_CAN_DIR"] = REAL_BENCH_CAN
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"] = argv
            seen["pkg"] = argv[argv.index("--package-dir") + 1]
            seen["staged"] = sorted(p.name for p in Path(seen["pkg"]).iterdir())  # temp dir alive
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True, "results": []}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "custom_one.bin"
            f.write_bytes(gzip.compress(_csm(b"edited-0d", slot=0x0D)))
            self._patch_stock("0D", "87846384", "00" * 32)   # mismatch -> modified -> --modified
            out = run(self.cal.write(container=str(f)))
        self.assertTrue(out["ok"])
        self.assertIn("package", seen["argv"])
        self.assertIn("--modified", seen["argv"])            # single custom file routes override
        self.assertEqual(seen["staged"], ["custom_one.bin"]) # exactly the one file was staged
        self.assertNotEqual(seen["pkg"], str(f.parent))      # a private temp dir, not the source dir
        self.assertIs(out["vip_override"], True)
        self.assertEqual(out["container"], str(f))
        self.assertTrue(self.mgr.acquired_then_released())

    def _patch_stock(self, slot, part, sha):
        orig = dict(cal_mod.STOCK_SLOT_SHA)
        cal_mod.STOCK_SLOT_SHA[slot] = (part, sha)
        self.addCleanup(lambda: (cal_mod.STOCK_SLOT_SHA.clear(),
                                 cal_mod.STOCK_SLOT_SHA.update(orig)))

    # ----- factory.reset (RID 0x0247): lease-wrapped subprocess, --confirm gates destructive -----
    def test_factory_reset_argv_has_confirm_and_leases(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"], seen["cwd"], seen["env"] = argv, cwd, env
            return {"ok": True, "rc": 0, "argv": argv,
                    "result": {"ok": True, "steps": [{"step": "31 01 02 47", "ok": True,
                                                      "response": "71010247"}],
                               "note": "owner must visually confirm the wipe"},
                    "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        out = run(self.cal.factory_reset("can0"))
        self.assertTrue(out["ok"])                       # genuine 71 01 02 47 -> ok
        self.assertIs(out["destructive"], True)
        self.assertTrue(seen["argv"][1].endswith("factory_reset_can0.py"))
        self.assertIn("--confirm", seen["argv"])          # destructive run sends --confirm
        self.assertIn("--no-lock", seen["argv"])
        self.assertEqual(seen["env"]["PIBENCH_CORE_OWNS_CAN"], "1")
        self.assertEqual(out["steps"][0]["response"], "71010247")
        self.assertTrue(self.mgr.acquired_then_released())
        self.assertEqual(self.mgr.max_held, 1)

    def test_factory_reset_test_never_sends_confirm(self):
        seen = {}

        async def fake_exec(argv, cwd, env, timeout, out_path):
            seen["argv"] = argv
            # the script's dry run: session+security opened, destructive step deliberately skipped.
            return {"ok": False, "rc": 1, "argv": argv,
                    "result": {"ok": False, "dry_run": True,
                               "error": "--confirm not given; ... 31 01 02 47 was NOT sent",
                               "steps": [{"step": "27 02", "ok": True, "response": "6702"}]},
                    "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        out = run(self.cal.factory_reset_test("can0"))
        self.assertTrue(out["ok"])                        # dry run reached SecurityAccess -> ok
        self.assertIs(out["destructive"], False)
        self.assertIs(out["dry_run"], True)
        self.assertNotIn("--confirm", seen["argv"])       # NEVER sends --confirm
        self.assertTrue(seen["argv"][1].endswith("factory_reset_can0.py"))
        self.assertEqual(out["steps"][0]["response"], "6702")
        self.assertTrue(self.mgr.acquired_then_released())

    def test_factory_reset_failed_response_is_not_ok(self):
        async def fake_exec(argv, cwd, env, timeout, out_path):
            # RID 0247 rejected (e.g. 7F 31 22 conditionsNotCorrect): result ok False, rc 1.
            return {"ok": False, "rc": 1, "argv": argv,
                    "result": {"ok": False, "error": "RID 0247 start rejected: 7F3122",
                               "steps": []}, "stdout": "", "stderr": ""}

        self.cal._exec_tool = fake_exec
        out = run(self.cal.factory_reset("can0"))
        self.assertFalse(out["ok"])                       # no genuine 71 01 02 47 -> not ok
        self.assertIn("rejected", out["error"])
        self.assertTrue(self.mgr.acquired_then_released())  # lease released despite the failure

    def test_factory_reset_no_manager_takes_no_bus(self):
        cal = CalCoordinator(self.state, manager=None)
        out = run(cal.factory_reset("can0"))
        self.assertFalse(out["ok"])
        self.assertIs(out["leased"], False)


class EcuResetSeamTests(unittest.TestCase):
    """The in-core UDS ECUReset seam (socket/exchange mocked): lease discipline + the exact
    ported 10 03 -> 11 01 to ECU 0x80 sequence and addressing."""

    def setUp(self):
        self.state = FakeState()
        self.mgr = FakeManager()
        self.cal = CalCoordinator(self.state, manager=self.mgr)

    def test_reset_success_stops_keepalive_under_lease(self):
        self.cal._reset_hard = lambda iface: {"ok": True, "steps": {}, "transport": "t"}
        out = run(self.cal.reset("can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], True)
        # the keepalive is stopped INSIDE the lease, before release, so no stray 0x53B can resume
        # and re-assert the SoC hold before the daemon deenergizes (mirrors elk.enter).
        self.assertEqual(self.mgr.event_names(), ["acquire", "stop_keepalive", "release"])
        self.assertIs(out["keepalive_stopped_under_lease"], True)
        self.assertTrue(self.mgr.acquired_then_released())

    def test_reset_failure_does_not_stop_keepalive(self):
        self.cal._reset_hard = lambda iface: {
            "ok": False, "steps": {}, "error": "extended session (10 03) refused; ECUReset not sent"}
        out = run(self.cal.reset("can0"))
        self.assertFalse(out["ok"])
        self.assertIn("refused", out["error"])
        # a failed reset must NOT stop the keepalive (it resumes on lease release)
        self.assertEqual(self.mgr.event_names(), ["acquire", "release"])
        self.assertNotIn("keepalive_stopped_under_lease", out)
        self.assertTrue(self.mgr.acquired_then_released())

    def test_reset_lease_released_when_exchange_raises(self):
        def boom(iface):
            raise RuntimeError("socket blew up")

        self.cal._reset_hard = boom
        with self.assertRaises(RuntimeError):
            run(self.cal.reset("can0"))
        self.assertTrue(self.mgr.acquired_then_released())

    def test_reset_no_manager_takes_no_bus(self):
        cal = CalCoordinator(self.state, manager=None)
        out = run(cal.reset("can0"))
        self.assertFalse(out["ok"])
        self.assertIs(out["leased"], False)

    def test_sequence_order_and_addressing(self):
        """ecu_reset_hard sends 10 03 FIRST, then 11 01, over a socket whose arbitration IDs are
        the ported GMLAN extended 29-bit pair (ECU 0x80). Abort before 11 01 if 10 03 is refused."""
        sent = []

        class FakeSock:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def send(self, frame): sent.append(frame)
            def settimeout(self, t): pass

        # A fake exchange that records the UDS payloads and returns positive responses.
        calls = []

        def fake_exchange(s, payload, timeout_s=1.0):
            calls.append(payload)
            return {"ok": True, "response_hex": (payload.hex(" ").upper())}

        orig_open, orig_exch = cal_mod._ecu_open, cal_mod._ecu_exchange
        cal_mod._ecu_open = lambda iface: FakeSock()
        cal_mod._ecu_exchange = fake_exchange
        try:
            r = cal_mod.ecu_reset_hard("can0")
        finally:
            cal_mod._ecu_open, cal_mod._ecu_exchange = orig_open, orig_exch
        self.assertTrue(r["ok"])
        self.assertEqual(calls, [b"\x10\x03", b"\x11\x01"])      # 10 03 THEN 11 01
        self.assertEqual(cal_mod.ECU_REQ_ID, 0x14DA80F1)        # tester 0xF1 -> ECU 0x80
        self.assertEqual(cal_mod.ECU_RESP_ID, 0x14DAF180)

    def test_extended_session_refused_aborts_before_reset(self):
        calls = []

        class FakeSock:
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_exchange(s, payload, timeout_s=1.0):
            calls.append(payload)
            # 10 03 is refused (7F 10 7F): the reset must NOT be sent.
            return {"ok": False, "nrc": "7F", "nrc_name": "serviceNotSupportedInActiveSession"}

        orig_open, orig_exch = cal_mod._ecu_open, cal_mod._ecu_exchange
        cal_mod._ecu_open = lambda iface: FakeSock()
        cal_mod._ecu_exchange = fake_exchange
        try:
            r = cal_mod.ecu_reset_hard("can0")
        finally:
            cal_mod._ecu_open, cal_mod._ecu_exchange = orig_open, orig_exch
        self.assertFalse(r["ok"])
        self.assertEqual(calls, [b"\x10\x03"])                   # 11 01 never sent
        self.assertIn("NOT sent", r["error"])


class DaemonGateTests(unittest.TestCase):
    """The confirm + energized + radio-responding + loadable-package gate lives in
    Daemon._cal_write; drive it with the bound method."""

    def _daemon(self, *, energized, responding=True, preview=None, write_result=None,
                recovery_result=None):
        calls = {}

        class FakeCal:
            async def preview(self, package_dir, slots=None, container=None):
                calls["preview_dir"] = package_dir
                calls["preview_container"] = container
                return preview or {"ok": True, "genuine": True, "write_path": "genuine",
                                   "slots": ["02"], "modified_slots": [], "note": "ok"}

            async def write(self, package_dir, slots=None, container=None, on_progress=None):
                calls["write_dir"] = package_dir
                calls["write_slots"] = slots
                calls["write_container"] = container
                if on_progress is not None:
                    on_progress({"total": 1, "done": 1, "current": None, "slots": {}})
                return write_result or {"ok": True, "destructive": True, "write_path": "genuine"}

        async def fake_deenergize():
            calls["deenergized"] = True
            return {"ok": True, "stopped": {"keepalive": True}}

        async def fake_recovery(trigger):
            calls.setdefault("recovery", []).append(trigger)
            return dict(recovery_result or {"ok": True, "trigger": trigger,
                                            "final": "recovered on the first attempt"})

        return SimpleNamespace(
            args=SimpleNamespace(iface="can0"),
            state=FakeState(),
            coordinators={"cal": FakeCal()},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized, deenergize=fake_deenergize),
            _vip_reset_recovery=fake_recovery,
        ), calls

    MODIFIED_PREVIEW = {"ok": True, "genuine": False, "write_path": cal_mod.MODIFIED_PATH,
                        "slots": ["02"], "modified_slots": ["02"], "note": "modified"}

    def test_refused_without_confirm(self):
        d, calls = self._daemon(energized=True)
        out = run(daemon_mod.Daemon._cal_write(d, {"package_dir": "/pkg"}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "confirm")
        self.assertNotIn("write_dir", calls)        # subprocess never reached
        self.assertNotIn("preview_dir", calls)

    def test_refused_when_not_energized(self):
        d, calls = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("write_dir", calls)

    def test_refused_when_radio_not_responding(self):
        d, calls = self._daemon(energized=True, responding=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("write_dir", calls)

    def test_refused_when_package_does_not_load(self):
        d, calls = self._daemon(energized=True,
                                preview={"ok": False, "error": "package_dir does not exist"})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/bad"}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "package")
        self.assertIn("preview_dir", calls)          # preview ran (the load check) ...
        self.assertNotIn("write_dir", calls)         # ... but the write never did

    def test_confirmed_energized_responding_loadable_runs_and_stays_energized(self):
        d, calls = self._daemon(energized=True,
                                write_result={"ok": True, "destructive": True,
                                              "write_path": "genuine", "slots": ["02"]})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": "true", "package_dir": "/pkg",
                                                   "slots": "02"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["write_dir"], "/pkg")
        self.assertEqual(calls["write_slots"], ["02"])
        self.assertNotIn("deenergized", calls)       # the gate itself never deenergizes
        self.assertIn("preview", out)                # resolved path surfaced in the reply

    # ----- VIP-reset recovery trigger: ok AND modified (0x613/0x614) path only ----------------
    def test_modified_ok_write_runs_vip_reset_recovery_once(self):
        d, calls = self._daemon(energized=True, preview=self.MODIFIED_PREVIEW,
                                write_result={"ok": True, "destructive": True,
                                              "write_path": cal_mod.MODIFIED_PATH})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["recovery"], ["cal.write (modified)"])
        self.assertTrue(out["recovery"]["ok"])
        self.assertIn("vip_ipc_ghs 2.5", out["recovery_note"])

    def test_genuine_ok_write_does_not_run_recovery_and_says_so(self):
        d, calls = self._daemon(energized=True,
                                write_result={"ok": True, "destructive": True,
                                              "write_path": "genuine"})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertTrue(out["ok"])
        self.assertNotIn("recovery", calls)
        self.assertIsNone(out["recovery"])
        self.assertIn("no auto-recovery ran", out["recovery_note"])

    def test_failed_modified_write_does_not_run_recovery(self):
        d, calls = self._daemon(energized=True, preview=self.MODIFIED_PREVIEW,
                                write_result={"ok": False, "destructive": True,
                                              "error": "verify mismatch"})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertFalse(out["ok"])
        self.assertNotIn("recovery", calls)
        self.assertNotIn("recovery", out)

    def test_refused_modified_write_does_not_run_recovery(self):
        for kw, req in (({"energized": True}, {"package_dir": "/pkg"}),             # no confirm
                        ({"energized": False}, {"confirm": True, "package_dir": "/pkg"}),
                        ({"energized": True, "responding": False},
                         {"confirm": True, "package_dir": "/pkg"})):
            d, calls = self._daemon(preview=self.MODIFIED_PREVIEW, **kw)
            out = run(daemon_mod.Daemon._cal_write(d, req))
            self.assertFalse(out["ok"])
            self.assertNotIn("recovery", calls)

    def test_failed_recovery_is_non_fatal_to_the_write(self):
        d, calls = self._daemon(
            energized=True, preview=self.MODIFIED_PREVIEW,
            write_result={"ok": True, "destructive": True},
            recovery_result={"ok": False, "final": "FAILED: attempt 2 failed at stage 'radio'"})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertTrue(out["ok"])                   # the write's own result is untouched
        self.assertFalse(out["recovery"]["ok"])
        self.assertIn("NOT recovered", out["recovery_note"])

    def test_confirm_token_must_match_preview_digest(self):
        # A token is a confirm bypass bound to cal.preview's digest, not a free pass: a mismatched
        # (e.g. stale, or copy-pasted from a different package) token is refused for "confirm" ...
        d, calls = self._daemon(energized=True, write_result={"ok": False})
        out = run(daemon_mod.Daemon._cal_write(d, {"token": "abc", "package_dir": "/pkg"}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "confirm")
        self.assertNotIn("write_dir", calls)          # ... and the write never runs
        # ... while a token that DOES equal the digest cal.preview just reported is accepted.
        d2, calls2 = self._daemon(
            energized=True,
            preview={"ok": True, "genuine": True, "write_path": "genuine", "slots": ["02"],
                    "modified_slots": [], "note": "ok", "digest": "sha-of-pkg"},
            write_result={"ok": False})
        out2 = run(daemon_mod.Daemon._cal_write(d2, {"token": "sha-of-pkg", "package_dir": "/pkg"}))
        self.assertNotEqual(out2.get("requires"), "confirm")
        self.assertIn("write_dir", calls2)            # token accepted past the confirm gate

    def test_single_file_threads_container_through_gate(self):
        d, calls = self._daemon(energized=True,
                                write_result={"ok": True, "destructive": True, "slots": ["0D"]})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": "true", "file": "/cals/87846384"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["write_container"], "/cals/87846384")   # file= -> container
        self.assertEqual(calls["preview_container"], "/cals/87846384")
        self.assertIsNone(calls["write_dir"])                          # no package_dir needed


class DaemonEcuResetGateTests(unittest.TestCase):
    """The confirm + energized + radio-responding gate and the post-reset deenergize live in
    Daemon._ecu_reset; drive it with the bound method."""

    def _daemon(self, *, energized, responding=True, reset_result=None):
        calls = {}

        class FakeCal:
            async def reset(self, iface):
                calls["reset_iface"] = iface
                return reset_result or {"ok": False}

        async def fake_deenergize():
            calls["deenergized"] = True
            return {"ok": True, "stopped": {"keepalive": True, "power_mode": None}}

        return SimpleNamespace(
            args=SimpleNamespace(iface="can0"),
            state=FakeState(),
            coordinators={"cal": FakeCal()},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized, deenergize=fake_deenergize),
        ), calls

    def test_refused_without_confirm(self):
        d, calls = self._daemon(energized=True)
        out = run(daemon_mod.Daemon._ecu_reset(d, {}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "confirm")
        self.assertNotIn("reset_iface", calls)       # nothing sent
        self.assertNotIn("deenergized", calls)

    def test_refused_when_not_energized(self):
        d, calls = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._ecu_reset(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("reset_iface", calls)

    def test_refused_when_radio_not_responding(self):
        d, calls = self._daemon(energized=True, responding=False)
        out = run(daemon_mod.Daemon._ecu_reset(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("reset_iface", calls)

    def test_confirmed_success_deenergizes_and_withholds_keepalive(self):
        d, calls = self._daemon(energized=True,
                                reset_result={"ok": True, "destructive": True, "reset": {"ok": True}})
        out = run(daemon_mod.Daemon._ecu_reset(d, {"confirm": "true", "iface": "can0"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["reset_iface"], "can0")
        self.assertTrue(calls["deenergized"])                 # keepalive withheld via deenergize
        self.assertIn("energized->idle", out["lifecycle"]["transition"])
        self.assertIn("BRR_RESET_REASON_VIP_SOFTWARE", out["note"])
        self.assertIn(("radio", {"mode": None, "responding": False}), d.state.updates)

    def test_failed_reset_does_not_deenergize(self):
        d, calls = self._daemon(energized=True,
                                reset_result={"ok": False, "error": "extended session refused"})
        out = run(daemon_mod.Daemon._ecu_reset(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertNotIn("deenergized", calls)                # no lifecycle change on failure
        self.assertNotIn(("radio", {"mode": None, "responding": False}), d.state.updates)


class DaemonCalEraseGateTests(unittest.TestCase):
    """The confirm + energized + radio-responding gate for the destructive calibration clear lives
    in Daemon._cal_erase; drive it with the bound method."""

    def _daemon(self, *, energized, responding=True, erase_result=None):
        calls = {}

        class FakeCal:
            async def erase(self, iface):
                calls["erase_iface"] = iface
                return erase_result or {"ok": True, "destructive": True,
                                        "routine": "clearAllOverrides (RID 0249)"}

        return SimpleNamespace(
            args=SimpleNamespace(iface="can0"),
            state=FakeState(),
            coordinators={"cal": FakeCal()},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized),
        ), calls

    def test_refused_without_confirm(self):
        d, calls = self._daemon(energized=True)
        out = run(daemon_mod.Daemon._cal_erase(d, {}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "confirm")
        self.assertIn("IRREVERSIBLY", out["error"])
        self.assertNotIn("erase_iface", calls)            # nothing sent

    def test_refused_when_not_energized(self):
        d, calls = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._cal_erase(d, {"confirm": True}))
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("erase_iface", calls)

    def test_refused_when_radio_not_responding(self):
        d, calls = self._daemon(energized=True, responding=False)
        out = run(daemon_mod.Daemon._cal_erase(d, {"confirm": True}))
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("erase_iface", calls)

    def test_confirmed_energized_responding_runs(self):
        d, calls = self._daemon(energized=True,
                                erase_result={"ok": True, "destructive": True})
        out = run(daemon_mod.Daemon._cal_erase(d, {"token": "abc"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["erase_iface"], "can0")


class CalEraseSequenceTests(unittest.TestCase):
    """do_erase (tools/bench/bench_can/calibration_write_can0.py) issues the proven
    10 03 / 27 01 / 27 02+DEGENERATE_KEY / 31 01 02 49 and NEVER the 31 03 results-poll (which
    also clears); a refused session or security grant aborts BEFORE the clear is sent."""

    def setUp(self):
        import importlib
        import sys as _sys
        if REAL_BENCH_CAN not in _sys.path:
            _sys.path.insert(0, REAL_BENCH_CAN)
        self.c0 = importlib.import_module("calibration_write_can0")
        self._delay = self.c0.STEP_DELAY
        self.c0.STEP_DELAY = 0            # no real pacing sleeps in tests
        self.addCleanup(lambda: setattr(self.c0, "STEP_DELAY", self._delay))

    class _FakeTransport:
        def __init__(self, responder):
            self.sent = []
            self._responder = responder
            self.closed = False

        def uds(self, payload):
            self.sent.append(bytes(payload))
            return self._responder(bytes(payload))

        def close(self):
            self.closed = True

    def test_full_sequence_and_no_results_poll(self):
        def responder(p):
            return {b"\x10\x03": bytes.fromhex("5003"),
                    b"\x27\x01": bytes.fromhex("6701a5a5a5a5"),
                    b"\x27\x02" + bytes(12): bytes.fromhex("6702"),
                    bytes.fromhex("31010249"): bytes.fromhex("71010249")}[p]

        t = self._FakeTransport(responder)
        out = self.c0.do_erase(SimpleNamespace(iface="can0"), transport=t)
        self.assertTrue(out["ok"])
        self.assertEqual([p.hex() for p in t.sent],
                         ["1003", "2701", "2702" + "00" * 12, "31010249"])
        self.assertNotIn("31030249", [p.hex() for p in t.sent])   # results-poll NEVER sent
        self.assertIn("clearAllOverrides", out["routine"])
        self.assertIn("NoCalibration", out["note"])
        self.assertFalse(t.closed)        # an INJECTED transport is the caller's to close

    def test_refused_session_aborts_before_clear(self):
        def responder(p):
            self.assertEqual(p, b"\x10\x03")          # nothing after the refused session
            return bytes.fromhex("7f1022")            # 7F 10 22 conditionsNotCorrect

        t = self._FakeTransport(responder)
        out = self.c0.do_erase(SimpleNamespace(iface="can0"), transport=t)
        self.assertFalse(out["ok"])
        self.assertEqual([p.hex() for p in t.sent], ["1003"])
        self.assertIn("NOT sent", out["error"])

    def test_refused_security_aborts_before_clear(self):
        def responder(p):
            return {b"\x10\x03": bytes.fromhex("5003"),
                    b"\x27\x01": bytes.fromhex("6701a5a5a5a5"),
                    b"\x27\x02" + bytes(12): bytes.fromhex("7f2735")}[p]   # securityAccessDenied

        t = self._FakeTransport(responder)
        out = self.c0.do_erase(SimpleNamespace(iface="can0"), transport=t)
        self.assertFalse(out["ok"])
        self.assertNotIn("31010249", [p.hex() for p in t.sent])   # clear NEVER sent
        self.assertIn("NOT sent", out["error"])


class DaemonFactoryResetGateTests(unittest.TestCase):
    """The confirm + energized + radio-responding gate (in that order) and the post-wipe
    auto-recovery live in Daemon._factory_reset / Daemon._factory_recovery; drive them with the
    bound methods. factory.reset.test is NON-destructive and routes straight to the coordinator."""

    def _daemon(self, *, energized, responding=True, factory_result=None,
                recovery_result=None):
        calls = {}

        class FakeCal:
            async def factory_reset(self, iface):
                calls["factory_iface"] = iface
                return factory_result or {"ok": False}

            async def factory_reset_test(self, iface):
                calls["factory_test_iface"] = iface
                return {"ok": True, "destructive": False, "dry_run": True, "steps": []}

        async def fake_energize(**kw):
            calls["energized_called"] = True
            return {"ok": True, "already": True, "via": "already-responding"}

        async def fake_power_repeat(mode, period=None):
            calls["power_mode"] = mode
            return {"ok": True, "mode": mode}

        # The shared routine itself is covered in pibench/core/test_recovery.py; here only the
        # trigger condition is under test, so _vip_reset_recovery is a recorder. energize /
        # power_repeat stay as spies to prove the op no longer calls them directly.
        async def fake_recovery(trigger):
            calls.setdefault("recovery", []).append(trigger)
            return dict(recovery_result or {"ok": True, "trigger": trigger,
                                            "final": "recovered on the first attempt"})

        d = SimpleNamespace(
            args=SimpleNamespace(iface="can0"),
            state=FakeState(),
            coordinators={"cal": FakeCal()},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: responding),
            lifecycle=SimpleNamespace(energized=energized, energize=fake_energize,
                                      power_repeat=fake_power_repeat),
            _vip_reset_recovery=fake_recovery,
        )
        return d, calls

    def test_refused_without_confirm_no_subprocess_no_recovery(self):
        d, calls = self._daemon(energized=True)
        out = run(daemon_mod.Daemon._factory_reset(d, {}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "confirm")
        self.assertIn("IRREVERSIBLE", out["error"])
        self.assertNotIn("factory_iface", calls)          # nothing sent
        self.assertNotIn("recovery", calls)                # no recovery

    def test_refused_when_not_energized(self):
        d, calls = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._factory_reset(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("factory_iface", calls)

    def test_refused_when_radio_not_responding(self):
        d, calls = self._daemon(energized=True, responding=False)
        out = run(daemon_mod.Daemon._factory_reset(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("factory_iface", calls)

    def test_confirm_token_accepted_past_confirm_gate(self):
        d, _ = self._daemon(energized=True, factory_result={"ok": False})
        out = run(daemon_mod.Daemon._factory_reset(d, {"token": "abc"}))
        self.assertNotEqual(out.get("requires"), "confirm")   # token accepted

    def test_successful_wipe_triggers_recovery(self):
        d, calls = self._daemon(
            energized=True,
            factory_result={"ok": True, "destructive": True,
                            "steps": [{"step": "31 01 02 47", "ok": True, "response": "71010247"}]})
        out = run(daemon_mod.Daemon._factory_reset(d, {"confirm": "true", "iface": "can0"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["factory_iface"], "can0")
        # the shared VIP-reset recovery ran, once, and is the ONLY recovery path (no direct
        # energize / power_repeat from the op any more).
        self.assertEqual(calls["recovery"], ["factory.reset"])
        self.assertNotIn("energized_called", calls)
        self.assertNotIn("power_mode", calls)
        self.assertTrue(out["recovery"]["ok"])
        self.assertIn("71 01 02 47", out["note"])

    def test_failed_wipe_does_not_trigger_recovery(self):
        d, calls = self._daemon(energized=True,
                                factory_result={"ok": False, "destructive": True,
                                                "error": "RID 0247 start rejected: 7F3122"})
        out = run(daemon_mod.Daemon._factory_reset(d, {"confirm": True}))
        self.assertFalse(out["ok"])
        self.assertEqual(calls["factory_iface"], "can0")   # the attempt ran ...
        self.assertNotIn("recovery", calls)                # ... but recovery did NOT
        self.assertNotIn("recovery", out)

    def test_recovery_is_non_fatal_when_it_fails(self):
        d, calls = self._daemon(
            energized=True,
            factory_result={"ok": True, "destructive": True, "steps": []},
            recovery_result={"ok": False,
                             "final": "FAILED: attempt 2 failed at stage 'run_verify'"})
        out = run(daemon_mod.Daemon._factory_reset(d, {"confirm": True}))
        self.assertTrue(out["ok"])                          # the wipe still succeeded ...
        self.assertFalse(out["recovery"]["ok"])             # ... recovery reported a problem
        self.assertIn("NOT recovered", out["note"])

    def test_factory_reset_test_routes_without_confirm_or_recovery(self):
        # factory.reset.test dispatches straight to the coordinator (non-destructive, ungated like
        # cal.test); verify the daemon dispatch path, not a gate.
        d, calls = self._daemon(energized=True)
        out = run(d.coordinators["cal"].factory_reset_test("can0"))
        self.assertTrue(out["ok"])
        self.assertIs(out["destructive"], False)
        self.assertEqual(calls["factory_test_iface"], "can0")
        self.assertNotIn("recovery", calls)                # no recovery for the dry run



class WriteProgressTests(unittest.TestCase):
    """write(on_progress=...): the @@calprog stream drives a live per-slot map, and the --json-out
    result overrides it after exit (the final authority)."""

    def _cal(self, lines, result, ok=True):
        cal = CalCoordinator(FakeState(), manager=FakeManager())
        cal._classify = lambda package_dir, only=None: {
            "ok": True, "genuine": True, "slots": ["02", "03", "04"], "modified_slots": [],
            "members": [], "write_path": cal_mod.GENUINE_PATH, "package_dir": package_dir,
            "exists": True, "error": None}

        async def fake_run_tool(mode, *, iface, package_dir, timeout, modified=False, slots=None,
                                on_line=None):
            for ln in lines:
                on_line(ln)
            return {"ok": ok, "result": result, "argv": [], "error": None if ok else "rc 1",
                    "stderr": None, "rc": 0 if ok else 1, "leased": True}

        cal._run_tool = fake_run_tool
        return cal

    @staticmethod
    def _ev(ev, **kw):
        return "@@calprog " + json.dumps({"ev": ev, **kw})

    def test_stream_then_json_authority(self):
        lines = [
            "noise line, not progress",
            self._ev("slot_fail", slot="04", file=None, attempt=0, error="no container"),
            self._ev("session_open", slots=["02", "03"], total=2),
            self._ev("slot_start", slot="02", file="a.bin", attempt=1, retries=1),
            self._ev("slot_ok", slot="02", file="a.bin", attempts=1),
            self._ev("slot_start", slot="03", file="b.bin", attempt=1, retries=1),
            "@@calprog {not json",
            self._ev("slot_fail", slot="03", file="b.bin", attempt=1, error="NRC 72",
                     pec_at_failure="62f0f1aa", final=True),
            self._ev("session_close"),
        ]
        result = {"ok": False, "results": [
            {"ok": False, "slot": "04", "error": "no container with this header slot in package"},
            {"ok": True, "slot": "02", "attempts": 1},
            {"ok": False, "slot": "03", "error": "NRC 72", "pec_at_failure": "62f0f1aa"}]}
        cal = self._cal(lines, result, ok=False)
        snaps = []
        out = run(cal.write("/pkg", on_progress=snaps.append))
        live = snaps[-2]                                   # last stream-derived snapshot
        self.assertEqual(live["slots"], {"04": "failed", "02": "ok", "03": "failed"})
        self.assertEqual(live["total"], 3)                 # missing slot still counts
        self.assertEqual(live["done"], 3)                  # final failures count as finished
        self.assertIn("PEC 62f0f1aa", live["slot_errors"]["03"])
        final = out["progress"]
        self.assertEqual(final["slots"], {"04": "failed", "02": "ok", "03": "failed"})
        self.assertIsNone(final["current"])
        # every snapshot is a defensive copy, not the live dict
        self.assertIsNot(snaps[0]["slots"], snaps[-1]["slots"])

    def test_json_overrides_stream_and_marks_unconfirmed(self):
        # stream says 02 is still writing and 03 pending; the run failed (e.g. replay died) and the
        # result is wrapped under write_result -> both must end failed, never "writing".
        lines = [self._ev("session_open", slots=["02", "03"], total=2),
                 self._ev("slot_start", slot="02", file="a.bin", attempt=1, retries=1)]
        result = {"ok": False, "error": "replay failed: X",
                  "write_result": {"ok": True, "results": [{"ok": True, "slot": "02"}]}}
        cal = self._cal(lines, result, ok=False)
        out = run(cal.write("/pkg", on_progress=lambda p: None))
        self.assertEqual(out["progress"]["slots"], {"02": "ok", "03": "failed"})
        self.assertIn("not confirmed", out["progress"]["slot_errors"]["03"])

    def test_raising_progress_callback_does_not_break_write(self):
        lines = [self._ev("session_open", slots=["02"], total=1),
                 self._ev("slot_ok", slot="02", file="a.bin", attempts=1)]
        cal = self._cal(lines, {"ok": True, "results": [{"ok": True, "slot": "02"}]})

        def boom(_p):
            raise RuntimeError("ui bug")

        out = run(cal.write("/pkg", on_progress=boom))
        self.assertTrue(out["ok"])


class ExecToolStreamingTests(unittest.TestCase):
    """_exec_tool against a REAL child python process (no CAN): lines arrive while it runs, a
    raising callback cannot stall the drain, an over-long line is survived, and a timeout or an
    external cancellation kills the child."""

    def setUp(self):
        self.cal = CalCoordinator(FakeState(), manager=FakeManager())
        self.tmp = tempfile.mkdtemp(prefix="pibench_exec_test_")
        self.out = str(Path(self.tmp) / "out.json")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _argv(self, body):
        return [os.sys.executable, "-c", body]

    def test_streams_lines_and_reads_json_result(self):
        body = ("import json,sys,time\n"
                "print('@@calprog '+json.dumps({'ev':'session_open','slots':['02'],'total':1}))\n"
                "print('x'*(3<<20))\n"                  # longer than the 1 MiB stream limit
                "print('@@calprog '+json.dumps({'ev':'session_close'}))\n"
                "sys.stderr.write('err text')\n"
                f"open({self.out!r},'w').write(json.dumps({{'ok': True}}))\n")
        seen = []

        def on_line(line):
            seen.append(line[:40])
            if len(seen) == 1:
                raise ValueError("parser bug")         # must not stall the drain

        r = run(self.cal._exec_tool(self._argv(body), self.tmp, dict(os.environ), 20.0, self.out,
                                    on_line=on_line))
        self.assertTrue(r["ok"])
        self.assertEqual(r["result"], {"ok": True})
        self.assertIn("err text", r["stderr"])
        self.assertTrue(any(s.startswith("@@calprog") and "session_close" in s for s in seen))

    def test_timeout_kills_child(self):
        body = "import time\nprint('start', flush=True)\ntime.sleep(60)\n"
        import time as _t
        start = _t.monotonic()
        r = run(self.cal._exec_tool(self._argv(body), self.tmp, dict(os.environ), 1.0, self.out))
        self.assertFalse(r["ok"])
        self.assertIn("timeout", r["error"])
        self.assertLess(_t.monotonic() - start, 10)

    def test_external_cancel_kills_child(self):
        pidfile = str(Path(self.tmp) / "pid")
        body = (f"import os,time\nopen({pidfile!r},'w').write(str(os.getpid()))\n"
                "print('up', flush=True)\ntime.sleep(60)\n")

        async def go():
            started = asyncio.Event()
            task = asyncio.ensure_future(self.cal._exec_tool(
                self._argv(body), self.tmp, dict(os.environ), 60.0, self.out,
                on_line=lambda _l: started.set()))
            await asyncio.wait_for(started.wait(), 10)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

        run(go())
        pid = int(Path(pidfile).read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)                             # the child is gone (killed + reaped)


class DaemonPrepareAndGuardTests(unittest.TestCase):
    """cal.write prepare=true / token binding / in-flight guard / cal_write state lifecycle."""

    DIGEST = "d" * 64

    def _daemon(self, *, energized, responding=True, energize_ok=True, responds_after_energize=True,
                preview=None, write_result=None, genuine=True):
        calls = {"order": []}
        st = {"energized": energized, "responding": responding}
        pv = preview or {"ok": True, "genuine": genuine,
                         "write_path": "genuine" if genuine else cal_mod.MODIFIED_PATH,
                         "slots": ["02"], "modified_slots": [] if genuine else ["02"],
                         "members": [{"slot": "02", "file": "87863250.bin", "present": True}],
                         "note": "n", "digest": self.DIGEST}

        class FakeCal:
            async def preview(self, package_dir, slots=None, container=None):
                calls["order"].append("preview")
                return dict(pv)

            async def write(self, package_dir, slots=None, container=None, on_progress=None):
                calls["order"].append("write")
                if on_progress:
                    on_progress({"total": 1, "done": 0, "current": {"slot": "02"},
                                 "slots": {"02": "writing"}, "slot_errors": {}, "attempts": {}})
                    on_progress({"total": 1, "done": 1, "current": None,
                                 "slots": {"02": "ok"}, "slot_errors": {}, "attempts": {}})
                return dict(write_result or {"ok": True, "destructive": True})

        async def energize(**kw):
            calls["order"].append(("energize", kw))
            if energize_ok:
                st["energized"] = True
                st["responding"] = responds_after_energize
                return {"ok": True, "via": "woke"}
            return {"ok": False, "error": "no profile"}

        state = FakeState()

        async def recovery(trigger):
            calls["order"].append("recovery")
            calls["phase_during_recovery"] = state.data["cal_write"]["phase"]
            return {"ok": True, "final": "recovered on the first attempt"}

        d = SimpleNamespace(
            args=SimpleNamespace(iface="can0"), state=state, coordinators={"cal": FakeCal()},
            manager=SimpleNamespace(radio_responding=lambda *a, **k: st["responding"]),
            lifecycle=None, _vip_reset_recovery=recovery, _destructive_lock=None)

        class LC:   # energized is live: flips when the fake energize succeeds
            energized = property(lambda self_: st["energized"])

            async def energize(self_, **kw):
                return await energize(**kw)

        d.lifecycle = LC()
        return d, calls, state

    def test_prepare_energizes_then_writes(self):
        d, calls, state = self._daemon(energized=False, responding=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "prepare": True,
                                                   "package_dir": "/pkg"}))
        self.assertTrue(out["ok"])
        kinds = [c if isinstance(c, str) else c[0] for c in calls["order"]]
        self.assertEqual(kinds, ["preview", "energize", "preview", "write"])
        self.assertEqual(calls["order"][1][1], {"wake": True})   # plain energize, no force_wake
        self.assertEqual(out["prepared"][0]["via"], "woke")
        self.assertEqual(state.data["cal_write"]["phase"], "done")
        self.assertEqual(state.data["cal_write"]["files"], {"02": "87863250.bin"})
        self.assertIsNone(d._destructive_lock)

    def test_without_prepare_never_energizes(self):
        d, calls, state = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertEqual(out["requires"], "energized")
        self.assertEqual(calls["order"], [])               # no preview, no energize, no write
        self.assertEqual(state.data["cal_write"]["phase"], "refused")

    def test_prepare_failed_energize_refuses_at_normal_gate_without_waiting(self):
        d, calls, _ = self._daemon(energized=False, responding=False, energize_ok=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "prepare": True,
                                                   "package_dir": "/pkg"}))
        self.assertEqual(out["requires"], "energized")
        self.assertNotIn("write", calls["order"])
        self.assertEqual([p["step"] for p in out["prepared"]], ["energize"])  # no radio wait

    def test_prepare_radio_never_answers_refuses(self):
        orig = daemon_mod.PREPARE_RADIO_WAIT_S
        daemon_mod.PREPARE_RADIO_WAIT_S = 0.6
        try:
            d, calls, _ = self._daemon(energized=True, responding=False)
            out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "prepare": True,
                                                       "package_dir": "/pkg"}))
        finally:
            daemon_mod.PREPARE_RADIO_WAIT_S = orig
        self.assertEqual(out["requires"], "radio-responding")
        self.assertNotIn("write", calls["order"])
        self.assertFalse(out["prepared"][-1]["ok"])

    def test_prepare_with_unloadable_package_refuses_before_waking(self):
        d, calls, _ = self._daemon(energized=False, preview={"ok": False, "error": "nope"})
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "prepare": True,
                                                   "package_dir": "/bad"}))
        self.assertEqual(out["requires"], "package")
        self.assertEqual(calls["order"], ["preview"])       # never energized

    def test_mismatched_token_refuses_before_waking(self):
        d, calls, _ = self._daemon(energized=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"token": "stale", "prepare": True,
                                                   "package_dir": "/pkg"}))
        self.assertEqual(out["requires"], "confirm")
        self.assertEqual(calls["order"], ["preview"])       # never energized

    def test_matching_token_with_prepare_writes(self):
        d, calls, _ = self._daemon(energized=False, responding=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"token": self.DIGEST, "prepare": True,
                                                   "package_dir": "/pkg"}))
        self.assertTrue(out["ok"])
        self.assertIn("write", calls["order"])

    def test_busy_guard_refuses_second_op_and_leaves_state(self):
        d, calls, state = self._daemon(energized=True)
        d._destructive_lock = "cal.write:abc"
        state.data["cal_write"] = {"run_id": "abc", "phase": "writing"}
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertTrue(out["busy"])
        self.assertEqual(calls["order"], [])
        self.assertEqual(state.data["cal_write"], {"run_id": "abc", "phase": "writing"})
        self.assertEqual(d._destructive_lock, "cal.write:abc")   # not cleared by the refusal

    def test_modified_done_only_after_recovery(self):
        d, calls, state = self._daemon(energized=True, genuine=False)
        out = run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertTrue(out["ok"])
        self.assertEqual(calls["order"][-1], "recovery")
        self.assertEqual(calls["phase_during_recovery"], "recovering")
        self.assertEqual(state.data["cal_write"]["phase"], "done")
        self.assertTrue(state.data["cal_write"]["recovery"]["ok"])

    def test_exception_marks_failed_and_releases_lock(self):
        d, _, state = self._daemon(energized=True)

        async def boom(*a, **k):
            raise RuntimeError("subprocess seam exploded")

        d.coordinators["cal"].write = boom
        with self.assertRaises(RuntimeError):
            run(daemon_mod.Daemon._cal_write(d, {"confirm": True, "package_dir": "/pkg"}))
        self.assertEqual(state.data["cal_write"]["phase"], "failed")
        self.assertIn("exploded", state.data["cal_write"]["error"])
        self.assertIsNone(d._destructive_lock)


class StateStoreLatestWinsTests(unittest.TestCase):
    def test_full_queue_keeps_newest(self):
        from pibench.core.state import StateStore

        async def go():
            s = StateStore()
            q = s.subscribe()
            for i in range(200):
                s.update("cal_write", n=i)
            items = []
            while not q.empty():
                items.append(q.get_nowait())
            return items

        items = run(go())
        self.assertLessEqual(len(items), 64)
        self.assertEqual(items[-1]["cal_write"]["n"], 199)

if __name__ == "__main__":
    unittest.main()
