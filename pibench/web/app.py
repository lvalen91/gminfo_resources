"""Thin FastAPI client of the core daemon. Relays status/CAN; owns no hardware.

Endpoints (phase 1):
  GET  /healthz            -> liveness of THIS web process (never touches the core)
  GET  /api/status         -> the core's full status (state + can stats + resources)
  GET  /api/resources      -> the owned-vs-coordinated resource table
  POST /api/can/cosend     -> {id, data, ext?} co-send one frame via the core's co-send lane
  WS   /ws/can             -> live CAN frame stream (subscribes to the core's fan-out)

Run: python -m pibench.web  (or uvicorn pibench.web.app:app). Requires fastapi + uvicorn.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .ipc_client import CoreClient, CoreUnavailable

client = CoreClient()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Nothing to own here; the core holds all hardware/state. Lifespan kept for 3.15/FastAPI
    # (on_event is deprecated). A failed core is reported per-request, not at startup.
    yield


app = FastAPI(title="pibench web (core client)", lifespan=lifespan)


@app.get("/healthz")
async def healthz():
    return {"ok": True, "role": "web-client"}


@app.get("/api/status")
async def api_status():
    try:
        r = await client.request("status")
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})
    return r


@app.get("/api/resources")
async def api_resources():
    try:
        return await client.request("resources")
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


class CoSend(BaseModel):
    id: str
    data: str = ""
    ext: bool = False


@app.post("/api/can/cosend")
async def api_cosend(body: CoSend):
    try:
        return await client.request("can.cosend", id=body.id, data=body.data, ext=body.ext)
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


@app.websocket("/ws/can")
async def ws_can(ws: WebSocket):
    await ws.accept()
    try:
        async for event in client.subscribe(["can"]):
            if event.get("event") == "can":
                await ws.send_json(event["can"])
    except (WebSocketDisconnect, CoreUnavailable):
        return
    except Exception:
        with_close = getattr(ws, "close", None)
        if with_close:
            try:
                await ws.close()
            except Exception:
                pass
