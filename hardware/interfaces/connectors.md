# Rear-Panel Connectors

Scope: external harness connectors of the A11 radio (RPO IOK): per-cavity pinout, coax (FAKRA)
feeds, and the power / CAN / Ethernet / discrete signal headers.
Related: [`module/identity_bom.md`](../module/identity_bom.md), [`audio.md`](audio.md),
[`display.md`](display.md), [`usb.md`](usb.md).

Confidence tags: **[C]** confirmed against schematic circuit names/numbers or silicon · **[?]** open.

Designators (`X1`…`X11`) and populated cavities differ by RPO and trim (ALLDATA has separate IOK/IOR end views, e.g. `A11 Radio X6 (IOK)` / `(IOR)`).

ALLDATA paths: `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/Diagrams/Connector Views/Component Connector End Views/<connector>/README.md` (reference only).

## 1. IOK Connector Table (ALLDATA, per cavity) — [C]

Source: ALLDATA end views `A11 Radio X2` … `A11 Radio X11 (IOK)`. Coax connectors list one summary function.

| Conn | OEM P/N | Service P/N | Type / housing | Signals |
|------|---------|-------------|----------------|---------|
| X2 | 33340311 | by cable | 1-way F coax (BU) | GPS/GNSS antenna |
| X3 | 33340318 | by cable | 1-way F coax (CU) | SiriusXM / SDARS (+HD) antenna |
| X5 | 35364134 | 13534974 | 29-way F 0.5 NANO / 1.2 MCON stAK50h (BK) | See §1.1 |
| X6 | 35364137 | 13534971 | 29-way F 0.5 NANO / 1.2 MCON stAK50h (GY) | See §1.2 |
| X7 | 13511515 | by cable | 12-way M 2.0 HSAL-2 (GY) | Display, FPD-Link III ("LVDS"); see [`display.md`](display.md) |
| X8 | 13545174 | by cable | 12-way M 2.0 HSAL-2 (BK) | USB serial data; see [`usb.md`](usb.md) |
| X9 | 33340320 | by cable | 1-way F coax (OG) | Video Processing Module coax video (cameras) |
| X10 | 33340317 | by cable | 1-way F coax (BG) | Wi-Fi antenna |
| X11 | 35068239 | 13529935 | 12-way F 050 CTS (BK) | See §1.3 |

### 1.1 X5 — as wired on the test vehicle

Receptacle has 29 cavities; the harness populates p1/3/9/10/11/12 only.

| Pin | Circuit | Function |
|-----|---------|----------|
| 1 | 2340 RD/YE | Battery + |
| 3 | 1051 BK/WH | Signal ground |
| 9 / 10 | 655 / 5149 (BU, GY/YE); 654 / 5152 (BK/BN, BK/GY) | Cell-phone mic and voice-recognition mic (`Opt GF2-GF5 / IOK+UE1`) |
| 11 / 12 | 7043 VT/YE / 7044 BU/BK | Microphone ± |

p8 (LR speaker −, 116 GN/BK) appears in the ALLDATA superset end view but is not wired (see §1.4).

### 1.2 X6 — as wired on the test vehicle

Receptacle has 29 cavities; the harness populates p9/10/13 only.

| Pin | Circuit | Function |
|-----|---------|----------|
| 9 / 10 | 4985 BU/WH / 4984 BU/YE | AUTOSAR CAN 5 ± (VIP/SDV1-GB, 29-bit). Amp-control serial data; radio end of the CAN 5 link to the Bose amplifier (T3 X3). Called "SER DATA 5" by the DPS gateway scan (`platform/vehicle_network.md`, Plane 1). |
| 13 | 24 GN/WH | Backup lamp control |

Speaker-level outputs (p1–6/8: LR+ 199, LF1+ 201, RF−1 117, RR− 115, LF−1 118, RF1+ 200, RR+ 46)
appear in the ALLDATA superset end view (`A11 Radio X6 (IOK)`); not wired on the test vehicle (see §1.4).

### 1.3 X11 — as wired on the test vehicle

Six occupied pins, all wired.

| Pin | Circuit | Function |
|-----|---------|----------|
| 3 / 4 | 4758 YE / 4757 BU | Ethernet Bus 2 ± → K56 gateway |
| 8 / 9 | 7215 YE / 7214 GN | Ethernet Bus 6 ± → Bose amplifier |
| 11 / 12 | 7211 BN / 7210 GY | Ethernet Bus 4 ± → K73 comm |
| 1, 2 | — | Harness inspection: not occupied. **[?]** See below. |
| 5–7, 10 | — | Not occupied |

A11 Ethernet buses per ALLDATA: 2/4/5/6/14 (`platform/ethernet_networking.md` §Physical Automotive-Ethernet bus map). X11 on the test vehicle carries Buses 2/4/6.

Mate: harness connector 13529935 = Delphi/Aptiv drawing 33283033 ("TAXI ASM CONN 12 F CTS 050"),
12-way female CTS-050, male-plug shell with female sockets, CPA. Datasheet:
[`datasheets/Delphi_33283033_TAXI_12way_F_CTS050_A11-X11_mate.pdf`](../datasheets/Delphi_33283033_TAXI_12way_F_CTS050_A11-X11_mate.pdf).

**X11 p1/2 [?].** T1 tap on p1/2: bidirectional traffic, same VLAN trunk and same 9016/49156 service allow-list as Bus 2 (p3/4), opposite PHY master/slave role. No GM circuit number assigned to p1/2. Source (external archive, not in repo):
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` §14. Function: unknown.

### 1.4 Speaker-level cavities

X5/X6 speaker cavities: not populated on the test-vehicle harness (§1.1, §1.2). Audio to the amplifier: Ethernet Bus 6 (see [`audio.md`](audio.md)). ALLDATA has separate `Speakers (UQA)` and `Speakers (U95-UQF)` schematics.

### 1.5 As-wired datasets: vehicle vs bench

| Item | In-vehicle harness | Bench (OPU Wiring Tester + Emulator, GM 85633185, HMI 3.7–3.8) |
|------|--------------------|------------------------------------------------------------------|
| X5 | p1/3/9/10/11/12 | p1/3 only (Battery+, ground) |
| X6 | p9/10/13 | p9/10 only (CAN 5 ±, injected by emulator board) |
| X7 | FPD-Link to display | FPD-Link to display |
| X11 | Ethernet Buses 2/4/6 | Not populated |

Bench column source: `carplay/gm_pi/docs/07_BENCH_TEST_GUIDE.md` (GM_research). Bench has no AVB path to an amplifier.

CAN 5 (X6 p9/10): in-vehicle, link to T3 X3 p11/12 (ALLDATA); on the bench, the emulator board drives CAN 5 to bring the radio up.

### 1.6 X7 / X8 connector identity

X7 (display) and X8 (USB) are the radio's only 12-way HSAL-2 ports (§1 table): both 12-way male 2.0 mm HSAL-2; keying color GY = display (13511515), BK = USB (13545174). PCB silkscreen: `LVDS` (X7), `USB2.0` (X8) (PCB photo).

## 2. Rear-Panel Layout (left to right, as installed)

Source: rear-panel photo of the test unit.

| # | Physical connector | Function | Conf. |
|---|--------------------|----------|:-----:|
| 1 | 2× single FAKRA, stacked (brown, beige) | RF/coax group A (§3) | unverified |
| 2 | Wide black low-profile header (~40-way) | unverified | unverified |
| 3 | Black shrouded fine-pitch (12-way HSAL-2) | USB (X8) | [C] |
| 4 | Gray shrouded fine-pitch (12-way HSAL-2) | FPD-Link III display (X7) | [C] |
| 5 | Large gray multi-bay (~56-way) | Main power / ground / CAN / Automotive Ethernet / controls | [C] |
| 6 | Large gray multi-bay (~56-way) | CAN ± and backup lamp | [C] |
| 7 | 4× single FAKRA, 2×2 (black, ivory, blue, yellow) | RF/coax group B (§3) | unverified |

Details in [`display.md`](display.md) and [`usb.md`](usb.md).

## 3. FAKRA / Coax Connectors (USCAR-18 keyed)

Code-to-signal mapping is [C] from schematics (ALLDATA *Antennas*). Assignment of a signal to a physical jack (left or right group): unverified.

| Code | Color | Signal | Notes |
|------|-------|--------|-------|
| BK | Black | AM/FM antenna | A second black coax carries RR vision-camera video in some variants |
| CU | Curry | SDARS / SiriusXM antenna | |
| BU | Blue | GPS/GNSS antenna | |
| GN | Green | DAB antenna | |
| BG | Beige | Wi-Fi antenna | Wi-Fi driver `bcmdhd.ko` (`Y181B_cleanroom/os/vendor/lib/modules/`) |
| OG | Orange | Camera coax video → Video Processing Module | |

## 4. Stac64 Signal / Power / Network Headers

Circuit names and numbers are [C] from service diagrams. Cavity numbers vary by variant.

### 4.1 Power and ground

| Circuit | Wire (example) | Notes |
|---------|----------------|-------|
| Battery positive | RED/YEL 2340, or dual RED/GRY 28xx | Heavy gauge; single or dual feed by variant |
| Signal ground | BLK/WHT 1051 | Multiple; e.g. G200 (right kick panel) |

### 4.2 Bus and network

| Circuit | Wire | Notes |
|---------|------|-------|
| AUTOSAR CAN (+) | BLU/WHT | GM VIP/SDV1-GB, 29-bit; CAN 5 series |
| AUTOSAR CAN (−) | BLU/YEL | Twisted pair with (+) |
| Ethernet Bus 2 ± | YEL / BLU (4758/4757) | Automotive Ethernet via the on-board switch: Marvell 88Q5050 on Y181 (`init.svc.ethmvlctrlmgr=running`, `gm_enum_{20251220,20260407,20260909}/raw/all_properties.txt`; `Y181B:vendor/etc/ethmvlctrl_globalB.cfg` `marvell_88q5050`); Broadcom on Y175 (`ethctrlmgr=running`) |
| Ethernet Bus 4 ± | BRN / GRY (7211/7210) | Same |
| Ethernet Bus 6 ± | YEL / GRN (7215/7214) | Same |

On the test vehicle X6 populates only CAN 5 ± (p9, p10) and backup lamp control (p13) in a 29-way shell (§1.2).

### 4.3 Controls and audio-adjacent discretes

| Circuit | Wire | Notes |
|---------|------|-------|
| Backup lamp control | GRN/WHT 24 | To exterior lighting |
| Radio switch power / buttons / volume ± | BRN/WHT, VIO/WHT, BLU, GRY/BRN | Steering-wheel / panel switch pack |
| Display 5 V reference / low reference | BLU/RED, BLK/WHT | Display power/reference (panel is remote) |
| Display LCD enable / backlight enable / backlight dimming | GRY/BLU, GRY/VIO, BLU/GRN | BBM labels; function on this unit: unknown |
| Radio switch dimming control | BLU/GRY | |
| Cell-phone / voice-recognition mic | BLU (655/5149), BLK/BRN (654/5152), VIO/YEL 7043, BLU/BLK 7044 | Mic pairs |

### 4.4 Speaker outputs (variant dependent)

| Configuration | Wiring |
|---------------|--------|
| *Sound Systems – Low Level* | LF/RF/LR/RR ± driven directly by the radio (199 GRN, 201 BLU, 200 YEL, 115 BLU/BLK, 118 BRN/BLU, 117 YEL/BLK, 46 WHT) |
| *Sound Systems – Mid/High W/ Amplifier* (test vehicle, Bose) | No speaker-level output from the radio. Audio leaves as AVB over Automotive Ethernet to the external amplifier (see [`audio.md`](audio.md)). |

## 5. Verification Status

| Item | Status |
|------|--------|
| Coax code → signal (AM/FM/XM/GPS/DAB/Wi-Fi/video) | [C] service diagrams |
| Stac64 power/CAN/Ethernet circuit names | [C] service diagrams |
| IOK coax designators (X2 GPS, X3 XM, X9 video, X10 Wi-Fi) and OEM P/Ns | [C] ALLDATA IOK connector views |
| Cavity numbers for IOK X5/X6/X11 | [C] ALLDATA per-cavity |
| X7 = display, X8 = USB | [C] board silkscreen + ALLDATA |
| X11 p1/2 function | [?] open (§1.3) |
| Coax-group jack assignment (left/right), wide black header role | unverified |

## 6. Sources

- Rear-panel photo of the test unit (2024 Silverado 2500 HD LTZ, RPO IOK); PCB photos (X7/X8
  silkscreen, silicon markings).
- ALLDATA Component Connector End Views (CarId 65566): A11 X2/X3/X5/X6/X7/X8/X9/X10/X11, T3 Audio
  Amplifier X1–X4, X92IP USB 2-Port Receptacle X1–X3.
- ALLDATA Radio-Navigation System Schematics (IOK): *Radio Power/Ground/Serial Data/Mic/Subsystem
  References*, *Antennas*.
- Factory RPO list (`RPO Codes.pdf`).
- GM Electrical Body Builder Manual, 2024 Silverado 2500/3500HD
  (`24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`, 1028 pp).
- [`platform/ethernet_networking.md`](../../platform/ethernet_networking.md),
  [`platform/vehicle_network.md`](../../platform/vehicle_network.md),
  [`platform/ota_programming_roles.md`](../../platform/ota_programming_roles.md).

## Unverified

- Wide black rear header (~40-way) is a Molex Stac64-family secondary I/O header (discretes, mic, controls) — needs: ALLDATA end-view match or connector P/N reading.
- Multi-bay headers #5/#6 are Molex Stac64 family — needs: connector P/N reading.
- Coax group A = brown/beige and group B = black/ivory/blue/yellow assignment to specific signals — needs: per-jack continuity or ALLDATA end view with position.
- A second black coax carries RR vision-camera video in some variants — needs: ALLDATA variant end view.
- Camera coax terminates at an FPD-Link III DS90UB954-Q1 deserializer — needs: board marking or firmware string (0 hits for ds90u/ub954 in Y181B vendor/system).
- X11 p1/2 traffic source: spare switch test port, as-wired Bus 5/14, or cavity-counting error — needs: harness continuity check.
- Buses 5 and 14 are not optioned because the vehicle has no rear-seat video or HUD — needs: vehicle RPO list citation.
- Display backlight path is in-band over FPD-Link I2C (serializer → panel register `0x20`, write-gated by GHS) — needs: citation in `video/display_subsystem.md` to capture/firmware offset.
- Variant designator cross-reference (X1 AM/FM or power bay; X2 GPS or speaker/mic bay; X3 XM or Bus 2; X4 DAB or LVDS/USB; X5 RR camera coax or 29-way bay; X6 AM/FM or CAN bay; X7 LVDS or DAB; X8 USB or Wi-Fi coax) — needs: ALLDATA end views per variant.
- Bench radio and display boot and operate on 12 V; bench USB state — needs: bench log.
- Keying alone prevents X7/X8 cross-mating — needs: physical test or Molex HSAL-2 keying specification citation.
- Signal ground example location G200 (right kick panel) — needs: ALLDATA ground-distribution page citation.
