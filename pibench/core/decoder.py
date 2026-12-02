"""SignalDecoder: an OPTIONAL, read-only observer subscriber that turns raw can0 frames into
named signals and publishes them into the state store.

Promoted from tools/bench/pi_dashboard/backend/candecode.py. It is just another consumer of
CanBusManager's RX fan-out (the same queue shape the /ws/can stream uses): it never opens a
socket and never transmits, so it cannot affect the keepalive or the TX lease.

GRACEFUL BY CONSTRUCTION -- the can0 owner must run with or without it:
  * the DBC parser (vendor/opendbc_can, pure stdlib, MIT) is imported lazily inside load();
  * a missing/unreadable/empty DBC, or a missing vendor dir, leaves the decoder DISABLED with a
    reason in the state store (`decode.enabled=false`) and the daemon carries on raw-only;
  * a frame that fails to decode is counted, never raised.

ZERO-GUESSING (unchanged from candecode): every signal in gm_bench.dbc traces to a BENCH-VERIFIED
row in platform/can_network.md (see CATALOG for the per-signal citation). Firmware-traced-only or
unconfirmed candidates are deliberately NOT in the DBC: an unverified layout would decode
plausible-looking garbage, which is worse than nothing. For the same reason a frame SHORTER than
its DBC message is not decoded (the missing bytes would silently read as 0) -- it is counted as
`short` and its raw bytes are still shown.

State-store shape (what `status` / the `state` event stream carry):
  decode  = {enabled, dbc, reason, message_count, frames_decoded, short_frames, errors}
  signals = {<MessageName>: {id, dir, count, raw, wt, signals: {<Signal>: {raw, value}}}}
`dir` is 'T' when the frame was our own confirmed transmit and 'R' when it came off the wire --
the bench DBC is mostly tester->radio inputs, so most decoded messages are our own TX echoes.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import time
from pathlib import Path

DEFAULT_DBC = str(Path(__file__).with_name("gm_bench.dbc"))
PUBLISH_INTERVAL_S = 1.0   # counts-only changes are coalesced to at most one state event / s

# Per-signal provenance shown by the `decode.snapshot` op so a human or an LLM can see the exact
# evidence behind each decoded value and never mistake a stub for a guess. Keyed by address.
# "verified" quotes the platform/can_network.md BENCH-VERIFIED table. (Lifted from candecode.)
CATALOG: dict[int, dict] = {
    0x284: {
        "name": "GM_SysPowerModeAuth", "dlc": 6,
        "note": "Authenticated system power mode (tester -> radio). VHAL signal 58A "
                "SPMP_SysPwrModeAuth. Appears on the bus when a power-mode frame is sent "
                "(e.g. a power-mode control / an OTA sequence).",
        "signals": {
            "SysPwrModeAuth": "b4 bits3-5, extracted by VIP_APP as (data[4] >> 3) & 0x07 -- the "
                              "field steps in 0x08 with the other bits of b4 clear: b4 0x00->0 "
                              "(Off), 0x08->1 (Accessory), 0x10->2 (Run), 0x18->3, 0x20->4 "
                              "(Propulsion), 0x28->5, 0x30->6, 0x38->7. VIP_APP's decoder ACCEPTS "
                              "all eight raw values 0-7 (firmware-traced); that is decode "
                              "acceptance, NOT an effect claim. BENCH-VERIFIED EFFECTS only for "
                              "0 (all-zero, UART-confirmed PowerModeOff), 1 (Accessory, "
                              "evt=evPowerModeOn), 2 (00 00 00 00 10 00 -> AAOS IGNITION_STATE "
                              "4/RUN, SystemPowerMode OFF->RUN) and 4 (Propulsion); raw 3/5/6/7 "
                              "decode but have no confirmed effect and are shown as their number. "
                              "(can_network.md:65,498; ota_update_stack.md 2026-11-17).",
            "SysPwrModeValidity": "b4 bit2, documented validity bit (clear in both verified "
                                  "frames). Shown raw; its polarity semantics are not asserted.",
        },
    },
    0x529: {
        "name": "GM_PowerModeKeepalive", "dlc": 6,
        "note": "Sent whenever PowerModeSelector is deliberately asserted to hold the "
                "radio in Run -- NOT continuously: the bench's own keepalive is CAN 0x53B, "
                "which does not touch this frame. These signals only update while 0x529 is "
                "actually on the bus.",
        "signals": {
            "PowerModeSelector": "b1 bit7. BENCH-VERIFIED: 1->PowerModeOn/internal mode 2, "
                                 "0->Off/internal mode 0 (can_network.md:66,490).",
            "IpcHmiReady": "b1 bit1, BENCH-VERIFIED field (can_network.md:490). Shown raw.",
            "AnimationStatus": "b0 bits5-7, BENCH-VERIFIED field (can_network.md:490). Shown raw.",
        },
    },
    0x4DA: {
        "name": "GM_DoorAndTop", "dlc": 8,
        "note": "Door / folding-top status input (tester -> radio).",
        "signals": {
            "DriverDoorOpen": "b7 bit0. BENCH-VERIFIED: 1=open, 0=closed; live open/close "
                              "drove RH850 DriverDoorOpen/Closed events (can_network.md:72,491).",
            "FoldingTopState": "b6 bits3-5, BENCH-VERIFIED field (can_network.md:491). Shown raw.",
        },
    },
    0x53B: {
        "name": "GM_InfotainmentActivation", "dlc": 8,
        "note": "Infotainment activation request (tester -> radio). This is the daemon's own "
                "keepalive frame, so it decodes continuously while the keepalive runs.",
        "signals": {
            "InfotainmentActivationReq": "b7 bit3, BENCH-VERIFIED (can_network.md:492). Shown raw.",
        },
    },
    0x4BE: {
        "name": "GM_KeyAndValet", "dlc": 8,
        "note": "Key/ID device presence and valet-mode response.",
        "signals": {
            "KeyDevicePresent": "b7 bit3, BENCH-VERIFIED (can_network.md:493). Shown raw.",
            "ValetModeResponse": "b6 bits6-7, BENCH-VERIFIED (can_network.md:493). Shown raw.",
        },
    },
    0x526: {
        "name": "GM_AudioInputs", "dlc": 8,
        "note": "Mute-hold reset and volume up/down inputs (tester -> radio).",
        "signals": {
            "MuteHoldReset": "b5 bit7, BENCH-VERIFIED (can_network.md:73,497). Shown raw.",
            "VolumeDown": "b5 bit3, BENCH-VERIFIED (can_network.md:497). Shown raw.",
            "VolumeUp": "b5 bit2, BENCH-VERIFIED (can_network.md:497). Shown raw.",
        },
    },
    0x20D: {
        "name": "GM_RemoteProgramming", "dlc": 6,
        "note": "Remote-programming-active authenticated input (the T1 programming-session "
                "precondition).",
        "signals": {
            "RemoteProgrammingActive": "b5 bit7, BENCH-VERIFIED (can_network.md:64,499). Shown raw.",
        },
    },
}


def _num(v: float):
    """DBC values come back as floats; show integral ones as ints."""
    return int(v) if float(v).is_integer() else v


class SignalDecoder:
    def __init__(self, manager, state, *, dbc_path: str | None = None,
                 publish_interval: float = PUBLISH_INTERVAL_S) -> None:
        self.manager = manager
        self.state = state
        self.dbc_path = str(dbc_path or os.environ.get("PIBENCH_DBC") or DEFAULT_DBC)
        self.publish_interval = publish_interval

        self.enabled = False
        self.reason: str | None = "not started"
        self._dbc = None
        self._parser = None
        self._labels: dict = {}
        self._known: set[int] = set()

        self._task: asyncio.Task | None = None
        self._q: asyncio.Queue | None = None
        self._seen: dict[int, dict] = {}    # addr -> {count, dir, raw, wt, t, short}
        self._values: dict[int, dict] = {}  # addr -> {signal: {"raw": n, "value": label|n}}
        self._dirty = False
        self._last_pub = 0.0
        self.frames_decoded = 0
        self.short_frames = 0
        self.errors = 0
        self.last_error: str | None = None

    # ----- load (never raises) ----------------------------------------------------------
    def load(self) -> bool:
        """Parse the DBC. On ANY failure leave the decoder disabled with a reason."""
        self.enabled = False
        try:
            from .vendor.opendbc_can import CANDefine, CANParser, DBC   # lazy: optional dep
        except Exception as e:  # noqa: BLE001 -- vendor dir missing/broken => raw-only
            self.reason = f"DBC parser unavailable ({type(e).__name__}: {e})"
            return False
        path = self.dbc_path
        if not Path(path).is_file():
            self.reason = f"DBC not found: {path}"
            return False
        try:
            dbc = DBC(path)
            if not dbc.addr_to_msg:
                self.reason = f"DBC has no messages: {path}"
                return False
            # bus 0 matches the (addr, data, src=0) tuples fed in _decode().
            parser = CANParser(path, [(m.name, 0) for m in dbc.addr_to_msg.values()], 0)
            labels = CANDefine(path).dv
        except Exception as e:  # noqa: BLE001 -- a malformed DBC must not stop the daemon
            self.reason = f"DBC rejected ({type(e).__name__}: {e})"
            return False
        self._dbc, self._parser, self._labels = dbc, parser, labels
        self._known = set(dbc.addr_to_msg)
        self.enabled, self.reason = True, None
        return True

    # ----- lifecycle --------------------------------------------------------------------
    async def start(self) -> dict:
        if self.load() and (self._task is None or self._task.done()):
            self._q = self.manager.subscribe()   # includes the replay buffer: nothing missed
            self._task = asyncio.create_task(self._run(), name="can-decoder")
        self._publish(force=True)
        return self.summary()

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._q is not None:
            self.manager.unsubscribe(self._q)
            self._q = None

    # ----- the subscriber loop ----------------------------------------------------------
    async def _run(self) -> None:
        assert self._q is not None
        while True:
            try:
                msg = await asyncio.wait_for(self._q.get(), timeout=self.publish_interval)
            except asyncio.TimeoutError:
                self._publish()          # flush coalesced count-only updates when idle
                continue
            try:
                changed = self._decode(msg)
            except Exception as e:  # noqa: BLE001 -- one bad frame never kills the subscriber
                self.errors += 1
                self.last_error = f"{type(e).__name__}: {e}"
                continue
            if changed:
                self._publish(force=True)   # a signal VALUE changed: publish immediately
            else:
                self._publish()

    def _decode(self, f: dict) -> bool:
        """Decode one fan-out frame. Returns True when a decoded value (or first sight) changed."""
        addr = int(f["id"], 16)
        if addr not in self._known or f.get("ext") or f.get("rtr"):
            return False
        dat = bytes.fromhex(f["data"])
        msg = self._dbc.addr_to_msg[addr]
        rec = self._seen.setdefault(addr, {"count": 0, "short": 0})
        first = rec["count"] == 0
        rec["count"] += 1
        rec["dir"] = f.get("dir", "R")
        rec["raw"] = dat.hex()
        rec["wt"] = f.get("wt")
        rec["t"] = float(f.get("t") or time.monotonic())
        self._dirty = True
        if len(dat) < msg.size:
            # truncated vs the DBC: decoding would read the missing bytes as 0. Don't guess.
            rec["short"] += 1
            self.short_frames += 1
            return first
        self._parser.update([(int(rec["t"] * 1e9), [(addr, dat, 0)])])
        vl = self._parser.vl.get(addr, {})
        labels = self._labels.get(addr, {})
        new = {}
        for sname in msg.sigs:
            raw = _num(vl.get(sname, 0.0))
            label = labels.get(sname, {}).get(raw) if isinstance(raw, int) else None
            new[sname] = {"raw": raw, "value": label if label is not None else raw}
        self.frames_decoded += 1
        changed = first or new != self._values.get(addr)
        self._values[addr] = new
        return changed

    # ----- state-store publication ------------------------------------------------------
    def summary(self) -> dict:
        return {
            "enabled": self.enabled,
            "dbc": Path(self.dbc_path).name,
            "reason": self.reason,
            "message_count": len(self._known),
            "frames_decoded": self.frames_decoded,
            "short_frames": self.short_frames,
            "errors": self.errors,
            "last_error": self.last_error,
        }

    def signals(self) -> dict:
        """Compact live view: only messages actually seen on the bus."""
        out = {}
        for addr in sorted(self._seen):
            rec = self._seen[addr]
            out[self._dbc.addr_to_msg[addr].name] = {
                "id": f"{addr:03X}", "dir": rec.get("dir"), "count": rec["count"],
                "raw": rec.get("raw"), "wt": rec.get("wt"),
                "signals": self._values.get(addr, {}),
            }
        return out

    def _publish(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (not self._dirty or now - self._last_pub < self.publish_interval):
            return
        self._dirty = False
        self._last_pub = now
        self.state.set("decode", self.summary())
        if self.enabled:
            self.state.set("signals", self.signals())

    # ----- full catalog view (the `decode.snapshot` op) ---------------------------------
    def snapshot(self) -> dict:
        base = {**self.summary(), "dbc_path": self.dbc_path, "messages": []}
        if not self.enabled:
            return base
        now = time.monotonic()   # frames are stamped with time.monotonic(): same clock for age
        for addr, msg in sorted(self._dbc.addr_to_msg.items()):
            cat = CATALOG.get(addr, {})
            rec = self._seen.get(addr)
            vals = self._values.get(addr, {})
            labels = self._labels.get(addr, {})
            sigs = [{
                "name": sname,
                "raw": vals.get(sname, {}).get("raw"),
                "value": vals.get(sname, {}).get("value"),
                "has_enum": sname in labels,
                "note": cat.get("signals", {}).get(sname, ""),
            } for sname in msg.sigs]
            base["messages"].append({
                "id": f"{addr:03X}", "name": msg.name, "dlc": cat.get("dlc", msg.size),
                "note": cat.get("note", ""),
                "seen": rec is not None,
                "dir": rec.get("dir") if rec else None,
                "count": rec["count"] if rec else 0,
                "short": rec["short"] if rec else 0,
                "age_s": round(now - rec["t"], 2) if rec else None,
                "raw_hex": rec.get("raw") if rec else None,
                "signals": sigs,
            })
        return base
