# diagnosticsd Network Topology

> Part of the [`diagnosticsd` Ethernet UDS bridge](ethernet_uds_diagnosticsd.md) doc set (port 49156).

---

## Android → diagnosticsd → CAN UDS surface (non-MDI2)

An Android→`diagnosticsd`→CAN UDS `$22` ReadDataByIdentifier surface exists. It is distinct
from the Ethernet-UDS bridge. An observed `Incoming payload: 22 F1 A0 00` read (MEC /
DID `F1A0`) goes through `diagnosticsd` onto the CAN diagnostic bus and back. An Android-side
permission check (`"Check Permission first ... any DiagnosticDataID"`) gates access
before the DID read is dispatched. Three items are unverified (see `## Unverified`).
They are the exact permission string/holder, and whether the uid=2000 shell can reach the surface or a signed app is necessary.
The third item is whether the surface exposes `$2E`/`$31` beyond the single observed DID.

Direct T1 tap, `172.16.4.100:49156` (diagnosticsd, vlan4). The tester reaches it when it poses as CGM `.112`
or RTOS `.107` on a direct T1 tap (BUELEC media converter, no switch in path). A switch
silently strips the 802.1Q VLAN tags that the tester needs to reach vlan4/vlan5. diagnosticsd is a root
TCP server bound `0.0.0.0:49156`. A source-IP allow-list of exactly
`{172.16.4.107, 172.16.4.112}` gates it. A sweep of all 253 vlan4 source addresses and TCP 1–65535
found no other allow-listed identity or listening port. The tester/session sequence
(tester `0x00F4`) returns a level-1 `67 02` grant. For direct-T1 routine results, including the
calibration clear, see the [routine/recovery reference](diagnosticsd_routines_and_recovery.md).
No DoIP service was confirmed. Source (external archive, not in repo):
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/Y175_LIVE_RADIO_T1_SECURITY_ASSESSMENT_2026-11-02.md`,
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` §9.

---

## vlan4 = internal GHS fabric; diagnosticsd forwarding target; bench-reachability of the VIP/UDS path

diagnosticsd is a root TCP server on `:49156`. The captured firewall rule is inbound:
`.107`/`.112` connect into it (`iptables_rules_file.txt:35-36`). No
`ESTABLISHED 172.16.4.100↔172.16.4.107` exists in any Y181/Y175 capture. That line traced
to a *gminfo37* reference doc for a different platform. diagnosticsd does not dial out to
`.107`. The `.107` host is a client that connects in.

Binary symbols: `libdiagnosticsdebugproxy.so`, `MESSAGE_SECURITY_ACCESS_VIP`,
`toVIPResponseCode`. `ProxyOfExtComp` is not in the binary.

RH850 is a separate MCU with a VIP↔SoC HDLC UART link. The UART-derived diagnostic channel
is 6. See [IPC channel map](../hardware/teardown.md#ipc-channel-map-from-vip-uart-log).

Bench results:
- The external client (tester `0x00F4`) reached Android `diagnosticsd`, read software
  identification, entered extended session and obtained a level-1 `67 02` grant.
  The client did not need an app-registration step.
- Selected direct-T1 routines completed, including calibration clear. RequestDownload
  remained rejected. The tested ECUReset did not reboot Android. Stock LTZ programming
  succeeded over MDI2 (separate transport). See
  [routine/recovery record](diagnosticsd_routines_and_recovery.md). The tests did not give an Android root or
  GHS shell. Diagnostic SecurityAccess does not change the Android UID or
  SELinux domain.
- Diagnostic-internal and root file-service HAL shell queries returned
  `does not exist, or no permission to connect`. The updater returned
  `No shell command implementation.`
- The UDS responses are live Y175 results. Y181B static address/session handlers inform them.
  The binaries are not byte-identical.


## Working T1 ADB follow-up

Working radio ADB listener: TCP 9040 (the shipped firewall allows this port for the chosen
VLAN-5 source identity). A source-bound host relay on loopback TCP 19040 provided the ADB
transport. A shell returned UID 2000. The firewall is default-deny. It matches interface,
source/destination address and destination port. TCP 5555 is unavailable through the tested
T1 policy. The procedure did not need a firewall rule change, root shell, diagnostic unlock or privileged app
conversion. Procedure: [networking reference](../platform/ethernet_networking.md#4-listening-ports-and-network-adb),
`GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` §9.2 (external archive, not in repo). Keep the allowed source binding. Port 9040 alone is insufficient. This adds an Android shell transport. It does not add a new
UDS service or direct GHS access.

RH850 calendar timestamps are a separate clock from the Android clock.

## Unverified
- Android→diagnosticsd→CAN `$22` permission name/holder; reachability from uid=2000 shell vs signed app; exposure of `$2E`/`$31` beyond the single observed DID — needs: permission-check trace and a multi-service test.
- Internal Android→GHS→VIP forwarding chain and a currently reachable GHS partition — needs: a traced live path; external T1 probes did not reach candidate GHS endpoints.
- `.112` vendor identity ("Bosch") — needs: OUI/identity evidence; raw scan OUI unknown (possibly Harman/Samsung); only the external-OUI vs internal/synthetic split is established.
- NRCs `$10 03→7F 10 10`, `$27 01→7F 27 10` and "session gate strictly upstream of the VIP forward" — needs: a traced call order; currently inferred from libuds handler strings only.
