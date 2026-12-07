# MDI2 access and troubleshooting

Operator flow for the native macOS client in this checkout. Placeholders: `<MDI2_SERIAL>`,
`<MDI2_IP>`, `<USB_IF>`, `<MAC_USB_IP>`, `<EXPECTED_VIN>`. No real values, keys, or raw logs in
durable text.

## 1. Bench topology and requirements

- MDI2 powered, on a direct USB RNDIS link to the host, reaching radio ECU `0x80` over its D-PDU
  CAN tunnel. Not on a vehicle OBD2 port.
- Radio connected and powered for `identify`/`write`.
- Use `./.venv/bin/python` from the checkout root; `-B` avoids bytecode-cache writes.
- One diagnostic client at a time.

## 2. Discovery and 9052 health check

```
./.venv/bin/python -B -m mdi2.cli scan
```

Discovery listens for the multicast beacon (UDP/8194) and derives the adapter IP and serial; the
IP changes across reconnects.

Check TCP/9052 for a protocol reply (not just an accepted connection):

```
./.venv/bin/python -B - <<'PYCODE'
from mdi2.discovery import resolve_device
from mdi2.crypto import derive_key
from mdi2.transport import Session
d = resolve_device()
with Session(derive_key(d.serial), d.ip).connect(ports=[9052]) as s:
    reply = s.channels[9052]._ctrl_reply
    print("9052 control reply:", reply.hex() if reply else "NONE")
PYCODE
```

`_ctrl_reply` is internal, not public API. `NONE` → see section 6. `connect` proves only that
sockets opened (its generic path opens 9011 before `session_open`; `rearm` opens 9011 after).

With a healthy 9052 and a radio attached:

```
./.venv/bin/python -B -m mdi2.cli rearm
./.venv/bin/python -B -m mdi2.cli identify
./.venv/bin/python -B -m mdi2.cli identify <MDI2_SERIAL> --host <MDI2_IP>   # both values required
```

`identify` auto-rearms if needed and prints a masked VIN plus summary fields; diagnostic reads and
cyclic TesterPresent only, no programming.

## 3. Session hygiene

The MDI2 session table is finite; each `session_open` not followed by `session_close` leaks an entry.

- Use the `with Session(...)` context manager; `pull_logs` sends `session_close` when it holds a
  session id.
- Serialize requests; no parallel clients or `connect` loops.
- Use the isolated 9052 check, not `connect`, as a health check.
- After a failure, let the table drain before retrying (section 6).

## 4. USB netmask and routing

macOS may configure the RNDIS interface as `/32`, and a VPN can capture the route
(`OSError(65, 'No route to host')`). Identify the current interface:

```
ifconfig -a
route -n get <MDI2_IP>     # must resolve via <USB_IF>, not a utun interface
```

Fix, changing only the mask:

```
sudo ifconfig <USB_IF> inet <MAC_USB_IP> netmask 255.255.255.0
```

`<MAC_USB_IP>` is the host address on that link, not the adapter's. Recurs after every replug.

## 5. Privileged vs unprivileged

If discovery or sockets fail, compare the same command under `sudo -n ./.venv/bin/python -B -m
mdi2.cli scan`. Authenticate with `sudo -v` in your own terminal; never put a password in a command,
script, or log. Use one execution identity for all later commands. Compare cwd, interpreter,
interface, and route first.

## 6. 9052 unresponsive

Symptoms: TCP/9052 opens but gives no control reply; "no session id"; log streams = 0;
`re-arm FAILED (session service wedged - USB power-cycle the MDI2)`.

Observed cause: session-table exhaustion from sessions opened without `session_close`. Order:

1. Stop connect/retry loops; close diagnostic apps and sockets.
2. Let the session table drain; run the isolated 9052 check at intervals, not in a loop.
3. Retry `rearm` once after 9052 returns a control reply.
4. USB power-cycle the MDI2, with no programming active; then rediscover and re-run the 9052 check.

Do not reset the radio to fix the adapter's management service.

## 7. Adapter log pull

Reads the MDI2's own logs over 9052. Pass the real local socket address as `dialer_ip`.

```
./.venv/bin/python -B - <<'PYCODE'
from mdi2.discovery import resolve_device
from mdi2.crypto import derive_key
from mdi2.transport import Session
from mdi2.logs import pull_logs
d = resolve_device()
with Session(derive_key(d.serial), d.ip).connect(ports=[9052]) as s:
    ch = s.channels[9052]
    if not ch._ctrl_reply:
        raise SystemExit("9052 did not answer its control handshake")
    streams = pull_logs(s, dialer_ip=ch.sock.getsockname()[0])
    print("Log streams:", len(streams))
    for _, content in streams:
        print("Stream bytes:", len(content))
PYCODE
```

Logs contain addresses, serials, hostnames; keep content in memory.

## 8. Symptom -> check

| symptom | check / fix |
|---|---|
| `ModuleNotFoundError` (Crypto/typer/construct/mdi2) | canonical cwd + `./.venv/bin/python`; install into the venv; keep the explicit interpreter under sudo |
| `no device seen` / `no MDI2 announce beacon seen` | power, cable, RNDIS interface, netmask (section 4), multicast on the right interface; known serial + IP bypasses multicast |
| `OSError(65)` / VPN route | section 4 |
| `TimeoutError` | identify the layer: TCP connect (route/device), discovery (multicast), or service reply (section 6) |
| 9052 opens, no reply | section 6 |
| `ConnectionRefusedError` on 10123 | tunnel not started: with 9052 healthy run `rearm` then `identify`; if 9052 is dead, section 6 |
| malformed D-PDU frame / ambiguous radio response | a malformed frame closes the tunnel; rearm only after 9052 is healthy; mid-write use `recover` and inspect the failure phase |
| `BCM F085 is not the documented OFF value` | set bench OFF state, verify F085 reads `00`; screen state and service mode `02` do not substitute |
| `battery voltage outside programming window` | fix power and re-measure |
| VIN mismatch, source-profile rejection, missing slots, hash failure | confirm radio and unchanged pinned package |
| real non-degenerate seed, missing key, NRC 35, `7F 36 72` | stop; `7F 36 72` is a general failure, not a root cause |

## 9. Ports

Source: `mdi2/const.py` (ledger MDI-07, pass1).

| port | role |
|---|---|
| UDP/8194 | discovery announcement destination |
| TCP/9001, 9003, 9006-9014, 9050-9052 | management channel bank (9050 PDU START, 9052 encrypted session + logs) |
| TCP/10123 | D-PDU diagnostic tunnel, opened by `rearm` |
| TCP/21 | FTP with explicit TLS (`FTPS_PORT=21`) |
| TCP/80 | HTTP (`HTTP_PORT=80`) |
| TCP/13400 | DoIP reference port (`DOIP_PORT=13400`); not this client's live path |

## 10. Notes for terminal agents

Use the same directory, venv interpreter, interface, and privileges as a working terminal. Report
the actual exception and layer; TCP connect alone is not success. If adb is also used against the
radio, sync the radio clock from the host when drift exceeds ~90 s.

## Unverified

- Running the client as root is required for recovery — bench runs showed
  privileged and unprivileged behaving identically in one session and a beacon seen only under
  `sudo -n` in another. needs: controlled repeat isolating privilege from interface/route state.
