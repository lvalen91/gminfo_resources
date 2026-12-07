# Connector Map Index

## Module Identity (this connector set)

| Field | Value | Evidence |
|-------|-------|----------|
| ECU address | `$80` (A11 Radio) | `GM_research/aaos/gm_aaos/2024_Silverado_ICE/hardware/photos/DPS_Radio_Info.png` (DPS ECU Data) |
| Base Model | 84999439 | same |
| End Model | 85086705 | same |

Full identity fields: [`module/identity_bom.md`](module/identity_bom.md).

Confidence key: **[C]** confirmed against schematic circuit names/numbers or teardown silicon · **[I]** inferred from FAKRA color convention / pin count / harness shape. Connector designators (`X1`…`X11`) and populated cavities differ by RPO/trim (ALLDATA connector end views list separate IOK/IOR articles, e.g. `A11 Radio X6 (IOK)` and `A11 Radio X6 (IOR)`).

## Topic index

| Topic | Document |
|-------|----------|
| Module identity, RPO manifest, board architecture, BOM | [`module/identity_bom.md`](module/identity_bom.md) |
| IOK per-cavity table (X5-X11), rear-panel layout, FAKRA color codes, Stac64 headers, designator cross-reference | [`interfaces/connectors.md`](interfaces/connectors.md) |
| Radio-amplifier signal chain, Ethernet Bus 6 / CAN 5 wiring, T3 pinouts | [`interfaces/audio.md`](interfaces/audio.md) |
| Display/camera link, X7, A22 Radio Control module, X7-vs-X8 identity | [`interfaces/display.md`](interfaces/display.md) |
| X8 connector, console USB receptacles, daisy chain (ALLDATA *Auxiliary Inputs (D07)*), on-board USB-UART | [`interfaces/usb.md`](interfaces/usb.md) |
| ADB role switch | `research/mdi2-bench-sessions/USB_ADB_SESSION_FINDINGS_2026-10-10.md`, `analysis/platform_faq.md` |

## See also
- [`teardown.md`](teardown.md) — board-level silicon and internal signal chains.
- [`platform/vehicle_network.md`](../platform/vehicle_network.md) — vehicle CAN + Ethernet network map.
- [`platform/ota_programming_roles.md`](../platform/ota_programming_roles.md) — module programming / OTA.

## Unverified

- GM Service P/N 3765210 — needs: a source showing this number (absent from `DPS_Radio_Info.png` module-ID list and all searched roots).
