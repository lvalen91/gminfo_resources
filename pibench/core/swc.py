"""Steering-wheel-switch (SWC) buttons on CAN 0x526: a short PRESS, and the destructive MUTE HOLD.

Data: vehicle_state.SWC_BUTTON_STATES (CAN 0x526 GM_AudioInputs, DLC 8, tester -> radio;
b5 bit7 = mute / mute-hold reset input, b5 bit3 = volume down, b5 bit2 = volume up, all-zero =
released -- these bench-verified, see SWC_BUTTON_NOTE; b5 bit6 = favorites down, b5 bit5 =
favorites up, b5 bit4 = push-to-talk -- bit position from this repo's firmware C72-C77 = b5
bits 7-2 analysis, button name identified by the owner from VIP_APP firmware directly (identity
not bench-proven); VIP action per the owner's firmware analysis: function 0x78286 dispatches
evResetLocalInfotainmentTimer for these three and both volume bits, with no press-duration
branch; live 2026-12-03 each of the three caused that UART line (absent in a quiet control
window) but no named SS_SWC button line and no adb logcat event, see SWC_OWNER_NAMED_NOTE /
SWC_SHARED_DISPATCH_NOTE). Frames are built only by
powermode.frame_from_catalog from `verified: True` entries; an unknown or unverified name is
refused and nothing is sent. Both operations use the co-send lane (no lease, keepalive never
paused), like doors.DoorControl and powermode.PowerModeRepeater.

Two operations, deliberately different in name, gate and effect:

  press(button)       NON-destructive. One press frame, PRESS_DWELL_S, one all-zero release frame.
                      Not a repeat. For b5 bit7 this cannot let the VIP reset timer expire: the
                      firmware (runtime/boot_timing.md, 'Mute-hold reset and adb reboot boundaries
                      (2026-11-15)', function 0x78236) arms a SUSTAINED-CONDITION timer, not a press
                      counter -- "a false predicate cancels the active flag and remaining ticks" --
                      and the bench-measured interval from arming to 'SWC Reset Button Press
                      detected' is 9.998-9.999 s. A press is bounded to MAX_PRESS_DWELL_S (1 s) and
                      always followed by the release frame, so the predicate goes false long before
                      the countdown can expire, and a later press starts a fresh countdown. The
                      same holds for the volume bits and the favorites down / favorites up /
                      push-to-talk bits, which are also among the C72-C77 predicate inputs
                      (platform/can_network.md firmware button mapping).

  hold_mute_reset()   DESTRUCTIVE. Re-asserts the mute frame every HOLD_PERIOD_S for hold_s
                      (default DEFAULT_HOLD_S), which crosses the ~10 s arming interval, so the VIP
                      requests a reset: evResetRequestCSM -> SetShutdownAndResetCSM ->
                      IPC_ID_RequestShutdown -> coordinated SoC shutdown/unmount -> CSM Reset,
                      BRR_RESET_REASON_VIP_SOFTWARE (runtime/boot_timing.md). That is the same
                      reset-reason the UDS ECUReset of `ecu.reset` produces, but the trigger is a
                      sustained raw CAN input, not a diagnostic service, so there is no UDS
                      response to read. The hold ends early when reset evidence appears (the bench
                      method: "the input was released as soon as reset was detected"), and ALWAYS
                      ends with the all-zero release frame. The outcome is reported from what is
                      observable only (see HOLD EVIDENCE); it is never assumed.

TIMING (all cited; nothing here is a stronger claim than its source):
  * PRESS_DWELL_S = 0.05: platform/can_network.md, 0x526 volume row: "Separate 50 ms presses and
    all-zero releases gave 15->14->15". That is the only short-press timing in the bench record.
  * HOLD_PERIOD_S = 0.1: "~100 ms repetition" (platform/can_network.md 0x526 mute row,
    runtime/boot_timing.md live CAN validation 2026-11-16); also the 0.100 s step in
    tools/bench/bench_can/reset_vip_can.py.
  * ARMING_INTERVAL_S = 9.998: the bench-measured arming -> 'SWC Reset Button Press detected'
    interval (9.998 s live, 9.999 s in the inVehicle_Cal_Success capture). The configured count
    is NOT statically proven ("a literal 10000 ms has not been statically proven"); this constant
    is the measurement, used only to report whether a hold reached it.
  * DEFAULT_HOLD_S = 12.0, bounds MIN_HOLD_S = 11.0 .. MAX_HOLD_S = 15.0: the floor is the 11 s hold
    that produced evResetRequestCSM in the OTA post-install sequence (platform/ota_update_stack.md);
    the default adds ~2 s (~20 %) over the measured interval for frame/tick jitter. The ceiling stays
    under the 20 s trial ceiling and under twice the arming interval: "After expiry, a still-valid
    predicate can arm again" (runtime/boot_timing.md), so a hold must end before a re-armed timer
    could expire a second time.
  * OBSERVE_S = 15.0 after release: in the capture, 'CSM Reset' (VIP restart) follows the SWC reset
    detection by ~9.6 s (86.121 s -> 95.757 s VIP uptime); with the default hold that is ~8 s after
    release. The window covers it with margin and ends early on a VIP-reset UART line or radio
    silence.

HOLD EVIDENCE (the only grounds on which a reset is reported):
  * radio silence: the radio was responding before the hold (gated by the daemon) and later had NO
    frame on can0 for SILENCE_WINDOW_S (manager.radio_responding(SILENCE_WINDOW_S, 1) false). An
    awake radio sends tens of frames a second (canbus.radio_responding). The length of the VIP
    restart gap is not measured; a gap shorter than SILENCE_WINDOW_S is not seen this way.
  * UART (coordinators/uart.py LineRing, RX-only; only when PIBENCH_UART_DEV is set): lines received
    after the hold started containing 'SWC Reset Button Press detected' / 'evResetRequestCSM'
    (reset requested) or 'CSM Reset' / 'BRR_RESET_REASON_VIP_SOFTWARE' (VIP restarted). 'Mute
    buttons pressed' is reported as timer ARMING only, never as reset evidence.
  Neither -> reset_evidence False, verdict 'no-reset-evidence': what was sent and observed is
  reported, the reset is not claimed, and the daemon runs no auto-recovery.
"""
from __future__ import annotations

import asyncio
import math
import time

from . import vehicle_state
from .powermode import frame_from_catalog
from .profile import Frame

# "released" is the release frame, not a button. favorites_down / favorites_up / push_to_talk:
# bit position from firmware C72-C77 analysis, name from the owner (VIP_APP firmware), live
# VIP action 0x78286 -> evResetLocalInfotainmentTimer (owner firmware analysis), UART-corroborated
# live (vehicle_state.SWC_OWNER_NAMED_NOTE). Press only; no hold variant exists -- 0x78286 has no
# press-duration branch for these or the volume bits.
PRESSABLE = ("mute", "volume_down", "volume_up", "favorites_down", "favorites_up", "push_to_talk")
OWNER_NAMED = ("favorites_down", "favorites_up", "push_to_talk")
TIER_BENCH_TESTED = "bench-tested"
TIER_OWNER_NAMED = ("firmware-bit-position+owner-named; live: VIP UART "
                    "evResetLocalInfotainmentTimer only")

PRESS_DWELL_S = 0.05        # bench short press: "separate 50 ms presses" (can_network.md 0x526)
MIN_PRESS_DWELL_S = 0.02
MAX_PRESS_DWELL_S = 1.0     # far below the 9.998 s arming interval
HOLD_PERIOD_S = 0.1         # "~100 ms repetition" (can_network.md / boot_timing.md 2026-11-16)
ARMING_INTERVAL_S = 9.998   # measured arming -> 'SWC Reset Button Press detected' (not a proven literal)
DEFAULT_HOLD_S = 12.0       # measured interval + ~2 s headroom
MIN_HOLD_S = 11.0           # the OTA post-install 11 s hold (ota_update_stack.md)
MAX_HOLD_S = 15.0           # < 20 s trial ceiling and < 2x arming interval (re-arm after expiry)
OBSERVE_S = 15.0            # after release: covers ~9.6 s detection -> CSM Reset (boot_timing.md)
OBSERVE_POLL_S = 0.2
SILENCE_WINDOW_S = 1.0      # no radio frame for this long = radio went silent
RELEASE_ATTEMPTS = 5
RELEASE_RETRY_S = 0.1

UART_ARMED = ("Mute buttons pressed",)
UART_RESET_REQUESTED = ("SWC Reset Button Press detected", "evResetRequestCSM")
UART_VIP_RESET = ("CSM Reset", "BRR_RESET_REASON_VIP_SOFTWARE")
_UART_SCAN_LINES = 2000     # the LineRing default capacity

PRESS_NOTE = ("short press: press frame, dwell, all-zero release frame; one-shot, not a repeat. The "
              "VIP mute timer is a sustained-condition timer cancelled by a false predicate "
              "(runtime/boot_timing.md), so a press released within 1 s cannot reach the ~10 s "
              "reset interval.")
OWNER_NAMED_PRESS_NOTE = ("bit position from this repo's firmware C72-C77 = 0x526 b5 bits 7-2 "
                          "analysis; button name identified by the owner from VIP_APP firmware "
                          "directly, not proven by a bench capture. Live 2026-12-03: a press "
                          "caused VIP UART '[SS_LOG] evt=evResetLocalInfotainmentTimer' (absent "
                          "in a quiet control window); no named '[SS_SWC] ... buttons pressed' "
                          "line -- expected: per the owner's VIP firmware analysis, function "
                          "0x78286 dispatches only evResetLocalInfotainmentTimer for this button "
                          "and has no press-duration branch -- and no adb logcat event. No AAOS "
                          "effect is claimed either way.")
PUSH_TO_TALK_AAOS_NOTE = (
    "AAOS CONFIRMATION, push_to_talk ONLY (owner's bench, 2026-12-03, live UART + adb logcat "
    "correlation; supersedes 'No AAOS effect is claimed either way' above for this button -- "
    "favorites_down / favorites_up were not retested this way and that line still stands for "
    "them). Three 50 ms press+release cycles and one 10 s sustained hold (raw can.cosend at "
    "526 b5 bit4, ~100 ms repetition) were run with both captured. VIP side: each short "
    "press+release produced exactly 6 '[SS_LOG] evt=evResetLocalInfotainmentTimer' lines (4 on "
    "the press edge, 2 on release, repeatable across all three trials); the 10 s hold produced "
    "the same event continuously, once per ~100 ms CAN frame, for the full duration and stopped "
    "immediately on release -- the VIP has no debounce for this bit and no reset-arming "
    "behavior on it (no 'SWC Reset Button Press detected' / 'CSM Reset' line at any point). "
    "AAOS side (adb logcat): 'GMVHAL: SWC KEY 1002 EVENT 1' / 'EVENT 0' bracket each short press "
    "exactly once, ~50 ms apart, each followed by 'Telecom: TSI.iR' / "
    "'TSI.getCallStateUsingPackage' queries. During the 10 s hold AAOS cleanly debounces the "
    "input into ONE Android KeyEvent: 'CAR.INPUT: Dispatching CustomInputEvent ... "
    "prop=289475120 value=[1002,0,0]' is injected repeatedly, and "
    "'GMCarInputService.onKeyEvent' logs a single logical key press -- action=ACTION_DOWN "
    "keyCode=KEYCODE_VOICE_ASSIST with repeatCount incrementing every tick (0 up to 193 over "
    "10 s), then one action=ACTION_UP at release. On every repeat tick GMCarInputService calls "
    "isCallRinging(), which checks CarPlay's phone-projection call state "
    "('CarPlay_PhoneProjectionServiceIntf: getCarplayCallState: carplay not in session') then "
    "'OnStar.OnStarCallingManager.getCallState()' (failed in this bench config: "
    "'OnStarPhoneFSAClient is not ready [SEARCHING]', logged as an uncaught OnStarException up "
    "through GMCarInputService.m/b). No voice-assistant launch or dialer/call UI change was "
    "observed at release in this bench config; OnStar's backend being unavailable is the "
    "visible candidate cause but the 'else launch assistant' branch was not independently "
    "traced to confirm that is what gates it. CONCLUSION: this is GM's Call-Pickup/Voice-"
    "Assistant combo button -- 526 b5 bit4 (push_to_talk, C75) maps to Android "
    "KEYCODE_VOICE_ASSIST via GM's VHAL custom input property 289475120, and while held it "
    "polls for a ringing call to answer immediately."
)
HOLD_RISK = ("DESTRUCTIVE: holding 0x526 b5 bit7 past the ~10 s arming interval makes the VIP request "
             "a reset (coordinated SoC shutdown, then VIP software reset, "
             "BRR_RESET_REASON_VIP_SOFTWARE). The radio restarts. This is a raw CAN input, not the "
             "UDS ECUReset of ecu.reset.")


class SwcRefused(ValueError):
    """Unknown, unverified or non-pressable button; nothing was transmitted."""


def verified_frame(name: str) -> tuple[Frame, dict]:
    """A 0x526 frame from a verified SWC_BUTTON_STATES entry only. Raises SwcRefused."""
    return frame_from_catalog(vehicle_state.SWC_BUTTON_STATES, name, kind="SWC button state",
                              can_id=vehicle_state.SWC_BUTTON_CAN_ID,
                              dlc=vehicle_state.SWC_BUTTON_DLC, refused=SwcRefused)


def press_frames(button: str) -> tuple[Frame, dict, Frame]:
    """(press frame, its catalog entry, release frame) for a pressable button. Raises SwcRefused."""
    if not (isinstance(button, str) and button in PRESSABLE):
        if isinstance(button, str) and button in vehicle_state.SWC_BUTTON_STATES:
            raise SwcRefused(f"{button!r} is not a pressable button; "
                             f"pressable: {', '.join(PRESSABLE)}")
        raise SwcRefused(f"unknown SWC button {button!r}; pressable: {', '.join(PRESSABLE)}")
    press, spec = verified_frame(button)        # refuses an entry that is not verified
    release, _ = verified_frame("released")
    return press, spec, release


def catalog() -> dict:
    states = []
    for name, spec in vehicle_state.SWC_BUTTON_STATES.items():
        states.append({"name": name, **spec, "id_hex": f"{spec['can_id']:03X}",
                       "pressable": name in PRESSABLE,
                       "evidence_tier": (TIER_OWNER_NAMED if name in OWNER_NAMED
                                         else TIER_BENCH_TESTED),
                       "transmittable": bool(spec.get("verified")) and "data_hex" in spec})
    return {"states": states, "can_id": f"{vehicle_state.SWC_BUTTON_CAN_ID:03X}",
            "dlc": vehicle_state.SWC_BUTTON_DLC, "note": vehicle_state.SWC_BUTTON_NOTE,
            "press": {"dwell_s": PRESS_DWELL_S, "min_dwell_s": MIN_PRESS_DWELL_S,
                      "max_dwell_s": MAX_PRESS_DWELL_S, "destructive": False, "note": PRESS_NOTE},
            "mute_hold_reset": {"destructive": True, "period_s": HOLD_PERIOD_S,
                                "default_hold_s": DEFAULT_HOLD_S, "min_hold_s": MIN_HOLD_S,
                                "max_hold_s": MAX_HOLD_S,
                                "measured_arming_interval_s": ARMING_INTERVAL_S,
                                "observe_s": OBSERVE_S, "risk": HOLD_RISK},
            "lane": "co-send (keepalive never paused)",
            "source": "vehicle_state.SWC_BUTTON_STATES"}


def scan_uart_lines(lines: list[dict]) -> dict:
    """Classify UART lines (LineRing.tail shape: {seq, wt, line}) by the documented VIP strings."""
    out: dict = {"armed": [], "reset_requested": [], "vip_reset": []}
    for item in lines:
        text = item.get("line", "")
        if any(m in text for m in UART_VIP_RESET):
            out["vip_reset"].append(item)
        elif any(m in text for m in UART_RESET_REQUESTED):
            out["reset_requested"].append(item)
        elif any(m in text for m in UART_ARMED):
            out["armed"].append(item)
    return out


class SwcButtons:
    """press() and hold_mute_reset() on the co-send lane; one operation at a time."""

    def __init__(self, manager, state, uart=None, *, clock=time.monotonic, sleep=asyncio.sleep):
        self.manager = manager
        self.state = state
        self.uart = uart              # UartCoordinator (uses .ring / .dev / .open), or None
        self._now = clock
        self._sleep = sleep
        self._busy = asyncio.Lock()
        self.last: dict = {"op": None}
        self.state.set("swc", dict(self.last))

    def status(self) -> dict:
        return {**self.last, "busy": self._busy.locked()}

    def _publish(self) -> None:
        self.state.set("swc", self.status())

    # ----- shared pieces ------------------------------------------------------------------
    def _not_now(self) -> str | None:
        """Why a press/hold must not START now (nothing sent), or None."""
        lease = self.manager.lease_status()
        if lease["held"]:
            return f"bus lease held by {lease['holder']!r}"
        if self.manager.keepalive_outstanding:
            return "nothing is ACKing (keepalive frame outstanding); not queued"
        return None

    async def _release(self, frame: Frame) -> dict:
        """Send the all-zero release, retrying a short while. Sent even if the keepalive stopped
        mid-operation: it is the input's cleared state and the only frame that cancels an armed
        VIP timer (a false predicate). Whether the VIP keeps the last received value when frames
        stop is not documented, so the release is never skipped silently."""
        last = None
        for attempt in range(1, RELEASE_ATTEMPTS + 1):
            r = await self.manager.cosend(frame)
            if r.get("ok"):
                return {"ok": True, "attempts": attempt, "id": f"{frame.can_id:03X}",
                        "data": frame.data.hex()}
            last = r.get("error")
            if attempt < RELEASE_ATTEMPTS:
                await self._sleep(RELEASE_RETRY_S)
        return {"ok": False, "attempts": RELEASE_ATTEMPTS, "id": f"{frame.can_id:03X}",
                "data": frame.data.hex(), "error": last,
                "warning": "release frame NOT sent; the VIP may still hold the pressed value. "
                           "Retry `button.<name>.press` or check the bus."}

    def _uart_mark(self) -> tuple[int, dict]:
        u = self.uart
        ring = getattr(u, "ring", None)
        if ring is None:
            return 0, {"available": False, "reason": "no UART coordinator"}
        info = {"available": bool(getattr(u, "dev", "")) and bool(getattr(u, "open", False)),
                "device": getattr(u, "dev", "") or None, "open": bool(getattr(u, "open", False))}
        if not info["device"]:
            info["reason"] = "PIBENCH_UART_DEV unset: no VIP console lines to read"
        elif not info["open"]:
            info["reason"] = "UART device configured but not open"
        return int(ring.counters().get("lines", 0)), info

    def _uart_scan(self, since: int) -> dict:
        ring = getattr(self.uart, "ring", None)
        if ring is None:
            return scan_uart_lines([])
        return scan_uart_lines(ring.tail(_UART_SCAN_LINES, since))

    def _silent(self) -> bool:
        return not self.manager.radio_responding(SILENCE_WINDOW_S, 1)

    # ----- short press (non-destructive) --------------------------------------------------
    async def press(self, button: str, dwell_s: float = PRESS_DWELL_S) -> dict:
        """Press frame -> dwell -> release frame, once. Raises SwcRefused / ValueError unsent."""
        press, spec, release = press_frames(button)
        dwell_s = float(dwell_s)
        if not (math.isfinite(dwell_s) and MIN_PRESS_DWELL_S <= dwell_s <= MAX_PRESS_DWELL_S):
            raise ValueError(f"dwell must be between {MIN_PRESS_DWELL_S:g} and "
                             f"{MAX_PRESS_DWELL_S:g} s")
        base = {"op": "press", "button": button, "label": spec["label"], "destructive": False,
                "id": f"{press.can_id:03X}", "press_data": press.data.hex(),
                "release_data": release.data.hex(), "dwell_s": dwell_s, "note": PRESS_NOTE}
        if button in OWNER_NAMED:
            base["evidence_tier"] = TIER_OWNER_NAMED
            base["provenance"] = OWNER_NAMED_PRESS_NOTE
        if button == "push_to_talk":
            base["aaos_confirmation"] = PUSH_TO_TALK_AAOS_NOTE
        if self._busy.locked():
            return {**base, "ok": False, "busy": True,
                    "error": "another SWC operation (press or mute hold) is in progress"}
        async with self._busy:
            why = self._not_now()
            if why:
                return {**base, "ok": False, "pressed": False, "error": why}
            r = await self.manager.cosend(press)
            if not r.get("ok"):
                return {**base, "ok": False, "pressed": False, "error": r.get("error")}
            await self._sleep(dwell_s)
            rel = await self._release(release)
            out = {**base, "ok": bool(rel["ok"]), "pressed": True, "release": rel,
                   "frames_sent": 1 + (1 if rel["ok"] else 0), "at_wt": round(time.time(), 3)}
            self.last = {k: out[k] for k in ("op", "button", "ok", "dwell_s", "at_wt")}
            self._publish()
            return out

    # ----- mute hold (DESTRUCTIVE) --------------------------------------------------------
    async def hold_mute_reset(self, hold_s: float = DEFAULT_HOLD_S,
                              observe_s: float = OBSERVE_S) -> dict:
        """Hold b5 bit7 for hold_s at HOLD_PERIOD_S, release, observe. The caller (daemon) owns the
        confirm / energized / radio-responding gate. Raises SwcRefused / ValueError unsent."""
        press, spec = verified_frame("mute")
        release, _ = verified_frame("released")
        hold_s = float(hold_s)
        if not (math.isfinite(hold_s) and MIN_HOLD_S <= hold_s <= MAX_HOLD_S):
            raise ValueError(f"hold_s must be between {MIN_HOLD_S:g} and {MAX_HOLD_S:g} s "
                             f"(measured arming interval {ARMING_INTERVAL_S:g} s)")
        observe_s = float(observe_s)
        if not (math.isfinite(observe_s) and 0.0 <= observe_s <= 60.0):
            raise ValueError("observe_s must be between 0 and 60 s")
        base ={"op": "mute_hold_reset", "button": "mute", "destructive": True,
                "id": f"{press.can_id:03X}", "press_data": press.data.hex(),
                "release_data": release.data.hex(), "period_s": HOLD_PERIOD_S,
                "requested_hold_s": hold_s, "risk": HOLD_RISK,
                "trigger": "sustained raw CAN 0x526 b5 bit7 input (not UDS ECUReset)"}
        if self._busy.locked():
            return {**base, "ok": False, "busy": True, "reset_evidence": False,
                    "error": "another SWC operation (press or mute hold) is in progress"}
        async with self._busy:
            mgr = self.manager
            why = self._not_now()
            if why:
                return {**base, "ok": False, "reset_evidence": False, "error": why,
                        "note": "nothing was sent"}
            uart_since, uart_info = self._uart_mark()
            radio_before = bool(mgr.radio_responding())
            hold = {"step": "hold", "sends_ok": 0, "sends_failed": 0, "held": 0}
            silent_at: float | None = None
            first_ok: float | None = None
            ended = "duration"
            t0 = self._now()
            try:
                next_t = t0
                while self._now() - t0 < hold_s:
                    lease = mgr.lease_status()
                    if lease["held"] or not mgr.keepalive_running or mgr.keepalive_outstanding:
                        hold["held"] += 1
                    else:
                        r = await mgr.cosend(press)
                        if r.get("ok"):
                            hold["sends_ok"] += 1
                            if first_ok is None:
                                first_ok = self._now()
                        else:
                            hold["sends_failed"] += 1
                    if silent_at is None and self._silent():
                        silent_at = self._now() - t0
                    sc = self._uart_scan(uart_since)
                    if sc["reset_requested"] or sc["vip_reset"]:
                        ended = "uart-reset-line"
                        break
                    if silent_at is not None:
                        ended = "radio-silent"
                        break
                    next_t += HOLD_PERIOD_S
                    wait = next_t - self._now()
                    if wait > 0:
                        await self._sleep(wait)
                    else:
                        next_t = self._now()         # never burst to catch up
            finally:
                rel = await self._release(release)
                released = self._now()
            hold.update(ended=ended, held_s=round(released - t0, 3),
                        asserted_s=round(released - first_ok, 3) if first_ok is not None else 0.0)
            hold["reached_measured_arming_interval"] = hold["asserted_s"] >= ARMING_INTERVAL_S
            # ----- observe after release --------------------------------------------------
            obs_end = "window"
            while self._now() - released < observe_s:
                if silent_at is None and self._silent():
                    silent_at = self._now() - t0
                sc = self._uart_scan(uart_since)
                if sc["vip_reset"]:
                    obs_end = "uart-vip-reset-line"
                    break
                if silent_at is not None:
                    obs_end = "radio-silent"
                    break
                await self._sleep(OBSERVE_POLL_S)
            observe = {"step": "observe", "s": round(self._now() - released, 3), "ended": obs_end,
                       "window_s": observe_s}
            sc = self._uart_scan(uart_since)
            evidence = {
                "radio_responding_before": radio_before,
                "radio_went_silent": silent_at is not None,
                "radio_silent_at_s": round(silent_at, 3) if silent_at is not None else None,
                "silence_window_s": SILENCE_WINDOW_S,
                "uart": {**uart_info, "armed": sc["armed"],
                         "reset_requested": sc["reset_requested"], "vip_reset": sc["vip_reset"]},
            }
            reset_evidence = bool(sc["reset_requested"] or sc["vip_reset"]
                                  or (radio_before and silent_at is not None))
            out = {**base, "ok": hold["sends_ok"] > 0 and rel["ok"],
                   "steps": [{**hold, "frame": press.data.hex()}, {"step": "release", **rel},
                             observe],
                   "evidence": evidence, "reset_evidence": reset_evidence,
                   "verdict": "reset-evidence" if reset_evidence else "no-reset-evidence",
                   "observed": _describe(evidence, hold), "at_wt": round(time.time(), 3)}
            if hold["sends_ok"] == 0:
                out["error"] = "no mute frame was co-sent (every tick held or failed)"
            elif not rel["ok"]:
                out["error"] = rel.get("error") or "release frame not sent"
            self.last = {k: out[k] for k in ("op", "button", "ok", "reset_evidence", "verdict",
                                             "at_wt")}
            self._publish()
            return out


def _describe(ev: dict, hold: dict) -> str:
    """Plain statement of what was observed; claims a reset only on evidence."""
    u = ev["uart"]
    sent = (f"mute frame co-sent {hold['sends_ok']}x over {hold['held_s']} s "
            f"(asserted {hold['asserted_s']} s, ended: {hold['ended']}), then released")
    if u["vip_reset"]:
        return f"{sent}; UART reported a VIP reset: {u['vip_reset'][0]['line']!r}"
    if u["reset_requested"]:
        return f"{sent}; UART reported the SWC reset request: {u['reset_requested'][0]['line']!r}"
    if ev["radio_went_silent"] and ev["radio_responding_before"]:
        return (f"{sent}; the radio stopped transmitting on can0 (no frame for "
                f">= {ev['silence_window_s']:g} s) {ev['radio_silent_at_s']} s after the hold "
                "started -- consistent with the VIP reset; no UART line confirms it")
    src = ("no matching UART line" if u.get("available")
           else f"UART not available ({u.get('reason', 'not configured')})")
    return (f"{sent}; NO reset evidence: the radio kept transmitting on can0 and {src}. The "
            "reset is not claimed; check uart.tail / lifecycle.status")
