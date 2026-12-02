"""Thin FastAPI client of the core daemon. Relays status/CAN; owns no hardware.

Endpoints (phase 1):
  GET  /healthz            -> liveness of THIS web process (never touches the core)
  GET  /api/status         -> the core's full status (state + can stats + resources)
  GET  /api/resources      -> the owned-vs-coordinated resource table
  GET  /api/decode         -> decoded named signals + per-signal provenance (DBC subscriber)
  POST /api/radio/wake     -> {duration?, flush?} start the explicit wake window (GET = its status)
  GET  /api/lifecycle                      -> idle/energized, summary, restart flag, auto-restore
  POST /api/lifecycle/energize|deenergize  -> explicit: wake-if-needed + keepalive / back to idle
  POST /api/lifecycle/ack                  -> acknowledge the flagged restart(s)
  GET/POST /api/lifecycle/auto-restore     -> opt-in restore-after-restart (default OFF)
  GET  /api/vehicle/doors, POST /api/vehicle/door -> verified 0x4DA door send (energized only)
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


# ----- lifecycle: idle <-> energized, restart visibility, opt-in auto-restore ---------------
async def _core(op: str, **args):
    try:
        return await client.request(op, **args)
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})


@app.get("/api/lifecycle")
async def api_lifecycle():
    """State (idle / energizing / energized), the one-line summary, daemon uptime / restarts and
    the unacknowledged-restart flag, auto-restore setting. Read-only."""
    return await _core("lifecycle.status")


class Energize(BaseModel):
    wake: bool = True               # false = just start the keepalive
    duration: float | None = None   # wake-window cap in seconds (core default 40)


@app.post("/api/lifecycle/energize")
async def api_energize(body: Energize):
    """EXPLICIT: wake the radio if it is not responding, then start the keepalive. Returns at
    once when a wake may be needed; poll GET /api/lifecycle."""
    args: dict = {"wake": body.wake}
    if body.duration is not None:
        args["duration"] = body.duration
    return await _core("energize", **args)


@app.post("/api/lifecycle/deenergize")
async def api_deenergize():
    """EXPLICIT: stop the power-mode repeat and the keepalive -> idle; the radio may sleep."""
    return await _core("deenergize")


@app.post("/api/lifecycle/ack")
async def api_lifecycle_ack():
    """Acknowledge the restart(s) flagged in the status summary."""
    return await _core("lifecycle.ack")


class AutoRestore(BaseModel):
    enabled: bool


@app.get("/api/lifecycle/auto-restore")
async def api_autorestore_status():
    return await _core("autorestore.status")


@app.post("/api/lifecycle/auto-restore")
async def api_autorestore_set(body: AutoRestore):
    """Opt in/out of re-applying the saved setup after a restart (default OFF). Turning it off
    also drops the saved setup."""
    return await _core("autorestore.enable" if body.enabled else "autorestore.disable")


@app.delete("/api/lifecycle/auto-restore/saved")
async def api_autorestore_clear():
    return await _core("autorestore.clear")


# ----- driver door (CAN 0x4DA): verified, one-shot, energized only -------------------------
@app.get("/api/vehicle/doors")
async def api_doors():
    return await _core("door.states")


class DoorSend(BaseModel):
    state: str                      # "open" | "closed"


@app.post("/api/vehicle/door")
async def api_door_send(body: DoorSend):
    return await _core("door.send", state=body.state)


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
