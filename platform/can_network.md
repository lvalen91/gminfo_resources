# CAN network message dictionary

This document is a CAN ID, DLC, period and field reference. It covers the radio's local CAN segment in the test vehicle
(2024 Silverado HD) and the A11 VIP_APP receive/transmit configuration. For bench experiment
records, see [`can_bench_experiments.md`](can_bench_experiments.md). For vehicle topology, ECU census,
and diagnostic addressing, see [`vehicle_network.md`](vehicle_network.md). For the full frame
catalogue from the in-vehicle captures, with an evidence tag on every identifier, see
[`can_dictionary.md`](can_dictionary.md).

## CAN mechanism (brief)

The radio's CAN node is the VIP MCU (RH850/F1K), at diagnostic address `0x80`. It exchanges CAN
data with the Intel SoC over an internal HDLC IPC link ([`ethernet_networking.md`](ethernet_networking.md)#can-bus,
[`vehicle_network.md`](vehicle_network.md) join points). IDs are 11-bit, unless written as
eight hex digits (29-bit). DLC is the byte count. Byte positions are zero-based (`b0` = the first
transmitted byte). Bit 0 is the least-significant bit of its byte. This numbering is not the DBC
`@0`/`@1` start-bit notation.

## Evidence and capture notation

| Tag | Source |
|---|---|
| F1, F2, F3 | In-vehicle CAN logs `can_2026-12-04T21-21-37Z.log`, `can_2026-12-04T22-44-48Z.log`, `can_2026-12-04T23-04-09Z.log` (raw logs not in the repository). Statistics recomputed from these files |
| TSV | [`../evidence/reports/can_invehicle_id_inventory.tsv`](../evidence/reports/can_invehicle_id_inventory.tsv): 405 rows, one per ID in F1–F3 (count per log, DLC, median inter-frame interval pooled over F2+F3 in ms, class, confidence) |
| FW181 | VIP_APP build `25Jun19-2209` image `appl` (Y181, part `86331656`), SHA-256 `dbdbb9da3dc14f93e37b94c0e1c5a42921c46fc6e89911159872a6e9e0f87acc`. ROM address = file offset + `0x27A7A` |
| FW175 | VIP_APP Y175 part `85759599`, SHA-256 `d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239`. Same offset mapping |
| FRAMEMAP | Emulator VHAL frame map `aaos/gm_aaos/2024_Silverado_ICE/emu/y181_integration/emu_integration/framemap.txt` (GM_research), line given per entry |
| UART-F2, UART-F3 | Radio UART logs `uart_2026-12-04T22-44-52Z.log`, `uart_2026-12-04T23-04-10Z.log` recorded with F2/F3 |

**`IN-VEHICLE-OBSERVED`** means measured in F1–F3 (passive, listen-only). The confidence words are:
**CONFIRMED** (the rule holds on every or nearly every frame, recomputed from F1–F3, or read from a
firmware image), **VALIDATED** (a firmware descriptor or an external definition applies to the
logs and is consistent with them), **INFERRED** (consistent evidence, not proven), and
**UNDETERMINED**.

## In-vehicle capture (test vehicle, 2026-12-04)

| Item | Value |
|---|---|
| Tap point | In-line at the radio connector, radio's local CAN segment (user-observed). Not a gateway or DLC tap |
| Adapter / bit rate | CANable (gs_usb), listen-only, 500 kbit/s: BRP 6, prop 1, phase1 12, phase2 2, SJW 1 (`tools/bench/mac_bench_monitor/Sources/mac_bench_monitor/CANChannel.swift`, writer of the F2/F3 format). All records RX; no error frames; every line parses |
| Timestamps | F1: none. F2/F3: host wall clock at USB read, 1 ms resolution (not controller timestamps). Log clock = UTC − 9 h; times below are UTC |
| Firmware compared | FW181 (static). Which VIP_APP build ran in the vehicle before or after the SPS session in F3 is not established |
| VIN | IDs `560`/`45A`/`459` carry VIN characters; values are not reproduced |

| Log | Window (UTC) | Records | 11-bit / 29-bit frames | Distinct 11-bit / 29-bit IDs | Vehicle motion (`229` speed) |
|---|---|---:|---:|---:|---|
| F1 `can_2026-12-04T21-21-37Z.log` | 21:21:37Z (file name) to 22:15:03Z (file close); no per-record time | 2,951,078 | 2,949,138 / 1,940 | 328 / 51 | max 98.7 km/h |
| F2 `can_2026-12-04T22-44-48Z.log` | 22:44:48.088Z – 23:04:09.972Z | 1,060,602 | 1,060,355 / 247 | 327 / 12 | max 97.0 km/h; integrated distance 11.58 km |
| F3 `can_2026-12-04T23-04-09Z.log` | 23:04:09.972Z – 2026-12-05 01:00:31.675Z | 470,585 | 443,085 / 27,500 | 328 / 74 | max 8.0 km/h; integrated distance 0.08 km |
| Union | — | 4,482,265 | 4,452,578 / 29,687 | 328 / 77 | — |

No ID has more than one DLC in any log. F3 starts at F2's last record.

**Coverage against the FW181 tables** (`IN-VEHICLE-OBSERVED`, CONFIRMED):

| Set | On the vehicle segment |
|---|---|
| 277 slot-3 RX IDs | 200 observed, each with the table DLC; 77 not observed: `032 202 24F 405 41E 423 429 454 45C 45D 45F 460 462 464 466 469 46C 46D 46F 470 471 472 473 474 476 477 478 479 47A 47B 47E 47F 482 484 485 486 487 488 489 48C 490 4CF 4D1 506 50C 50D 518 51B 51C 51D 51E 51F 520 521 52A 52B 52C 52E 52F 532 53D 53E 53F 540 541 545 563 564 56D 573 57E 57F 580 583 584 588 594` |
| 40 radio TX IDs (TX table, see [§The 40 radio IDs](#the-40-radio-ids)) | 40 observed, each with the TX-table DLC (`4EE` is also a slot-3 RX entry) |
| Other standard table entries | Not observed: TX `228 614 3F0 3F3 3FB`; slot-2 `680 3FA 3F2 3F1`; slot-4 `613` |
| Slot-1 range `100`–`1FF` | Only `145 160 180 197` occur |
| Remaining 11-bit IDs | 86 IDs with no RX-table entry, outside the slot-1 range and not radio TX; listed in the TSV |
| 32 harness IDs ([§The 32 harness IDs](#the-32-harness-ids)) | 22 occur; absent from F1–F3: `0AA 0C1 0C9 0F1 18E 1C6 1E5 1F1 1F5 521` |
| 29-bit IDs (77) | Requests `14DA{ecu}{tester}`, functional `10DBFEF1`/`F3`/`F5`; responses `14DAF{tester}{ecu}`, `141AF3xx`, `142AF3xx`, `144AF3xx`. Tester addresses per log: F1 `F3 F4 F6`; F2 `F3 F4`; F3 `F1 F3 F4 F5` (`F6` = radio↔`0x45` pair). Radio routes seen: RX `14DA80F1`/`F3`/`F5`, `10DBFEF1`/`F3`/`F5`, `14DAF645`; TX `14DAF180`/`F380`/`F580`, `14DA45F6`. Not seen: `14DCF180`–`F580`, `14DAFC80`, `10EBFEF1`–`F5`, `10DBFEF6` |

### Frame classes on the vehicle segment

| Class | IDs | Rule | Evidence / confidence |
|---|---|---|---|
| Authenticated format (37) | `016 01E 023 204 20D 227 229 22A 23B 25D 26F 284 404 407 40B 40C 40D 414 416 41C 42B 432 433 434 435 436 437 43B 442 44D 44E 44F 549 566 57A 57B 597` | b0, b1, b2 and b3 bits 5–7 = 27 high-entropy bits; b3 bits 0–4 = 5-bit freshness LSBs, +1 or +2 mod 32 per frame; application payload from b4 | CONFIRMED (format). F2+F3 consecutive-frame low-5-bit step ∈ {1, 2}: 0.975–1.000 per ID; +2 share 0.063–0.316 (`229` 0.067, `016` 0.063, `284` 0.25, `40B` 0.279, `40C` 0.282, `442` 0.316). FW181 COM descriptor for `229` (ROM `0x647E4`, file `0x3CD6A`) has field width byte `0x1B` (27). MAC algorithm and key not tested. No MAC/freshness code or strings located in FW181 (Ghidra string search only) |
| Companion freshness-counter frames (33) | `208 20A 20E 236 23C 40E 412 41B 420 438 439 43D 444 450 451 54B 58D 703 705 706 708 70F 713 714 715 716 717 719 71A 724 725 726 728` | DLC 8; b0–b3 = 32-bit little-endian counter; b4–b7 = 0 in every frame | CONFIRMED (F1–F3). Companion low 5 bits = (latest preceding authenticated frame's b3 bits 0–4 + 1 or + 2) mod 32, F2+F3: `208→204` 0.968, `20A→284` 0.974, `20E→20D` 0.998, `23C→23B` 0.997, `40E→404` 0.996, `412→40D` 0.918, `41B→416` 1.000, `43D→43B` 0.996, `444→442` 0.997, `703→407` 0.899, `705→40B` 0.913, `706→40C` 0.913, `719→25D` 0.993, `71A→44D` 0.965, `724→57A` 0.956, `725→57B` 0.974. Pair UNDETERMINED for the other 17. No companion ID is in the FW181 RX table |
| Counter + additive checksum (20) | `0B9 0BA 54D 550 552 553 554 555 557 558 559 55A 55B 55C 55D`; RX `546 55E`; radio TX `54E 54F`; variant `551` | b6 bits 6–7 = 2-bit counter; b6 bits 0–5 : b7 = 14-bit checksum = (b0 + … + b5 + (CAN ID >> 3) + 8 × counter) mod 2^14. `551`: counter b6 bits 5–6, 13-bit checksum = (b0 + … + b5 + (ID >> 3) + 4 × counter) mod 2^13 | CONFIRMED: every frame of every listed ID in F1–F3. FW181 `55E` receive routine (ROM `0xE81A2`, file `0xC0728`): `shr 3` at file `0xC076C`, `addi 171` (`0xAB` = `0x55E >> 3`) at file `0xC0782`. Radio TX `4FC`: 0 of 3,083 frames match |
| NM format (4) | `145 160 180 197` | b0 = CAN ID − `0x100`, b1 = `0x40` in every frame (33,384 / 4,824 / 6,920 / 6,365 frames) | CONFIRMED. All four fall in the FW181 slot-1 range entry; `180` is in the TX table. b2–b7 meaning and senders of `145`/`160`/`197` UNDETERMINED |
| Constant payload, no RX-table entry (12) | `209 265 43F 440 4E5 513 516 525 548 567 577 5B6` | One payload in F1–F3. 89 standard IDs are constant overall; the other 77 are RX- or TX-table IDs | CONFIRMED (observation); meaning UNDETERMINED |

### In-vehicle decoded fields

| ID / field | Decode | Evidence |
|---|---|---|
| `229`, b4 bits 0–7 + b5 bits 1–7 | Vehicle speed, 15-bit unsigned (MSB b4 bit 7, LSB b5 bit 1), 1/64 km/h (= big-endian b4–b5 ÷ 128). b5 bit 0 = 0 and b4 bits 6–7 = 0 in every frame. VHAL signal `VSADP_VehSpdAvgDrvnAuth` (FRAMEMAP:9); external name `VehSpd` [SA] | VALIDATED. FW181 COM descriptor ROM `0x64814` (file `0x3CD9A`), width byte `0x0F` (15); FW181 signal descriptor `0xDDA`: PDU `0x10F` (= `229`), width 15, bit 41. [SA] raw `0x14B6` → 41.42 km/h. F1–F3 range 0–98.7 km/h; F2 integrated distance 11.58 km vs 740 counts of the `437` distance field (63.9 per km) |
| `22A`, same bits | Vehicle speed, same layout and scale; external name `VSANDP_VehSpdAvgNDrvnAuth` [SA] | VALIDATED. F2: r = 1.0000 vs `229`, slope 1.00 |
| `023`, b4 bits 0–7 + b5 bits 1–7 | Steering wheel angle, signed 15-bit, 1/16° (= signed big-endian b4–b5 ÷ 32). VHAL signals `SWIP_StrgWhlAngAuth`, `SWIP_StrgWhlAngCalStsAuth` (FRAMEMAP:1); external name `SteeringAng` [SA] | VALIDATED (layout, scale, continuity): F1–F3 range −607.5…+645.1°. Sign convention UNDETERMINED |
| `40B`, b4 bits 3–4 (FW181 signal `0xDC8`) | 2-bit rolling counter | CONFIRMED: +1 mod 4 between consecutive frames in 0.995 of frames (F1–F3) |
| `284`, b4 bits 3–5 | VHAL signal `SPMP_SysPwrModeAuth` (FRAMEMAP:19); external name matches [SA] | Raw values in F1–F3: 0 (2,139), 1 (17), 2 (2), 3 (11), 4 (10,885). Value meanings: see [§Unverified](#unverified) |
| `40C`, b4–b7 >> 3 | VHAL signal `VODVP_VehOdoDispValAuth` (FRAMEMAP:27) | F2: within ±2 counts of `437` (b4–b7 >> 4) in 676 of 742 comparisons. The FW181 signal descriptor gives start bit 38, width 28, scale 1/64. Scale CONFIRMED (firmware) 1/64 km |
| `560`, `45A`, `459` | VIN characters (VHAL signals `VehIdNmDig1` FRAMEMAP:135, `VehIdNmDig2_9` FRAMEMAP:34, `VehIdNmDig10_17` FRAMEMAP:33) | One payload per ID in F1–F3; bytes in `0`–`9`/`A`–`Z` (or `00`); `560` = one character + five zero bytes. Values not reproduced |

### In-vehicle signal candidates

INFERRED unless stated. Statistics from F2 against `229` speed.

| Signal | ID / field | Radio RX entry | Evidence | Status |
|---|---|---|---|---|
| Distance | `437` (b4–b7) >> 4, 28-bit | no | 740 counts over 11.58 km in F2 (63.9 per km); 5 counts over 0.08 km in F3 | INFERRED 1/64 km |
| Distance accumulators | `528` b0–b2, b3–b5 (24-bit BE) | yes | 64.07 counts per km each (F2) | INFERRED 1/64 km |
| Speed-proportional byte | `26C` b3 | yes | r = 0.9996, 0.986 LSB per km/h | INFERRED km/h |
| Speed-proportional fields | `02A` b4–b5, b6–b7 | yes | r = 1.0000; 106.46 and 213.0 LSB per km/h | Quantity UNDETERMINED |
| Speed-related bytes | `260` b5, b7 | yes | b7 r = 0.90, b5 r = 0.59; b3 r = 0.23 | Quantity UNDETERMINED |
| Speed-proportional field | `01E` b4–b5 | no | r = 1.0000; 95.24 LSB per km/h | Quantity UNDETERMINED |
| Motion counters | `261` b1, b3 | yes | Sum of mod-256 deltas over F2: 15,998 and 15,971 counts per km | INFERRED distance pulse counters; width and wheel assignment UNDETERMINED |
| Gear raw → letter | `40B` b4 bits 5–7 (FW181 signal `0xDCB`) | yes | Within each log, raw-value changes occur only between neighbours in the order 0–3–1–2. First raw 3: F2 22:54:33.250Z, F3 00:58:16.871Z; first UART `[RVC_CDD] RVC feed active`: UART-F2 line 445 (+0.19 s), UART-F3 line 13333 (+0.24 s) | INFERRED raw 0 = P, 3 = R, 1 = N, 2 = D |
| Turn-signal pair | `4AD` b2 bit 6, b2 bit 7 | yes | Bit 6 toggles 22:50:28Z–22:51:10Z, bit 7 toggles 22:51:22Z–22:53:00Z (non-overlapping); 109/111 and 107/111 intervals between consecutive changes are 0.29–0.46 s | INFERRED; side UNDETERMINED |
| Closure-related bit | `40D` b4 bit 4 | no | 18 transitions (F2 12, F3 6); 8 within 0.4 s of a `284` b4 bits 3–5 change | UNDETERMINED |

Senders of non-radio frames are UNDETERMINED for every ID.

### Rejected external labels

ID/DLC matches with other platforms' DBCs that F1–F3 contradict:

| ID | External label (source) | Contradiction (F1–F3) |
|---|---|---|
| `180` | `SAS_Data` ([OD]) / steering command ([A]) | Radio TX-table entry; NM-format frame, DLC 8 |
| `160` | `BCMImmobilizer`, DLC 5 ([A]) | NM-format frame, DLC 8 |
| `4E1` | `VIN_Part2` (opendbc `cadillac_ct6_powertrain.dbc`) | All-zero payload in every F2 frame |
| `4C1` | `ECMEngineCoolantTemp` (opendbc `cadillac_ct6_powertrain.dbc`) | b0–b6 = 0 in every F2 frame (F2 includes 11.58 km of driving) |
| `260` | `ClusterSpeed` byte b3 ([A]) | b3 r = 0.23 vs `229` speed |
| `514` | `VIN_Part1`, DLC 8 ([A]) | DLC 6 |
| `4DA`, `264` | CT6 object-bus names ([CT6O]) | FW181/FW175 slot-3 RX entries with door (`4DA`) and gear-validity (`264`) signal descriptors |
| `444`, `54B`, `451` | vision-track / response / GMW8762 names ([CT6O], [GMW]) | Companion freshness-counter frames |
| `25E`, `25F` | tester-request names ([CT6O]) | 100 ms median period; `25E` one constant payload (`6A 06 A0 6A 00 00 00 00`), `25F` 5,754 distinct payloads in F2 |
| `208`, `209` | `PPEI_Vehicle_Speed_and_Distance` ([SE]) | `208` is a companion counter frame; `209` (DLC 4) is all-zero in every frame |

`49B` (VIN ID on the Cadillac in [S1]) is a slot-3 RX entry (DLC 8). 0 of 3,085 frames consist
of VIN characters. `370`, `712`, `75F`, `0C9`, `0F1`, `1E5`, `1F1`, and `1F5` do not occur in F1–F3.

External sources, retrieved 2026-12-05. Only IDs, signal names, bit positions and scales are
reproduced here: [SA] decoded CAN log sample, unnamed vehicle; [S2] Cadillac Global B article;
[A], [CT6O], [OD] opendbc Global A powertrain / Cadillac CT6 object / Opel Omega 2001 DBCs;
[GMW] GMW8762 DBC; [SE] GM signal inventory without bit layouts.

## Verified A11 signal translations

These are field layouts from the signal-descriptor table (24-byte records; byte 2–3 = PDU handle, byte
11 = width, byte 12 = payload bit position of the LSB). The FW175 base file is `0x28112` (ROM
`0x4FB8C`); the FW181 base file is `0x2812A`. The CAN ID comes from the PDU handle through bytes 8–9 of the RX-table
entry. The names are the FW175 UART format strings (`[SS_SWC] …`, `[PROTOKEY] …`).

| ID / DLC | Field | Signal / PDU (FW175) | FW175 log string |
|---|---|---|---|
| `529` / 6 | b1 bit 1 | `134` / `F0`, bit 9, width 1 | `CAN Event: IPC HMI Ready = 0` / `= 1` |
| `529` / 6 | b0 bits 5–7 | `133` / `F0`, bit 5, width 3 | `IPC Animation Status = %d` |
| `53B` / 8 | b7 bit 3 | `84B` / `103`, bit 59, width 1 | `CAN Event: Infotainment Activation Request = %d` |
| `4BE` / 8 | b7 bit 3 | `D93` / `CF`, bit 59, width 1 | `CAN Event: Key/ID Device Present = %s` |
| `4BE` / 8 | b6 bits 6–7 | `DE0` / `CF`, bit 54, width 2 | `CAN Event: Valet mode response = %d` |
| `4DA` / 8 | b6 bits 3–5 | `14A` / `26`, bit 51, width 3 | `CAN Event: Folding top state = %d` |
| `4DA` / 8 | b7 bit 0 | `660` / `26`, bit 56, width 1 | event-name table file `0xF9916`: index 15 `evDriverDoorOpen`, 14 `evDriverDoorClosed` |
| `4DB` / 8 | b7 bit 0 | `14C` / `27`, bit 56, width 1 | — |
| `4D9` / 8 | b7 bit 3 | `8B7` / `25`, bit 59, width 1 | — |
| `4D8` / 8 | b0 bit 6 | `B05` / `24`, bit 6, width 1 | — |
| `526` / 8 | b5 bits 7…2 | `C72`…`C77` / `ED`, bits 47…42, width 1 each | `SWC Reset Button Press detected`, `Mute buttons pressed` |
| `457` / 8, `458` / 8 | b0–b7 | slot-3 RX entries | `[PROTOKEY] Seed %d taken from GMLAN`, `Updated cache for seed %d`, `Receives invalid seed [%d] from BCM` |
| `560` / 6, `45A` / 8, `459` / 8 | VIN characters | slot-3 RX entries | VHAL signals per [§In-vehicle decoded fields](#in-vehicle-decoded-fields) |
| `20D` / 6, `284` / 6 | authenticated format (b0–b3) | slot-3 RX entries | — |

Descriptor entries for signals `133`, `134`, `14A`, `660` are byte-identical in FW175 and FW181.
Signal indices `84B`, `D93`, `DE0`, `C72`–`C77` hold different records in FW181 (index
numbering differs between builds). `Com_ReceiveSignal` indexes the table by signal ID × 24.
For the bench-trial effects of these fields, see [§Unverified](#unverified) and
[`can_bench_experiments.md`](can_bench_experiments.md).

Field extraction: `ready = bool(data[1] & 0x02)`; `status = (data[0] >> 5) & 7`;
`b0 = (original_b0 & 0x1F) | (status << 5)`; `529` b1 bit 7 = `bool(data[1] & 0x80)`.

## Firmware receive/transmit configuration

The FW175 and FW181 RX tables are byte-identical (299 × 12 bytes). Their TX tables are byte-identical
(58 × 12 bytes).

| Item | FW175 (file) | FW181 (file / ROM) |
|---|---|---|
| RX table, 299 entries | `0x22F02`–`0x23D05` (last entry `0x23CFA`) | `0x22F1A` / `0x4A994` |
| TX table, 58 entries | `0x23D06` (ROM `0x4B780`) | `0x23D1E` / `0x4B798` |
| Lookup / dispatch | `0xC2E6C` / `0xC2DFC` | `0xC2F34` / `0xC2EC4` (ROM `0xEA9AE` / `0xEA93E`) |
| Callback pointers slots 1–4 | `0xEB276`, `0xED018`, `0xC6EE0`, — | `0xEB33E`, `0xED0E0`, `0xC6FA8`, `0x10DB22` |
| Slot-3 wrapper (file) | `0x9F466` | `0x9F52E` |

FW181 tables start `0x18` bytes later than FW175. The lookup, dispatch, and slot-3 callback start `0xC8`
later. RX entry layout: bytes 0–3 ID word (bit 31 = extended), 4–7 mask word, 8–9 PDU
handle, 10 length/flags (DLC minimum = byte & `0x7F`), 11 callback slot. TX entry layout:
bytes 0–3 ID, 4–5 handle, 7 DLC, 9 type. Callback slots are software dispatch indices, not
physical CAN channels.

RX entries by slot: **277** exact standard IDs → slot 3; **20** → slot 2; **1** → slot 4;
**1** range entry → slot 1.

| Callback slot | Standard entries | Extended entries (wire IDs) |
|---|---|---|
| 1 | Entry 0: `00 01 00 00 ff 01 00 60 00 00 88 01` → inclusive range `100`–`1FF`, DLC ≥ 8 | None |
| 2 | `680`, `3FA`, `3F2`, `3F1`, all DLC 8 | `14DAF645`; `14DA80F1`–`14DA80F5`; `10EBFEF1`–`10EBFEF5`; `10DBFEF1`–`10DBFEF5`, all DLC 8 |
| 4 | `613`, DLC 8 | None |

The TX table has 45 standard entries (the 40 radio IDs of [§The 40 radio IDs](#the-40-radio-ids), plus
`228` DLC 6, `614`, `3F0`, `3F3`, `3FB` DLC 8) and 13 extended entries, all DLC 8:
`14DCF180`–`14DCF580`, `14DAFC80`, `14DAF180`–`14DAF580`, `14DA45F6`, `10DBFEF6` (bit 31
format flag removed).

Of the 32 harness IDs, 17 are exact slot-3 entries. The other 15 split into two groups:
`145 18E 1C6 1E5 1F1 1F5` fall in the slot-1 range, and `01E 0AA 0C1 0C9 0F1 26F 435 50F 551`
have no entry and the lookup drops them.

### Y181 image: acceptance filter, lookup and offsets

FW181, radare2 and read-only Ghidra (Ghidra address = file offset):

| Item | FW181 location | Finding |
|---|---|---|
| Hardware acceptance filter | rule-range bytes ROM `0x4A69C` (file `0x22C22`: `00 07 00 02`), rules ROM `0x4A6D0` (file `0x22C56`); loop ROM `0xE9DB6`–`0xE9E48` | Two rules `{ID 0x80000000, mask 0xC0000000}`, `{ID 0x00000000, mask 0xC0000000}` (mask OR `0xC0000000` at file `0xC238A`–`0xC2396`). Only IDE/RTR bits compared: every standard and extended data frame enters RX FIFO 0; no hardware DLC check |
| RX FIFO read | ROM `0xE992E` (file `0xC1EB4`) | Standard ID masked to 11 bits; extended ID tagged with bit 31; DLC > 8 discarded |
| Pre-dispatch hook | ROM `0x8EB52` (file `0x670D8`) | Standard IDs: `145` → `FUN_0005dbc8`, return 1; `680` → own lookup with ID from table ROM `0x32CE4 + 4·n` when `DAT_febd1ad1` = 1–5, return 0; others return 1. Extended: payload `02 27 {01,03,05}` on `10DBFEF1`–`F5` / `14DA80F1`–`F5` sets `DAT_febd1ad1` = tester index 1–5 |
| Lookup / dispatch | ROM `0xEA9AE` / `0xEA93E` (file `0xC2F34` / `0xC2EC4`) | Linear scan from index `0x012A`; exact ID compare, or inclusive range for mask bits `0x60000000`; no match → no callback; dispatch requires DLC ≥ entry byte 10 & `0x7F`; callback table file `0x22E66` |
| Callers of lookup | file `0xC1F56`, `0x671AC` | No other caller |

A Ghidra string search did not locate the code that builds the `54E`/`54F` trailer, or any
MAC/freshness handling, in FW181 (no byte search).

### Signal-descriptor table decode

The FW181 VHAL signal-descriptor table holds 1,765 records. Each record gives a name, a type, a
Motorola start bit, a width, a scale and limits. An emulator frame readback maps 152 frame IDs to
signal names. Together they name at least one signal on 125 of the 277 slot-3 IDs. This evidence is
firmware-static and emulator-readback. It is not in-vehicle-observed, and it does not confirm the
on-wire layout of an ID that no capture decodes.

For the descriptor layout and per-signal fields, see [§Verified A11 signal translations](#verified-a11-signal-translations).
These are the FW181 gear-related descriptors (base file `0x2812A`):

| Signal | PDU (CAN ID) | Width | LSB bit | Field |
|---|---|---:|---:|---|
| `0xDCB` | `0x10D` (`40B`) | 3 | 37 | b4 bits 5–7 |
| `0xDC8` | `0x10D` (`40B`) | 2 | 35 | b4 bits 3–4 |
| `0xCAC` | `0x31` (`264`) | 1 | 30 | b3 bit 6 |
| `0xCAD` | `0x31` (`264`) | 4 | 31 | b2 bits 2–0 + b3 bit 7 |
| `0xDDA` | `0x10F` (`229`) | 15 | 41 | b5 bit 1 … b4 bit 7 |

### Exact standard-ID slot-3 inventory

`ID:DLC` (hex ID, decimal DLC) of the 277 slot-3 entries; these are identical in FW175 and FW181.
These are configured receive entries, not decoded meanings.

```text
016:8 023:8 028:8 029:8 02A:8 02B:8 02C:6 02D:8 032:8 037:6 08C:6 0B5:8 202:6 204:6 20D:6 227:6
229:7 22A:7 23B:5 24F:5 25E:8 25F:8 260:8 261:8 262:6 263:8 264:8 269:8 26A:8 26B:8 26C:8 26D:6
284:6 404:6 405:6 407:7 40B:5 40C:8 414:6 416:6 41C:5 41E:7 423:6 425:6 429:7 42A:8 430:7 432:7
433:8 434:7 436:6 43B:5 442:8 44D:5 452:6 453:8 454:7 455:7 456:8 457:8 458:8 459:8 45A:8 45B:8
45C:7 45D:7 45E:7 45F:7 460:7 461:7 462:7 463:7 464:7 465:6 466:7 467:7 468:7 469:7 46B:7 46C:7
46D:7 46E:7 46F:7 470:7 471:7 472:7 473:7 474:7 475:7 476:7 477:7 478:7 479:7 47A:7 47B:7 47C:7
47D:7 47E:7 47F:7 481:7 482:7 483:7 484:7 485:7 486:7 487:7 488:7 489:7 48A:8 48B:7 48C:7 48D:7
48E:7 48F:7 490:8 491:8 492:8 493:8 494:8 495:8 496:8 497:8 498:8 499:8 49A:8 49B:8 49C:8 49D:8
49E:8 49F:8 4A0:8 4A1:8 4A2:8 4A3:8 4A4:8 4A5:8 4A6:8 4A7:8 4A8:8 4A9:8 4AA:6 4AB:8 4AC:8 4AD:6
4AE:8 4AF:8 4B0:8 4B1:8 4B2:8 4B3:8 4B4:8 4B5:8 4B6:8 4B7:8 4B8:8 4B9:8 4BA:8 4BB:8 4BC:8 4BD:6
4BE:8 4BF:8 4C0:8 4C1:8 4C2:8 4C3:8 4C4:8 4C5:8 4C6:8 4C7:8 4C8:8 4C9:8 4CA:8 4CB:8 4CC:8 4CD:6
4CE:6 4CF:8 4D0:8 4D1:8 4D2:8 4D3:8 4D4:8 4D5:8 4D6:8 4D7:8 4D8:8 4D9:8 4DA:8 4DB:8 4DC:8 4DD:8
4DE:8 4DF:8 4E0:8 4E1:8 4E2:8 4E3:6 4EE:7 506:7 507:7 509:8 50C:7 50D:7 512:8 514:6 515:6 517:8
518:7 51B:7 51C:8 51D:6 51E:6 51F:8 520:8 521:6 523:7 524:6 526:8 527:6 528:8 529:6 52A:7 52B:7
52C:6 52E:7 52F:6 532:7 533:7 534:8 535:8 537:8 538:6 53A:6 53B:8 53C:6 53D:7 53E:7 53F:6 540:6
541:6 544:7 545:7 546:8 55E:8 55F:6 560:6 561:8 562:6 563:7 564:6 56A:8 56B:6 56D:7 573:7 578:6
579:6 57E:7 57F:7 580:7 583:7 584:7 586:6 588:7 589:6 591:6 592:6 593:6 594:7 597:5 5A1:6 5A9:8
5BA:8 5BE:8 5C3:8 5C9:6 5CE:8
```

## The 32 harness IDs

These are IDs that the bench harness transmits (bench capture `can5-harness-only.jsonl`, not retained;
see [§Unverified](#unverified)). Route = the FW181 lookup result. Vehicle = presence and the median
period (TSV, F2+F3).

| ID | DLC | FW181 route | Vehicle period ms | Vehicle class (TSV) |
|---|---:|---|---:|---|
| 016 | 8 | slot 3 | 13 | authenticated format |
| 01E | 7 | none | 12 | authenticated format |
| 023 | 8 | slot 3 | 10 | authenticated format; steering angle |
| 028 | 8 | slot 3 | 10 | — |
| 02B | 8 | slot 3 | 10 | — |
| 02C | 6 | slot 3 | 20 | — |
| 037 | 6 | slot 3 | 12 | — |
| 08C | 6 | slot 3 | 30 | — |
| 0AA | 8 | none | absent | — |
| 0B5 | 8 | slot 3 | 50 | — |
| 0C1 | 8 | none | absent | — |
| 0C9 | 8 | none | absent | — |
| 0F1 | 6 | none | absent | — |
| 145 | 8 | slot 1 | 250 | NM format |
| 18E | 8 | slot 1 | absent | — |
| 1C6 | 8 | slot 1 | absent | — |
| 1E5 | 8 | slot 1 | absent | — |
| 1F1 | 8 | slot 1 | absent | — |
| 1F5 | 8 | slot 1 | absent | — |
| 204 | 6 | slot 3 | 250 | authenticated format |
| 20D | 6 | slot 3 | 240 | authenticated format |
| 22A | 7 | slot 3 | 250 | authenticated format; vehicle speed |
| 26F | 5 | none | 100 | authenticated format |
| 435 | 5 | none | 100 | authenticated format |
| 457 | 8 | slot 3 | 1001 | — |
| 458 | 8 | slot 3 | 1001 | — |
| 4B6 | 8 | slot 3 | 1000 | — |
| 50F | 8 | none | 1000 | — |
| 521 | 6 | slot 3 | absent | — |
| 523 | 7 | slot 3 | 1000 | — |
| 529 | 6 | slot 3 | 1000 | — |
| 551 | 8 | none | 1000 | counter + checksum (variant) |

## The 40 radio IDs

These are the radio-transmitted IDs. All 40 are FW175/FW181 TX-table entries, and they occur in F1–F3 with the
TX-table DLC. Period = the TSV median (F2+F3). Records = F1/F2/F3.

| ID | DLC | Period ms | Records F1/F2/F3 | Payload finding (F1–F3) |
|---|---:|---:|---|---|
| 180 | 8 | 1000 | 2120/746/4054 | NM format (b0 = `80`, b1 = `40`) |
| 267 | 8 | 250 | 8771/3278/1349 | — |
| 424 | 6 | 1000 | 2114/746/280 | — |
| 427 | 6 | 1000 | 2073/739/274 | constant |
| 4E4 | 4 | 985 | 2102/753/452 | constant |
| 4E6 | 8 | 1000 | 2073/739/274 | constant |
| 4E9 | 8 | 1000 | 2073/739/274 | constant |
| 4EA | 6 | 1000 | 2111/768/286 | constant |
| 4ED | 8 | 1000 | 2131/782/289 | — |
| 4EE | 7 | 1000 | 2173/830/1175 | — |
| 4EF | 6 | 1000 | 2073/739/274 | — |
| 4F0 | 8 | 1000 | 2073/787/274 | — |
| 4F1 | 8 | 1000 | 2133/791/293 | — |
| 4F2 | 8 | 1000 | 2111/768/286 | constant |
| 4F3 | 4 | — | 1/2/1 | constant |
| 4F4 | 8 | 1000 | 2111/768/286 | constant |
| 4F5 | 8 | 1000 | 2111/772/286 | — |
| 4F6 | 8 | 1000 | 2076/741/276 | — |
| 4F7 | 8 | 1000 | 2074/741/276 | — |
| 4F8 | 6 | 1000 | 2073/739/274 | constant |
| 4F9 | 6 | 1000 | 2111/768/286 | — |
| 4FA | 6 | 1000 | 2111/768/286 | — |
| 4FB | 8 | 1000 | 2072/741/274 | — |
| 4FC | 8 | 1000 | 2065/744/274 | not the counter + checksum format (0 of 3,083 frames) |
| 4FD | 8 | 1000 | 3313/1185/277 | — |
| 4FE | 8 | 1000 | 2122/772/290 | — |
| 4FF | 8 | 1000 | 2110/768/286 | constant |
| 500 | 6 | 1000 | 2110/768/286 | constant |
| 501 | 8 | 1000 | 2072/739/274 | constant |
| 502 | 8 | 1000 | 2072/739/274 | constant |
| 503 | 8 | 1000 | 2072/739/274 | constant |
| 504 | 8 | 1000 | 2132/777/295 | — |
| 505 | 6 | 1000 | 2141/799/317 | constant |
| 54C | 6 | 1000 | 2072/739/274 | constant |
| 54E | 8 | 1000 | 2084/746/273 | counter + 14-bit checksum (b6–b7) |
| 54F | 8 | 1000 | 2174/820/273 | counter + 14-bit checksum (b6–b7) |
| 576 | 6 | 1000 | 2072/739/274 | constant |
| 587 | 8 | 1000 | 2072/739/274 | constant |
| 58B | 6 | 1000 | 2072/739/274 | constant |
| 59B | 6 | 1000 | 2072/739/274 | constant |

"constant" means one payload across F1–F3. "—" means the payload varies and its meaning is undecoded.

## Published candidates (external DBC comparison)

Global A powertrain DBC [A] entries for `0C9`, `0F1`, `1E5`, `1F1`, `1F5` match the bench
harness ID and DLC. None of these five IDs occurs in F1–F3. `1E5`, `1F1`, `1F5` reach only the
FW181 slot-1 range entry, and `0C9`, `0F1` have no RX entry. On the vehicle segment, `229`/`22A`, `023`, and `284`
carry the speed, steering angle, and power mode. `264` b3 bit 6
(FW181 signal `0xCAC`) is 0 in all 14,069 vehicle frames. `370` (power-mode field in [S2]) does
not occur in F1–F3.

## Open conflicts

- `0x1F1`: external Global A enum (Off/Accessory/Run/Crank) vs no FW181 slot-3 route and
  absence from F1–F3.
- Proof on the wire that CAN `0x45` and the Ethernet addresses with the firmware labels `CGM_ETH` and `CGM Host Processor` are all K56: [`vehicle_network.md`](vehicle_network.md#open-items) item 3.

## Related
- [`vehicle_network.md`](vehicle_network.md) — topology, ECU census, diagnostic addressing.
- [`can_bench_experiments.md`](can_bench_experiments.md) — bench trial records.
- [`../hardware/bench/current_bench.md`](../hardware/bench/current_bench.md), [`../hardware/bench/bench_setup.md`](../hardware/bench/bench_setup.md) — bench wiring and adapter parameters.
- [`ota_update_stack.md`](ota_update_stack.md) — OTA/USB-update frame use (`284`/`526`/`529`/`4DA`).
- [`security.md`](security.md) — ProtoKey validator trace.
- [`ethernet_networking.md`](ethernet_networking.md) — VIP MCU CAN↔IPC bridge.

[A]: https://github.com/commaai/opendbc/blob/27fa1c5d8eed3238a0a78c52ff5abb6cdc807bd2/opendbc/dbc/generator/gm/gm_global_a_powertrain.dbc
[S1]: https://surrealdev.com/rooting-the-cadillac-part-1-lay-of-the-land/
[S2]: https://surrealdev.com/rooting-the-cadillac-part-2-secoc/
[SA]: https://github.com/MMmichaelMM/Python886961/blob/d603ac410c/Lect%204/can_log_short.csv
[SE]: https://github.com/cyh0000008/Agent_Longitudinal/blob/master/docs/root_cause_real_bus_signal_inventory.md
[CT6O]: https://github.com/commaai/opendbc/blob/7ee5b97b6e8b6d456c2c257bf55ec481d99de42c/opendbc/dbc/cadillac_ct6_object.dbc
[OD]: https://github.com/commaai/opendbc/blob/7ee5b97b6e8b6d456c2c257bf55ec481d99de42c/opendbc/dbc/opel_omega_2001.dbc
[GMW]: https://github.com/crxguy52/pyCANdash/blob/404ff81cdb/dbc/gmw8762_v3.dbc

## Ranges kept only in the archive

CAN ranges not reproduced in the current docs, kept in
[archive/can_network_original.md](archive/can_network_original.md):

- L476-514: four-ID startup recipe.
- L1046-1091: activation-request hold results.

## Complete RX catalog — every CAN ID VIP_APP is configured to receive

The FW181 RX table has 299 entries: 282 exact standard IDs, 16 exact extended IDs, and 1 standard-ID
range. For the datetime frame descriptor comparison, see [`../research/datetime/Y181_vip_can_datetime_decode.txt`](../research/datetime/Y181_vip_can_datetime_decode.txt).

### Dispatch breakdown (299 entries, by callback slot)

| Slot | Count | Entries |
|---|---:|---|
| 1 | 1 | Range `100`–`1FF`, DLC ≥ 8; vehicle members `145 160 180 197` |
| 2 | 20 | `680`, `3FA`, `3F2`, `3F1` + extended `14DAF645`, `14DA80F1`–`F5`, `10EBFEF1`–`F5`, `10DBFEF1`–`F5` (all DLC 8) |
| 3 | 277 | [§Exact standard-ID slot-3 inventory](#exact-standard-id-slot-3-inventory) |
| 4 | 1 | `613` (DLC 8) |

### Known-meaning rows

These are slot-3 IDs with a firmware-descriptor field, a VHAL signal name, or a log-verified decode.

| CAN ID | DLC | Field / meaning | Evidence |
|---|---:|---|---|
| `457`, `458` | 8 | ProtoKey seed bytes (b0–b7) | FW175 `[PROTOKEY]` strings; bench mapping: [§Unverified](#unverified) |
| `560` | 6 | VIN character 1 (`VehIdNmDig1`) | FRAMEMAP:135; F1–F3 |
| `45A` | 8 | VIN characters 2–9 (`VehIdNmDig2_9`) | FRAMEMAP:34; F1–F3 |
| `459` | 8 | VIN characters 10–17 (`VehIdNmDig10_17`) | FRAMEMAP:33; F1–F3 |
| `529` | 6 | b1 bit 1 IPC HMI Ready; b0 bits 5–7 IPC Animation Status | FW175 descriptors `134`, `133`; log strings |
| `53B` | 8 | b7 bit 3 Infotainment Activation Request | FW175 descriptor `84B`; log string |
| `4BE` | 8 | b7 bit 3 Key/ID Device Present; b6 bits 6–7 Valet mode response | FW175 descriptors `D93`, `DE0`; log strings |
| `4DA` | 8 | b7 bit 0 driver door; b6 bits 3–5 folding top state | FW175 descriptors `660`, `14A`; log string / event table |
| `4DB`, `4D9`, `4D8` | 8 | door-selector signals `14C` (bit 56), `8B7` (bit 59), `B05` (bit 6) | FW175 descriptors; positions not assigned |
| `526` | 8 | b5 bits 7–2: signals `C72`–`C77` | FW175 descriptors |
| `284` | 6 | b4 bits 3–5 `SPMP_SysPwrModeAuth`; authenticated format (companion `20A`) | FRAMEMAP:19; F1–F3 |
| `20D` | 6 | authenticated format (companion `20E`) | F1–F3 |
| `023` | 8 | steering wheel angle, signed, 1/16° | [§In-vehicle decoded fields](#in-vehicle-decoded-fields) |
| `229`, `22A` | 7 | vehicle speed, 1/64 km/h | [§In-vehicle decoded fields](#in-vehicle-decoded-fields) |
| `40C` | 8 | `VODVP_VehOdoDispValAuth` | FRAMEMAP:27 |
| `40B` | 5 | b4 bits 5–7 gear value (`0xDCB`); b4 bits 3–4 counter (`0xDC8`) | FW181 descriptors; F1–F3 |
| `264` | 8 | b3 bit 6 validity (`0xCAC`); b2 bits 2–0 + b3 bit 7 value (`0xCAD`) | FW181 descriptors |
| `204` | 6 | authenticated format (companion `208`) | F1–F3 |

Other slot-3 IDs are configured, with no field evidence. 200 of 277 occur in F1–F3.

### PRNDL/gear receive path

FW181 descriptors: `0xDCB` (`40B` b4 bits 5–7, 3-bit, ComIPdu handle `0x10D`), `0xCAC` (`264`
b3 bit 6), and `0xCAD` (`264` b2 bits 2–0 + b3 bit 7, 4-bit, handle `0x31`). See
[§Signal-descriptor table decode](#signal-descriptor-table-decode). `40B` b0–b3 are the
authenticated-format prefix (companion `705`). For the vehicle raw-value candidate mapping, see
[§In-vehicle signal candidates](#in-vehicle-signal-candidates). `1F5` has no slot-3 entry.

AAOS consumes gear through VHAL `GEAR_SELECTION` propId `0x11400400`. 2 clients register it. Its
Supported-gears list includes `1`/`2`/`4`/`8` (`VehicleGear` NEUTRAL=1, REVERSE=2, PARK=4, DRIVE=8)
(`GM_research/.../analysis/adb/Y181/gm_enum_20260407_222927/raw/car_service.txt:15,362`). Which raw
CAN value maps to which gear letter is unverified (see [## Unverified](#unverified)).

## Complete TX catalog — every CAN ID VIP_APP is configured to transmit

The TX table has 58 entries (FW175 file `0x23D06`, FW181 file `0x23D1E`):

| Group | Entries |
|---|---|
| Standard, observed in F1–F3 | The 40 IDs of [§The 40 radio IDs](#the-40-radio-ids) |
| Standard, not observed in F1–F3 | `228` (DLC 6), `614`, `3F0`, `3F3`, `3FB` (DLC 8) |
| Extended (DLC 8) | `14DCF180`–`14DCF580`, `14DAFC80`, `14DAF180`–`14DAF580`, `14DA45F6`, `10DBFEF6` |

Diagnostic addressing: `14DA{target}{source}`, radio `0x80`, tester `F1`–`F5`. In F1–F3 the
radio transmits `14DAF180`/`F380`/`F580` and `14DA45F6`. `14DCF180`–`F580`, `14DAFC80`, and
`10DBFEF6` do not occur.

## Unverified

- Bench harness capture statistics (B/H capture `can5.jsonl` / `can5-harness-only.jsonl`: 265,214 frames, 72 IDs, 39 status records; first 60 s 8,578 frames, 57 static + 15 changing IDs; 320.2 ms harness cycle; per-ID B/H line numbers; 74-frame `0x145` startup burst; 23.166931 s gap; `0x458` tail at ~3,814 frames/s; cyclic order) — needs: retained raw B/H captures (not found on any evidence root).
- `radio-only-rx.can.jsonl` confirms all 40 radio IDs with harness MCU disconnected — needs: retained capture.
- Bench radio-ID first-minute U counts / changing bytes, `0x4FA` 623 values in 638 occurrences, startup transition times (`4ED/4F1` 8.554 s, `267/504` 8.622 s, `4F6/4F7` 30.57–30.67 s, `4EF` 40.081645 s), `4E4`/`4F3` one-shot on bench — needs: retained B capture.
- Access-transition bit changes on `4ED`/`4F1`/`504` (6/6, 5/6, 4/6 successful windows vs 0/4 negative) — needs: retained probe captures + UART logs.
- `457`/`458` b0–b7 equal RH850 cached Seed 1/Seed 2 in 9/9 cache events — needs: retained bench CAN + UART log.
- `529` b1 bit 1 controls IPC HMI Ready; omission → no HmiInit, startup-fault timeout +16.231 s; late restore → HMI Ready at +31.5 ms — needs: retained bench CAN + UART log.
- `20D` omission: HmiInit +7.909 s, Propulsion +21.222 s, no startup fault — needs: retained bench log.
- `20D` b5 bit 7 = remote-programming-active input; T1 programming response `7F 10 22` → `50 02` — needs: retained bench CAN + T1 capture.
- `284` b4 bits 3–5 raw 0 = Off, 1 = Accessory, 2 = Run, 4 = Propulsion (UART `SystemState=`, DID `F085` readback); raw 3 meaning — needs: retained bench CAN + UART log; raw 3 ground truth. The manual lists a fifth mode, Start (`GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf` PDF p.1012, Power Mode Description and Operation). The raw value for Start is not known.
- `529` b1 bit 7: 1 → On/internal mode 2, 0 → Off/internal mode 0 — needs: retained bench log.
- `529` b0 bits 5–7: 0 = not ready, 1 = complete, 2–7 = ready/incomplete — needs: retained bench log.
- `53B` b7 bit 3 = 1 advances Sleep → AnimationInit — needs: retained bench log.
- `4BE` b6 bits 6–7 values 1/2/3 handled as one class and forwarded as IPC message `0x59` — needs: FW175/FW181 disassembly pointer.
- `4DA` b6 bits 3–5 collapsed to boolean (`value == 1`) on reception — needs: FW disassembly pointer.
- `4DA` b7 bit 0 open after PowerModeOff → display off, HmiInactive, Sleep, SoC off — needs: retained bench log.
- `4DA` door signal read at FW175 file `0x5032C`, reaches `0x6F48C` selector 0 — needs: disassembly at those offsets.
- `526` b5 bit 7 mute-hold: SWC reset request after 9.998 s, SoC shutdown, VIP software reset — needs: retained bench log.
- `526` b5 bit 3 volume down, b5 bit 2 volume up (15→14→15) — needs: retained bench log.
- `526` b5 bit 4 (C75) → `evResetLocalInfotainmentTimer` per frame, AAOS `KEYCODE_VOICE_ASSIST` via VHAL property `289475120` value 1002 — needs: retained UART + logcat capture.
- Guard signals `DC9`/`DD8` referenced by the C72 timer branch — needs: disassembly pointer.
- `145` original frame wakes SoC/T1; periodic `145` alone did not sustain Propulsion beyond 62.31 s — needs: retained bench log.
- `529` alone sustained initialized Propulsion for 95 s; minimum home-screen ID set `145 529 457 458` — needs: retained bench log.
- Gear decode chain `FUN_0008c6d4` ← `0x4da62` ← `FUN_0004d7dc`, remap raw0→2, raw1→3, raw2→0, raw3→1, raw4→4 — needs: Ghidra/radare2 pointer in a named image.
- Bench `40B`+`264` injection decoded by firmware (2026-11-26); raw-CAN-value→`VehicleGear`-letter mapping (propId `0x11400400` registration and Supported-gears bitmask are evidenced in `car_service.txt`) — needs: retained bench log tying a raw value to an observed AAOS gear state.
- Gear status egress as internal channel-4 record type `0x0C`/sub-id `0x05` built by `FUN_0005c30e` — needs: disassembly pointer.
- `14DA80F1`–`F5` ↔ `14DAF180`–`F580` uniform pairing via `FUN_0006708a`/`FUN_00067168`; `14DAFC80` functional-response substitute — needs: function addresses in a named image.
- `613`/`614` XCP-style debug interface; slot 4 = measurement service — needs: FW pointer.
- COM tables describe 3,616 fields (1,737 individual, 1,879 grouped) — needs: table pointer and count script.
- Received-signal fate (`4D8`/`49B`/`561`/`492`/`4D4` decoded but unread; no UDS `ReadMemoryByAddress`) — needs: FW pointer.
- `0B5` four 11-bit wheel-distance fields (`FWDECP_LFAuth`/`RFAuth`, `RWDECP_LRAuth`/`RRAuth`), r = 0.972–0.996 vs speed — needs: field bit positions and recomputation; names not found in FRAMEMAP.
- `26C` b3 VHAL name `GPSV_PPSCalcdSpd` — needs: FRAMEMAP/ARXML pointer.
- `4AE` b7, `4AB` b0–b1, `4AC` b0, `54F` b2 HVAC-related — needs: recomputation against UART HVAC bursts.
- `515` b1 bit 5, `4B6` b5 bit 4 brake/deceleration — needs: recomputation.
- `435` b4 bit 7, `2AC` b0 bit 4 power-mode-on bits — needs: recomputation against `284`.
- `4A9` time sync decode — needs: pointer into [`can_datetime_and_clock.md`](can_datetime_and_clock.md) evidence.
- `0x1F1` bench Off/Accessory trials had no shutdown effect — needs: retained bench log.
- `14DA80F2` → `14DAF280` diagnostic responses observed live — needs: retained capture.
