"""ELK-entry trigger ported to the shared can0 SocketCAN transport.

IO-only port of boot_radio_elk.py's CanDiagnostics (which owned the CANable via raw
libusb). Frame IDs, UDS/XCP byte sequences and the VIP-RAM gate are unchanged:

    UDS over ISO-TP: req 0x14DA80F1 / resp 0x14DAF180  (boot_radio_elk.py:45-46)
    3E 00 keepalive ; 10 03 extended ; 27 0D seed (67 0D + 31xFF) ; 27 0E +12x00 (67 0E)
    VIP gate via can0_dev XCP 0x613/0x614 at 0xFEBD0CF8 (write 1, restore)
    ELK routine: 31 01 F0 00 81 80 03 -> 71 01 F0 00 81 80 03

IMPORTANT (per platform/elk_recovery.md + boot-chain analysis): the GATED sequence
this module runs (SecurityAccess 27 0D / 27 0E -> VIP gate write at 0xFEBD0CF8 ->
routine 31 01 F0 00 81 80 03) IS a bench-CONFIRMED ELK-entry route [C 2026-12-02,
pibench]: --enter drove the SoC into ELK and USB 8087:09EF enumerated interface class
FF/42/03 (ELK fastboot; --probe elk_present:true). Caveats: routine 8180 is absent
from the VIP DCM identifier table (undocumented/engineering path); the EARLIER bare
direct-CAN attempts WITHOUT this gate (2F818003 -> 7F2F31, AE818003 -> 7FAE11) did
NOT enter ELK; MEI/HECI is a SECOND confirmed route, not the only one. A volatile ELK
RAM image boot (elk_raw_boot.py) is non-persistent and cannot burn a fuse; flashing can.

Modes:
    --probe       : is the ELK USB fastboot interface present? (non-destructive)
    --check       : live, NON-destructive readiness - ISO-TP 3E00/1003/read DID over
                    can0 + XCP connect + read the VIP gate word. No write, no reboot.
    --enter       : full ELK entry (DESTRUCTIVE: writes the VIP gate word and issues the
                    reboot routine, then restores the word). Reboots the unit into ELK.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import struct
import subprocess
import sys
import time

# The bench keepalive is CAN 0x53B (replay_can_keepalive.KEEPALIVE_CAN_ID). The former
# module-level KEEPALIVE_ID = 0x529 here was dead code (never referenced) and conflated the
# legacy PowerModeSelector frame with the keepalive; removed so "keepalive" means one thing.
REQ_ID = 0x14DA80F1
RESP_ID = 0x14DAF180
VIP_GATE_ADDR = 0xFEBD0CF8
ELK_USB = (0x8087, 0x09EF)
ELK_IFACE = (0xFF, 0x42, 0x03)
KEEPALIVE_UNIT = "pibench-can-keepalive.service"


def _systemctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-n", "systemctl", *args],
                          capture_output=True, text=True, timeout=15)


def _keepalive_active() -> bool:
    r = subprocess.run(["systemctl", "is-active", KEEPALIVE_UNIT],
                       capture_output=True, text=True, timeout=5)
    # "activating" counts: the auto-restart unit is (about to be) on the bus and owns the lock.
    return r.stdout.strip() in ("active", "activating", "reloading")


@contextlib.contextmanager
def exclusive_can0(lock_path=None, manage_keepalive: bool = True):
    """Own can0 the one way the whole backend agrees on (see calibration_write_can0.py): stop the
    supervised keepalive unit so it releases the shared schedule lock, THEN hold that same lock,
    so no other sender shares the bus for the duration. The keepalive is restored on exit (the VIP
    needs it to stay awake). If a DIFFERENT one-shot schedule already holds the lock, schedule_lock
    raises can0_radio.ScheduleBusy naming the holder PID -- we surface that rather than barge in.

    Ordering matters: the keepalive process itself holds schedule_lock, so it must be stopped
    before we can acquire it. We never both-stop-and-wait with the dashboard: the dashboard stops
    the unit for its exclusive ops and uses an in-process bus_lock; this CLI path stops the unit
    and uses the cross-process schedule_lock. Both converge on 'keepalive unit stopped + lock held'
    as the single-owner condition, so they serialize through systemd + the lockfile, never deadlock.
    """
    import can0_radio
    if lock_path is None:
        lock_path = can0_radio.DEFAULT_LOCK
    was_active = manage_keepalive and _keepalive_active()
    if was_active:
        _systemctl("stop", KEEPALIVE_UNIT)
    try:
        with can0_radio.schedule_lock(lock_path, "can0_elk"):
            yield
    finally:
        if was_active:
            _systemctl("start", KEEPALIVE_UNIT)


def _isotp_stack(iface="can0"):
    import can
    import isotp
    bus = can.interface.Bus(channel=iface, interface="socketcan")
    addr = isotp.Address(isotp.AddressingMode.Normal_29bits, txid=REQ_ID, rxid=RESP_ID)
    stack = isotp.CanStack(bus, address=addr, params={"rx_flowcontrol_timeout": 2000,
                                                      "rx_consecutive_frame_timeout": 2000,
                                                      "blocking_send": False, "tx_padding": 0x00})
    return bus, stack


def _raw_single_frame_uds(iface, req: bytes, timeout: float = 4.0):
    """Send a single-frame ISO-TP UDS request on the raw bus and read one response frame.
    Non-blocking send (bounded) so an absent/asleep bus reports quickly instead of hanging.
    Only valid for requests and responses that fit one CAN frame (<=7 UDS bytes)."""
    import errno
    import select as _sel
    import socket as _s
    import struct as _st
    fmt = _st.Struct("=IB3x8s")
    sock = _s.socket(_s.PF_CAN, _s.SOCK_RAW, _s.CAN_RAW)
    try:
        sock.setsockopt(_s.SOL_CAN_RAW, _s.CAN_RAW_FILTER, _st.Struct("=II").pack(RESP_ID, 0x1FFFFFFF))
        sock.bind((iface,))
        sf = bytes([len(req)]) + req
        try:
            sock.send(fmt.pack(REQ_ID | 0x80000000, 8, sf.ljust(8, b"\0")))
        except OSError as e:
            if e.errno == errno.ENOBUFS:
                return {"error": "no CAN ACK (bus/ECU absent or asleep)"}
            return {"error": f"send failed: {e}"}
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            r, _, _ = _sel.select([sock], [], [], deadline - time.monotonic())
            if not r:
                break
            raw = sock.recv(16)
            if len(raw) < 16:
                continue
            ident, dlc, data = fmt.unpack(raw)
            if (ident & 0x1FFFFFFF) == RESP_ID:
                pci = data[0] >> 4
                payload = data[1:1 + (data[0] & 0x0F)] if pci == 0 else data[:dlc]
                return {"frame": data[:dlc].hex(), "uds": payload.hex()}
        return {"error": "timeout (no response)"}
    finally:
        sock.close()


def uds(stack, payload: bytes, timeout: float = 8.0) -> bytes:
    stack.send(bytes(payload))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        stack.process()
        if stack.available():
            data = stack.recv()
            if data and data[:3] == bytes([0x7F, payload[0], 0x78]):
                continue  # responsePending
            return bytes(data)
        time.sleep(0.02)
    raise TimeoutError(f"no UDS response to {payload.hex()}")


def probe_elk() -> dict:
    """Check for the ELK fastboot USB interface (8087:09EF FF/42/03). Non-destructive."""
    try:
        import libusb_package
        import usb.backend.libusb1
        import usb.core
    except ImportError as e:
        return {"elk_present": None, "error": f"pyusb unavailable: {e}"}
    backend = usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)
    found = []
    for dev in usb.core.find(find_all=True, idVendor=ELK_USB[0], idProduct=ELK_USB[1], backend=backend):
        for cfg in dev:
            for intf in cfg:
                sig = (intf.bInterfaceClass, intf.bInterfaceSubClass, intf.bInterfaceProtocol)
                if sig == ELK_IFACE:
                    found.append("FF/42/03 (ELK)")
                elif sig == (0xFF, 0x42, 0x01):
                    found.append("FF/42/01 (ADB)")
    return {"elk_present": any("ELK" in f for f in found), "interfaces": found,
            "note": "FF/42/03 = ELK fastboot; FF/42/01 = normal AAOS ADB (not ELK)"}


def check_transport(iface="can0") -> dict:
    """Live, NON-destructive readiness check - proves the ported can0 ELK transport works
    without writing the VIP gate or rebooting. Runs under exclusive can0 ownership (the keepalive
    unit is stopped and the shared schedule lock held) so the probes do not contend with the
    supervised keepalive; the keepalive is restored afterward."""
    try:
        with exclusive_can0():
            return _check_transport_locked(iface)
    except Exception as e:  # noqa: BLE001 -- includes can0_radio.ScheduleBusy (another owner)
        return {"uds": {}, "vip_gate": None, "ready": False,
                "error": f"{type(e).__name__}: {e}",
                "note": "can0 not acquired (another schedule owns the lock, or stop/lock failed); "
                        "check deferred. No frames sent."}


def _check_transport_locked(iface="can0") -> dict:
    out = {"uds": {}, "vip_gate": None}
    # Single-frame UDS probes over a bounded raw socket (no isotp blocking).
    for name, req in (("3E00", b"\x3e\x00"), ("1003", b"\x10\x03")):
        out["uds"][name] = _raw_single_frame_uds(iface, req)
    # Read (not write) the VIP gate word over the 613/614 dev route.
    try:
        import can0_dev
        with can0_dev.VipDevInterface(iface) as dev:
            dev.connect()
            out["vip_gate"] = {"addr": f"{VIP_GATE_ADDR:08X}", "word": dev.read_word(VIP_GATE_ADDR).hex()}
            dev.disconnect()
    except Exception as e:  # noqa: BLE001
        out["vip_gate"] = {"error": f"{type(e).__name__}: {e}"}
    ok_uds = any(isinstance(v, dict) and "uds" in v for v in out["uds"].values())
    out["ready"] = ok_uds and isinstance(out["vip_gate"], dict) and "word" in out["vip_gate"]
    out["note"] = ("Non-destructive readiness. If ready, the candidate ELK entry is reachable; "
                   "entry itself is unproven over CAN (see module docstring).")
    return out


def enter_elk(iface="can0") -> dict:
    """DESTRUCTIVE candidate ELK entry. Runs under exclusive can0 ownership (keepalive unit
    stopped + shared schedule lock held); the keepalive is restored on exit so the VIP stays
    awake after the reboot. Defers (no frames sent) if another schedule already owns the lock."""
    try:
        with exclusive_can0():
            return _enter_elk_locked(iface)
    except Exception as e:  # noqa: BLE001 -- includes can0_radio.ScheduleBusy (another owner)
        return {"ok": False, "log": [],
                "error": f"{type(e).__name__}: {e}",
                "note": "can0 not acquired (another schedule owns the lock, or stop/lock failed); "
                        "entry deferred. No frames sent."}


def _enter_elk_locked(iface="can0") -> dict:
    import can0_dev
    log, saved = [], None
    bus = stack = None
    try:
        bus, stack = _isotp_stack(iface)
        log.append("3e00 -> " + uds(stack, b"\x3e\x00").hex())
        log.append("1003 -> " + uds(stack, b"\x10\x03").hex())
        seed = uds(stack, b"\x27\x0d")
        if seed[:2] != bytes.fromhex("670d") or len(seed) != 33 or seed[2:] != b"\xff" * 31:
            raise RuntimeError(f"seed differs from verified 31-byte all-FF condition: {seed.hex()}")
        log.append("270d -> 670d + 31xFF (verified)")
        grant = uds(stack, b"\x27\x0e" + bytes(12))
        if grant != bytes.fromhex("670e"):
            raise RuntimeError(f"unexpected SecurityAccess response {grant.hex()}")
        log.append("270e+12x00 -> 670e (granted)")
        bus.shutdown(); bus = None
        with can0_dev.VipDevInterface(iface) as dev:
            dev.connect()
            saved = dev.read_word(VIP_GATE_ADDR)
            log.append(f"saved VIP gate {VIP_GATE_ADDR:08X}={saved.hex()}")
            try:
                dev.write_verify(VIP_GATE_ADDR, struct.pack("<I", 1))
                log += dev.log[-1:]
                bus2, stack2 = _isotp_stack(iface)
                try:
                    r = uds(stack2, bytes.fromhex("3101f000818003"))
                finally:
                    bus2.shutdown()
                log.append("3101 f000 818003 -> " + r.hex())
                if r != bytes.fromhex("7101f000818003"):
                    raise RuntimeError(f"ELK routine rejected: {r.hex()}")
                log.append("ELK reboot routine accepted")
            finally:
                dev.write_verify(VIP_GATE_ADDR, saved)   # guaranteed restore
                log.append("VIP gate restored")
                dev.disconnect()
        return {"ok": True, "log": log,
                "note": "Candidate CAN trigger accepted. Verify ELK with --probe; it may NOT boot "
                        "ELK over CAN (confirmed route is MEI/HECI)."}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "log": log, "error": f"{type(e).__name__}: {e}"}
    finally:
        if bus is not None:
            bus.shutdown()


def _core_owns_can() -> bool:
    """True when the caller already holds can0 exclusively (e.g. pibench-core holds its
    in-process lease and the keepalive is paused). Then --check/--enter must NOT run
    exclusive_can0(): the old keepalive UNIT no longer owns the bus, so stopping it + grabbing
    the file lock is both wrong (stale unit name) and redundant -- the bus is already single-owner.
    Honored via --no-lock or env PIBENCH_CORE_OWNS_CAN=1."""
    return os.environ.get("PIBENCH_CORE_OWNS_CAN", "").strip().lower() in ("1", "true", "yes", "on")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--probe", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--enter", action="store_true")
    p.add_argument("--iface", default="can0")
    p.add_argument("--no-lock", action="store_true",
                   help="skip exclusive_can0(): the caller already owns can0 (pibench-core holds "
                        "the lease; keepalive paused). Also honored via PIBENCH_CORE_OWNS_CAN=1. "
                        "tx_padding=0x00 and every frame/UDS step are unchanged.")
    args = p.parse_args(argv)
    no_lock = args.no_lock or _core_owns_can()
    if args.probe:
        print(json.dumps(probe_elk()))             # probe never locks; --no-lock is a no-op here
    elif args.check:
        print(json.dumps(_check_transport_locked(args.iface) if no_lock
                         else check_transport(args.iface)))
    else:
        print(json.dumps(_enter_elk_locked(args.iface) if no_lock
                         else enter_elk(args.iface)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
