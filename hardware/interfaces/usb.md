# USB Connector and Topology

Scope: X8 connector and cable, console USB receptacle wiring and topology.
Related: [`connectors.md`](connectors.md), [`display.md`](display.md),
[`../../analysis/platform_faq.md`](../../analysis/platform_faq.md) (§dabridge/UDC),
[USB role switching and ADB reachability](USB_ADB_SESSION_FINDINGS_2026-10-10.md).

Confidence tags: **[C]** confirmed · **[?]** open.

ALLDATA paths are relative to `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/` (reference only). BBM = `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`; BBM page numbers are PDF pages.

## 1. X8 Connector and Cable — [C]

| Item | Value | Evidence |
|------|-------|----------|
| Radio connector | X8: 12-way M 2.0 mm HSAL-2, BK keying, OEM 13545174, "USB Serial Data" | ALLDATA `Diagrams/Connector Views/Component Connector End Views/A11 Radio X8 (IOK)`; BBM |
| Board silkscreen | `USB2.0` (black), contacts numbered 6…1 | PCB photo |
| Cavities | 12 drawn, 6 populated | ALLDATA `A11 Radio X8 (IOK)` |
| Bench cable | GM Molex PN `87813526`: HSAutoLink (radio) → male Mini-A USB plug | user-observed |
| Mating shell | Same shell type as X7 (GY); keying color differs ([`connectors.md`](connectors.md) §1.6) | ALLDATA X7/X8 end views |

### 1.1 Pin positions

ALLDATA and the BBM do not give a per-pin map of IOK X8. The X8 entry is a summary only, `USB Serial Data` (BBM p. 246). The positions of VBUS, D+, D− and GND in the populated row are unknown.

On the IOR radio, connector X4 is a 12-way HSAL-2 (BK) that carries display LVDS and USB. Its USB circuits are on cavities 7 (supply), 9 (data +), 10 (data −) and 12 (low reference) (BBM p. 240). This map applies to IOR X4 only. No source gives the IOK X8 map.

### 1.2 Unpopulated cavities — [?]

Function of the 6 unpopulated cavities: unknown.

## 2. Console USB Receptacles — [C]

Source: ALLDATA `Diagrams/Connector Views/Component Connector End Views/X83B Audio-Video Receptacle X1…X3`, `X92IP … X1…X3`, `X92CD …`.

| Receptacle | RPO | Location | Data | Function |
|------------|-----|----------|------|----------|
| X83B Audio/Video Receptacle | UBC | Floor console | Yes (2× Mini-B, power) | Main / service |
| X92IP USB 2-Port Receptacle | UBJ | Instrument-panel lower | Yes (2× Mini-B, power) | Secondary |
| X92CD Dual Charge-Only Receptacle | UBI | Floor console rear | No (retained accessory power, dimming, ground only) | Charge only |

Electrically, X83B is downstream of X92IP on the daisy chain (§3). No ALLDATA connector view for X92CF exists in `GM_research/AllData`.

### 2.1 Receptacle connectors

| Receptacle | Conn | OEM P/N | Type | Carries |
|------------|------|---------|------|---------|
| X83B | X1 | 2035363-4 | 6-way F 0.64 Gen-Y (BK) | Power/control: Battery+, LED dimming, signal ground |
| | X2 | 13890926 | 5-way M 2.0 Mini-B USB (GY) | USB serial data |
| | X3 | 13890925 | 5-way M 2.0 Mini-B USB (BK) | USB serial data |
| X92IP | X1 | 13920633 | 6-way F 0.64 Gen-Y (BK) | Battery+ (2640 RD/VT), LED dimming (6817 YE), signal ground (1051 BK/WH) |
| | X2 | 111014-9501 | 5-way M 2.0 Mini-B USB (GY) | USB serial data |
| | X3 | VP000109 | 5-way M 2.0 Mini-B USB (BK) | USB serial data |
| X92CD | X1 | 2035363-4 | 6-way F 0.64 Gen-Y (BK) | Retained accessory power (4701 VT) on pin 1, LED dimming (6817 YE) on pin 2, ground (1350 BK) on pin 3; no USB (BBM p. 781) |

## 3. Topology (ALLDATA *Auxiliary Inputs (D07)* and BBM) — [C]

Sources:

- ALLDATA `Accessories and Optional Equipment/Diagrams/Electrical (OE)/Radio-Navigation System Schematics (IOK)/Auxiliary Inputs (D07)`: the USB data chain, the A90 blocks, fuse F32DR, circuit 2640, splices J304 and J337, inline X210 cavity 59, inline X226, and circuits 1051 and 6817. The sheet does not show X92CD.
- BBM: inline X227 cavities 6, 48 and 52, inline X211 cavity 48, and the X92CD feed (KR76, F26DR, circuits 4701 and 1350). The list below the diagram gives the pages.
- The two sources give different X227 cavities for circuit 2640. The ALLDATA sheet shows cavity 29. The BBM shows cavity 6 (pp. 824, 827). The diagram uses the BBM value (see Unverified).

```
DATA (single USB link, daisy chain):
  A11 X8 (BK) ──USB──▶ X92IP X2 (GY) [IN, UBJ] ── A90 hub
  X92IP X3 (BK) [OUT] ──USB──▶ inline X226 ──▶ X83B X2 (GY) [IN, UBC] ── A90 hub
  X92IP upstream (on the radio); X83B downstream

POWER (parallel from fuse, not from the radio):
  B+ ─▶ F32DR 15 A (X51R X1 p4) ─▶ 2640 RD/VT ─▶ J304 ─┬─▶ inline X210 c59 ─▶ X92IP X1 p1
                                                         └─▶ inline X227 c6 (BBM) ─▶ X83B X1 p1
  B+ ─▶ relay KR76 ─▶ F26DR 10 A (X51R X1 p6) ─▶ 4701 VT ─▶ inline X227 c48 ─▶ X92CD X1 p1 (BBM)
  Ground: X92IP/X83B X1 p3 = 1051 BK/WH ─▶ G200 · Dimming: 6817 YE ─▶ each X1 p2
```

- X92IP and X83B power: circuit 2640 is Battery+ (F32DR 15 A), circuit 1051 is ground (G200) and circuit 6817 is dimming (BBM pp. 215, 964, 991).
- Circuit 2640 goes through inline X210 cavity 59 to X92IP and through inline X227 cavity 6 to X83B (BBM pp. 811, 824, 964). With RPO K4C, splice J337 is between X227 and X83B.
- The X83B ground goes through inline X227 cavity 52 and inline X211 cavity 48 to G200 (BBM p. 991).
- X92CD power: the Accessory Time Delay Cutoff Relay KR76 and fuse F26DR (10 A) supply circuit 4701 (retained accessory power). The X92CD ground is circuit 1350 (BBM pp. 781, 964, 984).
- The same fuse F32DR supplies the radio on circuit 2340 ([`connectors.md`](connectors.md) §4.1).
- The ALLDATA sheet shows one radio USB link (A11 X8) for the chain.
- X92IP X2 = IN (from radio), X3 = OUT (to X83B).
- Inline X226 is a real 5-way Mini-B connector (OEM 13699757 / VP000109). X227 (cavity 6) and X210
  (cavity 59) carry the 2640 power feed. They do not carry USB data.
- X83B X3 destination: not shown.

## 4. On-Board USB-UART

| Item | Value | Evidence |
|------|-------|----------|
| Device | VID/PID 1240/223 (0x04d8/0x00df), "MCP2200 USB Serial Port Emulator" | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/dumpsys_usb.txt:268-274` |
| AAOS node | `/dev/ttyACM1`, SELinux label `sxm_device` | `Y181B_cleanroom/os/product/etc/selinux/product_file_contexts:20` |

See [`../module/identity_bom.md`](../module/identity_bom.md) §4.2.

## 5. Sources

- ALLDATA Component Connector End Views: A11 X8, X92IP X1–X3; ALLDATA *Auxiliary Inputs (D07)*.
- GM Electrical Body Builder Manual (IOK X8 summary entry).
- GM Molex cable `87813526` (user-observed).
- PCB photo: X8 silkscreen `USB2.0`.

## Unverified

- 6 populated X8 pins in every known cable (bench cable and in-vehicle harness); 4 of them are VBUS, D+, D−, GND — needs: meter continuity of the 6-pin cable.
- Service cable PN 23103558 "USB Data Cable HMI to Center" — needs: GM parts catalog citation.
- Bench: X8 is wired to Micro-B/Type-A breakouts on the OPU emulator harness. This gives VBUS ~5 V, but no device enumerates (mis-pinned D+/D− suspected) — needs: bench log/measurement record.
- Unpopulated X8 cavities form a second USB interface mapped to an xHCI host port (the SoC has one device controller `dwc3.0.auto`; the guest DSDT has no port objects) — needs: continuity probe with a device attached while watching `/sys/bus/usb/devices`.
- X92CF (USB 2-Port, floor console front, RPO UBD) is not installed, and the vehicle RPOs are UBC/UBI/UBJ only — needs: vehicle RPO list citation. The BBM puts X92CF on fuse F32DR, 15 A (p. 215).
- Each data receptacle is an active hub with an internal `A90 Logic` controller. An unpowered hub passes no data. A90 sends the IN signal to its Type-A/Type-C ports and forwards the OUT signal — needs: ALLDATA D07 page citation of A90 or receptacle teardown. The BBM uses the label "A90 Logic" for the logic block inside A22 Radio Control (pp. 120-121). The label is not specific to a USB hub.
- Circuit 2640 uses cavity 6 of inline X227. The ALLDATA *Auxiliary Inputs (D07)* sheet shows cavity 29 at X227. The BBM shows circuit 2640 in cavity 6 and shows cavities 28 and 29 as not occupied (pp. 824, 825, 827). The ALLDATA X227 end views agree with the BBM (`Diagrams/Connector Views/Inline Harness Connector End Views/X227 Front Floor Console Wiring Harness to Body Wiring Harness (D07)/README.md:54,70`) — needs: a continuity test at inline X227.
- Native Linux node for MCP2200 is `/dev/ttyACM0` — needs: native-kernel log.
