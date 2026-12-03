"""Tiny stdlib client for the core's unix socket -- for smoke tests and spot checks.

  python -m pibench.core.ctl status                     # .summary is the one-line answer
  python -m pibench.core.ctl energize wait=true         # wake if needed + start the keepalive
  python -m pibench.core.ctl power.repeat.start mode=run
  python -m pibench.core.ctl door.send state=open
  python -m pibench.core.ctl button.states              # verified 0x526 steering-wheel button frames
  python -m pibench.core.ctl button.mute.press          # NON-destructive: 0x526 b5bit7 press, 50 ms, release (energized)
  python -m pibench.core.ctl button.volume_up.press     # also button.volume_down.press; dwell=<s> (0.02-1.0)
  python -m pibench.core.ctl button.favorites_down.press   # b5bit6 (C73); also button.favorites_up.press (b5bit5, C74), button.push_to_talk.press (b5bit4, C75); press only, no hold.
                                                           #   bit position: repo firmware C72-C77 = b5 bits 7-2 analysis; name: owner-identified from VIP_APP firmware; VIP action 0x78286 -> evResetLocalInfotainmentTimer, no duration branch (owner firmware analysis), UART-corroborated live; no named SWC line, no adb event
  python -m pibench.core.ctl button.mute.hold.reset confirm=true   # DESTRUCTIVE: hold 0x526 b5bit7 12 s -> VIP reset (not ecu.reset; auto Run only on reset evidence)
  python -m pibench.core.ctl time.set                   # sync AAOS clock + timezone to host time via CAN (0x535+0x534)
  python -m pibench.core.ctl time.set utc=2027-01-15T12:00:00 local=none   # set a target UTC, no timezone
  python -m pibench.core.ctl time.status / time.stop    # advancing co-send status / stop
  python -m pibench.core.ctl deenergize                 # back to idle
  python -m pibench.core.ctl lifecycle.ack              # acknowledge a flagged restart
  python -m pibench.core.ctl decode.snapshot
  python -m pibench.core.ctl can.cosend id=284 data=000000001000
  python -m pibench.core.ctl elk.probe                  # is the ELK USB (8087:09EF) enumerated?
  python -m pibench.core.ctl elk.check                  # NON-destructive can0 ELK readiness
  python -m pibench.core.ctl elk.enter confirm=true     # DESTRUCTIVE: reboots the SoC into ELK
  python -m pibench.core.ctl cal.preview package_dir=/path/to/pkg   # genuine vs modified, NO bus
  python -m pibench.core.ctl cal.test                   # NON-destructive 613/614 VIP dev-link check
  python -m pibench.core.ctl cal.verify package_dir=/path/to/pkg    # NON-destructive F182 readback
  python -m pibench.core.ctl cal.write package_dir=/path/to/pkg confirm=true  # DESTRUCTIVE cal flash
  python -m pibench.core.ctl cal.write file=/path/to/87846384 confirm=true     # single-file write (by header slot)
  python -m pibench.core.ctl cal.erase confirm=true     # DESTRUCTIVE: clear ALL 14 cal overrides (RID 0249)
  python -m pibench.core.ctl ecu.reset confirm=true     # DESTRUCTIVE: UDS ECUReset -> VIP reboot, SoC drops to idle
  python -m pibench.core.ctl factory.reset.test         # NON-destructive dry run: session+SecurityAccess, stops before RID 0247
  python -m pibench.core.ctl factory.reset confirm=true # DESTRUCTIVE + IRREVERSIBLE: RID 0247 full AAOS user-data wipe (VIP-reset recovery runs after)
  python -m pibench.core.ctl adb.tcp.enable             # USB-authorized adbd -> TCP mode on radio 9040, then connect over T1 via a source-bound loopback relay (energized + radio-responding)
  python -m pibench.core.ctl t1.status                  # T1 parent link + its 802.1Q subinterfaces
  python -m pibench.core.ctl t1.vlan.up id=5 addr=<ip>/24   # create+up end0.5 (addr optional)
  python -m pibench.core.ctl t1.vlan.down id=5 remove=true  # down (and delete) end0.5
  python -m pibench.core.ctl t1.capture.start seconds=30    # dumpcap on end0 (all VLAN tags)
  python -m pibench.core.ctl t1.capture.start vlan=5 maxpkts=1000 "filter=arp or icmp"
  python -m pibench.core.ctl t1.capture.status          # running/finished captures, pcap paths
  python -m pibench.core.ctl t1.capture.stop all=true   # or id=<capture id>
  python -m pibench.core.ctl avb.streams                # firmware-derived AVTP stream table (ids, DMACs, channels, positions)
  python -m pibench.core.ctl avb.analyze capture=t1c3   # decode a finished T1 capture: streams, per-position activity (0-based), timing
  python -m pibench.core.ctl avb.analyze file=/var/lib/pibench/captures/<name>.pcap buckets=30   # + per-position activity timeline
  python -m pibench.core.ctl avb.snapshot seconds=5     # NON-destructive: one bounded receive-only T1 capture (VLAN 2 + gPTP), then decode
  python -m pibench.core.ctl avb.listen.start           # play csm_amp (end0.2, positions 0-5) out the Pi 3.5mm jack: supervised receive-only avb_listen.py, no sudo
  python -m pibench.core.ctl avb.listen.start positions=0,1 seconds=60 device=plughw:CARD=Headphones,DEV=0   # also vlan=|iface=, stats=, buffer_us=, pipe_bytes=, play=false
  python -m pibench.core.ctl avb.listen.status          # running? + last stats: rates, per-position peaks, underruns, dropped chunks
  python -m pibench.core.ctl avb.listen.stop            # SIGINT, waits for the script and aplay to exit, returns the final totals
  python -m pibench.core.ctl avb.stream.start positions=0,1   # same script, no aplay: stereo S16_LE 48 kHz downmix into the named pipe in the reply (stream.fifo); the dashboard's browser audio uses this. A running avb.listen is stopped first and restarted when the stream ends (status key handoff)
  python -m pibench.core.ctl avb.stream.status          # running? + stats (fifo_bytes_per_s, fifo_dropped, fifo_open); avb.stream.stop ends it
  python -m pibench.core.ctl uart.status                # RX-only VIP console reader: device, counters
  python -m pibench.core.ctl uart.tail n=40             # last N captured VIP console lines
  python -m pibench.core.ctl plug.read                  # bench 12V Matter plug: on/off (chip-tool, slow)
  python -m pibench.core.ctl plug.on                    # restore 12V (no confirm)
  python -m pibench.core.ctl plug.off confirm=true      # DESTRUCTIVE: hard-cut 12V to the radio
  python -m pibench.core.ctl plug.toggle confirm=true   # DESTRUCTIVE candidate: may cut 12V
  python -m pibench.core.ctl plug.cycle confirm=true delay=5   # DESTRUCTIVE recovery: off -> wait -> on
  python -m pibench.core.ctl watch can state        # stream events until Ctrl-C (or --count N)

Socket: --socket, else $PIBENCH_SOCKET, else /run/pibench/core.sock. Read-only unless you call
a transmitting op (can.cosend / can.lease.*) yourself.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys

from .daemon import DEFAULT_SOCKET


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pibench.core.ctl", description=__doc__.splitlines()[0])
    p.add_argument("--socket", default=os.environ.get("PIBENCH_SOCKET") or DEFAULT_SOCKET)
    p.add_argument("--count", type=int, default=0, help="watch: stop after N events (0 = forever)")
    p.add_argument("--compact", action="store_true", help="one JSON object per line")
    p.add_argument("op", help="an IPC op (status, ping, decode.snapshot, ...) or 'watch'")
    p.add_argument("args", nargs="*", help="key=value op arguments, or topics for 'watch'")
    a = p.parse_args(argv)

    def show(obj) -> None:
        print(json.dumps(obj) if a.compact else json.dumps(obj, indent=2), flush=True)

    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(a.socket)
    except OSError as e:
        print(f"cannot reach the core at {a.socket}: {e}", file=sys.stderr)
        return 2
    with s, s.makefile("rwb") as f:
        if a.op == "watch":
            req = {"id": 1, "op": "subscribe", "topics": a.args or ["state", "can"]}
        else:
            req = {"id": 1, "op": a.op, **dict(kv.split("=", 1) for kv in a.args)}
        f.write((json.dumps(req) + "\n").encode())
        f.flush()
        resp = json.loads(f.readline() or b"{}")
        if a.op != "watch":
            show(resp.get("result") if resp.get("ok") else resp)
            return 0 if resp.get("ok") else 1
        n = 0
        try:
            for line in f:
                show(json.loads(line))
                n += 1
                if a.count and n >= a.count:
                    break
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
