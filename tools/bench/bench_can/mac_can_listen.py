#!/usr/bin/env python3
"""Hardware listen-only CAN receiver for the CANable gs_usb adapter on macOS.

macOS has no SocketCAN, so tools/bench/bench_can/can0_radio.py (CAN_RAW) does not run
here. gs_usb is a USB vendor protocol (not SLCAN): this talks to it directly over
libusb via pyusb, exactly as validated in ../../hardware/bench/bench_setup.md's
"CAN baseline and stability acceptance" section --

  1. MODE RESET (request 2, mode=0 flags=0)
  2. HOST_FORMAT (request 0, 0x0000beef)
  3. BITTIMING (request 1): prop_seg=1 phase_seg1=12 phase_seg2=2 sjw=1 brp=6
     -> 500,000 bit/s @ 87.5% sample point from the adapter's 48 MHz clock
  4. MODE START (request 2, mode=1 flags=0x11 = LISTEN_ONLY(0x01) | HW_TIMESTAMP(0x10))
  5. drain bulk IN endpoint 0x81
  6. on exit: MODE RESET, release the interface

Flags 0x11 is intentional and load-bearing: the device must never pass through
mode=1/flags=0 (normal/active) on the way to listen-only (see that doc's warning
against gs-usb 0.3.1's own start() path, which does exactly that and also fails here
with Access denied on kernel-driver detach). This script only ever issues control
transfers after claim_interface; it never calls the gs_usb/gs-usb package's start().

Usage: python mac_can_listen.py [--log PATH] [--seconds N]
"""
from __future__ import annotations

import argparse
import struct
import sys
import time

import libusb_package
import usb.core
import usb.util

VID, PID = 0x1D50, 0x606F

BREQ_HOST_FORMAT = 0
BREQ_BITTIMING = 1
BREQ_MODE = 2

MODE_RESET = 0
MODE_START = 1
FLAG_LISTEN_ONLY = 1 << 0
FLAG_HW_TIMESTAMP = 1 << 4

BITTIMING = dict(prop_seg=1, phase_seg1=12, phase_seg2=2, sjw=1, brp=6)

EP_IN = 0x81
FRAME_NO_TS = struct.Struct("<IIBBBB8s")      # echo_id, can_id, dlc, channel, flags, reserved, data
FRAME_TS = struct.Struct("<IIBBBB8sI")        # + timestamp_us (HW_TIMESTAMP negotiated)

CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000


def ctrl_out(dev: usb.core.Device, breq: int, data: bytes) -> None:
    # bmRequestType 0x41 = host->device, vendor, interface recipient; wValue=channel 0
    dev.ctrl_transfer(0x41, breq, 0, 0, data)


def open_listen_only(dev: usb.core.Device) -> None:
    usb.util.claim_interface(dev, 0)
    ctrl_out(dev, BREQ_MODE, struct.pack("<II", MODE_RESET, 0))
    ctrl_out(dev, BREQ_HOST_FORMAT, struct.pack("<I", 0x0000BEEF))
    ctrl_out(dev, BREQ_BITTIMING, struct.pack(
        "<IIIII", BITTIMING["prop_seg"], BITTIMING["phase_seg1"],
        BITTIMING["phase_seg2"], BITTIMING["sjw"], BITTIMING["brp"]))
    ctrl_out(dev, BREQ_MODE, struct.pack("<II", MODE_START, FLAG_LISTEN_ONLY | FLAG_HW_TIMESTAMP))


def close_listen_only(dev: usb.core.Device) -> None:
    try:
        ctrl_out(dev, BREQ_MODE, struct.pack("<II", MODE_RESET, 0))
    except usb.core.USBError:
        pass
    usb.util.release_interface(dev, 0)


def decode_frame(raw: bytes):
    if len(raw) == FRAME_TS.size:
        echo_id, can_id, dlc, channel, flags, _res, data, ts_us = FRAME_TS.unpack(raw)
    elif len(raw) == FRAME_NO_TS.size:
        echo_id, can_id, dlc, channel, flags, _res, data = FRAME_NO_TS.unpack(raw)
        ts_us = None
    else:
        return None
    is_err = bool(can_id & CAN_ERR_FLAG)
    is_ext = bool(can_id & CAN_EFF_FLAG)
    is_rtr = bool(can_id & CAN_RTR_FLAG)
    raw_id = can_id & (0x1FFFFFFF if is_ext else 0x7FF)
    return dict(echo_id=echo_id, can_id=raw_id, ext=is_ext, rtr=is_rtr, err=is_err,
                dlc=dlc, data=data[:dlc].hex(), ts_us=ts_us)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", help="append decoded frames to this file (default: stdout only)")
    ap.add_argument("--seconds", type=float, default=0.0, help="stop after N seconds (default: run until Ctrl+C)")
    args = ap.parse_args()

    backend = libusb_package.get_libusb1_backend()
    dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
    if dev is None:
        print(f"no gs_usb device {VID:04x}:{PID:04x} found", file=sys.stderr)
        return 1

    open_listen_only(dev)
    print(f"gs_usb {VID:04x}:{PID:04x} in HARDWARE LISTEN-ONLY at "
          f"{500000} bit/s (sample point 87.5%, prop_seg=1 phase_seg1=12 phase_seg2=2 sjw=1 brp=6). "
          f"No transmit capability is used by this script.", file=sys.stderr)

    log = open(args.log, "a") if args.log else None
    n_frames = n_err = n_overflow = 0
    t0 = time.monotonic()
    try:
        while args.seconds <= 0 or time.monotonic() - t0 < args.seconds:
            try:
                raw = bytes(dev.read(EP_IN, 72, timeout=1000))
            except usb.core.USBTimeoutError:
                continue
            except usb.core.USBError as e:
                if getattr(e, "errno", None) == 110:  # ETIMEDOUT via libusb
                    continue
                raise
            f = decode_frame(raw)
            if f is None:
                n_overflow += 1
                continue
            if f["err"]:
                n_err += 1
            n_frames += 1
            line = (f"{time.time():.6f} id={f['can_id']:03x}{'x' if f['ext'] else ''} "
                    f"dlc={f['dlc']} data={f['data']}" + (f" ts_us={f['ts_us']}" if f['ts_us'] is not None else ""))
            print(line)
            if log:
                log.write(line + "\n")
                log.flush()
    except KeyboardInterrupt:
        pass
    finally:
        close_listen_only(dev)
        if log:
            log.close()
    print(f"\n{n_frames} frames ({n_err} error frames, {n_overflow} malformed/overflow), listen-only released.",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
