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

Run: python -m unittest pibench.core.coordinators.test_avb   (also collected by pytest)
"""
from __future__ import annotations

import asyncio
import os
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pibench.core.coordinators import avb as avb_mod
from pibench.core.coordinators import build_coordinators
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
        for op in ("avb.streams", "avb.analyze", "avb.snapshot"):
            req = {"op": op, "capture": "t1c1"}
            self.assertEqual(run(daemon_mod.Daemon.dispatch(d, op, req)), {"ok": True})
            self.assertEqual(seen[-1], (op, req))

    def test_module_has_no_transmit_or_can_surface(self):
        import ast
        tree = ast.parse(Path(avb_mod.__file__).read_text())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add("." * node.level + (node.module or ""))
        # stdlib decode helpers + the T1 coordinator only: no socket, no subprocess, no CAN
        self.assertEqual(imported, {"__future__", "array", "asyncio", "bisect", "os", "struct",
                                    "sys", "pathlib", ".", ".base", ".t1"})
        attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        for banned in ("_run", "_spawn", "create_subprocess_exec", "create_subprocess_shell",
                       "send", "sendto", "sendall", "write", "unlink", "remove", "system"):
            self.assertNotIn(banned, attrs, banned)


if __name__ == "__main__":
    unittest.main()
