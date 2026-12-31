# Boot Trust Anchor & Keys

This document is the single owner for the **secure-boot / AVB trust anchor** and its verification
keys. It also owns the **integrity-vs-authentication status of the GHS image that carries them**.
This document also covers these items:

- the CSE/IFWI manifest keys
- the SOC_ABL (`.oemkeys`) key
- the active vbmeta signing key
- the GHS-embedded `current_android_key`
- AVB coverage
- GHS-image authentication
- GHS self-integrity (Gate 1)

Every other document that touches these keys and questions should point here. Those documents
should not restate them.

**Evidence tags:**

- `[C]` confirmed by disassembly/live measurement
- `[S]` static/structural (binary/partition byte analysis)
- `[FW]` firmware-stated string
- `[I]` inferred
- `[U]` unverified hypothesis
- `[X]` external

**Build scope:** IFWI/eMMC/GHS byte facts are **Y175** (8 MiB reconstructed IFWI + full eMMC
user-area dump) unless tagged. SOC Bootloader facts are **Y181/85738845**. GHS string/section facts
cross-check against **Y181/85098662**. VIP_BOOT/HOSTOS/ABL are byte-identical across Y177/Y181
(`firmware_versions.md`). Therefore Y181 key facts are build-general unless noted.

**This doc does NOT own (pointers):**
- Downgrade/anti-rollback mechanism, OEM-key-extraction feasibility → [GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt](GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt)
- libavb/`.vmm1` parser RE, AVB-guard fuzz targets → [VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md](../security/VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md)
- ELK/kernelflinger as a recovery/fastboot environment, lock state, Boot Guard/FPF → [`../../platform/elk_recovery.md`](../../platform/elk_recovery.md), [GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md](GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md)
- GHS hypervisor architecture, `/dev/ghs/*`, VMR grant table → [GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md](GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md)
- Full boot-phase walkthrough (VIP→CSE→ABL→GHS→AVB→AAOS) → [GM_INFO37_BOOT_CHAIN_ANALYSIS.md](GM_INFO37_BOOT_CHAIN_ANALYSIS.md)
- GHS-image tamper as a ranked attack vector → [HARDWARE_HYPERVISOR_ATTACK_VECTORS.md](../security/HARDWARE_HYPERVISOR_ATTACK_VECTORS.md) (mechanism owned here, §9)

---

## 1. Trust-chain order

| # | Stage | Verifies | Root / key source | Tag |
|---|-------|----------|-------------------|-----|
| 0 | SoC fuse / OTP | — (immutable root) | Intel CSE fused keys, Boot Guard/FPF policy digest | `[I]` |
| 1 | Intel CSE (ME/TXE) | ME/ABL images (RSA + SHA-256, SVN anti-rollback) | CSE fused root keys | `[S]` |
| 2 | SOC_ABL / OBB (kernelflinger / ELK) | **loads** GHS; GHS image carries an RSA-2048/SHA-256 sig whose key is in the Boot-Guard OBB/ELK + CSE KM — chain closed (runtime boot-vs-reject test in `## Unverified`) | CSE root → Boot Guard → OBB; OEM "OS Kernel" key | `[C]` |
| 3 | GHS INTEGRITY | Gate 1 self-integrity (§9); Android `vbmeta`+`boot` AVB (RSA-2048/SHA-256, rollback) | `current_android_key` (embedded in GHS image, §6) | `[C][FW]` |
| 4 | AAOS kernel / dm-verity | system/vendor/product (hashtree) | vbmeta descriptors | `[S]` |

- `[S]` GHS does **not** load `bootloader_a`. It directly reads GPT, `misc`, `vbmeta`, and `boot`.
  ABL/firmware necessarily precedes GHS.
- `[I]` The hardware root is a fuse/policy digest, not an arbitrary key read from eMMC.

## 2. CSE / IFWI manifest keys (Y175)

CSE region identity (`evidence/decompiled/ifwi_Y175/README.md`) has these values:

- CSE **TXE gen 3**
- chipset **APL stepping B**
- version **3.1.95.3140** (signed 2023-07-06)
- SVNs **TCB 3 / ARB 7 / VCN 112**
- all partition RSA signatures + module hashes **VALID**

`[S]` The IFWI has six manifest keys (`$MN2` headers @ `0x201074`, `0x205074`, …). The keys are
byte-verified against raw little-endian moduli. All keys are **RSA-2048, exponent 65537**, **bare
public keys** (no X.509):

| Manifest | IFWI offset | Covers |
|----------|-------------|--------|
| SMIP | `0x2010d8` | CSE firmware partition (Manifest-v2) |
| RBEP | `0x2050d8` | CSE firmware partition |
| PMCP | `0x210108` | CSE firmware partition |
| TXE OEM | `0x280080` | CSE firmware partition |
| ISHC | `0x2cb0d8` | CSE firmware partition |
| IUNP | `0x4130f0` | CSE firmware partition |

- `[S]` These `$MN2` manifests authenticate **Intel CSE firmware partitions** (FTPR/RBE/PMC/etc.),
  **not** eMMC content and **not** the GHS image (§8).
- `[S]` The reconstructed 8 MiB IFWI does **not** expose a FIT, Boot Guard Key Manifest (`$KEYM`),
  or Boot Policy Manifest. It is a carved CSE region, not a full SPI. The flash-descriptor region at
  `0x0` is all `0xFF`.

## 3. SOC_ABL / ELK (kernelflinger) and `ghs_abl_update`

| Property | Value | Tag | Source |
|----------|-------|-----|--------|
| SOC_ABL file | `85738845`, ~6 MB (no GM TSS detached package signature; authenticated by Intel CSE/Boot Guard), `ABL.secureboot=1` | `[FW]` | GM_INFO37 §5.2 |
| ABL binary | kernelflinger on efiwrapper (`efiwrapper-03.02-userdebug`), ELF32 x86 base `0x12800000` | `[S]` | ifwi_Y175 |
| Crypto | statically links **libavb** + **BoringSSL** (X509/RSA/ECDSA); `avb_slot_verify`, `avb_rsa`, rollback, public-key rejection, `.oemkeys` section | `[S]` | ifwi_Y175, Y175 analysis |
| ELK `.oemkeys` (inner ELF) | RSA-4096 AVB key blob | `[S]` | INVENTORY.md (`elk_inner.elf`) |
| SOC-Bootloader `.oemkeys` OEM key | **RSA-2048**, modulus `00:d8:04:af:e3:d3:84:6c:7e:0d:89:3d:c2:8c:d3:…`, ELF offset `0xfe8e0` (embedded ELF @ `0x301288`) | `[S]` | GHS_DOWNGRADE §8.3 |

- `[S]` The IFWI ABL ELF (base `0x12800000`) is **byte-identical** to the ABL ELF in `ghs_abl_update`.
- `[S]` `bootloader_a` and `bootloader_b` contain **byte-identical** ABL payloads.
- **`ghs_abl_update` is a firmware-reflash capsule, NOT a runtime boot stage** `[S]`: its IPK payload is
  `0x600000` = 6 MiB, with header CRC `0x3597d84c`, `0x55aa` marker, and **no signature**. The payload is
  byte-identical to the top 6 MiB of IFWI/SPI (`0x200000..0x800000`).
- `[S]` That block is the field-updatable Intel firmware region. It contains these items:
  - `$CPD` @ `0x201000`
  - FTPR @ `0x20e7e0`
  - `$FPT` @ `0x25ccb7`
  - the six RSA-2048 CSE/OEM manifests (§2)
  - the firmware-resident ABL ELF
- `[S]` The name `ghs_abl_update` reflects ABL as its headline component. The payload carries the whole
  updatable firmware block. The capsule is CRC-wrapped only. Authentication of a reflash depends on the
  updater and/or CSE/Boot Guard at next boot. This dump does not reveal which one authenticates it.
- `[C]` ELK/ABL is a fastboot-class bootloader with AVB active, **not** a Linux shell (owned by
  `../../platform/elk_recovery.md`).

## 4. GHS AVB verification (what GHS checks on Android)

`[FW]` GHS contains Android/AVB verification code and error strings for these checks:

- signer-identity match
- vbmeta signature
- signed-boot presence
- boot signature
- rollback index
- key-module presence
- key modulus/exponent match

`[FW]` GHS also contains an Android signature format. It has a **DER certificate parser**
(version/subject/issuer/validity/RSA modulus/exponent).

| Check | Error string |
|-------|--------------|
| Signer identity | `VMM: Error: vbmeta signing key does not match known valid key` |
| vbmeta signature | `VMM: vbmeta: image verification failed!` |
| Signed boot present | `VMM: %s: no signed boot partition in vbmeta.` |
| boot signature | `VMM: Error: Android signature verification failed` |
| Rollback index | `VMM: ERROR: rollback index is too old: %lu in image, but stored is %lu` |
| Key module present | `Android signing key boot module not found` |
| Key modulus/exponent | `Signing key modulus mismatch` / `Signing key exponent mismatch` |

- `[S]` GHS CRC and SHA-1 failure paths are internal image/RAM/metadata integrity checks (see §9).
  They do **not** replace the cryptographic Android checks.
- `[C]` The vbmeta header is **stock upstream libavb**. It has these properties:
  - magic `AVB0` (`41 56 42 30` @ offset 0)
  - header `required_libavb_version` major=1 minor=0 (bytes off4-8/off8-12, BE), that is **1.0** (byte-verified)
  - `avbtool 1.2.0`
  - SHA256_RSA2048
  - `flags=0x00000000` (verification **not** disabled)
  - zero GM-specific fields
- `[C]` The runtime property `ro.boot.vbmeta.avb_version=1.1` is a separate field, not the header version.
- `[C]` The vbmeta magic is distinct from the `\0AB0` misc/BCB A/B-metadata magic.

## 5. Active vbmeta signing key

| Field | Value | Tag |
|-------|-------|-----|
| Algorithm | AVB `SHA256_RSA2048` (RSA-2048 / SHA-256) | `[S]` |
| Public-key SHA-1 | `ccf9677f9683d9fec7dc372a9bc592a11d8e4000` (vbmeta_a/vbmeta_b) | `[S]` |
| Modulus identity | **byte-identical** to the `current_android_key` modulus embedded in GHS (§6) | `[S]` |
| Relationship to ABL `.oemkeys` | **differs** from the static ABL `.oemkeys` blobs examined | `[S]` |

- `[S]` GHS/ABL does **not** trust the key packaged inside vbmeta. It verifies against the separately
  stored `current_android_key` (§6). The modulus of that key matches this one.

## 6. `current_android_key` — the trust anchor, embedded in the GHS image

`current_android_key` is a **static key object that each GHS IPK image bundles inside
itself** (A and B byte-identical). It is **not** an external/eMMC/CSE-supplied key.
At runtime, GHS receives it as a Multiboot module whose origin is the GHS image itself.

File-form of the offsets below `[S]`: offsets in this section are relative to the raw `ghs_isys_a/b.img`
partition (ELF at IPK offset `0x5c`). In that form, key modulus is @ `0xe3ca90` and exponent is @ `0xe3cb90`.
In the wrapped `85098662` SOC_HOSTOS form (ELF at `0x27C`, +0x220 delta), the same objects are key modulus
@ `0xE3CCB0` and signature+modulus @ `0xE3CE20` (see [`GHS_FILE_MAP_85098662.md`](GHS_FILE_MAP_85098662.md)).
The two 256-B moduli are byte-identical.

| Property | Value | Tag |
|----------|-------|-----|
| Location (ghs_isys_a) | object name @ file offset `0xe3ca7c`; 256-B RSA modulus @ `0xe3ca90`; exponent @ `0xe3cb90` = `01 00 01 00` (65537 LE) | `[S]` |
| A/B identity | GHS-A and GHS-B key regions byte-identical | `[S]` |
| vbmeta match | modulus byte-identical to the active vbmeta AVB public key (§5) | `[S]` |
| Container | payload size `0x2658` (9816 B), mapped @ vaddr `0x010dabc8`; **GHS-specific layout, NOT `AvbRSAPublicKeyHeader`**: 256-B **big-endian** modulus, LE exponent (65537), 4-B trailer tag `c6db1950` (purpose unidentified — not modulus CRC32, not AVB `n0inv`). AVB precomputed fields (`key_num_bits`, `n0inv`, Montgomery `rr`) **absent**. | `[S]` |
| On-flash region | the second **`.secinfo`** region (`vaddr 0x10dabc8`, len `0x2658`, **CRC32**-covered by Gate-1 §9) holds the key object | `[S]` |
| Runtime destination | GHS ELF section `.mr_r_mod_android_key`, NOBITS, size `0x1000`, vaddr `0x02201000` (the runtime map target; NOBITS/unchecked; key bytes live in the `.secinfo`/IPK payload, not this section) | `[S]` |
| Second embedded key | at payload offset `0x170`: apparent **RSA-4096** (512-B modulus, exponent 65537 @ payload `0x370`, then zero padding). Not the AVB key; role uncharacterized (possibly a second/OEM trust root) | `[S]` |

- `[S]` The **sole** proof that this equals the active vbmeta key is the byte-identical 256-B modulus
  plus matching exponent. No derived-field check adds to it (AVB precompute fields are absent).
- `[C]` `ProcessMultibootBootModules()` is **suggestive** of the GHS-side consumer/parser. Its full
  call graph is **not** recovered. The call graph does not yet prove which path consumes this
  module. The path is the **AVB path** (`avb_slot_verify`) or the legacy Android-signature path. The copy-or-map
  routine is not yet recovered.

## 7. AVB coverage (vbmeta_a descriptor inventory, Y175)

`[S]` The full enumeration of vbmeta_a shows **15 descriptors**:

| Type | Count | Covers |
|------|-------|--------|
| Property | 10 | fingerprint `gm/full_gminfo37_gb/gminfo37:12/W213E-Y175.5.2-SIHM22B-383.1`, `security_patch 2024-05-05`, etc. |
| HASH | 2 | `boot` (35,112,960 B, sha256), `acpio` (sha256) |
| HASHTREE | 3 | `product`, `system`, `vendor` (dynamic/super partitions) |

- `[S]` vbmeta contains **NO descriptor** for `ghs_isys` (nor `bootloader`, `misc`, or any `ghs_*`
  partition). **Therefore the Android AVB chain does not authenticate GHS. GHS is the AVB verifier,
  never an AVB-verified image.**

## 8. GHS-image authentication (is the verifier itself verified?)

The GHS image carries a cryptographic signature rooted in the Boot-Guard chain. The signature
block is an appended RSA block in the image tail, `0x98` bytes past the `0xe3cb68` image end.
The findings below are each re-derived from raw bytes:

> 1. **A valid RSA-2048 / SHA-256 / PKCS#1-v1.5 signature over GHS exists** `[C]`. The layout in the IPK
>    image is:
>    - signature @ `0xe3cc00` (256 B)
>    - modulus @ `0xe3cd00` (256 B)
>    - exponent `65537` (LE) @ `0xe3ce00`
>
>    The block ends at `0xe3ce04`. This is exactly the length of the stripped `payload.bin`
>    (14,929,412 B). Verification of `s^e mod n` (both big-endian) yields a well-formed PKCS#1 v1.5 pad
>    with the SHA-256 OID and embedded digest `7b02d1b7…113ed39db`. This digest equals
>    **`SHA256(image[0:0xe3cb98])` exactly**.
> 2. **The signing key is the OEM "OS Kernel" key, and it lives in the Boot-Guard-authenticated SPI
>    OBB** `[S]`. Key fingerprint `SHA256(reversed_modulus ‖ LE_exp)` = `e99d2f48…579beab7` (the GBUR
>    OEM "OS Kernel"/usage-0x27 key). The same modulus is embedded in the SPI **OBB/ELK @ `0x114000`**
>    (OBBP whole @ `0x114040`). Its fingerprint is in the **CSE FTPR Key Manifest @ `0x60354`**. It
>    is **absent** from IBBP and **absent** from the mutable eMMC ABL (`find_oskey.py`).
>
>    So the GHS verifier's key is chained to the hardware root (CSE Boot Guard → OBB). It is not held in
>    a rewritable eMMC stage. **The trust chain is closed**: there is no mutable intermediate that both
>    loads GHS and carries the key to check it.
> 3. **Signature-coverage of the flipped byte** `[S]`. The signature byte at `0xe3cc00` has these
>    properties:
>    - It is **outside** the IPK header CRC `[0:24]` and body CRC `[28:0xe3cb94]` ranges (both still
>      self-check to 0 when it is flipped).
>    - It is in **no** `.secinfo`/loaded region.
>    - **No** recomputable stored digest covers it (exhaustive SHA-256/SHA-1/CRC32-MPEG2/zlib search
>      over every signature-covering range found none).
>
>    The only construct a flip of that byte invalidates is the RSA signature's math. The call-graph pass
>    found no RSA-verify routine over GHS on the captured ABL/IAS path. This is consistent with a verifier
>    in the uncaptured upstream CSE/Boot-Guard/OBB stage. The SPI flash-descriptor reads all `0xFF`. RPMB
>    is not dumped. The one-byte-sig-corrupt differential boot test (boot-vs-reject outcome) is in
>    `## Unverified`.
>
> A modified `ghs_isys` can pass the recomputable Gate-1 self-integrity (§9). It does not satisfy this
> OBB-rooted RSA signature without the OEM private key or a verifier logic bug (pillar 3). A recomputed
> Gate-1 trailer leaves the signature invalid. Whether a signature-invalid image is rejected at runtime
> is in `## Unverified`. This signature does not cover the fastboot/RAM-boot path (ELK, ACRN, custom
> kernel). Signature-block layout: GBUR.

---

**Negative findings / scope limits `[S]` (from the available eMMC/IFWI).** These findings bound what the captured
data shows. The appended-tail RSA signature in §8 above is the GHS image's authenticator. It is not a
sibling-partition or stored-cleartext-hash construct.

- **IPK header checksum** `[S]`: the `ghs_isys` IPK header carries a **checksum `0x5fffc6f3`**.
  - The checksum is 32-bit.
  - It does not reproduce as standard CRC32 over the obvious ranges.
  - A 32-bit value is not a cryptographic authenticator.
  - ELF starts at IPK offset `0x5c`.
  - On-eMMC Gate-1 integrity is CRC-only.
  - The cryptographic authenticator is the appended RSA signature (§8), not this checksum.
- **ABL is the loader but no GHS-verification evidence** `[S]`:
  - The `ghs_isys` type GUID `2568845d-2332-4675-bc39-8fa5a4748d15` appears in ABL (eMMC + firmware)
    only inside ABL's static **GPT partition-type/name table**. This proves ABL *knows* the partition,
    not that it *verifies* it.
  - ABL carries full crypto:
    - AVB
    - `avb_rsa`
    - RSA/ECDSA self-tests
    - X.509
    - `Secure Boot Error - bad image path`
    - `ABL.secureboot=1`
    - Boot-Guard Integrity Intel/Non-Intel Key
  - **No expected hash for `ghs_isys`** is in ABL tables. The whole-GHS SHA-256 is **not stored**
    anywhere in the IFWI.
  - `VerifyMR8onRAM` was examined and **rejected** as evidence. Its neighbors are LPDDR4
    memory-training strings. "MR8" = DDR Mode Register 8, not an image check.
- **IFWI crypto-coverage traced** `[S]`:
  - `$MN2` manifests → CSE firmware (§2)
  - CSE BXT IVB / Concatenated Manifest Hash Integrity keys → Boot Guard over Intel manifest hashes
  - Integrity/Confidentiality Intel/Non-Intel keys (adjacent to `rpmb_key`, `oem_sign`, `rot.key`,
    `rot_key_man`, `/home/mca` EOM flow) → CSE secure-storage/RPMB (HMAC+confidentiality), **NOT**
    image-verification. This item was checked specifically because "Integrity" could be mistaken for
    Green Hills INTEGRITY. It is not.
  - ABL AVB/`avb_rsa`/X.509 → vbmeta → boot+acpio (excludes `ghs_isys`)
  - **ABSENT** from IFWI:
    - any stored SHA-256/signature of `ghs_isys`
    - `$KEYM`/Boot-Policy/FIT
    - any SBL/FSP/OsLoader/Multiboot image-verification stage (SlimBoot/OsLoader/FSPH all absent)
  - The component that loads `ghs_isys` is not in this image.
  - The flash descriptor at `0x0` is all `0xFF`.
- **Detached-signature search** `[S]`: the search covered these GHS digests, each in SHA-256 **and**
  SHA-1 (**116 patterns**):
  - whole 64 MiB partition
  - IPK image (`0..0xe3cb68`)
  - ELF payload
  - all **55 ELF LOAD segments ≥ 4 KiB**

  The search covered these places:
  - `misc`
  - `vbmeta_a/b`
  - `ghs_storage`
  - `metadata`
  - `persistent`
  - `teedata`
  - `config`
  - `boot_a`
  - `ghs_log`
  - `update_cache` (~2 GiB OTA staging)
  - both IFWI mappings

  **No match anywhere.** A signed manifest normally stores the hash of the covered component in
  cleartext (as AVB and Boot Guard BPM do). So this is a third independent line of evidence that no
  detached hash/signature over GHS exists in the captured data.
- **Blind spots** `[S]`:
  - The search skipped `super` and `data` (by choice).
  - A raw RSA/ECDSA signature that stores no cleartext hash is not greppable.
  - **RPMB is not captured** (`emmc_rpmb_data.bin.partial` = 0 bytes). The one
    authenticated/replay-protected store is unexamined.
- **Not in captured data** `[S]`: the full SPI flash (flash descriptor, IBB/IBBL or SBL loader stage,
  Boot Guard FIT/KM/BPM region) and a pre-GHS boot trace. See `## Unverified`.

## 9. GHS self-integrity (Gate 1) and tamper analysis

`[C]` A disassembly of the GHS self-check shows it is x86-64. The ELF is **mislabeled `EM_386`**. A
reader must decode it as 64-bit. GHS protects its own image with two layered, per-region checks. The
checks run over **both** the on-flash image and the loaded RAM copy:

| Check | Routine (vaddr) | Compare | Failure string |
|-------|-----------------|---------|----------------|
| CRC32 | `0x22454c` (bitwise MSB-first, runtime polynomial) | vs 4-B trailer at region end (`0x224593`: `cmp dword [r14+r13-4], eax`) | `CRC error in FLASH, failing` |
| SHA-1 | table `__ghs_sha1digests` | vs expected per-region digest | `SHA-1 hash error in FLASH/RAM, failing` |

- Covered regions = the **`.secinfo` section** (@ vaddr `0x244000`). It is a linked list of **190**
  named descriptors (e.g. `.romstart` @ `0x200000`). Each descriptor gives `{address, length}` and a
  method. The verify routine walks the list (head @ vaddr `0x244168`). The per-region SHA-1 digest
  pointer is at descriptor `+0x28`.
- Full per-region table: [`../../evidence/decompiled/ghs_isys_a_secinfo_region_map_Y175.txt`](../../evidence/decompiled/ghs_isys_a_secinfo_region_map_Y175.txt).
- `[S]` **Coverage breakdown (190 regions):**
  - 52 CRC32 + 24 CRC32+SHA1 = **76 regions file-checked**
  - **89 NOBITS/runtime** (RAM-only, no file bytes to check on flash)
  - **25** zero-length markers
- `[S]` The stronger CRC32+SHA1 covers `.rsyscall`, the pristine `.rom.*` per-task data copies,
  `.boottable`, and a few rodata regions. Code/rodata get CRC32 only. The RAM-side check at runtime uses
  the CRC32+SHA1 `.rom.*` pristine copies as the reference for each task's writable `.data`.
- `[S]` The `current_android_key` container (§6) is the **second `.secinfo` region** (`vaddr
  0x10dabc8`, len `0x2658`, CRC32). So the on-flash key object **is** inside Gate-1 CRC32 coverage.
  Its runtime copy `.mr_r_mod_android_key` (`0x2201000`) is NOBITS/unchecked. Per §9, a deliberate
  editor can still recompute the CRC32 trailer of that region. So the coverage adds detection, not
  authentication.
- Enforcement is real. Any mismatch loads the error string, logs it (`0x225a7b`), and calls a fatal
  handler (`0x21db20`) that halts. The check catches a corrupted or naively patched image at boot.
- **Gate 1 is integrity, not authentication** `[C]`: every reference value it compares against is
  **unsigned data embedded in the same image**. These values are:
  - the region-descriptor list
  - per-region CRC32 trailers
  - the `__ghs_sha1digests` table
  - the IPK header checksum `0x5fffc6f3`
- No signature or asymmetric verification is on the self-check path. The only RSA/ECDSA in GHS is
  downstream AVB and the TEE/keymaster. Neither is reachable from these checks.

**Tamper consequence** `[S]`: an actor with `ghs_isys` write access can modify GHS (add/alter a
function, disable an internal check). The actor can pass Gate 1 by any of these methods:

1. Recompute the affected region's CRC32 trailer + SHA-1 digest + the IPK header checksum.
2. Edit the region-descriptor list to exclude the modified bytes or unlink a node.
3. NOP the fatal-halt call / flip the compare branches.

None of these touch `current_android_key` or any downstream AVB check. So **Android verified-boot state
remains valid while the verifier itself is modified.** Gate 1 provides **no** resistance to a deliberate
editor.

Whether a tampered image would execute reduces entirely to the upstream GHS-image authentication. Per
§8, that authentication **exists**: an OBB-rooted RSA-2048/SHA-256 signature over
`image[0:0xe3cb98]`. A recomputed Gate-1 trailer does **not** satisfy that signature. So passing Gate 1
is necessary but not sufficient. A tampered image also needs the OEM private key or an OBB-verifier
logic bug. The boot-vs-reject differential test of this enforcement is in `## Unverified`.

## 10. Rollback / anti-downgrade key-state (pointer)

- `[FW]` `vbmeta.rollback_index = 0` in both Y177 and Y181 ⇒ not the enforcement lever.
- `[C]` GHS keeps its own rollback counter in `misc` (vda9). Y181→Y177 was written to the inactive
  slot. GHS verification rejected it. A/B fell back (owner-tested FAILED).
- Full mechanism and OEM-pubkey-extraction feasibility → [GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt](GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt).

## 11. Established conclusions

1. `[S]` The chain is not CRC-only overall. IFWI/CSE, ABL, and GHS all contain cryptographic
   verification (RSA/SHA-256) **downstream**. See §8–§9 for where only CRC/SHA-1 integrity (not
   authentication) is present.
2. `[S]` GHS verifies Android/vbmeta against `current_android_key`. Its modulus is **byte-identical**
   to the active vbmeta signer. The key is **embedded in the GHS image**, not externally supplied.
3. `[S]` The embedded modulus is present **only** in the GHS A/B images — not in `bootloader_a/b`,
   `ghs_storage`, `persistent`, or either IFWI mapping.
4. `[S]` Android AVB covers `boot`+`acpio` (hash) and `product`/`system`/`vendor` (hashtree). It does
   **not** cover `ghs_isys`/`bootloader`/`misc`/`ghs_*`. GHS is the verifier, not an AVB-verified image.
5. `[C][S]` The GHS image is cryptographically signed. The signature is an appended
   RSA-2048/SHA-256/PKCS#1-v1.5 signature over `image[0:0xe3cb98]` in the image tail (sig @ `0xe3cc00`,
   modulus @ `0xe3cd00`, exp 65537). The signing modulus (OEM "OS Kernel" key, fp `e99d2f48…`) is in the
   Boot-Guard-covered SPI OBB/ELK (@ `0x114000`) + CSE FTPR Key Manifest (@ `0x60354`). It is not in the
   mutable eMMC ABL. The chain is closed. The verify instruction is not on the captured ABL/IAS path
   (consistent with the uncaptured upstream CSE/Boot-Guard/OBB stage). The boot-vs-reject
   one-byte-sig-corrupt differential test is in `## Unverified`.
6. `[S]` `ghs_abl_update` is a firmware-reflash capsule for the top 6 MiB SPI/IFWI (CSE + ABL region),
   not a runtime boot stage.
7. `[C]` GHS Gate-1 self-integrity (per-region CRC32 + SHA-1, flash+RAM, halt-enforced) is entirely
   **unsigned/recomputable**. It is tamper **detection**, not authentication. It gives no resistance to a
   deliberate editor with `ghs_isys` write access.
8. `[S]` No evidence in the analyzed eMMC or IFWI identifies **RH850 (VIP)** as the key source.

## 12. Open questions and theory *(unverified — not settled fact)*

TXE gen3 / Boot Guard security-posture — external advisories `[X]` (cited facts):
- INTEL-SA-00086 (TXE 3.0.x, CVE-2017-5705..-5712) is fixed by TXE 3.1.50.2222. The unit TXE 3.1.95.3140 is above the fix threshold.
- INTEL-SA-00391 / CVE-2020-8705 (Boot Guard S3-resume bypass) is fixed in CSME/TXE 3.1.80. The unit 3.1.95.3140 is above 3.1.80.
- No public document that describes Apollo Lake Boot Guard FPF enforcement modes (Measured/Verified/Disabled) was located.

These items are unresolved. See `## Unverified`:

- GHS-IPK RSA-verify instruction location
- OBB RSA-verify routine disassembly
- Boot Guard FPF/fuse mode
- code-level proof that `avb_slot_verify` vs the legacy Android-signature path consumes `current_android_key`
- the routine that maps the key into `.mr_r_mod_android_key`
- the role of the apparent RSA-4096 key at payload `0x170`

## 13. Unverified

- GHS 1-byte sig-corrupt differential A/B boot test (boot-vs-reject outcome):
  - The stock image boots AAOS.
  - An image with one flipped byte at signature offset `0xe3cc00` rejected to fastboot.
  - Needs: the preserved runA/runB USB-enumeration captures (`runA_capture.txt`/`runB_capture.txt`, not in the repo) or a cold-boot UART of a flipped-byte GHS flash.
  - The signature's existence, coverage, and OBB-rooted key (§8) are byte-verified. Only the boot-outcome test lacks a preserved capture.
- Items that need a full SPI dump (IFWI flash-descriptor region reads `0xFF`) or a pre-GHS boot trace:
  - location of the GHS-image RSA-verify instruction (not on the captured ABL/IAS path)
  - disassembly of the OBB RSA-verify routine
  - exact Boot Guard FPF/fuse mode
- Items that need code-level proof:
  - whether `avb_slot_verify` (vs the legacy Android-signature path) consumes the `current_android_key` module
  - the copy/map routine into `.mr_r_mod_android_key`
  - the role of the second embedded apparent RSA-4096 key at payload `0x170`

## Provenance / sources

- Y175 IFWI (8 MiB reconstructed, SPI window `0xFF800000`) + full eMMC user-area dump. CSE unpack in
  `evidence/decompiled/ifwi_Y175/`. GHS Gate-1 / key-object / AVB-coverage byte analysis: 2026-11-20.
- GHS `85098662`, SOC Bootloader `85738845` (Y181): `GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`,
  `GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md`, `BOOT_CHAIN_ANALYSIS.txt`, `INVENTORY.md`.
- Live Guest exposure (`AndroidKeyVMR`, 256-B RSA-2048): `USB_ADB_SESSION_FINDINGS_2026-10-10.md`.
- GHS string table: `evidence/decompiled/ghs_str.txt`. Boot-phase context: `GM_INFO37_BOOT_CHAIN_ANALYSIS.md`.
