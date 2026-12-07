# A11 CSM Calibration Slot Map

UDS-slot (02–0F) → part-number → content map for the stock A11 LTZ CSM calibration set of the
gminfo37 radio (`0x80`). Fourteen signed CSM calibration containers, one per slot, plus a fifteenth
file (`85577468`) that is the SPS programming-sequence utility, not a calibration.

Not here: the 404-entry slot04 catalog ([`calibration_glossary.md`](calibration_glossary.md)); the
write mechanism, trial log, signature/verification ([`CANABLE_CALIBRATION_BENCH_TRIALS.md`](CANABLE_CALIBRATION_BENCH_TRIALS.md),
[`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md)); byte-level
checksum/edit mechanics ([`CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md`](CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md));
EEPROM/MEC layout ([`EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`](EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md)).

Evidence: `../../tools/mdi2_client/mdi2/ltz_reference_manifest.py` (pinned per-slot
`TrustedContainer(slot, part, sha256)`), `../../tools/mdi2_client/mdi2/calibration_payloads.py`
(`slot = data[3]`), `../../evidence/dps-logs/A11_CSM_x80.Txt` (DPS GCI readback),
DPS Archive Creator part list (not bundled: `reference/gm-programming/tis2web.txt`).

## Resolution method

Each container: `outer gzip → CSM container → inner gzip at 0x368 → CalOvride XML`. The override XML
carries `CalID` + `Version` + one typed value; it contains no calibration names. Names/groups/
descriptions below are resolved by exact CalID match against the GIS-646 CalDef database
(Info3.7/3.8 V7.0.8, 19 April 2023,
`../../reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/` (not bundled: `reference`)),
cross-checked against `AllCalSets`/`EnumSets` of the Y177/Y181 `CalSets.db` copies. CalDef text is
vendor documentation, not a live behavior test.

Two source caveats, not resolved:

- Version skew: 2023 CalDef versions and override `Version` fields often differ. In slot 0A
  (`87846368`) 12 of 23 overrides are newer than the 2023 CalDef; CalID/name/type match, enum labels
  and descriptions for those 12 may be stale.
- Header tag `AA`/`AB` at `container[0x362:0x364]` matches the alpha column of the DPS GCI readback
  for every container; the meaning of `AA` vs `AB` is unknown (see Unverified).

Values below are the stock LTZ overrides as extracted; "CalDef default" = the CalDef-file value, not
a live readback.

## Slot summary

| Slot (hex) | SPS/GCI dec | Part | Alpha | Overrides | Content |
|---|---|---|---|---|---|
| 02 | 2 | `87863250` | AA | 21 | Navigation/fuel-type config, MFC steering-wheel switch map |
| 03 | 3 | `84517309` | AA | 0 | Empty override payload (valid, digested, no overrides) |
| 04 | 4 | `85045371` | AA | 404 | UI/home-screen/chime/audio/distortion/diagnostics — see `calibration_glossary.md` |
| 05 | 5 | `87846416` | AB | 194 | Driver-workload lockout, projection (CarPlay/AA), tuner, region/language, server endpoints |
| 06 | 6 | `87846371` | AA | 34 | Speech-recognition config + 10 `.vtc` GMVT tuning files |
| 07 | 7 | `85783460` | AA | 34 | Bluetooth profile enables + 21 `.scd` hands-free audio tuning files |
| 08 | 8 | `87846432` | AA | 30 | Rear-vision-camera geometry/intrinsics + screen resolution |
| 09 | 9 | `87846376` | AA | 48 | Diagnostic masks, GNSS dead-reckoning, system-state timers |
| 0A | 10 | `87846368` | AA | 23 | HVAC/climate touch-screen UI + air-quality UI |
| 0B | 11 | `86292118` | AA | 42 | Connectivity/telematics switches, GIS641 DTC masks, OMA-DM timers (DPS/TIS2Web records list `87846390`; see Slot 0B part numbers by source) |
| 0C | 12 | `85102312` | AB | 20 | Tuner/SXM/HD/DAB feature set + antenna and VR DTC masks |
| 0D | 13 | `87846384` | AB | 19 | Trailering/trailer-camera features, rear-seat entertainment, DTC masks |
| 0E | 14 | `84517418` | AA | 0 | Empty override payload (inner XML byte-identical to slot 03) |
| 0F | 15 | `87846380` | AA | 114 | Vehicle-specific parametric EQ (per-channel acoustic tune) |
| — | 0 | `85577468` | — | n/a | SPS programming-sequence utility (not a calibration) |

Per-slot counts sum to 983. Every CalID resolved to a GM name; no container has an unresolved CalID;
no CalID appears in more than one container. No VIN, serial, or trim-name string appears inside any
container XML.

## Per-slot detail

### Slot 02 — `87863250` (AA, 21: 15 Enumeration, 5 Boolean, 1 Integer)

`FuelType` = 1 (`FuelType_Unleaded`), `VEHICLE_FUEL_TYPE_PETROL` true, `VEHICLE_FUEL_TYPE_DIESEL`
false, `DEFAULT_POI_FUEL_STATION` = 0 (`Gasoline`). MFC switches 1–6 = Back/Phone/Navigation/Audio/
SeekUp/SeekDown, switches 7–8 and indicators Unused (CalDef default). `ENABLE_REVEALONAPPROACH` = 0
(CalDef default 1); navigation app and Predictive Cards enabled; `GCWR` = 11111 (CalDef default
99999; CalDef gives no unit).

### Slot 03 — `84517309` (AA, 0)

Valid digested CSM container; inner XML self-closing `<calovride:CalOvrideFile/>` root, no overrides.
Differs from slot 0E (`84517418`) only in slot bytes, digest, 256-byte OTA-only RSA field, and
part-number low bytes; inner XML byte-identical to 0E.

### Slot 04 — `85045371` (AA, 404)

Full 404-entry catalog in [`calibration_glossary.md`](calibration_glossary.md). A re-extraction of
the live container compared against the glossary: 404 rows vs 404 XML entries, identical CalID sets,
0 name/type/group mismatches, 0 value mismatches across 161 scalar values and enum labels; the
glossary's "133 CalDef versions equal the override version" count reproduced. Decompressed-container
SHA-256 equals the `LTZ_REFERENCE` pin for slot 4.

### Slot 05 — `87846416` (AB, 194: 94 Enumeration, 50 Integer, 41 Boolean, 8 String, 1 EnumIntegerMap)

HMI-policy and connectivity set, ~30 CalDef groups. Majority driver-workload/lockout across
GIS500–GIS539 (incl. all 21 `GIS539_TrailerAppUI`); 13 CarPlay/Android Auto projection flags
(`GIS337_ConsumerDeviceProjection`, e.g. `Apple_CarPlay_enableWireless` true,
`AndroidAuto_enableWireless` true); 46 AM/FM tuner values + 14 HD Radio (`GIS605`) + 1 SXM; 4
language/regionalization entries. Region markers: `COUNTRY_CODE` = 49 (`UNITED_STATES`), `REGIONS` =
0 (`GMNA`), `DEFAULT_SYSTEM_LANGUAGE` = 0 (`ENGLISH_US`), `Onstar_Regional_Brand_HMI_Logo` = 1
(`North_America`), 3 of 36 target languages enabled (US English, Canadian French, NA Spanish). Eight
String entries carry server endpoints verbatim (`vehicle.api.gm.com` ports 20443/20445,
`gm.secure.force.com`, `gminfo3-am-ncs-ssl.gm.nuancemobility.net`).

### Slot 06 — `87846371` (AA, 34: 10 BinaryFile, 10 IntegerArray, 9 Boolean, 3 Integer, 1 EnumIntegerMap, 1 Enumeration)

Speech-recognition config: disambiguation thresholds, per-language server-ASR enables, server/
embedded confidence-threshold arrays, max user speech time, barge-in, per-language static-text map, 10
`GM_SR_TuningFiles` BinaryFile entries (`.vtc` GMVT blobs: default VA driver/passenger/mix, Android
Auto, CarPlay Siri, Bluetooth Siri/VR). Each `Length` matches the base64-decoded size; each `Checksum`
equals the CRC-32 of decoded bytes. `.vtc` internal format not decoded. Server ASR enabled for US
English, Canadian French, Mexican Spanish, Mandarin; disabled for EU languages.

### Slot 07 — `85783460` (AA, 34: 21 BinaryFile, 12 Boolean, 1 Integer)

Bluetooth profile/feature enables + hands-free audio tuning. 11 Bluetooth booleans all true (HFP,
A2DP, AVRCP, PBAP, MAP, DIP, SPP, PAN, WBS, in-band ringing, and `BluetoothFeatureEnables`-grouped
`K_AUTO_FAN_SPEED_REDUCTION_ENABLED`, whose CalDef description concerns HVAC fan-speed ODI calls).
`ENABLE_CALL_TIMERS` true; `IGNITION_OFF_IN_CALL_VIEW_DELAY` = 0 (CalDef default 3000). 21 BinaryFile
entries are `.scd` files in CalDef group `HandsFree`, `SSE_*` names, CalDef-described as "Default
voice parameters for app based VoIP calling" / "Tuning Parameter for SSE_HF_GM_INFO3_<use case>" (BT
NB/WB, CarPlay Tel/FaceTime NB/WB/SWB wired and WiFi, Android Auto WB, OnStar Advisor/eCall WB, 48 kHz
downlink). Each `Length` matches decoded size (472–708 B, 11,712 B total); each `Checksum` equals the
CRC-32 (several payloads byte-identical under different names). `.scd` internal format not decoded;
CalDef supports only "hands-free voice/tuning parameters" (no "Speech Signal Enhancement" gloss).

### Slot 08 — `87846432` (AA, 30: 20 Integer, 5 Enumeration, 3 Boolean, 2 IntegerArray)

RVS geometry + display resolution. 26 `FRONTREARCAMERASTATIC` entries: smart-tow, UPA zone type/icon
pixel arrays, RCTA icon positions, camera intrinsics/extrinsics (distortion coefficients, focal
length, optical offsets, rotation), hysteresis speeds/timers, steering geometry (wheelbase, rear-axle
offset, steering ratio/saturation), guideline availability, `RVS_PRESENT_STATUS` = 2
(`PRESENT_VPM_CAMERA_PROCESSING_MODULE`, CalDef default 1); home-screen camera-app enable; two "wrong
camera installed" DTC masks; `SCREEN_RESOLUTION` = 4 (`SIZE_2400_BY_960`, CalDef default 2
`SIZE_1280_BY_768`). Geometry integers carry no units in the file. Decompressed-container SHA-256
equals the `LTZ_REFERENCE` pin for slot 8.

### Slot 09 — `87846376` (AA, 48: 41 Boolean, 6 Integer, 1 Enumeration)

Diagnostic masks, GNSS dead-reckoning, system-state timers. 20 diagnostic-mask/counter entries
(`GIS621` Global A: 9; `GIS641` Global B: 11 — wireless charger, Ethernet bus, cluster-link, display
DTCs); 21 `GNSS_DR` entries (GPS and GLONASS on, BeiDou and Galileo off; sensor availability flags;
`SBAS_DGPS` = 0 `NONE`; `LOC_SHFT` false); 3 `GIS618_SystemState` timers/flags incl. `VIN_RELEARN_EN`
true; 2 `GIS507`; a welcome-message value; `ValetMaskMenu`. `VIN_RELEARN_EN` and `DID_MASK_2F` are
configuration flags, not VIN data.

### Slot 0A — `87846368` (AA, 23: 13 Boolean, 8 Enumeration, 2 Integer)

HVAC/climate touch-screen UI (`GIS550_ClimateTouchScreenUI_GlobalB`, 19) + air-quality UI
(`GIS551_AirQualityUI`, 3) + 1 home-screen air-quality switch. `KeHVC_Cnt_CfgNumOfFrontZones` = 2
(`Dual_Front_Zone`), `Number_of_Rear_Temp_Zones` = 0, `Rear_Climate_Application_Available` false,
`Rear_Blower_Control_Available` false, `Air_Conditioning_Compressor_Type` = 1 (`NOT_Equal_to_None`),
`HiVoltCoolHtrPresent` false, `Maximum_FanSpeed` = 8, `APPLICATION_HOMESCREEN_AIRQUALITY_ENABLED`
false (consistent with RPO `USK` Air Quality Sensor absent). Reversed version skew: 12 of 23
overrides newer than the 2023 CalDef.

### Slot 0B — `86292118` (AA, 42: 37 Boolean, 5 Integer)

Connectivity/telematics switches + diagnostics + remote-programming timers. OnStar wrapper launch
points, WiFi/WiFi P2P, data and location services, connected/local profiles, global server-ASR
switch, App Shop enables; 19 `GIS641` DTC-mask booleans (WiFi antenna, telematics license,
Ethernet Bus 4, cellular mic, GPS coax antenna); 3 `GIS668_RemoteOMADMServerInterface` retry timers;
2 `GIS887_RemoteProgrammingHMI` timers. `APPLICATION_HOMESCREEN_APPSHOP_ENABLED` false,
`APP_SHOP_SERVER_ENABLED` false, `APPLICATION_HOMESCREEN_ONSTAR_ENABLED` true. 41 of 42 CalIDs present
in the emulator `CalSets.db` (42nd absent there, not contradicted). DPS/TIS2Web records list `87846390` for this slot (see
Slot 0B part numbers by source).

### Slot 0C — `85102312` (AB, 20: 18 Boolean, 1 Enumeration, 1 IntegerArray)

Radio/tuner feature container: DAB/SXM/HD source-mode icons, speech-recognition radio domains, HD
Radio activation, AM/FM secondary-antenna type and phase diversity, DAB enable, SXM enable + default
presets, antenna/XM/VR DTC masks. Effective config: SXM on, HD and DAB off, FM antenna 2 not
connected. `SXM_Enabled` = true (CalDef default false). Stock slot 0C has exactly these 20 overrides,
all in the radio-tuner / SXM / HD / DAB / antenna / speech-recognition domain; the Apple CarPlay
(`Enable_Application_Apple_Carplay`, `_vZTHQMZZEeOEzdA9o_rOxw`) and Android Auto
(`Enable_application_google_Automotive_link`, `_1pZzYMZZEeOEzdA9o_rOxw`) feature-enable overrides are
not present in the stock container (`85102312`, 1457 bytes). The projection feature-enable CalIDs are
defined in `GIS513_DeviceProjection`; the projection policy flags present in the stock set are in slot
05's `GIS337_ConsumerDeviceProjection` (a different group).

### Slot 0D — `87846384` (AB, 19: 13 Boolean, 5 Enumeration, 1 Integer)

Trailering/trailer-camera + rear-seat entertainment + DTC masks. `VEHICLE_TYPE` = 1
(`Full_Size_Truck`); `TraileringAppType` = 2 (`FULL`); rear and interior trailer camera, rear trailer
guidelines, load monitoring, ESBZA HMI all true; `TRAILER_HEIGHT_MAX` = 100 (CalDef default 36, CalDef
unit inches); transparent-trailer and jackknife at default; `ENABLE_APPLICATION_RSE`,
`RearSeatOverEthernet` false; home-screen Video app false; `LVM_TLIN_Node_Available` false; 3 `GIS641`
B1A21 Ethernet-Bus-5 DTC masks false. Shares no CalIDs, groups, or BinaryFile content with slot 07
(`85783460`).

### Slot 0E — `84517418` (AA, 0)

Second empty override container; inner XML byte-identical to slot 03 (`84517309`); the two differ only
in slot bytes, digest, OTA-only RSA field, and part-number low bytes.

### Slot 0F — `87846380` (AA, 114: 66 Float, 36 Integer, 12 Enumeration)

All 114 entries in CalDef group `VehicleSpecificEqualization`: per-channel (LF/RF/LR/RR) 7-band
parametric EQ (center frequency, Q, boost/cut, per-band function selection), per-channel high-pass
frequency/order/Q, per-channel level adjust, and `VSE_PARAM_EQ_F_HR`/`VSE_PARAM_EQ_R_HR`. Detail notes
external at `module_map/87846380_channel_mapping.md`, `87846380_trim_variance.md`,
`87846380_runtime_path.md`.

Channel identity: LF/RF/LR/RR = four door speakers (left/right-front, left/right-rear). GM CalDef text
names them so; the Y175 vendor service `/vendor/bin/vehicleaudiocontrol` (disassembled; source
`vse.cpp`) maps LF/RF/LR/RR to internal channels 1–4. ALLDATA Speakers (U95/UQF) schematic gives the
matching radio-connector pins/circuits (plus dash speakers in parallel on UQF). TI TAS6424 internal
channel ordering not traced (inference, see Unverified).

Runtime consumer (Y175 vendor image, disassembly, not live-observed): `vehicleaudiocontrol` reads the
calibration DB values, converts headroom+level-trim to per-channel gain, and sends one high-pass
filter + 7 EQ bands per channel over HIDL (`IAmpControl::configPEQBand`) to the Harman audio HAL
(`vendor.gm.audio@1.1-impl.so`), via `libhmampcontrol.so` / `ampcontrolplugin.json` to `Dirana3Plugin`
in `libhmdirana3layer.so`, which computes biquad coefficients and writes them to the DSP coefficient
memory over I²C (`/dev/i2c-3`). DSP named elsewhere in this repo as NXP SAF7751; software side says only
"Dirana3" (identity link is inference). No GHS-host component, VIP_APP (Y175 or Y181), `calserviced`, or
Java `info3` constant reads these values (each checked and ruled out).

Not applied on this unit: `vehicleaudiocontrol` sends VSE values at boot/resume only when the calibration
DB `AmplifierType` is `InternalAmplifier` (0) or `RemoteANCModule` (2); it skips `AnalogRemoteAmplifier`
(1) and `BosePremiumAmplifier` (3). Slot 04 (`85045371`) sets `AmplifierType` = 3 on this LTZ/UQA (Bose)
unit (confirmed against the live calibration DB from the Y175 bench eMMC dump). Reached by two methods
(code-path gating check; live-DB readback). CalDef group description scopes it to "systems without a
custom remote amplifier".

Trim/tier variance: content is not LTZ-specific — SPS logs for both an LTZ and a High Country session
program byte-identical `87846380` into slot 15 (only slots 02/04/05 differ between the two trims). A
second vehicle's set (different archive, VIN withheld) carries a different part number in slot 0F with
82 of 114 values different, for a Chevrolet/non-NA-market/non-Bose (`AmplifierType`=0) vehicle. 97 of
114 values differ from CalDef defaults (a custom tune, not defaults).

Open (see Unverified): TAS6424 physical channel ordering; "UQF" rear-door wiring-flag meaning; whether
Y177 gates `AmplifierType` as Y175/Y181 do (Y175/Y181 binary-identical, Y177 unchecked); handling of a
stored high-pass Q of `0.0`; DSP coefficient memory layout; live-radio confirmation vs disassembly.

## 15th file — `85577468` (SPS programming utility, not a slot)

Not a CSM calibration container; no UDS calibration slot. Decompressed body (1818 B) begins
`00 00 00 00 05 19 ce fc 41 41 …` with no `CSM\0` magic, no inner gzip, no `CalOvride` XML. GM SPS/DPS
programming-interpreter script, listed by SPS as `#0: 0/85577468/817` (module 0) and by `tis2web.txt`
as `A11 00 N/A 85577468`.

Structure: header, 109 fixed 16-byte step records, trailer. Step records reference UDS services by
positive-response codes (`27` SecurityAccess, `10` DiagnosticSessionControl, `34`/`36`/`37`
RequestDownload/TransferData/RequestTransferExit, `22` ReadDataByIdentifier, `2E` WriteDataByIdentifier,
`31` RoutineControl, `11` ECUReset). Control flow: SecurityAccess + session setup, then 14 download
blocks (`34`/`36`/`37` triple), one per index `02`…`0F` in order, then a readback of DID `F0F0`; a second
sequence writes DIDs `F198`/`F199`/`F190` (repair-shop code / programming date / VIN) and issues a hard
`ECUReset`. Trailer carries a 14-entry list of indices `02`…`0F`. Field-level meanings of several
interpreter ops (`01`, `53`, `e0`, `ee`, `fb`–`ff`) and trailer words `0249`/`039b` are unknown (see
Unverified). The slot→part pairing of download indices is inferred by matching the two numbering
schemes; the utility names no part numbers. No values for the F198/F199/F190 writes are stored in the
file.

## Slot-encoding method and cross-validation

Slot number is inside the signed CSM header, not the XML: `container[0x03]` = slot, repeated at
`container[0x35F]`; `container[0x362:0x364]` = ASCII alpha; big-endian u32 at `container[0x364]` =
part number; ASCII `Infotainment` at `container[0x3E]` in every container. Header begins
`03 01 00 <slot> 00 00 'CSM\0'`.

The byte-offset meaning is inferred (no GM tool doc confirms `container[0x03]` = "the slot"). The slot
values it yields are corroborated two ways:

1. `container[0x03]` is the field the loader uses (`calibration_payloads.py`: `slot = data[3]`,
   requiring one container per slot 02–0F); each decompressed SHA-256 matches its pinned
   `TrustedContainer(slot, part, sha256)` row in `ltz_reference_manifest.py`.
2. The same slot→part set appears in SPS log `misc/Aug24_session/spsCacheInternal/26_HC_A11/sps2.log`
   (lines ~1849–1863, `#n: <module>/<part>/<size>`, sizes matching cached gzip sizes); in
   `tools/DPS_Archive_Creator_V2/tis2web.txt`; and in the DPS GCI readback
   `DPS_All_Module_Read/2025DEC30/read_*/GCI_0x80_*.txt` (mirrored at
   `../../evidence/dps-logs/A11_CSM_x80.Txt` (not bundled: `evidence/dps-logs/A11_CSM_x80.Txt`), MOD column
   decimal 02…15 = 0x02…0x0F). Header `AA`/`AB` match the readback alpha column for every container.

The byte-offset interpretation is inference; the slot assignment it yields is corroborated by the
loader, the manifest, and three external logs.

## Slot 0B part numbers by source (`87846390`, `86292118`)

DPS GCI reads (`2025DEC30`), `../../evidence/dps-logs/A11_CSM_x80.Txt` (not bundled: `evidence/dps-logs/A11_CSM_x80.Txt`),
`reference/gm-programming/tis2web.txt`, and the `icloud_diag` copy record slot 11 as `87846390` AB. The radio
reported `86292118` in that position in an SPS session and SPS programmed `86292118` there; the
`A11_extracted` cache contains `86292118`. No local copy of `87846390` exists; only `86292118`
is catalogued. `reference/gm-programming/tis2web.txt` lists `87846390` for slot 11.

## Live storage: `calibration` eMMC partition and `CalSets.db`

Bench eMMC dump `emmc_user_wifi.bin` (GPT) has a standalone 16 MB `calibration` partition, separate
from the OTA-delivered `SOC_VENDOR` image. ext4 (volume name `mnt/vendor/calib[ration]`) captured
mid-use; `e2fsck -fy` on a working copy produced a clean filesystem; `debugfs` read contents read-only.

Directory layout:
- `/database/CalSets.db` (+ `-journal`).
- `/applied_overrides/<part>.<alpha>.<slot-decimal>.cmod` — 14 files, one per slot. Decimal slot
  numbers (`.03`…`.15`) confirm the slot map.
- `/overrides` — present, empty.
- Unallocated-space `strings` surfaced three part-number-shaped fragments (`85102233`, `88102305`,
  partial `…3140000`) not matching any known container or live `applied_overrides/` file (remnants of
  deleted inodes).

`.cmod` format: 14-byte identity header (slot number, alpha, short checksum field; no RSA/signer
material) followed by the same gzip stream at offset `0x368` of the raw signed SPS container; the
signature apparatus is dropped on local cache, the payload is not re-encoded.

Applied payload byte-for-byte identical to the stock containers, 14/14: decompressing all 14 `.cmod`
files and hashing the inner XML reproduces the inner-XML SHA-256 recorded per slot, incl. slot 04's
594,178-byte / 404-entry XML (`d0ce7db9…`) and slot 0F's 114-entry VSE table (`5f119c9c…`).

`CalSets.db` is an expanded representation, not a mirror of the override XML. `AllCalSets` holds 2574
rows in this partition's `database/CalSets.db` (sha256 `f387e1d8…`; extracted with `7zz x` from
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/emmc_dump/Y175_bench/EMMC/Y175B_partitions/calibration.img`):
every CalDef-defined calibration on the platform (not only the 14 slots), each with
`CalName`/`CalDefFileName`, type, min/max, array length, enum reference. The Y181B image copy
(`/Volumes/Y181B_cleanroom/os/vendor/calibrations/CalSets.db`) has 2573 rows; the extra live row is
`UPDATE_INDICATOR`. `OverRiden` holds the owning slot number (direct query
`select OverRiden,count(*) from AllCalSets group by 1` on the live DB): 0→1592, 2→21, 4→404, 5→194,
6→34, 7→34, 8→30, 9→48, 10→23, 11→41, 12→20, 13→19, 15→114 (982 nonzero; every nonzero value is a
`ModuleData.ModID`). In the Y181B image copy `OverRiden` is 0 for all 2573 rows. Live readbacks:
`SXM_Enabled`=1/`OverRiden`=12, `SCREEN_RESOLUTION`=4/8, `Enable_Application_Apple_Carplay`=1/0,
`GMBrand`=3/4, `AmplifierType`=3/4. `SubSets` 4563 rows (array/composite field-layout metadata),
`EnumSets` 1350 rows (enum labels), `ModuleData` 14 rows (slot map; constant placeholder
`PartNumber_D`/`DLS_D` = `70008`/`00` on every row); `PRAGMA user_version` 70008.

## Partition-wide sweep

Every gzip-magic byte sequence in the 16 MB image was decompressed (16 found); all 16 hash to a stock
inner-XML SHA-256 recorded in this document. Slots 08 and 0C each have two physical copies of their
byte-identical stock payload in different blocks.

Deleted/replaced `applied_overrides/` directory entries survive in unallocated blocks alongside
`security.selinux` xattr strings (`u:object_r:calibration_data_file:s0`). Scanning for `8\d{7}\.A[A-Z]`
surfaced 27 distinct part+alpha combinations:

- High Country parts on this unit: `85045386.AA` (HC slot 04), `85877786.AA` (HC slot 05),
  `87846412.AB` (HC slot 02).
- Slot 0C part numbers present: `85102233`, `85102238`, `85102293`, `85102311`, `85102312`
  (current), `85102317`, `85102335`.
- `88102xxx` family: `88102229.AC`, `88102305.AB`, `88102310.AB`, `88102312.AA`, `88102324.AA` — does
  not match any current slot or either trim's known part numbers; payload not recoverable (directory
  entry survived, data blocks did not); slot assignment and content unknown (see Unverified).

No calibration values or feature sets beyond the known stock LTZ/HC set are recoverable in this image.

## Sources and provenance

Per-part extracts (every `OverrideValue` row with CalID/type/value/verbatim CalDef description, full
container hashes, header dumps, extraction/reproduction scripts) remain in the external research
workspace under `diagnostics/gm_dps/calibrations/module_map/` (one markdown per part + `SLOT_MAPPING.md`).
This repo does not check in the raw containers, full inner-XML dumps, or full per-part override tables.

Two containers are empty (slot 03 `84517309`, slot 0E `84517418`); the other twelve are substantive.
The fifteenth file (`85577468`) is the programming utility. The stock set is one complete 02–0F
assignment, one part per slot; the High Country trim substitutes `87846412`/`85045386`/`85877786` in
slots 02/04/05.

## Unverified

- Meaning of header alpha `AA` vs `AB`. needs: GM design-level documentation.
- `.cmod` mtime anomaly (12 files 17-Nov-2026; slots 08/0C 26-Jun-2024). needs: write-path explanation.
- `85577468` interpreter ops (`01`,`53`,`e0`,`ee`,`fb`–`ff`) and trailer words `0249`/`039b` meanings.
  needs: SPS interpreter spec or firmware reference.
- `88102xxx` part family slot assignment and content. needs: a later image or bench capture with
  recoverable payload.
- Slot 0F: TAS6424 physical channel ordering; "UQF" rear-door flag meaning; Y177 `AmplifierType`
  gating; high-pass Q `0.0` handling; DSP coefficient memory layout; live-radio confirmation.
- Slot 06/07 `.vtc`/`.scd` internal formats. needs: format decode.
