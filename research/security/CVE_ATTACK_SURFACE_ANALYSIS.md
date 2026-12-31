# CVE and Attack Surface Analysis

Kernel version, kernel config gates, Android SPL, and silicon decide applicability.
Public advisories supply the CVE descriptions and fixed-in versions (vendor facts only).

## Platform baseline (verified)

| Build | Kernel | Compiled | SPL | SELinux runtime | Evidence |
|---|---|---|---|---|---|
| Y175 `W213E-Y175.5.2-SIHM22B-383.1` | 4.19.283 | Jun 2024 | 2024-05-05 | Enforcing (cmdline `ro.boot.selinux=permissive` present and inert; avc permissive=0) | evidence/enumeration/Y175/raw/kernel_version.txt; evidence/enumeration/Y175/security_summary.txt; raw/all_properties.txt; raw/selinux_status.txt |
| Y181 `W231E-Y181.3.2-SIHM22B-499.3` | 4.19.305 (`4.19.305-240125T145315Z`) | 2024-01-25 | 2025-06-05 | Enforcing (`getenforce=Enforcing`, `/sys/fs/selinux/enforce=1`) | evidence/enumeration/Y181/jun2026/CLAIMS_VERIFICATION.md; security_summary.txt |

Android 12 (API 32) on both (`ro.build.version.release=12`/`sdk=32`,
`evidence/enumeration/{Y181/jun2026,Y175}/raw/all_properties.txt`). SPL reflects Android
framework patches only. Kernel version, not SPL, governs kernel CVEs. No stock build
(Y175/Y177/Y181/Y181B) boots permissive. Init forces enforcing, and SELinux mode is not
cmdline-, VIP-, or EEPROM-driven. `KERNEL_CVE_ANALYSIS.txt` Appendix E.8 owns this topic.

## Kernel-config gates (verified)

From `evidence/enumeration/Y181/jun2026/raw/kernel_config.txt`:

| Symbol | State |
|---|---|
| `CONFIG_NF_TABLES` | not set |
| `CONFIG_USER_NS` | not set |
| `CONFIG_USERFAULTFD` | not set |
| `CONFIG_NET_SCH_QFQ` | not set |
| `CONFIG_USB_VIDEO_CLASS` | `=y` |
| `CONFIG_SND_USB_AUDIO` | `=m` |
| `CONFIG_IP_MULTICAST` | `=y` |
| `io_uring` | absent (no symbol present) |

Y175 kernel config on disk (`evidence/enumeration/Y175/raw/kernel_config.txt`, `4.19.283`)
confirms `CONFIG_USER_NS`/`CONFIG_USERFAULTFD`/`CONFIG_NF_TABLES` not set, matching Y181.

## CVE applicability

### Kernel CVEs — applicable

| CVE | Class | Fixed in | Config gate | Y175 4.19.283 | Y181 4.19.305 |
|---|---|---|---|---|---|
| CVE-2024-53197 | ALSA USB-audio OOB write | 4.19.325 | `SND_USB_AUDIO=m` | vulnerable | vulnerable |
| CVE-2024-53150 | ALSA USB-audio OOB read | 4.19.325 | `SND_USB_AUDIO=m` | vulnerable | vulnerable |
| CVE-2024-53104 | UVC OOB write | ASB 2025-02 | `USB_VIDEO_CLASS=y` | vulnerable | vulnerable (kernel compiled 2024-01, CVE post-dates) |
| CVE-2024-36971 | net dst_cache UAF | — | `IP_MULTICAST=y` | present | present (uid=2000 reachability unverified) |
| CVE-2023-6931 | perf_events heap OOB write | — | gated by `perf_event_paranoid`/CAP_PERFMON | present | present |

### Kernel CVEs — Y175-only (patched on Y181)

| CVE | Class | Fixed in | Additional gate |
|---|---|---|---|
| CVE-2023-6932 | IPv4 IGMP UAF | 4.19.301 | none (unpriv multicast socket) |
| CVE-2023-3390 | nf_tables OOB write UAF | ~4.19.291 | also dead: `NF_TABLES` not set |
| CVE-2023-3776 | net/sched cls_fw UAF | ~4.19.293 | PoCs need `USER_NS` (not set) |
| CVE-2023-4623 | sch_netem UAF | ~4.19.293 | — |
| CVE-2023-4921 | sch_qfq UAF | ~4.19.295 | also dead: `NET_SCH_QFQ` not set |

### Kernel CVEs — dead by config (both builds, where config known)

| CVE | Reason |
|---|---|
| CVE-2024-1086, CVE-2024-53141 | `NF_TABLES` not set |
| CVE-2022-0847 (Dirty Pipe) | kernel 5.8–5.16 only; 4.19 unaffected |
| CVE-2022-2590 | requires `USERFAULTFD` (not set) |
| CVE-2023-2598, CVE-2022-29582, CVE-2022-2327, CVE-2022-1043, CVE-2021-41073 | io_uring absent |
| Namespace/container-escape PoC class | `USER_NS` not set |

### Android framework CVEs

All Android Security Bulletin CVEs with ASB date ≤ build SPL are patched at framework level
(Y181 ≤ 2025-06-05; Y175 ≤ 2024-05-05). Example: CVE-2023-20963 (WorkSource parcel, ASB
2023-03) patched on both. Framework CVEs covered (advisory facts, ASB ≤ SPL):

| CVE | ASB date |
|---|---|
| CVE-2023-21281, CVE-2023-21282 | 2023-08 |
| CVE-2023-35659, CVE-2023-35674 | 2023-09 |
| CVE-2023-40088, CVE-2023-40129 | 2023-10 |

### Dead surfaces (verified)

- `com.android.dynsystem` DSU front-end removed from image → GSI/DSU boot escalation disabled
  (not the `dontaudit` rule); `platform/boot_chain.md` §GSI/DSU; `GM_AAOS_Y181_SECURITY_ANALYSIS.txt` §6.
- WiFi/TCP ADB compiled out of `adbd` (no runtime workaround):
  `evidence/session-logs/security_assessment_20DEC25.txt:906,909`.

### Silicon / TXE CVEs (advisory facts; Apollo Lake x7-A3960 / TXE 3.0)

| CVE | Advisory scope | GM applicability |
|---|---|---|
| CVE-2021-0146 | Apollo Lake debug-logic activation, physical access | OEM BIOS-patch status unknown |
| CVE-2017-5707 / SA-00086 | TXE 3.0 MFS buffer overflow (PoC ptresearch/IntelTXE-PoC on TXE 3.0.1.1107) | mitigation status unknown |
| CVE-2019-0090 | CSME/TXE Boot-ROM key-forgery, architectural/unpatchable | silicon-generation applicable |

### CVEs not applicable

| CVE / class | Reason |
|---|---|
| Qualcomm / MediaTek / Exynos SoC CVEs | Intel Goldmont silicon, not present |
| ARM TrustZone / SMC TEE, PAC/MTE bypass | Intel TXE, no ARM ISA |
| CVE-2019-7711..7715 (INTEGRITY RTOS 5.0.4 IPWEBS/DNS/Telnet/audit) | GM runs INTEGRITY IoT 2020.18.19 (`evidence/decompiled/ghs_str.txt:5131,38100`); services not present in production IVI partition |

## Keys

`../boot-update-recovery/BOOT_TRUST_ANCHOR_AND_KEYS.md` (§2/§3/§6/§13) and
`../boot-update-recovery/GHS_FILE_MAP_85098662.md` own the trust-anchor and signing-key
facts. This section restates the posture in short form.

| Layer | Key | Replaceable | Status | Evidence |
|---|---|---|---|---|
| Intel CSE/TXE ROM root | silicon-fused RSA-3072 | no | breakable only via CVE-2019-0090/2021-0146/SA-00086 | BOOT_TRUST §2 |
| Boot Guard OEM KM hash | OEM RSA, hash in TXE FPF | permanent after `-closemnf` | FPF committed on tested Y175; enrolled KM hash unverified | BOOT_TRUST §2; see Unverified |
| BPM/SMIP signing | OEM RSA (BPMGEN2/MEU) | OEM-generated | unknown (possibly Intel BXT sample keys) | BOOT_TRUST §2 |
| HLOS AVB root | GM RSA-2048 (`.oemkeys`) | build-time | GM-specific, not AOSP test key | BOOT_TRUST:74 |
| GHS HOSTOS / VIP_APP | GM TSS | build-time | GM-controlled, private key not extractable | BOOT_TRUST §3 |

HLOS AVB OEM RSA-2048 root: SOC bootloader `.oemkeys`, file `85738845`, embedded-ELF offset
`0x301288` (ELF `0xfe8e0`), modulus `00:d8:04:af:e3:d3:84:6c:7e:0d:89:3d:c2:8c:d3:…`, exp 65537
(`BOOT_TRUST_ANCHOR_AND_KEYS.md:74`; GHS_DOWNGRADE §8.3) — not `testkey_rsa4096.pem`/`avb_releasekey.pem`.
`current_android_key` RSA-2048 modulus/exponent and file-form offsets (raw `ghs_isys_a.img`
partition form vs ipk-wrapped `85098662` +0x220): BOOT_TRUST §6/§13, `GHS_FILE_MAP_85098662.md`.
SOC_BOOT (id 23) and SOC_ABL (id 72) carry no GM TSS detached package signature. Intel CSE/Boot
Guard authenticates SOC_ABL instead (`BOOT_TRUST_ANCHOR_AND_KEYS.md:70`;
`GM_AAOS_Y181_SECURITY_ANALYSIS.txt` §5). The private keys stay in the GM HSM; software cannot extract them.
RSA-1024 scan candidate (unvalidated): `RSA1024_PRIVATE_KEY_GHS_INTEGRITY.md`.
gm_protokey software-bypass candidates (`ro.boot.bootreason=warm`; delete
`/data/vendor/gm/security/.validation`; `/data/gmprotokey/trigger/`): untested, listed in
`UNTRIED_ATTACK_VECTORS.md` items 6–8.

GHS HOSTOS image `85098662` is byte-identical across Y175/Y177/Y181/Y181B, sha256 `317ae85c…`
(`BOOT_TRUST_ANCHOR_AND_KEYS.md`; `GHS_FILE_MAP_85098662.md:30`).

## Boot/rollback strings (verified)

| String | Location | Classification |
|---|---|---|
| `VMM: Warning: A/B metatdata CRC failure!` | evidence/decompiled/ghs_str.txt:43973 | "Warning" (not Error/Fatal) |

## Unverified
- Boot Guard FPF fused (`HFSTS6` bit30=1, MKHI `SocCfgLock`=1, `HFSTS1` bit4=0 Manufacturing Mode closed) on Y175 bench — needs: retained `/dev/mei0` capture. `HARDWARE_HYPERVISOR_ATTACK_VECTORS.md` owns this item.
- Enrolled OEM Boot Guard KM hash, Keybox provisioning, reject-vs-measure behavior — needs: bench SPI/MEI reads.
- Production `HDCIEN=0`/`IA32_DEBUG_INTERFACE` MSR lock state on this unit — needs: bench MSR read.
- CVE-2024-36971 / CVE-2023-6931 reachability and capability gates (`CapEff`, `perf_event_paranoid`) from uid=2000 — needs: on-device capability probe.
- A/B metadata CRC32 mismatch is warn-and-continue at boot (no abort, no CRC recalc required to lower rollback counter) — needs: boot test with corrupted misc CRC (evidence/session-logs/RESEARCH_STATE_MAP_JUN2026.md:83).
