#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/navaneethgowdag/vesh.git}"
APP_DIR="/opt/vesh"
BACKEND_URL="${BACKEND_URL:-https://api.tailorbird.tech}"

echo "=== [1/5] Installing Node.js 20, Nginx, and Git (Amazon Linux 2023) ==="
sudo dnf update -y
sudo dnf install -y git nginx nodejs20 npm

echo "=== [2/5] Ensuring 2G swap (for 1GB RAM instances) ==="
if [ ! -f /swapfile ]; then
  sudo dd if=/dev/zero of=/swapfile bs=128M count=16 status=none
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "=== [3/5] Cloning/updating repository ==="
if [ ! -d "$APP_DIR/.git" ]; then
  sudo mkdir -p "$APP_DIR"
  sudo chown -R "$USER:$USER" "$APP_DIR"
  git clone --branch main "$REPO_URL" "$APP_DIR"
else
  git -C "$APP_DIR" fetch origin
  git -C "$APP_DIR" switch main
  git -C "$APP_DIR" merge --ff-only origin/main
fi

echo "=== [4/5] Building frontend ==="
cat > "$APP_DIR/frontend/.env.production" <<EOF
VITE_API_BASE_URL=${BACKEND_URL}/api/v1
EOF
cd "$APP_DIR/frontend"
npm ci
npm run build

# Allow nginx to traverse /opt/vesh/frontend/dist
chmod o+x /opt/vesh /opt/vesh/frontend /opt/vesh/frontend/dist

echo "=== [5/5] Configuring Nginx ==="
sudo cp "$APP_DIR/deploy/amazon-linux/nginx-frontend.conf" /etc/nginx/conf.d/tailorbird-frontend.conf
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

echo "Frontend deployed! Visit https://tailorbird.tech"
