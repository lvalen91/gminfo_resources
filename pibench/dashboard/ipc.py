"""Async NDJSON client for the core daemon's unix socket (stdlib only).

Wire protocol (pibench/core/ipc.py): one JSON request line {"id", "op", **args}; one JSON reply
line {"id", "ok": true, "result": ...} or {"id", "ok": false, "error": "..."}.

Subscription (Core.subscribe): {"id", "op": "subscribe", "topics": [...]} -> one ack line
{"id", "ok": true, "result": {"subscribed": [...]}} -> then a one-way stream of
{"event": "state"|"can", "<topic>": ...} lines until either side closes.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
from typing import AsyncIterator

DEFAULT_SOCKET = os.environ.get("PIBENCH_SOCKET", "/run/pibench/core.sock")
DEFAULT_TIMEOUT_S = 15.0
STREAM_LIMIT = 1 << 24   # a state snapshot carries the decoder catalogue; lines can be large


class CoreUnavailable(RuntimeError):
    """The socket could not be reached or closed without a reply."""


class CoreTimeout(RuntimeError):
    """The core accepted the request but did not reply within the client timeout. The op may
    still be running (or have completed) inside the core."""


class Core:
    def __init__(self, path: str = DEFAULT_SOCKET) -> None:
        self.path = path

    async def call(self, op: str, timeout: float = DEFAULT_TIMEOUT_S, **args) -> dict:
        try:
            reader, writer = await asyncio.open_unix_connection(self.path, limit=1 << 24)
        except OSError as e:
            raise CoreUnavailable(f"core socket {self.path}: {e}") from e
        try:
            writer.write((json.dumps({"id": 1, "op": op, **args}) + "\n").encode())
            await writer.drain()
            try:
                line = await asyncio.wait_for(reader.readline(), timeout=timeout)
            except asyncio.TimeoutError as e:
                raise CoreTimeout(f"{op}: no reply from the core within {timeout:g}s "
                                  "(the op may still be running in the core)") from e
            if not line:
                raise CoreUnavailable("core closed the connection")
            return json.loads(line)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    @contextlib.asynccontextmanager
    async def subscribe(self, topics: list[str],
                        ack_timeout: float = DEFAULT_TIMEOUT_S) -> AsyncIterator["Events"]:
        """Open a dedicated subscription connection; yield an async iterator of event dicts.

        An async CONTEXT MANAGER (not a bare async generator) so the core-side connection -- and
        with it the core's subscriber queue -- is closed as soon as the `async with` block exits,
        however it exits (normal end, exception, cancellation, or the caller breaking out of the
        iteration). The ack line is consumed here and never yielded. Raises CoreUnavailable if the
        socket cannot be reached or the core does not ack. Iteration ends (StopAsyncIteration)
        when the core closes the stream (restart / shutdown)."""
        try:
            reader, writer = await asyncio.open_unix_connection(self.path, limit=STREAM_LIMIT)
        except OSError as e:
            raise CoreUnavailable(f"core socket {self.path}: {e}") from e
        try:
            writer.write((json.dumps({"id": 1, "op": "subscribe", "topics": list(topics)})
                          + "\n").encode())
            await writer.drain()
            try:
                ack = await asyncio.wait_for(reader.readline(), timeout=ack_timeout)
            except asyncio.TimeoutError as e:
                raise CoreUnavailable(f"subscribe: no ack within {ack_timeout:g}s") from e
            if not ack:
                raise CoreUnavailable("core closed the connection before acking subscribe")
            try:
                env = json.loads(ack)
            except ValueError as e:
                raise CoreUnavailable(f"subscribe: unparsable ack: {e}") from e
            if not (isinstance(env, dict) and env.get("ok")):
                raise CoreUnavailable(f"subscribe refused: {(env or {}).get('error')}")
            yield Events(reader)
        except (ConnectionResetError, BrokenPipeError) as e:
            raise CoreUnavailable(f"core subscription dropped: {e}") from e
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


class Events:
    """Async iterator over one subscription's event lines (parsed JSON objects). Ends when the
    core closes the stream. A line that is not a JSON object, or one longer than STREAM_LIMIT
    (readline raises ValueError and discards it), is skipped rather than ending the stream."""

    def __init__(self, reader: asyncio.StreamReader) -> None:
        self._reader = reader

    def __aiter__(self) -> "Events":
        return self

    async def __anext__(self) -> dict:
        while True:
            try:
                line = await self._reader.readline()
            except ValueError:            # LimitOverrunError surfaces as ValueError here
                continue
            except (ConnectionResetError, BrokenPipeError):
                raise StopAsyncIteration
            if not line:
                raise StopAsyncIteration
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if isinstance(ev, dict):
                return ev
