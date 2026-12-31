# VIP_BOOT File Map `85056831`

## Scope
This document is a structural map of the Renesas RH850/F1K `VIP_BOOT` bootloader (part
`85056831`, byte-identical across Y175/Y177/Y181B — see `VIP_FIRMWARE_Y177_Y181_COMPARISON.md`).
It covers the memory-block layout, the function-density distribution, and the integrity-check
routines (the "Harman checksum" and "Message digest" mechanisms named in
`GM_INFO37_BOOT_CHAIN_ANALYSIS.md` §10.1 and `BOOT_CHAIN_ANALYSIS.txt` §9). It does not restate
boot-chain ordering (`GM_INFO37_BOOT_CHAIN_ANALYSIS.md`), the VIP_APP calibration and SBA-ticket
logic (`VIP_APP_FILE_MAP_85759599.md`), or RH850 hardware facts (`hardware/module/vip_mcu.md`).

## Evidence legend
`[C]` confirmed via live Ghidra REST query against the pre-analyzed program database · `[D]`
confirmed via decompilation of the function body · `[U]` unverified / open question. Unless this
document notes otherwise, every address and size below is `[C]`. This document re-derived them
from `evidence/ghidra-projects/vipboot_rh850` (program `VIP_BOOT_85056831`, 3,193 functions). It
used three passes over disjoint function-index ranges (0–1063, 1064–2127, 2128–3192), and it
re-verified each pass for sort order and address-range continuity.

## Related
`GM_INFO37_BOOT_CHAIN_ANALYSIS.md` (boot-chain ordering, §10.1 Security Layer Summary — source
of the "Harman checksum" / "Message digest" naming), `BOOT_CHAIN_ANALYSIS.txt` (§9/§10,
string-evidence pass on the same two mechanisms), `VIP_APP_FILE_MAP_85759599.md` (the
application firmware this bootloader hands off to), `../../hardware/module/vip_mcu.md` (RH850
silicon memory map), `../../platform/vip_ipc_ghs.md` (VIP role in the dual-processor
architecture).

## Module identity
USB delivery-package file `85056831` (`…/Y175/USB_Files/85056831` and the byte-identical
Y181B copy), 1,934,214 B container; unwrapped program `VIP_BOOT_85056831`: RH850:LE:32,
processor variant `Zeekr-RH850`, image base `0x00000000`, address range `0x00000000`–`0x001d8385`,
**3,193 functions**, SHA-256 `2792ac3a4e7d9d0a509cb283c43a0b70af2181208f5d2e8191ae693fc27f746b`
(matches the reference hash in `VIP_FIRMWARE_Y177_Y181_COMPARISON.md`).

## Memory layout

| Segment | Range | Size | Initialized | Notes |
|---|---|---|---|---|
| `ram` | `0x00000000`–`0x000224ff` | 140,544 B | yes | Reset vector, early boot, HDLC CRC/comms framing (functions below `0x1674b` traced here) |
| `ram.split` | `0x00022500`–`0x000684ff` | 286,720 B | **no** | Gap — no functions defined |
| `ram.split.split` | `0x00068500`–`0x0008a37f` | 138,880 B | yes | Dense code region: HDLC dispatch, SHA-256 implementation, main bootloader logic |
| `ram.split.split.split` | `0x0008a380`–`0x001d8385` | 1,368,070 B | **no** | Sparse — isolated 1-byte stub functions scattered up to `0x1bdac2`, consistent with "uninitialized" |

**Function density:** of 3,193 total functions, the majority sit in
`0x00000000`–`0x0008ac82` (the two initialized segments); above `0x0008ac82` only 1-byte stubs
exist (`0x0008ac82`, `0x000d9e00`, `0x00122b36`, `0x001871d0`, `0x0019b23c`, `0x001bdac2`) —
Ghidra function markers in uninitialized/unmapped memory, not real code.

The table above describes the flat Ghidra project. The two executable views below use
independent ROM bases. Translate an address using the mapping for its own view.

## Embedded bootloader and updater

The SHA-256-matched `85056831` container splits into two V850E3V5 views. The table below gives
recovered, decompiled candidate counts for each view.

| View | First file offset | ROM base | Reset entry to startup | Build tag | Candidates |
|---|---:|---:|---|---|---:|
| UPDATER | `0x586` | `0x28000` | `0x28200` to `0x46426` | `23Jul28-1213blud` | 674 |
| BOOTLOADER | `0x68586` | `0x00000` | `0x00000` to `0x1E274` | `23Jul28-1212bolo` | 675 |

For either view, `file offset = first file offset + ROM address - ROM base`.
The [function-body comparison](../../evidence/decompiled/vip_boot_85056831_matches.tsv)
contains 388 uniquely matched, contiguous bodies of at least 24 bytes. The matches cover
59,092 bytes in each view. This document verified each pair against the source container.

Startup registers the version-reporting and timeout tasks at priority 4. UPDATER
registers entry `0x2EE00` at `0x2D7D2`. BOOTLOADER registers entry `0x6C38` at `0x5542`.
Both views open the RH850 I²C driver and access the 8 KiB external EEPROM. The known
fixed offsets cover 940 distinct bytes when compare-and-update reads are
included. See the [EEPROM layout audit](../eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#1-device--reader-facts).

## Integrity-check routines — located and function-identified

`GM_INFO37_BOOT_CHAIN_ANALYSIS.md` §10.1 lists `VIP_BOOT`'s security layer as "Harman checksum,"
mechanism `Requires RE`. `BOOT_CHAIN_ANALYSIS.txt` identified the strings
(`"Harman checksum is valid."`, `"Message digest is valid."`, `actSHA256_SPEED_UP`) via static
string extraction. Function identification below.

### SHA-256 implementation — confirmed real, not just advertised

| Function | Address | Size | Role |
|---|---|---|---|
| `FUN_000855a0` | `0x000855a0`–`0x0008598b` | 1,004 B | **SHA-256 compression round.** `[D]` Loads 8 32-bit state words and 16 big-endian message words, computes `Ch(e,f,g) = (e&f)^(~e&g)`, `Maj`, and the SHA-256 Σ1(e)=rotr(6,11,25) / Σ0(a)=rotr(2,13,22) rotation set, adds a round constant from a table at `0x00002878`, folds state back. Genuine SHA-256 block-compression function. |
| `FUN_000859a4` | `0x000859a4`–`0x000859ab` | 8 B (thunk-sized wrapper into a larger absorb routine) | **SHA-256 Update/absorb.** `[D]` Maintains a 64-byte block buffer and a bit-length counter (context fields at `+0x20`/`+0x24`/`+0x28`), fills/flushes partial blocks, calls `FUN_000855a0` per full block — a standard streaming-hash update. |
| `FUN_000850d8`, `FUN_000852d8`, `FUN_00085492`, `FUN_00085e06` | `0x000850d8`, `0x000852d8`, `0x00085492`, `0x00085e06` | 30 B, 442 B, 122 B, 36 B | Supporting cluster in the same hash-context layout — `[U]` exact role (init/pad/finalize/copy plumbing around the two functions above) not individually decompile-verified. |

`[D]` The "Message digest" mechanism is a correctly-implemented SHA-256. Unresolved `[U]`: what
the digest is computed over (all of `VIP_APP`, or a signed header only) and whether a mismatch
halts boot.

### HDLC CRC function identification

This document examined `FUN_0001ea56` and `FUN_0001974c` for address proximity (`0x1ea5`) to the
`"HDLC: CRC Failed 0x%X Last RSeq:%d"` string. Neither function is the HDLC frame-CRC check
behind it (decompile + `/xrefs_to`).

| Function | Address | Size | Actual role `[D]` |
|---|---|---|---|
| `FUN_0001ea56` | `0x0001ea56` | 1 B listed (Ghidra non-contiguous-body artifact) | Generic two-buffer byte comparison (`int FUN_0001ea56(byte*,byte*)`) — no xref to the CRC-Failed string |
| `FUN_0001974c` | `0x0001974c`–`0x0001979d` | 82 B | String-table lookup loop; calls `FUN_0001ea56` and `FUN_00009e06`; no CRC/logging role |

`FUN_00000362` (`0x00000362`–`0x000005bd`, 480 B) and `FUN_000003da`
(`0x000003da`–`0x00000451`, 120 B), near the reset-vector region, have no confirmed xref to the
CRC string. Unresolved: the function that logs `"HDLC: CRC Failed"` is not identified. The HDLC
CRC protects the VIP↔SoC serial transport (`vip_ipc_ghs.md`'s `/dev/ttyS1` link), separate from
firmware/boot integrity; the string's content establishes this separation. This document cites no
specific address for it.

### "Harman checksum" itself — still not isolated to a function

No function matches the "Harman checksum" (distinct from the SHA-256 digest). Ghidra flags
candidate call sites that reference the `"CRC Failed"` string (`FUN_000003da`, `FUN_00000362`,
reset-vector region `0x362`–`0x451`) as mis-analyzed overlapping-jumptable stubs; their
decompilation is unreliable and unconfirmed. Unresolved `[U]`: whether the "Harman checksum" is a
function distinct from the SHA-256 pair, a separate lightweight pre-check, or a naming overlap in
the strings for stages of the same SHA-256 routine.

### SBA-ticket check — present here too, same family as `VIP_APP`

The VIP boot log (`evidence/enumeration/Y175/Y175_VIP.log`) prints
`"SbaTicketValidation validation failed: 0x0"` during normal boot. Per
`BOOT_CHAIN_ANALYSIS.txt`'s exploitation table this check "fails gracefully (`0x0`)" and
"may not block boot" — the same optional SBA-ticket exception mechanism documented in `VIP_APP`
(`VIP_APP_FILE_MAP_85759599.md`, `GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`). Unresolved: this
document does not locate the ticket-check function within `VIP_BOOT`.

## Candidates examined and cleared (not integrity-related)

- `FUN_000087ca` (`0x000087ca`, 812 B) — decompiles to a digital-I/O port bit-set/clear control
  routine. Not a CRC/integrity routine.
- `FUN_000144d4` (`0x000144d4`, 808 B) — matched on an "error" string; decompiles to a
  buffer/descriptor-table initializer. Not integrity-related.

## Unverified

- Row-level details for function indices 1064–3192 need byte-for-byte re-verification of that
  range, because the Ghidra REST backend can return a mismatched entry under concurrent requests.

## Provenance
Live Ghidra REST queries (`/functions`, `/function`, `/decompile_function`, `/strings`,
`/xrefs_to`, `/read_memory`) against a headless-loaded `evidence/ghidra-projects/vipboot_rh850`
project (program `VIP_BOOT_85056831`). The Ghidra project is the source of truth for the full
per-function listing (3,193 rows, address/size/name/signature).
