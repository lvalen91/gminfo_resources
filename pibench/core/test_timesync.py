"""Offline unit coverage for the CAN time-sync injector (no bus / hardware).

Proves: the 0x534/0x535 calendar encoder is the exact inverse of the bench-verified decode; the
injected timestamp ADVANCES (base + elapsed), which is the whole point (the AAOS TimeVerifier
rejects a static value); with_local toggles 0x534; and the co-send lane HOLDS (sends nothing) when
the lease is held, the keepalive is off, or a keepalive frame is outstanding -- never pausing the
keepalive.

Run: python -m unittest pibench.core.test_timesync
"""
from __future__ import annotations

import asyncio
import datetime
import unittest

from pibench.core import timesync


def run(coro):
    return asyncio.run(coro)


class FakeState:
    def __init__(self):
        self.last = {}

    def set(self, key, val):
        self.last[key] = val


class FakeManager:
    """Minimal CanBusManager surface the injector touches."""

    def __init__(self, *, lease_held=False, keepalive_running=True, outstanding=0):
        self._lease_held = lease_held
        self.keepalive_running = keepalive_running
        self.keepalive_outstanding = outstanding
        self.sent = []   # list of (can_id, data)

    def lease_status(self):
        return {"held": self._lease_held, "holder": "someone" if self._lease_held else None}

    async def cosend(self, frame):
        self.sent.append((frame.can_id, bytes(frame.data)))
        return {"ok": True}


class EncoderTests(unittest.TestCase):
    def test_decode_matches_bench_example(self):
        # worked example from platform/can_datetime_and_clock.md
        self.assertEqual(timesync.decode_calendar(bytes.fromhex("0F34597EA3C8ED12")),
                         (2030, 3, 15, 21, 52, 44))

    def test_encode_decode_roundtrip(self):
        dt = datetime.datetime(2026, 12, 3, 2, 39, 45)
        payload = timesync.encode_calendar(dt)
        self.assertEqual(timesync.decode_calendar(payload),
                         (2026, 12, 3, 2, 39, 45))
        self.assertEqual(payload[5] & 0x80, 0x80)   # CellNWDateTimeAvl set

    def test_encode_rejects_out_of_range_year(self):
        with self.assertRaises(ValueError):
            timesync.encode_calendar(datetime.datetime(1999, 1, 1, 0, 0, 0))


class FramesTests(unittest.TestCase):
    def setUp(self):
        self.inj = timesync.TimeSyncInjector(FakeManager(), FakeState())

    def test_frames_advance_with_elapsed(self):
        base = datetime.datetime(2029, 6, 15, 8, 30, 0)
        t0 = timesync.decode_calendar(self.inj._frames(base, None, 0)[0].data)
        t65 = timesync.decode_calendar(self.inj._frames(base, None, 65)[0].data)
        t130 = timesync.decode_calendar(self.inj._frames(base, None, 130)[0].data)
        self.assertEqual(t0, (2029, 6, 15, 8, 30, 0))
        self.assertEqual(t65, (2029, 6, 15, 8, 31, 5))      # +65 s
        self.assertEqual(t130, (2029, 6, 15, 8, 32, 10))    # +130 s

    def test_with_local_adds_0x534(self):
        base = datetime.datetime(2026, 1, 1, 0, 0, 0)
        loc = datetime.datetime(2025, 12, 31, 15, 0, 0)     # UTC-9
        frames = self.inj._frames(base, loc, 0)
        self.assertEqual([f.can_id for f in frames], [timesync.UTC_ID, timesync.LOCAL_ID])
        self.assertEqual(timesync.decode_calendar(frames[1].data), (2025, 12, 31, 15, 0, 0))

    def test_utc_only_single_frame(self):
        frames = self.inj._frames(datetime.datetime(2026, 1, 1, 0, 0, 0), None, 0)
        self.assertEqual([f.can_id for f in frames], [timesync.UTC_ID])


class TickLaneTests(unittest.TestCase):
    def _inj(self, **mgr):
        m = FakeManager(**mgr)
        inj = timesync.TimeSyncInjector(m, FakeState())
        inj._cur = {"sends_ok": 0, "sends_failed": 0, "held": 0, "last": None}
        return inj, m

    def test_sends_both_when_energized_and_free(self):
        inj, m = self._inj()
        r = run(inj._tick(datetime.datetime(2026, 1, 1, 0, 0, 0),
                          datetime.datetime(2026, 1, 1, 0, 0, 0), 0.0))
        self.assertEqual(r, "sent")
        self.assertEqual([cid for cid, _ in m.sent], [timesync.UTC_ID, timesync.LOCAL_ID])

    def test_held_when_lease_held(self):
        inj, m = self._inj(lease_held=True)
        r = run(inj._tick(datetime.datetime(2026, 1, 1, 0, 0, 0), None, 0.0))
        self.assertEqual(r, "held")
        self.assertEqual(m.sent, [])
        self.assertIn("lease", inj._cur["last"]["held"])

    def test_held_when_not_energized(self):
        inj, m = self._inj(keepalive_running=False)
        r = run(inj._tick(datetime.datetime(2026, 1, 1, 0, 0, 0), None, 0.0))
        self.assertEqual(r, "held")
        self.assertEqual(m.sent, [])

    def test_held_when_keepalive_outstanding(self):
        inj, m = self._inj(outstanding=1)
        r = run(inj._tick(datetime.datetime(2026, 1, 1, 0, 0, 0), None, 0.0))
        self.assertEqual(r, "held")
        self.assertEqual(m.sent, [])


class StartStopTests(unittest.TestCase):
    def test_start_sends_first_frame_and_status(self):
        m = FakeManager()
        inj = timesync.TimeSyncInjector(m, FakeState())
        out = run(inj.start(utc=datetime.datetime(2027, 5, 5, 5, 5, 5), with_local=False,
                            window_s=5.0, period=0.2))
        self.assertTrue(out["ok"])
        self.assertEqual(out["first"], "sent")
        self.assertEqual(out["ids"], ["535"])
        self.assertEqual(out["utc"], "2027-05-05T05:05:05")
        self.assertTrue(out["advancing"])
        self.assertGreaterEqual(len(m.sent), 1)
        run(inj.stop())
        self.assertFalse(inj.running)

    def test_start_validates_before_sending(self):
        m = FakeManager()
        inj = timesync.TimeSyncInjector(m, FakeState())
        with self.assertRaises(ValueError):
            run(inj.start(window_s=0.1))   # below MIN_WINDOW_S
        self.assertEqual(m.sent, [])       # nothing sent on a bad arg


if __name__ == "__main__":
    unittest.main()
