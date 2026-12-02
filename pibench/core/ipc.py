"""Unix-domain-socket IPC for the core daemon: newline-delimited JSON.

Two shapes on one connection:
  * request/response -- client writes {"id":N,"op":"...",...}, server writes
    {"id":N,"ok":true,"result":...} or {"id":N,"ok":false,"error":"..."} (one line each).
  * event subscription -- client writes {"op":"subscribe","topics":["state","can"]}; after an
    ack line the connection becomes a one-way stream of {"event":"state"|"can",...} lines
    (the can RX fan-out and state-store changes). Used by the web /ws/can and status views.

The socket lives under /run (default /run/pibench/core.sock). stdlib asyncio only.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Awaitable, Callable


class IpcServer:
    def __init__(self, path: str | Path, dispatch: Callable[[str, dict], Awaitable[dict]],
                 *, manager=None, state=None, mode: int = 0o660) -> None:
        self.path = str(path)
        self.dispatch = dispatch
        self.manager = manager
        self.state = state
        self.mode = mode
        self._server: asyncio.AbstractServer | None = None
        self._clients: set[asyncio.Task] = set()   # live connection handlers

    async def start(self) -> None:
        sock_dir = Path(self.path).parent
        with contextlib.suppress(FileExistsError):
            # 0700: only matters when WE create it (dev modes); under systemd the
            # RuntimeDirectory already exists with its own mode.
            sock_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.path)   # clear a stale socket from a previous run
        self._server = await asyncio.start_unix_server(self._handle, path=self.path)
        with contextlib.suppress(OSError):
            os.chmod(self.path, self.mode)

    async def close(self, timeout: float = 2.0) -> None:
        """Stop serving WITHOUT waiting on clients. Server.wait_closed() blocks until every
        connection is gone (3.12+), so an attached subscriber -- the web relay, a `ctl watch`,
        even an idle connection -- would otherwise hold the daemon in shutdown until systemd
        SIGABRTs it and can0 is never released (bench-observed). Clients are dropped: cancel
        their handlers, then wait a bounded time."""
        if self._server is not None:
            self._server.close()                     # stop accepting
            for t in list(self._clients):
                t.cancel()
            if self._clients:
                await asyncio.wait(list(self._clients), timeout=timeout)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), timeout=timeout)
            self._server = None
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.path)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._clients.add(task)
        try:
            while True:
                line = await reader.readline()
                if not line:
                    return
                try:
                    req = json.loads(line)
                    if not isinstance(req, dict):
                        raise ValueError("request must be a JSON object")
                except ValueError as e:
                    await self._write(writer, {"ok": False, "error": f"bad request: {e}"})
                    continue
                op = req.get("op")
                if op == "subscribe":
                    await self._stream(reader, writer, set(req.get("topics") or ["state", "can"]),
                                       req.get("id"))
                    return
                try:
                    result = await self.dispatch(op, req)
                    resp = {"id": req.get("id"), "ok": True, "result": result}
                except Exception as e:  # surface any handler error to the client, never crash
                    resp = {"id": req.get("id"), "ok": False, "error": f"{type(e).__name__}: {e}"}
                await self._write(writer, resp)
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            return
        except asyncio.CancelledError:
            return                      # daemon shutting down: drop the client quietly
        finally:
            if task is not None:
                self._clients.discard(task)
            with contextlib.suppress(Exception):
                writer.close()

    async def _stream(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                      topics: set[str], rid) -> None:
        await self._write(writer, {"id": rid, "ok": True, "result": {"subscribed": sorted(topics)}})
        can_q = self.manager.subscribe() if ("can" in topics and self.manager) else None
        state_q = self.state.subscribe() if ("state" in topics and self.state) else None
        queues = [(t, q) for t, q in (("can", can_q), ("state", state_q)) if q is not None]
        # One long-lived getter per topic (re-armed only after it yields, so no item is ever
        # dropped by cancelling a get() that already took it) + an EOF watcher: a subscriber that
        # goes away ends the stream at once instead of leaking its queues until the next write.
        pending: dict[asyncio.Future, str] = {asyncio.ensure_future(q.get()): t for t, q in queues}
        gone = asyncio.ensure_future(reader.read())    # resolves on client EOF / reset
        try:
            while pending:
                done, _ = await asyncio.wait([*pending, gone], return_when=asyncio.FIRST_COMPLETED)
                if gone in done or writer.is_closing():
                    return
                for fut in done:
                    topic = pending.pop(fut)
                    await self._write(writer, {"event": topic, topic: fut.result()})
                    q = can_q if topic == "can" else state_q
                    pending[asyncio.ensure_future(q.get())] = topic
        except (ConnectionResetError, BrokenPipeError):
            return
        finally:
            for fut in (*pending, gone):
                fut.cancel()
            if can_q is not None:
                self.manager.unsubscribe(can_q)
            if state_q is not None:
                self.state.unsubscribe(state_q)

    @staticmethod
    async def _write(writer: asyncio.StreamWriter, obj: dict) -> None:
        writer.write((json.dumps(obj) + "\n").encode())
        with contextlib.suppress(ConnectionResetError, BrokenPipeError):
            await writer.drain()
