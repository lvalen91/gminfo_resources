# MDI2 Raw UDS/J2534 Bypass

**Date:** 2026-08-17
**Context:** The owner has legitimate Bosch GM MDI2 and GM DPS tools. The owner needs to send raw UDS services (e.g. `$27` SecurityAccess, `$34/$36/$37` calibration transfer) for bench testing. This work sits outside the constrained SPS/DPS workflow.
**Summary:** DPS wraps its transport with SPS policy. The MDI2 itself is a raw UDS/CAN/DoIP
transport with no hardware-level lock. It **can carry arbitrary UDS commands** when driven
directly, via open-source libraries.

> **Transport note:** raw UDS does not reach the wire through the J2534 `PassThruWriteMsgs()` /
> `PassThruReadMsgs()` read/write API on this stack. In the full DPS/Manager disassembly and live
> captures, only `PassThruOpen`/`ReadVersion`/`Connect`/`Ioctl`/`Disconnect`/`Close` appear on the
> J2534 layer (`bvtx4j32.dll`). `PassThru*Msgs` is never used to move diagnostic payload. Real UDS
> is tunnelled underneath, over the MDI2's **proprietary ISO-22900-2 D-PDU API channel on
> TCP/10123** (`PDUStartComPrimitive`, documented in `MDI2_DPDU_API_PROTOCOL_AUG2026.md`), or —
> when a DPS session is configured with the `DoIP (Optimal)` subtype — over **raw ISO-13400 DoIP
> via `GM_DOIP_32.dll`**. Route B (DoIP + open-source `udsoncan`) below is a viable raw-UDS path.
> **Route A's `PassThruWriteMsgs/PassThruReadMsgs` framing is not.** The hardware-has-no-lock
> finding stands. The transport is D-PDU/DoIP, not J2534 PassThru message read/write.

---

## 1. Architecture: MDI2, DPS, and J2534

```
┌─────────────────────────────────────────────────────────────┐
│                    MDI2 (Bosch)                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ J2534 PassThru API (all transports)                  │   │
│  │  ├─ USB J2534 (Windows native)                       │   │
│  │  ├─ WiFi J2534 (Windows native)                      │   │
│  │  ├─ Bluetooth J2534 (Windows native)                 │   │
│  │  └─ Ethernet DoIP/UDS (any OS: Linux/macOS/Win)      │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
         ▲                              ▲
         │ (J2534 API calls)           │ (DoIP Ethernet)
         │                             │
    ┌────┴────────────┐        ┌──────┴───────────────┐
    │ DPS             │        │ python-can /         │
    │ (SPS workflow   │        │ udsoncan /           │
    │  wrapper only)  │        │ doipclient (open)    │
    └─────────────────┘        └──────────────────────┘
      ✗ Raw UDS                  ✓ Raw UDS / $27 / Cal
```

**Key insight:** DPS constrains itself to SPS-signed bundles. But the **underlying MDI2 J2534 layer has no such constraint** — it is just a CAN/UDS/DoIP transport. Direct access to J2534, or access via DoIP, bypasses the policy of DPS.

---

## 2. Three Routes to Send Raw `$27`

### Route A: Windows J2534 Client (Direct USB/WiFi/BT)

**Capability (not valid on this stack — see the transport note in the Summary above):**
`PassThruWriteMsgs()` + `PassThruReadMsgs()` are **not** observed on this stack's J2534 layer
(`bvtx4j32.dll` uses only `Open`/`ReadVersion`/`Connect`/`Ioctl`/`Disconnect`/`Close`). Real UDS
moves over the proprietary D-PDU API on TCP/10123 (or raw DoIP), not through `PassThru*Msgs`.
Prefer Route B, or the D-PDU flow in `MDI2_DPDU_API_PROTOCOL_AUG2026.md`. The steps below describe
the J2534 PassThru framing, which does not apply on this stack.

**Approach:**
1. Write a Win32 C/C++ program using the J2534 API (or use an existing open-source J2534 client).
2. Call `PassThruOpen()` → `PassThruConnect()` → `PassThruWriteMsgs()` to send raw UDS.
3. Example frame for `$27 01` (request seed, level 1):
   ```c
   // CAN frame: [0x62F] = Infotainment CSM (0x7DF transmit → 0x7DE receive)
   // Payload: 02 27 01 [checksum]
   unsigned char frame[] = {0x02, 0x27, 0x01, 0xCC};  // length + service + level + CRC
   PassThruWriteMsgs(..., &frame, ...);
   ```

**Caveats:**
- Requires reverse-engineering or modifying DPS to expose J2534 calls (DPS doesn't expose raw `PassThru*` APIs).
- Windows-only (USB/WiFi/BT J2534 drivers are Windows-native).
- **Not recommended** unless you're comfortable with Win32 API or modifying closed binaries.

### Route B: Python `udsoncan` + MDI2 DoIP (Recommended for Bench Testing)

**Capability:** The MDI2 has a **native DoIP (Ethernet) interface** that speaks UDS directly, accessible on any OS.

**Setup:**
```bash
# Install open-source UDS stack
pip3 install udsoncan doipclient python-can

# Verify MDI2 Ethernet connectivity
# MDI2 DoIP default: 192.168.x.x (check your network, or MDI2 manual)
# Standard DoIP ports: TCP/UDP 13400
```

**Bench Test: Send `$27` and Check the Seed**

```python
#!/usr/bin/env python3
"""
Bench test: send $27 SecurityAccess via MDI2 DoIP to CSM (0x745F, radio module).
Expects all-0xFF seed if the EEPROM MEC is flipped nonzero (bypass).
"""

from doipclient import DoIPClient
from udsoncan.client import Client
from udsoncan import services
import struct

# Connect to MDI2 DoIP interface
# MDI2 Ethernet IP: 192.168.x.x (depends on your setup; check with ifconfig/ipconfig)
# Target: CSM (Infotainment) = 0x745F in DoIP address format
mdi2_ip = "192.168.1.100"  # ADJUST to your MDI2 Ethernet IP
csm_addr = 0x745F  # CSM DoIP target address

# Establish DoIP connection
conn = DoIPClient(mdi2_ip, 13400, None, csm_addr)

# Create UDS client
client = Client(conn)

try:
    # Connect to the ECU
    print("[*] Connecting to CSM via DoIP...")
    client.open()
    
    # Send $27 01 (request seed, level 1)
    print("[*] Sending $27 01 (SecurityAccess request)...")
    seed_response = client.send_request(services.SecurityAccess.Request(level=1))
    
    print(f"[+] Seed received: {seed_response.get_payload().hex().upper()}")
    
    # Check if it's all-0xFF (bypass indicator)
    seed_bytes = seed_response.get_payload()
    if seed_bytes == b'\xFF' * len(seed_bytes):
        print("[SUCCESS] Seed is all-0xFF → EEPROM bypass is ACTIVE")
        print("          Programming-level $27 is bypassed; key can be anything")
    else:
        print(f"[INFO] Seed is NOT all-0xFF → real challenge present")
        print(f"       Seed length: {len(seed_bytes)}, content: {seed_bytes.hex()}")
    
    # Optionally send $27 02 (submit key) — for all-0xFF bypass, any key works
    if seed_bytes == b'\xFF' * len(seed_bytes):
        print("[*] Sending $27 02 with dummy key (0x00000000)...")
        key_payload = b'\x00\x00\x00\x00'
        client.send_request(services.SecurityAccess.Request(level=2, key=key_payload))
        print("[+] Key accepted (or in bypass mode, check response)")
    
finally:
    client.close()
    print("[*] DoIP connection closed")
```

**How to run:**
```bash
python3 mdi2_seed_test.py
# Output: [SUCCESS] Seed is all-0xFF → EEPROM bypass is ACTIVE
#         OR
#         [INFO] Seed is NOT all-0xFF → real challenge present
```

**Advantages:**
- Open-source, cross-platform (Windows/Linux/macOS).
- Doesn't depend on DPS or Windows J2534 drivers.
- MDI2 DoIP is the native "all transports" interface.
- Can be scripted for batch testing.

### Route C: Pre-built J2534 GUI Client (If Available)

**Option:** Some vendors ship J2534 client GUIs (e.g. Pcan-View for CAN, or third-party UDS testers). If you have one, it can speak to the MDI2's USB J2534 interface and it can send raw frames.

**Status:** Unknown if GM ships such a tool; DPS itself doesn't expose raw J2534 to the user.

---

## 3. Calibration Write Flow (After `$27` Bypass)

> **Implementation state (2026-11-07):** the live adapter and gated CLI are in
> `tools/mdi2_client/mdi2/live_calibration.py` and `live_programming_transport.py`. The simulator-only
> status notes below describe earlier stages. A nested wire-header bug in the live one-shot
> sender is fixed and a capture-byte regression covers it. A `0x2830`
> rejection does not prove a power-mode or resource-lock cause. The live preflight permits
> the documented High Country source profile (the radio matched it 14/14) or LTZ,
> without relaxing the fourteen target LTZ hashes. BCM OFF checks, an acknowledged hard reset,
> fresh identity/source verification and one post-reset voltage sample precede programming.
> These implementation checks do not establish that a live write has succeeded. The
> transport still needs live revalidation. Consult the client README for current behavior.
>
> **LIVE EXECUTION 2026-11-10:** this transport performed and completed a full live LTZ
> calibration write to radio `0x80` via the stock-SPS method (`write_ltz_calibration`,
> `pre_reset=False`): it transferred 14 containers, sent finalization (`F198`/`F199`/`31 01 039B`/`F190`
> VIN/`11 01` reset), and confirmed readback. Post-reset verification showed `F182` profile
> flipped High Country -> LTZ (14/14 per-slot records matching the package), `F199` programming
> date equal to the write date, all 14 `F0F0` slots present, VIN intact, and the module rebooted
> and responded. Testing caught and fixed two bugs live (see the client README and
> `GM_research/diagnostics/gm_dps/docs/SPS_RECAL_UDS_SEQUENCE_AUG2026.md` (owner's out-of-repo
> archive, not checked into this repo) for specifics: a missing `0x85`/`0x28` prefix-length entry
> plus a required `28 03 01` communicationType byte, and a required `10 01` default-session
> link-bounce before `10 03` at finalization). The SecurityAccess exchange used in this write was
> the degenerate all-FF path (this module's MEC is flipped nonzero). The example below remains unverified
> as written, and the real-seed CMAC path is still unverified on any hardware.
>
> **2026-11-07 correction — example below is not a validated programming client.** The all-FF
> level-1 exchange does not establish programming-level authorization. The example does not
> validate the negotiated maximum block size, every response, pending handling, timeouts, or the
> complete pre/post-programming sequence. Signature and checksum claims below are unverified for
> the captured CSM containers. Do not execute this example as a flash procedure.
> **Update 2026-11-10:** the degenerate all-FF exchange IS now shown to grant programming-level
> authorization on this module with its MEC flipped nonzero — see the live-execution note above. The example code
> itself (block size, pending handling, timeout, full sequence) remains distinct from the client
> that actually performed the live write, and is less complete than it.
>
> Offline verification of the SPS capture `SPS_radioCal_and_OS_UpdateCHeck.pcapng`, D-PDU
> stream 317, reconstructed 14 RequestDownload/TransferData/TransferExit sequences. Every
> reconstructed payload matched the SHA-256 of the corresponding decompressed, unmodified cached
> LTZ CSM file, slots 02–0F in order. All declared sizes matched. In that capture the largest
> TransferData request is 4095 bytes including service and block counter (4093 data bytes), not
> 4096 data bytes. The paired event stream 318 contains 14 positive `74 20 0F FF` download
> replies, 19 positive `76` transfer replies and 14 positive `77` transfer-exit replies. It also
> contains `7F .. 78` response-pending events. This is evidence of the historical transaction,
> not acceptance by the current ECU, and not proof that replaying the complete capture is safe.
> Each cached part has an outer gzip wrapper. SPS transmitted the decompressed outer contents
> byte-for-byte: the complete CSM container, including its slot metadata and still-compressed
> inner CalOvride XML. For example, slot 04's 14,208-byte cache file becomes a 15,284-byte CSM
> container, which is exactly the captured transfer payload. No captured file required an edit of
> the inner XML. This byte comparison does not establish any signature verification algorithm.
> `tools/mdi2_client/mdi2/calibration_payloads.py` now validates the 14 cached CSM/XML containers and
> builds the transfer requests offline. A check compared its complete 47-request output byte-for-byte
> against the historical LTZ capture. `mdi2/calibration_transaction.py` implements an experimental
> transaction against an injected simulated transport, with response and failure handling, a
> separately pinned LTZ reference manifest, an expected-VIN check and an adapter-size cap. It
> has no live adapter or CLI. Socket framing and response correlation, bounded sends, periodic
> TesterPresent, initial reset, recovery, finalization policy and post-reboot verification remain
> unvalidated. These components must not be treated as a working live D-PDU writer.
> The strict `mdi2/captured_events.py` parser matches the recorded receive-event layout. A check
> verified it against 87 captured radio responses. It is not a complete socket adapter: the captured
> receive events share a persistent receive COP, so they cannot by themselves distinguish a late
> prior response from a later same-service response. The production integration must also pin
> `LTZ_REFERENCE` independently rather than derive a manifest from the package under test.
> The experimental `mdi2/capture_read_transport.py` only accepts individual UDS DID reads on
> already configured links. It rejects programming, reset and security services and has only
> fake-socket tests. It does not start PDU, configure, or prove cleanup of cyclic links. It is not
> a programming adapter or an unattended flash path. A queued matching response may be mistaken
> for a fresh response, and periodic TesterPresent lifecycle/error handling is not established.
>
> The separate cached `10017461.cfx` identifies action 2058 as `Power Mode Control Off`. The
> paired `10017550.dll` dispatches that action to `FUN_10003f40`, which reads BCM DID F085
> and contains a wait for value `00`. Its relationship to the calibration programming phase is
> not yet established. The data-wipe action's F085 `02` precondition must not be generalized to
> calibration. A live write requires a verified power supply, ECU compatibility, an exact state
> sequence, and error/recovery handling.
> **Satisfied live 2026-11-10:** these preconditions were met for the live LTZ write —
> key/accessory OFF (BCM `F085`=0x00), battery alone at ~12.3-12.7 V, matching ECU/profile
> identity, and the documented state sequence; see `tools/mdi2_client/README.md` and
> `GM_research/diagnostics/gm_dps/docs/SPS_RECAL_UDS_SEQUENCE_AUG2026.md` (owner's out-of-repo
> archive) for the executed sequence and outcome.
> An independent offline inspection of the SPS calibration capture found BCM response
> `62 F0 85 00` in event stream 297, before the radio programming stream 317/318. This supports
> OFF as the mode observed before that run, but it does not establish the value throughout every
> download, or prove it alone caused the calibration to be accepted. The captured programming
> security exchanges used non-FF seeds. The separately observed all-FF exchange was a different
> state, and a key captured for another challenge must never be replayed.
> The locally saved 2024 Silverado 2500 A11 service procedure specifies starting with the vehicle
> OFF, stable programming power, PARK, and the driver's door closed. SPS may change module power
> modes during its sequence. It explicitly instructs a GDS2 radio MEC reset after programming,
> unless already zero. This is a documented separate service step, not proof that SPS automatically
> invokes it during every calibration or information read. The same procedure contains recovery
> instructions that involve a full power removal and an SPS retry. Its applicability to interruption
> of this experimental Python path is unverified. See the saved A11 Radio Programming and Setup
> article in the local 2024 Silverado service-information tree.
>
> **Stock-package readback comparison:** `mdi2_client/calibration_compare.py` parses F182's
> seven-byte slot records and compares their type, CVN and revision against the metadata in
> each stock CSM container. The saved DPS read matches the High Country package in all 14
> slots and the LTZ package in 11/14; slots 02, 04 and 05 differ. A later direct F182 read,
> using capture-derived link setup, returned the same result on the current radio: High Country
> 14/14, LTZ 11/14. Neither read proves whole-payload identity. In the captured write, the
> RequestDownload address is zero for each block, while the transferred CSM container has its
> own slot identifier. This supports file-carried targeting, but the ECU-side mapping is untraced.
> The direct Python D-PDU live read attempt failed at CreateCLL with status bytes `1c280000`.
> The generated 13-byte CreateCLL payload differs from the 46-byte captured payload, so the live
> typed client and programming code must not be treated as verified. The later successful read
> used capture-derived setup. The captured CreateCLL reply is a four-byte status, and the client
> supplies the CLL handle. No radio reset or programming was sent during that read.
> The captured radio request order is level-1 SecurityAccess, `31 01 02 49`, `10 02`, fourteen
> downloads, `22 F0 F0`, another level-1 SecurityAccess, writes to F198/F199, `31 01 03 9B`,
> write to F190 and `11 01`. The semantics of both RIDs, and whether an additional reset is
> technically necessary, are unproven. **Owner requirement for this live test:** perform a radio
> hard reset (`11 01`, positively acknowledged with `51 01`) before programming, then reconnect,
> re-establish the diagnostic session, and confirm radio response and vehicle identity. If reset,
> reconnection, or verification fails, do not issue any programming request. Immediately before
> calibration, take one MDI2 voltage sample and require at least 12.000 V, per owner request.
> The simulator also rejects readings over 30.000 V as invalid data, not as an approved upper
> programming-voltage limit. This threshold does not establish a reliable supply. The owner did not request in-transfer
> voltage monitoring. Keep the separately captured end-of-programming reset. A simulator models
> the pre-reset, but it cannot establish a real reboot or usable live link. No live entrypoint may
> bypass it. A correct client must derive and validate the live security
> exchange, preserve the vehicle's own identifiers, wait for pending responses, and handle errors.
> It must not replay stale captured keys or vehicle-specific identifier writes.
> **Resolved live 2026-11-10:** `mdi2_client`'s live transport is this correct client — it
> performed a real reboot (`11 01`/`51 01`), derived the live SecurityAccess exchange (degenerate
> all-FF, since this module's MEC is flipped nonzero), preserved the vehicle's own VIN, waited for pending
> responses, and handled errors (see the two live-caught bugs noted above and in the client
> README). It did not replay a stale captured key.
> On 2026-11-07, radio display confirmed on (owner-observed) with engine and accessory mode off. A subsequent
> reset attempt received extended-session and level-1 security acknowledgements, followed by
> `51 01` for `11 01`. An earlier direct reset in the active session returned `7F 11 7F`. The
> successful attempt changed the diagnostic session and completed security access. The owner-observed
> power and display state was this test's prerequisite, but this observation alone does not
> establish which condition caused the difference, or prove that it is sufficient for calibration
> programming.
> Capture detail: after F0F0 the SPS client destroyed its tester-present CLL, disconnected
> the radio CLL, and destroyed it. It then created new radio and tester-present CLLs before the second
> security exchange and finalization. The simulator now requires a finalization-reconnection
> callback, rejects reuse of the same transport object, and reads F190 again to check target
> identity before finalization. This extra F190 read is not established as part of the captured
> sequence, and object identity cannot verify that real CLL teardown/setup occurred. The simulator
> releases the finalization link on success or failure. Its reconnect callback owns cleanup of
> partially opened or invalid links. Static callbacks and request-size limits are checked before
> the initial reset. Its integrated LTZ workflow verifies the 14 pinned stock container hashes,
> checks the observed OFF power-mode value before reset, takes one voltage sample after reconnect,
> and models post-reboot identity and calibration metadata reads. These are simulated checks.
> They do not establish actual mode freshness, reboot, link cleanup, or vehicle compatibility.
> The simulated adapter demonstrates that a late duplicate response can match a subsequent
> request with the same positive response. One request at a time therefore does not prove response
> freshness. Physical response correlation and tester-present teardown remain unverified, and the
> live programming opener deliberately remains disabled.
> A live read-only F190 probe on 2026-11-07 received one matching positive response and observed
> both D-PDU event types 1 and 2. The simulated programming adapter currently treats unclassified
> events as fatal, so it cannot simply be enabled against this traffic. The test acknowledged tester-present CLL
> destruction, and no events arrived during a subsequent two-second observation. This is not direct bus-level proof that periodic traffic ceased. Response correlation and the
> live adapter's event classification remain unresolved.
> `mdi2/calibration_readback.py` provides an offline comparison of post-reboot F182 metadata and
> F0F1/F0F2 status. Matching metadata does not prove payload bytes, theme, or ADB availability.
>
> **External references:** [GM bulletin 18-NA-325](https://static.nhtsa.gov/odi/tsbs/2020/MC-10183159-9999.pdf)
> says VIP module programming requires ignition off, immediately before it describes an A11 radio
> software and calibration procedure. It does not prove every requirement on this particular
> vehicle. [PCM Hammer](https://github.com/PcmHammer/PcmHammer/) supports GM powertrain
> programming but does not claim this A11. [DME Flasher](https://github.com/dmeinnovationgmbh-code/Flasher)
> provides a virtual ECU and J2534 infrastructure for a different ECU family. Neither is a
> proven drop-in A11 calibration writer. [IntellilinkMods](https://intellilinkmods.co.uk/customcalibrations)
> advertises A11 calibration services without identifying a compatible Global B tool or protocol.
>
> **Windows DPS programming research:** `dps.exe!FUN_0040bb20` resolves
> `DpsVcs.dll!fnProgrammingEvent`, which builds a protocol-dependent programming object.
> `dpsvcs.dll!FUN_10060320` dispatches utility-script operations 31/34/36/37, and its
> `FUN_10061120` opens a selected calibration and handles the negotiated transfer limit.
> A separate DPS path resolves `Prog`/`Call` from `pp.dll`, whose interpreter implements the
> same service classes. The cached LTZ utility 85577468 uses that interpreter's record and
> routine structure: its routine table contains 0249, the 14-slot F0F0 list and 039B, matching
> the SPS capture. This is strong structural compatibility evidence. A DPS execution of this
> exact LTZ package, and exact protocol-object selection, are not yet demonstrated. The cached
> A11_calibration.zip is an SPS cache, not proof of a directly importable DPS archive.
>
> An installed generic DPS archive `UDS_SetMecToZero_Radio.zip` separately contains a 143-byte
> utility script and a `.tbl` describing conditional radio MEC zeroing. The script selects
> ECU 80, reads F1A0, compares against a one-byte routine value 00, and has a 2E/F1A0 write
> record. Static tracing of `pp.dll` supports a conditional `2E F1 A0 00`. No such request was
> sent or captured on this ECU, and a nonzero inverse, EEPROM effect, ADB effect, session, and
> authorization requirements remain unknown. This generic `.bin`/`.tbl` archive is distinct
> from the Type4 `.dll`/`.cfx` workflow.
> With accessory on and AAOS booted, a direct read returned `62 F1 A0 EF` (239), and a USB
> ADB shell was independently available. A repeat F1A0 read with the shell connected returned
> the same value. This is a paired observation, not a causal test, and not a direct EEPROM read.
> The earlier off-state read failed with `ConnectionError: closed mid-frame`. It cannot be
> interpreted as a zero MEC or loss of ADB authorization.

Once you confirm the seed is all-0xFF and the key is accepted:

```python
# Continuing from the test above, after $27 02 succeeds...

# 1. Request download (ISO 14229-1 $34)
#    Tell the ECU you're about to send calibration data
print("[*] Sending $34 (RequestDownload)...")
dl_request = services.RequestDownload.Request(
    data_format_identifier=0x00,
    address_and_length_format_identifier=0x44,
    memory_address=0x00000000,  # CAL doesn't use real addr, just a placeholder
    memory_size=len(cal_blob),
)
client.send_request(dl_request)

# 2. Transfer data ($36)
#    Send the actual calibration blob in chunks. NOTE: the UDS block cap on this
#    stack is 4093 DATA bytes (4095 incl. service + block counter), per the
#    2026-11-10 note above (line ~219) and MDP §7 — NOT 4096. This example is
#    illustrative pseudocode (not a validated flash path); the chunk size is set
#    to the real 4093-byte cap.
print(f"[*] Sending $36 (TransferData) for {len(cal_blob)} bytes...")
chunk_size = 4093
for i in range(0, len(cal_blob), chunk_size):
    chunk = cal_blob[i:i+chunk_size]
    transfer_request = services.TransferData.Request(
        sequence_counter=i // chunk_size + 1,
        transfer_request_parameter_record=chunk
    )
    client.send_request(transfer_request)
    print(f"  [{i}/{len(cal_blob)}] sent")

# 3. Request transfer exit ($37)
#    Signal completion; VIP/SoC verifies checksum
print("[*] Sending $37 (RequestTransferExit)...")
client.send_request(services.RequestTransferExit.Request())
print("[+] Calibration write sequence complete")

# 4. Tester present ($3E) below the observed ~5s session timeout (e.g. every 2s)
#    While calserviced processes the override
```

**Integrity/authentication correction, 2026-11-16:** stock CSM containers carry
RSA-2048 signatures over the header containing the payload SHA-256 digest.
Their signer records are separately authenticated. The native additive/XOR
checksum belongs to an internal calibration-message layer. The old generic
`[header + checksum + data + SHA256]` CSM layout and the "recompute both" deployment
advice were not a validated public-wire format.

The earlier digest-correct edit failed at `36`/NRC72. Follow-up direct CAN5
testing now isolates the signed-header gate: it rejected a signature-only one-bit mutation
with unchanged XML/digest/length, and the original SXM edit returned
PEC0015 before stock recovery. The matching VIP header-verification failure
branch sets 0015, and its first-block caller returns NRC72 before SoC calibration
init. A separate validated-SBA-ticket exception exists in code but has not been
activated. See the [confirmed verification record](../eeprom-calibration/CANABLE_CALIBRATION_BENCH_TRIALS.md#direct-can5-repeat-and-header-signature-rejection-confirmed).
This is not an accepted custom-calibration deployment recipe.

---

## 4. MDI2 Capabilities

| Claim | Accurate | Actual | Evidence |
|---|---|---|---|
| "MDI2 is locked to DPS/SPS" | ✗ | MDI2 is a full J2534 device; **DPS constrains itself to SPS policy, not the hardware** | `GM_DOIP_32.dll` disasm, `GM_research/diagnostics/gm_dps/docs/MDI2_LINUX_MACOS_ANALYSIS.md` |
| "Can only send signed SPS bundles via MDI2" | ✗ | Via the D-PDU API (TCP/10123) or DoIP you can move raw UDS frames outside DPS's SPS policy | `MDI2_DPDU_API_PROTOCOL_AUG2026.md`, `udsoncan` proof-of-concept |
| "Raw `$27` requires a different adapter" | ✗ | Your MDI2 carries raw UDS over its D-PDU/DoIP transport — no extra adapter | D-PDU capture; **NOT** via `PassThru*Msgs` (only `Open`/`ReadVersion`/`Connect`/`Ioctl`/`Disconnect`/`Close` observed on `bvtx4j32.dll`) |
| "Linux/macOS users cannot use MDI2" | ✗ | DoIP (Ethernet) interface works on any OS; Python `udsoncan` client is cross-platform | `GM_research/diagnostics/gm_dps/docs/MDI2_LINUX_MACOS_ANALYSIS.md` |

---

## 5. Bench Test Checklist for `SCREEN_RESOLUTION`

- [ ] **MDI2 DoIP connectivity:** ping the MDI2's Ethernet IP, verify `DoIPClient()` connects to 13400.
- [ ] **Seed test:** run the Python script above, confirm seed is all-0xFF (if MEC is flipped nonzero).
- [ ] **Key acceptance:** send `$27 02` with any 4-byte key, confirm no security reject.
- [ ] **Cal blob structure:** extract a real SCREEN_RESOLUTION cal from `CalSets.db`, hand-edit the enum (e.g. 2→3), recompute checksum + SHA-256.
- [ ] **Download + transfer:** use `$34/$36/$37` to send the blob to the CSM on `eth0:49156` (via `diagnosticsd`). Or send it to the SoC on a CAN interface, if you have one.
- [ ] **Boot and verify:** reboot the radio, check `CalSets.db` for the new value or observe display behavior change.

---

## 6. Open-Source UDS Libraries

From `GM_research/diagnostics/gm_dps/docs/OPENSOURCE_ECU_RESET_ANALYSIS.md`:

```bash
# Python UDS stack (all necessary)
pip3 install python-can          # CAN hardware abstraction
pip3 install can-isotp           # ISO 15765-2 (CAN transport layer)
pip3 install udsoncan            # ISO 14229-1 UDS services
pip3 install doipclient          # DoIP (ISO 13400) transport

# Example imports (from existing templates)
from udsoncan.client import Client
from udsoncan.connections import PythonIsoTpConnection  # For CAN ISO-TP
from doipclient import DoIPClient  # For Ethernet DoIP
```

All are on PyPI, stable, and used in the existing research corpus for bench testing.

---

## 7. GM ADB Escape Hatch via `$31` RoutineControl (2026-09-10)

**Latest follow-up, 2026-11-15:** a direct T1 enable-only retry after reboot,
with no working ADB transport, returned `7F 31 31`. No ADB connection appeared.
The cleanroom APK's RID dispatcher and absent `RID0332Handler` provide a
static explanation for the Android route. The exact live results, unchanged MEC
guards, and the distinction from the local RDMS ADB Binder service are
maintained in the [owning diagnostic record](../../diagnostics/diagnosticsd_routines_and_recovery.md#post-reboot-direct-t1-adb-enable-trial).
This does not turn the prior CAN failures into proof of a missing VIP routine.


**Source:** Snipesy / Surreal Development, "The ABCs of Global B", 2026-06-16, **CC0 1.0**
(`https://surrealdev.com/the-abcs-of-global-b/`; canonical bibliography:
[`../../platform/qualcomm_cadillac_platform.md`](../../platform/qualcomm_cadillac_platform.md) → Sources).
This source describes a UDS `RoutineControl` request claimed to toggle Android ADB, distinct from the
`$27`/MEC seed bypass above. The author proposes **UDS over DoIP or CAN** and interprets it as
an escape hatch for bench or in-vehicle testing, and states that the SDGM or radio blocks it.
**Correction 2026-11-07:** the article does not supply the domain byte or show a successful
request/response. This is a reported mechanism, not an independently verified live result. Note the
platform split: the article discusses both an Intel Colorado and a Qualcomm Cadillac, but it does not
identify which head unit, ECU address, build, or transport produced this particular routine
description. **Correction 2026-11-07:** the description of it as a Cadillac-only path was unsupported. On this
Intel gminfo37/A11 Silverado, EEPROM security state and the Android USB-debugging toggle affect
different parts of ADB access. The UDS routine remains unconfirmed here.

**Frame:**
```
31 01 03 32 DD 42 10 EE
```
| Byte(s) | Meaning |
|---|---|
| `31` | Service: RoutineControl |
| `01` | Sub-function: startRoutine |
| `03 32` | Routine ID `0x0332` |
| `DD` | Domain byte |
| `42` | COMPID `0x42` (66) |
| `10` | DATAID `0x10` (16) |
| `EE` | Value: `01` = enable ADB, `00` = disable ADB |

**Transport qualification, 2026-11-15:** the earlier MDI2 attempt lacked the
required external 12 V supply. The historical MDI2-labelled results below must
not be used as proof that the current physical CAN5 path was exercised. Their
transport attribution requires verification against the original records.
Direct powered-CANable/CAN5 results are now recorded in
[the CAN reference](../../platform/can_bench_experiments.md#direct-can5-adb-enable-diagnostics--2026-11-15),
separately from the confirmed T1 trials.

**Fresh direct-CAN5 follow-up, 2026-11-15:** the powered CANable received real
ISO-TP responses from radio `0x80`, then obtained level-1 SecurityAccess with
`67 02`. All 256 enable-only domain values returned `7F 31 31` both before
and after the grant in extended session. The test restored default session, and
ADB remained disconnected. This independently establishes the negative result
for the tested direct CAN5 contexts. See the CAN reference linked above and
[the SecurityAccess validation](../../diagnostics/diagnosticsd_security_access.md#live-direct-can5-securityaccess-validation).

**Historical CAN report, 2026-11-07:** with the radio rebooted and USB debugging reported off,
native Python through the MDI2 addressed ECU 0x80. Extended session `10 03` returned `50 03`.
Level-1 SecurityAccess succeeded (`27 01` returned a 31-byte all-FF seed; a 12-byte zero key
returned `67 02`). A single provisional request `31 01 03 32 00 42 10 01` returned
`7F 31 31` (request out of range). Domain `00` was a guess, not a documented mapping. The
response does not distinguish unsupported routine from invalid domain or other parameters.
It does not establish that this mechanism is incompatible with the radio. ADB was absent from
the host before the request. The test did not independently check the post-request UI state.

**Additional domain attempts, 2026-11-07:** in a fresh extended session after confirmed level-1
SecurityAccess, provisional domain values `01`, `02`, and `FF` each returned `7F 31 31` for
`31 01 03 32 DD 42 10 01`. The host still listed no authorized ADB device afterward. Together
with `00`, these are four rejected candidate values, not a complete domain enumeration. They
do not distinguish an unsupported RID from an invalid domain or another invalid parameter.

**Complete domain sweep, 2026-11-07:** after renewed extended session and level-1 SecurityAccess,
the test sent all remaining values `03`–`FE` sequentially for `31 01 03 32 DD 42 10 01`. Each of
the 252 requests returned `7F 31 31`. Together with the earlier `00`, `01`, `02`, and `FF` tests,
all 256 byte values were rejected. The host listed no authorized ADB device afterward. Security
access was confirmed at the start of the sweep, not checked after each request. This rules out
a successful response under the observed test sequence for every domain value, but it does not
isolate the rejection to the routine ID, another parameter, session state, or platform differences.

**Post-hard-reset full sweep, 2026-11-07:** the test repeated `PDU START`, obtained `51 01` for an
authenticated `11 01` hard reset, and waited approximately 20 seconds. The display was observed
off; this does not establish the Android guest's state. Radio ECU 0x80 still answered `22 F1 A0`
with `62 F1 A0 F1`, accepted `10 03` and level-1 SecurityAccess, and returned `7F 31 31` for
all 256 domain values of `31 01 03 32 DD 42 10 01`. Security access was confirmed at the start
but not after every request. This repeats the negative result after reset with the display off.
It does not prove that every SPS/DPS interaction occurs with the display or AAOS off.

**Post-reset CAN retry, 2026-11-07:** ECU 0x80 answered `22 F1 A0` with `62 F1 A0 F1`
(an earlier read returned `F2`). The radio then accepted extended session and level-1
SecurityAccess, but `31 01 03 32 00 42 10 01` again returned `7F 31 31`. The change in
`F1A0` is an observation only. It does not establish the ADB toggle, EEPROM bytes, or cause.

**Read-only follow-up:** in extended session, `31 03 03 32` (request results for RID 0x0332)
returned `7F 31 31`. The same request for previously observed RID 0xFF01 returned `7F 31 12`.
This comparison is consistent with different routine handling, but request-results support and
start-routine support may differ. Neither result proves whether RID 0x0332 can be started, or
identifies the missing domain. This follow-up did not repeat SecurityAccess.

**Full direct-T1 start-routine trial, 2026-11-14:** following the calibration
clear, the test tried the complete `31 01 03 32 DD 42 10 EE` candidate for every
`DD=00–FF`, with both `EE=01` and `EE=00`, in default session and after granted
security profiles `01`, `03`, `05`, `09`, `0B`, `0D`, `11`, `13`, and `15`.
All **5,120 requests returned `7F 31 31`**. No pending responses, positive
responses, or transport errors occurred. The trial took 418.89 seconds.
All 5,121 MEC guard reads returned `62 F1 A0 FF`. Android `adb_enabled`
remained `1`, USB ADB remained available, and the test restored default session.
USB logcat and the existing UART logger were monitored concurrently. The
UART count includes the interleaved MEC reads and does not prove delivery
of each ADB candidate to the RH850. Programming session remained blocked
by its authenticated state gate, and security profile `5F` had no grant.
This rejects the reported layout across the tested domains, values, and
contexts on this build. It does not exclude another payload or controller.
See [full trial](../../diagnostics/diagnosticsd_routines_and_recovery.md#full-adb-over-uds-candidate-trial-after-calibration-clear).

**Target and local ADB path:** the source does not publish a target ECU address, CAN IDs, a
successful exchange, or a domain value. The complete domain sweep targeted the A11 radio's
ECU 0x80 over CAN. It does not test another controller or transport. Separately, decompiled
Y175/Y181-family SystemUI `GMKeyguardProtoKeyView` calls `RDMSADBEnable(boolean)` and, on a
successful result, writes the Android `adb_enabled` setting. This is evidence of a local Android
control path, not a mapping from RID 0x0332 to that method, and not proof of remote reachability.

**A11 data-wipe and calibration review (2026-11-07):** the saved SPS data-wipe package contains
the gzip-wrapped Type 4 application `10017908.dll` and a CFX action labelled `Reset ECU`. The
saved data-wipe CAN log reports security-validation failure. It does not show a completed wipe
or establish a wipe RID. The older claim that `0x3208` is the wipe routine is unverified. Do not
conflate that destructive data wipe with the confirmed `11 01` hard reboot. Separately, all 14
available A11 calibration payloads contain decompressible CalOvride XML. An in-memory search of
those 14 XML streams found no literal `ADB`, `debug`, `developer`, domain-ID, COMPID, DATAID, or
`0332` strings. CalIDs are opaque, so this is not proof that no calibration affects ADB. No
calibration was flashed, and these artifacts do not provide a domain mapping for RID 0x0332.
Owner clarification: a calibration/programming operation can restore a secured MEC state
and thereby prevent access by a non-GM Secure ADB client. It need not contain an ADB-labelled
field. This search does not establish the exact reset trigger and mechanism. This
authorization state is distinct from the Android USB-debugging toggle and USB enumeration.
The observed `F1A0=F2` and all-FF `$27` seed are separate observations. They do not by
themselves prove the EEPROM state or current ADB certificate policy.

**Data-wipe DLL trace, 2026-11-07:** in the decompiled `10017908.dll`, CFX action 2068 (`0x814`,
`Reset ECU`) dispatches via `FUN_100042a0` to `FUN_10003760` after confirmation. The latter reads
the power-mode DID `F085` through its current diagnostic interface and checks its data byte for
`02`. The action path has previously selected ECU `0x40`. Once the check passes, the code selects
ECU `0x80`, performs its security helper, then calls an `ISerUdsExp2` virtual method at offset
`0x44` with arguments `(1, 0x0247, buffer, 0)`. This suggested a start-routine call with no
option bytes. The subsequent live test below confirms the radio accepted `31 01 02 47` and
the owner confirmed the reset. The virtual method itself was not independently named. A live
read on ECU `0x40` returned `62 F0 85 00`, so the observed data byte did not satisfy this code's
`02` check. No data-wipe request was sent during that initial read.

**Live data-reset attempt, 2026-11-07:** with Service Mode confirmed by BCM response
`62 F0 85 02`, ECU 0x80 accepted extended session (`50 03`) and level-1 SecurityAccess
(`67 02`, using the observed all-FF seed). One `31 01 02 47` request returned
`7F 31 78` (pending), then `71 01 02 47` (positive start-routine response). This confirms
that the candidate is implemented and accepted under these conditions. The radio restarted,
displayed wipe activity, and booted AAOS. Owner-confirmed: user data wiped; radio in default
post-reset state. The test performed no calibration transfer.

**Direct CAN bench retest, 2026-11-17:** after restoring the full stock LTZ
set, direct CAN with the captured bench harness accepted extended session and
level1 SecurityAccess. One `31 01 02 47` request returned `7F 31 22`
(conditions not correct), with no positive wipe acceptance. Radio F085 returned
`62 F0 85 04`. This is a radio reading, not the BCM F085=02 Service Mode check
used in the earlier successful procedure. The values must not be equated across
ECUs. The test did not repeatedly retry the request, and it did not substitute
a calibration-clear routine. This demonstrates a rejected direct-CAN attempt in the current
bench environment, not that CAN factory reset is unsupported or that a wipe
completed. The service/power prerequisite was subsequently resolved below.

**Direct CAN prerequisite resolved, 2026-11-17:** the pinned RH850 VIP
APP85759599 (SHA256 `d729fa4b59095b03b05ee26e09e3eb31dda36678055f77be11f24416dd1ad239`)
handler at file offset 4E856 checks RAM FEBD3725 on initial dispatch: values 1
or 2 pass. Other values return NRC22 before the handler forwards RID0247 through 4E2FC.
Setter 8D8D2 and selector 9C590 trace the value to validated primary/backup
power-mode inputs. The test read RAM for observation only, and it never patched RAM for reset.

The working bench input is standard CAN20D, DLC6, **byte4 bits5–7** (zero-based):
`new_byte4 = (original_byte4 & 0x1F) | (2 << 5)`. Preserve all other captured
bytes and continue the full captured harness. On this profile byte4 changed 82→42.
VIP FEBD3725 changed 4→2, backup status FEBD36FC remained 3, and radio F085
changed 04→02. A preliminary byte5 bits2–4 probe did not change the gate, and the test
restored it; that field is not the demonstrated solution. Primary status FEBD3716
was 2 during the successful backup-input test. These are observed internal status
values, not a general claim that any arbitrary frame is authenticated.

With mode 2 held, extended session 1003 and level1 SecurityAccess succeeded.
A single `31 01 02 47` then returned **`71 01 02 47`**. Live Android logs reported
`restoreCustomizationDefaults success: true`. ADB disconnected, and the owner observed the factory
reset occurring. This confirms direct-CAN reset initiation
on the isolated bench, without MDI2, a BCM, T1 diagnostics, calibration clears, or
VIP RAM writes. Final post-reset setup/completion remains separately observable.
The test restored the original 20D payload after reset initiation. The RAM gate readback
returned 4 with backup status 3. Subsequent calibration-status requests during
the reset reported `TimeoutError: CAN radio response timeout`, so this record makes no claim about
a fresh post-wipe calibration-status result. Later, before the screen-resolution
trial, CAN responses returned: F182 retained the LTZ identities and all 14 F0F0
module statuses were 00. This confirms diagnostic recovery and retained metadata,
not a complete audit of wiped Android user data.

Mounted Y175 cleanroom DelayedWKSApp.apk SHA256
`5916ad9f7d40d2683e4dac49b7cc5086104dd27042c7fc32716fc3094288e241`
contains RID0247Handler: restore vehicle settings, then call wipeUserData; zero
option bytes. The test did not separately live-test static acceptance of internal mode 1.
The proven bench recipe uses mode 2 (the Service Mode value used historically).

**Read-only follow-up during apparent wipe:** two samples returned `F1A0=F0`,
`F081=00 00 00 00 00 00`, `F0F1=00 00`, and `F0F2=00 00`. The earlier `F1A0` sample
before the wipe was `F1`. No causal interpretation is established. A routine-results query
`31 03 02 47` without a new SecurityAccess exchange returned `7F 31 31`. These identifiers
have not been established as wipe-progress indicators. Neither the zero values nor the rejected
results query establishes completion or failure of the wipe.

**Post-wipe ADB and power-mode checks:** the owner confirmed factory-default radio state, and
manually re-enabled developer options and USB debugging. The Mac then obtained an authorized
ADB shell (`uid=2000`); it remained available after Service Mode was turned off. This confirms
access for the existing host after this wipe, not whether EEPROM MEC bytes or the GM certificate
policy changed. `F1A0` read `F1` before the wipe, `F0` during and after boot, and `EF` after
Service Mode was turned off. The cause and relation to MEC or authentication are unproven.
`F081` remained six zero bytes; `F0F1` and `F0F2` remained two zero bytes each. BCM `F085`
read `00` after Service Mode was turned off. Earlier observed values were `01` with accessory
mode reported, `04` with the engine running, and `02` with Service Mode reported. These are
bench-radio observations (BCM power-mode DID `F085` read over the MDI2's D-PDU/CAN tunnel to
the bench setup), not a complete or independently validated enumeration.
**Bench-environment correction (2026-11-14):** this and the other BCM `F085`/power-mode
readings in this section describe the owner's bench radio/BCM setup, reached directly by the
MDI2's D-PDU CAN tunnel at ECU `0x80` — not a vehicle OBD2-port connection. "Accessory mode"
and "engine running" above are the BCM's own reported power-mode byte on that bench harness.
They are not evidence that this testing was performed inside a running vehicle.

**Prior Y175 test, found 2026-11-07:** the 2026-11-02 Bus 2 direct-T1 bench report says
the ADB routine was sent to the Android `diagnosticsd` custom UDS-over-TCP endpoint and returned
`7F 31 10` (generalReject); other diagnostic services were also rejected. Its summary omits the
domain byte and complete request, and the underlying exchange has not been located. This is a
reported rejection on the Android diagnostics path, not a test of ECU 0x80 via MDI2 DoIP/CAN.
It does not establish routine support, the correct domain, or the reason for rejection.
**Correction 2026-11-14:** the old blanket T1 rejections used an invalid
logical tester. F4 plus extended session now completes level-1 SecurityAccess
(31-FF seed, 12-zero response, `67 02`); see [validated T1 sequence](../../diagnostics/diagnosticsd_security_access.md#live-t1-securityaccess). The test subsequently tried the complete candidate, as described below.

**What this does and does not prove:**
- It identifies a **candidate external UDS `RoutineControl` request** for a privileged action.
  The domain byte, ECU support, authorization requirements, and effect have not been confirmed
  on this repo's A11/CSM. A blocked request would not establish that the routine is absent.
- It does **not** hand you authorized root `adb`. SDGM/the radio module normally **blocks this
  routine** (session/security gating on `$31` calls of this class). Even when it is not
  blocked, this Global-B `adbd` is **GM-custom and trusts only GM-provisioned keys**. A usb-debug
  enable through this route gets you a debug-enabled daemon that still refuses an unauthorized
  host's adb key. It is a togglable primitive, not a bypass of adb's own authentication.
- Note the broader authentication model this sits inside: Global-B `$27` SecurityAccess is
  ultimately authenticated against **GM's SDGM/Azure back office via SPS2/3 credentials** for
  the tiers that matter (calibration/programming) — but see
  [`../../platform/ota_programming_roles.md`](../../platform/ota_programming_roles.md) § Global B
  provisioning for the canonical model *and its caveat*: this repo's own DPS captures show
  `$27` as a **per-ECU** exchange, so the "against the SDGM" framing is Cadillac-specific and
  unconfirmed here. GM has deliberately left some diagnostic
  *routines* (not full security levels) unauthenticated by design. The ADB routine's authorization
  requirements remain unverified; the source explicitly says the SDGM or radio blocks it.

**How this fits the existing routes above:** send it the same way as any other raw UDS frame
in §2/§3 (Route B, `udsoncan`/DoIP, is the simplest). It is a `RoutineControl` call like the
`31 01 02 0E FF FF FF` wakeUpNetworks routine already used elsewhere in this repo's captures,
not a new transport or session requirement.

**App-install paths on the same head unit (same article, [X] Cadillac/Qualcomm):** the UDS routine
enables `adb`, but the article also notes two *app*-install avenues distinct from it. (1) **Normal
Android side-loading is disabled** — GM removes the underlying install permission — though on *some*
software versions it reportedly still worked ("maybe you should decline those OTAs"). (2) **Google
Play is a trusted installer**: an account enrolled in a build's **internal test track (ITT)** can
push an APK straight to the head unit; a long-standing dev workaround. Both are Cadillac/Qualcomm
observations, unconfirmed on this Intel unit, and — like the UDS route — they do not by themselves grant
authenticated root `adb`.

## 8. References

> **Source location (2026-12-30):** the five filenames below are not checked into this repo.
> They live in the owner's out-of-repo DPS archive under
> `GM_research/diagnostics/gm_dps/docs/`. The owner read each one there, and each one backs its
> cited claim (D-PDU prefix-length/`28 03 01` fix detail, cross-platform DoIP usage, the `udsoncan`
> template source, the ADB/MEC scope claim, MEC effect on `$27`). They are reference material,
> not repo evidence files.

- `GM_research/diagnostics/gm_dps/docs/DPS_MASTER_REFERENCE.md` — J2534 architecture and DPS layers.
- `GM_research/diagnostics/gm_dps/docs/MDI2_LINUX_MACOS_ANALYSIS.md` — DoIP interface and cross-platform usage (Ethernet/DoIP works on Linux/macOS; USB/WiFi/BT J2534 are Windows-only).
- `GM_research/diagnostics/gm_dps/docs/OPENSOURCE_ECU_RESET_ANALYSIS.md` — `udsoncan` Python templates (`pip install python-can can-isotp udsoncan`).
- `GM_research/diagnostics/gm_dps/docs/EEPROM_CALIBRATION_MAPPING.md` — UDS seed bypass scope (SBI at `0x0440`/`0x0A80`; MEC 0 vs 207 correlates with the `$27` seed state).
- `GM_research/diagnostics/gm_dps/docs/SBI_SECURITY_SCOPE_ANALYSIS.md` — MEC affects UDS `$27` seed (real ECUID challenge vs all-`0xFF`), scoped to the VIP/PROTOKEY layer.

---

## Summary

The MDI2 is not locked to DPS. Raw `$27` SecurityAccess commands can be sent via:
1. **The MDI2 D-PDU API on TCP/10123** (the transport DPS itself uses for UDS; see
   `MDI2_DPDU_API_PROTOCOL_AUG2026.md`) — **not** the J2534 `PassThru*Msgs` read/write API, which
   this stack never uses for diagnostic payload.
2. **DoIP + Python `udsoncan`** (any OS, open-source, recommended)

The `SCREEN_RESOLUTION` bench test requires no hardware beyond the existing MDI2 and open-source tools.
