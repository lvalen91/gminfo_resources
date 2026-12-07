# diagnosticsd — Worker-Starvation DoS

> Part of the [`diagnosticsd` Ethernet UDS bridge](ethernet_uds_diagnosticsd.md) doc set (port 49156).

---

## Oversized-Payload Behavior

| PAYLOAD_LEN | Behavior |
|------------|---------|
| `0x00000000` | Closes immediately only if the client also half-closes (FIN/`shutdown(SHUT_WR)`) after the header. Holding the socket open past the 8-byte header with no half-close hangs indefinitely (confirmed ≥8 s) even for a declared length of 0. |
| `0x1000`–`0x40000000` (tested up to 1 GiB) | Connection is held open, blocking, waiting for the declared byte count or EOF. **No response, no rejection, no RST.** |
| `0x7FFFFFFF` / `0xFFFFFFFF` | Same blocking behavior — no response, connection held open. |
| Unsigned-wrap boundary values (`0xFFFFFFF0`–`0xFFFFFFFF`, targeting the `payload_size + 9` arithmetic in `sendResponse`) | Behave identically to any other nonzero declared length — connection blocks, no distinguishing response. The wraparound in `sendResponse`'s check could not be triggered from the wire; that check is not reached until a *response* is being built, which never happens because `readAvailableData()` never gets enough bytes. |

**`SockAdaptor::sendResponse`** allocates a **128 KB stack buffer**
(`sub rsp, 0x20008`) with a stack canary; the size check
(`"Payload size too large: %d"` when `payload_size + 9 ≥ 0x20001`) is unsigned
and relies on `getPayloadSize()` being pre-bounded by `EthernetConverter`
(`"Reported Payload Size is incorrect (Payload Size %d vs Data Payload Size %d)"`)
before `sendResponse`.

**Confirmed live, black-box, no binary access required:**

- **No pre-allocation.** Declaring PAYLOAD_LEN up to 1 GiB and sending zero
  payload bytes produces **no measurable `VmRSS` growth** (`9524 kB` flat,
  `/proc/598/status`, before/during/after) across 3 simultaneous such
  connections. This **rules out** a `malloc(PAYLOAD_LEN)`-before-check
  memory-exhaustion primitive — `readAvailableData()` reads into a bounded
  buffer incrementally rather than allocating the declared size up front.
- **Confirmed: trivial unauthenticated worker-starvation DoS.** The receive
  path blocks synchronously per-connection until either (a) the declared byte
  count arrives, or (b) the peer half-closes. There is **no read timeout** on
  this path. With as few as **3 concurrent connections** that send a valid
  8-byte header and then withhold the declared payload (never closing), a
  **4th, fully well-formed diagnostic request from a separate connection times
  out completely** (≥3 s, no response). A single stalled connection alone
  measurably serializes/delays (but does not fully block) a concurrent
  request (0.02 s → 1.32 s), consistent with a very small (~2–4 slot)
  concurrent-handler capacity. The process has 10 OS threads total; thread
  count does not grow with stalled connections. Measured latency points: N=1
  0.02 s → 1.32 s; N=2 0.02 s → 2.55 s (see
  [`ethernet_uds_diagnosticsd.md` Open Question #6](ethernet_uds_diagnosticsd.md#open-questions)).
  Whether the limit is a fixed-size handler slot pool or a single serialized
  dispatcher iterating connections is unresolved (see `## Unverified`).
  - **Effect:** the root `diagnosticsd` (UID 0, all capabilities), a root TCP
    server on `:49156` that `.107`/`.112` (vlan4) connect into, stops servicing
    any client — including RTOS/tester connections and any Techline/MDI tester —
    for as long as ≥3 incomplete connections are held open.
  - **Recovery:** fully recoverable. Closing the stalled connections restores
    normal ~20 ms response times immediately; the daemon PID, `VmRSS`, and
    thread count are unchanged after the test (no crash observed).
  - **Reachability:** exploitable from the unprivileged Android shell
    (uid=2000) over loopback, and — per the firewall rules in
    [`platform/vehicle_network.md`](../platform/vehicle_network.md#reachable-services-and-host-firewall-topology-summary-findings-securitymd) — from any
    partition permitted to reach `:49156` (172.16.4.107 RTOS, 172.16.4.112
    CGM) without any UDS session/SecurityAccess state, since the block
    happens before frame parsing ever completes.
- Tester `0x00F4` enters extended session and completes level-1 SecurityAccess;
  see [T1 sequence](diagnosticsd_security_access.md#live-t1-securityaccess).
  `0x00FA`, `0x00F1`, `0x00F0`, `0x0000`, `0x0001` return negative; `0x00F4` and
  `0x00F5` return positive for basic requests.
- `DIAG_CUSTOM` (SID `0x15`) is rejected identically to other SIDs (`7F 15 10`)
  regardless of sub-function.

---

## Unverified
- Concurrent-handler limit mechanism (fixed-size slot pool vs single serialized dispatcher) — needs: trace of the accept/dispatch path; the N=1/N=2 latency ramp (1.32 s / 2.55 s) is consistent with either.
