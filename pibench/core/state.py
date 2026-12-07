"""Small observable state store: the one place the daemon's managers publish bench state into,
replacing the old flag files (/var/lib/pibench/startup-once) and the "is the radio awake?" and
"keepalive expected but inactive?" guessing in the old dashboard's /api/status.

Deliberately tiny: a flat dict + change notification to subscriber queues. Not an actor
framework. Managers call set()/update(); clients snapshot() or subscribe() for a live stream.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any


class StateStore:
    def __init__(self) -> None:
        self._data: dict[str, Any] = {
            "started_at": time.time(),
            "can": {"owner": None, "up": False, "lease": None, "keepalive": "unknown"},
            "radio": {"power": "unknown", "elk_active": False},
        }
        self._subs: set[asyncio.Queue] = set()
        self._rev = 0

    def snapshot(self) -> dict:
        # shallow copy is enough: callers treat it as read-only and we only ever replace values
        snap = dict(self._data)
        snap["rev"] = self._rev
        return snap

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self._publish()

    def update(self, key: str, **fields: Any) -> None:
        """Merge fields into a nested dict value (e.g. update('can', up=True))."""
        cur = self._data.get(key)
        merged = dict(cur) if isinstance(cur, dict) else {}
        merged.update(fields)
        self._data[key] = merged
        self._publish()

    def _publish(self) -> None:
        self._rev += 1
        snap = self.snapshot()
        for q in list(self._subs):
            try:
                q.put_nowait(snap)
            except asyncio.QueueFull:
                # Snapshots are full state, so latest-wins is correct: drop the OLDEST queued
                # snapshot (not this newest one) so a slow subscriber still ends up current rather
                # than stuck showing a stale intermediate state until some unrelated key changes.
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()
                with contextlib.suppress(asyncio.QueueFull):
                    q.put_nowait(snap)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        q.put_nowait(self.snapshot())  # seed with the current state
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)
