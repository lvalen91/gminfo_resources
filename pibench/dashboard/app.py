"""pibench dashboard: FastAPI app + static frontend over the core daemon's IPC. Owns no hardware.

Every /api endpoint is one core op; the reply is the core's own envelope
({"id", "ok", "result"} / {"id", "ok": false, "error"}) returned unchanged. Core unreachable ->
503 {"ok": false, "error"}; core did not answer in the per-op timeout -> 504 (the op may still be
running in the core). Destructive ops forward confirm=true ONLY when the request body carries
"confirm": true; the core refuses them otherwise ("requires": "confirm", nothing sent).

  GET  /healthz                                   this process only
  GET  /api/status | /api/resources | /api/decode
  GET  /api/lifecycle; POST /api/lifecycle/energize|deenergize|ack
  GET/POST /api/lifecycle/auto-restore; DELETE /api/lifecycle/auto-restore/saved
  GET/POST /api/radio/wake
  GET  /api/power/modes; GET/POST /api/power/repeat; POST /api/power/repeat/stop
  GET  /api/doors; POST /api/door
  POST /api/can/cosend
  GET  /api/time; POST /api/time/set; POST /api/time/stop
  GET  /api/buttons; POST /api/buttons/{name}/press; POST /api/buttons/mute/hold-reset   (D)
  POST /api/cal/upload (multipart); GET /api/cal/uploads; DELETE /api/cal/uploads/{id}
  POST /api/cal/preview|test|verify; POST /api/cal/write (D); POST /api/cal/erase (D)
       cal/write also takes prepare=true (energize-if-needed + wait for the radio, core-side) and
       token=<cal.preview digest> (a confirm bound to exactly what was previewed)
  WS   /ws/state                                  core "state" topic, projected to cal_write /
                                                  can / radio, coalesced to <= ~6.7 Hz
                                                  (staterelay.py); closes 1011/1012 when the core
                                                  is unreachable or restarts, 1013 over the tab cap
  GET  /api/elk/probe; POST /api/elk/check; POST /api/elk/enter (D)
  POST /api/ecu/reset (D); POST /api/factory-reset/test; POST /api/factory-reset (D, irreversible)
  GET  /api/adb/devices; POST /api/adb/tcp-enable
  GET  /api/t1/status; POST /api/t1/vlan/up|down
  POST /api/t1/capture/start|stop; GET /api/t1/captures; GET /api/t1/captures/{id}/download
  GET  /api/t1/capture-files; GET /api/t1/capture-files/{name}
  GET  /api/avb/streams; POST /api/avb/analyze|snapshot
  GET  /api/avb/listen; POST /api/avb/listen/start|stop
  GET  /api/avb/stream                            status of the browser-audio capture child
  WS   /ws/avb/audio?positions=0,1                live csm_amp as S16_LE 48 kHz stereo (audio.py)
  GET  /api/uart/status; GET /api/uart/tail?n=&since=
  GET  /api/plug; POST /api/plug/on; POST /api/plug/off|toggle|cycle (D)
  (D) = destructive, core-gated on confirm=true (cal/write: or a matching preview token).
"""
from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

from fastapi import FastAPI, File, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from . import audio, files, staterelay
from .ipc import Core, CoreTimeout, CoreUnavailable

core = Core()
app = FastAPI(title="pibench dashboard")
STATIC = Path(__file__).with_name("static")

BUTTONS = ("mute", "volume_down", "volume_up", "favorites_down", "favorites_up", "push_to_talk")

# Client-side reply timeouts (s). The core enforces its own subprocess timeouts; these only need
# to exceed them so a long op's real result reaches the browser (calibration.py WRITE_TIMEOUT_S
# 300, VERIFY 120, TEST 60, ERASE 60, FACTORY_RESET 120, plus the VIP-reset recovery after some).
T_DEFAULT = 15.0
T_LONG = {
    "energize": 60.0, "button.mute.hold.reset": 240.0,
    "cal.preview": 60.0, "cal.test": 90.0, "cal.verify": 180.0,
    # cal.write: WRITE_TIMEOUT_S 300 + recovery, plus (prepare=true) a full energize/wake and
    # the core's 30 s wait for the radio.
    "cal.write": 600.0,
    "cal.erase": 240.0, "ecu.reset": 240.0, "factory.reset": 360.0, "factory.reset.test": 180.0,
    "elk.check": 90.0, "elk.enter": 180.0, "adb.tcp.enable": 120.0, "adb.devices": 30.0,
    "avb.analyze": 180.0, "avb.listen.stop": 30.0, "avb.listen.start": 30.0,
    "avb.stream.stop": 30.0, "avb.stream.start": 30.0,
    "t1.capture.stop": 30.0, "plug.read": 60.0, "plug.on": 60.0, "plug.off": 60.0,
    "plug.toggle": 60.0, "plug.cycle": 180.0,
}


async def _core(op: str, _timeout: float | None = None, **args):
    t = _timeout if _timeout is not None else T_LONG.get(op, T_DEFAULT)
    try:
        return await core.call(op, timeout=t, **args)
    except CoreUnavailable as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": str(e)})
    except CoreTimeout as e:
        return JSONResponse(status_code=504, content={"ok": False, "error": str(e)})


def _refused(msg: str, status: int = 400):
    return JSONResponse(status_code=status, content={"ok": False, "error": msg})


def _args(**kw) -> dict:
    """Drop None values so the core applies its own defaults."""
    return {k: v for k, v in kw.items() if v is not None and v != ""}


class Confirm(BaseModel):
    confirm: bool = False


def _confirm(body: Confirm | None) -> dict:
    return {"confirm": True} if body is not None and body.confirm is True else {}


@app.get("/healthz")
async def healthz():
    return {"ok": True, "role": "dashboard", "socket": core.path}


# ----- overview ----------------------------------------------------------------------------
@app.get("/api/status")
async def api_status():
    return await _core("status")


@app.get("/api/resources")
async def api_resources():
    return await _core("resources")


@app.get("/api/decode")
async def api_decode():
    return await _core("decode.snapshot")


# ----- lifecycle / wake / power / door / cosend ---------------------------------------------
@app.get("/api/lifecycle")
async def api_lifecycle():
    return await _core("lifecycle.status")


class Energize(BaseModel):
    wake: bool = True
    duration: float | None = None


@app.post("/api/lifecycle/energize")
async def api_energize(body: Energize):
    return await _core("energize", **_args(wake=body.wake, duration=body.duration))


@app.post("/api/lifecycle/deenergize")
async def api_deenergize():
    return await _core("deenergize")


@app.post("/api/lifecycle/ack")
async def api_lifecycle_ack():
    return await _core("lifecycle.ack")


class AutoRestore(BaseModel):
    enabled: bool


@app.get("/api/lifecycle/auto-restore")
async def api_autorestore_status():
    return await _core("autorestore.status")


@app.post("/api/lifecycle/auto-restore")
async def api_autorestore_set(body: AutoRestore):
    return await _core("autorestore.enable" if body.enabled else "autorestore.disable")


@app.delete("/api/lifecycle/auto-restore/saved")
async def api_autorestore_clear():
    return await _core("autorestore.clear")


class Wake(BaseModel):
    duration: float = 40.0
    hold_after: float | None = None
    flush: bool = True


@app.get("/api/radio/wake")
async def api_wake_status():
    return await _core("radio.wake.status")


@app.post("/api/radio/wake")
async def api_wake(body: Wake):
    return await _core("radio.wake", **_args(duration=body.duration, flush=body.flush,
                                              hold_after=body.hold_after))


@app.get("/api/power/modes")
async def api_power_modes():
    return await _core("power.modes")


class PowerRepeat(BaseModel):
    mode: str
    period: float | None = None


@app.get("/api/power/repeat")
async def api_power_repeat_status():
    return await _core("power.repeat.status")


@app.post("/api/power/repeat")
async def api_power_repeat(body: PowerRepeat):
    return await _core("power.repeat.start", **_args(mode=body.mode, period=body.period))


@app.post("/api/power/repeat/stop")
async def api_power_repeat_stop():
    return await _core("power.repeat.stop")


@app.get("/api/doors")
async def api_doors():
    return await _core("door.states")


class Door(BaseModel):
    state: str


@app.post("/api/door")
async def api_door(body: Door):
    return await _core("door.send", state=body.state)


class CoSend(BaseModel):
    id: str
    data: str = ""
    ext: bool = False


@app.post("/api/can/cosend")
async def api_cosend(body: CoSend):
    return await _core("can.cosend", id=body.id, data=body.data, ext=body.ext)


# ----- CAN time sync ------------------------------------------------------------------------
class TimeSet(BaseModel):
    utc: str | None = None      # ISO-8601; omitted = host time
    local: str | None = None    # ISO-8601, or "none" to skip the timezone frame


@app.get("/api/time")
async def api_time_status():
    return await _core("time.status")


@app.post("/api/time/set")
async def api_time_set(body: TimeSet):
    return await _core("time.set", **_args(utc=body.utc, local=body.local))


@app.post("/api/time/stop")
async def api_time_stop():
    return await _core("time.stop")


# ----- steering-wheel buttons (0x526) -------------------------------------------------------
@app.get("/api/buttons")
async def api_buttons():
    return await _core("button.states")


class Press(BaseModel):
    dwell: float | None = None   # s, core bounds 0.02..1.0 (swc.MIN/MAX_PRESS_DWELL_S)


@app.post("/api/buttons/{name}/press")
async def api_button_press(name: str, body: Press | None = None):
    if name not in BUTTONS:
        return _refused(f"unknown button {name!r}; one of {', '.join(BUTTONS)}", 404)
    return await _core(f"button.{name}.press", **_args(dwell=body.dwell if body else None))


class HoldReset(Confirm):
    hold_s: float | None = None  # core default 12, bounds 11..15


@app.post("/api/buttons/mute/hold-reset")
async def api_mute_hold_reset(body: HoldReset):
    return await _core("button.mute.hold.reset", **_confirm(body), **_args(hold_s=body.hold_s))


# ----- calibration --------------------------------------------------------------------------
@app.post("/api/cal/upload")
async def api_cal_upload(upload: UploadFile = File(...)):
    """One .csm.gz (or any single container) -> kind=file; a .zip -> extracted package dir
    (every member validated before anything is written). Returns the upload record."""
    try:
        meta = await run_in_threadpool(files.save_upload, upload.filename or "", upload.file)
    except files.FileRefused as e:
        return _refused(str(e))
    finally:
        await upload.close()
    return {"ok": True, "result": meta}


@app.get("/api/cal/uploads")
async def api_cal_uploads():
    return {"ok": True, "result": {"root": str(files.upload_root()),
                                   "uploads": files.list_uploads()}}


@app.delete("/api/cal/uploads/{upload_id}")
async def api_cal_upload_delete(upload_id: str):
    try:
        gone = files.delete_upload(upload_id)
    except files.FileRefused as e:
        return _refused(str(e))
    return {"ok": gone, "result": {"deleted": gone, "id": upload_id}}


class CalTarget(Confirm):
    upload_id: str | None = None     # a dashboard upload (resolved to file= or package_dir=)
    package_dir: str | None = None   # or a path already on the Pi
    file: str | None = None
    slots: str | None = None         # "02,0A"; omitted = every detected slot
    # cal.write only (ignored by preview/verify):
    prepare: bool = False            # core energizes if needed + waits for the radio first
    token: str | None = None         # cal.preview's digest; the core refuses it on mismatch


def _cal_args(body: CalTarget):
    given = [x for x in (body.upload_id, body.package_dir, body.file) if x]
    if len(given) != 1:
        return None, _refused("give exactly one of upload_id, package_dir, file")
    if body.upload_id:
        try:
            meta = files.get_upload(body.upload_id)
        except files.FileRefused as e:
            return None, _refused(str(e), 404)
        key = "file" if meta["kind"] == "file" else "package_dir"
        args = {key: meta["path"]}
    elif body.package_dir:
        args = {"package_dir": body.package_dir}
    else:
        args = {"file": body.file}
    if body.slots:
        args["slots"] = body.slots
    return args, None


@app.post("/api/cal/preview")
async def api_cal_preview(body: CalTarget):
    args, err = _cal_args(body)
    return err or await _core("cal.preview", **args)


@app.post("/api/cal/test")
async def api_cal_test():
    return await _core("cal.test")


@app.post("/api/cal/verify")
async def api_cal_verify(body: CalTarget):
    args, err = _cal_args(body)
    return err or await _core("cal.verify", **args)


@app.post("/api/cal/write")
async def api_cal_write(body: CalTarget):
    args, err = _cal_args(body)
    if err:
        return err
    extra = _confirm(body)
    if body.token and not extra:
        extra = {"token": body.token}   # bound to the preview digest, checked by the core
    if body.prepare:
        extra["prepare"] = True
    return await _core("cal.write", **args, **extra)


@app.post("/api/cal/erase")
async def api_cal_erase(body: Confirm):
    return await _core("cal.erase", **_confirm(body))


# ----- ELK / ECU reset / factory reset / adb -----------------------------------------------
@app.get("/api/elk/probe")
async def api_elk_probe():
    return await _core("elk.probe")


@app.post("/api/elk/check")
async def api_elk_check():
    return await _core("elk.check")


@app.post("/api/elk/enter")
async def api_elk_enter(body: Confirm):
    return await _core("elk.enter", **_confirm(body))


@app.post("/api/ecu/reset")
async def api_ecu_reset(body: Confirm):
    return await _core("ecu.reset", **_confirm(body))


@app.post("/api/factory-reset/test")
async def api_factory_reset_test():
    return await _core("factory.reset.test")


@app.post("/api/factory-reset")
async def api_factory_reset(body: Confirm):
    return await _core("factory.reset", **_confirm(body))


@app.get("/api/adb/devices")
async def api_adb_devices():
    return await _core("adb.devices")


@app.post("/api/adb/tcp-enable")
async def api_adb_tcp_enable():
    return await _core("adb.tcp.enable")


# ----- T1 / captures ------------------------------------------------------------------------
@app.get("/api/t1/status")
async def api_t1_status():
    return await _core("t1.status")


class VlanUp(BaseModel):
    id: int
    addr: str | None = None


@app.post("/api/t1/vlan/up")
async def api_t1_vlan_up(body: VlanUp):
    return await _core("t1.vlan.up", **_args(vlan=str(body.id), addr=body.addr))


class VlanDown(BaseModel):
    id: int
    remove: bool = False


@app.post("/api/t1/vlan/down")
async def api_t1_vlan_down(body: VlanDown):
    return await _core("t1.vlan.down", vlan=str(body.id), remove=body.remove)


class CaptureStart(BaseModel):
    seconds: int | None = None
    maxpkts: int | None = None
    vlan: int | None = None
    iface: str | None = None
    filter: str | None = None
    unbounded: bool = False


@app.post("/api/t1/capture/start")
async def api_t1_capture_start(body: CaptureStart):
    args = _args(seconds=body.seconds, maxpkts=body.maxpkts, vlan=body.vlan, iface=body.iface,
                 filter=body.filter)
    if body.unbounded:
        args["unbounded"] = True
    return await _core("t1.capture.start", **args)


class CaptureStop(BaseModel):
    id: str | None = None
    all: bool = False


@app.post("/api/t1/capture/stop")
async def api_t1_capture_stop(body: CaptureStop):
    if body.all:
        return await _core("t1.capture.stop", all=True)
    if not body.id:
        return _refused("give id or all=true")
    return await _core("t1.capture.stop", capture=body.id)


@app.get("/api/t1/captures")
async def api_t1_captures():
    return await _core("t1.capture.status")


async def _capture_dir():
    r = await _core("t1.capture.status")
    if isinstance(r, JSONResponse):
        return None, r
    if not r.get("ok") or not (r.get("result") or {}).get("capture_dir"):
        return None, _refused(r.get("error") or "core did not report a capture_dir", 502)
    return r["result"], None


def _send_pcap(capture_dir: str, raw: str):
    try:
        real = files.capture_file(capture_dir, raw)
    except files.FileRefused as e:
        return _refused(str(e), 404)
    return FileResponse(real, media_type="application/vnd.tcpdump.pcap", filename=real.name)


@app.get("/api/t1/captures/{cid}/download")
async def api_t1_capture_download(cid: str):
    """Stream a capture the core knows by id. Path comes from the core, then is validated against
    the core's capture_dir (same rule as avb._file_path). A running capture is refused."""
    res, err = await _capture_dir()
    if err:
        return err
    cap = next((c for c in res.get("captures", []) if c.get("id") == cid), None)
    if cap is None:
        return _refused(f"no capture {cid!r}", 404)
    if cap.get("running"):
        return _refused(f"capture {cid} is still running; stop it first", 409)
    return _send_pcap(res["capture_dir"], cap.get("out") or "")


@app.get("/api/t1/capture-files")
async def api_t1_capture_files():
    res, err = await _capture_dir()
    if err:
        return err
    return {"ok": True, "result": {"capture_dir": res["capture_dir"],
                                   "files": files.list_capture_files(res["capture_dir"])}}


@app.get("/api/t1/capture-files/{name}")
async def api_t1_capture_file(name: str):
    res, err = await _capture_dir()
    if err:
        return err
    return _send_pcap(res["capture_dir"], name)


# ----- AVB ---------------------------------------------------------------------------------
@app.get("/api/avb/streams")
async def api_avb_streams():
    return await _core("avb.streams")


class Analyze(BaseModel):
    capture: str | None = None
    file: str | None = None
    buckets: int | None = None
    stream: str | None = None
    max_frames: int | None = None


@app.post("/api/avb/analyze")
async def api_avb_analyze(body: Analyze):
    return await _core("avb.analyze", **_args(capture=body.capture, file=body.file,
                                               buckets=body.buckets, stream=body.stream,
                                               max_frames=body.max_frames))


class Snapshot(BaseModel):
    seconds: int | None = None   # core default 5, max 60
    vlan: int | None = None
    iface: str | None = None
    buckets: int | None = None
    stream: str | None = None


@app.post("/api/avb/snapshot")
async def api_avb_snapshot(body: Snapshot):
    return await _core("avb.snapshot", _timeout=float(body.seconds or 5) + 120.0,
                       **_args(seconds=body.seconds, vlan=body.vlan, iface=body.iface,
                               buckets=body.buckets, stream=body.stream))


class ListenStart(BaseModel):
    positions: str | None = None   # "0,1"
    seconds: int | None = None
    device: str | None = None
    vlan: int | None = None
    iface: str | None = None
    stream: str | None = None
    stats: int | None = None
    buffer_us: int | None = None
    pipe_bytes: int | None = None
    play: bool | None = None


@app.get("/api/avb/listen")
async def api_avb_listen_status():
    return await _core("avb.listen.status")


@app.post("/api/avb/listen/start")
async def api_avb_listen_start(body: ListenStart):
    return await _core("avb.listen.start", **_args(**body.model_dump()))


@app.post("/api/avb/listen/stop")
async def api_avb_listen_stop():
    return await _core("avb.listen.stop")


# ----- browser audio (core avb.stream.* -> named pipe -> WebSocket) -------------------------
audio_gate = audio.Gate()


@app.get("/api/avb/stream")
async def api_avb_stream_status():
    return await _core("avb.stream.status")


async def _core_env(op: str, **args) -> dict:
    """core.call with the unreachable / timeout cases folded into an envelope."""
    try:
        return await core.call(op, timeout=T_LONG.get(op, T_DEFAULT), **args)
    except (CoreUnavailable, CoreTimeout) as e:
        return {"ok": False, "error": str(e)}


async def _stream_alive() -> bool:
    env = await _core_env("avb.stream.status")
    return bool(env.get("ok") and (env.get("result") or {}).get("running"))


async def _ws_end(ws: WebSocket, code: int, error: str | None = None) -> None:
    with contextlib.suppress(Exception):
        if error:
            await ws.send_json({"ok": False, "error": error})
        await ws.close(code=code)


@app.websocket("/ws/avb/audio")
async def ws_avb_audio(ws: WebSocket, positions: str = ""):
    await ws.accept()
    try:
        pos = audio.parse_positions(positions)
    except audio.AudioRefused as e:
        return await _ws_end(ws, 1008, str(e))
    if not audio_gate.take():
        return await _ws_end(ws, 1013, "browser audio is already playing in another tab or "
                                       "client; stop it there first")
    transport = None
    started = False
    try:
        started = True          # from here on the stream is stopped on the way out
        try:
            reader, transport = await audio.open_pipe(await audio.start_stream(_core_env, pos))
        except (audio.AudioRefused, OSError) as e:
            return await _ws_end(ws, 1011, str(e))
        await ws.send_json(audio.hello(pos))

        async def client_gone() -> None:        # the client sends nothing; this ends on close
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                while True:
                    await ws.receive()

        pump = asyncio.ensure_future(audio.relay(reader, ws.send_bytes, _stream_alive))
        gone = asyncio.ensure_future(client_gone())
        try:
            await asyncio.wait([pump, gone], return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (pump, gone):
                t.cancel()
            await asyncio.gather(pump, gone, return_exceptions=True)
        if pump.done() and not pump.cancelled() and pump.exception() is None:
            await _ws_end(ws, 1011, pump.result())
    finally:
        if transport is not None:
            transport.close()
        if started:
            # shielded: this also runs when the handler is cancelled (server shutdown)
            with contextlib.suppress(BaseException):
                await asyncio.shield(_core_env("avb.stream.stop"))
        audio_gate.release()


# ----- live state (core "state" topic -> projected + throttled) ------------------------------
_state_ws_clients = 0


@app.websocket("/ws/state")
async def ws_state(ws: WebSocket):
    """Relay the core's state topic to the page, projected to staterelay.STATE_KEYS and coalesced
    (staterelay.relay). The browser sends nothing; a second task watches for it going away.
    Core unreachable -> 1011; core closed the stream (restart) -> 1012; over the tab cap -> 1013.
    The page's own reconnect-with-backoff + /api/status polling takes over in every case."""
    global _state_ws_clients
    await ws.accept()
    if _state_ws_clients >= staterelay.MAX_CLIENTS:
        return await _ws_end(ws, 1013, f"too many /ws/state clients "
                                       f"(max {staterelay.MAX_CLIENTS}); polling instead")
    _state_ws_clients += 1
    try:
        async with core.subscribe(["state"]) as events:
            async def client_gone() -> None:
                with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                    while True:
                        msg = await ws.receive()
                        if msg.get("type") == "websocket.disconnect":
                            return

            pump = asyncio.ensure_future(staterelay.relay(events, ws.send_json))
            gone = asyncio.ensure_future(client_gone())
            try:
                await asyncio.wait([pump, gone], return_when=asyncio.FIRST_COMPLETED)
            finally:
                for t in (pump, gone):
                    t.cancel()
                await asyncio.gather(pump, gone, return_exceptions=True)
            if pump.done() and not pump.cancelled() and pump.exception() is None:
                await _ws_end(ws, 1012, pump.result())       # core side ended
    except CoreUnavailable as e:
        await _ws_end(ws, 1011, str(e))
    finally:
        _state_ws_clients -= 1


# ----- UART (RX-only VIP console) -----------------------------------------------------------
@app.get("/api/uart/status")
async def api_uart_status():
    return await _core("uart.status")


@app.get("/api/uart/tail")
async def api_uart_tail(n: int = Query(200, ge=1, le=2000), since: int = Query(0, ge=0)):
    """Poll with since=<last seq seen> for deltas (no push topic exists for UART)."""
    return await _core("uart.tail", n=n, since=since)


# ----- bench 12V plug ----------------------------------------------------------------------
@app.get("/api/plug")
async def api_plug_read():
    return await _core("plug.read")


@app.post("/api/plug/on")
async def api_plug_on():
    return await _core("plug.on")


class PlugCut(Confirm):
    delay: float | None = None   # plug.cycle only


@app.post("/api/plug/{action}")
async def api_plug_cut(action: str, body: PlugCut):
    if action not in ("off", "toggle", "cycle"):
        return _refused(f"unknown plug action {action!r}", 404)
    extra = _args(delay=body.delay) if action == "cycle" else {}
    return await _core(f"plug.{action}", **_confirm(body), **extra)


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
