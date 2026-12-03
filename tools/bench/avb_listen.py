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

Second, optional sink (--pcm-fifo PATH): the same stereo S16_LE 48 kHz downmix is also
written to an existing named pipe for another local process to read (the pibench dashboard
relays it to a browser; the daemon starts that as `avb.stream.*` with --no-play). Same latency
bound as the aplay pipe: F_SETPIPE_SZ, non-blocking 256-byte writes (<= PIPE_BUF, so each
chunk is written whole or not at all), a chunk that does not fit is dropped and counted. The
pipe is opened only while a reader has it open; when the reader closes, the script goes back
to waiting for one, and with --fifo-idle N it exits after N seconds without a reader.

Exit status: 0 after --duration, SIGINT/SIGTERM or --fifo-idle; 1 if aplay exited or closed
its pipe.

Usage:
  [sudo] python3 avb_listen.py [--iface end0.2] [--positions 0,1,2,3,4,5]
       [--device plughw:CARD=Headphones,DEV=0] [--stats 2] [--duration 0]
       [--no-promisc] [--no-play] [--pcm-fifo PATH] [--fifo-idle 0]
"""

import argparse
import array
import fcntl
import os
import signal
import socket
import stat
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
    ap.add_argument("--pcm-fifo", default="",
                    help="also write the stereo S16_LE 48 kHz downmix to this existing named "
                         "pipe (non-blocking; chunks are dropped while its reader is slow)")
    ap.add_argument("--fifo-idle", type=float, default=0.0,
                    help="with --pcm-fifo: exit after N seconds with no reader on the pipe "
                         "(0 = never)")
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


class FifoSink:
    """Named-pipe PCM sink. Open only while a reader has the pipe open; never blocks."""

    RETRY_S = 0.25              # how often to look for a reader

    def __init__(self, path, pipe_bytes, now):
        self.path, self.pipe_bytes = path, pipe_bytes
        self.fd = None
        self.bytes = 0          # PCM bytes accepted by the pipe
        self.dropped = 0        # chunks dropped because the pipe was full
        self.opens = 0          # times a reader appeared
        self.idle_since = now   # when the pipe last had no reader; None while open
        self._next_try = now

    def poll(self, now):
        """Open the pipe if a reader is there (rate-limited). -> seconds without a reader."""
        if self.fd is None and now >= self._next_try:
            self._next_try = now + self.RETRY_S
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_NONBLOCK)
            except OSError:     # ENXIO: no reader; ENOENT: no pipe
                fd = None
            if fd is not None and not stat.S_ISFIFO(os.fstat(fd).st_mode):
                os.close(fd)    # never write PCM into something that is not a pipe
                fd = None
            if fd is not None:
                try:
                    fcntl.fcntl(fd, F_SETPIPE_SZ, self.pipe_bytes)
                except OSError:
                    pass
                self.fd, self.idle_since = fd, None
                self.opens += 1
        return 0.0 if self.idle_since is None else now - self.idle_since

    def write(self, data, now):
        if self.fd is None:
            return
        try:
            os.write(self.fd, data)     # <= PIPE_BUF: whole chunk or EAGAIN, never partial
            self.bytes += len(data)
        except BlockingIOError:
            self.dropped += 1
        except OSError:                 # EPIPE: the reader closed
            self.close(now)

    def close(self, now=None):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
            self.idle_since = now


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
          f"positions={positions} device={a.device if aplay else '(none)'}"
          + (f" pcm_fifo={a.pcm_fifo}" if a.pcm_fifo else ""),
          file=sys.stderr, flush=True)

    t0 = time.monotonic()
    t_last = t0
    last = dict(rx=0, matched=0, bytes_out=0, fifo=0)
    fifo = FifoSink(a.pcm_fifo, a.pipe_bytes, t0) if a.pcm_fifo else None
    cpu0 = os.times()
    prev_seq = None
    rc = 0
    buf = bytearray(2048)
    out = array.array("h", bytes(2 * 64 * nch))

    while not stop.is_set():
        now = time.monotonic()
        if a.duration and now - t0 >= a.duration:
            break
        if fifo is not None and fifo.poll(now) >= a.fifo_idle > 0:
            print(f"[avb_listen] no reader on {a.pcm_fifo} for {a.fifo_idle:g}s",
                  file=sys.stderr, flush=True)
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
                  f"peak={st.peak} cpu={cpu_pct:4.1f}% rss={rss_kb()}kB"
                  + (f" fifo_B/s={(fifo.bytes - last['fifo']) / dt:8.0f} "
                     f"fifo_dropped={fifo.dropped} fifo_open={int(fifo.fd is not None)}"
                     if fifo is not None else ""),
                  file=sys.stderr, flush=True)
            last = dict(rx=st.rx, matched=st.matched, bytes_out=st.bytes_out,
                        fifo=fifo.bytes if fifo is not None else 0)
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

        if out_fd is None and fifo is None:
            continue
        data = out.tobytes()            # 256 B for stereo, < PIPE_BUF -> atomic
        if fifo is not None:
            fifo.write(data, now)
        if out_fd is not None:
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
    if fifo is not None:
        fifo.close()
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
          f"dropped_chunks={st.dropped} underruns={st.underruns}"
          + (f" fifo_bytes={fifo.bytes} fifo_dropped={fifo.dropped}" if fifo is not None else ""),
          file=sys.stderr, flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
