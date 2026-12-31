# OTA / SWU Update Stack

**Device:** GM Info 3.7 (gminfo37), Y181 `W231E-Y181.3.2-SIHM22B-499.3`
**Access:** ADB shell uid=2000 (`service call` Binder probing) + Y181 firmware package analysis.

Scope: the Android-side software-update stack. This covers the `UpdateService` Binder interface reachable from an unprivileged shell. It also covers the SWU state machine, the Y181 delivery-package format and signing, the OTA engine, and the USB install path. Cross-version firmware diff (Y175/Y177/Y181), VIP_APP file IDs and build IDs: [`platform/firmware_versions.md`](firmware_versions.md). Signing/SELinux gate context: [`platform/security.md`](security.md).

---

<a name="y181b-recovery-export-evidence-2026-11-12"></a>
## Y181B recovery export evidence

Source: both [recovery USB archives](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#02-y181b-recovery-usb-capture-verified-2026-11-12); their `update/` trees are byte-identical. Runtime-capture evidence (exported `UpdateDB`, gmlogger system log, `recovery/` logs).

`UpdateDB`:
- 15 `UpdateResults` rows, 0 `Packages` rows, `ReflashCounter=11`.
- `ProgrammingStatus`: manifest `86405527`, version `SIHM22B-00499.03`, Status=1, Percentage=99, ErrorCode=0.
- `InstallDate` span 2025-05-10 (manifest `85759595`, `SIHM22B-00383.01`) → 2026-09-28.
- Manifest `86405527` (`SIHM22B-00499.03`) appears twice: id 24 InstallDate 2026-08-25 15:09 UTC; id 29 InstallDate 2026-09-29 01:34 UTC (= 2026-09-28 17:34 local, UTC-8).
- Two OTA-campaign rows (`GM Update N25-250552`, `Important Update GM 661.10`) dated 2026-09-28 (14:52, 16:22 UTC).
- `LastCheckUpdateTime` = 2026-11-07 23:09 UTC. `slot_switched` = `N` in both exports.
- Module inventory: 18 modules (`moduleinfo`, see [`firmware_versions.md`](firmware_versions.md#y181b-runtimeexport-identity-2026-11-12)).

gmlogger system log (`UpdateService-PersistStore`): `ProgrammingStatus` write 2026-09-28 17:25:28 local; `ReflashCounter` 10→11 at the same second; active Android slot 1→0 across the recovery install 17:27–17:33.

These are persisted records, not a fresh-install result or an active-package query. Retained manifests and signature metadata do not form a complete restorable firmware image.

Recovery wipe reasons, `recovery/last_log` series (counter 47→55):

| # | `recovery/command` args |
|---|---|
| 47, 48 | `--wipe_data --reason=bcm_replacement` |
| 49 | `--wipe_data --reason=com.gm.domain.server.delayed,2026-11-07T12:45:35Z` (recovery RTC reads Sat Nov 7 2026 21:45; not reconciled with the 12:45Z reason stamp) |
| 50 | `--wipe_data --reason=MasterClearConfirm,2026-11-10T15:54:27Z` (recovery logs `unrecognized option` for the comma-suffixed reason; wipe outcome not traced here) |
| 51–53 | none |
| 54, 55 | `--show_return_to_dealer` |

Recovery RTC reads 2010/2011 outside entry 49; only the reason strings carry dates.

`recovery/boot_cycle_counter` file byte: `0x37` (ASCII `7`) export 1, `0x38` (ASCII `8`) export 2. In-log "Boot cycle counter": 54 (export 1), 55 (export 2). The 47-unit gap between the file byte and the in-log counter is unexplained (see Unverified).

Multi-reboot update sequence, first archive `update_cache/recovery/last_log.10/.9/.8`:
1. `.10` L97–102: production certificate selected, `Security Check Passed.`, build/manifest version comparison. `version check disabled` at L113 is a software version comparison, not disabled signing or disabled GHS/AVB anti-rollback.
2. `.10` L114–167: Android boot/vbmeta/acpio/bootloader writes; VIP bootloader update request. `PAL_SWU_ERROR_VIP_BOOT_REQUIRED` followed by `script is pending for VIP reset` and an IOC/SoC boot-target request (reset checkpoint within a retained successful sequence).
3. `.9` L383–396: SoC boot update succeeds, Android next slot 0, `slot_switched` written `Y`, reboot requested.
4. `.8` L403–442: SXM serial-read errors, then module-28 success, `Update complete`, calibration-service install success.

`recovery/last_redbend_log`: dealer-package `UpdateDummy` on `vbmeta_a`, partition opened **for reading**, completion Error 0; `Security: none` describes the Redbend agent configuration. See [dealer wipe package analysis](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#421-dealer-data-wipe-package-and-formatter-verified-2026-11-12).

## UpdateService Binder Interface

Service `com.gm.server.update.UpdateService`, impl `UpdateServiceImplGB.java`, extends `IUpdateService.Stub`. No permission check on most read methods — probeable from uid=2000 via `service call`. Transaction id to method mapping from `IUpdateService.java` `TRANSACTION_*` constants (`info3.jar`, identical sha256 to `Y181B:os/system/framework/info3.jar`). The Return/Notes column holds the values returned by a `service call` enumeration of the live radio from uid=2000 (bench observation). No separate per-call capture file is retained.

| Tx# | Method | Return / Notes |
|-----|--------|----------------|
| 1 | `getAllPackages()` | Empty List |
| 2 | `getActivePackage()` | null |
| 3 | `getUpdateHistory()` | List of UpdateResult — full install log with paths |
| 4 | `registerListener(IUpdateListener)` | — |
| 5 | `unregisterListener(IUpdateListener)` | — |
| 6 | `checkUpdate()` | CheckUpdateResult `{available=1, state=1, version=414}` |
| 7 | `download(PackageDetails)` | NPE (needs Parcelable) |
| 8 | `resume(PackageDetails)` | — |
| 9 | `pause(PackageDetails)` | — |
| 10 | `initialInstall(PackageDetails)` | initial-install trigger |
| 11 | `install(PackageDetails)` | install trigger |
| 12 | `cancelInstall(PackageDetails)` | — |
| 13 | `decline(PackageDetails)` | — |
| 14 | `remind(PackageDetails)` | — |
| 15 | `startMADAI(PackageDetails)` | — |
| 16 | `schedule(int, PackageDetails)` | — |
| 17 | `getLastScheduleClockTime()` | null |
| 18 | `isNetworkAvailable()` | false |
| 21 | — | timestamp/state data |
| 23 | — | update preferences Bundle (below) |
| 24 | — | UpdateStatusData: firmware=SIHM22B-00499.03, Status=1 (COMPLETE), 99%, ProgrammingType=15 |
| 25 | — | PartNumbers `85056831.AA`, `85738845.AB` |
| 26 | — | `0.AA` (calibration) |
| 27 | — | bool true |
| 28 | `getModuleVersion(int)` | "" |
| 30 | `getReflashAttempts()` | 9 (June 2026 read; the `/cache` export has `ReflashCounter=11`, 10→11 on 2026-09-28) |

`install()` (Tx11) deserializes a `PackageDetails` Parcelable with no permission gate, then NPEs in the internal install manager. The path is reached, but no caller-permission check guards it.

Static analysis (installed `DelayedWKSApp.apk`, decompiled; 13 decompile errors — scope limited to inspected classes):
- `USBNotifier` considers `.calovride` files only when `ro.build.type != user`. The live radio reports `user`. It sends container type 2 only on that development-build branch.
- `UpdatePackage` type 2 returns `true` from `verify()` without the normal manifest checks. The production USB path does not select it.
- `PersistStore.loadPackages()` reconstructs package records from its SQLite DB. `UpdateSource.init()` loads them into memory.
- `InstallRunner.install()` calls `populateInstallers(..., false)`, adding a verifier for manifest packages. The package verifier checks signature, manifest, license (when required), and module parts.
- UID 1000 `system_app` shell: `test -w` succeeded for `/update_cache/update`, and failed for `/update_cache/calibrations` (symlink to the calibration-override directory). A temporary file was created and removed in `/update_cache/update` (write access confirmed). `UpdateDB` passed `test -w`, not modified. These establish access checks, not a successful write past package verification.
- Standalone harness: the installed app's `Signature.verify(false)` passed the original Y175 signing certificate and failed a replacement self-signed certificate with `Err_PublicSigningCert`. The manifest verifier rejected even the original control, because its native `IECUUpdate` lookup was denied to `system_app`. The modified-manifest result is inconclusive.

Install-path reachability and verification chain:
- `install()` (Tx11) is reachable only from `priv_app`/`platform_app`/`carservice_app` (SELinux `gm_domain_service` `find` grant). It is not reachable from `untrusted_app`/shell.
- `retrievePackageFromMessage()` accepts only `msg.obj instanceof Package` (never true for a raw IPC-supplied `PackageDetails`). The state machine falls back to its internally-tracked downloaded `Package`. `InstallRunner.install(pkg)` uses that internal object, not the caller's argument. The effect of exploiting the missing permission check is a forced/premature triggering of an already-staged update. It does not substitute attacker content.
- containerType 0 (normal manifest): `InstallRunner.populateInstallers()` (`InstallRunner.java:577-578`, gated `if (!verified)`) runs a `Verifier` before `RecoveryModeInstaller`; its only caller on the `install()` path (`InstallRunner.java:672-676`) hardcodes `verified=false`. `Verifier.run()` → `UpdatePackage.verify()` (`UpdatePackage.java:179-217`): extracts embedded signing cert, loads trust anchor `/system/etc/security/production/signingCA.cer` (or `development/signingCA.cer` only if the manifest claims `isDevelopmentSecurity()=true`), `untrusted.verify(trusted.getPublicKey())` (`Signature.java:116-142`), `Manifest.verify()`, license/DRM, per-module `ModulePart.verify()`. `UpdatePackage.parse(path, type)` rejects `type != 0` (`UpdatePackage.java:250-251`). Second independent layer alongside the native `gm_update_engine` RSA-2048 whole-manifest check (below).
- containerType 2 (`CONTAINER_TYPE_DEV_CALIBRATION_OVERRIDE`): `UpdatePackage.verify()` returns `true` unconditionally (`UpdatePackage.java:214-215`); `populateInstallers()` adds only Delay + `DevCaloverrideInstaller` (`InstallRunner.java:593-596`). `DevCaloverrideInstaller.copy()` copies `getDevCaloverrides()` files into `/update_cache/calibrations` with no signature/hash check, then reboots to recovery. Factory `UpdatePackage.parseCaloverride` (`UpdatePackage.java:310-329`, validates only `File.exists()`) at `USBUpdateSource$1.onUSBMounted` (`USBUpdateSource.java:58`) — reached by physical USB-media mount, not `IUpdateService.install()` or any traced IPC method.
- This trace did not evaluate downgrade/rollback (PNVersionVerifier compares against the manifest's declared expected versions, under the same signature chain). Ranked write-up: [`../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`](../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md).

Network-adjacent path: FSA `RemoteReflash` (port 9012, serviceId 1025) has Android as a **client** dialing `.102` (telematics), not a server. Inbound events dispatch to `IRemoteReflashServiceEvents`, which is unsubscribed system-wide (checked across 6 decompiled apps incl. `CriticalWKSApp`/`GMTCPS`). `.102` is pinned by static IP config with no TLS pinning. L2/L3 spoofing of `.102` to feed a subscribed listener on another build/config is a bench-open item. See [`../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md`](../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md#where-the-facts-live-now-pointers-only).

<a name="current-y175-development-calibration-import-route-2026-11-15"></a>
### Development calibration import route (Y175)

A privileged file mover exists. A working production-shell invocation is not established. Class analysis used the cleanroom `DelayedWKSApp`. Two build-scoped copies (both file-read verified): `/Volumes/Y175_cleanroom/os/system/priv-app/DelayedWKSApp/DelayedWKSApp.apk` = SHA-256 `5916ad9f7d40d2683e4dac49b7cc5086104dd27042c7fc32716fc3094288e241`; `/Volumes/Y181B_cleanroom/os/system/priv-app/DelayedWKSApp/DelayedWKSApp.apk` = SHA-256 `8a4fd60db9d0cb7e7cd0037d2f4059cb78bf3d0d8b9577833728430f3e78cfb9`. A mounted artifact cannot re-derive the byte-match of the `5916ad9f` cleanroom hash to the live radio's installed APK (see Unverified). Current classes confirm the non-user discovery gate.

| Stage | Implementation | Gate / evidence limit |
|---|---|---|
| Mount notification | `USBNotifier` registers VOLUME_STATE_CHANGED and calls `IECUUpdate.onUsbMounted(origPath,path)`. | Native call precedes the Java gate; copies USB metadata/override files to update staging, not the calibration watch directory. |
| Calibration discovery | `mDevelopmentBuild = !"user".equals(ro.build.type)`; `.calovride` discovery attempted only on the development branch when no normal manifest is found. | Radio reports `user`; production discovery does not select type 2. |
| Package registration | `USBUpdateSource` calls `Package.parseCaloverride(files,2)`, inserts an accepted package into its campaign map, sends message 206 if vehicle-off policy permits. | A registered package is required; arbitrary caller `PackageDetails` are not proven to create one. |
| Type 2 handling | `parseCaloverride` collects existing files; type 2 verification returns true; install gets Delay + `DevCaloverrideInstaller`. | Routine does not authenticate XML; not an externally reachable bypass. |
| Protected placement | `DevCaloverrideInstaller` requires `/update_cache/calibrations`, copies listed files via `UpdateFiles.copyFileToDir`. | Updater path, not shell filesystem permission. |
| Activation | After copy calls `reboot2recovery(false,10)`. | Recovery-mediated persistent import, not an immediate runtime theme switch. |

APK manifest shared UID `android.uid.system`. This does not grant the calling shell that identity. The build-type gate is in discovery, not the installer body. Registering a type 2 package by another route is unestablished. VOLUME_STATE_CHANGED is a protected framework broadcast. Shell-spoofing it is not an established import method.

Native mount handling (current Y175 `gm_update_engine`, SHA-256 `0f47923bf545394b9f1cf1d229061158af2c20c4038aa33e8c77e76ef6181f73`):
- `ECUUpdate.onUsbMounted` (`0x55670`) → DaemonState vtable+`0x70` → `copyCoreFile` (`0x778D0`): copies `.mnf`, `.smd`, `.lic`, `gm_usb_auto_install`, `gm_usb_ignore_battery`, `.calovride` from `/mnt/media_rw/<FS_UUID>` into UPDATESTAGING `/update_cache/update/<FS_UUID>`. Destination is distinct from `/update_cache/calibrations`.
- `ECUUpdate.copyFile` (`0x561C0`) → vtable+`0x80` → `DaemonState.copyFile` (`0x75870`): raw `rb`/`wb` file copier. Service lookup was denied from UID1000 `system_app` and from UID2000 shell (SELinux). An alternative authorized client is unproven.
- `searchCopyFile` (`0x760a0`, binary-relative): for `.`-prefixed patterns requires extension position == 8 (`cmp rax,8` @ `0x76acd`), that is, an 8-character basename. Ghidra default import base `0x100000`. There is no numeric-only requirement: `a11probe.mnf` (alphanumeric) was accepted.

Live USB tests (user-observed, FAT32 public volume, AAOS user 10): shell direct paths under `/mnt/media_rw` and `/mnt/user/10` returned `Permission denied`. MediaStore `content insert/write/read` against `content://media/<USB_VOLUME>/file` with `--user 10` succeeded. A 37-byte probe read back byte-exact and was deleted. `a11_gmbrand_gmc_single.calovride`, 308 bytes, had a byte-exact readback, with SHA-256 `5485498bcc4fdf849b3c81b57b58d66a657e84c5930cfe2bb6851e30da58befd`. The `sm unmount`/`sm mount` cycle succeeded, with logcat `UpdateService-USBNotifier: onUsbMounted: 0` and a manifest search. No calibration-discovery/type 2 event occurred. The build type was `user`.

| Live USB input | Observed result |
|---|---|
| Long descriptive `.mnf` marker | Byte-exact USB readback and mount callback 0, no manifest discovery. |
| `a11probe.mnf` (non-installable text marker) | Native staging confirmed by Java finding `/update_cache/update/<USB_UUID>/a11probe.mnf`; `USBUpdateSource` received container_type 0; manifest parser threw `EOFException`, returned null; no package registered. |
| Same 308-byte XML renamed `a11brand.calovride` | Byte-exact USB readback; meets the native filename selector; no type 2 discovery/install event on this `user` build; protected XML staging unverified. |
| `gm_usb_auto_install` + valid-basename XML, no manifest | Callback 0; Binder package list empty, active package null. |

Shell access boundary: read-only Binder Tx 1/2 succeeded as UID2000 (empty package list / null active package). The standalone HIDL lookup for `IECUUpdate/default` failed with `java.util.NoSuchElementException: null`. The live AVC `{ find }` was denied from `u:r:shell:s0` to `gm_update_engine_hwservice`, `permissive=0`. Direct shell `ls`/`sha256sum` of the protected staged XML returned `Permission denied`.

External references (2023 calibration-command gist `NativeDevlopment/fb3683c9…`, GM USB programming guidance p.10, patent US9495812B2) do not document unsigned single-value import. They also do not solve production UID2000 placement.

### Update Preferences Bundle (Tx 23)

Seven keys in `PersistStore.Key.PREFERENCES`:

| Key | Live value | Notes |
|-----|-----------|-------|
| RecoveryDebug | null | Debug-only |
| IgnoreNetwork | null | — |
| DownloadInBackground | "false" | Set |
| TestDiagnostic | null | — |
| WiFiPreferred | "false" | Set |
| IgnoreBattery | null | — |
| AllowDevSignedVIP | null | Development-signing preference for VIP firmware modules |

`DelayedWKSApp.apk` (`classes2.dex`) `ModulePart.verify()` checks module signature and digest first. Its VIP-specific decision covers module IDs 1 (VIP_APP) and 71 (VIP_BOOT), and derives debug-build status from Android build properties. No calibration or VIP/XCP decision authorizing an untrusted AAOS OS image was traced. The native package verifier has separate production and development CA paths. The Y181B system and recovery trees both ship the production CA, and neither contains the development CA at the expected path. Recovery also ships `releasekey_secure_boot.x509.pem` in its OTA trust store. A successful install of a developer-signed AAOS image on production Y181B is unverified. [Boot verification](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md).

### On-device signing and OS update verification (Y181B)

| Binary / component | Direct static evidence | Scope |
|---|---|---|
| AAOS `/system/bin/odsign` | `main` calls `computeDigests`, `persistDigests`; contains `KeystoreKey::sign`, a signing-failure branch in `persistDigests`, output paths `/data/misc/odsign/odsign.info` and `odsign.info.signature`. | Signs the digest record for locally compiled Android Runtime artifacts. [AOSP on-device signing](https://source.android.com/docs/security/features/verifiedboot/on-device-signing-architecture) |
| AAOS `/vendor/bin/hw/gm_update_engine` | Ghidra + ELF disassembly resolve `SignatureVerifier::init/update/finalize` to `EVP_DigestVerifyInit/Update/Final`; the final call takes the supplied signature. | Verifies the update signature. |
| Recovery `/system/bin/recovery` | `sec_CheckSecurity → sig_VerifySignature → check_file_rsa → EVP_DigestVerifyFinal`; also `pkey_rsa_sign → RSA_sign`, `pkey_ec_sign → ECDSA_sign`. | The recovered update call chain verifies; the signing primitives alone establish no update-signing caller. |
| GHS HostOS, release 85098662 | `.tee_keymaster.text` references distinct RSA sign/verify input-length errors from `rsa_operation.cpp`; `.vmm1` boot monitor reports Android signature-verification failure. The analyzed ELF matches the ELF embedded in the Y175B GHS system partition byte for byte. | RSA signing support in the hosted Keymaster service; signature verification in the boot monitor. |

Signing-key access: in stock `odsign`, `KeystoreKey::initialize()` → `getOrCreateKey()` → `verifyExistingKey()`/`createKey()`. `KeystoreKey::sign()` starts a Keystore signing operation and obtains the signature from finish. This is access to the device ART signing key through Keystore. Recovery's update verifier calls `X509_get_pubkey()`. The traced update path supplies a public key. No inspected call chain produces a GM release signature for an update, partition image, or vbmeta. No signing operation was exercised on hardware.

### Key and signature container inventory

Two distinct PKCS#8 RSA private keys exist in mounted Y181B AAOS files (the DER parser accepted each without a password; neither has a `.pk8` filename). Each key's SubjectPublicKeyInfo matched exactly one of 218 distinct X.509 certificates. Both matching certificates have issuer DN `O=Google Automotive Link,L=Mountain View,ST=California,C=US`, and neither is self-issued. No caller or signing purpose is established. Six additional PKCS#8 candidates parsed as X25519 (key agreement). Only two RSA identities were found.

| Delivery | PKCS#8 RSA | PKCS#8 X25519 | Distinct PKCS#7 SignedData encodings |
|---|---:|---:|---:|
| Y175 | 2 | 2 | 336 |
| Y177 | 2 | 2 | 340 |
| Y181 / Y181B (identical OS payloads) | 2 | 4 | 344 |
| Dealer data wipe | 0 | 0 | 0 |
| Distinct across deliveries | 2 | 6 | 448 |

Artifacts signed by either Google Automotive Link key (offline checks, no match):

| Artifact | Comparison |
|---|---|
| 338 APK signing blocks | v2/v3 signer public keys matched to leaf certificates; neither target key appeared. |
| 338 CMS signer records | Each signer resolved by issuer+serial; neither target key appeared. |
| 218 distinct X.509 certificates | Neither RSA key verified any of the 166 RSA certificate signatures; the other 52 use other algorithms. |
| Y181B USB delivery `86405528.smd` | 16 RSA signatures (manifest + 15 parts) verified with the package certificate; none with either target key. |
| Cleanroom `provenance/vbmeta.img` | Embedded AVB signing-key modulus differed from both target keys. |

Firmware-delivery signature comparison (offline openssl over the `.smd` digests): Y175, Y177, Y181, Y181B, and the dealer data-wipe delivery each carry one signed manifest digest. Each also carries 15 signed part digests. All 80 RSA signatures verified with the same certificate, subject CN `GM Code Signature Server`, issuer CN `GPD`. Neither Google Automotive Link key verified any.

| Delivery | GM signature file | GM signatures verified | Google Automotive Link matches |
|---|---|---:|---:|
| Y175 | `85759597.smd` | 16/16 | 0 |
| Y177 | `86283149.smd` | 16/16 | 0 |
| Y181 | `86331665.smd` | 16/16 | 0 |
| Y181B | `86405528.smd` | 16/16 | 0 |
| Dealer data wipe | `85874102.smd` | 16/16 | 0 |

Y181 stores product part `86331636` unpacked. The Y181B ZIP matches the Y181 signed digest, and its decompressed payload matches the loose Y181 file byte for byte. Cleanroom trees yielded 330 APK signing blocks plus 330 CMS signer records on Y175, 334 each on Y177, and 338 each on Y181B. Neither target key appeared as a signer, certificate-signer, or vbmeta key. Both target subject certificates appear in all three trees. Against each production package CA, OpenSSL returned `error 20 ... unable to get local issuer certificate` for both leaf certificates (time checks disabled). The GM package certificate passed, and its public key verified each release's signed manifest bytes. Neither Google Automotive Link public key matched the sole certificate in any of the six OTA stores. This is only an offline trust-store comparison; runtime protocol-message signing by either key is not established.

| Format | Finding |
|---|---|
| PKCS#7/CMS SignedData | 338 occurrences, 331 distinct encodings; incl. 337 archive members named `.RSA` and `vendor/firmware/regulatory.db.p7s` (detached SignedData). |
| X.509 | 206 standalone DER/PEM certificate occurrences, 169 distinct (CMS-carried certs excluded). |
| Android signing formats | 338 APK signing blocks, 3 AVB public-key files. |
| Other keystores | 2 archive members had BKS-compatible headers (contents not verified). |

Scan scope: 6,135 cleanroom files, 5 Y175B GHS partition images, the extracted HostOS ELF; 162,755 archive members across 585 ZIP containers, 28 gzip/XZ streams expanded. No literal `.p7b`/`.pk8`/`.p12`/`.pfx` filename appeared.

### IInstallRecovery (`gm.IRS.IIRS`) — not in service manager

Passed as a direct Binder reference inside UpdateService; not registered, so not reachable via `service call`.

| Tx# | Method |
|-----|--------|
| 1 | `setNewManifestAvailable(String fileName)` — direct bootloader/kernel/recovery programming path |
| 2 | `getRecoveryImagePartNumber(StringBuffer)` |
| 3 | `getKernelImagePartNumber(StringBuffer)` |
| 4 | `getABLPartNumber(StringBuffer)` |
| 5 | `getABLVersion(StringBuffer)` |

### Update History (Tx 3, live)

- USB install from `/mnt/media_rw/4FE0-161D/85759595.mnf` → `SIHM22B-00383.01` (filename `85759595.mnf` confirmed in `evidence/enumeration/Y181/apr2026/raw/gm_update_service.txt:33` and the `/cache` `UpdateDB`).
- OTA cache installs of SIHM22B-00499.02, .03, SIHM22B-00526.
  - SIHM22B-00526 = `85874101.mnf`. Its embedded Edify script contains `format("f2fs","EMMC","/dev/block/vda26","0","/data")`. `UpdateResults` rows 8 and 14 show Result=0 for this manifest (both dated 2025, payloads absent from the cached export). Whether the script ran on this unit is not provable from the cached data.
- OTA `GM Update N25-250552` (campaignId `pV7JR1D0EfCc7u7uCvix7Qcmp`) → Result=5. The only `UpdateResults.Result` value named in any log is `0` = `RESULT_SUCCESS`; values 1, 2, 5 have no defining string in the capture (see Unverified).
- Latest: SIHM22B-00499.03 from `/update_cache/update/` → Result=0 (SUCCESS).

USB programming config: `mUSBProgrammingEnabled=true`, `mSigningCertificateIssuer=CN=GPD, OU=GMNA GPD PRODUCTION, O=GENERAL MOTORS LLC`, `mMaxOperationalProgFileSize=5000`, `mBackOfficeServerEnabled=true`.

---

## SWU State Machine

```
mIdleState → mDownloadAvailableState → mUpdateAvailableState → mSecureUnlockState
→ mProgrammingState → mPostProgrammingState → mUpdateCompleteState
```
Current device state: IdleState. `SecureUnlock` = a UDS SecurityAccess seed-key challenge before ECU programming — see [MEC/ADB evidence](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#237-mec-adb-certificate-authentication-root-and-registration) and [`diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md).

---

## OTA Engine

`data_wipe/85142410.bin` is a 589-byte binary record table (magic `UT`), not an OTA-utility ELF. `gmext.*` symbols do not exist in the Y181 partitions (raw scan: SYSTEM 3.2 GB, PRODUCT 2.7 GB, VENDOR 467 MB). `gmext.*` exists only as Edify updater-script commands inside the package manifest. The recovery updater interprets these commands.

```
GMSWUpdater.apk (UI) + gm.update.* SDK (in APK dex)
  → HIDL: vendor.gm.swupdate@1.0.so
  → libpal_swupdate_ecu.so / libpal_swupdate_hostos.so
  → /vendor/bin/hw/gm_update_engine   (GM fork of AOSP A/B update_engine)
  → Integrity check: IECUInformation::verifyFCID() + libswupdate_fcid.so
```
(Update libraries also listed in [`ethernet_networking.md`](ethernet_networking.md).) SELinux domain `gm_update_engine` carries `dontaudit gm_update_engine gsi_metadata_file` in `vendor_sepolicy.cil`. `dontaudit` suppresses audit logging only; it does not deny. It targets the OTA engine, not the DSU path. GSI/DSU is disabled by removal of `com.android.dynsystem` plus locked verified boot. See [`platform/boot_chain.md`](boot_chain.md#gsidsu-status).

### GMSWUpdater.apk

`/system/app/GMSWUpdaterSrc/GMSWUpdater.apk` (46 MB, 2,047 decompiled Java files). UI shell — no signing verification, manifest parsing, or binary execution. `UpdaterAppService` listens for `gm.update.action.CHECK_UPDATE_RESULT` and fires on USB insert; `SDKManager.onReqUsbUpdate()` is an empty stub. Debug-only Decline buttons gate on `Build.TAGS == "test-keys"`. The `gm.update.*` SDK is in the APK dex (`UpdateManager`, `PackageDetails`, `Calibrations`, `phone/PhoneManager`, `vdata/GMLANProxy`, etc.).

---

## Y181 Delivery Package Format & Signing

Package: Y181 GAS Full Package, Part# 86334732, EWO G3D7G, MY2022, `DEV_REL`.

`delivery_manifest.csv` flags (from off-repo archived Y181 GAS delivery package `86334732`, not in-repo; cf. `ota_programming_roles.md`): `Release Type=DEV_REL`, `Bypass P/N & Module ID Check=TRUE`, `CVN=EMPTY`, Fill/Pad byte `0xFF`.

Signing tiers:

| Modules | Sign Type | Implication |
|---------|-----------|-------------|
| VIP_APP [1], SOC_HOSTOS [21], SOC_SYSTEM [22], SOC_VENDOR [26] | TSS | Requires GM GPD Production CA private key |
| all others (bootloaders, ACPIo, vbmeta, product, ETH_SWITCH, SXM, GPS, TUNER) | NONE | No TSS signing in package |

NONE-signed bootloaders: `SOC_ABL [72]` (Intel Automotive Bootloader), `VIP_BOOT [71]` (VIP Renesas RH850 bootloader; per the routing table in `research/README.md`), `SOC_BOOT [23]` (Android boot), and `SOC_VBMETA [56]`. The package-level manifest (`86331663.mnf`, module 92) and signature (module 93) are not TSS-signed. New modules versus dumpsys: Module 29 GPS (85121980.AB), Module 51 Digital Tuner (85155539.AB).

### Manifest file (`86331663.mnf`, module 92) — binary container, 3 sections

Verified contents (py parse of `86331663.mnf`): `getprop("ro.product.device")=="gminfo37"`, target `SIHM22B-00499.03`, FCID `0x54f3`, `W231E-Y181.3.2`.

1. Hash table: per-module `module-ID + part-number (ASCII) + 32-byte SHA-256`.
2. Edify updater-script (Android recovery dialect + GM extensions): `gmext.write_emmc_image`, `gmext.extract_logical_partition`, `gmext.update_ecu`, `gmext.switch_slot`, `gmext.update_dynamic_partition_config`.
3. JSON block: dynamic-partition group config (`group_sys`: system 3228360704, vendor 466915328, product 2700648448).

### Signature file (`86331665.smd`, module 93) — PEM-style ASCII-armored bundle

Byte-confirmed structure (py parse of `86331665.smd`):
- X.509 cert: Subject `CN=GM Code Signature Server, OU=GM NA INFOTAINMENT, O=GM`; Issuer `CN=GPD, OU=GMNA GPD PRODUCTION, O=GENERAL MOTORS LLC`; RSA-2048, `sha256WithRSAEncryption`, EKU=Code Signing, validity 2014→2064.
- `-----BEGIN SHA256 MANIFEST-----`: base64 SHA-256 of the manifest.
- `-----BEGIN sha256WithRSAEncryption MANIFEST-----` sections: per-part RSA-SHA256 signatures (e.g. `-----END sha256WithRSAEncryption SW PN 85843750-----`).

PEM armor, certificate fields (subject/issuer/algorithm/EKU/validity above), and 16 signature blocks (1 manifest plus 15 parts) are byte-confirmed in `86331665.smd` (py parse). Full per-signature RSA cryptographic verification of these blocks appears in [Unverified](#unverified). The package-level signing cert (`CN=GPD, …`) gates what packages UpdateService accepts (the same GPD Production CA documented in `platform/security.md`).

Verified against the shipped `gm_update_engine` binary (`libpal_swupdate_ecu.so`, the `gmext.update_ecu` HAL, does no crypto, only part-info/IPC transport):
- `Sign Type: NONE` modules (e.g. `ETH_SWITCH`, module 52) are still bound by the root gate. The RSA-2048 signature covers the whole manifest, including the per-module SHA-256 hash table for every module regardless of Sign Type (`Hash verify manifest OK/Failed`, `DownloadOperationHashMismatch`/`ManifestSignatureMismatch` in `SignatureVerifier.cpp`/`Signature.cpp`). `TSS` adds an additional per-part RSA block. `NONE` modules lack it, but their hash is checked against the signed manifest before any write. `Bypass P/N & Module ID Check` relaxes part-number/module-ID matching only, not signature verification.
- The native cert-loader has a runtime branch that selects `production/signingCA.cer` or `development/signingCA.cer`. On a production image, `development/signingCA.cer` is absent (`fopen` → NULL → "Update CERT is required" → verify fails → install aborts). This fails closed; it is not hardcoded to one anchor.

### Rollback protection

GHS keeps its own rollback counter in the misc partition, independent of AVB's rollback index. A manifest's "version check disabled" flag affects only the write phase, not the GHS boot-time rollback check. No network-reachable surface documented here can influence this counter. The behavioral downgrade-test result (Y181→Y177 reject at boot, A/B fallback) appears in Unverified.

### FSA `ProgrammingMaster` (9011) is dead code

Cross-ref [`fsa_protocol.md`](fsa_protocol.md#p-programmingmaster-9011-is-dead-code): `ProgrammingMaster` (serviceId 1006, port 9011) is compiled into the CSM image but never instantiated. A live scan showed only 9002/9010/9016 listening. A later Y175 capture found the FSA stack idle with 9010 also absent (FSA listener state is capture-dependent). 9011 was absent in both. This is consistent with the Global-B demotion of infotainment to an HMI-only role in [`ota_programming_roles.md`](ota_programming_roles.md).

### `DisplaysCoordination` writes — documented, not live-fired

The IPC-hosted `DisplaysCoordination` write methods (`resetOilLife`, `setIPCLayout`, `postTPMS_Relearn`; see [`fsa_protocol.md`](fsa_protocol.md#displayscoordination-ipc-serviceid-2027-port-9020--vehicle-telemetry)) were not live-fired. The service is hosted on Visteon IPC `.106`, unreachable off-vehicle (SYN timeout, no RST).

---

<a name="y175-full-usb-update-bench-observation--2026-11-17"></a>
### Y175 full USB update bench observation

Follow-up to the [SXM CAN rejection](ota_programming_roles.md#sxm-stock-file-can-attempt--2026-11-17), using the normal full Y175 USB package (runtime capture + user-observed).

- 17 required package files (15 component files plus `85759595.mnf` plus `85759597.smd`) read back and SHA-256-matched to the local Y175 source, total 3,118,500,573 bytes (copy integrity only, not independent package authenticity).
- Pre-update: Y175.5.2/SIHM22B-383.1, active slot B, `boot_completed=1`. CAN F180/F181/F182 baselines: SXM 84999468/AC, VIP_APP 85759599/CJ, HostOS 85098662/BM. The T1 connection returned `[Errno 65] No route to host` despite an active VLAN interface and an ADB-visible diagnostic address. No T1/CAN SXM transfer was performed.
- USB insertion discovered manifest 85759595 and SXM module 28/part 84999468, with verification `STATUS_CODE_SUCCESS`. The park prompt showed service dump `VehicleParked=true`, `ShiftParked=true`, `RemoteReflashPowerReadiness=0.0`, condition check `STATUS_CODE_INSUFFICIENT_BATTERY`.
- A `gm_usb_ignore_battery` marker was created at the USB root through MediaStore insert/write. On remount, `mIgnoreBattery=true`, `isBatterySufficient ignorebat=true`, `checkCondition STATUS_CODE_SUCCESS`. The marker stays on the USB. Auto-install is not enabled.
- CAN 284/DLC6 `00 00 00 00 10 00` (repeating) gave `SystemPowerMode=RUN`, lifecycle `STATE_RUN`, `handlePowerModeMessage RUN available? true`, `PowerMode: 4 is valid`, `VehicleOffStateChanged=false`. The authenticated-power candidate sits in zero-based byte 4 bits 3-5, with validity bit 2 clear. Park stayed true. No 20D override was sent.
- Install (owner action): `startInstall ret=true`, ProgrammingType 15, manifest 85759595 / SIHM22B-00383.01, Status 3, Percentage 1, ErrorCode 0. Progress went through 15% (error=null) while `UpdateFile` verified component digests. UART reported `st=RemoteReflashProgrammingActive`.
- Normal-AAOS stage through 27%. `RecoveryModeInstaller` triggered `Reboot To Recovery`, selecting 85759595.mnf, version SIHM22B-00383.01. The package contains GHS. Pre-recovery active slot was 1/B. ADB disconnected during shutdown. Recovery progress bar (owner-observed, visual) 3/18/22%.
- UART: `evRemoteReflashProgrammingBegin`, `SystemState=RemoteVehicleProgramming(0x10)`, continued `RemoteReflashProgrammingActive`. CAN error frames accumulated to 445 across the reset interval, then stayed unchanged while RX continued (not classified as a programming failure).
- Completed: recovery UI 97%, reboot, AAOS update success. The recovery script scheduled VIP_BOOT 71/85056831, VIP_APP 1/85759599, HOSTOS 21/85098662, SXM 28/84999468 (these are scheduled operations, not per-module write-completion records).
- Off/door sequence (simulated): CAN 284 all-zero authenticated-Off, with captured 529 byte1 bit7 cleared, and 4DA byte7 bit0 toggled 0→1→0. UART reported `PowerModeOff`, `DriverDoorOpen`, `HmiInactive/Requesting Shutdown`, `DriverDoorClosed`, and later Sleep/Shutdown. RUN was restored after the 120 s interval. CAN 526 byte5 bit7 held for 11 s, giving `evResetRequestCSM`, `HmiInit`, `HMIReady`, `Run`. The owner confirmed the success screen and home screen.

Post-update read-only verification:

| Check | Result |
|---|---|
| Android build | Y175.5.2 / SIHM22B-383.1 |
| Active slot | A (from pre-update B) |
| sys.boot_completed | 1 |
| Stored update manifest/version | 85759595 / SIHM22B-00383.01 |
| Stored Status / Percentage / ErrorCode | 1 / 99 / 0 |
| ReflashCounter | 10 (no matching pre-update measurement for a delta) |
| F180/F181/F182 | Y175 identities unchanged, incl. SXM 84999468/AC |
| F0F0 | 14 calibration slots status 00 |
| F0F1 / F0F2 | 0000 / 0000 |

`cat /cache/recovery/last_log` returned `Permission denied`. This establishes a full USB update with CAN-supplied bench conditions and a B→A slot change, not a T1/CAN-only transfer or an SXM-only update. The unchanged SXM identity plus the scheduled `update_ecu` call do not distinguish rewriting its version from skipping an unchanged component. A per-module recovery completion/skip record is unavailable.

## USB Install Path & Flag Files

Normal-AAOS `gm_update_engine` searches for and copies these files from the USB package root:

| Flag file | Interpretation | Verification limit |
|---|---|---|
| `gm_usb_ignore_battery` | Suppress battery-level check | Y175 bench: marker discovery changed `mIgnoreBattery=true` and the condition result from INSUFFICIENT_BATTERY to SUCCESS; package signature checks still ran (see bench observation above). |
| `gm_usb_auto_install` | Install without confirmation | Discovery/copy established; the complete no-prompt decision path was not traced. |

The normal updater has observed a mounted USB package and `gm.update.action.CHECK_UPDATE_RESULT`. That alone does not establish automatic installation or acceptance of an unsigned package. Every manifest name in the `/cache` export, `UpdateDB`, and recovery logs is the plain 8-digit form (`86331663.mnf`, `86405527.mnf`, `85759595.mnf`). No digit-suffixed name (e.g. `863316635.mnf`) was found.

These normal-AAOS flags are separate from recovery's two encoded markers, its internal argument file, and fastbootd entry. [Recovery scanner, log capture and options](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#4-trigger-files-and-reboot-mechanisms). Package/module acceptance is a separate gate. Neither a USB flag nor the dealer package's `DummyPackage` field establishes a signature bypass.

### Dealer Data Wipe package

Package script, fingerprints, Red Bend/vbmeta limits, formatter disassembly and package-acceptance boundary: [consolidated source §4.2.1](../research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md#421-dealer-data-wipe-package-and-formatter-verified-2026-11-12).

---

## Cross-References

- [`platform/firmware_versions.md`](firmware_versions.md) — Y175/Y177/Y181 diff, VIP_APP IDs, build fingerprints, firmware module inventory
- [`platform/security.md`](security.md) — signing chain, ProtoKey, MEC/EEPROM, GSI blocker, SELinux domains
- [`diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md) — UDS SecurityAccess (SecureUnlock) channel
- [`research/security/SHELL_ACCESS_ESCALATION_Jun2026.md`](../research/security/SHELL_ACCESS_ESCALATION_Jun2026.md) — uid=2000 Binder access map and escalation gates
- Source: `evidence/enumeration/Y181/apr2026/raw/gm_update_service.txt` (dumpsys); Y181 firmware package analysis

---

## Unverified

- Byte-match of DelayedWKSApp.apk SHA-256 `5916ad9f…` (the Y175 cleanroom copy, file-read verified) to the live radio's installed APK — needs: a live-radio APK pull (not in evidence). The cleanroom-file hash itself is verified; only the live-radio equivalence is unverified.
- Y181 `86331665.smd` full per-signature RSA cryptographic verification (16: 1 manifest + 15 parts; blocks and cert fields structurally byte-confirmed) — needs: full DER multi-sig crypto verify.
- Y181→Y177 downgrade behavioral result (partitions write, GHS rejects older image at boot, A/B fallback reverts slot) — needs: the bench recovery/update_engine log of the failed downgrade.
- SIHM22B-00526 / part `85874101` binding to a GM "Radio Data Wipe File" SPS procedure (e.g. PIT6209) — needs: a GM primary source (OSINT only).
- `UpdateResults.Result` code semantics for values 1, 2, 5 — needs: the GM GMSWUpdater result enum (AOSP `update_engine` `error_code.h` mapping is inference from lineage only).
- `recovery/boot_cycle_counter` semantics and the 47-unit file-byte vs in-log-counter gap — needs: the GM/Harman counter definition (filename absent from AOSP recovery/bootstat/update_engine sources).
- adbd MEC/ADB-certificate gate internals referenced via GHS_BOOT_UPDATE_RECOVERY_ANALYSIS §2.3.7 (`is_secure_mode` @.bss `0x219200`, `gm_adb_auth_init` @`0xa6650`, `cmp eax,0x100`/`jae 0xa6841`) — needs: disassembly of the reconstructed-fs adbd (daemon SHA-256 `6bfa2ba8…`), not in this artifact set.
