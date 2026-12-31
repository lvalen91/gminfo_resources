# Board Map & Photos

This is a photo set of the GM Info 3.7 board (Harman carrier, Intel Atom A3960, Renesas RH850/F1K VIP).
The PNG chunks are `IHDR`/`IDAT`/`IEND` only (two close-ups add `iDOT`, one `cICP`). The files have no `eXIf`/`tEXt`/`iTXt` chunks. The photos keep the hardware markings and serial numbers.
For more data, see `../../module/identity_bom.md` (BOM) and `../../connectors.md`.

## Board map reference images

`board_map.json` holds the component overlay coordinates (`x`/`y`/`w`/`h` as % of the image). `board_map_editor.html` loads these files:

| File | Shows |
|---|---|
| `photos/Top_CPU-Side.png` | Carrier board, top face — CPU side |
| `photos/Bottom_VIP-Side.png` | Carrier board, bottom face — VIP side |

## `photos/`

### Full-board shots
| File | Shows |
|---|---|
| `Top_CPU-Side.png` | Full carrier top (CPU side) |
| `Bottom_VIP-Side.png` | Full carrier bottom (VIP side) |

### Composite montages
| File | Shows |
|---|---|
| `MONTAGE_TOP_CPU-side.png` | Stitched montage, top/CPU side |
| `MONTAGE_BOTTOM_VIP-side.png` | Stitched montage, bottom/VIP side |

### Quadrant tiles — top (CPU side)
| File | Shows |
|---|---|
| `Top-UpperLeft.png` | Top face, upper-left quadrant |
| `Top-UpperRight.png` | Top face, upper-right quadrant |
| `Top-LowerLeft.png` | Top face, lower-left quadrant |
| `Top-LowerRight.png` | Top face, lower-right quadrant |

### Quadrant tiles — bottom (VIP side)
| File | Shows |
|---|---|
| `Bottom-UpperLeft.png` | Bottom face, upper-left quadrant |
| `Bottom-UpperRight.png` | Bottom face, upper-right quadrant |
| `Bottom-LowerLeft.png` | Bottom face, lower-left quadrant |
| `Bottom-LowerRight.png` | Bottom face, lower-right quadrant |

### IC close-ups
| File | Shows |
|---|---|
| `CPU-closeup.png` | Marking `INTEL ATOM A3960 SREKE`, `J238G327`, `72MS459202251` (S-spec REKE = A3960 F-1, Intel 336256 Table 5) |
| `rh850_vip_region_on_board.png` | Renesas RH850/F1K VIP, markings `15873`, `TM52176`, `3TC 2251`, with nearby EEPROM; package/part detail: [`vip_mcu.md` §1](../../module/vip_mcu.md#1-package-and-identification) |
| `eeprom_m24c64_microscope.png` | ST M24C64 EEPROM, markings `464RQ`, ST logo, `K228` |
| `eeprom_on_xgecu_programmer.png` | Same EEPROM on an XGecu programmer (SOP28→DIP adapter) |

## Unverified

- M24C64 is the VIP EEPROM / MEC store. Only the RH850 VIP reads and writes it. Android requests the EEPROM content from the VIP (owner-observed; VIP_APP I²C transfer functions `FUN_000db7ee`/`FUN_000db8e2`, device byte `0xA0` at file `0x4B706`). No independent probe of the physical I²C routing to the chip exists — needs: bench continuity check or `i2cdetect` / `0x50` probe.
