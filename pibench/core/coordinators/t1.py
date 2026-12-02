"""T1 (automotive BroadR-Reach) coordinator: VLAN-aware link state + dumpcap capture on end0.

end0 (the Pi's built-in Ethernet) is the T1 adapter: UP with carrier but NO IP (raw L2). The
radio runs 802.1Q VLANs over it (reference only, see platform/ethernet_networking.md section 3;
nothing below is derived from these facts and no host address is baked in):

  VLAN 5 = Vehicle LAN 192.168.1.0/24. Device map: .100 radio/IHU, .101 ADB, .102 TCP_ETH,
           .103 AMP_ETH, .106 IPC, .107 CGM host, .112 CGM_ETH. A bench host must use a .1.x
           address that is NOT in that map; it comes from the op's `addr` argument (or the
           PIBENCH_T1_VLAN5_ADDR environment default), never from this file.
  VLAN 4 = VCS/EOCM 172.16.4.0/24.
  VLAN 2 = AVB audio flood + gPTP.

This is a live vehicle network, so everything here is host-side / observe-only:
  * the only interfaces ever touched are the T1 parent (read-only: it is never created, brought
    up/down, addressed or deleted here) and its own `<parent>.<vlan id>` subinterfaces. Every op
    that takes an interface goes through _guard_iface(); can0, wlan, the USB LAN and anything
    else are refused before a single command is built.
  * t1.vlan.up sets `addrgenmode none` on the subinterface before bringing it up, so the kernel
    does not autoconfigure an IPv6 link-local address (no unsolicited router solicitations / DAD /
    MLD reports onto the vehicle network). With an `addr` the host then does only the normal
    IP/ARP for that one address. Pass ipv6=true to opt out of that.
  * capture is `dumpcap` (Wireshark's engine), promiscuous receive only.

Capture is never in-loop: each capture is its own supervised `dumpcap` child (own session, as in
tools/bench/pi_dashboard/backend/capture.py, whose invocation this reuses), stopped with SIGINT so
the pcap is finalized and dumpcap prints its received/dropped summary.

dumpcap permission: the daemon's ambient CAP_NET_RAW is inherited by a plain (no file caps)
dumpcap, which is then enough. Where the distro ships dumpcap as root:wireshark 0750 with file
capabilities, the daemon user must be in the `wireshark` group (and the daemon restarted so it
picks the group up). Neither needs sudo at run time; a permission failure is reported with the fix.

Ops (all args arrive over IPC, usually as strings from ctl.py key=value):
  t1.status          parent (carrier/operstate/MAC) + every 802.1Q subinterface on it
  t1.vlan.up         id=<1..4094> [addr=<ip/prefix>] [ipv6=true]   idempotent create + up (+ addr)
  t1.vlan.down       id=<1..4094> [remove=true]                    down, optionally delete
                     (`vlan=` is accepted for `id=`; see _named() for why a numeric id is ignored)
  t1.capture.start   [iface=|vlan=] [filter=] [seconds=] [maxpkts=] [out=] [unbounded=true]
  t1.capture.stop    id=<capture id> | all=true          (`capture=` is accepted for `id=`)
  t1.capture.status  [id=<capture id>]                   no id -> every known capture
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import os
import re
import shutil
import signal
import tempfile
import time
from collections import deque
from pathlib import Path

from .base import Coordinator

T1_IFACE = os.environ.get("PIBENCH_T1_IFACE", "end0")

VLAN_MIN, VLAN_MAX = 1, 4094
# A kernel interface name; the parent must additionally not look like a non-T1 class of device.
_IFNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,14}$")
# Never a valid T1 parent, whatever PIBENCH_T1_IFACE says: CAN, WiFi, loopback, USB NICs
# (usbN / enx<mac> / enu... predictable names), bridges, tunnels, containers.
_FORBIDDEN_PARENT_RE = re.compile(
    r"^(can|vcan|slcan|wl|wlan|ww|lo$|usb|enx|enu|br|docker|veth|virbr|tun|tap|wg|bond|dummy)",
    re.IGNORECASE)

# Capture filter (libpcap/BPF expression) whitelist. The filter is handed to dumpcap as ONE argv
# element via exec (never a shell), so it cannot inject a command; the whitelist additionally keeps
# quoting/expansion metacharacters and control bytes out of logs and out of dumpcap's parser.
_FILTER_RE = re.compile(r"^[A-Za-z0-9 .:/()\[\]!=<>&|+*,_-]+$")
FILTER_MAX_LEN = 512

DEFAULT_CAPTURE_S = 600          # applied when neither seconds nor maxpkts is given
MAX_CAPTURE_S = 24 * 3600
MAX_CAPTURE_PKTS = 1_000_000_000
MAX_RUNNING = 4
MAX_HISTORY = 32
STOP_WAIT_S = 6.0                # SIGINT grace before SIGKILL (same as the dashboard capture)
START_GRACE_S = 0.6              # how long to watch for an immediate dumpcap failure

PERM_FIX = ("dumpcap could not capture/execute for lack of permission. Fix (no sudo needed at run "
            "time): add the daemon user to the `wireshark` group (sudo usermod -aG wireshark "
            "<daemon user>) and restart pibench-core so it picks the group up; or grant the "
            "binary the capability (sudo setcap cap_net_raw,cap_net_admin+eip \"$(command -v "
            "dumpcap)\").")
_PERM_RE = re.compile(r"(?i)permission|not permitted|operation not allowed|EACCES|EPERM")
_RXDROP_RE = re.compile(r"Packets received/dropped on interface '[^']*':\s*(\d+)/(\d+)")
_CAPTURED_RE = re.compile(r"Packets captured:\s*(\d+)")


class T1Refused(ValueError):
    """A request rejected by validation; nothing was executed."""


def _truthy(v) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on") if v is not None else False


def _int_arg(req: dict, key: str, lo: int, hi: int, required: bool = False):
    v = req.get(key)
    if v is None or str(v).strip() == "":
        if required:
            raise T1Refused(f"{key} is required ({lo}..{hi})")
        return None
    try:
        n = int(str(v).strip(), 10)
    except ValueError:
        raise T1Refused(f"{key} must be an integer ({lo}..{hi}), got {v!r}") from None
    if not lo <= n <= hi:
        raise T1Refused(f"{key} must be within {lo}..{hi}, got {n}")
    return n


def _named(req: dict, key: str):
    """An op argument that may also be spelled `id`. The IPC envelope itself carries a numeric
    `id` (ctl.py and the web client both send {"id": 1, "op": ...}), so a JSON-number `id` is the
    envelope, NOT an argument, and is ignored; `id=...` typed at ctl.py arrives as a string and
    counts. `key` (vlan= / capture=) is the unambiguous spelling."""
    v = req.get(key)
    if v is None or str(v).strip() == "":
        v = req.get("id")
        if not isinstance(v, str):
            return None
    v = str(v).strip()
    return v or None


def _parent() -> str:
    """The T1 parent interface name, refused if it does not look like the T1 adapter."""
    p = T1_IFACE
    if not _IFNAME_RE.match(p) or "." in p or _FORBIDDEN_PARENT_RE.match(p):
        raise T1Refused(f"PIBENCH_T1_IFACE={p!r} is not an acceptable T1 parent interface "
                        "(CAN/WiFi/USB/loopback/virtual names are refused)")
    return p


def _subif(vlan_id: int) -> str:
    return f"{_parent()}.{vlan_id}"


def _guard_iface(name) -> str:
    """Accept ONLY the T1 parent or one of its own `<parent>.<1..4094>` subinterfaces."""
    parent = _parent()
    name = str(name or "").strip()
    if name == parent:
        return name
    head, sep, tail = name.partition(".")
    if sep and head == parent and tail.isascii() and tail.isdigit() and not tail.startswith("0") \
            and VLAN_MIN <= int(tail) <= VLAN_MAX:
        return name
    raise T1Refused(f"interface {name!r} refused: T1 ops only touch {parent} and its own "
                    f"{parent}.<vlan id> subinterfaces")


def _validate_filter(f) -> str | None:
    if f is None or str(f).strip() == "":
        return None
    f = str(f).strip()
    if len(f) > FILTER_MAX_LEN:
        raise T1Refused(f"capture filter longer than {FILTER_MAX_LEN} characters")
    if not _FILTER_RE.match(f):
        raise T1Refused("capture filter has characters outside the BPF whitelist "
                        "(letters, digits, space and . : / ( ) [ ] ! = < > & | + * , _ -)")
    return f


def _capture_dir() -> Path:
    """Where pcaps go by default: PIBENCH_T1_CAPTURE_DIR, else <PIBENCH_STATE_DIR>/captures (the
    unit's StateDirectory, i.e. /var/lib/pibench/captures), else a dir under the system temp."""
    env = os.environ.get("PIBENCH_T1_CAPTURE_DIR")
    if env:
        return Path(env)
    state = os.environ.get("PIBENCH_STATE_DIR")
    if state:
        return Path(state) / "captures"
    return Path(tempfile.gettempdir()) / "pibench-captures"


def _dumpcap() -> str:
    return os.environ.get("PIBENCH_DUMPCAP") or shutil.which("dumpcap") or "/usr/bin/dumpcap"


def _already_exists(r: dict) -> bool:
    """`ip ... add` on something that is already there (EEXIST) -- tolerated for idempotency."""
    return bool(re.search(r"(?i)file exists|already assigned|already exists",
                          (r.get("stderr") or "") + (r.get("error") or "")))


def _err(r: dict) -> str:
    return (r.get("stderr") or "").strip() or r.get("error") or f"rc {r.get('rc')}"


class _Capture:
    def __init__(self, cid: str, iface: str, out: str, argv: list[str], bounds: dict,
                 flt: str | None):
        self.id, self.iface, self.out, self.argv = cid, iface, out, argv
        self.bounds, self.filter = bounds, flt
        self.proc = None
        self.pid: int | None = None
        self.started = time.time()
        self._t0 = time.monotonic()
        self._t1: float | None = None
        self.ended: float | None = None
        self.rc: int | None = None
        self.state = "running"
        self.stop_requested = False
        self.tail: deque[str] = deque(maxlen=20)
        self.packets: int | None = None
        self.dropped: int | None = None
        self.error: str | None = None
        self.task: asyncio.Task | None = None

    def note(self, line: str) -> None:
        self.tail.append(line)
        m = _RXDROP_RE.search(line)
        if m:
            self.packets, self.dropped = int(m.group(1)), int(m.group(2))
        m = _CAPTURED_RE.search(line)
        if m:
            self.packets = int(m.group(1))

    def view(self) -> dict:
        try:
            size = os.stat(self.out).st_size
        except OSError:
            size = None
        end = self._t1 if self._t1 is not None else time.monotonic()
        return {"id": self.id, "state": self.state, "running": self.state == "running",
                "iface": self.iface, "out": self.out, "pid": self.pid, "rc": self.rc,
                "filter": self.filter, "bounds": self.bounds,
                "packets": self.packets, "dropped": self.dropped, "size_bytes": size,
                "duration_s": round(end - self._t0, 2), "started": self.started,
                "ended": self.ended, "error": self.error, "argv": self.argv,
                "tail": list(self.tail)[-6:]}


class T1Coordinator(Coordinator):
    name = "t1"

    def __init__(self, state) -> None:
        super().__init__(state)
        self.captures: dict[str, _Capture] = {}
        self._seq = 0

    def describe(self) -> str:
        return (f"{T1_IFACE} link + its 802.1Q subinterfaces (t1.status / t1.vlan.up / "
                "t1.vlan.down; only that interface and its own .<vlan> subifs are ever touched) "
                "and supervised dumpcap captures (t1.capture.start/stop/status)")

    async def handle(self, op: str, req: dict | None = None) -> dict:
        req = req or {}
        fn = {"t1.status": self._status, "t1.vlan.up": self._vlan_up,
              "t1.vlan.down": self._vlan_down, "t1.capture.start": self._capture_start,
              "t1.capture.stop": self._capture_stop,
              "t1.capture.status": self._capture_status}.get(op)
        if fn is None:
            return {"ok": False, "error": f"t1 has no op {op!r}"}
        try:
            return await fn(req)
        except T1Refused as e:
            return {"ok": False, "refused": True, "error": str(e)}

    # ----- status -------------------------------------------------------------------------
    @staticmethod
    def _link_view(link: dict, addrs: dict) -> dict:
        flags = link.get("flags") or []
        return {"name": link.get("ifname"), "operstate": link.get("operstate"),
                "carrier": "LOWER_UP" in flags, "admin_up": "UP" in flags,
                "mac": link.get("address"), "mtu": link.get("mtu"),
                "addresses": addrs.get(link.get("ifname"), [])}

    async def _status(self, req: dict | None = None) -> dict:
        parent = _parent()
        lr = await self._run(["ip", "-d", "-j", "link", "show"], timeout=5.0)
        links = None
        if lr.get("ok"):
            with contextlib.suppress(ValueError):
                links = json.loads(lr["stdout"] or "[]")
        if not isinstance(links, list):
            return await self._status_brief(parent)
        addrs: dict[str, list[str]] = {}
        ar = await self._run(["ip", "-j", "addr", "show"], timeout=5.0)
        if ar.get("ok"):
            with contextlib.suppress(ValueError):
                for a in json.loads(ar["stdout"] or "[]"):
                    addrs[a.get("ifname")] = [
                        f"{i.get('local')}/{i.get('prefixlen')}" for i in a.get("addr_info") or []
                        if i.get("local")]
        base = next((l for l in links if l.get("ifname") == parent), None)
        if base is None:
            return {"ok": False, "iface": parent, "present": False, "vlans": [],
                    "note": "interface not found (ok off-Pi)"}
        vlans = []
        for l in links:
            info = l.get("linkinfo") or {}
            if info.get("info_kind") != "vlan" or l.get("link") != parent:
                continue
            v = self._link_view(l, addrs)
            data = info.get("info_data") or {}
            v["vlan"] = data.get("id")
            v["protocol"] = data.get("protocol")
            v["link"] = v["operstate"]
            vlans.append(v)
        vlans.sort(key=lambda v: (v["vlan"] is None, v["vlan"] or 0))
        b = self._link_view(base, addrs)
        state = b["operstate"] or "?"
        self.state.update("radio", t1_link=state)
        return {"ok": True, "iface": parent, "present": True, "link": state,
                "up": str(state).upper() in ("UP", "UNKNOWN"), "carrier": b["carrier"],
                "operstate": b["operstate"], "mac": b["mac"], "mtu": b["mtu"],
                "addresses": b["addresses"], "vlans": vlans,
                "captures_running": sum(c.state == "running" for c in self.captures.values()),
                "note": "raw BroadR-Reach parent, no IP by design; host addressing lives on the "
                        "802.1Q subinterfaces (t1.vlan.up)"}

    async def _status_brief(self, parent: str) -> dict:
        """Fallback when `ip -j` is unavailable: link state only, no subinterface detail."""
        r = await self._run(["ip", "-br", "link", "show", "dev", parent], timeout=5.0)
        if not r.get("ok"):
            return {"ok": False, "iface": parent, "present": False, "vlans": [],
                    "note": "interface not found (ok off-Pi)", "detail": r.get("error")}
        parts = r["stdout"].split()
        state = parts[1] if len(parts) > 1 else "?"
        self.state.update("radio", t1_link=state)
        return {"ok": True, "iface": parent, "present": True, "link": state,
                "up": state.upper() in ("UP", "UNKNOWN"), "vlans": None,
                "note": "ip JSON output unavailable; subinterfaces not enumerated"}

    async def _link(self, name: str) -> dict | None:
        """One link's `ip -d -j` record, or None if it does not exist."""
        r = await self._run(["ip", "-d", "-j", "link", "show", "dev", name], timeout=5.0)
        if not r.get("ok"):
            return None
        try:
            data = json.loads(r["stdout"] or "[]")
        except ValueError:
            return None
        return data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else None

    @staticmethod
    def _is_our_vlan(link: dict, parent: str, vlan_id: int) -> bool:
        info = link.get("linkinfo") or {}
        return (info.get("info_kind") == "vlan" and link.get("link") == parent
                and (info.get("info_data") or {}).get("id") == vlan_id)

    # ----- vlan up / down -----------------------------------------------------------------
    async def _vlan_up(self, req: dict) -> dict:
        vid = _int_arg({"id": _named(req, "vlan")}, "id", VLAN_MIN, VLAN_MAX, required=True)
        parent, sub = _parent(), _guard_iface(_subif(vid))
        addr = req.get("addr") or os.environ.get(f"PIBENCH_T1_VLAN{vid}_ADDR") or None
        if addr is not None:
            addr = str(addr).strip()
            try:
                if "/" not in addr:
                    raise ValueError("a prefix length is required")
                iface = ipaddress.ip_interface(addr)
            except ValueError as e:
                raise T1Refused(f"addr must be <ip>/<prefix> (e.g. a free host address in the "
                                f"VLAN's subnet): {e}") from None
            net = iface.network
            if iface.version == 4 and net.prefixlen < 31 and iface.ip in (
                    net.network_address, net.broadcast_address):
                raise T1Refused(f"addr {addr} is the network/broadcast address of {net}")
            addr = iface.with_prefixlen
        steps: list[dict] = []

        async def step(argv: list[str], tolerate_exists: bool = False) -> bool:
            r = await self._run(argv, timeout=5.0)
            exists = tolerate_exists and not r.get("ok") and _already_exists(r)
            steps.append({"argv": argv, "ok": bool(r.get("ok")) or exists,
                          **({"already": True} if exists else {}),
                          **({} if r.get("ok") or exists else {"error": _err(r)})})
            return steps[-1]["ok"]

        def fail(msg: str) -> dict:
            return {"ok": False, "iface": sub, "vlan": vid, "error": msg, "steps": steps}

        existing = await self._link(sub)
        if existing is not None and not self._is_our_vlan(existing, parent, vid):
            return fail(f"{sub} exists but is not an 802.1Q id {vid} subinterface of {parent}; "
                        "left untouched")
        created = False
        if existing is None:
            if not await step(["ip", "link", "add", "link", parent, "name", sub,
                               "type", "vlan", "id", str(vid)], tolerate_exists=True):
                return fail(f"could not create {sub}: {steps[-1]['error']}")
            created = not steps[-1].get("already")
        if not _truthy(req.get("ipv6")):
            # No IPv6 link-local autoconfiguration -> the host stays silent on this VLAN until an
            # address is assigned. Fail closed: do not bring the link up if this cannot be set.
            if not await step(["ip", "link", "set", "dev", sub, "addrgenmode", "none"]):
                return fail(f"could not disable IPv6 address autoconfiguration on {sub} "
                            f"({steps[-1]['error']}); not brought up. Pass ipv6=true to skip this.")
        if not await step(["ip", "link", "set", "dev", sub, "up"]):
            return fail(f"could not bring {sub} up: {steps[-1]['error']}")
        if addr is not None:
            if not await step(["ip", "addr", "add", addr, "dev", sub], tolerate_exists=True):
                return fail(f"could not assign {addr} to {sub}: {steps[-1]['error']}")
        status = await self._status()
        return {"ok": True, "iface": sub, "vlan": vid, "created": created, "addr": addr,
                "steps": steps,
                "state": next((v for v in status.get("vlans") or [] if v.get("name") == sub), None)}

    async def _vlan_down(self, req: dict) -> dict:
        vid = _int_arg({"id": _named(req, "vlan")}, "id", VLAN_MIN, VLAN_MAX, required=True)
        parent, sub = _parent(), _guard_iface(_subif(vid))
        remove = _truthy(req.get("remove"))
        existing = await self._link(sub)
        if existing is None:
            return {"ok": True, "iface": sub, "vlan": vid, "present": False, "removed": False,
                    "note": "no such subinterface; nothing to do", "steps": []}
        if not self._is_our_vlan(existing, parent, vid):
            return {"ok": False, "iface": sub, "vlan": vid, "steps": [],
                    "error": f"{sub} is not an 802.1Q id {vid} subinterface of {parent}; "
                             "left untouched"}
        steps = []
        cmds = [["ip", "link", "set", "dev", sub, "down"]]
        if remove:
            cmds.append(["ip", "link", "delete", "dev", sub])
        for argv in cmds:
            r = await self._run(argv, timeout=5.0)
            steps.append({"argv": argv, "ok": bool(r.get("ok")),
                          **({} if r.get("ok") else {"error": _err(r)})})
            if not r.get("ok"):
                return {"ok": False, "iface": sub, "vlan": vid, "steps": steps,
                        "error": f"{' '.join(argv)} failed: {steps[-1]['error']}"}
        busy = [c.id for c in self.captures.values() if c.state == "running" and c.iface == sub]
        return {"ok": True, "iface": sub, "vlan": vid, "present": not remove, "removed": remove,
                "steps": steps,
                **({"note": f"capture(s) {busy} were running on {sub}"} if busy else {})}

    # ----- capture ------------------------------------------------------------------------
    async def _spawn(self, argv: list[str]):
        """Start the capture child in its own session. (Patched in tests.)"""
        return await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, start_new_session=True)

    def _plan_capture(self, req: dict) -> tuple[str, str, list[str], dict, str | None]:
        """Validate a t1.capture.start request -> (iface, out, argv, bounds, filter). No I/O
        beyond resolving the output path; raises T1Refused."""
        vlan = _int_arg(req, "vlan", VLAN_MIN, VLAN_MAX)
        if vlan is not None and req.get("iface"):
            raise T1Refused("pass either iface or vlan, not both")
        iface = _guard_iface(_subif(vlan) if vlan is not None else (req.get("iface") or _parent()))
        flt = _validate_filter(req.get("filter"))
        seconds = _int_arg(req, "seconds", 1, MAX_CAPTURE_S)
        maxpkts = _int_arg(req, "maxpkts", 1, MAX_CAPTURE_PKTS)
        if seconds is None and maxpkts is None and not _truthy(req.get("unbounded")):
            seconds = DEFAULT_CAPTURE_S     # never an accidental run-until-the-disk-is-full
        self._seq += 1
        cid = f"t1c{self._seq}"
        out = req.get("out")
        if out:
            out = str(out)
            p = Path(out)
            if "\x00" in out or not p.is_absolute() or ".." in p.parts:
                raise T1Refused("out must be an absolute path without '..'")
            if p.suffix.lower() not in (".pcap", ".cap"):
                raise T1Refused("out must end in .pcap")
            if p.exists():
                raise T1Refused(f"out {out} already exists; refusing to overwrite")
            if not p.parent.is_dir():
                raise T1Refused(f"out directory {p.parent} does not exist")
        else:
            stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
            p = _capture_dir() / f"t1-{iface}-{stamp}-{cid}.pcap"
        # Same invocation as the dashboard's T1Stream: classic pcap, 16 MiB kernel buffer, -q (no
        # running counter; the final received/dropped summary still prints), promiscuous + full
        # snaplen by default. Each value is its own argv element: no shell, nothing to escape.
        argv = [_dumpcap(), "-i", iface, "-F", "pcap", "-B", "16", "-q", "-w", str(p)]
        if seconds is not None:
            argv += ["-a", f"duration:{seconds}"]
        if maxpkts is not None:
            argv += ["-c", str(maxpkts)]
        if flt is not None:
            argv += ["-f", flt]
        return iface, str(p), argv, {"seconds": seconds, "maxpkts": maxpkts}, flt

    async def _capture_start(self, req: dict) -> dict:
        iface, out, argv, bounds, flt = self._plan_capture(req)
        if sum(c.state == "running" for c in self.captures.values()) >= MAX_RUNNING:
            raise T1Refused(f"{MAX_RUNNING} captures already running; stop one first")
        cid = f"t1c{self._seq}"
        if not req.get("out"):
            try:
                Path(out).parent.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                return {"ok": False, "error": f"cannot create capture dir {Path(out).parent}: {e}; "
                                              "set PIBENCH_T1_CAPTURE_DIR or pass out="}
        cap = _Capture(cid, iface, out, argv, bounds, flt)
        try:
            cap.proc = await self._spawn(argv)
        except PermissionError as e:
            return {"ok": False, "permission": True, "argv": argv,
                    "error": f"cannot execute dumpcap ({e}). {PERM_FIX}"}
        except (FileNotFoundError, OSError) as e:
            return {"ok": False, "argv": argv,
                    "error": f"cannot start dumpcap ({type(e).__name__}: {e}); is wireshark-cli / "
                             "dumpcap installed (or set PIBENCH_DUMPCAP)?"}
        cap.pid = cap.proc.pid
        self.captures[cid] = cap
        self._prune()
        cap.task = asyncio.create_task(self._watch(cap))
        # Catch the immediate failures (no permission, bad filter, no such interface) here so
        # the caller gets the reason instead of an id for a capture that is already dead.
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(cap.task), START_GRACE_S)
        v = cap.view()
        if cap.state == "failed":
            return {"ok": False, "permission": bool(cap.error and PERM_FIX in cap.error),
                    "error": cap.error, **{k: v[k] for k in ("id", "iface", "out", "argv", "rc",
                                                             "tail")}}
        return {"ok": True, **v}

    async def _watch(self, cap: _Capture) -> None:
        proc = cap.proc
        try:
            while proc.stdout is not None:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode(errors="replace").strip()
                if text:
                    cap.note(text)
        except Exception:   # noqa: BLE001 -- a reader problem must never escape the supervisor
            pass
        cap.rc = await proc.wait()
        cap._t1, cap.ended = time.monotonic(), time.time()
        if cap.rc == 0 or (cap.stop_requested and cap.rc in (-signal.SIGINT, 130)):
            cap.state = "stopped" if cap.stop_requested else "finished"
        elif cap.stop_requested:
            cap.state = "killed"
        else:
            cap.state = "failed"
            last = " | ".join(list(cap.tail)[-3:])
            cap.error = f"dumpcap exited rc {cap.rc}" + (f": {last}" if last else "")
            if _PERM_RE.search(last):
                cap.error += f". {PERM_FIX}"

    async def _stop_one(self, cap: _Capture, wait: float = STOP_WAIT_S) -> dict:
        if cap.state == "running" and cap.proc is not None:
            cap.stop_requested = True
            with contextlib.suppress(ProcessLookupError):
                cap.proc.send_signal(signal.SIGINT)      # dumpcap finalizes the pcap on SIGINT
            try:
                await asyncio.wait_for(asyncio.shield(cap.task), wait)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    cap.proc.kill()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(asyncio.shield(cap.task), 2.0)
        return cap.view()

    async def _capture_stop(self, req: dict) -> dict:
        cid = _named(req, "capture") or ""
        if _truthy(req.get("all")) or cid == "all":
            targets = [c for c in self.captures.values() if c.state == "running"]
        elif cid:
            if cid not in self.captures:
                return {"ok": False, "error": f"no capture {cid!r}",
                        "known": list(self.captures)}
            targets = [self.captures[cid]]
        else:
            raise T1Refused("t1.capture.stop needs id=<capture id> (or capture=) or all=true")
        stopped = [await self._stop_one(c) for c in targets]
        return {"ok": all(c["state"] != "running" for c in stopped), "stopped": stopped}

    async def _capture_status(self, req: dict | None = None) -> dict:
        cid = _named(req or {}, "capture")
        if cid:
            if cid not in self.captures:
                return {"ok": False, "error": f"no capture {cid!r}",
                        "known": list(self.captures)}
            caps = [self.captures[cid].view()]
        else:
            caps = [c.view() for c in self.captures.values()]
        return {"ok": True, "running": sum(c["running"] for c in caps), "captures": caps,
                "capture_dir": str(_capture_dir()), "dumpcap": _dumpcap()}

    def _prune(self) -> None:
        done = [k for k, c in self.captures.items() if c.state != "running"]
        for k in done[:max(0, len(done) - MAX_HISTORY)]:
            del self.captures[k]

    async def shutdown(self) -> None:
        """Daemon stop: end every running capture cleanly so its pcap is finalized."""
        running = [c for c in self.captures.values() if c.state == "running"]
        if running:     # concurrently, inside the daemon's 5 s per-step shutdown budget
            await asyncio.gather(*(self._stop_one(c, wait=2.5) for c in running))
