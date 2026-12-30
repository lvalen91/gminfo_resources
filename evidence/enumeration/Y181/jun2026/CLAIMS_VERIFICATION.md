# Y181 jun2026 Live Verification

Device: gminfo37, fingerprint `gm/full_gminfo37_gb/gminfo37:12/W231E-Y181.3.2-SIHM22B-499.3/231`.
Build date Tue Jul 22 2025 (same Y181.3.2 firmware as the `apr2026` dump; runtime snapshot).
Capture date 2026-06-21. Access: `shell` uid 2000, SELinux Enforcing, no `su`.
Sources (this dir): `enumeration_report.txt`, `raw/`, `claims_probe.txt`, `security_check.txt`.

## Confirmed against live device

| Claim | Live evidence |
|---|---|
| RAM 5530 MiB kernel-visible | `MemTotal: 5663432 kB` = 5530 MiB |
| CPU 4-core Apollo Lake/Goldmont | `/proc/cpuinfo` 4 cores; `IoT CPU 1.0`; GL renderer `HD Graphics 505 (APL 3)` |
| ABI x86_64 | `ro.product.cpu.abi=x86_64` |
| GLES 3.2 | `ro.opengles.version=196610` |
| Display DD134IA-01B, 2400×960@60, density 200 | `dumpsys display`: 2400×960, fps=60.001434, density 200 |
| Display maker Chimei Innolux (CMN) | `manufacturerPnpId=CMN`, productId=41268, mfg week36/2020 |
| No HDR / no VRR | `mSupportedHdrTypes=[]`, `alternativeRefreshRates=[]` |
| 8 CarAudioService buses bus0–bus7, 6 VolumeGroups, 48 kHz | `bus0_`…`bus7_`, 6× `VolumeGroup(`, `48000 2 2` |
| Video HW decoder `OMX.Intel.hw_vd.h264` (+h265/vp8/vp9, .secure) | `dumpsys media.player` |
| Cluster `com.gm.vmsplugin/.VMSClusterService`, channels 10002/10003, `mIsCoreSupported:false` | `dumpsys car_service` |
| Verified boot green/locked, sha256, oem_unlock=0 | `verifiedbootstate=green`, `flash.locked=1`, `vbmeta.hash_alg=sha256`, `device_state=locked`, `sys.oem_unlock_allowed=0` |
| USB role-switch/dabridge `1-6.0`→`1-6.3`, `dabr_udc.0` | `sys.dabridge.host.portnum=1-6.0`, `sys.dabridge.dev.portnum=1-6.3` |
| Kernel 4.19.305 | `uname -r = 4.19.305-240125T145315Z-gf1edde901aa7` |
| GHS INTEGRITY guest | `ro.boot.trustyimpl=-ghs`, `init.svc.ghs_cal=running` |
| Ports 6363 / 49156 / 9002 / 9016 listening | all four LISTEN in `ss -tlnp` |
| SELinux Enforcing, restricted shell | `getenforce=Enforcing`; root-gated reads denied |

## Values measured live

| Item | Live result |
|---|---|
| GPU | `Mesa Intel(R) HD Graphics 505 (APL 3), OpenGL ES 3.2 Mesa 21.1.5 (git-4bdd81676b)` |
| Touch controller I²C | `/sys/bus/i2c/devices/7-004b` bound; bus-7 addrs `0x0c`, `0x12`, `0x28` |
| Virtualized guest | block device `vda` (virtio-blk), no `mmcblk*` |
| Vulkan version | `4198400` = `0x401000` = `VK_MAKE_VERSION(1,1,0)` = Vulkan 1.1.0 (runtime usage nil; GLES 3.2 backend) |

## Live values differing from other docs

- SW video decoders present: `dumpsys media.player` lists `c2.android.avc.decoder`,
  `c2.android.hevc.decoder`, `c2.android.vp8.decoder`, `c2.android.vp9.decoder`;
  `/vendor/etc/media_codecs_google_video.xml` present. Encoders not separately confirmed.
- Networking (Jun 2026): guest IP `192.168.1.100` (eth0/vlan5), no `.1` interface
  (`raw/network_interfaces.txt:21,27`); 9002, 9010, 9016 all LISTEN on 192.168.1.100
  (`claims_probe.txt:91,92,96`, `ss`); 0.0.0.0:7000 LISTENING. `raw/open_ports.txt` is netstat
  output whose 23-char address column clips `192.168.1.100` to `192.168.1.1`. State can vary by session/projection activity.

## Additional runtime data

- WiFi AP bridge `br0 = 192.168.5.1/24` (wlan1+wlan2), DNS (:53) on br0 + loopback.
- VLANs on eth0: `vlan5=192.168.1.100`, `vlan4=172.16.4.100`.
- Projection app running during capture: `zeno.carlink/com.carlink.MainActivity`.
- Load avg ~5.5 at 2 min uptime.

## Not obtainable via adb (root/SELinux gated)

- Raw EEPROM / I²C `0x50`: `/dev/i2c-7` is `system:system 0660`; shell(2000) cannot open.
- eMMC part number (KLMCG4JEUD): guest sees `vda`, not eMMC; teardown-sourced.
- `/proc/partitions`, `/proc/cmdline`, `/proc/version`, `/system|/vendor/build.prop`: denied.
- Full VHAL property count (535): `CarPropertyService` dump not reachable as shell.
