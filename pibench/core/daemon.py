"""The pibench core daemon: owns can0, observes it, and serves the unix-socket IPC.

It starts IDLE: link up, observer/decoder running, TRANSMITTING NOTHING. Energizing the bench
(wake + keepalive), setting a power mode or a door state are explicit ops (see lifecycle.py);
the only automation is the opt-in, default-off auto-restore.

Run it:
  python -m pibench.core                      # real can0, bring it up, serve /run/pibench/core.sock
  python -m pibench.core --self-test          # no hardware: null bus, exercise everything, exit 0
  python -m pibench.core --null               # null bus, run until Ctrl-C (dev)

It is Type=notify: sd_notify(READY=1) once can0 is owned and the socket is served, then
WATCHDOG=1 heartbeats (promoted from can0_radio.sd_notify). One event loop; every blocking
coordinated resource (adb/T1/ELK/UART) is a thread/subprocess seam, never on this loop.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime
import os
import signal
import socket as _socket
import sys
import tempfile
import time
import uuid
from pathlib import Path

from . import profile as prof
from .bus_backends import NullCanBackend, SocketCanBackend, SOCKETCAN_AVAILABLE
from .canbus import CanBusManager, LeaseBusy
from .decoder import SignalDecoder
from .wake import WakeActivity, WakeBusy
from . import doors as doors_mod
from . import powermode
from . import recovery
from . import swc as swc_mod
from . import timesync
from .lifecycle import Lifecycle, NotEnergized
from .runstate import DesiredStore, RunState, systemd_restarts
from .ipc import IpcServer
from .state import StateStore
from .coordinators import build_coordinators

DEFAULT_SOCKET = "/run/pibench/core.sock"
DEFAULT_STATE_DIR = "/var/lib/pibench"
WATCHDOG_INTERVAL = 8.0
# cal.write prepare=true: bounded wait for radio_responding after a plain energize. Not a
# measured boot time -- an upper bound so a radio that never answers refuses at the normal gate.
PREPARE_RADIO_WAIT_S = 30.0


def resolve_socket(args: argparse.Namespace) -> str:
    """Pick the IPC socket path. Precedence: --socket, then $PIBENCH_SOCKET, then a default that
    depends on the mode:
      * real daemon      -> /run/pibench/core.sock (systemd RuntimeDirectory=pibench creates it)
      * --self-test/--null (dev modes, must work with no Pi and no root) -> a per-user dir under
        $XDG_RUNTIME_DIR, else the system temp dir. /run is not writable on a dev host (and is
        read-only on macOS), so the dev modes must never depend on it.
    """
    if args.socket:
        return args.socket
    env = os.environ.get("PIBENCH_SOCKET")
    if env:
        return env
    if not (args.self_test or args.null):
        return DEFAULT_SOCKET
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    path = Path(base) / f"pibench-{os.getuid()}" / "core.sock"
    # AF_UNIX paths are short (104 bytes on macOS/BSD, 108 on Linux); macOS temp dirs are long.
    if len(str(path).encode()) > 100:
        path = Path("/tmp") / f"pibench-{os.getuid()}" / "core.sock"
    return str(path)


def resolve_state_dir(args: argparse.Namespace) -> str:
    """Where run.json / desired.json live. --state-dir, then $PIBENCH_STATE_DIR, then
    /var/lib/pibench for the real daemon (systemd StateDirectory=pibench). The dev modes never
    touch /var: --null uses a per-user temp dir, --self-test a throwaway one."""
    if args.state_dir:
        return args.state_dir
    env = os.environ.get("PIBENCH_STATE_DIR")
    if env:
        return env
    if args.self_test:
        return tempfile.mkdtemp(prefix="pibench-selftest-")
    if args.null:
        return str(Path(tempfile.gettempdir()) / f"pibench-{os.getuid()}" / "state")
    return DEFAULT_STATE_DIR


def _busy_refusal(daemon) -> dict | None:
    """The in-flight guard shared by every destructive calibration-family op (cal.write,
    cal.erase, factory.reset, ecu.reset): refuse a second one instead of letting it queue
    behind the bus lease (the lease waits with no timeout) and run right after the first.
    The check and the caller's lock assignment have no await between them, so on the single
    event loop they are atomic."""
    held = getattr(daemon, "_destructive_lock", None)
    if not held:
        return None
    return {"ok": False, "busy": True, "destructive": True,
            "error": f"another destructive calibration op ({held}) is already running; "
                     "refused rather than queued behind the bus lease. Nothing was sent."}

def _token_mismatch(preview: dict, prepared: list) -> dict:
    return {"ok": False, "requires": "confirm", "destructive": True, "prepared": prepared,
            "error": "the given token does not match cal.preview's digest for this exact "
                     "package/container/slots (it may be stale, or the file changed since it "
                     "was previewed); re-run cal.preview and pass its digest, or pass "
                     "confirm=true. Nothing was sent.",
            "preview": preview}

def _package_refusal(preview: dict, prepared: list) -> dict:
    return {"ok": False, "requires": "package", "destructive": True, "prepared": prepared,
            "error": "cal.write needs a package_dir (or a single file=) of CSM calibration "
                     "container(s) that load cleanly: "
                     + (preview.get("error") or "no loadable container")
                     + ". Nothing was sent.",
            "preview": preview}


def _truthy(v, default: bool = False) -> bool:
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def sd_notify(state: str) -> None:
    """Best-effort sd_notify(3), no python-systemd dependency (promoted from can0_radio)."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with _socket.socket(_socket.AF_UNIX, _socket.SOCK_DGRAM) as s:
            s.sendto(state.encode(), addr)
    except OSError:
        pass


class Daemon:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.state = StateStore()
        self.profile: prof.Profile | None = None
        self.backend = None
        self.manager: CanBusManager | None = None
        self.decoder: SignalDecoder | None = None
        self.wake: WakeActivity | None = None
        self.power: powermode.PowerModeRepeater | None = None
        self.timesync: timesync.TimeSyncInjector | None = None
        self.doors: doors_mod.DoorControl | None = None
        self.swc: swc_mod.SwcButtons | None = None
        self.runstate: RunState | None = None
        self.desired: DesiredStore | None = None
        self.lifecycle: Lifecycle | None = None
        self._restore_task: asyncio.Task | None = None
        self.ipc: IpcServer | None = None
        self.coordinators: dict = {}
        self._destructive_lock: str | None = None   # which destructive cal op (if any) is running
        self._stop = asyncio.Event()
        self._watchdog_task: asyncio.Task | None = None

    # ----- resource table for the IPC 'status' op --------------------------------------
    def _resource_table(self) -> dict:
        return {
            "can0": "owned (in-loop): bring-up, RX fan-out (stream + signal decoder), exclusive "
                    "TX lease. IDLE by default (transmits nothing); explicit energize = "
                    "radio.wake startup window if needed + 0x53B keepalive; explicit 0x284 "
                    "power-mode send/repeat, 0x4DA door send and 0x526 steering-wheel button "
                    "press / mute-hold reset on the co-send lane; CAN "
                    "time-sync (time.set: advancing 0x535 UTC + 0x534 local sets the AAOS clock "
                    "and timezone, bench-proven) also on the co-send lane, started "
                    "automatically as the first action of every keepalive start unless "
                    "auto-timesync is off",
            "adb": "coordinated (subprocess): " + self.coordinators["adb"].describe(),
            "t1": "coordinated (dumpcap subprocess): " + self.coordinators["t1"].describe(),
            "avb": "coordinated (pcap decode in a worker thread; avb_listen.py jack-playback "
                   "subprocess): "
                   + self.coordinators["avb"].describe(),
            "elk": "coordinated (libusb subprocess); daemon YIELDS the can0 lease: "
                   + self.coordinators["elk"].describe(),
            "cal": "coordinated (calibration write subprocess); daemon YIELDS the can0 lease: "
                   + self.coordinators["cal"].describe(),
            "uart": "coordinated (RX-only reader): " + self.coordinators["uart"].describe(),
            "plug": "coordinated (chip-tool subprocess): " + self.coordinators["plug"].describe(),
        }

    # ----- IPC dispatch ----------------------------------------------------------------
    async def dispatch(self, op: str, req: dict) -> dict:
        mgr = self.manager
        assert mgr is not None
        if op == "ping":
            return {"pong": True, "version": _version()}
        if op == "status":
            return {"summary": self._summary(),
                    "lifecycle": self.lifecycle.status(), "daemon": self.runstate.status(),
                    "state": self.state.snapshot(), "can": mgr.stats(),
                    "decode": self.decoder.summary() if self.decoder else {"enabled": False,
                                                                           "reason": "--no-decode"},
                    "power_mode": self.power.status(), "door": self.doors.status(),
                    "timesync": self.timesync.status(),
                    "profile": self._profile_info(), "resources": self._resource_table()}
        # ----- lifecycle: idle <-> energized, all EXPLICIT ------------------------------
        if op == "lifecycle.status":
            return {"summary": self._summary(), **self.lifecycle.status(),
                    "daemon": self.runstate.status()}
        if op in ("energize", "keepalive.start"):
            kw: dict = {"wake": op == "energize" and _truthy(req.get("wake"), True)}
            if req.get("duration") is not None:
                kw["duration"] = float(req["duration"])
            if req.get("hold_after") is not None:
                kw["hold_after"] = float(req["hold_after"])
            if req.get("timesync") is not None:      # per-call override of auto_timesync
                kw["auto_timesync"] = _truthy(req.get("timesync"))
            if op == "energize" and _truthy(req.get("force")):
                kw["force_wake"] = True              # play the wake window without the probe
            if kw["wake"] and not _truthy(req.get("wait")):
                return self.lifecycle.energize_start(**kw)      # a wake can take up to the cap
            return await self.lifecycle.energize(**kw)
        if op in ("deenergize", "keepalive.stop"):
            # stopping the keepalive IS leaving the energized state (see lifecycle.py)
            return await self.lifecycle.deenergize()
        if op == "lifecycle.ack":
            r = self.runstate.ack()
            self._notify_status()
            return r
        if op == "autorestore.status":
            return self.desired.status()
        if op == "autorestore.enable":
            return self.lifecycle.set_auto_restore(True)
        if op == "autorestore.disable":
            return self.lifecycle.set_auto_restore(False)
        if op == "autorestore.clear":
            return self.lifecycle.clear_saved()
        # ----- driver door (0x4DA): VERIFIED frames only, one-shot, energized only ----------
        if op == "door.states":
            return doors_mod.catalog()
        if op == "door.send":
            want = req.get("state")
            try:
                return await self.lifecycle.door_send(want)
            except doors_mod.DoorRefused as e:
                return {"ok": False, "refused": True, "door": want, "error": str(e)}
            except NotEnergized as e:
                return {"ok": False, "requires": "energized", "door": want, "error": str(e)}
        # ----- steering-wheel buttons (0x526): VERIFIED frames only -------------------------
        # button.<name>.press is NON-destructive (press + release, energized only, no confirm);
        # button.mute.hold.reset is DESTRUCTIVE (VIP reset via the raw input; NOT ecu.reset).
        if op == "button.states":
            return swc_mod.catalog()
        if op.startswith("button.") and op.endswith(".press"):
            want = op[len("button."):-len(".press")]
            try:
                return await self.lifecycle.button_press(
                    want, dwell_s=float(req.get("dwell", swc_mod.PRESS_DWELL_S)))
            except swc_mod.SwcRefused as e:
                return {"ok": False, "refused": True, "button": want, "error": str(e)}
            except NotEnergized as e:
                return {"ok": False, "requires": "energized", "button": want, "error": str(e)}
            except ValueError as e:
                return {"ok": False, "button": want, "error": str(e)}
        if op == "button.mute.hold.reset":
            return await self._button_mute_hold_reset(req)
        if op == "decode.snapshot":
            if self.decoder is None:
                return {"enabled": False, "reason": "--no-decode", "messages": []}
            return self.decoder.snapshot()
        if op == "can.link":
            return await mgr.refresh_link()
        if op == "radio.wake":
            # EXPLICIT only: the daemon never wakes the radio by itself.
            if self.profile is None:
                return {"ok": False, "error": "no harness profile loaded (--profile); the wake "
                                              "window is the captured cycle from that file"}
            flush = str(req.get("flush", "true")).lower() not in ("0", "false", "no")
            try:
                kw = {}
                if req.get("hold_after") is not None:
                    kw["hold_after"] = float(req["hold_after"])
                r = self.wake.start(self.profile, flush=flush,
                                    settle=float(req.get("settle", 0.0)),
                                    duration=float(req.get("duration", prof.STARTUP_WINDOW_S)),
                                    **kw)
            except (WakeBusy, ValueError) as e:
                return {"ok": False, "error": str(e)}
            if str(req.get("wait", "")).lower() in ("1", "true", "yes"):
                return {"ok": True, **r, "result": await self.wake.wait()}
            return {"ok": True, **r, "note": "running; poll radio.wake.status or state.wake"}
        if op == "radio.wake.status":
            return {"running": self.wake.running, **self.wake.last}
        # ----- engine power mode (0x284): VERIFIED frames only, EXPLICIT ops only -----------
        if op == "power.modes":
            return powermode.catalog()
        if op == "power.repeat.status":
            return self.power.status()
        if op in ("power.repeat.start", "power.send"):
            mode = req.get("mode")
            try:
                if op == "power.send":
                    return await self.lifecycle.power_send(mode)
                return await self.lifecycle.power_repeat(
                    mode, period=float(req.get("period", powermode.DEFAULT_PERIOD_S)))
            except powermode.PowerModeRefused as e:
                return {"ok": False, "refused": True, "mode": mode, "error": str(e)}
            except NotEnergized as e:
                return {"ok": False, "requires": "energized", "mode": mode, "error": str(e)}
            except ValueError as e:
                return {"ok": False, "mode": mode, "error": str(e)}
        if op == "power.repeat.stop":
            return await self.lifecycle.power_stop()
        # ----- CAN time-sync (0x535 UTC + 0x534 local, advancing) on the co-send lane ---------
        if op == "time.set":
            return await self._time_set(req)
        if op == "time.status":
            return self.timesync.status()
        if op == "time.stop":
            return await self.timesync.stop()
        if op == "resources":
            return self._resource_table()
        if op == "can.cosend":
            frame = _frame_from_req(req)
            return await mgr.cosend(frame)
        if op == "can.lease.acquire":
            holder = str(req.get("holder") or "unknown")
            try:
                token = await mgr.acquire_lease(holder, timeout=req.get("timeout", 0.0))
            except LeaseBusy as e:
                return {"ok": False, "busy": True, "error": str(e)}
            return {"ok": True, "token": token, "holder": holder}
        if op == "can.lease.release":
            return mgr.release_lease(str(req.get("token") or ""))
        if op == "adb.tcp.enable":
            return await self._adb_tcp_enable(req)
        if op in ("adb.devices", "elk.probe", "uart.status"):
            name = op.split(".")[0]
            return await self.coordinators[name].handle(op)
        if op.startswith("t1."):
            # T1 link / 802.1Q subinterfaces / dumpcap captures. Host-side only; the coordinator
            # refuses any interface other than the T1 parent and its own .<vlan> subifs.
            return await self.coordinators["t1"].handle(op, req)
        if op.startswith("avb."):
            # IEEE 1722 AVTP decode of T1 VLAN 2 captures. Receive/analyze only: reads pcaps,
            # and avb.snapshot captures through the T1 coordinator above. avb.listen.* supervises
            # the receive-only avb_listen.py child (csm_amp -> the Pi's 3.5 mm jack);
            # avb.stream.* a second one writing the downmix to a local named pipe.
            return await self.coordinators["avb"].handle(op, req)
        # ----- bench 12V plug (Matter / chip-tool). Independent of energized / radio state: it is
        # the recovery for an unresponsive radio, so the destructive ops need ONLY a confirm. ---
        if op in ("plug.read", "plug.on"):
            return await self.coordinators["plug"].handle(op, req)
        if op in ("plug.off", "plug.toggle", "plug.cycle"):
            return await self._plug_destructive(op, req)
        if op == "uart.tail":
            # Last N lines of the RX-only VIP console ring (n=40 default; since=<seq> for deltas).
            return self.coordinators["uart"].tail(req)
        # ----- ELK entry seam (daemon YIELDS the can0 lease to the subprocess) ---------------
        if op == "elk.check":
            # Non-destructive readiness; lease-wrapped, no lifecycle change, no confirm needed.
            return await self.coordinators["elk"].check(req.get("iface") or self.args.iface)
        if op == "elk.enter":
            return await self._elk_enter(req)
        # ----- calibration seam (daemon YIELDS the can0 lease to the subprocess) --------------
        if op == "cal.preview":
            # NON-destructive, no bus: classify the package (genuine vs 0x613/0x614-XCP-write).
            # A single `file`/`container` is accepted instead of a package_dir (individual writes).
            return await self.coordinators["cal"].preview(
                str(req.get("package_dir") or "") or None, slots=_slots(req),
                container=_cal_container(req))
        if op == "cal.test":
            # Non-destructive 613/614 dev-link health check; lease-wrapped, no confirm needed.
            return await self.coordinators["cal"].test(req.get("iface") or self.args.iface)
        if op == "cal.verify":
            # Non-destructive F182 readback; lease-wrapped.
            return await self.coordinators["cal"].verify(
                str(req.get("package_dir") or "") or None, slots=_slots(req),
                iface=req.get("iface") or self.args.iface, container=_cal_container(req))
        if op == "cal.write":
            return await self._cal_write(req)
        if op == "cal.erase":
            return await self._cal_erase(req)
        if op == "ecu.reset":
            return await self._ecu_reset(req)
        # ----- factory reset seam (RID 0x0247 full AAOS user-data wipe; daemon yields the lease) --
        if op == "factory.reset":
            return await self._factory_reset(req)
        if op == "factory.reset.test":
            # NON-destructive dry run (mirrors cal.test): no confirm, no recovery; lease-wrapped.
            return await self.coordinators["cal"].factory_reset_test(
                req.get("iface") or self.args.iface)
        raise ValueError(f"unknown op {op!r}")

    async def _adb_tcp_enable(self, req: dict) -> dict:
        """adb.tcp.enable: switch the USB-authorized radio adbd into TCP mode on its verified T1
        listener (port 9040), then connect over the Vehicle LAN through a source-bound loopback
        relay -- `adb tcpip 9040` -> ~2s adbd restart -> start relay (upstream bound to an allow-
        listed VLAN-5 source) -> `adb connect 127.0.0.1:<relay port>`. The connect is not direct:
        `adb connect` cannot select its outbound source and the radio firewall is source-gated, so
        the relay preserves an allow-listed VLAN-5 source (platform/ethernet_networking.md 4.3).

        NO confirm gate. The operation is non-destructive and reversible: adbd simply restarts in
        TCP mode (undone by `adb usb`, a USB reconnect, or a power cycle) and writes no persistent
        state -- unlike cal.write / cal.erase / factory.reset, nothing is flashed or wiped. It does,
        however, require the SoC to be awake for adbd to be running at all, so it gates on
        energized + radio-responding, in that order, exactly like the other radio-dependent ops,
        before the coordinator runs. The USB-device and T1-VLAN5 preconditions are the coordinator's
        (AdbCoordinator.tcp_enable); it is handed the T1 coordinator for the read-only VLAN-5 check.
        Port / target / settle: platform/ethernet_networking.md 4.3, coordinators/t1.py."""
        # 1) energized: the keepalive must be holding the SoC awake (adbd only runs while it is up).
        if not (self.lifecycle and self.lifecycle.energized):
            return {"ok": False, "requires": "energized",
                    "error": "adb.tcp.enable needs the bench energized (keepalive holding the SoC "
                             "awake so adbd is running); run `energize` first. Nothing was run."}
        # 2) radio actually answering: energized does NOT guarantee the SoC is up -- a no-ACK bus
        #    keeps the keepalive "running" while nothing replies, and adbd would not be running.
        if not self.manager.radio_responding():
            return {"ok": False, "requires": "radio-responding",
                    "error": "the bench is energized but the radio is not answering on can0 (no "
                             "recent frames); the SoC is likely asleep and adbd not running. "
                             "Nothing was run. Check the radio is powered/awake, then retry."}
        return await self.coordinators["adb"].tcp_enable(self.coordinators["t1"])

    async def _plug_destructive(self, op: str, req: dict) -> dict:
        """plug.off / plug.toggle / plug.cycle can hard-cut the radio's 12V. Gate: an explicit
        confirm token and nothing else (NOT energized / radio-responding: these are used exactly
        when the radio is unresponsive). The daemon itself keeps running; the Pi is not on the plug."""
        if not (_truthy(req.get("confirm")) or str(req.get("token") or "").strip()):
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": f"{op} can hard-cut 12V to the radio/bench; pass confirm=true (or a "
                             "token) to proceed. Nothing was sent."}
        plug = self.coordinators["plug"]
        if op == "plug.off":
            return await plug._guarded(plug.off())
        if op == "plug.toggle":
            return await plug._guarded(plug.toggle())
        return await plug._guarded(plug.cycle(req.get("delay")))

    async def _ecu_reset(self, req: dict) -> dict:
        """DESTRUCTIVE UDS ECUReset (the documented post-cal+verify finalization): reboots the VIP
        and, with the keepalive then WITHHELD, drops the SoC so the bench lands at idle. Gated here
        like cal.write / elk.enter; the lease-wrapped exchange lives in the cal coordinator."""
        # 1) explicit confirm token: it resets the VIP and drops the SoC, so never implicit.
        if not (_truthy(req.get("confirm")) or str(req.get("token") or "").strip()):
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": "ecu.reset resets the VIP (ECUReset) and then drops the SoC; pass "
                             "confirm=true (or a token) to proceed. Nothing was sent."}
        # 2) energized: the keepalive must be holding the SoC awake so the radio answers 10 03.
        if not (self.lifecycle and self.lifecycle.energized):
            return {"ok": False, "requires": "energized", "destructive": True,
                    "error": "ecu.reset needs the bench energized (keepalive running so the radio "
                             "answers the extended session); run `energize` first. Nothing was sent."}
        # 3) radio actually answering: energized does NOT guarantee the radio is up -- UDS would
        #    just time out on a no-ACK bus.
        if not self.manager.radio_responding():
            return {"ok": False, "requires": "radio-responding", "destructive": True,
                    "error": "the bench is energized but the radio is not answering on can0 (no "
                             "recent frames); the extended session would time out. Nothing was sent. "
                             "Check the radio is powered/awake, then retry."}
        # 4) refuse (not queue) while another destructive cal/factory op holds the bus.
        busy = _busy_refusal(self)
        if busy is not None:
            return busy
        self._destructive_lock = "ecu.reset"
        try:
            r = await self.coordinators["cal"].reset(req.get("iface") or self.args.iface)
        finally:
            self._destructive_lock = None
        if r.get("ok"):
            # A deliberate VIP reboot that leaves normal energized operation: withhold the keepalive
            # (deenergize stops keepalive/power-repeat/door and clears state) so the SoC stays down
            # and the bench lands at idle. Clear radio.mode.
            de = await self.lifecycle.deenergize()
            r["lifecycle"] = {"transition": "energized->idle (VIP reset; keepalive withheld -> SoC "
                                            "shuts down)", "deenergize": de.get("stopped")}
            self.state.update("radio", mode=None, responding=False)
            r["note"] = ("VIP reset (BRR_RESET_REASON_VIP_SOFTWARE); keepalive withheld -> SoC shuts "
                         "down -> idle")
        return r

    async def _button_mute_hold_reset(self, req: dict) -> dict:
        """DESTRUCTIVE mute-hold reset (button.mute.hold.reset): hold CAN 0x526 b5 bit7 at ~100 ms
        for hold_s (default 12 s; 11..15) so the VIP's ~10 s sustained-condition timer expires and
        it requests a reset -- coordinated SoC shutdown, then VIP software reset
        (BRR_RESET_REASON_VIP_SOFTWARE, the same reset reason as ecu.reset's UDS ECUReset, by a
        different trigger). Gated confirm -> energized -> radio-responding, in that order, like
        ecu.reset / factory.reset. There is no UDS response: swc.SwcButtons.hold_mute_reset reports
        only observed evidence (radio silence on can0 after responding, or a VIP UART reset line).
        Auto-recovery is the shared _vip_reset_recovery (recovery.py: deenergize -> settle ->
        forced-wake energize -> Run, verified transmitting -> radio check; one plug.cycle
        escalation). It runs ONLY when that evidence is present; otherwise nothing is claimed and
        nothing is recovered. Its outcome is reported in `recovery` and never changes the hold's
        own result. Sources: platform/can_network.md (0x526), runtime/boot_timing.md (mute-hold
        reset, 2026-11-15/16)."""
        # 1) explicit confirm token: the radio restarts, so never implicit.
        if not (_truthy(req.get("confirm")) or str(req.get("token") or "").strip()):
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": "button.mute.hold.reset holds the steering-wheel MUTE input (CAN 0x526 "
                             "b5 bit7) past the VIP's ~10 s reset timer -- the VIP then shuts the "
                             "SoC down and resets itself (the radio restarts). This is not ecu.reset "
                             "(no UDS); pass confirm=true (or a token) to proceed. Nothing was sent."}
        # 2) energized: the hold is co-sent next to the keepalive; it holds every tick otherwise.
        if not (self.lifecycle and self.lifecycle.energized):
            return {"ok": False, "requires": "energized", "destructive": True,
                    "error": "button.mute.hold.reset needs the bench energized (keepalive running); "
                             "run `energize` first. Nothing was sent."}
        # 3) radio actually answering: needed for the VIP to act on the input, and the
        #    "radio stopped responding" evidence is meaningless unless it was responding before.
        if not self.manager.radio_responding():
            return {"ok": False, "requires": "radio-responding", "destructive": True,
                    "error": "the bench is energized but the radio is not answering on can0 (no "
                             "recent frames). Nothing was sent. Check the radio is powered/awake, "
                             "then retry."}
        try:
            r = await self.swc.hold_mute_reset(
                hold_s=float(req.get("hold_s", swc_mod.DEFAULT_HOLD_S)))
        except swc_mod.SwcRefused as e:
            return {"ok": False, "refused": True, "destructive": True, "error": str(e)}
        except (TypeError, ValueError) as e:
            return {"ok": False, "destructive": True, "error": f"{e}. Nothing was sent."}
        if r.get("reset_evidence"):
            r["recovery"] = await self._vip_reset_recovery("button.mute.hold.reset")
            r["note"] = ("reset evidence observed (" + r.get("observed", "") + "); VIP-reset "
                         "recovery ran: " + _recovery_summary(r["recovery"]))
        else:
            r["recovery"] = None
            r["note"] = ("no reset evidence observed; the reset is NOT claimed and no auto-recovery "
                         "ran. If the radio did restart, re-assert Run with `power.repeat.start "
                         "mode=run`.")
        return r

    async def _cal_write(self, req: dict) -> dict:
        """DESTRUCTIVE persistent calibration write. Gated here, in order, exactly like elk.enter
        (it is at least as dangerous -- a persistent flash write). The lease-wrapped subprocess
        lives in the cal coordinator. Unlike ELK this op issues no ECUReset, and releasing the lease
        resumes the keepalive -- but the radio does NOT stay up: the write ends with the VIP's own
        apply-reset (IPC_ID_RequestEmergencyUnmount -> ShutdownType 2 -> VIP software reset,
        vip_ipc_ghs 2.5), and without a Run power mode actually on the wire the rebooted VIP goes
        evSuspendFault -> Unmount Timeout -> CSM_Sleep (UART, ~21.3 s uptime).

        AUTO-RECOVERY (_vip_reset_recovery, recovery.py) therefore runs after a write that is
        `ok` AND took the MODIFIED (0x613/0x614 XCP write) path per the preview. That is the only
        path with evidence: the vip_ipc_ghs 2.5 capture and the bench incident were both modified
        writes. A GENUINE (stock-only) write is not captured either way -- 2.5 describes the
        apply-reset as part of the VIP's $34/$36/$37 pipeline, which a genuine write also uses,
        but no genuine write has been observed through it -- so it is deliberately NOT
        auto-recovered (`recovery: None`, and the note says so) rather than power-cycled on an
        assumption. A failed write is left untouched. The recovery outcome is reported in
        `recovery` and never changes the write's own `ok`.

        `prepare=true` (opt-in): if the bench is not already energized, energize it (plain
        lifecycle.energize(wake=True) -- no force_wake, no plug-cycle escalation, ever) and, once
        energized, wait up to PREPARE_RADIO_WAIT_S for radio_responding before falling through to
        the (unchanged) energized/radio-responding gate below. If that gate still fails afterward,
        cal.write REFUSES exactly as it always has -- prepare only automates the two non-destructive
        steps a caller would otherwise run by hand (`energize`, then wait); it never weakens or
        skips the gate. It never stops T1 captures, AVB listen or power.repeat: none of those
        touch can0 (T1/AVB are Ethernet) and power.repeat already pauses while the write holds the
        bus lease. Without prepare=true the gate order is exactly as before: confirm -> energized
        -> radio-responding -> package.

        `token` (in place of confirm=true): must equal the `digest` cal.preview reports for this
        exact package/container/slots -- a confirm bound to what was previewed, not a free pass.
        On the token or prepare path the package is classified (non-destructive, no bus) BEFORE
        anything wakes, so a mismatched token or an unloadable package refuses without energizing.
        The package is classified again right before the write; on the token path its digest must
        still match (a file swapped during the prepare wait is caught there too).

        Owns the `cal_write` state key for the whole call: phase (preparing / energizing /
        waiting-radio / writing / recovering / done / failed / refused) plus run_id, started_at,
        finished_at, ok, error, recovery. Per-slot progress during `writing` comes from the
        coordinator's on_progress callback, merged in verbatim. `done` is reported only AFTER the
        recovery step (if any) has returned. Refuses with `busy: true` -- and leaves the running
        op's state untouched -- if another destructive cal/factory/ecu op is already running (a
        second cal.write is refused, not queued behind the bus lease)."""
        package_dir = str(req.get("package_dir") or "") or None
        container = _cal_container(req)
        slots = _slots(req)
        confirm_direct = _truthy(req.get("confirm"))
        token = str(req.get("token") or "").strip()
        token_path = bool(token) and not confirm_direct
        prepare = _truthy(req.get("prepare"))
        # 1) explicit confirm token: it is a persistent flash write, so never on an implicit request.
        if not confirm_direct and not token:
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": "cal.write persistently overwrites a calibration slot on the real ECU; "
                             "pass confirm=true (or a token matching cal.preview's digest) to "
                             "proceed. Nothing was sent."}
        busy = _busy_refusal(self)
        if busy is not None:
            return busy
        run_id = uuid.uuid4().hex[:12]
        self._destructive_lock = f"cal.write:{run_id}"
        self.state.set("cal_write", {
            "run_id": run_id, "phase": "preparing", "ok": None, "started_at": time.time(),
            "finished_at": None, "prepare": prepare, "prepared": [], "total": 0, "done": 0,
            "current": None, "slots": {}, "slot_errors": {}, "files": {}, "write_path": None,
            "genuine": None, "modified_slots": [], "error": None, "recovery": None,
            "recovery_note": None})

        def refuse(out: dict) -> dict:
            self.state.update("cal_write", phase="refused", ok=False, finished_at=time.time(),
                              error=out.get("error"), requires=out.get("requires"))
            return out

        cal = self.coordinators["cal"]
        try:
            prepared: list[dict] = []
            # 1b) token / prepare path: classify the package (no bus, no lease) BEFORE anything
            #     wakes, so a stale token or an unloadable package never energizes the bench.
            if token_path or prepare:
                early = await cal.preview(package_dir, slots=slots, container=container)
                if token_path and (not early.get("ok") or token != (early.get("digest") or "")):
                    return refuse(_token_mismatch(early, prepared))
                if not early.get("ok"):
                    return refuse(_package_refusal(early, prepared))
            if prepare:
                if not (self.lifecycle and self.lifecycle.energized):
                    self.state.update("cal_write", phase="energizing")
                    er = await self.lifecycle.energize(wake=True)
                    prepared.append({"step": "energize", "ok": bool(er.get("ok")),
                                     "already": er.get("already"), "via": er.get("via"),
                                     "error": er.get("error")})
                    self.state.update("cal_write", prepared=list(prepared))
                if (self.lifecycle and self.lifecycle.energized
                        and not self.manager.radio_responding()):
                    self.state.update("cal_write", phase="waiting-radio")
                    deadline = time.monotonic() + PREPARE_RADIO_WAIT_S
                    while (time.monotonic() < deadline
                           and not self.manager.radio_responding()):
                        await asyncio.sleep(0.5)
                    prepared.append({"step": "wait_radio_responding",
                                     "ok": self.manager.radio_responding(),
                                     "waited_max_s": PREPARE_RADIO_WAIT_S})
                    self.state.update("cal_write", prepared=list(prepared))
            # 2) energized: the keepalive must be holding the SoC awake for the programming session.
            #    (unchanged gate -- prepare=true above only tries to satisfy it first; it never
            #    bypasses this check, and a failed prepare still refuses here exactly as before.)
            if not (self.lifecycle and self.lifecycle.energized):
                return refuse({"ok": False, "requires": "energized", "destructive": True,
                               "prepared": prepared,
                               "error": "cal.write needs the bench energized (keepalive running "
                                        "so the radio answers the programming session); run "
                                        "`energize` first (or pass prepare=true). Nothing was "
                                        "sent."})
            # 3) radio actually answering: energized does NOT guarantee the radio is up -- a no-ACK
            #    bus keeps the keepalive "running" while nothing replies, and UDS would just time out.
            if not self.manager.radio_responding():
                return refuse({"ok": False, "requires": "radio-responding", "destructive": True,
                               "prepared": prepared,
                               "error": "the bench is energized but the radio is not answering on "
                                        "can0 (no recent frames); the programming session would "
                                        "time out. Nothing was sent. Check the radio is "
                                        "powered/awake, then retry."})
            # 4) a package_dir (or single `file`) that exists and loads (its bytes also decide
            #    genuine vs modified). Containers are routed by their header slot, so filenames are
            #    irrelevant. Re-classified here (after any prepare wait) right before the write.
            preview = await cal.preview(package_dir, slots=slots, container=container)
            if token_path and (not preview.get("ok") or token != (preview.get("digest") or "")):
                return refuse(_token_mismatch(preview, prepared))
            if not preview.get("ok"):
                return refuse(_package_refusal(preview, prepared))
            files = {m["slot"]: m.get("file") for m in (preview.get("members") or [])
                     if m.get("present")}
            pslots = list(preview.get("slots") or [])
            self.state.update("cal_write", phase="writing", files=files,
                              write_path=preview.get("write_path"),
                              genuine=preview.get("genuine"),
                              modified_slots=preview.get("modified_slots") or [],
                              total=len(pslots), slots={s: "pending" for s in pslots})

            def _on_progress(p: dict) -> None:
                self.state.update("cal_write", **p)

            r = await cal.write(package_dir, slots=slots, container=container,
                                on_progress=_on_progress)
            # Surface the resolved write path + slots prominently, and make a MODIFIED (0x613/0x614
            # XCP write) write explicit in the reply (the preview/path must be visible).
            r["requested_slots"] = slots
            r["run_id"] = run_id
            r["prepared"] = prepared
            r["preview"] = {k: preview.get(k) for k in ("genuine", "write_path", "slots",
                                                        "modified_slots", "note", "digest")}
            if r.get("ok") and preview.get("genuine") is False:
                # ok + MODIFIED path: the VIP's own apply-reset follows (vip_ipc_ghs 2.5).
                self.state.update("cal_write", phase="recovering")
                r["recovery"] = await self._vip_reset_recovery("cal.write (modified)")
                r["recovery_note"] = ("modified write applied; the VIP's own apply-reset follows "
                                      "(vip_ipc_ghs 2.5), so VIP-reset recovery ran: "
                                      + _recovery_summary(r["recovery"]))
            elif r.get("ok"):
                r["recovery"] = None
                r["recovery_note"] = ("genuine/stock write: no auto-recovery ran (a VIP apply-reset "
                                      "after a genuine write is not bench-captured either way). If "
                                      "the radio restarts, run `deenergize`, wait a few seconds, "
                                      "`energize force=true wait=true`, `power.repeat.start "
                                      "mode=run`, then check `power.repeat.status` for sends_ok "
                                      "advancing.")
            self.state.update("cal_write", phase="done" if r.get("ok") else "failed",
                              ok=bool(r.get("ok")), finished_at=time.time(),
                              error=None if r.get("ok") else r.get("error"),
                              recovery=r.get("recovery"), recovery_note=r.get("recovery_note"))
            return r
        except BaseException as e:   # incl. cancellation: never leave the UI stuck in "writing"
            self.state.update("cal_write", phase="failed", ok=False, finished_at=time.time(),
                              error=f"{type(e).__name__}: {e}")
            raise
        finally:
            self._destructive_lock = None

    async def _cal_erase(self, req: dict) -> dict:
        """DESTRUCTIVE calibration clear (RID 0249 clearAllOverrides). Gated here exactly like
        cal.write / ecu.reset -- confirm + energized + radio-responding, in that order. It
        IRREVERSIBLY reverts ALL 14 calibration slots to base part 70008, so the radio then boots
        to NoCalibration(0xE) and recovery needs a full 14-container reprogram. No package is
        involved (it is the inverse of a write). No reboot here: the lease-wrapped routine runs and
        the bench stays energized -- follow with ecu.reset or a power cycle to realize it."""
        # 1) explicit confirm token: an irreversible clear of every slot, so never implicit.
        if not (_truthy(req.get("confirm")) or str(req.get("token") or "").strip()):
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": "cal.erase runs RID 0249 clearAllOverrides -- it IRREVERSIBLY reverts "
                             "ALL 14 calibration slots to base part 70008 (the radio boots to "
                             "NoCalibration; recovery needs a full 14-container reprogram). Pass "
                             "confirm=true (or a token) to proceed. Nothing was sent."}
        # 2) energized: the keepalive must be holding the radio awake for the session + routine.
        if not (self.lifecycle and self.lifecycle.energized):
            return {"ok": False, "requires": "energized", "destructive": True,
                    "error": "cal.erase needs the bench energized (keepalive holding the radio "
                             "awake for the extended session); run `energize` first. Nothing was "
                             "sent."}
        # 3) radio actually answering: energized does NOT guarantee the radio is up.
        if not self.manager.radio_responding():
            return {"ok": False, "requires": "radio-responding", "destructive": True,
                    "error": "the bench is energized but the radio is not answering on can0 (no "
                             "recent frames); the session would time out. Nothing was sent. Check "
                             "the radio is powered/awake, then retry."}
        # 4) refuse (not queue) a second destructive cal/factory op already in flight.
        busy = _busy_refusal(self)
        if busy is not None:
            return busy
        self._destructive_lock = "cal.erase"
        try:
            return await self.coordinators["cal"].erase(req.get("iface") or self.args.iface)
        finally:
            self._destructive_lock = None

    async def _factory_reset(self, req: dict) -> dict:
        """DESTRUCTIVE + IRREVERSIBLE full AAOS user-data wipe (RID 0x0247). Gated here, in order,
        exactly like cal.write / cal.erase / ecu.reset -- confirm + energized + radio-responding --
        before the lease-wrapped subprocess (factory_reset_can0.py --confirm) runs. No package arg
        (the routine takes none). On a GENUINE 71 01 02 47 the VIP drives its own coordinated
        apply-reset/reboot (vip_ipc_ghs 2.5), so the SoC would otherwise sleep/Unmount-Timeout; this
        op therefore AUTO-RECOVERS afterward with the shared _vip_reset_recovery (recovery.py:
        deenergize -> settle -> forced-wake energize -> Run, verified transmitting -> radio check;
        one plug.cycle escalation) -- but only after a real wipe, never after a refused/failed
        attempt. The recovery outcome is reported in `recovery` and never changes the wipe's own
        `ok`. Routine, gate value and the UDS sequence trace to
        research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md."""
        # 1) explicit confirm token: an irreversible full user-data wipe, so never implicit.
        if not (_truthy(req.get("confirm")) or str(req.get("token") or "").strip()):
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": "factory.reset runs RID 0x0247 (RoutineControl start) over CAN-UDS -- "
                             "an IRREVERSIBLE full AAOS user-data wipe of the energized radio. Pass "
                             "confirm=true (or a token) to proceed. Nothing was sent."}
        # 2) energized: the keepalive must hold the SoC awake for the session + SecurityAccess.
        if not (self.lifecycle and self.lifecycle.energized):
            return {"ok": False, "requires": "energized", "destructive": True,
                    "error": "factory.reset needs the bench energized (keepalive holding the radio "
                             "awake for the session + SecurityAccess); run `energize` first. Nothing "
                             "was sent."}
        # 3) radio actually answering: energized does NOT guarantee the radio is up -- a no-ACK bus
        #    keeps the keepalive "running" while nothing replies, and the UDS would just time out.
        if not self.manager.radio_responding():
            return {"ok": False, "requires": "radio-responding", "destructive": True,
                    "error": "the bench is energized but the radio is not answering on can0 (no "
                             "recent frames); the session would time out. Nothing was sent. Check "
                             "the radio is powered/awake, then retry."}
        # 4) refuse (not queue) a second destructive cal/factory op already in flight.
        busy = _busy_refusal(self)
        if busy is not None:
            return busy
        self._destructive_lock = "factory.reset"
        try:
            r = await self.coordinators["cal"].factory_reset(req.get("iface") or self.args.iface)
            # Auto-recovery ONLY after a genuinely successful wipe (71 01 02 47) and lease released.
            # A refused/failed attempt returns ok=False and is left untouched.
            if r.get("ok"):
                r["recovery"] = await self._vip_reset_recovery("factory.reset")
                r["note"] = ("RID 0x0247 accepted (71 01 02 47); the VIP drives its own apply-reset/"
                             "reboot (vip_ipc_ghs 2.5), so VIP-reset recovery ran: "
                             + _recovery_summary(r["recovery"]))
            return r
        finally:
            self._destructive_lock = None

    async def _vip_reset_recovery(self, trigger: str) -> dict:
        """The ONE recovery every VIP-reset-triggering op uses (cal.write on the modified path,
        factory.reset, button.mute.hold.reset); ecu.reset and cal.erase deliberately do not.
        Runs recovery.vip_reset_recovery -- stages, constants and their evidence are documented
        there:
          deenergize -> SETTLE_S idle -> energize(force_wake=True) -> power_repeat("run") ->
          verify Run is actually transmitted (sends_ok advancing, last tick sent, no keepalive
          frame outstanding, within RUN_VERIFY_TIMEOUT_S) -> radio still up at OBSERVE_S;
          on failure ONE plug.cycle (hard 12V cycle, issued here without a further confirm: the
          triggering op was itself confirm-gated) and ONE more attempt; then idle + failure.
        Bounded (2 attempts, 1 plug.cycle, no loop) and non-fatal: every stage's outcome is in the
        reply and nothing is raised into the triggering op."""
        plug = self.coordinators.get("plug")
        plug_cycle = None if plug is None else (lambda: plug._guarded(plug.cycle()))
        try:
            return await recovery.vip_reset_recovery(
                self.lifecycle, self.manager, self.power, plug_cycle, trigger=trigger)
        except Exception as ex:  # noqa: BLE001 -- recovery is never fatal to the triggering op
            return {"ok": False, "trigger": trigger, "error": f"{type(ex).__name__}: {ex}"}

    async def _time_set(self, req: dict) -> dict:
        """CAN time-sync (time.set): co-send advancing 0x535 (UTC) [+ 0x534 (local)] over the
        TimeVerifier acceptance window. Defaults to the host's current UTC/local time (sets the real
        time); pass utc=/local= ISO 'YYYY-MM-DDTHH:MM:SS' to set a target, or local=none for
        UTC-only (no timezone inference). Not a destructive op -- it only sends time frames on the
        co-send lane -- so it is not token-gated; it needs the bench energized (the co-send holds
        otherwise) plus the radio's auto_time=1 and a VALID calibration (vehicle time source), which
        it surfaces rather than enforces."""
        def _iso(v):
            s = str(v or "").strip()
            if not s or s.lower() in ("now", "auto"):
                return None
            try:
                return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")
            except ValueError as e:
                raise ValueError(f"bad datetime {s!r} (want YYYY-MM-DDTHH:MM:SS): {e}") from e

        with_local = str(req.get("local") or "").strip().lower() not in ("none", "false", "no", "off")
        try:
            r = await self.timesync.start(
                utc=_iso(req.get("utc")),
                local=_iso(req.get("local")) if with_local else None,
                with_local=with_local,
                window_s=float(req.get("window", timesync.DEFAULT_WINDOW_S)),
                period=float(req.get("period", timesync.DEFAULT_PERIOD_S)))
        except (ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        if not (self.lifecycle and self.lifecycle.energized):
            r["warning"] = "bench not energized -- ticks are HELD until you energize"
        return r

    async def _elk_enter(self, req: dict) -> dict:
        """DESTRUCTIVE ELK entry: reboots the SoC into ELK. Token-gated + energized-gated here;
        the lease-wrapped subprocess lives in the elk coordinator. On success the keepalive-held
        state is meaningless (the SoC rebooted), so transition back to idle and flag radio.mode."""
        # 1) explicit confirm token: it reboots the unit, so never on an implicit request.
        if not (_truthy(req.get("confirm")) or str(req.get("token") or "").strip()):
            return {"ok": False, "requires": "confirm", "destructive": True,
                    "error": "elk.enter reboots the SoC into ELK; pass confirm=true (or a token) "
                             "to proceed. Nothing was sent."}
        # 2) energized: the keepalive must be holding the SoC awake. Refuse clearly if idle.
        if not (self.lifecycle and self.lifecycle.energized):
            return {"ok": False, "requires": "energized", "destructive": True,
                    "error": "elk.enter needs the bench energized (keepalive running so the radio "
                             "answers SecurityAccess); run `energize` first. Nothing was sent."}
        # 3) radio actually answering: energized (keepalive running) does NOT guarantee the radio
        #    is up -- a no-ACK bus keeps the keepalive "running" while nothing replies, and then
        #    SecurityAccess would just time out. Hard-check that the radio's own frames are
        #    arriving and refuse fast if not.
        if not self.manager.radio_responding():
            return {"ok": False, "requires": "radio-responding", "destructive": True,
                    "error": "the bench is energized but the radio is not answering on can0 (no "
                             "recent frames); SecurityAccess would time out. Nothing was sent. "
                             "Check the radio is powered/awake, then retry."}
        r = await self.coordinators["elk"].enter(req.get("iface") or self.args.iface)
        if r.get("ok"):
            # A deliberate reboot that leaves normal energized operation. The coordinator already
            # stopped the keepalive UNDER the lease (no stray 0x53B on release); deenergize now
            # finalizes idle -- forget the power-mode repeat / door and clear state -- then flag
            # radio.mode.
            de = await self.lifecycle.deenergize()
            r["lifecycle"] = {"transition": "energized->idle (SoC rebooted into ELK)",
                              "deenergize": de.get("stopped")}
            self.state.update("radio", mode="elk")
        return r

    def _profile_info(self) -> dict:
        if self.profile is None:
            return {"loaded": False, "note": "the keepalive needs no profile (0x53B is fixed), "
                                             "but waking a sleeping radio does"}
        p = self.profile
        return {"loaded": True, "path": p.path, "digest": p.digest, "frames": len(p.frames),
                "period": p.period, "bitrate": p.bitrate, "evidence": prof.PROFILE_EVIDENCE}

    # ----- lifecycle -------------------------------------------------------------------
    async def run(self) -> int:
        a = self.args
        a.socket = resolve_socket(a)
        a.state_dir = resolve_state_dir(a)
        # the keepalive needs no profile (0x53B is fixed); waking a sleeping radio does
        if a.profile:
            try:
                self.profile = prof.load_profile(a.profile, require_digest=a.require_digest)
                self.state.update("radio", profile_digest=self.profile.digest)
            except Exception as e:  # noqa: BLE001 -- a bad/absent profile must not stop the owner
                print(f"profile not loaded ({type(e).__name__}: {e}); the radio cannot be woken "
                      "from sleep without it", file=sys.stderr)

        use_null = a.null or a.self_test or not SOCKETCAN_AVAILABLE
        if a.null or a.self_test:
            self.backend = NullCanBackend(ack=not a.no_ack)
        elif not SOCKETCAN_AVAILABLE:
            print("SocketCAN unavailable on this host; refusing to pretend. Use --null for a "
                  "virtual bus.", file=sys.stderr)
            return 2
        else:
            self.backend = SocketCanBackend(a.iface, bring_up=not a.no_bring_up)

        self.manager = CanBusManager(self.backend, self.state, iface=a.iface)
        self.coordinators = build_coordinators(self.state, manager=self.manager)
        start = self._init_lifecycle()           # reads how the previous run ended
        print(f"start: {start['kind']} ({start['detail']}); state dir {a.state_dir}"
              + ("" if self.runstate.persistent else " [NOT WRITABLE: restart visibility and "
                                                     "auto-restore are in-memory only]"),
              file=sys.stderr)

        try:
            info = await self.manager.start()
        except Exception as e:  # noqa: BLE001
            print(f"can0 bring-up failed: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(f"can0 owned ({self.backend.name}), IDLE -- transmitting nothing: {info}",
              file=sys.stderr)

        # Optional read-only RX subscriber: raw frames -> named signals in the state store.
        # A missing DBC / parser leaves it disabled (raw-only); it can never stop the owner.
        if not a.no_decode:
            self.decoder = SignalDecoder(self.manager, self.state, dbc_path=a.dbc)
            d = await self.decoder.start()
            print("decoder: " + (f"{d['message_count']} messages from {d['dbc']}" if d["enabled"]
                                 else f"DISABLED, raw-only ({d['reason']})"), file=sys.stderr)
        else:
            self.state.set("decode", {"enabled": False, "reason": "--no-decode"})

        self.ipc = IpcServer(a.socket, self.dispatch, manager=self.manager, state=self.state)
        try:
            await self.ipc.start()
        except OSError as e:
            # e.g. unwritable dir or an over-long AF_UNIX path: release can0 cleanly, don't
            # leave the keepalive running with no way to reach the daemon.
            print(f"IPC socket {a.socket!r} failed: {type(e).__name__}: {e}", file=sys.stderr)
            self.ipc = None
            await self._shutdown()
            return 1
        print(f"IPC serving at {a.socket}", file=sys.stderr)

        self._install_signals()
        self.runstate.systemd = await asyncio.to_thread(systemd_restarts)
        sd_notify("READY=1")
        self._notify_status()
        self._watchdog_task = asyncio.create_task(self._watchdog())
        if not a.self_test:
            # Auto-restore: OFF by default -> this only records "landed at idle". When the user
            # has turned it on, the saved setup is re-applied in the background.
            self._restore_task = asyncio.create_task(self._restore(), name="auto-restore")

        if a.self_test:
            rc = await self._self_test()
            await self._shutdown()
            return rc

        if use_null and not (a.null or a.self_test):
            print("(running on null bus)", file=sys.stderr)
        stop = asyncio.ensure_future(self._stop.wait())
        lost = asyncio.ensure_future(self.manager.failed.wait())
        await asyncio.wait({stop, lost}, return_when=asyncio.FIRST_COMPLETED)
        for f in (stop, lost):
            f.cancel()
        if self.manager.failed.is_set() and not self._stop.is_set():
            # can0 is gone or bus-off: exit non-zero so Restart=always redoes the pinned
            # bring-up, instead of staying "alive" (and petting the watchdog) with a dead bus.
            print(f"can0 lost: {self.manager.fail_reason}; exiting for a supervised restart",
                  file=sys.stderr)
            self.runstate.mark_stopped(clean=False, reason=f"can0 lost: {self.manager.fail_reason}")
            await self._shutdown()
            return 1
        print("stop requested (signal): shutting down", file=sys.stderr)
        # The clean-stop marker: its ABSENCE at the next start is how a crash / kill / power
        # loss is told apart from an orderly stop.
        self.runstate.mark_stopped(clean=True, reason="signal (SIGTERM/SIGINT)")
        await self._shutdown()
        return 0

    # ----- lifecycle wiring ------------------------------------------------------------
    def _init_lifecycle(self) -> dict:
        """Build everything that exists per daemon lifetime on top of the can0 owner. (The
        self-test calls it again to simulate a restart over the same state dir.)"""
        a = self.args
        self.runstate = RunState(a.state_dir)
        start = self.runstate.begin()
        self.desired = DesiredStore(
            a.state_dir, forced_off=os.environ.get("PIBENCH_AUTO_RESTORE", "").lower()
            in ("off", "0", "false", "no"))
        self.wake = WakeActivity(self.manager, self.state)
        self.power = powermode.PowerModeRepeater(self.manager, self.state)   # idle until asked
        self.timesync = timesync.TimeSyncInjector(self.manager, self.state)  # idle until asked
        self.doors = doors_mod.DoorControl(self.manager, self.state)
        self.swc = swc_mod.SwcButtons(self.manager, self.state,
                                      uart=self.coordinators.get("uart"))
        self.lifecycle = Lifecycle(self.manager, self.state, self.wake, self.power, self.doors,
                                   self.desired, lambda: self.profile,
                                   on_change=self._notify_status,
                                   timesync=self.timesync,   # auto time-sync on keepalive start
                                   auto_timesync=bool(getattr(a, "auto_timesync", True)),
                                   swc=self.swc)
        self.state.set("daemon", self.runstate.status())
        return start

    async def _restore(self, **energize_kw) -> dict:
        r = await self.lifecycle.restore(**energize_kw)
        if r.get("applied"):
            print(f"auto-restore applied: {r.get('steps')}", file=sys.stderr)
        elif self.desired.active:
            print(f"auto-restore NOT applied: {r.get('reason')} {r.get('steps', '')}",
                  file=sys.stderr)
        return r

    def _summary(self) -> str:
        """The one-line answer to 'what is the bench doing, and did anything happen?'"""
        lc = self.lifecycle
        parts = [lc.state + (f" ({lc.via})" if lc.state == "energized" and lc.via else "")]
        ps = self.power.status()
        if ps.get("running"):
            parts.append(f"holding {ps['mode']} every {ps['period_s']:g}s")
        if self.desired.active:
            parts.append("auto-restore ON")
        note = self.runstate.summary()
        if note:
            parts.append(note)
        if (self.state.get("bench") or {}).get("powered_12v") is False:
            # last KNOWN plug state (set only by a plug.* op, never polled): a hint, not a gate.
            parts.append("12V plug last known OFF (energize/wake cannot work until plug.on)")
        return "; ".join(parts)

    def _notify_status(self) -> None:
        if self.lifecycle is not None and self.runstate is not None:
            sd_notify("STATUS=" + self._summary())
            self.state.set("daemon", self.runstate.status())

    async def _watchdog(self) -> None:
        try:
            while True:
                await asyncio.sleep(WATCHDOG_INTERVAL)
                sd_notify("WATCHDOG=1")
                if self.manager:
                    await self.manager.refresh_link()   # also republishes can.wire (ACK health)
        except asyncio.CancelledError:
            raise

    def _install_signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self._stop.set)

    async def _shutdown(self) -> None:
        sd_notify("STOPPING=1")
        if self._watchdog_task:
            self._watchdog_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watchdog_task
        # Each step is bounded and isolated: whatever happens to the IPC or the decoder, can0
        # MUST still be released (a stuck shutdown gets SIGABRTed with the link left up).
        if self._restore_task is not None:
            self._restore_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._restore_task
        # NOT lifecycle.deenergize(): that would record "idle" as the desired setup. Stopping
        # the daemon is not the user changing their mind -- just stop the transmitters.
        for label, step in (("power-mode repeat", self.power._halt if self.power else None),
                            ("time-sync", self.timesync._halt if self.timesync else None),
                            ("wake", self.wake.cancel if self.wake else None),
                            ("keepalive", self.manager.stop_keepalive if self.manager else None),
                            ("ipc", self.ipc.close if self.ipc else None),
                            ("t1 captures", self.coordinators["t1"].shutdown
                             if self.coordinators.get("t1") else None),
                            ("avb listener", self.coordinators["avb"].shutdown
                             if self.coordinators.get("avb") else None),
                            ("adb relay", self.coordinators["adb"].shutdown
                             if self.coordinators.get("adb") else None),
                            ("decoder", self.decoder.stop if self.decoder else None)):
            if step is None:
                continue
            try:
                await asyncio.wait_for(step(), timeout=5.0)
            except Exception as e:  # noqa: BLE001
                print(f"shutdown: {label} did not stop cleanly ({type(e).__name__}: {e})",
                      file=sys.stderr)
        if self.manager:
            released = await self.manager.stop()
            print(f"can0 released: {released}; IPC socket removed", file=sys.stderr)

    # ----- offline smoke ---------------------------------------------------------------
    async def _self_test(self) -> int:
        """Exercise the owner end-to-end on the null bus; print JSON; exit 0 on success.

        Both modes start from the IDLE BASELINE (nothing transmitted, set-state ops refused,
        restart flagged until acknowledged) and then energize explicitly:
          * ack (default)  -- a healthy bus with a simulated radio that wakes on 0x145: energize
                              wakes it and starts the keepalive, which must CONFIRM; then the
                              functional checks, de-energize, and simulated restarts with
                              auto-restore off (lands idle) and on (setup re-applied).
          * --no-ack       -- a silent bus (radio absent/asleep/in fastboot): energize must fail
                              back to idle; the keepalive is then started explicitly and the
                              gate is the RESILIENCE invariants -- frames skipped/held (not
                              confirmed), nothing raised, tasks alive, the socket still serves.
        """
        import json as _json
        import shutil
        mgr = self.manager
        assert mgr is not None
        no_ack = bool(self.args.no_ack)
        results: dict = {"mode": "no-ack-resilience" if no_ack else "ack", "checks": []}

        def check(name: str, ok: bool, detail=None) -> None:
            results["checks"].append({"name": name, "ok": bool(ok), "detail": detail})

        def tasks_alive() -> dict:
            return {"keepalive": mgr.keepalive_running,
                    "reader": mgr._reader_task is not None and not mgr._reader_task.done()}

        def on_disk(name: str):
            try:
                return _json.loads((Path(self.args.state_dir) / name).read_text())
            except (OSError, ValueError):
                return None

        # a tiny synthetic harness cycle (first frame 0x145, like the real one) for the wake
        cyc = prof.Profile(period=0.05, cycles_checked=0, bitrate=500000, digest="self-test",
                           frames=(prof.Frame(0x145, bytes(8)), prof.Frame(0x529, bytes(6)),
                                   prof.Frame(0x1F5, bytes(8))),
                           offsets=(0.0, 0.01, 0.02))
        self.profile = cyc
        lc = self.lifecycle
        door_open = prof.Frame(0x4DA, bytes.fromhex("0000000000000001"))

        # ===== LIFECYCLE 1: the IDLE BASELINE -- link up, observing, TRANSMITTING NOTHING ====
        await asyncio.sleep(1.2)                     # longer than nothing: no keepalive may appear
        self.backend.inject(door_open)               # the observer/decoder still work at idle
        for _ in range(20):
            if "GM_DoorAndTop" in (self.state.get("signals", {}) or {}):
                break
            await asyncio.sleep(0.1)
        idle_door = (self.state.get("signals", {}) or {}).get("GM_DoorAndTop", {})
        gated = {op: await self.dispatch(op, arg) for op, arg in (
            ("power.repeat.start", {"mode": "run"}), ("power.send", {"mode": "run"}),
            ("door.send", {"state": "open"}))}
        unverified_idle = await self.dispatch("power.repeat.start", {"mode": "service"})
        tx = mgr.stats()["tx"]
        decoding = self.decoder is not None and self.decoder.enabled
        check("idle_baseline_transmits_nothing",
              lc.state == "idle" and not mgr.keepalive_running and mgr.up
              and self.backend.sent == 0
              and all(tx[k] == 0 for k in ("confirmed", "skipped", "dropped", "held", "cosends"))
              and mgr.wire_health()["wire"] == "idle"
              and (not decoding or idle_door.get("dir") == "R")
              and all(g.get("ok") is False and g.get("requires") == "energized"
                      for g in gated.values())
              and unverified_idle.get("refused") is True,
              {"lifecycle": lc.state, "keepalive": mgr.stats()["keepalive"],
               "frames_sent": self.backend.sent, "tx": tx, "wire": mgr.wire_health()["wire"],
               "observed_at_idle": idle_door.get("signals"),
               "gated": {k: v.get("requires") for k, v in gated.items()},
               "service_at_idle": "refused" if unverified_idle.get("refused") else unverified_idle})

        # ===== LIFECYCLE 2: this start is flagged until the user acknowledges it ==============
        rs, summ, disk = self.runstate.status(), self._summary(), on_disk("run.json") or {}
        acked = await self.dispatch("lifecycle.ack", {})
        disk2 = on_disk("run.json") or {}
        check("restart_flag_set_then_acknowledged",
              rs["this_start"]["kind"] == "first-start" and rs["restart_unacknowledged"]
              and rs["persistent"] and "UNACKNOWLEDGED restart" in summ
              and (disk.get("run") or {}).get("stopped", "x") is None
              and len(disk.get("unacked", [])) == 1
              and acked.get("acknowledged") == 1 and acked.get("restart_unacknowledged") is False
              and "UNACKNOWLEDGED" not in self._summary() and disk2.get("unacked") == []
              and rs["uptime_s"] > 0 and rs["started_wt"] > 0,
              {"kind": rs["this_start"]["kind"], "summary_before": summ,
               "summary_after": self._summary(), "uptime_s": rs["uptime_s"],
               "n_restarts": rs["n_restarts"], "on_disk_unacked_after_ack": disk2.get("unacked")})

        # ===== LIFECYCLE 3: ENERGIZE (explicit) ===============================================
        if no_ack:
            # nothing answers the wake: energize must FAIL and leave the bench idle and silent
            s0 = self.backend.sent
            e = await lc.energize(duration=1.0, probe=0.3)
            check("energize_fails_back_to_idle_when_radio_absent",
                  e.get("ok") is False and "did not answer" in e.get("error", "")
                  and (e.get("wake") or {}).get("result") == "no-response"
                  and lc.state == "idle" and not mgr.keepalive_running
                  and self.backend.sent - s0 == 1,
                  {"error": e.get("error"), "wake": e.get("wake"), "lifecycle": lc.state,
                   "frames_sent_by_wake": self.backend.sent - s0})
            # "just start the keepalive": energized without the wake step
            ts_after_failed = self.timesync.status()
            k = await self.dispatch("keepalive.start", {})
            check("keepalive_start_energizes_without_wake",
                  k.get("ok") is True and k.get("via") == "keepalive-only"
                  and lc.state == "energized" and mgr.keepalive_running,
                  {"via": k.get("via"), "lifecycle": lc.state})
        else:
            # the (simulated) radio is asleep and wakes on 0x145: energize must wake it, end the
            # window on detection, and only then start the keepalive
            self.backend.wake_on_id = 0x145
            e = await lc.energize(duration=5.0, hold_after=0.3, probe=0.3)
            self.backend.radio_off()             # keep the checks below free of radio traffic
            self.backend.wake_on_id = None
            check("energize_wakes_then_starts_keepalive",
                  e.get("ok") is True and e.get("via") == "woke"
                  and (e.get("wake") or {}).get("ended") == "detected"
                  and lc.state == "energized" and mgr.keepalive_running
                  and self.state.get("lifecycle", {}).get("state") == "energized",
                  {"via": e.get("via"), "wake": e.get("wake"), "lifecycle": lc.state,
                   "keepalive": mgr.stats()["keepalive"]})

        # the keepalive start kicked off the automatic time-sync as its FIRST action (host time,
        # advancing 0x535 + 0x534, co-send lane); a FAILED energize started none. The window is
        # then stopped so the exact co-send accounting of the checks below stays isolated.
        ats = (k if no_ack else e).get("timesync") or {}
        tss = self.timesync.status()
        check("keepalive_start_auto_timesync_first",
              ((ats.get("ok") is True and ats.get("started") is True
                and ats.get("ids") == ["535", "534"] and tss.get("running") is True
                and lc.status()["auto_timesync"]["enabled"] is True
                and (lc.last_energize or {}).get("timesync") == ats)
               if lc.auto_timesync else          # --no-auto-timesync: none may be started
               (not ats and tss == {"running": False}))
              and (not no_ack or ts_after_failed == {"running": False}),
              {"timesync": ats, "running": tss.get("running"),
               "after_failed_energize": ts_after_failed if no_ack else "n/a"})
        await self.dispatch("time.stop", {})

        if no_ack:
            # 1) silent bus: the first frame must time out its echo and be SKIPPED, not confirmed
            #    (echo window is ECHO_TIMEOUT_S; allow a little over two windows).
            for _ in range(60):
                if mgr.tx_skipped >= 1:
                    break
                await asyncio.sleep(0.1)
            check("keepalive_skips_unconfirmed", mgr.tx_skipped >= 1 and mgr.tx_confirmed == 0,
                  {"tx": mgr.stats()["tx"]})
            # 2) ...and then it HOLDS: with one frame outstanding nothing more is queued (no
            #    backlog, no ENOBUFS), slot after slot.
            for _ in range(60):
                if mgr.tx_held >= 1:
                    break
                await asyncio.sleep(0.1)
            tx = mgr.stats()["tx"]
            check("keepalive_holds_at_one_outstanding",
                  tx["held"] >= 1 and tx["skipped"] == 1 and tx["outstanding"] == 1
                  and tx["dropped"] == 0, {"tx": tx})
        else:
            # 1) keepalive confirms its own 0x53B echoes on the (acking) null bus
            await asyncio.sleep(0.2)
            for _ in range(30):
                if mgr.tx_confirmed >= 1:
                    break
                await asyncio.sleep(0.1)
            check("keepalive_confirms", mgr.tx_confirmed >= 1, {"tx": mgr.stats()["tx"]})

            # 2) observer fan-out sees the keepalive frame as a TX ('T') frame
            q = mgr.subscribe()
            saw_tx = False
            deadline = time.monotonic() + 5.0     # the replay buffer also holds wake/radio frames
            with contextlib.suppress(asyncio.TimeoutError):
                while time.monotonic() < deadline:
                    msg = await asyncio.wait_for(q.get(), timeout=2.5)
                    if msg.get("id") == "53B" and msg.get("dir") == "T":
                        saw_tx = True
                        break
            mgr.unsubscribe(q)
            check("observer_sees_keepalive", saw_tx)

        # decoder: a wire-side RX frame (0x4DA door open) must land in the state store as a
        # NAMED, LABELLED signal; in ack mode the keepalive's own echo must decode too. A decoder
        # pointed at a missing DBC must degrade to disabled without raising (raw-only).
        if self.decoder is not None and self.decoder.enabled:
            self.backend.inject(door_open)
            sig = {}
            for _ in range(30):
                sig = self.state.get("signals", {}) or {}
                if "GM_DoorAndTop" in sig and (no_ack or "GM_InfotainmentActivation" in sig):
                    break
                await asyncio.sleep(0.1)
            door = sig.get("GM_DoorAndTop", {})
            ok = (door.get("dir") == "R"
                  and door.get("signals", {}).get("DriverDoorOpen") == {"raw": 1, "value": "OPEN"})
            if not no_ack:
                ka = sig.get("GM_InfotainmentActivation", {})
                ok = ok and ka.get("dir") == "T" and \
                    ka.get("signals", {}).get("InfotainmentActivationReq", {}).get("raw") == 1
            check("decoder_signals_in_state", ok, sig)
        elif self.decoder is not None:      # started but the bundled DBC did not load
            check("decoder_signals_in_state", False, self.decoder.summary())
        ghost = SignalDecoder(mgr, StateStore(), dbc_path="/nonexistent/pibench-missing.dbc")
        gs = await ghost.start()
        await ghost.stop()
        check("decoder_degrades_without_dbc", gs["enabled"] is False and bool(gs["reason"]), gs)

        # co-send one frame (admission only; on a silent bus there is no echo to see)
        cs = await mgr.cosend(prof.Frame(0x284, bytes.fromhex("000000000002")))
        check("cosend", cs.get("ok") is True, cs)

        # exclusive lease acquire -> keepalive pauses -> release -> resumes
        token = await mgr.acquire_lease("self-test")
        paused = not mgr._keepalive_gate.is_set()
        busy = False
        try:
            await mgr.acquire_lease("intruder", timeout=0.0)   # must be refused while held
        except LeaseBusy:
            busy = True
        rel = mgr.release_lease(token)
        resumed = mgr._keepalive_gate.is_set()
        check("lease_exclusive", paused and busy and rel.get("ok") and resumed,
              {"paused": paused, "second_refused": busy, "released": rel, "resumed": resumed})

        # ----- engine power-mode repeat (0x284 on the co-send lane) ----------------------
        pm = self.power

        # an unverified mode (service) and an unknown one must be REFUSED: nothing transmitted,
        # nothing started, and the refusal carries the catalog's reason
        c0 = mgr.cosends
        refusals = {}
        for bad in ("service", "bogus"):
            try:
                await lc.power_repeat(bad, period=1.0)
                refusals[bad] = "STARTED (must not happen)"
            except powermode.PowerModeRefused as e:
                refusals[bad] = str(e)
        one_shot = await self.dispatch("power.send", {"mode": "service"})
        cat = powermode.catalog()
        tx_able = sorted(m["name"] for m in cat["modes"] if m["transmittable"])
        check("power_mode_refuses_unverified",
              "no verified CAN frame" in refusals["service"]
              and "unknown power mode" in refusals["bogus"]
              and one_shot.get("refused") is True and mgr.cosends == c0 and not pm.running
              and tx_able == ["accessory", "off", "propulsion", "run"]
              and self.state.get("power_mode") == {"mode": None, "running": False},
              {"refusals": {k: v[:90] for k, v in refusals.items()}, "one_shot": one_shot.get("error", "")[:60],
               "transmittable": tx_able, "cosends_delta": mgr.cosends - c0})

        def drain(q: asyncio.Queue) -> list:
            out = []
            while not q.empty():
                out.append(q.get_nowait())
            return out

        if no_ack:
            # nothing is ACKing (one keepalive frame outstanding): every tick must be HELD, so
            # the repeat cannot rebuild a stale backlog in the adapter
            await lc.power_repeat("run", period=1.0)
            await asyncio.sleep(1.3)
            st = pm.status()
            await lc.power_stop()
            check("power_mode_repeat_holds_when_unacked",
                  st["sends_ok"] == 0 and st["held"] >= 2 and mgr.cosends == c0
                  and mgr.keepalive_outstanding == 1, {"status": st, "cosends_delta": mgr.cosends - c0})
        else:
            # select OFF, then RUN: RUN replaces OFF (one active mode), and its 0x284 frame is
            # co-sent at the cadence while the keepalive keeps its own 2 s cadence untouched
            tx0 = dict(mgr.stats()["tx"])
            q = mgr.subscribe()
            drain(q)                                  # discard the replay buffer
            await lc.power_repeat("off", period=1.0)
            started = await lc.power_repeat("run", period=1.0)
            await asyncio.sleep(2.4)                  # RUN at t=0, 1, 2
            st = pm.status()
            published = self.state.get("power_mode")
            token = await mgr.acquire_lease("self-test-power")
            leased_tick = await pm._tick()            # exclusive lease held -> tick is held
            mgr.release_lease(token)
            seen = drain(q)
            stopped = await lc.power_stop()
            await asyncio.sleep(2.2)                  # > one repeat period; and the whole
            #                                           window now spans >= 2 keepalive periods
            rest = drain(q)
            late = [m for m in rest if m["id"] == "284"]
            mgr.unsubscribe(q)
            tx1 = mgr.stats()["tx"]
            run = [m for m in seen if m["id"] == "284" and m["data"] == "000000001000"]
            off = [m for m in seen if m["id"] == "284" and m["data"] == "000000000000"]
            gaps = [round(b["t"] - a["t"], 3) for a, b in zip(run, run[1:])]
            ka = [m for m in seen + rest if m["id"] == "53B"]
            ka_gaps = [round(b["t"] - a["t"], 3) for a, b in zip(ka, ka[1:])]
            sig = (self.state.get("signals", {}) or {}).get("GM_SysPowerModeAuth", {})
            unperturbed = all(tx1[k] == tx0[k] for k in ("skipped", "dropped", "held", "late",
                                                         "outstanding"))
            check("power_mode_repeat_cadence_keepalive_unperturbed",
                  started.get("replaced") == "off" and started.get("first") == "sent"
                  and len(off) == 1 and len(run) == 3
                  and all(abs(g - 1.0) < 0.2 for g in gaps) and all(m["dlc"] == 6 for m in run)
                  and st["sends_ok"] == 3 and st["sends_failed"] == 0
                  and tx1["cosends"] - tx0["cosends"] == 4
                  and unperturbed and tx1["confirmed"] > tx0["confirmed"]
                  and len(ka_gaps) >= 1 and all(abs(g - 2.0) < 0.25 for g in ka_gaps)
                  and published.get("mode") == "run" and published.get("running") is True
                  and leased_tick == "held"
                  and sig.get("signals", {}).get("SysPwrModeAuth", {}).get("value") == "RUN",
                  {"run_frames": len(run), "run_gaps_s": gaps, "off_frames": len(off),
                   "keepalive_gaps_s": ka_gaps, "tx_before": tx0, "tx_after": tx1,
                   "status": {k: st[k] for k in ("mode", "period_s", "sends_ok", "held")},
                   "leased_tick": leased_tick, "decoded": sig.get("signals")})
            check("power_mode_repeat_stops",
                  stopped.get("stopped") == "run" and not pm.running and late == []
                  and self.state.get("power_mode", {}).get("running") is False,
                  {"stopped": stopped.get("stopped"), "frames_after_stop": len(late),
                   "state": {k: self.state.get("power_mode", {}).get(k) for k in ("mode", "running")}})

        # IPC round-trip over the real unix socket (the daemon is still serving)
        ipc_ok = await self._ipc_roundtrip()
        check("ipc_roundtrip", ipc_ok.get("ok", False), ipc_ok)

        # ACK health must tell the two buses apart (an adapter echo alone is not proof)
        wire = mgr.wire_health()
        check("wire_health", wire["wire"] == ("no-ack" if no_ack else "ok"), wire)

        # nothing died along the way: both can0 tasks still running, bus still up
        alive = tasks_alive()
        check("daemon_still_running", alive["keepalive"] and alive["reader"] and mgr.up,
              {**alive, "up": mgr.up, "last_error": mgr.last_error})

        # radio.wake on the virtual bus with a tiny synthetic cycle: lease taken, link flushed,
        # the cycle replayed for the window, lease released, keepalive running again. On the
        # silent bus the window must wait on its first frame (not pile up) and report
        # no-response.
        held_before = mgr.tx_held
        self.wake.start(cyc, duration=1.0)
        await asyncio.sleep(0.3)
        mid = {"lease": mgr.lease_status(), "phase": self.wake.last.get("phase")}
        w = await self.wake.wait()
        after = {"lease": mgr.lease_status(), "gate": mgr._keepalive_gate.is_set()}
        if no_ack:
            ok = (w.get("result") == "no-response" and w.get("sent") == 1
                  and w.get("confirmed") == 0 and bool(w.get("reflushed")))
        else:
            ok = (w.get("result") == "woke" and w.get("cycles", 0) >= 15
                  and w.get("confirmed") == w.get("sent") and w.get("dropped") == 0)
        ok = ok and w.get("ended") == "cap"      # no radio frame arrived: the cap must apply
        ok = (ok and mid["lease"]["holder"] == "radio.wake" and bool(w.get("flushed"))
              and not after["lease"]["held"] and after["gate"])
        check("wake_window", ok, {"mid": mid, "after": after, "wake": w})

        if not no_ack:
            # END ON DETECTION: with a 5 s cap, a radio-originated frame arriving 0.2 s in must
            # end the window hold_after (0.3 s) later -- not at the cap -- and count as woke.
            self.wake.start(cyc, duration=5.0, hold_after=0.3)
            await asyncio.sleep(0.2)
            self.backend.inject(prof.Frame(0x180, bytes.fromhex("8040400000000000")))
            w2 = await self.wake.wait()
            check("wake_ends_on_detection",
                  w2.get("result") == "woke" and w2.get("ended") == "detected"
                  and w2.get("elapsed", 9) < 1.5 and w2.get("wire_frames") == 1
                  and w2.get("wire_new_ids") == ["180"] and not mgr.lease_status()["held"], w2)

        if no_ack:
            # the bus comes back: the echo of the one outstanding keepalive frame arrives late
            # -> it is settled (not re-sent), and the 2 s cadence resumes with confirmed frames.
            for _ in range(50):
                if mgr.stats()["tx"]["outstanding"] == 1 or mgr.tx_held > held_before:
                    break
                await asyncio.sleep(0.1)
            before = mgr.stats()["tx"]
            self.backend.ack = True
            self.backend.echo_late(prof.KEEPALIVE_FRAME)
            for _ in range(40):
                if mgr.tx_confirmed >= 1:
                    break
                await asyncio.sleep(0.1)
            tx = mgr.stats()["tx"]
            check("keepalive_resumes_on_late_echo",
                  before["outstanding"] == 1 and tx["late"] == 1 and tx["outstanding"] == 0
                  and tx["confirmed"] >= 1 and tx["dropped"] == 0, {"before": before, "after": tx})

        # ===== LIFECYCLE 4: set-state door send (verified 0x4DA, one-shot, energized only) ===
        if not no_ack:
            c0 = mgr.cosends
            d_ok = await self.dispatch("door.send", {"state": "open"})
            d_bad = await self.dispatch("door.send", {"state": "ajar"})
            await asyncio.sleep(0.3)
            dsig = self.decoder.signals().get("GM_DoorAndTop", {}) if decoding else {}
            check("door_send_verified_only",
                  d_ok.get("ok") is True and mgr.cosends == c0 + 1
                  and d_bad.get("refused") is True
                  and self.state.get("door", {}).get("state") == "open"
                  and (not decoding or (dsig.get("dir") == "T" and dsig.get("signals", {})
                                        .get("DriverDoorOpen", {}).get("value") == "OPEN")),
                  {"sent": {k: d_ok.get(k) for k in ("ok", "id", "data", "door")},
                   "unknown_state": d_bad.get("error", "")[:60], "state.door": self.state.get("door"),
                   "decoded": dsig.get("signals"), "cosends_delta": mgr.cosends - c0})
            await lc.power_repeat("run", period=1.0)     # something for de-energize to clear

        # ===== LIFECYCLE 5: DE-ENERGIZE -> idle: no keepalive, no repeat, no mode ============
        s0 = self.backend.sent
        de = await self.dispatch("keepalive.stop" if no_ack else "deenergize", {})
        await asyncio.sleep(2.3)                     # longer than a keepalive period
        check("deenergize_stops_keepalive_and_mode",
              de.get("ok") is True and lc.state == "idle" and not mgr.keepalive_running
              and not self.power.running and self.backend.sent == s0
              and self.state.get("power_mode") == {"mode": None, "running": False}
              and self.state.get("door") == {"state": None}
              and mgr.wire_health()["wire"] == "idle"
              and de.get("stopped", {}).get("keepalive") is True
              and (no_ack or de["stopped"].get("power_mode") == "run"),
              {"stopped": de.get("stopped"), "lifecycle": lc.state,
               "frames_sent_in_2.3s_after": self.backend.sent - s0,
               "state.power_mode": self.state.get("power_mode")})

        if not no_ack:
            # ===== LIFECYCLE 6: energize does NOT wake a radio that is already responding ====
            self.backend.radio_on()
            await asyncio.sleep(0.2)
            wake_before = dict(self.wake.last)
            e2 = await self.dispatch("energize", {"wait": "true"})
            await self.dispatch("time.stop", {})     # auto time-sync: keep the counts isolated
            self.backend.radio_off()
            check("energize_skips_wake_when_radio_responding",
                  e2.get("ok") is True and e2.get("via") == "already-responding"
                  and self.wake.last == wake_before and mgr.keepalive_running
                  and lc.state == "energized",
                  {"via": e2.get("via"), "wake_ran": self.wake.last != wake_before})

            # ===== LIFECYCLE 7: RESTART with auto-restore OFF (the default) -> always idle ====
            await lc.power_repeat("run", period=1.0)
            start1 = await self._simulate_restart(clean=False)          # crash / power loss
            lc = self.lifecycle
            s0 = self.backend.sent
            await asyncio.sleep(0.6)
            summ1 = self._summary()
            off = {"state": lc.state, "keepalive": mgr.keepalive_running,
                   "repeat": self.power.running, "sent": self.backend.sent - s0,
                   "restore": lc.restore_result, "desired_json": on_disk("desired.json")}
            check("restart_lands_idle_when_auto_restore_off",
                  off["state"] == "idle" and not off["keepalive"] and not off["repeat"]
                  and off["sent"] == 0 and off["restore"]["applied"] is False
                  and "off" in off["restore"]["reason"] and off["desired_json"] is None,
                  {**off, "restore": off["restore"].get("reason")})
            start2 = await self._simulate_restart(clean=True)           # orderly stop
            rs2 = self.runstate.status()
            ack2 = await self.dispatch("lifecycle.ack", {})
            check("restart_unclean_vs_clean_is_distinguished",
                  start1["kind"] == "unclean" and "unclean" in summ1
                  and start2["kind"] == "clean" and len(rs2["unacked"]) == 2
                  and rs2["restart_unacknowledged"] is True
                  and ack2.get("acknowledged") == 2 and "UNACKNOWLEDGED" not in self._summary(),
                  {"after_no_stop_marker": start1["kind"], "summary": summ1,
                   "after_clean_stop": start2["kind"], "unacked_before_ack": len(rs2["unacked"]),
                   "summary_after_ack": self._summary()})

            # ===== LIFECYCLE 8: auto-restore ON (opt-in) -> the saved setup is re-applied =====
            lc = self.lifecycle
            en = await self.dispatch("autorestore.enable", {})
            self.backend.radio_on()
            await asyncio.sleep(0.2)
            await self.dispatch("energize", {"wait": "true"})
            await self.dispatch("power.repeat.start", {"mode": "run", "period": 1.0})
            await self.dispatch("door.send", {"state": "open"})
            saved = on_disk("desired.json") or {}
            self.backend.radio_off()                 # the radio falls asleep again ...
            self.backend.wake_on_id = 0x145          # ... so the restore has to WAKE it
            await asyncio.sleep(1.1)
            await self._simulate_restart(clean=False, probe=0.3, duration=5.0, hold_after=0.3)
            lc = self.lifecycle
            await asyncio.sleep(0.3)
            rr = lc.restore_result or {}
            ps = self.power.status()
            check("auto_restore_on_reapplies_setup",
                  en.get("ok") is True and saved.get("auto_restore") is True
                  and saved.get("desired") == {"energized": True, "door": "open",
                                               "power": {"mode": "run", "repeat": True,
                                                         "period": 1.0}}
                  and rr.get("applied") is True
                  and [s_["step"] for s_ in rr.get("steps", [])] == ["energize", "power", "door"]
                  and rr["steps"][0].get("via") == "woke"
                  and lc.state == "energized" and mgr.keepalive_running
                  and ps.get("running") and ps.get("mode") == "run" and ps.get("period_s") == 1.0
                  and self.doors.last.get("state") == "open"
                  and (on_disk("desired.json") or {}).get("desired", {}).get("energized") is True,
                  {"saved": saved.get("desired"), "restore_steps": rr.get("steps"),
                   "lifecycle": lc.state, "repeat": {k: ps.get(k) for k in ("mode", "running",
                                                                           "period_s")},
                   "door": self.doors.last.get("state")})
            self.backend.radio_off()
            self.backend.wake_on_id = None
            dis = await self.dispatch("autorestore.disable", {})
            saved2 = on_disk("desired.json") or {}
            await self._simulate_restart(clean=True)
            lc = self.lifecycle
            check("auto_restore_disable_lands_idle_again",
                  dis.get("ok") is True and saved2.get("auto_restore") is False
                  and saved2.get("desired", {}).get("energized") is False
                  and lc.state == "idle" and not mgr.keepalive_running and not self.power.running
                  and lc.restore_result["applied"] is False,
                  {"saved_after_disable": saved2, "lifecycle": lc.state,
                   "restore": lc.restore_result.get("reason")})

        if str(self.args.state_dir).startswith(str(Path(tempfile.gettempdir()) / "pibench-selftest-")):
            shutil.rmtree(self.args.state_dir, ignore_errors=True)

        # LAST (it kills the reader): a dead socket must be fatal, not a silent task death --
        # the real daemon exits non-zero on manager.failed so systemd restarts the bring-up.
        self.backend.inject_failure(OSError(100, "Network is down (injected)"))
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(mgr.failed.wait(), timeout=2.0)
        check("dead_bus_is_fatal", mgr.failed.is_set(), mgr.fail_reason)

        results["all_ok"] = all(c["ok"] for c in results["checks"])
        results["socket"] = self.args.socket
        results["stats"] = mgr.stats()
        print(_json.dumps(results, indent=2))
        return 0 if results["all_ok"] else 1

    async def _simulate_restart(self, *, clean: bool, **restore_kw) -> dict:
        """Self-test only: what a daemon restart does to everything above the can0 owner. The
        transmitters die (NOT via the lifecycle ops -- a restart is not the user changing the
        setup), optionally leaving the clean-stop marker; then the same start path runs again
        over the same state dir: classify the previous run, build fresh objects, restore."""
        await self.power._halt()
        await self.timesync._halt()
        await self.wake.cancel()
        await self.manager.stop_keepalive()
        if clean:
            self.runstate.mark_stopped(clean=True, reason="self-test simulated orderly stop")
        start = self._init_lifecycle()
        await self._restore(**restore_kw)
        return start

    async def _ipc_roundtrip(self) -> dict:
        import json as _json
        try:
            reader, writer = await asyncio.open_unix_connection(self.args.socket)
        except OSError as e:
            return {"ok": False, "error": f"connect: {e}"}
        try:
            writer.write((_json.dumps({"id": 1, "op": "status"}) + "\n").encode())
            await writer.drain()
            line = await asyncio.wait_for(reader.readline(), timeout=3.0)
            resp = _json.loads(line)
            res = resp.get("result", {})
            return {"ok": bool(resp.get("ok")) and "can" in res and "lifecycle" in res
                    and "daemon" in res and isinstance(res.get("summary"), str),
                    "summary": res.get("summary"),
                    "can_state": resp.get("result", {}).get("can", {}).get("state")}
        except (OSError, ValueError, asyncio.TimeoutError) as e:
            return {"ok": False, "error": str(e)}
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


def _recovery_summary(rec: dict) -> str:
    """One line for a triggering op's note: the recovery verdict, never a claim beyond it."""
    if rec.get("ok"):
        return str(rec.get("final") or "recovered")
    return ("NOT recovered -- " + str(rec.get("final") or rec.get("error") or "see `recovery`")
            + "; the radio needs manual attention (see `recovery` for every stage)")


def _version() -> str:
    import pibench
    return pibench.__version__


def _slots(req: dict) -> list[str] | None:
    """Parse a `slots` arg (a list, or a comma/space-separated string like "02,0A") into a list of
    hex slot ids, or None for "every detected slot". IPC args arrive as key=value strings from ctl."""
    v = req.get("slots")
    if v is None or v == "":
        return None
    if isinstance(v, str):
        parts = [s.strip() for s in v.replace(" ", ",").split(",")]
        return [s.upper() for s in parts if s] or None
    if isinstance(v, (list, tuple)):
        return [str(s).strip().upper() for s in v if str(s).strip()] or None
    return None


def _cal_container(req: dict) -> str | None:
    """A single calibration container FILE to write/preview/verify, instead of a package_dir --
    individual file writes do not need a full package. Accepts `file` or `container` (ctl passes
    key=value strings). Routed by its header slot, so the filename is irrelevant."""
    v = req.get("file") or req.get("container")
    v = str(v).strip() if v is not None else ""
    return v or None


def _frame_from_req(req: dict) -> prof.Frame:
    cid = req.get("id")
    if isinstance(cid, str):
        cid = int(cid, 16)
    data = bytes.fromhex(req.get("data", ""))
    return prof.Frame(int(cid), data, ext=bool(req.get("ext", False)))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pibench.core", description=__doc__.splitlines()[0])
    p.add_argument("--iface", default=os.environ.get("PIBENCH_CAN_IFACE", "can0"))
    p.add_argument("--socket", default=None,
                   help=f"IPC unix socket (default: $PIBENCH_SOCKET, else {DEFAULT_SOCKET}; "
                        "in --self-test/--null a per-user path under $XDG_RUNTIME_DIR or the "
                        "temp dir, so dev modes never need /run)")
    p.add_argument("--profile", default=os.environ.get("PIBENCH_HARNESS_PROFILE",
                                                        "/var/lib/pibench/harness-profile.json"))
    p.add_argument("--state-dir", default=None,
                   help=f"where run.json / desired.json live (default: $PIBENCH_STATE_DIR, else "
                        f"{DEFAULT_STATE_DIR}; a temp dir in --self-test/--null)")
    p.add_argument("--null", action="store_true", help="use the virtual (null) CAN bus")
    p.add_argument("--no-ack", action="store_true",
                   help="null bus: never confirm sends (simulate a silent/no-ACK radio)")
    p.add_argument("--self-test", action="store_true",
                   help="null bus: run the offline smoke checks, print JSON, exit")
    p.add_argument("--no-bring-up", action="store_true",
                   help="real bus: do not run `ip link` (interface already configured/up)")
    p.add_argument("--dbc", default=os.environ.get("PIBENCH_DBC"),
                   help="DBC for the signal decoder (default: the bundled gm_bench.dbc); a "
                        "missing/bad file just disables decoding")
    p.add_argument("--no-decode", action="store_true",
                   help="do not start the signal decoder (raw frames only)")
    p.add_argument("--no-auto-timesync", dest="auto_timesync", action="store_false",
                   help="do not start the CAN time-sync automatically when the keepalive starts "
                        "(default: on; $PIBENCH_AUTO_TIMESYNC=off also disables it)")
    p.add_argument("--no-require-digest", dest="require_digest", action="store_false",
                   help="accept a profile whose digest differs from the pinned reference")
    p.set_defaults(require_digest=True,
                   auto_timesync=os.environ.get("PIBENCH_AUTO_TIMESYNC", "").lower()
                   not in ("off", "0", "false", "no"))
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(Daemon(args).run())
    except KeyboardInterrupt:
        return 130
