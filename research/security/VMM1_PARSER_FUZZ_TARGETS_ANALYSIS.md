# `.vmm1` / `elk_inner.elf` AVB Parser Analysis

**Scope.** This document covers the AVB/vbmeta parser (libavb) for the gminfo37 GHS INTEGRITY
image (`85098662`, `SOC_HOSTOS`): vbmeta header ground-truth, and the reverse-engineering of
libavb integrity-guard functions located in `elk_inner.elf` (kernelflinger).

Owner docs (not duplicated): rollback/downgrade policy —
`../boot-update-recovery/GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt`; A/B misc struct, vbmeta flow,
boot-image header — `../boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md`,
`../boot-update-recovery/BOOT_CHAIN_ANALYSIS.txt`; ELK boundaries / RE tool-setup history —
`../boot-update-recovery/GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md`; trust anchor / 85098662 bitness
of GHS self-check code — `../boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md` §9.

## 0. Artifact facts (firmware analysis)

- `.vmm1` section strings match AOSP `libavb` (`tools/analysis-scripts/avb_audit.py` marker set;
  `evidence/decompiled/vmm1_decomp.txt`: `VMM: vbmeta bad header: descriptors outside data block`,
  `VMM: ERROR: rollback index is too old: %lu in image, but stored is %lu`).
- `.vmm1` ELF container class: `ELFCLASS32`/`EM_386` (32-bit x86), read at file offset 636 of
  `85098662` (`e_ident[CLASS]=01`, `e_machine=03 00`); coherent 32-bit decompile in
  `evidence/decompiled/vmm1_all.c` (CONCAT44 dword-pair idiom).
- AVB chain: magic `AVB0`, version 1.1, alg_type 1 = SHA256_RSA2048 (2048-bit key)
  (`GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt:606,633,737`).
- `rollback_index` at header offset 0x70 (matches standard `AvbVBMetaImageHeader`).
- Partition/image sizes stored in 512-byte sectors, converted by `<<9` (`0x200` literals at
  `vmm1_all.c:4558,4574`).
- A/B metadata (misc `vda9`, struct @ 0x800): magic + version + per-slot
  `{priority, tries_remaining, successful_boot}` + crc32 (CRC only, no cryptographic signature).

### `AvbVBMetaImageHeader` (256 bytes, big-endian fields)
| Off | Size | Field |
|---|---|---|
| 0x00 | 4 | magic `AVB0` |
| 0x04 | 4 | required_libavb_version_major |
| 0x08 | 4 | required_libavb_version_minor |
| 0x0C | 8 | authentication_data_block_size |
| 0x14 | 8 | auxiliary_data_block_size |
| 0x1C | 4 | algorithm_type |
| 0x20 | 8 | hash_offset |
| 0x28 | 8 | hash_size |
| 0x30 | 8 | signature_offset |
| 0x38 | 8 | signature_size |
| 0x40 | 8 | public_key_offset |
| 0x48 | 8 | public_key_size |
| 0x50 | 8 | public_key_metadata_offset |
| 0x58 | 8 | public_key_metadata_size |
| 0x60 | 8 | descriptors_offset |
| 0x68 | 8 | descriptors_size |
| 0x70 | 8 | rollback_index |
| 0x78 | 4 | flags (HASHTREE_DISABLED / VERIFICATION_DISABLED) |
| 0x7C | 4 | rollback_index_location |
| 0x80 | 48 | release_string |

`AvbDescriptor`: 0x00 tag (8), 0x08 num_bytes_following (8, must be `% 8 == 0`).
Android boot image header (`BOOT_CHAIN_ANALYSIS.txt:425`): `ANDROID!`@0x00, kernel_size@0x08,
kernel_addr@0x0C, ramdisk_size@0x10, second_size@0x18, tags@0x20, page_size@0x24,
header_version@0x28.

## 1. Runtime parser location (verified)

`.vmm1.rodata`/`.vmm1.data` contain only 2 of the 24 standard `libavb` guard-marker strings
(the two vbmeta/rollback strings in §0). The rest are absent, and both present strings have zero
code-side cross-references across the 14.9 MB image `[V]`. `evidence/decompiled/elk_strings.txt`
(from `elk_inner.elf`, kernelflinger) contains the full guard-string set. This set includes
`"Overflow when adding values."` and the embedded source path
`hardware/intel/kernelflinger/avb/libavb/avb_vbmeta_image.c` (16 AVB matches vs 2 in
`.vmm1.rodata`) `[FW]`. `elk_inner.elf`, not `.vmm1`, holds the actively-referenced libavb
implementation.

Reconstruction basis: `elk.asm` (287,490-line `objdump -d -M intel` of `elk_inner.elf`, elf32-i386
base 0x12800000), imported as `x86:LE:32:default`. The reconstructed buffer matches that listing
byte-for-byte. The `elk.bin` source symlink is broken. `elk_inner.elf` (elk.bin offset 0x22C)
is kernelflinger + libavb + BoringSSL + `.oemkeys` RSA-4096 (`research/provenance/INVENTORY.md:21`).
`elk.asm` decompiles its full function set (reported 2,293 functions).

## 2. Confirmed guard functions in `elk_inner.elf` (verified from elk.asm)

| Function | Address | libavb identity | Structural confirmation |
|---|---|---|---|
| `FUN_128da780` | 0x128da780 | `avb_descriptor_validate_and_byteswap` | `test al, 0x7` = `num_bytes_following & 0x07` divisibility-by-8 check; byteswap via two `FUN_128d5a00`/CONCAT44 calls; 5 call sites, one in `avb_descriptor_foreach`-shaped loop |
| `FUN_128d5bc0` | 0x128d5bc0 | `avb_safe_add_to` | add-with-carry on two 32-bit halves; return = 64-bit `new_value >= original_value` compare |
| `FUN_128d6b60` | 0x128d6b60 | `avb_vbmeta_image_verify` | `length < 0x100` header-size check; `AVB_MAGIC` memcmp; block-size `& 0x3f` multiple-of-64 check; two consecutive calls to `FUN_128d5bc0` @0x128d6d47 and @0x128d6d69 (total-size `avb_safe_add`/`avb_safe_add_to`); algorithm-type branch (1-3 SHA256, 4-6 SHA512); hash memcmp; RSA-verify call |

All three guards are present. They structurally match upstream `libavb` (`% 8` divisibility, safe-add
overflow check, full vbmeta verify path). These functions show no weakening.

Isolation method (`avb_safe_add_to`): a structural search over `elk.asm` for `add`+`adc`+overflow-jcc
shapes found 15 candidates. The search ruled out all of them (SHA-update counters, bignum clamps,
UEFI page-table arithmetic, GPT bound checks, a disk-I/O LBA check). It then isolated
`FUN_128d5bc0` by its defining trait: the function compares the post-add sum against its own pre-add value.

## 3. Version enforcement (verified static; inference marked)

`FUN_128d6b60` enforces libavb major==1 and a compiled-in minor of 1 (it checks the image
`required_libavb_version_minor` against 1). `elk_inner.elf` (kernelflinger, early-boot verifier)
enforces libavb 1.1. A live `/cache` dump (Y181.3.2) shows `ro.boot.avb_version=1.2` and
`ro.boot.vbmeta.avb_version=1.1` — the vbmeta prop matches the kernelflinger-enforced value.

## Unverified
- `avb_safe_add_to` arithmetic empirically correct (Python re-implementation, 0 mismatches / 200,100 cases) — dynamic test; harness/results not on disk — needs: retained harness + output.
- `.vmm1.text` / `.ota_update.text` task-code bitness: `.vmm1` container is ELFCLASS32 (verified), but 8/140 `.vmm1.text` entry points (0x8ac,0x92a,0xb40,0xc60,0xdb0,0x123f,0x1468 + shared stub) decode cleanly only as x86-64 (`mov rax, qword fs:[0x80]` TLS idiom); 32-bit decode desyncs. Disputed/unresolved — needs: disassembler re-run under `x86:LE:64:default`. (GHS self-check / whole-image code of 85098662 is x86-64 per BOOT_TRUST §9.)
- Which component sets `ro.boot.avb_version=1.2` (vs kernelflinger's 1.1) — needs: identify the later-stage setter.
- TOCTOU of in-place vs private-copy verification (T1 descriptor double-read; T2 misc check/commit and slot desync; T3 verify-then-boot payload) — needs: hardware or full-platform emulation (static RE cannot settle the memory model).
- Length-overflow fuzz targets O1 (offset+size 64-bit add on 32-bit), O2 (auth+aux total length), O3 inner sub-fields (`partition_name_len`/`salt_len`/`digest_len` sum vs `num_bytes_following`), O4 (`sectors<<9` 32-bit byte overflow), O5 (boot-image `kernel_size`/`ramdisk_size`/`page_size` bounds), O6 (rollback high-dword/`%lu` truncation) — untested hypotheses; O1/O2/O3-header checks shown intact in `elk_inner.elf` (§2); O3-inner and O5 not located in the decompiled corpus — needs: fuzz harness against the binary that runs this code, and re-signing requires the RSA-2048 vbmeta key (GM HSM; RSA1024 candidate is unusable).

## Appendix — source artifacts
- `evidence/decompiled/vmm1_decomp.txt`; `evidence/decompiled/vmm1_all.c`
- `evidence/decompiled/elk_strings.txt`; `elk.asm`
- `tools/analysis-scripts/avb_audit.py`; `evidence/reports/avb_audit.out`
- `research/boot-update-recovery/GM_INFO37_BOOT_CHAIN_ANALYSIS.md:490-570`;
  `BOOT_CHAIN_ANALYSIS.txt:423-443`;
  `GHS_DOWNGRADE_PROTECTION_ANALYSIS.txt:160-390,664-701`
