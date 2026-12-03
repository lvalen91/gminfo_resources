"""Offline coverage for the browser audio relay (no core, no radio, no browser).

Proves:
  * positions are validated / normalised with the core's rule (0-based, 0..5, default 0,1).
  * the hello frame and frame size describe S16_LE 48 kHz stereo, 20 ms, whole L/R frames.
  * start_stream returns the pipe path the core reports, stops a stale stream once and starts
    again, and surfaces the core's refusal text.
  * relay sends only whole FRAME_BYTES frames in order whatever sizes the pipe delivers, keeps
    waiting through a stall while the capture child lives and ends when it does not.
  * open_pipe on a real named pipe: opening before any writer is not an EOF, and the bytes a
    writer puts in come out regrouped; a path that is not a pipe is refused.
  * the WebSocket handler (fastapi needed, skipped otherwise): bad positions and a second
    client are refused with an error frame, and the core stream is stopped on every way out.
  * static/pcm-ring.js (node needed, skipped otherwise): playback waits for the target fill,
    an underrun pads with silence and re-buffers, and the fill can never exceed the maximum
    (oldest audio is discarded down to the target).

Run: python -m unittest pibench.dashboard.test_audio
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pibench.dashboard import audio

try:
    from pibench.dashboard import app as app_mod
except ImportError:          # fastapi not installed
    app_mod = None

STATIC = Path(__file__).with_name("static")


def run(coro):
    return asyncio.run(coro)


class PositionTests(unittest.TestCase):
    def test_default_and_normalisation(self):
        for raw in (None, "", "  "):
            self.assertEqual(audio.parse_positions(raw), "0,1")
        self.assertEqual(audio.parse_positions("3, 1,0,1"), "0,1,3")
        self.assertEqual(audio.parse_positions("5"), "5")
        self.assertEqual(audio.parse_positions("0,1,2,3,4,5"), "0,1,2,3,4,5")

    def test_refusals(self):
        for raw in ("6", "-1", "a", "0;1", "0,1,x", ",", "1.5", "0 1"):
            with self.assertRaises(audio.AudioRefused, msg=raw):
                audio.parse_positions(raw)

    def test_hello_and_frame_size(self):
        self.assertEqual(audio.FRAME_BYTES, 3840)                   # 20 ms
        self.assertEqual(audio.FRAME_BYTES % (audio.CHANNELS * audio.SAMPLE_BYTES), 0)
        self.assertEqual(audio.FRAME_BYTES % 256, 0)                # whole writer chunks
        self.assertEqual(audio.hello("0,3"), {
            "ok": True, "type": "hello", "format": "s16le", "rate": 48000, "channels": 2,
            "chunk_bytes": 3840, "positions": [0, 3]})

    def test_gate_is_single_client(self):
        g = audio.Gate()
        self.assertTrue(g.take())
        self.assertFalse(g.take())
        g.release()
        self.assertTrue(g.take())


class StartStreamTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.replies = []

    async def call(self, op, **args):
        self.calls.append((op, args))
        if op == "avb.stream.stop":
            return {"ok": True, "result": {"ok": True}}
        return self.replies.pop(0)

    @staticmethod
    def started(fifo="/run/pibench/avb_pcm.fifo"):
        return {"ok": True, "result": {"ok": True, "running": True, "stream": {"fifo": fifo}}}

    def test_returns_the_cores_pipe(self):
        self.replies = [self.started("/x/p.fifo")]
        self.assertEqual(run(audio.start_stream(self.call, "0,1")), "/x/p.fifo")
        self.assertEqual(self.calls, [("avb.stream.start", {"positions": "0,1"})])

    def test_stale_stream_is_stopped_once_then_restarted(self):
        stale = {"ok": True, "result": {"ok": False, "already_running": True, "error": "busy"}}
        self.replies = [stale, self.started()]
        self.assertEqual(run(audio.start_stream(self.call, "2")), "/run/pibench/avb_pcm.fifo")
        self.assertEqual([c[0] for c in self.calls],
                         ["avb.stream.start", "avb.stream.stop", "avb.stream.start"])
        self.calls.clear()
        self.replies = [stale, stale]
        with self.assertRaises(audio.AudioRefused) as cm:
            run(audio.start_stream(self.call, "2"))
        self.assertEqual(str(cm.exception), "busy")
        self.assertEqual([c[0] for c in self.calls].count("avb.stream.start"), 2)

    def test_core_errors_are_surfaced(self):
        for reply, text in (
                ({"ok": False, "error": "core socket: gone"}, "core socket: gone"),
                ({"ok": True, "result": {"ok": False, "refused": True,
                                         "error": "positions must be within 0..5"}},
                 "positions must be within 0..5"),
                ({"ok": True, "result": {"ok": True, "running": False, "stream": {}}},
                 "core did not start the stream")):
            self.replies = [reply]
            with self.assertRaises(audio.AudioRefused) as cm:
                run(audio.start_stream(self.call, "0,1"))
            self.assertEqual(str(cm.exception), text)
        self.assertNotIn("avb.stream.stop", [c[0] for c in self.calls])


class RelayTests(unittest.TestCase):
    def test_whole_frames_in_order_from_ragged_input(self):
        async def go():
            reader = asyncio.StreamReader()
            data = bytes(i % 251 for i in range(40 * 3 + 7))
            pos = 0
            for size in (1, 4, 34, 2, 39, 41, 6):               # arbitrary read boundaries
                reader.feed_data(data[pos:pos + size])
                pos += size
            reader.feed_eof()
            sent = []

            async def send(b):
                sent.append(b)

            async def alive():
                return True
            why = await audio.relay(reader, send, alive, frame_bytes=40, stall_s=1)
            return data, sent, why
        data, sent, why = run(go())
        self.assertEqual([len(b) for b in sent], [40, 40, 40])     # the 7-byte tail is not sent
        self.assertEqual(b"".join(sent), data[:120])
        self.assertEqual(why, "the PCM pipe closed")

    def test_stall_waits_while_the_child_lives_and_ends_when_it_does_not(self):
        async def go():
            reader = asyncio.StreamReader()
            reader.feed_data(b"x" * 30)                 # less than one frame, then silence
            answers = [True, True, False]
            asked = []
            sent = []

            async def alive():
                asked.append(1)
                if len(asked) == 2:
                    reader.feed_data(b"y" * 10)         # the frame completes after a stall
                return answers[len(asked) - 1]

            async def send(b):
                sent.append(b)
            why = await audio.relay(reader, send, alive, frame_bytes=40, stall_s=0.02)
            return why, len(asked), sent
        why, asked, sent = run(go())
        self.assertEqual(why, "the capture child is no longer running")
        self.assertEqual(asked, 3)
        self.assertEqual(sent, [b"x" * 30 + b"y" * 10])     # the timeout lost no bytes


class PipeTests(unittest.TestCase):
    def test_real_fifo_regroups_writer_chunks(self):
        async def go(path):
            reader, transport = await audio.open_pipe(path)
            try:
                # no writer yet: must be "no data", not EOF
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(reader.readexactly(1), 0.05)
                self.assertFalse(reader.at_eof())
                wr = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
                sent = []

                async def send(b):
                    sent.append(b)
                    if len(sent) == 2:
                        raise ConnectionError("client went away")

                async def alive():
                    return True
                chunks = [bytes([i]) * 256 for i in range(32)]      # 8192 B = 2 frames + 512
                for c in chunks:
                    os.write(wr, c)
                with self.assertRaises(ConnectionError):
                    await audio.relay(reader, send, alive)
                os.close(wr)
                return b"".join(chunks), sent
            finally:
                transport.close()
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d) / "pcm.fifo")
            os.mkfifo(path)
            data, sent = run(go(path))
        self.assertEqual([len(b) for b in sent], [audio.FRAME_BYTES] * 2)
        self.assertEqual(b"".join(sent), data[:2 * audio.FRAME_BYTES])

    def test_not_a_pipe_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "file"
            f.write_bytes(b"")
            for path in (str(f), str(Path(d) / "missing")):
                with self.assertRaises(audio.AudioRefused):
                    run(audio.open_pipe(path))


class FakeWS:
    """The slice of starlette's WebSocket the handler uses."""

    def __init__(self, receive_blocks=True):
        self.accepted = False
        self.json = []
        self.binary = []
        self.closed = None
        self._block = receive_blocks
        self.disconnect = asyncio.Event()

    async def accept(self):
        self.accepted = True

    async def send_json(self, obj):
        self.json.append(obj)

    async def send_bytes(self, b):
        self.binary.append(b)
        if len(self.binary) == 2:
            self.disconnect.set()                   # the client leaves after two frames

    async def close(self, code=1000):
        self.closed = code

    async def receive(self):
        await self.disconnect.wait()
        raise app_mod.WebSocketDisconnect(1001)


@unittest.skipIf(app_mod is None, "fastapi not installed")
class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fifo = str(Path(self.tmp.name) / "pcm.fifo")
        os.mkfifo(self.fifo)
        self.start_reply = {"ok": True, "result": {"ok": True, "running": True,
                                                   "stream": {"fifo": self.fifo}}}

        async def env(op, **args):
            self.calls.append((op, args))
            if op == "avb.stream.start":
                return self.start_reply
            return {"ok": True, "result": {"ok": True, "running": True}}

        self._env, app_mod._core_env = app_mod._core_env, env
        self.addCleanup(lambda: setattr(app_mod, "_core_env", self._env))
        app_mod.audio_gate.release()

    def ops(self):
        return [c[0] for c in self.calls]

    def test_bad_positions_refused_before_the_core_is_asked(self):
        ws = FakeWS()
        run(app_mod.ws_avb_audio(ws, positions="9"))
        self.assertEqual((ws.closed, ws.json[0]["ok"]), (1008, False))
        self.assertIn("0..5", ws.json[0]["error"])
        self.assertEqual(self.calls, [])
        self.assertFalse(app_mod.audio_gate.busy)

    def test_second_client_is_closed_and_does_not_touch_the_first_stream(self):
        self.assertTrue(app_mod.audio_gate.take())
        ws = FakeWS()
        run(app_mod.ws_avb_audio(ws, positions="0,1"))
        self.assertEqual(ws.closed, 1013)
        self.assertIn("already playing", ws.json[0]["error"])
        self.assertEqual(self.calls, [])                    # in particular: no avb.stream.stop
        self.assertTrue(app_mod.audio_gate.busy)            # still the first client's
        app_mod.audio_gate.release()

    def test_frames_flow_then_client_leaves_and_the_stream_is_stopped(self):
        async def go():
            ws = FakeWS()
            task = asyncio.ensure_future(app_mod.ws_avb_audio(ws, positions="1,0"))
            for _ in range(200):                            # until the handler opened the pipe
                await asyncio.sleep(0.005)
                if ws.json:
                    break
            wr = os.open(self.fifo, os.O_WRONLY | os.O_NONBLOCK)
            os.write(wr, bytes(range(256)) * 32)            # 8192 B: two frames and a bit
            await asyncio.wait_for(task, 5)
            os.close(wr)
            return ws
        ws = run(go())
        self.assertEqual(ws.json, [audio.hello("0,1")])
        self.assertEqual([len(b) for b in ws.binary], [3840, 3840])
        self.assertEqual(ws.binary[0][:4], bytes([0, 1, 2, 3]))
        self.assertEqual(self.ops(), ["avb.stream.start", "avb.stream.stop"])
        self.assertEqual(self.calls[0][1], {"positions": "0,1"})
        self.assertIsNone(ws.closed)                        # the client closed, not the server
        self.assertFalse(app_mod.audio_gate.busy)

    def test_core_refusal_reaches_the_client_and_still_cleans_up(self):
        self.start_reply = {"ok": True, "result": {"ok": False, "refused": True,
                                                   "error": "T1 link is down"}}
        ws = FakeWS()
        run(app_mod.ws_avb_audio(ws, positions=""))
        self.assertEqual((ws.closed, ws.json), (1011, [{"ok": False,
                                                        "error": "T1 link is down"}]))
        self.assertEqual(self.ops(), ["avb.stream.start", "avb.stream.stop"])
        self.assertFalse(app_mod.audio_gate.busy)


NODE = shutil.which("node")
RING_JS = r"""
const { PcmRing } = require(process.env.PCM_RING_JS);
const out = {};
const pcm = (frames, v0) => { const a = new Int16Array(frames * 2);
  for (let i = 0; i < frames; i++) { a[2 * i] = v0 + i; a[2 * i + 1] = -(v0 + i); } return a; };
const pull = (ring, n) => { const l = new Float32Array(n), r = new Float32Array(n);
  const k = ring.pull(l, r); return { k, l: Array.from(l, (x) => Math.round(x * 32768)),
                                      r: Array.from(r, (x) => Math.round(x * 32768)) }; };

let ring = new PcmRing({ target: 8, max: 16 });
ring.push(pcm(6, 1));
out.beforeTarget = pull(ring, 4);                 // 6 < 8 buffered: silence, nothing consumed
out.afterBefore = ring.stats();
ring.push(pcm(4, 7));                             // 10 buffered: primed
out.first = pull(ring, 4);
out.second = pull(ring, 8);                       // only 6 left: underrun, zero padded
out.afterUnderrun = ring.stats();
out.third = pull(ring, 4);                        // re-buffering: silence, not a 2nd underrun
out.afterThird = ring.stats();

ring = new PcmRing({ target: 8, max: 16 });
ring.push(pcm(16, 100));                          // exactly max: kept
out.atMax = ring.stats();
ring.push(pcm(4, 200));                           // 20 > 16: oldest dropped down to target
out.afterOverrun = ring.stats();
out.overrunAudio = pull(ring, 8);                 // newest 8 frames: 112..115 then 200..203

ring = new PcmRing({ target: 8, max: 16 });
ring.push(pcm(4, 1));
ring.push(pcm(40, 500));                          // one push larger than max
out.hugePush = ring.stats();
out.hugeAudio = pull(ring, 8);                    // the newest 8 frames of it: 532..539

ring = new PcmRing({ target: 8, max: 16 });       // long run: the fill never passes max
let worst = 0, v = 0;
for (let i = 0; i < 5000; i++) {
  ring.push(pcm(5, v)); v += 5;
  if (i % 3 === 0) pull(ring, 4);                 // output slower than input
  worst = Math.max(worst, ring.stats().buffered);
}
out.worst = worst;
out.longRun = ring.stats();
out.defaults = (({ target, max }) => ({ target, max }))(new PcmRing());
console.log(JSON.stringify(out));
"""


@unittest.skipIf(NODE is None, "node not installed")
class RingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = subprocess.run([NODE, "-e", RING_JS], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "PCM_RING_JS": str(STATIC / "pcm-ring.js")})
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.o = json.loads(p.stdout)

    def test_playback_waits_for_the_target_fill(self):
        o = self.o
        self.assertEqual(o["beforeTarget"], {"k": 0, "l": [0] * 4, "r": [0] * 4})
        self.assertEqual((o["afterBefore"]["buffered"], o["afterBefore"]["underruns"]), (6, 0))
        self.assertEqual(o["first"], {"k": 4, "l": [1, 2, 3, 4], "r": [-1, -2, -3, -4]})

    def test_underrun_pads_with_silence_counts_once_and_rebuffers(self):
        o = self.o
        self.assertEqual(o["second"]["k"], 6)
        self.assertEqual(o["second"]["l"], [5, 6, 7, 8, 9, 10, 0, 0])
        self.assertEqual(o["second"]["r"], [-5, -6, -7, -8, -9, -10, 0, 0])
        self.assertEqual((o["afterUnderrun"]["underruns"], o["afterUnderrun"]["primed"]),
                         (1, False))
        self.assertEqual(o["third"]["k"], 0)
        self.assertEqual(o["afterThird"]["underruns"], 1)

    def test_fill_is_bounded_by_dropping_the_oldest_audio(self):
        o = self.o
        self.assertEqual((o["atMax"]["buffered"], o["atMax"]["overruns"]), (16, 0))
        a = o["afterOverrun"]
        self.assertEqual((a["buffered"], a["overruns"], a["droppedFrames"]), (8, 1, 12))
        self.assertEqual(o["overrunAudio"]["l"], [112, 113, 114, 115, 200, 201, 202, 203])
        h = o["hugePush"]
        self.assertEqual((h["buffered"], h["overruns"], h["droppedFrames"]), (8, 1, 36))
        self.assertEqual(o["hugeAudio"]["l"], list(range(532, 540)))

    def test_long_run_with_a_slow_output_never_exceeds_max(self):
        o = self.o
        self.assertLessEqual(o["worst"], 16)
        self.assertGreater(o["longRun"]["overruns"], 0)
        lr = o["longRun"]
        self.assertEqual(lr["pushedFrames"],
                         lr["playedFrames"] + lr["droppedFrames"] + lr["buffered"])

    def test_defaults_are_150_ms_start_500_ms_cap(self):
        self.assertEqual(self.o["defaults"], {"target": 7200, "max": 24000})


if __name__ == "__main__":
    unittest.main()
