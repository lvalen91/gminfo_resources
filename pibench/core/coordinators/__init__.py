"""Coordinated (non-can0) resources: adb, T1/dumpcap, AVB decode, ELK/libusb, UART, 12V plug.

These are NOT owned in the event loop -- each is a thin supervisor over a subprocess or a
thread, so a blocking USB push / serial read / pcap never stalls the can0 keepalive + RX loop
(the whole point of the core/web split and the owned-vs-coordinated distinction). Phase 1 ships
clean seams: the shapes and the off-loop discipline are real; the bodies are minimal stubs where
the device is absent/ambiguous (noted per coordinator).
"""
from __future__ import annotations

from .adb import AdbCoordinator
from .t1 import T1Coordinator
from .avb import AvbCoordinator
from .elk import ElkCoordinator
from .calibration import CalCoordinator
from .uart import UartCoordinator
from .plug import PlugCoordinator


def build_coordinators(state, manager=None) -> dict:
    # elk and cal both get the CanBusManager: their lease-wrapped ops YIELD the exclusive can0 lease
    # to a bench_can subprocess (keepalive pauses) for the ISO-TP/XCP/UDS transaction.
    # avb only decodes captures; it reaches the wire solely through the T1 coordinator's own
    # receive-only t1.capture.* (it is handed that instance for capture ids / snapshots).
    t1 = T1Coordinator(state)
    return {
        "adb": AdbCoordinator(state),
        "t1": t1,
        "avb": AvbCoordinator(state, t1=t1),
        "elk": ElkCoordinator(state, manager=manager),
        "cal": CalCoordinator(state, manager=manager),
        "uart": UartCoordinator(state),
        "plug": PlugCoordinator(state),
    }
