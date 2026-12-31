# Y181 in the Android Emulator

The real Y181 GM `system`/`product` (Android 12 / SDK 32, `W231E-Y181.3.2`) boots to a themed Silverado home screen. It boots in the x86_64 Android emulator (goldfish/ranchu hybrid). The cold boot is reproducible. The build host is an Intel Mac Pro (x86_64/HVF).

The build tree, scripts, screenshots and logs are off-repo because they are large binaries. They are in `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emu/`. The directory holds these items:

- `README.md` (recipe)
- `hy/` (`rebuild.sh`/`boot.sh`/`mkdisk.py`, `sys_add`/`vendor_add`, the HIDL VHAL-proxy, powermode stand-in)
- `relay/` (`status.md`, `SUMMARY.md`, screenshots `y181_themed_06.png`, `reference/gminfo_homescreen.png`)
- `y181_ref/` (independent static RE)

The vehicle-neutral method is in `GM_research/aaos/gm_aaos/EMULATOR_PLAYBOOK.md`.

## Method (hybrid)

The method uses GM `system`/`product` as-is on the Google android-32 goldfish kernel, vendor, vbmeta and system_dlkm. `mkdisk.py` packs them into an LP `super`. This is the emulator disk layout only. The update engine of the live Y181.3.2 radio reads `/dev/block/by-name/super` and sets `ro.boot.dynamic_partitions=true` (see `boot_chain.md`). GM's Intel/GHS vendor firmware cannot boot on goldfish/ranchu because of the virtio-mmio backend and the wrong machine type. It is a file source only. This list gives the blockers and the configuration change that resolves each, in boot order:

- Google `vbmeta_dis`.
- Swap the GM `/system` VINTF manifest for the Google manifest. GM declared HIDL keymaster@3.0 and an A/B `IBootControl`. Goldfish cannot serve them. They were the bootloop cause.
- Google userdebug `init`.
- `ro.zygote=zygote64` (GM is 64-bit-only).
- `powermode` Java HIDL stand-in.
- Swap Google `adbd` + `/adb_keys` (GM "Secure ADB" refuses all hosts).
- AVD 2400×960@200.
- VHAL = Java HIDL @2.0 `IVehicle` proxy. The proxy forwards standard props to goldfish. It serves the GM vendor set from `GmVendorProps.json`. CarService is a HIDL @2.0 client.
- Run GM's own `calserviced` with the shipped `CalSets.db` (HIDL @1.0, x86_64, no stand-in).
- Dummy `vlan5`@192.168.1.100 / `vlan4`@172.16.4.100 (Info3.x FSA variant). vt3/4/5 are absent.
- Vendor SELinux policy stays 32.0.

## Kernel characterization + portability

Source: the Y181B (gminfo37 CSM) boot image from the firmware package. A cross-check found it byte-identical to the live device `.config`.

- `CONFIG_PARAVIRT` is not set.
- `CONFIG_HYPERVISOR_GUEST=y` enables only optional detection (no `KVM_GUEST`/`XEN`/`HYPERV`/`PVH`/`JAILHOUSE_GUEST`).
- Core MMU/timekeeping/IRQ/scheduling is bare-metal x86_64, although the kernel runs as a GHS INTEGRITY guest.
- GHS coupling is at the device-driver layer. The coupled drivers are:
  - `ghs_comms`: PCI driver, GHS virtual PCI function vendor `0x1B95` device `0xA000`, BAR-mapped rings, MSI-X, host/guest version handshake.
  - `ghs_vmm_bc`: A/B slot/boot-control. It delivers the guest TSC frequency from the VMM.
  - `gm_ghs_mmc`/`snd_ghs_pcm`/`ghs_camera_memory_map`: paravirtual MMC/audio/camera.
- All of these drivers are probe()-based PCI/platform drivers. They stay unbound (no panic) when the GHS device that backs them is absent.
- virtio is narrow. `VIRTIO_PCI=y` (legacy), `VIRTIO_BLK` and `VIRTIO_CONSOLE` back Trusty TEE only. The kernel has no `VIRTIO_MMIO`, `VIRTIO_NET`, `VIRTIO_INPUT` or `VIRTIO_BALLOON`. For this reason it is incompatible with the goldfish/ranchu AVD backend by construction. The kernel compiles in `CONFIG_E1000`/`E1000E=y` and `DRM_BOCHS=y` (alongside `DRM_I915=y`).

### Real-kernel full boot

The real GM Y181B kernel (ACK 4.19.305 x86_64, not goldfish) boots autonomously to a rendered themed AAOS home screen. It runs on `qemu-system-x86_64` (q35, `-accel hvf`, virtio-blk-pci, e1000e). The boot is isolated from the goldfish AVD (separate process, port 5560 vs 5558, workdir `~/gm_emu/realk/`). The cold boot takes ~4 min. The boot is reproducible (two runs).

The boot runs with `androidboot.selinux=permissive enforcing=0` (confirmed via `ps` and the `serial.log` cmdline of the boot). The SELinux-enforcing fidelity row and the Un-stub-roadmap SELinux-enforcing result apply to the goldfish hybrid only. GHS is a service-layer blocker (vendor daemons/HALs stay dead), not a boot-layer one.

Confirmed on this boot:
- GHS/i915/IPU4 degrade gracefully (no panic). `CONFIG_GHS_*` probes fail cleanly, for example `Unable to open file: /dev/ghs/emmc-health`.
- `CONFIG_PARAVIRT` is unset at runtime (bare-metal VT-x boot).
- AVB verity-off path works.
- Boot-control (`androidboot.slot_suffix=_a` + `slotselect`) resolves partitions with no GHS VMM bootctrl.
- TSC needs no override (`tsc: Refined TSC clocksource calibration: 2693.33 MHz` → `Switched to clocksource tsc`).
- The extracted ACPI SSDT (`ssdt_android.aml`) loads into ACPI. It does not work as a DT-fstab source. `fs_mgr ReadFstabFromDt()` fails because the node layout is nested and the `_DSD` of this platform is flat.
- The fix is to patch the ramdisk first-stage fstab (`first_stage_ramdisk/fstab.full_gminfo37_gb`) directly:
  - Drop `logical`/`avb`.
  - Point each `first_stage_mount` entry (system/vendor/product) at `/dev/block/pci/pci0000:00/0000:00:1c.0/by-name/<partition>` with `slotselect`.
- First-stage init on this kernel never creates the flat `/dev/block/by-name/...` path.
- Vendor `file_contexts` labels `ttyS0`=`bluetooth_serial_device` and `ttyS1`=`ipc_serial_device`. The console must be on `ttyS2`+ (`serial_device`). Otherwise SELinux denies the write. IPCServer reserves `ttyS1` for its VIP serial link (`/vendor/etc/ipc4.cfg`).

Hardware keymaster/attestation/RPMB (Trusty+GHS) and real Harman AVB audio are hard blockers either way. Full per-dependency portability table: `research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` Appendix G. Artifacts (`run.sh`, `mkstatic.py`, `patch_cpio.py`, `ssdt_noavb.aml`/`.dsl`, `fstab.patched`, `serial.log`) and the 6 GB `gm.img` are off-repo at `~/gm_emu/realk/`.

### VHAL (real-kernel build)

VHAL registers natively and needs no `libipc_shim`. The real IPCServer runs and sets `vendor.modules.ipcserver.ready`. `android.hardware.automotive.vehicle@2.0-service-gm` starts and appears in `lshal` as `IVehicle/default`.

CarService has 34 real clients subscribed to standard properties. The driving-state service derives PARKED from real property values. The goldfish hybrid needs `libipc_shim` for the same VHAL binary. This user build refuses raw property reads via `cmd car_service get-property-value`.

### Graphics stack

Hardware-accelerated path: the rebuild starts from the GM kernel's public base (Intel LTS `lts-v4.19.305-android_s`) and adds `CONFIG_DRM_VIRTIO_GPU`. The modules use the rebuild's own signing key. This drops `MODULE_SIG_FORCE`, so GM's private signing key is not necessary. A CRC check matches them against all 157 GM vendor modules (0 mismatches).

Hardware GLES 3.0 uses a custom QEMU (`virtio-vga-gl` → virglrenderer → ANGLE → Metal on the W6900X). SurfaceFlinger reports `virgl, OpenGL ES 3.0 Mesa 20.3.4` at 2400×960. Google Maps runs at ~24 fps vs ~5 fps on SwiftShader. SwiftShader (`realk-swfb`) is the software fallback. See `~/gm_emu/realk/README.md`, `~/gm_emu/gpu_research/`.

The software-render bring-up is under `~/gm_emu/realk/gfx/` (NDK + AOSP VNDK v32 for `ro.vndk.version=32`). GM's stock vendor stack (hwcomposer, Mesa, minigbm) is Intel-GPU-only with no software fallback. The Android 12 model with a separate allocator process breaks GM's gralloc. The buffers carry the memory address of the process that allocates them. `bochs-drm` cannot share buffers between processes. Components:
- `gralloc.swfb.so` (`src/gralloc_swfb.c`): every buffer is ashmem. Each importer maps it. Its framebuffer device copies each frame into `/dev/graphics/fb0` with color-order fixup. It forces a mode-set on open. Without the mode-set, VGA stays in 720x400 text mode.
- Stock AOSP 12.1 pass-through allocator/mapper (`allocator@2.0-service`, `allocator@2.0-impl`, `mapper@2.0-impl-2.1`).
- `hwcomposer.swfb.so`: the AOSP reference framebuffer composer. The patch adds HWC 2.2/2.3 `getDisplayCapabilities`. GM's `composer.intel@2.3-service` calls it. The patch also removes the unreliable-present-fence flag.
- SwiftShader from the goldfish `android-32/google_apis` image at `/system/etc/gfxegl`, bind-mounted over `/vendor/lib64/egl`.
- `/vendor/etc/init/0gfx.rc` does these actions:
  - Sets `ro.hardware.egl=swiftshader` and `ro.sf.lcd_density=200`.
  - Bind-mounts the new gralloc/composer over `gralloc.broxton.so`/`hwcomposer.broxton.so`.
  - Bind-mounts `/dev/null` over the minigbm `mapper@4.0`.
  - Replaces the minigbm allocator.
  - Removes `allocator@4.0`/`mapper@4.0` from both VINTF manifests. Otherwise SurfaceFlinger blocks while it waits for allocator 4.0.

### Other fixes to reach the home screen

- `/vendor/bin/gmscreenready.sh` sends the screen-ready broadcast manually after boot on the foreground queue. Normally the VIP sends this broadcast. When the VIP is absent, the system power stays SLEEP.
- The system sets `persist.vendor.gm.brand=GM_Brand_Chevrolet` at post-fs-data (30 Chevrolet overlays activate, 0 Cadillac). It is a namespace independent from `persist.sys.cal.brand` (which `calserviced`/`GMCarStatusBar` reads for the theme accent). The `CalSets.db` cal below it still says Cadillac on this build. For this reason the rendered accent is red (GMC) and not the Chevrolet gold/blue.
- Several changes fix the `system_server` watchdog kills under emulated-hardware load:
  - `ro.hw_timeout_multiplier=5`
  - kernel `loglevel=4`
  - `gmklog.sh` sends warnings+ to `ttyS2` (full log to file)
  - `-smp 12 -m 8192` (realk/boot.sh, real-kernel build)
  - the disabled `vehiclepanel` stub (it crash-looped)
- Debug items:
  - root shell on `ttyS3` (`gsh.py`)
  - qemu monitor socket (`mon.py`)
  - 64 MB VGA at 2400x960

### Emulator-artifact crash classes (real-kernel build logcat)

Real vendor daemons run with no hardware or VIP behind them:

| Tag | Volume | Cause |
|---|---|---|
| `CarAppSignal` | 9,901 | `CarPropertyManager` `PropertyNotAvailableException` ("Car is not connected!") while UI polls before VHAL stabilizes. Benign. |
| `TunerCommon` | ~17K E+W | AM/FM tuner GPIO driver (`CPosixGpio[460]::getState()`) on nonexistent `/sys/class/gpio/gpio460`; Dirana3 watchdog. No tuner hardware. |
| `ethctrlmgr` | 5,497 | Retry to `/data/vendor/ethctrlmgr/switchsocket` (counter 170+). No Ethernet switch. |
| `GMVHAL.POWER` | ~2,358 E+W | "Remote Alarm service is not ready"/`getAlarms` fail/`doCancelMaxSuspendAlarm` retry 1000ms. Fixed on the hybrid by the `libpal_tod.so` RTC stub (below); not ported to the real-kernel build. |
| `pal_calibrations` | — | "Timeout is expired in IPC Calibrations channel"; no VIP peer. |
| `HarmanAudioControl.Plugin`/`pulseaudio` | — | "hacs connection was not created successfully"; audio stack partially wired. |
| IPCServer | — | `Uframe timer expired`/`Sending Uframe RESET` loop (~100% CPU seeking the missing VIP). |

Native-crash triage (clean cold boot): one real native crash class repeated 6–7×. The rest are replays. 43 `GMCRASHLOG: CRASH` = 32 replays + 6 real Bluetooth aborts, each logged twice.
- Replay mechanism: at system_ready, A12 `NativeTombstoneManager` re-adds every `tombstone_NN.pb` (32-slot `/data/tombstones` ring) to DropBox. It adds each as `SYSTEM_TOMBSTONE_PROTO` with no dedupe. `gmcrashlogd` turns each into a `TOMBSTONE` event.
- `com.android.bluetooth` SIGABRT in `hci_timeout_abort`:
  - `HCI_Reset` (0x0c03) is unanswered (no BT controller).
  - `probe_wireless` never sets `persist.vendor.harman.wireless`.
  - `BluetoothManagerService` gives up after ~7 crashes.
  - Fix: `settings put global bluetooth_on 0` + one-time ring clear (`~/gm_emu/realk/agents/batch2/agent1/ring_canonical_20260927/`).
  - Overlay cold boot 43→1 events, 0 fatal signals.
  - Rollback: `settings put global bluetooth_on 1`.
- `vehiclepanel` SIGSEGV at 0x4 in `lvds_input.default.so` `LvdsDevice::volEncoderTech+47`: `mI2C` (this+0x20) is NULL after `I2CDevice::init()` fails (no LVDS serializer i2c). There are 94 historical DropBox entries. The `0gfx.rc` no-op shadow neutralises the crash.
- `audioserver` SIGABRT "TimeCheck timeout for IAudioFlinger command N" (1=createTrack, 19=getMicMute, 23=registerClient, 38=releaseAudioSessionId): AudioFlinger holds `mLock` across a slow Harman HAL HIDL call. `media.audio_policy` takes >10 s to register inside the 5 s TimeCheck. It occurs only during IRQ-storm/host-overcommit. It belongs to the Harman audio wiring.
- `gm_protokey` SIGABRT "FORTIFY: pthread_mutex_lock called on a destroyed mutex" (`libpal_security` `pal_sec_do_work` → `pal_sec_send_protokey_request`): it occurs only on graceful guest shutdown (`adb reboot`). A worker thread outlives the static destructors. This is a vendor race.

## Matching the real Silverado UI (calibration-driven)

The base boot renders the GM base look (red accent, no widget, GAS-default tiles). An edit to `CalSets.db` gives the real Silverado look (blue/gold + analog-clock widget):
- Theme: `GMBrand=3` (GM_Brand_Chevrolet) + `GMModel=4` (Silverado) → `CHEVY_THEME` (blue/gold). Factory `GMBrand=2` (Cadillac) gave red `GMC_THEME`.
- Clock/widget panel: calibration `SCREEN_RESOLUTION=4` (SIZE_2400_BY_960). GMSystemUI builds CardView when its calibration reader returns 4. This is independent of the actual VM display dimensions. The reader defaults to 3. The grid narrows to 1133dp.
- Physical radio: a change of the global calibration from 4 to 2 caused tearing. A restore of the stock value 4 removed it.
- Tiles: `APPLICATION_HOMESCREEN_{AUDIO,PHONE,CAMERA,CLIMATE,SETTINGS,WIFIHOTSPOT}_ENABLED` + ordering.
  - Cameras needs `RVS_PRESENT_STATUS=2`.
  - Wi-Fi Hotspot needs `APPLICATION_HOMESCREEN_ONSTAR_ENABLED=1`.
  - The system hides GAS tiles when it disables their launcher components (not calibration-gated).

For the CardView gate condition and the code-level app-capability/immersive allow-list, see [`gmsystemui_app_gating.md`](gmsystemui_app_gating.md).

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

GM's real vendor daemons (VHAL/powermode/rtc/location/calibrations) run in their GM SELinux domains under SELinux enforcing. They have zero daemon denials. The RPO set matches a 2024 Silverado 2500HD LTZ. The cold boot is stable and reproducible (`hy/fid/verify.sh`). GM's real daemons replace the Java VHAL/powermode stand-ins.

The emulator fakes or lacks these items (no vehicle bus):

- Live vehicle data (doors/HVAC/RVS/VIN theft-lock). Gear stays PARK/fallback-only.
- Telematics/OnStar/cloud/cellular.
- Other ECUs.
- SecOC.
- The AVB/GHS/CSE boot-chain trust anchors.
- Real Bose/AVB audio.

The Climate/Cameras/Trailering tiles render but control nothing. AA/CarPlay need a paired phone. Carlink (aftermarket) is not in the stock image.

## Un-stub roadmap — using GM's real files

Cross-checked against the live radio's dumps (`evidence/enumeration/Y181/raw/*`, `analysis/adb/Y181/*`) and GM images. Full reports off-repo.

- **VHAL `@2.0-service-gm`.** `libipc.so` (ipcLib 3.0) is a Unix-socket client of IPCServer, not a `/dev/ipc` char-dev client. `/vendor/etc/ipc4.cfg` fans the IPCServer UART into per-channel sockets (ch3=`vehicle_network`). `hy/ipc/libipc_shim.c` uses a socketpair per channel, logs and swallows writes, and answers the ready handshake and VIP frames. GM's VHAL registers `IVehicle/default`, 540 configs (486 GM); CarService subscribes 166 (141 shared with the radio's 188).
- **Live-bus signal injection.** GM's VHAL rejects HIDL `IVehicle::set()`. Sensor props are `ACCESS_DENIED`. RW props write through to the swallowed bus. Entry is frame injection on `/dev/ipc/ipc3`. Write raw frame bytes to `/data/vendor/ipcshim/ipc3.in` (delivered ~1 s).
  - Wire format (from the vhalgm binary):
    - `[0xC1][hdr=00][count]` then count×`[fidLo][fidHi][payLen 1..8][payload]`.
    - `frameId=((fidHi&0x0f)<<8)|fidLo` (12-bit).
    - Payload is big-endian.
    - The handler validates `payloadSize==cfg[+8]` (else `Wrong size for frame 0x%X`).
    - A dedup filter drops repeat values.
  - Discovery oracle: `setprop log.tag.GMVHAL VERBOSE` → `Frame Message`/`SignalStore SignalName: <sig> Value: N`/`setPropFromVehicle Property: <PROP>`.
  - The 152-frame bus→VehicleProperty map is off-repo (`emu/y181_integration/emu_integration/framemap.txt`).
  - Injected signals (verified read-back):
    - Outside temp: frame `0x4A8`, signal `OATP_OtsAirTmpCrValAuth`, ENV_OUTSIDE_TEMPERATURE read-back 22.0°C (HMI status-bar render needs a sustained feed).
    - Vehicle speed: frame `0x229`, signal `VSADP_VehSpdAvgDrvnAuth`. Inject→VHAL→CarService is confirmed. `CarDrivingStateService` goes 0→MOVING.
    - Ignition/power mode: frame `0x284`, signal `SPMP_SysPwrModeAuth`. IGNITION_STATE=4/RUN.
    - GPS_POSITION: frame `0x26A`, signals `GPSC_PPSLat`/`GPSC_PPSLong`, 180/2^30 deg/LSB.
    - Gear: frame `0x264`, signal `TEGP_TrnsEstGrAuth`. GEAR_SELECTION drives PARK/fallback only on this build.
- **`vendor.gm.gmlocation@1.0-service`.** Runs via libipc shim. Sources position from the Harman navsens HAL (`GmLocationService::receiveGNSSLocation`).
  - Interface: `vendor.harman.hardware.navsens@1.0::INavsens/default`
    - `setCallback`=tx1
    - `setHighRateCallback`=tx2
    - callback `INavsensCallback::gnssLocationCB(GNSSLocation, GNSSUTCTime)`=tx1
  - `GNSSLocation` struct: `mLatitude`@0x00, `mLongitude`@0x08 (both double). The struct size is 0x78/120 bytes.
  - Java `app_process` HIDL service `Navsens.java` streams `gnssLocationCB` at 1Hz.
  - `lshal` shows `INavsens/default` registered.
  - gmlocation logs `Connection to navsens HAL succeeded` and caches the injected fix.
  - `IGmLocation::start()` returns OK but produces no fused output. The publish/fusion loop of gmlocation needs DR-calibration state (`DRCoefficient`/`CarWheelPulseResolution` invalid/defaulted). The loop also needs three navsens sub-interfaces that the stub does not implement (`getSensorAccelerometerInterface`, `getSensorGyroscopeInterface`, `getSensorWheelInterface`).
  - Two-way callback ACKs from the Java server fail (`setCallback HIDL failure`). The data callback succeeds.
  - Measured under `SEL=permissive`.
  - Off-repo: `~/gm_emu/hy/navsens/`.
- **`calserviced`.** GM-real (libipc only for the override path).
- **Audio HAL.** The HAL stays stubbed. The real HAL is `vendor.hardware.audio@5.0-harman-custom-service` on an AVB (802.1BA) network (`daemon_cl`/`avb_streamhandler`/`eavbmgr`). This is a physical-network dependency. The emulator substitutes stock Google `audio@6.0`.
  - The `boot.sh` script no longer has `-no-audio`.
  - Live PRIMARY mixer output reaches host CoreAudio (`dumpsys media.audio_flinger` `AudioOut_D`).
  - The guest mic pipeline captures at the correct pacing.
  - Host delivery is blocked over headless SSH (no hardware audio input). macOS mic-privacy TCC denies SSH-launched processes. A GUI/Screen-Sharing console session is necessary to grant the mic.
- **Memory.** `realk/run.sh` configures emulator RAM at 6144M (real-kernel build, `-smp 4`). The real-kernel launch scripts also include realk/boot.sh at `-m 8192 -smp 12`. This is not a guest-memory-map parity measurement. The Y181B recovery export exposes 5743.55859375 MiB E820 usable (early Linux denominator 5877304K). This differs from historical radio `MemTotal` ~5530 MiB. [source](../research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#7a3-guest-memory). Zram swap disabled (radio `SwapTotal=0`). Touch 2400×960@200.
- **Durability.** `boot.sh` runs `emu_integration/scenario.sh` ~20 s after `boot_completed`. The script does these steps:
  - Re-pushes VhalCtl.
  - Injects temp/speed/ignition/GPS frames.
  - Deploys and bind-mounts the `libpal_tod` stub.
  - Restarts rtcd.
  - Re-asserts IGNITION=RUN.
  - Runs `emu geo fix -73.9654 40.7829`.

  The scenario survives `-wipe-data` cold boots. The artifacts are `emu/hy/emu_integration/` and `emu/hy/vhal`.
- **HMI rendering caveat.** GM's VHAL gates status=AVAILABLE, HMI-widget render, MOVING and vendor-mirror props behind a broad `_Auth`/validity + power-context signal set. One-shot injection sets raw property values (verifiable via VhalCtl). A persistent HMI render needs a periodic valid-signal feed that replays the companion `_Auth` bits.
- **powermode/`IPowerModing`.** GM's real `plmanager` runs via the libipc shim (`IPowerModing` registered, "Power Moding service is ready"). It replaced the Java stand-in. `rtcd` (`IRemoteRtcService`) and `gmlocation` (`IGmLocation`) likewise run via libipc.
- **RUN power state / RTC.** `PowerPropertyManager` requires `IRemoteRtcService.getStatus()==1`. This value flips only when `libpal_tod.so` sees a "remote ready" channel state from the VIP over IPC. The shim swallows this state. The result is a loop of `Remote Alarm service is not ready`/`netlink_send_request error:-1` that blocks RUN.
  - Fix: a drop-in stub `libpal_tod.so` (7 `tod_pal_*` symbols, `hy/ipc/src/libpal_tod_shim.c`) fires the ready callback of rtcd with 1.
  - Bind-mount the stub over `/vendor/lib64/libpal_tod.so`.
  - Restart rtcd.
  - Result: `onVehiclePowerMode: Off(0)→Run(2)`, RTC errors zero.
- **SELinux enforcing.** Real GM domains `gm_vehicle_hal`/`plmanager`/`rtcd`/`gmlocation`/`calserviced` come from `vendor_sepolicy.cil` (v32.0; `file_contexts` from `emu/hy/sepol/gm_vend/`). Glue domains for the shim are also present. Init recompiles CIL each boot. 6 consecutive `-wipe-data` cold boots were all Enforcing, with boot_completed and 0 GM-daemon denials. The only enforced denials are 0–2/boot of stock-AOSP MLS cross-user-search. Harness: `hy/fid/verify.sh`.
- **Identity props.** The real radio publishes `persist.sys.cal.brand=GM_Brand_Chevrolet` + `persist.sys.cal.model=Silverado` (from calserviced). The Chevrolet/SystemUI RROs gate on `requiredSystemPropertyName=persist.vendor.gm.brand`. Both namespaces are legitimate. The emu sets both.
- **RPO-matched calibrations.** The bench truck's RPO codes ground the values ([`vehicle_config.md`](vehicle_config.md)):
  - `GMTrim=16` (LTZ; DB held 0=None)
  - `TraileringAppType=2` (FULL; Z82/UET/JL1)
  - `APPLICATION_HOMESCREEN_TRAILERING_ENABLED=1` (4th home card)
  - `RVS_PRESENT_STATUS=2` (UV2 360)
  - Open: propulsion type has no `CalSets.db` row (vendor-only prop).
  - Open: the `FJW`/E15 fuel-blend cal stays factory 0.
- **Network/FSA.**
  - `:49156` `diagnosticsd` has a custom 8-byte GM header, not DoIP. It bridges `172.16.4.100 ↔ 172.16.4.107` on vlan4.
  - FSA `9002`/`9010` LISTEN on vlan5. The client dials `9016`/`.112:9018`.
  - Synthetic peers:
    - vlan5 `.106` Visteon IPC (it dials CSM `9002`)
    - vlan5 `.102` telematics
    - vlan5 `.112` CGM_OTA
    - vlan4 `.107` RTOS diag bridge
  - FSA GET/SUBSCRIBE round-trips are proven unauthenticated live on `9002` from an anonymous peer (full spec in [`AE_RESEARCH_HANDOFF.md`](../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md)).
  - Tools: `~/gm_emu/ae/{fsaprobe,fsalisten4}`.
  - FSA int32-`payloadLength` RAM-DoS is live-proven. One 20-byte header that declares `payloadLength=0x40000000` forced `com.gm.cluster` into a 1,073,741,856-byte allocation attempt. The `OutOfMemoryError` is caught and the process survives. The attack is repeatable with one packet per shot. [`fsa_protocol.md`](fsa_protocol.md#f-bugs-two-fsa-parser-bugs-shared-code-both-9002-and-9016).
- **`diagnosticsd` + diagnostics HAL chain absent from the hybrid emulator.** There is no `/vendor/bin/diagnosticsd`. No `vendor.gm.diagnostics.obd@1.0::IDiagnosticsObd` is registered. Google's stock `adbd` replaces GM Secure-ADB. The MEC/`$27` fail-open ([`security.md`](security.md#ethernet-uds-27-securityaccess--vip-side-forwarding-off-soc-2026-09)) cannot be exercised here. The compare lives off-SoC on the VIP MCU, with no stand-in.

## Unverified

The emulator build tree, run logs and screenshots are off-repo: `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emu/` and `~/gm_emu/`. The quantitative emulator observations in this doc (e.g. CarService client/subscription counts, 157-module CRC match, config/property counts, tag-volume and crash-triage counts, frame rates, frame→property map) are measurements on that off-repo build. Needs: the retained emulator run logs under those paths to reproduce them from repo evidence.

See also: [`security.md`](security.md), [`vehicle_network.md`](vehicle_network.md), [`../hardware/specs.md`](../hardware/specs.md).
