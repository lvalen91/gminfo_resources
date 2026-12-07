"""Offline coverage for the /ws/state plumbing that needs no FastAPI (stdlib only).

Proves:
  * Core.subscribe sends the subscribe request, consumes the ack (never yields it), yields parsed
    events, skips junk lines, ends on core EOF, and closes its connection on every exit path
    (normal, exception, breaking out early). A refused ack / unreachable socket is CoreUnavailable.
  * staterelay.relay projects snapshots to STATE_KEYS, coalesces a burst to the latest, does not
    re-send an unchanged projection, flushes the final state when the core ends, and propagates a
    send failure (client gone).

Run: python -m unittest pibench.dashboard.test_staterelay
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import unittest

from pibench.dashboard import staterelay
from pibench.dashboard.ipc import Core, CoreUnavailable


def run(coro):
    return asyncio.run(coro)


class FakeCoreServer:
    """A unix-socket server speaking the core's subscribe protocol."""

    def __init__(self, lines, ack=None, hold_open=False):
        self.dir = tempfile.mkdtemp(prefix="pbws")
        self.path = os.path.join(self.dir, "c.sock")
        self.lines = lines
        self.ack = ack
        self.hold_open = hold_open
        self.requests = []
        self.closed = asyncio.Event()
        self.server = None

    async def _handle(self, reader, writer):
        req = json.loads(await reader.readline())
        self.requests.append(req)
        ack = self.ack or {"id": req.get("id"), "ok": True,
                           "result": {"subscribed": req.get("topics")}}
        writer.write((json.dumps(ack) + "\n").encode())
        for ln in self.lines:
            writer.write((ln if isinstance(ln, str) else json.dumps(ln) + "\n").encode())
        await writer.drain()
        if self.hold_open:
            await reader.read()          # until the client closes its end
            self.closed.set()
        writer.close()

    async def __aenter__(self):
        self.server = await asyncio.start_unix_server(self._handle, path=self.path)
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()
        shutil.rmtree(self.dir, ignore_errors=True)


def _state(n, **extra):
    return {"event": "state", "state": {"rev": n, "cal_write": {"n": n}, "can": {"up": True},
                                        "radio": {"power": "on"}, "decode": {"huge": "x" * 100},
                                        **extra}}


class SubscribeTests(unittest.TestCase):
    def test_ack_skipped_events_parsed_eof_ends(self):
        async def go():
            async with FakeCoreServer([_state(1), "not json\n", "[1,2]\n", _state(2)]) as srv:
                got = []
                async with Core(srv.path).subscribe(["state"]) as events:
                    async for ev in events:
                        got.append(ev)
                return srv.requests, got

        reqs, got = run(go())
        self.assertEqual(reqs[0]["op"], "subscribe")
        self.assertEqual(reqs[0]["topics"], ["state"])
        self.assertEqual([e["state"]["rev"] for e in got], [1, 2])   # no ack, no junk

    def test_break_out_closes_connection(self):
        async def go():
            async with FakeCoreServer([_state(1), _state(2)], hold_open=True) as srv:
                async with Core(srv.path).subscribe(["state"]) as events:
                    async for _ev in events:
                        break
                await asyncio.wait_for(srv.closed.wait(), 5)
                return True

        self.assertTrue(run(go()))

    def test_exception_in_body_closes_connection(self):
        async def go():
            async with FakeCoreServer([_state(1)], hold_open=True) as srv:
                with self.assertRaises(KeyError):
                    async with Core(srv.path).subscribe(["state"]) as events:
                        await events.__anext__()
                        raise KeyError("boom")
                await asyncio.wait_for(srv.closed.wait(), 5)
                return True

        self.assertTrue(run(go()))

    def test_refused_ack_and_missing_socket(self):
        async def go():
            async with FakeCoreServer([], ack={"id": 1, "ok": False, "error": "nope"}) as srv:
                with self.assertRaises(CoreUnavailable):
                    async with Core(srv.path).subscribe(["state"]):
                        pass
            with self.assertRaises(CoreUnavailable):
                async with Core("/nonexistent/pibench.sock").subscribe(["state"]):
                    pass
            return True

        self.assertTrue(run(go()))


async def _aiter(items, delay=0.0, then_wait=None):
    for it in items:
        if delay:
            await asyncio.sleep(delay)
        yield it
    if then_wait is not None:
        await then_wait.wait()


class RelayTests(unittest.TestCase):
    def test_projection_coalescing_dedup_and_final_flush(self):
        sent = []

        async def send(msg):
            sent.append(msg)

        events = [_state(i) for i in range(50)]                      # a burst
        events += [{"event": "can", "can": {}}]                       # other topic: ignored
        events += [_state(49, decode={"huge": "different"})]          # projection unchanged
        reason = run(staterelay.relay(_aiter(events), send, min_interval=0.05))
        self.assertEqual(reason, "core closed the state stream")
        self.assertLess(len(sent), 5)                                 # coalesced
        self.assertEqual(sent[-1]["state"]["cal_write"], {"n": 49})  # latest wins
        self.assertEqual(set(sent[-1]["state"]), set(staterelay.STATE_KEYS))  # projected
        self.assertNotIn("decode", sent[-1]["state"])
        self.assertEqual(len(sent), len({json.dumps(m, sort_keys=True) for m in sent}))  # dedup

    def test_throttle_rate(self):
        sent = []

        async def send(msg):
            sent.append(asyncio.get_running_loop().time())

        events = [_state(i) for i in range(40)]                       # one every 10 ms
        run(staterelay.relay(_aiter(events, delay=0.01), send, min_interval=0.1))
        gaps = [b - a for a, b in zip(sent, sent[1:])]
        self.assertTrue(all(g >= 0.09 for g in gaps), gaps)
        self.assertLessEqual(len(sent), 7)

    def test_send_failure_propagates(self):
        async def send(msg):
            raise ConnectionResetError("browser gone")

        hold = asyncio.Event

        async def go():
            with self.assertRaises(ConnectionResetError):
                await staterelay.relay(_aiter([_state(1)], then_wait=hold()), send)
            return True

        self.assertTrue(run(go()))


if __name__ == "__main__":
    unittest.main()
