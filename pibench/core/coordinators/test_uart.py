"""Offline coverage for the RX-only UART coordinator (a pty stands in for the serial port).

Run: python -m unittest pibench.core.coordinators.test_uart   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import os
import pty
import time
import unittest

from pibench.core.coordinators.uart import LineRing, UartCoordinator, MAX_LINE


class FakeState:
    def __init__(self):
        self.updates = []

    def update(self, section, **kw):
        self.updates.append((section, kw))


class LineRingTest(unittest.TestCase):
    def test_splits_crlf_and_keeps_partial(self):
        r = LineRing(maxlen=3)
        r.feed(b"[1][I][A] one\r\n[2][I]", now=1.0)
        self.assertEqual([x["line"] for x in r.tail()], ["[1][I][A] one"])
        r.feed(b"[B] two\r\n\r\nthree\nfour\n", now=2.0)
        self.assertEqual([x["line"] for x in r.tail()], ["[2][I][B] two", "three", "four"])
        self.assertEqual(r.counters()["lines"], 4)          # ring is bounded, the counter is not
        self.assertEqual([x["seq"] for x in r.tail(since=3)], [4])
        self.assertEqual(len(r.tail(n=1)), 1)

    def test_unterminated_garbage_is_cut(self):
        r = LineRing()
        r.feed(b"\xff" * (MAX_LINE * 2 + 10))
        self.assertEqual(r.counters()["lines"], 2)


class UartCoordinatorTest(unittest.TestCase):
    def test_unset_device_is_a_stub(self):
        c = UartCoordinator(FakeState(), dev="")
        st = asyncio.run(c.handle("uart.status"))
        self.assertFalse(st["resolved"])
        self.assertIsNone(st["device"])
        self.assertIsNone(c._thread)

    def test_reads_lines_from_a_tty_and_never_writes(self):
        master, slave = pty.openpty()
        c = UartCoordinator(FakeState(), dev=os.ttyname(slave), baud=115200)
        try:
            deadline = time.time() + 3
            while not c.open and time.time() < deadline:
                time.sleep(0.02)
            self.assertTrue(c.open, c.error)
            os.write(master, b"[152961][I][J6_CDD] IOC_Main_Temp : 2765\r\n")
            while c.ring.counters()["lines"] < 1 and time.time() < deadline:
                time.sleep(0.02)
            st = asyncio.run(c.handle("uart.status"))
            self.assertTrue(st["resolved"] and st["open"])
            self.assertEqual(st["last_line"], "[152961][I][J6_CDD] IOC_Main_Temp : 2765")
            t = asyncio.run(c.handle("uart.tail", {"n": "5"}))
            self.assertEqual(t["returned"], 1)
            self.assertFalse(asyncio.run(c.handle("uart.tail", {"n": "x"}))["ok"])
        finally:
            c.stop()
            os.close(master)
            os.close(slave)


if __name__ == "__main__":
    unittest.main()
