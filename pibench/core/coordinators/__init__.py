"""Coordinated (non-can0) resources: adb, T1/dumpcap, ELK/libusb, UART.

These are NOT owned in the event loop -- each is a thin supervisor over a subprocess or a
thread, so a blocking USB push / serial read / pcap never stalls the can0 keepalive + RX loop
(the whole point of the core/web split and the owned-vs-coordinated distinction). Phase 1 ships
clean seams: the shapes and the off-loop discipline are real; the bodies are minimal stubs where
the device is absent/ambiguous (noted per coordinator).
"""
from __future__ import annotations

from .adb import AdbCoordinator
from .t1 import T1Coordinator
from .elk import ElkCoordinator
from .uart import UartCoordinator


def build_coordinators(state) -> dict:
    return {
        "adb": AdbCoordinator(state),
        "t1": T1Coordinator(state),
        "elk": ElkCoordinator(state),
        "uart": UartCoordinator(state),
    }
