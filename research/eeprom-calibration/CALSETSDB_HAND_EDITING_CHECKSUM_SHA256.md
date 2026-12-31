# CalSets.db Reverse Engineering

Target: GM MY22/Y181 IVI (Intel Apollo Lake SoC, GHS INTEGRITY host + Android 12L guest), 2024
Silverado head unit (owner's module). Canonical copy; the copy under
`tools/calibration_toolkit/docs/CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md` is a generated mirror
(`sync_bundle.py`, repo-relative link rewrite only).

Scope: `SCREEN_RESOLUTION`/`AllCalSets` row model; `calserviced`/`diagnosticsd` checksum and SHA-256
routines; native CAN calibration message header and `.calovride` container format; direct-DB-edit
(Layer B) mechanics; theme/brand/UI calibration-definition inventory; GMBrand and `SCREEN_RESOLUTION`
CAN trials.

Not here: SELinux/DAC reachability for the `calserviced`/`vendor_cald` write path
([`SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md`](../security/SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md));
CAN613/614 scoped-VIP-RAM mechanism and the full trial chronology
([`CANABLE_CALIBRATION_BENCH_TRIALS.md`](CANABLE_CALIBRATION_BENCH_TRIALS.md), `../../diagnostics/`);
signature/seed-key/SecurityAccess conclusions
([`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md)); vehicle
calibration baseline (`../../platform/vehicle_config.md`); updater/installer/USB MediaStore mechanics
(`../../platform/ota_update_stack.md`); full stock-LTZ CAN5 rewrite (`../../platform/can_network.md`).

Evidence tags: `[C]` confirmed from a binary/DB, `[I]` inferred, `[O]` open/needs capture.

Source artifacts: `scratchpad/diagx/calibrations__CalSets.db` (captured SQLite DB),
`scratchpad/diagx/bin__diagnosticsd` (UDS receiver), `scratchpad/diagx/bin__calserviced` (override
applier).

Scope of the header "not demonstrated" caveat: it concerns signed-container forgery specifically — no
resigned/forged CSM container has been accepted. Accepted custom CAN/VIP writes (CAN613/614
scoped-VIP-RAM: SXM-disable, GMBrand=0, a transient `SCREEN_RESOLUTION` value) go through the XCP
RAM-write channel, which the signature check does not gate the same way (§§3e, 6).

---

## 0. Database values, transport integrity and signed-container authenticity

All 14 stock CSM containers carry RSA-2048 PKCS#1 v1.5/SHA-256 signatures; signer records authenticate
under the original Y181 production CA (see
[GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md)). Keyless
checksums and hashes (§§1-2) are lower-layer integrity fields; recomputing them does not produce a
valid signature. A CAN5/PEC0015 trace recorded a VIP signed-header rejection (DTW
[verification record](CANABLE_CALIBRATION_BENCH_TRIALS.md#direct-can5-repeat-and-header-signature-rejection-confirmed)).

| Layer | Evidence | Acceptance limit |
|---|---|---|
| Diagnostic authorization | MEC-dependent UDS `$27`; stock LTZ write succeeded | Does not establish acceptance of arbitrary content |
| Transport integrity | Additive checksum (§1) + SHA-256 comparison (§2) | Does not replace signed-container authenticity |
| CSM signed format | Stock signatures verified; signature-only CAN5 control rejected with PEC0015 | Confirmed on Y175 CAN5 profiles 01/03/05; other routes/profiles not demonstrated (DTW) |
| CAN613/614 scoped VIP-RAM write | Custom SXM-disable (slot 0C) accepted; marker words restored | Retained across a 10.5 s supply-off cycle, user-observed (DTW [success record](CANABLE_CALIBRATION_BENCH_TRIALS.md#successful-custom-sxm-calibration-through-can613614)) |
| Local database/override application | Native integer values + privileged calibration store | A filesystem/SELinux access path (§4), not a wire-side bypass |

Baseline (direct `sqlite3` query): the Y181B image DB
(`/Volumes/Y181B_cleanroom/os/vendor/calibrations/CalSets.db`, sha256 `15d22e32…`) has 2573 rows and
`SCREEN_RESOLUTION = 2` (`SIZE_1280_BY_768`), `OverRiden = 0`. The Y175B bench live DB
(`database/CalSets.db` in `GM_research/aaos/gm_aaos/2024_Silverado_ICE/emmc_dump/Y175_bench/EMMC/Y175B_partitions/calibration.img`,
sha256 `f387e1d8…`) has 2574 rows (extra row `UPDATE_INDICATOR`) and `SCREEN_RESOLUTION = 4`
(`SIZE_2400_BY_960`), `OverRiden = 8`.

`[C]` the older DB row is a bare SQLite integer, not a BLOB:

```
_id      = __-Jk4IQIEeWHkIX-EVZFdA
CalName  = SCREEN_RESOLUTION
CalType  = 4         (enum)
CalValue = 2         typeof() = 'integer'  (native SQLite integer, length 1, not a BLOB)
CalVersion = 4
OverRiden  = 0
Encode = NULL   ArrayLen = NULL
EnumID = _PWvKYIQHEeWHkIX-EVZFdA
```

Across `AllCalSets` there are zero BLOB cells (1,852 integer / 154 real / 567 text). The checksum and
SHA-256 wrap the transfer/override container, not the DB cell. A direct edit of the DB (Layer B, §4)
and the sealing of a UDS payload (Layer A) are separate operations.

Enum options (`EnumSets`):
```
0 = SIZE_800_BY_480
1 = SIZE_1280_BY_720
2 = SIZE_1280_BY_768   (older captured DB)
3 = SIZE_1920_BY_1080  (proposed target, not a verified write)
4 = SIZE_2400_BY_960   (Y181B exported DB; panel native)
```

---

## 1. Checksum algorithm

This is not a CRC. It is a 16-bit additive checksum with a fixed XOR finalizer. The source is `bin__diagnosticsd`
`fcn.00028d20` (called by `createCalibrationRequest`, compared against a stored 16-bit field):

```asm
fcn.00028d20 (buf=rdi, len=rsi):
    test esi, esi            ; len == 0 ?
    jle  .empty
    mov  ecx, esi            ; counter = len
    xor  edx, edx            ; running sum = 0
.loop:
    movzx eax, byte [rdi]     ; eax = *buf   (zero-extended)
    add   rdi, 1
    add   eax, edx            ; eax = byte + running_sum
    add   rcx, -1             ; counter--
    movsx edx, ax             ; running_sum = (int16)(low 16 bits)
    jne  .loop
    xor  eax, 0xA55A          ; finalize
    ret                       ; returns AX (16-bit)
.empty:
    mov  ax, 0xA55A           ; 0 XOR 0xA55A
    ret
```

```python
def cal_checksum16(data: bytes) -> int:
    s = 0
    for b in data:
        s = (s + b) & 0xFFFF
    return s ^ 0xA55A
```

- The accumulator is 16-bit and modular. The `movsx` sign-extension preserves the low 16 bits, reducing it to
  `(Σ bytes) mod 0x10000`.
- The final constant is `0xA55A`.
- The native parser reads a 16-bit word at message offset 3 (§3b). This is not an in-container field
  of the stock CSM envelope (§2). The wire mapping to the public UDS path is open (see Unverified).

---

## 2. SHA-256 scope in stock CSM containers

The 32 bytes at container offset `0x1e` equal `SHA256(container[858:end])`. Module data begins at
`0x35a`, fourteen bytes before the gzip CalOvride XML at `0x368`. This is a plain digest. Its stored value
lies inside the RSA-signed header. This was verified offline for all 14 stock files. The native symbols
`generateSHA256`, `SHA256_Init/Update/Final`, `CAL_MESSAGE_DIGEST_FAILURE` identify this integrity
check. This does not establish the absence of signature verification elsewhere.

---

## 3. Container / header layout

### 3a. UDS framing on TCP 49156 (`diagnosticsd`, GM-custom UDS-over-TCP, not DoIP)

`[C]`
```
[ SRC addr : 2 bytes BE ][ TGT addr : 2 bytes BE ][ LEN : 4 bytes BE ][ UDS payload ... ]
```
`readHeader` / `Error when receiving header, expected: %d, actual: %d` frame the PDU. Target address
and T1 SecurityAccess sequence owned by `../../diagnostics/diagnosticsd_security_access.md`.

### 3b. Calibration message parse header (`createCalibrationRequest`, `fcn.0002fde0`)

This is the internal native CAN calibration message, not the public TCP RequestDownload payload. The native
pipeline selects bus type 2 and internal service values 10-12. The TCP `34/36/37` interceptor uses the
Java installer/staging-file path.

`[C]` native parser offsets (CAN-side bridge mapping to public UDS is open; not the stock CSM
container header, §2):
```
offset 0 : 1  subfunction selector: 1=Init, 2=Transfer, 3=Finalize
offset 1 : 1  (secondary selector / reserved)
offset 2 : 1  body length + 2 (native reported-length check at [msg+0x18])
offset 3 : 2  big-endian checksum: (sum(body) & 0xFFFF) XOR 0xA55A
offset 5 : .. calibration DATA payload   (add r13,5 ; data begins here)
```

| Builder (`CalibrationParseFactory`) | Internal operation |
|---|---|
| `createCalibrationInitRequest` | Initialize: moduleID BE16, size BE32, filename16; minimum body 22 bytes |
| `createCalibrationTransferRequest` | Transfer: offset BE32 followed by data |
| `createCalibrationFinalizeRequest` | Finalize: SHA-256 digest, 32 bytes |

The builder names identify internal operations. The correspondence to public UDS service names is not
established.

### 3c. `calserviced` override package (Layer B container)

`[C]` The method name `processZippedModFile` does not establish a ZIP archive. In the pinned Y175
`calserviced` reference, RVA `0x58A70` reads a 0x368-byte header and inflates the inner gzip, matching
the unwrapped CSM layout. The override storage/application path processes module metadata and database
rows. This differs from a bare XML/database write.

### 3d. UDS override reachability and per-value write stub

"Override" is a storage/application concept. It is not proof of an unsigned UDS setter. Stock LTZ CSM
packages supply override modules applied over the base calibration database. Neither the package-path
name nor the `OverRiden` DB field (§4) establishes a separate arbitrary per-row wire command.
`OverRiden` records module ownership, not a Boolean edit flag.

| Mechanism | Evidence / current limit |
|---|---|
| UDS package programming (`34`/`36`/`37` + session/routine) | Stock LTZ/HC succeeded via CANable/CAN5 with readback. Signature-only control and the slot 0C SXM edit rejected at block 01 with immediate PEC0015 (matches the VIP header-verification branch); genuine slot 0C restored. DTW [confirmed rejection](CANABLE_CALIBRATION_BENCH_TRIALS.md#direct-can5-repeat-and-header-signature-rejection-confirmed). |
| UDS clear-all (`31 01 02 49`) | Live success and `clearAllOverrides` log; erases overrides. Not a value setter. |
| Local override-file/database path | Exists in calibration service code; filesystem/UID/SELinux access are separate gates (§4). No direct T1 arbitrary-value deployment demonstrated. |
| Per-value PAL request | Traced execute body constructs a fixed-status response only (below). No verified per-value UDS setter. |

Native trace: cleanroom `os/vendor/lib64/libpal_calibrations.so`, x86-64 ELF, SHA-256
`a340fc27e97c05bca6522833a75077fbfc908f7b683d6f2a73009e3f7f03999f`. At ELF RVA `0x28DF0`,
`writeCalValueRequest::execute(palCalibrationCore const&)` allocates a `writeCalValueResponse` with
status `0x12`; it does not invoke a calibration-write callback or use the supplied core to update a
value (status enum not independently identified; not a UDS NRC). `Ipc::sendOverride()` at RVA `0x1F620`
sends a fixed control request over the calibration IPC path (`/dev/ipc/ipc`); log strings reference
`getOverrideBuffer`, not a public API accepting an arbitrary name/value. No wire-side route to a custom
setter recovered (Ghidra image base `0x100000`; addresses ELF-relative).

The Y175 `calserviced` binary contains the `OVERRIDE_BACKDOOR` warning string and `.calovride` suffix
(§3e). SELinux/DAC reachability owned by
[`SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md`](../security/SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md).
Clear/recovery outcome owned by `../../diagnostics/diagnosticsd_routines_and_recovery.md`.

### 3e. Standalone XML loader, theme/UI inventory, and GMBrand/`SCREEN_RESOLUTION` live trials

A compiled plaintext XML loader exists. It is the Y175 cleanroom `os/vendor/bin/calserviced`, x86-64 ELF,
SHA-256 `36d66b4050c5ba14d173ae691c332d4e25118ec3b15b5a24c9f31d82726c9559` (not byte-matched to the
live protected file).

| Entry | RVA | Observed behavior |
|---|---:|---|
| `calserviced_main` | `0x4D4D0` | Compares base/current DB versions; handles pending override directory and replay/rebuild branches. |
| `process_dir_members` | `0x58610` | A `.calovride` match reaches `apply_overrides(1, path)` directly, bypassing the compressed-module parser on that branch. |
| `processZippedModFile` | `0x58A70` | Separate compressed-module extraction/application path (§3c). |
| `apply_overrides` | `0x57330` | Opens current DB, prepares statements, begins a transaction, parses XML, updates the indicator, ends the transaction. |
| `xml_start_element` / `xml_char_data` / `xml_end_element` | `0x56B30` / `0x56600` / `0x57000` | Parse/validate entries, bind row ID and ownership, execute prepared statements. |

The main path tests the pending-override directory, emits a development-build warning, and calls
`process_dir_members(..., ".calovride", 0)` regardless of the warning's log-verbosity condition
(compiled-code presence only, not live authorization). This is the prepared scalar statement:

```sql
UPDATE AllCalSets set CalVersion=?, CalValue=?, OverRiden=? WHERE _id=?
```

`xml_char_data` binds the raw value `1` to parameter 3 (the `OverRiden` field, which is the module/ownership
context) and to parameter 6 of a broader prepared UPDATE. A targeted XML can be structurally narrower
than clear-all but still modifies persistent calibration, including version and ownership. It is not a temporary
UI setting or a public UDS per-value setter. Startup branches copy the base DB and replay applied
modules when the current DB is missing, invalid, or version-mismatched, and can call
`requestShutdownOnNextPowerCycle`. No local loader/file test was run against the radio.

GMBrand/HomeScreen theme consumer: the live HomeScreen APK matches the Y175 cleanroom APK (SHA-256
`772e0135de7eb70f7d4b88369d0e2ea35bb865206b00993599e616130c9d5693`). The obfuscated `z0.b`
(`ThemeUtils.kt`) builds a `CalibrationManager` and reads `GMBrand`/`GMModel`/`GMTrim`. Brand 3 selects
`CHEVY_THEME` (except model 10, Corvette). Brand 4 retains `GMC_THEME`. The constructor fallback is
`GMC_THEME`, so `GMBrand = 0` (`GM_Brand_None`) retains `GMC_THEME` rather than a blank UI. This is cached on
the instance (getter only, no theme setter). After the live CAN trial below (user-observed), ADB
`persist.sys.cal.brand` read `GM_Brand_None` (model unchanged, `Silverado`), and the owner observed a
theme change (GMC-style HomeScreen accents). This does not catalog every asset or overlay as GMC.

The user-10 Chevrolet framework overlay is immutable in this build. The only installed mutable overlays were
Maps-cruise overlays. The shipped GMC framework/app overlay manifests specify static overlays and
require `persist.vendor.gm.brand=GM_Brand_GMC`. They are not registered as a mutable switch.

Theme/UI calibration-definition inventory (checked-in GIS-646 V7.0.8 definitions; definition inventory
only, not proof every control is consumed by the installed Y175 UI):

| Area | Defined controls | Scope |
|---|---|---|
| Brand/model/trim | GMBrand, GMModel, GMTrim | Brand graphics/highlighting, model selection, trim welcome behavior. |
| Welcome/startup/shutdown | WELCOME_ANIMATION_ENABLED; VEHICLE_ANIMATION_WELCOME_TYPE / STARTUP_TYPE / SHUTDOWN_TYPE | Brand-animation selectors; shutdown enum: full black, fade to black, play animation. |
| Application visibility | APPLICATION_HOMESCREEN_*_ENABLED (incl. THEMES) | Home-screen/app-tray entries. |
| Ordering/pages | ApplicationOrdering*; AppTray_ApplicationOrdering1-12; DefaultNumOfPages | Home-screen/app-tray ordering and page count. |
| Porch view | Porch_View_Enabled; Navigation_Zone_Enabled | Availability + navigation zone. An explicit `true` override was accepted 2026-11-17 (UI effect unverified); HomeScreen permits only 1920x1080/1280x768 via `SCREEN_RESOLUTION` (source HC is 2400x960). DTW [trial](CANABLE_CALIBRATION_BENCH_TRIALS.md#explicit-porch-view-enable-trial). |
| Status-bar navigation | HomeBackSelection | Home-vs-Back at the status-bar position. |
| Display geometry | SCREEN_RESOLUTION; DISPLAY_SCREEN_SIZE | Display/camera configuration; panel timing/layout outcome unverified (trial is value-transfer only). |
| Transient UI timing | QUICKSTATUSPANEWIDGET_AUTOMATICDISMISSALTIME; POPUPWIDGET_AUTODISMISSFADEOUTTIME; ZoomBubbleDuration | Pane dismissal, pop-up fade, zoom-bubble duration. |
| Touch feedback | DEFAULT_AUDIO_TOUCH_FEEDBACK_SETTING; ENABLE_MENU_AUDIO_TOUCH_FEEDBACK | Default touch audio and menu exposure. |

GMTrim enum: HighCountry=1, TrailBoss=2, Z71=3, AT4=4, Denali=5, UltimateDenali=6, Stingray=9, Z06=10,
ERay=11, ZR1=12, ZORA=13, WT=14, LT=15, LTZ=16, SLE=17, SLT=18. Source owners: GIS500_UI,
GIS501_HomeScreenUI, BrandAnimationsAudioCues, DisplayGesturesAndTimeouts under
`reference/GIS-646_CalDef_Database_Info3.7_and_Info3.8_V7.0.8_19April2023/caldefs`.

CAN readback (user-observed): a fresh `22 F1 82` returned 28 module-identity records, including
slot04/85045386 and slot08/87846432. HC source containers encode GMBrand=3/GMModel=4/GMTrim=1 in
slot04 and `SCREEN_RESOLUTION=4` in slot08 (archive-derived expected values corroborated by the current
module identity, not individual live CAN value readbacks). HC slot04/part85045386 contains the GMBrand
CalID `_6jigAG6rEeSIp5iyPWbHnw`, override version 1, enumeration value 3 (SHA-256
`46777ba9b55859b27472e9b6294a0d0cbea4cdccfaf423301fc0e598c859ba30`). Brand-0 changes that enumeration
to 0 (an inner compressed-XML record, not a fixed CAN payload bit). `DISPLAY_SCREEN_SIZE` is absent
from the HC override containers. Its separate camera-related definition defaults to 0 (2940x816, a
default, not a live observation).

GMBrand-zero CAN trial (user-observed, CAN613/614 scoped-memory method for brand 0). Pre-trial:
`persist.sys.cal.brand` = `GM_Brand_Chevrolet`, model = `Silverado`. Only slot04/part85045386 was
rebuilt (GMBrand enumeration 3→0); XML comparison confirmed every other record/CalID unchanged.

- Original slot04 SHA-256: `46777ba9b55859b27472e9b6294a0d0cbea4cdccfaf423301fc0e598c859ba30`.
- Custom slot04 (13,237 bytes) SHA-256: `85dc07017fdf255aefdcdfd21c0046322966874d23097038eabba6c3c71cf931`.

Only the inner gzip and payload digest were regenerated. The original signer record and header
signature were retained (an accepted-custom-CAN-write path, not a forged signature). Profile 01
preparation succeeded. The scoped CAN613/614 intervention temporarily set two verifier words, both
verified before transfer. `RequestDownload` returned `74 20 0F FF`. All 13 data blocks returned
matching `76` counters `01`-`0D`. The transfer exit returned `77`. The verifier words were restored to zero and read
back; the immediate PEC was `0000`; `F1 82` matched the pre-write baseline. Immediate cleanup returned
`7F 10 22`, `7F 28 7F`, `7F 85 7F`. Default-session requests were accepted. A subsequent immediate status
request timed out. After the trial: ADB `sys.boot_completed=1`; `persist.sys.cal.brand`
went `GM_Brand_Chevrolet` → `GM_Brand_None` (model unchanged); all 14 calibration-slot statuses read `00`,
and F0F1/F0F2 read `0000`. The owner observed the theme change. There was no physical supply-off persistence test for brand 0.

VM evidence boundary: the Y175 VM notes document direct DB edits from Cadillac brand 2 to Chevrolet brand 3
(plus model/name edits), followed by an accent change across reboots, and report `calserviced`
overwriting a property-only theme attempt. The VM's DB access does not prove radio filesystem
permissions, a UDS setter, signature acceptance, or safe loader behavior on the physical unit.

Bounded non-calibration attempt: for user 10, the myChevrolet launcher activity
(`com.gm.mybrand/.splash.view.SplashActivity`) was available with the default component state. The
component-disable attempt was rejected:
```text
java.lang.SecurityException: Shell cannot change component state for com.gm.mybrand/com.gm.mybrand.splash.view.SplashActivity to 2
```
The default-state request was also rejected (target `0`). The readback showed `enabled=0` (default),
and the launcher activity was available. This is an ADB PackageManager operation, not UDS. There was no positive visual override.

Single-file `.calovride` deployment and USB MediaStore attempt: a one-value artifact
(`calibration_prototypes/a11_gmbrand_gmc_single.calovride`; link only) contains one `OverrideValue`
(GMBrand, stock LTZ Version 1, enumeration value 4/GMC, 308-byte XML), extracted from stock LTZ part
85045371 after verifying the pinned CSM-container SHA-256
`27aa0cb3427225518e51cd1a5c53d6139462609ea11df106bf27bde2a7136231`. The test staged it to `/data/local/tmp`.
The copy onto the calibration filesystem failed with `Permission denied` (`adbd` cannot run as root in
production builds). It was never installed into the loader's input directory, and the brand readback stayed
`GM_Brand_Chevrolet`. A follow-on USB MediaStore deployment wrote the same XML byte-exactly to FAT32 as
`a11brand.calovride`. No calibration-discovery or install event occurred. Updater/installer mechanics owned
by [`../../platform/ota_update_stack.md`](../../platform/ota_update_stack.md#current-y175-development-calibration-import-route-2026-11-15).

---

## 4. Direct DB edit (Layer B — given a `vendor_cald` foothold)

`[C]` mirrors `calserviced` internals (§3e):

```sql
-- flip the enum, mark it overridden, bump the row's CalVersion
UPDATE AllCalSets
   SET CalValue = 3,
       OverRiden = <OVERRIDE_MODULE_ID>,
       CalVersion = CalVersion + 1
 WHERE _id = '__-Jk4IQIEeWHkIX-EVZFdA';   -- SCREEN_RESOLUTION

-- force consumers to re-read (only if the row exists in your DB copy)
UPDATE AllCalSets SET CalValue = CalValue + 1 WHERE _id = 'UPDATE_INDICATOR';
```

`OverRiden` is not a Boolean flag. It records module ownership (`ModuleData.ModID`). The Y175B live DB
(`calibration.img` `database/CalSets.db`) has 2574 rows, 982 nonzero `OverRiden`, with every nonzero value a
`ModuleData.ModID` (2–13, 15); `SXM_Enabled` is 1 and `OverRiden` is 12. Image copies (Y181B `os`/`boot`
`vendor/calibrations/CalSets.db`, `2024_Silverado_ICE/emu/hy/cald/gmv/CalSets.db*`) have 2573 rows, all with
`OverRiden = 0`. The SQL above is a template, not a validated deployment.

The cell is a native integer. No per-cell checksum or digest is stored. Direct DB modification requires
filesystem authorization. The directory is labeled `calibration_data_file`, owned by Unix identity
`vendor_cald` (mode 770), daemon SELinux domain `calserviced`. A root UID alone does not establish the
required SELinux access. An ordinary ADB shell has no verified write path. The full SELinux/DAC reachability
audit is owned by
[`SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md`](../security/SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md).

---

## 5. Offline read-only checks

```python
checksum = (sum(native_message_body) & 0xffff) ^ 0xa55a
assert hashlib.sha256(stock_csm_container[858:]).digest() == stock_csm_container[30:62]
```

The first line concerns the native transport message body (§1). The second concerns the stock container (§2).
These are different byte ranges, and together they are not a complete signing procedure. The RSA signed spans and public-key checks are owned
by [`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`](GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md).

---

## 6. What is established for `$27` and custom writes

The stock LTZ write used the radio's MEC-dependent all-FF SecurityAccess exchange, then transferred and
finalized all 14 stock containers. This authorizes the stock write in that state; it does not prove a custom
package is accepted. The real-seed CMAC remains unverified on hardware (owned by GSK). Modified-package
attempts were rejected with `7F 36 72` after recomputing the payload digest. The signature-only
control, immediate PEC0015, and VIP-branch trace confirm the header-signature rejection for the tested Y175
CAN5 path. SXM-disable trials reproduced PEC0015 under profiles 03/05, with genuine recovery. The full
chronology is owned by [`CANABLE_CALIBRATION_BENCH_TRIALS.md`](CANABLE_CALIBRATION_BENCH_TRIALS.md).

Signed-container forgery (a modified or resigned CSM container accepted by the radio) has not been achieved
by any route tried. Accepted custom CAN/VIP writes (GMBrand-0, SXM-disable, transient
`SCREEN_RESOLUTION`) go through the CAN613/614 scoped-VIP-RAM channel, which does not forge a signature.
Local `*.calovride`/database application (§§3e-4), a development override installer, and a named
Signature-Bypass Ticket are candidate paths. None is demonstrated as a production custom-calibration
bypass. An ADB shell alone does not prove `vendor_cald` access (§4).

---

## 7. Validation boundary

A custom-write result must establish the active build-specific loader, complete protocol
acknowledgements, and post-reset database/display behavior. A match to stock metadata, or a
correct checksum or digest (§§1-2), does not establish those. A direct SQLite value change (§4) does not
prove that the display accepts the selected mode.

---

## Direct T1 override-clear result

Calibration clearing is not a current procedure. The authorized native `02 49` start completed over T1 and
returned `71 01 02 49`, producing the daemon `ALL OVERRIDES CLEARED` log. All 14 reported
calibration-module identities changed to `70008/00`. MEC remained `FF` (no MEC reset or write was issued).
After an owner power cycle, RH850 entered `NoCalibration (0xe)`. T1 reads still worked, and MEC stayed `FF`.
The MDI2 client then restored the pinned stock LTZ package (a one-time in-memory source exception plus VIN
restoration from the owner-supplied value). All 14 slots and VIN matched the post-reset readback. Later
UART boots reached HMI-ready with calibration state `2`. Anchors:
[clear](../../diagnostics/diagnosticsd_routines_and_recovery.md#final-calibration-clear-completed-mec-preserved),
[fault](../../diagnostics/diagnosticsd_routines_and_recovery.md#owner-power-cycle-after-clear-nocalibration-fault),
[recovery](../../diagnostics/diagnosticsd_routines_and_recovery.md#successful-mdi2-ltz-recovery-after-calibration-clear).

## `SCREEN_RESOLUTION` 1280x768 CAN trial

User-observed. After the full stock LTZ restore and a CAN factory reset, a fresh `F1 82` matched the
LTZ set, and all 14 `F0F0` statuses read `00`. The trial changed only `SCREEN_RESOLUTION`
(`__-Jk4IQIEeWHkIX-EVZFdA`), from enum 4 (`SIZE_2400_BY_960`) to enum 2 (`SIZE_1280_BY_768`), preserving
override version 1 in slot08/part87846432. `GIS738_RVCVideoRobustnessRequirement.enumdef` confirms the
enum mapping.

- Pinned stock container SHA-256: `c97114731de14bc5f748f98ed10f931fb5e0a432b40bb1e75c01efd43b7055b4`.
- Candidate (1,542 bytes) SHA-256: `68e230c8ad7f7c71f3124bf8ca3e204f1dc8d8cfb2f78c74575c72e3d56a1608`.

XML comparison verified identical ID sets and exactly one changed record. The original signer/header
bytes were preserved, except for the updated payload digest. Profile 01 preparation and temporary verifier
words were accepted. The download returned `74 20 0F FF`; the data blocks returned `76 01`/`76 02`; the exit
returned `77`, PEC `0000`, and `F1 82` was unchanged. The verifier words were restored and read back. The owner reported
visible tearing artifacts: the transfer succeeded, but the display outcome was unacceptable. The
original 1,563-byte stock slot08 was restored (both blocks plus exit `77`, PEC `0000`, `F1 82` unchanged,
without modifying verifier RAM words), and the owner confirmed the display returned to normal. Settled CAN
checks: all 14 module statuses read `00`, and F0F1/F0F2 read `0000`. The porch-view override (§3e) is absent after
the stock LTZ restore. The programmed set is all stock LTZ.

---

## Appendix — provenance

- Checksum: `bin__diagnosticsd` `fcn.00028d20`, called from `createCalibrationRequest` (`fcn.0002fde0`),
  string `Calibration Request Checksum (0x%04X vs 0x%04X) failed`.
- SHA-256: `SHA256_Init/Update/Final` imports + `generateSHA256` symbol + `CAL_MESSAGE_DIGEST_FAILURE`;
  used in `UDSTransferDataRequestHandler.cpp` finalize path.
- Native-message header offsets 3-4 (checksum), data-at-5: disassembled in `createCalibrationRequest`;
  bytes 0-2 and the full wire mapping require further validation (not the CSM signed header).
- DB facts: queried from `scratchpad/diagx/calibrations__CalSets.db` and the live
  `AllCalSets`/`EnumSets`/`ModuleData` tables.

## Unverified

- Native checksum field wire mapping to the public UDS path (message offset 3). This needs an independent
  CAN↔UDS bridge trace.
- Y181B recovery-export DB (`update_cache.zip` `update_cache/bootup_log/vendor/CalSets.db`) row count,
  `OverRiden` population and `SCREEN_RESOLUTION` value — this needs `update_cache.zip` (sha256 `af151140…`).
  It was not found by `find -iname 'update_cache*'` / `-iname '*CalSets*'` over all evidence roots.
- `writeCalValueResponse` status `0x12` enum identity. This needs the enum definition.
- Named Signature-Bypass Ticket as a write path. This needs an implemented setter/loader with authorization
  and a recoverable value.
- Cold-cycle persistence of GMBrand-0; display-layout outcome of the porch-view override. This needs a
  physical supply-off test and a UI capture.
