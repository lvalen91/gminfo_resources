#!/usr/bin/env bash
# install-units.sh — install the pibench systemd units, substituting the bench username.
#
# The committed unit files carry a __PIBENCH_USER__ placeholder so the real account name
# never lands in the repo. This script fills it in at install time and writes the units to
# /etc/systemd/system/.
#
# USAGE (run as root on the Pi):
#     sudo ./install-units.sh                 # user = $SUDO_USER (the account that ran sudo)
#     sudo ./install-units.sh --user benchuser   # explicit
#     sudo PIBENCH_USER=benchuser ./install-units.sh
#
# Idempotent. It does not enable/start the units; do that after the layout is in place:
#     sudo systemctl daemon-reload
#     sudo systemctl enable --now pibench-core.service pibench-web.service
set -euo pipefail

BENCH_USER="${PIBENCH_USER:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --user) BENCH_USER="${2:?--user needs a name}"; shift 2 ;;
    --user=*) BENCH_USER="${1#*=}"; shift ;;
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
DEST=/etc/systemd/system
for u in pibench-core.service pibench-web.service; do
  [ -f "$SRC/$u" ] || { echo "ERROR: $SRC/$u not found" >&2; exit 1; }
  sed "s/__PIBENCH_USER__/${BENCH_USER}/g" "$SRC/$u" > "$DEST/$u"
  grep -q '__PIBENCH_USER__' "$DEST/$u" && { echo "ERROR: placeholder left unsubstituted in $u" >&2; exit 1; }
  echo "installed $DEST/$u (User=$BENCH_USER)"
done

echo
echo "Done. Now:"
echo "  sudo systemctl daemon-reload"
echo "  sudo systemctl enable --now pibench-core.service pibench-web.service"
