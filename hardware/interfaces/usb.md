# USB Connector and Topology

Scope: X8 connector and cable, console USB receptacle wiring and topology.
Related: [`connectors.md`](connectors.md), [`display.md`](display.md),
[`../../analysis/platform_faq.md`](../../analysis/platform_faq.md) (§dabridge/UDC),
[`../../research/mdi2-bench-sessions/USB_ADB_SESSION_FINDINGS_2026-10-10.md`](../../research/mdi2-bench-sessions/USB_ADB_SESSION_FINDINGS_2026-10-10.md)(USB role switch, ADB reachability).

Confidence tags: **[C]** confirmed · **[?]** open.

ALLDATA paths are relative to `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/` (reference only).

## 1. X8 Connector and Cable — [C]

| Item | Value | Evidence |
|------|-------|----------|
| Radio connector | X8: 12-way M 2.0 mm HSAL-2, BK keying, OEM 13545174, "USB Serial Data" | ALLDATA `Diagrams/Connector Views/Component Connector End Views/A11 Radio X8 (IOK)`; BBM |
| Board silkscreen | `USB2.0` (black), contacts numbered 6…1 | PCB photo |
| Cavities | 12 drawn, 6 populated | ALLDATA `A11 Radio X8 (IOK)` |
| Bench cable | GM Molex PN `87813526`: HSAutoLink (radio) → male Mini-A USB plug | user-observed |
| Mating shell | Same shell type as X7 (GY); keying color differs ([`connectors.md`](connectors.md) §1.6) | ALLDATA X7/X8 end views |

### 1.1 Pin positions

Per-pin map of IOK X8: not published in ALLDATA or the BBM (X8 listed summary-only, `USB Serial Data`). Positions of VBUS, D+, D−, GND within the populated row: unknown.

### 1.2 Unpopulated cavities — [?]

Function of the 6 unpopulated cavities: unknown.

## 2. Console USB Receptacles — [C]

Source: ALLDATA `Diagrams/Connector Views/Component Connector End Views/X83B Audio-Video Receptacle X1…X3`, `X92IP … X1…X3`, `X92CD …`.

| Receptacle | RPO | Location | Data | Function |
|------------|-----|----------|------|----------|
| X83B Audio/Video Receptacle | UBC | Floor console | Yes (2× Mini-B, power) | Main / service |
| X92IP USB 2-Port Receptacle | UBJ | Instrument-panel lower | Yes (2× Mini-B, power) | Secondary |
| X92CD Dual Charge-Only Receptacle | UBI | Floor console rear | No (power, dimming, ground only) | Charge only |

Electrically X83B is downstream of X92IP on the daisy chain (§3). No ALLDATA connector view for X92CF exists in `GM_research/AllData`.

### 2.1 Receptacle connectors

| Receptacle | Conn | OEM P/N | Type | Carries |
|------------|------|---------|------|---------|
| X83B | X1 | 2035363-4 | 6-way F 0.64 Gen-Y (BK) | Power/control: Battery+, LED dimming, signal ground |
| | X2 | 13890926 | 5-way M 2.0 Mini-B USB (GY) | USB serial data |
| | X3 | 13890925 | 5-way M 2.0 Mini-B USB (BK) | USB serial data |
| X92IP | X1 | 13920633 | 6-way F 0.64 Gen-Y (BK) | Battery+ (2640 RD/VT), LED dimming (6817 YE), signal ground (1051 BK/WH) |
| | X2 | 111014-9501 | 5-way M 2.0 Mini-B USB (GY) | USB serial data |
| | X3 | VP000109 | 5-way M 2.0 Mini-B USB (BK) | USB serial data |
| X92CD | X1 | 2035363-4 | 6-way F 0.64 Gen-Y (BK) | LED dimming + ground only; no USB |

## 3. Topology (ALLDATA *Auxiliary Inputs (D07)*) — [C]

Source: ALLDATA `Accessories and Optional Equipment/Diagrams/Electrical (OE)/Radio-Navigation System Schematics (IOK)/Auxiliary Inputs (D07)`.

```
DATA (single USB link, daisy chain):
  A11 X8 (BK) ──USB──▶ X92IP X2 (GY) [IN, UBJ] ── A90 hub
  X92IP X3 (BK) [OUT] ──USB──▶ inline X226 ──▶ X83B X2 (GY) [IN, UBC] ── A90 hub
  X92IP upstream (on the radio); X83B downstream

POWER (parallel from fuse, not from the radio):
  B+ ─▶ F32DR 15 A (X51R IP junction block) ─▶ 2640 RD/VT ─┬─▶ X92IP X1 p1
                                      (J304/J337,           └─▶ X83B X1 p1   (X92CD by same pattern)
                                       inline X227 c29 / X210 c59)
  Ground: X92IP/X83B X1 p3 = 1051 BK/WH ─▶ G200 · Dimming: 6817 YE ─▶ each X1 p2
```

- Receptacle power: 2640 (Battery+, F32DR 15 A), 1051 (ground, G200), 6817 (dimming).
- The sheet shows one radio USB link (A11 X8) for the chain.
- X92IP X2 = IN (from radio), X3 = OUT (to X83B).
- Inline X226 is a real 5-way Mini-B connector (OEM 13699757 / VP000109). X227 (cav 29) and X210
  (cav 59) carry only the 2640 power feed.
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
- Bench: X8 wired to Micro-B/Type-A breakouts on the OPU emulator harness gives VBUS ~5 V but no device enumerates (mis-pinned D+/D− suspected) — needs: bench log/measurement record.
- Unpopulated X8 cavities form a second USB interface mapped to an xHCI host port (SoC has one device controller `dwc3.0.auto`; guest DSDT has no port objects) — needs: continuity probe with a device attached while watching `/sys/bus/usb/devices`.
- X92CF (USB 2-Port, floor console front, RPO UBD, fuse F26DR 10 A "SEO/USB CHARGE") is not equipped; vehicle RPOs are UBC/UBI/UBJ only — needs: vehicle RPO list citation.
- Each data receptacle is an active hub with internal `A90 Logic` controller; an unpowered hub passes no data; A90 fans IN to its Type-A/Type-C ports and forwards OUT — needs: ALLDATA D07 page citation of A90 or receptacle teardown.
- Native Linux node for MCP2200 is `/dev/ttyACM0` — needs: native-kernel log.
