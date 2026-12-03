"""Offline unit coverage for the dashboard's filesystem logic (stdlib only; no core, no fastapi).

Proves:
  * a single container upload is stored under <root>/<id>/file/<sanitized name>.
  * a zip is extracted into <root>/<id>/pkg; a single wrapping folder is descended (cal discovery
    is not recursive); macOS metadata entries are dropped.
  * unsafe zips ('..', absolute, backslash, symlink, too many members, too large) are refused
    BEFORE anything is written, and the upload directory is removed.
  * upload ids are validated (no path components) on get/delete.
  * capture_file applies the avb._file_path rule: inside the capture dir, .pcap, no '..', no
    symlink escape, must exist.

Run: python -m unittest pibench.dashboard.test_files   (also collected by pytest)
"""
from __future__ import annotations

import io
import os
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pibench.dashboard import files


def _zip(entries: dict[str, bytes], symlinks: dict[str, str] | None = None) -> io.BytesIO:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
        for name, target in (symlinks or {}).items():
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, target)
    buf.seek(0)
    return buf


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "uploads"

    def tearDown(self):
        self.tmp.cleanup()

    def _dirs(self):
        return list(self.root.iterdir()) if self.root.exists() else []

    def test_single_file(self):
        meta = files.save_upload("../../evil name.csm.gz", io.BytesIO(b"\x1f\x8bdata"), self.root)
        self.assertEqual(meta["kind"], "file")
        self.assertEqual(meta["name"], "evil_name.csm.gz")
        p = Path(meta["path"])
        self.assertEqual(p.parent, self.root / meta["id"] / "file")
        self.assertEqual(p.read_bytes(), b"\x1f\x8bdata")
        self.assertEqual(files.get_upload(meta["id"], self.root)["path"], meta["path"])

    def test_zip_package_with_wrapper_folder(self):
        z = _zip({"pkg/87846384.csm.gz": b"a", "pkg/87846385.csm.gz": b"b",
                  "__MACOSX/pkg/._87846384.csm.gz": b"junk", "pkg/.DS_Store": b"x"})
        meta = files.save_upload("cal.zip", z, self.root)
        self.assertEqual(meta["kind"], "package")
        self.assertEqual(Path(meta["path"]), self.root / meta["id"] / "pkg" / "pkg")
        self.assertEqual(meta["files"], ["87846384.csm.gz", "87846385.csm.gz"])
        self.assertFalse((self.root / meta["id"] / "pkg" / "__MACOSX").exists())
        self.assertFalse(list((self.root / meta["id"]).glob("*.part")))

    def test_zip_flat(self):
        meta = files.save_upload("p.zip", _zip({"a.csm.gz": b"a"}), self.root)
        self.assertEqual(Path(meta["path"]), self.root / meta["id"] / "pkg")

    def _refused(self, name, stream):
        with self.assertRaises(files.FileRefused):
            files.save_upload(name, stream, self.root)
        self.assertEqual(self._dirs(), [], "nothing may be left on disk after a refusal")

    def test_zip_traversal_refused(self):
        self._refused("t.zip", _zip({"ok.csm.gz": b"a", "../../escape.txt": b"x"}))
        self.assertFalse((Path(self.tmp.name) / "escape.txt").exists())

    def test_zip_absolute_refused(self):
        self._refused("t.zip", _zip({"/etc/evil": b"x"}))

    def test_zip_backslash_refused(self):
        self._refused("t.zip", _zip({"..\\evil": b"x"}))

    def test_zip_symlink_refused(self):
        self._refused("t.zip", _zip({"a": b"x"}, symlinks={"link": "/etc/passwd"}))

    def test_zip_too_many_members(self):
        with mock.patch.object(files, "MAX_ZIP_MEMBERS", 2):
            self._refused("t.zip", _zip({"a": b"1", "b": b"2", "c": b"3"}))

    def test_zip_too_large(self):
        with mock.patch.object(files, "MAX_ZIP_TOTAL_BYTES", 10):
            self._refused("t.zip", _zip({"a": b"x" * 11}))

    def test_not_a_zip(self):
        self._refused("t.zip", io.BytesIO(b"not a zip"))

    def test_empty_and_oversize(self):
        self._refused("a.csm.gz", io.BytesIO(b""))
        with mock.patch.object(files, "MAX_FILE_BYTES", 4):
            self._refused("a.csm.gz", io.BytesIO(b"12345"))

    def test_bad_ids(self):
        for bad in ("../x", "", "A" * 32, "0" * 31, "/etc"):
            with self.assertRaises(files.FileRefused):
                files.get_upload(bad, self.root)
            with self.assertRaises(files.FileRefused):
                files.delete_upload(bad, self.root)

    def test_list_and_delete(self):
        m = files.save_upload("a.csm.gz", io.BytesIO(b"1"), self.root)
        self.assertEqual([u["id"] for u in files.list_uploads(self.root)], [m["id"]])
        self.assertTrue(files.delete_upload(m["id"], self.root))
        self.assertEqual(files.list_uploads(self.root), [])
        self.assertFalse(files.delete_upload(m["id"], self.root))

    def test_meta_pointing_outside_is_refused(self):
        m = files.save_upload("a.csm.gz", io.BytesIO(b"1"), self.root)
        mp = self.root / m["id"] / "meta.json"
        mp.write_text(mp.read_text().replace(m["path"], "/etc/passwd"))
        with self.assertRaises(files.FileRefused):
            files.get_upload(m["id"], self.root)

    def test_root_from_env(self):
        with mock.patch.dict(os.environ, {"PIBENCH_UPLOAD_DIR": "", "PIBENCH_STATE_DIR": "/s"}):
            self.assertEqual(files.upload_root(), Path("/s/uploads"))
        with mock.patch.dict(os.environ, {"PIBENCH_UPLOAD_DIR": "/u"}):
            self.assertEqual(files.upload_root(), Path("/u"))


class CaptureFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cap = Path(self.tmp.name) / "captures"
        self.cap.mkdir()
        (self.cap / "t1c1.pcap").write_bytes(b"pcap")
        (Path(self.tmp.name) / "outside.pcap").write_bytes(b"x")

    def tearDown(self):
        self.tmp.cleanup()

    def test_ok_by_name_and_path(self):
        want = Path(os.path.realpath(self.cap / "t1c1.pcap"))
        self.assertEqual(files.capture_file(str(self.cap), "t1c1.pcap"), want)
        self.assertEqual(files.capture_file(str(self.cap), str(self.cap / "t1c1.pcap")), want)

    def test_refusals(self):
        for raw in ("../outside.pcap", str(self.cap / ".." / "outside.pcap"),
                    str(Path(self.tmp.name) / "outside.pcap"), "t1c1.txt", "missing.pcap",
                    "sub/t1c1.pcap", "", "a\x00.pcap"):
            with self.assertRaises(files.FileRefused, msg=raw):
                files.capture_file(str(self.cap), raw)

    def test_symlink_escape_refused(self):
        os.symlink(Path(self.tmp.name) / "outside.pcap", self.cap / "link.pcap")
        with self.assertRaises(files.FileRefused):
            files.capture_file(str(self.cap), "link.pcap")

    def test_list(self):
        (self.cap / "notes.txt").write_text("x")
        self.assertEqual([f["name"] for f in files.list_capture_files(str(self.cap))],
                         ["t1c1.pcap"])


if __name__ == "__main__":
    unittest.main()
