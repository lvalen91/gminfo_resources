"""adb coordinator: the radio's USB ADB (and later scrcpy) via the `adb` subprocess.

Off-loop supervisor pattern (never libadb in-process). Phase 1 implements the read-only
`adb devices` query; scrcpy/install/shell are future seams. The radio sleeps when can0 has no
keepalive, so an empty device list is EXPECTED, not an error, until the core's keepalive holds
the SoC awake.
"""
from __future__ import annotations

import os
import shutil

from .base import Coordinator


class AdbCoordinator(Coordinator):
    name = "adb"

    def __init__(self, state) -> None:
        super().__init__(state)
        self.adb = os.environ.get("ADB", shutil.which("adb") or "/usr/bin/adb")

    def describe(self) -> str:
        return f"`{self.adb} devices` (read-only); scrcpy/install are future seams"

    async def handle(self, op: str) -> dict:
        if op == "adb.devices":
            return await self._devices()
        return {"ok": False, "error": f"adb has no op {op!r}"}

    async def _devices(self) -> dict:
        r = await self._run([self.adb, "devices", "-l"], timeout=8.0)
        if not r.get("ok"):
            return {"ok": False, "devices": [], "note": "adb unavailable or no device "
                    "(expected while the radio is asleep)", "detail": r.get("error") or r.get("stderr")}
        devices = []
        for line in r["stdout"].splitlines()[1:]:
            line = line.strip()
            if not line or "\t" not in line and " " not in line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                devices.append({"serial": parts[0], "state": parts[1],
                                "detail": " ".join(parts[2:])})
        self.state.update("radio", adb_count=len(devices))
        return {"ok": True, "devices": devices, "count": len(devices)}
