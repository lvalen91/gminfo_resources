"""Thin FastAPI client of the core daemon. Relays status/CAN; owns no hardware.

Endpoints (phase 1):
  GET  /healthz            -> liveness of THIS web process (never touches the core)
  GET  /api/status         -> the core's full status (state + can stats + resources)
  GET  /api/resources      -> the owned-vs-coordinated resource table
  GET  /api/decode         -> decoded named signals + per-signal provenance (DBC subscriber)
  POST /api/radio/wake     -> {duration?, flush?} start the explicit wake window (GET = its status)
  GET  /api/vehicle/power-modes            -> engine power-mode catalog (verified flag + evidence)
  POST /api/vehicle/power-mode/repeat      -> {mode, period?} repeat a VERIFIED mode's 0x284 frame
  POST /api/vehicle/power-mode/repeat/stop -> stop it (GET .../repeat = current state)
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


@app.get("/api/decode")
async def api_decode():
    """Decoded named signals + per-signal provenance (the core's read-only DBC subscriber)."""
    try:
        return await client.request("decode.snapshot")
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


class Wake(BaseModel):
    duration: float = 40.0      # the CAP; the window ends early once the radio answers
    hold_after: float | None = None   # seconds of cycle kept up after detection (core default 3)
    flush: bool = True


@app.post("/api/radio/wake")
async def api_radio_wake(body: Wake):
    """EXPLICIT wake: the core takes the TX lease, flushes the adapter, replays the captured
    harness cycle until the radio answers (capped at `duration` s), then hands back to the
    keepalive. Returns at once; poll GET for the result."""
    args = {"duration": body.duration, "flush": body.flush}
    if body.hold_after is not None:
        args["hold_after"] = body.hold_after
    try:
        return await client.request("radio.wake", **args)
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


@app.get("/api/radio/wake")
async def api_radio_wake_status():
    try:
        return await client.request("radio.wake.status")
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


# ----- engine power mode (CAN 0x284): verified frames only; the core refuses the rest -----
@app.get("/api/vehicle/power-modes")
async def api_power_modes():
    """Every known engine power mode with its verified flag, frame and evidence (or the reason
    it cannot be transmitted). Read-only."""
    try:
        return await client.request("power.modes")
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


class PowerRepeat(BaseModel):
    mode: str
    period: float | None = None     # seconds between re-asserts (core default 5, range 1..3600)


@app.get("/api/vehicle/power-mode/repeat")
async def api_power_repeat_status():
    try:
        return await client.request("power.repeat.status")
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


@app.post("/api/vehicle/power-mode/repeat")
async def api_power_repeat_start(body: PowerRepeat):
    """EXPLICIT: start (or replace) the repeat of one VERIFIED power mode on the co-send lane,
    alongside the keepalive. An unverified or unknown mode comes back refused, nothing sent."""
    args = {"mode": body.mode}
    if body.period is not None:
        args["period"] = body.period
    try:
        return await client.request("power.repeat.start", **args)
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


@app.post("/api/vehicle/power-mode/repeat/stop")
async def api_power_repeat_stop():
    try:
        return await client.request("power.repeat.stop")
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
