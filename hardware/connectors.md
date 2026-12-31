# Connector Map Index

## Module Identity (this connector set)

| Field | Value | Evidence |
|-------|-------|----------|
| ECU address | `$80` (A11 Radio) | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/hardware/photos/DPS_Radio_Info.png` (DPS ECU Data) |
| Base Model | 84999439 | same |
| End Model | 85086705 | same |

GM service P/N `3765210`, Harman assembly P/N `91.UMAF2HG.GS6FAAG`, HWID `ZQ68GEC80317` and EC-Index 20 are legible on the module label in [`schematics/board_map/photos/Top_CPU-Side.png`](schematics/board_map/photos/Top_CPU-Side.png). Full identity fields: [`module/identity_bom.md`](module/identity_bom.md).

Confidence key:
- **[C]** means confirmed against schematic circuit names/numbers or teardown silicon.
- **[I]** means inferred from FAKRA color convention, pin count, or harness shape.

Connector designators (`X1`…`X11`) and populated cavities differ by RPO and trim. The ALLDATA connector end views list separate IOK and IOR articles, for example `A11 Radio X6 (IOK)` and `A11 Radio X6 (IOR)`.

## Topic index

| Topic | Document |
|-------|----------|
| Module identity, RPO manifest, board architecture, BOM | [`module/identity_bom.md`](module/identity_bom.md) |
| IOK per-cavity table (X5-X11), rear-panel layout, FAKRA color codes, Stac64 headers, designator cross-reference | [`interfaces/connectors.md`](interfaces/connectors.md) |
| Radio-amplifier signal chain, Ethernet Bus 6 / CAN 5 wiring, T3 pinouts | [`interfaces/audio.md`](interfaces/audio.md) |
| Display/camera link, X7, A22 Radio Control module, X7-vs-X8 identity | [`interfaces/display.md`](interfaces/display.md) |
| X8 connector, console USB receptacles, daisy chain (ALLDATA *Auxiliary Inputs (D07)*), on-board USB-UART | [`interfaces/usb.md`](interfaces/usb.md) |
| ADB role switch | `hardware/interfaces/USB_ADB_SESSION_FINDINGS_2026-10-10.md`, `analysis/platform_faq.md` |

## See also
- [`teardown.md`](teardown.md) — board-level silicon and internal signal chains.
- [`platform/vehicle_network.md`](../platform/vehicle_network.md) — vehicle CAN + Ethernet network map.
- [`platform/ota_programming_roles.md`](../platform/ota_programming_roles.md) — module programming / OTA.
