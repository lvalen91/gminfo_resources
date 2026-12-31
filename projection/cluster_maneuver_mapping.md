# Cluster Maneuver Glyph Mapping

## ICE (Intel Apollo Lake, gminfo3.7, Y181B)

Source: `/Volumes/Y181B_cleanroom/os/system/priv-app/VMSPlugin/VMSPlugin.apk`, SHA-256 `d0b0ed6f4426ef3c5cce32a6b34a720eca4fc710c28187b74367c6f2ee00961f`, decompiled with `jadx`. Method `h.b.e(u)` (obfuscated; `sources/h/b.java:315-480`) switches on `yVar.D().z().ordinal()` (NavigationState proto maneuver type ordinal). The method assigns `gm.navigation.enums.TurnType`:

| Ordinal | TurnType |
|---|---|
| 1 | DEPART |
| 2, 50 | CONTINUE_STRAIGHT |
| 3 | CONTINUE_LEFT |
| 4 | CONTINUE_RIGHT |
| 5 | SLIGHT_LEFT |
| 6 | SLIGHT_RIGHT |
| 7 | TURN_LEFT |
| 8 | TURN_RIGHT |
| 9 | SHARP_LEFT |
| 10 | SHARP_RIGHT |
| 11 | U_TURN_LEFT |
| 12 | U_TURN_RIGHT |
| 13, 15, 17, 19 | ON_RAMP_LEFT |
| 14, 16, 18, 20 | ON_RAMP_RIGHT |
| 21, 23 | OFF_RAMP_LEFT |
| 22, 24 | OFF_RAMP_RIGHT |
| 25 | FORK_LEFT |
| 26 | FORK_RIGHT |
| 27 | MERGE_LEFT |
| 28 | MERGE_RIGHT |
| 29, 52, default | UNKNOWN |
| 30 | ROUNDABOUT_CCW_ENTER |
| 31, 41 | ROUNDABOUT_CCW_EXIT |
| 32 | ROUNDABOUT_CW_EXIT |
| 33 | ROUNDABOUT_CW_SHARP_RIGHT |
| 34 | ROUNDABOUT_CW_RIGHT |
| 35 | ROUNDABOUT_CW_SLIGHT_RIGHT |
| 36 | ROUNDABOUT_CW_STRAIGHT |
| 37 | ROUNDABOUT_CW_SHARP_LEFT |
| 38 | ROUNDABOUT_CW_LEFT |
| 39 | ROUNDABOUT_CW_SLIGHT_LEFT |
| 40 | ROUNDABOUT_CW_U_TURN |
| 42 | ROUNDABOUT_CCW_SHARP_RIGHT |
| 43 | ROUNDABOUT_CCW_RIGHT |
| 44 | ROUNDABOUT_CCW_SLIGHT_RIGHT |
| 45 | ROUNDABOUT_CCW_STRAIGHT |
| 46 | ROUNDABOUT_CCW_SHARP_LEFT |
| 47 | ROUNDABOUT_CCW_LEFT |
| 48 | ROUNDABOUT_CCW_SLIGHT_LEFT |
| 49 | ROUNDABOUT_CCW_U_TURN |
| 51 | FERRY |
| 53 | DESTINATION |
| 54 | DESTINATION_STRAIGHT |
| 55 | DESTINATION_LEFT |
| 56 | DESTINATION_RIGHT |

This decompile does not resolve the proto enum names for each ordinal. The jadx tool labels several `case` constants with unrelated `TrafficNoticeClass` names that share the integer value.

## Unverified

- Apple iAP2 `cpManeuverType` 0-53 meanings, iAP2 0x5201/0x5202 messages, field 0x0003, `JunctionElementExitAngle` 0x000b (driver-relative signed degrees) — needs: iAP2 catalog and captures (external `CPC200-CCPA_resources`, `carlink_navi_044653.log`).
- Android Auto supplies `NAVI_IMAGE(201)` PNG plus NaviJSON (`NaviManeuverType`, `NaviTurnSide`, `NaviTurnAngle`, `NaviRoundaboutExit`) — needs: adapter capture.
- Templates Host `NavigationStateConverterImpl.getNavStateType` flattens roundabout enter/exit to ENTER_AND_EXIT_CW/CCW. It forwards `roundabout_exit_number` and does not populate TypeV2. It buckets WITH_ANGLE exit angles at thresholds 1/6/46/136/171/190/225/315/355/361 into directional types — needs: Templates Host APK smali from the Y181B image.
- VMSPlugin reads only Type/TypeV2 and drops the roundabout exit number — needs: decompile of the Y181B proto builder path (the `h.b.e` switch above does not read an exit number).
- iAP2 → androidx angle conversion: CCW `(180 − a) mod 360`, CW `(180 + a) mod 360`, 0 → 360 — needs: on-vehicle validation (derived only).
- gminfo3.7 cluster renders the app bitmap via a `ClusterIconContentProvider` shim, and `TurnType` is secondary — needs: shim source and cluster capture.
- gminfo3.7 cluster renderer is a separate cluster ECU over Automotive Ethernet. It receives data only — needs: network capture or ECU analysis.
- gm_ccpa NETPROBE lines `route_guidance: comp=42 state=NoRouteSet(0) maneuvers=18 current=13`, `route_guidance: maneuver burst count=19 idx=0..18`, `routeGuidanceState=3 (was 0)`; no `NavigationState` emission toward `com.gm.vmsplugin` logged — needs: 2026-11-12 retained `main` log (not in evidence roots).
