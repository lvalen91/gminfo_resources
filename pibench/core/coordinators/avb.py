"""AVB (IEEE 1722 AVTP on T1 VLAN 2) coordinator: decode / analyze captured radio audio streams.

The radio (CSM) talks IEEE 1722 AVTP, EtherType 0x22f0, on 802.1Q VLAN 2 of the T1 link
(reference: platform/avb_audio_transport.md; nothing here is guessed, every table below cites
its firmware or capture source in that document's section 11):

  * AAF PCM audio, subtype 0x02, in the IEEE 1722a *Draft 6* header layout (the streamhandler
    runs with `compatibility.audio=d6_1722a`), NOT the IEEE 1722-2016 layout a generic dissector
    assumes. Per AVTP header offset: 16 format (0x04 = INT16), 17 zero, 18 nominal-sample-rate
    code (5 = 48 kHz), 19 bit depth, 20-21 stream_data_length, 22-23 channel count (BE16).
    A 1722-2016 dissector reads bytes 17-18 (`00 05`) as "user rate, 5 channels"; that is the
    rate code, and the channel count is the trailing word (`00 06` on the 6-channel stream).
  * A Draft 6 clock reference stream, subtype 0x05 (which 1722-2016 later reassigned to
    TSCF, hence the dissector's "ACF type 3, 1024 bytes" misread): offset 20-21 packet data
    length (4 + 8 x timestamps), 22-23 type (1 = audio sample), 24 nominal-frequency code
    (7 = 48 kHz), 26-27 timestamp interval in media-clock events (64), 28.. 64-bit gPTP
    nanosecond timestamps.

Frame offsets depend on where the capture was taken: on the T1 parent the 802.1Q tag is
intact (TPID at 12, EtherType at 16, AVTP header at 18); on a `<parent>.<vlan>` subinterface
the kernel has stripped it (EtherType at 12, AVTP header at 14). This module detects that per
frame from the bytes, so one decoder serves both (same rule as tools/bench/avb_listen.py).

This is a live vehicle network, so everything here is receive / analyze / local playback only:
  * nothing in this file ever transmits: no socket is opened, no frame is built for the wire,
    no CAN / calibration / power-mode / plug op is reachable from here.
  * avb.listen.* supervises ONE child process, tools/bench/avb_listen.py: a receive-only
    AF_PACKET reader that downmixes csm_amp to stereo and pipes it into `aplay` on the Pi's
    3.5 mm jack (local audio hardware, not the vehicle network). It is a subprocess, not a task
    in the daemon, because the per-packet decode + downmix is continuous pure-Python work
    (750 packets/s; 21-59 % of one Pi 4 core in bench runs) that
    must not share the event loop / GIL with the can0 keepalive. The interface is guarded by
    the T1 coordinator's _guard_iface(); the argv is exec'd, never a shell, never sudo.
  * avb.stream.* supervises a second run of the same script with --no-play
    --pcm-fifo: the stereo downmix goes into a named pipe next to the daemon socket instead of
    aplay, for the dashboard to relay to a browser. The daemon only creates the pipe (mkfifo)
    and never opens it: PCM flows child -> pipe -> dashboard, not through this event loop or
    the IPC socket. The child exits by itself after STREAM_FIFO_IDLE_S without a reader.
  * The two children are mutually exclusive (each is a full decode loop on the same AVTP
    traffic; 54 % + 30 % of one Pi 4 core measured with both running). The jack is the
    default; a PCM stream takes over from it and hands back (the "handoff", see
    AvbCoordinator._stream_start):
      - avb.stream.start stops a running jack listener through the avb.listen.stop path and
        records its start arguments;
      - when the stream child is gone, however it ended (avb.stream.stop, its own
        --fifo-idle / --duration exit, a crash, a failed start: all seen by _watch_listener),
        the jack listener is started again from that record after HANDOFF_RESTORE_DELAY_S.
        A new avb.stream.start inside that delay keeps the jack paused (no stop/start of
        aplay per browser reconnect);
      - only a listener stopped by the handoff is restored. avb.listen.stop drops the record
        (also while the stream runs or the restore is pending), so does a listener start;
      - avb.listen.start while a stream runs is refused (stream_active); the stream is never
        interrupted by a jack request;
      - the outcome of the last restore (ok / error) is in the `handoff` object of
        avb.listen.status and avb.stream.status.
  * avb.analyze reads an existing pcap, read-only. A `file=` path must be an existing regular
    .pcap inside the T1 capture directory (symlinks resolved); a `capture=` id is looked up
    in the T1 coordinator's own capture table and must not still be running.
  * avb.snapshot takes its bounded live window through the T1 coordinator's own
    t1.capture.start (same interface guard, same supervised promiscuous-receive dumpcap,
    same bounds); it adds no capture path of its own and the pcap is kept, never deleted.

Decoding is never in-loop: the pcap walk runs in a worker thread (asyncio.to_thread); the
listener is its own process (own session), stopped with SIGINT, which makes the script close
aplay's stdin, wait for aplay and print its totals. The supervisor then checks that the
child's whole process group is gone and SIGKILLs whatever is left of it.

Listener permission: the child inherits the daemon's ambient CAP_NET_RAW (AF_PACKET) and its
supplementary `audio` group (/dev/snd is root:audio 0660). Neither needs sudo at run time; a
permission failure is reported with the fix.

Ops (all args arrive over IPC, usually as strings from ctl.py key=value):
  avb.streams    the firmware-derived CSM stream table (ids, DMACs, channels, known positions)
  avb.analyze    file=<pcap in the T1 capture dir> | capture=<t1 capture id>
                 [stream=<16 hex>] [buckets=<1..600>] [max_frames=<n>]
                 per-stream inventory, AAF per-position activity (0-based positions: nonzero
                 samples, peak magnitude, first/last active time), AVTP timestamp cadence,
                 clock-reference decode, gPTP summary, firmware-table cross-check
                 (`id=` is accepted for `capture=`; see t1._named() for why a numeric id is
                 ignored)
  avb.snapshot   [seconds=<1..60>] [vlan=<id> | iface=<T1 iface>] + the avb.analyze options
                 one bounded T1 capture, then avb.analyze on it
  avb.listen.start   [vlan=<id> | iface=<T1 iface>] [positions=<0-based comma list>]
                     [device=<ALSA pcm>] [seconds=<1..86400>] [stats=<1..60>]
                     [buffer_us=<10000..2000000>] [pipe_bytes=<4096..1048576>] [play=false]
                     start the csm_amp -> jack listener (default end0.2, positions 0..5, the
                     Headphones card, unbounded). One listener at a time: refused, with the
                     running listener's view, while one is running (as t1.capture.start
                     refuses at its cap). Refused with stream_active while an avb.stream
                     runs
  avb.listen.status  running or not + the listener's last periodic stats (rates, totals,
                     per-position peak of the last interval and since start, underruns,
                     dropped chunks); `handoff`: jack paused for a stream / restore pending /
                     the last restore's result
  avb.listen.stop    SIGINT, wait for the script and its aplay to exit, report the final totals
                     (ok with running=false when nothing is running). Also cancels a pending
                     handoff restore: the jack then stays off after the stream ends
  avb.stream.start   [vlan=<id> | iface=<T1 iface>] [positions=<0-based comma list>]
                     [seconds=<1..86400>] [stats=<1..60>] [pipe_bytes=<4096..1048576>]
                     start the csm_amp -> named pipe PCM stream (default end0.2, positions 0,1;
                     S16_LE 48 kHz stereo, same downmix as the jack listener). The reply's
                     stream.fifo is the pipe to read. One stream at a time. A running jack
                     listener is stopped first and restarted with the same arguments when
                     the stream ends (reply / status key `handoff`)
  avb.stream.status  as avb.listen.status, for the stream (stats add fifo_bytes_per_s,
                     fifo_dropped, fifo_open)
  avb.stream.stop    as avb.listen.stop, for the stream
"""
from __future__ import annotations

import array
import asyncio
import bisect
import contextlib
import os
import re
import signal
import struct
import sys
import time
from collections import deque
from pathlib import Path

from . import t1 as t1_mod
from .base import Coordinator
from .t1 import T1Refused, _int_arg, _named, _truthy

ETH_P_8021Q = 0x8100
ETH_P_AVTP = 0x22F0
ETH_P_GPTP = 0x88F7
SUBTYPE_AAF = 0x02
SUBTYPE_CRF_D6 = 0x05           # 1722a Draft 6 clock reference (1722-2016 calls 0x05 TSCF)
AVTP_HDR_LEN = 24               # common stream header + AAF format words; payload follows
AAF_FORMAT_INT16 = 0x04

# AAF nominal-sample-rate code -> Hz. Firmware: IasAvbAudioStream::sampleRateTable in
# libias-media_transport-avb_streamhandler.so (.data 0x1681d0), index = code.
AAF_RATE_HZ = (0, 8000, 16000, 32000, 44100, 48000, 88200, 96000, 176400, 192000, 24000)
# Draft 6 clock-reference nominal-frequency code -> Hz. Firmware: the table read by
# IasAvbClockReferenceStream::decodeNominalFreq (.rodata 0x44590), index = code - 1.
CRF_D6_FREQ_HZ = {1: 8000, 2: 16000, 3: 32000, 4: 44100, 5: 88200, 6: 176400, 7: 48000,
                  8: 96000, 9: 192000}

# CSM profile stream table. Firmware: pluginias-media_transport-avb_configuration_reference.so,
# profile "CSM" (RX table .data 0x12700, TX table 0x127a0, clock-reference TX 0x12840); names
# from the ALSA table the static initializer builds. `wire` = seen in a bench capture with
# exactly this stream id + DMAC (platform/avb_audio_transport.md section 11).
KNOWN_STREAMS: dict[str, dict] = {
    "91e0f000fe810000": {"name": "clock_reference", "direction": "tx", "kind": "crf",
                         "dmac": "91:e0:f0:00:fe:01", "wire": True,
                         "note": "1722a Draft 6 clock reference: 1 gPTP timestamp per PDU, "
                                 "every 64 samples at 48 kHz"},
    "91e0f000fe810001": {"name": "csm_amp", "direction": "tx", "kind": "aaf", "channels": 6,
                         "dmac": "91:e0:f0:00:fe:02", "wire": True,
                         "note": "radio -> amplifier program audio",
                         "positions": {
                             "0": "media / call / voice / ringtone, left (bench-confirmed)",
                             "1": "media / call / voice / ringtone, right (bench-confirmed)",
                             "2": "navigation guidance (bench-confirmed)",
                             "3": "alarm / notification / system sound (bench-confirmed)",
                             "4": "crossbar EAVB sink 7, chime return pair (firmware; never "
                                  "observed nonzero)",
                             "5": "crossbar EAVB sink 7, chime return pair (firmware; never "
                                  "observed nonzero)"}},
    "91e0f000fe810002": {"name": "csm_rsi", "direction": "tx", "kind": "aaf", "channels": 4,
                         "dmac": "91:e0:f0:00:fe:03", "wire": True,
                         "note": "radio -> rear-seat infotainment; no PulseAudio sink is "
                                 "loaded for it in this build, only observed silent"},
    "91e0f000fe810003": {"name": "csm_tcp", "direction": "tx", "kind": "aaf", "channels": 1,
                         "dmac": "91:e0:f0:00:fe:06", "wire": False,
                         "note": "radio -> telematics: OnStar uplink, mono (asound.conf "
                                 "pcmOnstar_ul_pro_p); stream id not yet capture-verified"},
    "91e0f000fe820001": {"name": "rsi_csm", "direction": "rx", "kind": "aaf", "channels": 2,
                         "dmac": "91:e0:f0:00:fe:04", "wire": False,
                         "note": "rear-seat infotainment -> radio (RSE source)"},
    "91e0f000fe850001": {"name": "amp_csm", "direction": "rx", "kind": "aaf", "channels": 4,
                         "dmac": "91:e0:f0:00:fe:07", "wire": False,
                         "note": "amplifier -> radio"},
    "91e0f000fe840001": {"name": "tcp_csm", "direction": "rx", "kind": "aaf", "channels": 2,
                         "dmac": "91:e0:f0:00:fe:05", "wire": False,
                         "note": "telematics -> radio: slot 0 OnStar downlink, slot 1 prompt"},
}

DEFAULT_MAX_FRAMES = 500_000     # ~5.5 min of the two Bus 6 streams
MAX_MAX_FRAMES = 5_000_000
MAX_BUCKETS = 600
MAX_SNAPSHOT_S = 60
DEFAULT_SNAPSHOT_S = 5
SNAPSHOT_GRACE_S = 10.0          # dumpcap start/stop slack on top of the capture duration
# On the tagged parent: VLAN 2 (AVTP) plus untagged gPTP, nothing from the IP VLANs. The
# untagged test comes first because the BPF `vlan` keyword shifts later offsets.
SNAPSHOT_PARENT_FILTER = "ether proto 0x88f7 or vlan 2"
_TS_KEEP = 200_000               # (capture time, AVTP timestamp) pairs kept for gPTP correlation

# ----- avb.listen.* (supervised tools/bench/avb_listen.py) --------------------------------
# The script decodes exactly one payload shape: 6 positions x 64 frames x S16_BE = 768 bytes,
# i.e. csm_amp. The stream id is taken from the table above, not repeated here.
LISTEN_STREAM = next(sid for sid, info in KNOWN_STREAMS.items() if info["name"] == "csm_amp")
LISTEN_CHANNELS = KNOWN_STREAMS[LISTEN_STREAM]["channels"]
LISTEN_VLAN = 2
LISTEN_DEVICE = "plughw:CARD=Headphones,DEV=0"      # avb_listen.py's own default
LISTEN_STATS_S = 2
MAX_LISTEN_S = 24 * 3600
LISTEN_START_GRACE_S = 1.5       # how long to watch for an immediate failure (no iface, no
                                 # permission, aplay cannot open the device)
LISTEN_STOP_WAIT_S = 6.0         # SIGINT grace before SIGKILL (script: <= 0.5 s socket timeout
                                 # + <= 3 s aplay wait)
LISTEN_DRAIN_S = 1.0             # output still readable after the script exited
LISTEN_GROUP_WAIT_S = 1.0        # for the rest of the process group (aplay) to be gone
# ----- avb.stream.* (the same script, PCM into a named pipe instead of aplay) -----------------
STREAM_POSITIONS = (0, 1)        # default: the media stereo pair
STREAM_FIFO_IDLE_S = 15          # the child exits after this long with no reader on the pipe
# ----- jack <-> stream handoff ----------------------------------------------------------------
# After the stream child is gone, wait this long before the jack listener is started again. A
# stream that comes back inside the delay (browser reconnect, the dashboard's stop + start of
# a stale stream) leaves the jack paused, so aplay is not stopped and started per reconnect.
HANDOFF_RESTORE_DELAY_S = 2.0
# The avb.listen.start arguments a handoff records (everything _plan_listen reads).
_LISTEN_ARG_KEYS = ("stream", "vlan", "iface", "positions", "device", "seconds", "stats",
                    "buffer_us", "pipe_bytes", "play")
# An ALSA PCM name as ONE argv element of aplay -D: no leading '-', no whitespace / shell
# metacharacters (the argv is exec'd, so this only keeps junk out of aplay's parser and logs).
_ALSA_DEV_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_:=,.-]{0,63}$")
_KV_RE = re.compile(r"([A-Za-z_/]+)=\s*(-?\d+(?:\.\d+)?)")
_PEAK_RE = re.compile(r"peak=\[([-\d, ]*)\]")
_EXIT_RE = re.compile(r"exit after ([\d.]+)s")
_LISTEN_PERM_RE = re.compile(r"(?i)permission|not permitted|EACCES|EPERM")
LISTEN_PERM_FIX = ("the listener lacked a permission. It needs (no sudo at run time): the "
                   "daemon's ambient CAP_NET_RAW for the AF_PACKET socket "
                   "(AmbientCapabilities= in pibench-core.service) and the daemon in the "
                   "`audio` group for /dev/snd (SupplementaryGroups=audio in the unit drop-in, "
                   "then restart pibench-core).")
# avb_listen.py stats / exit-line keys -> view keys
_STAT_KEYS = {"t": "t_s", "rx/s": "rx_per_s", "match/s": "match_per_s",
              "out_B/s": "out_bytes_per_s", "tot_match": "matched", "other": "other",
              "badlen": "bad_len", "seq_gaps": "seq_gaps", "seq_lost": "seq_lost",
              "dropped_chunks": "dropped_chunks", "underruns": "underruns",
              "cpu": "cpu_pct", "rss": "rss_kb", "fifo_B/s": "fifo_bytes_per_s",
              "fifo_dropped": "fifo_dropped", "fifo_open": "fifo_open"}
_FINAL_KEYS = {"rx": "rx", "matched": "matched", "other": "other", "badlen": "bad_len",
               "seq_gaps": "seq_gaps", "seq_lost": "seq_lost", "bytes_out": "bytes_out",
               "dropped_chunks": "dropped_chunks", "underruns": "underruns",
               "fifo_bytes": "fifo_bytes", "fifo_dropped": "fifo_dropped"}


class PcapError(ValueError):
    """The file is not a classic pcap this module can walk."""


def _mac(b: bytes) -> str:
    return ":".join(f"{x:02x}" for x in b)


def iter_pcap(path):
    """Yield (timestamp_s, frame_bytes) from a classic pcap (either byte order, usec or nsec
    timestamps, Ethernet link type). dumpcap -F pcap, which t1.capture.start uses, writes this."""
    with open(path, "rb") as f:
        gh = f.read(24)
        if len(gh) < 24:
            raise PcapError("file shorter than a pcap global header")
        magic = gh[:4]
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            end = "<"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            end = ">"
        elif magic == b"\x0a\x0d\x0d\x0a":
            raise PcapError("pcapng is not supported; capture with t1.capture.start "
                            "(dumpcap -F pcap)")
        else:
            raise PcapError(f"not a pcap file (magic {magic.hex()})")
        frac = 1e-9 if magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d") else 1e-6
        linktype = struct.unpack(end + "I", gh[20:24])[0]
        if linktype != 1:
            raise PcapError(f"link type {linktype} is not Ethernet (1)")
        rec = struct.Struct(end + "IIII")
        while True:
            h = f.read(16)
            if len(h) < 16:
                return
            sec, sub, caplen, _orig = rec.unpack(h)
            data = f.read(caplen)
            if len(data) < caplen:
                return                      # truncated tail (capture cut mid-record)
            yield sec + sub * frac, data


def pcap_span(path, max_frames: int) -> tuple[float | None, float]:
    """(first timestamp, duration) of the first max_frames records, reading record headers only."""
    t0 = t = None
    n = 0
    with open(path, "rb") as f:
        gh = f.read(24)
        if len(gh) < 24:
            raise PcapError("file shorter than a pcap global header")
        if gh[:4] in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            end = "<"
        elif gh[:4] in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            end = ">"
        else:
            raise PcapError(f"not a classic pcap file (magic {gh[:4].hex()})")
        frac = 1e-9 if gh[:4] in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d") else 1e-6
        rec = struct.Struct(end + "IIII")
        while n < max_frames:
            h = f.read(16)
            if len(h) < 16:
                break
            sec, sub, caplen, _orig = rec.unpack(h)
            f.seek(caplen, os.SEEK_CUR)
            t = sec + sub * frac
            if t0 is None:
                t0 = t
            n += 1
    return t0, (t - t0) if n > 1 else 0.0


def locate_avtp(frame: bytes):
    """-> (ethertype, payload offset, vlan) for one Ethernet frame, or None if too short.
    vlan is {"vid", "pcp"} when an 802.1Q tag is present in the bytes (T1 parent capture),
    None when the kernel already stripped it (VLAN subinterface capture)."""
    if len(frame) < 14:
        return None
    et = (frame[12] << 8) | frame[13]
    if et != ETH_P_8021Q:
        return et, 14, None
    if len(frame) < 18:
        return None
    tci = (frame[14] << 8) | frame[15]
    return (frame[16] << 8) | frame[17], 18, {"vid": tci & 0x0FFF, "pcp": tci >> 13}


def decode_aaf_header(h: bytes) -> dict:
    """Decode the 24 AVTP header bytes of an AAF (subtype 0x02) frame.

    layout is "d6_1722a" (what this radio sends), "ieee1722_2016", or "unknown" when neither
    reading gives a channel count that divides the declared payload length; the raw format
    bytes are always returned so nothing is silently reinterpreted."""
    length = (h[20] << 8) | h[21]
    out = {"flags": h[1], "stream_id_valid": bool(h[1] & 0x80),
           "timestamp_valid": bool(h[1] & 0x01), "sequence": h[2],
           "stream_id": h[4:12].hex(), "avtp_timestamp": int.from_bytes(h[12:16], "big"),
           "format": h[16], "bit_depth": h[19], "stream_data_length": length,
           "format_raw": h[16:24].hex(), "layout": "unknown", "channels": None,
           "rate_code": None, "sample_rate": None}
    sample_bytes = h[19] // 8 if h[19] and h[19] % 8 == 0 else 0
    d6_ch = (h[22] << 8) | h[23]
    std_ch = ((h[17] & 0x03) << 8) | h[18]
    if sample_bytes and h[17] == 0 and d6_ch and length % (d6_ch * sample_bytes) == 0:
        out.update(layout="d6_1722a", channels=d6_ch, rate_code=h[18])
    elif sample_bytes and std_ch and length % (std_ch * sample_bytes) == 0:
        out.update(layout="ieee1722_2016", channels=std_ch, rate_code=h[17] >> 4)
    if out["rate_code"] is not None and out["rate_code"] < len(AAF_RATE_HZ):
        out["sample_rate"] = AAF_RATE_HZ[out["rate_code"]] or None
    return out


def decode_crf_d6(avtp: bytes) -> dict | None:
    """Decode a 1722a Draft 6 clock-reference PDU (subtype 0x05) from its AVTP bytes, or None
    if the bytes do not have that structure (e.g. a real IEEE 1722-2016 TSCF frame)."""
    if len(avtp) < 28:
        return None
    pdl = (avtp[20] << 8) | avtp[21]
    if pdl < 4 or (pdl - 4) % 8 or len(avtp) < 24 + pdl:
        return None
    n = (pdl - 4) // 8
    return {"flags": avtp[1], "sequence": avtp[2], "stream_id": avtp[4:12].hex(),
            "packet_data_length": pdl, "type": (avtp[22] << 8) | avtp[23],
            "nominal_freq_code": avtp[24], "nominal_freq_hz": CRF_D6_FREQ_HZ.get(avtp[24]),
            "timestamp_interval": (avtp[26] << 8) | avtp[27],
            "timestamps": [int.from_bytes(avtp[28 + 8 * i:36 + 8 * i], "big")
                           for i in range(n)],
            "header_raw": avtp[12:28].hex()}


def _signed32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x & 0x80000000 else x


class _Seq:
    """8-bit AVTP sequence continuity."""

    def __init__(self):
        self.prev = None
        self.gaps = 0
        self.lost = 0

    def feed(self, seq: int) -> None:
        if self.prev is not None:
            d = (seq - self.prev) & 0xFF
            if d != 1:
                self.gaps += 1
                if d and d < 128:
                    self.lost += d - 1
        self.prev = seq


class _Deltas:
    """Running min / max / sum of successive timestamp differences."""

    def __init__(self):
        self.prev = None
        self.n = 0
        self.total = 0
        self.lo = None
        self.hi = None
        self.wraps = 0

    def feed(self, v: int, modulo: int | None = None) -> None:
        if self.prev is not None:
            d = v - self.prev
            if modulo is not None:
                if d < 0:
                    self.wraps += 1
                d %= modulo
            self.n += 1
            self.total += d
            self.lo = d if self.lo is None else min(self.lo, d)
            self.hi = d if self.hi is None else max(self.hi, d)
        self.prev = v

    def view(self, nominal_ns: float | None) -> dict:
        mean = self.total / self.n if self.n else None
        out = {"intervals": self.n, "delta_ns_min": self.lo, "delta_ns_max": self.hi,
               "delta_ns_mean": round(mean, 3) if mean is not None else None,
               "nominal_delta_ns": round(nominal_ns, 3) if nominal_ns else None,
               "ppm_vs_nominal": None}
        if mean is not None and nominal_ns:
            out["ppm_vs_nominal"] = round((mean / nominal_ns - 1.0) * 1e6, 2)
        return out


class _Stream:
    def __init__(self, sid: str, subtype: int, frame: bytes, vlan, t: float):
        self.sid, self.subtype, self.vlan = sid, subtype, vlan
        self.dmac, self.smac = _mac(frame[0:6]), _mac(frame[6:12])
        self.t_first = self.t_last = t
        self.frames = 0
        self.frame_lens: dict[int, int] = {}
        self.seq = _Seq()
        self.ts = _Deltas()
        self.headers: dict[str, int] = {}      # distinct raw format words -> count
        self.hdr: dict | None = None           # first decoded header
        self.bad_len = 0
        self.undecoded = 0
        self.nonzero_frames = 0
        self.pos: list[dict] = []
        self.buckets: list[list[int]] = []
        self.crf_phase = [None, None, 0, 0]    # min, max, sum, n  (AAF ts - last CRF ts)
        self.ts_pairs: list[tuple[float, int]] = []
        self.crf_last: dict | None = None
        self.not_crf = 0


def analyze_pcap(path, stream: str | None = None, buckets: int = 0,
                 max_frames: int = DEFAULT_MAX_FRAMES) -> dict:
    """Walk one pcap and return the structured AVB analysis. Pure, synchronous, read-only.

    stream   only this stream id (16 hex chars) is reported; None = every stream found
    buckets  when > 0, each AAF stream also gets a per-position activity timeline of this many
             equal time slices (nonzero-sample counts), enough to see when a position woke up
    """
    want = stream.lower() if stream else None
    streams: dict[tuple[str, int], _Stream] = {}
    other: dict[str, int] = {}
    gptp = {"frames": 0, "sync": 0, "follow_up": 0, "announce": 0, "pdelay": 0, "other": 0,
            "sources": {}, "log_sync_interval": None, "clock_identity": None, "vlan_tagged": 0}
    sync_t: dict[int, float] = {}
    gptp_pairs: list[tuple[float, int]] = []        # (capture time of Sync, gPTP ns)
    last_crf_ts = None
    t0 = t_end = None
    total = 0
    truncated = False
    span_t0, span = pcap_span(path, max_frames) if buckets else (None, 0.0)

    for t, frame in iter_pcap(path):
        if total >= max_frames:
            truncated = True
            break
        total += 1
        if t0 is None:
            t0 = t
        t_end = t
        loc = locate_avtp(frame)
        if loc is None:
            other["runt"] = other.get("runt", 0) + 1
            continue
        et, off, vlan = loc
        if et == ETH_P_GPTP:
            _feed_gptp(gptp, frame, off, vlan, t, sync_t, gptp_pairs)
            continue
        if et != ETH_P_AVTP:
            key = f"0x{et:04x}" + (f"@vlan{vlan['vid']}" if vlan else "")
            other[key] = other.get(key, 0) + 1
            continue
        if len(frame) < off + 12:
            other["avtp_runt"] = other.get("avtp_runt", 0) + 1
            continue
        subtype = frame[off]
        sid = frame[off + 4:off + 12].hex()
        if want and sid != want:
            other["avtp_other_stream"] = other.get("avtp_other_stream", 0) + 1
            continue
        st = streams.get((sid, subtype))
        if st is None:
            st = streams[(sid, subtype)] = _Stream(sid, subtype, frame, vlan, t)
        st.frames += 1
        st.t_last = t
        st.frame_lens[len(frame)] = st.frame_lens.get(len(frame), 0) + 1
        st.seq.feed(frame[off + 2])
        if subtype == SUBTYPE_AAF:
            b = None
            if buckets:
                b = min(buckets - 1, int((t - span_t0) / span * buckets)) if span > 0 else 0
            _feed_aaf(st, frame, off, t, last_crf_ts, b, buckets)
        elif subtype == SUBTYPE_CRF_D6:
            crf = decode_crf_d6(frame[off:])
            if crf is None:
                st.not_crf += 1
            else:
                st.crf_last = crf
                if st.hdr is None:
                    st.hdr = crf
                for ts in crf["timestamps"]:
                    st.ts.feed(ts)
                    last_crf_ts = ts
                    if len(st.ts_pairs) < _TS_KEEP:
                        st.ts_pairs.append((t, ts))

    duration = (t_end - t0) if total > 1 else 0.0
    out_streams = [_stream_view(st, t0, gptp_pairs, buckets, duration)
                   for st in sorted(streams.values(), key=lambda s: (s.sid, s.subtype))]
    gptp["sync_follow_up_pairs"] = len(gptp_pairs)
    if len(gptp_pairs) >= 2:
        (ta, ga), (tb, gb) = gptp_pairs[0], gptp_pairs[-1]
        gptp["time_first_ns"] = ga
        if tb > ta:
            gptp["rate_vs_capture_clock"] = round((gb - ga) / 1e9 / (tb - ta), 9)
    return {"ok": True, "file": str(path), "frames": total, "truncated": truncated,
            "max_frames": max_frames, "duration_s": round(duration, 6),
            "capture_start": t0, "avtp_frames": sum(s.frames for s in streams.values()),
            "streams": out_streams, "gptp": gptp, "other_frames": other,
            "position_numbering": "0-based (position 0 is the first sample of each frame)"}


def _feed_gptp(g, frame, off, vlan, t, sync_t, pairs) -> None:
    g["frames"] += 1
    if vlan is not None:
        g["vlan_tagged"] += 1
    p = frame[off:]
    if len(p) < 34:
        g["other"] += 1
        return
    src = _mac(frame[6:12])
    g["sources"][src] = g["sources"].get(src, 0) + 1
    mt = p[0] & 0x0F
    seq = (p[30] << 8) | p[31]
    if mt == 0x0:
        g["sync"] += 1
        g["log_sync_interval"] = struct.unpack("b", p[33:34])[0]
        g["clock_identity"] = p[20:28].hex()
        sync_t[seq] = t
        if len(sync_t) > 64:                       # only the latest few Syncs can still pair
            for k in sorted(sync_t, key=sync_t.get)[:32]:
                del sync_t[k]
    elif mt == 0x8:
        g["follow_up"] += 1
        if seq in sync_t and len(p) >= 44:
            ns = int.from_bytes(p[34:40], "big") * 10**9 + int.from_bytes(p[40:44], "big")
            corr = struct.unpack(">q", p[8:16])[0] >> 16      # correctionField, whole ns
            pairs.append((sync_t.pop(seq), ns + corr))      # ints: 1e18 ns exceeds a float
    elif mt == 0xB:
        g["announce"] += 1
    elif mt in (0x2, 0x3, 0xA):
        g["pdelay"] += 1
    else:
        g["other"] += 1


def _feed_aaf(st: _Stream, frame: bytes, off: int, t: float, last_crf_ts,
              bucket: int | None = None, buckets: int = 0) -> None:
    if len(frame) < off + AVTP_HDR_LEN:
        st.bad_len += 1
        return
    h = decode_aaf_header(frame[off:off + AVTP_HDR_LEN])
    st.headers[h["format_raw"]] = st.headers.get(h["format_raw"], 0) + 1
    if st.hdr is None:
        st.hdr = h
    if h["timestamp_valid"]:
        ts = h["avtp_timestamp"]
        st.ts.feed(ts, modulo=1 << 32)
        if len(st.ts_pairs) < _TS_KEEP:
            st.ts_pairs.append((t, ts))
        if last_crf_ts is not None:
            d = _signed32(ts - (last_crf_ts & 0xFFFFFFFF))
            c = st.crf_phase
            c[0] = d if c[0] is None else min(c[0], d)
            c[1] = d if c[1] is None else max(c[1], d)
            c[2] += d
            c[3] += 1
    plen = h["stream_data_length"]
    pay = frame[off + AVTP_HDR_LEN:off + AVTP_HDR_LEN + plen]
    if len(pay) < plen:                 # do not read Ethernet padding / a cut frame as PCM
        st.bad_len += 1
        return
    nz = len(pay) - pay.count(0)
    if nz:
        st.nonzero_frames += 1
    ch = h["channels"]
    if not ch or h["format"] != AAF_FORMAT_INT16 or h["bit_depth"] != 16 \
            or h["format_raw"] != st.hdr["format_raw"]:
        st.undecoded += 1
        return
    if not st.pos:
        st.pos = [{"nonzero_samples": 0, "peak": 0, "first": None, "last": None}
                  for _ in range(ch)]
        if buckets:
            st.buckets = [[0] * buckets for _ in range(ch)]
    if not nz:
        return
    samples = array.array("h", pay)
    if sys.byteorder == "little":
        samples.byteswap()                              # S16_BE on the wire
    for p in range(ch):
        col = samples[p::ch]
        n = len(col) - col.count(0)
        if not n:
            continue
        rec = st.pos[p]
        rec["nonzero_samples"] += n
        if bucket is not None:
            st.buckets[p][bucket] += n
        pk = max(max(col), -min(col))
        if pk > rec["peak"]:
            rec["peak"] = pk
        if rec["first"] is None:
            rec["first"] = t
        rec["last"] = t


def _presentation(pairs, gptp_pairs, modulo32: bool) -> dict | None:
    """Stream timestamp minus the gPTP time at which the frame was captured (gPTP time taken
    from the Sync/Follow_Up pairs in the same pcap, linearly interpolated). This is the lead
    of the presentation time over the wire time, as seen by a capture host whose own receive
    latency is included, so it is an upper-bounded estimate, not a calibrated measurement."""
    if len(gptp_pairs) < 2:
        return None
    gt = [p[0] for p in gptp_pairs]
    vals = []
    for t, ts in pairs:
        if not gt[0] <= t <= gt[-1]:
            continue
        i = min(max(bisect.bisect_right(gt, t) - 1, 0), len(gptp_pairs) - 2)
        (ta, ga), (tb, gb) = gptp_pairs[i], gptp_pairs[i + 1]
        if tb <= ta:
            continue
        g = ga + int((t - ta) * (gb - ga) / (tb - ta))
        vals.append(_signed32(ts - (g & 0xFFFFFFFF)) if modulo32 else ts - g)
    if not vals:
        return None
    vals.sort()
    n = len(vals)
    return {"samples": n, "min_ns": int(vals[0]), "median_ns": int(vals[n // 2]),
            "max_ns": int(vals[-1]),
            "basis": "stream timestamp - gPTP time (Sync/Follow_Up in this capture) at the "
                     "frame's capture time; includes capture-host receive latency"}


def _stream_view(st: _Stream, t0, gptp_pairs, buckets, duration) -> dict:
    known = KNOWN_STREAMS.get(st.sid)
    span = st.t_last - st.t_first
    v = {"stream_id": st.sid, "subtype": st.subtype,
         "name": known["name"] if known else None, "known": bool(known),
         "dmac": st.dmac, "smac": st.smac, "vlan": st.vlan,
         "frames": st.frames, "pps": round((st.frames - 1) / span, 3) if span > 0 else None,
         "frame_lengths": {str(k): n for k, n in sorted(st.frame_lens.items())},
         "seq_gaps": st.seq.gaps, "seq_lost": st.seq.lost,
         "first_s": round(st.t_first - t0, 6), "last_s": round(st.t_last - t0, 6)}
    if known:
        v["firmware"] = {"direction": known["direction"], "dmac": known["dmac"],
                         "dmac_matches": known["dmac"] == st.dmac,
                         "channels": known.get("channels"), "note": known["note"]}
    if st.subtype == SUBTYPE_AAF:
        h = st.hdr or {}
        ch = h.get("channels")
        rate = h.get("sample_rate")
        fpp = None
        if ch and h.get("bit_depth"):
            fpp = h["stream_data_length"] // (ch * (h["bit_depth"] // 8))
        v.update(kind="aaf", layout=h.get("layout"), format=h.get("format"),
                 format_raw=h.get("format_raw"), header_variants=len(st.headers),
                 rate_code=h.get("rate_code"), sample_rate=rate, bit_depth=h.get("bit_depth"),
                 channels=ch, stream_data_length=h.get("stream_data_length"),
                 frames_per_packet=fpp, nonzero_frames=st.nonzero_frames,
                 bad_length_frames=st.bad_len, undecoded_frames=st.undecoded)
        if known and known.get("channels") is not None:
            v["firmware"]["channels_match"] = known["channels"] == ch
        labels = (known or {}).get("positions") or {}
        v["positions"] = [
            {"position": i, "active": bool(r["nonzero_samples"]),
             "nonzero_samples": r["nonzero_samples"], "peak": r["peak"],
             "first_active_s": None if r["first"] is None else round(r["first"] - t0, 4),
             "last_active_s": None if r["last"] is None else round(r["last"] - t0, 4),
             **({"label": labels[str(i)]} if str(i) in labels else {})}
            for i, r in enumerate(st.pos)]
        v["active_positions"] = [p["position"] for p in v["positions"] if p["active"]]
        if buckets and st.buckets:
            v["timeline"] = {"buckets": buckets,
                             "bucket_s": round(duration / buckets, 6) if duration else None,
                             "nonzero_samples": {str(i): b for i, b in enumerate(st.buckets)}}
        nominal = fpp / rate * 1e9 if fpp and rate else None
        v["timestamp"] = {**st.ts.view(nominal), "wraps_32bit": st.ts.wraps,
                          "presentation_lead": _presentation(st.ts_pairs, gptp_pairs, True)}
        c = st.crf_phase
        if c[3]:
            v["timestamp"]["minus_last_clock_reference_ns"] = {
                "min": c[0], "max": c[1], "mean": round(c[2] / c[3], 1), "samples": c[3]}
    elif st.subtype == SUBTYPE_CRF_D6 and st.crf_last is not None:
        c = st.hdr
        nominal = None
        if c["nominal_freq_hz"] and c["timestamp_interval"]:
            nominal = c["timestamp_interval"] / c["nominal_freq_hz"] * 1e9
        v.update(kind="crf_d6", layout="d6_1722a", crf_type=c["type"],
                 nominal_freq_code=c["nominal_freq_code"],
                 nominal_freq_hz=c["nominal_freq_hz"],
                 timestamp_interval=c["timestamp_interval"],
                 timestamps_per_pdu=len(c["timestamps"]),
                 packet_data_length=c["packet_data_length"], header_raw=c["header_raw"],
                 undecoded_frames=st.not_crf,
                 first_timestamp_ns=st.ts_pairs[0][1] if st.ts_pairs else None,
                 last_timestamp_ns=st.crf_last["timestamps"][-1] if st.crf_last["timestamps"]
                 else None,
                 timestamp={**st.ts.view(nominal),
                            "presentation_lead": _presentation(st.ts_pairs, gptp_pairs, False)})
    else:
        v.update(kind="unknown", undecoded_frames=st.frames,
                 note="AVTP subtype not decoded here (only AAF 0x02 and the Draft 6 clock "
                      "reference 0x05 are)")
    return v


def _num(text: str):
    return float(text) if "." in text else int(text)


def _listen_script() -> str:
    """tools/bench/avb_listen.py. PIBENCH_AVB_LISTEN names the file; else it is the sibling of
    the bench_can directory the deploy already points at (PIBENCH_BENCH_CAN_DIR =
    <checkout>/tools/bench/bench_can); else relative to this package (a repo checkout)."""
    env = os.environ.get("PIBENCH_AVB_LISTEN")
    if env:
        return env
    bench_can = os.environ.get("PIBENCH_BENCH_CAN_DIR")
    if bench_can:
        return str(Path(bench_can).parent / "avb_listen.py")
    return str(Path(__file__).resolve().parents[3] / "tools" / "bench" / "avb_listen.py")


def _stream_fifo() -> str:
    """The avb.stream named pipe: PIBENCH_AVB_PCM_FIFO, else avb_pcm.fifo next to the daemon
    socket (the unit's RuntimeDirectory, 0750, service user only)."""
    env = os.environ.get("PIBENCH_AVB_PCM_FIFO")
    if env:
        return env
    sock = os.environ.get("PIBENCH_SOCKET", "/run/pibench/core.sock")
    return str(Path(sock).parent / "avb_pcm.fifo")


def _ensure_fifo(path: str) -> str | None:
    """Create the named pipe if it is missing (0600). -> an error string, or None when a pipe
    is there. Never opens it."""
    if not os.path.lexists(path):
        try:
            os.mkfifo(path, 0o600)
        except OSError as e:
            return f"cannot create the PCM pipe {path} ({type(e).__name__}: {e})"
        return None
    # is_fifo() follows a symlink; a link is refused outright so the pipe is the path itself
    if os.path.islink(path) or not Path(path).is_fifo():
        return f"{path} exists and is not a named pipe"
    return None


class _Listener:
    """One supervised avb_listen.py run and what its output said."""

    def __init__(self, iface: str, positions: list[int], device: str, play: bool,
                 bounds: dict, argv: list[str], fifo: str | None = None):
        self.iface, self.positions, self.device, self.play = iface, positions, device, play
        self.bounds, self.argv, self.fifo = bounds, argv, fifo
        self.req: dict = {}                     # the start arguments, as given (for a handoff)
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
        self.stats: dict | None = None          # the last periodic stats line
        self._stats_at: float | None = None
        self.intervals = 0
        self.peak_max = [0] * len(positions)    # since start (the script's peak is per interval)
        self.final: dict | None = None          # the script's exit totals
        self.group: dict | None = None          # process-group check after exit
        self.error: str | None = None
        self.task: asyncio.Task | None = None

    def note(self, line: str) -> None:
        if line.startswith("[stats "):
            kv = {k: _num(v) for k, v in _KV_RE.findall(line)}
            st = {_STAT_KEYS[k]: v for k, v in kv.items() if k in _STAT_KEYS}
            m = _PEAK_RE.search(line)
            if m:
                peak = [int(x) for x in m.group(1).split(",") if x.strip()]
                if len(peak) == len(self.positions):
                    st["peak"] = peak
                    self.peak_max = [max(a, b) for a, b in zip(self.peak_max, peak)]
            self.stats, self._stats_at = st, time.monotonic()
            self.intervals += 1
            return                              # periodic: kept as stats, not in the tail
        self.tail.append(line)
        m = _EXIT_RE.search(line)
        if m:
            kv = {k: _num(v) for k, v in _KV_RE.findall(line)}
            self.final = {"elapsed_s": float(m.group(1)),
                          **{_FINAL_KEYS[k]: v for k, v in kv.items() if k in _FINAL_KEYS}}

    def view(self) -> dict:
        end = self._t1 if self._t1 is not None else time.monotonic()
        labels = KNOWN_STREAMS[LISTEN_STREAM]["positions"]
        last = (self.stats or {}).get("peak")
        stats = None
        if self.stats is not None:
            stats = {**self.stats, "age_s": round(end - self._stats_at, 2)}
        return {"state": self.state, "running": self.state == "running", "pid": self.pid,
                "rc": self.rc, "iface": self.iface, "stream_id": LISTEN_STREAM,
                "stream": KNOWN_STREAMS[LISTEN_STREAM]["name"], "positions": self.positions,
                "device": self.device if self.play else None, "play": self.play,
                "bounds": self.bounds, "duration_s": round(end - self._t0, 2),
                "started": self.started, "ended": self.ended,
                "stats_intervals": self.intervals, "stats": stats,
                "peaks": [{"position": p, "peak": last[i] if last else None,
                           "peak_max": self.peak_max[i], "label": labels.get(str(p))}
                          for i, p in enumerate(self.positions)],
                "final": self.final, "group": self.group, "error": self.error,
                "argv": self.argv, "tail": list(self.tail)[-6:],
                **({"fifo": self.fifo, "format": "S16_LE", "rate": 48000, "channels": 2}
                   if self.fifo else {})}


# slot attribute -> (reply key, op prefix, what an error message calls it)
_SLOTS = {"listener": ("listener", "avb.listen", "listener"),
          "streamer": ("stream", "avb.stream", "PCM stream")}


class AvbCoordinator(Coordinator):
    name = "avb"

    def __init__(self, state, t1=None) -> None:
        super().__init__(state)
        self.t1 = t1            # the T1Coordinator: capture ids + the snapshot capture
        self.listener: _Listener | None = None      # the current / most recent listener
        self.streamer: _Listener | None = None      # the current / most recent avb.stream run
        # Jack <-> stream handoff. _handoff is set only by _stream_start, when IT stopped a
        # running jack listener: {"req": that listener's start arguments, "since", "positions",
        # "device", "pid"}. It is what gets restored; nothing else ever is.
        self._handoff: dict | None = None
        self._restore_task: asyncio.Task | None = None  # the pending (delayed) restore
        self._last_restore: dict | None = None      # outcome of the last restore / why none
        self._closing = False
        # One start / stop / restore at a time: each of them awaits (child exit, start grace),
        # and the handoff decisions must not interleave with another op's.
        self._lock = asyncio.Lock()

    def describe(self) -> str:
        return ("IEEE 1722 AVTP decode of T1 VLAN 2 captures (avb.streams / avb.analyze / "
                "avb.snapshot): AAF per-position activity, clock-reference and gPTP timing; "
                "receive/analyze only, never transmits, captures only through t1.capture.*. "
                "avb.listen.start / .status / .stop: one supervised receive-only "
                "avb_listen.py child playing csm_amp out the local 3.5 mm jack. "
                "avb.stream.start / .status / .stop: a second such child writing the stereo "
                "downmix into a local named pipe (read by the dashboard's browser relay). "
                "The two are mutually exclusive: a stream pauses a running jack listener and "
                "the jack is restored when the stream ends")

    async def handle(self, op: str, req: dict | None = None) -> dict:
        req = req or {}
        fn = {"avb.streams": self._streams, "avb.analyze": self._analyze,
              "avb.snapshot": self._snapshot, "avb.listen.start": self._listen_start,
              "avb.listen.status": self._listen_status,
              "avb.listen.stop": self._listen_stop,
              "avb.stream.start": self._stream_start,
              "avb.stream.status": self._stream_status,
              "avb.stream.stop": self._stream_stop}.get(op)
        if fn is None:
            return {"ok": False, "error": f"avb has no op {op!r}"}
        try:
            return await fn(req)
        except T1Refused as e:
            return {"ok": False, "refused": True, "error": str(e)}

    # ----- avb.streams --------------------------------------------------------------------
    async def _streams(self, req: dict | None = None) -> dict:
        return {"ok": True, "vlan": 2, "ethertype": f"0x{ETH_P_AVTP:04x}",
                "profile": "CSM", "aaf_layout": "d6_1722a",
                "position_numbering": "0-based",
                "streams": [{"stream_id": sid, **info} for sid, info in KNOWN_STREAMS.items()],
                "source": "pluginias-media_transport-avb_configuration_reference.so profile "
                          "CSM; see platform/avb_audio_transport.md section 11"}

    # ----- argument validation ------------------------------------------------------------
    @staticmethod
    def _options(req: dict) -> dict:
        stream = req.get("stream")
        if stream is not None and str(stream).strip() != "":
            stream = str(stream).strip().lower().replace(":", "")
            if len(stream) != 16 or any(c not in "0123456789abcdef" for c in stream):
                raise T1Refused("stream must be a 16-hex-digit AVTP stream id")
        else:
            stream = None
        return {"stream": stream,
                "buckets": _int_arg(req, "buckets", 1, MAX_BUCKETS) or 0,
                "max_frames": _int_arg(req, "max_frames", 1, MAX_MAX_FRAMES)
                or DEFAULT_MAX_FRAMES}

    def _capture_path(self, cid: str) -> str:
        caps = getattr(self.t1, "captures", None) or {}
        cap = caps.get(cid)
        if cap is None:
            raise T1Refused(f"no T1 capture {cid!r} (known: {list(caps)})")
        if cap.state == "running":
            raise T1Refused(f"capture {cid} is still running; stop it or wait for it to finish")
        return cap.out

    @staticmethod
    def _file_path(raw) -> str:
        raw = str(raw)
        p = Path(raw)
        if "\x00" in raw or not p.is_absolute() or ".." in p.parts:
            raise T1Refused("file must be an absolute path without '..'")
        if p.suffix.lower() not in (".pcap", ".cap"):
            raise T1Refused("file must end in .pcap")
        base = Path(os.path.realpath(t1_mod._capture_dir()))
        real = Path(os.path.realpath(p))
        if base != real.parent and base not in real.parents:
            raise T1Refused(f"file must be inside the T1 capture directory {base} "
                            "(or pass capture=<t1 capture id>)")
        return str(real)

    # ----- avb.analyze --------------------------------------------------------------------
    async def _analyze(self, req: dict) -> dict:
        opts = self._options(req)
        cid = _named(req, "capture")
        if cid and req.get("file"):
            raise T1Refused("pass either file or capture, not both")
        if cid:
            path, source = self._capture_path(cid), {"capture_id": cid}
        elif req.get("file"):
            path, source = self._file_path(req["file"]), {}
        else:
            raise T1Refused("avb.analyze needs file=<pcap in the T1 capture dir> or "
                            "capture=<t1 capture id>")
        return await self._decode(path, opts, source)

    async def _decode(self, path: str, opts: dict, extra: dict) -> dict:
        if not os.path.isfile(path):
            return {"ok": False, "file": path, "error": f"no such pcap file: {path}", **extra}
        try:
            out = await asyncio.to_thread(analyze_pcap, path, **opts)
        except PcapError as e:
            return {"ok": False, "file": path, "error": str(e), **extra}
        except OSError as e:
            return {"ok": False, "file": path, "error": f"cannot read {path}: {e}", **extra}
        out.update(extra)
        return out

    # ----- avb.snapshot -------------------------------------------------------------------
    async def _snapshot(self, req: dict) -> dict:
        if self.t1 is None:
            return {"ok": False, "error": "no T1 coordinator available for a live capture"}
        opts = self._options(req)
        seconds = _int_arg(req, "seconds", 1, MAX_SNAPSHOT_S) or DEFAULT_SNAPSHOT_S
        creq: dict = {"seconds": str(seconds)}
        if req.get("vlan") not in (None, ""):
            if req.get("iface"):
                raise T1Refused("pass either iface or vlan, not both")
            creq["vlan"] = str(req["vlan"])
        elif req.get("iface"):
            creq["iface"] = str(req["iface"])
        if "vlan" not in creq and "." not in str(creq.get("iface") or ""):
            creq["filter"] = SNAPSHOT_PARENT_FILTER     # tagged parent: VLAN 2 + gPTP only
        start = await self.t1.handle("t1.capture.start", creq)   # T1's own guards apply
        if not start.get("ok"):
            return {"ok": False, "stage": "capture", "error": start.get("error"),
                    "capture": start}
        cap = self.t1.captures[start["id"]]
        try:
            await asyncio.wait_for(asyncio.shield(cap.task), seconds + SNAPSHOT_GRACE_S)
        except asyncio.TimeoutError:
            await self.t1.handle("t1.capture.stop", {"capture": cap.id})
        view = cap.view()
        summary = {k: view[k] for k in ("id", "state", "iface", "out", "filter", "packets",
                                        "dropped", "duration_s", "error")}
        if cap.state == "failed":
            return {"ok": False, "stage": "capture", "error": cap.error, "capture": summary}
        return await self._decode(cap.out, opts, {"capture": summary})

    # ----- avb.listen.* -------------------------------------------------------------------
    async def _spawn_listener(self, argv: list[str]):
        """Start the listener child in its own session, so it and its aplay form one process
        group that can be checked / reaped as a unit. (Patched in tests.)"""
        return await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, start_new_session=True)

    @staticmethod
    def _group_signal(pgid: int, sig: int) -> bool:
        """Signal the listener's process group; sig 0 only probes. -> the group still has a
        member. (Patched in tests: no real pid is ever signalled there.)"""
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def _plan_listen(self, req: dict, fifo: str | None = None) -> _Listener:
        """Validate an avb.listen.start request (fifo=None) or an avb.stream.start request
        (fifo = the named pipe: no aplay, PCM into the pipe). No I/O; raises T1Refused."""
        if fifo is not None:
            for k in ("device", "play", "buffer_us"):
                if req.get(k) not in (None, ""):
                    raise T1Refused(f"avb.stream.start takes no {k}= (it does not play on the "
                                    "Pi; use avb.listen.start for the jack)")
        stream = self._options({"stream": req.get("stream")})["stream"]
        if stream is not None and stream != LISTEN_STREAM:
            raise T1Refused(f"avb.listen / avb.stream decode only csm_amp ({LISTEN_STREAM}): the listener "
                            f"decodes the {LISTEN_CHANNELS}-position payload")
        vlan = _int_arg(req, "vlan", t1_mod.VLAN_MIN, t1_mod.VLAN_MAX)
        if vlan is not None and req.get("iface"):
            raise T1Refused("pass either iface or vlan, not both")
        iface = t1_mod._guard_iface(req.get("iface") if req.get("iface")
                                    else t1_mod._subif(LISTEN_VLAN if vlan is None else vlan))
        raw = req.get("positions")
        if raw is None or str(raw).strip() == "":
            positions = list(range(LISTEN_CHANNELS)) if fifo is None else list(STREAM_POSITIONS)
        else:
            try:
                positions = sorted({int(p.strip(), 10) for p in str(raw).split(",")
                                    if p.strip() != ""})
            except ValueError:
                raise T1Refused(f"positions must be a comma list of 0-based integers, got "
                                f"{raw!r}") from None
            if not positions or positions[0] < 0 or positions[-1] >= LISTEN_CHANNELS:
                raise T1Refused(f"positions must be within 0..{LISTEN_CHANNELS - 1} (0-based)")
        device = str(req.get("device") or LISTEN_DEVICE).strip()
        if not _ALSA_DEV_RE.match(device):
            raise T1Refused("device must be an ALSA PCM name (letters, digits and _ : = , . -; "
                            "e.g. plughw:CARD=Headphones,DEV=0)")
        seconds = _int_arg(req, "seconds", 1, MAX_LISTEN_S)
        stats = _int_arg(req, "stats", 1, 60) or LISTEN_STATS_S
        buffer_us = _int_arg(req, "buffer_us", 10_000, 2_000_000)
        pipe_bytes = _int_arg(req, "pipe_bytes", 4096, 1 << 20)
        play = req.get("play")
        play = True if play is None or str(play).strip() == "" else _truthy(play)
        if fifo is not None:
            play = False
        # Each value is its own argv element: no shell, nothing to escape, no sudo.
        argv = [sys.executable, _listen_script(), "--iface", iface,
                "--stream-id", LISTEN_STREAM,
                "--positions", ",".join(str(p) for p in positions),
                "--device", device, "--stats", str(stats)]
        if seconds is not None:
            argv += ["--duration", str(seconds)]
        if buffer_us is not None:
            argv += ["--buffer-us", str(buffer_us)]
        if pipe_bytes is not None:
            argv += ["--pipe-bytes", str(pipe_bytes)]
        if not play:
            argv.append("--no-play")
        if fifo is not None:
            argv += ["--pcm-fifo", fifo, "--fifo-idle", str(STREAM_FIFO_IDLE_S)]
        lis = _Listener(iface, positions, device, play,
                        {"seconds": seconds, "stats_s": stats, "buffer_us": buffer_us,
                         "pipe_bytes": pipe_bytes}, argv, fifo)
        lis.req = {k: req[k] for k in _LISTEN_ARG_KEYS if req.get(k) not in (None, "")}
        return lis

    # ----- jack <-> stream handoff --------------------------------------------------------
    def _running(self, slot: str) -> bool:
        lis = getattr(self, slot)
        return lis is not None and lis.state == "running"

    def _cancel_restore(self) -> bool:
        """Cancel a restore that is still waiting out its delay. -> one was pending. (The task
        clears _restore_task before it starts the listener, so a start is never cancelled.)"""
        task, self._restore_task = self._restore_task, None
        if task is None or task.done():
            return False
        task.cancel()
        return True

    def _drop_handoff(self, why: str) -> None:
        """Forget the paused jack listener: it will not be restored."""
        pending = self._cancel_restore()
        if self._handoff is not None or pending:
            self._last_restore = {"at": time.time(), "restored": False, "ok": True,
                                  "error": None, "note": why}
        self._handoff = None

    def _stream_ended(self) -> None:
        """The stream child is gone (called by _watch_listener for every way it can end, and
        by _stream_start when it never got as far as a child). Schedules the jack restore if
        the handoff paused one. Synchronous, idempotent."""
        if self._closing or self._handoff is None:
            return
        if self._restore_task is not None and not self._restore_task.done():
            return
        self._restore_task = asyncio.create_task(self._restore_jack())

    async def _restore_jack(self) -> None:
        await asyncio.sleep(HANDOFF_RESTORE_DELAY_S)    # cancelled here by a returning stream
        async with self._lock:
            self._restore_task = None                   # from here on: not cancellable
            ho = self._handoff
            if ho is None or self._closing:
                return
            if self._running("streamer"):               # a stream took over again: stay paused
                return
            self._handoff = None
            res = {"at": time.time(), "restored": False, "ok": False, "error": None,
                   "positions": ho["positions"], "device": ho["device"]}
            if self._running("listener"):
                res.update(ok=True, note="a jack listener was already running")
                self._last_restore = res
                return
            try:
                out = await self._start("listener", dict(ho["req"]))
            except T1Refused as e:
                out = {"ok": False, "error": str(e)}
            except Exception as e:   # noqa: BLE001 -- a task: report, never lose the reason
                out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            lis = out.get("listener") or {}
            if out.get("ok") and out.get("running"):
                res.update(restored=True, ok=True, pid=lis.get("pid"))
            else:
                res["error"] = ("the jack listener could not be restarted after the PCM "
                                "stream ended: "
                                + str(out.get("error") or f"listener {lis.get('state')}"))
            self._last_restore = res        # published only once the outcome is known

    def _handoff_view(self) -> dict:
        ho = self._handoff
        pending = self._restore_task is not None and not self._restore_task.done()
        return {"jack_paused": ho is not None, "restore_pending": pending,
                "since": ho["since"] if ho else None,
                "positions": ho["positions"] if ho else None,
                "device": ho["device"] if ho else None,
                "restore_delay_s": HANDOFF_RESTORE_DELAY_S,
                "last_restore": self._last_restore}

    async def _listen_start(self, req: dict) -> dict:
        async with self._lock:
            st = self.streamer
            if st is not None and st.state == "running":
                # Refused rather than stopping the stream: a jack request must not silently
                # cut off a browser that is playing, and the two decode loops must not both
                # run. The owner ends the stream first; the handoff record is left as it is.
                return {"ok": False, "refused": True, "stream_active": True,
                        "error": f"a PCM stream (browser audio) is active (pid {st.pid}) and "
                                 "the jack listener is paused while it runs; avb.stream.stop "
                                 "it first", "stream": st.view(),
                        "handoff": self._handoff_view()}
            lis = self._plan_listen(req)                # a bad request changes nothing
            if not self._running("listener"):
                # an explicit start replaces whatever the handoff was going to restore
                self._drop_handoff("superseded by avb.listen.start")
            return {**await self._start("listener", req, lis),
                    "handoff": self._handoff_view()}

    async def _stream_start(self, req: dict) -> dict:
        async with self._lock:
            if self._running("streamer"):
                return await self._start("streamer", req)       # the already_running refusal
            plan = self._plan_listen(req, _stream_fifo())       # a bad request changes nothing
            # A restore still waiting out its delay is cancelled and the record kept: the jack
            # simply stays paused across a stream stop + start.
            self._cancel_restore()
            jack = self.listener
            if jack is not None and jack.state == "running":
                stop = await self._stop("listener")             # the avb.listen.stop path
                if jack.state == "running":
                    return {"ok": False, "error": "the running jack listener could not be "
                            "stopped, so the PCM stream was not started: "
                            + str(stop.get("error")), "listener": stop.get("listener"),
                            "handoff": self._handoff_view()}
                self._handoff = {"req": dict(jack.req), "since": time.time(),
                                 "positions": jack.positions,
                                 "device": jack.device if jack.play else None,
                                 "pid": jack.pid}
            out = await self._start("streamer", req, plan)
            if not self._running("streamer"):
                self._stream_ended()        # never got a child (or it is already gone)
            return {**out, "handoff": self._handoff_view()}

    async def _start(self, slot: str, req: dict, lis: _Listener | None = None) -> dict:
        key, op, what = _SLOTS[slot]
        cur = getattr(self, slot)
        if cur is not None and cur.state == "running":
            return {"ok": False, "refused": True, "already_running": True,
                    "error": f"a {what} is already running (pid {cur.pid}); "
                             f"{op}.stop it first", key: cur.view()}
        if lis is None:
            lis = self._plan_listen(req, _stream_fifo() if slot == "streamer" else None)
        script = lis.argv[1]
        if not os.path.isfile(script):
            return {"ok": False, "argv": lis.argv,
                    "error": f"listener script not found: {script} (set PIBENCH_AVB_LISTEN, or "
                             "put avb_listen.py next to the PIBENCH_BENCH_CAN_DIR directory)"}
        if lis.fifo is not None:
            err = _ensure_fifo(lis.fifo)
            if err:
                return {"ok": False, "argv": lis.argv, "error": err}
        try:
            lis.proc = await self._spawn_listener(lis.argv)
        except OSError as e:
            return {"ok": False, "argv": lis.argv,
                    "error": f"cannot start the listener ({type(e).__name__}: {e})"}
        lis.pid = lis.proc.pid
        setattr(self, slot, lis)
        lis.task = asyncio.create_task(self._watch_listener(lis))
        # Catch the immediate failures here so the caller gets the reason, not a dead pid.
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(lis.task), LISTEN_START_GRACE_S)
        if lis.state == "failed":
            return {"ok": False, "permission": bool(lis.error and LISTEN_PERM_FIX in lis.error),
                    "error": lis.error, key: lis.view()}
        return {"ok": True, "running": lis.state == "running", key: lis.view()}

    @staticmethod
    async def _read_listener(lis: _Listener) -> None:
        try:
            while lis.proc.stdout is not None:
                line = await lis.proc.stdout.readline()
                if not line:
                    break
                text = line.decode(errors="replace").rstrip()
                if text:
                    lis.note(text)
        except Exception:   # noqa: BLE001 -- a reader problem must never escape the supervisor
            pass

    async def _watch_listener(self, lis: _Listener) -> None:
        # The reader is raced against the exit, not awaited to EOF: aplay inherits the script's
        # stdout, so a stuck aplay would hold the pipe open after the script is gone.
        reader = asyncio.ensure_future(self._read_listener(lis))
        lis.rc = await lis.proc.wait()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(reader, LISTEN_DRAIN_S)
        lis.group = await self._reap_group(lis.pid)
        lis._t1, lis.ended = time.monotonic(), time.time()
        if lis.rc == 0 or (lis.stop_requested and lis.rc in (-signal.SIGINT, 130)):
            lis.state = "stopped" if lis.stop_requested else "finished"
        elif lis.stop_requested:
            lis.state = "killed"
        else:
            lis.state = "failed"
            last = " | ".join(list(lis.tail)[-3:])
            lis.error = f"avb_listen.py exited rc {lis.rc}" + (f": {last}" if last else "")
            if _LISTEN_PERM_RE.search(" ".join(lis.tail)):
                lis.error += f". {LISTEN_PERM_FIX}"
        if lis.fifo is not None:
            # Every way a stream child ends passes here: avb.stream.stop, its own --fifo-idle
            # or --duration exit, a crash, an immediate start failure.
            self._stream_ended()

    async def _reap_group(self, pgid: int) -> dict:
        """After the script exited: is anything of its process group (aplay) still there?
        Wait briefly, then SIGKILL the group. -> {"exited", "killed"}."""
        async def gone(wait: float) -> bool:
            end = time.monotonic() + wait
            while self._group_signal(pgid, 0):
                if time.monotonic() >= end:
                    return False
                await asyncio.sleep(0.05)
            return True

        if await gone(LISTEN_GROUP_WAIT_S):
            return {"exited": True, "killed": False}
        self._group_signal(pgid, signal.SIGKILL)
        return {"exited": await gone(0.5), "killed": True}

    async def _stop_listener(self, lis: _Listener, wait: float = LISTEN_STOP_WAIT_S,
                             kill_wait: float = 3.0) -> dict:
        if lis.state == "running" and lis.proc is not None:
            lis.stop_requested = True
            with contextlib.suppress(ProcessLookupError):
                lis.proc.send_signal(signal.SIGINT)     # the script closes aplay and reports
            try:
                await asyncio.wait_for(asyncio.shield(lis.task), wait)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    lis.proc.kill()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(asyncio.shield(lis.task), kill_wait)
        return lis.view()

    async def _listen_stop(self, req: dict | None = None) -> dict:
        async with self._lock:
            # The owner wants the jack off: nothing is restored after the stream, whether the
            # stream still runs or the restore is already waiting out its delay.
            self._drop_handoff("cancelled by avb.listen.stop")
            return {**await self._stop("listener"), "handoff": self._handoff_view()}

    async def _stream_stop(self, req: dict | None = None) -> dict:
        async with self._lock:
            # _stop waits for _watch_listener, which has scheduled the restore by then.
            return {**await self._stop("streamer"), "handoff": self._handoff_view()}

    async def _stop(self, slot: str) -> dict:
        key, _op, what = _SLOTS[slot]
        lis = getattr(self, slot)
        if lis is None or lis.state != "running":
            return {"ok": True, "running": False, "stopped": False,
                    "note": f"no {what} running",
                    key: lis.view() if lis is not None else None}
        v = await self._stop_listener(lis)
        clean = v["state"] != "running" and bool(v["group"] and v["group"]["exited"])
        return {"ok": clean, "running": v["running"], "stopped": v["state"] != "running",
                "final": v["final"], key: v,
                **({} if clean else {"error": f"the {what} or its aplay did not exit"})}

    async def _listen_status(self, req: dict | None = None) -> dict:
        return {**self._status("listener"), "stream_running": self._running("streamer")}

    async def _stream_status(self, req: dict | None = None) -> dict:
        return {**self._status("streamer"), "fifo": _stream_fifo()}

    def _status(self, slot: str) -> dict:
        lis = getattr(self, slot)
        return {"ok": True, "running": bool(lis is not None and lis.state == "running"),
                _SLOTS[slot][0]: lis.view() if lis is not None else None,
                "script": _listen_script(), "handoff": self._handoff_view()}

    async def shutdown(self) -> None:
        """Daemon stop: end a running listener (and its aplay) and a running PCM stream inside
        the 5 s step budget (both are signalled at once). Nothing is restored afterwards."""
        self._closing = True
        self._cancel_restore()
        self._handoff = None
        live = [x for x in (self.listener, self.streamer)
                if x is not None and x.state == "running"]
        if live:
            await asyncio.gather(*(self._stop_listener(x, wait=2.0, kill_wait=2.0)
                                   for x in live))
