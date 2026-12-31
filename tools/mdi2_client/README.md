# macOS MDI2 client

This is a native, Windows-free Python client for the GM/Bosch MDI2 adapter. The owner uses it on a bench radio.
The MDI2 connects to the host through a direct USB RNDIS link. It reaches the radio ECU (`0x80`) through its
D-PDU CAN tunnel (TCP/10123). It is not on a vehicle OBD2 port. The macOS generic RNDIS is sufficient.
No Bosch/Windows activation is necessary.

Local MDI2/Python testing began by late September 2026. It continued through
November 14. See the [bench test history](../../hardware/bench/current_bench.md#test-history)
for the CANable changeover and the historical GM DPS application records.

## Scope

- Adapter discovery (multicast beacon), key derivation, encrypted 900x management session.
- Adapter log pull (TCP/9052, the MDI2's own logs, not Android/radio logs).
- D-PDU tunnel re-arm, radio identify (VIN, MEC, calibration metadata), recovery diagnosis.
- A gated stock-LTZ calibration write. It accepts stock GM-signed packages only. Each write requires explicit authorization. See [docs/CALIBRATION_WRITE.md](docs/CALIBRATION_WRITE.md), including
  [cleared-A11 recovery](docs/CALIBRATION_WRITE.md#cleared-a11-recovery-2026-11-14).
- `read-all` (SocketCAN/ISO-TP), `security`, `key` are offline/bench helpers, not MDI2 access.

Protocol detail: `../../research/mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md`,
`../../research/mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md`,
`../../research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`.

## Quickstart

Run the client from this directory with the project venv. Run one client at a time. Angle-bracket placeholders stay
as placeholders in committed text.

```
python3 -m venv .venv        # only if missing
./.venv/bin/python -m pip install -r requirements.txt    # pycryptodome, typer, construct
./.venv/bin/python -B -m mdi2.cli --help                 # no hardware contact
```

1. Discover (adapter IP changes across reconnects; the client derives the serial from the beacon):
   `./.venv/bin/python -B -m mdi2.cli scan`
   On failure: `/24` netmask fix in [docs/ACCESS.md](docs/ACCESS.md#4-usb-netmask-and-routing).
2. 9052 health check (isolated; accepted TCP is not health):
   ```
   ./.venv/bin/python -B - <<'PYCODE'
   from mdi2.discovery import resolve_device
   from mdi2.crypto import derive_key
   from mdi2.transport import Session
   d = resolve_device()
   with Session(derive_key(d.serial), d.ip).connect(ports=[9052]) as s:
       reply = s.channels[9052]._ctrl_reply
       print("9052 control reply:", reply.hex() if reply else "NONE")
   PYCODE
   ```
   `NONE` → [docs/ACCESS.md](docs/ACCESS.md#6-9052-unresponsive).
3. Identify the radio (read-only; auto-rearms the tunnel):
   `./.venv/bin/python -B -m mdi2.cli identify`
4. Pull adapter logs: snippet in [docs/ACCESS.md](docs/ACCESS.md#7-adapter-log-pull). Zero streams
   is a failure.

## CLI summary

| command | action |
|---|---|
| `scan` | multicast beacon discovery (not a port scan) |
| `connect` | opens/closes the management channel bank; not proof of a usable session |
| `rearm` | starts the D-PDU tunnel on 10123; not a reset or write |
| `identify` | read-only radio VIN/MEC/calibration metadata |
| `recover` | diagnoses a radio left in programming mode; omit `--force-default-session` first |
| `write` | dry-run plan; `--confirm` programs |
| `key`, `security` | print key material / offline CMAC; not needed for access |
| `read-all` | SocketCAN helper, offline-verified only |

The serial is a positional integer (`identify <MDI2_SERIAL> --host <MDI2_IP>`). Use it when both values
are known.

## Layout

| module | role |
|---|---|
| `discovery.py`, `crypto.py`, `framing.py`, `transport.py`, `messages.py` | beacon, key (`base_key + serial`), wire format, 900x session |
| `logs.py`, `container.py` | 9052 log pull and SID container decode |
| `live_calibration.py` | rearm, identify, recover, plan/write |
| `live_programming_transport.py`, `dpdu.py` | D-PDU tunnel and live radio link |
| `ltz_preflight.py`, `ltz_reference_manifest.py` | source-profile gate and 14 pinned hashes |
| `security_cmac.py`, `uds_generic.py`, `ecu_catalog.py`, `module_reader.py`, `can_transport.py` | offline/bench helpers |

Offline tools (`scripts/`): `scripts/mdi2_key.py <serial>` (key),
`scripts/mdi2_9052_decrypt.py <pcap> <key_hex>` (decrypt).

## Keys

The repo does not contain SecurityAccess key maps (`{ecuid_hex: aes128_key_hex}`). The repo tracks only `keys.example.json`
(placeholders). Put real maps in a git-ignored path such as `~/.config/mdi2/keys.json`.
Pass them with `--key-map`. The client does not load any map automatically.

## Docs

- [docs/ACCESS.md](docs/ACCESS.md): access, health check, session hygiene, netmask fix, troubleshooting.
- [docs/CALIBRATION_WRITE.md](docs/CALIBRATION_WRITE.md): gates, invocation, write sequence.
- [docs/PROTOCOL.md](docs/PROTOCOL.md): wire protocol reference.

## Unverified

- `read-all` has not run against a live bus. needs: live-bus capture.
- Real-seed AES-CMAC SecurityAccess has no live test (offline math only; writes used the MEC-flipped module's all-FF
  seed path); custom-package signing (no key recovered). needs: hardware run / recovered signing key.
- The radio rejects modified/arbitrary packages with `7F 36 72`. The cause is not isolated. needs: per-phase capture.
