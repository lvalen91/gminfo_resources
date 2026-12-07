"""Offline coverage for the dashboard endpoints that carry logic of their own (core mocked).

Proves:
  * destructive endpoints forward confirm=true ONLY when the body says so; otherwise the op is
    sent with no confirm key (the core then refuses, nothing is transmitted).
  * cal targets resolve an upload id to file= / package_dir= by its kind; exactly one target.
  * button names are whitelisted; plug actions are whitelisted and only cycle forwards delay.
  * a capture download is refused while running and outside the core's capture_dir.
  * an unreachable core is a 503 and a timeout a 504.

Needs fastapi (skipped otherwise). Run: python -m unittest pibench.dashboard.test_app
"""
from __future__ import annotations

import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from fastapi.responses import FileResponse, JSONResponse
    from pibench.dashboard import app as app_mod
    from pibench.dashboard import files
    from pibench.dashboard.ipc import CoreTimeout, CoreUnavailable
except ImportError:          # fastapi not installed (e.g. a core-only checkout)
    app_mod = None


def run(coro):
    return asyncio.run(coro)


@unittest.skipIf(app_mod is None, "fastapi not installed")
class AppTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        async def call(op, timeout=15.0, **args):
            self.calls.append((op, args))
            return self.reply.get(op, {"id": 1, "ok": True, "result": {"op": op}})

        self.reply = {}
        p = mock.patch.object(app_mod.core, "call", side_effect=call)
        p.start()
        self.addCleanup(p.stop)

    def test_confirm_only_when_true(self):
        run(app_mod.api_ecu_reset(app_mod.Confirm()))
        run(app_mod.api_ecu_reset(app_mod.Confirm(confirm=True)))
        run(app_mod.api_factory_reset(app_mod.Confirm()))
        run(app_mod.api_mute_hold_reset(app_mod.HoldReset()))
        self.assertEqual(self.calls, [("ecu.reset", {}), ("ecu.reset", {"confirm": True}),
                                      ("factory.reset", {}), ("button.mute.hold.reset", {})])

    def test_cal_write_prepare_and_token_forwarding(self):
        run(app_mod.api_cal_write(app_mod.CalTarget(package_dir="/p")))
        run(app_mod.api_cal_write(app_mod.CalTarget(package_dir="/p", token="dig", prepare=True)))
        run(app_mod.api_cal_write(app_mod.CalTarget(package_dir="/p", confirm=True, token="dig")))
        self.assertEqual(self.calls, [
            ("cal.write", {"package_dir": "/p"}),                                 # core refuses
            ("cal.write", {"package_dir": "/p", "token": "dig", "prepare": True}),
            ("cal.write", {"package_dir": "/p", "confirm": True})])
        # preview never forwards prepare/token
        self.calls.clear()
        run(app_mod.api_cal_preview(app_mod.CalTarget(package_dir="/p", token="x", prepare=True)))
        self.assertEqual(self.calls, [("cal.preview", {"package_dir": "/p"})])

    def test_nondestructive_never_send_confirm(self):
        run(app_mod.api_cal_preview(app_mod.CalTarget(package_dir="/p", confirm=True)))
        self.assertEqual(self.calls, [("cal.preview", {"package_dir": "/p"})])

    def test_cal_upload_resolution(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict("os.environ", {"PIBENCH_UPLOAD_DIR": d}):
            f = files.save_upload("a.csm.gz", io.BytesIO(b"1"))
            run(app_mod.api_cal_write(app_mod.CalTarget(upload_id=f["id"], confirm=True,
                                                        slots="02")))
            self.assertEqual(self.calls[-1], ("cal.write", {"file": f["path"], "slots": "02",
                                                            "confirm": True}))
            import zipfile
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("x.csm.gz", b"1")
            buf.seek(0)
            z = files.save_upload("p.zip", buf)
            run(app_mod.api_cal_verify(app_mod.CalTarget(upload_id=z["id"])))
            self.assertEqual(self.calls[-1], ("cal.verify", {"package_dir": z["path"]}))
            r = run(app_mod.api_cal_preview(app_mod.CalTarget(upload_id="f" * 32)))
            self.assertEqual(r.status_code, 404)

    def test_cal_exactly_one_target(self):
        for body in (app_mod.CalTarget(), app_mod.CalTarget(package_dir="/a", file="/b")):
            r = run(app_mod.api_cal_write(body))
            self.assertIsInstance(r, JSONResponse)
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.calls, [])

    def test_button_and_plug_whitelists(self):
        r = run(app_mod.api_button_press("horn", None))
        self.assertEqual(r.status_code, 404)
        run(app_mod.api_button_press("volume_up", app_mod.Press(dwell=0.1)))
        r = run(app_mod.api_plug_cut("explode", app_mod.PlugCut(confirm=True)))
        self.assertEqual(r.status_code, 404)
        run(app_mod.api_plug_cut("off", app_mod.PlugCut(delay=3)))
        run(app_mod.api_plug_cut("cycle", app_mod.PlugCut(confirm=True, delay=3)))
        self.assertEqual(self.calls, [("button.volume_up.press", {"dwell": 0.1}),
                                      ("plug.off", {}),
                                      ("plug.cycle", {"confirm": True, "delay": 3})])

    def test_capture_download(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "c.pcap").write_bytes(b"x")
            caps = [{"id": "t1c1", "running": False, "out": str(Path(d) / "c.pcap")},
                    {"id": "t1c2", "running": True, "out": str(Path(d) / "c.pcap")},
                    {"id": "t1c3", "running": False, "out": "/etc/passwd"}]
            self.reply["t1.capture.status"] = {"ok": True, "result": {"capture_dir": d,
                                                                      "captures": caps}}
            self.assertIsInstance(run(app_mod.api_t1_capture_download("t1c1")), FileResponse)
            self.assertEqual(run(app_mod.api_t1_capture_download("t1c2")).status_code, 409)
            self.assertEqual(run(app_mod.api_t1_capture_download("t1c3")).status_code, 404)
            self.assertEqual(run(app_mod.api_t1_capture_download("nope")).status_code, 404)
            self.assertEqual(run(app_mod.api_t1_capture_file("../x.pcap")).status_code, 404)


@unittest.skipIf(app_mod is None, "fastapi not installed")
class CoreErrorTests(unittest.TestCase):
    def test_503_and_504(self):
        with mock.patch.object(app_mod.core, "call", side_effect=CoreUnavailable("gone")):
            self.assertEqual(run(app_mod.api_status()).status_code, 503)
        with mock.patch.object(app_mod.core, "call", side_effect=CoreTimeout("slow")):
            self.assertEqual(run(app_mod.api_status()).status_code, 504)


if __name__ == "__main__":
    unittest.main()
