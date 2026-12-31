# SOC_ABL Load/Verify Decompilation

Tags: `[C]` confirmed-from-binary, `[U]` unverified.
Source: `bootloader_a` partition of the Y175 eMMC dump (`emmc_user_wifi.bin` @ LBA 313344, 30 MiB),
an `ipk.` package (`gm_part_number` = SOC_ABL/85738845 class). The x86 OS-loader ELF is at
container offset `0x301288`.

## Artifacts in this folder
- `soc_abl.elf` — carved OS-loader (ELF32 x86, base `0x12800000`, 1047228 B, stripped, Multiboot1).
- `soc_abl_elf2.elf` — the second ELF32 at container `0x7d022c` (same base; secondary stage).
- `dispatch_table.txt` — the image-format recognizer table.
- `ipk_handler_fcn12808b00.disasm.txt` — full disasm of the ipk/multiboot container handler.
- `ipk_checksum_loop.disasm.txt` — the checksum routine.

## Confirmed from binary `[C]`
- **GOT base = `0x128fd8d5`** (PIC/GOTOFF addressing; 1559 agreeing `add ebx,imm32` sites). The tool needs it
  to resolve any data reference in this binary.
- **Format dispatch table @ `0x128dc2e8`** (.rodata) recognizes three image magics:
  `"ipk."` (`0x2e6b7069`), **Multiboot1** (`0x1badb002`), `"FB01"` (`0x31304246`). GHS (`ghs_isys`),
  `bootloader_a`, and `ghs_abl_update` are all `ipk.` containers. Dispatch is an indirect
  `call dword [handler+8]`.
- **The `ipk.` container handler is `fcn.12808b00`** (`0x128088e6`–`0x12808f02`).

## SOC_ABL `ipk.` container gate is a 32-bit checksum  `[C]`
`fcn.12808b00` validates the `ipk.` container with a **32-bit additive checksum**, computed with SSE:

```
0x12808a74..0x12808b25   movdqu xmm,[ebx+esi*4] ; paddd ...   ; vectorized dword summation
0x12808b6a..0x12808b80   paddd/pshufd horizontal reduce → movd edi, xmm0   ; edi = Σ dwords
0x12808b88               cmp edx, eax                                        ; compare to stored
```

This matches the `ipk.` header checksum field (`+0x18`, e.g. `0x5fffc6f3` on `ghs_isys_a`). It is an
**integrity check, not a cryptographic hash or RSA signature**. The handler's call targets contain
no BoringSSL/SHA-256/RSA/AVB routine.

Corroborating structural facts from the dump:
- `ghs_isys_a` IPK header carries **only** a checksum — **no embedded RSA signature block**.
- **No vbmeta covers `ghs_isys`**: `vbmeta_a` is Android-only (boot/system/vendor/product/dtbo/acpio);
  no separate GHS vbmeta partition exists; the two `AVB0` hits inside `bootloader_a` are false
  positives (ASCII inside `.../intel/kernelflinger/...` path strings).
- SOC_ABL *does* link libavb (`avb_slot_verify.c` @ `0x128f5a08`) and BoringSSL RSA/SHA-256.
  That machinery is on the **Android `boot_a`** path. It is not on the GHS container load path.

Boot order: **CSE/Boot Guard → IBB Stage1 (loads `bootloader_a`/`osloader.bin`) → SOC_ABL → GHS →
`boot_a` → AAOS** — matches `platform/boot_chain.md`.

## SOC_ABL checksum scope
The 32-bit additive checksum is the SOC_ABL `ipk.` container-level gate only. GHS image signature
verification (RSA-2048/SHA-256 rooted in the Boot-Guard-signed OBB / SlimBootloader Stage2 inside
IBBP) is a separate stage; The owner document is `../../../research/boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md`.
A 1-byte signature-corrupt boot test measured the enforcement.

## Unverified `[U]`
- It is not known if the SOC_ABL→GHS boundary is integrity-only (a modified `ghs_isys` with a corrected checksum
  passes the full boot flow) — needs: caller/leaf-handler trace of `call [handler+8]` on the carved
  `soc_abl.elf`, or a 1-byte-modified `ghs_isys_a` bench test.
- The SlimBootloader Stage2 is inside IBBP at container range `0x8b01c`-`0xcc01c` (signature-verify stage strings `signature:`, `oem.key`, `get key from FIT`, `sha256`, `Set yellow`/`green`) — needs: re-derivation against the IBBP/IFWI image (the offsets are not re-verified).
- A CSE signed-manifest + RBE hash-authentication mechanism exists in the boot firmware. The
  reconstructed IFWI (`GM_research/.../emmc_dump/Y175_bench/IFWI/ifwi_mapped_ff800000_8MiB.reconstructed.bin`)
  contains these items:
  - `$MN2` CSE manifest headers (×14)
  - the `RbeVerifyHashSha256: Hash Authentication failed on
    data:` routine
  - the SlimBootloader Stage2 verify strings (`get key from FIT`, `oem.key`, `signature:`, SHA256)

  So the SOC_ABL additive checksum is not the only integrity mechanism in the chain.
  `[U]` residual: it is not known if the RBE manifest hash list enumerates the GHS
  (`ghs_isys`) image. It can list only the IBB/OBB/CSE stages. Needs: the `$MN2`/RBE manifest parsed
  and its covered-region list extracted from the IFWI.
