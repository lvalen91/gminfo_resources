#!/usr/bin/env bash
# redeploy-debian.sh — turnkey pibench rebuild on a fresh Debian (arm64) install.
#
# Rebuilds the GM Info bench from this repo onto a clean Debian Pi: apt deps, the
# /opt/pibench layout, both venvs, the 4 systemd units, nginx, can0-setup and the
# digest-pinned harness profile. No cloud-init, no Raspberry Pi OS cruft.
#
# USAGE (run on the fresh Debian Pi, as root):
#     sudo REPO_SRC=/path/to/gminfo_resources ./redeploy-debian.sh       # from a local copy
#     sudo REPO_URL=git@github.com:lvalen91/gminfo_resources.git ./redeploy-debian.sh  # clone
#   Optional env:
#     BENCH_USER=bench            # the unprivileged user the services run as (default: bench)
#     SKIP_APT=1                 # skip apt install (deps already present)
#
# Idempotent: safe to re-run. It never starts the keepalive against a radio for you;
# it enables the boot units and leaves them to systemd.
set -euo pipefail

BENCH_USER="${BENCH_USER:-bench}"
REPO_URL="${REPO_URL:-https://github.com/lvalen91/gminfo_resources.git}"
REPO_SRC="${REPO_SRC:-}"
PREFIX=/opt/pibench
STATE=/var/lib/pibench
WWW=/srv/www

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run as root (sudo)"
id "$BENCH_USER" >/dev/null 2>&1 || die "user '$BENCH_USER' does not exist; create it first (adduser $BENCH_USER)"

# ---------------------------------------------------------------- 1. apt deps
if [ "${SKIP_APT:-0}" != 1 ]; then
  say "Installing apt dependencies"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y --no-install-recommends \
    git rsync ca-certificates \
    python3 python3-venv python3-pip python3-dev build-essential \
    can-utils ser2net nginx dfu-util \
    libusb-1.0-0 libusb-1.0-0-dev \
    android-tools-adb android-tools-fastboot scrcpy \
    tshark
fi
# gs_usb is a mainline kernel module; make sure it is loadable (CANable driver).
modprobe gs_usb 2>/dev/null || echo "note: gs_usb will load when the CANable is plugged in"

# ---------------------------------------------------------------- 2. source tree
if [ -n "$REPO_SRC" ]; then
  [ -d "$REPO_SRC/tools/bench/pi_dashboard" ] || die "REPO_SRC=$REPO_SRC is not a gminfo_resources checkout"
  SRC="$REPO_SRC"
  say "Deploying from local checkout: $SRC"
else
  say "Cloning $REPO_URL -> $PREFIX/repo"
  rm -rf "$PREFIX/repo"
  mkdir -p "$PREFIX"
  git clone --depth 1 "$REPO_URL" "$PREFIX/repo"
  SRC="$PREFIX/repo"
fi
# Always keep a full checkout at $PREFIX/repo (GMINFO_REPO_ROOT); mirror it if deploying from REPO_SRC.
if [ "$SRC" != "$PREFIX/repo" ]; then
  mkdir -p "$PREFIX/repo"
  rsync -a --delete --exclude '.git' --exclude '*/venv' --exclude '*/.venv' "$SRC"/ "$PREFIX/repo"/
fi

# ---------------------------------------------------------------- 3. layout
say "Laying out $PREFIX"
install -d -o "$BENCH_USER" -g "$BENCH_USER" "$PREFIX" "$STATE" "$WWW" "$PREFIX/bin"
# tools/ (bench + calibration_toolkit) — copy, venvs live outside these trees
rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' --exclude '*/venv' --exclude '*/.venv' \
  "$SRC/tools"/ "$PREFIX/tools"/
chown -R "$BENCH_USER":"$BENCH_USER" "$PREFIX/tools"
# dashboard (WorkingDirectory=/opt/pibench/dashboard; uvicorn runs backend.app:app)
rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' --exclude 'venv' \
  "$SRC/tools/bench/pi_dashboard"/ "$PREFIX/dashboard"/
chown -R "$BENCH_USER":"$BENCH_USER" "$PREFIX/dashboard"
# static UI -> /srv/www
rsync -a --delete "$SRC/tools/bench/pi_dashboard/static"/ "$WWW"/
chown -R "$BENCH_USER":"$BENCH_USER" "$WWW"
# can0-setup -> /opt/pibench/bin (root-owned: units call it via ExecStartPre=+ / ExecStopPost=+)
install -o root -g root -m 0755 "$SRC/tools/bench/pi_dashboard/deploy/can0-setup" "$PREFIX/bin/can0-setup"
# digest-pinned harness profile -> /var/lib/pibench
install -o "$BENCH_USER" -g "$BENCH_USER" -m 0644 \
  "$SRC/tools/bench/pi_dashboard/deploy/harness-profile.json" "$STATE/harness-profile.json"

# ---------------------------------------------------------------- 4. venvs
say "Building venvs"
# bench tools venv (/opt/pibench/venv): python-can, can-isotp, pyusb, libusb-package
sudo -u "$BENCH_USER" python3 -m venv "$PREFIX/venv"
sudo -u "$BENCH_USER" "$PREFIX/venv/bin/pip" install --upgrade pip wheel
sudo -u "$BENCH_USER" "$PREFIX/venv/bin/pip" install -r "$SRC/tools/bench/bench_can/requirements.txt"
# dashboard venv (/opt/pibench/dashboard/venv): fastapi, uvicorn, python-multipart, websockets
sudo -u "$BENCH_USER" python3 -m venv "$PREFIX/dashboard/venv"
sudo -u "$BENCH_USER" "$PREFIX/dashboard/venv/bin/pip" install --upgrade pip wheel
sudo -u "$BENCH_USER" "$PREFIX/dashboard/venv/bin/pip" install -r "$SRC/tools/bench/pi_dashboard/backend/requirements.txt"

# ---------------------------------------------------------------- 5. groups/udev
say "Permissions"
usermod -aG dialout,plugdev,netdev "$BENCH_USER" || true   # serial (ser2net), USB, net
# let the bench user capture on eth0 for the dashboard's dumpcap feature (optional)
getent group wireshark >/dev/null && usermod -aG wireshark "$BENCH_USER" || true
setcap cap_net_raw,cap_net_admin=eip "$(command -v dumpcap)" 2>/dev/null || true

# ---------------------------------------------------------------- 6. ser2net (UART bridge)
# The dashboard's uart.py is a ser2net TCP client. ser2net must expose the VIP UART adapter.
# *** MANUAL: set the real serial device below (ls -l /dev/serial/by-id/) — 115200 8N1. ***
if [ ! -f /etc/ser2net.yaml ] || ! grep -q 'pibench-vip-uart' /etc/ser2net.yaml 2>/dev/null; then
  say "Writing ser2net template (EDIT THE DEVICE PATH)"
  cat > /etc/ser2net.yaml <<'YAML'
%YAML 1.1
---
# pibench VIP UART bridge. EDIT connector: the real adapter, then: systemctl restart ser2net
connection: &pibench-vip-uart
  accepter: tcp,127.0.0.1,5005
  connector: serialdev,/dev/serial/by-id/CHANGE-ME,115200n81,local
YAML
fi

# ---------------------------------------------------------------- 7. nginx
say "nginx"
install -m 0644 "$SRC/tools/bench/pi_dashboard/deploy/nginx-dashboard.conf" /etc/nginx/sites-available/pibench-dashboard.conf
ln -sf /etc/nginx/sites-available/pibench-dashboard.conf /etc/nginx/sites-enabled/pibench-dashboard.conf
rm -f /etc/nginx/sites-enabled/default
nginx -t

# ---------------------------------------------------------------- 8. systemd units
say "systemd units"
for u in pibench-can0.service pibench-can-keepalive.service pibench-dashboard.service pibench-adb-lan.service; do
  install -m 0644 "$SRC/tools/bench/pi_dashboard/deploy/$u" "/etc/systemd/system/$u"
done
systemctl daemon-reload
# Boot services: can0 -> keepalive -> dashboard. adb-lan is on-demand (NOT enabled).
systemctl enable pibench-can0.service pibench-can-keepalive.service pibench-dashboard.service ser2net nginx
systemctl restart nginx ser2net || true

say "DONE. Review the MANUAL items below, then start the stack."
cat <<EOF

  MANUAL STEPS before the bench is usable:
   1. ser2net device: edit /etc/ser2net.yaml connector to the real VIP UART adapter
      (ls -l /dev/serial/by-id/), then: sudo systemctl restart ser2net
   2. Plug in the CANable; confirm: lsusb | grep 1d50:606f  and  ip link show can0
   3. Start the stack (or just reboot — all are enabled):
        sudo systemctl start pibench-can0 pibench-can-keepalive pibench-dashboard
   4. Verify clean boot: systemd-analyze  (should finish, no stuck jobs)
                         systemctl status pibench-can-keepalive  (Type=notify, NRestarts low)
                         curl -sI http://localhost/  (nginx -> dashboard)

  NOT auto-started (by design): pibench-adb-lan (exposes adb to LAN; start from the dashboard).
  Networking: configure static ethernet via /etc/network/interfaces or systemd-networkd as you
  do on your reliable Pi. No cloud-init is installed, so boot will not stall on it.
EOF
