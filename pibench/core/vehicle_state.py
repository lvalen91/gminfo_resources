"""Engine/ignition power-mode and transmission/gear-position control surface.

ZERO-GUESSING RULE (project-wide, restated here because this module is exactly the kind
of thing it exists to stop): every CAN id/value below must trace to directly-verified
evidence -- a captured frame with an observed effect, or a firmware disassembly trace --
never inference from "how this is typically done on other GM platforms." A state with no
such evidence stays `verified: False` here and the API/UI refuse to transmit it, no matter
how plausible the byte pattern looks. Do not add a byte pattern to this file without a
citation to a specific bench observation or firmware trace below it.

== POWER MODE (CAN 0x284, DLC 6, tester -> radio, VHAL signal 58A SPMP_SysPwrModeAuth) ==

- "off": all-zero bytes (`000000000000`).
  VERIFIED -- platform/ota_update_stack.md, "Y175 full USB update bench observation --
  2026-11-17" (~line 712-715): "CAN284 was set to all-zero authenticated-Off ... UART
  confirmed PowerModeOff". This is a direct radio-side readback of the effect of this
  exact frame, not an inference from the precondition constant alone (the same value is
  also used operationally as `PRECONDITION_284` in
  tools/bench/bench_can/calibration_write_can5.py, for the unrelated purpose of gating a
  programming session -- see that file's own comment, which independently asserts the
  same mapping).

- "run": raw candidate 2, bytes `000000001000` (`00 00 00 00 10 00`).
  VERIFIED -- the same bench session, platform/ota_update_stack.md ~line 670-677:
  repeating this exact frame "changed SystemPowerMode to RUN, lifecycle to STATE_RUN,
  and logged `handlePowerModeMessage RUN available? true`, `PowerMode: 4 is valid`".
  Cross-referenced in platform/can_network.md:65 and platform/can_bench_experiments.md:36
  and :309-315 (both call this reading "verified").

- "accessory": raw candidate 1, bytes `000000000800` (`00 00 00 00 08 00`).
  VERIFIED 2026-11-26 -- live bench test (`platform/can_bench_experiments.md`): this exact
  frame was sent and UART directly reported `evt=evPowerModeOn` / `SystemState=Accessory
  (0x7)` / `st=Accessory` -- the HMI naming its own state, not an inference. Cross-checked
  against UDS DID F085 read live over raw CAN5 (`diagnostics/GM_CAN_UDS_REFERENCE.md` §13),
  which read back `01` for this same frame.

- "propulsion": raw candidate 4, bytes `000000002000` (`00 00 00 00 20 00`).
  VERIFIED 2026-11-26 -- same live test: UART reported `SystemState=Propulsion (0x6)` /
  `st=Propulsion`, a distinct sibling state under `RunPropulsionAccessory`, not the
  "Service Mode" the MDI2 BCM note below speculated for this raw value. F085 read back
  `04`.

- "service": NO verified byte pattern exists anywhere in the retained docs for this CAN
  ID or any other. This is the only remaining unverified raw-value gap on 0x284: all of
  0 (Off), 1 (Accessory), 2 (Run), 4 (Propulsion) are now bench-verified; no other raw
  value is known, and no distinct "Service"/"Technician" HMI state has been observed.
    * A textually similar Off/Accessory/Run/Crank enum exists on CAN 0x1F1, but it is an
      EXTERNAL public-DBC candidate for a *different* vehicle's signal layout
      (platform/can_network.md:253,371,411-412: "isolated/ordered Off/Accessory
      candidates did not command shutdown" -- a negative bench result), and 0x370's
      Off/Accessory/Run/Crank/Propulsion enum is an [X] Cadillac capture "not confirmed
      on this Silverado" (platform/vehicle_network.md:146,
      platform/pi_swap_feasibility.md:53). Neither establishes a service-mode encoding on
      *this* platform's 0x284 or any other writable id.
    * BCM DID F085 (read via UDS) was historically reported elsewhere as giving
      01/accessory, 02/Service Mode, 04/engine-running as *read-back* values
      (research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md ~line 688-691) --
      **this project's own live F085 readback (2026-11-26) contradicts the "02=Service
      Mode" part**: raw 2 reads back as F085=02 *and* independently produces UART
      `SystemState=Run`, not a Service condition. Treat that historical BCM note as
      describing a different bench/context, not this platform's semantics; do not infer
      a Service-mode byte pattern from it.
  This one stays unverified scaffolding: the UI shows it, disabled, with this reason.

== GEAR / TRANSMISSION POSITION (PRNDL) ==

platform/can_network.md, "PRNDL/gear receive path" (firmware-traced 2026-11-21) identifies
the RX chain VIP_APP actually uses: CAN 0x40B (DLC 5, 2-bit field at start-bit 35, primary)
and 0x264 (DLC 8, 4-bit field at start-bit 45, fallback when 0x40B's validity byte reads 0)
feed decode function `FUN_0004d7dc` (raw code 1->3, 3->1, 4->4, else -> Park-default via
`DAT_0002922f`), which sets the SRAM gear state the firmware reports onward.

This is NOT enough to transmit a gear state, for two independent reasons documented in
can_network.md itself (~line 546-549):
  1. It is `FIRMWARE-TRACED` only -- "not yet bench-verified by driving 0x40B/0x264 live
     and observing AAOS react." No one has sent either ID and watched the gear indicator
     change.
  2. Even the decode function's own remap is only partially known: it is known THAT raw
     1, 3 and 4 map to three internal values (3, 1, 4) and everything else maps to a
     Park-default -- but WHICH internal value is Park vs. Reverse vs. Neutral vs. Drive is
     never established anywhere in the retained docs. Guessing "1=Park, 2=Reverse,
     3=Neutral, 4=Drive" (or any other assignment) here would be exactly the kind of
     inference this project's zero-guessing rule exists to forbid.

So there is no verified byte pattern for ANY of Park/Reverse/Neutral/Drive. All four stay
unverified scaffolding.
"""
from __future__ import annotations

# --- Engine / ignition power mode (CAN 0x284) -----------------------------------
POWER_MODE_CAN_ID = 0x284
POWER_MODE_DLC = 6

POWER_MODES: dict[str, dict] = {
    "off": {
        "label": "Off",
        "verified": True,
        "can_id": POWER_MODE_CAN_ID,
        "dlc": POWER_MODE_DLC,
        "data_hex": "000000000000",
        "evidence": "platform/ota_update_stack.md, Y175 full USB update bench observation "
                    "(2026-11-17): this exact frame was sent and UART confirmed "
                    "PowerModeOff.",
    },
    "run": {
        "label": "Engine ON / Run",
        "verified": True,
        "can_id": POWER_MODE_CAN_ID,
        "dlc": POWER_MODE_DLC,
        "data_hex": "000000001000",
        "evidence": "platform/ota_update_stack.md, Y175 full USB update bench observation "
                    "(2026-11-17): this exact frame was sent and the service log showed "
                    "SystemPowerMode OFF->RUN, lifecycle ->STATE_RUN, 'PowerMode: 4 is "
                    "valid'. Cross-referenced in platform/can_network.md:65 and "
                    "platform/can_bench_experiments.md:36,309-315.",
    },
    "accessory": {
        "label": "Accessory",
        "verified": True,
        "can_id": POWER_MODE_CAN_ID,
        "dlc": POWER_MODE_DLC,
        "data_hex": "000000000800",
        "evidence": "Live bench test (2026-11-26, platform/can_bench_experiments.md): "
                    "this exact frame was sent and UART reported 'evt=evPowerModeOn', "
                    "'SystemState=Accessory (0x7)', 'st=Accessory'. Cross-checked against "
                    "UDS DID F085 (diagnostics/GM_CAN_UDS_REFERENCE.md sec 13), read back 01.",
    },
    "propulsion": {
        "label": "Propulsion",
        "verified": True,
        "can_id": POWER_MODE_CAN_ID,
        "dlc": POWER_MODE_DLC,
        "data_hex": "000000002000",
        "evidence": "Live bench test (2026-11-26, platform/can_bench_experiments.md): "
                    "this exact frame was sent and UART reported "
                    "'SystemState=Propulsion (0x6)', 'st=Propulsion' -- a distinct sibling "
                    "state under RunPropulsionAccessory, not 'run'. UDS DID F085 read back 04.",
    },
    "service": {
        "label": "Service / Technician",
        "verified": False,
        "reason": "no verified CAN frame exists for Service/Technician mode on this "
                  "platform. All four known raw values on 0x284 (0,1,2,4) are now "
                  "bench-verified as Off/Accessory/Run/Propulsion respectively (2026-11-26); "
                  "none produces a distinct Service/Technician HMI state. A historical BCM "
                  "DID F085 note elsewhere claimed 02='Service Mode', but this project's own "
                  "live F085 readback contradicts that for this platform: raw 2 reads back "
                  "F085=02 *and* independently produces UART 'SystemState=Run' -- that "
                  "historical note describes a different bench/context, not this platform.",
    },
}

# --- Transmission / gear position (PRNDL) ---------------------------------------
GEAR_RX_NOTE = (
    "CAN 0x40B (primary, DLC 5, byte4 bits5-7, 3-bit) and 0x264 (validity: byte3 bit6; "
    "fallback value: byte3 bit7 + byte4 bits0-2) are the firmware-traced PRNDL receive "
    "path (platform/can_network.md, 'PRNDL/gear receive path', corrected 2026-11-26). "
    "Live-tested 2026-11-26 (platform/can_bench_experiments.md, 'Gear/PRNDL: CAN-side "
    "send confirmed correct, no observable AAOS reaction found'): the CAN send itself is "
    "confirmed correct -- it matches the firmware's own decode-function remap exactly -- "
    "but no reaction was found across three independent channels (UART, which has no "
    "gear/PRNDL log tag at all; the visible display and the com.gm.cluster process, both "
    "silent; and a UDS C0xx telemetry sweep over raw-CAN5, which read identical values "
    "across gear states). Firmware RE (2026-11-26) explains why the UDS sweep was always "
    "going to find nothing: the decoded gear value (SRAM 0xfebd3434) is relayed to the SoC "
    "only via an internal VIP IPC record (channel 4, type 0x0C, sub 0x05), never a CAN "
    "frame or a UDS-reachable DID -- confirmed by an exhaustive reference search of the "
    "entire DID table's config block, which holds zero pointers to that SRAM page. Which "
    "internal value is Park vs. Reverse vs. Neutral vs. Drive remains unestablished, and "
    "whether AAOS actually consumes that IPC record is now the open question (not whether "
    "the CAN-side decode works, which is confirmed). No verified CAN frame exists for any "
    "gear position; every control below is scaffolding only."
)

GEAR_POSITIONS: dict[str, dict] = {
    name: {"label": label, "verified": False, "reason": GEAR_RX_NOTE}
    for name, label in (
        ("park", "Park"),
        ("reverse", "Reverse"),
        ("neutral", "Neutral"),
        ("drive", "Drive"),
    )
}

# --- Driver door (CAN 0x4DA GM_DoorAndTop) --------------------------------------
# VERIFIED, unlike gear: the DriverDoorOpen bit is a directly bench-confirmed signal.
DOOR_CAN_ID = 0x4DA
DOOR_DLC = 8
DOOR_NOTE = (
    "CAN 0x4DA (GM_DoorAndTop), DriverDoorOpen at bit 56 (byte7 bit0), 1=open / 0=closed -- "
    "BENCH-VERIFIED (platform/can_network.md:493, platform/can_bench_experiments.md:622): live "
    "open/close drove the RH850 DriverDoorOpen (event 15) / DriverDoorClosed (event 14) events. "
    "The behavioural effect is power-mode-gated: a door-open edge in Run/Propulsion caused no "
    "shutdown, but a door-open edge after PowerModeOff ended LocalInfotainment and drove "
    "display-off -> HmiInactive -> Sleep -> SoC-off. No UDS DID mirrors door state -- a live "
    "sweep (2026-11-27) of F085/F086/F087/F08C/F095 found none changed across open/closed -- so "
    "this control is send-only; the 0x4DA value still decodes in the CAN tab's Decoded signals "
    "when a frame is on the bus."
)
DOOR_STATES: dict[str, dict] = {
    "open": {
        "label": "Open", "verified": True, "can_id": DOOR_CAN_ID, "dlc": DOOR_DLC,
        "data_hex": "0000000000000001",
        "evidence": "CAN 0x4DA byte7 bit0 = 1 (DriverDoorOpen). " + DOOR_NOTE,
    },
    "closed": {
        "label": "Closed", "verified": True, "can_id": DOOR_CAN_ID, "dlc": DOOR_DLC,
        "data_hex": "0000000000000000",
        "evidence": "CAN 0x4DA byte7 bit0 = 0 (DriverDoorClosed). " + DOOR_NOTE,
    },
}

# --- Steering-wheel-switch buttons (CAN 0x526 GM_AudioInputs) --------------------
# pibench-only addition (not in the dashboard copy of this module). Two evidence tiers, both
# `verified: True` (= the frame may be built and sent, per powermode.frame_from_catalog):
#   * mute / volume_down / volume_up / released: bench-driven frames with an observed effect.
#     pibench/core/gm_bench.dbc carries the same bits (MuteHoldReset 47, VolumeDown 43,
#     VolumeUp 42), and tools/bench/bench_can/reset_vip_can.py uses the same held/released payloads.
#   * favorites_down / favorites_up / push_to_talk (b5 bits 6/5/4 = C73/C74/C75): bit position
#     from this repo's firmware C72-C77 = b5 bits 7-2 analysis (SWC_OWNER_NAMED_NOTE); button
#     NAME identified by the owner from VIP_APP firmware directly (identity not bench-proven);
#     NOT in gm_bench.dbc / decoder.py.
#   * favorites_down / favorites_up / push_to_talk / volume_down / volume_up share one VIP action
#     (owner's firmware analysis): function 0x78286 dispatches evResetLocalInfotainmentTimer, with
#     no press-duration branch (SWC_SHARED_DISPATCH_NOTE). Live 2026-12-03, for the three new bits:
#     each press caused that UART line (absent in a quiet control window) -- no named SS_SWC
#     button line. For favorites_down / favorites_up, AAOS effect is still unknown (no adb logcat
#     event observed). For push_to_talk, a follow-up live test (UART + logcat correlation, short
#     presses and a 10 s hold) DID find a clear AAOS effect: push_to_talk is GM's Call-Pickup /
#     Voice-Assistant combo button (Android KEYCODE_VOICE_ASSIST). See PUSH_TO_TALK_AAOS_NOTE in
#     pibench/core/swc.py and platform/can_network.md.
# Byte numbering is zero-based ("b5" = the sixth data byte), as for 0x20D b5 bit7 = Motorola
# start bit 47 (platform/can_bench_experiments.md).
SWC_BUTTON_CAN_ID = 0x526
SWC_BUTTON_DLC = 8
SWC_BUTTON_NOTE = (
    "CAN 0x526, DLC 8, tester -> radio; firmware Com signals C72-C77 = b5 bits 7-2 "
    "(platform/can_network.md, verified-signal table and firmware button mapping). Bench frames "
    "are SYNTHETIC: the one button bit set, every other bit zero. b5 bit7 is the VIP mute-hold "
    "reset input: firmware 0x78236 arms a sustained-condition timer while the predicate is true "
    "and a false predicate cancels the active flag and remaining ticks "
    "(runtime/boot_timing.md, 'Mute-hold reset and adb reboot boundaries (2026-11-15)')."
)
SWC_SHARED_DISPATCH_NOTE = (
    "VIP ACTION (owner's VIP firmware analysis, 2026-12-03; not otherwise documented in this "
    "repo): VIP firmware function 0x78286, on a press of any of favorites down, favorites up, "
    "push-to-talk, volume down or volume up, dispatches evResetLocalInfotainmentTimer, which "
    "resets the inactivity countdown. That handler does not measure how long the button stays "
    "pressed and has no different action for a held press: this VIP handler has no hold "
    "behavior for any of these five (no hold op exists for them here). Any repeat on a longer "
    "hold (see volume evidence) is not attributed to 0x78286."
)
SWC_OWNER_NAMED_NOTE = (
    "BIT POSITION: from this repo's own firmware analysis -- Com_ReceiveSignal direct indexing "
    "maps button inputs C72-C77 to 0x526 b5 bits 7-2 (platform/can_network.md:172), function "
    "0x78236 reads input signals 0xC72-0xC77 (runtime/boot_timing.md:307), and C72 = b5 bit7 is "
    "live-validated (runtime/boot_timing.md:339). With C72 = mute (bit7), C76 = volume down "
    "(bit3) and C77 = volume up (bit2) already named, bits 6/5/4 (C73/C74/C75) were the unnamed "
    "gap; favorites down / favorites up / push-to-talk fill exactly that gap. BUTTON NAME: "
    "identified by the owner from the radio's VIP_APP firmware (CAN transceiver code, its own "
    "known-button table) directly, not from an independent bench capture; the specific button "
    "identity is not proven by any bench observation. " + SWC_SHARED_DISPATCH_NOTE + " The named "
    "'[SS_SWC] Mute buttons pressed' log belongs to mute's 0x78236 timer-arming branch "
    "(runtime/boot_timing.md:307), so no button-specific VIP log is expected for these. "
    "CORROBORATING LIVE TEST (2026-12-03, owner's bench): a "
    "press + all-zero release of each of the three (raw can.cosend) reliably and immediately "
    "produced '[SS_LOG] evt=evResetLocalInfotainmentTimer' on the VIP UART at the send "
    "timestamp; a quiet 3 s control window with no CAN sent showed zero UART line growth, so the "
    "line is caused by the frame, not background chatter -- the observable output of the 0x78286 "
    "dispatch above. It is NOT the confirmation mute has: no named '[SS_SWC] ... buttons "
    "pressed' line -- consistent with 0x78286 having no button-specific action, not a "
    "contradiction -- and no adb logcat line specific "
    "to the signal (only unrelated background: tuner, camera, ethctrlmgr); nothing SoC/AAOS-side "
    "was independently observed to react. Whether AAOS reacts is not known either way. Unlike "
    "mute / volume_down / "
    "volume_up, it is not in gm_bench.dbc."
)
SWC_BUTTON_STATES: dict[str, dict] = {
    "mute": {
        "label": "Mute (b5 bit7, mute-hold reset input)", "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000800000",
        "evidence": "platform/can_network.md verified-signal table ('526, tester -> radio | b5 "
                    "bit 7: mute-hold reset input, DLC 8') and summary table (526 b5 bit7: "
                    "mute-hold reset): synthetic frame, all other bits zero, ~100 ms repetition "
                    "-> 'Mute buttons pressed' then 'SWC Reset Button Press detected' after "
                    "9.998 s (runtime/boot_timing.md, live CAN validation 2026-11-16). Also held "
                    "11 s in the OTA post-install sequence (platform/ota_update_stack.md). The "
                    "AAOS-side effect of a SHORT press of this bit is not bench-documented. "
                    + SWC_BUTTON_NOTE,
    },
    "volume_down": {
        "label": "Volume down (b5 bit3)", "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000080000",
        "evidence": "platform/can_network.md verified-signal table ('b5 bit 3: volume down'): "
                    "normal CAN button press/release -> AAOS diagnostic volume readback; separate "
                    "50 ms presses with all-zero releases gave 15->14->15; longer holds "
                    "repeated. " + SWC_SHARED_DISPATCH_NOTE + " (The 2026-12-03 UART check of "
                    "evResetLocalInfotainmentTimer covered favorites down / favorites up / "
                    "push-to-talk only, not this bit.) " + SWC_BUTTON_NOTE,
    },
    "volume_up": {
        "label": "Volume up (b5 bit2)", "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000040000",
        "evidence": "platform/can_network.md verified-signal table ('b5 bit 2: volume up'): "
                    "normal CAN button press/release -> AAOS diagnostic volume readback; separate "
                    "50 ms presses with all-zero releases gave 15->14->15; longer holds "
                    "repeated. " + SWC_SHARED_DISPATCH_NOTE + " (The 2026-12-03 UART check of "
                    "evResetLocalInfotainmentTimer covered favorites down / favorites up / "
                    "push-to-talk only, not this bit.) SEPARATE READER (owner's VIP firmware "
                    "analysis, 2026-12-03): volume up also has a reader at 0xBBE00 whose timeout "
                    "tracks whether the CAN signal is still being received (signal-liveness "
                    "watchdog), not how long the button is physically held; it is not a held-"
                    "button feature and no op is built on it. " + SWC_BUTTON_NOTE,
    },
    "favorites_down": {
        "label": "Favorites down (b5 bit6, C73; owner-named, partial live evidence)", "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000400000",
        "evidence": "b5 bit6 = firmware Com signal C73. " + SWC_OWNER_NAMED_NOTE + " "
                    + SWC_BUTTON_NOTE,
    },
    "favorites_up": {
        "label": "Favorites up (b5 bit5, C74; owner-named, partial live evidence)", "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000200000",
        "evidence": "b5 bit5 = firmware Com signal C74. " + SWC_OWNER_NAMED_NOTE + " "
                    + SWC_BUTTON_NOTE,
    },
    "push_to_talk": {
        "label": "Call-Pickup / Voice-Assistant (b5 bit4, C75; owner-named bit position, "
                 "AAOS effect confirmed live 2026-12-03)",
        "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000100000",
        "evidence": "b5 bit4 = firmware Com signal C75. " + SWC_OWNER_NAMED_NOTE + " "
                    + SWC_BUTTON_NOTE + " AAOS CONFIRMATION (owner's bench, 2026-12-03, live "
                    "UART + adb logcat correlation; supersedes the 'AAOS effect unknown' "
                    "language above for push_to_talk specifically -- favorites_down / "
                    "favorites_up were not retested this way): maps to Android "
                    "KEYCODE_VOICE_ASSIST via GM VHAL custom input property 289475120 "
                    "('GMVHAL: SWC KEY 1002', 'CAR.INPUT: CustomInputEvent ... "
                    "value=[1002,0,0]'); GMCarInputService.onKeyEvent logs one clean "
                    "ACTION_DOWN/repeat/ACTION_UP Android KeyEvent even though the VIP side "
                    "re-fires evResetLocalInfotainmentTimer continuously (no debounce) for the "
                    "whole duration of a held CAN frame. While held, GMCarInputService calls "
                    "isCallRinging() every repeat tick (checks CarPlay phone-projection call "
                    "state, then OnStar.OnStarCallingManager.getCallState()) -- this is GM's "
                    "Call-Pickup/Voice-Assistant combo button. Full log evidence: "
                    "pibench/core/swc.py PUSH_TO_TALK_AAOS_NOTE, platform/can_network.md.",
    },
    "released": {
        "label": "All buttons released", "verified": True,
        "can_id": SWC_BUTTON_CAN_ID, "dlc": SWC_BUTTON_DLC,
        "data_hex": "0000000000000000",
        "evidence": "platform/can_network.md verified-signal table: 'all-zero releases' after the "
                    "50 ms volume presses. For b5 bit7 this is the false predicate that cancels an "
                    "armed mute timer (runtime/boot_timing.md); the 2026-11-16 trial released the "
                    "input after reset detection. " + SWC_BUTTON_NOTE,
    },
}
