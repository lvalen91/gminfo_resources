# Shell Access Escalation

**Device:** GM Info 3.7 (gminfo37), Y181 `W231E-Y181.3.2-SIHM22B-499.3`
**Access:** ADB shell `uid=2000(shell)`, `u:r:shell:s0`, SELinux Enforcing (ADB via EEPROM MEC
flag, not root).

Companion: `GM_AAOS_Y181_SECURITY_ANALYSIS.txt`, `KERNEL_CVE_ANALYSIS.txt`,
`../../platform/security.md`.

## Shell context (verified, read-only adb id, 2026-11-12)

`uid=2000(shell) gid=2000`, context `u:r:shell:s0`. Groups: shell(2000), input(1004),
log(1007), adb(1011), sdcard_rw(1015), sdcard_r(1028), ext_data_rw(1078), ext_obb_rw(1079),
net_bt_admin(3001), net_bt(3002), inet(3003), net_bw_stats(3006), readproc(3009), uhid(3011),
readtracefs(3012). No `system(1000)` group. `getenforce`=Enforcing; `ro.secure=1`,
`ro.debuggable=0`, `ro.adb.secure=1`; build tags release-keys. No `/system/bin/su`, no `su` in
`ps -A`. `NoNewPrivs=0`, no seccomp on the shell process. SELinux Enforcing blocks tracefs
writes (`current_tracer`, `kprobe_events`); `perf_event_open` is permitted.

Y175 cross-check (`evidence/enumeration/Y175/raw/`): shell is `uid=2000(shell) u:r:shell:s0`,
SELinux Enforcing, no `su` in `ps`, `ro.secure=1`/`ro.adb.secure=1`/`ro.debuggable=0`, bootloader
locked — same unprivileged-shell baseline. But the Y175 kernel is `4.19.283`
(`kernel_version.txt`), not 4.19.305; the §2 KASLR slide, BuildID, symbol offsets and extraction
chain are Y181-specific and do not transfer to Y175.

## 1. Binder service surface

Service labels from `/Volumes/Y181B_cleanroom/os/product/etc/selinux/product_service_contexts`:

| Service | Descriptor | SELinux label | Gate permission |
|---|---|---|---|
| UpdateService | `gm.update.IUpdateService` | gm_domain_service | none (read methods) |
| DiagnosticsService | `gm.diagnostics_service.IDiagnosticsService` | gm_domain_service | vehicle-internal |
| OBDService | `gm.obd.IOBDService` | gm_domain_service | VIN/internal |
| OnStarRemoteReflashManager | `gm.onstar.IRemoteReflashService` | gm_domain_service | `gm.permission.ACCESS_ONSTAR` (signature\|privileged) |
| RDMSADBHandler | `gm.connection.IRDMSADBHandler` | gm_domain_service | none |
| GALService (`com.gm.gal.service.BINDER`) | `gm.gal.IGALService` | — | none (most methods) |
| clusterService | `gm.cluster.IClusterHmi` | gm_cluster_service | `ACCESS_IPC_HUD` (signature) |
| deviceInformationService | `gm.deviceinfo.IDeviceInfoService` | gm_deviceinformation_service | none |

Service presence is live-registered (`service_list.txt`): GALService at index 57, RDMSADBHandler
at index 66 on this Y181 Jun-2026 unit vs index 65 on Y175 (`Y175/raw/service_list.txt:67`) —
binder indices are per-build/per-boot and not stable across units (PRIVESC-5 drift). Per-method
OPEN/Blocked verdicts were produced by live `service call` and are in Unverified below.

`gm_domain_service` is findable only by platform_app/priv_app/carservice_app (not
untrusted_app/shell); see `AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`. `ACCESS_ONSTAR` and
`ACCESS_IPC_HUD` are signature-level; `pm grant` fails ("not a changeable permission type"),
not grantable to uid=2000.

### Filesystem (uid=2000, observed)

| Path | Access |
|---|---|
| `/sdcard/Download/` | write |
| `/update_cache/`, `/mnt/media_rw/…`, `/data/data/` | denied |
| `/dev/ipc/ipc2`–`ipc21` | visible, SELinux-denied (GHS IPC sockets) |
| `/dev/ghs/*` | SELinux + root-only |

## 2. Kernel extraction (firmware analysis)

Kernel Linux 4.19.305, BuildID `e102f392ca20c0e504b686e96bca8d9c06fc1fdb` (`/proc/version`,
firmware == running).

Extraction from SOC_BOOT `Y181/86331652` (Android bootimg, 64 MB):
```
bzImage 15,364,688 B (setup_sects=31, payload_offset=0x2EA, payload_size=0xE6FC57)
payload @ 0x42EA: LZ4 legacy magic 02 21 4C 18 → decompress (uncompressed 42,662,124)
vmlinux_raw: ELF64 x86-64, statically linked, stripped
vmlinux-to-elf → 117,828 symbols; kallsyms_names @ 0x01d79868, token_table @ 0x01efe990,
  token_index @ 0x01efed10
```
Static symbols (pre-KASLR base `0xffffffff81000000`):
```
0xffffffff81000000  _text / _stext / startup_64
0xffffffff810d71e0  commit_creds            (+0x0D71E0)
0xffffffff810d7690  prepare_kernel_cred     (+0x0D7690)
0xffffffff811579b0  kallsyms_lookup_name    (+0x1579B0)
```
`/proc/kallsyms` denied by kptr_restrict; `perf_event_open` available to the shell;
`ptrace` (no YAMA) and `process_vm_readv` available.

## 3. GM Secure ADB (adbd static analysis)

`adbd`: `/apex/com.android.adbd/bin/adbd` (x86-64 ELF, not stripped;
`/Volumes/Y181B_cleanroom/os/apex/com.android.adbd/bin/adbd`). GM symbols present:
`GM_ADB_DIR` ("/data/gm_adb/"), `gm_adb_auth_init`, `gm_adb_auth_verify`,
`gm_adb_is_secure_mode`, `gm_adb_check_authentication`, `restart_root_service`,
`gmauthmanagerservice.socket.adb`.

`gm_adb_auth_init` (disassembled):
```
1. GetProperty("persist.gm.adb.secure")=="1" → ENABLED (test-build bypass) else →
2. query_auth_manager("key",buf) via Unix socket gmauthmanagerservice.socket.adb
   (49× × 1 s; failure → DISABLED)
3. buf must start "MEC" (4D 45 43) else DISABLED
4. mec = atoi(buf+3); mec==0 or mec>=256 → DISABLED; 1..255 → secure_mode=1 → ENABLED
ENABLED  → client auth via /data/gm_adb/{policy,password}
DISABLED → standard ADB if MEC=0xFF, else ADB locked
```
`gmauthmanagerservice.socket.adb` is absent on production (not in `/dev/socket/`, not started
by any `.rc`), so `query_auth_manager` times out → GM Secure ADB disabled; standard ADB gated
by the MEC flag. `/data/gm_adb/{password,policy}` denied from uid=2000. `restart_root_service`
calls `__android_log_is_debuggable()`; the production-build refusal returns before the
GM secure-mode/`service.adb.root=1` branch. MEC-dependent ADB, UDS SecurityAccess, and adbd
UID are separate gates. EEPROM MEC flag facts: `../../platform/security.md`, `../../eeprom/README.md`.
This unit has standard ADB via the EEPROM MEC bypass: data byte `0x0441=0xFF` (frame `5A FF 5A`),
`0x0A81=0xFF` (`platform/security.md:101`; `eeprom/README.md:14,30`). The `MEC=174` seen in
`adbd` disabled-path logs is a `%rcx` register artifact (0xAE), not a live EEPROM read, and is
distinct from the boot-failure MEC counter.

## 4. Consolidated escalation gate inventory

| Vector | Status | Blocker / pointer |
|---|---|---|
| Kernel exploit (4.19.305, KASLR est. ~0x0D000000) | in progress | SELinux Enforcing contains documented CVEs; `perf_event_open`/`ptrace`/no-seccomp available; needs exact slide (see Unverified) |
| diagnosticsd UDS SecurityAccess ($27) | live T1 path | ETHERNET/NOTIFICATION tiers checked in-process (`libuds`); VIP tier forwarded off-SoC, MEC-gated (`diagnostics/ethernet_uds_diagnosticsd.md`) |
| diagnosticsd oversized-payload alloc | resolved — confirmed-clean | body-read bound ≤0x3fffff = fixed 4 MB buffer (AAOS NATIVE-1) |
| diagnosticsd source-IP / logical tester | resolved | T1 F4 + extended session + 31-FF/12-zero → `67 02`; old `0x0FA0` tester invalid (`diagnosticsd_security_access.md`) |
| `IDiagnosticsInternalService` HIDL | untested | needs vendor SELinux domain (vndbinder) |
| GM Secure ADB fake `gmauthmanagerservice` socket | theoretical | still needs GM-signed policy |
| `gm_protokey` extraction | blocked | Permission denied from uid=2000 |
| EEPROM `0x0B41=0x01` debug flag | no Android-side effect | VIP MCU layer only |
| `ro.oem_unlock_supported=1` | available | fastboot unlock wipes /data (destructive) |

adbd binaries (Y175):
| Binary | SHA-256 | Root-service ELF RVA |
|---|---|---:|
| Normal APEX adbd | `6bfa2ba86ab2fe2a0ca0e2eb588139bc6402f687822b72b9c6d2efecda0de713` | 0xC2270 |
| Boot-ramdisk recovery adbd | `32fc5f29f8d7aeed4c81eaedc95d870127f32c85bed8645f6c69f39ce421602d` | 0xBBFA0 |
Recovery adbd checks `__android_log_is_debuggable()` before root restart but lacks the normal
handler's GM secure-mode branch and `gm_adb_auth_init`.

Boot cmdline: DEV_REL package `86331652` carries `enforcing=0 androidboot.selinux=permissive`;
runtime is Enforcing (init forces it on a user build; `KERNEL_CVE_ANALYSIS.txt` Appendix E.8).

## Unverified
- KASLR runtime slide ≈ 0x0D000000 (simpleperf `cpu-clock:k`, `perf_event_paranoid=-1`, 46 kernel-mode samples, lowest IP ≈ `0xffffffff8e002494`) — doc self-marks ESTIMATE; no retained capture; slide re-randomizes each boot — needs: `simpleperf --duration 10`, parse MMAP2, map a sampled IP to a known static symbol.
- Binder per-method OPEN/Blocked/Partial verdicts (UpdateService 30 read methods; GALService methods 1-6/8-11/16-20; DiagnosticsService Tx4=`00000000`, Tx5 4-int struct; OBDService Tx1 enum gate; RDMSADBHandler Tx1/Tx2 USB role toggle via `/sys/bus/usb/drivers/dabridge/bridgeport`) — produced by live `service call` on Y181; no retained capture — needs: re-run `service call` with retained output.
