# Cross-Verification Record

This record lists claims that were cross-checked against ground-truth sources: ADB/logcat/metrics corpus, Y181/Y177 update
packages (partition manifests + decompiled ELK/GHS/VMM/VIP artifacts), EEPROM `.bin` dumps, DPS
session logs, SELinux policy CIL, decompiled GMSystemUI, and ADB enumeration dumps (Y175, Y181
Dec-2025 / Apr-2026 / Jun-2026 live).

## Authoritative values (verified)

| Area | Value | Evidence |
|------|-------|----------|
| RAM | 8 GiB LPDDR4 physical (4× Micron); static GHS guest grant 7830 MiB (+34 MiB RO IPU window); Android `MemTotal` ~5530 MiB; Y181B recovery E820 usable 5743.55859375 MiB | [GHS guest memory](research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md#7a3-guest-memory); grant-to-visible cause unresolved (see Unverified) |
| eMMC | KLMCG4JEUD, 64 GB | teardown |
| Display maker | Chimei Innolux (PnP `CMN`) | `dumpsys display` |
| Audio buses | 8 CarAudioService buses bus0–bus7; bus8–bus13 are Harman-HAL-internal graph nodes, not CarAudioService buses | `car_service.txt` |
| Audio HAL | `android.hardware.audio@5.0` (HarmanHAL); "Titan" = Harman program name on the Broxton/Apollo Lake SoC (the SoC codename is Broxton/Apollo Lake, not Titan) | hal_list; `evidence/enumeration/Y175/raw/kernel_config.txt:290` (`CONFIG_TITAN_X86_BROXTON_PROGRAM=y`); `evidence/enumeration/Y175/pulled_files/vendor_sepolicy.cil:798` (`hal_bluetooth_titan_harman`) |
| VIP_APP fn count | 115 | `ls out_vip_app/*.c` |
| VHAL RANGE_REMAINING | present, 0x11600308 (= 291504904) | `evidence/enumeration/Y181/apr2026/raw/vehicle_properties.txt:35` |
| VHAL FUEL_LEVEL_LOW | 0x11200405 | VHAL dump |
| VHAL HVAC | standard AOSP HVAC IDs present (0x15400500/501 fan, 0x15600502/503 temp) | CarHvacManager |
| Listening ports (Jun-2026 live) | 9002/9010/9016 LISTEN on guest eth0/vlan5 192.168.1.100; 7000/6363/49156 on 0.0.0.0; `192.168.5.1:53` + `127.0.0.1:53` DNS; vlan4 172.16.4.100 | `evidence/enumeration/Y181/jun2026/claims_probe.txt:91,92,96` (`ss`); `evidence/enumeration/Y181/jun2026/raw/open_ports.txt:3-17`; `evidence/enumeration/Y181/jun2026/raw/network_interfaces.txt:21,27` |
| CAN tester ID | DPS-declared: 0x14DA80F2 / 0x145AF280 (F2); F1 = generic OBD tester address. Wire: request 0x14DA80F1 / response 0x14DAF180 (F1); no 0x145A… ID on the wire | `evidence/dps-logs/A11_CSM_x80.Txt:160`; [ethernet_uds_diagnosticsd.md](diagnostics/ethernet_uds_diagnosticsd.md) |
| Y181 EEPROM MEC | `0x0441` = stored MEC (NvM block `0x18`); `0x0A81` = separate diagnostic state (NvM block `0x15`) | [EEPROM layout audit](research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting) |
| misc/BCB slot-metadata magic | `\0AB0` (distinct from vbmeta `AVB0`); vbmeta header upstream libavb RSA2048/SHA256, flags 0 | `vbmeta.img` offset 0 = `41 56 42 30` |
| ELK | Intel Kernelflinger fastboot (kernelflinger-07.02, titan_gm_my22); "USB storage is unsupported"; libavb-linked, AVB active; unlock device-state-gated | elk_strings |
| VIP validator @0xb67d0 | ~906-byte function, same in Y175/Y177/Y181 (Y177 @0xb67d4 == Y181 @0xb67d0, relocated +4 B; Y175 @0xb6708); no stub exists | binary compare `86283151` (Y177) vs `86331656` (Y181) |
| Y177 SELinux | Enforcing at runtime; `system/bin/init` byte-identical Y175/Y177/Y181, compiles `ALLOW_PERMISSIVE_SELINUX=0` | init binary compare |

## Confirmed against ground truth

- Hardware: CPU Goldmont 4-core; display DD134IA-01B 2400×960@60 density 200; kernel
  4.19.305/4.19.283; fingerprint Y181.3.2; ABI x86_64; WiFi 2.4 GHz lock; GLES 3.2
  (`ro.opengles.version=196610`).
- Boot/firmware: GHS INTEGRITY IoT 2020.18.19 MY22-026; kernelflinger-07.02; libavb chain; A/B-CRC
  failure strings; security-patch levels (Y175 2024-05-05, Y181 2025-06-05); VIP RH850/F1K G3KH
  core; UDS $27 in DPS; identical VIP_BOOT/HOSTOS/ABL across Y177/Y181.
- Security: Y181 is Enforcing at runtime (the user build ignores the `selinux=permissive` cmdline);
  `untrusted_app` has usb_device ioctl/read/write/getattr but not open (plat_sepolicy.cil); AVB
  locked/green/sha256, oem_unlock=0; ports 6363/49156/9002/9016.
- EEPROM: The Y181 VIP reconstruction identifies the stored MEC and an independent diagnostic-state
  record. Images are 8,192 bytes. Redaction leaves the stored CRC words intact.
- Audio: 8 buses, 6 VolumeGroups, 48 kHz/8 ms period, FAST flag denied to 3P, ECNR HAL absent,
  HalAudioFocus unsupported (car_service.txt + logcat).
- Video/display: OMX.Intel.hw_vd.h264 (HW path) coexists with c2.android.{avc,hevc,vp8,vp9}.decoder
  (Jun-2026 `dumpsys media.player`; `/vendor/etc/media_codecs_google_video.xml` present); window
  geometry T:118/L:189/CardView/1416×842; keyframe 2.5 s/30 s; no HDR/VRR. Y181B
  `os/system/lib64/libNmeVideoSW.so` has SONAME `libNmeVideoSW.so` and RTTI class `NmeCodecNvdecSW`.
- VHAL/cluster: 535 props (49 SYSTEM + 486 VENDOR); Cluster HAL mIsCoreSupported:false → VMS via
  com.gm.vmsplugin/.VMSClusterService, channels 10002/10003.
- USB/ADB: ADB role-entry is the Developer-Options USB-debugging toggle (owner-confirmed 2026-10-10;
  VBUS-sense auto-role ruled out) → SoC software role-switch (`vendor.sys.usb.role` →
  `usb_otg_switch.sh`; `intel_xhci_usb_sw-role-switch/role` → XDCI `OTGD` ACPI OpRegion; XDCI
  `_ADR 0x00150001`); dabridge `dabr_udc.0`, bridgeport 1-6.0→1-6.3; id_table VID `0x2996` (Aptiv)
  PID `0x0100–0x0105`. GHS `85098662` is a mediated PCI passthrough of xHCI `8086:5AA8` / XDCI
  `8086:5AAA` (`usb_passthru_emul.c`), no role/gadget logic in GHS. The GM screen-projection service
  sets `sys.usb.controller=dabr_udc.0`, `sys.dabridge.host.portnum` (`1-6.0`) and
  `sys.dabridge.dev.portnum` (`1-6.3`) at runtime (`com.gm.server.screenprojection`, live binder
  `RDMSADBHandler`). A static `setprop` in system/product does not set them. `UsbUtils.java`
  (`SystemProperties.set("sys.dabridge.{host,dev}.portnum", …)`) and the CarLife/Aptiv Apple state
  machines (`SystemProperties.set("sys.usb.controller", DA_BRIDGE_UDC_FORMAT…)`) set them in the
  decompiled RemoteDeviceService (GM_research CT5 sibling build). The Silverado unit runs the same
  service and reports these values live.
- GMSystemUI: WhiteList static-init class; VisibilityController 8 lists (a–h); NAV_SCREEN_FULL /
  SPManager; Maps-only CardViewControl gate — confirmed in decompiled GMSystemUI.
- USB receptacle topology (ALLDATA connector set — separate archive `GM_research/AllData`, not
  in-repo — + Body Builder Manual + on-vehicle inspection + PCB photos, in `hardware/interfaces/usb.md` §§2-3):
  three receptacles X83B (UBC, data+ADB), X92IP (UBJ, data), X92CD (UBI, charge-only); X92CF/UBD in
  catalog but not on this vehicle. IP-first daisy chain (radio X8 → X92IP → X226 → X83B). X8 = one
  USB 2.0 lane. Radio↔receptacle link carries no OTG ID pin (4-wire VBUS/D+/D−/GND); Type-C role is
  CC-based, host-side only.
- GPU `Mesa Intel(R) HD Graphics 505 (APL 3), OpenGL ES 3.2 Mesa 21.1.5`;
  touch I²C 0x4B (`/sys/bus/i2c/devices/7-004b`; bus 7 also 0x0c/0x12/0x28); virtio guest `vda`;
  Vulkan 1.1.0 (`4198400` = `0x401000` = `VK_MAKE_VERSION(1,1,0)`).

## Unverified

- 8 GiB physical / 7830 MiB guest grant vs ~5530 MiB Android-visible — the cause of the grant-to-visible
  gap is unresolved; needs: GHS guest-memory map confirmation.
- EEPROM I²C `0x50` raw read — `/dev/i2c-7` is `system:system 0660`, and the shell cannot open it; needs: root
  or privileged read.
- The physical root-port→console-Type-C mapping is open.
- "Separate GHS rollback counter in misc" — the block is field-observed. The separate-counter model
  is an inference; needs: counter write/read confirmation.
