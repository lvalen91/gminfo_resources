"""T1 (automotive BroadR-Reach) coordinator: raw capture on the Pi's built-in eth (end0).

end0 is the T1 adapter: UP with carrier but NO IP (raw L2). Capture is a `dumpcap` subprocess
(Wireshark's engine; CAP_NET_RAW via the `wireshark` group, no sudo), never in-loop. Phase 1
reports link/interface status only; the dumpcap capture lifecycle is a future seam modeled on
tools/bench/pi_dashboard/backend/capture.py (its own process, out of the daemon's cgroup).
"""
from __future__ import annotations

import os

from .base import Coordinator

T1_IFACE = os.environ.get("PIBENCH_T1_IFACE", "end0")


class T1Coordinator(Coordinator):
    name = "t1"

    def describe(self) -> str:
        return f"link status of {T1_IFACE}; dumpcap capture lifecycle is a future seam"

    async def handle(self, op: str) -> dict:
        if op == "t1.status":
            return await self._status()
        return {"ok": False, "error": f"t1 has no op {op!r}"}

    async def _status(self) -> dict:
        r = await self._run(["ip", "-br", "link", "show", "dev", T1_IFACE], timeout=5.0)
        if not r.get("ok"):
            return {"ok": False, "iface": T1_IFACE, "present": False,
                    "note": "interface not found (ok off-Pi)", "detail": r.get("error")}
        state = r["stdout"].split()[1] if len(r["stdout"].split()) > 1 else "?"
        up = state.upper() in ("UP", "UNKNOWN")
        self.state.update("radio", t1_link=state)
        return {"ok": True, "iface": T1_IFACE, "present": True, "link": state, "up": up,
                "note": "raw BroadR-Reach, no IP by design; capture via dumpcap subprocess"}
