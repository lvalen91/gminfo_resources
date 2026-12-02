"""ELK / radio-USB coordinator: pyusb/libusb fastboot work runs as a SUBPROCESS, and the daemon
YIELDS the can0 TX lease to it for any CAN-side step (ISO-TP ELK entry).

Why off-loop: elk_raw_boot.py streams tens of MB block-by-block over blocking libusb calls -- on
the core's single event loop that would freeze the keepalive and RX fan-out. So ELK is always a
subprocess (tools/bench/bench_can/can0_elk.py / elk_raw_boot.py), supervised here. The CAN ELK
entry needs tx_padding=0x00 on its ISO-TP stack (the VIP ignores unpadded single frames) -- that
fix already lives in can0_elk.py and must be preserved when this seam is wired.

Phase 1: probe only (non-destructive). Entry/boot are token-gated future seams; when wired, the
flow is: acquire the core's exclusive lease (keepalive pauses) -> run the subprocess -> release.
"""
from __future__ import annotations

from .base import Coordinator

ELK_USB = (0x8087, 0x09EF)   # gminfo37 radio in fastboot/ADB composite
ELK_IFACE_SIG = (0xFF, 0x42, 0x03)   # FF/42/03 = ELK fastboot (FF/42/01 = normal AAOS ADB)


class ElkCoordinator(Coordinator):
    name = "elk"

    def describe(self) -> str:
        return (f"probe USB {ELK_USB[0]:04X}:{ELK_USB[1]:04X} for the ELK iface; entry/boot are "
                "token-gated subprocess seams that take the can0 lease (keepalive pauses)")

    async def handle(self, op: str) -> dict:
        if op == "elk.probe":
            return await self._probe()
        return {"ok": False, "error": f"elk has no op {op!r}"}

    async def _probe(self) -> dict:
        """Non-destructive: is the radio USB present, and does it expose the ELK fastboot iface?
        Uses lsusb (no pyusb dependency in the core) -- the real libusb probe is a subprocess seam."""
        r = await self._run(["lsusb", "-d", f"{ELK_USB[0]:04x}:{ELK_USB[1]:04x}"], timeout=5.0)
        present = bool(r.get("ok") and r.get("stdout", "").strip())
        self.state.update("radio", usb_present=present)
        return {"ok": True, "usb_present": present,
                "vid_pid": f"{ELK_USB[0]:04X}:{ELK_USB[1]:04X}",
                "note": "iface-class detail (FF/42/03=ELK) needs the libusb subprocess seam; "
                        "lsusb only confirms the device is enumerated",
                "detail": r.get("stdout", "").strip() or r.get("error")}
