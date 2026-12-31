# bench_selective_v2 — custom CSM calibration set (gminfo37 / Y175 / A11 LTZ)

14 outer-gzip CSM files `slot<HEX>_<part>.csm.gz`; `bench_cal_set.zip` holds the same 14
files byte-identical. Commit `2bda96b` (set), `638c8ab`, `396763c` (slot 04), `eebd187`,
`f90024e` (slot 07).

- Genuine source blobs: `GM_research/diagnostics/gm_dps/calibrations/A11_extracted/spsCacheInternal/<part>`;
  all 14 SHA-256 values present in `tools/mdi2_client/mdi2/ltz_reference_manifest.py`.
- CalID → group: `caltool.caldef.lookup_by_id` on `data/caldefs/` (GIS-646).
- BUILD slots contain only members of the listed groups taken from that slot's own genuine
  container (comparison of each BUILD file with its genuine source per group, below).
- Container fields: digest `[0x1e:0x3e]` = SHA-256(`container[0x35A:]`); slot byte `0x03`;
  alpha `0x362`; part number BE u32 `0x364`; inner gzip CalOvride XML `0x368` (`caltool/container.py:46-48`).
- Build script (`build_v2.py`): missing. As of 2026-12-06, it is absent from the repo, git
  history, GM_research, Y175/Y177/Y181B/SilveradoEV cleanrooms,
  `/Users/zeno/Downloads/{VIP,in-vehicle,CAN-UDS,Intel-Apollo-Lake}`, and all mounted `/Volumes`
  (no network volumes mounted). The set cannot be rebuilt from the repo.

## Slot table

Values from `caltool.container.parse` + `calovride.parse` on each file; all `digest_ok=True`.

| Slot | Part# | Alpha | Action | #ovr | Stock #ovr | Feature content | Digest `[0x1e:0x3e]` | Signature |
|---|---|---|---|---|---|---|---|---|
| 02 | 87863250 | AA | BUILD | 17 | 21 | nav + trailer-app UI + MFC button map + global info | `c5551a6d…480bd0` | genuine bytes, stale (digest recomputed) |
| 03 | 84517309 | AA | STOCK | 0 | 0 | empty | `dccff168…5973ed` | genuine, intact |
| 04 | 85045371 | AA | BUILD | 323 | 404 | audio/amp/chime/buttons/brightness/diagnostics + WiFi device name + GMBrand/GMModel/GMTrim | `ece4604e…6babef` | genuine bytes, stale (digest recomputed) |
| 05 | 87846416 | AB | BUILD | 67 | 194 | region/language + tuner (FM/HD/AMFM-common) + seat-status pane; home-screen app icons disabled | `5e9fd27f…962558` | genuine bytes, stale (digest recomputed) |
| 06 | 87846371 | AA | BUILD | 14 | 34 | speech recognition (adaptation, screen flows, SR tuning files) | `f6b4cf19…0af14b` | genuine bytes, stale (digest recomputed) |
| 07 | 85783460 | AA | BUILD | 34 | 34 | Bluetooth profiles + hands-free; HFP, A2DP, PBAP disabled | `d4450a94…777a8f` | genuine bytes, stale (digest recomputed) |
| 08 | 87846432 | AA | STOCK | 30 | 30 | camera + screen resolution | `c9b51c0f…948447` | genuine, intact |
| 09 | 87846376 | AA | STOCK | 48 | 48 | GNSS dead-reckoning + diag masks + timers | `9f7449e0…41a5dc` | genuine, intact |
| 0A | 87846368 | AA | STOCK | 23 | 23 | HVAC/climate + air-quality UI | `bb899cca…c2fe2f` | genuine, intact |
| 0B | 86292118 | AA | EMPTY | 0 | 42 | emptied (WiFi/OnStar/telematics) | `6f9ad6a9…40f9e2` | genuine bytes, stale (digest recomputed) |
| 0C | 85102312 | AB | BUILD | 7 | 20 | tuner/SXM/speech-radio flags false | `df166ef5…4048db` | genuine bytes, stale (digest recomputed) |
| 0D | 87846384 | AB | BUILD | 13 | 19 | home-screen (trailer) + trailer-app UI | `8435a84f…697e6e` | genuine bytes, stale (digest recomputed) |
| 0E | 84517418 | AA | STOCK | 0 | 0 | empty | `979af4de…9aa8c4` | genuine, intact |
| 0F | 87846380 | AA | STOCK | 114 | 114 | speaker EQ (VSE) | `9291eaa4…a1de36` | genuine, intact |

## Signature status

- STOCK (03, 08, 09, 0A, 0E, 0F): decompressed container byte-identical to the genuine source blob.
- BUILD (02, 04, 05, 06, 07, 0C, 0D) and EMPTY (0B): digest `[0x1e:0x3e]` recomputed; header
  bytes `[0:0x1e]` and `[0x3e:0x368]` (incl. RSA signature `[0x258:0x358]`) identical to the
  genuine source blob. No signature generated.
- EMPTY slot 0B inner XML is a self-closing `<calovride:CalOvrideFile …/>` root.

## BUILD-slot per-group breakdown

"Diff vs stock" compares each member value with the same CalID in the genuine source blob.

### Slot 02 — 87863250 (AA), 17 overrides

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| GIS504_NAVIGATIONUI | 1: FuelType | none |
| GIS539_TRAILERAPPUI | 1: GCWR | none |
| GIS652_MULTIFUNCTIONCONTROLLER | 12: MultiFunctionControllerSwitch1, MultiFunctionControllerSwitch2, MultiFunctionControllerSwitch3, MultiFunctionControllerSwitch4, MultiFunctionControllerSwitch… | none |
| GLOBAL_INFO3 | 3: ENABLE_APPLICATION_NAVIGATION, VEHICLE_FUEL_TYPE_DIESEL, VEHICLE_FUEL_TYPE_PETROL | none |

### Slot 04 — 85045371 (AA), 323 overrides

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| ADASIS | 1: ADASIS_SUPPORT | none |
| AMPINTERFACE | 1: AmplifierType | none |
| AOSPSINKLEVELCONTROL | 6: SourceOffsetCalibrationMap_DefaultAudioBus, SourceOffsetCalibrationMap_AudioPatchBus, AOSPMinimumVolumeMap, AOSPMaximumVolumeMap, AOSPMinimumActivationVolume… | none |
| AUDIOHMICALS | 5: DEFAULT_DSP_MODE, ENABLE_NOISE_COMP_TEXT_STRING_OVERRIDE, NOISE_COMP_TEXT_STRING, SIMULATED_SURROUND_DISPLAY_TEXT_ENABLE, SIMULATED_SURROUND_DISPLAY_TEXT_STRING | none |
| BRANDANIMATIONSAUDIOCUES | 12: AUDIO_CUE_ACUE_RUN_ENABLED, AUDIO_CUE_ACUE_STOP_ENABLED, AUDIO_CUE_SHUTDOWN_ENABLE, AUDIO_CUE_STARTUP_ENABLE, AUDIO_CUE_WELCOME_ENABLE, VEHICLE_ANIMATION_SHU… | none |
| FACEPLATEBUTTONS_GLOBALA | 29: ILIN_FACEPLATE_SWITCH_1, ILIN_FACEPLATE_SWITCH_2, ILIN_FACEPLATE_SWITCH_3, ILIN_FACEPLATE_SWITCH_4, ILIN_FACEPLATE_SWITCH_5, ILIN_FACEPLATE_SWITCH_6, ILIN_FA… | none |
| GIS500_UI | 3: GMBrand=3 (Chevrolet), GMModel=4 (Silverado), GMTrim=1 (HighCountry); Enumeration, version 1 each | GMTrim 16 → 1; GMBrand, GMModel = stock |
| GIS502_TUNERHMI | 1: Album_Art_Menu_Item_On | none |
| GIS512_CONNECTIONS | 1: BluetoothModuleDeviceName | none |
| GIS604_SAFETYRELATEDVOLUMEGROUPOVERRIDES | 1: SAFETY_VOL_OVRD_LEVEL | none |
| GIS619_BRIGHTNESSCONTROL_GLOBALA | 7: INDICATOR_BRIGHTNESS_OUTPUT_TABLE, CONTROL_BRIGHTNESS_OUTPUT_TABLE, DISPLAY_BRIGHTNESS_OUTPUT_NIGHT_TABLE, DISPLAY_BRIGHTNESS_OUTPUT_DAYTIME_TABLE, DISPLAY_C… | none |
| GIS619_BRIGHTNESSCONTROL_GLOBALB | 7: INDICATOR_BRIGHTNESS_OUTPUT_TABLE_GLOBALB, CONTROL_BRIGHTNESS_INPUT_TABLE_GLOBALB, DISPLAY_BRIGHTNESS_INPUT_TABLE_GLOBALB, DISPLAY_BRIGHTNESS_OUTPUT_TABLE_GL… | none |
| GIS631_CONFIGCHIMEPROD_STDTHEME0_GLOBALB | 159: K_THEME_0_VERSION, K_THEME_0_LEVEL_OFFSET, THEME0_CHIME_ID_100, THEME0_CHIME_ID_110, THEME0_CHIME_ID_111, THEME0_CHIME_ID_140, THEME0_CHIME_ID_142, THEME0_CH… | none |
| GIS631_CONFIGSTDCHIMEPROD_GENERICCAL_GLOBALB | 1: K_TURN_SIGNAL_LEVEL_DB | none |
| GIS641_DIAGNOSTICCALDEF_GLOBALB | 16: DTC_MASK_B1A23_00, DTC_MASK_B1A23_11, DTC_MASK_B1A23_13, DTC_MASK_U0186_00_GlobalB, DTC_MASK_B1960_11, DTC_MASK_B1960_12, DTC_MASK_B1960_13, DTC_MASK_B1961_1… | none |
| REQUESTACTIONMAP | 41: STREAM_VOICE_CALL, STREAM_SYSTEM, STREAM_RING, STREAM_MUSIC, STREAM_ALARM, STREAM_NOTIFICATION, STREAM_BLUETOOTH_SCO, STREAM_SYSTEM_ENFORCED, STREAM_DTMF, ST… | none |
| ROOMMODE | 8: RoomModeDelayFrontLeftMap, RoomModeDelayFrontRightMap, RoomModeDelayRearLeftMap, RoomModeDelayRearRightMap, RoomModeLevelAttenuationFrontLeftMap, RoomModeLev… | none |
| SINKLEVELCONTROLCALS | 22: MinimumVolumeMap, MaximumVolumeMap, MinimumActivationVolumeMap, VolumeGroupInitialDefaultsMap, SourceOffsetCalibrationMap, SeparationGainCalibrationTable, SC… | none |
| WIFIINFO3 | 2: WiFiP2PDeviceName, WiFiClientDeviceName (both String `myChevrolet`) | none |

### Slot 05 — 87846416 (AB), 67 overrides

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| GIS501_HOMESCREENUI | 4: APPLICATION_HOMESCREEN_APPLECARPLAY_ENABLED, APPLICATION_HOMESCREEN_MIRRORLINK_ENABLED, APPLICATION_HOMESCREEN_ANDROIDAUTO_ENABLED (Boolean, all false), EditingHomeScreenDriverWorkload (Enumeration 3) | APPLECARPLAY true → false, ANDROIDAUTO true → false; MIRRORLINK false in stock; Enumeration = stock |
| GIS502_TUNERHMI | 7: CategoriesByRegion, DirectTuneLockout, Explicit_Content_Menu_Item_On, MediaBrowseLockOut, RDS_Radio_Menu_Item_On, Slideshow_AlbumArt_LockOut, StationChannelListLockOut | none |
| GIS517_SEATSTATUSPANEUI | 3: Animation_of_seat_reference_transition, Animation_Transition_Between_Single_And_Dual_User_Views, SeatStatusPaneLockoutDriverWorkload | none |
| GIS605_HDTUNER | 14: TimeHD_SPSUpdate, HDMetaDataHoldTime, AM_HDBlendThreshold, FM_MPSBlendThreshold, FM_SPSBlendThreshold, DisplayAMCategory, HD_MRCOnOff, HD_DropTimer, HD_Blend… | none |
| GIS653_AMFMTUNERCOMMON | 3: AM_FM_Antenna1Type, AM_FM_FastSeekRate, AM_FM_FastTuneRate | none |
| GIS653_FMTUNER | 32: FMQualLow_In, FMQualLow_Out, FM_Deemphasis, FM_RDS_AF_switching_enabled, FM_RDS_Clocktime_enabled, FM_RDS_PI_ignore, FM_RDS_PSN_RT_enabled, FM_RDS_PTY31_enab… | none |
| LANGUAGEANDREGIONALIZATIONGLOBALA | 4: AVAILABLE_TARGET_SYSTEM_LANGUAGE_ENABLES, DEFAULT_SYSTEM_LANGUAGE, COUNTRY_CODE, REGIONS | none |

### Slot 06 — 87846371 (AA), 14 overrides

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| GIS350_SPEECHADAPTATION | 2: AbsoluteDisambiguationThreshold, DeltaDisambiguationThreshold | none |
| GIS582_SPEECH_RECOGNITION_SCREEN_FLOWS | 2: SR_ENABLE_STATIC_TEXT_DISPLAY, SR_ENABLE_VOICE_BARGE_IN | none |
| GM_SR_TUNINGFILES | 10 (BinaryFile): Default_VA_VR_UL, Default_VA_VR_Driver_UL, Default_VA_VR_Passenger_UL, Default_VA_VR_Mix_UL, AA_VR_UL, AA_VR_Mix_UL, CARPLAY_SIRI_UL, CARPLAY_SIRI_Mix_UL, BT… | none |

### Slot 07 — 85783460 (AA), 34 overrides (all 34 stock CalIDs)

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| BLUETOOTHFEATUREENABLES | 11 | ENABLE_HANDS_FREE_PROFILE, ENABLE_ADVANCED_AUDIO_DISTRIBUTION_PROFILE, ENABLE_PHONE_BOOK_ACCESS_PROFILE true → false (`eebd187` HFP, `f90024e` A2DP+PBAP) |
| BLUETOOTHHMIPERFORMANCE | 2 | none |
| HANDSFREE | 21 (BinaryFile) | none |

Types: 12 Boolean, 1 Integer, 21 BinaryFile. `ENABLE_AUDIO_VIDEO_REMOTE_CONTROL_PROFILE`,
`ENABLE_MESSAGING_ACCESS_PROFILE`, `ENABLE_DEVICE_IDENTIFICATION_PROFILE`,
`ENABLE_SERIAL_PORT_PROFILE`, `ENABLE_PERSONAL_AREA_NETWORK_PROFILE`, `ENABLE_WBS`,
`BT_IN_BAND_RINGING`, `K_AUTO_FAN_SPEED_REDUCTION_ENABLED` are true.

### Slot 0C — 85102312 (AB), 7 overrides (all Boolean false)

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| GIS502_TUNERHMI | 3: DAB_Source_Mode, HD_Radio_Menu_Item_On, SXM_Source_Mode | SXM_Source_Mode true → false; others false in stock |
| GIS582_SPEECH_RECOGNITION_SCREEN_FLOWS | 3: SR_ENABLE_XMRADIO, SR_ENABLE_DABRADIO, SR_ENABLE_HDRADIO | SR_ENABLE_XMRADIO true → false; others false in stock |
| GIS625_SXMTUNER | 1 of 2: SXM_Enabled (`_ysOddU1AEeO3UM5MzM17kw`) | true → false; `SXM_Default_Presets` not included |

### Slot 0D — 87846384 (AB), 13 overrides

| Group | Members (from this slot) | Diff vs stock |
|---|---|---|
| GIS501_HOMESCREENUI | 2: APPLICATION_HOMESCREEN_TRAILERING_ENABLED, APPLICATION_HOMESCREEN_VIDEO_ENABLED | none |
| GIS539_TRAILERAPPUI | 11: REAR_TRAILER_CAMERA_ENABLED, INTERIOR_TRAILER_CAMERA_ENABLED, REAR_TRAILER_GUIDELINES_ENABLED, LOAD_MONITORING_ENABLED, ESBZA_FEATURE_ENABLED, VEHICLE_TYPE, … | none |

Per-slot partition of shared group names: `GIS502_TUNERHMI` 1 (slot 04) / 7 (05) / 3 (0C);
`GIS501_HOMESCREENUI` 4 (05) / 2 (0D); `GIS582` 2 (06) / 3 (0C).

## Tests

`tests/test_toolkit.py`: 38 `def test` functions (`grep -c '    def test'`).

## Unverified

- Slot 04 GMBrand/GMModel/GMTrim writes accepted on the bench radio via `cal.write` over 0x613/0x614 (ReportCalibrationState 2 VALID), and the HighCountry boot logo observed — needs: bench write/response log (stated only in commit messages `638c8ab`, `396763c`).
- Slot 07 HFP/A2DP/PBAP writes accepted (`cal.verify` F182 part#/version match) — needs: bench write and F182 response log (stated only in commit messages `eebd187`, `f90024e`).
- Hardware acceptance of BUILD/EMPTY slots 02, 05, 06, 0B, 0C, 0D (not written to hardware per commit `2bda96b`) — needs: bench write log.
- `build_v2.py` location — possibly on a network drive (owner statement) — needs: path of the network drive/share to search.
