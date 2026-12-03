"""Offline unit coverage for the AVB coordinator (no network / hardware; pcaps are synthesized).

Proves:
  * the AAF header decoder reads the radio's 1722a Draft 6 layout from real captured header
    bytes (6 / 4 / 1 channels at 48 kHz) and never reports the dissector's "5 channels".
  * the Draft 6 clock-reference decoder reads a real captured frame (type, 48 kHz code, 64-event
    interval, 64-bit gPTP timestamp) and rejects bytes that are not that structure.
  * frame location works for both capture points (802.1Q tag intact on the parent, stripped on
    a VLAN subinterface), decided per frame from the bytes.
  * analyze_pcap reports per-position activity with 0-based positions, peak magnitude, first /
    last active time, sequence gaps, timestamp cadence, a bucketed timeline, the firmware
    cross-check and the gPTP-derived presentation lead; Ethernet padding is never read as PCM.
  * avb.analyze only reads pcaps inside the T1 capture directory (or a finished T1 capture by
    id) and refuses everything else before touching a file.
  * avb.snapshot reaches the wire only through t1.capture.start / t1.capture.stop.
  * avb.listen.start builds the exact avb_listen.py argv (exec, own session, no shell, no sudo,
    T1 interface guard), refuses a second listener, and the real script accepts that argv;
    status parses real bench stats lines; stop sends SIGINT, reports the script's totals and
    reaps a left-over process group; failures name the reason (and the permission fix).
  * the daemon process itself still opens no socket and has no send / CAN surface, and the
    listener script has no transmit call.

Run: python -m unittest pibench.core.coordinators.test_avb   (also collected by pytest)
"""
from __future__ import annotations

import ast
import asyncio
import importlib.util
import os
import signal
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pibench.core.coordinators import avb as avb_mod
from pibench.core.coordinators import build_coordinators
from pibench.core.coordinators import t1 as t1_mod
from pibench.core.coordinators.test_t1 import FakeProc
from pibench.core.coordinators.avb import (AvbCoordinator, KNOWN_STREAMS, PcapError,
                                           analyze_pcap, decode_aaf_header, decode_crf_d6,
                                           iter_pcap, locate_avtp)

# Real frames captured on the bench T1 link, 2026-12-03 (first 64 bytes; PCM tail is silence).
# Tagged (parent end0) clock-reference frame, complete (60 bytes on the wire):
REAL_CRF_TAGGED = bytes.fromhex(
    "91e0f000fe010204000001008100400222f00580460091e0f000fe810000"
    "0000000000000000000c00010700004012552d248fd20351000000000000")
# Untagged (end0.2) csm_amp AAF frame head: ethernet(14) + AVTP header(24):
REAL_AAF_UNTAGGED_HEAD = bytes.fromhex(
    "91e0f000fe0202040000010022f00281590091e0f000fe8100014018a1d10400051003000006")
# Tagged (parent) csm_rsi AAF frame head, capture of 2026-12-02: ethernet+tag(18) + AVTP(24):
REAL_RSI_TAGGED_HEAD = bytes.fromhex(
    "91e0f000fe030204000001008100400222f00281dd0091e0f000fe81000297f48bf80400051002000004")

# The real listener script, resolved before any test clears the PIBENCH_* environment (on the
# Pi it is found through the unit's PIBENCH_BENCH_CAN_DIR, in a checkout relative to the repo).
REAL_LISTEN_SCRIPT = avb_mod._listen_script()
# Real avb_listen.py output, bench T1 link 2026-12-03 (media playing on positions 0/1):
REAL_STATS_1 = ("[stats t=   1.0s] rx/s=1504.7 match/s= 752.9 out_B/s=  192733 tot_match=753 "
                "other=752 badlen=0 seq_gaps=0 seq_lost=0 dropped_chunks=0 underruns=0 "
                "peak=[15509, 15482, 0, 0, 0, 0] cpu=54.0% rss=17912kB")
REAL_STATS_2 = ("[stats t=   2.0s] rx/s=1499.8 match/s= 749.9 out_B/s=  191974 tot_match=1503 "
                "other=1502 badlen=0 seq_gaps=0 seq_lost=0 dropped_chunks=0 underruns=0 "
                "peak=[15743, 15443, 0, 0, 0, 0] cpu=59.0% rss=20024kB")
REAL_BANNER = ("[avb_listen] iface=end0.2 tagged=False stream=91e0f000fe810001 "
               "positions=[0, 1, 2, 3, 4, 5] device=plughw:CARD=Headphones,DEV=0")
REAL_EXIT = ("[avb_listen] exit after 4.3s rx=6005 matched=3003 other=3002 badlen=0 "
             "seq_gaps=0 seq_lost=0 bytes_out=768768 dropped_chunks=0 underruns=0")

SMAC = bytes.fromhex("020400000100")
SID_AMP = bytes.fromhex("91e0f000fe810001")
SID_CRF = bytes.fromhex("91e0f000fe810000")
DMAC_AMP = bytes.fromhex("91e0f000fe02")
DMAC_CRF = bytes.fromhex("91e0f000fe01")
PKT_NS = 1_333_333          # test cadence: 64 samples at 48 kHz, truncated to whole ns


def eth(dmac, payload, ethertype=0x22F0, vlan=None):
    tag = b"" if vlan is None else struct.pack(">HH", 0x8100, (vlan[1] << 13) | vlan[0])
    return dmac + SMAC + tag + struct.pack(">H", ethertype) + payload


def aaf(seq, ts, samples, channels=6, sid=SID_AMP, d6=True):
    """An AAF PDU. samples: list of per-frame lists (len == channels) of signed 16-bit ints."""
    pay = b"".join(struct.pack(">h", v) for fr in samples for v in fr)
    if d6:
        fmt = struct.pack(">BBBBHH", 0x04, 0x00, 0x05, 16, len(pay), channels)
    else:       # IEEE 1722-2016: nsr nibble | channels(10 bits), ..., length, sp/evt, reserved
        fmt = struct.pack(">BBBBHBB", 0x04, 0x50 | (channels >> 8), channels & 0xFF, 16,
                          len(pay), 0, 0)
    return bytes([0x02, 0x81, seq & 0xFF, 0]) + sid + struct.pack(">I", ts & 0xFFFFFFFF) \
        + fmt + pay


def crf(seq, ts, sid=SID_CRF, pad=True):
    p = bytes([0x05, 0x80, seq & 0xFF, 0]) + sid + bytes(8) \
        + struct.pack(">HH", 12, 1) + bytes([7, 0]) + struct.pack(">H", 64) \
        + struct.pack(">Q", ts)
    return p + (bytes(6) if pad else b"")          # Ethernet minimum-size padding


def gptp(msg_type, seq, origin_ns=0):
    p = bytearray(44)
    p[0] = 0x10 | msg_type
    p[20:28] = bytes.fromhex("020400fffe000101")
    p[30:32] = struct.pack(">H", seq)
    p[33] = (-5) & 0xFF
    p[34:40] = (origin_ns // 10**9).to_bytes(6, "big")
    p[40:44] = (origin_ns % 10**9).to_bytes(4, "big")
    return bytes.fromhex("0180c200000e") + bytes.fromhex("020400000101") \
        + struct.pack(">H", 0x88F7) + bytes(p)


def write_pcap(path, frames, big_endian=False, nanos=False, linktype=1):
    """frames: [(time_s float, bytes)]."""
    e = ">" if big_endian else "<"
    magic = 0xA1B23C4D if nanos else 0xA1B2C3D4
    scale = 10**9 if nanos else 10**6
    with open(path, "wb") as f:
        f.write(struct.pack(e + "IHHiIII", magic, 2, 4, 0, 0, 262144, linktype))
        for t, d in frames:
            sec = int(t)
            f.write(struct.pack(e + "IIII", sec, round((t - sec) * scale), len(d), len(d)))
            f.write(d)
    return str(path)


def silent(n=64, channels=6):
    return [[0] * channels for _ in range(n)]


def tone(position, value, n=64, channels=6):
    return [[value if c == position else 0 for c in range(channels)] for _ in range(n)]


def run(coro):
    return asyncio.run(coro)


class FakeState:
    def update(self, section, **kw):
        pass


class HeaderTests(unittest.TestCase):
    def test_real_csm_amp_header_is_six_channels_48k_not_five(self):
        h = decode_aaf_header(REAL_AAF_UNTAGGED_HEAD[14:38])
        self.assertEqual((h["layout"], h["channels"], h["rate_code"], h["sample_rate"]),
                         ("d6_1722a", 6, 5, 48000))
        self.assertEqual((h["format"], h["bit_depth"], h["stream_data_length"]), (4, 16, 768))
        self.assertEqual(h["stream_id"], "91e0f000fe810001")
        self.assertEqual(h["format_raw"], "0400051003000006")       # raw bytes preserved
        self.assertTrue(h["stream_id_valid"] and h["timestamp_valid"])
        self.assertEqual((h["sequence"], h["avtp_timestamp"]), (0x59, 0x4018A1D1))

    def test_real_rsi_and_documented_tcp_headers(self):
        h = decode_aaf_header(REAL_RSI_TAGGED_HEAD[18:42])
        self.assertEqual((h["layout"], h["channels"], h["stream_data_length"]),
                         ("d6_1722a", 4, 512))
        # 128-byte stream: format words as recorded in platform/avb_audio_transport.md s.4
        raw = bytes(16) + bytes.fromhex("0400051000800001")
        h = decode_aaf_header(raw)
        self.assertEqual((h["layout"], h["channels"], h["sample_rate"]), ("d6_1722a", 1, 48000))

    def test_ieee1722_2016_layout_still_recognised(self):
        pdu = aaf(1, 0, silent(64, 2), channels=2, d6=False)
        h = decode_aaf_header(pdu[:24])
        self.assertEqual((h["layout"], h["channels"], h["sample_rate"]),
                         ("ieee1722_2016", 2, 48000))

    def test_unknown_layout_keeps_raw_and_no_channels(self):
        raw = bytes(16) + bytes.fromhex("0400071003010000")   # 769 bytes: no reading divides
        h = decode_aaf_header(raw)
        self.assertEqual((h["layout"], h["channels"]), ("unknown", None))
        self.assertEqual(h["format_raw"], "0400071003010000")

    def test_real_clock_reference_frame(self):
        et, off, vlan = locate_avtp(REAL_CRF_TAGGED)
        self.assertEqual((et, off, vlan), (0x22F0, 18, {"vid": 2, "pcp": 2}))
        c = decode_crf_d6(REAL_CRF_TAGGED[off:])
        self.assertEqual((c["type"], c["nominal_freq_code"], c["nominal_freq_hz"],
                          c["timestamp_interval"], c["packet_data_length"]),
                         (1, 7, 48000, 64, 12))
        self.assertEqual(c["timestamps"], [0x12552D248FD20351])
        self.assertEqual(c["stream_id"], "91e0f000fe810000")

    def test_non_crf_subtype5_bytes_are_rejected(self):
        self.assertIsNone(decode_crf_d6(bytes(20)))                          # too short
        bad = bytearray(REAL_CRF_TAGGED[18:])
        bad[20:22] = struct.pack(">H", 13)                                   # not 4 + 8n
        self.assertIsNone(decode_crf_d6(bytes(bad)))
        bad[20:22] = struct.pack(">H", 1024)                                 # longer than frame
        self.assertIsNone(decode_crf_d6(bytes(bad)))

    def test_locate_untagged_and_runt(self):
        self.assertEqual(locate_avtp(REAL_AAF_UNTAGGED_HEAD), (0x22F0, 14, None))
        self.assertIsNone(locate_avtp(b"\x00" * 13))
        self.assertIsNone(locate_avtp(bytes(12) + b"\x81\x00\x40"))

    def test_known_stream_table_is_consistent(self):
        for sid, info in KNOWN_STREAMS.items():
            self.assertRegex(sid, r"^91e0f000fe8[0-9a-f]000[0-9a-f]$")
            self.assertRegex(info["dmac"], r"^91:e0:f0:00:fe:0[1-7]$")
            self.assertIn(info["direction"], ("tx", "rx"))
        self.assertEqual(KNOWN_STREAMS["91e0f000fe810001"]["channels"], 6)
        self.assertEqual(sorted(KNOWN_STREAMS["91e0f000fe810001"]["positions"]),
                         ["0", "1", "2", "3", "4", "5"])                     # 0-based


class PcapTestBase(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("PIBENCH_")]:
            del os.environ[k]
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(os.path.realpath(self.tmp.name))
        os.environ["PIBENCH_T1_CAPTURE_DIR"] = str(self.dir)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.clear()
        os.environ.update(self._env)

    def mixed_capture(self, name="mix.pcap", vlan=(2, 2), n=100, **kw):
        """n AAF + n clock-reference frames, 750 pps. Position 0 carries +/-1000 throughout,
        position 2 carries -20000 from frame 50 on, everything else is silence."""
        frames = []
        for i in range(n):
            t = 1000.0 + i / 750.0
            s = tone(0, 1000 if i % 2 else -1000)
            if i >= 50:
                for fr in s:
                    fr[2] = -20000
            frames.append((t, eth(DMAC_AMP, aaf(i, 5_000_000 + i * PKT_NS, s), vlan=vlan)))
            frames.append((t + 0.0001, eth(DMAC_CRF, crf(i, 10**18 + i * PKT_NS), vlan=vlan)))
        return write_pcap(self.dir / name, frames, **kw)


class AnalyzeTests(PcapTestBase):
    def check_mixed(self, out, vlan):
        self.assertTrue(out["ok"])
        self.assertEqual((out["frames"], out["avtp_frames"], out["truncated"]),
                         (200, 200, False))
        crf_s, amp = out["streams"]
        self.assertEqual((amp["stream_id"], amp["name"], amp["kind"], amp["layout"]),
                         ("91e0f000fe810001", "csm_amp", "aaf", "d6_1722a"))
        self.assertEqual((amp["channels"], amp["sample_rate"], amp["frames_per_packet"],
                          amp["stream_data_length"]), (6, 48000, 64, 768))
        self.assertEqual(amp["vlan"], None if vlan is None else {"vid": 2, "pcp": 2})
        self.assertEqual((amp["dmac"], amp["smac"]),
                         ("91:e0:f0:00:fe:02", "02:04:00:00:01:00"))
        self.assertEqual(amp["firmware"]["dmac_matches"], True)
        self.assertEqual(amp["firmware"]["channels_match"], True)
        self.assertEqual((amp["frames"], amp["seq_gaps"], amp["seq_lost"]), (100, 0, 0))
        self.assertEqual(amp["nonzero_frames"], 100)
        self.assertEqual(amp["active_positions"], [0, 2])                    # 0-based
        p0, p1, p2 = amp["positions"][:3]
        self.assertEqual((p0["position"], p0["nonzero_samples"], p0["peak"]),
                         (0, 100 * 64, 1000))
        self.assertEqual((p1["active"], p1["nonzero_samples"], p1["peak"]), (False, 0, 0))
        self.assertEqual((p2["nonzero_samples"], p2["peak"]), (50 * 64, 20000))
        self.assertAlmostEqual(p2["first_active_s"], 50 / 750.0, places=3)
        self.assertAlmostEqual(p0["first_active_s"], 0.0, places=3)
        self.assertIn("navigation", p2["label"])
        ts = amp["timestamp"]
        self.assertEqual((ts["intervals"], ts["delta_ns_min"], ts["delta_ns_max"]),
                         (99, PKT_NS, PKT_NS))
        self.assertAlmostEqual(ts["nominal_delta_ns"], 1333333.333, places=3)
        self.assertEqual((crf_s["kind"], crf_s["name"], crf_s["crf_type"],
                          crf_s["nominal_freq_hz"], crf_s["timestamp_interval"],
                          crf_s["timestamps_per_pdu"]),
                         ("crf_d6", "clock_reference", 1, 48000, 64, 1))
        self.assertEqual((crf_s["first_timestamp_ns"], crf_s["last_timestamp_ns"]),
                         (10**18, 10**18 + 99 * PKT_NS))
        self.assertEqual(crf_s["timestamp"]["delta_ns_mean"], float(PKT_NS))
        self.assertEqual(out["position_numbering"][:7], "0-based")

    def test_tagged_parent_capture(self):
        self.check_mixed(analyze_pcap(self.mixed_capture(vlan=(2, 2))), vlan=(2, 2))

    def test_untagged_subinterface_capture(self):
        self.check_mixed(analyze_pcap(self.mixed_capture(vlan=None)), vlan=None)

    def test_big_endian_and_nanosecond_pcaps(self):
        self.check_mixed(analyze_pcap(self.mixed_capture(big_endian=True)), vlan=(2, 2))
        self.check_mixed(analyze_pcap(self.mixed_capture(nanos=True)), vlan=(2, 2))

    def test_timeline_buckets(self):
        out = analyze_pcap(self.mixed_capture(), buckets=4)
        tl = out["streams"][1]["timeline"]
        self.assertEqual(tl["buckets"], 4)
        self.assertEqual(sum(tl["nonzero_samples"]["0"]), 100 * 64)
        self.assertEqual(tl["nonzero_samples"]["2"][:2], [0, 0])             # woke up half way
        self.assertEqual(sum(tl["nonzero_samples"]["2"][2:]), 50 * 64)
        self.assertEqual(tl["nonzero_samples"]["5"], [0, 0, 0, 0])
        self.assertNotIn("timeline", analyze_pcap(self.mixed_capture())["streams"][1])

    def test_stream_filter_and_max_frames(self):
        out = analyze_pcap(self.mixed_capture(), stream="91e0f000fe810000")
        self.assertEqual([s["stream_id"] for s in out["streams"]], ["91e0f000fe810000"])
        self.assertEqual(out["other_frames"], {"avtp_other_stream": 100})
        out = analyze_pcap(self.mixed_capture(), max_frames=20)
        self.assertEqual((out["frames"], out["truncated"]), (20, True))
        self.assertEqual(out["streams"][1]["frames"], 10)

    def test_sequence_gap_and_timestamp_wrap(self):
        frames = []
        base = (1 << 32) - 2 * PKT_NS                       # wraps 2**32 after two packets
        for n, seq in enumerate([10, 11, 12, 15, 16]):      # 13, 14 missing
            frames.append((5.0 + n / 750.0,
                           eth(DMAC_AMP, aaf(seq, base + n * PKT_NS, silent()), vlan=(2, 2))))
        s = analyze_pcap(write_pcap(self.dir / "gap.pcap", frames))["streams"][0]
        self.assertEqual((s["seq_gaps"], s["seq_lost"]), (1, 2))
        self.assertEqual(s["timestamp"]["wraps_32bit"], 1)
        self.assertEqual((s["timestamp"]["delta_ns_min"], s["timestamp"]["delta_ns_max"]),
                         (PKT_NS, PKT_NS))
        self.assertEqual((s["nonzero_frames"], s["active_positions"]), (0, []))

    def test_padding_and_cut_frames_are_not_pcm(self):
        mono = aaf(0, 0, [[0]] * 8, channels=1, sid=bytes.fromhex("91e0f000fe810003"))
        padded = eth(bytes.fromhex("91e0f000fe06"), mono + b"\xff" * 20)     # junk padding
        cut = eth(DMAC_AMP, aaf(0, 0, tone(1, 5))[:-100])                   # snaplen-cut
        out = analyze_pcap(write_pcap(self.dir / "pad.pcap", [(1.0, padded), (1.1, cut)]))
        amp, tcp = out["streams"]
        self.assertEqual((tcp["name"], tcp["channels"], tcp["nonzero_frames"],
                          tcp["active_positions"]), ("csm_tcp", 1, 0, []))
        self.assertEqual((amp["bad_length_frames"], amp["nonzero_frames"]), (1, 0))

    def test_unknown_stream_wrong_dmac_and_other_traffic(self):
        frames = [
            (1.0, eth(bytes.fromhex("91e0f000fe09"), aaf(0, 0, silent()), vlan=(2, 2))),
            (1.1, eth(DMAC_AMP, aaf(0, 0, silent(64, 2), channels=2,
                                    sid=bytes.fromhex("91e0f000fe990001")), vlan=(2, 2))),
            (1.2, eth(DMAC_AMP, bytes([0x7F, 0x80, 0, 0]) + SID_AMP + bytes(20))),
            (1.3, eth(b"\xff" * 6, bytes(46), ethertype=0x0806, vlan=(5, 1))),
            (1.4, b"\x00" * 10),
        ]
        out = analyze_pcap(write_pcap(self.dir / "odd.pcap", frames))
        by = {(s["stream_id"], s["subtype"]): s for s in out["streams"]}
        self.assertFalse(by[("91e0f000fe810001", 2)]["firmware"]["dmac_matches"])
        unk = by[("91e0f000fe990001", 2)]
        self.assertEqual((unk["known"], unk["name"], unk["channels"]), (False, None, 2))
        self.assertNotIn("firmware", unk)
        self.assertEqual(by[("91e0f000fe810001", 0x7F)]["kind"], "unknown")
        self.assertEqual(out["other_frames"], {"0x0806@vlan5": 1, "runt": 1})

    def test_gptp_summary_and_presentation_lead(self):
        frames, g0 = [], 7 * 10**18
        for k in range(5):                                  # Sync + Follow_Up every 31.25 ms
            t = 100.0 + k * 0.03125
            frames.append((t, gptp(0x0, k)))
            frames.append((t + 0.001, gptp(0x8, k, g0 + int(k * 31_250_000))))
        for i in range(60):                                 # inside the Sync span
            t = 100.01 + i / 750.0
            now = g0 + int((t - 100.0) * 1e9)
            frames.append((t, eth(DMAC_AMP, aaf(i, now + 15_000_000, silent()), vlan=(2, 2))))
            frames.append((t, eth(DMAC_CRF, crf(i, now + 15_100_000), vlan=(2, 2))))
        frames.sort(key=lambda x: x[0])
        out = analyze_pcap(write_pcap(self.dir / "ptp.pcap", frames, nanos=True))
        g = out["gptp"]
        self.assertEqual((g["sync"], g["follow_up"], g["announce"], g["pdelay"]), (5, 5, 0, 0))
        self.assertEqual((g["log_sync_interval"], g["clock_identity"],
                          g["sync_follow_up_pairs"]), (-5, "020400fffe000101", 5))
        self.assertEqual(g["sources"], {"02:04:00:00:01:01": 10})
        self.assertAlmostEqual(g["rate_vs_capture_clock"], 1.0, places=6)
        crf_s, amp = out["streams"]
        lead = amp["timestamp"]["presentation_lead"]
        self.assertEqual(lead["samples"], 60)
        self.assertAlmostEqual(lead["median_ns"], 15_000_000, delta=2000)
        self.assertAlmostEqual(crf_s["timestamp"]["presentation_lead"]["median_ns"],
                               15_100_000, delta=2000)
        # each AAF frame precedes its clock-reference frame, so "last" is the previous PDU's
        self.assertAlmostEqual(amp["timestamp"]["minus_last_clock_reference_ns"]["mean"],
                               1_333_333 - 100_000, delta=2.0)
        # no gPTP in the capture -> no estimate, not a made-up one
        self.assertIsNone(analyze_pcap(self.mixed_capture())["streams"][1]["timestamp"]
                          ["presentation_lead"])

    def test_bad_files(self):
        ng = self.dir / "x.pcap"
        ng.write_bytes(b"\x0a\x0d\x0d\x0a" + bytes(40))
        with self.assertRaisesRegex(PcapError, "pcapng"):
            analyze_pcap(str(ng))
        ng.write_bytes(b"not a pcap at all, just text....")
        with self.assertRaisesRegex(PcapError, "not a pcap"):
            analyze_pcap(str(ng))
        ng.write_bytes(b"\xd4\xc3")
        with self.assertRaisesRegex(PcapError, "shorter"):
            analyze_pcap(str(ng))
        with self.assertRaisesRegex(PcapError, "link type"):
            analyze_pcap(write_pcap(self.dir / "lt.pcap", [], linktype=113))
        with self.assertRaises(PcapError):
            analyze_pcap(str(ng), buckets=3)

    def test_truncated_tail_and_empty_capture(self):
        path = self.mixed_capture()
        data = Path(path).read_bytes()
        Path(path).write_bytes(data[:-300])                 # capture cut mid-record
        out = analyze_pcap(path)
        self.assertEqual(out["frames"], 198)                # the cut record and the one after
        self.assertEqual(len(list(iter_pcap(path))), 198)
        self.assertEqual(out["streams"][1]["frames"], 99)
        empty = analyze_pcap(write_pcap(self.dir / "empty.pcap", []), buckets=5)
        self.assertEqual((empty["ok"], empty["frames"], empty["streams"], empty["duration_s"]),
                         (True, 0, [], 0.0))


class FakeCapture:
    def __init__(self, cid, out, state="finished"):
        self.id, self.out, self.state, self.error = cid, out, state, None
        self.task = None

    def view(self):
        return {"id": self.id, "state": self.state, "iface": "end0", "out": self.out,
                "filter": None, "packets": 200, "dropped": 0, "duration_s": 1.0,
                "error": self.error}


class FakeT1:
    """Stands in for T1Coordinator: records every op, 'captures' a prepared pcap."""

    def __init__(self, out=None, start_error=None, final_state="finished", hang=False):
        self.calls: list[tuple[str, dict]] = []
        self.captures: dict[str, FakeCapture] = {}
        self.out, self.start_error, self.final_state, self.hang = (out, start_error,
                                                                   final_state, hang)
        self._release = None

    async def handle(self, op, req=None):
        self.calls.append((op, dict(req or {})))
        if op == "t1.capture.start":
            if self.start_error:
                return {"ok": False, "refused": True, "error": self.start_error}
            cap = FakeCapture("t1c1", self.out, state="running")
            self._release = asyncio.Event()

            async def finish():
                if self.hang:
                    await self._release.wait()
                cap.state = self.final_state
                if self.final_state == "failed":
                    cap.error = "dumpcap exited rc 1"

            cap.task = asyncio.ensure_future(finish())
            self.captures[cap.id] = cap
            return {"ok": True, "id": cap.id, "out": cap.out}
        if op == "t1.capture.stop":
            self.final_state = "stopped"
            self._release.set()
            await self.captures[req["capture"]].task
            return {"ok": True}
        raise AssertionError(f"avb must only use t1.capture.start/stop, got {op}")


class CoordinatorTests(PcapTestBase):
    def setUp(self):
        super().setUp()
        self.t1 = FakeT1()
        self.avb = AvbCoordinator(FakeState(), t1=self.t1)

    def refused(self, op, req, needle):
        out = run(self.avb.handle(op, req))
        self.assertEqual((out["ok"], out.get("refused")), (False, True), out)
        self.assertIn(needle, out["error"])
        return out

    def test_streams_op(self):
        out = run(self.avb.handle("avb.streams"))
        self.assertTrue(out["ok"])
        self.assertEqual((out["vlan"], out["ethertype"], out["aaf_layout"]),
                         (2, "0x22f0", "d6_1722a"))
        by = {s["stream_id"]: s for s in out["streams"]}
        self.assertEqual(len(by), 7)
        self.assertEqual((by["91e0f000fe810002"]["name"], by["91e0f000fe810002"]["channels"],
                          by["91e0f000fe810002"]["dmac"]), ("csm_rsi", 4, "91:e0:f0:00:fe:03"))
        self.assertEqual((by["91e0f000fe810003"]["name"], by["91e0f000fe810003"]["wire"]),
                         ("csm_tcp", False))
        self.assertEqual(self.t1.calls, [])

    def test_analyze_file_in_capture_dir(self):
        path = self.mixed_capture()
        out = run(self.avb.handle("avb.analyze", {"file": path, "buckets": "5",
                                                  "stream": "91:E0:F0:00:FE:81:00:01"}))
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["file"], path)
        self.assertEqual([s["name"] for s in out["streams"]], ["csm_amp"])
        self.assertEqual(out["streams"][0]["active_positions"], [0, 2])
        self.assertEqual(out["streams"][0]["timeline"]["buckets"], 5)
        self.assertEqual(self.t1.calls, [])                 # offline: the wire is not touched

    def test_analyze_by_capture_id(self):
        path = self.mixed_capture()
        self.t1.captures["t1c7"] = FakeCapture("t1c7", path)
        out = run(self.avb.handle("avb.analyze", {"id": "t1c7"}))        # ctl.py spelling
        self.assertTrue(out["ok"], out)
        self.assertEqual((out["capture_id"], out["avtp_frames"]), ("t1c7", 200))
        out = run(self.avb.handle("avb.analyze", {"capture": "t1c7", "max_frames": "10"}))
        self.assertEqual((out["frames"], out["truncated"]), (10, True))
        # the IPC envelope's numeric id is not an argument
        self.refused("avb.analyze", {"id": 1}, "needs file=")

    def test_analyze_refusals(self):
        inside = self.mixed_capture()
        self.refused("avb.analyze", {}, "needs file=")
        self.refused("avb.analyze", {"file": inside, "capture": "t1c1"}, "not both")
        self.refused("avb.analyze", {"capture": "t1c9"}, "no T1 capture")
        self.t1.captures["t1c2"] = FakeCapture("t1c2", inside, state="running")
        self.refused("avb.analyze", {"capture": "t1c2"}, "still running")
        self.refused("avb.analyze", {"file": "relative.pcap"}, "absolute")
        self.refused("avb.analyze", {"file": str(self.dir / ".." / "x.pcap")}, "absolute")
        self.refused("avb.analyze", {"file": str(self.dir / "notes.txt")}, ".pcap")
        self.refused("avb.analyze", {"file": inside, "stream": "xyz"}, "16-hex")
        self.refused("avb.analyze", {"file": inside, "buckets": "0"}, "buckets")
        self.refused("avb.analyze", {"file": inside, "buckets": "100000"}, "buckets")
        self.refused("avb.analyze", {"file": inside, "max_frames": "many"}, "max_frames")
        with tempfile.TemporaryDirectory() as elsewhere:
            outside = write_pcap(Path(elsewhere) / "o.pcap", [])
            self.refused("avb.analyze", {"file": outside}, "inside the T1 capture directory")
            link = self.dir / "link.pcap"
            os.symlink(outside, link)                       # a symlink out of the capture dir
            self.refused("avb.analyze", {"file": str(link)}, "inside the T1 capture directory")

    def test_analyze_missing_or_invalid_file_reports_not_raises(self):
        out = run(self.avb.handle("avb.analyze", {"file": str(self.dir / "gone.pcap")}))
        self.assertEqual((out["ok"], "no such pcap" in out["error"]), (False, True))
        bad = self.dir / "bad.pcap"
        bad.write_bytes(b"\x0a\x0d\x0d\x0a" + bytes(40))
        out = run(self.avb.handle("avb.analyze", {"file": str(bad)}))
        self.assertEqual((out["ok"], "pcapng" in out["error"]), (False, True))

    def test_snapshot_parent_default_uses_t1_capture_with_filter(self):
        self.t1.out = self.mixed_capture()
        out = run(self.avb.handle("avb.snapshot", {"buckets": "2"}))
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.t1.calls, [("t1.capture.start", {
            "seconds": "5", "filter": "ether proto 0x88f7 or vlan 2"})])
        self.assertEqual((out["capture"]["id"], out["capture"]["state"]), ("t1c1", "finished"))
        self.assertEqual(out["streams"][1]["active_positions"], [0, 2])

    def test_snapshot_filter_passes_the_t1_whitelist(self):
        from pibench.core.coordinators.t1 import _validate_filter
        self.assertEqual(_validate_filter(avb_mod.SNAPSHOT_PARENT_FILTER),
                         avb_mod.SNAPSHOT_PARENT_FILTER)

    def test_snapshot_vlan_and_iface_arguments(self):
        self.t1.out = self.mixed_capture(vlan=None)
        run(self.avb.handle("avb.snapshot", {"vlan": "2", "seconds": "3"}))
        self.assertEqual(self.t1.calls[-1], ("t1.capture.start", {"seconds": "3", "vlan": "2"}))
        run(self.avb.handle("avb.snapshot", {"iface": "end0.2"}))
        self.assertEqual(self.t1.calls[-1],
                         ("t1.capture.start", {"seconds": "5", "iface": "end0.2"}))
        run(self.avb.handle("avb.snapshot", {"iface": "end0"}))
        self.assertEqual(self.t1.calls[-1][1]["filter"], avb_mod.SNAPSHOT_PARENT_FILTER)
        n = len(self.t1.calls)
        self.refused("avb.snapshot", {"vlan": "2", "iface": "end0"}, "not both")
        self.refused("avb.snapshot", {"seconds": "0"}, "seconds")
        self.refused("avb.snapshot", {"seconds": "3600"}, "seconds")
        self.refused("avb.snapshot", {"stream": "nothex"}, "16-hex")
        self.assertEqual(len(self.t1.calls), n)             # refused before any capture

    def test_snapshot_capture_refusal_and_failure_propagate(self):
        t1 = FakeT1(start_error="interface 'can0' refused")
        out = run(AvbCoordinator(FakeState(), t1=t1).handle("avb.snapshot", {"iface": "can0"}))
        self.assertEqual((out["ok"], out["stage"]), (False, "capture"))
        self.assertIn("can0", out["error"])
        t1 = FakeT1(out=str(self.dir / "never.pcap"), final_state="failed")
        out = run(AvbCoordinator(FakeState(), t1=t1).handle("avb.snapshot", {}))
        self.assertEqual((out["ok"], out["stage"], out["capture"]["state"]),
                         (False, "capture", "failed"))
        out = run(AvbCoordinator(FakeState()).handle("avb.snapshot", {}))    # no T1 at all
        self.assertFalse(out["ok"])

    def test_snapshot_overrun_is_stopped_through_t1(self):
        t1 = FakeT1(out=self.mixed_capture(), hang=True)
        avb = AvbCoordinator(FakeState(), t1=t1)
        orig = avb_mod.SNAPSHOT_GRACE_S
        avb_mod.SNAPSHOT_GRACE_S = -0.95                    # 1 s capture -> 50 ms wait
        try:
            out = run(avb.handle("avb.snapshot", {"seconds": "1"}))
        finally:
            avb_mod.SNAPSHOT_GRACE_S = orig
        self.assertEqual([c[0] for c in t1.calls], ["t1.capture.start", "t1.capture.stop"])
        self.assertEqual(t1.calls[1][1], {"capture": "t1c1"})
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["capture"]["state"], "stopped")

    def test_unknown_op(self):
        out = run(self.avb.handle("avb.transmit", {}))
        self.assertFalse(out["ok"])
        self.assertIn("no op", out["error"])


class WiringTests(unittest.TestCase):
    def test_build_coordinators_shares_the_t1_instance(self):
        c = build_coordinators(FakeState())
        self.assertIsInstance(c["avb"], AvbCoordinator)
        self.assertIs(c["avb"].t1, c["t1"])
        self.assertIn("never transmits", c["avb"].describe())

    def test_daemon_routes_avb_ops_with_args(self):
        from pibench.core import daemon as daemon_mod
        seen = []

        class Rec:
            async def handle(self, op, req=None):
                seen.append((op, req))
                return {"ok": True}

        class Boom:
            async def handle(self, op, req=None):
                raise AssertionError("avb ops must not reach another coordinator")

        d = SimpleNamespace(manager=object(), coordinators={"avb": Rec(), "t1": Boom()})
        for op in ("avb.streams", "avb.analyze", "avb.snapshot", "avb.listen.start",
                   "avb.listen.status", "avb.listen.stop"):
            req = {"op": op, "capture": "t1c1"}
            self.assertEqual(run(daemon_mod.Daemon.dispatch(d, op, req)), {"ok": True})
            self.assertEqual(seen[-1], (op, req))

    def test_module_has_no_transmit_or_can_surface(self):
        """The daemon-side module: no socket / CAN / subprocess-module import, no send or
        file-mutating call. The ONLY process it can start is the listener child, through the
        single create_subprocess_exec in _spawn_listener (argv pinned by ListenTests)."""
        src = Path(avb_mod.__file__).read_text()
        tree = ast.parse(src)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add("." * node.level + (node.module or ""))
        # stdlib helpers + the T1 coordinator only: no socket, no subprocess module, no CAN
        self.assertEqual(imported, {"__future__", "array", "asyncio", "bisect", "contextlib",
                                    "os", "re", "signal", "struct", "sys", "time",
                                    "collections", "pathlib", ".", ".base", ".t1"})
        attrs = [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)]
        for banned in ("_run", "_spawn", "create_subprocess_shell", "socket", "send", "sendto",
                       "sendall", "sendmsg", "write", "unlink", "remove", "system", "popen",
                       "Popen", "kill_all"):
            self.assertNotIn(banned, attrs, banned)
        self.assertEqual(attrs.count("create_subprocess_exec"), 1)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)
                  and any(isinstance(a, ast.Attribute) and a.attr == "create_subprocess_exec"
                          for a in ast.walk(n)))
        self.assertEqual(fn.name, "_spawn_listener")
        self.assertNotIn("sudo", src.replace("no sudo", "").replace("never sudo", "")
                         .replace("needs sudo", ""))

    def test_daemon_shutdown_stops_the_listener(self):
        from pibench.core import daemon as daemon_mod
        import inspect
        self.assertIn('self.coordinators["avb"].shutdown',
                      inspect.getsource(daemon_mod.Daemon._shutdown))


class ListenTests(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("PIBENCH_")]:
            del os.environ[k]
        self.tmp = tempfile.TemporaryDirectory()
        self.script = str(Path(self.tmp.name) / "avb_listen.py")
        Path(self.script).write_text("# stand-in; never executed (spawn is faked)\n")
        os.environ["PIBENCH_AVB_LISTEN"] = self.script
        for name, val in (("LISTEN_START_GRACE_S", 0.05), ("LISTEN_DRAIN_S", 0.05),
                          ("LISTEN_GROUP_WAIT_S", 0.1)):
            p = mock.patch.object(avb_mod, name, val)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(t1_mod, "T1_IFACE", "end0")
        p.start()
        self.addCleanup(p.stop)
        self.avb = AvbCoordinator(FakeState(), t1=FakeT1())
        self.seen = {"argv": [], "procs": []}
        self.spawn_exc = None
        self.next_proc = None
        self.group_alive = False            # is anything left of the child's process group
        self.group_signals: list[tuple[int, int]] = []

        async def fake_spawn(argv):
            self.seen["argv"].append(list(argv))
            if self.spawn_exc is not None:
                raise self.spawn_exc
            p = self.next_proc or FakeProc(pid=6000 + len(self.seen["procs"]),
                                           lines=[REAL_BANNER], summary=[REAL_EXIT])
            self.next_proc = None
            self.seen["procs"].append(p)
            return p

        def fake_group_signal(pgid, sig):
            self.group_signals.append((pgid, sig))
            if sig == signal.SIGKILL:
                self.group_alive = False
            return self.group_alive

        self.avb._spawn_listener = fake_spawn
        self.avb._group_signal = fake_group_signal

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.clear()
        os.environ.update(self._env)

    def head(self, iface="end0.2", positions="0,1,2,3,4,5",
             device="plughw:CARD=Headphones,DEV=0", stats="2"):
        return [sys.executable, self.script, "--iface", iface,
                "--stream-id", "91e0f000fe810001", "--positions", positions,
                "--device", device, "--stats", stats]

    def test_start_default_argv_no_sudo_and_view(self):
        async def go():
            out = await self.avb.handle("avb.listen.start", {"id": 1, "op": "avb.listen.start"})
            await self.avb.shutdown()
            return out
        out = run(go())
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.seen["argv"], [self.head()])
        self.assertNotIn("sudo", " ".join(self.seen["argv"][0]))
        lis = out["listener"]
        self.assertEqual((out["running"], lis["state"], lis["pid"], lis["iface"]),
                         (True, "running", 6000, "end0.2"))
        self.assertEqual((lis["stream"], lis["positions"], lis["device"], lis["play"]),
                         ("csm_amp", [0, 1, 2, 3, 4, 5], "plughw:CARD=Headphones,DEV=0", True))
        self.assertEqual(lis["bounds"]["seconds"], None)            # unbounded by default
        self.assertEqual(lis["tail"], [REAL_BANNER])
        self.assertEqual(self.avb.t1.calls, [])                     # not a T1 capture

    def test_start_all_options_exact_argv(self):
        async def go():
            out = await self.avb.handle("avb.listen.start", {
                "iface": "end0", "positions": "3, 1,0,1", "device": "hw:1,0", "seconds": "60",
                "stats": "5", "buffer_us": "100000", "pipe_bytes": "8192", "play": "false",
                "stream": "91:e0:f0:00:fe:81:00:01"})
            await self.avb.shutdown()
            return out
        out = run(go())
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.seen["argv"], [
            self.head(iface="end0", positions="0,1,3", device="hw:1,0", stats="5")
            + ["--duration", "60", "--buffer-us", "100000", "--pipe-bytes", "8192",
               "--no-play"]])
        lis = out["listener"]
        self.assertEqual((lis["positions"], lis["play"], lis["device"]),
                         ([0, 1, 3], False, None))
        self.assertEqual([p["position"] for p in lis["peaks"]], [0, 1, 3])
        self.assertIn("alarm", lis["peaks"][2]["label"])

    def test_vlan_argument_selects_the_subinterface(self):
        async def go():
            await self.avb.handle("avb.listen.start", {"vlan": "2", "play": "true"})
            await self.avb.shutdown()
        run(go())
        self.assertEqual(self.seen["argv"], [self.head()])

    def test_bad_arguments_refused_before_any_spawn(self):
        for req, needle in (
                ({"iface": "can0"}, "refused"), ({"iface": "wlan0"}, "refused"),
                ({"iface": "end0.2; rm -rf /"}, "refused"),
                ({"vlan": "2", "iface": "end0.2"}, "not both"), ({"vlan": "0"}, "vlan"),
                ({"positions": "6"}, "0..5"), ({"positions": "-1,0"}, "0..5"),
                ({"positions": "a,b"}, "comma list"), ({"positions": ","}, "0..5"),
                ({"device": "-D"}, "ALSA"), ({"device": "hw:0 --dump"}, "ALSA"),
                ({"device": "$(reboot)"}, "ALSA"), ({"seconds": "0"}, "seconds"),
                ({"seconds": "999999"}, "seconds"), ({"stats": "0"}, "stats"),
                ({"buffer_us": "1"}, "buffer_us"), ({"pipe_bytes": "12"}, "pipe_bytes"),
                ({"stream": "91e0f000fe810002"}, "only csm_amp"),
                ({"stream": "zz"}, "16-hex")):
            out = run(self.avb.handle("avb.listen.start", req))
            self.assertEqual((out["ok"], out.get("refused")), (False, True), (req, out))
            self.assertIn(needle, out["error"], req)
        self.assertEqual(self.seen["argv"], [])
        self.assertIsNone(self.avb.listener)

    def test_second_start_is_refused_while_running(self):
        async def go():
            a = await self.avb.handle("avb.listen.start", {})
            b = await self.avb.handle("avb.listen.start", {"positions": "0"})
            c = await self.avb.handle("avb.listen.stop", {})
            d = await self.avb.handle("avb.listen.start", {"positions": "0"})
            await self.avb.shutdown()
            return a, b, c, d
        a, b, c, d = run(go())
        self.assertTrue(a["ok"])
        self.assertEqual((b["ok"], b["refused"], b["already_running"]), (False, True, True))
        self.assertEqual(b["listener"]["pid"], a["listener"]["pid"])
        self.assertIn("avb.listen.stop", b["error"])
        self.assertTrue(c["ok"])
        self.assertTrue(d["ok"], d)                                 # startable again after stop
        self.assertEqual(len(self.seen["argv"]), 2)
        self.assertEqual(self.seen["procs"][0].signals, [signal.SIGINT])

    def test_status_parses_real_stats_and_stop_reports_final(self):
        async def go():
            idle = await self.avb.handle("avb.listen.status", {})
            none = await self.avb.handle("avb.listen.stop", {})
            await self.avb.handle("avb.listen.start", {})
            proc = self.seen["procs"][0]
            for line in (REAL_STATS_1, REAL_STATS_2):
                proc._q.put_nowait((line + "\n").encode())
            await asyncio.sleep(0.02)
            st = await self.avb.handle("avb.listen.status", {})
            stop = await self.avb.handle("avb.listen.stop", {})
            after = await self.avb.handle("avb.listen.status", {})
            again = await self.avb.handle("avb.listen.stop", {})
            return idle, none, st, stop, after, again, proc
        idle, none, st, stop, after, again, proc = run(go())
        self.assertEqual((idle["ok"], idle["running"], idle["listener"], idle["script"]),
                         (True, False, None, self.script))
        self.assertEqual((none["ok"], none["running"], none["stopped"]), (True, False, False))
        self.assertEqual((st["ok"], st["running"]), (True, True))
        s = st["listener"]["stats"]
        self.assertEqual((s["t_s"], s["rx_per_s"], s["match_per_s"], s["out_bytes_per_s"]),
                         (2.0, 1499.8, 749.9, 191974))
        self.assertEqual((s["matched"], s["other"], s["bad_len"], s["seq_gaps"], s["seq_lost"],
                          s["dropped_chunks"], s["underruns"]), (1503, 1502, 0, 0, 0, 0, 0))
        self.assertEqual((s["peak"], s["cpu_pct"], s["rss_kb"]),
                         ([15743, 15443, 0, 0, 0, 0], 59.0, 20024))
        self.assertGreaterEqual(s["age_s"], 0)
        self.assertEqual(st["listener"]["stats_intervals"], 2)
        p0, p1, p2 = st["listener"]["peaks"][:3]
        self.assertEqual((p0["position"], p0["peak"], p0["peak_max"]), (0, 15743, 15743))
        self.assertEqual((p1["peak"], p1["peak_max"]), (15443, 15482))   # max is since start
        self.assertEqual((p2["peak"], p2["peak_max"]), (0, 0))
        self.assertIn("left", p0["label"])
        self.assertIn("navigation", p2["label"])
        self.assertEqual(st["listener"]["tail"], [REAL_BANNER])     # stats are not tail noise
        # stop: SIGINT only, the script's own totals, the process group checked and found gone
        self.assertEqual((proc.signals, proc.killed), ([signal.SIGINT], False))
        self.assertEqual((stop["ok"], stop["running"], stop["stopped"]), (True, False, True))
        self.assertEqual(stop["final"], {
            "elapsed_s": 4.3, "rx": 6005, "matched": 3003, "other": 3002, "bad_len": 0,
            "seq_gaps": 0, "seq_lost": 0, "bytes_out": 768768, "dropped_chunks": 0,
            "underruns": 0})
        self.assertEqual((stop["listener"]["state"], stop["listener"]["rc"]), ("stopped", 0))
        self.assertEqual(stop["listener"]["group"], {"exited": True, "killed": False})
        self.assertEqual(self.group_signals, [(6000, 0)])           # probed, nothing signalled
        self.assertEqual((after["running"], after["listener"]["state"],
                          after["listener"]["final"]["matched"]), (False, "stopped", 3003))
        self.assertEqual((again["ok"], again["stopped"]), (True, False))    # idempotent

    def test_left_over_aplay_group_is_killed_after_the_script_exits(self):
        self.group_alive = True                     # aplay outlives the script
        async def go():
            await self.avb.handle("avb.listen.start", {})
            return await self.avb.handle("avb.listen.stop", {})
        stop = run(go())
        self.assertEqual(stop["listener"]["group"], {"exited": True, "killed": True})
        self.assertTrue(stop["ok"])
        self.assertEqual(self.group_signals[-2], (6000, signal.SIGKILL))
        self.assertEqual({s for _, s in self.group_signals}, {0, signal.SIGKILL})
        self.assertEqual({p for p, _ in self.group_signals}, {6000})   # only its own group

    def test_hung_listener_is_killed(self):
        proc = FakeProc(pid=6100)
        proc.send_signal = lambda sig: proc.signals.append(sig)        # ignores SIGINT
        self.next_proc = proc
        async def go():
            await self.avb.handle("avb.listen.start", {})
            return await self.avb._stop_listener(self.avb.listener, wait=0.05)
        v = run(go())
        self.assertEqual((proc.signals, proc.killed), ([signal.SIGINT], True))
        self.assertEqual((v["state"], v["rc"], v["running"]), ("killed", -9, False))

    def test_reader_cannot_hang_on_a_pipe_held_open_by_aplay(self):
        proc = FakeProc(pid=6200, lines=[REAL_BANNER])

        def exit_without_eof(sig):                  # script gone, aplay still holds stdout
            proc.signals.append(sig)
            proc.returncode = 0
            proc._done.set()
        proc.send_signal = exit_without_eof
        self.next_proc = proc
        async def go():
            await self.avb.handle("avb.listen.start", {})
            return await asyncio.wait_for(self.avb.handle("avb.listen.stop", {}), 2.0)
        stop = run(go())
        self.assertEqual((stop["ok"], stop["listener"]["state"]), (True, "stopped"))

    def test_immediate_failures_name_the_reason(self):
        self.next_proc = FakeProc(exit_rc=1, lines=[
            "Traceback (most recent call last):",
            "  File \"avb_listen.py\", line 135, in main",
            "PermissionError: [Errno 1] Operation not permitted"])
        out = run(self.avb.handle("avb.listen.start", {}))
        self.assertEqual((out["ok"], out["permission"], out["listener"]["state"]),
                         (False, True, "failed"))
        self.assertIn("Operation not permitted", out["error"])
        self.assertIn("SupplementaryGroups=audio", out["error"])
        self.assertIn("no sudo", out["error"])

        self.next_proc = FakeProc(exit_rc=1, lines=[
            REAL_BANNER, "[aplay] aplay: main:831: audio open error: Permission denied",
            "[avb_listen] aplay exited rc=1", REAL_EXIT])
        out = run(self.avb.handle("avb.listen.start", {}))
        self.assertEqual((out["ok"], out["permission"]), (False, True))
        self.assertEqual(out["listener"]["final"]["matched"], 3003)

        self.next_proc = FakeProc(exit_rc=1, lines=[
            "OSError: [Errno 19] No such device"])
        out = run(self.avb.handle("avb.listen.start", {}))
        self.assertEqual((out["ok"], out["permission"]), (False, False))
        self.assertIn("No such device", out["error"])
        st = run(self.avb.handle("avb.listen.status", {}))
        self.assertEqual((st["ok"], st["running"], st["listener"]["state"]),
                         (True, False, "failed"))

        self.spawn_exc = FileNotFoundError(2, "No such file")
        out = run(self.avb.handle("avb.listen.start", {}))
        self.assertEqual(out["ok"], False)
        self.assertIn("cannot start the listener", out["error"])

    def test_missing_script_is_reported_without_spawning(self):
        os.environ["PIBENCH_AVB_LISTEN"] = str(Path(self.tmp.name) / "gone.py")
        out = run(self.avb.handle("avb.listen.start", {}))
        self.assertEqual(out["ok"], False)
        self.assertIn("listener script not found", out["error"])
        self.assertEqual(self.seen["argv"], [])

    def test_bounded_run_finishes_on_its_own(self):
        self.next_proc = FakeProc(pid=6300, lines=[REAL_BANNER, REAL_STATS_1, REAL_EXIT],
                                  exit_rc=0)
        out = run(self.avb.handle("avb.listen.start", {"seconds": "4"}))
        self.assertEqual((out["ok"], out["running"], out["listener"]["state"]),
                         (True, False, "finished"))
        self.assertEqual(out["listener"]["final"]["bytes_out"], 768768)
        self.assertEqual(self.seen["procs"][0].signals, [])

    def test_shutdown_stops_a_running_listener(self):
        async def go():
            await self.avb.handle("avb.listen.start", {})
            await self.avb.shutdown()
            await self.avb.shutdown()                       # nothing left: no-op
        run(go())
        self.assertEqual(self.seen["procs"][0].signals, [signal.SIGINT])
        self.assertEqual(self.avb.listener.state, "stopped")

    def test_spawn_uses_exec_in_its_own_session(self):
        avb = AvbCoordinator(FakeState())

        async def go():
            with mock.patch("asyncio.create_subprocess_exec") as ex, \
                    mock.patch("asyncio.create_subprocess_shell") as sh:
                ex.return_value = FakeProc()
                await avb._spawn_listener(["/py", "/x/avb_listen.py", "--device", "a|b"])
                return ex.call_args, sh.called
        call, shell_used = run(go())
        self.assertEqual(call.args, ("/py", "/x/avb_listen.py", "--device", "a|b"))
        self.assertEqual(call.kwargs["start_new_session"], True)
        self.assertEqual(call.kwargs["stdin"], asyncio.subprocess.DEVNULL)
        self.assertFalse(shell_used)

    def test_script_path_resolution(self):
        self.assertEqual(avb_mod._listen_script(), self.script)
        del os.environ["PIBENCH_AVB_LISTEN"]
        os.environ["PIBENCH_BENCH_CAN_DIR"] = "/srv/checkout/tools/bench/bench_can"
        self.assertEqual(avb_mod._listen_script(), "/srv/checkout/tools/bench/avb_listen.py")
        del os.environ["PIBENCH_BENCH_CAN_DIR"]
        self.assertEqual(Path(avb_mod._listen_script()).parts[-3:],
                         ("tools", "bench", "avb_listen.py"))

    def test_listen_stream_comes_from_the_firmware_table(self):
        self.assertEqual(avb_mod.LISTEN_STREAM, "91e0f000fe810001")
        self.assertEqual(avb_mod.LISTEN_CHANNELS, 6)


@unittest.skipUnless(os.path.isfile(REAL_LISTEN_SCRIPT),
                     f"listener script not present at {REAL_LISTEN_SCRIPT}")
class RealScriptTests(unittest.TestCase):
    """The supervised script itself (read / imported, never run: no socket, no aplay)."""

    def test_script_has_no_transmit_call(self):
        tree = ast.parse(Path(REAL_LISTEN_SCRIPT).read_text())
        attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        for banned in ("send", "sendto", "sendall", "sendmsg", "sendfile"):
            self.assertNotIn(banned, attrs, banned)
        self.assertIn("recv_into", attrs)

    def test_script_accepts_the_coordinators_argv_and_agrees_on_defaults(self):
        spec = importlib.util.spec_from_file_location("avb_listen_under_test",
                                                      REAL_LISTEN_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)                # defines only; main() is guarded
        self.assertEqual(mod.DEFAULT_STREAM, avb_mod.LISTEN_STREAM)
        with mock.patch.object(t1_mod, "T1_IFACE", "end0"):
            avb = AvbCoordinator(FakeState())
            for req in ({}, {"iface": "end0", "positions": "0,1", "device": "hw:1,0",
                             "seconds": "60", "stats": "5", "buffer_us": "100000",
                             "pipe_bytes": "8192", "play": "false"}):
                lis = avb._plan_listen(req)
                with mock.patch.object(sys, "argv", lis.argv[1:]):
                    a = mod.parse_args()
                self.assertEqual((a.iface, a.stream_id, a.device), (lis.iface,
                                 avb_mod.LISTEN_STREAM, lis.device))
                self.assertEqual([int(p) for p in a.positions.split(",")], lis.positions)
                self.assertEqual(a.no_play, not lis.play)
                self.assertEqual(a.duration, float(lis.bounds["seconds"] or 0))
                self.assertFalse(a.no_promisc)
            with mock.patch.object(sys, "argv", ["avb_listen.py"]):     # the script's defaults
                a = mod.parse_args()
            self.assertEqual((a.iface, a.device, a.positions),
                             (t1_mod._subif(avb_mod.LISTEN_VLAN), avb_mod.LISTEN_DEVICE,
                              "0,1,2,3,4,5"))


if __name__ == "__main__":
    unittest.main()
