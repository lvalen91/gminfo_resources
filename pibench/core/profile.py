"""Harness profile: load + digest-verify the pinned CAN capture and build the fixed schedules.

Faithfully promoted from tools/bench/bench_can/bench_can_validation.py (digest + normalization),
replay_can_keepalive.py (the real keepalive: a single 0x53B frame, NOT from the profile), and
replay_can_power_on_keepalive.py (the 40 s startup window). Constants are copied verbatim and
cross-checked against tools/bench/pi_dashboard/deploy/harness-profile.json at import-adjacent
call sites, never guessed.

Ground truth (parsed from the installed profile, 2026-12-01):
  32 frames, period 0.320270 s, bitrate 500000, cycles_checked 3806,
  sha256(normalized) = eb764b861bcd731f7a12f42ff298475d0a1738c4b6b9d8d6dddd90571d5c20a5
  0x53B (the keepalive id) is NOT present in the profile -- the keepalive is independent.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

# --- Pinned bench facts (tools/bench/bench_can/bench_can_validation.py) -----------------
PROFILE_DIGEST = "eb764b861bcd731f7a12f42ff298475d0a1738c4b6b9d8d6dddd90571d5c20a5"
PROFILE_EVIDENCE = "matches installed reference; original capture provenance unverified"

# --- The real bench keepalive (tools/bench/bench_can/replay_can_keepalive.py) -----------
# A single, statically-held CAN 0x53B (InfotainmentActivationRequest) frame. It is bench-
# verified and deliberately NOT derived from the profile capture (0x53B never appears there).
# byte7 bit3 = InfotainmentActivationRequest; 2.0 s cadence (bisected-good 1-3 s, bad at 5 s).
KEEPALIVE_CAN_ID = 0x53B
KEEPALIVE_DATA = bytes.fromhex("0000000000000008")
KEEPALIVE_PERIOD = 2.0

# --- Pinned CANable bit timing (tools/bench/bin/can0-setup; can0_radio.PINNED_TIMING) ---
# 500 kbit/s from a 48 MHz adapter clock, sample point 0.875.
PINNED_TIMING = dict(bitrate=500000, tq=125, prop_seg=1, phase_seg1=12, phase_seg2=2, sjw=1, brp=6)
ADAPTER_CLOCK_HZ = 48_000_000

# --- Documented startup window (replay_can_power_on_keepalive.py) -----------------------
STARTUP_WINDOW_S = 40.0
DOCUMENTED_PERIOD = 0.320270


@dataclass(frozen=True)
class Frame:
    """One classic CAN frame. 11-bit id unless ext (29-bit)."""
    can_id: int
    data: bytes
    ext: bool = False

    def __post_init__(self) -> None:
        limit = 0x1FFFFFFF if self.ext else 0x7FF
        if not 0 <= self.can_id <= limit:
            raise ValueError(f"can_id {self.can_id:#x} out of range for {'ext' if self.ext else 'std'}")
        if not 0 <= len(self.data) <= 8:
            raise ValueError("classic CAN frame carries at most 8 data bytes")


@dataclass(frozen=True)
class Profile:
    period: float
    cycles_checked: int
    bitrate: int
    frames: tuple[Frame, ...]
    offsets: tuple[float, ...]
    digest: str
    path: str = ""
    by_id: dict[int, Frame] = field(default_factory=dict)


class ProfileError(RuntimeError):
    pass


KEEPALIVE_FRAME = Frame(KEEPALIVE_CAN_ID, KEEPALIVE_DATA)


def _normalized_digest(record: dict) -> str:
    """Exactly the normalization bench_can_validation.verified_profile uses."""
    normalized = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(normalized.encode()).hexdigest()


def load_profile(path: str | Path, *, require_digest: bool = True) -> Profile:
    """Load, size-check, and digest-verify the harness profile (same contract as the bench).

    require_digest=False is for a DIFFERENT, operator-supplied profile during bring-up work;
    the default verifies against the pinned installed reference and refuses a mismatch.
    """
    p = Path(path).expanduser()
    data = p.read_bytes()
    if len(data) > 65536:
        raise ProfileError("profile exceeds 64 KiB")
    try:
        record = json.loads(data)
    except ValueError as e:
        raise ProfileError(f"profile is not valid JSON: {e}") from e
    if not isinstance(record, dict) or "frames" not in record:
        raise ProfileError("profile must be a JSON object with a 'frames' array")
    digest = _normalized_digest(record)
    if require_digest and digest != PROFILE_DIGEST:
        raise ProfileError(
            f"profile digest {digest} != pinned {PROFILE_DIGEST} (contents differ from the "
            "installed bench reference)")
    try:
        frames = tuple(Frame(int(item["can_id"]), bytes.fromhex(item["data"]))
                       for item in record["frames"])
        offsets = tuple(float(item["offset"]) for item in record["frames"])
    except (KeyError, TypeError, ValueError) as e:
        raise ProfileError(f"malformed frame entry: {e}") from e
    by_id: dict[int, Frame] = {}
    for fr in frames:
        by_id.setdefault(fr.can_id, fr)
    return Profile(
        period=float(record.get("period", DOCUMENTED_PERIOD)),
        cycles_checked=int(record.get("cycles_checked", 0)),
        bitrate=int(record.get("bitrate", PINNED_TIMING["bitrate"])),
        frames=frames, offsets=offsets, digest=digest, path=str(p), by_id=by_id)


# --- Schedules (promoted from radio_on.scheduled_events) --------------------------------
# A schedule yields (relative_offset_seconds, Frame). The caller transmits on absolute
# deadlines and confirms each frame's own-echo before advancing (CanBusManager does this).

def keepalive_schedule(period: float = KEEPALIVE_PERIOD):
    """The default can0 activity: one 0x53B every `period` s, forever."""
    cycle = 0
    while True:
        yield cycle * period, KEEPALIVE_FRAME
        cycle += 1


def full_schedule(profile: Profile):
    """The whole captured 32-frame cycle, repeated continuously (radio_on 'full')."""
    cycle = 0
    while True:
        base = cycle * profile.period
        for offset, frame in zip(profile.offsets, profile.frames):
            yield base + offset, frame
        cycle += 1


def startup_window(profile: Profile, duration: float = STARTUP_WINDOW_S):
    """The WAKE payload: the whole captured harness cycle (all frames, at their captured
    in-cycle offsets, first frame 0x145) repeated for `duration` seconds, then it ends. This is
    exactly what the stock harness MCU puts on the bus at power-on; the radio.wake activity
    plays it under the exclusive lease and the 0x53B keepalive takes over afterwards."""
    for offset, frame in full_schedule(profile):
        if offset >= duration:
            return
        yield offset, frame


SCHEDULES = {
    "keepalive": "single 0x53B InfotainmentActivationRequest every 2.0 s (default can0 activity)",
    "full": "the captured 32-frame cycle (period 0.320270 s) repeated continuously",
    "startup": "the full captured cycle repeated for the 40 s wake window (radio.wake), "
               "then the keepalive resumes",
}
