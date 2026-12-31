# MDI2 Protocol Reference

Wire behaviour of the Bosch GM MDI2 as implemented in `tools/mdi2_client/mdi2/`. Evidence
pointers are the client source files cited inline and the linked research docs:

- Management/log-pull stack and key derivation: `research/mdi2-bench-sessions/MDI2_MANAGER_IDENT_LOG_PULL_AUG2026.md`
  (§4.19 key, §4.20 app layer, §4.22/§4.26 client)
- D-PDU tunnel (TCP/10123): `research/mdi2-bench-sessions/MDI2_DPDU_API_PROTOCOL_AUG2026.md` (§1 framing, §4 bring-up, §11 re-arm)

Constants: `mdi2/const.py`. No serials, keys, or VINs in docs; use placeholders.

## Bench topology (user-observed 2026-11-14)

MDI2 sits on a direct USB RNDIS link to the host. It reaches radio ECU 0x80 through the D-PDU CAN
tunnel. It does not connect to a vehicle OBD2 port. The link enumerates with a `/32` mask. After
replug, set it to `/24` (`ifconfig <USB_IF> inet <MAC_USB_IP> netmask 255.255.255.0`). Discovery
keys off the subnet, not the interface name. The device default IP is `192.168.171.2`
(`const.py DEVICE_IP_DEFAULT`); the host default IP is `192.168.171.30` (`mdi2/dpdu_replay.py:78,114`,
`mdi2/logs.py:7` `dialer_ip` default).

## Verified path (user-observed 2026-11-14)

discovery -> key -> 9052 handshake -> `session_open` returns a session id -> `pull_logs` returns
the `messages` stream.

## 1. Discovery beacon

Multicast `225.1.1.1`, UDP/8194, ~1 Hz (`discovery.py`; `const.py DISCOVERY_GROUP/DISCOVERY_PORT`).
Beacon payload 98 bytes (41-byte variant also occurs). Serial = little-endian u32 at byte offset 9
(`discovery.py _BEACON_SERIAL_OFFSET=9`, `struct '<I'`). UDP source address is the device's current
link IP. Passive: join the group and listen; no listener on the device.

## 2. Blowfish-ECB key

Blowfish-ECB (big-endian), per-device, 56 bytes, computed from the serial (`crypto.py`):

    key[i] = base_key[MDI_2][i] + device_serial   (14 little-endian dwords, 32-bit add)

`crypto.py`: `BASE_KEY_MDI_2` (56 B), `struct.unpack('<14I', ...)`, `(d + serial) & 0xffffffff`,
`Blowfish MODE_ECB`. base_key for module type `0x1c`: research doc §4.19.

## 3. Management bank (900x) and control-frame handshake

Each connect opens a 14-socket TCP bank: 9001, 9003, 9006-9014, 9050-9052 (`const.py SERVICE_PORTS`).
Log pull and session use **9052** (`const.py LOG_PORT=9052`); 9050 carries PDU START (re-arms 10123);
9011 is the session's data port.

Wire message (big-endian): `[u32 0][u32 len][u32 counter][Blowfish-ECB body]` (`framing.py`). Counter
is cleartext with bit31 set (`transport.py` counter = `getrandbits(31) | 0x80000000`). Body:
`content + zero-pad + u32be(content_len)`, padded to 8.

Each channel first exchanges an 8-byte plaintext control frame `00 53 50 00 00 <code> 00 00`
(`const.py CONTROL_FRAME_MAGIC b'\x00\x53\x50\x00'`):

| Port | Speaks first | Device code | Client code |
|---|---|---|---|
| 9001, 9050, 9051 | device, on connect | `0x31` | `0x30` |
| 9011 | device, on connect | `0x20` | `0x21` |
| 9052 | client first; device replies after client frame (`0053500000300000`) | `0x31` | `0x30` |

The client sends its frame regardless (`Channel.handshake`). No device reply on 9052 means no
session slot is available (see Recovery).

## 4. session_open / session_close (9052, encrypted JSON)

    {"data":{"date":"DDMMYYHHMMSS<frac>","dialer":"<host ip>","interface":2,"keep_alive":false,
             "listener":"<device ip>","master":true,"name":"<client>"},"has_data":true,"id":1,"target":"session"}

Success reply: `{"data":{"port":9011,"session":<id>},"error":0,"has_data":true,"id":1}`. `session_open`
is the first app message on the channel. Release:

    {"data":<session_id>,"has_data":true,"id":2,"target":"session"}

Device has a bounded session table; `logs.pull_logs` sends `session_close` in a `finally`. A `poll`
is `{"has_data":false,"id":N,"target":"session"}`.

## 5. Log container

After `session_open` + poll, send the binary get-logs trigger (`messages.GET_LOGS_CMD`). The device
then streams a decrypted container of little-endian SID-tagged records (`container.py`):

| SID | Record | Layout (u32le fields) |
|---|---|---|
| `0x8a9` | metadata | sid, _r, id, kind, namelen, name |
| `0x8a8` | data | sid, _r, id, namelen, name, datalen, data |

`pull_logs` returns `[(name, bytes)]`; `messages` is the Varlog text. The parser stops at an unknown SID.

## 6. D-PDU tunnel (TCP/10123)

This is a separate stack from 900x: little-endian `[u32 total_len][u32 mid][payload]` (`dpdu.py`,
`DPDU_PORT=10123`), two sockets per session (command + event), hello `0x884` /
`<u32 1><u32 channel><u32 0x1388>` (`dpdu.py MID_HELLO=0x884`, `pack('<III',1,ch,0x1388)`). Port 10123
stays closed until re-armed (PDU START on 9050 with a fresh session id; `live_calibration.rearm_dpdu_tunnel`).
The tunnel survives when the management session closes. One malformed frame closes it, and it does not self-rearm.
ECU 0x80 (radio): resource `0x2A`, request `0x14DA80F1`, response `0x145AF180`
(`dpdu.py RESOURCE_ISOTP=0x2A`, `ECU80_REQ=0x14DA80F1`, `ECU80_RESP=0x145AF180`).
These are D-PDU-layer IDs. Wire IDs: request `0x14DA80F1`, response `0x14DAF180`; no `0x145A…` ID appears on the wire
(`sps-tool/Driving/can_2026-12-04T23-04-09Z.log`). The same seed PDUs appear tagged `0x145AF180` in the D-PDU USB
capture (`sps-tool/sps_logs/SPS_Capture_2nf-Half.pcapng`). The mapping mechanism inside MDI2 is unverified.

## Recovery: unresponsive 9052 / no session id

Observed cause: session-table exhaustion from sessions opened without `session_close`. Steps:

1. Stop connect loops; close diagnostic apps/sockets.
2. Release any held session id with `session_close`; let the table drain.
3. Re-test 9052 in isolation (discovery, then a single pull).
4. If still unresponsive: USB power-cycle the MDI2, re-set the `/24` mask, re-run discovery, re-arm
   10123 if needed.
