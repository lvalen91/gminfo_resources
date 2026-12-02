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
import json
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
    Runs plain `ip link` first -- root, or the systemd unit's ambient CAP_NET_ADMIN (inherited by
    the child), needs nothing else -- and only falls back to `sudo -n` when that is refused for
    lack of privilege (an interactive non-root run). Kept tiny and explicit (no bit-rate solver)."""

    def __init__(self, iface: str) -> None:
        self.iface = iface
        self.privilege = "direct"   # or "sudo": which path the last command needed

    def _ip(self, *args: str) -> None:
        import os
        cmd = ["ip", "link", "set", "dev", self.iface, *args]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if r.returncode and os.geteuid() != 0 and "not permitted" in r.stderr.lower():
            cmd = ["sudo", "-n", *cmd]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            self.privilege = "sudo"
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
        return {"iface": self.iface, "timing": dict(t), "raised": True,
                "privilege": self.privilege}

    def lower(self) -> None:
        self._ip("down")


def read_link_info(iface: str) -> dict:
    """Controller state + bit timing + error counters from `ip -details -statistics -json link`.
    Read-only, needs no privilege. Never raises: returns {"available": False, ...} on failure."""
    try:
        r = subprocess.run(["ip", "-details", "-statistics", "-json", "link", "show", "dev", iface],
                           capture_output=True, text=True, timeout=5)
        if r.returncode:
            return {"available": False, "error": r.stderr.strip() or f"ip rc={r.returncode}"}
        link = json.loads(r.stdout)[0]
        li = link.get("linkinfo", {})
        data = li.get("info_data", {})
        bt = data.get("bittiming") or {}
        return {
            "available": True,
            "operstate": link.get("operstate"),
            "flags": link.get("flags", []),
            "state": data.get("state"),                 # ERROR-ACTIVE / ERROR-PASSIVE / BUS-OFF / STOPPED
            "berr": data.get("berr_counter"),
            "restart_ms": data.get("restart_ms"),
            "ctrlmode": data.get("ctrlmode", []),
            "bittiming": {k: bt.get(k) for k in
                          ("bitrate", "sample_point", "tq", "prop_seg", "phase_seg1",
                           "phase_seg2", "sjw", "brp")} if bt else None,
            "xstats": li.get("info_xstats"),
            "rx_packets": link.get("stats64", {}).get("rx", {}).get("packets"),
            "tx_packets": link.get("stats64", {}).get("tx", {}).get("packets"),
            "tx_dropped": link.get("stats64", {}).get("tx", {}).get("dropped"),
        }
    except Exception as e:  # noqa: BLE001 -- observability only; never fatal
        return {"available": False, "error": f"{type(e).__name__}: {e}"}


def timing_mismatch(link: dict) -> list[str]:
    """Which pinned-timing fields the live interface disagrees on ([] = matches / unknown)."""
    bt = link.get("bittiming") if link.get("available") else None
    if not bt:
        return []
    return [f"{k}={bt.get(k)} (want {v})" for k, v in PINNED_TIMING.items()
            if bt.get(k) is not None and bt.get(k) != v]


class NullCanBackend:
    """A virtual bus with no kernel involvement. Every send is (by default) looped back as its
    own confirmed echo, so the transmit-confirmation logic exercises its happy path; set
    ack=False to simulate a silent/no-ACK bus (frames are sent but never confirmed -> the
    manager's skip-on-missed-echo path runs). Optional synthetic RX frames can be injected."""

    # A minimal simulated radio for the lifecycle tests: while "awake" it emits one frame of its
    # own every RADIO_PERIOD_S (as the real one does, tens per second); it can be made to wake
    # when a given id is sent (the real wake frame is 0x145). Independent of `ack`.
    RADIO_FRAME = Frame(0x267, bytes.fromhex("428f428f428f0000"))
    RADIO_PERIOD_S = 0.05

    def __init__(self, *, ack: bool = True, latency_s: float = 0.0) -> None:
        self.ack = ack
        self.latency_s = latency_s
        self._q: asyncio.Queue[RxItem] = asyncio.Queue()
        self._closed = False
        self.wake_on_id: int | None = None
        self._radio_task: asyncio.Task | None = None
        self.sent = 0                    # every frame handed to send(), for "transmits nothing"

    @property
    def radio_awake(self) -> bool:
        return self._radio_task is not None and not self._radio_task.done()

    def radio_on(self) -> None:
        if not self.radio_awake:
            self._radio_task = asyncio.ensure_future(self._radio())

    def radio_off(self) -> None:
        if self._radio_task is not None:
            self._radio_task.cancel()
            self._radio_task = None

    async def _radio(self) -> None:
        while True:
            if not self._closed:
                self._q.put_nowait(RxItem(frame=self.RADIO_FRAME, tx=False, t=time.monotonic()))
            await asyncio.sleep(self.RADIO_PERIOD_S)

    @property
    def name(self) -> str:
        return "null"

    async def bring_up(self) -> dict:
        self._closed = False
        while not self._q.empty():       # a (re)raised link starts with nothing queued
            self._q.get_nowait()
        return {"iface": "null", "raised": True, "virtual": True, "ack": self.ack}

    async def send(self, frame: Frame) -> None:
        if self._closed:
            raise OSError(errno.ENETDOWN, "null bus closed")
        self.sent += 1
        if self.wake_on_id is not None and frame.can_id == self.wake_on_id:
            self.radio_on()
        if self.ack:
            item = RxItem(frame=frame, is_own_echo=True, tx=True, t=time.monotonic())
            if self.latency_s:
                await asyncio.sleep(self.latency_s)
            self._q.put_nowait(item)

    async def link_info(self) -> dict:
        return {"available": True, "state": "VIRTUAL", "operstate": "UP", "bittiming": None}

    def inject(self, frame: Frame) -> None:
        """Test hook: push a synthetic wire-side RX frame."""
        self._q.put_nowait(RxItem(frame=frame, tx=False, t=time.monotonic()))

    def echo_late(self, frame: Frame) -> None:
        """Test hook: deliver the own-echo of a frame sent earlier on a silent bus, as the
        adapter does when a peer finally ACKs."""
        self._q.put_nowait(RxItem(frame=frame, is_own_echo=True, tx=True, t=time.monotonic()))

    def inject_failure(self, exc: OSError) -> None:
        """Test hook: make the next recv() raise, as a lowered/unplugged interface does."""
        self._q.put_nowait(exc)   # type: ignore[arg-type]

    async def recv(self) -> RxItem:
        item = await self._q.get()
        if isinstance(item, OSError):
            raise item
        return item

    async def close(self) -> dict:
        self._closed = True
        return {"socket_closed": True, "link_lowered": False, "virtual": True}


class SocketCanBackend:
    """Real SocketCAN CAN_RAW owner of can0: RECV_OWN_MSGS so we see our own transmit
    confirmations (MSG_CONFIRM), plus the error filter so bus-off/no-ACK records arrive."""

    def __init__(self, iface: str = "can0", *, bring_up: bool = True) -> None:
        if not SOCKETCAN_AVAILABLE:
            raise RuntimeError("SocketCAN is unavailable on this platform (not Linux)")
        self.iface = iface
        self._bring_up = bring_up
        self._raised = False
        self._sock: socket.socket | None = None

    @property
    def name(self) -> str:
        return self.iface

    async def bring_up(self) -> dict:
        info: dict = {"iface": self.iface}
        if self._bring_up:
            info.update(await asyncio.to_thread(_IpLink(self.iface).raise_pinned))
            self._raised = True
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
        # Never transmit at the wrong bit rate: a mistimed node corrupts every frame on the bus.
        # This also catches --no-bring-up against an interface someone else configured.
        link = await self.link_info()
        info["link"] = link
        bad = timing_mismatch(link)
        if bad:
            await self.close()
            raise RuntimeError(f"{self.iface} is not at the pinned timing: {', '.join(bad)}")
        return info

    async def link_info(self) -> dict:
        return await asyncio.to_thread(read_link_info, self.iface)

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

    async def close(self) -> dict:
        """Release can0. If WE raised the interface, lower it again: a bare socket close leaves
        the adapter UP and still auto-retransmitting whatever is stuck in its TX mailboxes (on a
        no-ACK bus that is forever -- bench-observed), so 'released' must mean the bus is quiet.
        With --no-bring-up the link belongs to someone else and is left exactly as found."""
        out = {"socket_closed": False, "link_lowered": False}
        if self._sock is not None:
            self._sock.close()
            self._sock = None
            out["socket_closed"] = True
        if self._raised:
            self._raised = False
            try:
                await asyncio.to_thread(_IpLink(self.iface).lower)
                out["link_lowered"] = True
            except Exception as e:  # noqa: BLE001 -- best effort on the way out
                out["link_error"] = f"{type(e).__name__}: {e}"
        return out
