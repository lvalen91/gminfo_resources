"""Async NDJSON client for the core daemon's unix socket. stdlib only (importable without fastapi)."""
from __future__ import annotations

import asyncio
import json
import os
from typing import AsyncIterator

DEFAULT_SOCKET = os.environ.get("PIBENCH_SOCKET", "/run/pibench/core.sock")


class CoreUnavailable(RuntimeError):
    pass


class CoreClient:
    def __init__(self, path: str = DEFAULT_SOCKET) -> None:
        self.path = path

    async def request(self, op: str, *, timeout: float = 10.0, **args) -> dict:
        try:
            reader, writer = await asyncio.open_unix_connection(self.path)
        except OSError as e:
            raise CoreUnavailable(f"core socket {self.path}: {e}") from e
        try:
            writer.write((json.dumps({"id": 1, "op": op, **args}) + "\n").encode())
            await writer.drain()
            line = await asyncio.wait_for(reader.readline(), timeout=timeout)
            if not line:
                raise CoreUnavailable("core closed the connection")
            return json.loads(line)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def subscribe(self, topics: list[str]) -> AsyncIterator[dict]:
        """Yield event dicts ({"event": "...", ...}) until the connection ends."""
        try:
            reader, writer = await asyncio.open_unix_connection(self.path)
        except OSError as e:
            raise CoreUnavailable(f"core socket {self.path}: {e}") from e
        try:
            writer.write((json.dumps({"op": "subscribe", "topics": topics}) + "\n").encode())
            await writer.drain()
            await reader.readline()  # ack line
            while True:
                line = await reader.readline()
                if not line:
                    return
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
