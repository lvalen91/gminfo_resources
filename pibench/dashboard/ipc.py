"""Async NDJSON client for the core daemon's unix socket (stdlib only).

Wire protocol (pibench/core/ipc.py): one JSON request line {"id", "op", **args}; one JSON reply
line {"id", "ok": true, "result": ...} or {"id", "ok": false, "error": "..."}.
"""
from __future__ import annotations

import asyncio
import json
import os

DEFAULT_SOCKET = os.environ.get("PIBENCH_SOCKET", "/run/pibench/core.sock")
DEFAULT_TIMEOUT_S = 15.0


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
