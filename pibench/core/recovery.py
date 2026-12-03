"""VIP-reset recovery: the ONE routine every op that triggers the VIP's own reset uses to bring
the radio back (cal.write on the 0x613/0x614 modified path, factory.reset, button.mute.hold.reset).

It replaces the earlier `energize()` + `power_repeat("run")` pair, which reported success from
each call's immediate reply. Two bench observations show why those replies prove nothing right
after a VIP reset:

  * `Lifecycle.energize()` returns `{ok, already}` without probing or waking when the lifecycle
    still counts as energized -- and none of the triggering ops stops the keepalive, so it always
    does. If it is idle instead, the 1.5 s probe (`radio_responding`: 3 wire frames in 1 s)
    passes on the frames the VIP still sends around its own reset and the wake window is skipped
    (`via: "already-responding"`). Either way no wake is performed for a radio that is about to
    be, or already is, down.
  * `PowerModeRepeater.start()` returns `ok: True` once the repeat TASK exists. Its first tick
    may have been HELD: a tick is not sent while a keepalive frame is outstanding (un-echoed).
    Bench diagnostic after a modified cal.write: `power.repeat.status` = `{"sends_ok": 0,
    "held": 27, "last": {"ok": false, "held": "nothing is ACKing (keepalive frame
    outstanding)"}}` -- 27 ticks, zero Run frames on the wire. With no Run power mode the VIP
    UART showed `evSuspendFault` -> `evUnmountTimeout` -> `FAILURE DETECTED: Unmount Timeout` ->
    `CSM_Sleep` at ~21.3 s VIP uptime, on two consecutive boots. An outstanding keepalive frame
    is only forgotten by its late echo or by `CanBusManager.restart_link` (the wake window's
    adapter flush); `stop_keepalive` alone leaves it.

Stages of one attempt, in order (each bounded; each outcome recorded):

  deenergize   explicit stop of the power-mode repeat and the keepalive, whatever the lifecycle
               claims about itself -- the energized state coming out of a VIP reset is not
               trusted.
  settle       SETTLE_S of idle time, transmitting nothing.
  energize     `energize(force_wake=True)`: the wake window is played without the probe
               short-circuit, so its verified adapter flush runs (dropping any outstanding
               frame) and the radio is woken if it went down. A reply with `already` is a
               failure of this stage (not a fresh energize).
  power_mode   `power_repeat("run")`.
  run_verify   poll the repeater's own counters until Run is ACTUALLY being transmitted:
               `sends_ok` >= RUN_VERIFY_MIN_SENDS, the last tick a send (not held / failed), and
               no keepalive frame outstanding -- within RUN_VERIFY_TIMEOUT_S. Stuck `held` past
               that is a FAILURE of the attempt.
  radio        at OBSERVE_S after the energize returned: the radio's own frames still arriving
               (`radio_responding`), no keepalive frame outstanding, the last Run tick still a
               send, the lifecycle still energized.

If the first attempt fails at any stage the routine ESCALATES exactly once: deenergize, then
plug.cycle (hard 12V power-cycle), then one more full attempt from the cold boot. If that fails
too the bench is left idle (nothing transmitting) and the failure is reported. There are at most
MAX_ATTEMPTS attempts and at most one plug.cycle; nothing here loops or retries beyond that.

Non-fatal by construction: nothing is raised to the caller (bar cancellation); the op that
triggered the recovery keeps its own result and carries this routine's reply as `recovery`.
"""
from __future__ import annotations

import asyncio
import time

from . import canbus
from . import powermode

# Idle time between the explicit stop and the fresh energize. The manual recovery that worked on
# the bench used "a few seconds" here and was not timed, so this is a CHOICE inside two cited
# bounds, not a measured requirement:
#   lower bound  canbus.ECHO_TIMEOUT_S (2.0 s): a keepalive frame handed to the adapter just
#                before the stop has echoed or been declared outstanding by then; 5.0 s is 2.5x.
#   upper bound  the ~21.3 s VIP uptime at which the UART showed Unmount Timeout -> CSM_Sleep
#                when no Run power mode arrived: the settle plus the wake window's ~3 s detected
#                tail (wake.HOLD_AFTER_DETECT_S) must leave Run asserted well inside that.
# 5.0 s is also the bench's existing off-time constant (plug.CYCLE_DELAY_DEFAULT_S).
SETTLE_S = 5.0
assert canbus.ECHO_TIMEOUT_S < SETTLE_S < 21.3

RUN_REPEAT_MODE = "run"
# "Actually transmitting" needs the immediate first frame AND at least one periodic re-assert:
# the first tick of a fresh repeat is sent before the new keepalive has had any echo to miss, so
# on its own it does not show that anything is ACKing.
RUN_VERIFY_MIN_SENDS = 2
# Three repeat periods: the re-assert needs one; two more allow for a tick held behind a single
# keepalive frame still inside its echo window. The bench diagnostic showed 27 consecutive held
# ticks with no self-recovery, so waiting longer than a few periods only delays the escalation.
RUN_VERIFY_TIMEOUT_S = 3 * powermode.DEFAULT_PERIOD_S
RUN_VERIFY_POLL_S = 0.25
# When the radio is judged, measured from the moment the fresh energize returned. Chosen past the
# ~21.3 s VIP uptime of the observed Unmount Timeout -> CSM_Sleep (the VIP booted at or before
# the wake, so its uptime is >= this clock), plus one Run repeat period (5 s) and one keepalive
# echo window (2 s) for a sleep to show as a held tick / outstanding frame: 21.3 + 5 + 2 = 28.3,
# rounded up.
OBSERVE_S = 30.0
assert OBSERVE_S > 21.3 + powermode.DEFAULT_PERIOD_S + canbus.ECHO_TIMEOUT_S
OBSERVE_POLL_S = 0.5
MAX_ATTEMPTS = 2            # the first, and one more after the single plug.cycle


def _err(ex: BaseException) -> str:
    return f"{type(ex).__name__}: {ex}"


def _run_view(power, manager) -> dict:
    """The repeater's own counters plus the keepalive's outstanding count, as recorded."""
    st = power.status() or {}
    last = st.get("last") or {}
    return {"running": bool(st.get("running")), "mode": st.get("mode"),
            "sends_ok": int(st.get("sends_ok") or 0), "held": int(st.get("held") or 0),
            "sends_failed": int(st.get("sends_failed") or 0), "last": last or None,
            "keepalive_outstanding": int(manager.keepalive_outstanding or 0)}


def _run_sending(v: dict) -> bool:
    return (v["running"] and v["mode"] == RUN_REPEAT_MODE
            and v["sends_ok"] >= RUN_VERIFY_MIN_SENDS
            and bool((v["last"] or {}).get("ok")) and v["keepalive_outstanding"] == 0)


async def _attempt(n: int, cold_boot: bool, lifecycle, manager, power, sleep, clock) -> dict:
    """One pass of deenergize -> settle -> energize -> power_mode -> run_verify -> radio. Stops at
    the first failed stage (later stages are not run and not recorded)."""
    stages: dict = {}
    out = {"attempt": n, "cold_boot": cold_boot, "ok": False, "failed_stage": None,
           "stages": stages}

    def failed(stage: str) -> dict:
        out["failed_stage"] = stage
        return out

    # a. explicit stop, even if the lifecycle says energized / the radio looks responsive.
    try:
        de = await lifecycle.deenergize()
        stages["deenergize"] = {"ok": bool(de.get("ok")), "was": de.get("was"),
                                "stopped": de.get("stopped")}
    except Exception as ex:  # noqa: BLE001 -- recorded; a failed stop fails the attempt
        stages["deenergize"] = {"ok": False, "error": _err(ex)}
    if not stages["deenergize"]["ok"]:
        return failed("deenergize")

    # b. bounded idle time before the bus is touched again.
    await sleep(SETTLE_S)
    stages["settle"] = {"ok": True, "waited_s": SETTLE_S}

    # c. fresh energize through the real wake window (no "already-responding" short-circuit).
    try:
        e = await lifecycle.energize(force_wake=True)
        fresh = bool(e.get("ok")) and not e.get("already")
        stages["energize"] = {"ok": fresh, "via": e.get("via"), "already": bool(e.get("already")),
                              "wake": e.get("wake"), "error": e.get("error")}
        if e.get("ok") and e.get("already"):
            stages["energize"]["error"] = ("the bench was already energized: not a fresh "
                                           "energize (something else energized it meanwhile)")
    except Exception as ex:  # noqa: BLE001
        stages["energize"] = {"ok": False, "error": _err(ex)}
    if not stages["energize"]["ok"]:
        return failed("energize")
    energized_at = clock()

    # d1. assert Run power mode. The reply's `ok` only says the repeat task exists.
    try:
        pm = await lifecycle.power_repeat(RUN_REPEAT_MODE)
        stages["power_mode"] = {"ok": bool(pm.get("ok")), "mode": RUN_REPEAT_MODE,
                                "first": pm.get("first"),
                                "error": pm.get("error") if not pm.get("ok") else None}
    except Exception as ex:  # noqa: BLE001 -- NotEnergized / PowerModeRefused / anything else
        stages["power_mode"] = {"ok": False, "mode": RUN_REPEAT_MODE, "error": _err(ex)}
    if not stages["power_mode"]["ok"]:
        return failed("power_mode")

    # d2. verify Run is actually going out (not held behind an outstanding keepalive frame).
    t0 = clock()
    while True:
        view = _run_view(power, manager)
        if _run_sending(view) or clock() - t0 >= RUN_VERIFY_TIMEOUT_S:
            break
        await sleep(RUN_VERIFY_POLL_S)
    sending = _run_sending(view)
    stages["run_verify"] = {"ok": sending, "waited_s": round(clock() - t0, 2),
                            "timeout_s": RUN_VERIFY_TIMEOUT_S,
                            "min_sends": RUN_VERIFY_MIN_SENDS, **view}
    if not sending:
        stages["run_verify"]["error"] = (
            f"Run power mode is not being transmitted after {RUN_VERIFY_TIMEOUT_S:g} s "
            f"(sends_ok {view['sends_ok']}, held {view['held']}, last {view['last']})")
        return failed("run_verify")

    # e. the radio itself, judged past the VIP uptime at which the no-Run sleep was observed.
    while clock() - energized_at < OBSERVE_S:
        await sleep(min(OBSERVE_POLL_S, max(0.0, OBSERVE_S - (clock() - energized_at))))
    view = _run_view(power, manager)
    responding = bool(manager.radio_responding())
    energized = bool(lifecycle.energized)
    last_ok = bool((view["last"] or {}).get("ok"))
    ok = responding and energized and last_ok and view["keepalive_outstanding"] == 0
    stages["radio"] = {"ok": ok, "observed_at_s": round(clock() - energized_at, 2),
                       "radio_responding": responding, "energized": energized,
                       "run_last_tick_sent": last_ok, **{k: view[k] for k in (
                           "sends_ok", "held", "keepalive_outstanding")}}
    if not ok:
        stages["radio"]["error"] = (f"{OBSERVE_S:g} s after the energize the radio is not up "
                                    "(see radio_responding / energized / run_last_tick_sent / "
                                    "keepalive_outstanding)")
        return failed("radio")
    out["ok"] = True
    return out


async def vip_reset_recovery(lifecycle, manager, power, plug_cycle=None, *, trigger: str,
                             sleep=asyncio.sleep, clock=time.monotonic) -> dict:
    """Bring the radio back after `trigger` made the VIP reset itself (module docstring: stages,
    constants, evidence). `plug_cycle` is an async callable performing the 12V power-cycle and
    returning the plug coordinator's result, or None when no plug is available.

    Returns {ok, trigger, attempts:[...], escalation, final, took_s, bounds}. Never raises (bar
    cancellation). Bounded: MAX_ATTEMPTS attempts, one plug.cycle at most."""
    t_start = clock()
    out: dict = {"ok": False, "trigger": trigger, "attempts": [], "escalation": None,
                 "final": None,
                 "bounds": {"max_attempts": MAX_ATTEMPTS, "max_plug_cycles": 1,
                            "settle_s": SETTLE_S, "run_verify_timeout_s": RUN_VERIFY_TIMEOUT_S,
                            "observe_s": OBSERVE_S}}

    async def attempt(n: int, cold: bool) -> dict:
        try:
            a = await _attempt(n, cold, lifecycle, manager, power, sleep, clock)
        except Exception as ex:  # noqa: BLE001 -- recovery never raises into the triggering op
            a = {"attempt": n, "cold_boot": cold, "ok": False, "failed_stage": "internal",
                 "stages": {}, "error": _err(ex)}
        out["attempts"].append(a)
        return a

    async def go_idle() -> dict:
        try:
            de = await lifecycle.deenergize()
            return {"ok": bool(de.get("ok")), "stopped": de.get("stopped")}
        except Exception as ex:  # noqa: BLE001
            return {"ok": False, "error": _err(ex)}

    first = await attempt(1, False)
    if first["ok"]:
        out["ok"] = True
        out["final"] = "recovered on the first attempt (no plug.cycle)"
    else:
        # Escalate ONCE: stop transmitting, hard-cycle 12V, then one attempt from the cold boot.
        esc: dict = {"reason": f"attempt 1 failed at stage {first['failed_stage']!r}",
                     "deenergize": await go_idle()}
        out["escalation"] = esc
        power_known_off = False
        if plug_cycle is None:
            esc["plug_cycle"] = {"ok": False, "error": "no bench plug coordinator is available"}
        else:
            try:
                pc = await plug_cycle()
                esc["plug_cycle"] = {k: pc.get(k) for k in ("ok", "on", "delay_s", "error",
                                                            "refused", "steps") if k in pc}
                steps = pc.get("steps") or []
                # cycle(): `off` ok but `on` failed => 12V is OFF (the coordinator says so).
                power_known_off = (not pc.get("ok")) and any(
                    s.get("step") == "off" and s.get("ok") for s in steps)
            except Exception as ex:  # noqa: BLE001
                esc["plug_cycle"] = {"ok": False, "error": _err(ex)}
        if power_known_off:
            esc["second_attempt"] = "not run: 12V is OFF (plug.cycle could not switch it back on)"
            out["final"] = ("FAILED: attempt 1 failed and plug.cycle left 12V OFF; run plug.on, "
                            "then energize")
        else:
            # A plug.cycle that could not run at all leaves power as it was; the one remaining
            # attempt is still made (it is the same bounded attempt, without the cold boot).
            cold = bool(esc["plug_cycle"].get("ok"))
            second = await attempt(2, cold)
            if second["ok"]:
                out["ok"] = True
                out["final"] = ("recovered on the second attempt, after plug.cycle" if cold else
                                "recovered on the second attempt (plug.cycle did not run)")
            else:
                out["final"] = (f"FAILED: attempt 2 failed at stage {second['failed_stage']!r}"
                                + (" after plug.cycle" if cold else " (plug.cycle did not run)")
                                + "; giving up, no further retries")
        if not out["ok"]:
            # nothing is left transmitting at a radio that is not answering (lifecycle rule)
            out["left"] = {"state": "idle", "deenergize": await go_idle()}
    out["took_s"] = round(clock() - t_start, 2)
    return out
