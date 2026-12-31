# GM Info 3.7 CAN activity dictionary

This dictionary lists the CAN frames on the GM Info 3.7 radio bus. The vehicle is a 2024 Chevrolet Silverado 2500 HD LTZ with the gasoline L8T engine. The bus uses the GM "Global B" architecture. Each row gives one frame an identifier, a direction, a period, a byte map, a function, an evidence tag, and a sender where the sender is known. The owner captured the data on an owned vehicle. The owner also read the firmware of owned modules.

## Method and evidence

This dictionary rests on three authorities.

1. The measured captures. The owner recorded three captures from one session.
2. The firmware. The firmware holds the `gm_vhal` signal table and the FW181 COM descriptors.
3. The repo. The file `platform/can_network.md` records the frame classes and the known-meaning rows.

Each row and each claim carries one evidence tag.

- `[C]` confirmed. The firmware names the signal, and a capture corroborates it. A repo-confirmed frame class also earns `[C]`.
- `[S]` firmware-named. The firmware names the signal. No capture corroborates it live.
- `[I]` inferred. The row states a candidate and names the basis.
- `[U]` unresolved. No firmware source, repo source, or public source identifies it.

One rule governs an analog signal. A live analog signal must sit in a dynamic byte. The byte map shows which bytes change. A named analog signal in a static byte stays `[S]`, not `[C]`.

The three captures are:

- Capture 1 runs about 53 minutes. It holds no per-record timestamp.
- Capture 2 covers 11.58 km. It holds a wall-clock timestamp on each record.
- Capture 3 is mostly a parked programming session. It covers 0.08 km.

## Coverage summary

The dictionary holds 328 identifiers. The table below gives the count per tag.

| Tag | Meaning | Count |
|---|---|---:|
| `[C]` | confirmed | 150 |
| `[S]` | firmware-named | 71 |
| `[I]` | inferred | 4 |
| `[U]` | unresolved | 103 |
| Total | | 328 |

The firmware grounds 221 of the 328 identifiers. These are the `[C]` rows and the `[S]` rows together.

## How to read the master table

The columns are:

- **id**: the 11-bit CAN identifier.
- **dir**: where the frame appears. `D` means the direct CAN tap. `R` means a radio receive log. `D+R+R` means the tap and both radio logs.
- **dlc**: the data length in bytes.
- **period (ms)**: the mean interval between frames. The mean includes bus-idle gaps, so the median is often shorter.
- **byte map**: one letter per byte, byte 0 first. `S` means static. `L` means low-cardinality. `D` means dynamic.
- **function**: a short description of the frame.
- **evidence**: the tag for the row.
- **sender**: the source module where the sender is known.

## Master table

The table lists all 328 identifiers, sorted by id.

| id | dir | dlc | period (ms) | byte map | function | evidence | sender |
|---|---|---|---|---|---|---|---|
| `0x016` | D+R+R | 8 | 20 | `DDDDDDDL` | Authenticated frame; application function unresolved | `[U]` | — |
| `0x01E` | D+R+R | 7 | 20 | `DDDDDDL` | Candidate transmission output speed | `[I]` | — |
| `0x023` | D+R+R | 8 | 16 | `DDDDDDLD` | Steering wheel angle `SWIP_StrgWhlAngAuth` | `[C]` | — |
| `0x028` | D+R+R | 8 | 16 | `SLLLSSSS` | Unnamed chassis fields; function unresolved | `[U]` | — |
| `0x029` | D+R+R | 8 | 15 | `LDDLDDDD` | Long/lat acceleration and yaw rate | `[C]` | — |
| `0x02A` | D+R+R | 8 | 16 | `DDDDDDDD` | Candidate four wheel speeds | `[I]` | — |
| `0x02B` | D+R+R | 8 | 16 | `DDLDLSSS` | Engine speed state `ESP_EngSpdStAuth` | `[S]` | — |
| `0x02C` | D+R+R | 6 | 31 | `DDLSSS` | Unnamed powertrain fields; function unresolved | `[U]` | — |
| `0x02D` | D+R+R | 8 | 1540 | `LSLSSSLS` | Unnamed bit flags; function unresolved | `[U]` | — |
| `0x037` | D+R+R | 6 | 20 | `DDDSSS` | Unnamed field; function unresolved | `[U]` | — |
| `0x08C` | D+R+R | 6 | 47 | `LDLSSS` | Unnamed field; function unresolved | `[U]` | — |
| `0x0B5` | D+R+R | 8 | 78 | `DDDDDDLL` | Wheel edge counters `WHEEL_TICK` | `[C]` | — |
| `0x0B9` | D+R+R | 8 | 1563 | `SSSSSSLL` | Counter plus checksum; function unresolved | `[U]` | — |
| `0x0BA` | D+R+R | 8 | 1563 | `SSSSSSLL` | Counter plus checksum; function unresolved | `[U]` | — |
| `0x145` | D+R+R | 8 | 272 | `SSDLSSSL` | Network-management frame; node `0x45` | `[C]` | SDGM `0x45` |
| `0x160` | D+R+R | 8 | 5885 | `SSSSSSSS` | Network-management frame; node `0x60` | `[C]` | IPC `0x60` |
| `0x180` | D+R+R | 8 | 1559 | `SSLSSSSS` | Network-management frame; radio `0x80` | `[C]` | Radio `0x80` |
| `0x197` | D+R+R | 8 | 3135 | `SSLSSSSL` | Network-management frame; node `0x97` | `[C]` | CIM `0x97` |
| `0x204` | D+R+R | 6 | 358 | `DDDDLL` | Start-stop ignition switch; `RIP_StrtStopIgnSwPrssdAuth` | `[S]` | — |
| `0x208` | D+R+R | 8 | 4841 | `DDSSSSSS` | Companion counter for `0x204` | `[C]` | — |
| `0x209` | D+R+R | 4 | 392 | `SSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x20A` | D+R+R | 8 | 1340 | `DDSSSSSS` | Companion counter for `0x284` | `[C]` | — |
| `0x20D` | D+R+R | 6 | 351 | `DDDDLL` | Remote program active `BSPMP_RmtProgmActvAuth` | `[C]` | — |
| `0x20E` | D+R+R | 8 | 5030 | `DDSSSSSS` | Companion counter for `0x20D` | `[C]` | — |
| `0x227` | D+R+R | 6 | 392 | `DDDDLL` | Engine running and propulsion active | `[C]` | — |
| `0x229` | D+R+R | 7 | 157 | `DDDDDDL` | Vehicle speed `VSADP_VehSpdAvgDrvnAuth` | `[C]` | — |
| `0x22A` | D+R+R | 7 | 392 | `DDDDDDL` | Vehicle speed, second frame | `[C]` | — |
| `0x236` | D+R+R | 8 | 5461 | `DDSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x23B` | D+R+R | 5 | 157 | `DDDDL` | Authenticated frame; payload unresolved | `[U]` | — |
| `0x23C` | D+R+R | 8 | 2346 | `DDSSSSSS` | Companion counter for `0x23B` | `[C]` | — |
| `0x25D` | D+R+R | 6 | 392 | `DDDDSL` | Authenticated frame; payload unresolved | `[U]` | — |
| `0x25E` | D+R+R | 8 | 157 | `SSSSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x25F` | D+R+R | 8 | 157 | `DDDLSLSS` | Fuel injector rolling count `FlInjRlCt` | `[C]` | — |
| `0x260` | D+R+R | 8 | 157 | `SLDLLDSL` | Wheel rotational direction status | `[C]` | — |
| `0x261` | D+R+R | 8 | 89 | `DDDDSSLD` | ABS active flag `BSIS2P_ABSAtvAuth` | `[S]` | — |
| `0x262` | D+R+R | 6 | 157 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x263` | D+R+R | 8 | 392 | `SDLLSSSS` | Unnamed fields; function unresolved | `[U]` | — |
| `0x264` | D+R+R | 8 | 344 | `DDDLLDLS` | Shift lever and current gear | `[C]` | — |
| `0x265` | D+R+R | 6 | 157 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x267` | D+R+R | 8 | 354 | `DDDDDDSS` | Display brightness `InfoDispBrightnessLvl` | `[S]` | — |
| `0x269` | D+R+R | 8 | 157 | `SLLLDLLS` | GPS quality `GPS_QUALITY` | `[C]` | — |
| `0x26A` | D+R+R | 8 | 157 | `LDDDLDDD` | GPS position `GPS_POSITION` | `[C]` | — |
| `0x26B` | D+R+R | 8 | 157 | `LDDLLLSS` | GPS time `GPS_TIME` | `[C]` | — |
| `0x26C` | D+R+R | 8 | 157 | `LDDDDDLS` | GPS velocity `GPS_VELOCITY` | `[C]` | — |
| `0x26D` | D+R+R | 6 | 157 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x26F` | D+R+R | 5 | 157 | `DDDDL` | Authenticated frame; payload unresolved | `[U]` | — |
| `0x284` | D+R+R | 6 | 358 | `DDDDDL` | System power mode `SPMP_SysPwrModeAuth` | `[C]` | — |
| `0x2A8` | D+R+R | 8 | 157 | `DDDDDDDD` | Unnamed frame; function unresolved | `[U]` | — |
| `0x2A9` | D+R+R | 8 | 157 | `LLDDLDDD` | Unnamed frame; function unresolved | `[U]` | — |
| `0x2AA` | D+R+R | 8 | 157 | `LLDDLDDD` | Unnamed frame; function unresolved | `[U]` | — |
| `0x2AB` | D+R+R | 8 | 157 | `DDLLSSSS` | Unnamed frame; function unresolved | `[U]` | — |
| `0x2AC` | D+R+R | 5 | 157 | `LSSSS` | Unnamed frame; power-mode bit candidate | `[U]` | — |
| `0x404` | D+R+R | 6 | 146 | `DDDDLL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x407` | D+R+R | 7 | 1561 | `DDDDLLD` | Front tire pressures `FTPP_TirePrs*Auth` | `[C]` | — |
| `0x40B` | D+R+R | 5 | 1565 | `DDDDL` | Gear value plus rolling counter | `[C]` | — |
| `0x40C` | D+R+R | 8 | 1564 | `DDDDSSDD` | Odometer `VODVP_VehOdoDispValAuth` | `[C]` | — |
| `0x40D` | D+R+R | 5 | 1559 | `DDDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x40E` | D+R+R | 8 | 2192 | `DDSSSSSS` | Companion counter for `0x404` | `[C]` | — |
| `0x412` | D+R+R | 8 | 4704 | `DLSSSSSS` | Companion counter for `0x40D` | `[C]` | — |
| `0x413` | D+R+R | 6 | 1569 | `LLSSSS` | Observed only; function unresolved | `[U]` | — |
| `0x414` | D+R+R | 6 | 1572 | `DDDDLL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x416` | D+R+R | 6 | 157 | `DDDDSL` | Trailer brake indicators; static, no trailer | `[S]` | — |
| `0x41B` | D+R+R | 8 | 2448 | `DDSSSSSS` | Companion counter for `0x416` | `[C]` | — |
| `0x41C` | D+R+R | 5 | 392 | `DDDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x420` | D+R+R | 8 | 5385 | `DDSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x424` | D+R+R | 6 | 1558 | `DLSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x425` | D+R+R | 6 | 1567 | `SSSSSS` | Transparent-hood setting `AutoTrnspHdActvnCstCurrSetVal` | `[C]` | — |
| `0x427` | D+R+R | 6 | 1573 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x42A` | D+R+R | 8 | 1569 | `SSSSSSSS` | Power-closure and seatbelt setting flags | `[C]` | — |
| `0x42B` | D+R+R | 5 | 393 | `DDDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x430` | D+R+R | 7 | 1459 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x432` | D+R+R | 7 | 1567 | `DDDDSSL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x433` | D+R+R | 8 | 1567 | `DDDDSSSS` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x434` | D+R+R | 7 | 1567 | `DDDDSLD` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x435` | D+R+R | 5 | 157 | `DDDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x436` | D+R+R | 6 | 1559 | `DDDDSL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x437` | D+R+R | 8 | 1567 | `DDDDSSDL` | Candidate distance accumulator | `[I]` | — |
| `0x438` | D+R+R | 8 | 2454 | `DDSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x439` | D+R+R | 8 | 4275 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x43B` | D+R+R | 5 | 392 | `DDDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x43D` | D+R+R | 8 | 5940 | `DDSSSSSS` | Companion counter for `0x43B` | `[C]` | — |
| `0x43F` | D+R+R | 8 | 784 | `SSSSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x440` | D+R+R | 8 | 784 | `SSSSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x442` | D+R+R | 8 | 1569 | `DDDDSSSL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x444` | D+R+R | 8 | 4536 | `DLSSSSSS` | Companion counter for `0x442` | `[C]` | — |
| `0x44D` | D+R+R | 5 | 1569 | `DDDDS` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x44E` | D+R+R | 5 | 1569 | `DDDDS` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x44F` | D+R+R | 8 | 1569 | `DDDDSSSS` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x450` | D+R+R | 8 | 19766 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x451` | D+R+R | 8 | 19766 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x452` | D+R+R | 6 | 1569 | `SSSSSS` | Leveling-system availability flags (static) | `[S]` | — |
| `0x453` | D+R+R | 8 | 1569 | `SSSSLSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x455` | D+R+R | 7 | 1454 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x456` | D+R+R | 8 | 1480 | `LLLLSSSS` | Chime and amplifier status (static) | `[S]` | — |
| `0x457` | D+R+R | 8 | 1564 | `LLLLLLLL` | Theft-deterrent seed bytes `ProtoKey` | `[C]` | — |
| `0x458` | D+R+R | 8 | 1564 | `LLLLLLLL` | Theft-deterrent seed bytes, second `ProtoKey` | `[C]` | — |
| `0x459` | D+R+R | 8 | 1429 | `SSSSSSSS` | VIN characters 10 to 17 | `[C]` | — |
| `0x45A` | D+R+R | 8 | 1479 | `SSSSSSSS` | VIN characters 2 to 9 | `[C]` | — |
| `0x45B` | D+R+R | 8 | 784 | `SSSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x45E` | D+R+R | 7 | 1461 | `SSSSLLS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x461` | D+R+R | 7 | 1401 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x463` | D+R+R | 7 | 1569 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x465` | D+R+R | 6 | 1569 | `LLSSSS` | Vehicle mass estimate `VehMassEst` | `[C]` | — |
| `0x467` | D+R+R | 7 | 1425 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x468` | D+R+R | 7 | 1433 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x46B` | D+R+R | 7 | 1430 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x46E` | D+R+R | 7 | 1459 | `SSSSLLS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x475` | D+R+R | 7 | 1452 | `SSSSLSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x47C` | D+R+R | 7 | 1461 | `LSLLLLL` | Dynamic frame; function unresolved | `[U]` | — |
| `0x47D` | D+R+R | 7 | 1523 | `SSSSLSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x481` | D+R+R | 7 | 1570 | `SSSSLSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x483` | D+R+R | 7 | 1453 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x48A` | D+R+R | 8 | 784 | `SSSSSSSS` | Elevated-idle availability flag (static) | `[S]` | — |
| `0x48B` | D+R+R | 7 | 1459 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x48D` | D+R+R | 7 | 1461 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x48E` | D+R+R | 7 | 1564 | `SSSSLLS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x48F` | D+R+R | 7 | 1409 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x491` | D+R+R | 8 | 1548 | `SSSSSSSS` | Trailer camera placement feedback (static) | `[S]` | — |
| `0x492` | D+R+R | 8 | 1548 | `LLSLLSSS` | Camera and trailer availability flags (static) | `[S]` | — |
| `0x493` | D+R+R | 8 | 1571 | `SSSSSSSS` | Fuel tank capacity `FuelTotCap` (static) | `[S]` | — |
| `0x494` | D+R+R | 8 | 1522 | `LLSSSSLS` | Reverse brake-event report (static) | `[S]` | — |
| `0x495` | D+R+R | 8 | 1572 | `SSSSSSSS` | Drive-mode personalization flags (static) | `[S]` | — |
| `0x496` | D+R+R | 8 | 1572 | `SSSSSSSS` | Custom-mode availability flags (static) | `[S]` | — |
| `0x497` | D+R+R | 8 | 1564 | `SSSSSSSS` | Comfort availability flags (static) | `[S]` | — |
| `0x498` | D+R+R | 8 | 1564 | `SSSSSSSS` | Lighting and wiper availability flags (static) | `[S]` | — |
| `0x499` | D+R+R | 8 | 1564 | `SSSSSSSS` | Customer availability flags (static) | `[S]` | — |
| `0x49A` | D+R+R | 8 | 1564 | `SSSSSSSS` | Customer availability flags (static) | `[S]` | — |
| `0x49B` | D+R+R | 8 | 1564 | `LSSSSSSS` | Customer availability flags (static) | `[S]` | — |
| `0x49C` | D+R+R | 8 | 1456 | `SSSSSSSS` | Walk-away-lock availability flags (static) | `[S]` | — |
| `0x49D` | D+R+R | 8 | 1564 | `SSSSSSSS` | Trailer tire right-rear (static) | `[S]` | — |
| `0x49E` | D+R+R | 8 | 1564 | `SSSSSSSS` | Trailer tire right-middle (static) | `[S]` | — |
| `0x49F` | D+R+R | 8 | 1564 | `SSSSSSSS` | Trailer tire right-front (static) | `[S]` | — |
| `0x4A0` | D+R+R | 8 | 1564 | `SSSSSSSS` | Trailer tire left-rear (static) | `[S]` | — |
| `0x4A1` | D+R+R | 8 | 1564 | `SSSSSSSS` | Trailer tire left-middle (static) | `[S]` | — |
| `0x4A2` | D+R+R | 8 | 1564 | `SSSSSSSS` | Trailer tire left-front (static) | `[S]` | — |
| `0x4A3` | D+R+R | 8 | 1564 | `SSSSLLLL` | Configured receive frame; function unresolved | `[U]` | — |
| `0x4A4` | D+R+R | 8 | 1569 | `SLSSSSSS` | Driver-assist availability flags | `[C]` | — |
| `0x4A5` | D+R+R | 8 | 1569 | `LLLLSSSL` | Driver-assist availability flags | `[C]` | — |
| `0x4A6` | D+R+R | 8 | 1565 | `SSSLLLLS` | Comfort and assist availability flags | `[C]` | — |
| `0x4A7` | D+R+R | 8 | 1426 | `SLLLSSDD` | Baro pressure, battery, oil temp | `[S]` | — |
| `0x4A8` | D+R+R | 8 | 1569 | `DDSSLLDL` | Outside air temperature `OATP_OtsAirTmpCrValAuth` | `[C]` | — |
| `0x4A9` | D+R+R | 8 | 1569 | `DDLSSLLL` | Time-sync message `TmSyncMsg` | `[C]` | — |
| `0x4AA` | D+R+R | 6 | 1569 | `DLSSSS` | Transmission oil temperature `TrnsOilTmp` | `[C]` | — |
| `0x4AB` | D+R+R | 8 | 1515 | `DDSLLSSS` | HVAC temperature setting levels | `[C]` | — |
| `0x4AC` | D+R+R | 8 | 1523 | `LLLLLSSS` | HVAC air distribution and blower | `[C]` | — |
| `0x4AD` | D+R+R | 6 | 1127 | `LLLLSS` | Lane-warning and turn indicators | `[C]` | — |
| `0x4AE` | D+R+R | 8 | 1455 | `SSSSSSSL` | HVAC user-interaction display request | `[C]` | — |
| `0x4AF` | D+R+R | 8 | 1569 | `SSSSSSSS` | Static payload; function unresolved | `[U]` | — |
| `0x4B0` | D+R+R | 8 | 1342 | `LLLSSSSS` | Park brake and seatbelt status | `[C]` | — |
| `0x4B1` | D+R+R | 8 | 1508 | `LLSSSSSS` | Low-cardinality bytes; function unresolved | `[U]` | — |
| `0x4B2` | D+R+R | 8 | 1572 | `SSLLSSSS` | Performance-mode menu type | `[C]` | — |
| `0x4B3` | D+R+R | 8 | 1447 | `DLSSLLLL` | ACC unavailable indication `ACCTmpUnvIndOn` | `[C]` | — |
| `0x4B4` | D+R+R | 8 | 1459 | `SSSSSSSS` | Lane-centering requests (static) | `[S]` | — |
| `0x4B5` | D+R+R | 8 | 1570 | `SSSSSSSS` | Static payload; function unresolved | `[U]` | — |
| `0x4B6` | D+R+R | 8 | 1180 | `DLLSSLSS` | Oil indicators; decel-flag candidate | `[S]` | — |
| `0x4B7` | D+R+R | 8 | 1569 | `SSSSSLSS` | Low-cardinality byte; function unresolved | `[U]` | — |
| `0x4B8` | D+R+R | 8 | 1572 | `SSSSSSSL` | Tow-haul and snow mode display (static) | `[S]` | — |
| `0x4B9` | D+R+R | 8 | 1572 | `SSSSSSSS` | Sport and tour mode display (static) | `[S]` | — |
| `0x4BA` | D+R+R | 8 | 1572 | `SSSSSSSS` | Named no signal; function unresolved | `[U]` | — |
| `0x4BB` | D+R+R | 8 | 1344 | `DLSLSLSS` | Hazard switch and battery request (static) | `[S]` | — |
| `0x4BC` | D+R+R | 8 | 1564 | `SSSSSSSS` | Interior air-quality indications (static) | `[S]` | — |
| `0x4BD` | D+R+R | 6 | 1564 | `SSSSSS` | Teen-driver event flags (static) | `[S]` | — |
| `0x4BE` | D+R+R | 8 | 1424 | `SSSSSSSL` | Key device present `D93` | `[C]` | — |
| `0x4BF` | D+R+R | 8 | 1564 | `SSSSSSSS` | Teen-driver reports (static) | `[S]` | — |
| `0x4C0` | D+R+R | 8 | 1564 | `SSSSSSSS` | Teen-driver reports (static) | `[S]` | — |
| `0x4C1` | D+R+R | 8 | 1521 | `SSSSSSSL` | Teen-driver reports (static) | `[S]` | — |
| `0x4C2` | D+R+R | 8 | 1415 | `SLSLSSSS` | Night-scheme active `NghtSchmAtv` | `[C]` | — |
| `0x4C3` | D+R+R | 8 | 1451 | `SSSLSSSS` | Backup-power ignition-press report | `[C]` | — |
| `0x4C4` | D+R+R | 8 | 1416 | `SLSLLLLS` | Low-beam and trailer status (static) | `[S]` | — |
| `0x4C5` | D+R+R | 8 | 1443 | `SSLLSLLL` | Trailer-mirror setting; bytes unresolved | `[U]` | — |
| `0x4C6` | D+R+R | 8 | 1084 | `LSSLLLLL` | Cargo-bed light and seatbelt reminder | `[C]` | — |
| `0x4C7` | D+R+R | 8 | 1508 | `DDLSSLLL` | Dynamic bytes; function unresolved | `[U]` | — |
| `0x4C8` | D+R+R | 8 | 779 | `LSSSSLLD` | Rear tire pressures `RTPP_TirePrs*Auth` | `[C]` | — |
| `0x4C9` | D+R+R | 8 | 1559 | `SSSSSSSL` | Rear-right seat positions (static) | `[S]` | — |
| `0x4CA` | D+R+R | 8 | 1565 | `SSSSSSSL` | Right-front seat positions (static) | `[S]` | — |
| `0x4CB` | D+R+R | 8 | 1567 | `SSSSSSSL` | Engine oil remaining life `EngOilRmnLf` | `[C]` | — |
| `0x4CC` | D+R+R | 8 | 1559 | `SSSSSSSL` | Left-front seat positions (static) | `[S]` | — |
| `0x4CD` | D+R+R | 6 | 1569 | `SSSSSS` | Static payload; function unresolved | `[U]` | — |
| `0x4CE` | D+R+R | 6 | 1567 | `LSSSSS` | Low-cardinality byte; function unresolved | `[U]` | — |
| `0x4D0` | D+R+R | 8 | 1527 | `SSSSSSSS` | Drive-mode frame (static) | `[S]` | — |
| `0x4D2` | D+R+R | 8 | 1572 | `SSSSSSSS` | Custom drive-mode set values (static) | `[S]` | — |
| `0x4D3` | D+R+R | 8 | 1572 | `SSSSSSSS` | Personal drive-mode set values (static) | `[S]` | — |
| `0x4D4` | D+R+R | 8 | 1564 | `SSSSSSSS` | Convenience personalization values (static) | `[S]` | — |
| `0x4D5` | D+R+R | 8 | 1452 | `SSSSSLSS` | Exterior personalization values (static) | `[S]` | — |
| `0x4D6` | D+R+R | 8 | 1556 | `LSSSSLSS` | Remote and lock personalization | `[C]` | — |
| `0x4D7` | D+R+R | 8 | 1566 | `LLLLSSSS` | Steering-control set values (static) | `[S]` | — |
| `0x4D8` | D+R+R | 8 | 1386 | `LLLLLSLL` | Assist availability and display status | `[C]` | — |
| `0x4D9` | D+R+R | 8 | 1406 | `LLLLLLLL` | Assist current set values | `[C]` | — |
| `0x4DA` | D+R+R | 8 | 1409 | `SSSSSSSL` | Driver door status `evDriverDoorOpen` | `[C]` | — |
| `0x4DB` | D+R+R | 8 | 1470 | `SSSSLLLL` | Passenger door and seat status | `[C]` | — |
| `0x4DC` | D+R+R | 8 | 969 | `SSSSLLDL` | Left-rear seat commands (static) | `[S]` | — |
| `0x4DD` | D+R+R | 8 | 1569 | `SSSSSSSS` | Left-front seat commands (static) | `[S]` | — |
| `0x4DE` | D+R+R | 8 | 770 | `SSSSSSSL` | Seat-memory candidate (byte coincidence) | `[S]` | — |
| `0x4DF` | D+R+R | 8 | 1569 | `SSSSSSSS` | Rear-right massage table (static) | `[S]` | — |
| `0x4E0` | D+R+R | 8 | 1565 | `SSSSSSSL` | Right-front massage table (static) | `[S]` | — |
| `0x4E1` | D+R+R | 8 | 1569 | `SSSSSSSS` | Left-rear massage table (static) | `[S]` | — |
| `0x4E2` | D+R+R | 8 | 1567 | `SSSSSSSL` | Left-front massage table (static) | `[S]` | — |
| `0x4E3` | D+R+R | 6 | 784 | `DDLSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x4E4` | D+R+R | 4 | 1544 | `SSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4E5` | D+R+R | 6 | 1569 | `SSSSSS` | Observed only; function unresolved | `[U]` | — |
| `0x4E6` | D+R+R | 8 | 1573 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4E9` | D+R+R | 8 | 1573 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4EA` | D+R+R | 6 | 1513 | `SSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4ED` | D+R+R | 8 | 1485 | `LLLSLLLL` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4EE` | D+R+R | 7 | 1399 | `LLLLLLL` | Radio transmit and receive frame; undecoded | `[U]` | — |
| `0x4EF` | D+R+R | 6 | 1573 | `SSLSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F0` | D+R+R | 8 | 1476 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F1` | D+R+R | 8 | 1468 | `LLLLSLSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F2` | D+R+R | 8 | 1513 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F3` | D+R+R | 4 | 362312 | `SSSS` | Radio transmit frame; single occurrence | `[U]` | — |
| `0x4F4` | D+R+R | 8 | 1513 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F5` | D+R+R | 8 | 1505 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F6` | D+R+R | 8 | 1568 | `LLLSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F7` | D+R+R | 8 | 1568 | `SSLSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F8` | D+R+R | 6 | 1573 | `SSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4F9` | D+R+R | 6 | 1513 | `SLSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4FA` | D+R+R | 6 | 1513 | `SDLLSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4FB` | D+R+R | 8 | 1568 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4FC` | D+R+R | 8 | 1563 | `SSSSSSSL` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4FD` | D+R+R | 8 | 980 | `SSSSSSLL` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4FE` | D+R+R | 8 | 1505 | `SSSSLSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x4FF` | D+R+R | 8 | 1513 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[U]` | — |
| `0x500` | D+R+R | 6 | 1513 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x501` | D+R+R | 8 | 1573 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x502` | D+R+R | 8 | 1573 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x503` | D+R+R | 8 | 1573 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x504` | D+R+R | 8 | 1495 | `SLSSSSLL` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x505` | D+R+R | 6 | 1454 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x507` | D+R+R | 7 | 1425 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x509` | D+R+R | 8 | 1569 | `SSSSSSSS` | Seatbelt interlock availability flags (static) | `[S]` | — |
| `0x50F` | D+R+R | 8 | 1563 | `LSLSLSSS` | Harness frame; function unresolved | `[U]` | — |
| `0x512` | D+R+R | 8 | 1524 | `SSLLSSSL` | Front fog-lamp flag (static) | `[S]` | — |
| `0x513` | D+R+R | 6 | 1572 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x514` | D+R+R | 6 | 1565 | `SSSLLS` | Reflash and transport-mode indicators (static) | `[S]` | — |
| `0x515` | D+R+R | 6 | 656 | `LDLSSS` | Seatbelt and leveling settings; decel candidate | `[S]` | — |
| `0x516` | D+R+R | 8 | 1572 | `SSSSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x517` | D+R+R | 8 | 1563 | `SSSSSLLS` | Climate-app request flags (static) | `[S]` | — |
| `0x523` | D+R+R | 7 | 1399 | `SSSSLSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x524` | D+R+R | 6 | 1572 | `LLLLSS` | Vehicle fuel range `VehFlRngCalc` | `[C]` | — |
| `0x525` | D+R+R | 8 | 1572 | `SSSSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x526` | D+R+R | 8 | 926 | `SSSLLLSS` | Steering-wheel control switches | `[C]` | — |
| `0x527` | D+R+R | 6 | 1508 | `SSLLSS` | Displayed gear `AutoTransGrDispdVal` | `[C]` | — |
| `0x528` | D+R+R | 8 | 676 | `LLDLLDSS` | Candidate distance accumulators | `[I]` | — |
| `0x529` | D+R+R | 6 | 1459 | `LLSSSS` | Cluster HMI and animation status | `[C]` | — |
| `0x533` | D+R+R | 7 | 1401 | `SSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x534` | D+R+R | 8 | 1514 | `LDDLLSSS` | Local-time calendar `LOCAL_TIME` | `[C]` | — |
| `0x535` | D+R+R | 8 | 1514 | `LDDLLSSS` | UTC calendar broadcast | `[C]` | — |
| `0x536` | D+R+R | 6 | 1569 | `LSSSSS` | Observed only; function unresolved | `[U]` | — |
| `0x537` | D+R | 8 | 5000 | `SSSSSSSS` | Telematics data-available announce (static) | `[S]` | — |
| `0x538` | D+R+R | 6 | 1569 | `SSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x539` | D+R+R | 8 | 152 | `LSSSSSSS` | Fast broadcast; function unresolved | `[U]` | — |
| `0x53A` | D+R+R | 6 | 1201 | `DDLSSS` | Compass heading `CmpsCrHding` | `[C]` | — |
| `0x53B` | D+R+R | 8 | 1514 | `SSSSSSSS` | Infotainment activation request (static) | `[S]` | — |
| `0x53C` | D+R+R | 6 | 1514 | `SSSSSS` | Audio connect request (static) | `[S]` | — |
| `0x544` | D+R+R | 7 | 1570 | `SSSSLLS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x546` | D+R+R | 8 | 1571 | `LSSSSSLD` | Displayed fuel level percent | `[C]` | — |
| `0x548` | D+R+R | 6 | 1563 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x549` | D+R+R | 5 | 1571 | `DDDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x54A` | D+R+R | 6 | 1563 | `LSSSSS` | Observed only; function unresolved | `[U]` | — |
| `0x54B` | D+R+R | 8 | 4339 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x54C` | D+R+R | 6 | 1573 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x54D` | D+R+R | 8 | 157 | `SSSSSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x54E` | D+R+R | 8 | 1559 | `SSSLLSLL` | Radio transmit frame; payload undecoded | `[C]` | — |
| `0x54F` | D+R+R | 8 | 1418 | `SLSLLSLL` | Radio transmit frame; payload undecoded | `[C]` | — |
| `0x550` | D+R+R | 8 | 1563 | `SSSSSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x551` | D+R+R | 8 | 1563 | `SLLLLSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x552` | D+R+R | 8 | 1563 | `SSSSSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x553` | D+R+R | 8 | 1563 | `SLLLSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x554` | D+R+R | 8 | 1563 | `SSSSSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x555` | D+R+R | 8 | 1563 | `LLSSSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x557` | D+R+R | 8 | 1563 | `SLLLSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x558` | D+R+R | 8 | 1563 | `SSLDDSLD` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x559` | D+R+R | 8 | 1563 | `SLLLLSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x55A` | D+R+R | 8 | 1563 | `DLLDSSLD` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x55B` | D+R+R | 8 | 1563 | `SLDSDLLD` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x55C` | D+R+R | 8 | 1563 | `SLLLLLLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x55D` | D+R+R | 8 | 1563 | `SSSSSSLL` | Counter plus checksum; payload undecoded | `[C]` | — |
| `0x55E` | D+R+R | 8 | 967 | `LLSSSSLL` | Chime producer request `CRI_ChmPrdcrReq` | `[C]` | — |
| `0x55F` | D+R+R | 6 | 1564 | `DLSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x560` | D+R+R | 6 | 1479 | `SSSSSS` | VIN character 1 (structural) | `[C]` | — |
| `0x561` | D+R+R | 8 | 1574 | `SSSSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x562` | D+R+R | 6 | 1569 | `SSLSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x566` | D+R+R | 5 | 1569 | `DDDDS` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x567` | D+R+R | 8 | 1569 | `SSSSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x56A` | D+R+R | 8 | 1550 | `SSSLSSSL` | Trailer camera connect status | `[C]` | — |
| `0x56B` | D+R+R | 6 | 1561 | `SSSSLL` | Leveling-system set flags (static) | `[S]` | — |
| `0x576` | D+R+R | 6 | 1573 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x577` | D+R+R | 6 | 1572 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x578` | D+R+R | 6 | 1572 | `SSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x579` | D+R+R | 6 | 1569 | `SSLDDS` | Vehicle mass estimate status `VehMassEstSts` | `[C]` | — |
| `0x57A` | D+R+R | 8 | 1514 | `DDDDLLLL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x57B` | D+R+R | 8 | 759 | `DDDDLDDL` | Authenticated frame; payload undecoded | `[C]` | — |
| `0x586` | D+R+R | 6 | 1567 | `SLSSSS` | Trailer articulation status (static) | `[S]` | — |
| `0x587` | D+R+R | 8 | 1573 | `SSSSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x589` | D+R+R | 6 | 784 | `SSSSSS` | Hardware key input `HW_KEY_INPUT` (static) | `[S]` | — |
| `0x58A` | D+R+R | 6 | 1571 | `LSSSSS` | Observed only; function unresolved | `[U]` | — |
| `0x58B` | D+R+R | 6 | 1573 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x58D` | D+R+R | 8 | 2459 | `DDSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x58E` | D+R+R | 7 | 1572 | `SSSSLLS` | Observed only; function unresolved | `[U]` | — |
| `0x591` | D+R+R | 6 | 1563 | `SSSSSL` | IBS battery temperature `IBS12VEstdBatTemp` | `[C]` | — |
| `0x592` | D+R+R | 6 | 1567 | `SSSSSS` | PTO availability flags (static) | `[S]` | — |
| `0x593` | D+R+R | 6 | 1563 | `DLSSSS` | IBS battery charge `IBSRwBatSOC` | `[C]` | — |
| `0x597` | D+R+R | 5 | 1551 | `DDDDL` | Authenticated frame; VPM counter `VPMGI1P_ARC` | `[C]` | — |
| `0x59B` | D+R+R | 6 | 1573 | `SSSSSS` | Radio transmit frame; content undecoded | `[C]` | — |
| `0x5A1` | D+R+R | 6 | 1569 | `SSSSSS` | Configured receive frame; function unresolved | `[U]` | — |
| `0x5A9` | D+R+R | 8 | 1569 | `SSSSSSSS` | PTO mode settings (static) | `[S]` | — |
| `0x5B6` | D+R+R | 6 | 1570 | `SSSSSS` | Constant payload; function unresolved | `[U]` | — |
| `0x5BA` | D+R+R | 8 | 1569 | `SSSSSSSS` | PTO set-speed values (static) | `[S]` | — |
| `0x5BE` | D+R+R | 8 | 1569 | `SSSSSSSS` | PTO current set values (static) | `[S]` | — |
| `0x5C3` | D+R+R | 8 | 1569 | `SSSSSSSS` | PTO run-timer set value (static) | `[S]` | — |
| `0x5C9` | D+R+R | 6 | 1569 | `SSSSSS` | PTO speed availability flag (static) | `[S]` | — |
| `0x5CE` | D+R+R | 8 | 1565 | `SSSSSSSL` | PTO run-timer availability flags | `[C]` | — |
| `0x703` | D+R+R | 8 | 4629 | `DLSSSSSS` | Companion counter for `0x407` | `[C]` | — |
| `0x705` | D+R+R | 8 | 4704 | `DLSSSSSS` | Companion counter for `0x40B` | `[C]` | — |
| `0x706` | D+R+R | 8 | 4704 | `DLLSSSSS` | Companion counter for `0x40C` | `[C]` | — |
| `0x708` | D+R+R | 8 | 4307 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x70F` | D+R+R | 8 | 2368 | `DDLSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x713` | D+R+R | 8 | 5651 | `DDSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x714` | D+R+R | 8 | 4307 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x715` | D+R+R | 8 | 4307 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x716` | D+R+R | 8 | 4307 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x717` | D+R+R | 8 | 4307 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x719` | D+R+R | 8 | 5910 | `DDSSSSSS` | Companion counter for `0x25D` | `[C]` | — |
| `0x71A` | D+R+R | 8 | 19766 | `DLSSSSSS` | Companion counter for `0x44D` | `[C]` | — |
| `0x724` | D+R+R | 8 | 18886 | `DLSSSSSS` | Companion counter for `0x57A` | `[C]` | — |
| `0x725` | D+R+R | 8 | 10640 | `DDSSSSSS` | Companion counter for `0x57B` | `[C]` | — |
| `0x726` | D+R+R | 8 | 2449 | `DDSSSSSS` | Companion counter; pair undetermined | `[C]` | — |
| `0x728` | D+R+R | 8 | 19766 | `DLSSSSSS` | Companion counter; pair undetermined | `[C]` | — |

## Confirmed signal decodes

This section gives the confirmed signals per subsystem. Each small table gives the signal, the frame, the byte and bit position, the scale and offset, and the evidence. The bit position uses the repo numbering. `bN[h:l]` means byte N, bits h down to l, with bit 0 as the byte LSB. The firmware authority is the `gm_vhal` signal table unless a row names another source.

### Powertrain

| Signal (firmware token) | Frame | Position | Scale / offset | Evidence |
|---|---|---|---|---|
| Steering wheel angle `SWIP_StrgWhlAngAuth` | `0x023` | `b4[7:0]`+`b5[7:1]` (start 39, width 15) | 0.0625 deg | `[C]` |
| Steering angle calibration `SWIP_StrgWhlAngCalStsAuth` | `0x023` | `b6[6:5]` | enum | `[C]` |
| Longitudinal acceleration `LLDP_LongAccelAuth` | `0x029` | start 6, width 10 | 0.0625 | `[C]` |
| Lateral acceleration `LLDP_LatAccelAuth` | `0x029` | start 12, width 10 | 0.0625 | `[C]` |
| Yaw rate `YRP_YawRateAuth` | `0x029` | start 32, width 13 | 0.024 | `[C]` |
| Wheel edge counters `FWDECP_*`/`RWDECP_*` (`WHEEL_TICK`) | `0x0B5` | five 11-bit fields | 1 count | `[C]` |

The capture corroborates each row. The steering angle follows the wheel. The longitudinal signal follows the speed change. The wheel counters advance at about 36,800 counts per km.

### Chassis and dynamics

| Signal (firmware token) | Frame | Position | Scale / offset | Evidence |
|---|---|---|---|---|
| Vehicle speed `VSADP_VehSpdAvgDrvnAuth` | `0x229` | start 39, width 15, valid bit `b5[0]` | 0.015625 km/h | `[C]` |
| Vehicle speed (second frame) | `0x22A` | same layout as `0x229` | 0.015625 km/h | `[C]` |
| Fuel injector rolling count `FlInjRlCt` | `0x25F` | `b0`+`b1` big-endian, width 16 | 1/32768 | `[C]` |
| Wheel rotational direction `WRDSP_*Auth` | `0x260` | four 3-bit enums | enum | `[C]` |
| Shift lever position `TEGP_TrnsShftLvrPstnAuth` | `0x264` | `b2[2:0]`+`b3[7]` (start 18, width 4) | enum | `[C]` |
| Current gear `TEGP_TrnsEstGrAuth` | `0x264` | start 41, width 4 | enum | `[C]` |
| Engine running `PSP_EngRnngAuth` | `0x227` | `b4[5]` | boolean | `[C]` |
| Propulsion active `PSP_PrplSysActvAuth` | `0x227` | `b4[4]` | boolean | `[C]` |
| System power mode `SPMP_SysPwrModeAuth` | `0x284` | `b4[5:3]`, valid bit `b4[2]` | enum | `[C]` |
| Gear value plus rolling counter | `0x40B` | gear `b4[7:5]`, counter `b4[4:3]` | enum | `[C]` |
| Odometer `VODVP_VehOdoDispValAuth` | `0x40C` | start 38, width 28 | 0.015625 km | `[C]` |

The `0x22A` frame matches `0x229` with correlation 1.0. The name `VSANDP_VehSpdAvgNDrvnAuth` is external only, so the name stays `[I]`. For `0x284` the raw value meanings (0 = Off, 1 = Accessory, 2 = Run, 4 = Propulsion) stay `[I]`. For `0x40B` the raw-to-letter gear map stays `[I]`. The shift-lever position uses the repo-corrected bits `b2[2:0]`+`b3[7]`.

### Body

| Signal (firmware token) | Frame | Position | Scale / offset | Evidence |
|---|---|---|---|---|
| Front tire pressure, left `FTPP_TirePrsLFAuth` | `0x407` | start 42, width 8 | 4 (kPa) | `[C]` |
| Front tire pressure, right `FTPP_TirePrsRFAuth` | `0x407` | start 37, width 8 | 4 (kPa) | `[C]` |
| Rear tire pressure, right `RTPP_TirePrsRRAuth` | `0x4C8` | `b5`-`b6` | 4 (kPa) | `[C]` |
| Rear tire pressure, left `RTPP_TirePrsLRAuth` | `0x4C8` | `b6`-`b7` | 4 (kPa) | `[C]` |
| Vehicle mass estimate `VehMassEst` | `0x465` | start 7, width 15 | 1 (units `[U]`) | `[C]` |
| Electric park brake `EPBSP_ElecPrkBrkApplStsAuth` | `0x4B0` | `b1` | enum | `[C]` |
| Driver seatbelt status `ORIP_DrvrStBltStsAuth` | `0x4B0` | `b2` | enum | `[C]` |
| Driver door `evDriverDoorOpen` | `0x4DA` | `b7[0]` | boolean | `[C]` |

The verification pass sets the `0x4C8` byte labels: right-rear on `b5`-`b6`, left-rear on `b6`-`b7`. The mass-estimate units stay `[U]`.

The VIN sits in three frames. Frame `0x560` holds character 1 (`VehIdNmDig1`, `b0`). Frame `0x45A` holds characters 2 to 9. Frame `0x459` holds characters 10 to 17. This dictionary does not reproduce the VIN value. The `0x560` identification is structural, not live: every byte is static in the capture, so the match rests on the firmware name and the zero high bytes, not on a value change.

### Comfort and climate

| Signal (firmware token) | Frame | Position | Scale / offset | Evidence |
|---|---|---|---|---|
| Outside air temperature `OATP_OtsAirTmpCrValAuth` | `0x4A8` | `b0`-`b1`, valid bit 23 | 0.5, offset -40 | `[C]` |
| Barometric pressure (absolute) | `0x4A7` | `b1`-`b2` | 0.5 | `[C]` |
| Battery voltage | `0x4A7` | `b2`-`b3` | 0.1, offset +3 | `[C]` |
| Engine oil temperature `EngOilTmp` | `0x4A7` | `b4`-`b5` | offset -40 | `[S]` |
| RVC 12 V battery charge | `0x4A7` | `b5`-`b6` | 0.5 | `[S]` |
| Transmission oil temperature `TrnsOilTmp` | `0x4AA` | `b0`-`b1`, valid bit 7 | offset -40 | `[C]` |
| Engine oil remaining life `EngOilRmnLf` | `0x4CB` | `b7` | 0.392157 (0-100%) | `[C]` |
| Key device present `D93` | `0x4BE` | `b7[3]` | boolean | `[C]` |
| Night-scheme active `NghtSchmAtv` | `0x4C2` | `b3` | boolean | `[C]` |
| ACC unavailable indication `ACCTmpUnvIndOn` | `0x4B3` | `b4` | boolean | `[C]` |

The verification pass shifts the `0x4A7` byte labels by one byte. On that frame the barometric pressure and the battery voltage stay `[C]` because their bytes change. The engine oil temperature drops to `[S]` because its bytes are static. The RVC battery charge is `[S]` for the same reason. The whole `0x4A7` row is `[S]` in the master table.

### Features

| Signal (firmware token) | Frame | Position | Scale / offset | Evidence |
|---|---|---|---|---|
| Vehicle fuel range `VehFlRngCalc` | `0x524` | `b0`-`b2`, width 17 | 0.015625 | `[C]` |
| Displayed fuel level percent `FI_FiltdDispTotFlLvlPct` | `0x546` | `b0` | 0.3921 (0-100%) | `[C]` |
| Compass heading `CmpsCrHding` | `0x53A` | 9-bit | 1 (raw 0-511) | `[C]` |
| Compass octant `CmpsOctHding` | `0x53A` | 3-bit | enum | `[C]` |
| Displayed gear `AutoTransGrDispdVal` | `0x527` | `b2`-`b3`, width 6 | enum | `[C]` |
| Steering-wheel control switches `C72`-`C77` | `0x526` | `b5[2:7]` | boolean each | `[C]` |
| Cluster HMI ready | `0x529` | `b1[1]` | boolean | `[C]` |
| Cluster animation status | `0x529` | `b0[5:7]` | enum | `[C]` |
| Chime producer request `CRI_ChmPrdcrReq` | `0x55E` | `b0`-`b1`, width 12 | 1 (raw 0-4095) | `[C]` |
| IBS battery temperature `IBS12VEstdBatTemp` | `0x591` | `b4[0:2]`+`b5[3:7]` | 1, offset -40 | `[C]` |
| IBS battery charge `IBSRwBatSOC` | `0x593` | `b0` | 0.39 (%/count) | `[C]` |
| Trailer camera connect `InvsblTrlrAux1CamConctSts` | `0x56A` | `b7[2:3]` | enum | `[C]` |
| Vehicle mass estimate status `VehMassEstSts` | `0x579` | `b4[0:1]` | enum | `[C]` |

The verification pass confirms that `AutoTransGrDispdVal` spans `b2`-`b3`. The byte `b3` is part of the signal, so the earlier "undescribed" note does not apply. The frames `0x534` and `0x535` carry the calendar date and time. The repo file `research/datetime/Y181_vip_can_datetime_decode.txt` grounds these two frames.

### GPS

The GPS cluster has its own section below. The four frames `0x269`, `0x26A`, `0x26B` and `0x26C` carry quality, position, time and velocity.

## GPS frame format

The GPS data uses a four-frame cluster. Each frame is a slot-3 receive entry with DLC 8. The repo median period is 100 ms. The table gives the four roles.

| Frame | Role | VHAL property | Evidence |
|---|---|---|---|
| `0x269` | Quality | `GPS_QUALITY` | `[C]` |
| `0x26A` | Position | `GPS_POSITION` | `[C]` |
| `0x26B` | Time | `GPS_TIME` | `[C]` |
| `0x26C` | Velocity | `GPS_VELOCITY` | `[C]` |

### Position layout (`0x26A`)

The position frame holds two signed integers. The layout is confirmed. The table gives the field positions.

| Field | Type | Width | Position | Evidence |
|---|---|---|---|---|
| `GPSC_PPSLat` | signed | 30 | `b0[7]` (MSB) to `b3[2]` (LSB) | `[C]` |
| `GPSC_PPSLong` | signed | 31 | `b3[1]` (MSB) to `b7[3]` (LSB) | `[C]` |
| Longitude validity | 1 bit | 1 | `b7[2]` | `[S]` |
| Latitude validity | 1 bit | 1 | `b7[1]` | `[S]` |

### Scale: two candidates

The firmware descriptor gives scale 1. The firmware passes the raw integer through. The physical scale is not in the firmware. Two candidates fit the widths. Both are `[I]`.

- **Candidate A**: 180 / 2^30 degrees per LSB. The basis is a comment in the emulator scenario and one line in `platform/emulator.md`. The 30-bit range gives plus or minus 90 degrees. The 31-bit range gives plus or minus 180 degrees.
- **Candidate B**: 1 milliarcsecond per LSB. The decode is degrees = raw / 3,600,000. The repo records milliarcsecond units for a GM position frame on a different platform (`diagnostics/GM_CAN_UDS_REFERENCE.md`). The same widths fit this candidate.

A firmware CompuMethod from a GM ARXML or DBC would settle the scale. A single private decode with both scales would also settle it, because only one result lands on the route.

### Decode and encode (candidate A)

- Decode: `degrees = raw_signed * 180 / 2^30`.
- Encode: `raw = round(degrees * 2^30 / 180)`.

If candidate B holds, the bit positions stay the same. Only the raw integers change (`raw = round(degrees * 3,600,000)`).

### Worked example (synthetic)

This example uses fabricated coordinates. These are not a captured value. Latitude = +12.345000 degrees. Longitude = -123.456000 degrees.

1. Degrees to raw:
   - `raw_lat = round(12.345000 * 2^30 / 180) = 73,640,793 = 0x0463AB59`.
   - `raw_lon = round(-123.456000 * 2^30 / 180) = -736,443,726`.
   - The 31-bit two's complement of `raw_lon` is `1,411,039,922 = 0x541AC2B2`.
2. Pack MSB first: latitude, then longitude, then the three low bits (two validity bits and one spare, all 0).

| Byte | Hex | Content |
|---|---|---|
| b0 | `11` | latitude bits 29-22 |
| b1 | `8E` | latitude bits 21-14 |
| b2 | `AD` | latitude bits 13-6 |
| b3 | `66` | latitude bits 5-0, then longitude bits 30-29 |
| b4 | `A0` | longitude bits 28-21 |
| b5 | `D6` | longitude bits 20-13 |
| b6 | `15` | longitude bits 12-5 |
| b7 | `90` | longitude bits 4-0, then validity and spare bits |

The frame is id `0x26A`, DLC 8, data `11 8E AD 66 A0 D6 15 90`.

3. Reverse decode:
   - `lat_u = (b0 << 22) | (b1 << 14) | (b2 << 6) | (b3 >> 2) = 73,640,793`. This value is below 2^29, so `raw_lat = +73,640,793`.
   - Latitude = `73,640,793 * 180 / 2^30 = +12.345000` degrees.
   - `lon_u = ((b3 & 0x03) << 29) | (b4 << 21) | (b5 << 13) | (b6 << 5) | (b7 >> 3) = 1,411,039,922`. This value is not below 2^30, so `raw_lon = lon_u - 2^31 = -736,443,726`.
   - Longitude = `-736,443,726 * 180 / 2^30 = -123.456000` degrees.
   - One LSB equals `180 / 2^30 = 1.6764e-07` degrees.

## Network-management frames and node map

The bus carries four network-management frames. Each one follows a fixed rule. Byte 0 equals the identifier minus `0x100`. Byte 1 equals `0x40` in every frame. The byte 0 value is the sender node address.

The verification pass confirms the four senders. Earlier the senders were `[I]`; now they are `[C]`.

| Frame | Byte 0 | Sender | Evidence |
|---|---|---|---|
| `0x145` | `0x45` | Serial Data Gateway Module (SDGM) | `[C]` |
| `0x160` | `0x60` | Instrument Panel Cluster (IPC) | `[C]` |
| `0x180` | `0x80` | Radio | `[C]` |
| `0x197` | `0x97` | Communication Interface Module (CIM) | `[C]` |

### ECU node map

The firmware holds a node map. The map ties each node address to a part number and a module name. The table below is the full map from `results/ecu_id_map.tsv`. Each address is a hex node address. Some addresses repeat because the firmware lists more than one processor or variant for one module.

| Address | Part number | Module name |
|---|---|---|
| `0x10` | 2824102 | Powertrain Control Module |
| `0x9A` | 2824084 | Heater and Air Conditioning User Interface Control - Rear |
| `0x34` | 2808917 | Power Steering Control Module |
| `0xE6` | 141943 | Battery Management System |
| `0x3A` | 2808888 | Electronic Suspension Control Module |
| `0xBF` | 2808876 | Parking Assist Control Module |
| `0xBA` | 2808911 | Side Obstacle Detection Control Module - Right |
| `0xC4` | 2823059 | Wireless Accessory Charging Module - Rear Left |
| `0xC5` | 2823060 | Wireless Accessory Charging Module - Rear Right |
| `0xB3` | 2823057 | Powertrain Compartment Cover Module |
| `0xED` | 2823058 | Power Line Communication Module |
| `0xBD` | 2808924 | Front View Camera - Windshield |
| `0x62` | 2825582 | Head-Up Display |
| `0xB7` | 2825562 | Interior Object Detection Module - Rear |
| `0xC3` | 2822898 | Wireless Accessory Charging Module - Front Right |
| `0x40` | 2808871 | Body Control Module |
| `0x11` | 2808872 | Engine Control Module |
| `0x72` | 2808873 | Headlamp Control Module |
| `0xAF` | 2808874 | Keyless Entry Control Module |
| `0xA4` | 2808875 | Liftgate Control Module |
| `0xBB` | 2808876 | Parking Assist Control Module |
| `0x80` | 2808877 | Radio |
| `0x18` | 2808878 | Transmission Control Module |
| `0x9C` | 2808879 | Electric A/C Compressor Control Module |
| `0xCD` | 2808880 | Battery Energy Control Module |
| `0xCB` | 2808880 | Battery Energy Control Module |
| `0x1C` | 2808882 | Transfer Case Control Module |
| `0x13` | 2808883 | Fuel Injector Control Module |
| `0x6A` | 2808884 | Driver Monitoring System Module |
| `0x1E` | 2808885 | Drive Motor Control Module 2 |
| `0x8F` | 2808886 | Human Machine Interface Control Module |
| `0x81` | 2808887 | Audio Amplifier |
| `0x38` | 2808888 | Electronic Suspension Control Module |
| `0xC0` | 2808909 | Theft Deterrent Module |
| `0x66` | 2808910 | Integrated Center Stack |
| `0x5B` | 2808911 | Side Obstacle Detection Control Module - Right |
| `0x6E` | 2808912 | Digital Map Module |
| `0xA8` | 2808913 | Driver Seat Adjuster Memory Module |
| `0xA6` | 2808914 | Passenger Seat Adjuster Memory Module |
| `0x99` | 2808915 | HVAC Control Module |
| `0x45` | 2808916 | Serial Data Gateway Module |
| `0x31` | 2808917 | Power Steering Control Module |
| `0x22` | 2808918 | Chassis Control Module |
| `0x57` | 2808919 | Pedestrian Alert Sound Control Module |
| `0x6D` | 2808920 | Video Processing Control Module |
| `0x2B` | 2808921 | Brake Booster Control Module |
| `0x91` | 2808922 | Navigation Control Module |
| `0x86` | 2808923 | Media Disc Player |
| `0xBC` | 2808924 | Front View Camera - Windshield |
| `0xD2` | 2808925 | Forward Range Radar Sensor - Long Range |
| `0x17` | 2808926 | Hybrid/EV Powertrain Control Module 1 |
| `0x6C` | 2808927 | Image Processing Module |
| `0x65` | 2808928 | Night Vision Camera Control Module |
| `0xA7` | 2808929 | Seat Memory Control Module - Right Rear |
| `0xAA` | 2808930 | Seat Memory Control Module - Left Rear |
| `0x32` | 2808931 | Rear Wheel Steering Control Module |
| `0x44` | 2808932 | Multifunction Energy Storage Capacitor Control Module |
| `0x69` | 2808933 | Vehicle Performance Data Recorder |
| `0x16` | 2808934 | Glow Plug Control Module |
| `0x75` | 2808935 | Trailer Lamp Control Module |
| `0xAD` | 2808936 | Folding Top Control Module |
| `0x1D` | 2808937 | Drive Motor Control Module 1 |
| `0xD8` | 2808938 | Radar Sensor Module - Short Range Left Rear |
| `0xDA` | 2808939 | Radar Sensor Module - Short Range Right Rear |
| `0x28` | 2808940 | Electronic Brake Control Module |
| `0x47` | 2808941 | Serial Data Gateway Module - Processor 2 |
| `0x64` | 2808942 | Image Processing Module 2 - Processor 1 |
| `0xDF` | 2808943 | Image Processing Module 2 - Processor 3 |
| `0xDE` | 2808944 | Image Processing Module 2 - Processor 2 |
| `0xDC` | 2808945 | Image Processing Module 1 - Processor 3 |
| `0xDB` | 2808946 | Image Processing Module 1 - Processor 2 |
| `0x60` | 2808947 | Instrument Panel Cluster Control Module |
| `0x8D` | 2808948 | Infotainment Control Switch |
| `0xAC` | 2808949 | Folding Top Control Module  - Right |
| `0xAB` | 2808950 | Folding Top Control Module - Left |
| `0x68` | 2808951 | Heater and Air Conditioning User Interface Control - Front |
| `0x59` | 2808952 | Restraints Occupant Classification System Module |
| `0x58` | 2808953 | Restraints Control Module |
| `0xD3` | 2808954 | Short Range Radar Sensor - Left Front |
| `0xD6` | 2808955 | Short Range Radar Sensor - Right Front |
| `0x5C` | 2808956 | Front Seat Belt Retractor Motor - Left |
| `0x5E` | 2808957 | Front Seat Belt Retractor Motor - Right |
| `0x96` | 2808958 | Communication Interface Module |
| `0xB9` | 2808959 | Side Obstacle Detection Control Module - Left |
| `0xC2` | 2808960 | Column Lock Module |
| `0xD7` | 2808961 | Short Range Radar Sensor - Rear |
| `0x1B` | 2808962 | Differential Control Module |
| `0xBE` | 2808963 | Wireless Accessory Charging Module |
| `0x41` | 2808964 | Lighting Control Module |
| `0x46` | 2808965 | Gear Shift Control Module |
| `0x94` | 2808966 | UHF Short Range Low Energy Remote Control Access Transceiver |
| `0xE1` | 2808967 | Firewall Control Module |
| `0xB1` | 2808968 | Folding Top Stowage Compartment Control Module - Left |
| `0xB8` | 2808969 | Folding Top Stowage Compartment Control Module - Right |
| `0xD9` | 2808970 | Short Range Radar Sensor - Left Rear Side |
| `0x84` | 2808877 | Radio |
| `0x14` | 2822316 | Reductant Control Module |
| `0x39` | 2822317 | Automatic Level Control Module |
| `0x35` | 2822318 | Power Steering Control Module 2 |
| `0x85` | 2822319 | Rear Seat Entertainment |
| `0x86` | 2822319 | Rear Seat Entertainment |
| `0x97` | 2808958 | Communication Interface Module |
| `0xB2` | 2822320 | Running Board Control Module |
| `0xB6` | 2822321 | Interior Object Detection Module |
| `0x1A` | 2808882 | Transfer Case Control Module |
| `0x6B` | 2822322 | Audio/Video Interface Module |
| `0xEA` | 2808876 | Parking Assist Control Module |
| `0xA0` | 2822336 | Front Side Door Access Control Module - Left |
| `0xA1` | 2818027 | Front Side Door Access Control Module - Right |
| `0xA2` | 2822324 | Rear Side Door Access Control Module - Left |
| `0xA3` | 2822323 | Rear Side Door Access Control Module - Right |

## Counter and companion-counter frames

The bus uses two counter families. Each family protects a frame against replay and loss. The two families differ in structure.

### Counter plus additive-checksum family

This family carries a counter and a checksum inside one frame. Byte 6 bits 7-6 hold a 2-bit counter. Byte 6 bits 5-0 and byte 7 hold a 14-bit additive checksum. The low bytes carry the application payload. The repo confirms this class.

Members with this exact layout: `0x0B9`, `0x0BA`, `0x54D`, `0x550`, `0x552`, `0x553`, `0x554`, `0x555`, `0x557`, `0x558`, `0x559`, `0x55A`, `0x55B`, `0x55C`, `0x55D`. The frames `0x54E` and `0x54F` are radio transmit frames that carry the same trailer. The frame `0x551` is a variant: the counter sits in byte 6 bits 5-6, the checksum is 13-bit, and the counter term multiplies by 4.

The class identification is `[C]` for each frame. The carried application payload is separately undetermined for most members. The frames `0x546`, `0x55E` and `0x526` carry a named signal plus this trailer, and the confirmed decodes section lists those signals.

### Companion 32-bit freshness-counter family

This family puts the counter in a separate frame. The companion frame holds a 32-bit little-endian free-running counter in bytes 0-3. Bytes 4-7 read 0 in every frame. The companion pairs with an authenticated signal frame. The repo confirms the class for each companion frame.

The table below gives the confirmed companion-to-authenticated pairings. Each pairing is verbatim from the repo. The repo bases each pairing on a low-5-bit lockstep fraction.

| Companion | Authenticated frame | Meaning of the authenticated frame |
|---|---|---|
| `0x208` | `0x204` | start-stop ignition switch |
| `0x20A` | `0x284` | system power mode |
| `0x20E` | `0x20D` | remote program active |
| `0x23C` | `0x23B` | application payload undecoded |
| `0x40E` | `0x404` | application payload undecoded |
| `0x412` | `0x40D` | application payload undecoded |
| `0x41B` | `0x416` | trailer brake indicators |
| `0x43D` | `0x43B` | application payload undecoded |
| `0x444` | `0x442` | application payload undecoded |
| `0x703` | `0x407` | front tire pressures |
| `0x705` | `0x40B` | gear value |
| `0x706` | `0x40C` | odometer |
| `0x719` | `0x25D` | application payload undecoded |
| `0x71A` | `0x44D` | application payload undecoded |
| `0x724` | `0x57A` | application payload undecoded |
| `0x725` | `0x57B` | application payload undecoded |

The repo decodes the paired payload only for `0x705` (gear) and `0x706` (odometer). For the other confirmed pairs the authenticated payload stays undecoded.

The remaining companion frames have an undetermined pairing: `0x236`, `0x420`, `0x438`, `0x439`, `0x450`, `0x451`, `0x54B`, `0x58D`, `0x708`, `0x70F`, `0x713`, `0x714`, `0x715`, `0x716`, `0x717`, `0x726`, `0x728`. Each one is `[C]` for the class. The pairing is undetermined, not inferred.

## VIP MCU UART cross-reference

The VIP MCU prints a console log over UART. The log comes from capture 3, paired with the capture-3 CAN log. The log is mostly a parked programming session. This section rewrites the log analysis.

### Capture profile

- The log holds 24 VIP boots.
- Every boot prints the same banner: VIP application version `2B.181.1.1`, ARXML version `22.22.158`.
- The vehicle stays parked for most of the log.
- One calibration programming session runs for about 7 seconds in one boot.
- One power-on cycle runs at the end. It includes a shift to reverse gear.

### Subsystems

The log tags 24 subsystems. The table gives the notable ones.

| Subsystem | Role |
|---|---|
| `J6_CDD` | The driver for the SoC peer. It logs each message to and from the SoC. |
| `PLC` | Power-level control. It runs the VIP-to-SoC power handshake. |
| `IPC_S` | The IPC core and the HDLC link layer. |
| `SS_SWC` | The system-state component. It prints the CAN-derived inputs. |
| `EXT_DIAG` | The UDS calibration transfer state machine (`$34`/`$36`/`$37`). |
| `PROTOKEY` | The security key module. It takes two seeds from the body module over CAN and gives them to the SoC. |
| `RVC_CDD` | The rear-view camera driver. |
| `UBLOX`, `NAV`, `GYROACCL` | Probe subsystems. Each prints a start-up probe only. None emits a position or inertial sample. |

### CAN-to-UART cross-link table

The UART events line up with CAN frames. The table gives the confirmed cross-links. Each link rests on both logs together.

| UART event | CAN frame and field | Result | Evidence |
|---|---|---|---|
| Invalid seed from the body module | `0x457` / `0x458`, bytes 0-7 | 233 UART lines each follow such a frame within 0.21 s. | `[C]` |
| Returning seed value | `0x457` / `0x458`, bytes 0-7 | Each valid frame equals the printed 8 bytes, in the same byte order. | `[C]` |
| Power mode steps (on, start, off) | `0x284` `b4[5:3]` | Raw 0 to 2 to 3 to 4 to 0. The CAN steps match the UART steps. Raw 3 occurs at engine crank. | `[C]` |
| Key/ID device present | `0x4BE` `b7[3]` | The bit goes 0 to 1 at power-on and 1 to 0 at power-off. The UART lines follow within 0.1 s. | `[C]` |
| Cluster HMI ready and animation status | `0x529` `b1[1]`, `b0[5:7]` | The CAN sequence equals the UART sequence within 0.2 s. | `[C]` |
| Driver door open | `0x4DA` `b7[0]` | The bit goes 0 to 1; the UART line follows within 0.08 s. | `[C]` |
| Rear-view camera feed active | `0x40B` `b4[5:7]`, raw 3 | The three UART active windows equal the three raw-3 windows. | `[C]` |
| Calibration transfer services | `14DA80F1`, SID `$34`/`$36`/`$37` | The UART counts (14 / 19 / 14) equal the CAN counts. The replies use `14DAF180`. | `[C]` |

The seed frames `0x457` and `0x458` carry the theft-deterrent seeds. The period is about 1 second. With the power mode off, both frames carry an invalid pattern. With the power mode on, both carry valid seeds. The log does not reproduce the seed bytes.

## Adaptive Cruise Control analysis

This section reports the adaptive cruise control result honestly. The data does not separate adaptive cruise control from plain cruise control.

### What the captures show

- Cruise speed-governing is `[I]` probable. The vehicle holds a constant speed twice with no hands-off input. One hold runs 342 seconds (speed standard deviation 0.30). One hold runs about 20 minutes (standard deviation 0.23).
- Adaptive lead-following is `[U]`. No hands-off decelerate-and-recover event appears in the data. The flat holds mean no close lead. All 20 speed dips are manual, each with a recovery on the accelerator proxy.

### Signals used

The speed comes from `0x229`. The longitudinal acceleration comes from `0x029`. The sign correlation between them is +0.88 and +0.95. The analysis never reads the GPS data.

### Driver-input proxies (all `[I]`)

The firmware names none of these proxies. The basis is the measured behaviour.

- `0x02C` byte 0: an accelerator-demand proxy. It reads 0 at idle, decelerate and cruise. It rises to 7-18 only on an active accelerate. It is not a throttle-plate signal.
- `0x515` `b1[5]` and `0x4B6` `b5[4]`: decelerate-active flags. They cannot separate an ACC brake from a driver brake.
- `0x4B3` `b4`: ACC available (`ACCTmpUnvIndOn`). It reads available in 100% of the moving samples.

### What would settle it

Three signals would settle the question:

- a confirmed brake-pedal switch bit;
- a cruise or ACC active bit together with a set-speed value;
- a forward-camera lead or gap signal.

The lead or gap signal is plausibly in the Bosch `0xD2` long-range radar image.

## Unresolved frames and external research

The dictionary leaves 103 identifiers as `[U]`. They fall into a few groups.

- **Radio-transmitted payloads.** Many `[U]` frames are radio transmit entries with a constant or low-cardinality payload. The sender is the radio or the VIP MCU, but the per-signal content is not decoded.
- **Body configuration block.** A large block near `0x450`-`0x5C0` carries static configuration and identity frames at about 1.56 seconds. Most hold no firmware descriptor.
- **Constant-payload frames.** Some frames show one payload across all captures with no receive-table entry. The function stays undetermined.

### Web-research outcome

The web research resolved no unresolved identifier. No public GM Global B byte-level decode exists. The opendbc database covers Global A (GMLAN) only; its lowest identifier is `0xBE`. The Cadillac CT6 numeric matches come from a different bus, and the measured profile rejects them (radar frames run at 20-50 ms and are dynamic; the measured frames run at about 1.5 seconds and are static).

The web research gives three positive results. First, it confirms the negative honestly: no public source was missed. Second, it gives structural anchors: the Global A `0x260` speed-related frame corroborates the firmware wheel-direction decode, and the authenticated-format MAC-and-freshness layout is corroborated. Third, it gives a firm basis to reject every cross-platform OEM label. The research upgraded zero identifiers and downgraded none.

## Provenance and privacy

The data is the owner's own in-vehicle capture. The firmware is from owned modules. The owner lawfully owns the vehicle and the bench hardware.

The firmware archive is cited as `GM_research/<path>`, never as an external absolute path. The in-repo files are cited by their repo names, such as `platform/can_network.md`, `research/datetime/Y181_vip_can_datetime_decode.txt`, and `hardware/module/vip_mcu.md`.

No personal data appears here. No GPS coordinate appears; the only coordinate is the synthetic worked example. No location, heading, or inertial sample is reproduced. The VIN and the theft-deterrent seed values are allowed, but this dictionary does not reproduce the raw VIN value or the raw seed bytes; it describes them only.
