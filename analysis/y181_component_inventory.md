# Y181 Static Component Inventory (system/product/vendor APK manifests)

Platform: ICE, Intel Apollo Lake (gminfo3.7), Android 12 (API 32); Y181B build `W231E-Y181.3.2-SIHM22B-499.3`.

Contribution closes (statically) the `analysis/third_party_access.md` **Unverified** item: *"Exported/unprotected component inventory of Y181 system/product APK manifests (259 APKs) and per-provider query results … needs: saved manifest dump"*. The saved manifest dump is provided here (`manifests.csv`, `components.csv`); the live harness-session provider query results are **not** covered and remain open. Analysis date: 2026-12-15.

## Source and caveat

Data was carved statically from the repackaged emulator/integration image documented in `platform/emulator.md` (GM `system`/`product`/`vendor` on the android-32 goldfish kernel). Per that recipe the GM system/product content is original, so the manifest/component data below applies to production Y181B unless a field build drifts. Two caveats:

- The carved **vendor** image lacks two binaries that its own init/file-contexts declare (`/vendor/bin/hw/vendor.gm.ffsd@1.0-service`, `/vendor/bin/gm_protokey`) — field vendor images may ship them. Vendor contributes only 20 RRO overlays to this inventory, so the caveat does not affect the system/product counts.
- SELinux citations come from the image's policy fragments (`product_sepolicy.cil`, `vendor_sepolicy.cil`, `plat_pub_versioned.cil`); the compiled system policy was not extractable from the image — the SELinux section below therefore also cites the corpus's own live pulls (`evidence/enumeration/Y181/*/pulled_files/`, `evidence/enumeration/Y177/pulled_files/`) where they close the gap.

Method: partition images carved with pytsk3 (ext4); binary AndroidManifest (AXML) parsed with a custom Python extractor across all APKs; protection levels ground-truthed with apktool for `gm-res.apk` and `GMAuthTokenService.apk`; 18 GM apps decompiled with jadx for chain tracing.

## Coverage

| Metric | Count |
|---|---|
| APKs parsed | **279** (system 133, product 126, vendor overlays 20) |
| system + product only | **259** — matches the corpus item's APK count exactly |
| Components | **3,226** — activity 1,495 / service 868 / receiver 464 / provider 280 / activity-alias 119 |
| `exported=true` | 1,437 — activity 631 / service 392 / receiver 245 / provider 115 / alias 54 |
| Exported with **no** `android:permission` | **1,112** |
| …of which `com.gm.*` packages | **320 across 49 packages** |
| `android:debuggable=true` APKs | 0 |

Column notes: `manifests.csv` — per-APK identity (package, versionName/Code, debuggable, sharedUserId, component counts). `components.csv` — one row per component with `exported`, `permission`, `process`, `authorities`, `grantUriPermissions`, `pathPermission`, `readPermission`/`writePermission`, `implicit_ok`, `targetSdk`, `actions`. `permissions.csv` — every permission declaration/use per APK (1,198 rows); its `protectionLevel` column is **empty** (binary-AXML limitation) — use `gm_permissions_verified.csv` for verified levels.

## Largest unprotected-exported GM packages

From `components.csv` (`exported=true`, empty `permission`, package prefix `com.gm.`):

| Package | Unprotected exported components | APK |
|---|---|---|
| `com.gm.hmi.settings` | 85 | GMSettings |
| `com.gm.hmi.connection` | 40 | GMConnections |
| `com.gm.mybrand` | 24 | GMMyBrand |
| `com.gm.hmi.onstarui` | 21 | GMOnStar |
| `com.gm.hmi.sxm` | 19 | GMSXM |
| `com.gm.teenmode` | 12 | GMTeenMode |
| `com.gm.gmaudio.server` | 9 | GMAudioServer |
| `com.gm.info3.alexa` | 9 | GMAlexa |
| `com.gm.hmi.trailer` | 8 | GMTrailer |
| `com.gm.trusteddevice` | 7 | GMTrustedDevice |

Notable individual surfaces found during chain-tracing (all in the CSVs):

- `com.gm.authtoken` `AuthenticationService` — exported, no permission; binder `gm_authToken_service` findable by `untrusted_app` (below). Gates OnStar/LiveAuth JWT issuance only by `gm.permission.authentication.{ID|CLIENT|USER}` — **all `normal`** (verified, `GMAuthTokenService.apk`). Corroborates corpus PRIVESC-1 with manifest ground truth.
- GMSettings `ExternalReceiver` (DEVELOPER_OPTIONS action, exported, no permission) and the runtime-registered `GMSettingsReceiver` (`registerReceiverAsUser(..., UserHandle.ALL, filter, null, null)` — null broadcast permission; custom action `com.gm.server.screenprojection.RemoteDeviceService.intent.action.INIT_FINISHED` sendable by any app). Traced end-to-end: handler re-syncs `adb_enabled` (a secure setting) to `RDMSADBHandler` — idempotent, no attacker-controlled payload, final hop SELinux-gated. Not a privesc; registration pattern is a hardening target.
- GMOnStar `AIFReceiver` → `AIFService` (both exported, no permission; `.Test` action variants ship in the production manifest); navigation-destination injection into priv-app UI.
- `ddb_contentprovider`: `projection` URI parameter interpolated into raw SQL (parameterization fix recommended).
- GMSWUpdater `UpdaterAppService` — exported, state-injection surface for priv_app+ senders (distinct from corpus RemoteReflash `UpdateServiceImplGB.install()` finding).

## SELinux — CIL rule cites for the `prot=normal` item

Closes the second half of the `analysis/third_party_access.md` Unverified item (*"… needs: CIL rule cites"*). Table cites: `product_sepolicy.cil` from the image under analysis (Y181B build string above) unless another file is named.

Find grants relevant to untrusted apps:

| Service type | untrusted_app find? | Cites |
|---|---|---|
| `gm_authToken_service` | **yes** | `:583-588` (`untrusted_app_all`, `ephemeral_app`, `mediaprovider`, `untrusted_app`, `untrusted_app_27`, `untrusted_app_25`); also `platform_app :1405`, `priv_app :1409`, `graphic_dump :1200` |
| `gm_domain_service_nav` | **yes** | `:855` (`untrusted_app`); also `platform_app :853`, `priv_app :854`, `carservice_app :856` |
| `gm_domain_service` | no | `:850-852` = `platform_app`/`priv_app`/`carservice_app` only; other finds: `bluetooth :695/:849`, `dumpstate :1080`, `graphic_dump :1203`, `gm_sxm :899`, `gmBugReportService :662`, `gm_authManager :574`; `add` only `system_app :1425`, `gmConnectionService :762` |
| `gm_vehiclemanager_service` | no | `:660` (`gmBugReportService`), `:759` (`gmConnectionService`); `add` only `system_app :1427` |
| `RDMS` (native daemon) | no | `:764`, `:929` (`gmConnectionService`, `gm_carplay` add+find), `:1132` (`graphic_dump` find) |

**Resolved — `app_api_service` membership makes `gm_cluster_service` / `gm_deviceinformation_service` findable from untrusted apps.** The image's product policy places both types in the `app_api_service` attribute (`:28`, alongside `carservice_service`). The three policy fragments extractable from the image contain no app-wide find grant for that attribute (only `radio_32_0`, `plat_pub_versioned.cil:9738`, and `statsd_32_0`, `:10129`), and the compiled system policy was not extractable from the image — statically undecidable *from the image alone*. The corpus's own live captures settle it:

- `evidence/enumeration/Y177/pulled_files/product_sepolicy.cil:28` — the same `app_api_service` membership line (live pull, Y177).
- `evidence/enumeration/Y181/apr2026/pulled_files/plat_sepolicy.cil:839` — `untrusted_app` ∈ `untrusted_app_all`; `:25607` — `(allow untrusted_app_all app_api_service (service_manager (find)))` (live pull, Y181).

Chain: `untrusted_app` → `untrusted_app_all` → find on `app_api_service` ⊇ {`gm_cluster_service`, `gm_deviceinformation_service`}. Live corroboration: `clusterService` is registered in both the apr2026 and jun2026 `raw/binder_services.txt` snapshots and `deviceInformationService` in jun2026 (next section); `raw/packages.txt` (apr2026) shows `ClusterService.apk` (`com.gm.cluster`, `/system/priv-app/`) and `DeviceInformationService.apk` (`com.gm.deviceinformation`, `/system/app/`) installed — paths matching this inventory's `manifests.csv` row-for-row. The corpus statement that the backing labels "deny `find`" therefore **holds** for `gm_vehiclemanager_service` and `gm_domain_service`, but **does not hold** for `gm_cluster_service` / `gm_deviceinformation_service`. Remaining inference: the binder-name→type mapping (`clusterService` → `gm_cluster_service`) rests on naming + package evidence, not a pulled `service_contexts` (absent from the capture sets) — a one-line `ls Z` check closes it (checklist item 3).

## Live binder cross-check (corpus captures)

The corpus's own Y181 captures independently corroborate parts of this inventory and the SELinux chain above. From `evidence/enumeration/Y181/{apr2026,jun2026}/raw/binder_services.txt` (and `service_list.txt`, apr2026: "Found 243 services", with interface descriptors):

- Registered GM binders matching this inventory: `RDMS`; `com.gm.server.screenprojection.RDMSADBHandler` (the final hop of the GMSettings receiver chain — live-registered); `com.gm.carplay.service.BINDER`, `com.gm.gal.service.BINDER`, `com.gm.phoneprojection.service.BINDER`; twelve `com.gm.server.*` services (Navigation, DeviceConnection, Diagnostics, GMAudio, NonMaskableLocation, OBD, Alarm, Update, VehicleCompanionApp, wlanservice, ProxySxmDiag); five `gm.onstar.OnStar*Manager`; `gmBOAgent`, `gm_camera`, `GMLoggerService`; `clusterService` (both snapshots) and `deviceInformationService` (jun2026).
- `raw/packages.txt` (apr2026 — a filtered 89-entry list, not a full enumeration) shows `ClusterService.apk` → `com.gm.cluster`, `DeviceInformationService.apk` → `com.gm.deviceinformation`, `GMAuthTokenService.apk` → `com.gm.authtoken`, `GMSettings.apk` → `com.gm.hmi.settings` — install paths matching this inventory's `manifests.csv` row-for-row.
- **Open item:** the live snapshots show a binder named `gm_auth`; the image policy and corpus PRIVESC-1 name `gm_authToken_service`. Same service under a different registered name, or two services (the latter possible if `GMAuthTokenService` registers lazily and was not up at capture time)? One `service list` + `ls Z` on a unit settles it (checklist item 5).
- `service_list.txt` maps `CriticalWKService` / `DelayedWKService` → `com.gm.internal.ds.IDomainServiceController` (packages `com.gm.domain.server.critical` / `.delayed` per `raw/packages.txt`) — possibly the runtime face of the `gm_domain_service*` labels; not expanded here.

## Protection levels — apktool ground truth

`gm_permissions_verified.csv`: **120** GM permission definitions extracted from the two defining APKs (`gm-res.apk`, `GMAuthTokenService.apk`): 79 `signature|privileged`, 27 `normal`, 13 `dangerous`, 1 `signature`.

- Confirms the corpus's `prot=normal` names present in these APKs: `com.gm.vehicle.permission.READ_VEHICLE_STATE` and `READ_VEHICLE_INFORMATION` = `normal` (each with a `signature|privileged` `_PROTECTED` variant); `gm.permission.authentication.{ID|CLIENT|USER}` = `normal`.
- Structural pattern in `gm-res.apk`: base `READ_*` = `normal`, `*_PROTECTED` = `signature|privileged`, `*_DRIVING_BEHAVIOR` = `dangerous` — i.e. the "normal" members are the deliberate lower tier of a three-tier scheme, not oversights.
- Also relevant to prior recommendations: `gm.permission.keystore.READ` = `normal` (its `WRITE` = `signature|privileged`).
- **Gap:** `ACCESS_VEHICLE_DATA_SERVICE` and `READ_PROJECTION_INFO` (named in the corpus item) are not defined in either APK — defining APK unidentified. Full enumeration would need apktool over the remaining 47 GM packages; flagged, not done.

## Per-provider exposure (static)

`components.csv` carries all 280 provider rows with `authorities`, `readPermission`/`writePermission`, `grantUriPermissions`, `pathPermission` — the static half of the provider-inventory item. The live "per-provider query results from the 2026-10-06 harness session" remain open (needs device).

## Verification checklist for maintainers

1. Count check on a live Y181B unit: `pm list packages -f | wc -l` should approximate 279 (± field drift).
2. Spot-check any five rows of `components.csv` with `apktool d <apk>` (manifest `exported`/`permission` attributes).
3. Close the one remaining inference in the `app_api_service` chain: confirm the binder-name→SELinux-type mapping for `clusterService` / `deviceInformationService` (pull `/system/etc/selinux/plat_service_contexts` + the product equivalent, or `ls Z` on the running services).
4. Vendor-difference check: does the field vendor image contain `vendor.gm.ffsd@1.0-service` and `/vendor/bin/gm_protokey`? (Absent from this carve.)
5. Reconcile `gm_auth` (live binder snapshots) with `gm_authToken_service` (image policy type; corpus PRIVESC-1) — same service or two?

## Files

| File | Repo path | Rows | Content |
|---|---|---|---|
| `y181_component_inventory.md` | `analysis/y181_component_inventory.md` | — | this document |
| `manifests.csv` | `evidence/reports/y181_component_inventory/manifests.csv` | 279 | Per-APK identity + component counts |
| `components.csv` | `evidence/reports/y181_component_inventory/components.csv` | 3,226 | Per-component exported/permission/authorities/actions |
| `permissions.csv` | `evidence/reports/y181_component_inventory/permissions.csv` | 1,198 | Per-APK permission declarations/uses (protectionLevel column empty — see verified CSV) |
| `gm_permissions_verified.csv` | `evidence/reports/y181_component_inventory/gm_permissions_verified.csv` | 120 | apktool-verified GM permission definitions |