"""State relay for /ws/state: core "state" subscription -> projected, throttled browser messages.

Stdlib only (no FastAPI import) so it is testable without the web venv; app.py wires it to the
WebSocket. Three concerns live here:

  * PROJECTION -- a core state snapshot carries every key (including the decoder's signal
    catalogue, published ~2x/s); the page only needs STATE_KEYS. Everything else is dropped
    before it reaches the browser.
  * COALESCING + THROTTLE -- the core stream is drained continuously (so the core-side queue
    never backs up), but only the LATEST projection is kept; the sender forwards it at most once
    per MIN_INTERVAL_S (~6.7 Hz). Intermediate snapshots are superseded, never queued.
  * DEDUP -- a snapshot whose projection is unchanged (the usual case: a decoder tick) is not
    re-sent at all.
"""
from __future__ import annotations

import asyncio
import contextlib
from typing import Any, AsyncIterator, Awaitable, Callable

STATE_KEYS = ("cal_write", "can", "radio")
MIN_INTERVAL_S = 0.15
MAX_CLIENTS = 8


def project(snapshot: Any, keys: tuple[str, ...] = STATE_KEYS) -> dict:
    """Keep only `keys` from a state snapshot (missing keys come through as None)."""
    snap = snapshot if isinstance(snapshot, dict) else {}
    return {k: snap.get(k) for k in keys}


async def relay(events: AsyncIterator[dict], send: Callable[[dict], Awaitable[None]], *,
                keys: tuple[str, ...] = STATE_KEYS,
                min_interval: float = MIN_INTERVAL_S) -> str:
    """Pump `events` (Core.subscribe's iterator) into `send` until the core stream ends.

    Returns a reason string when the CORE side ends (the caller closes the WebSocket so the
    browser falls back to polling and reconnects). An exception from `send` (the browser went
    away) propagates. Cancellation propagates."""
    latest: dict[str, Any] = {"msg": None}
    fresh = asyncio.Event()
    ended = asyncio.Event()

    async def read() -> None:
        try:
            async for ev in events:
                if ev.get("event") != "state":
                    continue
                latest["msg"] = {"type": "state", "state": project(ev.get("state"), keys)}
                fresh.set()
        finally:
            ended.set()
            fresh.set()

    async def write() -> None:
        last_sent = None
        while True:
            await fresh.wait()
            fresh.clear()
            msg = latest["msg"]
            if msg is not None and msg != last_sent:
                await send(msg)
                last_sent = msg
            if ended.is_set():
                return
            await asyncio.sleep(min_interval)

    reader = asyncio.ensure_future(read())
    writer = asyncio.ensure_future(write())
    try:
        done, _ = await asyncio.wait([reader, writer], return_when=asyncio.FIRST_COMPLETED)
        if writer in done:
            writer.result()                   # re-raise a send failure (client gone)
            return "core closed the state stream"
        reader.result()                       # re-raise a reader failure, if any
        # Core ended: let the writer flush the final projection, bounded.
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(writer), timeout=max(1.0, min_interval * 4))
        return "core closed the state stream"
    finally:
        for t in (reader, writer):
            t.cancel()
        await asyncio.gather(reader, writer, return_exceptions=True)
