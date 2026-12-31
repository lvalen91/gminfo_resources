# Third-Party Access to Platform APIs

Platform: ICE, Intel Apollo Lake (gminfo3.7), Android 12 (API 32). The build is Y181B `W231E-Y181.3.2-SIHM22B-499.3` unless stated. The Bluetooth and Wi-Fi tests use the Y175 build `W213E-Y175.5.2-SIHM22B-383.1`. This document does not cover the EV (470, Qualcomm).

## Summary

| Area | Access path for an unprivileged app | Evidence |
|---|---|---|
| Video codecs | Standard `MediaCodec`; Intel HW components registered in the runtime codec list | [video/video_codecs.md](../video/video_codecs.md) |
| Audio | Standard `AudioTrack` / `AudioRecord` / `AudioAttributes`; routing decided by AudioPolicy | `audio/audio_subsystem.md` |
| Bluetooth | Standard `android.bluetooth.*` with `BLUETOOTH_CONNECT/SCAN/ADVERTISE` | user-observed test (see Unverified for details) |
| Wi-Fi local hotspot | `WifiManager.startLocalOnlyHotspot()` with `ACCESS_FINE_LOCATION` | user-observed test (see Unverified for details) |

## Video codecs (runtime list)

Source: `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gmccpa_probe_20260909_225421/codecs.txt`.

| Codec | Component | Registered at runtime |
|---|---|---|
| H.264 decode | `OMX.Intel.hw_vd.h264` | yes (:463) |
| H.265 decode | `OMX.Intel.hw_vd.h265` | yes (:594) |
| VP8 decode | `OMX.Intel.hw_vd.vp8` | yes (:767) |
| VP9 decode | `OMX.Intel.hw_vd.vp9` | yes (:854) |
| VC-1 decode | `OMX.Intel.hw_vd.vc1` | no — declared in `/vendor/etc/media_codecs.xml:79-88`, absent from runtime list |
| MPEG-2 decode | none in `/vendor/etc/media_codecs.xml`; `c2.android.mpeg2.decoder` declared `domain="tv"` (disabled) in the swcodec apex XML | no |
| H.264 encode | `OMX.Intel.hw_ve.h264` | yes (:1184) |
| H.265 encode | `OMX.Intel.hw_ve.h265` | yes (:1282) |
| H.264 secure decode | `OMX.Intel.hw_vd.h264.secure` (`feature-secure-playback`) | yes (:496) |
| H.265 secure decode | `OMX.Intel.hw_vd.h265.secure` | yes (:625) |

`/Volumes/Y181B_cleanroom/os/vendor/etc/mfx_omxil_core.conf` is present.

gm_ccpa package `android.car.usb.handler`: userId 10123, UID 1010123 as user 10 (`gmccpa_probe_20260909_225421/pkg_detail.txt:34`).

## Audio

The bus configuration has 8 output bus devices, 48000 Hz, 2 channels (`evidence/enumeration/Y181/apr2026/raw/car_service.txt:419-513`). The usage-to-bus mapping (same table as [audio/audio_subsystem.md](../audio/audio_subsystem.md#usage-to-bus)):

| Usage (AudioAttributes int) | CarAudioContext | Output bus | Policy mix |
|---|---|---|---|
| UNKNOWN (0), MEDIA (1), GAME (14) | MUSIC | bus0_media_out | Mix 8 |
| EMERGENCY (1000), SAFETY (1001), VEHICLE_STATUS (1002), ANNOUNCEMENT (1003) | EMERGENCY, SAFETY, VEHICLE_STATUS, ANNOUNCEMENT | bus0_media_out | Mix 8 |
| ASSISTANCE_NAVIGATION_GUIDANCE (12) | NAVIGATION | bus1_navigation_out | Mix 4 |
| ASSISTANCE_ACCESSIBILITY (11), ASSISTANT (16) | VOICE_COMMAND | bus2_voice_command_out | Mix 5 |
| NOTIFICATION_RINGTONE (6) (policy name `AUDIO_USAGE_NOTIFICATION_TELEPHONY_RINGTONE`) | CALL_RING | bus3_call_ring_out | Mix 6 |
| VOICE_COMMUNICATION (2), VOICE_COMMUNICATION_SIGNALLING (3) | CALL | bus4_call_out | Mix 7 |
| ALARM (4) | ALARM | bus5_alarm_out | Mix 3 |
| NOTIFICATION (5), NOTIFICATION_COMMUNICATION_REQUEST (7), NOTIFICATION_COMMUNICATION_INSTANT (8), NOTIFICATION_COMMUNICATION_DELAYED (9), NOTIFICATION_EVENT (10) | NOTIFICATION | bus6_notification_out | Mix 1 |
| ASSISTANCE_SONIFICATION (13) | SYSTEM_SOUND | bus7_system_sound_out | Mix 2 |
| VIRTUAL_SOURCE (15), CALL_ASSISTANT (17) | INVALID (0) | none | none |

Sources. Usage to context: `/Volumes/Y181B_cleanroom/os/system/priv-app/CarService/CarService.apk` class `com.android.car.audio.CarAudioContext`, static `CONTEXT_TO_USAGES` (jadx; CALL_ASSISTANT absent from the table, `getContextForUsage` default 0); context→bus `/Volumes/Y181B_cleanroom/os/vendor/etc/car_audio_configuration.xml:25-79`; live usage rules per bus `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/adb/Y181/gm_enum_20260909_225158/raw/dumpsys_media_audio_policy.txt:2711-2778` (Audio Policy Mix 1-8). These buses have no CarAudio context and no policy mix: `bus8_ecall_ring_out`, `bus11_mix_unduck_out`, `bus12_audio_cue_out`, `bus13_high_priority_mutex_out`.

## SELinux

| Item | Value | Evidence |
|---|---|---|
| Runtime mode | `Enforcing` | `GM_research/.../gm_enum_20260909_225158/raw/selinux_status.txt:1` |
| `ro.boot.selinux` | `permissive` | same capture, `all_properties.txt:390` |
| `com.gm.server.NavigationService` label | `gm_domain_service_nav` | `/Volumes/Y181B_cleanroom/os/product/etc/selinux/product_service_contexts:47` |
| `gm.onstar.OnStarTurnByTurnManager` label | `gm_domain_service` | same file :29 |
| `mediacodec` domain attributes | `(typeattributeset hal_omx (mediacodec))`, `(typeattributeset hal_omx_server (mediacodec))` | `evidence/enumeration/Y181/pulled_files/vendor_sepolicy.cil:166,168` |

## Unverified

- Intel Media SDK (MFX) → VA-API → VA driver chain behind the OMX components — needs: library dependency listing of the OMX components.
- Encoder example settings (1080p60, 15 Mbit/s, High, L4.2, NV12) and the 4K60/1080p60/720p60 at 40 Mbit/s performance table — needs: encoder test on the unit (declared blocks-per-second limit gives 30 fps at 3840x2160).
- gm_ccpa runtime use of `OMX.Intel.hw_vd.h265` at 2400x960 (NETPROBE), `AudioTrack` USAGE_MEDIA 48 kHz stereo, `VOICE_COMMUNICATION` capture, and 98 `Access denied finding property "OMX.Intel.debug"` lines — needs: 2026-11-12 retained `main` log (not in evidence roots); live HEVC 2400x960 decode not located in any evidence.
- Apps cannot access the audio stack below AudioFlinger (`audio.primary.broxton.so`, `libias-audio-smartx.so`, PulseAudio, AVB stream handler, SST drivers, Harman SSE/AEC/NS/AGC) — needs: the library list from the vendor image.
- It is not known if AudioFlinger gives `AUDIO_OUTPUT_FLAG_FAST` to a third-party app. The 47 logcat files in `GM_research/carplay/potato_SBC/ext_USB_backups/20260620.dmg` (`logcat/`) contain 54 `AudioTrack: createTrack_l(N): AUDIO_OUTPUT_FLAG_FAST denied by server` lines. The lines are from `com.android.systemui` (35), `com.gm.domain.server.delayed:CarplayService` (18) and `com.android.bluetooth` (1), for example `logcat/20260211/logcat_20260211_161504.log:21607` and `logcat/20260213/logcat_20260213_181803.log:86126,201734`. No line is from a third-party app. — needs: a FAST `AudioTrack` request from a sideloaded app on the unit, with a logcat capture.
- Y175 Bluetooth test (2026-11-28, sideloaded `com.btprobe.test`, ordinary runtime permissions only): SDP record + RFCOMM listen registered and connectable (channels 4 and 23 observed); SDP advertisement under UUID `00000000-deca-fade-deca-deafdecacaff`; `fetchUuidsWithSdp()` live query; outbound RFCOMM; SSP pairing via native Add Phone UI; native projection services showed no reaction; `HEADSET_CLIENT` policy stayed undecided while `PBAP_CLIENT`/`MAP_CLIENT` auto-enabled at bonding — needs: test logs and `dumpsys bluetooth_manager` capture.
- Y175 Wi-Fi test (2026-11-28): `startLocalOnlyHotspot()` succeeded with `ACCESS_FINE_LOCATION`, including from Wi-Fi off; failed from a background receiver with `SecurityException`; returned `ERROR_INCOMPATIBLE_MODE` while GM tethering active; `isStaApConcurrencySupported=true`; external client joined and TCP worked — needs: test logs and `dumpsys wifi` capture.
- `gm.wifi.IGMWlanService` (binder #69) `find` denied for `untrusted_app` (`avc: denied { find } ... tcontext=u:object_r:gm_domain_service:s0 ... permissive=0`, 2026-10-05); GM tethering requires `TETHER_PRIVILEGED` held only by `com.gm.domain.server.delayed`; no GM permission contains `wifi`/`wlan`/`tether` — needs: `avc_denials.txt`, `services.txt`, `permissions_full.txt` from that session (not in evidence roots).
- Exported/unprotected component inventory of Y181 system/product APK manifests (259 APKs) and per-provider query results from the 2026-10-06 harness session — needs: saved manifest dump and session output (not in evidence roots). Owner-side review item; not expanded here.
- `prot=normal` GM permissions (`READ_VEHICLE_STATE`, `READ_CLIMATE`, `READ_VEHICLE_INFORMATION`, `ACCESS_VEHICLE_DATA_SERVICE`, `READ_PROJECTION_INFO`) are granted to sideloaded apps while the backing services' SELinux labels (`gm_vehiclemanager_service`, `gm_domain_service`, `gm_cluster_service`) deny `find`; `gm_domain_service_nav` is findable — needs: CIL rule cites and the session record.
- `CarClusterManager` HAL path is a no-op on gminfo37 — needs: code or log cite.
