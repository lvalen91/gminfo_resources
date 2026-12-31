# Gated live calibration write

`mdi2.cli write` programs the stock GM-signed LTZ package into the bench radio (ECU `0x80`) over
the MDI2 D-PDU tunnel. Placeholders: `<LTZ_FOLDER>`, `<EXPECTED_VIN>`, `<MDI2_SERIAL>`,
`<MDI2_IP>`. [ACCESS.md](ACCESS.md) describes adapter access and recovery.

## Status

The owner observed and validated this procedure on the bench. Multiple stock LTZ writes (High Country -> LTZ) completed. The first
documented run (2026-11-10) wrote 14 containers, finalized, and reset once. The post-reset per-slot metadata
readback matched the package (F182 profile flipped, F199 date, all 14 F0F0 slots present, VIN intact).

Recovery (2026-11-14): the same pinned stock LTZ package restored an A11. UDS `0249` cleared this A11, and it booted into `NoCalibration`.
All 14 slots and the supplied VIN matched the post-reset reads. The owner confirmed normal operation (via the in-memory cleared-profile exception + VIN restore
below).

Scope: stock GM-signed packages only (modified packages returned `7F 36 72`). SecurityAccess
used the MEC-flipped all-FF seed path (real-seed AES-CMAC unverified on hardware). Metadata readback
is not full-payload readback.

## Gates (all must pass, fail-closed)

Source: `mdi2/ltz_preflight.py`, `mdi2/ltz_reference_manifest.py`, `mdi2/live_calibration.py`
(ledger MDI-08, pass1).

1. All 14 containers (slots 02-0F) match the pinned SHA-256 hashes in `mdi2/ltz_reference_manifest.py`.
2. Source F182 metadata is a complete LTZ or High Country profile. The gate rejects unknown, mixed, or incomplete
   profiles (`ltz_preflight.py`).
3. `<EXPECTED_VIN>` is 17 characters and matches the radio VIN.
4. BCM (ECU `0x40`) DID F085 reads `00`.
5. One battery-voltage sample within 12.000-30.000 V.

## Invocation

Argument order: FOLDER, EXPECTED_VIN, optional SERIAL. SERIAL identifies the MDI2, not the radio
or vehicle.

```
# dry run: reads hardware, validates gates, no programming, no reset
./.venv/bin/python -B -m mdi2.cli write "<LTZ_FOLDER>" "<EXPECTED_VIN>"
./.venv/bin/python -B -m mdi2.cli write "<LTZ_FOLDER>" "<EXPECTED_VIN>" <MDI2_SERIAL> --host <MDI2_IP>

# programming
./.venv/bin/python -B -m mdi2.cli write "<LTZ_FOLDER>" "<EXPECTED_VIN>" --confirm
```

Dry run prints `PLAN: 14 pinned LTZ slots validated; module VIN matches; source <profile>;
BCM power mode OFF; battery <V>`; it may sample voltage but does not reset or program.

## Programming sequence (physical radio ID 14DA80F1)

Raw CAN confirms this sequence. SPS session 2026-12-04, source
SPS CAN capture `can_2026-12-04T23-04-09Z.log`
(ledger MDI-09; `pass2/E1/uds_from_raw_can.md`). Wire IDs: requests `14DA80F1`, responses `14DAF180`
(0 `145A…` IDs on the wire). The D-PDU layer (`dpdu.py` `ECU80_RESP_CANID`, [PROTOCOL.md](PROTOCOL.md) §6)
declares and reports the response as `0x145AF180`. In `sps-tool/sps_logs/SPS_Capture_2nf-Half.pcapng`, the seed
PDUs are the same as in the wire log, tagged `145AF180`. The steps are:

1. `22 F190` / `F081` / `F1A0` / `F0B4` — pre-read.
2. `27 01` (requestSeed) / `27 02` (sendKey) — SecurityAccess (seed PDU 33 B = `67 01` + 16-byte
   ECU-ID + 15-byte challenge; key PDU 14 B = `27 02` + 12-byte key).
3. `31 01 0249` — pre-programming routine.
4. `10 02` — programmingSession.
5. `34 00` (requestDownload) / `36 xx` (transferData, many iterations) / `37` (transferExit).
6. `22 F0F0` — status readback.
7. `2E F198` (repair-shop id, data `…393939383838…`).
8. `2E F199` (date, `20261204`).
9. `31 01 039B` — finalize (positive `71 01 039B`).
10. `2E F190 <VIN>`.
11. `11 01` — ECUReset (positive `51 01`).

`--pre-reset` adds an opt-in `11 01`-bearing recovery path before the write (`live_calibration.py`).
It is not part of the captured stock sequence.

## Failure handling

On a partial write, run `recover` (without `--force-default-session` first). Inspect the failure
phase. ACCESS.md section 8 covers NRC 35 / `7F 36 72` and gate errors. A malformed frame or
ambiguous response closes the tunnel. Rearm the tunnel only after you confirm 9052 health.

## Cleared A11 recovery 2026-11-14

This section describes the recovery of a radio whose 14 F182 calibration slots were cleared (it booted `NoCalibration`).
The same pinned stock LTZ package performed the recovery. Record:
[diagnostics recovery notes](../../../diagnostics/diagnosticsd_routines_and_recovery.md#successful-mdi2-ltz-recovery-after-calibration-clear).

Code-backed facts (`live_calibration.py`, `ltz_preflight.py`, `ltz_reference_manifest.py`):

- A process-local source-profile classifier accepted only the complete cleared profile. The CLI
  source gate and the 14 pinned SHA-256 hashes were unchanged and mandatory.
- `2E F190 <EXPECTED_VIN>` restored the erased VIN (same DID as the capture, ledger MDI-09).

## Unverified

- Cleared-profile record format (`31 01 0249` leaving 14 slots at base part 70008 / DLS 00, record
  = slot byte + `00 01 11 78 30 30`), F190 read as 17 bytes `FF`, plan voltage 12.359 V, post-reset
  boot state `2`, operational confirmation — run-specific, owned by the diagnostics record above.
  needs: capture/log citation for each in this doc.
- Doc-stated finalization two-link `10 01` / `22 F1B0` / `10 03` + SecurityAccess, and direct
  `10 02`→`10 03` rejected with NRC `7E` — not present on physical radio ID `14DA80F1` in the
  capture. needs: wire capture of the finalization link on `14DA80F1`.
- `85 02` (control DTC off) and `28 03` (communicationControl) — not on physical radio ID in the
  capture; functional/broadcast ID if used. needs: capture on the functional/broadcast ID.
- Real-seed AES-CMAC handshake on hardware; CLI exposes no CMAC key option. needs: bench run with a
  real (non-degenerate) seed against the radio.
- Modified (non-stock) packages return `7F 36 72` and the cause is not isolated. needs: per-phase
  capture of a modified-package write.
- Metadata readback == payload equivalence; arbitrary-radio compatibility. needs: full payload
  readback and cross-unit test.
