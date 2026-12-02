"""Small persistent records under the state dir (/var/lib/pibench), so a restart is VISIBLE and
-- only if the user opted in -- the previous setup can be restored.

Two files, both tiny JSON written atomically (temp file + rename):

  run.json      one record per daemon lifetime + the unacknowledged-restart list.
                At start the previous record is read and classified:
                  * no record at all           -> "first-start"
                  * it has a clean-stop marker -> "clean"      (SIGTERM/SIGINT: systemctl stop,
                                                                package update, orderly reboot)
                  * it has a fault marker      -> "fault"      (the daemon exited by itself,
                                                                e.g. can0 lost / bus-off)
                  * it has NO stop marker      -> "unclean"    (crash, SIGKILL, watchdog abort,
                                                                or the power went away)
                and whether the HOST rebooted in between (kernel boot id changed). "unclean" +
                host rebooted is the power-loss / hard-reset signature.
                Every start appends an entry to `unacked`; `ack()` clears the list. Until then
                status says so -- that is how the user can tell a disruption happened.

  desired.json  the opt-in AUTO-RESTORE record: {auto_restore: bool, desired: {...}}.
                Default / absent => auto_restore is OFF and nothing is saved.

Never fatal: if the directory cannot be written, everything here degrades to in-memory and says
so (`persistent: false`) -- the can0 owner runs regardless, and auto-restore stays off.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import time
from pathlib import Path

RUN_FILE = "run.json"
DESIRED_FILE = "desired.json"
MAX_UNACKED = 20


def _boot_id() -> str | None:
    """The kernel's per-boot id (Linux). Changes on every host boot; None where unavailable."""
    with contextlib.suppress(OSError):
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    return None


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _write_json(path: Path, obj: dict) -> bool:
    """Atomic replace + fsync, so a power cut leaves either the old or the new file."""
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w") as f:
            json.dump(obj, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return True
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink()
        return False


def systemd_restarts() -> dict:
    """{unit, n_restarts} when running under systemd (how often it restarted this unit since it
    was last started by hand / boot); {} elsewhere. Read once at start; never raises."""
    if not os.environ.get("INVOCATION_ID"):
        return {}
    try:
        cg = Path("/proc/self/cgroup").read_text()
        unit = next((part for line in cg.splitlines() for part in line.split("/")
                     if part.endswith(".service")), None)
        if not unit:
            return {}
        r = subprocess.run(["systemctl", "show", unit, "-p", "NRestarts", "--value"],
                           capture_output=True, text=True, timeout=5)
        n = int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None
        return {"unit": unit, "n_restarts": n}
    except Exception:  # noqa: BLE001 -- observability only
        return {}


class RunState:
    """Daemon-lifetime record + the unacknowledged-restart flag."""

    def __init__(self, state_dir: str | Path | None) -> None:
        self.dir = Path(state_dir) if state_dir else None
        self.started_wt = round(time.time(), 3)
        self.started_mono = time.monotonic()
        self.boot_id = _boot_id()
        self.persistent = False
        self.this_start: dict = {}
        self.unacked: list[dict] = []
        self.last_ack_wt: float | None = None
        self.systemd: dict = {}

    @property
    def _path(self) -> Path | None:
        return self.dir / RUN_FILE if self.dir else None

    def begin(self) -> dict:
        """Classify how the PREVIOUS run ended, record this start as unacknowledged, and write
        this run's record WITHOUT a stop marker (so a later crash/power cut reads as unclean)."""
        prev_file = _read_json(self._path) if self._path else None
        prev = (prev_file or {}).get("run")
        if prev is None:
            kind, detail = "first-start", "no previous run record in the state dir"
        elif prev.get("stopped") == "clean":
            kind, detail = "clean", f"previous run stopped cleanly ({prev.get('stop_reason')})"
        elif prev.get("stopped") == "fault":
            kind, detail = "fault", f"previous run exited by itself: {prev.get('stop_reason')}"
        else:
            kind, detail = "unclean", "previous run left no stop marker (crash, kill or power loss)"
        host_rebooted = None
        if prev is not None and prev.get("boot_id") and self.boot_id:
            host_rebooted = prev["boot_id"] != self.boot_id
            if host_rebooted:
                detail += "; the host rebooted in between" + (
                    " -- power loss / hard reset" if kind == "unclean" else "")
        self.this_start = {"at_wt": self.started_wt, "kind": kind, "detail": detail,
                           "host_rebooted": host_rebooted,
                           "previous_started_wt": (prev or {}).get("started_wt"),
                           "previous_stopped_wt": (prev or {}).get("stopped_wt")}
        self.unacked = list((prev_file or {}).get("unacked") or [])[-(MAX_UNACKED - 1):]
        self.unacked.append(self.this_start)
        self.last_ack_wt = (prev_file or {}).get("last_ack_wt")
        self.persistent = self._save(stopped=None, reason=None)
        return self.this_start

    def _save(self, *, stopped: str | None, reason: str | None) -> bool:
        if self._path is None:
            return False
        run = {"started_wt": self.started_wt, "pid": os.getpid(), "boot_id": self.boot_id,
               "stopped": stopped, "stop_reason": reason,
               "stopped_wt": round(time.time(), 3) if stopped else None}
        return _write_json(self._path, {"run": run, "unacked": self.unacked,
                                        "last_ack_wt": self.last_ack_wt})

    def mark_stopped(self, *, clean: bool, reason: str) -> None:
        """The stop marker. clean=True only for an orderly, requested stop (signal)."""
        self._save(stopped="clean" if clean else "fault", reason=reason)

    def ack(self) -> dict:
        """The user has seen the restart(s): clear the flag."""
        cleared = len(self.unacked)
        self.unacked = []
        self.last_ack_wt = round(time.time(), 3)
        self._save(stopped=None, reason=None)
        return {"ok": True, "acknowledged": cleared, **self.status()}

    def status(self) -> dict:
        return {
            "started_wt": self.started_wt,
            "uptime_s": round(time.monotonic() - self.started_mono, 1),
            "pid": os.getpid(),
            "systemd_unit": self.systemd.get("unit"),
            "n_restarts": self.systemd.get("n_restarts"),
            "this_start": self.this_start,
            "restart_unacknowledged": bool(self.unacked),
            "unacked": self.unacked,
            "last_ack_wt": self.last_ack_wt,
            "persistent": self.persistent,
            "state_dir": str(self.dir) if self.dir else None,
        }

    def summary(self) -> str | None:
        """One clause for the status line, or None when there is nothing to acknowledge."""
        if not self.unacked:
            return None
        last = self.unacked[-1]
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last["at_wt"]))
        what = {"unclean": "unclean: crash / kill / power loss",
                "fault": "after a fault exit", "clean": "clean",
                "first-start": "first start"}.get(last["kind"], last["kind"])
        if last.get("host_rebooted"):
            what += ", host rebooted"
        more = f" (+{len(self.unacked) - 1} earlier)" if len(self.unacked) > 1 else ""
        return f"UNACKNOWLEDGED restart at {when} ({what}){more}"


class DesiredStore:
    """The opt-in auto-restore record. OFF unless explicitly enabled; when OFF nothing is saved."""

    EMPTY: dict = {"energized": False, "power": None, "door": None}

    def __init__(self, state_dir: str | Path | None, *, forced_off: bool = False) -> None:
        self.dir = Path(state_dir) if state_dir else None
        self.forced_off = forced_off          # PIBENCH_AUTO_RESTORE=off: a hard kill-switch
        self.enabled = False
        self.desired: dict = dict(self.EMPTY)
        self.updated_wt: float | None = None
        self.persistent = False
        self.load()

    @property
    def _path(self) -> Path | None:
        return self.dir / DESIRED_FILE if self.dir else None

    def load(self) -> None:
        rec = _read_json(self._path) if self._path else None
        if not rec:
            return
        self.enabled = bool(rec.get("auto_restore")) and not self.forced_off
        d = rec.get("desired")
        if isinstance(d, dict):
            self.desired = {**self.EMPTY, **{k: d.get(k) for k in self.EMPTY}}
        self.updated_wt = rec.get("updated_wt")
        self.persistent = True

    @property
    def active(self) -> bool:
        return self.enabled and not self.forced_off

    def _save(self) -> bool:
        if self._path is None:
            return False
        self.updated_wt = round(time.time(), 3)
        self.persistent = _write_json(self._path, {"auto_restore": self.enabled,
                                                   "desired": self.desired,
                                                   "updated_wt": self.updated_wt})
        return self.persistent

    def set_enabled(self, on: bool, snapshot: dict | None = None) -> dict:
        """Turn auto-restore on (saving `snapshot`, the current live setup) or off. Turning it
        off also DROPS the saved setup, so OFF always means: a restart lands at idle."""
        if on and self.forced_off:
            return {"ok": False, "error": "auto-restore is forced off (PIBENCH_AUTO_RESTORE=off)",
                    **self.status()}
        self.enabled = bool(on)
        self.desired = dict(snapshot) if (on and snapshot is not None) else dict(self.EMPTY)
        saved = self._save()
        if on and not saved:
            self.enabled = False
            return {"ok": False, "error": "state dir is not writable; auto-restore needs it",
                    **self.status()}
        return {"ok": True, **self.status()}

    def record(self, snapshot: dict) -> None:
        """Called on every explicit change of the setup. Saves only while auto-restore is ON."""
        if self.active:
            self.desired = dict(snapshot)
            self._save()

    def clear(self) -> dict:
        """Forget the saved setup; keep the on/off choice."""
        self.desired = dict(self.EMPTY)
        self._save()
        return {"ok": True, **self.status()}

    def status(self) -> dict:
        return {"auto_restore": self.active, "forced_off": self.forced_off,
                "desired": self.desired if self.active else None,
                "updated_wt": self.updated_wt if self.active else None,
                "persistent": self.persistent}
