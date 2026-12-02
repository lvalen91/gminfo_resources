"""CAN bus backends behind one async interface, so CanBusManager's logic is identical on the
real adapter and on a null/virtual bus (the --dry-run / --self-test path, which must run on a
machine with no SocketCAN, e.g. a dev Mac).

Interface (all async except properties):
  await backend.bring_up()      -> dict describing what it did (configure + raise, or no-op)
  await backend.send(frame)      -> enqueue one TX frame (raises OSError on ENOBUFS etc.)
  await backend.recv()           -> one RxItem (awaits until a frame is available)
  await backend.close()

Promoted faithfully from tools/bench/bench_can/can0_radio.py (RECV_OWN_MSGS echo = transmit
confirmation; the '=IB3x8s' struct; pinned timing) and tools/bench/pi_dashboard/backend/
canbus.py (non-blocking recvmsg via loop.add_reader; MSG_DONTROUTE = locally-sent 'T').
stdlib only.
"""
from __future__ import annotations

import asyncio
import errno
import socket
import struct
import subprocess
import time
from dataclasses import dataclass

from .profile import PINNED_TIMING, Frame

# Linux SocketCAN wire layout: native uint32 id, uint8 dlc, 3 pad, 8 data bytes.
CAN_FRAME = struct.Struct("=IB3x8s")
CAN_ERR_FLAG = 0x20000000
CAN_RTR_FLAG = 0x40000000
CAN_EFF_FLAG = 0x80000000
CAN_ERR_MASK = 0x1FFFFFFF
CAN_ERR_BUSOFF = 0x40

SOCKETCAN_AVAILABLE = hasattr(socket, "CAN_RAW") and hasattr(socket, "PF_CAN")


@dataclass(frozen=True)
class RxItem:
    """One received record. For an error frame, frame is None and is_err is True."""
    frame: Frame | None
    is_err: bool = False
    is_own_echo: bool = False   # our own transmit, confirmed (MSG_CONFIRM) -> TX ack
    tx: bool = False            # locally-originated (MSG_DONTROUTE) -> 'T' vs wire 'R'
    busoff: bool = False
    t: float = 0.0


class BusOff(RuntimeError):
    pass


class _IpLink:
    """Mirror of tools/bench/bin/can0-setup: configure can0 at the pinned timing, then raise it.
    Uses `ip link` via sudo -n when not root. Kept tiny and explicit (no bit-rate solver)."""

    def __init__(self, iface: str) -> None:
        self.iface = iface

    def _ip(self, *args: str) -> None:
        import os
        cmd = ["ip", "link", "set", "dev", self.iface, *args]
        if os.geteuid() != 0:
            cmd = ["sudo", "-n", *cmd]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if r.returncode:
            raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip()}")

    def raise_pinned(self) -> dict:
        t = PINNED_TIMING
        timing = ["tq", str(t["tq"]), "prop-seg", str(t["prop_seg"]),
                  "phase-seg1", str(t["phase_seg1"]), "phase-seg2", str(t["phase_seg2"]),
                  "sjw", str(t["sjw"])]
        self._ip("down")
        self._ip("type", "can", *timing, "listen-only", "off", "loopback", "off")
        self._ip("up")
        return {"iface": self.iface, "timing": dict(t), "raised": True}


class NullCanBackend:
    """A virtual bus with no kernel involvement. Every send is (by default) looped back as its
    own confirmed echo, so the transmit-confirmation logic exercises its happy path; set
    ack=False to simulate a silent/no-ACK bus (frames are sent but never confirmed -> the
    manager's skip-on-missed-echo path runs). Optional synthetic RX frames can be injected."""

    def __init__(self, *, ack: bool = True, latency_s: float = 0.0) -> None:
        self.ack = ack
        self.latency_s = latency_s
        self._q: asyncio.Queue[RxItem] = asyncio.Queue()
        self._closed = False

    @property
    def name(self) -> str:
        return "null"

    async def bring_up(self) -> dict:
        return {"iface": "null", "raised": True, "virtual": True, "ack": self.ack}

    async def send(self, frame: Frame) -> None:
        if self._closed:
            raise OSError(errno.ENETDOWN, "null bus closed")
        if self.ack:
            item = RxItem(frame=frame, is_own_echo=True, tx=True, t=time.monotonic())
            if self.latency_s:
                await asyncio.sleep(self.latency_s)
            self._q.put_nowait(item)

    def inject(self, frame: Frame) -> None:
        """Test hook: push a synthetic wire-side RX frame."""
        self._q.put_nowait(RxItem(frame=frame, tx=False, t=time.monotonic()))

    async def recv(self) -> RxItem:
        return await self._q.get()

    async def close(self) -> None:
        self._closed = True


class SocketCanBackend:
    """Real SocketCAN CAN_RAW owner of can0: RECV_OWN_MSGS so we see our own transmit
    confirmations (MSG_CONFIRM), plus the error filter so bus-off/no-ACK records arrive."""

    def __init__(self, iface: str = "can0", *, bring_up: bool = True) -> None:
        if not SOCKETCAN_AVAILABLE:
            raise RuntimeError("SocketCAN is unavailable on this platform (not Linux)")
        self.iface = iface
        self._bring_up = bring_up
        self._sock: socket.socket | None = None

    @property
    def name(self) -> str:
        return self.iface

    async def bring_up(self) -> dict:
        info: dict = {"iface": self.iface}
        if self._bring_up:
            info.update(await asyncio.to_thread(_IpLink(self.iface).raise_pinned))
        sock = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        try:
            sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_RECV_OWN_MSGS, 1)
            sock.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_ERR_FILTER, CAN_ERR_MASK)
            sock.bind((self.iface,))
            sock.setblocking(False)
        except BaseException:
            sock.close()
            raise
        self._sock = sock
        info["bound"] = True
        return info

    async def send(self, frame: Frame) -> None:
        assert self._sock is not None, "bring_up() first"
        cid = frame.can_id | (CAN_EFF_FLAG if frame.ext else 0)
        packet = CAN_FRAME.pack(cid, len(frame.data), frame.data.ljust(8, b"\x00"))
        # Non-blocking; ENOBUFS (queue full of unconfirmed frames) propagates to the caller,
        # which decides to drop-and-advance rather than bounce the interface (see CanBusManager).
        self._sock.send(packet)

    async def recv(self) -> RxItem:
        assert self._sock is not None, "bring_up() first"
        loop = asyncio.get_running_loop()
        while True:
            try:
                raw, _anc, flags, _addr = self._sock.recvmsg(CAN_FRAME.size)
            except BlockingIOError:
                fut: asyncio.Future = loop.create_future()
                loop.add_reader(self._sock.fileno(), lambda: fut.done() or fut.set_result(None))
                try:
                    await fut
                finally:
                    loop.remove_reader(self._sock.fileno())
                continue
            if len(raw) != CAN_FRAME.size:
                continue
            ident, dlc, data = CAN_FRAME.unpack(raw)
            now = time.monotonic()
            if ident & CAN_ERR_FLAG:
                return RxItem(frame=None, is_err=True, busoff=bool(ident & CAN_ERR_BUSOFF), t=now)
            ext = bool(ident & CAN_EFF_FLAG)
            cid = ident & (CAN_ERR_MASK if ext else 0x7FF)
            return RxItem(
                frame=Frame(cid, bytes(data[:dlc]), ext=ext),
                is_own_echo=bool(flags & socket.MSG_CONFIRM),
                tx=bool(flags & socket.MSG_DONTROUTE),
                t=now)

    async def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
