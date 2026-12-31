# Rear-Panel Connectors

Scope: external harness connectors of the A11 radio (RPO IOK): per-cavity pinout, coax (FAKRA)
feeds, and the power / CAN / Ethernet / discrete signal headers.
Related: [`module/identity_bom.md`](../module/identity_bom.md), [`audio.md`](audio.md),
[`display.md`](display.md), [`usb.md`](usb.md).

Confidence tags: **[C]** confirmed against schematic circuit names/numbers or silicon · **[?]** open.

Designators (`X1`…`X11`) and populated cavities differ by RPO and trim (ALLDATA has separate IOK/IOR end views, e.g. `A11 Radio X6 (IOK)` / `(IOR)`).

ALLDATA paths: `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/Diagrams/Connector Views/Component Connector End Views/<connector>/README.md` (reference only). BBM = `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`; BBM page numbers are PDF pages.

The BBM gives these designators for each radio variant (BBM pp. 234-250).

| Designator | IOK | IOR |
|------------|-----|-----|
| X1 | No end view | 29-way (GN): power, ground, CAN 5, display discretes, radio switch signals |
| X2 | Coax (BU): GPS antenna | 29-way (GY): speaker outputs, microphone |
| X3 | Coax (CU): XM antenna | 4-way Mini 50: Ethernet Bus 2 |
| X4 | No end view | 12-way HSAL-2 (BK): display LVDS and USB |
| X5 | 29-way (BK) | Coax (OG): rear vision camera video |
| X6 | 29-way (GY) | Coax (BK): AM/FM antenna (ALLDATA `A11 Radio X6 (IOR)`; the BBM has no end view) |
| X7 | 12-way HSAL-2 (GY): display LVDS | Coax (CU): XM antenna |
| X8 | 12-way HSAL-2 (BK): USB | Coax (BG): Wi-Fi antenna |
| X9 | Coax (OG): video from K157 | No end view |
| X10 | Coax (BG): Wi-Fi antenna | No end view |
| X11 | 12-way CTS: Ethernet Buses 2, 4, 6 | No end view |

The BBM and ALLDATA contain no DAB antenna connector for the two variants.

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

The receptacle has 29 cavities. The harness populates p1/3/9/10/11/12 only.

| Pin | Circuit | Function |
|-----|---------|----------|
| 1 | 2340 RD/YE | Battery + |
| 3 | 1051 BK/WH | Signal ground |
| 9 / 10 | 655 / 5149 (BU, GY/YE); 654 / 5152 (BK/BN, BK/GY) | Cell-phone mic and voice-recognition mic (`Opt GF2-GF5 / IOK+UE1`) |
| 11 / 12 | 7043 VT/YE / 7044 BU/BK | Microphone ± |

Pin 8 (LR speaker −, 116 GN/BK) appears in the ALLDATA superset end view. It is not wired (see §1.4).

Battery feed: fuse F32DR (15 A) in junction block X51R supplies circuit 2340. The circuit leaves X51R X2 pin 27 and goes to X5 pin 1 (BBM pp. 215, 219, 964). Ground: circuit 1051 goes from X5 pin 3 through splice J215 to ground G200 (BBM p. 991).

Microphone wiring (BBM):

- The left front microphone B24LF uses circuits 655 and 654 (p. 288).
- The right front microphone B24RF uses circuits 7043 and 7044. These circuits go to X5 pins 11 and 12 (pp. 289, 241).
- X5 pins 9 and 10 have two printed options (p. 241). Circuits 655 and 654 have the option string `- GF2- GF5- GFF+ IOK- UE1`. Circuits 5149 and 5152 (voice recognition audio) have the option string `IOK+ UE1`.
- K73 X1 has circuits 655 and 654 at pins 22 and 21. It has circuits 5149 and 5152 at pins 15 and 14 (p. 526).
- On a vehicle with UE1, the B24LF microphone thus goes to K73. K73 sends voice recognition audio to X5 pins 9 and 10. This path comes from the circuit numbers. The BBM has no schematic of it.
- The two microphone pairs go through inline connector X370A (p. 849).

### 1.2 X6 — as wired on the test vehicle

The receptacle has 29 cavities. The harness populates p9/10/13 only.

| Pin | Circuit | Function |
|-----|---------|----------|
| 9 / 10 | 4985 BU/WH / 4984 BU/YE | AUTOSAR CAN 5 ± (VIP/SDV1-GB, 29-bit). Amp-control serial data; radio end of the CAN 5 link to the Bose amplifier (T3 X3). Called "SER DATA 5" by the DPS gateway scan (`platform/vehicle_network.md`, Plane 1). |
| 13 | 24 GN/WH | Backup lamp control (input to the radio) |

Circuit 24 is an input to the radio. The K219 Lighting Control Module drives it from K219 X1 pin 3 when the backup lamps are on. The radio uses this voltage as the reverse signal for the rear camera (BBM pp. 61, 120, 121).

Speaker-level outputs (p1–6/8: LR+ 199, LF1+ 201, RF−1 117, RR− 115, LF−1 118, RF1+ 200, RR+ 46)
appear in the ALLDATA superset end view (`A11 Radio X6 (IOK)`). They are not wired on the test vehicle (see §1.4).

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

The BBM assigns circuits 7212/7213 to Ethernet Bus 5 and circuits 7230/7231 to Ethernet Bus 14 (BBM p. 171). No connector end view in the BBM contains these circuits. The Head-Up Display connectors P29 X1 and X2 contain no Ethernet circuit (BBM pp. 629-630). For all variants of this truck, the BBM shows no Bus 5 or Bus 14 wires to the radio.

Mate: harness connector 13529935 = Delphi/Aptiv drawing 33283033 ("TAXI ASM CONN 12 F CTS 050"),
12-way female CTS-050, male-plug shell with female sockets, CPA. Datasheet:
[`datasheets/Delphi_33283033_TAXI_12way_F_CTS050_A11-X11_mate.pdf`](../datasheets/Delphi_33283033_TAXI_12way_F_CTS050_A11-X11_mate.pdf).

**X11 p1/2 [?].** A T1 tap on p1/2 shows bidirectional traffic. It has the same VLAN trunk and the same 9016/49156 service allow-list as Bus 2 (p3/4), but the opposite PHY master/slave role. No GM circuit number is assigned to p1/2. Source (external archive, not in repo):
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` §14. The function is not confirmed.

The BBM shows X11 cavities 1 and 2 as not occupied (p. 250). K56 X3 shows two Ethernet Bus 2 pairs on an IOK vehicle: one pair at pins 9 and 10, and one pair at pins 7 and 8 (BBM p. 512). The BBM does not show the radio end of the second pair. The traffic on X11 p1/2 is probably the second Bus 2 pair from K56 X3 pins 7 and 8 (see Unverified).

### 1.4 Speaker-level cavities

The test-vehicle harness does not populate the X5/X6 speaker cavities (§1.1, §1.2). Audio goes to the amplifier on Ethernet Bus 6 (see [`audio.md`](audio.md)). ALLDATA has separate `Speakers (UQA)` and `Speakers (U95-UQF)` schematics.

### 1.5 As-wired datasets: vehicle vs bench

| Item | In-vehicle harness | Bench (OPU Wiring Tester + Emulator, GM 85633185, HMI 3.7–3.8) |
|------|--------------------|------------------------------------------------------------------|
| X5 | p1/3/9/10/11/12 | p1/3 only (Battery+, ground) |
| X6 | p9/10/13 | p9/10 only (CAN 5 ±, injected by emulator board) |
| X7 | FPD-Link to display | FPD-Link to display |
| X11 | Ethernet Buses 2/4/6 | Not populated |

Bench column source: `carplay/gm_pi/docs/07_BENCH_TEST_GUIDE.md` (GM_research). The bench has no AVB path to an amplifier.

CAN 5 (X6 p9/10): in the vehicle, the link goes to T3 X3 p11/12 (ALLDATA). On the bench, the emulator board drives CAN 5 to bring the radio up.

### 1.6 X7 / X8 connector identity

X7 (display) and X8 (USB) are the only 12-way HSAL-2 ports of the radio (§1 table). Both are 12-way male 2.0 mm HSAL-2. The keying color GY = display (13511515) and BK = USB (13545174). PCB silkscreen: `LVDS` (X7), `USB2.0` (X8) (PCB photo).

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

The code-to-signal mapping is [C] from schematics (ALLDATA *Antennas*). The assignment of a signal to a physical jack (left or right group) is unverified.

| Code | Color | Signal | Notes |
|------|-------|--------|-------|
| BK | Black | AM/FM antenna | |
| CU | Curry | SDARS / SiriusXM antenna | |
| BU | Blue | GPS/GNSS antenna | |
| GN | Green | DAB antenna | |
| BG | Beige | Wi-Fi antenna | Wi-Fi driver `bcmdhd.ko` (`Y181B_cleanroom/os/vendor/lib/modules/`) |
| OG | Orange | Camera coax video: from the K157 Video Processing Module to X9 (IOK), or from the rear camera to X5 (IOR) | The video coax at the radio is orange in the two variants (BBM pp. 242, 248). The black coax connectors are at the camera end (BBM p. 322). |

## 4. Stac64 Signal / Power / Network Headers

Circuit names and numbers are [C] from service diagrams. Cavity numbers differ by variant.

### 4.1 Power and ground

| Circuit | Wire (example) | Notes |
|---------|----------------|-------|
| Battery positive (IOK) | RD/YE 2340, 0.5 mm² | Fuse F32DR, 15 A, in junction block X51R. The feed leaves X51R X2 pin 27 and goes to A11 X5 pin 1 (BBM pp. 215, 219, 964). The same fuse supplies S76 on circuit 2340 and the USB receptacles on circuit 2640. |
| Battery positive (IOR) | RD/GY 2840, two cavities | Fuse F45DR, 15 A, label `RADIO LO` (BBM pp. 216, 234). |
| Signal ground | BK/WH 1051 | Circuit 1051 goes from A11 X5 pin 3 through splice J215 to ground G200. A22 X1 pin 8, X92IP X1 pin 3, T3 X1 pin 8, K73 X1 pin 4 and X83B X1 pin 3 use the same ground (BBM p. 991). |

The fuse F32DR connects directly to the B+ bus of X51R (BBM p. 964). The IOK connectors X5, X6 and X11 contain no ignition circuit, no accessory circuit and no wake circuit (BBM pp. 241, 243, 250).

The K9 Body Control Module is the power mode master, and the K56 gateway is the backup (BBM p. 1012). The radio gets the control of retained accessory power through serial data. Retained accessory power stops after approximately 10 minutes or when the driver door opens. The USB ports follow the radio (BBM p. 1016). Battery Saver Mode 3 shuts off the radio (BBM p. 1015).

### 4.2 Bus and network

| Circuit | Wire | Notes |
|---------|------|-------|
| AUTOSAR CAN (+) | BLU/WHT | GM VIP/SDV1-GB, 29-bit; CAN 5 series |
| AUTOSAR CAN (−) | BLU/YEL | Twisted pair with (+) |
| Ethernet Bus 2 ± | YEL / BLU (4758/4757) | Automotive Ethernet via the on-board switch: Marvell 88Q5050 on Y181 (`init.svc.ethmvlctrlmgr=running`, `gm_enum_{20251220,20260407,20260909}/raw/all_properties.txt`; `Y181B:vendor/etc/ethmvlctrl_globalB.cfg` `marvell_88q5050`); Broadcom on Y175 (`ethctrlmgr=running`) |
| Ethernet Bus 4 ± | BRN / GRY (7211/7210) | Same |
| Ethernet Bus 6 ± | YEL / GRN (7215/7214) | Same |

On the test vehicle, X6 populates only CAN 5 ± (p9, p10) and backup lamp control (p13) in a 29-way shell (§1.2).

### 4.3 Controls and audio-adjacent discretes

| Circuit | Wire | Notes |
|---------|------|-------|
| Backup lamp control | GN/WH 24 | Input to the radio from the K219 Lighting Control Module (§1.2) |
| Display 5 V reference, low reference, LCD enable, backlight enable, backlight dimming (circuits 11246, 11252, 11247, 11249, 11248) | BU/RD, BK/WH, GY/BU, GY/VT, BU/GN | IOR only. These circuits connect A11 X1 (IOR) to P53 X1 (BBM pp. 234, 634). No IOK connector contains them. |
| Radio switch power, buttons, volume, dimming (circuits 11233, 11245, 11235, 11234, 11244) | BN/WH, VT/WH, BU, GY/BN, BU/GY | IOR only. These circuits connect A11 X1 (IOR), P53 X1 and S192 (BBM pp. 234-235, 634, 730). No IOK connector contains them. |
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
- Identity of IOK X1 and X4 — needs: an end view or a jack inspection. The BBM and ALLDATA have no end view for these two designators.
- Camera coax terminates at an FPD-Link III DS90UB954-Q1 deserializer — needs: board marking or firmware string (0 hits for ds90u/ub954 in Y181B vendor/system).
- X11 p1/2 traffic is the second Ethernet Bus 2 pair from K56 X3 pins 7 and 8 (BBM p. 512) — needs: a continuity test or the retained pcap.
- Display backlight path is in-band over FPD-Link I2C (serializer → panel register `0x20`, write-gated by GHS) — needs: citation in `video/display_subsystem.md` to capture/firmware offset.
- The bench radio and display boot and operate on 12 V. The bench USB state is also unverified — needs: bench log.
- Keying alone prevents X7/X8 cross-mating — needs: physical test or Molex HSAL-2 keying specification citation.
- Location of ground G200 — needs: ALLDATA ground location view. The BBM does not give the location.
