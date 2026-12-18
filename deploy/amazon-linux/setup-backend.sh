#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/navaneethgowdag/vesh.git}"
APP_DIR="/opt/vesh"

echo "=== [1/6] Installing Python 3.11, Nginx, Git, and image libs (Amazon Linux 2023) ==="
sudo dnf update -y
sudo dnf install -y git nginx python3.11 python3.11-pip mesa-libGL glib2

echo "=== [2/6] Ensuring 4G swap (required for PyTorch on 1GB RAM instances) ==="
if [ ! -f /swapfile ]; then
  sudo dd if=/dev/zero of=/swapfile bs=128M count=32 status=none
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "=== [3/6] Cloning/updating repository ==="
if [ ! -d "$APP_DIR/.git" ]; then
  sudo mkdir -p "$APP_DIR"
  sudo chown -R "$USER:$USER" "$APP_DIR"
  git clone --branch main "$REPO_URL" "$APP_DIR"
else
  git -C "$APP_DIR" fetch origin
  git -C "$APP_DIR" switch main
  git -C "$APP_DIR" merge --ff-only origin/main
fi

echo "=== [4/6] Creating Python 3.11 venv & installing dependencies ==="
cd "$APP_DIR/backend"
if [ ! -d venv ]; then
  python3.11 -m venv venv
fi
./venv/bin/pip install --upgrade pip
./venv/bin/pip install --no-cache-dir -r requirements.txt

echo "=== [5/6] Installing systemd services (API + RQ worker) ==="
sudo cp "$APP_DIR/deploy/amazon-linux/tailorbird-backend.service" /etc/systemd/system/tailorbird-backend.service
sudo cp "$APP_DIR/deploy/amazon-linux/tailorbird-worker.service" /etc/systemd/system/tailorbird-worker.service
echo "d /var/cache/tailorbird-handoff 0700 ec2-user ec2-user 30m" | sudo tee /etc/tmpfiles.d/tailorbird-handoff.conf >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable tailorbird-backend tailorbird-worker
if [ -f "$APP_DIR/backend/.env" ]; then
  sudo systemctl restart tailorbird-backend tailorbird-worker
else
  echo "WARNING: $APP_DIR/backend/.env not found. Copy your .env then run: sudo systemctl restart tailorbird-backend tailorbird-worker"
fi

echo "=== [6/6] Configuring Nginx reverse proxy ==="
sudo cp "$APP_DIR/deploy/amazon-linux/nginx-backend.conf" /etc/nginx/conf.d/tailorbird-backend.conf
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

echo "Backend deployed! Health check: curl -i https://api.tailorbird.tech/health"
