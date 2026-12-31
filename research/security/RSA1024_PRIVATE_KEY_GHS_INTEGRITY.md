# RSA-1024 Candidate — GHS INTEGRITY Hypervisor Image

This is a false-positive automated-scan candidate. It is not a recovered calibration-signing key and it is not a
private key. The bytes at both reported offsets (dec 12924442 = `0xc5361a`, and `0xC53DBA`) are
keymaster ASCII string-table text (`ALGORITHM_EC`, `.key_material_size`). They are not DER. The 609-B
sha1 at 12924442 is `f4e716d0…`. It is not the reported candidate sha1 `78d9a50f`. A runtime function
and a signer relationship do not apply.

## Host artifact

| Field | Value | Evidence |
|---|---|---|
| File | `ghs_integrity.elf` (SOC_HOSTOS) | update_packages/*/85098662 |
| File ID | 85098662 | GHS_FILE_MAP_85098662.md:30 |
| File size | 14,929,956 B (0xE3D024) | GHS_FILE_MAP_85098662.md:30 |
| ELF header class | 32-bit x86 in e_ident; code is x86-64 (`movabs`/REX prefixes, string `crt_x64.86`) | binary strings/disassembly |
| Cross-version identity | 85098662 byte-identical across Y175/Y177/Y181/Y181B, sha256 `317ae85c…535ed3` | GHS_FILE_MAP_85098662.md:30; BOOT_TRUST_ANCHOR_AND_KEYS.md |
| Candidate location | embedded within the hypervisor image (`85098662`), not a separate partition | binary layout |

The file `research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md` owns the signing and key facts for this image.
That file and `GHS_FILE_MAP_85098662.md` own the active AVB RSA-2048
trust-anchor layout.

## Scan candidate

| Field | Value |
|---|---|
| Reported type | RSA-1024 private-key candidate (false positive) |
| Reported size | 609 B |
| Reported offset | decimal 12924442 = `0xc5361a` (`0xC53DBA` cited elsewhere disagrees) |
| DER/private-key parse | refuted — bytes at `0xc5361a` = `ALGORITHM_EC\0/home/mal/…`, at `0xC53DBA` = `.key_material_size`; ASCII keymaster string-table, not DER |
| Candidate sha1 check | 609-B sha1 at 12924442 = `f4e716d0…` ≠ reported `78d9a50f` |
| Public-key match in corpus | n/a (not a key) |
| Usage in decompiled code | not located |
| Relationship to stock CSM RSA-2048 signers | none (stock verification uses RSA-2048) |

Evidence: `update_packages/Y181/85098662` bytes at dec 12924442 / `0xC53DBA` (keymaster ASCII
string-table, not DER). An independent check re-verified this (FINAL_LEDGER_v2.tsv D2b-010 VERIFIED).
Independent stock CSM verification uses RSA-2048 signers
(`research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`). No relationship to this
candidate was established.

## Unverified

None. The candidate is refuted as a false positive (keymaster string-table bytes, not DER;
offset resolved to `0xc5361a`). Therefore no key parse, runtime function, or public-key match applies.
