"""Calibration coordinator: the proven SocketCAN calibration write/verify/613-614 test runs as a
SUBPROCESS, and the daemon YIELDS the core's exclusive can0 lease to it for the bus-side work --
exactly the ELK seam (elk.py), with two deliberate differences.

Why off-loop: the write (tools/bench/bench_can/calibration_write_can0.py) spins up its own
full-profile replay thread, a ~100 ms 0x284/0x20D precondition injector, and a UDS 34/36/37
TransferData stream inside one open programming session -- tens of seconds of blocking CAN IO on
several threads. On the core's single event loop that would freeze the keepalive + RX fan-out. So
calibration is always a subprocess, supervised here, with the core SILENT (lease held) for the
whole write.

The seam (what cal.test / cal.write / cal.verify do):
  acquire the core's exclusive lease (`async with manager.lease(...)` -> keepalive pauses, the core
  is SILENT) -> run calibration_write_can0.py `<mode> --no-lock --json-out <tmp>` as a subprocess
  (it must NOT stop the old pibench-can-keepalive.service or grab the can0 schedule lock: the core
  already owns the bus) -> read its JSON result file -> release the lease (guaranteed by the async
  context manager, even on error/timeout).

Two differences from ELK:
  * genuine vs MODIFIED is decided by the PACKAGE BYTES, not an arg/toggle: cal.preview / cal.write
    load each part-number-named container in-process (the proven cw5.load_container, stdlib-only)
    and hash-match it against the pinned stock reference. --modified is passed to the subprocess
    only when a selected member does NOT hash-match stock (its write then routes through the
    0x613/0x614 VIP header-verifier override path for modified/custom containers).
  * a cal write does NOT reboot the SoC -- the radio stays up. So, unlike elk.enter, the keepalive
    is NOT stopped under the lease and there is NO deenergize: releasing the lease resumes the
    keepalive and the bench returns to its prior energized state.

Ops:
  cal.test     non-destructive 0x613/0x614 VIP dev-link health check (calibration_write_can0.py
               test613): connect the dev link, read+verify the two verifier words. No override,
               no write, no restore. Lease-wrapped (it uses the bus); no confirm.
  cal.preview  NON-destructive, NO bus: load package_dir and report genuine (all members
               hash-match stock) vs modified/custom (list which differ), the slots, and that a
               modified write will use the 0x613/0x614 override. The safety preview before a write.
  cal.write    DESTRUCTIVE persistent calibration write + F182 verify (mode="package"). Daemon-
               gated (confirm + energized + radio-responding + a loadable package). Lease-wrapped
               for the WHOLE write; stays energized afterward.
  cal.verify   non-destructive F182 readback (mode="verify"). Lease-wrapped.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from .base import Coordinator

# Stock LTZ calibration reference: slot(hex) -> (GM part number, unwrapped-CSM SHA-256). PROMOTED
# (pibench promotes proven data rather than importing the old dashboard) verbatim from
# tools/bench/pi_dashboard/backend/ltz_ref.py LTZ_REFERENCE, itself transcribed from
# tools/mdi2_client/mdi2/ltz_reference_manifest.py. A package member is GENUINE/stock iff its bytes
# unwrap (cw5.load_container) to exactly this SHA for its part; anything else is a MODIFIED/custom
# container whose write must go through the 0x613/0x614 VIP override. The HASHING is the existing
# logic (sha256 of the proven loader's output), not a new scheme; only this pinned table is copied.
STOCK_SLOT_SHA: dict[str, tuple[str, str]] = {
    "02": ("87863250", "604f34c19822f204a852a252b601fb1d9b3dc425a989a9a41a807864a509b286"),
    "03": ("84517309", "79167d182ca5cde22b8e8da80e61f2058f3d20d5dd595158970cdea914118f4d"),
    "04": ("85045371", "27aa0cb3427225518e51cd1a5c53d6139462609ea11df106bf27bde2a7136231"),
    "05": ("87846416", "7d58ff19805c296463fcd6764a1b9cb08028f905c91a2d5d89b4fc7f114dbb5e"),
    "06": ("87846371", "d34e1deaaf748e8c27b6d9980856e2236d4614223686288f4ebd340b2bbbacf7"),
    "07": ("85783460", "37756273d117233e0ccd503606bbdefe3524a7b55cc1834c34d93eaf5e565ace"),
    "08": ("87846432", "c97114731de14bc5f748f98ed10f931fb5e0a432b40bb1e75c01efd43b7055b4"),
    "09": ("87846376", "1af636050a32ae729a7a21a29212943ff98fc2ea8798823f9c8f285772a97e2c"),
    "0A": ("87846368", "0c5f7a1aa31b1c6551a34b04df32368f2913a02d3d4dcc798fbb345511038cb0"),
    "0B": ("86292118", "0dfe3c339a14811d8a2ac6aeebfae04f5f27ae720d60fca7cb60096a5c22b789"),
    "0C": ("85102312", "c8c36547fa2292b5aed6bb58b063e34da8b4490c60747dee5c40e50f6edf532e"),
    "0D": ("87846384", "3af4aa72d303dff844659ccb90d7d1514436c47412b7f8e0162a75a9d7198b1e"),
    "0E": ("84517418", "a07d08ead8cb96147cf2a8ff31788b0e22e76e961ffce0516918e37f26a824cf"),
    "0F": ("87846380", "2e6f8247aecfdfc32997fbd3779c1917c7360579484de39b21f757d1d2740f53"),
}

TEST_TIMEOUT_S = 60.0
WRITE_TIMEOUT_S = 300.0    # the proven package write is ~15-20 s of UDS + bus setup; headroom.
VERIFY_TIMEOUT_S = 120.0

GENUINE_PATH = "genuine"
MODIFIED_PATH = "modified (0x613/0x614 override)"


class CalCoordinator(Coordinator):
    name = "cal"

    def __init__(self, state, manager=None) -> None:
        super().__init__(state)
        # The CanBusManager: needed to YIELD the exclusive can0 lease to the subprocess so the
        # keepalive pauses and the core is silent during the write/verify/dev-link transaction.
        self.manager = manager

    def describe(self) -> str:
        return ("cal.test (613/614 VIP dev-link health check) and cal.verify (F182 readback) are "
                "non-destructive; cal.write is a DESTRUCTIVE persistent calibration flash + F182 "
                "verify. All take the core's exclusive lease (keepalive pauses) and run "
                "calibration_write_can0.py --no-lock off-loop; the SoC is NOT rebooted (stays "
                "energized). cal.preview classifies a package (genuine vs 0x613/0x614-override "
                "modified) in-process with no bus")

    async def handle(self, op: str) -> dict:
        return {"ok": False, "error": f"cal has no handle op {op!r}"}

    # ----- in-process container classification (no bus, proven loader) ------------------
    @staticmethod
    def _bench_can_dir() -> str:
        """Where calibration_write_can0.py + calibration_write_can5.py (and can0_radio/can0_dev,
        which the write imports) live. Relative to this package by default
        (<repo>/tools/bench/bench_can); override with PIBENCH_BENCH_CAN_DIR (set by the deploy, the
        same placeholder the ELK seam uses -- the caltool dir is NOT needed: the write path imports
        only bench_can modules, and classification reuses cw5.load_container from this same dir)."""
        env = os.environ.get("PIBENCH_BENCH_CAN_DIR")
        if env:
            return env
        return str(Path(__file__).resolve().parents[3] / "tools" / "bench" / "bench_can")

    def _load_container(self, path: Path) -> bytes:
        """The PROVEN loader: gzip-unwrap + CSM validation. Imported in-process from
        calibration_write_can5 (stdlib-only to import). Overridable in tests."""
        import importlib

        bc = self._bench_can_dir()
        if bc not in sys.path:
            sys.path.insert(0, bc)
        cw5 = importlib.import_module("calibration_write_can5")
        return cw5.load_container(path)

    def _classify(self, package_dir: str, only: list[str] | None = None) -> dict:
        """NON-destructive, NO bus: for every stock slot whose part-number container is present in
        package_dir (optionally restricted to `only`), load it with the proven loader and hash-match
        the unwrapped bytes against the pinned stock SHA. A member that matches is genuine/stock; a
        member that does not (edited/custom) is modified and forces the 0x613/0x614 override path.

        package_genuine == all SELECTED present members are genuine (mirrors the dashboard: if any
        selected module is modified, the whole write uses the override). `ok` is False (and nothing
        is writeable) when the dir is absent, no member is present, or a selected member fails to
        load -- the daemon write-gate refuses on `ok` False."""
        import hashlib

        pdir = Path(package_dir)
        want = [s.upper() for s in only] if only else None
        if want:
            unknown = [s for s in want if s not in STOCK_SLOT_SHA]
            if unknown:
                return {"ok": False, "package_dir": str(pdir), "exists": pdir.is_dir(),
                        "slots": [], "genuine": False, "members": [], "modified_slots": [],
                        "write_path": None,
                        "error": f"unknown slot(s) {', '.join(unknown)} (not a stock cal slot)"}
        if not pdir.is_dir():
            return {"ok": False, "package_dir": str(pdir), "exists": False, "slots": [],
                    "genuine": False, "members": [], "modified_slots": [], "write_path": None,
                    "error": f"package_dir does not exist or is not a directory: {pdir}"}

        slots = want if want is not None else sorted(STOCK_SLOT_SHA)
        members: list[dict] = []
        load_error = None
        for slot in slots:
            part, stock_sha = STOCK_SLOT_SHA[slot]
            path = pdir / part
            if not path.is_file():
                members.append({"slot": slot, "part": part, "present": False,
                                "genuine": None, "error": "file not found"})
                continue
            try:
                data = self._load_container(path)
            except Exception as e:  # noqa: BLE001 -- a bad/corrupt container must not write
                load_error = load_error or f"{part}: {type(e).__name__}: {e}"
                members.append({"slot": slot, "part": part, "present": True, "genuine": None,
                                "error": f"load failed: {type(e).__name__}: {e}"})
                continue
            genuine = hashlib.sha256(data).hexdigest() == stock_sha
            members.append({"slot": slot, "part": part, "present": True, "genuine": genuine})

        present = [m for m in members if m["present"]]
        present_slots = [m["slot"] for m in present]
        loadable = [m for m in present if m["genuine"] is not None]
        modified_slots = [m["slot"] for m in loadable if m["genuine"] is False]
        package_genuine = bool(loadable) and all(m["genuine"] for m in loadable)
        ok = bool(present) and load_error is None
        err = load_error
        if not present:
            err = (f"no stock calibration containers found in {pdir} (expected part-number-named "
                   "files, e.g. 87863250)")
        return {"ok": ok, "package_dir": str(pdir), "exists": True, "slots": present_slots,
                "genuine": package_genuine, "modified_slots": modified_slots, "members": members,
                "write_path": None if not present else (GENUINE_PATH if package_genuine
                                                        else MODIFIED_PATH),
                "error": err}

    # ----- subprocess seam (lease-wrapped) ----------------------------------------------
    @staticmethod
    def _cal_python() -> str:
        """The interpreter that has python-can + can-isotp (the deploy venv). On the Pi the core
        runs under that venv, so sys.executable is it; override with PIBENCH_CAL_PYTHON, or fall
        back to the ELK override so a single deploy env can set both."""
        return (os.environ.get("PIBENCH_CAL_PYTHON")
                or os.environ.get("PIBENCH_ELK_PYTHON") or sys.executable)

    def _argv(self, mode: str, package_dir: str, out_path: str, *, iface: str,
              modified: bool = False, slots: list[str] | None = None) -> list[str]:
        argv = [self._cal_python(), str(Path(self._bench_can_dir()) / "calibration_write_can0.py"),
                mode, "--no-lock", "--iface", iface, "--package-dir", package_dir,
                "--json-out", out_path]
        profile = os.environ.get("PIBENCH_HARNESS_PROFILE")
        if profile:
            argv += ["--profile", profile]
        if slots:
            argv += ["--only", ",".join(s.upper() for s in slots)]
        if mode == "package" and modified:
            # Only when the loaded package is actually modified: route through the VIP override.
            argv.append("--modified")
        return argv

    async def _exec_tool(self, argv: list[str], cwd: str, env: dict, timeout: float,
                         out_path: str) -> dict:
        """Run calibration_write_can0.py off-loop. It streams progress to stdout and writes its
        JSON RESULT to --json-out (so unlike can0_elk.py the result is read from the file, not
        parsed off stdout). Never raises; returns rc/stdout/stderr/result. (Patched in tests.)"""
        import contextlib

        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=cwd, env=env,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        except (FileNotFoundError, OSError) as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "argv": argv}
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
            return {"ok": False, "error": f"timeout after {timeout}s", "argv": argv}
        result = None
        try:
            text = Path(out_path).read_text()
            result = json.loads(text) if text.strip() else None
        except (OSError, ValueError):
            result = None
        return {"ok": proc.returncode == 0, "rc": proc.returncode, "argv": argv,
                "result": result,
                "stdout": out.decode(errors="replace"), "stderr": err.decode(errors="replace")}

    async def _run_tool(self, mode: str, *, iface: str, package_dir: str, timeout: float,
                        modified: bool = False, slots: list[str] | None = None) -> dict:
        """YIELD the exclusive lease to the calibration_write_can0.py subprocess (keepalive pauses),
        run it, read its JSON result file, then release the lease (the async CM guarantees release
        even on error/timeout). No reboot and NO quiesce hook: the radio stays up, so the keepalive
        simply resumes when the lease releases.

        Returns {ok, result|error, argv, stderr, rc, leased}. `leased` is False only if we could not
        take the bus (no manager) -- then no subprocess ran and nothing was sent."""
        if self.manager is None:
            return {"ok": False, "error": "cal coordinator has no can0 manager; cannot take the "
                    "lease", "leased": False, "result": None}
        fd, out_name = tempfile.mkstemp(prefix=f"pibench_cal_{mode}_", suffix=".json")
        os.close(fd)
        argv = self._argv(mode, package_dir, out_name, iface=iface, modified=modified, slots=slots)
        cwd = self._bench_can_dir()
        env = dict(os.environ, PIBENCH_CORE_OWNS_CAN="1")   # belt-and-suspenders with --no-lock
        try:
            async with self.manager.lease(f"cal-{mode}"):
                r = await self._exec_tool(argv, cwd, env, timeout, out_name)
        finally:
            import contextlib
            with contextlib.suppress(OSError):
                os.unlink(out_name)
        return {"ok": bool(r.get("ok") and (r.get("result") or {}).get("ok")),
                "result": r.get("result"), "argv": argv, "error": r.get("error"),
                "stderr": r.get("stderr"), "rc": r.get("rc"), "leased": True}

    # ----- ops --------------------------------------------------------------------------
    async def preview(self, package_dir: str, slots: list[str] | None = None) -> dict:
        """NON-destructive, NO bus, NO lease: classify the package from its own bytes. The safety
        preview before any write -- shows genuine vs modified/custom, which slots, and that a
        modified write routes through the 0x613/0x614 VIP override path for custom containers."""
        c = self._classify(package_dir, only=slots)
        out = {"ok": c["ok"], "destructive": False, "package_dir": c["package_dir"],
               "exists": c["exists"], "slots": c["slots"], "genuine": c["genuine"],
               "modified_slots": c["modified_slots"], "members": c["members"],
               "write_path": c["write_path"], "error": c["error"], "leased": False}
        if c["ok"] and not c["genuine"]:
            out["note"] = ("MODIFIED/custom package: a write sets the header-verifier words over "
                           "the 0x613/0x614 VIP dev interface so a custom container is accepted (the "
                           f"0x613/0x614 override path) for slot(s) {', '.join(c['modified_slots'])}. "
                           "A bad container can brick the module.")
        elif c["ok"]:
            out["note"] = ("genuine/stock package: every selected member hash-matches the pinned "
                           "stock reference; the write uses the ordinary path (no 0x613/0x614).")
        return out

    async def test(self, iface: str = "can0") -> dict:
        """Non-destructive 0x613/0x614 VIP dev-link health check (test613): connect + read/verify
        the two verifier words. Lease-wrapped (it uses the bus); no write/override/restore."""
        r = await self._run_tool("test613", iface=iface, package_dir=self._bench_can_dir(),
                                 timeout=TEST_TIMEOUT_S)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": False, "test": res, "leased": r.get("leased"),
                "error": r.get("error"), "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    async def write(self, package_dir: str, slots: list[str] | None = None) -> dict:
        """DESTRUCTIVE persistent calibration write + F182 verify (the daemon has already enforced
        confirm + energized + radio-responding + a loadable package). genuine vs modified is decided
        HERE from the package bytes (not an arg): --modified is passed to the subprocess only when a
        selected member does not hash-match stock. Lease-wrapped for the whole write; the SoC is NOT
        rebooted, so no keepalive stop and no deenergize -- releasing the lease resumes the keepalive
        and the bench stays energized."""
        c = self._classify(package_dir, only=slots)
        modified = c["ok"] and not c["genuine"]
        r = await self._run_tool("package", iface="can0", package_dir=package_dir,
                                 timeout=WRITE_TIMEOUT_S, modified=modified, slots=slots)
        res = r.get("result") or {}
        out = {"ok": r["ok"], "destructive": True, "write_path": c["write_path"],
               "genuine": c["genuine"], "slots": c["slots"], "modified_slots": c["modified_slots"],
               "write": res, "leased": r.get("leased"),
               "error": r.get("error") or (None if r["ok"] else res.get("error")),
               "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}
        if modified:
            out["vip_override"] = True
            out["note"] = ("MODIFIED write: sets the header-verifier words over the 0x613/0x614 VIP "
                           "dev interface first so a custom container is accepted (the 0x613/0x614 "
                           f"override path) for slot(s) {', '.join(c['modified_slots'])}. A bad "
                           "container can brick the module.")
        return out

    async def verify(self, package_dir: str, slots: list[str] | None = None,
                     iface: str = "can0") -> dict:
        """Non-destructive F182 readback (mode="verify"): compare each slot's live calibration
        identity against its on-disk container. Lease-wrapped; no write."""
        r = await self._run_tool("verify", iface=iface, package_dir=package_dir,
                                 timeout=VERIFY_TIMEOUT_S, slots=slots)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": False, "verify": res, "leased": r.get("leased"),
                "error": r.get("error") or (None if r["ok"] else res.get("error")),
                "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}


def _tail(s, n: int = 800):
    """Keep subprocess stderr bounded in the IPC reply."""
    if not s:
        return None
    s = str(s)
    return s if len(s) <= n else "..." + s[-n:]
