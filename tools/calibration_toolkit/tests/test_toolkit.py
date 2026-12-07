"""Offline checks: bundled data, shared backend, web routes and (where the AppKit/PyObjC
desktop UI is available) the desktop UI. Uses only files inside the toolkit."""
from __future__ import annotations

import base64
import contextlib
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]

from caltool import caldef, calovride, calsetsdb, container, service, readers  # noqa: E402

SAMPLE = (ROOT / "tests/fixtures/ltz_trim_sample.calovride").read_bytes()


def template() -> bytes:
    """A synthetic, unsigned container: enough structure to exercise resealing."""
    header = bytearray(container.HEADER_LEN)
    header[3] = 0x0C
    header[6:10] = b"CSM\x00"
    return container.pack_outer(container.reseal(bytes(header), SAMPLE))


def module():
    return service.start_tracking(service.load_module("sample", template()))


def by_name(m, name):
    return next(e for e in m["entries"] if e["name"] == name)


class Bundle(unittest.TestCase):
    def test_database_is_bundled(self):
        self.assertEqual(len(caldef.groups()), 146)
        self.assertGreater(len(caldef.search("carplay")), 0)
        self.assertTrue((ROOT / "docs/CALIBRATION_CUSTOMIZATION_GUIDE.md").is_file())

    def test_sample_roundtrips_byte_exact(self):
        self.assertTrue(calovride.roundtrip_ok(SAMPLE))

    def test_empty_array_element_roundtrips(self):
        # serialize() emits an empty <ArrayValue/> for an empty-string element; parse()
        # must read it back as "" rather than rejecting it, or the tool cannot re-ingest
        # its own output (previously raised "missing/empty required element").
        ov = calovride.Override("X", "1", "IntegerArray", ["1", "", "3"])
        self.assertEqual(calovride.parse(calovride.serialize([ov]))[0].value, ["1", "", "3"])

    def test_validate_value_type_gaps(self):
        for t, v in [("Float", "inf"), ("Float", "nan"), ("Float", "-inf"),
                     ("Enumeration", "banana"), ("Enumeration", "1.5"), ("Integer", "3.5")]:
            with self.assertRaises(calovride.CalOvrideError, msg=f"{t}={v!r}"):
                calovride.validate_value(t, v)
        for t, v in [("Float", "1.5"), ("Enumeration", "3"), ("Integer", "-7")]:
            calovride.validate_value(t, v)  # must not raise


MAP_STATUSES = {"effect traced", "read, effect not traced",
                "mentioned in decompiled Java, read not established",
                "name only", "not found outside bulk lists"}
PREDICTED = {"GPS_DATA_SOURCE", "GNSS_DR_SRC", "FM_RDS_Clocktime_enabled",
             "BACK_OFFICE_SERVER_ENABLED", "Apple_CarPlay_enableWireless",
             "AndroidAuto_enableWireless"}


def run_cli(*argv):
    import cli
    out = io.StringIO()
    old = sys.argv
    sys.argv = ["caltool", *argv]
    try:
        with contextlib.redirect_stdout(out):
            cli.main()
    finally:
        sys.argv = old
    return json.loads(out.getvalue())


class KnownEffects(unittest.TestCase):
    def test_snapshot_is_bundled_and_never_invents(self):
        doc = caldef._load_known_effects()
        self.assertEqual(len(doc["entries"]), 168)
        for name, row in doc["entries"].items():
            self.assertIn(row["status"], MAP_STATUSES, name)
            # every bundled row has something behind it, and every rule resolves
            self.assertTrue(row["rules"] or row["value_effect"] or "predicted" in row, name)
            self.assertTrue(all(r in doc["rules"] for r in row["rules"]), name)
            # only an "effect traced" row may carry effect text from the map
            if row["status"] != "effect traced":
                self.assertEqual((row["rules"], row["value_effect"]), ([], None), name)
        self.assertEqual({r["level"] for r in doc["rules"].values()}, {"traced", "observed"})
        self.assertEqual({n for n, r in doc["entries"].items() if "predicted" in r}, PREDICTED)

    def test_lookup(self):
        ke = caldef.known_effect("Apple_CarPlay_enableWireless")
        self.assertEqual((ke["status"], ke["image"], ke["bench"]), ("effect traced", "0", "1"))
        levels = {r["id"]: r["level"] for r in ke["rules"]}
        self.assertEqual((levels["bt.carplay_listener"], levels["wifi.hotspot_allowed"]), ("traced", "observed"))
        self.assertTrue(all(r["effect"] for r in ke["rules"]))
        self.assertEqual(ke["predicted"]["evidence"], "predicted, untested")
        ke["rules"].clear()  # a caller cannot damage the cache
        self.assertTrue(caldef.known_effect("Apple_CarPlay_enableWireless")["rules"])
        # value effect only, no prediction
        ke = caldef.known_effect("Apple_CarPlay_softKeyboard")
        self.assertTrue(ke["value_effect"])
        self.assertEqual((ke["rules"], ke["predicted"]), ([], None))

    def test_prediction_never_upgrades_the_map_status(self):
        # the status and the rule come from the map alone; the prediction rides beside them
        ke = caldef.known_effect("GNSS_DR_SRC")
        self.assertEqual((ke["status"], ke["value_effect"]), ("effect traced", None))
        self.assertEqual([(r["id"], r["level"]) for r in ke["rules"]], [("gnss.source_select", "observed")])
        self.assertEqual(ke["predicted"]["evidence"], "predicted, untested")
        self.assertEqual(caldef.known_effect_summary("GNSS_DR_SRC"),
                         "effect traced + predicted, untested note")
        self.assertIn("PREDICTED, UNTESTED", caldef.known_effect_text(ke))
        # no bundled row is "effect traced" on the strength of a prediction
        for name, row in caldef._load_known_effects()["entries"].items():
            self.assertEqual(row["status"] == "effect traced", bool(row["rules"] or row["value_effect"]), name)

    def test_unknown_stays_unknown(self):
        # a "read, effect not traced" row, a "name only" row, and a name in neither database
        for name in ("SXM_Enabled", "AA_VR_DL", "no such calibration"):
            self.assertIsNone(caldef.known_effect(name), name)
            self.assertIsNone(caldef.known_effect_summary(name), name)
        self.assertIsNone(caldef.known_effect_text(None))
        # the map records a row under one CalDef group; another group gets nothing
        self.assertIsNone(caldef.known_effect("GPS_DATA_SOURCE", "GNSS_DR"))
        self.assertIsNotNone(caldef.known_effect("GPS_DATA_SOURCE", "GIS651_TimeOfDay"))

    def test_cli_explain_search_group(self):
        out = run_cli("explain", "GPS_DATA_SOURCE")
        self.assertEqual(out["description"], caldef.lookup("GPS_DATA_SOURCE").description)
        self.assertEqual(out["known_effect"], caldef.known_effect("GPS_DATA_SOURCE"))
        self.assertEqual(out["known_effect"]["predicted"]["evidence"], "predicted, untested")
        out = run_cli("explain", "SXM_Enabled")
        self.assertIn("known_effect", out)
        self.assertIsNone(out["known_effect"])
        found = {r["name"]: r["known_effect_status"] for r in run_cli("search", "carplay")}
        self.assertEqual(found["Apple_CarPlay_softKeyboard"], "effect traced")
        self.assertEqual(found["Enable_Application_Apple_Carplay"], "effect traced")
        self.assertIn(None, found.values())
        group = {r["name"]: r["known_effect_status"] for r in run_cli("group", "GNSS_DR")}
        self.assertEqual(group.pop("GNSS_DR_SRC"), "effect traced + predicted, untested note")
        self.assertEqual(set(group.values()), {None})

    def test_views_carry_it_and_export_ignores_it(self):
        m = module()
        with_effect = [e for e in m["entries"] if e["known_effect"]]
        self.assertGreater(len(with_effect), 0)
        self.assertLess(len(with_effect), len(m["entries"]))
        e = with_effect[0]
        self.assertEqual(e["description"], caldef.lookup_by_id(e["cal_id"]).description)
        self.assertIn("Calibration map", e["known_effect"]["text"])
        self.assertEqual(service.export_module(m["entries"], safety_ack=True), SAMPLE)
        d = service.caldef_detail("GNSS_DR_SRC")
        self.assertEqual(d["known_effect"]["status"], "effect traced")
        self.assertIsNone(service.caldef_detail("SXM_Enabled")["known_effect"])


class ReaderAudit(unittest.TestCase):
    def test_all_ids_and_read_boundaries(self):
        from collections import Counter
        catalog = readers._catalog()
        entries = catalog["entries"]
        self.assertEqual(len(entries), 2574)
        self.assertEqual(Counter(e["level"] for e in entries.values()), {
            "Read traced": 979, "Code reference": 138, "Component table / import": 33,
            "Key reference only": 18, "No downstream reader resolved": 1406})
        self.assertEqual(sum(len(e["sites"]) for e in entries.values()), 4069)
        vip = [e for e in entries.values() if e["boundary"] == "VIP/PAL response only"]
        self.assertEqual(len(vip), 202)
        slots = [p["slot"] for e in entries.values() for p in e.get("peers", []) if "slot" in p]
        self.assertEqual(sorted(slots), sorted(set(range(232)) - {43, 225}))
        self.assertEqual(sum(readers.lookup(cid, details=True)["site_count"] for cid in entries), 4069)

    def test_domain_reader_and_host_effect(self):
        out = run_cli("explain", "SCREEN_RESOLUTION", "--sites")["reader_evidence"]
        host = next(p for p in out["peers"] if "slot" in p)
        self.assertEqual((host["slot"], host["minimum"], host["maximum"]), (47, "2", "4"))
        self.assertIn("2400x960", host["effect"])
        self.assertIn("tearing", out["bench_observation"]["effect"])
        self.assertTrue(out["sites"] and out["enums"])
        out = run_cli("explain", "RVS_ON_HYSTERESIS")["reader_evidence"]
        self.assertEqual(out["maximum"], 1020)
        self.assertEqual(out["peers"][0]["maximum"], "32")
        self.assertNotIn("sites", out)

    def test_identity_and_unresolved_keys(self):
        self.assertEqual(run_cli("explain", "UPDATE_INDICATOR")["reader_evidence"]["level"], "Read traced")
        name = "VehicleTransmissionType"
        copies = [e for e in caldef.search(name) if e.name == name]
        self.assertGreater(len(copies), 1)
        for e in copies:
            by_id = run_cli("explain", e.cal_id)
            self.assertEqual(by_id, run_cli("explain", name, "--group", e.group))
            self.assertEqual(by_id["reader_evidence"], readers.lookup(e.cal_id))
        unresolved = run_cli("explain", "THEME1_CHIME_ID_100")["reader_evidence"]
        self.assertEqual(unresolved["level"], "No downstream reader resolved")
        self.assertEqual((unresolved["readers"], unresolved["effects"]), ([], []))

    def test_programming_flags_and_vehicle_identity(self):
        usb = run_cli("explain", "GIS864_USBProgrammingEnabled", "--sites")["reader_evidence"]
        self.assertIn("DelayedWKSApp", usb["readers"])
        self.assertTrue(any("before the USB volume event" in s.get("access", "") for s in usb["sites"]))
        generic = run_cli("explain", "PROGRAMMING_ENABLED", "--group", "GIS658_InfotainmentProgMaster_GlobalA")["reader_evidence"]
        self.assertFalse(generic["readers"])
        self.assertIn("different IDs", generic["finding"])
        model = run_cli("explain", "GMModel")["reader_evidence"]
        self.assertTrue(any("3/10 Corvette" in effect for effect in model["effects"]))

    def test_refresh_preserves_local_data(self):
        import sync_bundle
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            owned = [root / "data/reader_evidence.json.gz", root / "data/custom_sets/example.csm.gz"]
            for path in owned:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"keep")
            mirror = root / "data/caldefs/retired.caldef"
            mirror.parent.mkdir()
            mirror.write_bytes(b"stale")
            with patch.object(sync_bundle, "HERE", root), patch.object(sync_bundle, "expected_files", return_value={}), \
                 patch.object(sys, "argv", ["sync_bundle.py", temp]), contextlib.redirect_stdout(io.StringIO()):
                sync_bundle.main()
            self.assertFalse(mirror.exists())
            self.assertTrue(all(p.read_bytes() == b"keep" for p in owned))

    def test_interactive_add_and_search(self):
        detail = service.caldef_detail("ValetMaskMenu")
        self.assertIn("GMSettings", detail["reader_summary"])
        self.assertIn("valet-mode signal availability", detail["reader_summary"])
        entry = service.add_entry({"entries": []}, detail)
        self.assertEqual(entry["reader_summary"], detail["reader_summary"])
        results = service.search_caldefs("ValetMaskMenu")
        self.assertEqual(results[0]["reader_status"], "Read traced")
        self.assertIn("GHS accepts 2", service.caldef_detail("SCREEN_RESOLUTION")["reader_summary"])


class Backend(unittest.TestCase):
    def test_load_and_unchanged_export(self):
        m = module()
        self.assertEqual((len(m["entries"]), m["meta"]["slot"], m["meta"]["digest_ok"]), (404, 12, True))
        self.assertEqual(service.export_module(m["entries"], safety_ack=True), SAMPLE)

    def test_edit_track_and_reseal(self):
        m = module()
        e = by_name(m, "GMBrand")
        service.set_value(e, "4" if e["value_raw"] != "4" else "3")
        self.assertTrue(service.is_modified(e))
        out = service.export_module(m["entries"], "container", m["template"], safety_ack=True)
        c = container.parse(out)
        self.assertTrue(c.digest_ok)
        self.assertEqual(sum(a != b for a, b in zip(c.inner_xml.split(b"\r\n"), SAMPLE.split(b"\r\n"))), 1)

    def test_invalid_values_refused(self):
        m = module()
        e = next(e for e in m["entries"] if e["type"] == "Boolean")
        with self.assertRaises(calovride.CalOvrideError):
            service.set_value(e, "maybe")
        with self.assertRaises(service.InputError):
            service.export_module([{**e, "value_raw": "maybe"}], safety_ack=True)

    def test_safety_gate(self):
        m = module()
        with self.assertRaises(service.SafetyAckRequired):
            service.export_module(m["entries"])
        self.assertEqual(service.changed_restricted(m["entries"]), [])
        e = next(e for e in m["entries"] if e["safety_restricted"])
        e["value_raw"] = "changed"
        self.assertEqual(service.changed_restricted(m["entries"]), [e])

    def test_add_entry(self):
        m = module()
        present = {e["cal_id"] for e in m["entries"]}
        for r in service.search_caldefs("carplay"):
            d = service.caldef_detail(r["name"], r["group"])
            if d["cal_id"] not in present and service.is_editable(d["type"]):
                break
        entry = service.add_entry(m, d)
        self.assertTrue(entry["is_new"] and service.is_modified(entry))
        with self.assertRaises(service.InputError):
            service.add_entry(m, d)

    def test_zip_roundtrip_keeps_duplicates(self):
        m = module()
        data = service.export_zip([m, m], safety_ack=True)
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(data)).namelist()), 2)
        modules, skipped = service.load_zip(data)
        self.assertEqual((len(modules), skipped), (2, []))


@unittest.skipIf(sys.version_info < (3, 10), "web UI needs Python 3.10+")
def applied_cmod(slot=0x05, dls=b"AB", part=87846416, xml=SAMPLE):
    """A synthetic applied-override .cmod: 14-byte header + gzip(XML), the on-device
    /mnt/vendor/calibration/applied_overrides/ form."""
    import gzip
    header = bytearray(container.APPLIED_HEADER_LEN)
    header[container.APPLIED_SLOT_OFF:container.APPLIED_SLOT_OFF + 2] = slot.to_bytes(2, "big")
    header[container.APPLIED_DLS_OFF:container.APPLIED_DLS_OFF + 2] = dls
    header[container.APPLIED_PART_OFF:container.APPLIED_PART_OFF + 4] = part.to_bytes(4, "big")
    return bytes(header) + gzip.compress(xml, mtime=0)


class AppliedModuleForm(unittest.TestCase):
    def test_parse_fields_and_payload(self):
        c = container.parse_applied(applied_cmod())
        self.assertEqual((c.kind, c.slot, c.alpha_code, c.part_number, c.digest_ok),
                         ("applied", 0x05, "AB", 87846416, True))
        self.assertEqual(c.inner_xml, SAMPLE)

    def test_parse_any_recognizes_it(self):
        c = container.parse_any(applied_cmod())
        self.assertIsInstance(c, container.AppliedModule)
        # a CSM container and a bare XML must NOT be mistaken for the applied form
        self.assertIsInstance(container.parse_any(template()), container.Container)
        self.assertIsNone(container.parse_any(SAMPLE))

    def test_repack_is_byte_stable_and_reparses(self):
        c = container.parse_applied(applied_cmod())
        again = c.repack(c.inner_xml)
        self.assertEqual(again, applied_cmod())
        self.assertEqual(container.parse_applied(again).inner_xml, SAMPLE)

    def test_reseal_applied_rejects_wrong_header_len(self):
        with self.assertRaises(container.ContainerError):
            container.reseal_applied(b"\x00" * 13, SAMPLE)

    def test_service_loads_and_exports_applied(self):
        m = service.load_module("x.cmod", applied_cmod())
        self.assertEqual((m["meta"]["slot"], m["meta"]["alpha_code"], m["meta"]["part_number"]),
                         (0x05, "AB", 87846416))
        out = service.export_module(m["entries"], "container", applied_cmod(), safety_ack=True)
        self.assertEqual(container.parse_applied(out).inner_xml, SAMPLE)


class CalSetsDB(unittest.TestCase):
    def _db(self):
        import sqlite3
        import tempfile
        fd = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        fd.close()
        con = sqlite3.connect(fd.name)
        con.execute("CREATE TABLE AllCalSets (_id TEXT PRIMARY KEY, CalName TEXT, "
                    "CalDefFileName TEXT, CalType INT, CalValue, OverRiden INT)")
        con.executemany("INSERT INTO AllCalSets VALUES (?,?,?,?,?,?)", [
            ("_stockA", "StockA", "G1", 0, "false", 0),
            ("_ovr5a", "FiveA", "G1", 0, "true", 5),
            ("_ovr5b", "FiveB", "G2", 4, "2", 5),
            ("_ovr2a", "TwoA", "G3", 1, "99", 2),
        ])
        con.commit()
        con.close()
        return fd.name

    def test_overriden_is_the_owning_slot(self):
        db = self._db()
        self.assertEqual(calsetsdb.total(db), 4)
        self.assertEqual(calsetsdb.slot_summary(db), {0: 1, 2: 1, 5: 2})
        five = calsetsdb.overrides(db, slot=5)
        self.assertEqual([r.cal_id for r in five], ["_ovr5a", "_ovr5b"])
        self.assertTrue(all(r.overriding_slot == 5 and r.is_overridden for r in five))
        self.assertEqual(len(calsetsdb.overrides(db)), 3)  # all non-stock
        self.assertEqual(calsetsdb.row(db, "_stockA").overriding_slot, 0)
        self.assertIsNone(calsetsdb.row(db, "_missing"))

    def test_read_only_and_schema_guard(self):
        import sqlite3
        import tempfile
        with self.assertRaises(calsetsdb.CalSetsDBError):
            calsetsdb.slot_summary("/no/such/file.db")
        empty = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        empty.close()
        sqlite3.connect(empty.name).close()
        with self.assertRaises(calsetsdb.CalSetsDBError):
            calsetsdb.total(empty.name)  # no AllCalSets table


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from web.app import app
        cls.client = app.test_client()

    def test_pages_and_lookups(self):
        for url in ("/", "/help", "/static/editor.js", "/static/style.css",
                    "/api/caldef/groups", "/api/caldef/search?q=carplay",
                    "/api/caldef/entry?name=SXM_Enabled"):
            with self.client.get(url) as r:
                self.assertEqual(r.status_code, 200, url)

    def test_flask_comes_from_the_bundle(self):
        import flask
        self.assertTrue(Path(flask.__file__).is_relative_to(ROOT / "vendor"), flask.__file__)

    def test_ingest_then_export(self):
        r = self.client.post("/api/ingest", data={"file": (io.BytesIO(template()), "sample")})
        body = r.get_json()
        self.assertEqual((r.status_code, len(body["entries"])), (200, 404))
        req = {"entries": body["entries"], "format": "container", "template_b64": body["template_b64"]}
        refused = self.client.post("/api/export", json=req)
        self.assertEqual(refused.status_code, 400)
        self.assertIn("safety_ack", refused.get_json()["error"])
        ok = self.client.post("/api/export", json={**req, "safety_ack": True})
        self.assertEqual(container.parse(ok.data).inner_xml, SAMPLE)
        z = self.client.post("/api/export_zip", json={"safety_ack": True, "modules": [
            {"filename": "sample", "entries": body["entries"], "template_b64": body["template_b64"]}]})
        self.assertEqual(z.status_code, 200)

    def test_bad_requests_are_400(self):
        for payload in ([], {"entries": 3}, {"entries": [{}]},
                        {"entries": [], "format": "container", "template_b64": "!!"}):
            self.assertEqual(self.client.post("/api/export", json=payload).status_code, 400, payload)


def _appkit_problem():
    if sys.platform != "darwin":
        return "the desktop UI is macOS only"
    sys.path.append(str(ROOT / "vendor_mac"))
    try:
        import AppKit  # noqa: F401
        import objc    # noqa: F401
    except ImportError as e:
        return f"no usable PyObjC for this Python (needs 3.14): {e}"
    return None


class Desktop(unittest.TestCase):
    """Drives the real AppKit controller and controls without showing a window."""

    @classmethod
    def setUpClass(cls):
        problem = _appkit_problem()
        if problem:
            raise unittest.SkipTest(problem)
        import AppKit
        import gui
        cls.gui = gui
        AppKit.NSApplication.sharedApplication()

    def setUp(self):
        self.c = self.gui.Controller.alloc().init()

    def load(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample"
            path.write_bytes(template())
            self.c.load_paths([str(path)])
        return self.c

    def pick(self, predicate):
        c = self.c
        index = next(i for i, e in enumerate(c.current["entries"]) if predicate(e))
        c.select_entry(index)
        return index, c.current["entries"][index]

    def test_empty_state_disables_actions(self):
        self.assertFalse(self.c.empty.isHidden())
        for action in ("addEntry:", "exportXML:", "exportContainer:", "exportAll:"):
            self.assertFalse(self.c.allowed(action), action)

    def test_load_filter_and_switch(self):
        c = self.load()
        self.assertEqual(len(c.visible_indexes()), 404)
        self.assertTrue(c.allowed("exportContainer:"))
        index, e = self.pick(lambda e: e["type"] == "Boolean")
        old = e["value_raw"]
        c.switch.setState_(0 if old == "true" else 1)
        c.toggleValue_(c.switch)
        self.assertTrue(c.dirty and service.is_modified(e))
        c.scope = 1
        c.reload_entries()
        self.assertEqual(c.visible_indexes(), [index])
        c.select_entry(index)
        c.revertValue_(None)
        self.assertEqual(e["value_raw"], old)

    def test_enumeration_popup_and_inline_error(self):
        c = self.load()
        _, e = self.pick(lambda e: e["name"] == "GMBrand")
        self.assertFalse(c.popup.isHidden())
        target = next(o["value"] for o in e["enum_options"] if o["value"] != e["value_raw"])
        c.popup.selectItemAtIndex_([o["value"] for o in e["enum_options"]].index(target))
        c.chooseValue_(c.popup)
        self.assertEqual(e["value_raw"], target)
        _, number = self.pick(lambda e: e["type"] == "Integer")
        before = number["value_raw"]
        c.set_current_value("not a number")
        self.assertFalse(c.error_label.isHidden())
        self.assertEqual(number["value_raw"], before)

    def test_inspector_shows_known_effect_apart_from_description(self):
        c = self.load()
        _, e = self.pick(lambda e: e["known_effect"])
        shown = str(c.about.string())
        self.assertTrue(shown.startswith(e["description"]))
        self.assertIn("Calibration map", shown)
        _, e = self.pick(lambda e: e["editable"] and e["description"] and not e["known_effect"])
        self.assertIn(e["description"], str(c.about.string()))
        self.assertIn(e["reader_summary"], str(c.about.string()))

    def test_add_sheet_and_help(self):
        c = self.load()
        sheet = self.gui.AddSheet(c, c.current)
        sheet.search("carplay")
        self.assertGreater(len(sheet.results), 0)
        c.showHelp_  # selector exists
        self.assertIsNotNone(c.build_help())
        self.assertIn("Calibration slots", self.gui.overview_text())


if __name__ == "__main__":
    unittest.main()
