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
    0x613/0x614 VIP XCP RAM-write path, setting the header-verifier words for modified/custom
    containers).
  * cal.write issues no ECUReset of its own (unlike elk.enter), so the keepalive is NOT stopped
    under the lease and there is NO deenergize: releasing the lease resumes the keepalive. But the
    radio does NOT stay up -- a full write ends with the VIP's OWN coordinated apply-reset
    (IPC_ID_RequestEmergencyUnmount -> ShutdownType 2 -> VIP software reset; see
    platform/vip_ipc_ghs.md 2.5, bench-captured 2026-12-02). The SoC reboots, re-reads the new
    calibration (GetCal 0..14), then powers down unless a Run power mode is held. The DAEMON runs
    the shared VIP-reset recovery (core/recovery.py) after an ok MODIFIED-path write; a genuine
    write is not auto-recovered (no capture of one either way; see Daemon._cal_write).

Ops:
  cal.test     non-destructive 0x613/0x614 VIP dev-link health check (calibration_write_can0.py
               test613): connect the dev link, read+verify the two verifier words. No RAM write,
               no UDS write, no restore. Lease-wrapped (it uses the bus); no confirm.
  cal.preview  NON-destructive, NO bus: load package_dir and report genuine (all members
               hash-match stock) vs modified/custom (list which differ), the slots, and that a
               modified write will use the 0x613/0x614 XCP RAM write. The safety preview before a write.
  cal.write    DESTRUCTIVE persistent calibration write (mode="package"); no F182 verify runs here
               (call cal.verify separately -- and note its readback is header-only, not a check of
               the override values). Daemon-gated (confirm + energized + radio-responding + a
               loadable package). Lease-wrapped for the WHOLE write; no deenergize here (the daemon
               runs the VIP-reset recovery after an ok modified-path write).
  cal.verify   non-destructive F182 readback (mode="verify"). Lease-wrapped.

  factory.reset       DESTRUCTIVE + IRREVERSIBLE full AAOS user-data wipe. Runs the bench-proven
               tools/bench/bench_can/factory_reset_can0.py --confirm off-loop (RID 0x0247
               RoutineControl start over CAN-UDS: 10 03 / 27 01 / 27 02+DEGENERATE_KEY / 31 01 02
               47, behind the modified-0x20D byte4 bits5-7=2 VIP gate). Daemon-gated (confirm +
               energized + radio-responding). Lease-wrapped; a GENUINE 71 01 02 47 then triggers
               the VIP's own apply-reset/reboot, so the daemon auto-recovers (re-energize + Run
               power mode). Routine, gate value and UDS sequence trace to
               research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md (zero-guessing: no byte
               is restated from memory here).
  factory.reset.test  NON-destructive dry run: the SAME script WITHOUT --confirm -- it opens the
               extended session + level-1 SecurityAccess and stops BEFORE the destructive
               31 01 02 47, reporting the SecurityAccess outcome. Lease-wrapped; no confirm, no
               recovery.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import time
from pathlib import Path

from .base import Coordinator

# Stock LTZ calibration reference: slot(hex) -> (GM part number, unwrapped-CSM SHA-256). PROMOTED
# (pibench promotes proven data rather than importing the old dashboard) verbatim from
# tools/bench/pi_dashboard/backend/ltz_ref.py LTZ_REFERENCE, itself transcribed from
# tools/mdi2_client/mdi2/ltz_reference_manifest.py. A package member is GENUINE/stock iff its bytes
# unwrap (cw5.load_container) to exactly this SHA for its part; anything else is a MODIFIED/custom
# container whose write must go through the 0x613/0x614 VIP XCP RAM write. The HASHING is the existing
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
ERASE_TIMEOUT_S = 60.0     # a 4-step UDS routine (10 03 / 27 01 / 27 02 / 31 01 02 49); headroom.
FACTORY_RESET_TIMEOUT_S = 120.0   # full-profile replay admission + settle + 4-step UDS, each
                                  # step capped at the script's own 8 s UDS timeout; headroom.

GENUINE_PATH = "genuine"
MODIFIED_PATH = "modified (0x613/0x614 XCP write)"


# --- UDS ECUReset on raw CAN (can0) to the VIP, ECU 0x80 -----------------------------------------
# PROMOTED VERBATIM (addressing, ISO-TP single-frame framing, 10 03 -> 11 01 sequence) from
# tools/bench/pi_dashboard/backend/can_uds.py -- the core must not import the pi_dashboard package
# (relative imports won't load on the core path), so the proven logic is copied here the way
# STOCK_SLOT_SHA was. Bench-verified 2026-11-27 (diagnostics/GM_CAN_UDS_REFERENCE.md sec 13e):
#   GMLAN extended 29-bit, request 0x14DA80F1 / response 0x14DAF180 (ECU target 0x80, tester 0xF1).
#   default session:  02 11 01 -> 7F 11 7F (serviceNotSupportedInActiveSession) -- no reset.
#   extended session: 02 10 03 -> 50 03 00 64 01 F4 ; then 02 11 01 -> 51 01 and the VIP reboots
#   (BRR_RESET_REASON_VIP_SOFTWARE). So 10 03 MUST precede 11 01. Single-frame only (<=7 bytes).
ECU_REQ_ID = 0x14DA80F1
ECU_RESP_ID = 0x14DAF180
_ECU_FRAME = struct.Struct("=IB3x8s")
_ECU_PAD = 0x00
_ECU_P2_STAR_S = 5.0   # from the 50 03 response: P2*max = 0x01F4 * 10 ms

# Minimal UDS negative-response-code names (promoted; only for nicer reset error text).
_NRC_NAMES = {0x11: "serviceNotSupported", 0x12: "subFunctionNotSupported",
              0x13: "incorrectMessageLengthOrInvalidFormat", 0x22: "conditionsNotCorrect",
              0x31: "requestOutOfRange", 0x33: "securityAccessDenied",
              0x7E: "subFunctionNotSupportedInActiveSession",
              0x7F: "serviceNotSupportedInActiveSession",
              0x78: "requestCorrectlyReceivedResponsePending"}


def _ecu_open(iface: str) -> socket.socket:
    s = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    s.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                 struct.pack("=II", ECU_RESP_ID | socket.CAN_EFF_FLAG,
                             socket.CAN_EFF_MASK | socket.CAN_EFF_FLAG))
    s.bind((iface,))
    return s


def _ecu_exchange(s: socket.socket, payload: bytes, timeout_s: float = 1.0) -> dict:
    """Send one single-frame UDS request to ECU 0x80; return the first final (non-0x78) response.
    Verbatim port of can_uds._exchange (single-frame ISO-TP, stray-frame skipping, P2* wait)."""
    if not 1 <= len(payload) <= 7:
        raise ValueError("single-frame payload must be 1..7 bytes")
    data = (bytes([len(payload)]) + payload).ljust(8, bytes([_ECU_PAD]))
    s.send(_ECU_FRAME.pack(ECU_REQ_ID | socket.CAN_EFF_FLAG, 8, data))
    out = {"request_hex": payload.hex(" ").upper(), "frame_hex": data.hex(" ").upper()}
    deadline = time.monotonic() + timeout_s
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            out.update(ok=False, response_hex=None,
                       error=f"no response from {ECU_RESP_ID:08X} within {timeout_s}s")
            return out
        s.settimeout(remaining)
        try:
            _, dlc, raw = _ECU_FRAME.unpack(s.recv(_ECU_FRAME.size))
        except socket.timeout:
            continue
        n = raw[0]
        if n > 7 or n == 0:
            out.update(ok=False, response_hex=raw[:dlc].hex(" ").upper(),
                       error="not a single-frame ISO-TP response")
            return out
        resp = raw[1:1 + n]
        sid = payload[0]
        # Only a response to THIS request counts (positive SID+0x40, or 7F <SID> <NRC>); skip strays.
        if resp[0] != sid + 0x40 and not (resp[0] == 0x7F and (len(resp) < 2 or resp[1] == sid)):
            continue
        if len(resp) == 3 and resp[0] == 0x7F and resp[2] == 0x78:
            deadline = time.monotonic() + _ECU_P2_STAR_S   # responsePending: wait P2*
            continue
        out["response_hex"] = resp.hex(" ").upper()
        if resp[0] == 0x7F:
            nrc = resp[2] if len(resp) > 2 else None
            out.update(ok=False, nrc=f"{nrc:02X}" if nrc is not None else None,
                       nrc_name=_NRC_NAMES.get(nrc, "unknown") if nrc is not None else None)
        else:
            out["ok"] = resp[0] == payload[0] + 0x40
        return out


def ecu_reset_hard(iface: str = "can0") -> dict:
    """Blocking: extended session (10 03) then ECUReset hardReset (11 01) to ECU 0x80. If the
    extended session is refused, abort WITHOUT sending 11 01 (the reset)."""
    with _ecu_open(iface) as s:
        steps = {"extended_session": _ecu_exchange(s, b"\x10\x03")}
        if not steps["extended_session"]["ok"]:
            return {"ok": False, "steps": steps,
                    "error": "extended session (10 03) refused; ECUReset (11 01) NOT sent"}
        time.sleep(0.05)
        steps["ecu_reset"] = _ecu_exchange(s, b"\x11\x01")
    return {"ok": steps["ecu_reset"]["ok"], "steps": steps,
            "transport": f"raw ISO-TP on {iface}, {ECU_REQ_ID:08X} -> {ECU_RESP_ID:08X} (ECU 0x80)"}


class CalCoordinator(Coordinator):
    name = "cal"

    def __init__(self, state, manager=None) -> None:
        super().__init__(state)
        # The CanBusManager: needed to YIELD the exclusive can0 lease to the subprocess so the
        # keepalive pauses and the core is silent during the write/verify/dev-link transaction.
        self.manager = manager

    def describe(self) -> str:
        return ("cal.test (613/614 VIP dev-link health check) and cal.verify (F182 readback, "
                "header-only -- part/alpha/version, NOT the override values) are non-destructive; "
                "cal.write is a DESTRUCTIVE persistent calibration flash and runs no verify of its "
                "own. All take the core's exclusive lease (keepalive pauses) and run "
                "calibration_write_can0.py --no-lock off-loop; cal.write issues no ECUReset of its "
                "own, but a full write ends with the VIP's own apply-reset (see vip_ipc_ghs 2.5) so "
                "the SoC reboots and needs re-energize + Run power mode to return. cal.preview "
                "classifies a package (genuine vs 0x613/0x614-XCP-write "
                "modified) in-process with no bus. cal.erase is a DESTRUCTIVE calibration clear "
                "(RID 0249 clearAllOverrides: 10 03 / 27 01 / 27 02 / 31 01 02 49) that reverts ALL "
                "14 slots to base part 70008 -- the radio then boots to NoCalibration(0xE); it is "
                "lease-wrapped, no reboot here. ecu.reset is a DESTRUCTIVE in-core UDS ECUReset "
                "(10 03 -> 11 01 to ECU 0x80) that reboots the VIP; with the keepalive then withheld "
                "the SoC drops and the bench lands at idle. factory.reset is a DESTRUCTIVE + "
                "IRREVERSIBLE full AAOS user-data wipe (RID 0x0247 RoutineControl start via "
                "factory_reset_can0.py --confirm, behind the modified-0x20D VIP gate); on a genuine "
                "71 01 02 47 the VIP drives its own apply-reset/reboot, so the daemon auto-recovers "
                "(re-energize + Run power mode). factory.reset.test is the SAME script WITHOUT "
                "--confirm -- a non-destructive dry run that stops before 31 01 02 47. Routine, gate "
                "value and UDS sequence trace to "
                "research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md")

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

    def _discover(self, package_dir: Path) -> tuple[dict, list]:
        """HEADER-based container discovery (the shared cw5.discover_containers): scan the dir,
        key each loadable CSM container by its header slot (data[3]), NOT its filename. Returns
        (by_slot, skipped); raises ValueError on a duplicate header slot. Overridable in tests."""
        import importlib

        bc = self._bench_can_dir()
        if bc not in sys.path:
            sys.path.insert(0, bc)
        cw5 = importlib.import_module("calibration_write_can5")
        return cw5.discover_containers(Path(package_dir))

    @contextlib.contextmanager
    def _as_package_dir(self, package_dir: str | None, container: str | None):
        """Yield a directory to run the proven dir-based package path against. Individual file
        writes are first-class: when `container` (a single container file path) is given instead of
        a package_dir, stage just that one file into a private temp dir so exactly it is written --
        a full stock package is NOT required. The file is routed by its own header slot (data[3]),
        so its name is irrelevant. When no container is given, yield package_dir unchanged. A
        non-existent container path is yielded as-is so _classify reports the normal not-a-dir
        refusal (nothing is written)."""
        if container:
            src = Path(container)
            if not src.is_file():
                yield str(src)   # _classify -> "does not exist or is not a directory": refused
                return
            tmp = tempfile.mkdtemp(prefix="pibench_cal_one_")
            try:
                shutil.copy2(src, Path(tmp) / src.name)
                yield tmp
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        else:
            yield package_dir or ""

    def _classify(self, package_dir: str, only: list[str] | None = None) -> dict:
        """NON-destructive, NO bus: discover every calibration container in package_dir by its
        HEADER slot (data[3], via the shared cw5.discover_containers) -- NOT its filename -- then
        hash-match each one's unwrapped bytes against the pinned stock SHA for that slot. A member
        that matches is genuine/stock; one that does not (edited/custom) is modified and forces the
        0x613/0x614 XCP RAM-write path. `only` filters by that same header slot. The filename is only a
        label here; the VIP->SoC pipeline routes on the header, so discovery does too.

        package_genuine == all SELECTED present members are genuine (mirrors the dashboard: if any
        selected module is modified, the whole write uses the XCP RAM write). `ok` is False (and nothing
        is writeable) when the dir is absent, two containers claim the same header slot, or no
        selected member is present -- the daemon write-gate refuses on `ok` False. Files that do
        not load as CSM containers are reported under `skipped` (never silently routed)."""
        import hashlib

        pdir = Path(package_dir)
        want = [s.upper() for s in only] if only else None
        if want:
            unknown = [s for s in want if s not in STOCK_SLOT_SHA]
            if unknown:
                return {"ok": False, "package_dir": str(pdir), "exists": pdir.is_dir(),
                        "slots": [], "genuine": False, "members": [], "modified_slots": [],
                        "skipped": [], "write_path": None,
                        "error": f"unknown slot(s) {', '.join(unknown)} (not a stock cal slot)"}
        if not pdir.is_dir():
            return {"ok": False, "package_dir": str(pdir), "exists": False, "slots": [],
                    "genuine": False, "members": [], "modified_slots": [], "skipped": [],
                    "write_path": None,
                    "error": f"package_dir does not exist or is not a directory: {pdir}"}

        try:
            by_slot, skipped = self._discover(pdir)
        except ValueError as e:  # duplicate header slot -> ambiguous routing, refuse
            return {"ok": False, "package_dir": str(pdir), "exists": True, "slots": [],
                    "genuine": False, "members": [], "modified_slots": [], "skipped": [],
                    "write_path": None, "error": str(e)}

        slots = want if want is not None else sorted(by_slot)
        members: list[dict] = []
        for slot in slots:
            entry = by_slot.get(slot)
            if entry is None:
                members.append({"slot": slot, "file": None, "present": False,
                                "genuine": None, "error": "no container with this header slot"})
                continue
            ref = STOCK_SLOT_SHA.get(slot)
            if ref is None:  # header slot outside the 14 stock cal slots (02-0F): custom, no ref
                members.append({"slot": slot, "file": entry["name"], "part": None,
                                "present": True, "genuine": False,
                                "sha256": hashlib.sha256(entry["data"]).hexdigest(),
                                "note": "header slot is not one of the 14 stock cal slots (02-0F)"})
                continue
            part, stock_sha = ref
            sha = hashlib.sha256(entry["data"]).hexdigest()
            genuine = sha == stock_sha
            members.append({"slot": slot, "file": entry["name"], "part": part,
                            "present": True, "genuine": genuine, "sha256": sha})

        present = [m for m in members if m["present"]]
        present_slots = [m["slot"] for m in present]
        modified_slots = [m["slot"] for m in present if m["genuine"] is False]
        package_genuine = bool(present) and all(m["genuine"] for m in present)
        ok = bool(present)
        err = None
        if not present:
            err = (f"no calibration containers found in {pdir} for the selected slot(s) "
                   "(discovery routes by header slot data[3], not filename)")
        return {"ok": ok, "package_dir": str(pdir), "exists": True, "slots": present_slots,
                "genuine": package_genuine, "modified_slots": modified_slots, "members": members,
                "skipped": skipped,
                "write_path": None if not present else (GENUINE_PATH if package_genuine
                                                        else MODIFIED_PATH),
                "error": err}

    @staticmethod
    def _package_digest(members: list[dict], write_path: str | None) -> str | None:
        """A digest of exactly what a write would send: each present member's own content hash
        (not its filename -- containers route by header slot, so the name proves nothing) plus the
        resolved write_path (genuine vs the 0x613/0x614 XCP path). Used to bind a `token` passed to
        cal.write to the package `cal.preview` actually looked at: a file swapped in between preview
        and write changes this digest, so a stale token is caught instead of silently accepted."""
        present = sorted((m["slot"], m.get("sha256") or "") for m in members if m.get("present"))
        if not present:
            return None
        import hashlib as _hashlib
        payload = "|".join(f"{slot}:{sha}" for slot, sha in present) + f"|{write_path or ''}"
        return _hashlib.sha256(payload.encode()).hexdigest()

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
            # Only when the loaded package is actually modified: route through the VIP XCP RAM write.
            argv.append("--modified")
        return argv

    async def _exec_tool(self, argv: list[str], cwd: str, env: dict, timeout: float,
                         out_path: str, on_line=None) -> dict:
        """Run calibration_write_can0.py off-loop, draining stdout and stderr CONCURRENTLY with the
        child running (not via a single buffered `communicate()`): a long write prints progress
        lines throughout, and a prior version only surfaced them after the child exited. The
        machine-readable RESULT is still read from --json-out, never parsed off stdout.

        on_line (if given) is called with each decoded stdout line AS IT ARRIVES; any exception it
        raises is swallowed and logged -- a progress-parsing bug must never be able to stall the
        drain and, through that, the destructive subprocess it is only watching. A line longer than
        the asyncio stream limit (readline() raising ValueError/LimitOverrunError) falls back to a
        raw chunk read instead of wedging the reader. The child's env forces PYTHONUNBUFFERED so
        lines without their own flush=True (notably the final json.dumps) still arrive promptly.

        The child is killed in a `finally`, not only on an explicit timeout: if THIS coroutine
        itself is cancelled (e.g. daemon shutdown) while awaiting proc.wait(), the child must not be
        left running under a session it opened. Reader tasks are given a bounded grace period to
        drain whatever is already buffered, then cancelled -- never awaited forever.

        Never raises; returns rc/stdout/stderr/result. (Patched in tests.)"""
        out_lines: list[bytes] = []
        err_buf = bytearray()

        async def pump_out(stdout) -> None:
            while True:
                try:
                    line = await stdout.readline()
                except (ValueError, asyncio.LimitOverrunError):
                    line = await stdout.read(65536)
                if not line:
                    return
                out_lines.append(line)
                if on_line is not None:
                    try:
                        on_line(line.decode(errors="replace").rstrip("\n"))
                    except Exception:
                        pass  # never let a progress-parsing bug stall the drain

        async def pump_err(stderr) -> None:
            while True:
                chunk = await stderr.read(65536)
                if not chunk:
                    return
                err_buf.extend(chunk)

        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=cwd, env={**env, "PYTHONUNBUFFERED": "1"},
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=1 << 20)
        except (FileNotFoundError, OSError) as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "argv": argv}

        readers = [asyncio.ensure_future(pump_out(proc.stdout)),
                  asyncio.ensure_future(pump_err(proc.stderr))]
        timed_out = False
        try:
            await asyncio.wait_for(proc.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            timed_out = True
        finally:
            if proc.returncode is None:   # timed out, or this coroutine was itself cancelled
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    await proc.wait()
            _done, pending = await asyncio.wait(readers, timeout=2.0)
            for t in pending:
                t.cancel()
            with contextlib.suppress(Exception):
                await asyncio.gather(*readers, return_exceptions=True)

        out_text = b"".join(out_lines).decode(errors="replace")
        err_text = bytes(err_buf).decode(errors="replace")
        if timed_out:
            return {"ok": False, "error": f"timeout after {timeout}s", "argv": argv,
                    "stdout": out_text, "stderr": err_text}
        result = None
        try:
            text = Path(out_path).read_text()
            result = json.loads(text) if text.strip() else None
        except (OSError, ValueError):
            result = None
        return {"ok": proc.returncode == 0, "rc": proc.returncode, "argv": argv,
                "result": result, "stdout": out_text, "stderr": err_text}

    async def _run_tool(self, mode: str, *, iface: str, package_dir: str, timeout: float,
                        modified: bool = False, slots: list[str] | None = None,
                        on_line=None) -> dict:
        """YIELD the exclusive lease to the calibration_write_can0.py subprocess (keepalive pauses),
        run it, read its JSON result file, then release the lease (the async CM guarantees release
        even on error/timeout). This op issues no ECUReset and no quiesce hook, so the keepalive
        simply resumes when the lease releases; a full write still ends with the VIP's own
        apply-reset (vip_ipc_ghs 2.5), so the SoC itself reboots afterward.

        on_line (if given) is forwarded to _exec_tool verbatim, called per stdout line as the
        subprocess runs -- omitted entirely (not passed as None) when absent, so callers/tests that
        monkeypatch _exec_tool with the old 5-positional-arg signature are unaffected.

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
        exec_kw = {"on_line": on_line} if on_line is not None else {}
        try:
            async with self.manager.lease(f"cal-{mode}"):
                r = await self._exec_tool(argv, cwd, env, timeout, out_name, **exec_kw)
        finally:
            import contextlib
            with contextlib.suppress(OSError):
                os.unlink(out_name)
        return {"ok": bool(r.get("ok") and (r.get("result") or {}).get("ok")),
                "result": r.get("result"), "argv": argv, "error": r.get("error"),
                "stderr": r.get("stderr"), "rc": r.get("rc"), "leased": True}

    # ----- ops --------------------------------------------------------------------------
    async def preview(self, package_dir: str | None = None, slots: list[str] | None = None,
                      container: str | None = None) -> dict:
        """NON-destructive, NO bus, NO lease: classify the package from its own bytes. The safety
        preview before any write -- shows genuine vs modified/custom, which slots, and that a
        modified write routes through the 0x613/0x614 VIP XCP RAM-write path for custom containers.
        Accepts either a package_dir or a single `container` file (individual writes are supported;
        a full package is not required)."""
        with self._as_package_dir(package_dir, container) as pdir:
            c = self._classify(pdir, only=slots)
        out = {"ok": c["ok"], "destructive": False,
               "package_dir": (container or c["package_dir"]) if container else c["package_dir"],
               "container": container or None,
               "exists": c["exists"], "slots": c["slots"], "genuine": c["genuine"],
               "modified_slots": c["modified_slots"], "members": c["members"],
               "skipped": c.get("skipped", []), "write_path": c["write_path"],
               "digest": self._package_digest(c["members"], c["write_path"]),
               "error": c["error"], "leased": False}
        if c["ok"] and not c["genuine"]:
            out["note"] = ("MODIFIED/custom package: a write sets the header-verifier words over "
                           "the 0x613/0x614 VIP dev interface (XCP) so a custom container is accepted "
                           f"(the 0x613/0x614 XCP RAM write) for slot(s) {', '.join(c['modified_slots'])}. "
                           "A bad container can brick the module.")
        elif c["ok"]:
            out["note"] = ("genuine/stock package: every selected member hash-matches the pinned "
                           "stock reference; the write uses the ordinary path (no 0x613/0x614).")
        return out

    async def test(self, iface: str = "can0") -> dict:
        """Non-destructive 0x613/0x614 VIP dev-link health check (test613): connect + read/verify
        the two verifier words. Lease-wrapped (it uses the bus); no RAM write, no restore."""
        r = await self._run_tool("test613", iface=iface, package_dir=self._bench_can_dir(),
                                 timeout=TEST_TIMEOUT_S)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": False, "test": res, "leased": r.get("leased"),
                "error": r.get("error"), "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    async def write(self, package_dir: str | None = None, slots: list[str] | None = None,
                    container: str | None = None, on_progress=None) -> dict:
        """DESTRUCTIVE persistent calibration write (mode="package"; the daemon has already enforced
        confirm + energized + radio-responding + a loadable package). NO F182 verify runs here --
        the package write path (calibration_write_can5.write_package) never issues one; call
        cal.verify separately, and even then its identity readback is header-only (part/alpha/
        version), not a check of the override VALUES actually written. genuine vs modified is
        decided HERE from the package bytes (not an arg): --modified is passed to the subprocess
        only when a selected member does not hash-match stock. Accepts either a package_dir or a
        single `container` file -- an individual slot write does NOT need a full package.
        Lease-wrapped for the whole write (the staged single-file temp dir lives for the whole
        lease); this op does no keepalive stop and no deenergize -- releasing the lease resumes the
        keepalive. A full write then ends with the VIP's own apply-reset (vip_ipc_ghs 2.5): the SoC
        reboots and re-reads the new calibration, then needs a Run power mode actually on the wire
        to return to the home screen -- the daemon's VIP-reset recovery (core/recovery.py) does that
        after an ok modified-path write.

        on_progress (if given) is called with a live {total, done, current, slots} snapshot as the
        subprocess's own @@calprog progress lines (written by write_package) arrive -- `slots` maps
        each header slot to pending/writing/ok/failed. This is a live GUESS from the stream only;
        once the subprocess exits, the --json-out result (`write.results`) is the real authority and
        overrides it before returning, covering the cases the stream alone cannot (a slot missing
        from the package, or a session-open failure, neither of which prints any slot line)."""
        progress: dict = {"total": 0, "done": 0, "current": None, "slots": {},
                          "slot_errors": {}, "attempts": {}}

        def _report() -> None:
            # total/done are DERIVED from the per-slot map every time (a final failure counts as
            # finished, and a missing-from-package slot that never reaches session_open still
            # counts toward total) rather than incremented, so they can never drift from it.
            st = progress["slots"]
            progress["total"] = max(progress["total"], len(st))
            progress["done"] = sum(1 for v in st.values() if v in ("ok", "failed"))
            if on_progress is not None:
                try:
                    on_progress({**progress, "slots": dict(st),
                                 "slot_errors": dict(progress["slot_errors"]),
                                 "attempts": dict(progress["attempts"])})
                except Exception:
                    pass

        def _fail_text(error, pec) -> str:
            text = str(error or "transfer failed")
            return f"{text} (PEC {pec})" if pec else text

        def _on_line(line: str) -> None:
            if not line.startswith("@@calprog "):
                return
            try:
                ev = json.loads(line[len("@@calprog "):])
            except ValueError:
                return
            if not isinstance(ev, dict):
                return
            kind = ev.get("ev")
            s = ev.get("slot")
            if kind == "session_open":
                progress["total"] = int(ev.get("total") or 0)
                for x in ev.get("slots") or []:
                    progress["slots"].setdefault(x, "pending")
            elif kind == "slot_start" and s:
                progress["slots"][s] = "writing"
                progress["attempts"][s] = ev.get("attempt")
                progress["current"] = {"slot": s, "file": ev.get("file"),
                                       "attempt": ev.get("attempt"), "retries": ev.get("retries")}
            elif kind == "slot_ok" and s:
                progress["slots"][s] = "ok"
                progress["attempts"][s] = ev.get("attempts")
                progress["slot_errors"].pop(s, None)
                progress["current"] = None
            elif kind == "slot_fail" and s:
                final = ev.get("final", True)
                progress["slots"][s] = "failed" if final else "writing"
                progress["slot_errors"][s] = _fail_text(ev.get("error"), ev.get("pec_at_failure"))
                if final:
                    progress["current"] = None
            elif kind == "session_fail":
                for x in ev.get("slots") or []:
                    if progress["slots"].get(x) not in ("ok", "failed"):
                        progress["slots"][x] = "failed"
                        progress["slot_errors"][x] = str(ev.get("error") or "session failed")
                progress["current"] = None
            elif kind == "session_close":
                progress["current"] = None
            else:
                return
            _report()

        with self._as_package_dir(package_dir, container) as pdir:
            c = self._classify(pdir, only=slots)
            modified = c["ok"] and not c["genuine"]
            r = await self._run_tool("package", iface="can0", package_dir=pdir,
                                     timeout=WRITE_TIMEOUT_S, modified=modified, slots=slots,
                                     on_line=_on_line if on_progress is not None else None)
        res = r.get("result") or {}
        # --json-out is the FINAL authority per slot: the stream alone cannot see a slot that
        # never printed (e.g. a replay failure wraps the package result under write_result), and
        # a slot the result does not mention at all after a failed run is not left "writing".
        final = res.get("results")
        if final is None and isinstance(res.get("write_result"), dict):
            final = res["write_result"].get("results")
        for item in (final or []):
            s = item.get("slot")
            if not s:
                continue
            progress["slots"][s] = "ok" if item.get("ok") else "failed"
            if item.get("ok"):
                progress["slot_errors"].pop(s, None)
            else:
                progress["slot_errors"][s] = _fail_text(item.get("error"),
                                                        item.get("pec_at_failure"))
            if item.get("attempts") is not None:
                progress["attempts"][s] = item.get("attempts")
        if not r["ok"]:
            why = r.get("error") or res.get("error") or "write did not complete"
            for s, v in progress["slots"].items():
                if v in ("pending", "writing"):
                    progress["slots"][s] = "failed"
                    progress["slot_errors"].setdefault(s, f"not confirmed: {why}")
        progress["current"] = None
        _report()
        out = {"ok": r["ok"], "destructive": True, "write_path": c["write_path"],
               "container": container or None,
               "genuine": c["genuine"], "slots": c["slots"], "modified_slots": c["modified_slots"],
               "digest": self._package_digest(c["members"], c["write_path"]),
               "write": res, "progress": progress, "leased": r.get("leased"),
               "error": r.get("error") or (None if r["ok"] else res.get("error")),
               "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}
        if modified:
            out["vip_override"] = True
            out["note"] = ("MODIFIED write: sets the header-verifier words over the 0x613/0x614 VIP "
                           "ASAM XCP interface first so a custom container is accepted (the 0x613/0x614 "
                           f"XCP RAM-write path) for slot(s) {', '.join(c['modified_slots'])}. A bad "
                           "container can brick the module.")
        return out

    async def erase(self, iface: str = "can0") -> dict:
        """DESTRUCTIVE calibration clear -- RID 0249 `clearAllOverrides`, the inverse of a write
        (the daemon has already enforced confirm + energized + radio-responding). Runs the proven
        10 03 / 27 01 / 27 02+DEGENERATE_KEY / 31 01 02 49 sequence off-loop; it IRREVERSIBLY
        reverts ALL 14 module overrides to base part 70008, so the radio then boots to
        NoCalibration(0xE) (recovery needs a full 14-container reprogram). The 31 03 results-poll
        variant also clears and is never sent (the op is parameterless). Lease-wrapped; the SoC is
        NOT rebooted here (stays energized) -- follow with ecu.reset or a power cycle to realize
        NoCalibration."""
        r = await self._run_tool("erase", iface=iface, package_dir=self._bench_can_dir(),
                                 timeout=ERASE_TIMEOUT_S)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": True, "erase": res, "leased": r.get("leased"),
                "routine": res.get("routine"), "transport": res.get("transport"),
                "note": res.get("note"),
                "error": r.get("error") or (None if r["ok"] else res.get("error")),
                "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    async def verify(self, package_dir: str | None = None, slots: list[str] | None = None,
                     iface: str = "can0", container: str | None = None) -> dict:
        """Non-destructive F182 readback (mode="verify"): compare each slot's live calibration
        identity against its on-disk container. Accepts either a package_dir or a single `container`
        file. Lease-wrapped; no write."""
        with self._as_package_dir(package_dir, container) as pdir:
            r = await self._run_tool("verify", iface=iface, package_dir=pdir,
                                     timeout=VERIFY_TIMEOUT_S, slots=slots)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": False, "verify": res, "container": container or None,
                "leased": r.get("leased"),
                "error": r.get("error") or (None if r["ok"] else res.get("error")),
                "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    # ----- factory.reset: RID 0x0247 full AAOS user-data wipe (lease-wrapped subprocess) --------
    # The destructive UDS/CAN framing lives ENTIRELY in factory_reset_can0.py (bench-proven); this
    # coordinator only runs it under the lease, exactly like write()/erase(). Zero new framing here.
    def _factory_argv(self, out_path: str, *, iface: str, confirm: bool) -> list[str]:
        """The factory_reset_can0.py invocation (its own args, NOT the <mode> --package-dir shape):
        --no-lock (the core already owns can0) --iface <iface> --json-out <tmp>, plus --confirm only
        for the destructive run. --confirm is what crosses the dry-run/destructive line in the
        script itself (without it the script stops after SecurityAccess)."""
        argv = [self._cal_python(),
                str(Path(self._bench_can_dir()) / "factory_reset_can0.py"),
                "--no-lock", "--iface", iface, "--json-out", out_path]
        if confirm:
            argv.append("--confirm")
        profile = os.environ.get("PIBENCH_HARNESS_PROFILE")
        if profile:
            argv += ["--profile", profile]
        return argv

    async def _run_factory(self, *, iface: str, confirm: bool, timeout: float) -> dict:
        """YIELD the exclusive lease to factory_reset_can0.py (keepalive pauses), run it, read its
        JSON result file, then release the lease (the async CM guarantees release even on
        error/timeout) -- the same seam as _run_tool. This op issues no lifecycle change here; the
        daemon decides recovery from the result (a GENUINE 71 01 02 47 triggers the VIP's own
        apply-reset). `leased` is False only if we could not take the bus (no manager): then no
        subprocess ran and nothing was sent."""
        if self.manager is None:
            return {"ok": False, "error": "cal coordinator has no can0 manager; cannot take the "
                    "lease", "leased": False, "result": None}
        fd, out_name = tempfile.mkstemp(prefix="pibench_factory_", suffix=".json")
        os.close(fd)
        argv = self._factory_argv(out_name, iface=iface, confirm=confirm)
        cwd = self._bench_can_dir()
        env = dict(os.environ, PIBENCH_CORE_OWNS_CAN="1")   # belt-and-suspenders with --no-lock
        holder = "factory-reset" if confirm else "factory-reset-test"
        try:
            async with self.manager.lease(holder):
                r = await self._exec_tool(argv, cwd, env, timeout, out_name)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(out_name)
        return {"ok": bool(r.get("ok") and (r.get("result") or {}).get("ok")),
                "result": r.get("result"), "argv": argv, "error": r.get("error"),
                "stderr": r.get("stderr"), "rc": r.get("rc"), "leased": True}

    async def factory_reset(self, iface: str = "can0") -> dict:
        """DESTRUCTIVE + IRREVERSIBLE full AAOS user-data wipe (the daemon has already enforced
        confirm + energized + radio-responding). Runs factory_reset_can0.py --confirm off-loop: the
        bench-proven 10 03 / 27 01 / 27 02+DEGENERATE_KEY / 31 01 02 47 sequence behind the
        modified-0x20D byte4 bits5-7=2 VIP gate; a positive 71 01 02 47 wipes all AAOS user data on
        the energized radio. `ok` is True ONLY on that genuine positive response (the daemon keys
        auto-recovery off it). Lease-wrapped; recovery (re-energize + Run power mode) is the daemon's
        job after the lease releases. Routine, gate value and UDS sequence trace to
        research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md -- no byte is restated here."""
        r = await self._run_factory(iface=iface, confirm=True, timeout=FACTORY_RESET_TIMEOUT_S)
        res = r.get("result") or {}
        return {"ok": r["ok"], "destructive": True, "write": res, "steps": res.get("steps"),
                "note": res.get("note"), "leased": r.get("leased"),
                "error": r.get("error") or (None if r["ok"] else res.get("error")),
                "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    async def factory_reset_test(self, iface: str = "can0") -> dict:
        """NON-destructive dry run (mirrors cal.test's framing): the SAME factory_reset_can0.py
        WITHOUT --confirm. The script opens the extended session + level-1 SecurityAccess and stops
        BEFORE the destructive 31 01 02 47, returning dry_run=True with the SecurityAccess outcome.
        `ok` here is whether that dry run reached a successful SecurityAccess (dry_run=True), NOT the
        script's own ok (which is False by design because the destructive step is deliberately
        skipped). Lease-wrapped; never sends --confirm, never triggers recovery."""
        r = await self._run_factory(iface=iface, confirm=False, timeout=FACTORY_RESET_TIMEOUT_S)
        res = r.get("result") or {}
        dry_ok = bool(res.get("dry_run"))   # session+seed+key opened, stopped before 31 01 02 47
        return {"ok": dry_ok, "destructive": False, "dry_run": True, "test": res,
                "steps": res.get("steps"), "leased": r.get("leased"),
                "note": res.get("error") if dry_ok else None,   # "--confirm not given; ... NOT sent"
                "error": None if dry_ok else (r.get("error") or res.get("error")
                         or "SecurityAccess did not complete; see steps"),
                "stderr": _tail(r.get("stderr")), "argv": r.get("argv")}

    # ----- ecu.reset: in-core UDS ECUReset (the daemon gates + finalizes the lifecycle) --------
    def _reset_hard(self, iface: str) -> dict:
        """The blocking UDS exchange (10 03 then 11 01 to ECU 0x80). A thin seam over the promoted
        ecu_reset_hard() so tests can mock it without a CAN socket."""
        return ecu_reset_hard(iface)

    async def reset(self, iface: str = "can0") -> dict:
        """DESTRUCTIVE in-core UDS ECUReset (the daemon has already enforced confirm + energized +
        radio-responding). Takes the exclusive lease (keepalive pauses) and runs the two single-frame
        requests off the event loop (asyncio.to_thread). On a SUCCESSFUL reset it STOPS the keepalive
        while the lease is still held (mirrors elk.enter's inside_lease quiesce) so no stray 0x53B can
        resume and briefly re-assert the SoC hold before the daemon deenergizes; the daemon's
        deenergize then finds the keepalive already stopped and finalizes idle. A failed reset leaves
        the keepalive untouched.

        Returns {ok, destructive, reset, leased, error, keepalive_stopped_under_lease}. `leased` is
        False only if we could not take the bus (no manager) -- then nothing was sent."""
        if self.manager is None:
            return {"ok": False, "destructive": True, "reset": None, "leased": False,
                    "error": "cal coordinator has no can0 manager; cannot take the lease"}
        stopped = None
        async with self.manager.lease("ecu-reset"):
            r = await asyncio.to_thread(self._reset_hard, iface)
            if r.get("ok"):
                # Still under the lease (keepalive paused): STOP it for good now, exactly like
                # elk.enter's inside_lease quiesce, so no stray 0x53B can resume and re-assert the
                # SoC hold in the window between lease release and the daemon's deenergize. A
                # failed reset leaves the keepalive untouched (it resumes on release).
                stopped = await self.manager.stop_keepalive()
        ok = bool(r.get("ok"))
        out = {"ok": ok, "destructive": True, "reset": r, "leased": True,
               "transport": r.get("transport"),
               "error": r.get("error") or (None if ok else "ECUReset (11 01) not accepted")}
        if ok:
            out["keepalive_stopped_under_lease"] = stopped
        return out


def _tail(s, n: int = 800):
    """Keep subprocess stderr bounded in the IPC reply."""
    if not s:
        return None
    s = str(s)
    return s if len(s) <= n else "..." + s[-n:]
