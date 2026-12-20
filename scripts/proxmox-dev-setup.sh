#!/usr/bin/env bash
# Set up a GumaNext development/testing server on a fresh Ubuntu 24.04 VM (e.g. on Proxmox).
# Run inside the VM:   curl -fsSL <raw url of this file> | bash      or      bash scripts/proxmox-dev-setup.sh
# Re-running is safe: it pulls the latest code and rebuilds, keeping .env and the data volumes.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/samgamoza/gumanext.git}"
APP_DIR="${APP_DIR:-$HOME/gumanext}"
BRANCH="${BRANCH:-main}"

# 1. Docker Engine + Compose plugin (official convenience script)
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y && sudo apt-get install -y curl git ca-certificates
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi
DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"   # group change applies after re-login

# 2. Code
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch origin && git -C "$APP_DIR" checkout "$BRANCH" && git -C "$APP_DIR" pull --ff-only
else
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi
cd "$APP_DIR"

# 3. .env (first run only): browse-by address = this VM's LAN IP, standard ports, random secrets
if [ ! -f .env ]; then
  HOST_IP="${GN_HOST:-$(hostname -I | awk '{print $1}')}"
  ADMIN_PASSWORD="Gw-$(openssl rand -hex 6)!"
  cat > .env <<EOF
COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml
GN_HOST=${HOST_IP}
GN_PORTAL_PORT=3000
GN_API_PORT=8000
GN_SITES_PORT=8080
GN_MAILPIT_PORT=8025
GN_POSTGRES_PORT=127.0.0.1:5432
GN_REDIS_PORT=127.0.0.1:6379
POSTGRES_PASSWORD=$(openssl rand -hex 16)
JWT_SECRET_KEY=$(openssl rand -hex 48)
FIRST_ADMIN_EMAIL=admin@gumanext.dev
FIRST_ADMIN_PASSWORD=${ADMIN_PASSWORD}
AI_ENABLED=false
EOF
  chmod 600 .env
  echo ">> Created .env. Admin login: admin@gumanext.dev / ${ADMIN_PASSWORD}  (also stored in $APP_DIR/.env)"
fi

# 4. Build and start (detached). docker-compose.server.yml restarts services after a VM reboot.
$DOCKER compose up -d --build

HOST_IP="$(grep '^GN_HOST=' .env | cut -d= -f2)"
cat <<EOF

GumaNext is starting (the first build takes several minutes). From any machine on your network:
  Portal    http://${HOST_IP}:3000
  API docs  http://${HOST_IP}:8000/docs
  Sites     http://${HOST_IP}:8080/<subdomain>/
  Mailpit   http://${HOST_IP}:8025   (every email the app sends lands here)
Status: cd $APP_DIR && docker compose ps     Logs: docker compose logs -f api worker
EOF
