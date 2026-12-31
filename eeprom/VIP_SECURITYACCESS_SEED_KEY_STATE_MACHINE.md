# VIP SecurityAccess Seed and Key State Machine

Scope: which VIP diagnostic levels share the SecurityAccess seed/key state machine.

`0x0441` is the stored MEC; `0x0A81` is a separate diagnostic-state byte. The reported MEC is
used by Android's ADB certificate policy.
[EEPROM layout audit §2](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md#2-y181-mec-storage-and-reporting)

The VIP's SecurityAccess seed/key logic is one shared, level-parameterized state machine
(`FUN_ram_000b67d0` @ `0xb67d0`), not N per-level implementations. Field evidence shows the VIP
hands out the all-`0xFF` seed for a standard CAN UDS `$27` request, not only for the ADB/PROTOKEY path.
The code that reads the MEC byte and produces the degenerate seed value was not found (§3).

---

## 0. Ghidra project

The findings below are from project `86331656_ghidra`, program `/86331656`, which reproduces the
verified `out_vip_app` decompile pile (`headless_vip_app.log`, `extract_crc.java`):
`FUN_000ecd84` = `prepare {r28,r29,lp},0x6; ... jarl 0x000f5cb8,lp; ...`, byte-for-byte match.
In project `vip_app_proj`/`vip_app.bin`, `0xecd84` and the functions below sit in regions that the
project left as undefined bytes.

---

## 1. `FUN_000ecd84` is a generic paired primitive

`FUN_000ecd84` has **411 call sites**; `FUN_000ecdac` has **428** (Ghidra get_function_xrefs on
VIP_APP sha256 dbdbb9da). The code calls them as an acquire/release pair (`ecd84(id) ... ecdac(id)`),
each taking a small integer resource id. For example, inside the security state machine:

```c
FUN_ram_000ecd84(0x1e);
DAT_ram_febd3e05 = DAT_ram_febd3e05 | 0x40;
FUN_ram_000ecdac(0x1e);
```

This is a generic mutex/critical-section-by-ID primitive. The firmware uses it throughout,
including inside security code. It is not security- or seed-specific.

## 2. Seed/key state machine: `FUN_ram_000b67d0` (0xb67d0)

`0xb67d0`, `0xb6652`, `0xaee28`, `0xb6680`, `0xb6690` are real, fully-decompilable functions;
`0xb67d0` is 906 bytes.

```c
int FUN_ram_000b67d0(byte param_1,int param_2,int param_3,int param_4,char param_5,
                      undefined1 *param_6,undefined1 *param_7)
{
  ...
  uVar8 = (uint)param_1;                       // security level / slot id, 0x00-0xFF
  FUN_ram_000ecd84(0x1b,param_2,DAT_ram_febe7213,DAT_ram_febd3e06);
  uVar7 = (byte at [param_2+0xf]) >> 4;
  uVar5 = (byte at [param_2+0xf]) & 0xf;
  uVar2 = FUN_ram_000b6652(uVar8);              // level-range mapping/validation
  if ((param_1==1) || (param_1==0xff) || (param_1-2 > 0x12)) {
      FUN_ram_000aee28(0x10);
      DAT_ram_febd38ea = 0;
      *param_7 = 0x31;                          // UDS NRC 0x31 requestOutOfRange
      return 1;
  }
  if (((uVar7 != uVar5) && (FUN_ram_000b6652(0xff) != uVar5)) || (uVar2 != uVar7)) {
      FUN_ram_000aee28(0x10);
      DAT_ram_febd38ea = 0;
      *param_7 = 0x22;                          // UDS NRC 0x22 conditionsNotCorrect
      return 1;
  }
  FUN_ram_000b6680(); FUN_ram_000b6690();       // two more state-readiness gates
  ... on success, copies 0x10+0x20+0x10 = 0x40 bytes from param_2/param_3/param_4 into a
      per-session RAM staging area at 0xfebda50f.. and sets DAT_ram_febd38ea = 1 ...
}
```

- `param_1` accepted over `0x02`–`0x14`, each validated by the same path through
  `FUN_ram_000b6652`. A 19-level SecurityAccess bitmask sits on top: one bit per level through
  `1<<(level-2)` for levels 2..20 (0x02–0x14 = 19 values). The code tests full-unlock as
  `mask & 0x7FFFF == 0x7FFFF`. A live MDI2 `$27` sweep shows some levels unlocked and others
  locked. This is per-bit state in this mask, not a single global flag (§7). Verified at `0xb6a4c`
  (radare2): `addi -2,r25,r14; mov 1,r13; shl r14,r13,r19; or r19,r17/r16` (ledger D1-007).
- Returns UDS NRCs (`0x31`, `0x22`) in `*param_7`.
- `FUN_ram_000b0416`/`FUN_ram_000b015a` show the key-verified side. A table lookup
  (`_DAT_ram_febe71e4 * 8 + -0x1418930`, the same arithmetic as in `0xb67d0`) selects one of four
  shared state bytes (`DAT_ram_febd38ea`, `_ed`, `_eb`, `_ec`) by slot/level range
  (1–0xf, 0x10–0x11, 0x12, 0x13).
- `FUN_ram_000af112` (security init, called at boot) zeroes the state pool
  (`febe71f1..febe71fb`, `febd38cb..febd38e9`). Together with `FUN_ram_000b7ad4` (`DAT_ram_febd3e06 = 0`),
  it is the only writer of `DAT_ram_febd3e06` besides `0xb67d0`, which reads it. `DAT_ram_febd3e06` is
  a "security module initialized" readiness flag (1 = init complete, 0 = reset). The code reads it at `0xb67e4`
  (`movhi -323,r0,r9; ld.bu 15878[r9]; cmp 1; bne`) and uses it to gate the function (ledger D1-008). It is
  not the processed MEC/EEPROM value.

## 3. Static-analysis limits

- No callers of `FUN_ram_000b67d0` were found: `getReferencesTo` returns zero, and a raw 4-byte-pointer
  scan across the 1.9 MB image returns zero. The function is reached through an indirect/computed
  call that the default analysis did not resolve (consistent with the `* 8 + -0x1418930` indexed-table
  arithmetic). To resolve it, you must define the dispatch table in Ghidra. No one has done this.
- The point where the seed bytes (including the all-`0xFF` value) are written into `param_2`/`param_3`/
  `param_4` before `0xb67d0` was not found. That upstream sourcing code is unresolved. Whether
  it is shared across callers or per-caller is unknown.
- A full decompile of 6,253 functions, grepped for `PROTOKEY`, `OTA_DIAG`, `AME_DIAG`,
  `Seed`/`seed`, `Challenge`, `ICUSB`, found zero functions that reference these rodata strings in the decompiled
  output. V850/RH850 loads absolute addresses through split `movhi`/`movea` pairs, so a 4-byte literal
  scan is blind to that addressing. To pivot from the strings to call sites, you must reverse the
  log-ID table.
- Debug strings `Seed %d taken from GMLAN` / `Receives invalid seed [%d] from BCM` indicate the
  PROTOKEY seed is fetched from the Body Control Module over GMLAN, not computed in the VIP.
- Runtime: on Y175 (`evidence/enumeration/Y175/Y175_VIP.log`) the `[PROTOKEY]` strings print at
  boot, so they are the live seed path, not dead rodata.

## 4. Captured target behavior

`SPS_radioCal_and_OS_UpdateCHeck.pcapng` has two complete level-1 exchanges on radio ECU `0x80`:
31-byte seed → 12-byte response → `67 02`. The fixed 16-byte prefix matches DID `F0F3`. The
remaining 15 bytes vary. The seed, key, and identity values are omitted.
[Capture timeline](../research/gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md).

`DPS+SPS.pcapng` programs amplifier ECU `0x81` (three containers). Radio `0x80` has DID reads and
seed-only DoIP probes there.

Bench-reported target state: 31 all-`0xFF` seed bytes. The client sends 12 zero bytes, receives
`67 02`, and completes a 14-container stock signed LTZ calibration write with post-reset readback,
and ADB stays active. This establishes this response in that state. It does not establish acceptance of any arbitrary
key. [Bench report](../tools/mdi2_client/README.md).

## 5. Security boundaries

The stored MEC, outgoing MEC status, and the UDS SecurityAccess state machine are separately
identified in the Y181 firmware.

ADB opens through VIP MEC reporting → SoC `gm_adb_auth_init` / `is_secure_mode`: MEC 1–255
bypasses the GM client certificate requirement. Zero, query failure, and out-of-range fail closed.
The all-`0xFF` UDS seed is not used to open ADB. ProtoKey's status-plus-16-byte-key IPC and the
Signature Bypass Ticket are separate mechanisms.
[EEPROM audit §0.10–0.14](../research/eeprom-calibration/EEPROM_LAYOUT_COMPREHENSIVE_AUDIT.md).

The parameterized validator and 19-bit mask do not establish which wire subfunctions map to each
internal slot. They also do not establish arbitrary calibration acceptance, root, SELinux changes, or
signature bypass.

## 6. DLL and static analysis

The archived S84.dll analysis identifies Crypto++ AES/CMAC code, the `generate27Response` /
`generateMAC` exports, and the runtime key-provisioning client. These are DLL capabilities. Target
selection, the exact seed-input, subfunction, derivation stage, and truncation shaping require a target
known-answer check with a known secret and an accepted response. SHA-256/CRC constants in a
firmware analysis do not establish the target key derivation.

## 7. Unknowns

No target master secret has been recovered. The key map is a template, and the Frida capture hook
has not run. The target response formula, applicable DLL branch, provisioning scope, and
cross-module/cross-vehicle key sharing are unresolved. The legacy `dllsecurity.dll` 16-bit-seed VM
is a different scheme. It does not apply to the 31-byte target.

All 14 examined CSM calibration containers have verified RSA signatures. This establishes the signed
package format. It does not isolate the active UDS verifier.
[GM seed/key and calibration signatures](../research/eeprom-calibration/GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md).

## Unverified

- Y181 bench `viplog.log`/`viplog.log.rot` counts (7113/7114 `Receives invalid seed [n] from BCM`
  vs 9/10 `Seed %d taken from GMLAN`; seed[1]=3556, seed[2]=3557/3558) — needs: the bench log
  files. No evidence root holds them (`find` for `viplog.log*` returns nothing). The mechanism
  (seed sourced from BCM, unanswered on a bench with no BCM) is corroborated in a different build.
  `evidence/enumeration/VIP_log_2B.174.4.1_10JUL24.txt` (37 invalid-seed, 2 GMLAN lines)
  does not reproduce the W231E-Y181.3.2 counts.
