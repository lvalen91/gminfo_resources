#!/usr/bin/env python3
"""Live AVTP AAF listener: T1 VLAN 2 -> Pi 3.5mm jack.

Receive-only. Opens an AF_PACKET socket bound to EtherType 0x22f0 on a VLAN
sub-interface (default end0.2, untagged frames), keeps AAF (subtype 0x02)
frames whose stream_id matches, extracts selected 16-bit big-endian channel
positions from the 6-channel interleaved payload, converts to S16_LE and
streams them into `aplay` on the bcm2835 headphone card.

Frame layout on end0.2 (802.1Q tag stripped by kernel):
  0  dst(6) src(6) ethertype(2)=22f0
  14 subtype(1) flags(1) seq(1) reserved(1)
  18 stream_id(8)
  26 avtp_timestamp(4) format(1) rate/chan(2) bit_depth(1)
  34 stream_data_length(2, BE) tail(2)
  38 payload (768 = 64 frames x 6 positions x S16_BE)

Latency bound: the aplay stdin pipe is shrunk (F_SETPIPE_SZ) and written
non-blocking; a chunk that does not fit is dropped and counted rather than
queued, so source/sink clock drift cannot grow latency without limit.

Permissions: an AF_PACKET socket (root, or CAP_NET_RAW) and write access to /dev/snd
(root:audio 0660). Bench-verified without root as the pibench daemon's context: user process
with ambient CAP_NET_ADMIN + CAP_NET_RAW and supplementary group audio. The daemon supervises
this script as `avb.listen.start` / `avb.listen.status` / `avb.listen.stop`
(pibench/core/coordinators/avb.py), no sudo. Run by hand, sudo is needed only where the
calling user lacks the capability or the group.

Exit status: 0 after --duration or SIGINT/SIGTERM; 1 if aplay exited or closed its pipe.

Usage:
  [sudo] python3 avb_listen.py [--iface end0.2] [--positions 0,1,2,3,4,5]
       [--device plughw:CARD=Headphones,DEV=0] [--stats 2] [--duration 0]
       [--no-promisc] [--no-play]
"""

import argparse
import array
import fcntl
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

ETH_P_AVTP = 0x22F0
AAF_SUBTYPE = 0x02
DEFAULT_STREAM = "91e0f000fe810001"
F_SETPIPE_SZ = 1031
SOL_PACKET = 263
PACKET_ADD_MEMBERSHIP = 1
PACKET_MR_PROMISC = 1


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--iface", default="end0.2",
                    help="capture interface (end0.2 = untagged; end0 = tagged)")
    ap.add_argument("--stream-id", default=DEFAULT_STREAM)
    ap.add_argument("--positions", default="0,1,2,3,4,5",
                    help="0-based channel positions (of 6) to output, comma list")
    ap.add_argument("--device", default="plughw:CARD=Headphones,DEV=0")
    ap.add_argument("--buffer-us", type=int, default=200000,
                    help="aplay --buffer-time in microseconds")
    ap.add_argument("--pipe-bytes", type=int, default=16384,
                    help="aplay stdin pipe capacity (bounds queued latency)")
    ap.add_argument("--no-promisc", action="store_true",
                    help="skip the PACKET_MR_PROMISC membership. By default one is "
                         "added (kernel removes it when the socket closes); without it "
                         "the NIC filters the AVTP multicast dst MAC and nothing arrives")
    ap.add_argument("--stats", type=float, default=2.0,
                    help="stats interval seconds (0 = off)")
    ap.add_argument("--duration", type=float, default=0.0,
                    help="exit after N seconds (0 = run until signalled)")
    ap.add_argument("--no-play", action="store_true",
                    help="decode and count only, do not start aplay")
    return ap.parse_args()


class Stats:
    def __init__(self):
        self.rx = 0            # frames read from socket
        self.matched = 0       # AAF frames with our stream_id
        self.other = 0         # 0x22f0 frames that were not our AAF stream
        self.bad_len = 0
        self.seq_gaps = 0      # count of discontinuities
        self.seq_lost = 0      # sum of missing packets inferred from gaps
        self.bytes_out = 0     # PCM bytes accepted by the aplay pipe
        self.dropped = 0       # chunks dropped because pipe was full
        self.underruns = 0     # aplay "underrun" reports
        self.peak = None       # per output channel peak |sample| this interval


def rss_kb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return -1


def main():
    a = parse_args()
    positions = [int(p) for p in a.positions.split(",") if p.strip() != ""]
    if not positions or any(p < 0 or p > 5 for p in positions):
        sys.exit("positions must be within 0..5")
    # Output is always real stereo: the Pi's jack hardware is 2-channel, and asking
    # ALSA's plug layer to downmix >2 raw channels itself produced an unscaled,
    # unclamped sum -- audible as severe distortion/clipping. Position 0 -> L,
    # position 1 -> R; any other selected position is a single logical channel
    # (nav/notification/alarm/chime, never observed as a stereo pair) and is
    # mixed into BOTH L and R at half gain, then clamped here before it reaches
    # aplay, so overflow is bounded and audible instead of wrapping.
    nch = 2
    extra_positions = [p for p in positions if p not in (0, 1)]
    want_sid = bytes.fromhex(a.stream_id)
    if len(want_sid) != 8:
        sys.exit("stream id must be 8 bytes hex")

    # Offsets depend on whether the kernel stripped the VLAN tag.
    tagged = "." not in a.iface
    avtp = 18 if tagged else 14
    sid_off = avtp + 4
    len_off = avtp + 20
    pay_off = avtp + 24

    sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW,
                         socket.htons(0x8100 if tagged else ETH_P_AVTP))
    if tagged:
        # On the parent, tagged frames only match ETH_P_ALL reliably.
        sock.close()
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0003))
    sock.bind((a.iface, 0))
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 256 * 1024)
    if not a.no_promisc:
        ifindex = socket.if_nametoindex(a.iface)
        mreq = struct.pack("iHH8s", ifindex, PACKET_MR_PROMISC, 0, b"")
        sock.setsockopt(SOL_PACKET, PACKET_ADD_MEMBERSHIP, mreq)
    sock.settimeout(0.5)

    st = Stats()
    st.peak = [0] * len(positions)
    stop = threading.Event()

    def on_sig(*_):
        stop.set()
    signal.signal(signal.SIGINT, on_sig)
    signal.signal(signal.SIGTERM, on_sig)

    aplay = None
    out_fd = None
    if not a.no_play:
        aplay = subprocess.Popen(
            ["aplay", "-q", "-D", a.device, "-t", "raw", "-f", "S16_LE",
             "-r", "48000", "-c", str(nch), "--buffer-time", str(a.buffer_us)],
            stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        out_fd = aplay.stdin.fileno()
        try:
            fcntl.fcntl(out_fd, F_SETPIPE_SZ, a.pipe_bytes)
        except OSError as e:
            print(f"[avb_listen] F_SETPIPE_SZ failed: {e}", file=sys.stderr)
        os.set_blocking(out_fd, False)

        def drain_err():
            for raw in aplay.stderr:
                line = raw.decode(errors="replace").rstrip()
                if "underrun" in line.lower():
                    st.underruns += 1
                else:
                    print(f"[aplay] {line}", file=sys.stderr, flush=True)
        threading.Thread(target=drain_err, daemon=True).start()

    print(f"[avb_listen] iface={a.iface} tagged={tagged} stream={a.stream_id} "
          f"positions={positions} device={a.device if aplay else '(none)'}",
          file=sys.stderr, flush=True)

    t0 = time.monotonic()
    t_last = t0
    last = dict(rx=0, matched=0, bytes_out=0)
    cpu0 = os.times()
    prev_seq = None
    rc = 0
    buf = bytearray(2048)
    out = array.array("h", bytes(2 * 64 * nch))

    while not stop.is_set():
        now = time.monotonic()
        if a.duration and now - t0 >= a.duration:
            break
        if a.stats and now - t_last >= a.stats:
            dt = now - t_last
            cpu = os.times()
            cpu_pct = 100.0 * ((cpu.user - cpu0.user) + (cpu.system - cpu0.system)) / dt
            cpu0 = cpu
            print(f"[stats t={now - t0:6.1f}s] rx/s={(st.rx - last['rx']) / dt:6.1f} "
                  f"match/s={(st.matched - last['matched']) / dt:6.1f} "
                  f"out_B/s={(st.bytes_out - last['bytes_out']) / dt:8.0f} "
                  f"tot_match={st.matched} other={st.other} badlen={st.bad_len} "
                  f"seq_gaps={st.seq_gaps} seq_lost={st.seq_lost} "
                  f"dropped_chunks={st.dropped} underruns={st.underruns} "
                  f"peak={st.peak} cpu={cpu_pct:4.1f}% rss={rss_kb()}kB",
                  file=sys.stderr, flush=True)
            last = dict(rx=st.rx, matched=st.matched, bytes_out=st.bytes_out)
            st.peak = [0] * len(positions)
            t_last = now
        if aplay is not None and aplay.poll() is not None:
            print(f"[avb_listen] aplay exited rc={aplay.returncode}", file=sys.stderr)
            rc = 1
            break
        try:
            n = sock.recv_into(buf)
        except socket.timeout:
            continue
        except InterruptedError:
            continue
        st.rx += 1
        if n < pay_off:
            continue
        if (tagged and buf[12:14] != b"\x81\x00") or buf[avtp - 2:avtp] != b"\x22\xf0":
            continue
        if buf[avtp] != AAF_SUBTYPE or buf[sid_off:sid_off + 8] != want_sid:
            st.other += 1
            continue
        plen = (buf[len_off] << 8) | buf[len_off + 1]
        if plen != 768 or n < pay_off + 768:
            st.bad_len += 1
            continue
        st.matched += 1

        seq = buf[avtp + 2]
        if prev_seq is not None:
            d = (seq - prev_seq) & 0xFF
            if d != 1:
                st.seq_gaps += 1
                if d != 0 and d < 128:
                    st.seq_lost += d - 1
        prev_seq = seq

        samples = array.array("h", bytes(buf[pay_off:pay_off + 768]))
        if sys.byteorder == "little":
            samples.byteswap()          # S16_BE -> native (LE)

        chans = {}
        for i, p in enumerate(positions):
            ch = samples[p::6]
            chans[p] = ch
            pk = max(max(ch), -min(ch))
            if pk > st.peak[i]:
                st.peak[i] = pk

        left = list(chans.get(0, [0] * 64))
        right = list(chans.get(1, [0] * 64))
        for p in extra_positions:
            ch = chans[p]
            for k in range(64):
                v = ch[k] // 2
                left[k] += v
                right[k] += v
        for k in range(64):
            if left[k] > 32767: left[k] = 32767
            elif left[k] < -32768: left[k] = -32768
            if right[k] > 32767: right[k] = 32767
            elif right[k] < -32768: right[k] = -32768
        out[0::2] = array.array("h", left)
        out[1::2] = array.array("h", right)

        if out_fd is not None:
            data = out.tobytes()        # 256 B for stereo, < PIPE_BUF -> atomic
            try:
                os.write(out_fd, data)
                st.bytes_out += len(data)
            except BlockingIOError:
                st.dropped += 1
            except BrokenPipeError:
                print("[avb_listen] aplay pipe closed", file=sys.stderr)
                rc = 1
                break

    sock.close()
    if aplay is not None:
        try:
            aplay.stdin.close()
        except OSError:
            pass
        try:
            aplay.wait(timeout=3)
        except subprocess.TimeoutExpired:
            aplay.kill()
    el = time.monotonic() - t0
    print(f"[avb_listen] exit after {el:.1f}s rx={st.rx} matched={st.matched} "
          f"other={st.other} badlen={st.bad_len} seq_gaps={st.seq_gaps} "
          f"seq_lost={st.seq_lost} bytes_out={st.bytes_out} "
          f"dropped_chunks={st.dropped} underruns={st.underruns}",
          file=sys.stderr, flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
