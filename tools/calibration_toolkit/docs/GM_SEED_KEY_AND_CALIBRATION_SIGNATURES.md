# Seed-Key and Calibration Signatures

**Scope:** the canonical seed-key/SecurityAccess doc for gminfo/Silverado Y17X.xx and
Y181/B. It covers the UDS `27`/`67` exchange and the S84.dll/DPS CMAC algorithm. This
algorithm covers `tisvcsv4.dll`'s multi-OEM dispatch architecture. It also covers the
ProtoKey VIP↔SoC IPC chain and the EEPROM/ADB/ProtoKey/SBAT gate-independence table. It
also covers the CSM calibration-container signature format, a Python verifier, and the
APK/OTA signing trust chain. New exact static proof in this doc is **Y181**, not
automatically Y175/Y177/Y181B/all revisions.

**Does NOT live here** (pointer only, never restated):

- EEPROM byte-level map and MEC/marker-byte mechanism → `../../eeprom/`
- VIP control-scope, CRC boundaries, I2C-access table → `VIP_CONTROL_ANALYSIS.txt`
- CalDef record structure and VIP calibration-index tables →
  `CALDEF_VIP_CALIBRATION_ANALYSIS.txt`
- the live CAN613/614 custom-calibration-write bench record →
  `CANABLE_CALIBRATION_BENCH_TRIALS.md`
- CalSets.db checksum/container RE → `CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md`
- SELinux/CIL write-path reachability → `SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md`
- general SELinux/FBE/CVE/ADB security posture → `../../platform/security.md`
- raw UDS bypass mechanics over MDI2 → `MDI2_RAW_UDS_BYPASS_GUIDE.md` (carried
  unchanged, cite only)

**Evidence tags** (this doc's own convention, distinct from platform/'s `[C]/[V]/[FW]/
[S]/[inferred]/[U]/[X]` shorthand):

- **P** = packets reassembled/decoded
- **C** = offline artifact cryptography
- **S** = exact-build code/bytecode
- **B** = bench evidence
- **M** = documented model/secondary implementation
- **?** = unresolved

Keep these items separate:

- UDS access
- EEPROM seed state
- MEC/ADB certificate gate
- ProtoKey IPC
- SBAT ticket
- APK signer identity
- artifact trust
- AVB/GHS/rollback

Do not infer a bypass of one gate from evidence about another. UDS response (12B) ≠
hypothesized AES secret (16B). Public-key verification ≠ private-key recovery.
Diagnostic `$0000 Bypass Inactive` ≠ EEPROM MEC or a signature ticket.

Privacy: retain protocol ECU addresses and frame indices. Omit credentials and private
infrastructure, device identifiers and the actual ECUID, real seeds and responses,
private-key material, personal certificate email, and conversation pointers.

Notation:

- Unprefixed UDS, NRC, DID, and RID values are hex.
- Lengths, counts, offsets, frames, streams, and times are decimal.
- `0x` marks hex.

## 1. SPS radio seed/key and calibration [P]

Primary capture — radio 0x80, D-PDU command/event streams 317/318, two normal non-FF
grants. Seed PDU (33B) = `67 01` + 31B. Submitted-key PDU (14B) = `27 02` + 12B.
Seed = 16B stable ECUID + 15B varying challenge. The prefix matches all 3 radio DID
`F0F3` identifiers. Challenges and responses differ between grants. These observations
reveal no secret key, scope, or complete derivation.

| Event | First frame | Time (s) | Second frame | Time (s) | UDS bytes |
|---|---:|---:|---:|---:|---:|
| `27 01` | 25884 | 174.220294 | 29381 | 193.023240 | 2 |
| `67 01 <ECUID16><challenge15>` | 25889 | 174.231800 | 29386 | 193.040754 | 33 |
| `27 02 <response12>` | 25946 | 175.305778 | 29437 | 193.762523 | 14 |
| `7F 27 78` pending | 25951 | 175.405265 | 29442 | 193.869112 | 3 |
| `67 02` grant | 25952 | 175.440075 | 29443 | 193.904161 | 2 |

Frames = completed, reassembled messages. Times = capture-relative seconds. NRC `78` is
pending **after key submission**, not invalid-key or pre-seed pending. Neither exchange
carries SecurityAccess NRC `35`/`36`/`37`.

Programming sequence:

- First grant → `31 01 02 49` frame 25954 → `10 02` frame 26015 → 14 RequestDownload/
  positive pairs, 19 TransferData pairs, 14 TransferExit pairs. Last frame: 27239.
  Requested total: 46,162B.
- Second grant follows the transfers → F198 frame 29445 → F199 @ frame 29508 → RID
  `039B` @ frame 29516 → F190 @ frame 29522 → `11 01` reset frame 29528.
- SPS attribution = capture provenance + sequence, not OS-process identity encoded in
  TCP. Accepted stock transfers do not demonstrate edited-payload acceptance.

Other captures:

- Programming = amplifier 0x81. Radio D-PDU = reads + one write, **no radio 27/34/36/37**.
  Radio DoIP non-FF 31B seed-only pairs: 79944/79947 and 83317/83320. No key submission
  occurred. This refutes the older radio-calibration-retry inference from transport byte
  totals.
- FF captures below show seed production only: no radio key submission/programming in
  decoded representations.

| Capture | Request/response frames | Seed |
|---|---|---|
| capture_attempt1.pcapng | 542/545; 1888/1892 | 31×FF |
| capture_attempt2.pcapng | 475/478 | 31×FF |
| multiple_intefaces_attempt1.pcapng | 3719/3722; 6240/6243; 8919/8922 | 31×FF |

The full 33B/14B PDU length is not the seed/key field length. The seed field is 31 bytes.
The key field is 12 bytes. The 32-byte seed figure is a counting error (see the Resolved section below).

Decode scope: 14 paths, 12 unique. The six principal August captures were TCP
sequence/direction reassembled. Retransmission overlaps were validated and duplicates
were removed. The checks included D-PDU LE declared length, command 0x463/event
0x863, repeated CAN-ID/receive-length checks, and DoIP BE header/type 0x8001. No gaps,
no conflicting overlaps, and no unframed remainder exist. TCP segments are not assumed
to be UDS boundaries. Supported transports: TCP 10123/13400 only. Other listed captures
have no target diagnostics in these representations — **not an exhaustive
USB/proprietary decode.**

### Footnote — Type4-VCAP legacy 2-byte seed table (legacy, NOT this CSM's scheme)

Absorbed from the retired `GM_AAOS_SECURITY_RESEARCH_COMPENDIUM.txt` §15.9. Type4 VCAP
is a *data-capture* tool, not a programming tool. Its XML capture format (`<Capture
… ><Dlc Protocol="gmlan" …><Device …><Service Id="27">…`) comes from an **older (2018)
vehicle**. This format is unrelated to the gminfo3.7 CSM covered by §1 above:

| ECU ID | RxCanId | Seed (hex) |
|---|---|---|
| 0x58 | 647 | 3630 |
| 0x60 | 64C | 9D53 |
| 0x51 | 651 | E20B |
| 0x7E8 | HS-CAN | EDB3 |
| 0x7EA | HS-CAN | 52BB |

These are legacy **2-byte** GMLAN seeds from a 2018-era vehicle/tool package
(`CameraLoops_com_0..4`, `Type4_VCAP_*.tbl`). They are **not** evidence about this
CSM's seed length or algorithm. Do not cite them for either. The compendium's own
accompanying claim is that "the CSM (gminfo3.7) uses 32-byte seeds (ECUID + Challenge)."
This claim is inconsistent with the verified 31-byte seed field (see the seed-length
section below). Do not treat it as corroboration.

## 2. Algorithm and backend

- **S/C:** the 83,456-byte `S84.dll::generate27Response` @ `0x100059d8` takes two cdecl
  arguments `(backend_value16, output12)`. It constructs sixteen `FF` message bytes and
  calls `generateMAC(backend_value16, FF16, 16, output12, 12)`. Local calculation:
  `response = AES-128-CMAC(key=backend_value16, message=FF16)[:12]`. x86 execution in
  Unicorn emulated only CRT allocation/free and OS support. It did not replace crypto
  instructions. This execution matched independent CMAC cryptography for three
  synthetic keys (ascending bytes, all-zero, all-FF). The wrapper does not directly MAC
  the ECU seed.
- **S:** DPS `FUN_10041640` builds a 32-byte backend challenge as `01 || seed31` and
  calls `FUN_100c7d60`. The bridge supplies a vector of 16-byte output buffers to IECS,
  then passes each returned buffer to S84 with the final output buffer. Assembly @
  `0x100c7f5e..0x100c7fbc` resolves broken decompiler expressions that otherwise make the
  buffer argument appear null. IECS `getFskaUnlockResponse` base64-encodes 32 bytes and
  decodes `cmacValue` into a 16-byte caller buffer. The backend calculation itself is not
  present in this client trace. The returned value is not thereby a reusable ECU master
  secret. This proves the available DPS path, not runtime identity of the SPS process in
  the capture.
- **M, rejected as a DPS-wrapper model:** a Python model of `response =
  AES-128-CMAC(K, seed)[:12]` that MACs all 31B directly when supplied does not
  reproduce the traced S84 wrapper above. The header assumed 32/33B. The display parser
  omits the 31B challenge. No one verified an accepted radio vector with a known
  backend value. One 16-byte candidate in the existing key map matched neither
  captured radio response under the S84 transform. It also did not match the bounded
  direct/two-stage input hypotheses tested. No seed, response, identifier, or
  candidate-key bytes were retained in this finding.
- **?:** the master reference says ECUID is "not an algorithm input." Yet it also
  specifies a full-seed/ECUID||challenge CMAC. Packet stability alone cannot decide
  between them.
- **S client:** IECS `getFskaUnlockResponse` sends the prefixed challenge to an
  authenticated backend and parses `cmacResponses/cmacValue`. WinHTTP client-cert
  configuration supports certificate-authenticated transport. The returned 16B value
  keys the fixed-FF local CMAC stage above. **No proof of a reusable AES master-key
  download, or of the exact backend secret derivation.** A backend client-auth cert ≠
  an artifact-signing cert/private key.
- **?:** no target AES key was recovered or validated. A Frida hook was proposed but
  was not successfully run to recovery. Suffix-matching ECUID groups do not prove shared
  secrets. Per-unit, per-module, per-domain, derived, or backend-provisioned sourcing
  all remain hypotheses. No recovered-key comparison or cross-module test confirms any
  of them.
- **S legacy:** `dllsecurity.dll`'s four-step table-driven VM over a 16-bit seed
  exports a working seed/key routine. Its dispatch and its applicability to this
  target's 31B/12B exchange are still unproven. See the multi-OEM dispatch
  architecture below, which independently confirms
  `dllsecurity.dll::CSecurity::SetSeedAndGetKey` as `tisvcsv4.dll`'s default/GM-standard
  path.

### 2.1 `tisvcsv4.dll` — multi-OEM SecurityAccess dispatch architecture

Source doc: retired `TISVCSV4_MULTI_OEM_KEYSERVER_AUG2026.md` (2026-08-25 analysis).
Source evidence: a full-function Ghidra disassembly of `tisvcsv4.dll` (25,809
functions total; DPS's UDS `$27` protocol engine). The disassembly is scoped to a
30-function security-relevant subset (keyword match + one-hop call-graph proximity to
known SecurityAccess functions + hand-rolled-crypto signal detection). 6 parallel
passes annotated it independently and converged on near-identical architecture. Full
merged annotations: `gm_dps/disassembly/annotations/
tisvcsv4.dll.SECURITY_CANDIDATES.annotations.md` (subdirectory link, not resolved per
this reorg's rules).

**Headline finding:** `tisvcsv4.dll` is **not GM-only**. It is a shared multi-brand
diagnostic-protocol engine. It dispatches UDS `$27` SecurityAccess key computation to
one of several **externally-loaded, per-OEM key-server DLLs**. Code upstream of this
file chooses the DLL (by vehicle architecture / ECU config), not a single visible
switch statement.

**Layer 1 — GM-internal algorithm-class selector** is `FUN_10086bb0` (top-level
dispatcher). It keys on a method byte (`param_4 & 0xff`) combined with a 16-bit
algorithm ID (`uVar6`, built from a config byte and the request param):
- `2`/`3` → hand-rolled inline algorithm bank (via `FUN_10087420` → `FUN_10002c50`)
- `4`/`5` → `FUN_10001670` (outside the scoped candidate set, not yet analyzed)
- `6`/`7` → `GetTickCount()`-seeded random challenge, mixed via byteswap / `+0x6187` /
  rotate / `+0x6f19` / rotate, then routed to standard `CSecurity::SetSeedAndGetKey`
- `0x10` → `CSecurity::SetSeedAndGetKey(uVar6 | 0x1000)`
- **default** → `CSecurity::SetSeedAndGetKey(uVar6)` — the standard GM path, confirmed
  imported from `dllsecurity.dll`, not locally implemented (`FUN_100873b0` is a thin
  bridge; only one call site to the real method exists in the whole 25,809-function
  file, with no definition in-module)

**Layer 2 — hand-rolled algorithm table**, `FUN_10002c50`, is keyed on a 16-bit
algorithm ID read from `*(ushort*)(in_ECX+2)` (sourced from the `CVIT1` seed table).
IDs `0x201`–`0x305` are bespoke inline transforms: LFSR bit-permutation, iterated LCG
multiply-add loops, S-box/table lookups, and embedded key constants. This crypto is
genuinely hand-rolled, not library calls. IDs `0x3f6`/`0x4f6`/`0x4fe` escape to a
different external DLL: `DllTzSale.dll::fnRequestOperation` (not yet analyzed).

**Layer 3 — per-OEM external key-server DLLs**, each reached through its own dedicated
leaf function. The caller above this file decides which function to call (the
"brand switch"), most plausibly by vehicle architecture or `CVIT1` id. This candidate
set alone does not confirm that:

| OEM / purpose | DLL | Export | Caller in `tisvcsv4.dll` | Entry |
|---|---|---|---|---|
| GM (standard) | `dllsecurity.dll` | `CSecurity::SetSeedAndGetKey` | `FUN_100873b0` (bridge only) | `0x100873b0` |
| SAIC | `Seed2Key.dll` | `SAIC_ComputeKeyFromSeed` | `FUN_1006bb50` (lazy loader) | `0x1006bb50` |
| GM 5-byte MAC | `IVCS5B.dll` (config-driven name, not literal) | `RequestOperation` | `FUN_10086d50`, logged by `FUN_1006bbd0` | `0x10086d50` |
| (unclear OEM) | `IECS.dll` (config-driven name) | `getUnlockResponse` | `FUN_10086f90` | `0x10086f90` |
| (unclear OEM) | `IECS.dll` | `getKeyProvResponse` | `FUN_10087140` | `0x10087140` |
| PSA / Stellantis (Opel/Vauxhall) | `ivcspsa.dll` (hardcoded) | `GetPsaKey` | `FUN_10087530` (also branches on host exe being `dps.exe`) | `0x10087530` |
| Shanghai-GM | `ivcssgm.dll` (hardcoded) | `RequestOperation` | `FUN_10087cc0` | `0x10087cc0` |
| Nissan (reflash) | `sesame_GM.dll` → decrypts → `simsim_GM.dll` | `ExtractEncryptedDLL` → `GetKey` (class `CNissanKey`) | `FUN_10049ab0` — a full KWP2000 unlock+reprogram state machine, `'GMPS'`-tagged download block | `0x10049ab0` |
| Legacy algorithm escape | `DllTzSale.dll` | `fnRequestOperation` | inline in `FUN_10002c50` for IDs `0x3f6`/`0x4f6`/`0x4fe` | (inline) |

Two of the loaders (`IVCS5B.dll`, `IECS.dll`) pull their actual module name from a
runtime config/singleton object (`FUN_101bd974` → vtable+0xc) rather than a hardcoded
string. This is a configurable plugin architecture. The literal DLL name in this
binary's import table may not be the only one ever loaded at that call site.

**What this means for research scope:** `Seed2Key.dll`, `sesame_GM.dll`,
`simsim_GM.dll`, `ivcspsa.dll`, `ivcssgm.dll`, `IVCS5B.dll`, and `DllTzSale.dll` are all
real, load-bearing DLLs. Each sits in the actual key-computation supply chain for one
brand or another. The current 13-binary disassembly scope locates and disassembles only
`dllsecurity.dll`, `S84.dll`, and `IECS.dll`. The rest, which includes `IVCS5B.dll`, are
not on disk. They stay outside the 64,105-function disassembly as of the 2026-08-25
session. `S84.dll`'s AES-CMAC (§2 above) is one option among several the platform
supports, not necessarily the one used for this specific vehicle/ECU. This file alone
does not resolve which path a 2024/2025 Chevrolet Silverado uses. It shows only that
the path is almost certainly `dllsecurity.dll` or `S84.dll`, not the SAIC/PSA/Nissan
branches. `FUN_10001670`, `FUN_10002a90`, `FUN_100031c0` (called by algorithm IDs
`0x206`/`0x207`/`0x20a` with embedded key constants) are flagged as follow-up
candidates just outside the scoped 30 functions.

This section is coarser than §2's resolved `S84.dll` CMAC detail for that specific DLL,
and it defers to that detail. This doc keeps the section for one reason. It is the only
existing treatment of the other six OEM dispatch branches and the Layer-1/Layer-2
selector architecture around them.

## 3. Direct T1 level-1 SecurityAccess

The test used live Y175 and Y181B static address-check analysis, with logical tester
F4, target 0x0084, custom TCP framing, and extended session `10 03`. Then `27 01`
yielded 31 all-FF bytes. `27 02` plus 12 zero bytes yielded `67 02`. The test restored
the default session. See
the validated T1 sequence (not bundled: `diagnostics/diagnosticsd_security_access.md`).
NRC `0x10` tests used invalid tester `0x0FA0`. This matches the degenerate MDI2
exchange at the UDS level. It does not prove the exact OBD/gateway/A11 forwarding
chain, arbitrary keys, calibration-write authorization, signature bypass, or root. No
programming write was attempted.

## 4. EEPROM, ADB, ProtoKey, tickets — gate-independence table

| Evidence | Fact and limit | Sources |
|---|---|---|
| Degenerate B+ code | Requires 31×FF seed → 12-zero response → `67 02`. A reported 31B submitted key → `7F 27 13` incorrect length. Not arbitrary content/length/level. | `LIVE_DPS_CAPTURE_ECU80_AUG2026.md` |
| EEPROM B | The Y181 APP stores MEC at `0x0441` (NvM block `0x18`). Offset `0x0A81` belongs to a separate diagnostic-state block. The outgoing MEC can differ from the stored counter. | `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md` §2 |
| VIP S/M | Shared parameterized subsystem; 19-bit accumulation (2–20) ≠ 19 EEPROM flags, universal wire-level behavior, or a direct slot/subfunction map. Full body across Y175/Y177/Y181 refutes the Y177 four-byte-stub theory; 906B size does not identify all wire inputs/secret sourcing. | `../../eeprom/VIP_SECURITYACCESS_SEED_KEY_STATE_MACHINE.md`, `VIP_FIRMWARE_Y177_Y181_COMPARISON.md` |
| ADB S/M | Separate MEC → SoC secure-mode/cert gate: 1–255 reads as bypass; zero/invalid/query failure reads as retained. `persist.gm.adb.secure=1` forces enforcement. UDS seed ≠ ADB auth message. **This row's "1–255 = bypass" reading is one side of the unresolved MEC-semantics question — see [Open Conflicts](#open-conflicts) item 1.** | `../../eeprom/GM_IOK_EEPROM_DUMP_AND_CALIBRATION_TABLES.md` |
| ProtoKey S | 1B request; 17B response = status + 16B key. Full IPC chain traced below in [§5 ProtoKey](#5-protokey--gm_protokey--libpal_securityso-ipc-chain). No key-content crypto found anywhere in the chain; upstream VIP-side producer not thereby characterized. Lifecycle states ≠ UDS levels. | `ANDROID_SIDE_PROTOKEY_TRACE_AUG2026.md` (absorbed, see §5) |
| SBAT manual | Rev 1.12 p17: ECU Bypass Ticket for GMLAN/GMUDS; selected deviceID + binary SBAT from the GM Cyber ticket server, independently of DPS. Target eligibility, disabled checks, lifetime, vehicle binding, and edited-cal acceptance unknown. SBAT bypass indicator values cited by one DPS source: `$4444` = bypass inactive (production), `$0080` = bypass active (authorized) `[U]` — unconfirmed against this doc's own live evidence, kept here only as a cited value pair, not a verified gate reading. | `DPS_User_Guide.pdf#page=17` |
| Other manual functions | p27 Vehicle Key Provisioning = vehicle/gateway message-auth keys; p32 Theft Deterrent Security Code = a separate legacy 4B code; pp34–37 CLI `BYPASS_TKT`/server-results support ≠ ticket/secret recovery. | `DPS_User_Guide.pdf` |
| Development/ticket M | `AllowDevSignedVIP`, development-signed `VIP_APP`/`VIP_BOOT`, and the Signature Bypass Ticket ≠ universal unsigned-cal acceptance. Service names/Android enum IDs/EEPROM MEC are not an interchangeable control mapping. | `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`, `../../platform/ota_update_stack.md` |

## 5. ProtoKey — `gm_protokey` ↔ `libpal_security.so` IPC chain

Absorbed from the retired `ANDROID_SIDE_PROTOKEY_TRACE_AUG2026.md` (2026-08-25
session). This is the headline finding of that doc and the canonical ProtoKey record
for this corpus. The gate-independence table's ProtoKey row above points here and does
not restate it.

**Provenance:** this analysis recovered the real raw `SOC_SYSTEM` partition image
(3.2GB, `firmware/update_packages/Y181/86331654`) and the `SOC_VENDOR` partition image
(466MB, `.../86331650`). It read both images directly with `debugfs`, with no mount
needed (confirmed real ext4 via superblock and `AVBf` AVB footer). This closed a
blocker that had left `gm_protokey` and `diagnosticsd` "permission denied" on every
prior live-device attempt. The analysis extracted two files from `SOC_VENDOR`:
`/vendor/bin/gm_protokey` (21,720B, x86-64 PIE ELF, stripped, 160 functions) and
`/vendor/lib64/libpal_security.so` (135,600B, x86-64 ELF, 509 functions). The source
path `/gmplatform/gm/gmsecurity/vip/private/pal_security.cpp` is embedded in
`libpal_security.so`. The analysis fully decompiled both files.

**`gm_protokey`'s property-write call** (`FUN_001045c0 @ 001045c0`):

```c
void FUN_001045c0(char *param_1)
{
  ...
  iVar1 = property_get("vendor.gm.security.state", local_78, ...);
  if (0 < iVar1) {
    iVar1 = strncmp(param_1, local_78, 0x5c);
    if (iVar1 != 0) {
      property_set("vendor.gm.security.state", param_1);
      __android_log_buf_print(3, 4, "GM_PROTO_KEY",
        "Current security state : %s => %s", local_78, param_1);
    }
  }
}
```

The entire binary contains exactly **four** distinct state-name strings ever passed to
this setter: `"data_locked"`, `"initializing"`, `"warm_reboot"`, `"stopped"`. There is
**no** `"bypassed"`/`"secured"`/`"enforced"`/`"permissive"` string anywhere in the
binary. `vendor.gm.security.state` is a lifecycle/boot-state indicator (has protokey
processing completed, or is data-decryption still gated) — not a direct bypass/
security-outcome flag.

**Full request→response→consumption chain** (`gm_protokey` ↔ `libpal_security.so`'s
`NVipPal`/`CommIPC` transport):

```
gm_protokey main()
  → protokey_pal_register_callback(&FUN_00103a50)   [gm_protokey's callback,
                                                        aka "protokey_pal_set_key"]
    → DAT_00123508 = callback_ptr
    → pal_security_init()                            [libpal_security.so @ 0010f000]
        loops pal_sec_open_ipc_channel() until connected
        → spawns background thread: pal_sec_do_work  [@ 0010d6e0]

pal_sec_do_work()  (background thread loop, while DAT_00123508 != 0)
  → pal_sec_send_protokey_request()  [@ 0010e320]
      CommIPC::writeMessage(ipc_handle, protokey_request_byte, 1)   // 1-byte req to VIP
  → CommIPC::readMessage(ipc_handle, buf, 0x200)                    // blocking read
  → pal_sec_parse_message(buf, len)  [@ 0010e850]
      GATE 1: len == 0x11 (17 bytes: 1 status byte + 16 key bytes) else reject
              ("Wrong protokey size. Expected: %u. Actual: %zu.")
      → pal_sec_check_protokey_status(buf[0])  [@ 0010f4b0]
          GATE 2: switch on VIP's self-reported status byte —
            1 = success (only case returning 0/pass)
            2 = ICUSB not enabled   5 = invalid parameters
            3 = BIS key not valid   6 = ICUSB busy
            4 = protokey gen fail   7 = ICUS key program failed
                                    8 = secret key load failure
            default = "wrong status message"
          any non-1 value → 0xffffffff (fail), loop retries
      if GATE 1 and GATE 2 both pass:
          local_48/uStack_40 = buf[1..16]     // 16 key bytes copied VERBATIM,
                                               // no transform, no check
          (*DAT_00123508)(&local_48, 0x10)    // → calls gm_protokey's FUN_00103a50
          DAT_00123510 = 1                    // "key received" flag

gm_protokey :: FUN_00103a50(key_ptr, key_len)   ["protokey_pal_set_key"]
  __android_log_buf_print(..., "Protokey callback invoked by PAL")
  GATE 3: key_ptr != 0 && key_len != 0   (pointer/length sanity only)
  __android_log_buf_print(..., "Received valid ProtoKey from PAL.")
  → dispatches key via C++ vtable call on a singleton object (DAT_00107d68+0x30)
    (downstream consumer not further resolved — no vold/keystore/fscrypt strings
    found anywhere in gm_protokey, so it is either an internal class or reached
    via a library not covered by the string search)
```

**Headline finding: neither the transport library (`libpal_security.so`) nor the
consuming daemon (`gm_protokey`) cryptographically validates the 16-byte key
material.** Neither checks its content, anywhere in this chain. Three gates exist: (1)
exact message length, (2) the VIP's own self-reported one-byte status code, (3) a
non-null pointer/length check. None inspects the key bytes themselves — no entropy
check, no known-bad-value check, no signature/MAC. **The entire trust boundary between
the VIP and Android collapses to a single byte: the VIP's self-reported status code.**
If the VIP reports `status = 1`, Android accepts whatever 16 bytes follow,
unconditionally.

This does not by itself prove that the EEPROM/MEC bypass forces `status = 1` from the
VIP. That mechanism is VIP-side. See the still-unresolved `FUN_ram_000b67d0` seed/key
state machine in
`../../eeprom/VIP_EEPROM_SBI_READ_PATH_AND_DEFAULT_RESTORE.md`. But it does prove one
thing. The MEC-driven CAN `$27` seed evidence in §3/§4 above already suggests the VIP
can be made to report success for a degenerate/non-genuine key. **If so, then no
independent SoC-side check would catch or reject it.** The Android side is a pure
length/status gate with no cryptographic verification of its own.

No state string in the binary encodes a bypass/permissive outcome. The four states are
lifecycle-only (`initializing`/`data_locked`/`warm_reboot`/`stopped`). Nothing in this
160-function binary, nor in `libpal_security.so`, flips SELinux enforcement.

Supporting evidence from the same source doc: the ramdisk sepolicy grep that motivated
this trace found `vendor.gm.security.state` read by four domains (`gm_authManager`,
`gmConnectionService`, `platform_app`, `system_app`). Two on-disk paths back this —
`/data/vendor/gm/security/` (labeled `gm_protokey_valid_file`) and `/data/gmprotokey/`
(labeled `gm_protokey_system_file`). Separately (and unconnected to the ProtoKey chain
itself), the same pull also recovered `/vendor/bin/diagnosticsd` (426,824 B,
byte-size-matched to prior live enumeration) from `SOC_VENDOR`. This closed a
binary-availability gap for the DoS finding in
`DIAGNOSTICSD_UDS_WORKER_STARVATION_DOS_AUG2026.md`. Separately again, the source doc's
own ramdisk is named `ramdisk.cpio.gz` but is LZ4-compressed, not gzip. This differs
from `GM_INFO37_BOOT_CHAIN_ANALYSIS.md`'s LZ4 note, which concerns the boot kernel
image.

The source doc decompiled `GMAuthManagerService`/`GMAuthTokenService`, the dealer/
Techline ADB-grant mechanism. This mechanism uses AES-encrypted policy, a VIN/CSM-ID
match, an X.509 chain, and OCSP revocation. Its class names are `GMAdbAuth.java`,
`GMAdbPolicy.java`, `GMAdbAuthService.java`, `GMAdbSocketServer.java`,
`GMUpdateCertificate.java`, `GMOcspCheckFrequencyHandler.java`, and
`ClientCertificateRevokedReceiver.java`. It does not read `vendor.gm.security.state`.
This rules it out as the bypass consumer. The three-way Y175/Y177/Y181 `VIP_APP` diff found a
full ~906-byte validator in all builds, no stub (`VIP_FIRMWARE_Y177_Y181_COMPARISON.md` §2).

## 6. Original Y181 provenance [S/C]

ZIP single member, ext4 image, 3,228,360,704B. Build
`W231E-Y181.3.2-SIHM22B-499.3`, Android 12 / API 32, incremental 231. Read-only
selective extraction. Original `DelayedWKSApp.apk`, 21,185,914B: ZIP CRC pass,
byte-identical to the target development copy. Code is therefore exact stock Y181, not
inference from directory name. Originals are immutable. Temp extracts/decompiles
are supplementary and regenerable, not independent samples.

| Image path | Role |
|---|---|
| `/system/priv-app/DelayedWKSApp/DelayedWKSApp.apk` | Update code; CRC/equality checked |
| `/system/framework/framework-res.apk` | APK platform signer anchor |
| `/system/etc/security/production/signingCA.cer` | Production X.509 CA |
| `/system/etc/security/updatekey/platform.pub` | Separate update public key |
| `/system/etc/security/otacerts.zip` | Recovery/update cert bundle |

Regeneration:

- Extract the original ZIP into isolated temp storage.
- Validate ext4/build/CRC/byte equality.
- Read the listed files with `debugfs`.
- Do not mount or modify the image.

## 7. CSM calibration format [C]

All 14 stock containers — payload digest, header RSA, signer-record CA signature — each
pass 14/14 under RSA-2048/e=65537/PKCS#1v1.5/SHA-256. All 14 share one calibration
signer modulus.

| Half-open bytes | Length | Role |
|---|---:|---|
| [30:62], 0x1E | 32 | SHA256(container[858:]) |
| [62:344] | 282 | Custom signer record authenticated by production CA |
| [88:344], 0x58 | 256 | Big-endian signer modulus |
| [344:600], 0x158 | 256 | CA signature over [62:344] |
| [2:600] | 598 | Signed calibration header |
| [600:856], 0x258 | 256 | Calibration signature over [2:600] |
| [858:end], 0x35A | variable | Digest-covered payload |
| 0x368 | — | Inner gzip begins |

Signer record = subject/certificateID/key-not-beforeID/modulus/root signature. It is a
**custom fixed layout, not X.509**. The external CA is X.509. This refutes a "package
format: no RSA, only hashes" claim. It does not prove verifier invocation on every
route.

Verifier:

- Stock inputs, public keys only.
- No signing, output, or modified file.

```python
from pathlib import Path
import hashlib
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
b = Path("<STOCK_CSM_CONTAINER>").read_bytes()
ca_bytes = Path("<ORIGINAL_Y181_PRODUCTION_CA>").read_bytes()
try:
    ca = x509.load_der_x509_certificate(ca_bytes)
except ValueError:
    ca = x509.load_pem_x509_certificate(ca_bytes)
signer = rsa.RSAPublicNumbers(65537, int.from_bytes(b[88:344], "big")).public_key()
assert hashlib.sha256(b[858:]).digest() == b[30:62]
signer.verify(b[600:856], b[2:600], padding.PKCS1v15(), hashes.SHA256())
ca.public_key().verify(b[344:600], b[62:344], padding.PKCS1v15(), hashes.SHA256())
```

Memory-only negative controls. No modified files were emitted:

| Mutation | Payload digest | Header RSA | Record CA signature |
|---|---|---|---|
| Stock | Pass | Pass | Pass |
| Payload byte only | Fail | Pass | Unchanged |
| Payload byte + recomputed digest | Pass | Fail | Unchanged |
| Signed-header byte | Unchanged where applicable | Fail | Unchanged where applicable |
| Embedded-modulus byte | Unchanged | Invalidated | Fail |

## 8. Active calibration path and bench results

Exact stock Y181:

| Method | Observation |
|---|---|
| `SignerInfo.verify()` | Complete 282B read → true; no root-signature verification call |
| `CalSignedHeader.verify()` | `SHA256withRSA`, embedded signer modulus |
| `SignedCalibration.verify()` | Calls signer-record/header/digest operations |
| `DiagnosticInstaller.attach(boolean sbi)` | Package attachment gets literal `false`, not the supplied `sbi` |
| `UpdatePackage.attach()` | Handles manifest/signature/module-part; `Envelop` → `false` |
| Original attach bytecode | Packed-switch `Envelop` → default `false`, not merely a JADX decompile omission |

This analysis inspected parsing and primitive byte order. The Java `Envelop` route is
still not shown accepting a live stream. `integrityonly=true` skips a Java verifier,
but the inspected target call passes `false`. **No evidence establishes an operational
Java signature/root bypass.** These Java observations are distinct from the confirmed
VIP CAN header-verification path below.

- **B:**
  - Stale-digest modified write → TransferExit NRC 72.
  - Digest-correct modified write → TransferData block 01 NRC 72.
  - Cal slots were lost after failed attempts, then restored with stock LTZ.

  NRC 72 = general programming failure, not signature-specific. These tests did not
  isolate the competing explanations (stale per-chunk checksum vs RSA-header gate vs
  native checksum/digest-only). Neither format proof nor a failed write identifies the
  rejecting method.
- **C/S/B, Nov 16:** direct CAN5/CANable stock LTZ and HC writes completed and passed
  restart/readback checks. The HC welcome video was visually confirmed. A stock slot 0C
  container had only one header-signature bit changed. Its XML, digest, length, and
  signed fields stayed intact. Block 01 rejected it with NRC 72. Genuine data passed in
  the same session. A repeat of the original SXM-disable edit, with F0F1 read before
  recovery, yielded **PEC0015**. The matching `VIP_APP` 85759599 reference's header parser at file
  offset 56D50 passes bytes [2:599], signature [600:855], and the signer key to the
  crypto wrapper. Its failed-verification branch sets PEC0015 and returns zero. Caller
  4F1D0 converts that failure to NRC 72 before SoC calibration init. This confirms the
  tested level-01 CAN5 rejection as a signed-header verification failure. Additional
  Nov 16 SXM-disable trials under session 03/05 reproduced NRC 72 with immediate PEC0015
  and successful genuine slot 0C restoration. Engineering-09 was granted but 021E was
  denied before download. These results do not generalize to every build, transport, or
  security profile. The
  [owning verification record](CANABLE_CALIBRATION_BENCH_TRIALS.md#direct-can5-repeat-and-header-signature-rejection-confirmed)
  records hashes, addresses, controls, stock restoration, and limits.
- **S/B, Nov 16, custom acceptance:** separate CAN613/614 development-memory commands
  allowed temporary writes to the two VIP parser marker words. With those words set
  after profile-01 programming entry, the modified SXM-disable slot 0C returned
  `76 01`/`76 02`/`77` and PEC0000. Both RAM words were restored to zero with readback.
  The owner confirmed SXM disappeared from AAOS Radio. This is **not** valid-ticket
  provisioning, key recovery, or an Engineering-09 exemption. A 10.505-second physical
  supply-off cycle then retained SXM disablement, confirmed by the owner with clean
  post-cycle CAN status. See the
  [success record](CANABLE_CALIBRATION_BENCH_TRIALS.md#successful-custom-sxm-calibration-through-can613614).
- **B, Nov 16, projection follow-up:** the same temporary-RAM route accepted a slot 0C
  payload retaining SXM-false and adding CarPlay/Android-Auto feature-enable-false
  overrides. Both blocks/exit were positive, PEC0000, and verifier words were restored.
  The owner confirmed both projection entries disappeared. This candidate has no
  cold-cycle or attached-phone verification yet. See the
  [projection record](CANABLE_CALIBRATION_BENCH_TRIALS.md#carplay-and-android-auto-custom-calibration-accepted).
- **S, Nov 16:** the same parser has an exception for a validated SBA-ticket marker, set
  by signed-ticket validation. It is separate from UDS `27` grants. No valid ticket or
  operational CAN/T1 activation was demonstrated. Signer-record validation precedes
  this header-signature exception.
- **M, native integrity:** per-message additive checksum, XOR `0xA55A`,
  `(sum(body)&0xffff)^0xa55a`. Finalization payload SHA-256. A recomputed lower layer is
  not an authenticity bypass.
- **B, Nov 10, stock:** HighCountry → LTZ, 14 containers, finalize/reset/readback, all-FF
  auth, ADB uid 2000 retained, no MEC action. This refutes a universal ADB/programming
  catch-22 for this configuration. It is not edited-cal acceptance.
- **Conditional format validity:** payload-consistent digest + valid header RSA +
  root-authenticated signer record, plus separate transport/diagnostic-state/framing/
  module/install policies. Modified payload + fixed digest breaks header RSA. The
  matching signer private key could re-sign it **if this path enforced it**. An
  applicable exception could change the requirement. Neither the private key nor an
  applicable custom-cal ticket was demonstrated. Stock signed alternatives are proven.
  Edited acceptance is not.

## 9. APK/OTA signing and shared authority

- **C, APK:** original `framework-res`/`DelayedWKSApp` both pass `apksigner verify`,
  Scheme v3, with byte-identical DER cert and equal RSA-2048 SPKI. Subject CN =
  `GM Code Signature Server`. Issuer CN = `GPD`. Cert signatures verify under the
  production CA. Only these two anchors were compared, not all GM apps. APK leaf ≠ cal
  leaf ≠ target OTA leaf. It also differs from CA/`platform.pub`.
- APK updates/signature privileges require a recognized signer identity/lineage and
  package policy. Another CA-issued cert ≠ platform signer. Signature/privileged
  permissions and SELinux/Binder access remain separate concerns.
- **C/S, OTA:** stored SHA-256 matches the manifest. The RSA-2048/PKCS1v1.5/SHA-256
  manifest signature verifies under the SMD leaf. The leaf cert verifies under the
  production CA. The exact Y181 `Signature.java` selects production/development CA and
  calls `untrusted.verify(trusted.getPublicKey())`: a normal manifest route, established
  — unlike the cal `Envelop` route.
- **B, Y175 harness:** stock cert was accepted. A replacement self-signed cert yielded
  `Err_PublicSigningCert`. This was a manifest probe, not a custom CSM test.
  `Sign Type=NONE` per module ≠ a whole update unverified. Manifest, hashes, signer,
  module, and boot policy remain. `Bypass P/N & Module ID Check` changes identity
  matching, not a proven signing exception. Production USB-notifier/development-cal-
  override (type 2) selection has build/path restrictions. Existence ≠ normal
  production selection.

OTA certificate comparison:

| Cohort | Same complete DER certificate/SPKI within cohort | Artifacts |
|---|---|---|
| gminfo Y181/Y181B | Yes | [S42] [S45] |

The gminfo Y181/Y181B cert verifies under the original Y181 production CA. Actual DER,
SPKI, and signatures were compared, not names alone. APK certs and all 14 CSM signer
records also verify under that CA, with distinct leaf keys.

Other anchors: `updatekey/platform.pub` is a separate RSA-2048, not the APK/platform/cal
CA. The "platform" filename does not establish APK identity. `otacerts.zip` /
`releasekey_secure_boot.x509.pem`: a recovery cert, separate RSA-2048, distinct from the
CA/`platform.pub`. Shared root = issuing authority. The corresponding private key could
affect verifiers that honor it, **conditional on actual trust/policy**. No root/leaf
private key was recovered. No universal private leaf, cross-platform package
acceptance, or Android signer equality follows. Hardware/module/manifest/AVB/GHS/
rollback remain out of scope here.

RSA-1024 hypervisor candidate: parsing/matching public key/function/code use is
pending. This is not a validated, observed RSA-2048 cal-signer recovery.

## 10. Open questions

- Known-secret target vector: resolve normal construction/input mapping, Kscope,
  backend secret boundary.
- The tested Y175 CAN caller/header failure is now identified above (§8). Remaining:
  other transports/builds/profiles, full downstream/root enforcement, and the
  validated-ticket activation path. No custom acceptance was demonstrated there.
- SBAT: establish target issuance/eligibility/binding/disabled checks.
- A matching Y181B OTA leaf does not establish identical native cal code.
  Cross-platform package acceptance/trust policy is untested. These unknowns do not
  authorize new live actions.
- Older compendia:
  - Physical secret storage remains a hypothesis.
  - An encrypted-EEPROM reset-payload interpretation is rejected (see
    `EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md`).
  - No bridge-symbol forwarding attribution holds (see
    `../../diagnostics/ethernet_uds_diagnosticsd.md`).
  - Owner downgrade retests refine the observed rejection stage but do not prove the
    exact rollback-counter layout (see `GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`).

  Indexed sources are not blanket endorsements.

## SecurityAccess seed length = 31 bytes

Seed field = 31 bytes (16B ECUID + 15B challenge). Full seed PDU = 33 bytes (`67 01` + 31).
Key field = 12 bytes. Key PDU = 14 bytes (`27 02` + 12). ISO-TP reassembly of
the raw SPS CAN capture `can_2026-12-04T23-04-09Z.log`
(pass2/E1/uds_from_raw_can.md) confirms this. It shows two independent `27 01`/`27 02` exchanges on radio ID
`14DA80F1`. Seed `67 01` PDU length `0x21` = 33. Seed[0:16] is byte-exact to the EEPROM ECUID
at `0x03A1`. Seed[16:31] is a 15-byte per-request challenge that differs between the two exchanges.
Key `27 02` PDU length `0x0e` = 14. The 32-byte figure (16B ECUID + 16B challenge)
in `MDI2_DPDU_API_PROTOCOL_AUG2026.md` §6 and `DPS_SECURITY_ANALYSIS.txt` §4.3.1 is a
double-count of the same frames. It does not match the reassembled capture.

## Open conflicts

1. **MEC value semantics — ADB gate settled; increment trigger open.** The ADB-gate
   condition is code-verified: any nonzero MEC in `[1,255]` makes `adbd` skip GM's ADB
   client-cert check (bypass/shell granted). MEC 0, a query failure, or MEC ≥256 fail closed
   (cert check enforced). Static evidence is in `eeprom/README.md` lines 42-51. Code verified
   it on 2026-08-26 in `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` §2.3.7. This is a binary condition,
   not graded. So the "244 = production/locked" label in retired `DPS_SECURITY_ANALYSIS.txt`,
   `GM_AAOS_SECURITY_RESEARCH_COMPENDIUM.txt`, and `PROJECT_MASTER_CHECKLIST.txt` is wrong per
   this evidence. `A11_CSM_x80.Txt` reads MEC 244 with ADB accessible. This is not a live
   contradiction. This doc's §4 ADB row and `GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` §2.3.6-7's
   per-unit table (207/227/241/244/0 across Y175/Y181/Y181B) are consistent with it. GM
   CalDef's separate `== 0` production check (0 = production; nonzero = not-production) is a
   distinct consumer of the same byte. It is not conflated with the ADB gate. Code also
   identifies the value's rate of change (VIP_APP `FUN_0009ee42`, file 0x9EE42). When event
   flag `DAT_febd373b == 2`, mirror `DAT_febd83d1 != 0`, and pending `DAT_febe715d != 0xff`,
   the function increments the pending counter (`DAT_febe715d++`, capped 0xff). It then
   applies the pending amount as a decrement `min(mirror, pending)` to the persisted mirror
   `DAT_febd83d1` via `FUN_0009ed2e` (NvM write state machine) → `FUN_0008c85c`. Reset path
   `FUN_0009ec2e` (0x9ec2e) zeroes the pending/event state and mirror staging. One writer
   function, `FUN_0008d99a`, sets the condition `DAT_febd3725 = 2` (`FUN_0009ee42` reads this
   via `FUN_0008ef88` to gate the increment). This writer has two call sites. `FUN_0009c5fc`
   always writes 0, never 2. The other call site is a `jarl` call to `FUN_0008d99a` at
   VIP_APP `0x9c730`. Raw bytes `bf ff 6a 12` byte-verify this call. They carry the `bf ff`
   `jarl` signature. Ghidra also tags it UNCONDITIONAL_CALL to `FUN_0008d99a`. This call site
   is reachable. The region `0x9c658`-`0x9c7e7` is a complete function, not a gap. It has an RH850
   `prepare` prologue at `0x9c658` and a `dispose` epilogue. It gates on an event flag before the
   `jarl`. A direct `jarl` reaches this function from a bit-flag dispatch routine. That dispatch
   routine is itself a registered scheduler task in the task table. The earlier "zero inbound
   references" count was a Ghidra auto-analysis artifact. Ghidra did not resolve the task-table
   pointers and did not propagate the direct call, so it left the region undefined. The evidence is
   static (byte-level RH850 decode of the flat image).
   One narrow gap stays open. The specific increment site inside `FUN_0009ee42` that reads
   `DAT_febd3725` is not matched byte-for-byte, because that address decodes mid-instruction. This
   does not affect the writer-call-site reachability result above.
   Per-unit values (207/227/241/244) reflect each unit's accumulated increment-then-decrement
   count, not a graded lock level.

## Related

- `../../eeprom/README.md`, `../../eeprom/VIP_EEPROM_SBI_READ_PATH_AND_DEFAULT_RESTORE.md`,
  `../../eeprom/VIP_SECURITYACCESS_SEED_KEY_STATE_MACHINE.md` — EEPROM MEC mechanism (byte-level map
  owner).
- `VIP_CONTROL_ANALYSIS.txt` — VIP control-scope/CRC/I2C-access owner.
- `CALDEF_VIP_CALIBRATION_ANALYSIS.txt` — CalDef/VIP calibration-index table owner.
- `CANABLE_CALIBRATION_BENCH_TRIALS.md` — live CAN613/614 custom-write bench-record
  owner. This doc's Ghidra signature-verification trace is deferred there/here
  reciprocally, not duplicated.
- `CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md` — CalSets.db checksum/container RE owner.
- `SELINUX_VENDOR_CALD_ESCALATION_ANALYSIS.md` — `calserviced`/vendor_cald SELinux
  reachability owner.
- `../../platform/security.md` — general SELinux/FBE/CVE/ADB posture owner. It carries
  this doc's ProtoKey IPC-chain result as an outstanding propagation item (see §5 above
  and this doc's ledger).
- `../../platform/ota_update_stack.md`, `../../platform/ota_programming_roles.md` — OTA
  Binder/state-machine and module-role owners. This doc's §9 is signature/trust-specific,
  not restated there.
- `../../diagnostics/diagnosticsd_security_access.md` — live T1 SecurityAccess bench-test
  record owner (§3 above).
- `MDI2_RAW_UDS_BYPASS_GUIDE.md`, `VIP_FIRMWARE_Y177_Y181_COMPARISON.md` — carried
  unchanged. Cited by name/section only (§5, §Open conflicts above).

## Sources and coverage

Source IDs `[S#]` used inline are defined in the reference-link block at the end of this
file. External sources are marked "not in this repository."

### Repository: direct full reads

[S52] [S53] [S54] [S50] [S28] [S55] [S24] [S56] [S25] [S26] [S57] [S58] [S59] [S36] [S60] [S61] [S62] [S63] [S64] [S44] [S30] [S39] [S15] [S65] [S2] [S66] [S6] [S67] [S35] [S68] [S69] [S70] [S71] [S37] [S1] [S72] [S73] [S51] [S74] [S75] [S76] [S77] [S78] [S79] [S80] [S81] [S82] [S83] [S84] [S85] [S86] [S87] [S88] [S89] [S38] [S90] [S22] [S91] [S92] [S93] [S94] [S27] [S95] [S96] [S41] [S97] [S48] [S40] [S98] [S99]

### Repository: counterpart+all differences

[S100] [S101] [S102] [S103]

### External Silverado: direct full reads

[S104] [S105] [S106] [S107] [S108] [S109] [S110] [S111] [S112] [S113] [S114] [S115] [S116] [S117] [S118] [S119] [S120] [S121] [S122] [S123] [S124] [S125] [S126] [S127] [S128] [S129] [S130] [S131] [S132] [S49] [S133] [S134] [S135] [S136] [S137]

### External DPS/library: direct full reads

[S12] [S20] [S34] [S138] [S139] [S14] [S140] [S3] [S141] [S142] [S143] [S144] [S5] [S145] [S21] [S146] [S147] [S19] [S18] [S11] [S148]

### Other external: direct full reads

[S149] [S150] [S151]

### PDFs: 13 paths / 10 unique

Nine text-bearing unique files: all extracted text and all pages were read. Not all
embedded screenshots were OCRed. One image-only hardware-label PDF: OCR relevance
inspection. Duplicate pairs explicit below.

| Source | Pages | Coverage/role |
|---|---:|---|
| [S152] | 11 | Type4 archive tutorial |
| [S153] | 4 | original cache collection |
| [S154] | 4 | archive configuration |
| [S155] | 33 | rev 1.9, 2022-03-14 |
| [S156] | 45 | rev 1.12, 2024-03-11; ticket p17 |
| [S157] | 4 | parallel programming |
| [S158] | 15 | VCAP reader |
| [S159] | 4 | installation only |
| [S160] | 2 | acquisition note |
| [S161] | 2 | Image-only radio/module labels; OCR relevance inspection |
| [S162] | 15 | Byte-identical duplicate of [S158] |
| [S163] | 4 | Byte-identical duplicate of [S159] |
| [S164] | 2 | Byte-identical duplicate of [S160] |

### Captures: 14 paths / 12 unique

Six principal August captures were reassembled in supported TCP representations. Two
duplicate paths were counted once. The remaining six are unique/absence scope, below.

| Source | Status |
|---|---|
| [S8] | radio all-FF seeds only |
| [S9] | radio all-FF seed only |
| [S10] | radio all-FF seeds only |
| [S7] | amplifier programming, radio seed-only DoIP probes |
| [S4] | two accepted radio unlocks and 14 radio downloads |
| [S165] | no radio SecurityAccess/download in decoded representation |
| [S166] | Exact duplicate of [S7] |
| [S167] | Exact duplicate of [S10] |
| [S168] | empty 24-byte capture |
| [S169] | no supported TCP diagnostic representation |
| [S170] | no supported TCP diagnostic representation |
| [S171] | no supported TCP diagnostic representation |
| [S172] | no supported TCP diagnostic representation |
| [S173] | no supported TCP diagnostic representation; not an exhaustive USB decode |

### Code coverage (separate from full-document reads)

| Source | Coverage |
|---|---|
| [S13] | Full source read; current response model and limitations |
| [S23] | Authentication portion through line 271; not the entire file |
| [S174] | Full source read; secondary implementation, not a target known-answer vector |
| [S175] | Lines 1–360 inspected |
| [S176] | First 70 lines only; not counted as full-document coverage |
| [S17] | Lines 5240–5385 inspected |
| [S16] | Lines 4650–4700 and 4775–4855 plus symbol searches |
| [S177] | Full source read; D-PDU event framing |
| [S178] | Full source read; capture transport representation |
| [S179] | Lines 1–260 and 272–280; imported without running main |

### Temporary exact-Y181 decompiles

| Source | Coverage |
|---|---|
| [S181] | Full source read; SignerInfo, CalSignedHeader and SignedCalibration |
| [S182] | Relevant attachment method inspected |
| [S183] | Attachment, type dispatch and verification methods inspected; Envelop switch checked against APK bytecode |
| [S184] | Relevant parsing/type methods inspected |
| [S185] | Normal manifest certificate verification inspected |

### Exact source targets

[S1]: <EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md>
[S2]: <#5-protokey--gm_protokey--libpal_securityso-ipc-chain> — retired; absorbed into this doc's §5 above.
[S3] -- external source, not in this repository.
[S4] -- external source, not in this repository.
[S5] -- external source, not in this repository.
[S6]: `research/gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md` (not bundled)
[S7] -- external source, not in this repository.
[S8] -- external source, not in this repository.
[S9] -- external source, not in this repository.
[S10] -- external source, not in this repository.
[S11] -- external source, not in this repository.
[S12] -- external source, not in this repository.
[S13]: `tools/mdi2_client/mdi2/security_cmac.py` (not bundled)
[S14] -- external source, not in this repository.
[S15]: `platform/vehicle_network.md` (not bundled)
[S16] -- external source, not in this repository.
[S17] -- external source, not in this repository.
[S18] -- external source, not in this repository.
[S19] -- external source, not in this repository.
[S20] -- external source, not in this repository.
[S21] -- external source, not in this repository.
[S22]: <#21-tisvcsv4dll--multi-oem-securityaccess-dispatch-architecture> — retired; absorbed into this doc's §2.1 above.
[S23]: `tools/mdi2_client/mdi2/calibration_transaction.py` (not bundled)
[S24]: `eeprom/README.md` (not bundled)
[S25]: `eeprom/VIP_EEPROM_SBI_READ_PATH_AND_DEFAULT_RESTORE.md` (not bundled)
[S26]: `eeprom/VIP_SECURITYACCESS_SEED_KEY_STATE_MACHINE.md` (not bundled)
[S27]: `research/boot-update-recovery/VIP_FIRMWARE_Y177_Y181_COMPARISON.md` (not bundled)
[S28]: `eeprom/GM_IOK_EEPROM_DUMP_AND_CALIBRATION_TABLES.md` (not bundled)
[S29] -- external source, not in this repository.
[S30]: `platform/ota_update_stack.md` (not bundled)
[S31] -- external source, not in this repository.
[S32] -- external source, not in this repository.
[S33] -- external source, not in this repository.
[S34] -- external source, not in this repository.
[S35]: <CALSETSDB_HAND_EDITING_CHECKSUM_SHA256.md>
[S36]: `tools/mdi2_client/README.md` (not bundled)
[S37]: <CANABLE_CALIBRATION_BENCH_TRIALS.md>
[S38]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — retired; successor listed in the Retired table of research/README.md.
[S39]: `platform/security.md` (not bundled)
[S40]: `research/security/SHELL_ACCESS_ESCALATION_Jun2026.md` (not bundled)
[S41]: `research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md` (not bundled)
[S42] -- external source, not in this repository.
[S43] -- external source, not in this repository.
[S44]: `platform/ota_programming_roles.md` (not bundled)
[S45] -- external source, not in this repository.
[S48]: `research/security/RSA1024_PRIVATE_KEY_GHS_INTEGRITY.md` (not bundled)
[S49] -- external source, not in this repository.
[S50]: `diagnostics/ethernet_uds_diagnosticsd.md` (not bundled)
[S51]: `research/boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt` (not bundled)
[S52]: `README.md` (not bundled)
[S53]: `VERIFICATION.md` (not bundled)
[S54]: `analysis/platform_faq.md` (not bundled)
[S55]: `eeprom/Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md` (not bundled)
[S56]: `eeprom/Y181_VIP_EEPROM_CALGROUP_ACCESS_AND_CANDIDATE_FLAGS.md` (not bundled)
[S57]: `hardware/connectors.md` (not bundled)
[S58]: `hardware/schematics/board_map/README.md` (not bundled) — `hardware/photos/README.md`, relocated; the photo archive README is now this file.
[S59]: `hardware/teardown.md` (not bundled)
[S60]: `platform/boot_chain.md` (not bundled)
[S61]: `platform/emulator.md` (not bundled)
[S62]: `platform/firmware_versions.md` (not bundled)
[S63]: `platform/README.md#retired-paths` (not bundled) — `platform/hardware.md`, retired platform doc (see platform/README.md, Retired paths).
[S64]: `platform/README.md#retired-paths` (not bundled) — `platform/networking.md`, retired platform doc (see platform/README.md, Retired paths).
[S65]: `research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md` (not bundled)
[S66]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `AUG24_25_DOC_REVIEW_CORRECTIONS_AUG2026.md`, retired; see the Retired table in research/README.md.
[S67]: `research/eeprom-calibration/CALDEF_VIP_CALIBRATION_ANALYSIS.txt` (not bundled)
[S68]: `research/boot-update-recovery/CSE_HECI_ORCHESTRATION_ANALYSIS.md` (not bundled)
[S69]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `DOCUMENTATION_REVIEW_AND_CORRECTIONS.txt`, retired; see the Retired table in research/README.md.
[S70]: `research/eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt` (not bundled)
[S71]: `research/eeprom-calibration/DPS_AND_MODIFICATION_LANDSCAPE.txt` (not bundled) — retired; verbatim-migrated into [S70], carried unchanged. See [Open conflicts](#open-conflicts) item 1 for the one still-live citation (§4.3.1).
[S72]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `EEPROM_MAPPING_FABLE_REPORT.md`, retired; see the Retired table in research/README.md.
[S73]: `research/eeprom-calibration/EEPROM_SECURITY_FLAG_TEST_PROTOCOL.md` (not bundled)
[S74]: `research/boot-update-recovery/GHS_FILE_MAP_85098662.md` (not bundled)
[S75]: `research/boot-update-recovery/GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md` (not bundled)
[S76]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `GHS_PRIVACY_CAPABILITY_ANALYSIS.md`, retired; see the Retired table in research/README.md.
[S77]: <#1-sps-radio-seedkey-and-calibration-p> — retired; its §15.9 absorbed into this doc's §1 footnote above.
[S78]: `research/rights-and-roadmap/GM_REMOTE_ACCESS_ANALYSIS.txt` (not bundled)
[S79]: `research/security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md` (not bundled)
[S80]: `research/provenance/INVENTORY.md` (not bundled)
[S81]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `MASTER_REFERENCE.md`, retired; see the Retired table in research/README.md.
[S82]: `research/mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md` (not bundled)
[S83]: `research/mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md` (not bundled)
[S84]: `research/mdi2-bench-sessions/MDI2_RAW_UDS_BYPASS_GUIDE.md` (not bundled)
[S85]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `PROJECT_MASTER_CHECKLIST.txt`, retired; see the Retired table in research/README.md.
[S86]: `research/provenance/PROVENANCE_AUDIT_AUG2026.md` (not bundled)
[S87]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `QUICK_REFERENCE.txt`, retired; see the Retired table in research/README.md.
[S88]: `research/boot-update-recovery/RECOVERY_RAMDISK_RPC_ATTACK_SURFACE.md` (not bundled)
[S89]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `S27_SOC_VALIDATION_BENCH_TEST.md`, retired; see the Retired table in research/README.md.
[S90]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `T1_NETWORK_AND_EEPROM_CAL_CONVERGENCE_AUG2026.md`, retired; see the Retired table in research/README.md.
[S91]: `research/security/UNTRIED_ATTACK_VECTORS.md` (not bundled)
[S92]: `research/README.md#retired-content-folded-into-docs-above` (not bundled) — `UPDATE_PROCESS_ANALYSIS.txt`, retired; see the Retired table in research/README.md.
[S93]: `hardware/interfaces/USB_ADB_SESSION_FINDINGS_2026-10-10.md` (not bundled)
[S94]: `research/eeprom-calibration/VIP_CONTROL_ANALYSIS.txt` (not bundled)
[S95]: `research/eeprom-calibration/canbus_reset/CANBUS_RESET_ANALYSIS.txt` (not bundled)
[S96]: `evidence/reports/forensic_out.txt` (not bundled)
[S97]: `research/security/CVE_ATTACK_SURFACE_ANALYSIS.md` (not bundled)
[S98]: `research/eeprom-calibration/type4_radio_info/README.md` (not bundled)
[S99]: `runtime/known_issues.md` (not bundled)
[S100]: `research/boot-update-recovery/BOOT_CHAIN_ANALYSIS.txt` (not bundled)
[S101]: `research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md` (not bundled)
[S102]: `research/boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md` (not bundled)
[S103]: `research/rights-and-roadmap/AOSP_REPLACEMENT_RESEARCH.txt` (not bundled)
[S104] -- external source, not in this repository.
[S105] -- external source, not in this repository.
[S106] -- external source, not in this repository.
[S107] -- external source, not in this repository.
[S108] -- external source, not in this repository.
[S109] -- external source, not in this repository.
[S110] -- external source, not in this repository.
[S111] -- external source, not in this repository.
[S112] -- external source, not in this repository.
[S113] -- external source, not in this repository.
[S114] -- external source, not in this repository.
[S115] -- external source, not in this repository.
[S116] -- external source, not in this repository.
[S117] -- external source, not in this repository.
[S118] -- external source, not in this repository.
[S119] -- external source, not in this repository.
[S120] -- external source, not in this repository.
[S121] -- external source, not in this repository.
[S122] -- external source, not in this repository.
[S123] -- external source, not in this repository.
[S124] -- external source, not in this repository.
[S125] -- external source, not in this repository.
[S126] -- external source, not in this repository.
[S127] -- external source, not in this repository.
[S128] -- external source, not in this repository.
[S129] -- external source, not in this repository.
[S130] -- external source, not in this repository.
[S131] -- external source, not in this repository.
[S132] -- external source, not in this repository.
[S133] -- external source, not in this repository.
[S134] -- external source, not in this repository.
[S135] -- external source, not in this repository.
[S136] -- external source, not in this repository.
[S137] -- external source, not in this repository.
[S138] -- external source, not in this repository.
[S139] -- external source, not in this repository.
[S140] -- external source, not in this repository.
[S141] -- external source, not in this repository.
[S142] -- external source, not in this repository.
[S143] -- external source, not in this repository.
[S144] -- external source, not in this repository.
[S145] -- external source, not in this repository.
[S146] -- external source, not in this repository.
[S147] -- external source, not in this repository.
[S148] -- external source, not in this repository.
[S149] -- external source, not in this repository.
[S150] -- external source, not in this repository.
[S151] -- external source, not in this repository.
[S152] -- external source, not in this repository.
[S153] -- external source, not in this repository.
[S154] -- external source, not in this repository.
[S155] -- external source, not in this repository.
[S156] -- external source, not in this repository.
[S157] -- external source, not in this repository.
[S158] -- external source, not in this repository.
[S159] -- external source, not in this repository.
[S160] -- external source, not in this repository.
[S161] -- external source, not in this repository.
[S162] -- external source, not in this repository.
[S163] -- external source, not in this repository.
[S164] -- external source, not in this repository.
[S165] -- external source, not in this repository.
[S166] -- external source, not in this repository.
[S167] -- external source, not in this repository.
[S168] -- external source, not in this repository.
[S169] -- external source, not in this repository.
[S170] -- external source, not in this repository.
[S171] -- external source, not in this repository.
[S172] -- external source, not in this repository.
[S173] -- external source, not in this repository.
[S174] -- external source, not in this repository.
[S175] -- external source, not in this repository.
[S176] -- external source, not in this repository.
[S177]: `tools/mdi2_client/mdi2/captured_events.py` (not bundled)
[S178]: `tools/mdi2_client/mdi2/capture_read_transport.py` (not bundled)
[S179]: `tools/mdi2_client/scripts/scratch/radio_cal_decode.py` (not bundled)
[S180] -- external source, not in this repository.
[S181] -- external source, not in this repository.
[S182] -- external source, not in this repository.
[S183] -- external source, not in this repository.
[S184] -- external source, not in this repository.
[S185] -- external source, not in this repository.
[S186] -- external source, not in this repository.
