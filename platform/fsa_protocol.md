# FSA Protocol

**Device:** GM Info 3.7 (gminfo37)
**Platform:** Intel Apollo Lake (Broxton), Android 12 guest under GHS INTEGRITY
**Research Date:** June 2026 (Y181 `W231E-Y181.3.2-SIHM22B-499.3`), with Y175 live-bench
follow-ups through 2026-11-17
**Data source:** live ADB shell (uid=2000), `evidence/enumeration/Y181/jun2026/` capture,
`DelayedWKSApp.apk` decompilation, Y175 bench port scans and Bus-2 T1 tap captures

**Scope:**
- FSA/NFSA wire format
- service catalog (port/serviceId/partition mapping)
- per-service function tables
- recovered protobuf definitions
- live query results
- FSA-protocol-layer security findings (parser bugs, auth model, injection surfaces)

Vehicle-telemetry content that rides this transport (`DisplaysCoordination`) is in
scope here. This is because the transport framing, not the signal list, is this
doc's subject.

**Evidence legend:**
- `[C]` — confirmed live (ADB/bench/tap)
- `[U]` — reconciled against later live/static data
- `[P]` — protocol/catalog finding that reconciles static data against live data
- `[?]` — unverified/open
- `[F-*]` — named security finding, cross-referenced to the offensive-audit ranking doc

**Related:** [`ethernet_networking.md`](ethernet_networking.md) (VLAN topology, listening ports, partition
addresses, firewall posture) · [`ethernet_networking.md`](ethernet_networking.md) (consolidated
port/VLAN/firewall reference) · [`projection/cluster_navigation.md`](../projection/cluster_navigation.md)
(RemoteModuleHMI rendering pipeline, NFSA naming) · [`vip_ipc_ghs.md`](vip_ipc_ghs.md) (GHS VP
crash semantics) · [`ota_programming_roles.md`](ota_programming_roles.md) (Global-B HMI-only
demotion) · [`research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`](../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md)
(severity ranking for the `[F-*]` findings below)

> **Terminology.** GM's own code names this `com.gm.fsa.service` ("FSA"). The
> jun2026 logcat shows `FSAServiceConnectedClient`, `FSANetCommsService9016`,
> `FSAProperty`, `FSAServiceEventHandler` etc. and the literal log line
> *"FSA: Read Header size 20"*. This document uses the expansion **Feature
> Service Architecture**. [`ethernet_networking.md`](ethernet_networking.md) refers
> to the same layer as **NFSA (Network Function Service Architecture)**. FSA
> and NFSA are the same protocol. `com.gm.nfsa.*` is the cluster-side Java package name
> (see [`projection/cluster_navigation.md`](../projection/cluster_navigation.md)).

FSA is GM's proprietary service-oriented middleware. It runs over TCP between
hypervisor partitions on the vehicle backbone (VLAN 5, 192.168.1.0/24). Each
message has a **20-byte big-endian binary header**. A **Protocol
Buffers** payload follows the header. Service discovery uses SOME/IP-SD multicast to
`239.192.0.1`. Two evidence sources disagree about the discovery **port**:

- live Y181 network scan: UDP **30490**
- decompiled `FSACatalog.java` constant: UDP **3000**

This document does not reconcile them. See
[Open Conflicts](#open-conflicts) for detail.

---

## Wire Format

```
Offset  Size  Field
------  ----  -----------------------------------------
0       2     uint16  serviceId
2       2     uint16  instanceId
4       2     uint16  functionId
6       2     uint16  opType
8       2     uint16  clientHandle
10      2     uint16  MAGIC = 0x5AA5  (decimal 23205)
12      4     uint32  reserved (always 0 on CSM; uptime/seq counter on IPC)
16      4     uint32  payloadSize
20      ...   protobuf payload
```

All multi-byte integers are **big-endian**. The constant `0x5AA5` at offset 10
is a frame sync/magic value. The sender writes it on send. It matches the
cluster wire format in `cluster_navigation.md`. **The receive path never checks
it. It is not a framing gate** (jadx RE, confirmed by the live anonymous-peer
test under [Security Notes](#security-notes)). The runtime log `FSA: Read Header size 20`
confirms the 20-byte header size.

> **Reserved field (offset 12).** The reserved field is `0` in the CSM
> (Android) implementation, but **non-zero on the IPC partition**. Observed
> values are `0x6841b1ec`, then `0x6841b21c`, across successive messages. The
> value increments. It is an uptime/sequence counter, not a constant. Frame
> parsers must not assume zero.

### OpType Values

| Name | Decimal | Hex |
|------|---------|-----|
| Request | 641 | 0x0281 |
| RequestResponse | 674 | 0x02A2 |
| Response | 595 | 0x0253 |
| Processing | 836 | 0x0344 |
| Get | 421 | 0x01A5 |
| Set | 422 | 0x01A6 |
| Status | 343 | 0x0157 |
| Event | 1032 | 0x0408 |

### System FunctionID Values

| Name | Value |
|------|-------|
| Heartbeat | 100 |
| OfferService | 110 |
| RemoveService | 111 |
| FindService | 112 |
| Subscribe | 120 |
| RemoveSubscription | 121 |

---

## Connection Handshake

1. The client opens a TCP connection to the service's `IP:port`.
2. The client sends a **Subscribe** message (`functionId=120`,
   `opType=RequestResponse`, `clientHandle=1`). The protobuf payload is
   `Subscribe_request_response{ functionID: [100] }`. This subscribes to
   Heartbeat.
3. The server replies with a **Response** (`opType=595`). The response carries
   `Subscribe_response`. This indicates which subscriptions were accepted.
4. The server then streams **Heartbeat Status** messages (`functionId=100`,
   `opType=Status`, `clientHandle=0`) every **2000 ms**.
5. The client may then issue **Get / Set / RequestResponse** messages for
   service-specific functions.

The system domain server (`com.gm.domain.server.delayed`,
`DelayedWKSApp.apk`, uid=1000) holds **one** established client connection to
each partition FSA service. Partition FSA servers enforce a single-client limit.
This is why a partition FSA server accepts an ADB-shell connection to it, then
immediately closes it. The Android guest's **own** FSA servers (192.168.1.100) keep
additional connections open. The shell can query them within one established session. A concurrent
second-client case is untested.
Evidence: the jun2026 logcat shows `FSANetCommsService` on port 9016. Ports
9002, 9010, and 9016 are LISTENING in `jun2026/raw/open_ports.txt`.

### Verified interaction (shell → Android guest FSA servers)

```sh
# Subscribe to heartbeat on RemoteModuleHMI (serviceId 0x03EF=1007, port 9002)
printf '\x03\xef\x00\x01\x00\x78\x02\xa2\x00\x01\x5a\xa5\x00\x00\x00\x00\x00\x00\x00\x02\x08\x64' \
  | nc 192.168.1.100 9002

# Subscribe to heartbeat on NetworkAccessManager (serviceId 0x0402=1026, port 9016)
printf '\x04\x02\x00\x01\x00\x78\x02\xa2\x00\x01\x5a\xa5\x00\x00\x00\x00\x00\x00\x00\x02\x08\x64' \
  | nc 192.168.1.100 9016
```

Header byte breakdown (RemoteModuleHMI example):

| Bytes | Field | Value |
|-------|-------|-------|
| `03 ef` | serviceId | 1007 (RemoteModuleHMI) |
| `00 01` | instanceId | 1 |
| `00 78` | functionId | 120 (Subscribe) |
| `02 a2` | opType | 674 (RequestResponse) |
| `00 01` | clientHandle | 1 |
| `5a a5` | MAGIC | 0x5AA5 |
| `00 00 00 00` | reserved | 0 |
| `00 00 00 02` | payloadSize | 2 |
| `08 64` | protobuf | field 1 (varint) = 100 → `functionID:[100]` |

Both services returned the expected Subscribe response and emitted 2-second
heartbeat status frames.

---

## Service Catalog

### Port → Service → serviceId → hosting partition

| Port | Service | serviceId | Active instance(s) |
|------|---------|-----------|--------------------|
| 9001 | CustomChimeDownload | 0xF5 | AMP (.103, offline) |
| 9001 | VehicleDataHubACPFunctions | 1032 | ACP (172.16.4.14) |
| 9002 | RemoteModuleHMI | 1007 | CSM (.100, Android) |
| 9003 | TurnByTurn | 1008 | TCP (.102) |
| 9005 | OnStarFunctions | 1010 | TCP (.102) — active ESTAB |
| 9010 | DeviceInformation | 1001 | all partitions (instanceId varies) |
| 9011 | ProgrammingMaster | 1006 | CSM (.100) — **[P] dead code, see below** |
| 9012 | RemoteReflash | 1025 | TCP (.102) |
| 9013 | VehicleDataHubFunctions | 1028 | GEN12_TCP |
| 9015 | TCPConnectionNotification | 1030 | TCP (.102) |
| 9016 | NetworkAccessManager | 1026 | CSM (.100) — active |
| 9018 | RemoteReflashUI | 1027 | CGM_OTA (.112) — active ESTAB |
| 9019 | VehicleDataHubDataOffboard | 1031 | CGM_OTA (.112) |
| 9020 | DisplaysCoordination | 2027 | IPC (.106) |
| 9021 | FTPCONTROL | — | CSM (.100), dynamic; allowed from IPC; closed on bench |
| 9022 | FTPDATA | — | CSM (.100), dynamic; allowed from IPC; closed on bench |
| 9025 | MAPIMAGE | — | CSM (.100), dynamic; allowed from RSI1; closed on bench |
| 30490 | SOME/IP-SD multicast | — | `239.192.0.1` group (UDP; live-scan-confirmed; see [Open Conflicts](#open-conflicts)) |

This table is the service→address mapping of record. This document keeps the
table here, not in `ethernet_networking.md`, because serviceId/port/partition
is FSA-protocol data. For VLAN topology, switch config, and the general
listening-port/firewall inventory, see
[`ethernet_networking.md`](ethernet_networking.md).

### DeviceInformation instanceId → partition

serviceId 1001 runs on every partition. `instanceId` selects which one.

| instanceId | Device | IP |
|-----------|--------|-----|
| 1 | CSM (Android) | 192.168.1.100 |
| 2 | TCP | 192.168.1.102 |
| 3 | AMP | 192.168.1.103 (offline) |
| 4 | RSI1 | 192.168.1.104 (offline) |
| 5 | RSI2 | 192.168.1.105 (offline) |
| 6 | IPC | 192.168.1.106 |
| 7 | CGM / CGM_OTA | 192.168.1.112 |
| 8 | LOWRADIO | 192.168.1.108 (offline) |

### VCU-variant listening addresses (`ServiceListeningAdressesVCU`, unreachable on bench)

- ProgrammingMaster: `172.16.5.100:9011`
- RemoteModuleHMI: `192.168.118.1:9002` (VCU_AGVM)
- NetworkAccessManager: `172.16.4.100:9016, 172.16.5.100:9016` (dual)

See `projection/cluster_navigation.md` for the VCU/CIP (QNX) inter-VM FSA
topology (`192.168.118.x` / `172.16.5.x`).

### Live capture cross-check — IHU server/client roles (Y175, 2026-10-05)

A live socket snapshot (`net_sockets.txt`) independently confirms the IHU's
server/client split for the catalog above. It also adds timing/direction detail
that the static catalog does not carry:

**IHU as server (LISTEN):** 192.168.1.100:9002, :9010, :9016 — matches the
catalog.

**IHU as client (connects out):** catalog says `.102:9005/9012/9018`
(TCP/CGM_OTA partitions). The live snapshot instead shows uid 1000 (system)
in **SYN_SENT to 192.168.1.112:9010 and 192.168.1.112:9018** (`.112` = CGM,
not `.102`). It also shows an established `192.168.1.100:9016 <-> 192.168.1.100:58814`
loopback-on-vlan5 pair. This capture did **not observe** the `.102:9005/9012/9018` client targets —
not refuted, UNVERIFIABLE-FROM-LIVE. This capture
comes from an out-of-vehicle bench (Radio + Display + GM USB receptacles, no
vehicle bus/ECUs). `.112` (CGM) and `.102` (TCP) are external vehicle nodes.
The bench lacks these external nodes. So the bench expects no response to the SYN_SENT target (`.112`, CGM).

---

## Services in Detail

### DeviceInformation (serviceId 1001) — `IDeviceInformation` fn 1–14

**CSM (Android) — fn1 (GET):** `Harman` / `CSModule` / SW `unknown` / HW
`unknown` / PN `unknown`. **AsBuiltInfo (fn2)** returns `unknown`. The real
as-built config lives on IPC and TCP, not on the Android guest.

**IPC (instanceId=6) — fn1 (GET), CONFIRMED:** Company **`Visteon`**, Module
**`IPC`**, XML Version **`1.0`**, PN/serial empty. (IPC's reserved header field
is non-zero — see Wire Format.)

**TCP (instanceId=2):** connection accepted, Subscribe ACK, then immediate
close (single-client window). **CGM_OTA (instanceId=7):** no response. It likely
accepts only its vlan4 source IP (172.16.4.112).

> **TCP dual-homed on vlan4 (2026-07-01).** With the telematics module's
> cellular antenna connected, `172.16.4.1` now also answers on 9010
> (`DeviceInformation`) and 9012 (`RemoteReflash`). A derived network scan gives
> it the same MAC address as `192.168.1.102`. This indicates the same physical
> module `[I]`. A raw ARP table holds no `172.16.4.1` row, so the identity is
> inferred, not confirmed. The bench did not observe this response.
> See [`ethernet_networking.md`](ethernet_networking.md).
> This is the same accept-then-close single-client behavior as the vlan5 face. A raw
> `rmIdentification`/RemoteModuleHMI frame (wrong serviceId for this port) got
> no response, as expected, since 9010/9012 use serviceId 1001/1025, not 1007.
> `OnStarFunctions` (9005) and `RemoteReflash` (9012) are the two TCP-hosted
> services that connect most directly to cellular/OTA function. The owner should revisit this once
> the team finds a way around the single-client lock.
>
> **[2026-11-13, live Bus 2 T1 tap] Radio also behaves as a client toward these same two
> ports — [C].** The observers posed as the gateway `.102` identity on vlan5.
> They saw the radio **initiate outbound TCP SYNs** on **9005** and **9012**
> roughly every **~4 s**. The radio got RST each time. Nothing listened
> host-side. This is the reverse direction from the
> accept-then-close hosted behavior above. The radio itself polls/retries toward the
> gateway's `OnStarFunctions`/`RemoteReflash` ports. [?] This capture window does not characterize the
> cadence beyond this (retry-backoff vs. steady poll not distinguished). The
> team did not test whether a new listener triggers a Subscribe/Heartbeat
> FSA handshake. See
> `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/BUS2_DIRECT_T1_TAP_BREAKTHROUGH_2026-11-02.md` §8.3 (external archive, not in repo).

### NetworkAccessManager (NAM — serviceId 1026, instance 1, CSM port 9016)

| FunctionID | Method | Type |
|-----------|--------|------|
| 2601 | `networkRequest` | RequestResponse |
| 2602 | `provideNetworkList` | RequestResponse |
| 2603 | `sessionNotSuccessful` | Request |
| 2604 | `networkStatus` | Event |
| 2605 | `AKAChallengeRequest` | Event |
| 2606 | `postAKAChallengeResponse` | Request |
| 2607 | `getControlledECUList` | Get |
| 2608 | `postEAP_AKA_Identity` | Request |
| 2609 | `postEAP_AKA_Identity_Response` | Request |
| 2610 | `EAP_AKA_Identity_Request` | Event |
| 2611 | `postVLANsAvailable` | Request |

The AKA / EAP-AKA functions implement **3GPP AKA** and **EAP-AKA**. These are
SIM-based authentication protocols for the cellular network. NAM brokers the challenge/response between the
telematics SIM (TCP/CGM side) and the network. NAM also manages which VLANs/ECUs get
off-board connectivity.

**Live results, bench off-network (initial pass):** `provideNetworkList`
(fn2602) returned 1 entry — `display="None"`, `networkType=0` (`NAM_NONE`),
raw `0a 0c 0a 08 08 00 12 04 4e 6f 6e 65 10 00`. `networkStatus` (fn2604)
subscribe `08 AC 14` → `{functionID:2604, successful:true}`, no events in 10 s
(varint 2604 = `0xAC 0x14`, not `0xCC 0x14`). `getControlledECUList` (fn2607,
GET) returned empty. Android NAM controls no ECUs. The initial `networkRequest`
(fn2601, CELLULAR/WIFI, APID="CSM") got no Response. The test did not check
the payload against the full required fields (see protobuf field layout below).
Missing fields are another possible explanation. The team did not establish
off-network state alone as the cause.

**Live test (on-radio over USB ADB):** with the full
request layout, NAM9016/RemoteModuleHMI9002/DeviceInformation9010 all accepted
instance-1 heartbeat subscriptions and streamed heartbeats. NAM2602 with the
APID-string request returned the single `None`/NAM_NONE entry.
2607 again returned an empty controlled-ECU list, and HMI705 returned an empty
app-list status. Correctly formed NAM2601 Wi-Fi and cellular acquire/release
pairs (temporary probe APID, synthetic network name) all four received
function2601/op595 responses. NAM logs confirmed required fields present and
dispatch to `WifiTrackerService`/`TcpTrackerService`. All returned network
status 0/DOWN. The test did not demonstrate an off-board link or NAT forwarding. Wi-Fi was
enabled before and after the test. The Wi-Fi-release log line "Disabled WiFi"
is unconditional text, not an actual state measurement. None of this proves
host-to-radio T1 reachability. It is on-radio socket exchange over USB ADB.

**Transport note:** use bidirectional `adb shell -T` to pipe FSA request
bytes into on-radio `nc`. `adb exec-out` did not deliver request stdin in this
harness. So the initial no-reply trials above are invalid service negatives,
not confirmed negatives. Localhost ADB forwards also closed without replies
because the FSA listeners bind the radio's VLAN address, not loopback. Direct
host-to-T1 attempts returned `[Errno 65] No route to host`. External peer
emulation for 9012/9005/9018 remains unperformed, not exhausted. Temporary
clients used bounded timeouts. No active FSA service was stopped or replaced.

**Static control consequences (current Y175; live request dispatch above):**
`WifiTrackerService` gates whether Wi-Fi turns on, through
`GMWlanServiceManager.canWifiEnabled()`. It checks the requested SSID before
proxy setup. It can release an app, or disable Wi-Fi, when the last app leaves
in state 3. Proxy enable calls `setIpForwardingEnabled(true)`,
`startInterfaceForwarding(networkInterfaceName,WIFI_INTERFACE)` and
`enableNat`. Disable reverses NAT/interface forwarding without an explicit
global-forwarding reset in the inspected code. `TcpTrackerService` resolves the
source IP and changes controlled-ECU allowed state. The inspected code does not prove
a firewall effect. These are network-policy controls, not a shell/debug API.

### Remote update and OnStar coordination (current Y175, 2026-11-15)

| Service | Recovered role | Applicability limit |
|---|---|---|
| RemoteReflash, port 9012, service 1025 | TCP-partition peer; fn1903 notifyRRUpdateStatus, fn1904 requestOMADMSession event | Not a radio listener or generic file flasher. |
| OnStarFunctions, port 9005, service 1010 | TCP-partition peer for status, TTY and location | No root/shell API demonstrated. |
| RemoteReflashUI, port 9018, service 1027 | Update coordination functions 2501–2513, including DM-tree read | Coordination and data access do not establish arbitrary updater/file execution. |

These roles come from the current matched APK noted in the schema section,
not the cached older APK. No live FSA calls accompanied this static follow-up.
See [`ota_programming_roles.md`](ota_programming_roles.md) for who actually
flashes what (ProgrammingMaster/CGM/VIP roles, DPS module inventory).

### RemoteModuleHMI (serviceId 1007, CSM port 9002) — Cluster HMI bridge

Android hosts the server. The Visteon **IPC connects as client**
(`192.168.1.106:65343 → 192.168.1.100:9002`, ESTABLISHED), to receive display
commands and send interaction responses. See
[`projection/cluster_navigation.md`](../projection/cluster_navigation.md) for
the navigation-glyph / maneuver-enum rendering pipeline that rides this service.

- **Android → IPC (events, push):** `overlayRequest`, `screenRequest`,
  `overlayCancelled`, `imageWidgetDataUpdate`, `labelWidgetDataUpdate`,
  `listContentChange`, `progressBarDataUpdate`, `activityIndicator`,
  `stopActivityIndicator`, `genericSWCEthernetFeedback`, `listRowUpdate`,
  `moveToTopOfList`
- **IPC → Android (RequestResponse):** `uploadAssets` (fn700), `callbackMethod`
  (fn709), `clientFocus` (fn712), `listSlice` (fn711), `assetsProcessed`
  (fn714), `overlayResponse` (fn703), `rmIdentification` (fn706)
- **IPC reads property:** `getServerAppList` (fn705)

**Cluster App IDs** (`ClusterHmiManager.java`): `CSM_APP_AUDIO=1`,
`CSM_APP_PHONE=2`, `CSM_APP_NAVIGATION=4`, `CSM_APP_OTHER=8`.
**View IDs:** `cluster_view_id`, `hud_view_id`, `all_view_id`.

**Confirmed shell session, as a fake IPC client:**

1. Subscribe (fn120) → heartbeat received. Event subs (fn701–720) are silently
   rejected (events push to all registered clients, not subscribe-based).
2. `rmIdentification` (fn706, RequestResponse, empty variantID) →
   frame `03ef 0001 02c2 02a2 0002 5aa5 00000000 00000000`,
   response `0a 04 08 01 10 02` = `extendedAssets:[{1:1,2:2}]`, no error →
   **registered as an HMI module**.
3. `getServerAppList` (fn705, GET) → frame `03ef 0001 02c1 01a5 0003 5aa5 …`,
   3-byte Status payload (minimal app list — bench).
4. `clientFocus` (fn712, RequestResponse, empty list) → frame
   `03ef 0001 02c8 02a2 0004 5aa5 …`, response `0a 00` = empty result → **SUCCESS**.

**Proto structures:**
- `ClientFocus_request_response`: 1(rep) `focusedWidget` { 1: ID string (e.g.
  `cluster_view_id`); 2: focusRow int32; 3: focusWidget enum tabOrderType }.
- `ScreenRequest_event` (push): 1: ID string; 2: persistenceFlag bool; 3: screen
  enum screenType.
- `RMIdentification_request_response`: 1: variantID string ("Info3x", "VCS", or
  empty).
- `RMIdentification_response`: 1: error enum methodResponseErrorType;
  2+: extendedAssets repeated { 1: assetType, 2: count }.

`fsaCatalog.FunctionID.RMIDENTIFICATION` = fn706. Function IDs map directly to
`@FSAFunction(id=N)` Java annotations.

### DisplaysCoordination (IPC serviceId 2027, port 9020) — Vehicle telemetry

Visteon IPC (192.168.1.106:9020) hosts this service. It is not connected on
bench (SYN timeout, no RST). This is likely a switch ACL, or no response to
unknown clients. It is distinct from "connection refused". This is a documented FSA attack surface (see
[Security Notes](#security-notes)) that the team did **not** live-fire: the
host is unreachable off-vehicle on this bench. When the vehicle is on, it exposes:

- **READ (FSAProperty):** `getEngineOilLife`, `getTirePressure`,
  `getAirFilterLife`, `getBrakePadLife`, `getFuelEconomyKm_L`,
  `getFuelEconomyL_100km`, `getAverageVehicleSpeed`, `getBatteryVolts`,
  `getCoolantTemp`, `getOilPressure`, `getTransmissionFluidTemp`,
  `getTransmissionFluidLife`, `getDieselExhaustFluid`, `getEngineHours`,
  `getTrailerBrake`, `getTractionAndStability`, `getOffRoad`, `getTireLoad`,
  `getACCSpeedLimitStatus`, `getHUDOnOffStatus`, `getIPCLayout`,
  `getIPCSpeedConfig`, `getLifetimeFuelEconomyKm_L`, `getTrafficSignMemoryStatus`
  (+ more)
- **WRITE (RequestResponse):** `resetOilLife`, `resetFuelFilterLife`,
  `transmissionFluidReset`, `postTPMS_Relearn`, `setIPCLayout`,
  `setIPCSpeedConfig`, `postHUDUpDownButtons`, `postHUDIntensityButtons`,
  `postHUDOnOffButtons`, `postIPCNAV`, `postAugmentedReality`,
  `postTractionandStabilityRequest`, `postUnits` (+ more)

### TCPConnectionNotification (TCP serviceId 1030, port 9015)

Single function `tcpConnectionNotificationEvent` (fn3001, Event): the TCP partition
notifies Android when the TCM (Telematic Control Module) connects/disconnects.
This is not connected on bench (needs active cellular modem).

---

## Recovered Protobuf Definitions

These come from the FSA-annotated message classes in the Y175 `DelayedWKSApp` build (SHA-256
`5916ad9f7d40d2683e4dac49b7cc5086104dd27042c7fc32716fc3094288e241`). Both
the Protos and the active legacy Nano serializer confirm them.

**`NetworkRequest_request_response`:**

| Field | Value/type |
|---|---|
| 1 | networkName, nested translated/display-name message |
| 2 | networkType, integer |
| 3 | aPIDString, string |
| 4 | networkAccess, boolean |
| 5 | sourceIPAddress, string |
| 6 | networkCost, integer |
| 7 | sourcePort, uint32 |

Active `NAMFsaMessenger` requires fields 2/3/4/5 present before it calls the
network tracker. (The prior four-field networkType/APID/priority/handle
layout, used in the first NAM test pass above, was incorrect.)

**`ProvideNetworkList_request_response` / `_response`:** request field 1 is
APIDString, **not a network-type filter**. Response field 1 networkList
(repeated) contains field 1 networkName and field 2 networkType enum
0=NAM_NONE,1=WIFI,2=CELLULAR.

**`NetworkStatus_event`:** 1 networkType; 2 status (connected/disconnected);
3 networkName{display}.

**`ControlledECUList_status`:** 1 eCUList (repeated) { 1 eCUName string; 2 vLAN
uint32 }.

**`DeviceInfo_status`** (6 string fields):

| # | Field | CSM | IPC |
|---|-------|-----|-----|
| 1 | company/manufacturer | `Harman` | `Visteon` |
| 2 | module | `CSModule` | `IPC` |
| 3 | swVersion/xmlVersion | `unknown` | `1.0` |
| 4 | hwVersion | `unknown` | *(empty)* |
| 5 | partNumber | `unknown` | *(empty)* |
| 6 | serial | *(empty)* | *(empty)* |

**`AsBuiltInfo_status`:** 1 asBuiltData (repeated bytes/string — VIN, options);
2 blockId (uint32).

**`VDHControlParameter_request_response`:** 1 parameterId (uint32); 2 value
(bytes/varint).

**`Subscribe_request_response` / `_response`:** request 1 functionID (repeated
uint32); response 1 functionID (uint32 echoed), 2 successful (bool).

---

## Live Query Results — Notable

### IPC ECUResetInfo (fn4, instanceId=6) — GHS Virtual Processor crash

An FSA query returned a crash record. The query used
`ReadECUResetInfo_status`, field 1 `eCUResetInfo` { timestamp, reason }. The
record is a decoded crash record for a **Virtual Processor** in the GHS
INTEGRITY hypervisor. The record reads: `"VP Failure ID: 007, Error ID:
0x0C03"`. Its timestamp is `1970-01-01 00:03:19` (epoch+199 s). The clock was
unset at the crash. This confirms that the IPC partition has visibility into
VP failure events in the hypervisor. The following belong to
[`vip_ipc_ghs.md`](vip_ipc_ghs.md):

- the raw bytes
- the full decode
- the VP-to-partition-name correlation
- the `0x0C03` error-code analysis

This FSA-layer
summary exists only to record *how* the data was obtained: a query over FSA,
not a VIP-side log pull.

---

## Security Notes

- The FSA wire layer has **no authentication**. It has only a constant magic
  `0x5AA5` (see Wire Format; written on send, never checked on receive) plus
  a length field.
  The system infers peer identity from source IP. Where enforced at all, `iptables`
  (INPUT policy DROP) and the single-client limit enforce it, not the
  protocol. See `projection/cluster_navigation.md` for the (unverified)
  cluster-injection topology analysis and
  `research/security/GM_AAOS_Y181_SECURITY_ANALYSIS.txt` for the broader posture.
- The Android guest's FSA servers (9002/9010/9016) accept unauthenticated
  Subscribe/Get/RequestResponse from the unprivileged shell (confirmed above).
- **[C] No authentication at the FSA protocol/app layer — jadx RE + live
  validation (2026-09).** The accept loop caps clients at 6 and dedups by
  source IP. The only gates ever checked **inside the FSA code itself** are
  equality of `serviceId`/`instanceId` against constants that are public in
  every FSA client APK. There is no TLS, no crypto, and no allow-list *in the
  protocol*. **Live-proven on the `gm_emu` emulator:** an anonymous vlan5 TCP
  peer sent one 22-byte fkt120 SUBSCRIBE frame (`opType=674`). The real
  cluster service subscribed it to StateOfHealth and streamed live HEARTBEAT
  data. A follow-up GET (`opType=421`) returned a live property value. Tools:
  `~/gm_emu/ae/{fsaprobe,fsalisten4}` (raw-syscall `connect`/`accept4` to
  bypass the netd fwmark handshake, required because the emulator has no
  default data NIC). Full writeup:
  [`../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md`](../research/mdi2-bench-sessions/AE_RESEARCH_HANDOFF.md).

  **Real-radio network gate (bench, Y175 2026-11-02 T1 tap):** a full 1–65535 scan
  from the external wire found a source-IP allowlist. This allowlist gates 9002
  and 9016 on the real radio (`{.106,.109,.112}` and `{.102,.112}` respectively). A
  non-allowlisted source gets no TCP reply before any FSA frame is parsed. The FSA
  protocol itself has zero app-layer authentication (true on both emulator and real
  radio). The physical radio additionally fronts the exposed FSA ports with a
  network-layer (netfilter) source-IP gate that the emulator does not model. So
  "any client that can reach a CSM FSA port can speak it" holds as a protocol
  statement. But a client that reaches 9002/9016 from the external wire needs an
  allowlisted source IP. The team did not verify whether other FSA-hosting
  ports and instances (vlan4, other partitions) carry the same gate.
  See `research/security/GM_AAOS_Y181_SECURITY_ANALYSIS.txt` and
  `GM_research/aaos/gm_aaos/2024_Silverado_ICE/analysis/Y175_2026-11-02/source_notes/T1_RADIO_NETWORK_STRUCTURE.txt`
  (external archive, not in repo) for the full allowlist table.

### [F-inject] Cluster-injection surface

`REQUEST`/`REQUESTRESPONSE` (`opType=641`/`674`) for `fktId >= 700` dispatch
straight into `ClusterViewManager` via the method handler. There is no
additional gate beyond the service/instance check above. The functions
include:

- `712` `CLIENTFOCUS` (moves cluster focus)
- `700`/`714` asset state
- `707`/`708`/`710`/`711`/`713`/`715` widget data
- `720`/`721` activity indicator

Any anonymous peer that can reach `9002` can drive the instrument cluster.
The protobuf field validation for each individual method is not yet
examined. Dispatch happens via the method
handler on `REQUEST`/`REQUESTRESPONSE` (`opType=0x02a2=674`) only. `opType 1032`
(Event) in the router drives `OfferService`/discovery multicast and never reaches
`ClusterViewManager` (deobfuscated FSA service library RE `com/gm/fsa/service/`,
router `f/d.java`, `f/h.java`, `h/b.java`).

Ranked severity:
[`research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`](../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md).

### [F-udp] UDP/multicast discovery-listener crash (AIOOBE) — HIGH, unauthenticated

`NetCommsService.DiscoveryListenTask.SocketRead()`
(`com/gm/fsa/service/NetCommsService.java:212-258`) and the `FSAMessage(byte[])`
constructor (`FSAMessage.java:55-77`) are compiled into every FSA-hosting app
(9002/9010/9016/etc, shared library). The UDP receive buffer is a **fixed 256
bytes** (`NetCommsService.java:214`). The code reuses this same buffer every
iteration. The listener joins multicast group `239.192.0.1`. It binds the
port given by the `FSACatalog.java:97,115`
constant. That constant is **3000** in the decompiled source. See
[Open Conflicts](#open-conflicts) for the discrepancy against the
live-scanned **30490**. `FSAMessage` reads
`payloadLength` from header bytes 16-19 (attacker-controlled int32). It then
allocates `new byte[payloadLength]`. It calls
`System.arraycopy(data, 20, bArr, 0, payloadLength)`.
`data` is always the 256-byte UDP buffer regardless of actual datagram size.
`payloadLength` in `[237, allocatable-range]` overruns the 256-byte source
array. The `arraycopy` is wrapped in
`catch(NegativeArraySizeException){}catch(OutOfMemoryError){}` but **not**
`catch(ArrayIndexOutOfBoundsException)`. The AIOOBE escapes uncaught.
`DiscoveryListenTask.run()` (`NetCommsService.java:221-238`) only catches
`IOException` — no RuntimeException/Error handler. So this AIOOBE
kills the discovery-listener thread **permanently** (process survives, SOME/IP-SD
discovery is dead for that process from then on). Contrast: the TCP ingest path
(`FSAServiceConnectedClient.java`) sizes its buffer correctly
(`new byte[20+payloadLength]`). Its `run()` does catch RuntimeException. The
bug is unique to the UDP/multicast path. Unauthenticated: connectionless,
spoofable source, no client-slot cap, no dedup (those only exist on the TCP
accept loop). Blast radius: every FSA-hosting process on the vlan5 segment
joins the same multicast group. One spoofed packet kills discovery in all of
them simultaneously.

**PoC shape (Phase 2).** This needs a UDP sender.
`fsaprobe`/`fsalisten4` are TCP-only. Send a 20-byte datagram to
`239.192.0.1:3000` (or `:30490`). Verify empirically which port the real
radio binds, before you build the PoC. Set bytes 16-19 to a large
`payloadLength` (e.g. `0x00001000`).

### [F-udp-inject] UDP/multicast connectionless FSA injection bypasses all gates — HIGH

Same UDP ingest path as above: `DiscoveryListenTask.SocketRead()` builds an
`FSAMessage` and queues it with `sender=null` (`NetCommsService.java:253`).
**It never calls `validateHeader()`**. That check (the only place
serviceId/instanceId equality is enforced, see the `[C]` note above) exists
only on the TCP path (`FSAServiceConnectedClient.java:253-260`). The message
router dispatches purely on opType+functionId. It never re-checks serviceId. A
spoofed/forged multicast UDP datagram can therefore drive the same
unauthenticated cluster-injection primitives as the TCP path above (opType
641/674, see the `[C]` correction). It does this connectionlessly and spoofably. It does not
consume one of the TCP accept loop's 6 client slots. It also bypasses the
source-IP dedup that gates TCP. The payload is capped at 236 bytes (256-20 header).
It fits `clientFocus`/`screenRequest`/`listSlice`/`activityIndicator` protobuf
payloads. Open item: this needs live confirmation that handlers that change
state (not just request-response handlers) actually fire with a null sender.
Fire-and-forget EVENT/SET handlers are the most likely to work. They do not
need to respond to the sender. Ranked writeup:
[`research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md`](../research/security/AAOS_OFFENSIVE_AUDIT_PHASE1_SEP2026.md).

### [F-bugs] Two FSA parser bugs (shared code, both `9002` and `9016`)

1. **Unbounded allocation / RAM-DoS.** `payloadLength` (signed int32, offset
   16) is checked only for `>= 0`. So a single 20-byte header with no
   payload can declare a length up to ~2 GiB. This drives
   `new byte[20+len]`. The
   allocation is caught by `catch (OutOfMemoryError)`. So the process survives.
   **Live-proven DoS (2026-09).** One 20-byte frame, with
   `payloadLength = 0x40000000` and no payload bytes sent, forced the real
   `com.gm.cluster` process to attempt a 1,073,741,856-byte allocation. The
   log showed: `"Forcing collection of SoftReferences for 1024MB allocation"`.
   Blocking GCs followed. The process then caught an `OutOfMemoryError`.
   This is repeatable at one cheap packet per shot.
   It is a GC-stall + soft-cache-flush DoS against the cluster process, with no crash.
2. **Framing desync on rejection.** When `serviceId`/`instanceId` fails the
   equality check, the code does not drain the payload bytes already on
   the wire before the next read. The next 20 bytes are misread as a
   header. This puts the connection into permanent TCP framing desync, for
   its remaining lifetime.

### [P] ProgrammingMaster (9011) is dead code

The FSA catalog above is a **static compiled-in table**, not a live picture of
what runs. `ProgrammingMaster` (serviceId 1006, fktId cluster 201–231, catalog
port 9011) is compiled into the CSM image. But the class is **never
instantiated** in any decompiled app on this build. Port 9011 is never
bound. A live scan sees only `9002`/`9010`/`9016` LISTEN. The static catalog
lists a 9011 server that the live-scan port list does not. Global-B demoted infotainment
from Programming Master to HMI-only (see
[`ota_programming_roles.md`](ota_programming_roles.md)). The catalog
was never pruned of the dead entry. [`ota_update_stack.md`](ota_update_stack.md)
and [`ota_programming_roles.md`](ota_programming_roles.md) independently
confirm this finding. Neither re-derives it. Both cite this section as the
source finding.

---

## Open Conflicts

- **SOME/IP-SD discovery port: 30490 vs 3000.** The intro and Service Catalog
  state UDP **30490** (live Y181 network scan, confirmed empirically on the
  real radio). The `[F-udp]` finding's code citation (`FSACatalog.java:97,115`,
  decompiled) hard-codes UDP **3000**. This document does not reconcile these values.
  It is unresolved which value the live radio actually binds for discovery.
  It is also unresolved what the inspected code constant says. It is
  unresolved whether the constant is overridden by a config or build
  variant. Confirm these values empirically (packet capture on
  both ports) before you build any UDP PoC against the discovery listener.

## Cross-References

- [`ethernet_networking.md`](ethernet_networking.md) — VLAN topology, listening ports,
  partition addresses, firewall posture
- [`ethernet_networking.md`](ethernet_networking.md) — consolidated VLAN/port/
  firewall reference (service→address mapping stays in this doc; general
  network topology lives there)
- [`projection/cluster_navigation.md`](../projection/cluster_navigation.md) —
  RemoteModuleHMI cluster nav pipeline, maneuver enum
- [`vip_ipc_ghs.md`](vip_ipc_ghs.md) — GHS INTEGRITY hypervisor, VP crash
  decode/semantics (raw bytes and full analysis live there, not here)
- [`ota_programming_roles.md`](ota_programming_roles.md) — who actually
  flashes what; Global-B HMI-only demotion behind the dead ProgrammingMaster
- [`diagnostics/ethernet_uds_diagnosticsd.md`](../diagnostics/ethernet_uds_diagnosticsd.md)
  — the separate (non-FSA) UDS-over-TCP diagnostic channel on port 49156
- Source data: `evidence/enumeration/Y181/jun2026/raw/{logcat,open_ports,binder_services}.txt`

## Unverified

- OnStar/`RemoteReflash` gateway-port cadence (`[?]` above): not characterized beyond a single observation — needs: a timed capture of the gateway's `OnStarFunctions`/`RemoteReflash` traffic.
