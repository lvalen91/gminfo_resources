# MDI2 Manager Protocol Notes

**Scope:** the Windows "MDI2 Manager" / "GM MDI Identification Service" stack. The stack includes `GM_MDI_Ident.exe`,
the 14-port device-facing transport (900x bank), and the *Get Log Files* pull protocol. It is distinct
from DPS/SPS diagnostic sessions over the 10123 D-PDU tunnel (`MDI2_DPDU_API_PROTOCOL_AUG2026.md`
owns those, abbreviated MDP below).

**Does not cover:**

- The raw UDS bypass chain (`MDI2_RAW_UDS_BYPASS_GUIDE.md`, carried unchanged — cite by name only).
- The Aug-24 pcap provenance record (`../gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md`).
- Seed/key/SecurityAccess crypto beyond this stack's own Blowfish layer (`GM_SEED_KEY_AND_CALIBRATION_SIGNATURES.md`).

**Evidence tags:**

- `[C]` confirmed live on hardware.
- `[FW]`/`[S]` static disassembly.
- `[inferred]` reasoned but untested.
- `[U]` unverified/open.

Dated per-claim notes override the prose around them.

**Related:**

- `MDI2_DPDU_API_PROTOCOL_AUG2026.md` (D-PDU/10123 path, §2 correction below applies there too).
- `../gm-dps/AUG24_SESSION_FULL_PCAP_TIMELINE.md` (capture provenance).
- `tools/mdi2_client/` (this repo — the native macOS implementation this doc documents).
- `gm_dps/docs/GM_MDI_IDENT_EVIDENCE_protocol.txt` and `tools/mdi2_client/docs/PROTOCOL.md` (operator-facing duplicates of §0/§4 below).

---

## 0. Current state — authoritative summary

**Status: SOLVED, live-validated end to end `[C]`.** A native macOS MDI2 client
(`tools/mdi2_client/`, pkg `mdi2`, deps pycryptodome + construct) pulls device logs over USB with no
Windows, repeatably. The final facts follow. The team reconstructed each fact from the investigation trail in §1-§4 and the
condensed appendix (§5). Read those sections only for the RE evidence behind a given line, not for
a live-current claim:

- **Transport:** each Connect opens a 14-TCP bank to device ports
  `9001/9003/9006-9014/9050-9052` (the Manager's own channel — **not** the 10123 D-PDU diagnostic
  path, **not** FTP/21). Log pull runs on **9052**. §4.1.
- **Wire frame (big-endian):** `[u32 0][u32 len][u32 counter][Blowfish-ECB body]`. The counter is cleartext and must have
  **bit31 set** (§4.10). An 8-byte control frame precedes each channel:
  `00 53 50 00 00 <code> 00 00`. The client sends `0x30` and the device replies `0x31`. Port 9011 uses
  `0x21`/`0x20` instead. §4.2.
  - **Handshake direction (confirmed live 2026-11-14):** on 9001/9050/9051 and
    9011 the *device* sends its control frame first on connect. **9052 is silent on connect.** It
    replies only after the client sends its own `0x30` frame first.
- **Cipher: standard Blowfish-ECB**, big-endian, 8-byte blocks, pycryptodome-compatible. The construction confirms this
  (π-seeded P-array, standard S-box table, standard `BF_set_key`/`BF_encrypt`
  entry points). Inference is not the basis. §4.7.
- **Key (computable, no extraction needed):**
  `key[i] = base_key[MODULE_TYPE_ID_MDI_2][i] + device_serial` (14 dwords, 32-bit add mod 2³²,
  per-device, deterministic). `base_key` is a static constant in `bvtx_vci_rt.dll` table
  `DAT_10309d60` (entry id `0x1c`, +0xC4). `device_serial` is the `uint32` read from the
  `225.1.1.1:8194` discovery beacon (LE u32 at payload offset 9) or from the pulled logs. The formula is in
  `FUN_10268960` (RVA `0x268960`). §4.8.
- **App layer = JSON** (`common_service::generic_client<PORT>`). The layer uses `session_open`, `poll`, and a binary
  get-logs trigger. The body layout inside the Blowfish payload is `content + zero-pad + u32be(len)`
  (padded to a multiple of 8). The trailing u32be is the content length. A zero pad without
  this length suffix caused the device's `error 0x50000006` rejection. This diagnostic led to
  the correct frame format.
  - The decrypted log body is a SID-tagged container (`0x8a9` meta / `0x8a8` data, e.g.
    `name="messages"` → category Varlog). §4.9.
- **Session:** the device holds exactly ONE session. Release it with
  `{"data":<session_id>,"has_data":true,"id":2,"target":"session"}`. Otherwise it dangles. A few dangled
  sessions exhaust the session table. After that, 9052 stops answering and `session_open` returns
  no id. This is **session-table exhaustion, not a hardware wedge**.
  - To recover, stop the connect loops. Let the table drain. A USB power-cycle is the last resort, not the first. §4.10.
- **No device-side activation/arming step exists.** A cold-boot USB+network capture on the real
  Bosch Manager (§5, "cold-arming") proved that the generic RNDIS gadget of macOS is sufficient. The
  "dormant device" appearance came from connection-pool/session exhaustion from rapid test connects. It did not
  come from the absence of a Bosch-specific control transfer.
- **Confirmed live end-to-end, 2026-11-14:** discovery → key derivation → 9052 handshake →
  `session_open` returns a session id → `pull_logs` returns the `messages` stream, byte-exact
  against the Manager's own saved plaintext.
  - **Bench:** the MDI2 is on a direct USB RNDIS link. It reaches radio
    ECU 0x80 over the D-PDU CAN tunnel. It is **not** connected to a vehicle OBD2 port.
  - The RNDIS link enumerates as `en17` with a `/32` mask. Reset the mask to `/24` after every USB replug.
    Discovery keys off the subnet, not the interface name.

**Date:** investigation 2026-08-25/26. Source material is the full Ghidra disassembly
(`gm_dps/disassembly/pseudocode_mdi2mgr/`), the prior binary analysis at
`gm_dps/docs/GM_MDI_IDENT_EVIDENCE_protocol.txt`, and live tests. The live tests used real MDI2 hardware
(bench-local `192.168.171.2`). The host was a Win11 Surface Pro (`192.168.171.30`) that ran the real Bosch
VCI Manager 9.1.2752.177.

---

## 1. `GM_MDI_Ident.exe` — the Identification Service

Two instances of one binary run concurrently:
- `8098` — "GM MDI Software\GM MDI Identification Service" instance
- `8125` — "Bosch\VTX-VCI\VCI Software (GM)\VCI Identification Service" instance

**Bind address:** both instances bind **`0.0.0.0`**. `Get-NetTCPConnection -State Listen` on the Surface
while both instances ran confirmed this (`LocalAddress 0.0.0.0`, ports
8098/8125). They are reachable from the host's other subnets. The Manager itself still dials them via `127.0.0.1`.

The protocol uses no TLS. It is a plain custom binary protocol over raw `WS2_32` sockets. It also uses a named pipe,
`\\.\pipe\VTX_Identification_Service`. The wire format uses length-prefixed segments
(`[u32 LE total_len][u32 LE opcode/SID][payload]`).
`CClientConnectionMgr::OnDataReceived` dispatches them via a long SID compare-chain. Confirmed SIDs `[FW]`:

| SID (hex/dec) | Name | Direction |
|---|---|---|
| 0x7f2 / 2034 | SID_IDENT_CONNECT_SEND | client→ident |
| 0x8a9 / 2217 | (unnamed in evidence doc; response vtable `CLogFiles_Recv`) | client→ident, log-pull trigger — see §2/§5 |
| 0x8b9-0x8bc | WIFI_CONNECT/DISCONNECT/REQ | — |
| 0x8bf / 0x8c0 | SID_WIFI_ENABLE_SEND / WifiEnable_Recv | — |
| 0x8c1-0x8c4 | WIFI_ADAPTER_INFO / WIFI_ADAPTER_IF_INFO / WifiList | — |
| 0x8d1 / 0x8d2 | SID_WIFI_CREDENTIALS_SEND / WifiCredentials_Recv | client→ident (§2) |
| 0x902 / 2306 | SID_USB_GET_STATUS_SEND | — |

The ident service relays everything outside the IDENT/WIFI/USB block to "the VCI/protocol_stack". It does not
handle that traffic locally. The ident service is a thin local multiplexer in front of the real device-facing
protocol stack (`bvtx_vci_rt*.dll`).

## 2. 0x8d1/0x8d2 is VCI WiFi AP pairing, not a 10123 credential

The owning account of 0x8d1/0x8d2 is here. `MDI2_DPDU_API_PROTOCOL_AUG2026.md` §12 points here.
It does not restate it.

Traced end-to-end `[FW]`: the 0x8d1 branch of `GM_MDI_Ident.exe`'s `CClientConnectionMgr::OnDataReceived`
logs `"SID_WIFI_CREDENTIALS_SEND"`. It deserializes a `CWifiCredentials_Send` object. It routes to
`CIdentWifi::SetWifiCredentials` (log format `"%s ssid = %s serial_number = %s ... version = %s"`).
That function builds a Windows WLAN profile (`CreateProfile`, auth `"AES-CCMP"`).

The sender is `CDeviceMgr::SetConfigItems` in `bvtx_vci_rt_j.dll`. It pulls the SSID/passphrase pair from config
items literally named `"SSID"`/`"Passphrase"` (config IDs `0x12`/`0x13`, via
`VtxRtGetConfigItems`/`SetConfigItems`, opcodes `0x7e3`/`0x7e4`). The code validates the pair for format only
(`ifm::ValidateWifiConfig`). It never generates the pair or looks it up from any registry/DPAPI/backend store.

**This is the VCI's own WiFi access-point passphrase, unrelated to TCP/10123 authorization.** The
real capture used the same Ethernet-gadget
transport replayed from macOS (`capinfos` → `"Ethernet 2"` on Windows), not WiFi. This rules out a
WiFi-vs-USB transport mismatch as the explanation too. **Net effect, still open `[U]`: the actual
port-10123 gate remains unexplained.** MDP tracks this item. This document does not resolve it.

## 3. The FTPS log path — a real but separate route, not the *Get Log Files* button

The FTPS path is not the general Dmesg/Varlog/VCIHistory pull (that is §4's live capture of the
button). A different route uses it: the AAOS/Android head-unit reprogramming-log flow
(`DevMgr::RunAndroidDeviceUpdate`/`DevMgr::end_reprogramming`).

Context: three real pulled log files existed on disk with no
related network capture. The pull happened before any of six known Aug-24 pcaps started. A
content search for distinctive strings found zero hits across all six.

**FTP facts (live-confirmed, independent of the port-10123 problem) `[C]`:** the device runs a real
FTP server on port 21 (`220 Global VCI FTP Server`, vsftpd 3.0.3, `UNIX Type: L8`). The credentials are
hardcoded in `bvtx_vci_rt_j.dll`: **`firmware`/`vtx`**. The client passes them via libcurl `CURLOPT_USERPWD`. The server
refuses plain FTP login (`530 Non-anonymous sessions must use encryption`). Explicit FTPS (`AUTH TLS`)
login with `firmware:vtx` succeeds.

The real client options (`FUN_100cdcb0`) are:

- `CURLOPT_USE_SSL=3` (`CURLUSESSL_ALL`)
- `CURLOPT_FTPSSLAUTH=1` (sends `AUTH SSL`, not `AUTH TLS`). No test shows whether the server cares.
- `SSL_VERIFYPEER=0`/`SSL_VERIFYHOST=0` (self-signed, unvalidated)
- `CURLOPT_INTERFACE` bound to the caller's own source IP
- 4 retries with a 500 ms backoff on connect failure

**The path is a magic stream token, not a real filename.** The client builds the URL as
`"ftp://firmware@" + host + "/" + path` with no directory prefix. `path` is never one of the four
real log names. It is a magic token. `RETR any-file` pulls the next staged log in a queue. The client treats a curl
code-78 `"any-file"` 404 as a benign end-of-stream. `RETR end-file` finalizes the pull.

A separate classifier
(`FUN_10079e40`) matches the four real names (`messages`→Varlog, `messages.driver`→Dmesg, `vci-history.xml`→
VCIHistory, `VTX_RT_Server.log`→Runtime) against a name that the server supplies inline during the `any-file` stream. It does this only to
pick the local output filename. The client never sends the names as RETR targets. This is why attempts to guess literal filenames
always failed with `550 Failed to open file`.

**Staging trigger — found but never fully resolved `[U]`:** `FUN_10083fb0` gates the flow and sends
SID `0x8a9` (`CLogFiles_Recv`) before any FTP activity. This is almost certainly what populates the FTP
staging directory. `STAT /` against the FTP root showed the staging directory itself (`drwxrwxr-x`,
only `.`/`..`, mtime "Aug 24 12:28"). `RETR any-file` also returns `550 Failed to open file` cold,
with no trigger before it. Two problems were never closed:

1. SID `0x8a9`'s handler was never located in the disassembled scope. An apparent match was a false-positive OpenSSL constant.
2. `0x8a9` is sent to the Windows-loopback ident service. macOS and the device network cannot reach that service. So even the
   exact trigger bytes have no live target unless the real `GM_MDI_Ident.exe` runs.

Nobody confirmed whether
`any-file`/`end-file` is the general pull path or is specific to Android updates.
This entire question became moot when §4 found that the real *Get Log Files* path runs over
9052, not FTP.

---

## 4. The real Manager transport — LIVE CAPTURE 2026-08-25, authoritative for *Get Log Files*

This is the first successful end-to-end network capture of the real Bosch VCI Manager 9.1.2752.177
(`GM_MDI_Manager.exe`, not Wine). The Manager drove a live MDI2. The bench was a Win11 Surface Pro (host
`192.168.171.30`) cabled by USB to a Bosch VCI MDI2 (device `192.168.171.2`, MAC
`70-C6-AC-00-05-38`). The pulled plaintext shows these device internals: Linux 4.14.162-gvci, ARMv7,
"Bosch LP518 Board".

The same boot log shows more **[C]**. The source is the Varlog/Dmesg
decrypted device logs from an external capture archive, not in this repository.

- i.MX6DL silicon rev 1.4.
- 512 MiB RAM (`524288K`, 64 MiB CMA).
- 256 MiB SLC NAND (S34ML02G1) on `gpmi-nand` with
  nine MTD partitions (`boot` 0x0-0x2e0000, `blob`, `blobbu`, `hwid`, `hwidbu`, `dtb`, `kernel`,
  `config` 0x900000-0x3100000, `rootfs` 0x3100000-0xfb00000 = 202 MiB).
- `rootfs` is a UBI volume
  (`ubi0` on `mtd8`, 1,616 PEBs) mounted as UBIFS ("recovery needed" on that boot).
- The USB gadget
  is `g_ether` (RNDIS, high-speed config #2) with `usb0` self MAC `70:c6:ac:00:05:38` and host MAC
  `70:c6:ac:00:05:39`.
- `init` logs `Id "mxc0" respawning too fast: disabled for 5 minutes` about
  every 5 minutes through the whole log **[inferred]** (a respawn entry for the i.MX serial console,
  `ttymxc0`, that exits repeatedly).

An SSH session drove the capture remotely. WMI
`Win32_Process.Create` launched `dumpcap` detached. A plain SSH-child dumpcap dies with the SSH session. The scheduled-task
route failed on account-SID mapping.

**Artifact paths (primary, non-dead-end evidence):**

- `mdi_session_full_with_handshake.pcapng` + `markers.log` (external capture archive, not in this repository). The pair uses an
  in-band ICMP-echo-size-1337 marker technique to correlate capture timestamps.
- The decrypted plaintext at `captures/plaintext_logs/` (same external archive).
- The decrypt tool `mdi2_9052_decrypt.py`.
- The cold-arming capture files `captures/cold_arming/{usb2.pcap,net.pcap}` (§5).

### 4.1 Transport: a 14-socket bank on device ports 900x

On every UI Connect, `GM_MDI_Manager.exe` opens a fresh bank of 14 parallel TCP connections. The runtime DLL is in-process
(confirmed via `Get-NetTCPConnection … OwningProcess`). The ports are:

    9001  9003  9006  9007  9008  9009  9010  9011  9012  9013  9014  9050  9051  9052

A subsequent Connect opens a new bank. The previous bank goes to `TimeWait`. **`10123`** (the DPS
D-PDU tunnel, MDP) and **`13400`** (DoIP) are **closed** during a Manager session. They are diagnostic-session
ports and are unrelated to the Manager. Ports 21 (FTP) and 80 (HTTP) stay open on the device. The
Manager's log button does not use them.

### 4.2 Wire framing and per-message counter

All 900x channels share one frame format, **big-endian** (opposite the LE of the 10123 D-PDU path):

    [u32 BE 0x00000000]              # always zero
    [u32 BE payload_len]             # bytes following the 8-byte header
    [payload]

`payload = [4-byte incrementing per-message counter][encrypted body]`. Counters step by 1 per
message per channel (observed, for example, `f8b7c055 → 56 → 57`). The response echoes the request's
counter.

Each connection also carries an 8-byte plaintext control frame right after connect:
`00 53 50 00 00 30 00 00` (variant `...21 00 00` on port 9011). The low byte (`0x30`/`0x21`)
encodes a per-port service/type. §0's handshake-direction note applies to this frame. The device sends first on
9001/9011/9050/9051. The client sends first on 9052.

The encrypted body shows repeated 16-byte ciphertext blocks across repeated identical pulls. This indicates a
block cipher in ECB mode with 16-byte block granularity (**ciphertext shape only**. §4.7 identifies the
actual algorithm). *(The 16-byte repeat is two concatenated Blowfish blocks, not an AES block.
§4.7's construction-level trace of `bvtx_vci_rt_j.dll` shows the primitive is Blowfish-ECB with an
8-byte block.)*

### 4.3 *Get Log Files* button → port 9052, encrypted stream

Click → 28-byte request on 9052:

    00000000 00000014            # hdr, payload_len = 0x14 (20)
    8aa81d35                     # 4-byte counter (increments per click)
    1c2faed2 8c01416a a6c46ff4 f64834b0   # 16-byte session token, constant within a session

The server replies with the log payload as a stream of 1460-byte (MSS) segments. The segments are Blowfish-ECB
encrypted, ~81 KB per pull. The 16-byte token is constant across pulls in one session and changes
across sessions. It is the de facto session/auth handle
(before the JSON `session_open` layer in §4.9 was decoded).

The Manager writes the decrypted result
to `C:\ProgramData\Bosch\VTX-VCI\VCI Software (GM)\Logs\Categories\` as
`GM {Dmesg,Varlog,VCIHistory} <ISO-ts>-D<serial>.txt`. This captured ciphertext↔plaintext pair is
the known-plaintext oracle. The rest of the derivation (§4.7-§4.8, §5) was validated against it.

### 4.4 UI-button → function map

- **Get Log Files** button handler = `FUN_00437700` in `gm_mdi_manager.exe`. It branches on the
  worker's return: `0` → "Log Files retrieved", nonzero → "Failed". The save path comes from registry value
  `LogFileLocation`.
- Worker = `FUN_0044f0a0` → `FUN_00460da0()` then a virtual call through the session object `DAT_004c5554` in the
  in-process runtime. The exe is a thin MFC shell. The 9052 socket, frame layout, counter,
  token, and decryption all live in the runtime DLL (`bvtx_vci_rt*.dll`/`bvtx4j32.dll`).

### 4.5 UI Connect/Disconnect is loopback IPC only

A deliberate Disconnect → Connect cycle produced **no** device-facing TCP for the logical toggle.
It produced only loopback IPC to the ident service `127.0.0.1:8125` (Manager→ident: 106-byte request/16-byte
ack, and ident→Manager: ~16.6 KB device-identification/config blob). The Manager handles the device's 900x bank
separately (it re-banks on Connect, §4.1). This is why the UI never visibly "disconnects" the
device link. The multicast beacon (§4.6) is independent of the logical connect state of the UI.

### 4.6 Device discovery beacon

The MDI2 continuously multicasts `192.168.171.2:42178 → 225.1.1.1:8194`, ~1/s. The 106-byte value
is the **UDP length field** and includes the 8-byte header, so the real payload is 98 bytes. The first
u32 is `0x62`, then `0x86d`. The serial is an LE u32 at payload offset 9.

A shorter
41-byte-payload/49-byte-UDP-length variant also appears in the same captures. It is not a contradiction
of the 98-byte reading. It is a second observed beacon size. The `tools/mdi2_client/mdi2/const.py`
"observed 41-byte beacon" comment refers to that variant. That 41-byte variant's payload carries
`module_type 0x1c = MDI_2` inline, not just the serial.

A client can passively discover the device and confirm liveness when it joins
`225.1.1.1:8194`. No handshake and no auth are required. This beacon is the idle keepalive/"watchdog"
mechanism. There is no separate TCP-level watchdog.

### 4.7 Crypto of the 900x/9052 bodies — Blowfish-ECB, confirmed by construction

The trace starts at the *Get Log Files* vcall and goes into `bvtx_vci_rt_j.dll` (image base `0x10000000`).
The regional twins `bvtx_vci_rt.dll`/`_p` are byte-for-byte equivalent here. The transport class is `TrnPrt`
(log strings `TrnPrt::Run … Encrypting/Decrypt`, `TrnPrt::SendRecv_ArchiveBuffer`).

- The key schedule `FUN_101dce80` (= `BF_set_key`) seeds the P-array with the standard π-digit
  constants (`0x243f6a88 0x85a308d3 0x13198a2e …`). It copies the 1024-dword S-box table from
  `DAT_102fa138`. This is the **standard Blowfish** S-box (confirmed byte-for-byte). Any stock Blowfish
  implementation (pycryptodome, big-endian block convention) is byte-compatible.
- The block routine is `FUN_101dc790` (= `BF_encrypt`). The buffer enc/dec routines are `FUN_101dd350`/`FUN_101dcfe0`.
- Encrypt `FUN_10268b90` pads the post-counter region to a multiple of 8. Decrypt `FUN_10268a40`
  rejects non-multiples with `"Invalid message size, encrypted message must be multiple of 8"`. This shows an
  8-byte block (Blowfish/DES family). The S-box and π seed pin it to Blowfish, not DES. They also rule out
  the earlier AES-ECB guess at §4.2.
- The key length passed to `BF_set_key` is `0x38` = 56 bytes — Blowfish's maximum (448-bit) key.
- The cipher wrapper is a named-dispatch layer. `FUN_101dd350`/`FUN_101dcfe0` string-compare their
  mode arg against `DAT_102f9c20 = "ecb"` (confirmed live). The real block routine is textbook
  big-endian Blowfish. `Crypto.Cipher.Blowfish` (pycryptodome) `MODE_ECB` reproduces it exactly. No
  custom byte-order variant is needed.

  (An early reading suspected a non-standard F-function byte-order
  table at `ctx[0x412..0x415]`. That table holds the standard `{3,2,1,0}` ordering. The apparent
  non-standard behavior was an artifact of a test with the wrong key, not the wrong algorithm. See
  §5.)

### 4.8 Key derivation — SOLVED: static per-module base key + device-serial addend

**Formula, byte-verified:**

    session_key[i] = base_key[module_type][i] + device_serial     // i = 0..13, 32-bit add mod 2^32

The 900x channels are `common_service::generic_client<PORT, boost::mpl::map<json_format::
base_request…,base_response…>>` templates. `FUN_10268960` (RVA `0x268960`) initializes the 56-byte
key-holder of each generic_client. Its x86 body is exactly:

    memmove(keyholder, base_key_table[module_type] + 0xC4, 0x38)   // static 56-byte base key
    for (i=0; i<14; i++) keyholder.dword[i] += addend              // per 32-bit word

**Live-confirmed values** (hook on `FUN_10268960`):

- `module_type = 0x1c` =
  `MODULE_TYPE_ID_MDI_2` (entry 27 of table `DAT_10309d60`, stride `0x104`, key at `+0xC4`). The table is
  static, live == on-disk.
- `base_key[MDI_2]` =
  `42197fad58f363fe07cc137065da2a5604a89114b2fd3b2f57d1bbb516cb75461f08260d1ac2465e584013641aba6176025816164629b007`.

The addend is **not** a literal in the binary (0 occurrences). The client computes it at connect. It is the
device's serial number as a raw `uint32`: `blowfish_key[i] = base_key[module_type][i] +
device_serial`. A recomputation matched the live-extracted session key exactly for
the test unit (full 56 bytes, 100% match). *(The addend is the raw serial with no offset. A
"−512" addend is an off-by-one reading of the serial digits, not a second valid formula.)*

**Result:** the Blowfish key is computable with no Windows and no live extraction. A native
client reads the device serial (from the beacon, §4.6, or from ident/logs). It takes the static
per-module base key. It adds the serial to each 32-bit word.

### 4.9 Application layer — JSON session protocol + SID-tagged log container

The derived key decrypts the 9052 client→server requests. The requests reveal the application layer
(`json_format::base_request/response` of `generic_client<PORT,...>`):

```
{"data":{"date":"<DDMMYYHHMMSS+frac>","dialer":"<host ip>","interface":2,"keep_alive":false,
         "listener":"<device ip>","master":true,"name":"<user>"},"has_data":true,"id":1,"target":"session"}
{"has_data":false,"id":4,"target":"session"}        # poll
{"has_data":false,"id":9,"target":"session"}        # poll
```

A binary get-logs trigger follows on 9052: `a7 08 00 00 01 00 00 00 00 00 00 00 00 00 00 0c`.
The device streams the log container as the response.

The decrypted log body is SID-tagged records (SID as LE u32). This confirms §1/§3's SID `0x8a9`:

```
0x8a9 meta : [sid][_r][id][kind][namelen][name]                     e.g. name="messages"
0x8a8 data : [sid][_r][id][namelen][name][datalen][data]            datalen 0xe869=59497 = Varlog
```

The full pull sequence is `session_open` → `poll` → get-logs → parse records. The `name` value selects the category
(`messages`=Varlog, etc.). Nobody fully enumerated the `kind`/`_r` field semantics and the complete SID set.
The samples were enough to drive the client. The log path itself is fully reproduced
regardless.

### 4.10 Session lifecycle and robustness fixes

Four facts determine the client's reliability (see §5 for the dead ends that preceded each):

1. **Counter must have bit31 set.** The `[u32be 0][u32be len][u32 counter][body]` counter is not a
   plain 1..N sequence. Values with bit31 clear make the device abort the response after
   `{"data":`. The device processes values with bit31 set (`0xc583adc1`, `0x8aa81d35`, `0xcc666310`, all captured live)
   normally. The fix is that `Channel.counter` starts at `random.getrandbits(31) |
   0x80000000` and increments mod 2³².
2. **Session-close required.** The device holds exactly one session. Send
   `{"data":<session_id>,"has_data":true,"id":2,"target":"session"}` after each pull. Otherwise the
   session dangles. Repeated dangles exhaust the session table. Draining the table recovers it. This is not a
   hardware fault (see §0).
3. **Patient recv.** `recv_frames` must accumulate until idle-after-data. A frame-by-frame reader
   misread replies, and sessions then dangled.
4. **Control frame must be the full 8 bytes** `00 53 50 00 00 <code> 00 00`. A 7-byte version
   stole a byte from the next frame and misaligned `session_open`.

With all four fixed, a client-constructed `session_open` is byte-identical to the real one. The
device returns full success: `{"data":{"port":9011,"session":<id>},"error":0,"has_data":true,
"id":1}`. This was confirmed on the real MDI2 over macOS USB. A full pull then runs:
`discover → derive key → control handshake → session_open → poll → get-logs → Blowfish-ECB decrypt
→ SID container → "messages" (Varlog, byte-exact against the Manager's own saved plaintext)`. The
first full live pull returned 56811 bytes of live Varlog. The bytes decoded to a plausible boot log
("Aug 26 00:31:46 <MDI_HOSTNAME> syslog-ng... Booting Linux... 4.14.162-gvci"). Three consecutive
back-to-back pulls with no power-cycle between them each returned the full Varlog live. This confirms
robustness.

### 4.11 macOS interface setup

The MDI serves the host address `192.168.171.30` by DHCP over the USB RNDIS gadget (it enumerates as `en17`, MAC
`70:c6:ac:00:05:39`). macOS assigns a `/32` mask. Set the mask to `/24` after every USB replug:

    sudo ifconfig en17 inet 192.168.171.30 netmask 255.255.255.0

A full-tunnel VPN on another interface can otherwise steal the route. Discovery keys off the
subnet, not the interface name. `en17` is only what this gadget happened to enumerate as.

---

## 5. Appendix: dead ends ruled out during the key-derivation hunt

The live key-derivation trace (now solved, §4.8) took nine dated passes (2026-08-25/26). The passes used
static RE, live Frida hooks, and one cold-capture session. The trace then reached the final formula. None
of the intermediate conclusions below are current. They are only a short record of what was
tried and why each route failed. The record prevents a repeat of the same dead ends.

- **Static keyring lookup (ruled out).** Six `MODULE_TYPE_ID_*` keys were pulled live from the
  keyring table (`DAT_10302ac8`, stride `0x104`, key at `+0xC4`) via read-only
  `ReadProcessMemory`. None decrypted the captured 9052 stream against the known-plaintext oracle,
  under any of the 24 byte-order permutations. The test checked each permutation against a from-scratch Blowfish
  reimplementation. Conclusion: these are defaults/fallbacks, not the operative key.
- **"Per-session" key (ruled out).** A Frida hook on `BF_set_key` first yielded a key that appeared
  to change across what were actually separate Manager process instances. A re-test with a
  corrected decryptor showed this. The same key (`fde7ccb2…`, withheld) decrypts every capture from the
  same unit across different Manager PIDs and reconnects. The key is deterministic per device, not
  per session.
- **"Derived at process init" (ruled out).** `frida.spawn` with hooks armed before `resume` showed
  no keyring/RNG/hash/memcpy calls and no key present in memory until after a device Connect. The
  derivation is Connect-time, not init-time. It uses no library-level crypto/RNG calls (pure inline
  arithmetic).
- **Assembly/object-graph trace (dead end, but located the key precisely).** A static `pdf`
  trace found that the key-holder is a dedicated `0x38`-byte allocation (`FUN_102320c3`) owned by the
  message-handler object (`handler+0x8c → cryptoCtx`, `cryptoCtx+8 → keyholder[0:0x38]`). This rules out
  the connect handler, the transport ctor, and `TrnClt::ConnectToServer` as the key-setter. Pseudocode
  alone did not pin the exact write instruction inside the handler's crypto-context init. Ghidra drops ECX provenance across the `std::move`-style helpers used here.
- **Dynamic instrumentation of the write (dead end — method note, not a finding).** Frida
  hardware watchpoints on the rotating key-holder allocations **crashed the live Manager**. The
  `#DB` single-step storm and an exception handler that swallows all exceptions together made per-hit
  identification infeasible without further work. The watchpoints are not viable on the production rig because they
  destabilize it. Headless GUI automation of the Manager (SSH + `SetForegroundWindow` + scripted
  Connect/Disconnect) is available for non-destructive capture work.
- **"Addend = serial − 512" (arithmetic slip, not a valid formula).** A misread of the test
  unit's serial digits in the derivation formula (`FUN_10268960`: base key + per-dword addend)
  produced an addend that looked like `serial − 0x200`. With the correct serial, the addend **is**
  the raw serial — see §4.8's final formula.
- **"Device needs Bosch-specific activation/arming" (ruled out by a cold-capture test).** The move of the
  MDI2 to macOS produced an apparently dormant device (control frames ACKed, no data on any
  channel). A full cold-boot USB (USBPcap) + network capture on the Surface showed
  standard RNDIS enumeration (VID `0x0ca0`/PID `0x1301`: `GET_DESCRIPTOR` x3 + `SET_CONFIGURATION`,
  `OID_GEN_CURRENT_PACKET_FILTER`, `SET 802_3_MULTICAST_LIST`, and no `OID_GEN_RNDIS_CONFIG_PARAMETER`).
  It also showed initialization with **no vendor control transfers, no vendor OID, no
  arming message**.

  The device gets zero host→device packets until the 900x TCP connect itself.
  The dormancy was connection-pool/session exhaustion from rapid repeated test connects (§0, §4.10),
  not the absence of an activation step.

  Static corroboration `[S]`: the live install's `boschvci-v3.inf` binds the inbox Microsoft `rndismp6.sys` (VID `0x0ca0`, PID `0x1201`-`0x1222`, no custom Bosch `.sys`). The RT and PDU-Vtx DLLs import none of winusb, setupapi or hid. The PID observed in the cold capture, `0x1301`, is outside the listed range of that INF. The reason is not determined `[U]`. Source: external DoIP/VCI driver evidence notes ("INF / USB IDENTITY").

---

## Open conflicts

- **Keyring table identity mismatch (unresolved).** Two different tables classify the module type of this same MDI2 unit.
  The six-entry static keyring (`DAT_10302ac8`, §5) classes the hardware as `MODULE_TYPE_ID_M_VCI`
  (id `2`). The final, live-confirmed derivation formula (`FUN_10268960`, §4.8) reads
  `module_type = 0x1c` (`MODULE_TYPE_ID_MDI_2`) out of a *different*, larger table
  (`DAT_10309d60`).

  The source material never reconciles why the same physical unit maps to two
  different ids in two different tables. It also never explains how the two tables relate to each other. It simply
  moves on once the `DAT_10309d60`/`0x1c` path produces the byte-exact key. This
  remains open. It is not assumed to be "two unrelated lookup tables that happen to both apply."
