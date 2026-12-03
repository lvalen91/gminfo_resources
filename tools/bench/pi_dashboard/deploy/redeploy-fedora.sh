#!/usr/bin/env bash
# redeploy-fedora.sh — turnkey pibench rebuild on a fresh Fedora (aarch64) install.
#
# Fedora counterpart of redeploy-debian.sh. Handles dnf vs rpm-ostree, SELinux and
# firewalld. Rebuilds the GM Info bench from this repo: deps, the /opt/pibench layout,
# both venvs, the 4 systemd units, nginx, can0-setup and the digest-pinned profile.
#
# USAGE (run on the fresh Fedora Pi, as root):
#     sudo REPO_SRC=/path/to/gminfo_resources ./redeploy-fedora.sh        # from a local copy
#     sudo REPO_URL=https://github.com/lvalen91/gminfo_resources.git ./redeploy-fedora.sh
#   Optional env:
#     BENCH_USER=bench    SKIP_PKG=1   (skip package install; needed as step 2 on rpm-ostree)
#
# On Fedora IoT/Silverblue (rpm-ostree): package layering needs a reboot. The script installs
# the layer, then stops and tells you to reboot and re-run with SKIP_PKG=1. Idempotent.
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
id "$BENCH_USER" >/dev/null 2>&1 || die "user '$BENCH_USER' does not exist; create it first (useradd -m $BENCH_USER)"

PKGS="git rsync ca-certificates python3 python3-pip python3-devel gcc make \
can-utils ser2net nginx dfu-util libusb1 libusb1-devel android-tools scrcpy \
wireshark-cli policycoreutils-python-utils"

# ---------------------------------------------------------------- 1. packages
if [ "${SKIP_PKG:-0}" != 1 ]; then
  if [ -d /run/ostree-booted ] && command -v rpm-ostree >/dev/null; then
    say "rpm-ostree system detected — layering packages (a reboot is required)"
    rpm-ostree install --idempotent --allow-inactive $PKGS
    cat <<EOF

  rpm-ostree layered the packages into the NEXT boot. Now:
     sudo systemctl reboot
  then re-run this script with SKIP_PKG=1 to finish the deploy.
EOF
    exit 0
  else
    say "Installing dnf packages"
    dnf install -y $PKGS
  fi
fi
modprobe gs_usb 2>/dev/null || echo "note: gs_usb will load when the CANable is plugged in"

# ---------------------------------------------------------------- 2. source tree
if [ -n "$REPO_SRC" ]; then
  [ -d "$REPO_SRC/tools/bench/pi_dashboard" ] || die "REPO_SRC=$REPO_SRC is not a gminfo_resources checkout"
  SRC="$REPO_SRC"; say "Deploying from local checkout: $SRC"
else
  say "Cloning $REPO_URL -> $PREFIX/repo"
  rm -rf "$PREFIX/repo"; mkdir -p "$PREFIX"
  git clone --depth 1 "$REPO_URL" "$PREFIX/repo"; SRC="$PREFIX/repo"
fi
if [ "$SRC" != "$PREFIX/repo" ]; then
  mkdir -p "$PREFIX/repo"
  rsync -a --delete --exclude '.git' --exclude '*/venv' --exclude '*/.venv' "$SRC"/ "$PREFIX/repo"/
fi

# ---------------------------------------------------------------- 3. layout
say "Laying out $PREFIX"
install -d -o "$BENCH_USER" -g "$BENCH_USER" "$PREFIX" "$STATE" "$WWW" "$PREFIX/bin"
rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' --exclude '*/venv' --exclude '*/.venv' \
  "$SRC/tools"/ "$PREFIX/tools"/
chown -R "$BENCH_USER":"$BENCH_USER" "$PREFIX/tools"
rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' --exclude 'venv' \
  "$SRC/tools/bench/pi_dashboard"/ "$PREFIX/dashboard"/
chown -R "$BENCH_USER":"$BENCH_USER" "$PREFIX/dashboard"
rsync -a --delete "$SRC/tools/bench/pi_dashboard/static"/ "$WWW"/
chown -R "$BENCH_USER":"$BENCH_USER" "$WWW"
install -o root -g root -m 0755 "$SRC/tools/bench/pi_dashboard/deploy/can0-setup" "$PREFIX/bin/can0-setup"
install -o "$BENCH_USER" -g "$BENCH_USER" -m 0644 \
  "$SRC/tools/bench/pi_dashboard/deploy/harness-profile.json" "$STATE/harness-profile.json"

# ---------------------------------------------------------------- 4. venvs
say "Building venvs"
sudo -u "$BENCH_USER" python3 -m venv "$PREFIX/venv"
sudo -u "$BENCH_USER" "$PREFIX/venv/bin/pip" install --upgrade pip wheel
sudo -u "$BENCH_USER" "$PREFIX/venv/bin/pip" install -r "$SRC/tools/bench/bench_can/requirements.txt"
sudo -u "$BENCH_USER" python3 -m venv "$PREFIX/dashboard/venv"
sudo -u "$BENCH_USER" "$PREFIX/dashboard/venv/bin/pip" install --upgrade pip wheel
sudo -u "$BENCH_USER" "$PREFIX/dashboard/venv/bin/pip" install -r "$SRC/tools/bench/pi_dashboard/backend/requirements.txt"

# ---------------------------------------------------------------- 5. groups/udev
say "Permissions"
# Fedora has dialout; plugdev/netdev usually do not exist — add only groups that do.
for g in dialout wireshark; do getent group "$g" >/dev/null && usermod -aG "$g" "$BENCH_USER" || true; done
setcap cap_net_raw,cap_net_admin=eip "$(command -v dumpcap 2>/dev/null || echo /usr/bin/dumpcap)" 2>/dev/null || true
# CANable (1d50:606f) access for the bench user without root (Fedora uses uaccess/udev).
cat > /etc/udev/rules.d/70-canable.rules <<'RULE'
SUBSYSTEM=="usb", ATTR{idVendor}=="1d50", ATTR{idProduct}=="606f", MODE="0660", TAG+="uaccess"
RULE
udevadm control --reload 2>/dev/null || true

# ---------------------------------------------------------------- 6. SELinux
if command -v getenforce >/dev/null && [ "$(getenforce)" != Disabled ]; then
  say "SELinux ($(getenforce)): allow nginx->backend proxy and label /srv/www"
  setsebool -P httpd_can_network_connect 1 || true
  semanage fcontext -a -t httpd_sys_content_t "${WWW}(/.*)?" 2>/dev/null || true
  restorecon -R "$WWW" 2>/dev/null || chcon -R -t httpd_sys_content_t "$WWW" 2>/dev/null || true
fi

# ---------------------------------------------------------------- 7. ser2net (UART)
# *** MANUAL: set the real serial device below (ls -l /dev/serial/by-id/) — 115200 8N1. ***
if [ ! -f /etc/ser2net.yaml ] || ! grep -q 'pibench-vip-uart' /etc/ser2net.yaml 2>/dev/null; then
  say "Writing ser2net template (EDIT THE DEVICE PATH)"
  cat > /etc/ser2net.yaml <<'YAML'
%YAML 1.1
---
connection: &pibench-vip-uart
  accepter: tcp,127.0.0.1,5005
  connector: serialdev,/dev/serial/by-id/CHANGE-ME,115200n81,local
YAML
fi

# ---------------------------------------------------------------- 8. nginx (Fedora conf.d)
say "nginx"
install -m 0644 "$SRC/tools/bench/pi_dashboard/deploy/nginx-dashboard.conf" /etc/nginx/conf.d/pibench-dashboard.conf
# Fedora's stock nginx.conf has its own `listen 80 default_server;` — drop default_server there
# so ours (in conf.d) is the sole default. No-op if already stripped.
sed -i -E 's/(listen[[:space:]]+(\[::\]:)?80)[[:space:]]+default_server;/\1;/' /etc/nginx/nginx.conf || true
nginx -t

# ---------------------------------------------------------------- 9. firewalld
if systemctl is-active --quiet firewalld; then
  say "firewalld: open http"
  firewall-cmd --permanent --add-service=http >/dev/null || true
  firewall-cmd --reload >/dev/null || true
fi

# ---------------------------------------------------------------- 10. systemd
say "systemd units"
for u in pibench-can0.service pibench-can-keepalive.service pibench-dashboard.service pibench-adb-lan.service; do
  install -m 0644 "$SRC/tools/bench/pi_dashboard/deploy/$u" "/etc/systemd/system/$u"
done
systemctl daemon-reload
systemctl enable pibench-can0.service pibench-can-keepalive.service pibench-dashboard.service ser2net nginx
systemctl restart nginx ser2net || true

say "DONE. Review the MANUAL items below, then start the stack."
cat <<EOF

  MANUAL STEPS before the bench is usable:
   1. ser2net device: edit /etc/ser2net.yaml connector to the real VIP UART adapter
      (ls -l /dev/serial/by-id/), then: sudo systemctl restart ser2net
   2. Plug in the CANable; confirm: lsusb | grep 1d50:606f  and  ip link show can0
   3. Start (or reboot — all enabled): sudo systemctl start pibench-can0 pibench-can-keepalive pibench-dashboard
   4. Verify: systemd-analyze               (finishes, no stuck jobs)
              systemctl status pibench-can-keepalive   (Type=notify, NRestarts low)
              curl -sI http://localhost/    (nginx -> dashboard)
   5. If nginx 502s to the backend under SELinux enforcing, check: ausearch -m avc -ts recent
      (the httpd_can_network_connect bool is set above; add more as audit2allow suggests).

  NOT auto-started (by design): pibench-adb-lan (exposes adb to LAN; start from the dashboard).
  Networking: static ethernet via NetworkManager (nmcli) as on your reliable Fedora Pi.
EOF
