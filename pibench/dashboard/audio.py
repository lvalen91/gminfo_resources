"""Browser audio relay: the core's avb.stream named pipe -> one WebSocket client. stdlib only.

The core's `avb.stream.start` runs tools/bench/avb_listen.py with --no-play --pcm-fifo: the
script captures csm_amp on the T1 VLAN, downmixes the selected positions to stereo and writes
S16_LE 48 kHz PCM into a named pipe (256-byte chunks, dropped at the writer when the pipe is
full). This module reads that pipe and regroups the bytes into fixed-size WebSocket frames. It
opens no network socket and never writes to the pipe.

WebSocket /ws/avb/audio?positions=0,1 (pibench/dashboard/app.py):
  text   first frame {"ok": true, "type": "hello", "format": "s16le", "rate": 48000,
         "channels": 2, "chunk_bytes": 3840, "positions": [0, 1]};
         {"ok": false, "error": "..."} before a close the server initiates
  binary FRAME_BYTES of interleaved L/R S16_LE (20 ms), always whole frames
One client at a time (the pipe has one reader); a second connection gets the error frame and
close code 1013.
"""
from __future__ import annotations

import asyncio
import os
import stat

RATE = 48000
CHANNELS = 2
SAMPLE_BYTES = 2
POSITIONS = 6                    # csm_amp positions (avb.py LISTEN_CHANNELS)
DEFAULT_POSITIONS = "0,1"
FRAME_MS = 20
FRAME_BYTES = RATE * FRAME_MS // 1000 * CHANNELS * SAMPLE_BYTES     # 3840
STALL_S = 3.0                    # no full frame for this long -> ask whether the child lives
START_ATTEMPTS = 2               # a stale stream (earlier dashboard run) is stopped once


class AudioRefused(ValueError):
    """The request cannot be served; the message goes to the client."""


def parse_positions(raw) -> str:
    """'0, 1,3' -> '0,1,3' (sorted, unique, 0-based, within the stream's positions). Empty ->
    the default stereo pair. Same rule the core applies in avb._plan_listen."""
    if raw is None or str(raw).strip() == "":
        return DEFAULT_POSITIONS
    try:
        pos = sorted({int(p.strip(), 10) for p in str(raw).split(",") if p.strip() != ""})
    except ValueError:
        raise AudioRefused(f"positions must be a comma list of 0-based integers, got "
                           f"{str(raw)[:40]!r}") from None
    if not pos or pos[0] < 0 or pos[-1] >= POSITIONS:
        raise AudioRefused(f"positions must be within 0..{POSITIONS - 1} (0-based)")
    return ",".join(str(p) for p in pos)


def hello(positions: str) -> dict:
    return {"ok": True, "type": "hello", "format": "s16le", "rate": RATE, "channels": CHANNELS,
            "chunk_bytes": FRAME_BYTES, "positions": [int(p) for p in positions.split(",")]}


class Gate:
    """One audio client at a time."""

    def __init__(self) -> None:
        self.busy = False

    def take(self) -> bool:
        if self.busy:
            return False
        self.busy = True
        return True

    def release(self) -> None:
        self.busy = False


async def start_stream(call, positions: str) -> str:
    """Start the core's PCM stream -> the pipe path. `call(op, **args)` returns the core's
    envelope. A stream left running by an earlier dashboard process is stopped and started
    again with these positions. Raises AudioRefused with the core's reason."""
    err = "core did not start the stream"
    for _ in range(START_ATTEMPTS):
        env = await call("avb.stream.start", positions=positions)
        res = env.get("result") if isinstance(env, dict) else None
        if not isinstance(env, dict) or not env.get("ok") or not isinstance(res, dict):
            raise AudioRefused((env.get("error") if isinstance(env, dict) else None) or err)
        fifo = (res.get("stream") or {}).get("fifo")
        if res.get("ok") and res.get("running") and fifo:
            return fifo
        err = res.get("error") or err
        if not res.get("already_running"):
            break
        await call("avb.stream.stop")
    raise AudioRefused(err)


async def open_pipe(path: str, limit: int = 2 * FRAME_BYTES):
    """Open the named pipe for reading -> (StreamReader, transport). O_RDWR so the open never
    blocks and a writer that has not opened yet (or reopens) is not seen as EOF (Linux FIFO
    semantics); this process never writes to it. The small reader limit keeps the bytes
    buffered here to a few frames: when the WebSocket is slow the pipe fills and the writer
    drops chunks instead of latency growing."""
    if not os.path.exists(path) or not stat.S_ISFIFO(os.stat(path).st_mode):
        raise AudioRefused(f"{path} is not a named pipe")
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=limit)
        transport, _ = await loop.connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), os.fdopen(fd, "rb", buffering=0))
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    return reader, transport


async def relay(reader, send, alive, frame_bytes: int = FRAME_BYTES,
                stall_s: float = STALL_S) -> str:
    """Pipe -> client until one side ends. Sends only whole `frame_bytes` frames, whatever
    sizes the pipe delivers, so a frame always starts on an L sample. When no full frame
    arrives for `stall_s`, `await alive()` says whether the capture child still runs (the
    radio simply not streaming is not an error). -> the reason it ended."""
    while True:
        try:
            # readexactly consumes nothing until frame_bytes are buffered: safe to time out
            data = await asyncio.wait_for(reader.readexactly(frame_bytes), stall_s)
        except asyncio.TimeoutError:
            if await alive():
                continue
            return "the capture child is no longer running"
        except asyncio.IncompleteReadError:
            return "the PCM pipe closed"
        await send(data)
