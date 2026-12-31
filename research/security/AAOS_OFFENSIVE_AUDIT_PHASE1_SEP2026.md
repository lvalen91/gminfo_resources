# AAOS App/Native Audit

**Device:** GM Info 3.7 (gminfo37), Y181 / Y177
**Method:** Static analysis of decompiled Y181 system APKs (`GMAuthTokenService`/`com.gm.authtoken`,
`DelayedWKSApp`, `GMSWUpdater`, `GMTCPS`, `ClusterService`, FSA service library) and native
binaries (`vhalgm`, `diagnosticsd`, `gm_protokey`), plus pulled SELinux policy.

Cross-references (owners): FSA parser bugs and wire format — `../../platform/fsa_protocol.md`;
diagnosticsd `:49156` worker-starvation DoS — `../../diagnostics/ethernet_uds_diagnosticsd.md`
and `DIAGNOSTICSD_UDS_WORKER_STARVATION_DOS_AUG2026.md`; OTA/install signature chain —
`../../platform/ota_update_stack.md`.

## SELinux service_manager find grants (verified)

Source: `evidence/enumeration/Y177/pulled_files/product_sepolicy.cil`

| Grant | Line |
|---|---|
| `(allow untrusted_app gm_authToken_service (service_manager (find)))` | 586 |
| `(allow untrusted_app_all gm_authToken_service (service_manager (find)))` | 583 |
| `(allow platform_app gm_domain_service (service_manager (find)))` | 850 |
| `(allow priv_app gm_domain_service (service_manager (find)))` | 851 |
| `(allow carservice_app gm_domain_service (service_manager (find)))` | 852 |

`untrusted_app` can find `gm_authToken_service`. Only platform_app/priv_app/carservice_app, not
untrusted_app or shell, can find `gm_domain_service` (hosts UpdateService/Diagnostics/Delayed).
The Y177 pulled policy contains these grants. The Y181 pulls do not include a product partition
file (grep "authtoken" over Y181 pulls = 0 hits).

Reach matrix (product_sepolicy.cil): shell/adb have no `find` on `gm_domain_service` or
`gm_authToken_service` (0 grants). `untrusted_app` finds `gm_authToken_service` (:586) and
`gm_domain_service_nav` (:855). `priv_app`/`platform_app` find `gm_domain_service` (:851/:850)
and `gm_authToken_service` (:1409/:1405). `system_app` has `add` only on
`gm_domain_service`[`_nav`] (:1425/:1426) but has `add find` on `gm_authToken_service` (:1454).

## NATIVE-1 — native parser memory-safety

Confirmed-clean (`/Volumes/Y181B_cleanroom/os/vendor/bin/diagnosticsd`, 426,824 B, sha256
03aace3b):
- Body-read length bound `≤ 0x3fffff` at vaddr 0x463d3 (`cmp r12d, 0x3fffff` after
  `gm::diag::eth::SockAdaptor.readHeader`) matches the fixed 4 MB receive buffer; no overflow. The
  body is read into a fixed per-adaptor member buffer (`[adaptor+0x28]`), not a per-request heap
  allocation or stack buffer.
- UDS response serialization (`gm::diag::eth::SockAdaptor::sendResponse`, vaddr 0x467b6) builds the
  outbound frame in a 0x20008-byte (128 KB) stack buffer. Three limits bound the buffer:
  - a `payload+9 > 0x20000` pre-check that rejects with `Payload size too large: %d` (vaddr 0x46815);
  - an `__memcpy_chk` with destlen `0x1fff7` (vaddr 0x4692b);
  - a stack canary.

  There is no overflow. This is the only ≥128 KB stack frame in the binary (single
  `sub rsp, 0x20008` prologue).
- UDS TransferData handler streams to file via `fwrite` with sequence + total-size checks.
- `libpal_security.so` `CommIPC::readMessage` is length-guarded: rejects when the declared IPC
  size exceeds the read buffer (logs "Read buffer size ... less than IPC message size") before
  any memcpy; the memcpy runs only on the size-fits branch (`libpal_security_decompiled.c`
  func 0x116e80; caller passes a 0x200 bound).

gm_protokey (`GM_research/.../vendor_binaries_real/gm_protokey_decompiled.c`): `FUN_00105050`
@0x105050 — first copy bounded (`__memcpy_chk(...,0xff)`, line 1601); second copy
`memcpy(..., param_2, iVar3)` (line 1604) has no bound. The single in-binary caller passes
fixed-length arguments, so the current call graph does not reach the overflow condition.

All three audited native GM binaries are x86-64 (not ARM): `diagnosticsd`, `gm_protokey`
(`/Volumes/Y181B_cleanroom/os/vendor/bin/`), and the VHAL service
(`/Volumes/Y181B_cleanroom/os/vendor/bin/hw/android.hardware.automotive.vehicle@2.0-service-gm`,
ELF x86-64, stripped).

## PRIVESC-1 — auth-token service permission model (static)

`IGMAuthService` host process `com.gm.authtoken`, uid system, live service name `gm_auth`
(service name `gm_auth` at product_service_contexts:65; package `com.gm.authtoken` with
`sharedUserId=android.uid.system` in the GMAuthTokenService.apk manifest).
Reachable by `untrusted_app` per the find-grant at product_sepolicy.cil:586.

## PRIVESC-5 — service reach / exported-component gating (verified subset)

- Service dumpsys indices drift between builds: `com.gm.server.wlanservice` index 70 on Y181
  vs 69 on Y175 (`evidence/enumeration/Y181/raw/service_list.txt:72`;
  `Y175/raw/service_list.txt:71`) — fixed numeric indices are not portable across builds.
- GMTCPS exported-component gating (GMTCPS.apk manifest, aapt dump xmltree): `TcpsAcceptanceStatusService`
  is exported and `com.gm.tcps.permission.TCPS_STATUS` gates it, but that permission's declaration
  carries no `protectionLevel` (defaults to `normal`) — the APP-3 defect. `signatureOrSystem` (0x3)
  protects other exported components: `DemoActivity` (DEMO_MODE), `ViewTermsActivity`
  (launch_tcps_dialog). Source: `/Volumes/Y181B_cleanroom/os/system/priv-app/GMTCPS/GMTCPS.apk`.

## Unverified

Live Y175.5.2 bench PoC and runtime permission dumps are not on disk (`/tmp/radio_audit/*`
absent across all roots; `WEAK_PERM_POC_RESULTS.md`, `GM_BINDER_CALLER_CHECK_AUDIT.md`,
`permissions_full.txt` not located). The raw signed APKs for all four hosting apps ARE on disk
(`/Volumes/Y181B_cleanroom/os/system/{app,priv-app}/*`, manifests decodable via aapt/apktool),
and the `gm/authtoken` AIDL interface stubs (`IGMAuthService.java`, `IGMBOAgentService.java`)
are present in the `info3.jadx` tree. The obfuscated server-implementation decompile of `GMAuthTokenService.apk` (`a/f.java`, `a/o.java`)
is not on disk; the in-code-guard and gmBOAgent 'no check' claims below depend on these files.

- `gm.permission.authentication.{ID,CLIENT,USER}` protectionLevel = normal (auto-grant). This needs the shipped APK manifest or on-disk dumpsys package permissions.
- In-code guards in `com.gm.authtoken` `a/f.java` (`checkCallingOrSelfPermission` on authentication.* at lines 363/483/666/690; `invalidateAuthToken` line 561 unguarded SELECT; line 568 string-concatenated `authtokens` query / SQLi). This needs the decompiled `GMAuthTokenService.apk` sources.
- Live auto-grant / binder-reach / caller-gate-fail-open on Y175.5.2 and Y181.3.2; token return gated only by account presence. This needs the Y175 PoC capture set.
- GM `com.gm.vehicle.permission.READ_*` family and `ACCESS_VEHICLE_DATA_SERVICE`, `keystore.READ`, `TCPS_STATUS` at protectionLevel normal; READ_VIN / READ_VEHICLE_INTERNAL_INFORMATION / `*_DRIVING_BEHAVIOR` / WRITE_DIAGNOSTIC_CALIBRATION_DATA at dangerous; WRITE_* at signature|privileged. This needs on-disk permissions enumeration (captures absent).
- `NavigationClusterService` (`DelayedWKSApp` AndroidManifest.xml:284-291) exported=true, no permission, `startService()` with forged `DisplayInfo` Parcelable; `mControllingAppPkg` string compare only. This needs decompiled Y181 DelayedWKSApp sources.
- `UpdateService.install()` (case 11 / `UpdateServiceImplGB.java:434`) has no permission check; INSTALLRUNNER signature chain (`UpdatePackage.verify()` X.509 vs `/system/etc/security/production/signingCA.cer`; containerType 2 `DevCaloverrideInstaller` zero-check reachable only via `USBUpdateSource` USB mount). The containerType-2/DevCaloverride structure is confirmed (USBUpdateSource `case 2` → `Package.parseCaloverride`; `DevCaloverrideInstaller`) and a `ro.build.type!="user"` dev-build flag exists (`USBNotifier.mDevelopmentBuild`), but the disk evidence does not show whether type-2 selection is build-type-gated, and no capture records the tested radio's live `ro.build.type`. This needs a Y175 USBNotifier decompile and a live build-type capture.
- `UpdaterAppService` (`GMSWUpdater.apk`) is exported, with an `extra_packagedetails` Parcelable UI-state injection; `GMSWUpdater` SELinux service label. This needs the decompiled APK and the label.
- `TcpsAcceptanceStatusService` (GMTCPS) is gated by `com.gm.tcps.permission.TCPS_STATUS`, which defaults to normal. This needs the decompiled APK and manifest.
- `DeviceInformationService` is exported; `onBind` returns null (restart-only). This needs the decompiled APK and manifest.
- vhalgm has a ~2-byte OOB read in the multi-record frame loop (`onIpcData`→`fcn.0x87750`, ~0x877a0). The VHAL binary IS on disk (`/Volumes/Y181B_cleanroom/os/vendor/bin/hw/android.hardware.automotive.vehicle@2.0-service-gm`, x86-64, stripped) but has no symbols or decompile for these offsets. This needs RE of the stripped binary.
- FSA AE-2 UDP discovery-listener AIOOBE crash and AE-3 `sender=null` unauthenticated cluster injection (opType 641/674). This needs a live UDP PoC; `../../platform/fsa_protocol.md` owns the mechanism.
- Systemic GM-binder caller-check gaps (~29 services; Tier A gmBOAgent/IGMAuthService; Tier B RDMSADBHandler/VehicleCompanionAppService/CarPlayServiceBinder/UpdateService etc.). gmBOAgent is a real service labeled `gm_authToken_service` (product_service_contexts:66); the per-method 'no check' (`a/o.java:48-83`) and the Tier B / clean-list bodies are not on Y181 disk. This needs the `GMAuthTokenService.apk` decompile and the binder-audit capture.
