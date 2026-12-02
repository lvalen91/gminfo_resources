"""Bench 12V plug coordinator: hard power for the radio via a Matter smart plug (`chip-tool`).

The radio's 12V supply sits behind a Matter on/off plug that was commissioned with chip-tool. This
switches the RADIO's power, not the Pi: the daemon stays up across a cut. It is the last-resort
recovery when a wake / reset will not bring the radio back, so these ops are deliberately
INDEPENDENT of the energized / radio-responding state; the ones that can cut power need only an
explicit confirm token (enforced in the daemon).

chip-tool is a slow, very verbose subprocess (a Matter session takes roughly 5-25 s), so every
call runs off the event loop with a generous timeout and one at a time (an asyncio lock: two
chip-tool instances would also fight over the same key-value store). Nothing here runs on its
own: chip-tool is only ever started by a plug.* op, never by `status`.

Config is environment-only (nothing bench-specific is committed):
  PIBENCH_CHIP_TOOL      chip-tool binary (default: `chip-tool` on PATH). It must be the chip-tool
                         of the account that commissioned the plug.
  PIBENCH_CHIP_STORAGE   optional: passed as `--storage-directory <dir>` when the daemon user is
                         not the account whose chip-tool key-value store holds the pairing.
  PIBENCH_PLUG_NODE      Matter node id (default 315)
  PIBENCH_PLUG_ENDPOINT  endpoint (default 1)
  PIBENCH_PLUG_TIMEOUT   per-command timeout in seconds (default 40)

Ops:
  plug.read    `chip-tool onoff read on-off <node> <ep>` -> {ok, on}. Non-destructive.
  plug.on      `chip-tool onoff on <node> <ep>`. Restorative, no confirm.
  plug.off     `chip-tool onoff off <node> <ep>`. DESTRUCTIVE (hard-cuts 12V): confirm-gated.
  plug.toggle  `chip-tool onoff toggle <node> <ep>` then a read. Confirm-gated (may cut power).
  plug.cycle   off -> wait `delay` s (default 5, 1..60) -> on. Confirm-gated recovery.

Each successful op records the known state as state["bench"]["powered_12v"].
"""
from __future__ import annotations

import asyncio
import os
import re
import time

from .base import Coordinator

DEFAULT_NODE = 315
DEFAULT_ENDPOINT = 1
DEFAULT_TIMEOUT_S = 40.0
CYCLE_DELAY_DEFAULT_S = 5.0
CYCLE_DELAY_MIN_S, CYCLE_DELAY_MAX_S = 1.0, 60.0

# The attribute report: "... [TOO]   OnOff: TRUE" and, in the data dump, "Data = true,".
_ONOFF_RE = re.compile(r"\bOnOff:\s*(TRUE|FALSE)\b", re.IGNORECASE)
_DATA_RE = re.compile(r"\bData\s*=\s*(true|false)\b", re.IGNORECASE)
_FAIL_RE = re.compile(r"Run command failure[^\n]{0,200}|CHIP Error 0x(?!0+\b)[0-9A-Fa-f]+[^\n]{0,80}"
                      r"|CHIP_ERROR_[A-Z_]+")


class PlugRefused(ValueError):
    """A request rejected by validation; chip-tool was not run."""


def parse_onoff(text: str) -> bool | None:
    """The on/off value from chip-tool's read output, or None if it carries no result line."""
    m = _ONOFF_RE.search(text or "") or _DATA_RE.search(text or "")
    return None if m is None else m.group(1).lower() == "true"


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        n = int(raw.strip(), 0)
    except ValueError:
        raise PlugRefused(f"{name}={raw!r} is not an integer") from None
    if not lo <= n <= hi:
        raise PlugRefused(f"{name}={n} is outside {lo}..{hi}")
    return n


def _tail(s, n: int = 600):
    s = (s or "").strip()
    return s if len(s) <= n else "..." + s[-n:]


class PlugCoordinator(Coordinator):
    name = "plug"

    def __init__(self, state) -> None:
        super().__init__(state)
        self._lock = asyncio.Lock()

    # ----- config (read at call time so a changed environment / test patch is honoured) ---
    @staticmethod
    def _chip_tool() -> str:
        return os.environ.get("PIBENCH_CHIP_TOOL") or "chip-tool"

    @staticmethod
    def _timeout() -> float:
        try:
            return max(5.0, float(os.environ.get("PIBENCH_PLUG_TIMEOUT") or DEFAULT_TIMEOUT_S))
        except ValueError:
            return DEFAULT_TIMEOUT_S

    def _argv(self, *verb: str) -> list[str]:
        node = _env_int("PIBENCH_PLUG_NODE", DEFAULT_NODE, 1, 2**64 - 1)
        ep = _env_int("PIBENCH_PLUG_ENDPOINT", DEFAULT_ENDPOINT, 0, 65535)
        argv = [self._chip_tool(), "onoff", *verb, str(node), str(ep)]
        storage = os.environ.get("PIBENCH_CHIP_STORAGE")
        if storage:
            argv += ["--storage-directory", storage]
        return argv

    def describe(self) -> str:
        return (f"bench 12V Matter plug via `{os.path.basename(self._chip_tool())} onoff` "
                "(plug.read / plug.on; plug.off / plug.toggle / plug.cycle are DESTRUCTIVE and "
                "confirm-gated); chip-tool runs off-loop, only on a plug.* op")

    # ----- one chip-tool run ----------------------------------------------------------------
    async def _chip(self, *verb: str) -> dict:
        """Run one `chip-tool onoff ...` command. Never raises (bar PlugRefused from bad env)."""
        argv = self._argv(*verb)
        t0 = time.monotonic()
        r = await self._run(argv, timeout=self._timeout())
        text = (r.get("stdout") or "") + "\n" + (r.get("stderr") or "")
        out = {"ok": bool(r.get("ok")), "argv": argv, "rc": r.get("rc"), "text": text,
               "elapsed_s": round(time.monotonic() - t0, 2)}
        if not out["ok"]:
            fail = _FAIL_RE.search(text)
            out["error"] = r.get("error") or (
                f"chip-tool failed (rc {r.get('rc')})" + (f": {fail.group(0)}" if fail else ""))
            if "FileNotFoundError" in str(r.get("error")):
                out["error"] += ("; set PIBENCH_CHIP_TOOL to the chip-tool of the account that "
                                 "commissioned the plug")
        elif _FAIL_RE.search(text) and parse_onoff(text) is None:
            out["ok"] = False
            out["error"] = f"chip-tool reported {_FAIL_RE.search(text).group(0)}"
        return out

    def _record(self, on: bool) -> None:
        self.state.update("bench", powered_12v=on, powered_12v_at=time.time())

    @staticmethod
    def _step(name: str, r: dict, **extra) -> dict:
        s = {"step": name, "ok": r["ok"], "argv": r["argv"], "rc": r.get("rc"),
             "elapsed_s": r.get("elapsed_s"), **extra}
        if not r["ok"]:
            s["error"] = r.get("error")
            s["raw"] = _tail(r.get("text"))
        return s

    async def _read_locked(self) -> dict:
        r = await self._chip("read", "on-off")
        on = parse_onoff(r["text"]) if r["ok"] else None
        if r["ok"] and on is None:
            r["ok"] = False
            r["error"] = "chip-tool output carried no OnOff / Data result line"
        if on is not None:
            self._record(on)
        return self._step("read", r, on=on)

    async def _set_locked(self, verb: str) -> dict:
        r = await self._chip(verb)
        if r["ok"]:
            self._record(verb == "on")
        return self._step(verb, r, **({"on": verb == "on"} if r["ok"] else {}))

    # ----- ops ------------------------------------------------------------------------------
    async def handle(self, op: str, req: dict | None = None) -> dict:
        fn = {"plug.read": self.read, "plug.on": self.on}.get(op)
        if fn is None:
            return {"ok": False, "error": f"plug has no ungated op {op!r}"}
        return await self._guarded(fn())

    @staticmethod
    async def _guarded(coro) -> dict:
        try:
            return await coro
        except PlugRefused as e:
            return {"ok": False, "refused": True, "error": str(e)}

    async def read(self) -> dict:
        async with self._lock:
            s = await self._read_locked()
        return {"ok": s["ok"], "destructive": False, "on": s.get("on"),
                **{k: s[k] for k in ("argv", "rc", "elapsed_s", "error", "raw") if k in s}}

    async def on(self) -> dict:
        async with self._lock:
            s = await self._set_locked("on")
        return {"ok": s["ok"], "destructive": False, "on": s.get("on"),
                **{k: s[k] for k in ("argv", "rc", "elapsed_s", "error", "raw") if k in s}}

    async def off(self) -> dict:
        """DESTRUCTIVE: hard-cuts 12V. The daemon has already enforced the confirm token."""
        async with self._lock:
            s = await self._set_locked("off")
        return {"ok": s["ok"], "destructive": True, "on": s.get("on"),
                **{k: s[k] for k in ("argv", "rc", "elapsed_s", "error", "raw") if k in s}}

    async def toggle(self) -> dict:
        """DESTRUCTIVE candidate (may cut power). chip-tool's toggle reply carries no value, so
        the resulting state comes from a follow-up read."""
        async with self._lock:
            t = await self._chip("toggle")
            steps = [self._step("toggle", t)]
            on = parse_onoff(t["text"]) if t["ok"] else None
            if t["ok"] and on is not None:
                self._record(on)
            elif t["ok"]:
                rd = await self._read_locked()
                steps.append(rd)
                on = rd.get("on")
        out = {"ok": t["ok"], "destructive": True, "on": on, "steps": steps}
        if not t["ok"]:
            out["error"] = t.get("error")
        elif on is None:
            out["note"] = "toggle sent, but the follow-up read failed: resulting state unknown"
        return out

    async def cycle(self, delay=None) -> dict:
        """DESTRUCTIVE recovery: off -> wait -> on. If the `off` fails nothing else is done; if
        the `on` fails the result says loudly that 12V is still OFF."""
        d = self.cycle_delay(delay)
        steps = []
        async with self._lock:
            off = await self._set_locked("off")
            steps.append(off)
            if not off["ok"]:
                return {"ok": False, "destructive": True, "on": None, "delay_s": d, "steps": steps,
                        "error": f"off failed, power left as it was: {off.get('error')}"}
            await asyncio.sleep(d)
            on = await self._set_locked("on")
            steps.append(on)
        out = {"ok": on["ok"], "destructive": True, "on": True if on["ok"] else False,
               "delay_s": d, "steps": steps}
        if not on["ok"]:
            out["error"] = (f"12V is OFF: the plug was switched off but switching it back on "
                            f"failed ({on.get('error')}); run plug.on")
        return out

    @staticmethod
    def cycle_delay(delay=None) -> float:
        if delay is None or str(delay).strip() == "":
            return CYCLE_DELAY_DEFAULT_S
        try:
            d = float(str(delay).strip())
        except ValueError:
            raise PlugRefused(f"delay must be a number of seconds, got {delay!r}") from None
        if not CYCLE_DELAY_MIN_S <= d <= CYCLE_DELAY_MAX_S:      # also rejects nan
            raise PlugRefused(f"delay must be within {CYCLE_DELAY_MIN_S:g}.."
                              f"{CYCLE_DELAY_MAX_S:g} s, got {delay!r}")
        return d
