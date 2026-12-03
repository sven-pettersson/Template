#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu/Debian server (Hetzner, GCP, AWS or any
# other provider). Safe to run again. Run as root:
#
#   curl -fsSLO https://raw.githubusercontent.com/<owner>/<repo>/main/deploy/server-setup.sh
#   sudo bash server-setup.sh "ssh-ed25519 AAAA... github-actions-deploy"
#
# Installs Docker Engine + compose plugin, creates the user "deploy" (member of
# the docker group) with the given public key, creates /opt/app, enables a
# firewall for 22/80/443 and automatic security updates.
set -euo pipefail

DEPLOY_USER=${DEPLOY_USER:-deploy}
APP_DIR=${APP_DIR:-/opt/app}
PUBLIC_KEY=${1:-}

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo bash $0 \"<public key>\")" >&2
  exit 1
fi
if [[ -z "$PUBLIC_KEY" ]]; then
  echo "Usage: $0 \"<ssh public key for the deploy user>\"" >&2
  exit 1
fi

. /etc/os-release
echo "==> Installing Docker on $PRETTY_NAME"
apt-get update -q
apt-get install -y -q ca-certificates curl gnupg ufw unattended-upgrades
install -m 0755 -d /etc/apt/keyrings
if [[ ! -f /etc/apt/keyrings/docker.asc ]]; then
  curl -fsSL "https://download.docker.com/linux/${ID}/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
fi
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/${ID} ${VERSION_CODENAME} stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -q
apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

echo "==> Creating user $DEPLOY_USER"
id "$DEPLOY_USER" &>/dev/null || useradd --create-home --shell /bin/bash "$DEPLOY_USER"
usermod -aG docker "$DEPLOY_USER"
install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "/home/$DEPLOY_USER/.ssh"
auth="/home/$DEPLOY_USER/.ssh/authorized_keys"
touch "$auth"
grep -qxF "$PUBLIC_KEY" "$auth" || echo "$PUBLIC_KEY" >> "$auth"
chown "$DEPLOY_USER:$DEPLOY_USER" "$auth"
chmod 600 "$auth"

echo "==> Creating $APP_DIR"
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$APP_DIR" "$APP_DIR/backups"

echo "==> Firewall: allow 22, 80, 443"
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "==> Automatic security updates"
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "==> Done. Next: put .env in $APP_DIR (see deploy/README.md)."
