# CSE / HECI `ota_update` Partition

**Scope:** HECI/MKHI command-protocol RE for the GHS INTEGRITY `ota_update` partition on
gminfo37/A3960 (Apollo Lake, Intel CSE/TXE) — bus-message transport, the CSE/ABL command set, the
command-ordering strings, the validation-gate strings, and the string-evidenced parser surfaces.

NOT HERE (pointer only):
- GHS hypervisor architecture/PCI-driver/IPC maps → GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md.
- Boot/recovery/ELK mechanics, anti-rollback/SVN enforcement → GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md.
- Celadon/kernelflinger public-source comparison → GORDON_PEAK_CELADON_INTELLIGENCE.md.
- `/dev/ghs/*` SELinux-gate node catalog → HARDWARE_HYPERVISOR_ATTACK_VECTORS.md.

**Target:** GM Info 3.7 (gminfo37 / A3960), Y181 `W231E-Y181.3.2-SIHM22B-499.3`, INTEGRITY IoT
2020.18.19 `MY22-026`, Intel Apollo Lake (Atom Goldmont, TXE/CSE).

**Method:** RE of GHS `.rodata` string tables and symbol table (`evidence/decompiled/ghs_str.txt`,
`ghs_analysis.txt`), cross-referenced against Intel open-source `kernelflinger`
(`celadon/s/mr0/apollo`) HECI/MKHI protocol headers.

**Evidence tags:** [C] confirmed from artifact (GHS string/symbol table); [inferred] reasoned, not
disassembled; [X] external cited (kernelflinger headers).

## Sources

`platform/external_references.md` holds the full kernelflinger path list. Roles used here:
`libkernelflinger/protocol/MkhiMsgs.h` (MKHI header + group/command opcodes),
`libheci/hecisupport.c` + `include/hecisupport.h` (HECI transaction flow, EOP example),
`libkernelflinger/protocol/BootloaderSeedProtocol.h` (ATTKB/seed structures), `kf4abl.c`.
GHS artifact ranges: `evidence/decompiled/ghs_str.txt` (lines 38092–38148),
`ghs_analysis.txt` (lines 302–333, 696, 264/267, 5384/5412).

---

## 1. Architecture — where this code lives

The `ota_update` logic is a native task inside the GHS INTEGRITY hypervisor (`iot/rtos` tree). Its
build paths are `/home/mal/gm_release/MY22-026/final/iot/rtos/libs/gm-i35/rel/work/intel_heci.c` and
`.../cseseed_iodevice.c`. GHS symbol table (`ghs_analysis.txt:696`):

```
OtaUpdateToHeciIod        (010d98d8)  RPC->HECI translator (this protocol)
OtaUpdateBootArgsIod
OtaUpdateBootStatusIod / PassthruBootStatusIod
OTA_InitialTask           OTA handling task
IntelHeciInit / TheHeciDevice / IntelHeci_IORegisters   HECI PCI driver (intel_heci.c)
CseSeed_Init / CseSeed_CreateIODevice / CseSeed_ReadStatus  CSE seed client (cseseed_iodevice.c)
```

Data path (strings + symbol table):

```
Android guest (OTA client)
    │  writes candidate image to inactive slot, then issues OTA RPC commands
    ▼
/dev/ghs/ota-isys   (GHS OTA broker node; DAC root:root, SELinux-gated)
    │  GIPC / VirtIO marshalled RPC  ── "RPC channel error: %d"
    ▼
OTA_InitialTask ──► OtaUpdateToHeciIod   (RPC opcode dispatch + length check)
    │  "Bad command length for OTA command."
    ▼
IntelHeci driver (intel_heci.c)  ── PCI HECI/MEI MMIO doorbell registers
    ▼
Intel CSE / TXE
```

`OtaUpdateToHeciIod` is the only symbol that builds HECI/MKHI frames and touches the CSE MMIO. The
guest issues GM RPC verbs to `ota-isys` and does not emit HECI directly. HARDWARE_HYPERVISOR_ATTACK_VECTORS.md
owns the `/dev/ghs/ota-isys` node (SELinux domain gate, DAC mode, full `/dev/ghs/*` catalog); see its
§6 pointer.

---

## 2. (a) HECI command opcodes

Two layers, both exposed by GM error strings.

### 2.1 HECI Bus-Message (HBM) transport layer — MEI client management

Before any CSE command, `OtaUpdateToHeciIod` runs the Intel MEI/HECI connection sequence against a
fixed CSE client (address 7 = `PREBOOT_FIXED_SEC_ADDR`, host address 0 = `BIOS_FIXED_HOST_ADDR`;
`MkhiMsgs.h:27–39` [X]). The table below maps each GM error string (`ghs_str.txt`) to its MEI HBM operation:

| GM error string (`ghs_str.txt`) | MEI HBM operation |
|---|---|
| `HECI enumeration response failed` | HOST_ENUM_REQ |
| `Failed to get HECI client properties` / `Failed to issue read property command for HECI client` | HOST_CLIENT_PROPERTIES_REQ |
| `Failed to send connect message to HECI client` / `Invalid HECI connect status: %d` | CLIENT_CONNECT_REQ |
| `Failed to send disconnect message to HECI client` / `Invalid HECI disconnect status: %d` | CLIENT_DISCONNECT_REQ |
| `HECI read/write timed out waiting for H_IG` / `CSE ready after write` / `IS to be signaled` | doorbell flow-control (`H_CSR`/`SEC_CSR` H_IG/H_RDY/IS bits) |
| `CSE timed out waiting for ready bit after reset` / `Timed out waiting for HECI reset` | HECI reset / SEC_RDY poll |

Numeric HBM opcode values for these operations are not present in the GHS artifact (see
[Unverified](#unverified)).

Transport frame: `[HECI header: 32-bit] + payload`, header
`{ MeAddress:8, HostAddress:8, Length:9, Reserved:6, MsgComplete:1 }` [X, standard MEI].

### 2.2 MKHI application layer — the message inside the HECI packet

Every CSE command payload begins with a 4-byte MKHI header (`MkhiMsgs.h:135–148` [X]):

```c
union MKHI_MESSAGE_HEADER {          // 4 bytes total
    uint32_t Data;
    struct {
        uint32_t GroupId    : 8;     // which subsystem
        uint32_t Command    : 7;     // opcode within the group
        uint32_t IsResponse : 1;     // 0 = request, 1 = ACK
        uint32_t Reserved   : 8;
        uint32_t Result     : 8;     // status in the ACK
    } Fields;
};
```

Request: `MKHI_MESSAGE_HEADER + command-specific body`. Response: same header with `IsResponse=1`
and `Result` set, followed by the ACK body. `Result` is the value GM prints in
`...HECI command failed: %d` / `Get attkb from CSE failed with result=%d`; non-zero `Result` is a
CSE rejection (§4).

### 2.3 The four `ota_update` CSE commands (command set)

From the `.ota_update.rodata` string block (`ghs_analysis.txt:320–333`), `OtaUpdateToHeciIod` names
four distinct CSE/ABL HECI commands plus the two ATTKB reads. Public kernelflinger does not include
numeric Group/Command IDs. It ships only the EOP command, group `0xFF`/cmd `0x0C`, and the
MKHI GEN/FWCAPS groups. The GHS artifact also does not recover these IDs (see [Unverified](#unverified)).
Confirmed from strings: the command names and their length-checked request/response error strings.

| Command (from strings) | Purpose | Confirmed error/success strings |
|---|---|---|
| **ABL update** | Program the Intel ABL bootloader region via CSE-mediated write | `Failed to send ABL update command`; `ABL update command returned invalid length: %d`; `ABL update command failed: %d` |
| **CSE prepare update** | Put CSE into "prepare update" mode | `Failed to send HECI command to prepare CSE update`; `CSE prepare update HECI command failed: %d`; `CSE did not enter prepare update mode`; `Invalid response length to CSE prepare update command: %d` |
| **CSE clear data** | Erase/clear the staged CSE data region | `Failed to send HECI command to clear CSE data`; `CSE clear data HECI command failed: %d`; `CSE clear data HECI command accepted`; `Invalid response length to CSE clear data command: %d` |
| **GET ATTKB SIZE** → **GET ATTKB** | Retrieve the Attestation Key Box (size query, then bulk read) | `Failed to send GET ATTKB SIZE HECI command`; `Failed to send GET ATTKB HECI command`; `Get attkb from CSE failed with result=%d`; `ATTKB is larger (%d bytes) than data buffer (%ld bytes)`; `Read more attkb bytes (%d) than expected (%d)`; `Read incorrect number of bytes (%d)` |

ATTKB (`BootloaderSeedProtocol.h` [X]): the CSE-held attestation keybox, decrypted with a 32-byte
`attkb_enc_key` derived from the SVN-bound bootloader seed (`BOOTLOADER_SEED_INFO`,
`cse_svn`/`bios_svn` fields). `GET ATTKB` is a two-phase size-then-read pair.

---

## 3. (b) State machine

String evidence (`ghs_analysis.txt:320–333`): the command strings above plus the mode strings
`prepare update mode`, `CSE clear data HECI command accepted`, and the post-sequence string
`VMM: A/B boot metadta write failed.` (sic). The ABL-recovery variant uses the EFI-variable path
`IfwiCapsuleUpdate` / `/sys/kernel/capsule/capsule_name m1:@0` (`kf4abl.c` + init.rc) as an alternate
programming route for the same firmware region. This route applies at next boot through an ABL
capsule rather than runtime HECI.

The runtime command ordering, the per-stage gating, and the fail-closed property are not established
from a runtime trace or from disassembly (see [Unverified](#unverified)).

---

## 4. (c) CSE validation gates

Gate strings observed at three tiers. The `ota_update` task sees CSE-side results via the MKHI
`Result` byte plus its own client-side checks.

**Tier 1 — GM `ota_update` RPC guard (`OtaUpdateToHeciIod`), before any HECI:**
- Command length check: `Bad command length for OTA command.` (`ghs_str.txt:38092`).
- RPC channel integrity: `RPC channel error: %d`.

**Tier 2 — HECI/MKHI response validation (client-side, GHS):**
- `Result` field: `SEC_SUCCESS` = 0 (`MkhiMsgs.h:65` [X]); non-zero → the `...failed: %d` strings.
  CSE-side `Result` codes enumerated in the header [X]: `SEC_ERROR_ALIAS_CHECK_FAILED (0x01)`,
  `SEC_INVALID_MESSAGE (0x02)`, `SEC_M1_DATA_OLDER_VER (0x03)`, `SEC_M1_DATA_INVALID_VER (0x04)`,
  `SEC_INVALID_M1_DATA (0x05)`.
- Response-length strings: `Invalid response length to CSE prepare update command`, `Invalid
  response length to CSE clear data command`, `ABL update command returned invalid length`.
- Mode read-back string: `CSE did not enter prepare update mode`.
- ATTKB bounds strings: `ATTKB is larger than data buffer`, `Read more attkb bytes than expected`,
  `Read incorrect number of bytes`.

**Tier 3 — CSE firmware-internal validation [inferred, from Intel CSE semantics + the `Result`
codes]:**
- Signature / manifest: `SEC_INVALID_M1_DATA` / `SEC_M1_DATA_INVALID_VER` are M1-manifest validation
  results. The signing private key is not in any extracted artifact.
- Anti-rollback (SVN): `SEC_M1_DATA_OLDER_VER (0x03)` is a downgrade rejection. CSE compares the
  update SVN against the CSE-fused minimum SVN, independent of the GHS boot-time AVB/rollback
  mechanism. Seed/ATTKB are SVN-bound (`BOOTLOADER_SEED_INFO.cse_svn`). GHS-side anti-rollback/SVN
  enforcement: GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md, GORDON_PEAK_CELADON_INTELLIGENCE.md.
- Length/format: `SEC_INVALID_MESSAGE`.

---

## 5. (d) Fuzz targets — malformed HECI/RPC that could break it

String-evidenced input-handling surfaces on untrusted guest input and untrusted CSE/HECI responses:

1. `OtaUpdateToHeciIod` RPC length dispatcher — `Bad command length for OTA command.` is the first
   parser on guest RPC input (verb ID + argument length).
2. ATTKB two-phase read (GET ATTKB SIZE → GET ATTKB) — three distinct guard strings (`larger than
   data buffer`, `more bytes than expected`, `incorrect number of bytes`); the format strings mix
   `%d` and `%ld` (`ATTKB is larger (%d bytes) than data buffer (%ld bytes)`), a signed 32/64-bit
   width difference.
3. HECI response-length parser for prepare/clear/ABL — each command has an `Invalid response length`
   string; `Attempting to read too much data from HECI` indicates a read-sizing path; multi-packet
   reassembly keys on the `MsgComplete` bit.
4. MEI HBM status handling — `Invalid HECI connect status: %d`, `Invalid HECI client property
   status: %d`, `Timed out waiting for HECI reset` (reset/timeout paths).
5. Command-ordering enforcement — whether the prepare/clear/ABL sequence is enforced server-side is
   not established (§3, [Unverified](#unverified)).
6. Textlog sink — `%s: Dropped textlog message` is adjacent in the same string table; a `%d`/`%s`
   error-print path.

To fuzz the CSE M1 manifest / SVN / payload-length gates (Tier 3), the tester must emit arbitrary
HECI frames: surface #1 or hypervisor-level access.

---

## 6. (e) Reachability — can a guest IPC message hit CSE directly?

A guest RPC to `/dev/ghs/ota-isys` reaches CSE only through `OtaUpdateToHeciIod`. The guest does not
form HECI frames. Gates between a guest and CSE:

1. SELinux on `/dev/ghs/ota-isys` — to reach the node, the caller needs a less-restricted domain or
   a policy escalation. Full `/dev/ghs/*` node table, DAC/SELinux posture: HARDWARE_HYPERVISOR_ATTACK_VECTORS.md.
2. `ota-isys` RPC/ioctl framing not recovered — `ghs_probe` (`tools/bench/ghs_probe/`) not built;
   ioctl values pending `/system/lib64/libghs_lip.so` RE.
3. `Bad command length` RPC guard (§4 Tier 1).
4. CSE-internal signature + SVN validation (§4 Tier 3); `SEC_INVALID_M1_DATA` /
   `SEC_M1_DATA_OLDER_VER`. Signing key absent from all artifacts.

Rollback-counter note: per HARDWARE_HYPERVISOR_ATTACK_VECTORS.md, `/dev/ghs/ota-isys` owns the
misc/vda9 rollback counter. A native rollback verb would sit behind the SELinux gate and the RPC
dispatcher (both unrecovered, items 1–2). The CSE SVN fuse independently blocks a firmware rollback.

IOMMU note: the kernel is built with `INTEL_IOMMU=y` (compiled in). The probe did not capture its
runtime state, because the `cmdline` read returned permission-denied. Whether DMA remapping runs at
runtime is therefore unverified (see [Unverified](#unverified)).

No test demonstrates a memory-safety exposure of the broker (ATTKB size handling, RPC length
dispatcher, §5 #1–#3). A broker compromise would affect GHS hypervisor memory. It would not yield
firmware flashing, which stays behind the CSE M1-manifest + SVN fuses.

---

## 7. Open items / next RE steps

- unresolved: numeric Group/Command IDs for prepare-update / clear-data / ABL-update / GET-ATTKB —
  ABL-BUP messages, not in public kernelflinger, not in the GHS artifact. Source: disassembly around
  `OtaUpdateToHeciIod` (`ghs_analysis.txt` symbol `010d98d8`) or Intel Slim Bootloader / ABL BUP
  HECI client sources.
- unresolved: `ota-isys` ioctl/RPC dispatch table — `/system/lib64/libghs_lip.so` not RE'd;
  `ghs_probe` (`tools/bench/ghs_probe/`) not built.
- unresolved: ATTKB `%d` vs `%ld` size-type width in the disassembly.

---

## Unverified

- The specific four-command execution sequence (prepare update → clear data → ABL update → GET
  ATTKB) and its per-stage gating (§3) — needs: a runtime HECI/MKHI trace, or disassembly of
  `OtaUpdateToHeciIod` (`010d98d8`). String-table presence of the command names is not execution order.
- Fail-closed state-machine behavior (each stage blocking on the prior stage's `Result==0` and a
  response-length check) (§3, §4) — needs: a runtime HECI/MKHI trace or the disassembled dispatcher.
- Numeric HBM opcode values for the MEI operations in §2.1, and numeric MKHI Group/Command IDs for
  the four CSE/ABL commands in §2.3 — needs: recovered HECI numeric opcodes (disasm) or a runtime
  HECI/MKHI trace.
- Runtime IOMMU enforcement state (§6) — `INTEL_IOMMU=y` is compiled in; runtime state not captured
  (`cmdline` read permission-denied) — needs: a runtime `cmdline`/IOMMU-state capture.

## Related

- GHS_INTEGRITY_COMPREHENSIVE_ANALYSIS.md — GHS hypervisor architecture, `/dev/ghs/*` + SELinux
  label owner.
- GHS_BOOT_UPDATE_RECOVERY_ANALYSIS.md — anti-rollback/SVN enforcement and boot-chain detail.
- GORDON_PEAK_CELADON_INTELLIGENCE.md — Celadon/kernelflinger comparison and anti-rollback context.
- HARDWARE_HYPERVISOR_ATTACK_VECTORS.md — `/dev/ghs/*` node table, SELinux-gate detail, rollback-counter framing (§6).
- `platform/external_references.md` — kernelflinger source paths.
