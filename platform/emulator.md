# Y181 in the Android Emulator

The real Y181 GM `system`/`product` (Android 12 / SDK 32, `W231E-Y181.3.2`) boots to a themed Silverado home screen in the x86_64 Android emulator (goldfish/ranchu hybrid), cold-boot reproducible. Built on an Intel Mac Pro (x86_64/HVF).

Build tree, scripts, screenshots and logs are off-repo (large binaries): `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emu/` — `README.md` (recipe), `hy/` (`rebuild.sh`/`boot.sh`/`mkdisk.py`, `sys_add`/`vendor_add`, the HIDL VHAL-proxy, powermode stand-in), `relay/` (`status.md`, `SUMMARY.md`, screenshots `y181_themed_06.png`, `reference/gminfo_homescreen.png`), `y181_ref/` (independent static RE). Vehicle-neutral method: `GM_research/aaos/gm_aaos/EMULATOR_PLAYBOOK.md`.

## Method (hybrid)

GM `system`/`product` as-is on Google android-32 goldfish kernel + vendor + vbmeta + system_dlkm, packed into an LP `super` (`mkdisk.py`; this is the emulator disk layout only — the live Y181.3.2 radio's update engine reads `/dev/block/by-name/super` and sets `ro.boot.dynamic_partitions=true`, see `boot_chain.md`). GM's Intel/GHS vendor firmware cannot boot on goldfish/ranchu (virtio-mmio backend, wrong machine type), so it is a file source only. Blockers and the configuration change that resolves each, in boot order:

- Google `vbmeta_dis`.
- Swap GM `/system` VINTF manifest for Google's (GM declared HIDL keymaster@3.0 + an A/B `IBootControl` goldfish cannot serve — the bootloop cause).
- Google userdebug `init`.
- `ro.zygote=zygote64` (GM is 64-bit-only).
- `powermode` Java HIDL stand-in.
- Swap Google `adbd` + `/adb_keys` (GM "Secure ADB" refuses all hosts).
- AVD 2400×960@200.
- VHAL = Java HIDL @2.0 `IVehicle` proxy (forwards standard props to goldfish, serves GM's vendor set from `GmVendorProps.json`; CarService is a HIDL @2.0 client).
- Run GM's own `calserviced` with the shipped `CalSets.db` (HIDL @1.0, x86_64, no stand-in).
- Dummy `vlan5`@192.168.1.100 / `vlan4`@172.16.4.100 (Info3.x FSA variant; vt3/4/5 absent).
- Vendor SELinux policy stays 32.0.

## Kernel characterization + portability

Source: Y181B (gminfo37 CSM) boot image from the firmware package, cross-checked byte-identical against the live device `.config`.

- `CONFIG_PARAVIRT` not set. `CONFIG_HYPERVISOR_GUEST=y` enables only optional detection (no `KVM_GUEST`/`XEN`/`HYPERV`/`PVH`/`JAILHOUSE_GUEST`). Core MMU/timekeeping/IRQ/scheduling is bare-metal x86_64 despite running as a GHS INTEGRITY guest. GHS coupling is at the device-driver layer: `ghs_comms` (PCI driver, GHS virtual PCI function vendor `0x1B95` device `0xA000`, BAR-mapped rings, MSI-X, host/guest version handshake); `ghs_vmm_bc` (A/B slot/boot-control, delivers guest TSC frequency from the VMM); `gm_ghs_mmc`/`snd_ghs_pcm`/`ghs_camera_memory_map` (paravirtual MMC/audio/camera). All are probe()-based PCI/platform drivers that stay unbound (no panic) when their backing GHS device is absent.
- virtio narrow: `VIRTIO_PCI=y` (legacy), `VIRTIO_BLK`, `VIRTIO_CONSOLE` back Trusty TEE only; no `VIRTIO_MMIO`, `VIRTIO_NET`, `VIRTIO_INPUT`, `VIRTIO_BALLOON`. Absence of `VIRTIO_MMIO` makes this kernel incompatible with the goldfish/ranchu AVD backend by construction. `CONFIG_E1000`/`E1000E=y`, `DRM_BOCHS=y` (alongside `DRM_I915=y`) compiled in.

### Real-kernel full boot

The real GM Y181B kernel (ACK 4.19.305 x86_64, not goldfish) boots autonomously to a rendered themed AAOS home screen on `qemu-system-x86_64` (q35, `-accel hvf`, virtio-blk-pci, e1000e), isolated from the goldfish AVD (separate process, port 5560 vs 5558, workdir `~/gm_emu/realk/`), ~4 min cold boot. Reproduced twice. Boots under `androidboot.selinux=permissive enforcing=0` (confirmed via `ps` + the boot's `serial.log` cmdline); the SELinux-enforcing fidelity row and the Un-stub-roadmap SELinux-enforcing result apply to the goldfish hybrid only. GHS is a service-layer blocker (vendor daemons/HALs stay dead), not a boot-layer one.

Confirmed on this boot:
- GHS/i915/IPU4 graceful degrade (no panic; `CONFIG_GHS_*` probes fail cleanly, e.g. `Unable to open file: /dev/ghs/emmc-health`); `CONFIG_PARAVIRT` unset at runtime (bare-metal VT-x boot).
- AVB verity-off path works.
- Boot-control (`androidboot.slot_suffix=_a` + `slotselect`) resolves partitions with no GHS VMM bootctrl.
- TSC needs no override (`tsc: Refined TSC clocksource calibration: 2693.33 MHz` → `Switched to clocksource tsc`).
- The extracted ACPI SSDT (`ssdt_android.aml`) loads into ACPI but does not work as a DT-fstab source (`fs_mgr ReadFstabFromDt()` fails; nested node layout vs this platform's flat `_DSD`). Working fix: patch the ramdisk first-stage fstab (`first_stage_ramdisk/fstab.full_gminfo37_gb`) directly — drop `logical`/`avb`, point each `first_stage_mount` entry (system/vendor/product) at `/dev/block/pci/pci0000:00/0000:00:1c.0/by-name/<partition>` with `slotselect` (the flat `/dev/block/by-name/...` path is never created by first-stage init on this kernel).
- Vendor `file_contexts` labels `ttyS0`=`bluetooth_serial_device`, `ttyS1`=`ipc_serial_device`; the console must be on `ttyS2`+ (`serial_device`) or SELinux denies the write. `ttyS1` is reserved for IPCServer's VIP serial link (`/vendor/etc/ipc4.cfg`).

Hardware keymaster/attestation/RPMB (Trusty+GHS) and real Harman AVB audio are hard blockers either way. Full per-dependency portability table: `research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` Appendix G. Artifacts (`run.sh`, `mkstatic.py`, `patch_cpio.py`, `ssdt_noavb.aml`/`.dsl`, `fstab.patched`, `serial.log`) and the 6 GB `gm.img` are off-repo at `~/gm_emu/realk/`.

### VHAL (real-kernel build)

VHAL registers natively, no `libipc_shim`. The real IPCServer runs and sets `vendor.modules.ipcserver.ready`; `android.hardware.automotive.vehicle@2.0-service-gm` starts and appears in `lshal` as `IVehicle/default`. CarService has 34 real clients subscribed to standard properties; the driving-state service derives PARKED from real property values. The goldfish hybrid needs `libipc_shim` for the same VHAL binary. Raw property reads via `cmd car_service get-property-value` are refused on this user build.

### Graphics stack

Hardware-accelerated path: the GM kernel was rebuilt from its public base (Intel LTS `lts-v4.19.305-android_s`) with `CONFIG_DRM_VIRTIO_GPU`, modules re-signed with the rebuild's own key (drops `MODULE_SIG_FORCE`, so GM's private signing key is not needed), CRC-matched against all 157 GM vendor modules (0 mismatches). Hardware GLES 3.0 via custom QEMU (`virtio-vga-gl` → virglrenderer → ANGLE → Metal on the W6900X): SurfaceFlinger reports `virgl, OpenGL ES 3.0 Mesa 20.3.4` at 2400×960; Google Maps ~24 fps vs ~5 fps on SwiftShader. SwiftShader (`realk-swfb`) is the software fallback. See `~/gm_emu/realk/README.md`, `~/gm_emu/gpu_research/`.

Software-rendering bring-up (under `~/gm_emu/realk/gfx/`, NDK + AOSP VNDK v32 for `ro.vndk.version=32`). GM's stock vendor stack (hwcomposer, Mesa, minigbm) is Intel-GPU-only with no software fallback; Android 12's separate-allocator-process model breaks GM's gralloc (buffers carry an allocating-process memory address); `bochs-drm` cannot share buffers between processes. Components:
- `gralloc.swfb.so` (`src/gralloc_swfb.c`): every buffer is ashmem, mapped by each importer; its framebuffer device copies each frame into `/dev/graphics/fb0` with color-order fixup and forces a mode-set on open (else VGA stays 720x400 text mode).
- Stock AOSP 12.1 pass-through allocator/mapper (`allocator@2.0-service`, `allocator@2.0-impl`, `mapper@2.0-impl-2.1`).
- `hwcomposer.swfb.so`: AOSP reference framebuffer composer, patched to add HWC 2.2/2.3 `getDisplayCapabilities` that GM's `composer.intel@2.3-service` calls, unreliable-present-fence flag removed.
- SwiftShader from the goldfish `android-32/google_apis` image at `/system/etc/gfxegl`, bind-mounted over `/vendor/lib64/egl`.
- `/vendor/etc/init/0gfx.rc`: sets `ro.hardware.egl=swiftshader`, `ro.sf.lcd_density=200`; bind-mounts the new gralloc/composer over `gralloc.broxton.so`/`hwcomposer.broxton.so` and `/dev/null` over minigbm's `mapper@4.0`; replaces the minigbm allocator; removes `allocator@4.0`/`mapper@4.0` from both VINTF manifests (SurfaceFlinger blocked waiting for allocator 4.0 otherwise).

### Other fixes to reach the home screen

- `/vendor/bin/gmscreenready.sh` sends the screen-ready broadcast manually post-boot on the foreground queue (normally from the VIP; with VIP absent, system power stays SLEEP).
- `persist.vendor.gm.brand=GM_Brand_Chevrolet` set at post-fs-data (30 Chevrolet overlays activate, 0 Cadillac). Independent namespace from `persist.sys.cal.brand` (which `calserviced`/`GMCarStatusBar` reads for theme accent); the underlying `CalSets.db` cal still says Cadillac on this build, so the rendered accent is red (GMC) rather than the Chevrolet gold/blue.
- `system_server` watchdog kills under emulated-hardware load fixed via `ro.hw_timeout_multiplier=5`, kernel `loglevel=4`, `gmklog.sh` routing warnings+ to `ttyS2` (full log to file), `-smp 12 -m 8192` (realk/boot.sh, real-kernel build), and disabling a crash-looping `vehiclepanel` stub.
- Debug: root shell on `ttyS3` (`gsh.py`), qemu monitor socket (`mon.py`), 64 MB VGA at 2400x960.

### Emulator-artifact crash classes (real-kernel build logcat)

Real vendor daemons run against no backing hardware/VIP:

| Tag | Volume | Cause |
|---|---|---|
| `CarAppSignal` | 9,901 | `CarPropertyManager` `PropertyNotAvailableException` ("Car is not connected!") while UI polls before VHAL stabilizes. Benign. |
| `TunerCommon` | ~17K E+W | AM/FM tuner GPIO driver (`CPosixGpio[460]::getState()`) on nonexistent `/sys/class/gpio/gpio460`; Dirana3 watchdog. No tuner hardware. |
| `ethctrlmgr` | 5,497 | Retry to `/data/vendor/ethctrlmgr/switchsocket` (counter 170+). No Ethernet switch. |
| `GMVHAL.POWER` | ~2,358 E+W | "Remote Alarm service is not ready"/`getAlarms` fail/`doCancelMaxSuspendAlarm` retry 1000ms. Fixed on the hybrid by the `libpal_tod.so` RTC stub (below); not ported to the real-kernel build. |
| `pal_calibrations` | — | "Timeout is expired in IPC Calibrations channel"; no VIP peer. |
| `HarmanAudioControl.Plugin`/`pulseaudio` | — | "hacs connection was not created successfully"; audio stack partially wired. |
| IPCServer | — | `Uframe timer expired`/`Sending Uframe RESET` loop (~100% CPU seeking the missing VIP). |

Native-crash triage (clean cold boot): one real native crash class repeated 6–7×; the rest are replays. 43 `GMCRASHLOG: CRASH` = 32 replays + 6 real Bluetooth aborts, each logged twice.
- Replay mechanism: at system_ready, A12 `NativeTombstoneManager` re-adds every `tombstone_NN.pb` (32-slot `/data/tombstones` ring) to DropBox as `SYSTEM_TOMBSTONE_PROTO`, no dedupe; `gmcrashlogd` turns each into a `TOMBSTONE` event.
- `com.android.bluetooth` SIGABRT in `hci_timeout_abort`: `HCI_Reset` (0x0c03) unanswered (no BT controller); `probe_wireless` never sets `persist.vendor.harman.wireless`; `BluetoothManagerService` gives up after ~7 crashes. Fix: `settings put global bluetooth_on 0` + one-time ring clear (`~/gm_emu/realk/agents/batch2/agent1/ring_canonical_20260927/`). Overlay cold boot 43→1 events, 0 fatal signals. Rollback: `settings put global bluetooth_on 1`.
- `vehiclepanel` SIGSEGV at 0x4 in `lvds_input.default.so` `LvdsDevice::volEncoderTech+47`: `mI2C` (this+0x20) NULL after `I2CDevice::init()` fails (no LVDS serializer i2c). 94 historical DropBox entries; neutralised by the `0gfx.rc` no-op shadow.
- `audioserver` SIGABRT "TimeCheck timeout for IAudioFlinger command N" (1=createTrack, 19=getMicMute, 23=registerClient, 38=releaseAudioSessionId): AudioFlinger `mLock` held across a slow Harman HAL HIDL call; `media.audio_policy` takes >10 s to register inside the 5 s TimeCheck. Only during IRQ-storm/host-overcommit. Belongs to the Harman audio wiring.
- `gm_protokey` SIGABRT "FORTIFY: pthread_mutex_lock called on a destroyed mutex" (`libpal_security` `pal_sec_do_work` → `pal_sec_send_protokey_request`): only on graceful guest shutdown (`adb reboot`); a worker thread outlives static destructors. Vendor race.

## Matching the real Silverado UI (calibration-driven)

Base boot renders the GM base look (red accent, no widget, GAS-default tiles). The real Silverado look (blue/gold + analog-clock widget) is reached by editing `CalSets.db`:
- Theme: `GMBrand=3` (GM_Brand_Chevrolet) + `GMModel=4` (Silverado) → `CHEVY_THEME` (blue/gold); factory `GMBrand=2` (Cadillac) gave red `GMC_THEME`.
- Clock/widget panel: calibration `SCREEN_RESOLUTION=4` (SIZE_2400_BY_960) — GMSystemUI builds CardView when its calibration reader returns 4, independent of actual VM display dimensions; reader defaults to 3. Grid narrows to 1133dp. On the physical radio, changing global calibration 4→2 caused tearing; restoring stock 4 removed it.
- Tiles: `APPLICATION_HOMESCREEN_{AUDIO,PHONE,CAMERA,CLIMATE,SETTINGS,WIFIHOTSPOT}_ENABLED` + ordering; Cameras needs `RVS_PRESENT_STATUS=2`, Wi-Fi Hotspot needs `APPLICATION_HOMESCREEN_ONSTAR_ENABLED=1`; GAS tiles are hidden by disabling their launcher components (not calibration-gated).

CardView gate condition and the code-level app-capability/immersive allow-list: [`gmsystemui_app_gating.md`](gmsystemui_app_gating.md).

## Fidelity — emulator vs the actual radio

| Layer | Real radio | Emulator |
|---|---|---|
| SoC/kernel/vendor | Intel Apollo Lake + GM vendor firmware | Google goldfish android-32 kernel/vendor (real Y181B kernel 4.19.305 also boots autonomously to a themed AAOS home screen on qemu-system-x86_64/q35, separate process, ~4 min — see Kernel characterization) |
| Hypervisor/boot | VIP RH850 → CSE → ABL → GHS INTEGRITY → guest | none — Android on QEMU |
| VHAL | GM `@2.0-service-gm` on the live CAN bus | GM's real `@2.0-service-gm` via the libipc shim (540 configs, 486 GM; 141 props shared with the real radio); no live bus; frame injection drives a subset live (temp/speed/ignition/GPS) |
| Powermode/RTC/location | real GM daemons on the VCU | GM's real `plmanager`/`rtcd`/`gmlocation` via libipc shim |
| Calibrations | per-VIN provisioned (SDAC/back office) | GM's real `calserviced` + shipped DB, RPO-matched (LTZ trim, Trailering FULL, 360 cams) |
| Network | real Ethernet/CAN + ECUs, telematics/OnStar | dummy `vlan5`/`vlan4`, no peers |
| Display/audio | FALD + touch + cluster/HUD; Bose/AVB | GPU-accelerated: goldfish Metal via ANGLE (2.46 ms/frame), real-kernel virgl (ANGLE→Metal on W6900X, GLES 3.0, Maps ~24 fps), SwiftShader fallback; one display; goldfish `audio@6.0` (real is `@5.0-harman` on AVB, stays stubbed) |
| Security | locked, AVB+SELinux enforcing, no root | AVB-off, SELinux ENFORCING (0–2 stock-AOSP MLS denials/boot vs 0 on the radio), root adb (enables RE) |

GM's real vendor daemons (VHAL/powermode/rtc/location/calibrations) run in their GM SELinux domains with zero daemon denials, under SELinux enforcing, RPO-matched to a 2024 Silverado 2500HD LTZ. Stable reproducible cold boot (`hy/fid/verify.sh`); the Java VHAL/powermode stand-ins are replaced by GM's real daemons. Faked/absent (no vehicle bus): live vehicle data (doors/HVAC/RVS/VIN theft-lock; gear stays PARK/fallback-only), telematics/OnStar/cloud/cellular, other ECUs, SecOC, the AVB/GHS/CSE boot-chain trust anchors, real Bose/AVB audio. Climate/Cameras/Trailering tiles render but control nothing; AA/CarPlay need a paired phone; Carlink (aftermarket) is not in the stock image.

## Un-stub roadmap — using GM's real files

Cross-checked against the running radio's dumps (`evidence/enumeration/Y181/raw/*`, `analysis/adb/Y181/*`) and GM images. Full reports off-repo.

- **VHAL `@2.0-service-gm`.** `libipc.so` (ipcLib 3.0) is a Unix-socket client of IPCServer (UART fanned into per-channel sockets per `/vendor/etc/ipc4.cfg`; ch3=`vehicle_network`), not a `/dev/ipc` char-dev client. `hy/ipc/libipc_shim.c` (socketpair per channel, logs+swallows writes, answers the ready handshake + VIP frames). GM's VHAL registers `IVehicle/default`, 540 configs (486 GM); CarService subscribes 166 (141 shared with the radio's 188).
- **Live-bus signal injection.** GM's VHAL rejects HIDL `IVehicle::set()` (sensor props `ACCESS_DENIED`; RW props write-through to the swallowed bus). Entry is frame injection on `/dev/ipc/ipc3`: write raw frame bytes to `/data/vendor/ipcshim/ipc3.in` (delivered ~1 s). Wire format (from the vhalgm binary): `[0xC1][hdr=00][count]` then count×`[fidLo][fidHi][payLen 1..8][payload]`; `frameId=((fidHi&0x0f)<<8)|fidLo` (12-bit); payload big-endian; handler validates `payloadSize==cfg[+8]` (else `Wrong size for frame 0x%X`); a dedup filter drops repeat values. Discovery oracle: `setprop log.tag.GMVHAL VERBOSE` → `Frame Message`/`SignalStore SignalName: <sig> Value: N`/`setPropFromVehicle Property: <PROP>`. 152-frame bus→VehicleProperty map off-repo (`emu/y181_integration/emu_integration/framemap.txt`). Injected signals (verified read-back):
  - Outside temp: frame `0x4A8`, signal `OATP_OtsAirTmpCrValAuth`, ENV_OUTSIDE_TEMPERATURE read-back 22.0°C (HMI status-bar render needs a sustained feed).
  - Vehicle speed: frame `0x229`, signal `VSADP_VehSpdAvgDrvnAuth`; inject→VHAL→CarService confirmed, `CarDrivingStateService` 0→MOVING.
  - Ignition/power mode: frame `0x284`, signal `SPMP_SysPwrModeAuth`; IGNITION_STATE=4/RUN.
  - GPS_POSITION: frame `0x26A`, signals `GPSC_PPSLat`/`GPSC_PPSLong`, 180/2^30 deg/LSB.
  - Gear: frame `0x264`, signal `TEGP_TrnsEstGrAuth`; GEAR_SELECTION drives PARK/fallback only on this build.
- **`vendor.gm.gmlocation@1.0-service`.** Runs via libipc shim. Sources position from the Harman navsens HAL (`GmLocationService::receiveGNSSLocation`). Interface: `vendor.harman.hardware.navsens@1.0::INavsens/default`, `setCallback`=tx1, `setHighRateCallback`=tx2, callback `INavsensCallback::gnssLocationCB(GNSSLocation, GNSSUTCTime)`=tx1. `GNSSLocation` struct: `mLatitude`@0x00, `mLongitude`@0x08 (both double), struct size 0x78/120 bytes. Java `app_process` HIDL service `Navsens.java` streams `gnssLocationCB` at 1Hz; `lshal` shows `INavsens/default` registered; gmlocation logs `Connection to navsens HAL succeeded` and caches the injected fix. `IGmLocation::start()` returns OK but produces no fused output: gmlocation's publish/fusion loop needs DR-calibration state (`DRCoefficient`/`CarWheelPulseResolution` invalid/defaulted) and three navsens sub-interfaces the stub does not implement (`getSensorAccelerometerInterface`, `getSensorGyroscopeInterface`, `getSensorWheelInterface`). Java-server two-way callback ACKs fail (`setCallback HIDL failure`) though the data callback succeeds. Measured under `SEL=permissive`. Off-repo: `~/gm_emu/hy/navsens/`.
- **`calserviced`.** GM-real (libipc only for the override path).
- **Audio HAL.** Stays stubbed: real = `vendor.hardware.audio@5.0-harman-custom-service` on an AVB (802.1BA) network (`daemon_cl`/`avb_streamhandler`/`eavbmgr`), a physical-network dependency. Emu substitutes stock Google `audio@6.0`. `-no-audio` removed from `boot.sh`; live PRIMARY mixer output reaches host CoreAudio (`dumpsys media.audio_flinger` `AudioOut_D`). Guest mic pipeline captures at correct pacing; host delivery blocked over headless SSH (no hardware audio input; macOS mic-privacy TCC denies SSH-launched processes) — needs a GUI/Screen-Sharing console session to grant mic.
- **Memory.** Emulator RAM configured 6144M (realk/run.sh, real-kernel build, `-smp 4`; the real-kernel launch scripts also include realk/boot.sh at `-m 8192 -smp 12`) (not a guest-memory-map parity measurement). The Y181B recovery export exposes 5743.55859375 MiB E820 usable (early Linux denominator 5877304K), distinct from historical radio `MemTotal` ~5530 MiB. [source](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#7a3-guest-memory). Zram swap disabled (radio `SwapTotal=0`). Touch 2400×960@200.
- **Durability.** `boot.sh` runs `emu_integration/scenario.sh` ~20 s after `boot_completed`: re-pushes VhalCtl, injects temp/speed/ignition/GPS frames, deploys+bind-mounts the `libpal_tod` stub, restarts rtcd, re-asserts IGNITION=RUN, runs `emu geo fix -73.9654 40.7829`. Survives `-wipe-data` cold boots. Artifacts `emu/hy/emu_integration/` + `emu/hy/vhal`.
- **HMI rendering caveat.** GM's VHAL gates status=AVAILABLE, HMI-widget rendering, MOVING and vendor-mirror props behind a broad `_Auth`/validity + power-context signal set. One-shot injection sets raw property values (verifiable via VhalCtl) but persistent HMI rendering needs a periodic valid-signal feed replaying the companion `_Auth` bits.
- **powermode/`IPowerModing`.** GM's real `plmanager` runs via the libipc shim (`IPowerModing` registered, "Power Moding service is ready"); it replaced the Java stand-in. `rtcd` (`IRemoteRtcService`) and `gmlocation` (`IGmLocation`) likewise run via libipc.
- **RUN power state / RTC.** `PowerPropertyManager` requires `IRemoteRtcService.getStatus()==1`, which flips only when `libpal_tod.so` sees a "remote ready" channel state from the VIP over IPC (swallowed by the shim → looped `Remote Alarm service is not ready`/`netlink_send_request error:-1`, blocking RUN). Fix: drop-in stub `libpal_tod.so` (7 `tod_pal_*` symbols; `hy/ipc/src/libpal_tod_shim.c`) firing rtcd's ready callback with 1; bind-mounted over `/vendor/lib64/libpal_tod.so`, rtcd restarted → `onVehiclePowerMode: Off(0)→Run(2)`, RTC errors zero.
- **SELinux enforcing.** Real GM domains `gm_vehicle_hal`/`plmanager`/`rtcd`/`gmlocation`/`calserviced` from `vendor_sepolicy.cil` (v32.0; `file_contexts` from `emu/hy/sepol/gm_vend/`), plus glue domains for the shim; init recompiles CIL each boot. 6 consecutive `-wipe-data` cold boots all Enforcing, boot_completed, 0 GM-daemon denials; the only enforced denials are 0–2/boot of stock-AOSP MLS cross-user-search. Harness `hy/fid/verify.sh`.
- **Identity props.** The real radio publishes `persist.sys.cal.brand=GM_Brand_Chevrolet` + `persist.sys.cal.model=Silverado` (from calserviced); the Chevrolet/SystemUI RROs gate on `requiredSystemPropertyName=persist.vendor.gm.brand`. Both namespaces are legitimate; the emu sets both.
- **RPO-matched calibrations.** Grounded in the bench truck's RPO codes ([`vehicle_config.md`](vehicle_config.md)): `GMTrim=16` (LTZ; DB held 0=None), `TraileringAppType=2` (FULL; Z82/UET/JL1), `APPLICATION_HOMESCREEN_TRAILERING_ENABLED=1` (4th home card), `RVS_PRESENT_STATUS=2` (UV2 360). Open: propulsion type has no `CalSets.db` row (vendor-only prop); the `FJW`/E15 fuel-blend cal stays factory 0.
- **Network/FSA.** `:49156` `diagnosticsd` (custom 8-byte GM header, not DoIP; bridges `172.16.4.100 ↔ 172.16.4.107` on vlan4). FSA `9002`/`9010` LISTEN on vlan5, client dials `9016`/`.112:9018`. Synthetic peers: vlan5 `.106` Visteon IPC dialing CSM `9002`, `.102` telematics, `.112` CGM_OTA; vlan4 `.107` RTOS diag bridge. FSA GET/SUBSCRIBE round-trips proven unauthenticated live on `9002` from an anonymous peer (full spec in [`AE_RESEARCH_HANDOFF.md`](../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md)). Tools: `~/gm_emu/ae/{fsaprobe,fsalisten4}`. FSA int32-`payloadLength` RAM-DoS live-proven: one 20-byte header declaring `payloadLength=0x40000000` forced `com.gm.cluster` into a 1,073,741,856-byte allocation attempt (`OutOfMemoryError` caught, process survives), repeatable one packet per shot. [`fsa_protocol.md`](fsa_protocol.md#f-bugs-two-fsa-parser-bugs-shared-code-both-9002-and-9016).
- **`diagnosticsd` + diagnostics HAL chain absent from the hybrid emulator.** No `/vendor/bin/diagnosticsd`, no `vendor.gm.diagnostics.obd@1.0::IDiagnosticsObd` registered, GM Secure-ADB replaced by Google's stock `adbd`. The MEC/`$27` fail-open ([`security.md`](security.md#ethernet-uds-27-securityaccess--vip-side-forwarding-off-soc-2026-09)) cannot be exercised here — the compare lives off-SoC on the VIP MCU, with no stand-in.

## Unverified

The emulator build tree, run logs and screenshots are off-repo: `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emu/` and `~/gm_emu/`. The quantitative emulator observations in this doc (e.g. CarService client/subscription counts, 157-module CRC match, config/property counts, tag-volume and crash-triage counts, frame rates, frame→property map) are measurements on that off-repo build — needs: the retained emulator run logs under those paths to reproduce them from repo evidence.

See also: [`security.md`](security.md), [`vehicle_network.md`](vehicle_network.md), [`../hardware/specs.md`](../hardware/specs.md).
