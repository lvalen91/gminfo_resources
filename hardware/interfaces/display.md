# Display and Camera Path

Scope: display signal chain, X7 link, A22 Radio Control module, camera video input (X9).
Related: [`connectors.md`](connectors.md), [`usb.md`](usb.md) (X8, same shell type),
[`../module/identity_bom.md`](../module/identity_bom.md), `../../video/display_subsystem.md`.

`ENUM` = `evidence/enumeration/Y181/{apr2026,jun2026}/raw/`. ALLDATA paths are relative to `GM_research/AllData/2024 Chevy Truck Silverado 2500 4WD V8-6.6L/Diagrams/Connector Views/Component Connector End Views/` (reference only); BBM = `GM_research/AllData/24_Silverado_2500-3500HD_Body_Builder_Manual_2023May11.pdf`.

## 1. Signal Chain

```
Intel A3960 GPU (HD Graphics 505)
  → HWC (ro.hardware.hwcomposer=broxton)
  → FPD-Link III serializer (part: unverified)
  → X7 (board silkscreen "LVDS", GY 12-way HSAL-2)
  → A22 Radio Control: panel CMN DD134IA-01B, 2400×960 @ 60 Hz
```

| Element | Evidence |
|---------|----------|
| GPU HD Graphics 505 | [`../specs.md`](../specs.md) GPU row |
| HWC `broxton` | `ENUM/jun2026/raw/all_properties.txt:329` |
| X7 → A22 X2 circuits | BBM; ALLDATA `A11 Radio X7 (IOK)` |
| Panel, mode | `ENUM/jun2026/raw/display_info.txt:26,49` |

Service diagram label for the link: "LVDS / INFOTAINMENT DISPLAY SIG" (ALLDATA).

## 2. X7 Connector

| Item | Value | Evidence |
|------|-------|----------|
| Connector | 12-way M 2.0 mm HSAL-2, GY keying, OEM 13511515 | ALLDATA `A11 Radio X7 (IOK)` |
| Board silkscreen | `LVDS` (grey), contacts numbered 6…1 | PCB photo |
| Shell | Same shell type as X8 (USB, BK); keying color differs ([`connectors.md`](connectors.md) §1.6) | ALLDATA X7/X8 end views |
| Display power | A22 X1: battery positive on pin 1, ground on pin 8. The IOK harness has no display control discretes ([`connectors.md`](connectors.md) §4.3). | BBM p. 255 |

## 3. A22 Radio Control — [C] link

Source: BBM; ALLDATA `A11 Radio X7 (IOK)`, `A22 Radio Control X1 (IOK)`, `A22 Radio Control X2 (IOK)`.

| Circuit | Function | A11 X7 (IOK) pin | A22 X2 (IOK) pin |
|---------|----------|------------------|------------------|
| 7853 | Center Stack LVDS low reference | 1 | 1 |
| 7854 | Center Stack LVDS signal [+] | 2 | 2 |
| 7855 | Center Stack LVDS signal [−] | 3 | 3 |
| 7847 | Center Stack LVDS 2 low reference | 4 | 6 |
| 7848 | Center Stack LVDS 2 signal [+] | 5 | 4 |
| 7849 | Center Stack LVDS 2 signal [−] | 6 | 5 |

- These six circuits appear only at A11 X7 and A22 X2 in the 1028-page BBM.
- A11 X7: 12-way HSAL-2 (GY), OEM 13511515. A22 X2: 6-way M HSAL-2 (BK), OEM 13522802.
- A22 X1 (8-way Mini-50, OEM 35068228): Battery+ p1 (1340 RD/WH), signal ground p8 (1051 BK/WH). Fuse F30 (SDM/AOS, 10 A).
- The BBM schematics show the P7 Display and a logic block inside A22 Radio Control. The LVDS cable connects A11 X7 (GY) to A22 X2 (BK) (BBM pp. 120-121). The BBM does not show the touch sensor.

## 4. Runtime-Identified Components

| Item | Value | Evidence |
|------|-------|----------|
| Panel | CMN DD134IA-01B, productId 41268, 2400×960, 60.001 fps | `ENUM/jun2026/raw/display_info.txt:26,49` |
| Panel size | 13.4 in. RPO URD is the 13.4 in, 2400×960 infotainment display. It is the only 2400×960 display option in the BBM RPO list. | BBM p. 14 |
| Density | 200 (`ro.sf.lcd_density`) | `ENUM/jun2026/raw/all_properties.txt:412` |
| Touch driver | `atmel_mxt_ts` loaded; `irq/145-atmel_m` thread | `ENUM/apr2026/raw/kernel_modules.txt:13`; `ENUM/apr2026/raw/processes.txt:123` |
| `/dev/i2c-7` | `crw-rw---- system system` | `ENUM/jun2026/raw/i2c_devices.txt` |
| Mesa | 21.1.5 (git-4bdd81676b) | `strings Y181B_cleanroom/os/vendor/lib64/dri/gallium_dri.so` |
| OpenGL ES | 3.2 (`ro.opengles.version=196610`) | `ENUM/jun2026/raw/all_properties.txt:347` |
| Vulkan HAL | `ro.hardware.vulkan=broxton` | `ENUM/jun2026/raw/all_properties.txt:332` |

## 5. Backlight

For the backlight control path, see `video/display_subsystem.md`. The IOK harness has no LCD enable, backlight enable or backlight dimming circuit. Those circuits are on the IOR harness only ([`connectors.md`](connectors.md) §4.3).

## 6. Camera Input (X9)

X9: 1-way F coax (OG), OEM 33340320, Video Processing Module coax video (ALLDATA `A11 Radio X9`; [`connectors.md`](connectors.md) §1).

With RPO UV2, each camera connects to the K157 Video Processing Module by a coax cable. K157 sends one processed image to the radio. It uses a different coax cable, from K157 X3 to A11 X9 (BBM pp. 121, 123). The radio has one coax video input. Without UV2, the rear camera connects directly to the radio. The radio supplies camera power through the coax (BBM pp. 120, 122). The BBM names the camera circuits at K157 "LVDS coaxial" signals (pp. 548-551). It does not name the signal type on X9.

The BBM RPO list defines UV2 as 360-degree vision (mono, HD digital), UVN as the cargo bed camera and TRG as the trailer inside rear view (BBM p. 14). The cargo bed camera connects to K157 X4. The trailer cameras connect to K157 X5 through the tow receptacle X88B (BBM pp. 121, 548-549).

## 7. Sources

- ALLDATA IOK connector views (A11 X7, X9; A22 X1, X2); BBM.
- PCB photo: X7 silkscreen `LVDS`.
- `evidence/enumeration/Y181/{apr2026,jun2026}/raw/`; `video/display_subsystem.md`; `hardware/specs.md`.

## Unverified

- Serializer is TI DS90UH949-Q1 — needs: legible board marking photo or firmware string (0 hits for ds90u/uh949/fpd-link in Y181B vendor/system).
- HWC 2.1, triple-buffered, VSYNC 16.67 ms — needs: dumpsys SurfaceFlinger.
- Link is FPD-Link III over one cable, not parallel LVDS; two pairs (LVDS, LVDS 2) carry the panel as dual link — needs: serializer identification and link configuration from firmware/log.
- A22 contains the touch sensor — needs: A22 inspection or service description.
- Touch controller at i2c bus 7, address 0x4B — needs: sysfs device path or dmesg showing `7-004b`.
- Vulkan 1.1.0 — needs: dumpsys/vulkaninfo or `ro.vulkan` property capture.
- LT3899 dual boost LED driver is the backlight driver, panel-side — needs: board/panel inspection.
- Live backlight path is an in-band I2C write (panel register `0x20`, faceplate controller `0x12`) over the FPD-Link I2C, write-gated by GHS; no SoC-side backlight driver — needs: capture/firmware offset cited in `video/display_subsystem.md`.
- Camera path coax → FPD-Link III → TI DS90UB954-Q1 → CSI-2 → A3960 ISP; video is not analog composite — needs: board marking or firmware string (0 hits in Y181B vendor/system/GHS isys strings).
- GHS drives the backup/surround overlay so the camera works during an Android reboot — needs: runtime observation log or GHS binary analysis.
