#!/usr/bin/env bash
# bench_scrcpy.sh -- mirror the gminfo37 radio's screen on this workstation via scrcpy,
# over the USB-attached adb session on the pibench Pi (NOT the T1/0x613-style path).
#
# Why USB-via-remote-adb-server rather than the T1 TCP path (pibench's adb.tcp.enable /
# 192.168.1.100:9040 over the source-bound relay): this radio's adbd serves USB and TCP
# simultaneously (bench-confirmed), so both are available at once, but scrcpy's own data
# channel is lower-latency over USB -- it skips the T1 100BASE-T1 link, the relay's
# userspace proxy hop, and the `adb tcpip` mode switch entirely. See
# platform/ethernet_networking.md 4.3 for the T1 ADB port/firewall facts.
#
# This script also calls pibench's adb.tcp.enable so the T1/TCP adb path is live
# ALONGSIDE this USB session (useful for anything else that expects it, e.g. the T1
# relay staying available for other tools) -- that call is best-effort/non-fatal; this
# script's own USB mirror does not depend on it succeeding.
#
# Mechanism: `adb forward` (what scrcpy uses for its data channel) binds its listening
# socket on whichever machine runs the ADB SERVER -- here, the Pi, not this workstation
# -- so pointing scrcpy at a remote server (ANDROID_ADB_SERVER_PORT) over one SSH tunnel
# gets you the device list and shell/control traffic, but the video stream's own forwarded
# port ALSO needs its own tunnel (a fixed port here, via --force-adb-forward
# --tunnel-port=N) rather than scrcpy's usual random port in 27183-27199, since a random
# port can't be pre-tunneled. Direct connection to the Pi's real LAN address instead of a
# tunnel (--tunnel-host) does NOT work here: `adb forward` binds 127.0.0.1 on the server,
# not its external interface (bench-confirmed: connection refused from off-host).
#
# Usage: ./bench_scrcpy.sh [scrcpy args...]
# Env overrides: PIBENCH_HOST (ssh alias/host, default "pibench"), PIBENCH_ADB_SERVER_PORT
# (default 15037), PIBENCH_SCRCPY_PORT (default 27183), PIBENCH_USB_SERIAL (which attached
# unit to mirror -- no default: the specific serial of any one bench radio is hardware-
# instance-specific, not a repo-wide constant, same as the account/VLAN5 values kept out of
# pibench itself. Auto-detected below when exactly one USB adb device is attached; set this
# only to disambiguate when more than one is).
set -euo pipefail

PIBENCH_HOST="${PIBENCH_HOST:-pibench}"
ADB_SERVER_PORT="${PIBENCH_ADB_SERVER_PORT:-15037}"
SCRCPY_DATA_PORT="${PIBENCH_SCRCPY_PORT:-27183}"
USB_SERIAL="${PIBENCH_USB_SERIAL:-}"

tunnel_up() { nc -z localhost "$1" 2>/dev/null; }

ensure_tunnel() {
  local port="$1"
  if tunnel_up "$port"; then
    echo "tunnel :$port already up" >&2
    return 0
  fi
  ssh -N -L "${port}:127.0.0.1:${port}" "$PIBENCH_HOST" &
  disown
  for _ in $(seq 1 25); do
    tunnel_up "$port" && { echo "tunnel :$port opened" >&2; return 0; }
    sleep 0.2
  done
  echo "ERROR: could not open tunnel on :$port" >&2
  return 1
}

echo "== enabling T1 (TCP) adb alongside USB (best-effort; USB mirror does not depend on this) ==" >&2
ssh "$PIBENCH_HOST" '
  cd /opt/pibench/src
  PY="/opt/pibench/venv/bin/python"
  PYTHONPATH=/opt/pibench/src "$PY" -m pibench.core.ctl adb.tcp.enable
' >&2 || echo "adb.tcp.enable did not succeed (non-fatal; continuing with USB)" >&2

ensure_tunnel "$ADB_SERVER_PORT"
ensure_tunnel "$SCRCPY_DATA_PORT"

export ANDROID_ADB_SERVER_PORT="$ADB_SERVER_PORT"

echo "== devices via the Pi's adb server ==" >&2
DEVICES_OUT="$(adb devices -l)"
echo "$DEVICES_OUT" >&2

if [ -z "$USB_SERIAL" ]; then
  # USB-attached serials show a "usb:" transport detail; a network (T1/TCP) transport's
  # serial is itself host:port and carries no "usb:" field -- same classification pibench's
  # own AdbCoordinator uses, done here from devices -l's text instead of re-deriving it.
  # Portable (no mapfile/readarray -- macOS's default /bin/bash is 3.2, bash 4+ only).
  USB_SERIALS_RAW="$(echo "$DEVICES_OUT" | awk '$0 ~ /usb:/ {print $1}')"
  USB_SERIAL_COUNT="$(printf '%s\n' "$USB_SERIALS_RAW" | grep -c . || true)"
  case "$USB_SERIAL_COUNT" in
    0)
      echo "ERROR: no USB-attached adb device found. Connect the radio over USB (already" >&2
      echo "authorized) and retry, or set PIBENCH_USB_SERIAL explicitly." >&2
      exit 1
      ;;
    1)
      USB_SERIAL="$USB_SERIALS_RAW"
      echo "auto-detected USB serial: $USB_SERIAL" >&2
      ;;
    *)
      echo "ERROR: more than one USB-attached adb device found:" >&2
      printf '%s\n' "$USB_SERIALS_RAW" >&2
      echo "Set PIBENCH_USB_SERIAL to the one you want." >&2
      exit 1
      ;;
  esac
fi

echo "== launching scrcpy over USB (via the Pi's real adb server) ==" >&2
exec scrcpy -s "$USB_SERIAL" --force-adb-forward --tunnel-port="$SCRCPY_DATA_PORT" "$@"
