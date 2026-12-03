#!/usr/bin/env bash
# install-units.sh — install the pibench systemd units, substituting the bench username and the
# ELK bench_can scripts directory.
#
# The committed unit files carry __PIBENCH_USER__ and __PIBENCH_BENCH_CAN_DIR__ placeholders so
# neither the real account name nor the real home path ever lands in the repo. This script fills
# them in at install time and writes the units to /etc/systemd/system/.
#
#   __PIBENCH_USER__           -> the bench account (User=).
#   __PIBENCH_BENCH_CAN_DIR__  -> absolute tools/bench/bench_can of THIS checkout (where
#                                 can0_elk.py + can0_radio/can0_dev live). The elk coordinator
#                                 reads it from PIBENCH_BENCH_CAN_DIR because the scripts are not
#                                 under pibench's PYTHONPATH root on the Pi.
#
# USAGE (run as root on the Pi):
#     sudo ./install-units.sh                 # user = $SUDO_USER (the account that ran sudo)
#     sudo ./install-units.sh --user benchuser   # explicit
#     sudo PIBENCH_USER=benchuser ./install-units.sh
#     sudo ./install-units.sh --bench-can-dir /opt/pibench/tools/bench/bench_can   # explicit path
#
# The bench_can dir defaults to <this checkout>/tools/bench/bench_can (resolved absolute); pass
# --bench-can-dir / PIBENCH_BENCH_CAN_DIR to point at a deployed copy (e.g. under /opt/pibench).
#
# Idempotent. It does not enable/start the units; do that after the layout is in place:
#     sudo systemctl daemon-reload
#     sudo systemctl enable --now pibench-core.service pibench-web.service
set -euo pipefail

BENCH_USER="${PIBENCH_USER:-}"
BENCH_CAN_DIR="${PIBENCH_BENCH_CAN_DIR:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --user) BENCH_USER="${2:?--user needs a name}"; shift 2 ;;
    --user=*) BENCH_USER="${1#*=}"; shift ;;
    --bench-can-dir) BENCH_CAN_DIR="${2:?--bench-can-dir needs a path}"; shift 2 ;;
    --bench-can-dir=*) BENCH_CAN_DIR="${1#*=}"; shift ;;
    -h|--help) grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
# Default to the account that invoked sudo (not root).
BENCH_USER="${BENCH_USER:-${SUDO_USER:-}}"

[ "$(id -u)" = 0 ] || { echo "ERROR: run as root (sudo)" >&2; exit 1; }
[ -n "$BENCH_USER" ] || { echo "ERROR: no username — pass --user NAME (could not infer from \$SUDO_USER)" >&2; exit 1; }
id "$BENCH_USER" >/dev/null 2>&1 || { echo "ERROR: user '$BENCH_USER' does not exist" >&2; exit 1; }

SRC="$(cd "$(dirname "$0")" && pwd)"
# Default the bench_can dir to this checkout's tools/bench/bench_can (SRC is pibench/deploy, so
# up two levels is the repo root). Resolve to an absolute path and verify can0_elk.py is there.
if [ -z "$BENCH_CAN_DIR" ]; then
  BENCH_CAN_DIR="$(cd "$SRC/../../tools/bench/bench_can" 2>/dev/null && pwd || true)"
fi
[ -n "$BENCH_CAN_DIR" ] || { echo "ERROR: could not locate tools/bench/bench_can — pass --bench-can-dir PATH" >&2; exit 1; }
BENCH_CAN_DIR="$(cd "$BENCH_CAN_DIR" 2>/dev/null && pwd || true)"
[ -f "$BENCH_CAN_DIR/can0_elk.py" ] || { echo "ERROR: $BENCH_CAN_DIR/can0_elk.py not found (wrong --bench-can-dir?)" >&2; exit 1; }
# A path with '/' or '&' must be escaped for the sed replacement; use '|' as the delimiter.
esc_dir="${BENCH_CAN_DIR//&/\\&}"

DEST=/etc/systemd/system
for u in pibench-core.service pibench-web.service pibench-dashboard.service; do
  [ -f "$SRC/$u" ] || { echo "ERROR: $SRC/$u not found" >&2; exit 1; }
  sed -e "s/__PIBENCH_USER__/${BENCH_USER}/g" \
      -e "s|__PIBENCH_BENCH_CAN_DIR__|${esc_dir}|g" "$SRC/$u" > "$DEST/$u"
  grep -q '__PIBENCH_USER__\|__PIBENCH_BENCH_CAN_DIR__' "$DEST/$u" && { echo "ERROR: placeholder left unsubstituted in $u" >&2; exit 1; }
  echo "installed $DEST/$u (User=$BENCH_USER)"
done
echo "  PIBENCH_BENCH_CAN_DIR=$BENCH_CAN_DIR (elk subprocess scripts)"

echo
echo "Done. Now:"
echo "  sudo systemctl daemon-reload"
echo "  sudo systemctl enable --now pibench-core.service pibench-web.service"
echo "  sudo systemctl enable --now pibench-dashboard.service   # optional: browser UI on 127.0.0.1:8090"
