"""UART coordinator: RX-ONLY monitor of the RH850/VIP console.

Ground truth (Fedora Pi probe, 2026-12-01): the VIP UART is wired to a GPIO-header RX line
(pin 10 / RXD), RECEIVE-ONLY (no TX back to the VIP). The device is AMBIGUOUS: the PL011
(fe201000.serial -> ttyAMA0) is claimed by Bluetooth (hci_uart_bcm on serial0-0), and /dev has
only /dev/ttyS0 (dialout) and /dev/ttyS1 (root) -- which ttyS is the GPIO-header UART is not yet
confirmed. Per the build plan this is a CLEAN STUB: it does not open a device until the mapping
is confirmed, and it never transmits.

When wired, this is a read-only reader (direct pyserial read in a thread, OR a ser2net TCP
client) that fans console text out like the CAN observer. Lowest priority; it must never block
the loop (so: a thread, or asyncio stream to ser2net), and never write to the port.
"""
from __future__ import annotations

import os
from pathlib import Path

from .base import Coordinator

# No default device on purpose: the GPIO-header UART mapping is unconfirmed. An operator can
# pin it explicitly once confirmed (e.g. PIBENCH_UART_DEV=/dev/ttyS0) -- we never guess and open.
UART_DEV = os.environ.get("PIBENCH_UART_DEV", "")
UART_BAUD = int(os.environ.get("PIBENCH_UART_BAUD", "115200"))


class UartCoordinator(Coordinator):
    name = "uart"

    def describe(self) -> str:
        if UART_DEV:
            return f"RX-only reader on {UART_DEV} @ {UART_BAUD} (never transmits)"
        return "RX-only VIP console; device UNRESOLVED (GPIO-header ttyS mapping unconfirmed) -- stubbed"

    async def handle(self, op: str) -> dict:
        if op == "uart.status":
            return self._status()
        return {"ok": False, "error": f"uart has no op {op!r}"}

    def _status(self) -> dict:
        candidates = [p for p in ("/dev/ttyS0", "/dev/ttyS1") if Path(p).exists()]
        resolved = bool(UART_DEV and Path(UART_DEV).exists())
        self.state.update("radio", uart_resolved=resolved)
        return {
            "ok": True, "rx_only": True, "resolved": resolved,
            "device": UART_DEV or None, "baud": UART_BAUD,
            "candidates": candidates,
            "note": "RX-only (pin 10 RXD). Device unconfirmed: PL011/ttyAMA0 is held by Bluetooth; "
                    "set PIBENCH_UART_DEV once the GPIO-header ttyS is confirmed. Never transmits.",
        }
