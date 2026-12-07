# Cluster Navigation Pipeline

Platform: ICE, Intel Apollo Lake (gminfo3.7), build `W231E-Y181.3.2-SIHM22B-499.3`, Android 12 (API 32).

Evidence tags:

| Tag | Source |
|---|---|
| `IMG` | `/Volumes/Y181B_cleanroom/os` |
| `SVC` | `evidence/enumeration/Y181/jun2026/raw/service_list.txt` |
| `CAR` | `evidence/enumeration/Y181/apr2026/raw/car_service.txt` |
| `VMS` | `IMG/system/priv-app/VMSPlugin/VMSPlugin.apk` (SHA-256 `d0b0ed6f4426ef3c5cce32a6b34a720eca4fc710c28187b74367c6f2ee00961f`), `jadx` output `sources/h/b.java` |

## Cluster renderer service (live)

| Item | Value | Evidence |
|---|---|---|
| Rendering service config | `mRenderingServiceConfig:com.gm.vmsplugin/.VMSClusterService` | `CAR:556` |
| Cluster HAL | `mIsCoreSupported:false`, `mIsNavigationStateSupported:false` | `CAR:1054-1055` |
| `clusterService` | `[gm.cluster.IClusterHmi]` | `SVC:55` |
| `com.gm.server.NavigationService` | `[gm.navigation.INavigationService]` | `SVC:61` |

SELinux service contexts (`IMG/product/etc/selinux/product_service_contexts`):

```
29: gm.onstar.OnStarTurnByTurnManager   u:object_r:gm_domain_service:s0
47: com.gm.server.NavigationService     u:object_r:gm_domain_service_nav:s0
```

## VMSPlugin maneuver handling (`VMS`)

| Item | Finding |
|---|---|
| Active-route builder `h.b.b(Context, u)` (lines 78-175) | calls `activeRouteData2.setManeuverIcon(uriA)` (line 162); no `setManeuverType` call in the class |
| Step list builder `h.b.e(u)` (lines 315-480) | maps maneuver-type ordinal to `gm.navigation.enums.TurnType`; table in [cluster_maneuver_mapping.md](cluster_maneuver_mapping.md) |

## CarPlay route-guidance strings

`IMG/system/lib64/libNmeIAP.so` (3,001,488 B):

```
RouteGuidanceDisplayComponent
CinemoIAPRouteGuidance
OnRouteGuidanceUpdate
OnRouteGuidanceManeuverUpdate
OnLaneGuidanceInformation
StartRouteGuidanceUpdates
StopRouteGuidanceUpdates
NMEMETANAME_IAP_RGD_COMPONENT_NAME
NMEMETANAME_IAP_RGD_MAX_CURRENT_ROAD_NAME_LENGTH
NMEMETANAME_IAP_RGD_MAX_AFTER_MANEUVER_ROAD_NAME_LENGTH
NMEMETANAME_IAP_RGD_MAX_MANEUVER_DESCRIPTION_LENGTH
NMEMETANAME_IAP_RGD_MAX_LANE_GUIDANCE_DESCRIPTION_LENGTH
NMEMETANAME_IAP_RGD_MAX_LANE_GUIDANCE_STORAGE_CAPACITY
NMEMETANAME_IAP_RGD_MAX_GUIDANCE_MANEUVER_CAPACITY
NMEMETANAME_IAP_RGD_MAX_DESTINATION_NAME_LENGTH
```

`IMG/system/lib64/libNmeCarPlay.so`: `screen=%s(%s), main_audio=%s(%s), speech=%s, phone=%s, turn_by_turn=%s, szreason=%s`.

`IMG/system/lib64/libNmeNav.so` (208,936 B): `SetSecondaryVideo`, `GetSecondaryVideoAttributes`, `SetSecondaryAudio`, `GetSecondaryAudioAttributes` (`NmeNavCommands::`).

## Permissions

`IMG/product/etc/permissions/privapp-permissions-car.xml:111-117`:

```xml
<privapp-permissions package="com.google.android.apps.maps">
    <permission name="android.permission.CONNECTIVITY_USE_RESTRICTED_NETWORKS"/>
    <permission name="android.car.permission.CAR_DISPLAY_IN_CLUSTER"/>
    <permission name="android.car.permission.CAR_NAVIGATION_MANAGER"/>
    <permission name="android.car.permission.VMS_PUBLISHER"/>
    <permission name="android.car.permission.VMS_SUBSCRIBER"/>
</privapp-permissions>
```

`IMG/product/etc/permissions/com.google.android.car.templateshost.xml`: `CAR_DISPLAY_IN_CLUSTER` (:21), `CAR_NAVIGATION_MANAGER` (:24), `TEMPLATE_RENDERER` (:27), `CONTROL_INCALL_EXPERIENCE` (:30), `QUERY_ALL_PACKAGES` (:35); feature `android.software.car.templates_host` (:40).

## Cluster files (`IMG`)

| File | Size (B) |
|---|---|
| `system/priv-app/ClusterService/ClusterService.apk` | 2,916,467 (2.78 MiB) |
| `system/framework/info3_cluster.jar` | 338,174 |
| `system/etc/permissions/info3_cluster_library.xml` | — |
| `system/etc/sysconfig/com.gm.cluster.powersave.xml` | — |
| `vendor/bin/hw/vehiclepanel` | 71,864 |
| `vendor/etc/navsens_config.json` | — |

ClusterService.apk navigation assets (`unzip -l`), selection: `assets/Extended/C1/quick_turn_primary_maneuver.png`, `assets/Extended/C1/quick_turn_secondary_maneuver.png`, `assets/Extended/C2/arrow_bg.png`, `arrow_bg_enhanced.png`, `guidance_arrow_enhanced_small.png`, `nav_distance_window.png`, `nav_compass_window_small.png`, `directions_sign.png`, `carplay_icon.png`, `nav_transfer_alert_onstar.png`, `assets/Extended/C4A/nav_burn_down_fill_partial.png`, `assets/Extended/HUD/navigation_icon.png`.

## NavSens pipelines (`IMG/vendor/etc/navsens_config.json`)

| Line | Producer | Consumer | Variant |
|---|---|---|---|
| 162 | `com.harman.navsensd.ublox_uart` | `ubx_to_gnss` | int_gps |
| 167 | `ublox_uart` | `ubx_to_genivi` | int_gps |
| 172 | `genivi_to_carplay` | `gm_gnss_hal` | all |
| 177 | `ublox_uart` | `ubx_to_navsens_hal` | int_gps |

`ublox_uart_cfg` (:73): `tty` `/dev/ttyACM0`, `cfg_rate_meas_rate` 500, `ucenter_tcp_enable` true.

## Vehicle HAL

`IMG/vendor/etc/init/android.hardware.automotive.vehicle@2.0-service-gm.rc:1-4`: `service gm_vehicle_hal /vendor/bin/hw/android.hardware.automotive.vehicle@2.0-service-gm`, `class vehicle_hal`, `user vehicle_network`, `group system inet`.

## VIP calibrations and IPC

Channel assignments: [platform/vip_ipc_ghs.md §3.2](../platform/vip_ipc_ghs.md#32-channel-assignments).

## Car App Library (third-party)

Templates Host holds `CAR_DISPLAY_IN_CLUSTER` and `CAR_NAVIGATION_MANAGER` (above). API reference (Google documentation): https://developer.android.com/training/cars/apps/navigation, https://source.android.com/docs/automotive/displays/cluster_api.

## Unverified

- Cluster receives text/enum metadata only (maneuver enum, distance, road names, lane guidance), not video — needs: Ethernet capture of the SoC→cluster traffic during a maneuver.
- Info 3.7 cluster link is FSA over Automotive Ethernet: RemoteModuleHMI serviceId 1007, AAOS guest server `192.168.1.100:9002`, IPC client `192.168.1.106:65343`; 20-byte header, magic `0x5AA5`, no authentication; fn706/705/712 completed from a shell session (2026-06-21) — needs: raw session capture (transcript recorded in [platform/fsa_protocol.md](../platform/fsa_protocol.md)).
- Silverado cluster renders the app-provided bitmap for the imminent turn via a parallel URI-resolution channel (OnStar TBT side-channel or other FSA function) — needs: Ethernet capture during a maneuver; no code path writing URI bytes to a wire proto located.
- `ClusterIconContentProvider` authority (`getPackageName()+".ClusterIconContentProvider"`) used by `GoogleTemplatesHost.apk` is not registered by any manifest in the image — needs: manifest scan of the Y181B image cited by file.
- `mManeuverByteArray` defined on `ActiveRouteData` and not populated by VMSPlugin — needs: Y181B `ActiveRouteData` class cite.
- Step-list path (`h.b.e`) carries enum only; no URI — needs: full trace of the list consumer.
- Navigation path NavigationService → OnStarTurnByTurnManager → clusterService → vehiclepanel → cluster ECU; OnStar TBT is the central TBT hub; vehiclepanel bridges to the cluster — needs: call-path decompile or logs; conflicts with the live `VMSClusterService` rendering config.
- `vendor.gm.panel@1.0::IPanel/default`, `IPanelDiagnostics/default`, service `vendor.gm.panel@1.0-service` — needs: `lshal`/manifest cite.
- NavSens IPC channel `/dev/ipc/ipc4`; `genivi_to_sensors → gm_misalignment_correction → sensors_hal` pipeline — needs: config line cite.
- VIP calibrations `cal_cluster_animation_ignore` / `cal_cluster_hmiready_ignore` default 0 — needs: CalDef or VIP calibration table cite.
- `com.gm.cluster` runs as PID 2094 (system user) and coexists with `com.gm.vmsplugin` (Y175 live check) — needs: process listing cite.
- Live Y181B 2026-11-12 boot logs: `CAR.CLUSTER: initClusterNavigationService`, `bindInstrumentClusterRendererService, component: com.gm.vmsplugin/.VMSClusterService` (12 boots); `ClusterHalService: takeProperties: coreSupported=false, navigationStateSupported=false` (12); `AudioClusterPresentationService` media sources `GM CCPA` (`zeno.gmccpa.av.CarPlayMediaBrowserService`) and `Apple CarPlay` (`com.gm.server.carplay.service.internals.CarPlayMediaService`); gm_ccpa `route: routeGuidanceState=3 (was 0)` and NETPROBE `route_guidance:` maneuver lines; OnStar TBT and `MapsNavigationStateSupp: Unable to connect to Awareness API` as nav producers — needs: 2026-11-12 retained `main` log (not in evidence roots).
- NavigationStateProto descriptive fields (road_name, next_instruction, distance_to_next, turn_icon, lane_guidance) — needs: proto definition from the image.
- RGD field max lengths are configurable — needs: values of the `NMEMETANAME_IAP_RGD_MAX_*` keys from a session.
- Purpose of APKs consuming NavigationService (info3.jar, VTTProxyServer, GMOnStar, GMAlexa, GMTCPS, GMTrustedDevice, DelayedWKSApp, GMVAC, GMNotifications, diagnostics_pci_impl) — needs: manifest/decompile per package.
- Car App Library cluster rules (NF-9: map tiles only, non-interactive, dark theme) — needs: guideline source.
- Inter-VM endpoints reachable from `untrusted_app` (no `nodecon`/`netifcon`/`portcon` rules in Y181 `vendor_sepolicy.cil`/`plat_sepolicy.cil`) — needs: `ip route get` and socket attempt from an app context.
