"""Base for coordinated resources: a subprocess/thread supervisor kept OFF the event loop."""
from __future__ import annotations

import asyncio
import contextlib


class Coordinator:
    name = "base"

    def __init__(self, state) -> None:
        self.state = state

    def describe(self) -> str:
        raise NotImplementedError

    async def handle(self, op: str) -> dict:
        raise NotImplementedError

    @staticmethod
    async def _run(argv: list[str], timeout: float = 10.0) -> dict:
        """Run a short command off the loop. Never raises; returns rc/out/err."""
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        except (FileNotFoundError, OSError) as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "argv": argv}
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
            return {"ok": False, "error": f"timeout after {timeout}s", "argv": argv}
        return {"ok": proc.returncode == 0, "rc": proc.returncode,
                "stdout": out.decode(errors="replace"), "stderr": err.decode(errors="replace")}
