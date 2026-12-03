"""Filesystem logic for the dashboard: calibration uploads (single container or zipped package)
and read-only pcap downloads from the T1 capture directory. stdlib only; no fastapi import so it
is unit-testable on its own (test_files.py).

Uploads live under upload_root() = $PIBENCH_UPLOAD_DIR, else <$PIBENCH_STATE_DIR or
/var/lib/pibench>/uploads. Each upload is one directory named by a uuid4 hex id:
  <root>/<id>/meta.json            {"id", "kind": "file"|"package", "name", "path", "files", ...}
  <root>/<id>/file/<name>          kind=file    -> pass as cal.* file=<path>
  <root>/<id>/pkg/...              kind=package -> pass as cal.* package_dir=<path>
The id is the only handle the browser holds; the path given to the core is always derived here.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath

MAX_FILE_BYTES = 64 << 20          # one uploaded file (container or zip)
MAX_ZIP_MEMBERS = 512
MAX_ZIP_TOTAL_BYTES = 256 << 20    # sum of uncompressed member sizes
_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_NAME_OK = re.compile(r"[^A-Za-z0-9._-]")


class FileRefused(ValueError):
    """A request the dashboard will not act on (bad name, unsafe archive, outside a dir)."""


def upload_root() -> Path:
    env = os.environ.get("PIBENCH_UPLOAD_DIR")
    if env:
        return Path(env)
    return Path(os.environ.get("PIBENCH_STATE_DIR") or "/var/lib/pibench") / "uploads"


def safe_name(name: str) -> str:
    """Basename only, restricted to [A-Za-z0-9._-]; never empty, never a dot-name."""
    base = PurePosixPath(str(name).replace("\\", "/")).name
    base = _NAME_OK.sub("_", base).lstrip(".")
    return base[:128] or "upload.bin"


def _check_id(upload_id: str) -> str:
    if not isinstance(upload_id, str) or not _ID_RE.match(upload_id):
        raise FileRefused("upload id must be 32 lowercase hex characters")
    return upload_id


def _is_macos_junk(parts: tuple[str, ...]) -> bool:
    return parts[0] == "__MACOSX" or parts[-1].startswith("._") or parts[-1] == ".DS_Store"


def validate_zip(zf: zipfile.ZipFile, dest: Path) -> list[tuple[zipfile.ZipInfo, Path]]:
    """Check EVERY member before anything is written. Refuses absolute names, '..', drive
    letters/backslashes, symlinks and other non-regular entries, any resolved target outside
    dest, too many members, and an uncompressed total over the cap. Returns the (member, target)
    pairs of the regular files to extract (directories and macOS metadata are dropped)."""
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_MEMBERS:
        raise FileRefused(f"zip has {len(infos)} members (max {MAX_ZIP_MEMBERS})")
    base = Path(os.path.realpath(dest))
    total = 0
    out: list[tuple[zipfile.ZipInfo, Path]] = []
    for info in infos:
        raw = info.filename
        if "\x00" in raw or "\\" in raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
            raise FileRefused(f"unsafe zip member name {raw!r}")
        parts = PurePosixPath(raw).parts
        if not parts or ".." in parts:
            raise FileRefused(f"unsafe zip member name {raw!r}")
        mode = (info.external_attr >> 16) & 0xFFFF
        if mode and stat.S_ISLNK(mode):
            raise FileRefused(f"zip member {raw!r} is a symlink")
        if info.is_dir():
            continue
        if stat.S_IFMT(mode) and not stat.S_ISREG(mode):   # no type bits = plain (DOS) entry
            raise FileRefused(f"zip member {raw!r} is not a regular file")
        target = Path(os.path.realpath(base.joinpath(*parts)))
        if target == base or base not in target.parents:
            raise FileRefused(f"zip member {raw!r} escapes the extraction directory")
        total += info.file_size
        if total > MAX_ZIP_TOTAL_BYTES:
            raise FileRefused(f"zip expands to more than {MAX_ZIP_TOTAL_BYTES} bytes")
        if _is_macos_junk(parts):
            continue
        out.append((info, target))
    if not out:
        raise FileRefused("zip contains no files")
    return out


def _package_root(pkg: Path) -> Path:
    """cal discovery is NOT recursive (it scans the files directly in package_dir), so descend
    through a zip's single wrapping folder(s) to the directory that holds the files."""
    cur = pkg
    for _ in range(8):
        entries = [p for p in cur.iterdir()]
        if any(p.is_file() for p in entries):
            return cur
        dirs = [p for p in entries if p.is_dir()]
        if len(dirs) != 1:
            return cur
        cur = dirs[0]
    return cur


def save_upload(filename: str, data_stream, root: Path | None = None) -> dict:
    """Store one uploaded file. A '.zip' (that really is a zip) becomes a package directory;
    anything else is kept as a single container file. data_stream: a binary file-like object.
    Nothing is left on disk if validation fails."""
    root = Path(root) if root is not None else upload_root()
    name = safe_name(filename)
    uid = uuid.uuid4().hex
    udir = root / uid
    udir.mkdir(parents=True, exist_ok=False)
    try:
        raw = udir / ("upload.zip.part" if name.lower().endswith(".zip") else "upload.part")
        size = 0
        with open(raw, "wb") as f:
            while True:
                chunk = data_stream.read(1 << 20)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise FileRefused(f"upload larger than {MAX_FILE_BYTES} bytes")
                f.write(chunk)
        if size == 0:
            raise FileRefused("empty upload")
        meta = {"id": uid, "name": name, "size": size, "uploaded": time.time()}
        if name.lower().endswith(".zip"):
            if not zipfile.is_zipfile(raw):
                raise FileRefused(f"{name} is not a valid zip archive")
            pkg = udir / "pkg"
            pkg.mkdir()
            with zipfile.ZipFile(raw) as zf:
                members = validate_zip(zf, pkg)
                for info, target in members:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
            raw.unlink()
            proot = _package_root(pkg)
            meta.update(kind="package", path=str(proot),
                        files=sorted(p.name for p in proot.iterdir() if p.is_file()))
        else:
            fdir = udir / "file"
            fdir.mkdir()
            dest = fdir / name
            raw.rename(dest)
            meta.update(kind="file", path=str(dest), files=[name])
        (udir / "meta.json").write_text(json.dumps(meta))
        return meta
    except BaseException:
        shutil.rmtree(udir, ignore_errors=True)
        raise


def list_uploads(root: Path | None = None) -> list[dict]:
    root = Path(root) if root is not None else upload_root()
    out = []
    if not root.is_dir():
        return out
    for d in root.iterdir():
        if d.is_dir() and _ID_RE.match(d.name):
            try:
                out.append(json.loads((d / "meta.json").read_text()))
            except (OSError, ValueError):
                continue
    return sorted(out, key=lambda m: m.get("uploaded", 0), reverse=True)


def get_upload(upload_id: str, root: Path | None = None) -> dict:
    root = Path(root) if root is not None else upload_root()
    d = root / _check_id(upload_id)
    try:
        meta = json.loads((d / "meta.json").read_text())
    except (OSError, ValueError) as e:
        raise FileRefused(f"no upload {upload_id}") from e
    real = Path(os.path.realpath(meta.get("path", "")))
    if Path(os.path.realpath(d)) not in real.parents:
        raise FileRefused(f"upload {upload_id} metadata points outside its directory")
    return meta


def delete_upload(upload_id: str, root: Path | None = None) -> bool:
    root = Path(root) if root is not None else upload_root()
    d = root / _check_id(upload_id)
    if not d.is_dir():
        return False
    shutil.rmtree(d)
    return True


def capture_file(capture_dir: str, raw: str) -> Path:
    """Same rule as the core's avb._file_path: absolute, no '..', .pcap/.cap suffix, and the
    realpath inside realpath(capture_dir). A bare name is taken relative to capture_dir. Must be
    an existing regular file."""
    raw = str(raw)
    if "\x00" in raw or not raw:
        raise FileRefused("bad capture file name")
    p = Path(raw)
    if not p.is_absolute():
        if "/" in raw or "\\" in raw:
            raise FileRefused("a relative capture name must be a bare file name")
        p = Path(capture_dir) / raw
    if ".." in p.parts:
        raise FileRefused("capture path must not contain '..'")
    if p.suffix.lower() not in (".pcap", ".cap"):
        raise FileRefused("capture file must end in .pcap")
    base = Path(os.path.realpath(capture_dir))
    real = Path(os.path.realpath(p))
    if base != real.parent and base not in real.parents:
        raise FileRefused(f"capture file must be inside the T1 capture directory {base}")
    if not real.is_file():
        raise FileRefused(f"no such capture file {real.name}")
    return real


def list_capture_files(capture_dir: str) -> list[dict]:
    base = Path(capture_dir)
    if not base.is_dir():
        return []
    out = []
    for p in base.iterdir():
        if p.is_file() and p.suffix.lower() in (".pcap", ".cap"):
            st = p.stat()
            out.append({"name": p.name, "path": str(p), "size_bytes": st.st_size,
                        "mtime": st.st_mtime})
    return sorted(out, key=lambda m: m["mtime"], reverse=True)
