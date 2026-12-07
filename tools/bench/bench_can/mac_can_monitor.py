#!/usr/bin/env python3
"""Watch the CANable gs_usb adapter's USB presence and control-endpoint health on macOS.

Passive: polling usb.core.find() for presence is pure descriptor enumeration, no
transfer. The health probe (only run on attach, and every --health-interval while
present) claims interface 0 and issues a single MODE RESET control transfer (mode=0,
flags=0) -- the same first, neutral step mac_can_listen.py does before ever asking
for listen-only -- then releases the interface. It never calls device.reset() or any
other call that resets the USB device itself: that call wedged this adapter's control
endpoint into a permanent STALL during this session's debugging and needed a physical
power-cycle to clear, so this script treats a STALL as a report-only condition, never
something to self-heal by resetting the device again.

Usage: python mac_can_monitor.py [--poll 1.0] [--health-interval 5.0]
"""
from __future__ import annotations

import argparse
import struct
import time

import libusb_package
import usb.core
import usb.util

VID, PID = 0x1D50, 0x606F


def find():
    return usb.core.find(idVendor=VID, idProduct=PID, backend=libusb_package.get_libusb1_backend())


def health(dev) -> str:
    """-> 'ok' / 'stall' / 'timeout' / 'claim_failed'. Claims+releases interface 0;
    the only transfer is a single MODE RESET (mode=0, flags=0)."""
    try:
        usb.util.claim_interface(dev, 0)
    except usb.core.USBError as e:
        return f"claim_failed ({e})"
    try:
        dev.ctrl_transfer(0x41, 2, 0, 0, struct.pack("<II", 0, 0), timeout=1000)
        return "ok"
    except usb.core.USBTimeoutError:
        return "timeout"
    except usb.core.USBError as e:
        return "stall" if e.errno == 32 else f"error ({e})"
    finally:
        try:
            usb.util.release_interface(dev, 0)
        except usb.core.USBError:
            pass
        usb.util.dispose_resources(dev)


def ts() -> str:
    return time.strftime("%H:%M:%S")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--poll", type=float, default=1.0, help="presence poll interval, seconds (default 1.0)")
    ap.add_argument("--health-interval", type=float, default=5.0,
                     help="re-probe control-endpoint health this often while present, "
                          "0 to only probe once on attach (default 5.0)")
    args = ap.parse_args()

    print(f"[{ts()}] watching for gs_usb {VID:04x}:{PID:04x} (Ctrl+C to stop)")
    present = False
    last_health = 0.0
    try:
        while True:
            try:
                dev = find()
            except usb.core.USBError as e:
                print(f"[{ts()}] find() failed: {e}")
                time.sleep(args.poll)
                continue
            now = time.monotonic()
            if dev is not None and not present:
                present = True
                print(f"[{ts()}] ATTACHED (bus {dev.bus} addr {dev.address})")
                state = health(dev)
                last_health = now
                print(f"[{ts()}] control endpoint: {state}")
            elif dev is None and present:
                present = False
                print(f"[{ts()}] DETACHED")
            elif dev is not None and present and args.health_interval > 0 \
                    and now - last_health >= args.health_interval:
                state = health(dev)
                last_health = now
                print(f"[{ts()}] control endpoint: {state}")
            time.sleep(args.poll)
    except KeyboardInterrupt:
        print(f"\n[{ts()}] stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
