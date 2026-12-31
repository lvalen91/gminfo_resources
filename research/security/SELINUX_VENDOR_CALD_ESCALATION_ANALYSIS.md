# `vendor_cald` / `calserviced` Escalation Audit

**Target:** GM MY22/Y181 IVI (Intel Apollo Lake, GHS INTEGRITY host + Android 12 guest).
**Question:** Can `untrusted_app` or adb `shell` reach `calserviced` or write
`/mnt/vendor/calibration/overrides/*.calovride`?

Source of truth: `evidence/enumeration/Y181/jun2026/pulled_files/vendor_sepolicy.cil` (compiled
CIL; apr2026 and base Y181 CILs concur).

Owner docs (not duplicated):
- `.calovride` container/checksum/loader — `../eeprom-calibration/CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md` §3e
- CAN613/614 custom calibration write — `../eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md`
- CalDef/VIP tables — `../eeprom-calibration/CALDEF_VIP_CALIBRATION_ANALYSIS.txt`
- Updater caller boundary / DevCaloverrideInstaller — `../../platform/ota_update_stack.md`

## Verdict

No route exists from `untrusted_app` or adb `shell` to direct `.calovride` writes or
`calserviced` IPC. This applies to every inspected identity, by both DAC and MAC. A legitimate privileged
updater path (DevCaloverrideInstaller) exists. The document `../../platform/ota_update_stack.md` owns its caller boundary toward an unprivileged invoker. This document does not resolve that boundary.

## Identities

- `vendor_cald` = the Unix uid the daemon runs as: `processes.txt:141` →
  `vendor_cald 585 1 ... S calserviced`.
- `calserviced` = the SELinux domain (`typetransition init_32_0 calserviced_exec process
  calserviced`). There is no SELinux type named `vendor_cald`.
- Overrides dir DAC: `/mnt/vendor/calibration/overrides` mode 770, owner `vendor_cald`, group
  `system`. MAC type: `calibration_data_file` under `/mnt/vendor/calibration` (ext4, rw,seclabel;
  `/vendor/etc/fstab` `errors=panic ... nofail`).

The binary contains the `*.calovride` `OVERRIDE_BACKDOOR` string and the per-row SQL application path (`PROVENANCE_AUDIT_AUG2026.md` #37/#38; CALSETSDB §3e owns the mechanics).
Only a domain that already holds calibration-write can trigger them. They are not a SecurityAccess-free path from an app or
shell.

## Environment (verified)

SELinux Enforcing; bootloader locked (`ro.boot.flash.locked=1`,
`ro.boot.vbmeta.device_state=locked`); verified boot green; `ro.secure=1`; `ro.adb.secure=1`.
`ro.boot.avb_version=1.2` (property); the enforced AVB spec is 1.1.
Framework Binder permission `gm.permission.WRITE_DIAGNOSTIC_CALIBRATION_DATA` = dangerous (the system does not
grant it automatically). It is a separate gate from the filesystem/hwbinder surface that this document analyzes.

## Live verification (verified)

Y175 enumeration (`evidence/enumeration/Y175/raw/`; build W213E-Y175.5.2-SIHM22B-383.1 per
fingerprint.txt) shows this evidence:
- `calserviced` runs as uid `vendor_cald` = 572 (processes.txt:154; Y181 is 585)
- `/mnt/vendor/calibration` is a live `ext4 rw,seclabel` mount (vda23, mounts.txt:48)
- adb `shell` is `uid=2000` with no `system`(1000) or `vendor_cald` group (current_user.txt:1)
- SELinux is Enforcing, with avc `permissive=0` (selinux_status.txt)

The per-rule CIL set in §(a)/(b) comes from Y181's `vendor_sepolicy.cil`. A locked Y175 user
shell cannot pull the Y175 sepolicy. Those rules transfer to Y175 by Y177/Y181 policy-reuse
inference. They are not independent Y175 evidence.

On the Y181.3.2 bench radio (read-only adb), SELinux is Enforcing, at patch level 2025-06-05,
`user`/`release-keys`. It has 3596 runtime avc records (194 kernel + 1055 main + 2347 events),
all `permissive=0` (`gminfo37_update_cache_FORENSIC_LLM.txt`; KERNEL_CVE_ANALYSIS.txt
Appendix E.8).

## (a) App-reachable interface to `calserviced`

`calserviced` is an hwbinder server that registers two HIDL services:
```
2317 (allow calserviced gm_calibration_hwservice          (hwservice_manager (add find)))
2320 (allow calserviced gm_calibration_provider_hwservice (hwservice_manager (add find)))
```
`find` whitelist (vendor_sepolicy.cil): `gm_sxm_32_0` (:2566/:2565), `hal_calibration_client`
(:2949), `hal_calibration_provider_client` (:2938), `gmlocation-hal-1_0d` (:5156);
`hal_calibration_server`/`hal_calibration_provider_server` reach their own service through the
`add find` server grant. The direct
binder call edges to `calserviced` are: `gm_vnd_vehicleaudiocontrol`, `bootanim`, `plmanager`,
`gmlocation-hal`, `hwservicemanager`. `untrusted_app` and `shell` appear in none.
`calserviced` has no non-hw `service_manager` publication and no listening UNIX socket/FIFO. It is only a
socket client. `untrusted_app` has zero `hwbinder`/`hwservice_manager` allows (AOSP baseline).

## (b) Write gate on `calibration_data_file`

`file` write/create allowed to: `init`, `vendor_init`, `vold`, `calserviced` (2344), `camerad`
(2371), `gm_diagnosticsd` (2403), `gm_update_engine`, `gmloggervendorserviced` (2773), `bootanim`
(2289), `system_app`. `shell`'s only grant is:
```
2346 (allow shell_32_0 calibration_data_file (dir (getattr)))
```
(stat only; the grant has no `file create/write/add_name/open`). `untrusted_app`: zero allows against
`calibration`/`calserviced`/`mnt_vendor`/`hwservice`/`hwbinder` (grep empty); DAC (mode 770, not
in `system`/`vendor_cald`) denies independently.

Neverallows (separate `add`/`find` statements for the negated base attribute):
`gm_calibration_hwservice (add)` :2952 / `(find)` :2953;
`gm_calibration_provider_hwservice (add)` :2322/:2941 / `(find)` :2942.

## (c) Side channels

- `calserviced.rc` is on `/vendor` (dm-verity + AVB green, device locked). An edit breaks verity.
- Only `calserviced` can set the writable calibration props (`exported_calibration_prop`, `exported_rvc_prop`). Shell and untrusted_app cannot.
- The adb `shell` groups include no `system`(1000) and no `vendor_cald`. The uid of a sideloaded app is
  outside both.

## Feasibility

| Vector | From `untrusted_app` | From adb `shell` |
|---|---|---|
| Write `/mnt/vendor/calibration/overrides/*.calovride` (MAC) | no allow | `dir getattr` only |
| Write it (DAC 770 `vendor_cald:system`) | no | no |
| hwbinder call to `gm_calibration[_provider]_hwservice` | no hwbinder at all | no |
| Framework `servicemanager` handle to `calserviced` | none published | no |
| UNIX socket / FIFO into `calserviced` | no listener | no |
| Edit `calserviced.rc` / add init svc | verity + locked | no |
| Property-triggered init action | cald-only props | no |

## Unverified
- Per-rule CIL claims for Y175 — Y181 policy only; a locked Y175 user shell cannot pull Y175 sepolicy — needs: Y175 `vendor_sepolicy.cil`.
- 2026-10-30 Y175 UID-1000/system_app `Permission denied` probing `/mnt/vendor/calibration` + overrides — needs: retained capture (the `/tmp/radio_audit/*` set is absent across all roots).
- `gm.permission.READ_DIAGNOSTIC_CALIBRATION_DATA` = `normal` (and the WRITE=`dangerous` value) — needs: on-disk manifest/dumpsys; the cited `permissions_full.txt` is not on disk.
- Updater caller boundary: whether a call to the normal install IPC can register arbitrary shell-supplied files into the protected destination, via DevCaloverrideInstaller. This needs a trace owned by `../../platform/ota_update_stack.md`.

## Evidence files
- `evidence/enumeration/Y181/jun2026/pulled_files/vendor_sepolicy.cil`
- `evidence/enumeration/Y181/jun2026/raw/{processes,current_user,selinux_status,all_properties,fstab,mounts}.txt`
- `research/provenance/PROVENANCE_AUDIT_AUG2026.md` #36–38
