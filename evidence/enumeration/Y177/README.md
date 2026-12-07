# Y177 (Y177.6.1 GAS) SELinux / Policy

**Provenance:** extracted 2026-09-26 from the Y177 USB update package (NOT a live-device pull) —
`firmware/update_packages/Y177/` blobs `86283152` (SOC_SYSTEM), `86283156.zip` (SOC_VENDOR),
`86283160` (SOC_PRODUCT), all ext4 inside zips per `delivery_manifest.csv`. No live Y177
`getenforce` capture exists (no Y177 device was enumerated); no `raw/selinux_status.txt` is present.

`pulled_files/`:
- `plat_sepolicy.cil`, `vendor_sepolicy.cil`, `plat_pub_versioned.cil`, `product_sepolicy.cil` — CIL policy sources.
- `sepolicy` — the monolithic loaded binary policy (byte-identical to vendor `precompiled_sepolicy`, sha256 `aacb46c3fb9510fe6ccc528fee7f3db0bb41694e1342fc9117ab7edcb1e8f18e`; `shasum -a256 evidence/enumeration/Y177/pulled_files/sepolicy`).
- `build.prop` — `/system/build.prop`.

**Facts (firmware-proven; see `../../../research/security/UNTRIED_ATTACK_VECTORS.md` for the full chain):**
- `ro.build.type=user`, `ro.secure=1`, `ro.debuggable=0`, release-keys → locked user build.
- **0 permissive domains** across all CIL sources.
- `plat_sepolicy.cil` is **byte-identical to Y181's** → no permissive policy change existed Y177→Y181.
- Boot cmdline (`86283154`) effective final tokens: `enforcing=1 androidboot.selinux=enforcing buildvariant=user`.
- Conclusion: **Y177 boots SELinux Enforcing.** There is
  no VIP/MEC→SELinux lever (unlike the deliberate ADB `is_secure_mode` hook).
