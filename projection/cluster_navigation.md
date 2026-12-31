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
| `ActiveRouteData.mManeuverByteArray` | field `private byte[] mManeuverByteArray` with setter `setManeuverByteArray(byte[])` in `info3.jar` (`GM_research/aaos/gm_aaos/2024_Silverado_ICE/emu/hy/re/info3.jadx/sources/gm/navigation/models/ActiveRouteData.java:34,195-197`, build `W231E-Y181.3.2-SIHM22B-499.3`); `VMS` `classes.dex` contains the string `setManeuverIcon` and 0 occurrences of `setManeuverByteArray` |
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

Panel HAL: `service vehiclepanel /vendor/bin/hw/vehiclepanel` (`IMG/vendor/etc/init/vehiclepanel.rc:1`). The process is `vehiclepanel`, user system (`evidence/enumeration/Y181/apr2026/raw/processes.txt:203`). `init.svc.vehiclepanel` is running (`apr2026/raw/all_properties.txt:175`). VINTF declares `vendor.gm.panel` 1.0 hwbinder with `@1.0::IPanel/default` and `@1.0::IPanelDiagnostics/default` (`IMG/vendor/etc/vintf/manifest.xml:418-431`). The `lshal` command from the shell user lists both as declared and `cannot be fetched from service manager (null)` (`evidence/enumeration/Y181/apr2026/raw/hal_list.txt:72-73,181-182`). The directory `IMG/vendor/etc/init/` has no init service named `vendor.gm.panel@1.0-service`.

Cluster processes: `com.gm.cluster` and `com.gm.vmsplugin` both run as user system. Their pids are: Y175 2158 / 2106 (`evidence/enumeration/Y175/raw/processes.txt:235,228`); Y181 apr2026 2068 / 2015 (`apr2026/raw/processes.txt:235,231`); jun2026 2118 / 2067 (`jun2026/raw/processes.txt:219,216`). In the Y181 2025-12-20 capture, `com.gm.cluster` has pid 2094 instead (`evidence/enumeration/Y181/raw/processes.txt:210`).

## NavSens pipelines (`IMG/vendor/etc/navsens_config.json`)

| Line | Producer | Consumer | Variant |
|---|---|---|---|
| 162 | `com.harman.navsensd.ublox_uart` | `ubx_to_gnss` | int_gps |
| 167 | `ublox_uart` | `ubx_to_genivi` | int_gps |
| 172 | `genivi_to_carplay` | `gm_gnss_hal` | all |
| 177 | `ublox_uart` | `ubx_to_navsens_hal` | int_gps |
| 203 | `angle_comp` | `genivi_to_sensors` | all |
| 207-208 | `genivi_to_sensors` | `gm_misalignment_correction` | all |
| 212-213 | `gm_misalignment_correction` | `sensors_hal` | all |

`ipcSensorData.ipc_channel` is `/dev/ipc/ipc4` (:16-19). Channel 4 is `gid=system,uid=system,rwx=0660,prio=30` (`IMG/vendor/etc/ipc4.cfg` `lchannel=index=4`).

`ublox_uart_cfg` (:73): `tty` `/dev/ttyACM0`, `cfg_rate_meas_rate` 500, `ucenter_tcp_enable` true.

## Vehicle HAL

`IMG/vendor/etc/init/android.hardware.automotive.vehicle@2.0-service-gm.rc:1-4`: `service gm_vehicle_hal /vendor/bin/hw/android.hardware.automotive.vehicle@2.0-service-gm`, `class vehicle_hal`, `user vehicle_network`, `group system inet`.

## VIP calibrations and IPC

Channel assignments: [platform/vip_ipc_ghs.md §3.2](../platform/vip_ipc_ghs.md#32-channel-assignments).

VIP boot log (VIP 2B.174.4.1, 2024-07-10): `[SS_SWC] cal_cluster_animation_ignore = 0`, `[SS_SWC] cal_cluster_hmiready_ignore = 0` (`evidence/enumeration/VIP_log_2B.174.4.1_10JUL24.txt:59-60`). CalDef definitions: `CLUSTER_ANIMATION_IGNORE` (GIS-618-494) and `CLUSTER_HMIREADY_IGNORE` (GIS-618-498), Boolean, "include/exclude the Instrument Panel Cluster" for animation play / HMI initialization (`reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/caldefs/GIS618_SystemState.caldef:306,346`).

## Car App Library (third-party)

Templates Host holds `CAR_DISPLAY_IN_CLUSTER` and `CAR_NAVIGATION_MANAGER` (above). API reference (Google documentation): https://developer.android.com/training/cars/apps/navigation, https://source.android.com/docs/automotive/displays/cluster_api.

## Unverified

- Cluster receives text/enum metadata only (maneuver enum, distance, road names, lane guidance), not video — needs: Ethernet capture of the SoC→cluster traffic during a maneuver.
- Info 3.7 cluster link is FSA over Automotive Ethernet: RemoteModuleHMI serviceId 1007, AAOS guest server `192.168.1.100:9002`, IPC client `192.168.1.106:65343`; 20-byte header, magic `0x5AA5`, no authentication; fn706/705/712 completed from a shell session (2026-06-21) — needs: raw session capture (transcript recorded in [platform/fsa_protocol.md](../platform/fsa_protocol.md)).
- Silverado cluster renders the app-provided bitmap for the imminent turn via a parallel URI-resolution channel (OnStar TBT side-channel or other FSA function) — needs: Ethernet capture during a maneuver; no code path writing URI bytes to a wire proto located.
- `ClusterIconContentProvider` authority (`getPackageName()+".ClusterIconContentProvider"`) used by `GoogleTemplatesHost.apk` is not registered by any manifest in the image — needs: manifest scan of the Y181B image cited by file.
- Step-list path (`h.b.e`) carries enum only; no URI — needs: full trace of the list consumer.
- Navigation path NavigationService → OnStarTurnByTurnManager → clusterService → vehiclepanel → cluster ECU; OnStar TBT is the central TBT hub; vehiclepanel bridges to the cluster — needs: call-path decompile or logs; conflicts with the live `VMSClusterService` rendering config.
- The `vehiclepanel` process serves `vendor.gm.panel@1.0` `IPanel`/`IPanelDiagnostics` at runtime — needs: `lshal` from a context allowed to query hwservicemanager for them.
- Live Y181B 2026-11-12 boot logs: `CAR.CLUSTER: initClusterNavigationService`, `bindInstrumentClusterRendererService, component: com.gm.vmsplugin/.VMSClusterService` (12 boots); `ClusterHalService: takeProperties: coreSupported=false, navigationStateSupported=false` (12); `AudioClusterPresentationService` media sources `GM CCPA` (`zeno.gmccpa.av.CarPlayMediaBrowserService`) and `Apple CarPlay` (`com.gm.server.carplay.service.internals.CarPlayMediaService`); gm_ccpa `route: routeGuidanceState=3 (was 0)` and NETPROBE `route_guidance:` maneuver lines; OnStar TBT and `MapsNavigationStateSupp: Unable to connect to Awareness API` as nav producers — needs: 2026-11-12 retained `main` log (not in evidence roots).
- NavigationStateProto descriptive fields (road_name, next_instruction, distance_to_next, turn_icon, lane_guidance) — needs: proto definition from the image.
- RGD field max lengths are configurable — needs: values of the `NMEMETANAME_IAP_RGD_MAX_*` keys from a session.
- Purpose of APKs consuming NavigationService (info3.jar, VTTProxyServer, GMOnStar, GMAlexa, GMTCPS, GMTrustedDevice, DelayedWKSApp, GMVAC, GMNotifications, diagnostics_pci_impl) — needs: manifest/decompile per package.
- Car App Library cluster rules (NF-9: map tiles only, non-interactive, dark theme) — needs: guideline source.
- Inter-VM endpoints reachable from `untrusted_app` (no `nodecon`/`netifcon`/`portcon` rules in Y181 `vendor_sepolicy.cil`/`plat_sepolicy.cil`) — needs: `ip route get` and socket attempt from an app context.
