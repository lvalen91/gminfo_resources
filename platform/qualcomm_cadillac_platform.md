# Qualcomm/Cadillac Platform (SA8155P)

Scope: this document describes the newer GM Global-B radio (Qualcomm SA8155P under QNX; Cadillac Lyriq). It shows how this radio differs from the Intel Apollo Lake gminfo37 / A11 Silverado radio of this repo. This repo has **no** Qualcomm hardware teardown or CAN-security capture. Therefore everything here is **[X]** = external, single-source, and unverified against our own hardware.
Evidence tag: [X] throughout. Bibliography and licenses: [external_references.md](external_references.md) section 2.

Related: [hardware_specs.md](../hardware/specs.md), [boot_chain.md](boot_chain.md), [security.md](security.md), [vehicle_network.md](vehicle_network.md), [ota_programming_roles.md](ota_programming_roles.md), [external_references.md](external_references.md), [../hardware/connectors.md](../hardware/connectors.md)

Sources: Snipesy / Surreal Development, *"Rooting the Cadillac Part 1: Lay of the Land"* (2026-08-15) and *"The ABCs of Global B"* (2026-06-16, CC0 1.0). The full URLs and licenses are in [external_references.md](external_references.md). The primary vehicles are a 2025 Cadillac Lyriq (Qualcomm) and a 2023 Chevy Colorado (Intel).

## Platform split (Intel -> Qualcomm)

| | Intel radio (this repo) | Qualcomm radio (this doc) [X] |
|---|---|---|
| Vehicles | lower-trim Silverado/Sierra, 2023 Colorado | Cadillac Lyriq, newer GM lineup |
| App SoC | Intel Atom x7-A3960 (Apollo Lake) | **Qualcomm Snapdragon SA8155P** |
| Hypervisor | GHS INTEGRITY (Type-1) | **QNX** mini-hypervisor |
| Host OS | (GHS partitions) | **QNX** - safety-critical: speedo, cameras, lights |
| Guest | Android 12 AAOS w/ GAS | **AAOS w/ GAS** |
| Status | Author states Intel exited automotive in 2025, making this platform legacy **[X] unverified** (see below) | GM's forward platform (OTA focus) |

- The GM AAOS variant is **AAOS w/ GAS**. This is Android Automotive in partnership with Google for **Google Automotive Services**. **AAOS is not Android Auto** (the phone-projection product).
- **Intel-exit claim [X, unverified].** The statement that Intel discontinued its automotive offerings rests solely on the author (*ABCs of Global B*: "Intel scuttled their entire automotive offerings in 2025"). The same statement says that Qualcomm is therefore the GM forward platform on all head units. This repo does not verify it. The "legacy" status in the Intel column is an external assertion, not a repo finding.

## Radio internal architecture

The board has two primary CPUs. The division of labour is the same as on the Intel board:

- **RH850 "VIP" MCU** - power management, reset/watchdog, and **CAN** comms (vehicle state, SDGM handshakes). The VIP role is the same as on the Intel board of this repo. The deep-sleep / CAN-phy-wake / sub-mA behavior is documented once in [hardware_specs.md](../hardware/specs.md) / [vip_ipc_ghs.md](vip_ipc_ghs.md) (source: [external_references.md](external_references.md) section 2.1). This document does not repeat it.
- **SA8155P SOC** - runs Android. It is DisplayPort-capable. It is a smartphone-class Snapdragon with extra pins/PCIe. It boots the AAOS guest under the QNX host.
- **Ethernet switch** - the automotive-Ethernet channels to the radio. The role is the same as the BCM89551 / 88Q5050 on the Intel board. The variant depends on the hardwareid (see [ethernet_networking.md](ethernet_networking.md)).
- **SDGM** connects the vehicle networks together and is the anti-theft handshake anchor. For Global B provisioning, see [ota_programming_roles.md](ota_programming_roles.md) and [external_references.md](external_references.md) section 3. The SDGM/CGM/SGM naming caveat is in the same section.
- **Telematics module** - the internet uplink and the actual OTA downloader. It is not critical to radio function. Wi-Fi is on-board (a trace). It is not a separate module on this unit.

## Display

- **33-inch diagonal "9K" FALD** (Full Array Local Dimming) panel - it behaves as one panel but is physically **two panels presented as one**. Cadillac consolidates two panels into one. The Chevy Equinox runs the same system as two separate screens. This explains the 12/14-pin connectors that are only half-populated. GM markets the panel by the diagonal inch and the "9K"/"8K" brand. The panel is **Innolux, QNX-driven**.
- **Link:** the SOC emits **DP 1.4**. A converter changes it to **FPD-Link IV** over 2 twisted pairs. A second converter changes it back to DP 1.4 at the screen (the screen uses it like a normal PC monitor). FPD-Link IV carries an **I2C side channel** for **brightness** and **touch**.
- **No parts-pairing on the screen** - a Lyriq screen works on any radio with a similar screen. The mounting plastics differ.

## Board BOM (2025 Lyriq unit)

The board has **no silkscreen**. The author reports these components:

- Qualcomm SA8155P module + **2x 6 GB Micron LPDDR4X**, 2x PMICs
- **RH850/F1x** variant (VIP)
- **128 GB UFS** NAND
- Molex **HSAL2** (High-Speed AutoLink II) - 12-pin gray, 14-pin black
- **Aptiv AMEC 050**, Molex **stAK50h**

> The A11 board of this repo has **8 GB LPDDR4** (4x Micron), **64 GB eMMC**, and RH850/**F1K**. The RAM type and size, the storage, and the MCU variant differ from the Qualcomm Lyriq unit, so the two are distinct platforms. (The Molex HSAL2 / stAK50h connector families also appear on the A11 harness, but as different shells. See [../hardware/connectors.md](../hardware/connectors.md).)

## Boot and VIN gate (summary; details live in the linked docs)

- **VIN is effectively the only boot gate.** When the correct VIN is present, the radio boots (with minor errors). The VIN is **broadcast on CAN**. The author cites IDs **`0x712`, `0x75F`, `0x49B`**. There is **no security on the VIN**. The radio gives its own VIN over normal UDS diagnostic CAN. The VIN can then be re-broadcast immediately. (Repo note: the standard VIN read is `$22 F190` ReadDataByIdentifier. The article says only "over normal UDS" and does not name the DID.) *These arbitration IDs are Cadillac captures. This Silverado uses `0x80`/`0x45` diagnostic addressing (see [vehicle_network.md](vehicle_network.md)). Do not assume that the IDs carry over.*
- **Wrong VIN -> "Theft Locked"** overlay on the Android side. The author works around this overlay, and the unit runs. The radio still shows safety-critical data (speed, airbag and warning lights) in fault conditions. (Our Intel VIP shows the analogous `Theftlocked Active` / `evTheftlockedCleared` states. See the external `VIP_BOOT_CONTROL_ANALYSIS.md` notes, which are not in this repository.)
- **Bootloader locked from factory (efuses burned).** An overwrite of the images only partially bricks the unit. Per-module secure boot + HSM/TEE means that an end-to-end aftermarket fix needs physical chip-level work on *every* module. This is consistent with the Intel secure-boot findings of this repo.

Pointers: for the Intel boot flow and boot modes, see [boot_chain.md](boot_chain.md). For secure-boot / locked-radio verdicts, see [security.md](security.md). For gateway/diagnostic addressing and the SecOC plane, see [vehicle_network.md](vehicle_network.md).

## See also

- [vehicle_network.md](vehicle_network.md) - SecOC CAN authentication (Plane 1a) and the VLAN-502 CAN-over-Ethernet mirror, both from the same surrealdev source.
- [ota_programming_roles.md](ota_programming_roles.md) - Global B provisioning, SDAC/U1962, SPS/DPS economics, GM cloud-auth composition (ABCs of Global B; external summary in [external_references.md](external_references.md) section 3).
- [hardware_specs.md](../hardware/specs.md) / [security.md](security.md) - the Intel-platform counterparts.

## Open conflicts

There are no conflicts between our sources. The Intel-exit claim is an unverified external assertion (tagged [X] above). It is not a conflict.

## Unverified

Every claim in this doc is **[X]** external and single-source (Snipesy / Surreal Development). The claims describe the Qualcomm SA8155P / Cadillac Lyriq platform. No claim is confirmed on the Intel Apollo Lake A11 Silverado hardware of the owner. To confirm any item against owned hardware, a Qualcomm-platform teardown, a firmware image, or a CAN/security capture is necessary. The Intel-automotive-exit claim rests solely on the author.
