# bench_selective_v2 — custom CSM calibration set (gminfo37 / Y175 / A11 LTZ)

**FILES ONLY. Nothing here was flashed, transferred, or applied to any bench/CAN/pibench/device.** Supersedes `bench_selective_v1/` (since deleted; only v2 exists). Built per the corrected per-slot/per-group spec: each BUILD slot starts from that slot's own genuine EMPTY baseline and includes ONLY the member CalIDs of the listed groups **that exist in that slot's own genuine stock container** (group CalIDs are partitioned per slot — never borrowed across slots).

- Genuine source blobs: `…/gm_dps/calibrations/A11_extracted/spsCacheInternal/<part>` (14 part-number outer-gzip CSM files; all verified byte-for-byte vs pinned `tools/mdi2_client/mdi2/ltz_reference_manifest.py`).
- CalID→group resolved by parsing each slot's genuine container XML and mapping via the CalDef DB (`CalSets.db.factory` `CalDefFileName`, equivalent to `data/caldefs/` GIS-646 groups).
- Build/verify script: `scratchpad/build_v2.py`. Container mechanics: payload digest @0x1e:0x3e = SHA256(container[0x35A:]) recomputed after every change; slot byte @0x03, alpha @0x362, part# BE32 @0x364; inner gzip CalOvride XML @0x368; outer-gzipped on disk.

## Slot table

| Slot | Part# | Alpha | Action | #ovr | Feature content | New digest @0x1e:0x3e | Signature |
|---|---|---|---|---|---|---|---|
| 02 | 87863250 | AA | BUILD | 17 | nav + trailer-app UI + MFC button map + global info | `c5551a6d…480bd0` | genuine carried-forward, **stale** (digest recomputed) |
| 03 | 84517309 | AA | STOCK | 0 | reference empty | `dccff168…5973ed` | genuine (intact) |
| 04 | 85045371 | AA | BUILD | 323 | audio/amp/chime/buttons/brightness/diagnostics + WiFi device name (myChevrolet) + GMBrand/GMModel/GMTrim (Chevrolet Silverado LTZ) | `b510fb0c…d08be2` | genuine carried-forward, **stale** (digest recomputed) |
| 05 | 87846416 | AB | BUILD | 67 | region/language + tuner (FM/HD/AMFM-common) + seat-status pane; home-screen app icons disabled | `5e9fd27f…962558` | genuine carried-forward, **stale** (digest recomputed) |
| 06 | 87846371 | AA | BUILD | 14 | speech recognition (adaptation + screen flows + SR tuning files) | `f6b4cf19…0af14b` | genuine carried-forward, **stale** (digest recomputed) |
| 07 | 85783460 | AA | STOCK | 34 | Bluetooth profiles + hands-free | `763d0a53…d76820` | genuine (intact) |
| 08 | 87846432 | AA | STOCK | 30 | camera + screen resolution | `c9b51c0f…948447` | genuine (intact) |
| 09 | 87846376 | AA | STOCK | 48 | GNSS dead-reckoning + diag masks + timers | `9f7449e0…41a5dc` | genuine (intact) |
| 0A | 87846368 | AA | STOCK | 23 | HVAC/climate + air-quality UI | `bb899cca…c2fe2f` | genuine (intact) |
| 0B | 86292118 | AA | EMPTY | 0 | (emptied) WiFi/OnStar/telematics | `6f9ad6a9…40f9e2` | genuine carried-forward, **stale** (digest recomputed) |
| 0C | 85102312 | AB | BUILD | 7 | tuner/SXM/speech-radio domains DISABLED (SXM_Enabled + tuner source modes + SR radio flags false) | `df166ef5…4048db` | genuine carried-forward, **stale** (digest recomputed) |
| 0D | 87846384 | AB | BUILD | 13 | home-screen (trailer) + trailer-app UI | `8435a84f…697e6e` | genuine carried-forward, **stale** (digest recomputed) |
| 0E | 84517418 | AA | STOCK | 0 | reference empty | `979af4de…9aa8c4` | genuine (intact) |
| 0F | 87846380 | AA | STOCK | 114 | speaker EQ (VSE) | `9291eaa4…a1de36` | genuine (intact) |

Files named `slot<HEX>_<part>.csm.gz` (outer-gzip CSM, stock on-disk form).

## Signature status

- **STOCK** (03, 07, 08, 09, 0A, 0E, 0F): byte-for-byte identical to the genuine source blob (decompressed-container SHA256 == pinned manifest); RSA header signature + payload digest both intact.
- **BUILD** (02, 04, 05, 06, 0C, 0D) and **EMPTY** (0B): payload changed → payload digest @0x1e:0x3e **recomputed**; every other header byte incl. the 256-byte RSA signature @0x258:0x358 is the slot's own **genuine** bytes carried forward verbatim. **No signature fabricated.** Digest-valid, signature-stale → would need the CAN613/614 header-sig-exempt path to be accepted on hardware (NOT exercised). Not flash-tested.

## BUILD-slot per-group breakdown

### Slot 02 — 87863250 (AA), 17 overrides

| Group | Members pulled (from THIS slot) | Diff | Non-boolean left at stock |
|---|---|---|---|
| GIS504_NAVIGATIONUI | 1: FuelType | as-is (verbatim) | — |
| GIS539_TRAILERAPPUI | 1: GCWR | as-is (verbatim) | — |
| GIS652_MULTIFUNCTIONCONTROLLER | 12: MultiFunctionControllerSwitch1, MultiFunctionControllerSwitch2, MultiFunctionControllerSwitch3, MultiFunctionControllerSwitch4, MultiFunctionControllerSwitch… | as-is (verbatim) | — |
| GLOBAL_INFO3 | 3: ENABLE_APPLICATION_NAVIGATION, VEHICLE_FUEL_TYPE_DIESEL, VEHICLE_FUEL_TYPE_PETROL | as-is (verbatim) | — |

### Slot 04 — 85045371 (AA), 323 overrides

| Group | Members pulled (from THIS slot) | Diff | Non-boolean left at stock |
|---|---|---|---|
| ADASIS | 1: ADASIS_SUPPORT | as-is (verbatim) | — |
| AMPINTERFACE | 1: AmplifierType | as-is (verbatim) | — |
| AOSPSINKLEVELCONTROL | 6: SourceOffsetCalibrationMap_DefaultAudioBus, SourceOffsetCalibrationMap_AudioPatchBus, AOSPMinimumVolumeMap, AOSPMaximumVolumeMap, AOSPMinimumActivationVolume… | as-is (verbatim) | — |
| AUDIOHMICALS | 5: DEFAULT_DSP_MODE, ENABLE_NOISE_COMP_TEXT_STRING_OVERRIDE, NOISE_COMP_TEXT_STRING, SIMULATED_SURROUND_DISPLAY_TEXT_ENABLE, SIMULATED_SURROUND_DISPLAY_TEXT_STRING | as-is (verbatim) | — |
| BRANDANIMATIONSAUDIOCUES | 12: AUDIO_CUE_ACUE_RUN_ENABLED, AUDIO_CUE_ACUE_STOP_ENABLED, AUDIO_CUE_SHUTDOWN_ENABLE, AUDIO_CUE_STARTUP_ENABLE, AUDIO_CUE_WELCOME_ENABLE, VEHICLE_ANIMATION_SHU… | as-is (verbatim) | — |
| FACEPLATEBUTTONS_GLOBALA | 29: ILIN_FACEPLATE_SWITCH_1, ILIN_FACEPLATE_SWITCH_2, ILIN_FACEPLATE_SWITCH_3, ILIN_FACEPLATE_SWITCH_4, ILIN_FACEPLATE_SWITCH_5, ILIN_FACEPLATE_SWITCH_6, ILIN_FA… | as-is (verbatim) | — |
| GIS500_UI | 3: GMBrand, GMModel, GMTrim | set to Chevrolet(3)/Silverado(4)/LTZ(16) — NEW, not present in the original slot04 build; added per owner request. Version 1 each (matches genuine stock slot 04 entries) | all three (Enumeration) |
| GIS502_TUNERHMI | 1: Album_Art_Menu_Item_On | as-is (verbatim) | — |
| GIS512_CONNECTIONS | 1: BluetoothModuleDeviceName | as-is (verbatim) | — |
| GIS604_SAFETYRELATEDVOLUMEGROUPOVERRIDES | 1: SAFETY_VOL_OVRD_LEVEL | as-is (verbatim) | — |
| GIS619_BRIGHTNESSCONTROL_GLOBALA | 7: INDICATOR_BRIGHTNESS_OUTPUT_TABLE, CONTROL_BRIGHTNESS_OUTPUT_TABLE, DISPLAY_BRIGHTNESS_OUTPUT_NIGHT_TABLE, DISPLAY_BRIGHTNESS_OUTPUT_DAYTIME_TABLE, DISPLAY_C… | as-is (verbatim) | — |
| GIS619_BRIGHTNESSCONTROL_GLOBALB | 7: INDICATOR_BRIGHTNESS_OUTPUT_TABLE_GLOBALB, CONTROL_BRIGHTNESS_INPUT_TABLE_GLOBALB, DISPLAY_BRIGHTNESS_INPUT_TABLE_GLOBALB, DISPLAY_BRIGHTNESS_OUTPUT_TABLE_GL… | as-is (verbatim) | — |
| GIS631_CONFIGCHIMEPROD_STDTHEME0_GLOBALB | 159: K_THEME_0_VERSION, K_THEME_0_LEVEL_OFFSET, THEME0_CHIME_ID_100, THEME0_CHIME_ID_110, THEME0_CHIME_ID_111, THEME0_CHIME_ID_140, THEME0_CHIME_ID_142, THEME0_CH… | as-is (verbatim) | — |
| GIS631_CONFIGSTDCHIMEPROD_GENERICCAL_GLOBALB | 1: K_TURN_SIGNAL_LEVEL_DB | as-is (verbatim) | — |
| GIS641_DIAGNOSTICCALDEF_GLOBALB | 16: DTC_MASK_B1A23_00, DTC_MASK_B1A23_11, DTC_MASK_B1A23_13, DTC_MASK_U0186_00_GlobalB, DTC_MASK_B1960_11, DTC_MASK_B1960_12, DTC_MASK_B1960_13, DTC_MASK_B1961_1… | as-is (verbatim) | — |
| REQUESTACTIONMAP | 41: STREAM_VOICE_CALL, STREAM_SYSTEM, STREAM_RING, STREAM_MUSIC, STREAM_ALARM, STREAM_NOTIFICATION, STREAM_BLUETOOTH_SCO, STREAM_SYSTEM_ENFORCED, STREAM_DTMF, ST… | as-is (verbatim) | — |
| ROOMMODE | 8: RoomModeDelayFrontLeftMap, RoomModeDelayFrontRightMap, RoomModeDelayRearLeftMap, RoomModeDelayRearRightMap, RoomModeLevelAttenuationFrontLeftMap, RoomModeLev… | as-is (verbatim) | — |
| SINKLEVELCONTROLCALS | 22: MinimumVolumeMap, MaximumVolumeMap, MinimumActivationVolumeMap, VolumeGroupInitialDefaultsMap, SourceOffsetCalibrationMap, SeparationGainCalibrationTable, SC… | as-is (verbatim) | — |
| WIFIINFO3 | 2: WiFiP2PDeviceName, WiFiClientDeviceName | as-is (verbatim) | — |

### Slot 05 — 87846416 (AB), 67 overrides

| Group | Members pulled (from THIS slot) | Diff | Non-boolean left at stock |
|---|---|---|---|
| GIS501_HOMESCREENUI | 4: APPLICATION_HOMESCREEN_APPLECARPLAY_ENABLED, APPLICATION_HOMESCREEN_MIRRORLINK_ENABLED, APPLICATION_HOMESCREEN_ANDROIDAUTO_ENABLED, EditingHomeScreenDriverWo… | all Boolean members → false | EditingHomeScreenDriverWorkload(Enumeration=3) |
| GIS502_TUNERHMI | 7: CategoriesByRegion, DirectTuneLockout, Explicit_Content_Menu_Item_On, MediaBrowseLockOut, RDS_Radio_Menu_Item_On, Slideshow_AlbumArt_LockOut, StationChannelL… | as-is (verbatim) | — |
| GIS517_SEATSTATUSPANEUI | 3: Animation_of_seat_reference_transition, Animation_Transition_Between_Single_And_Dual_User_Views, SeatStatusPaneLockoutDriverWorkload | as-is (verbatim) | — |
| GIS605_HDTUNER | 14: TimeHD_SPSUpdate, HDMetaDataHoldTime, AM_HDBlendThreshold, FM_MPSBlendThreshold, FM_SPSBlendThreshold, DisplayAMCategory, HD_MRCOnOff, HD_DropTimer, HD_Blend… | as-is (verbatim) | — |
| GIS653_AMFMTUNERCOMMON | 3: AM_FM_Antenna1Type, AM_FM_FastSeekRate, AM_FM_FastTuneRate | as-is (verbatim) | — |
| GIS653_FMTUNER | 32: FMQualLow_In, FMQualLow_Out, FM_Deemphasis, FM_RDS_AF_switching_enabled, FM_RDS_Clocktime_enabled, FM_RDS_PI_ignore, FM_RDS_PSN_RT_enabled, FM_RDS_PTY31_enab… | as-is (verbatim) | — |
| LANGUAGEANDREGIONALIZATIONGLOBALA | 4: AVAILABLE_TARGET_SYSTEM_LANGUAGE_ENABLES, DEFAULT_SYSTEM_LANGUAGE, COUNTRY_CODE, REGIONS | as-is (verbatim) | — |

### Slot 06 — 87846371 (AA), 14 overrides

| Group | Members pulled (from THIS slot) | Diff | Non-boolean left at stock |
|---|---|---|---|
| GIS350_SPEECHADAPTATION | 2: AbsoluteDisambiguationThreshold, DeltaDisambiguationThreshold | as-is (verbatim) | — |
| GIS582_SPEECH_RECOGNITION_SCREEN_FLOWS | 2: SR_ENABLE_STATIC_TEXT_DISPLAY, SR_ENABLE_VOICE_BARGE_IN | as-is (verbatim) | — |
| GM_SR_TUNINGFILES | 10: Default_VA_VR_UL, Default_VA_VR_Driver_UL, Default_VA_VR_Passenger_UL, Default_VA_VR_Mix_UL, AA_VR_UL, AA_VR_Mix_UL, CARPLAY_SIRI_UL, CARPLAY_SIRI_Mix_UL, BT… | as-is (verbatim) | — |

### Slot 0C — 85102312 (AB), 7 overrides

| Group | Members pulled (from THIS slot) | Diff | Non-boolean left at stock |
|---|---|---|---|
| GIS502_TUNERHMI | 3: DAB_Source_Mode, HD_Radio_Menu_Item_On, SXM_Source_Mode | all Boolean members → false | — |
| GIS582_SPEECH_RECOGNITION_SCREEN_FLOWS | 3: SR_ENABLE_XMRADIO, SR_ENABLE_DABRADIO, SR_ENABLE_HDRADIO | all Boolean members → false | — |
| GIS625_SXMTUNER | 1: SXM_Enabled | only CalID: SXM_Enabled | — |

### Slot 0D — 87846384 (AB), 13 overrides

| Group | Members pulled (from THIS slot) | Diff | Non-boolean left at stock |
|---|---|---|---|
| GIS501_HOMESCREENUI | 2: APPLICATION_HOMESCREEN_TRAILERING_ENABLED, APPLICATION_HOMESCREEN_VIDEO_ENABLED | as-is (verbatim) | — |
| GIS539_TRAILERAPPUI | 11: REAR_TRAILER_CAMERA_ENABLED, INTERIOR_TRAILER_CAMERA_ENABLED, REAR_TRAILER_GUIDELINES_ENABLED, LOAD_MONITORING_ENABLED, ESBZA_FEATURE_ENABLED, VEHICLE_TYPE, … | as-is (verbatim) | — |

## GAPS (listed group with zero members in that slot's stock container)

**NONE.** Every (slot, group) pair in the spec resolved to ≥1 member in that slot's own genuine stock container. (Notable per-slot partitioning confirmed: `GIS502_TUNERHMI` has 1 member in slot 04, 7 in slot 05, 3 in slot 0C — all disjoint; `GIS501_HOMESCREENUI` has 4 members in slot 05, 2 in slot 0D; `GIS582` has 2 in slot 06, 3 in slot 0C; `GIS625_SXMTUNER` has 2 in slot 0C — only `SXM_Enabled` selected.)

## Key diff notes

- **Slot 05 `GIS501_HomeScreenUI; all False`**: 3 Boolean members set false (`APPLICATION_HOMESCREEN_APPLECARPLAY_ENABLED`, `_ANDROIDAUTO_ENABLED`, `_MIRRORLINK_ENABLED` — the first two were stock-true); the 1 Enumeration member `EditingHomeScreenDriverWorkload`=3 left at stock (can't False a non-boolean).
- **Slot 0C**: `GIS502_TunerHMI; all False` (3 Booleans → false, incl. SXM_Source_Mode); `GIS582; all False` (3 Booleans → false, incl. SR_ENABLE_XMRADIO); `GIS625_SXMTuner; SXM_Enabled=False` adds ONLY `SXM_Enabled` (`_ysOddU1AEeO3UM5MzM17kw`) set false — `SXM_Default_Presets` (the other GIS625 member) is NOT included.
- **Slot 04 `WiFiInfo3` as-is** keeps stock `WiFiClientDeviceName` = `WiFiP2PDeviceName` = "myChevrolet" (verified).
- All other BUILD groups are as-is: member values verbatim from that slot's stock container.

## Verification (reproduced; independent re-check)

- All 14 parse as valid CSM; slot byte / part# / alpha correct per slot.
- Every output: stored digest `container[0x1e:0x1e+32]` == `SHA256(container[0x35A:])` (digest_ok=True).
- 7 STOCK slots (03,07,08,09,0A,0E,0F) byte-identical to pinned genuine blobs.
- EMPTY slot 0B parses as zero-override (self-closing root).
- Each BUILD slot contains **only** CalIDs whose group is in that slot's spec list — confirmed no extra groups leak in.
- Diff spot-checks pass (SXM_Enabled=false, SXM_Default_Presets absent, homescreen CarPlay/AA=false, enum left at stock).
- `caltool` suite: 27 passed, 1 skipped. No caltool source modified; no new code added.
