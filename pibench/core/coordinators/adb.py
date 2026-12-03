"""adb coordinator: the radio's USB ADB (and later scrcpy) via the `adb` subprocess.

Off-loop supervisor pattern (never libadb in-process). Phase 1 implemented the read-only
`adb devices` query; this module also implements the `adb.tcp.enable` seam (switch adbd into
TCP mode over the already-authorized USB transport, then connect over T1 through a source-bound
loopback relay). scrcpy/install/shell remain future seams. The radio sleeps when can0 has no
keepalive, so an empty device list is EXPECTED, not an error, until the core's keepalive holds
the SoC awake.
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import os
import re
import shutil

from .base import Coordinator

# VLAN-5 .100 = radio/IHU on the Vehicle LAN (pibench/core/coordinators/t1.py device map;
# platform/ethernet_networking.md 3.1). The connect target for ADB-over-T1.
RADIO_T1_ADDR = "192.168.1.100"
# The verified radio adb listener reached over T1 is TCP 9040, NOT the standard 5555. The shipped
# firewall is default-deny and a listener on 5555 alone does not grant access; 9040 is the port
# proven reachable over T1 (platform/ethernet_networking.md 4.3 "Network ADB", corrected
# 2026-11-15). Never substitute 5555.
ADB_TCP_PORT = 9040
ADB_TCP_ENDPOINT = f"{RADIO_T1_ADDR}:{ADB_TCP_PORT}"
# adbd restarts when `adb tcpip` switches it to TCP mode; the retired bench reference observed ~2s
# before the TCP listener is accepting. Named, not a bare literal at the call site.
ADBD_RESTART_SETTLE_S = 2.0
# The Pi's own T1 face onto the Vehicle LAN is the VLAN-5 subinterface (end0.5). Its address is
# account/bench-specific and set via t1.vlan.up (PIBENCH_T1_VLAN5_ADDR), never here.
T1_VLAN5_ID = 5
VEHICLE_LAN = ipaddress.ip_network("192.168.1.0/24")
# Documented firewall-accepted VLAN-5 source host octets to .100:9040 (Y181 ruleset,
# platform/ethernet_networking.md section "3.1"/line 135, platform/security.md "VLAN INPUT").
# These octets are a DOCUMENTED fact, not a bench-specific value; the SPECIFIC address the operator
# assigns to end0.5 is still account-specific and comes only from the live interface, never here.
FIREWALL_VLAN5_SRC_HOSTS = (102, 104, 106, 109, 112)
# The relay listens on loopback only; `adb connect` dials it, and it forwards to the radio from an
# allow-listed source. `adb connect` has no flag to pick its own outbound source address, and the
# radio's default-deny firewall drops a connection from a non-allow-listed VLAN-5 source, so a
# direct `adb connect 192.168.1.100:9040` is silently dropped when the kernel's default source
# selection picks a non-allow-listed address off a multi-addressed end0.5. The source-bound
# loopback relay is the documented working host setup (platform/ethernet_networking.md 4.3).
RELAY_LISTEN_HOST = "127.0.0.1"

# A network (TCP) adb serial is `host:port`; a USB serial is an opaque device string.
_NET_SERIAL_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}:\d+$")


def _is_ipv4_cidr(addr: str) -> bool:
    try:
        return ipaddress.ip_interface(addr).version == 4
    except (ValueError, TypeError):
        return False


class _SourceBoundRelay:
    """A loopback TCP relay whose UPSTREAM socket is bound to an allow-listed VLAN-5 source address
    before it connects to the radio's adb listener. Recreates (not ports) the bench-proven technique
    the ad hoc Pi helper used and that platform/ethernet_networking.md 4.3 documents as the working
    host setup: `adb connect` cannot select its own source, and the radio firewall is source-gated,
    so the connection must originate from an allow-listed VLAN-5 address.

    Loopback-only listener; one independent upstream per accepted client. It lives as long as the
    adb session does (adb keeps its own TCP connection to the relay once connected), so the
    coordinator owns it and tears it down on daemon shutdown or when it is superseded. `connector`
    is a seam for tests; it defaults to asyncio.open_connection."""

    def __init__(self, source_addr: str, target_host: str, target_port: int,
                 listen_host: str = RELAY_LISTEN_HOST, connector=None) -> None:
        self.source_addr = source_addr
        self.target = (target_host, target_port)
        self.listen_host = listen_host
        self._connect = connector or asyncio.open_connection
        self._server: asyncio.AbstractServer | None = None
        self._tasks: set[asyncio.Task] = set()
        self.port: int | None = None
        self.conns = 0

    @property
    def endpoint(self) -> str:
        return f"{self.listen_host}:{self.port}"

    @property
    def running(self) -> bool:
        return self._server is not None and self._server.is_serving()

    async def start(self) -> int:
        self._server = await asyncio.start_server(self._handle, self.listen_host, 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self.port

    async def _handle(self, c_reader: asyncio.StreamReader, c_writer: asyncio.StreamWriter) -> None:
        self.conns += 1
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        up_writer = None
        try:
            up_reader, up_writer = await self._connect(
                host=self.target[0], port=self.target[1], local_addr=(self.source_addr, 0))
            await asyncio.gather(self._pipe(c_reader, up_writer),
                                 self._pipe(up_reader, c_writer))
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            for w in (up_writer, c_writer):
                if w is not None:
                    with contextlib.suppress(Exception):
                        w.close()
            if task is not None:
                self._tasks.discard(task)

    @staticmethod
    async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                writer.write(data)
                await writer.drain()
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            with contextlib.suppress(Exception):
                writer.close()

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            with contextlib.suppress(Exception):
                await self._server.wait_closed()
            self._server = None
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks.clear()


class AdbCoordinator(Coordinator):
    name = "adb"

    def __init__(self, state) -> None:
        super().__init__(state)
        self.adb = os.environ.get("ADB", shutil.which("adb") or "/usr/bin/adb")
        self._relay: _SourceBoundRelay | None = None

    def describe(self) -> str:
        return (f"`{self.adb} devices` (read-only) + adb.tcp.enable "
                f"(USB->source-bound relay->T1 TCP {ADB_TCP_PORT})")

    async def handle(self, op: str) -> dict:
        if op == "adb.devices":
            return await self._devices()
        return {"ok": False, "error": f"adb has no op {op!r}"}

    async def shutdown(self) -> None:
        """Tear the relay down (daemon shutdown). Drops the adb-over-TCP session with it."""
        await self._stop_relay()

    async def _stop_relay(self) -> None:
        if self._relay is not None:
            with contextlib.suppress(Exception):
                await self._relay.stop()
            self._relay = None

    # ----- device listing (shared by adb.devices and adb.tcp.enable) ----------------------

    async def _list_devices(self) -> dict:
        """Parse `adb devices -l` once. Returns {"ok": True, "devices": [...]} or, when adb cannot
        be run / no device is attached, {"ok": False, ...}. Each device carries its transport
        ("usb" vs "network") classified from the serial. The single source of truth for both
        adb.devices and the adb.tcp.enable preconditions -- no second, divergent query."""
        r = await self._run([self.adb, "devices", "-l"], timeout=8.0)
        if not r.get("ok"):
            return {"ok": False, "devices": [],
                    "note": "adb unavailable or no device (expected while the radio is asleep)",
                    "detail": r.get("error") or r.get("stderr")}
        devices = []
        for line in r["stdout"].splitlines()[1:]:
            line = line.strip()
            if not line or "\t" not in line and " " not in line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                serial = parts[0]
                devices.append({"serial": serial, "state": parts[1],
                                "detail": " ".join(parts[2:]),
                                "transport": "network" if _NET_SERIAL_RE.match(serial) else "usb"})
        return {"ok": True, "devices": devices}

    async def _devices(self) -> dict:
        r = await self._list_devices()
        if not r.get("ok"):
            return {"ok": False, "devices": [], "note": r.get("note"), "detail": r.get("detail")}
        devices = r["devices"]
        self.state.update("radio", adb_count=len(devices))
        return {"ok": True, "devices": devices, "count": len(devices)}

    # ----- adb.tcp.enable: USB-authorized adbd -> TCP mode -> source-bound relay -> connect ----

    async def tcp_enable(self, t1) -> dict:
        """Switch the USB-authorized device's adbd into TCP mode on the radio's verified T1 listener
        (port 9040), then connect to it from the Pi THROUGH a source-bound loopback relay.

        `adb tcpip` can only be issued over an already-authorized transport (USB here); it cannot
        be bootstrapped from a T1-only cold state. The connect cannot be made directly: `adb connect`
        has no flag to choose its outbound source address, and the radio's default-deny firewall
        drops a VLAN-5 connection whose source is not allow-listed, which is what the kernel's
        default source selection can pick off a multi-addressed end0.5. So the connect goes through a
        local relay whose upstream socket is bound to an allow-listed VLAN-5 source -- the documented
        working host setup (platform/ethernet_networking.md 4.3). Port/target/settle trace to that
        doc and coordinators/t1.py, not to a guess.

        Non-destructive: adbd restarts in TCP mode and writes no persistent state; it is reversible
        via `adb usb`, a USB reconnect, or a power cycle. The gate (energized + radio-responding) is
        applied by the daemon before this runs; the two preconditions below are checked here and
        each returns ok=False with a specific error -- nothing is run until both hold.

        `t1` is the T1Coordinator; its own t1.status surface is the read-only source for the VLAN-5
        interface check and the allow-listed source address the relay binds. No interface is ever
        created, addressed, or brought up by this op."""
        steps: list[dict] = []

        listed = await self._list_devices()
        if not listed.get("ok"):
            return {"ok": False, "endpoint": ADB_TCP_ENDPOINT,
                    "error": "adb could not list devices: "
                             + (listed.get("detail") or listed.get("note") or "unknown"),
                    "steps": steps}
        devices = listed["devices"]

        # Idempotency: a live, authorized adb network session already reaching the radio -- either
        # directly (serial 192.168.1.100:9040, e.g. established out of band) or through this
        # coordinator's own still-running relay (serial 127.0.0.1:<relay port>). Our relay port is
        # ephemeral, so the live endpoint is read from the relay we own, not assumed. If present,
        # adbd is already in TCP mode and connected -- tcpip/connect are not re-run.
        live_eps = {ADB_TCP_ENDPOINT}
        if self._relay is not None and self._relay.running:
            live_eps.add(self._relay.endpoint)
        existing = next((d for d in devices
                         if d["state"] == "device" and d["transport"] == "network"
                         and d["serial"] in live_eps), None)
        if existing is not None:
            return {"ok": True, "already_connected": True, "endpoint": ADB_TCP_ENDPOINT,
                    "device": existing, "adb_serial": existing["serial"], "steps": steps,
                    "note": f"a live adb transport ({existing['serial']}) already reaches the radio; "
                            "tcpip/connect not re-run"}

        # Precondition a: an already-authorized USB device in "device" state.
        usb = next((d for d in devices
                    if d["transport"] == "usb" and d["state"] == "device"), None)
        if usb is None:
            return {"ok": False, "endpoint": ADB_TCP_ENDPOINT, "devices": devices,
                    "error": "no USB adb device in 'device' state. `adb tcpip` requires an already-"
                             "authorized USB transport (it cannot be bootstrapped over T1 alone): "
                             "connect the radio over USB and accept the on-device adb authorization "
                             f"prompt first ({len(devices)} device(s) seen)."}

        # Precondition b: a usable T1 VLAN-5 interface, up, carrying an allow-listed source address.
        v5 = await self._t1_vlan5(t1)
        if not v5.get("ok"):
            return {"ok": False, "endpoint": ADB_TCP_ENDPOINT, "usb_serial": usb["serial"],
                    "error": v5["error"], "t1": v5.get("detail")}
        source = v5["source"]

        # Step 1: switch adbd to TCP mode on 9040 over USB.
        tcp = await self._run([self.adb, "-s", usb["serial"], "tcpip", str(ADB_TCP_PORT)],
                              timeout=10.0)
        steps.append({"step": "tcpip", "port": ADB_TCP_PORT, "serial": usb["serial"],
                      "ok": bool(tcp.get("ok")), "rc": tcp.get("rc"), "output": self._out(tcp)})
        if not tcp.get("ok"):
            return {"ok": False, "endpoint": ADB_TCP_ENDPOINT, "usb_serial": usb["serial"],
                    "steps": steps,
                    "error": f"`adb tcpip {ADB_TCP_PORT}` failed; adbd was not switched to TCP "
                             "mode, so the relay/connect were not started. Nothing further was run."}

        await asyncio.sleep(ADBD_RESTART_SETTLE_S)  # adbd restart window, bench-observed

        # Step 2: start the source-bound loopback relay (supersede any prior one we own).
        await self._stop_relay()
        relay = _SourceBoundRelay(source, RADIO_T1_ADDR, ADB_TCP_PORT)
        try:
            await relay.start()
        except OSError as e:
            steps.append({"step": "relay", "ok": False,
                          "error": f"could not start loopback relay: {type(e).__name__}: {e}"})
            return {"ok": False, "endpoint": ADB_TCP_ENDPOINT, "usb_serial": usb["serial"],
                    "steps": steps, "error": "the source-bound relay failed to start; "
                    "adbd is in TCP mode but no connection was made."}
        self._relay = relay
        steps.append({"step": "relay", "ok": True, "listen": relay.endpoint, "source": source,
                      "target": ADB_TCP_ENDPOINT})

        # Step 3: connect adb to the LOCAL relay (not the radio directly); the relay forwards from
        # the allow-listed source.
        con = await self._run([self.adb, "connect", relay.endpoint], timeout=10.0)
        out = self._out(con)
        low = out.lower()
        # `adb connect` can exit 0 even on "unable to connect"/"failed to connect": require the
        # success banner and the absence of a failure word.
        connected = (bool(con.get("ok")) and "connected to" in low
                     and not any(w in low for w in ("failed", "unable", "cannot", "refused")))
        steps.append({"step": "connect", "endpoint": relay.endpoint, "ok": connected,
                      "rc": con.get("rc"), "output": out})
        if not connected:
            # Do not leak a relay for a failed connect.
            await self._stop_relay()
            return {"ok": False, "endpoint": ADB_TCP_ENDPOINT, "usb_serial": usb["serial"],
                    "steps": steps,
                    "error": f"`adb connect {relay.endpoint}` did not establish a session through "
                             "the source-bound relay; the relay was stopped."}
        return {"ok": True, "endpoint": ADB_TCP_ENDPOINT, "adb_serial": relay.endpoint,
                "usb_serial": usb["serial"], "settle_s": ADBD_RESTART_SETTLE_S,
                "relay": {"listen": relay.endpoint, "source": source, "target": ADB_TCP_ENDPOINT},
                "steps": steps}

    async def _t1_vlan5(self, t1) -> dict:
        """Read-only: via the T1 coordinator's own t1.status, confirm an end0.5 VLAN-5 subinterface
        is up and carries an IPv4 address that is in the documented VLAN-5 firewall allow-list, and
        return that address as the relay's bind source. Never creates/addresses an interface. The
        allow-list OCTETS are documented (not bench-specific); the specific address is read from the
        live interface (the operator set it via t1.vlan.up). On failure returns a specific error."""
        advise = (f"bring the Pi's T1 VLAN-5 face up with an allow-listed source address first: "
                  f"`t1.vlan.up id={T1_VLAN5_ID} addr=<allowed>/24`. The radio's default-deny "
                  f"firewall accepts VLAN-5 sources "
                  f"{'/'.join('.' + str(h) for h in FIREWALL_VLAN5_SRC_HOSTS)} to "
                  f"{RADIO_T1_ADDR}:{ADB_TCP_PORT}; the specific address is account/bench-specific "
                  "and is never set by this op.")
        try:
            st = await t1.handle("t1.status", {})
        except Exception as e:  # noqa: BLE001 -- surface, never raise into the op
            return {"ok": False,
                    "error": f"could not read T1 status ({type(e).__name__}: {e}); {advise}"}
        if not st.get("ok") or not st.get("present"):
            return {"ok": False, "error": f"T1 parent interface is not present; {advise}",
                    "detail": st}
        vlans = st.get("vlans")
        if vlans is None:
            return {"ok": False,
                    "error": "T1 subinterfaces could not be enumerated (ip JSON unavailable), so "
                             f"the VLAN-{T1_VLAN5_ID} precondition cannot be confirmed; {advise}",
                    "detail": st}
        v5 = next((v for v in vlans if v.get("vlan") == T1_VLAN5_ID), None)
        if v5 is None:
            return {"ok": False,
                    "error": f"no T1 VLAN-{T1_VLAN5_ID} subinterface (end0.{T1_VLAN5_ID}) is up; "
                             f"{advise}"}
        state = str(v5.get("operstate") or v5.get("link") or "").upper()
        if state not in ("UP", "UNKNOWN"):
            return {"ok": False,
                    "error": f"T1 VLAN-{T1_VLAN5_ID} subinterface ({v5.get('name')}) is not up "
                             f"(operstate={v5.get('operstate')!r}); {advise}"}
        ipv4 = [a for a in (v5.get("addresses") or []) if _is_ipv4_cidr(a)]
        if not ipv4:
            return {"ok": False,
                    "error": f"T1 VLAN-{T1_VLAN5_ID} subinterface ({v5.get('name')}) has no IPv4 "
                             f"address; {advise}"}
        allowed = []
        for a in ipv4:
            host = ipaddress.ip_interface(a).ip
            if host in VEHICLE_LAN and host.packed[-1] in FIREWALL_VLAN5_SRC_HOSTS:
                allowed.append(str(host))
        if not allowed:
            found = ", ".join(ipv4)
            return {"ok": False,
                    "error": f"none of end0.{T1_VLAN5_ID}'s IPv4 addresses ({found}) is in the "
                             f"documented VLAN-{T1_VLAN5_ID} firewall allow-list "
                             f"{'/'.join('.' + str(h) for h in FIREWALL_VLAN5_SRC_HOSTS)}. "
                             "`adb connect` cannot pick its own source and a non-allow-listed "
                             f"source is dropped by the default-deny firewall; {advise}"}
        return {"ok": True, "iface": v5.get("name"), "addresses": ipv4,
                "source": allowed[0], "allowed": allowed}

    @staticmethod
    def _out(r: dict) -> str:
        return ((r.get("stdout") or "") + (r.get("stderr") or "")).strip() or (r.get("error") or "")
