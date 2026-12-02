"""UART coordinator: RX-ONLY monitor of the RH850/VIP console.

Ground truth (Fedora Pi probe, 2026-12-02, confirmed empirically with VIP log text):
the VIP debug UART TX is wired to GPIO-header pin 10 (GPIO15), RECEIVE-ONLY, 115200 8N1.
On Fedora's mainline device tree for the Pi 4 that pin is the **mini-UART** (RXD1,
fe215040.serial -> /dev/ttyS1), NOT the PL011: the PL011 (fe201000.serial, "ttyAMA0") is muxed
to GPIO32/33 for the on-board Bluetooth and is consumed by a serdev child, so it never gets a
/dev node. /dev/ttyS0 is a generic 8250 platform stub with no hardware behind it.

There is deliberately no built-in default: set PIBENCH_UART_DEV (the bench sets /dev/ttyS1 in a
systemd drop-in). Unset = stub, nothing is opened.

The reader is a daemon thread (stdlib termios, no pyserial) so it can never block the event
loop. The port is opened O_RDONLY, so this process cannot transmit on it even by accident.
Complete lines land in a bounded in-memory ring; `uart.status` reports counters and `uart.tail`
returns the most recent lines.
"""
from __future__ import annotations

import collections
import os
import select
import termios
import threading
import time
from pathlib import Path

from .base import Coordinator

# No default device on purpose -- we never guess and open.
UART_DEV = os.environ.get("PIBENCH_UART_DEV", "")
UART_BAUD = int(os.environ.get("PIBENCH_UART_BAUD", "115200"))
RING_LINES = int(os.environ.get("PIBENCH_UART_RING", "2000"))
MAX_LINE = 1024          # a "line" with no terminator is cut here (garbage / wrong baud guard)
REOPEN_S = 3.0
TAIL_DEFAULT = 40

# Linux has the high rates; macOS (dev box, tests) lacks some -- take what the platform defines.
_BAUDS = {b: getattr(termios, f"B{b}") for b in (9600, 19200, 38400, 57600, 115200, 230400,
                                                  460800, 921600) if hasattr(termios, f"B{b}")}


def open_rx_only(dev: str, baud: int) -> int:
    """Open `dev` read-only, raw 8N1, no flow control. Returns the fd. Never writes."""
    fd = os.open(dev, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        if os.isatty(fd):                     # a pty/pipe in tests has no line settings to apply
            speed = _BAUDS[baud]
            attrs = termios.tcgetattr(fd)
            attrs[0] = termios.IGNBRK | termios.IGNPAR            # iflag: raw, drop BREAK/errors
            attrs[1] = 0                                          # oflag
            attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL   # cflag: 8N1, no RTS/CTS
            attrs[3] = 0                                          # lflag: no echo/canon/signals
            attrs[4] = attrs[5] = speed
            attrs[6][termios.VMIN] = 0
            attrs[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
    except Exception:
        os.close(fd)
        raise
    return fd


class LineRing:
    """Thread-safe bounded ring of (seq, wall_time, text) built from a raw byte stream."""

    def __init__(self, maxlen: int = RING_LINES) -> None:
        self._lock = threading.Lock()
        self._lines: collections.deque = collections.deque(maxlen=maxlen)
        self._partial = bytearray()
        self.n_bytes = 0
        self.n_lines = 0
        self.last_rx_wt: float | None = None

    def feed(self, data: bytes, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            self.n_bytes += len(data)
            self.last_rx_wt = now
            self._partial += data
            while True:
                i = self._partial.find(b"\n")
                if i < 0:
                    if len(self._partial) < MAX_LINE:
                        break
                    i = MAX_LINE - 1
                raw = bytes(self._partial[:i])
                del self._partial[:i + 1]
                text = raw.rstrip(b"\r").decode("ascii", errors="replace")
                if text:
                    self.n_lines += 1
                    self._lines.append((self.n_lines, now, text))

    def tail(self, n: int = TAIL_DEFAULT, since: int = 0) -> list[dict]:
        with self._lock:
            items = [x for x in self._lines if x[0] > since]
        return [{"seq": s, "wt": round(t, 3), "line": text} for s, t, text in items[-max(0, n):]]

    def counters(self) -> dict:
        with self._lock:
            return {"bytes": self.n_bytes, "lines": self.n_lines, "buffered": len(self._lines),
                    "last_rx_wt": self.last_rx_wt}


class UartCoordinator(Coordinator):
    name = "uart"

    def __init__(self, state, dev: str | None = None, baud: int | None = None,
                 autostart: bool = True) -> None:
        super().__init__(state)
        self.dev = UART_DEV if dev is None else dev
        self.baud = UART_BAUD if baud is None else baud
        self.ring = LineRing()
        self.open = False
        self.error: str | None = None
        self.n_opens = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        if self.dev and autostart:
            self.start()

    # ----- reader thread (never touches the event loop, never writes) --------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._reader, name="uart-rx", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _reader(self) -> None:
        while not self._stop.is_set():
            try:
                fd = open_rx_only(self.dev, self.baud)
            except (OSError, termios.error, KeyError) as e:
                self.open, self.error = False, f"{type(e).__name__}: {e}"
                self._stop.wait(REOPEN_S)
                continue
            self.open, self.error = True, None
            self.n_opens += 1
            try:
                while not self._stop.is_set():
                    r, _, _ = select.select([fd], [], [], 0.5)
                    if not r:
                        continue
                    data = os.read(fd, 4096)
                    if not data:              # EOF / hangup: reopen
                        raise OSError("EOF on UART device")
                    self.ring.feed(data)
            except (OSError, ValueError) as e:
                self.error = f"{type(e).__name__}: {e}"
            finally:
                self.open = False
                try:
                    os.close(fd)
                except OSError:
                    pass
            self._stop.wait(REOPEN_S)

    # ----- ops ---------------------------------------------------------------------------
    def describe(self) -> str:
        if self.dev:
            return f"RX-only reader on {self.dev} @ {self.baud} (never transmits)"
        return "RX-only VIP console; PIBENCH_UART_DEV unset -- stubbed (nothing opened)"

    async def handle(self, op: str, req: dict | None = None) -> dict:
        if op == "uart.status":
            return self._status()
        if op == "uart.tail":
            return self.tail(req or {})
        return {"ok": False, "error": f"uart has no op {op!r}"}

    def tail(self, req: dict) -> dict:
        try:
            n = int(req.get("n", TAIL_DEFAULT))
            since = int(req.get("since", 0))
        except (TypeError, ValueError):
            return {"ok": False, "error": "n and since must be integers"}
        lines = self.ring.tail(n, since)
        return {"ok": True, "device": self.dev or None, "open": self.open,
                **self.ring.counters(), "returned": len(lines), "lines_tail": lines}

    def _status(self) -> dict:
        candidates = [p for p in ("/dev/ttyS0", "/dev/ttyS1") if Path(p).exists()]
        resolved = bool(self.dev and Path(self.dev).exists())
        self.state.update("radio", uart_resolved=resolved)
        c = self.ring.counters()
        last = self.ring.tail(1)
        if self.dev:
            note = ("RX-only (header pin 10 / GPIO15 = mini-UART RXD1 on Fedora's Pi 4 device "
                    "tree). Opened O_RDONLY; never transmits. `uart.tail n=N` returns lines.")
        else:
            note = ("RX-only (pin 10 RXD). PIBENCH_UART_DEV is unset, nothing is opened. On this "
                    "bench the header UART is the mini-UART /dev/ttyS1 (the PL011 is Bluetooth).")
        return {
            "ok": True, "rx_only": True, "resolved": resolved,
            "device": self.dev or None, "baud": self.baud,
            "open": self.open, "error": self.error, "opens": self.n_opens,
            **c,
            "idle_s": (round(time.time() - c["last_rx_wt"], 1) if c["last_rx_wt"] else None),
            "last_line": last[0]["line"] if last else None,
            "candidates": candidates,
            "note": note,
        }
