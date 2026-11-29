# Third-Party Access to Intel APIs

**Device:** GM Info 3.7 (gminfo37)
**Platform:** Intel Apollo Lake (Broxton)
**Android Version:** 12 (API 32)
**Analysis Date:** December 2025 - February 2026

---

## Executive Summary

| API | Third-Party Access | Method |
|-----|-------------------|--------|
| **Intel Media SDK (Video)** | **YES** (indirect) | Standard Android MediaCodec API; the Intel Media SDK (MFX) is abstracted behind Android's codec framework |
| **Intel IAS SmartX (Audio)** | **NO** | Below HAL barrier, not exposed; Intel IAS SmartX, Intel SST, and audio routing are not directly accessible, and apps are limited to the standard Android AudioTrack/AudioRecord APIs |
| **Bluetooth (pairing, SDP, RFCOMM)** | **YES** | Standard `android.bluetooth.*` SDK only; ordinary runtime permissions (`BLUETOOTH_CONNECT`/`BLUETOOTH_SCAN`/`BLUETOOTH_ADVERTISE`), no `BLUETOOTH_PRIVILEGED` |
| **Wi-Fi Local Hotspot (`WifiManager.startLocalOnlyHotspot()`)** | **YES** | Standard AOSP framework API; only `ACCESS_FINE_LOCATION` needed. Separate from GM's own WLAN service (SELinux-blocked) and GM's branded tethering (needs `TETHER_PRIVILEGED`) — see Wi-Fi section below |

---

## Video: Accessible via MediaCodec

### Overview

Access is indirect, through MediaCodec (see Executive Summary).

### Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     THIRD-PARTY VIDEO ACCESS                        │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Third-Party App                                                    │
│       │                                                             │
│       │  Standard Android API                                       │
│       ▼                                                             │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  MediaCodec.createDecoderByType("video/avc")                │   │
│  │                    or                                        │   │
│  │  MediaCodec.createByCodecName("OMX.Intel.hw_vd.h264")       │   │
│  └──────────────────────────┬──────────────────────────────────┘   │
│                             │                                       │
│                             │  Android automatically routes to:     │
│                             ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  OMX.Intel.hw_vd.h264  (Hardware - preferred)               │   │
│  │          or                                                  │   │
│  │  c2.android.avc.decoder (Software - fallback)               │   │
│  └──────────────────────────┬──────────────────────────────────┘   │
│                             │                                       │
│                             ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  Intel Media SDK (MFX) → VA-API → i965 → VPU                │   │
│  │  (Transparent to application)                                │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### Available Codecs

| Codec | Component Name | Third-Party Access |
|-------|----------------|-------------------|
| H.264 Decode | `OMX.Intel.hw_vd.h264` | **YES** |
| H.265 Decode | `OMX.Intel.hw_vd.h265` | **YES** |
| VP8 Decode | `OMX.Intel.hw_vd.vp8` | **YES** |
| VP9 Decode | `OMX.Intel.hw_vd.vp9` | **YES** |
| VC-1 Decode | `OMX.Intel.hw_vd.vc1` | **YES** |
| MPEG-2 Decode | `OMX.Intel.hw_vd.mp2` | **YES** |
| H.264 Encode | `OMX.Intel.hw_ve.h264` | **YES** |
| H.265 Encode | `OMX.Intel.hw_ve.h265` | **YES** |
| H.264 Secure | `OMX.Intel.hw_vd.h264.secure` | **NO** (DRM only) |
| H.265 Secure | `OMX.Intel.hw_vd.h265.secure` | **NO** (DRM only) |

### Code Examples

#### Query Available Intel Codecs

```java
import android.media.MediaCodecList;
import android.media.MediaCodecInfo;

public List<String> getIntelCodecs() {
    List<String> intelCodecs = new ArrayList<>();
    MediaCodecList codecList = new MediaCodecList(MediaCodecList.ALL_CODECS);

    for (MediaCodecInfo info : codecList.getCodecInfos()) {
        if (info.getName().startsWith("OMX.Intel")) {
            intelCodecs.add(info.getName());
        }
    }
    return intelCodecs;
}
```

#### Create Decoder (Auto-Select Best)

```java
import android.media.MediaCodec;
import android.media.MediaFormat;

// Android will prefer hardware codec if available
MediaCodec decoder = MediaCodec.createDecoderByType("video/avc");

MediaFormat format = MediaFormat.createVideoFormat("video/avc", 1920, 1080);
decoder.configure(format, surface, null, 0);
decoder.start();
```

#### Create Decoder (Explicitly Request Intel)

```java
// Explicitly request Intel hardware decoder
MediaCodec decoder = MediaCodec.createByCodecName("OMX.Intel.hw_vd.h264");

MediaFormat format = MediaFormat.createVideoFormat("video/avc", 1920, 1080);
decoder.configure(format, surface, null, 0);
decoder.start();
```

#### Query Codec Capabilities

```java
import android.media.MediaCodecInfo.CodecCapabilities;
import android.media.MediaCodecInfo.VideoCapabilities;

MediaCodecList codecList = new MediaCodecList(MediaCodecList.ALL_CODECS);
MediaCodecInfo codecInfo = codecList.findDecoderForFormat(
    MediaFormat.createVideoFormat("video/avc", 1920, 1080));

if (codecInfo != null && codecInfo.getName().startsWith("OMX.Intel")) {
    CodecCapabilities caps = codecInfo.getCapabilitiesForType("video/avc");
    VideoCapabilities vidCaps = caps.getVideoCapabilities();

    // Check 4K support
    boolean supports4K = vidCaps.isSizeSupported(3840, 2160);

    // Check frame rate support
    boolean supports60fps = vidCaps.areSizeAndRateSupported(1920, 1080, 60);

    // Get bitrate range
    Range<Integer> bitrateRange = vidCaps.getBitrateRange();
}
```

#### Optimal Encoding Settings for GM AAOS

```java
MediaFormat format = MediaFormat.createVideoFormat("video/avc", 1920, 1080);

// Frame rate
format.setInteger(MediaFormat.KEY_FRAME_RATE, 60);

// Bitrate (15 Mbps recommended for 1080p60)
format.setInteger(MediaFormat.KEY_BIT_RATE, 15_000_000);

// I-frame interval (1 second)
format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);

// Color format (NV12 for hardware codec)
format.setInteger(MediaFormat.KEY_COLOR_FORMAT,
    MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420SemiPlanar);

// Profile (High for better compression)
format.setInteger(MediaFormat.KEY_PROFILE,
    MediaCodecInfo.CodecProfileLevel.AVCProfileHigh);

// Level (4.1 for 1080p60)
format.setInteger(MediaFormat.KEY_LEVEL,
    MediaCodecInfo.CodecProfileLevel.AVCLevel41);

MediaCodec encoder = MediaCodec.createByCodecName("OMX.Intel.hw_ve.h264");
encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
encoder.start();
```

> **Measured confirmation, 2026-11-12 (Y181B radio, `main` log):** the `H.265 Decode` row is exercised in
> practice. gm_ccpa (`zeno.gmccpa`, a normal user-10 app, uid 1010123 [2026-11-12 correction: was
> written as "10123", missing a digit — `am_proc_start` reads `[10,pid,1010123,...]` (user, pid, uid) and NETPROBE reads `uid 1010123`; 2026-11-12 wording fix: they do not both read `uid=1010123 user=10`],
> process name
> `android.car.usb.handler`) creates `OMX.Intel.hw_vd.h265` via MediaCodec and renders `video/hevc`
> 2400x960 (`NETPROBE ... video-decoder UP OMX.Intel.hw_vd.h265 video/hevc 2400x960`; 13 plain `Created`/
> `Destroyed OMX.Intel.hw_vd.h265` pairs (25 including `.secure`) in `mediasdk_omx` [2026-11-12 recount: was "26"; these are mostly per-boot codec-list enumeration, only the 06:14:47.415 create aligns with gm_ccpa pid 3800]; up to ~63k frames rendered in one session, 0 AUs
> dropped). The `.secure` variants were also instantiated by the platform (24 `makeComponentInstance` lines, 12 each for `hw_vd.h264.secure` and `hw_vd.h265.secure`
> lines; the instantiating process was not checked, so do not attribute them to this app or to the platform). Audio side: the same app uses plain `AudioTrack` (USAGE_MEDIA, 48 kHz
> stereo), `AudioManager` focus requests, and `AudioRecord`-style `VOICE_COMMUNICATION` capture, all
> granted -- consistent with the "What Apps CAN Do" table below. `Access denied finding property
> "OMX.Intel.debug"` (98 lines) is a harmless SELinux property denial seen from the codec process.

### Performance Specifications

| Resolution | Max FPS | Max Bitrate | Notes |
|------------|---------|-------------|-------|
| 3840x2160 (4K) | 60 | 40 Mbps | Full hardware acceleration |
| 1920x1080 (1080p) | 60 | 40 Mbps | Recommended for projection |
| 1280x720 (720p) | 60 | 40 Mbps | Lower latency |

### Limitations

1. **No Direct MFX Access** - Apps cannot call Intel Media SDK functions directly
2. **Secure Codecs** - `.secure` variants only available for DRM content
3. **Color Format** - Hardware codecs prefer NV12 (YUV420SemiPlanar)
4. **Surface Required** - Hardware decode typically requires output to Surface

---

## Audio: NOT Accessible

### Overview

No direct access (see Executive Summary).

### Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     THIRD-PARTY AUDIO ACCESS                        │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Third-Party App                                                    │
│       │                                                             │
│       │  Standard Android API only                                  │
│       ▼                                                             │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  AudioTrack (playback)  /  AudioRecord (capture)            │   │
│  │  AudioAttributes.USAGE_MEDIA / USAGE_GAME / etc.            │   │
│  └──────────────────────────┬──────────────────────────────────┘   │
│                             │                                       │
│                             │  App has NO control over routing      │
│                             ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  AudioFlinger + AudioPolicyService                          │   │
│  │  (System decides bus based on AudioAttributes)              │   │
│  │                                                              │   │
│  │  USAGE_MEDIA        → bus0_media_out                        │   │
│  │  USAGE_ASSISTANCE   → bus2_voice_command_out                │   │
│  │  USAGE_NOTIFICATION → bus6_notification_out                 │   │
│  │  USAGE_VOICE_COMMUNICATION → bus4_call_out                  │   │
│  └──────────────────────────┬──────────────────────────────────┘   │
│                             │                                       │
│              ═══════════════╪═══════════════════════════════════   │
│              BARRIER - Apps cannot access below this line           │
│              ═══════════════╪═══════════════════════════════════   │
│                             │                                       │
│                             ▼                                       │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  Intel Audio HAL (audio.primary.broxton.so)                 │   │
│  │  Intel IAS SmartX (libias-audio-smartx.so)                  │   │
│  │  PulseAudio                                                 │   │
│  │  AVB Stream Handler                                         │   │
│  │  Intel SST Kernel Drivers                                   │   │
│  │  Harman Audio Processing (SSE, AEC, NS, AGC)                │   │
│  │                                                              │   │
│  │  *** NOT ACCESSIBLE TO THIRD-PARTY APPS ***                 │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### What Apps CAN Do

| Capability | API | Notes |
|------------|-----|-------|
| Play audio | AudioTrack | Standard playback |
| Record audio | AudioRecord | Microphone access (with permission) |
| Set usage type | AudioAttributes | Affects routing decision |
| Set content type | AudioAttributes | Affects processing |
| Query capabilities | AudioManager | Sample rates, formats |

### What Apps CANNOT Do

| Capability | Reason |
|------------|--------|
| Select specific audio bus | AudioPolicy controlled |
| Access IAS SmartX APIs | Not exposed |
| Configure PulseAudio | System-level |
| Access AVB streams | Kernel-level |
| Modify preprocessing | Harman proprietary |
| Control Harman effects | System-level |
| Bypass AudioFlinger | Sandboxed |

### Code Examples

#### Optimal Audio Playback

```java
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;

// Set proper attributes for correct bus routing
AudioAttributes attrs = new AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_MEDIA)  // Routes to bus0_media_out
    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
    .build();

// Use native sample rate (48000 Hz for GM AAOS)
AudioFormat format = new AudioFormat.Builder()
    .setSampleRate(48000)  // Native rate - no resampling
    .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
    .build();

int bufferSize = AudioTrack.getMinBufferSize(
    48000,
    AudioFormat.CHANNEL_OUT_STEREO,
    AudioFormat.ENCODING_PCM_16BIT
);

AudioTrack track = new AudioTrack.Builder()
    .setAudioAttributes(attrs)
    .setAudioFormat(format)
    .setBufferSizeInBytes(bufferSize)
    .setTransferMode(AudioTrack.MODE_STREAM)
    .build();

track.play();
// Write audio data...
```

#### Audio Recording (with Permission)

```java
import android.media.AudioRecord;
import android.media.MediaRecorder;

// Requires RECORD_AUDIO permission
int sampleRate = 16000;  // Common for voice
int bufferSize = AudioRecord.getMinBufferSize(
    sampleRate,
    AudioFormat.CHANNEL_IN_MONO,
    AudioFormat.ENCODING_PCM_16BIT
);

AudioRecord recorder = new AudioRecord(
    MediaRecorder.AudioSource.MIC,
    sampleRate,
    AudioFormat.CHANNEL_IN_MONO,
    AudioFormat.ENCODING_PCM_16BIT,
    bufferSize
);

recorder.startRecording();
// Read audio data...
```

#### Usage Types and Bus Routing

```java
// USAGE_MEDIA → bus0_media_out
AudioAttributes mediaAttrs = new AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_MEDIA)
    .build();

// USAGE_ASSISTANCE_NAVIGATION_GUIDANCE → bus1_navigation_out
AudioAttributes navAttrs = new AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
    .build();

// USAGE_ASSISTANT → bus2_voice_command_out
AudioAttributes assistantAttrs = new AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_ASSISTANT)
    .build();

// USAGE_NOTIFICATION → bus6_notification_out
AudioAttributes notifAttrs = new AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_NOTIFICATION)
    .build();

// USAGE_VOICE_COMMUNICATION → bus4_call_out
AudioAttributes callAttrs = new AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
    .build();
```

### Audio Bus Routing (System Controlled)

| AudioAttributes.USAGE_* | Routed To | Notes |
|------------------------|-----------|-------|
| USAGE_MEDIA | bus0_media_out | Music, video |
| USAGE_GAME | bus0_media_out | Games |
| USAGE_ASSISTANCE_NAVIGATION_GUIDANCE | bus1_navigation_out | Nav prompts |
| USAGE_ASSISTANT | bus2_voice_command_out | Voice assistant |
| USAGE_NOTIFICATION_RINGTONE | bus3_call_ring_out | Ringtone |
| USAGE_VOICE_COMMUNICATION | bus4_call_out | Phone calls |
| USAGE_ALARM | bus5_alarm_out | Alarms |
| USAGE_NOTIFICATION | bus6_notification_out | Notifications |
| USAGE_ASSISTANCE_SONIFICATION | bus7_system_sound_out | System sounds |
| USAGE_UNKNOWN (audio cue) | bus12_audio_cue_out *(HAL-internal, not a CarAudioService bus)* | Audio cues |

### Optimization Tips

1. **Use Native Sample Rate (48000 Hz)** - Avoids resampling overhead
2. **Set Proper AudioAttributes** - Ensures correct bus routing
3. **Use Appropriate Buffer Size** - Balance latency vs stability
4. **Request Low Latency** - Use `AudioTrack.PERFORMANCE_MODE_LOW_LATENCY` if needed

---

## Bluetooth: Accessible via Standard SDK

### Overview

Unlike GM's own WLAN binder service (blocked — see [SELinux Context](#selinux-context) below),
ordinary Bluetooth pairing, SDP service advertisement/discovery, and RFCOMM socket connections are
reachable by a sideloaded third-party app through nothing but the standard `android.bluetooth.*`
public SDK — no AIDL/binder call into any GM-specific service, no SELinux-gated resource, no signature
permission. This is an entirely new finding for this doc; there is no prior Bluetooth entry to
reconcile against.

> `[C] live-Y175 2026-11-28: a sideloaded, ordinary-signed test APK (package `com.btprobe.test`,
> installed via plain `adb install` — no Play-Store-style install path, no `android:sharedUserId`),
> requesting only the ordinary Android 12+ granular runtime permissions `BLUETOOTH_CONNECT`,
> `BLUETOOTH_SCAN` (with `neverForLocation`), and `BLUETOOTH_ADVERTISE` — no `BLUETOOTH_PRIVILEGED`,
> no signature permission — confirmed the capabilities below, all via public `android.bluetooth.*`
> classes, no AIDL/binder call into any GM-specific service. Tested on build
> `gm/full_gminfo37_gb/gminfo37:12/W213E-Y175.5.2-SIHM22B-383.1/213:user/release-keys` by a *separate*
> Claude Code bench session using plain `adb install` — not this repo's own `gm_bench_agent` harness.*

### Confirmed capabilities

| Capability | API | Result |
|---|---|---|
| SDP service advertisement + RFCOMM listen | `BluetoothAdapter.listenUsingInsecureRfcommWithServiceRecord(name, uuid)` | Real SDP record registered; externally discoverable (`sdptool browse` from a separate Linux BT host) and externally connectable. OS dynamically assigned the RFCOMM channel (observed channel 4 in one run, 23 in another), with the SDP record correctly reflecting it. |
| SDP advertisement under the CarPlay/iAP2 marker UUID | same API, UUID `00000000-deca-fade-deca-deafdecacaff` | Advertised and discovered successfully (see cross-reference note below). |
| Live SDP query against a bonded peer | `BluetoothDevice.fetchUuidsWithSdp()` + `ACTION_UUID` broadcast | Confirmed as a real live query, not a cache read — a just-added remote UUID was returned. |
| Outbound RFCOMM client | `BluetoothDevice.createRfcommSocketToServiceRecord(uuid)` + `.connect()` | Confirmed working bidirectionally against the listener path above. |
| Pairing/bonding | Radio's native "Add Phone" Bluetooth Settings UI (phone-initiated discoverability model) | Completed end-to-end with an external Linux BT device via standard SSP numeric-comparison pairing (passkey confirmed both sides); reached `Paired: yes` / `Bonded: yes`. |

No GM-specific permission, binder call, or privileged access was required anywhere in bonding, SDP
advertise/discover (either direction), or RFCOMM connect (either direction).

> **Cross-reference, not new information:** the iAP2 marker UUID itself
> (`00000000-deca-fade-deca-deafdecacaff`) and CarPlay's use of iAP2 are already documented in this
> repo under `projection/cluster_navigation.md` and `projection/cluster_maneuver_mapping.md`. What is
> new here is only the permission-model fact — a sideloaded app can advertise/discover under that UUID
> with no special access — not the UUID or the protocol.

### Native projection stack appears passive to ordinary Bluetooth activity

> `[C] live-Y175 2026-11-28: with a bonded, trusted external device advertising the real iAP2 SDP UUID,
> GM's own native CarPlay/Android Auto service processes (`CarPlayService` and siblings, in
> `com.gm.domain.server.delayed`) remained running and bound throughout, but showed no observable
> reaction — no outbound connection attempt, no SDP lookup — across BT power-cycling and an extended
> (25+ second) held-open ACL connection. Caveat: the peer was a generic Linux BlueZ device presenting
> the correct SDP/UUID signal, not a real iPhone, and this did not attempt to replicate any
> Apple-proprietary EIR/BLE manufacturer-specific advertisement data a genuine iPhone might also emit
> as a separate detection signal — solid for the tested signal, not an exhaustive negative.*

### Profile auto-connect is narrower than bonding alone

> `[C] live-Y175 2026-11-28: a bonded external device was given a real Hands-Free Audio-Gateway SDP
> record (UUID `0000111F`). The radio's own per-device Bluetooth profile connection-policy state
> (`dumpsys bluetooth_manager`) showed the `HEADSET_CLIENT` policy stayed at its default "undecided"
> value — not auto-enabled — even after the radio's SDP cache for that peer was confirmed refreshed to
> include the new UUID. I.e. simply bonding + presenting an AG-capable service does not by itself cause
> the native Bluetooth stack to auto-connect Hands-Free, and by extension does not activate GM's native
> Phone/Call UI or voice-assist for that device. Two unrelated profiles, `PBAP_CLIENT`/`MAP_CLIENT`, DID
> auto-enable at initial bonding time — flagged here as a narrower, separate behavior
> (contacts/messages access, not call/voice-assist).*

### Code Example

```java
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothServerSocket;
import java.util.UUID;

// No BLUETOOTH_PRIVILEGED, no signature permission -- just the ordinary
// Android 12+ runtime permissions BLUETOOTH_CONNECT/BLUETOOTH_SCAN/BLUETOOTH_ADVERTISE.
UUID iap2Uuid = UUID.fromString("00000000-deca-fade-deca-deafdecacaff");

BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
BluetoothServerSocket serverSocket =
    adapter.listenUsingInsecureRfcommWithServiceRecord("MyService", iap2Uuid);

// OS assigns the RFCOMM channel and publishes a real SDP record; accept() blocks
// until an external device connects.
```

---

## Wi-Fi: GM Service Blocked, Standard Hotspot API Accessible

### Overview

This section **extends, and does not contradict**, the GM WLAN binder-service finding already
documented under [SELinux Context](#selinux-context) ("Both doors are shut on Y175"). That finding is
specific to GM's own custom WLAN service and is unchanged by anything below. Live-Y175 bench testing,
2026-11-28, adds a third, previously-unexamined path — because "can a third-party app reach GM's WLAN
service" and "can a third-party app get Wi-Fi access-point capability at all" turn out to have
different answers: the standard AOSP framework exposes its own, unrelated hotspot API that never calls
into `gm.wifi.IGMWlanService` or anything else GM-specific.

| # | Path | Needs | Reachable by `untrusted_app`? |
|---|---|---|---|
| 1 | GM's own WLAN binder service, `gm.wifi.IGMWlanService` (binder service #69) | — | **NO** -- SELinux-blocked (`gm_domain_service` denies even `find()`); no GM-owned permission contains `wifi`/`wlan`/`tether` either. *(Already documented above, unchanged.)* |
| 2 | GM's own branded tethered-hotspot feature | `TETHER_PRIVILEGED` (`signature\|privileged`) | **NO** -- held only by `com.gm.domain.server.delayed`; no sideloaded app can hold a `signature\|privileged` permission. *(New, but consistent with #1 -- a second closed door, specific to the GM-branded path.)* |
| 3 | Standard AOSP `WifiManager.startLocalOnlyHotspot()` | `ACCESS_FINE_LOCATION` (ordinary runtime permission) | **YES** -- pure platform code, no GM involvement. *(New -- this is the path that actually answers "can a 3P app get an AP.")* |

### Confirmed details

> `[C] live-Y175 2026-11-28: `WifiManager.startLocalOnlyHotspot(callback, handler)` succeeded for the
> unprivileged `com.btprobe.test` test app, requiring only `ACCESS_FINE_LOCATION` plus the ordinary,
> non-runtime-prompted `ACCESS_WIFI_STATE`/`CHANGE_WIFI_STATE`. Confirmed by a *separate* Claude Code
> bench session (sideloaded APK via plain `adb install`), not this repo's own `gm_bench_agent` harness,
> on the same physical Y175 bench radio this doc documents.*

- **Works even from Wi-Fi fully off.** Succeeded starting from the main Wi-Fi radio powered off
  (`wifi_on=0`) -- the API brought up whatever radio state it needed on its own, no other intervention
  needed. This matches the API's documented purpose: it exists specifically so apps can get a local AP
  without the privileged `setWifiEnabled()`/tethering path that has been closed to ordinary apps since
  Android 10.
- **Foreground-only, by Android's own location enforcement -- not a GM restriction.** Invoking from a
  background `BroadcastReceiver` context failed with a `SecurityException` citing missing
  Coarse/Fine Location, even with the permission grant confirmed present. This is Android's
  foreground/background location-access enforcement, not a real permission gap -- worth stating
  precisely since it could otherwise look like a false negative.
- **Mutually exclusive with GM's own hotspot, by stock AOSP design.** Failed with
  `ERROR_INCOMPATIBLE_MODE` ("Cannot start localOnlyHotspot when WiFi Tethering is active") while GM's
  own tethered hotspot feature was simultaneously running. This is a stock AOSP platform restriction
  (no two simultaneous access points via this specific API), not anything GM-specific; with GM's
  hotspot off, `startLocalOnlyHotspot()` succeeds cleanly. The device reports
  `isStaApConcurrencySupported=true`, a separate capability (STA+AP concurrency, not AP+AP).
- **End-to-end confirmed, twice, in separate runs.** A real external device joined the resulting
  independent AP (platform-generated `AndroidShare_XXXX`-style SSID and WPA2 passphrase), received a
  DHCP lease, and was confirmed as a connected client in the radio's own `dumpsys wifi` state. GM's own
  native SoftAP state (observed separately, in an earlier comparison run where it was the one active)
  was confirmed completely unaffected by the LocalOnlyHotspot activity.
- **Ordinary TCP works over the resulting link.** A plain `java.net.ServerSocket`/`Socket` connection
  was confirmed working bidirectionally over this independent AP's network from an external device --
  ordinary Java networking, no special API, works automatically once the interface/route exists. (Which
  port(s) are reachable through the platform's own firewall is out of scope here -- see
  `platform/ethernet_networking.md` and `platform/security.md` for that.)

**Bottom line:** GM's own WLAN service and GM's own branded tethering remain closed to third-party apps
exactly as already documented above. But neither is the same question as "can a third-party app create
a Wi-Fi access point" -- the standard AOSP `startLocalOnlyHotspot()` path answers yes, with nothing
more than an ordinary location permission.

---

## Comparison: Video vs Audio Access

| Aspect | Video (Intel Media SDK) | Audio (Intel IAS SmartX) |
|--------|------------------------|-------------------------|
| **Third-Party Access** | See Executive Summary | See Executive Summary |
| **Direct API Access** | NO (abstracted) | NO |
| **Hardware Acceleration** | YES (accessible) | YES (but transparent) |
| **Can Select Specific HW** | YES (`createByCodecName`) | NO |
| **Routing Control** | N/A | NO (AudioPolicy) |
| **Configuration** | MediaFormat | AudioAttributes only |
| **Documentation** | Intel SDK docs apply | N/A |

---

## SELinux Context

> **2026-11-12 runtime note:** SELinux is **Enforcing** on the live Y181B radio (`getenforce` ->
> `Enforcing`) even though `getprop ro.boot.selinux` reads `permissive`; do not treat the boot property
> as the runtime mode. gm_ccpa's process runs under the `android.car.usb.handler` process name with the
> app's own uid (u10a123), i.e. it is an unprivileged app that the car usb handler framework launches for
> the box's USB device, not a system component. [read: main/system logs `Start proc ...android.car.usb.handler/u10a123`; getenforce live]


From analysis of `vendor_sepolicy.cil`:

```
# MediaCodec service can access Intel OMX components
(typeattributeset hal_omx (mediacodec))
(typeattributeset hal_omx_server (mediacodec))

# Third-party apps (untrusted_app) use standard Android APIs
# They don't have direct access to HAL or vendor services
```

Third-party apps are sandboxed as `untrusted_app` and can only access:
- Standard Android framework APIs
- Registered system services via Binder

> `[C] live-Y175 2026-10-05: REFINED — "registered system services via Binder" is too permissive
> for GM services. Live PoC on Y175: a sideloaded `untrusted_app` (`com.poc.gmwlan`, uid 1010121,
> user 10) attempting to resolve `com.gm.server.wlanservice` was **SELinux-denied** —
> `avc: denied { find } ... tcontext=u:object_r:gm_domain_service:s0 tclass=service_manager
> permissive=0` [avc_denials.txt, 23:19:07]. The service **is registered** (binder service #69,
> `gm.wifi.IGMWlanService` [services.txt]) yet a 3P app cannot even `find` it, let alone bind —
> the `gm_domain_service` SELinux type gates it off from `untrusted_app` regardless of registration.
> So the accurate statement is: a 3P app reaches standard framework services and only those GM/
> vendor binder services whose SELinux type permits `untrusted_app` service_manager `find` — the
> GM-domain services (wlanservice and siblings under `gm_domain_service`) are NOT among them.
> Separately CONFIRMED: no GM-owned permission contains `wifi`/`wlan`/`tether` and the two live 3P
> packages define/hold no permissions [permissions_full.txt], so WLAN-service access is also not
> pm-grantable — there is no permission to request and the binder path is SELinux-blocked. Both
> doors are shut on Y175.*

> **See also:** the [Wi-Fi section](#wi-fi-gm-service-blocked-standard-hotspot-api-accessible) above
> extends this finding -- GM's WLAN service stays blocked exactly as stated here -- with a second,
> parallel closed door (GM's own branded tethering needs `TETHER_PRIVILEGED`) and a third, unrelated,
> open path (the standard AOSP `WifiManager.startLocalOnlyHotspot()` API), which answers the practical
> "can a 3P app get a Wi-Fi AP" question that this GM-specific finding does not.

---

## Recommendations for Third-Party Developers

### Video Applications

1. **Use MediaCodec API** - Standard and portable
2. **Query Codec Capabilities** - Check what's supported before configuring
3. **Prefer Hardware Codecs** - Better performance, lower power
4. **Use NV12 Color Format** - Native format for Intel HW
5. **Target 1080p or 2400x960 at 30fps (matches GM CarPlay behavior; 60fps supported by HW)** - Optimal for GM AAOS display (2400x960)

### Audio Applications

1. **Use Standard AudioTrack/AudioRecord** - Only option available
2. **Set Proper AudioAttributes** - Critical for correct routing
3. **Use 48000 Hz Sample Rate** - Native rate, no resampling
4. **Accept AudioPolicy's routing decision; do not attempt to override it.**
5. **Test on Actual Hardware** - Audio behavior varies by OEM

### Bluetooth/Wi-Fi Applications

1. **Use Standard SDK Classes Only** - `android.bluetooth.*` RFCOMM/SDP and `WifiManager.startLocalOnlyHotspot()` both work for a sideloaded app; neither needs a GM-specific API or binder call
2. **Request Only the Ordinary Runtime Permissions** - `BLUETOOTH_CONNECT`/`BLUETOOTH_SCAN`/`BLUETOOTH_ADVERTISE` for Bluetooth, `ACCESS_FINE_LOCATION` for `startLocalOnlyHotspot()` - no privileged or signature permission is needed or obtainable
3. **Call `startLocalOnlyHotspot()` from a Foreground Activity** - a background `BroadcastReceiver` context fails with a `SecurityException` even with the permission granted; this is Android's own foreground/background location enforcement, not a platform restriction to work around
4. **Expect `ERROR_INCOMPATIBLE_MODE` if GM's Own Hotspot is Active** - stock AOSP behavior (one AP at a time via this API), not GM-specific; retry once GM's hotspot is off
5. **Do Not Expect GM's WLAN Service or Branded Tethering to Be Reachable** - both remain closed to third-party apps (SELinux-blocked service; `TETHER_PRIVILEGED`-gated tethering) - use the standard APIs above instead

---

## Exported Components & Open Content-Provider Hooks (firmware-verified 2026-06-06)

Enumerated by extracting all 259 system+product APK manifests from Silverado Y181 (module
86331654=system, 86331636=product) and cross-checked against CT5/AAOS 14 (`Radio-IVE-86384258`).
These are reachable by an unprivileged third-party app. Two classes: **orphaned authorities**
(referenced-but-unregistered → a 3P app can *claim* them) and **exported-no-permission**
components (a 3P app can *bind/read/write/spoof* them).

> `[C] live-Y175 2026-10-05: this entire subsection is **Y181-SCOPE-ONLY** — sourced from Y181/CT5
> APK manifests; no APK/manifest extraction exists in the Y175 live capture, so the exported/
> claimable status of these specific components is UNVERIFIABLE-FROM-LIVE on Y175. What live Y175
> does confirm: the owning packages exist (`com.gm.vmsplugin`, `com.gm.domain.server.delayed`,
> `com.gm.rhmi`, `com.gm.rsicc`, `com.gm.hmianalytics`, `com.gm.ddb_contentprovider` are all in
> `pkg_system` [pkg_system.txt]). IMPORTANT distinction for the reachability claim: the live SELinux
> `find`-denial PoC (above, §SELinux Context) is on the **service_manager/getService** path
> (registered binder services like `wlanservice`), which is a *different* IPC path from
> `bindService` on an exported app `<service>` component (NavigationClusterService et al., routed via
> ActivityManager). The live denial neither validates nor refutes the exported-component claims here
> — they remain Y181-manifest-asserted and untested on Y175. Do not mark them confirmed on Y175.*

### Orphaned / claimable ContentProvider authority

| Authority | Owner (references it) | State | Notes |
|---|---|---|---|
| `com.google.android.apps.automotive.templates.host.ClusterIconContentProvider` | GoogleTemplatesHost (`com.google.android.apps.automotive.templates.host`) | **Referenced in code, registered in NO manifest** (both gminfo37 AND CT5) | Authority computed as `getPackageName()+".ClusterIconContentProvider"`; the host's prebuilt omits the `<provider>`. Any 3P app may declare it. On gminfo37 this delivers cluster maneuver icons (carlink's `ClusterIconShimProvider`); on CT5 it is open but bypassed by VMSPlugin enum forcing (see `projection/cluster_navigation.md`). Bidirectional risk: exfiltrate maneuver-icon bitmaps passed to `insert()`, or inject images via `query→contentUri→openFile`. |

No other referenced-but-unregistered authority surfaced.

### Exported `<provider>` with no/weak permission (registered, so NOT claimable — but readable/writable)

| Provider | Package | Authority | Notes |
|---|---|---|---|
| `MapsContentProvider` | `com.gm.vmsplugin` (system uid, priv-app) | `google_maps_settings;google_maps_assisted_driving` (CT5 also `google_maps_vehicle_profile`) | **Highest interest** — system-uid, exported, fully unprotected; exposes the Maps↔cluster settings / assisted-driving bridge. |
| `NavStateImageProvider` | `com.google.android.apps.maps` | `com.google.android.apps.maps.car` | Google's own nav-state image provider, exported/no-perm. |
| `FavoritesContentProvider` | `com.gm.favoritesprovider` | `com.gm.favoritesprovider` | Destinations/favorites store. |
| `DbContentProvider` | `com.gm.hmianalytics` | analytics DB | |
| `DeviceConnectionProvider` | `com.gm.ddb_contentprovider` | device-connection state | |
| `RseProvider` | `com.gm.rsicc` | `com.lge.rseprovider` | |

**NOT open:** `com.gm.gtbt.maneuver.provider` (`ManeuversContentProvider`) and `com.gm.tbt.commonprovider` declare no `android:exported` → default `false` (closed).

> `[C] live-Y175 2026-10-06` — **ContentProvider reachability IS live-testable on Y175** (unlike the
> exported `<service>` components above, which route via ActivityManager `bindService` and remain
> Y181-manifest-only). Measured from `gm_bench_agent` `prov.query` as uid 1010122 `untrusted_app`,
> **query() only — no insert/update/delete**:
> - **`DbContentProvider` authority is the FQCN `com.gm.hmianalytics.db.DbContentProvider`, NOT the
>   bare package `com.gm.hmianalytics`** (corrects the "analytics DB" placeholder in the table above).
>   Manifest (`com.gm.hmianalytics.apk`, Silverado decompile): `android:exported=true`,
>   `grantUriPermissions=true`, **no `android:permission`/read/writePermission**. Real paths from the
>   `UriMatcher` (`DbContentProvider.java:39-58`): `registry/REGISTRY_QUERY`(101),
>   `registry/REGISTRY_DB_QUERY`(103), `tasks/TASKS_QUERY_{ALL,ACTIVE,EXPIRED}`(207/201/202),
>   `acknowledgeReconcile/ACKNOWLEDGE_RECONCILE_QUERY`(401). Live Y175 result: every read path returns
>   `ok:true`, **no SecurityException** (reach-without-permission CONFIRMED), but `cursor:null` / **zero
>   rows** — no analytics data materialized on this bench (live build's `query()` returns null for these
>   codes; the decompile is the Y181 variant). The bare authority and the unmatched `registry`(102) path
>   also return null (not a crash). **Inert on Y175: reachable, no data leaked.** The named
>   `*_INSERT`/`*_DELETE`/`*_BULK` paths were never exercised and hit `default`→Unknown URI if reached via
>   query() anyway; `update()` is a no-op stub returning 0.
> - **[C] `FavoritesContentProvider` — unprivileged-readable exported provider, CONFIRMED live-Y175
>   2026-10-06 (two independent confirmations).** Authoritative manifest pull of
>   `/system/app/FavoritesProvider/FavoritesProvider.apk`: `<provider
>   android:name="com.gm.favoritesprovider.FavoritesContentProvider" android:exported=true
>   android:authorities="com.gm.favoritesprovider">` with **NO `readPermission`, NO `writePermission`,
>   NO `grantUriPermissions`, no path-permission** — hosted in a **system-uid** app
>   (`sharedUser=android.uid.system`). Independently, `untrusted_app` (harness) read **3 real rows** from
>   `content://com.gm.favoritesprovider/favorites` (+ `/favorites/#` row path), no permission prompt.
>   So **any sideloaded app can read the favorites DB with zero permission**, and — since there is no
>   `writePermission` — almost certainly **write/delete** it too (integrity; not tested — destructive,
>   harness-blocked). On this bench the rows were **audio-station presets (low sensitivity)**, but the
>   `GMFavoritesContract` exposes the same no-permission path for **`FT_DESTINATION_HOME` /
>   `FT_CONTACT_NAME` / `FT_PHONE_NUMBER`** → on a used unit this leaks a saved **home address, contact
>   names, and phone numbers** to any app (and allows tampering). Class: exported provider missing
>   permissions (CWE-926). Fix: add a `readPermission`/`writePermission` (signature or at least a
>   gated custom perm) or set `exported=false`. Evidence: `BENCH_AGENT_SWEEP_RESULTS.md` + the APK
>   manifest.

### Exported `<service>` / `<receiver>` with no permission (nav / cluster / OnStar / media)

- **`NavigationClusterService`** (`com.gm.domain.server.delayed`, `DelayedWKSApp`) — exported, no perm; directly named cluster-nav service, bindable by any app. Its `ServiceReadyBroadcastReceiver` is also exported/no-perm.
- **GMRHMIService** (`com.gm.rhmi`): `PhoneClusterPresentationService`, `AudioClusterPresentationService`, `ClusterPresentationBroadCastReceiver` — exported/no-perm; cluster presentation surface bindable/spoofable.
- **`com.gm.onstar.RESUME`** broadcast → `PauseResumeReceiver` in GMOnStarTBT (`com.gm.hmi.onstar`) — exported/no-perm; any app can pause/resume turn-by-turn guidance.
- **GMOnStar** (`com.gm.hmi.onstarui`): `OnStarMessageReceiver`/`ButtonReceiver`/`OnStarCallReceiver`/etc. + `OnStarCallService`/`AIFService` — exported/no-perm; OnStar call/button events injectable.
- **Media browser services, exported (by design) with no permission gate:** `com.gm.gmaudio.server` (`AudioMediaBrowserService`, `MediaSourceBrowserService`, …), `com.gm.domain.server.delayed` (`GmCarMediaService`, `LocalMediaBrowserService`, `CarPlayMediaService`, …), AOSP `CarMediaApp.MediaConnectorService`, Bluetooth `BluetoothMediaBrowserService`.
- **`com.onstar.vttproxyserver`**: `VehicleServerService` + `WebServerService` — exported/no-perm in-vehicle web/vehicle proxy (notable attack surface).

> CT5/AAOS 14 mirrors the same `ClusterIconContentProvider` orphan and the same `MapsContentProvider` / `NavStateImageProvider` exposure. See `projection/cluster_navigation.md` (2026-06-06 firmware-verified block). Extraction artifacts: an external working directory, not in this repository.

---

## `prot=normal` GM vehicle/cluster perms are INERT for a 3P app — SELinux reach denies them (2026-10-06)

A sideloaded `untrusted_app` is auto-granted several GM `prot=normal` perms (`READ_VEHICLE_STATE`/
`READ_CLIMATE`/`READ_VEHICLE_INFORMATION`/`ACCESS_VEHICLE_DATA_SERVICE`/`READ_PROJECTION_INFO`) — PoC
#1 confirmed the grant — **but they are useless**: the permission gates the binder *call* while
SELinux gates the *reach*, and the reach is denied first (`ServiceManager.getService()` → `null`).
Variant Y181.3.2 labels/CIL; live-Y175 AVC corroborates the one positive control. Do **not** build a
3P feature on these perms.

| Data wanted | Backing service | Label | `untrusted_app` find? | Result |
|---|---|---|---|---|
| speed/gear/fuel/EV/odo/temp/climate/TPMS/ignition | `vehiclemanagerservice` (`IVehicleManagerService.getVehicleData`) | `gm_vehiclemanager_service` | **No** (only gmBugReport/gmConnection/system_app) | perms inert |
| CarPlay session/mute/route | PhoneProjection (`READ_PROJECTION_INFO`) | `gm_domain_service` | **No** (matches live wlanservice AVC) | blocked |
| cluster nav metadata | `clusterService` (`IClusterHmi`) | `gm_cluster_service` | **No** (system_app/graphic_dump only) | blocked |
| nav launch intents / nav-app metadata | `NavigationService` | `gm_domain_service_nav` | **Yes** (the ONLY gm_* find untrusted_app gets) | reachable, but push methods are `PROVIDE_NAV_PLUGIN`=sig\|priv; only `NAV_SERVICE`(normal) getters work → no telemetry |

**CarPlay day/night** needs no GM perm (AOSP `UiModeManager.getNightMode()` / `Configuration.uiMode`).
**Cluster-nav hook cannot be dropped:** the "open hook" is `CarAppFocusManager.requestAppFocus(APP_FOCUS_TYPE_NAVIGATION)` (no perm, framework-mediated — why carlink embeds the Car library); actual cluster rendering is `sig|priv` (`CAR_NAVIGATION_MANAGER`/`CAR_INSTRUMENT_CLUSTER_CONTROL`/`CAR_DISPLAY_IN_CLUSTER`) + GM **VMS/IIC** (`com.gm.vmsplugin`, system-domain, 3P-unreachable); the `CarClusterManager` HAL path is **no-op on gminfo37**. `prot=normal` replaces none of it. Detail: `/tmp/radio_audit/20261005_232227/analysis/CCPA_VEHICLE_DATA_VIA_PROTNORMAL.md`.

## Data Sources

**SELinux Policy Analysis:**
- `/vendor/etc/selinux/vendor_sepolicy.cil`
- `/product/etc/selinux/product_sepolicy.cil`

**Codec Registration:**
- `/vendor/etc/media_codecs.xml`
- `/vendor/etc/mfx_omxil_core.conf`

**Audio Configuration:**
- `/vendor/etc/audio_policy_configuration.xml`
- `/vendor/etc/asound.conf`

**Source:** an external working directory, not in this repository.
