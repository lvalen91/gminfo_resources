"""Driver-door control: catalog + one-shot send of the VERIFIED 0x4DA frame.

Data: vehicle_state.DOOR_STATES (CAN 0x4DA GM_DoorAndTop, DLC 8, DriverDoorOpen = byte7 bit0;
`open` = 0000000000000001, `closed` = 0000000000000000 -- both bench-verified, see DOOR_NOTE).
Same zero-guessing rule as the power modes: the frame is built by powermode.frame_from_catalog
from a `verified: True` entry and nothing else; an unknown state is refused, nothing is sent.

It is a ONE-SHOT co-send (an edge), not a repeat: the old dashboard sent it once too. It goes
out on the co-send lane next to the keepalive and requires the bench to be energized (enforced
by the lifecycle). The last state sent is kept in state['door'] so it is visible and -- only
with auto-restore ON -- re-sent after a restart.

RISK carried from the bench notes (also returned by the catalog and by every send): a door-open
edge while the power mode is Off drives display-off -> HmiInactive -> Sleep -> SoC off; in
Run/Propulsion it causes no shutdown.
"""
from __future__ import annotations

import time

from . import vehicle_state
from .powermode import frame_from_catalog
from .profile import Frame

RISK = ("A door-open edge while the power mode is Off drives display-off -> HmiInactive -> "
        "Sleep -> SoC off (bench-observed); no shutdown in Run/Propulsion.")


class DoorRefused(ValueError):
    """Unknown or unverified door state; nothing was transmitted."""


def catalog() -> dict:
    states = []
    for name, spec in vehicle_state.DOOR_STATES.items():
        states.append({"name": name, **spec, "id_hex": f"{spec['can_id']:03X}",
                       "transmittable": bool(spec.get("verified")) and "data_hex" in spec})
    return {"states": states, "can_id": f"{vehicle_state.DOOR_CAN_ID:03X}",
            "dlc": vehicle_state.DOOR_DLC, "note": vehicle_state.DOOR_NOTE, "risk": RISK,
            "lane": "one-shot co-send (keepalive never paused)",
            "source": "vehicle_state.DOOR_STATES"}


def verified_frame(state: str) -> tuple[Frame, dict]:
    return frame_from_catalog(vehicle_state.DOOR_STATES, state, kind="door state",
                              can_id=vehicle_state.DOOR_CAN_ID, dlc=vehicle_state.DOOR_DLC,
                              refused=DoorRefused)


class DoorControl:
    def __init__(self, manager, state) -> None:
        self.manager = manager
        self.state = state
        self.last: dict = {"state": None}
        self.state.set("door", dict(self.last))

    def status(self) -> dict:
        return dict(self.last)

    def clear(self) -> None:
        self.last = {"state": None}
        self.state.set("door", dict(self.last))

    async def send(self, door_state: str) -> dict:
        """Co-send the verified frame for `door_state` once. Raises DoorRefused untransmitted."""
        frame, spec = verified_frame(door_state)
        if self.manager.keepalive_outstanding:
            # nothing is ACKing: the frame would sit in the adapter and go out as a LATE door
            # edge whenever the radio comes back. An edge must be sent now or not at all.
            return {"ok": False, "door": door_state, "label": spec["label"], "risk": RISK,
                    "error": "nothing is ACKing (keepalive frame outstanding); not queued"}
        r = await self.manager.cosend(frame)
        if r.get("ok"):
            self.last = {"state": door_state, "label": spec["label"], "id": f"{frame.can_id:03X}",
                         "data": frame.data.hex(), "sent_wt": round(time.time(), 3)}
            self.state.set("door", dict(self.last))
        return {**r, "door": door_state, "label": spec["label"], "risk": RISK}
