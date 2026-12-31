# AAOS Audio Probe

Java Android app (package `org.gminfo.audioprobe`) that plays generated PCM under a selected
Android audio usage. The app reports the focus result, the AudioTrack route, the session, the frames written, and the
underruns. Source: `src/org/gminfo/audioprobe/MainActivity.java` (single file).

## Properties (from source)

| Item | Value | Evidence |
|---|---|---|
| Dependencies | none beyond `android.jar`; no AndroidX, no Gradle | `build.sh` (aapt2/javac/d8/apksigner only) |
| Permissions | `MODIFY_AUDIO_SETTINGS` only | `AndroidManifest.xml` |
| minSdk / targetSdk | 26 / 32 | `AndroidManifest.xml` |
| PCM | 48000 Hz, 16-bit, stereo, `MODE_STREAM` | `MainActivity.java:28,284-292` |
| Usages | 21 keys: indices 0-15 public (`setUsage`), 16-20 system usage IDs 17, 1000, 1001, 1002, 1003 (`setSystemUsage` via reflection) | `MainActivity.java:30-54,176-182` |
| Tone frequency | one per usage (440-2160 Hz) | `MainActivity.java:55` |
| Envelope | 36000-frame cycle: 24000 frames on (500 ms), 12000 off (250 ms), 240-frame (5 ms) linear fades | `MainActivity.java:311-313` |
| Amplitude | 1-20 % of full scale, default 5 % | `MainActivity.java:104-105,150` |
| Channels | 0 stereo, 1 left only, 2 right only | `MainActivity.java:99,316-317` |
| Focus gain options | `AUDIOFOCUS_GAIN`, `_TRANSIENT`, `_TRANSIENT_MAY_DUCK` | `MainActivity.java:56-59` |
| Focus loss (`LOSS`, `LOSS_TRANSIENT`) | stops playback, abandons focus | `MainActivity.java:157-158,220-223` |
| `LOSS_TRANSIENT_CAN_DUCK` | track volume 0.2 (track-local; no global volume call) | `MainActivity.java:160,324` |
| Activity `onPause` | stops playback | `MainActivity.java:378-380` |
| Route display | address shown only if it matches `bus[0-9]+_[a-zA-Z0-9_]+`, else `<non-bus or unspecified>` | `MainActivity.java:256-262` |
| System-usage failure | logged and stopped; no fallback to a public usage | `MainActivity.java:176-209` |
| Logcat tag | `AudioUsageProbe` | `MainActivity.java:27` |

The app does not call `setMode`, `setPreferredDevice`, vendor tags, or privileged car-audio APIs.
`MainActivity.java` contains none of these calls.

## Build

The `build.sh` script takes these inputs. An environment variable overrides each default:

| Variable | Default |
|---|---|
| `ANDROID_SDK_ROOT` | `$HOME/Library/Android/sdk` |
| `AAOS_BUILD_TOOLS` | `$SDK/build-tools/35.0.0` |
| `AAOS_ANDROID_JAR` | `$SDK/platforms/android-32/android.jar` |
| `AAOS_JAVA_HOME` | `/opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home` |
| `AAOS_DEBUG_KEYSTORE` | `$HOME/.android/debug.keystore` (read in place; script exits if missing) |

```sh
bash tools/bench/aaos_audio_probe/build.sh
adb -s <ADB_TARGET> install -r tools/bench/aaos_audio_probe/build/aaos-audio-probe.apk
adb -s <ADB_TARGET> shell am start -n org.gminfo.audioprobe/.MainActivity
```

## Intent extras

```sh
adb -s <ADB_TARGET> shell am start -n org.gminfo.audioprobe/.MainActivity --es usage navigation --ei seconds 8 --ez autoplay true
adb -s <ADB_TARGET> shell am start -n org.gminfo.audioprobe/.MainActivity --es command stop
adb -s <ADB_TARGET> logcat -s AudioUsageProbe:I
```

| Extra | Type | Effect | Evidence |
|---|---|---|---|
| `usage` | string | one of: media, navigation, assistant, call, ringtone, alarm, notification, system, unknown, signalling, request, instant, delayed, event, accessibility, game, call_assistant, emergency, safety, vehicle_status, announcement | `MainActivity.java:30-34,367-368` |
| `channel` | int | 0 stereo, 1 left, 2 right | `MainActivity.java:365-366` |
| `autoplay` | bool | start after 400 ms | `MainActivity.java:369-371` |
| `seconds` | int | clamped to 1-30, default 8 | `MainActivity.java:370` |
| `command` | string | `stop` stops playback | `MainActivity.java:364` |

UI buttons: "Play 8 seconds", "Hold until Stop" (unbounded), "Stop" (`MainActivity.java:115-117`).

## Bench results (owner A11)

| Run | Result | Evidence |
|---|---|---|
| Display | 2400×960 | `build/probe-*.png` (all six PNGs 2400×960) |
| Hold, stopped via UI Stop, usage media | 126144 frames, 0 underruns, route `type=21, id=3, bus0_media_out` | `build/probe-hold-stopped.png` |
| 2-second command run, usage media | 96000 frames, 0 underruns, "Playback completed", route `bus0_media_out` | `build/probe-completed.png` |
| Hold, stopped via `command stop`, usage media | 3784128 frames, 0 underruns | `build/probe-final.png` |

The amplitude setting of the app is the source amplitude. It does not control the wire amplitude on each bus.

Per-usage bus and AAF payload-position results: [avb_audio_transport.md §5](../../../platform/avb_audio_transport.md#5-public-aaos-usage-to-avtp-mapping);
packet layout: [§4](../../../platform/avb_audio_transport.md#4-vlan-stream-inventory-and-packet-layout);
media recovery: [§3](../../../platform/avb_audio_transport.md#3-live-avtp-player-audio-recovery);
tone-correlation limits: [§6](../../../platform/avb_audio_transport.md#6-diagnostic-tone-correlation-follow-up).
User10 media-session cleanup (a separate `app_process` helper): [diagnosticsd_protocol.md](../../../diagnostics/diagnosticsd_protocol.md#live-bench-controls) ("Per-user playback cleanup").

## Unverified

- The audio policy of this radio advertises five system usages — needs: `dumpsys media.audio_policy` / car audio config capture listing usages 17, 1000-1003.
- A second Hold run stopped when Home paused the Activity and released the focus and the track — needs: logcat `AudioUsageProbe` line `stop=Stopped when screen left foreground` from that run.
- `cmd media_session dispatch play` returned `java.lang.IllegalArgumentException: packageName may not be empty` and did not start the focus-loss callback — needs: shell transcript/log of that command.
- Forced external focus loss and ducking behaviour on the radio — needs: logcat `focus_change=` lines from a run with an external focus requester.
- Repeat measurements produced silent AAF payloads during media-probe windows, although the focus and route were admitted — needs: T1 capture files and timestamps (see linked §6).
