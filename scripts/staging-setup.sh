#!/usr/bin/env bash
# Set up (or update) a GumaNext staging server on a fresh Ubuntu 24.04 VM. See docs/STAGING_SERVER.md.
#
#   STAGING_DOMAIN=staging.example.com bash scripts/staging-setup.sh
#
# STAGING_DOMAIN, api.STAGING_DOMAIN and sites.STAGING_DOMAIN must resolve to this server, with ports 80 and
# 443 open, so certificates can be issued. Without a domain of your own, leave STAGING_DOMAIN unset: the
# script uses <this-server's-public-ip>.sslip.io, a public DNS service that answers with that IP for the
# name and everything under it.
#
# Re-running is safe: it pulls the latest code and rebuilds, keeping .env and all data.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/samgamoza/GumaNext.git}"
APP_DIR="${APP_DIR:-$HOME/gumanext}"
BRANCH="${BRANCH:-main}"

# 1. Docker Engine + Compose plugin (official convenience script)
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y && sudo apt-get install -y curl git ca-certificates openssl
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi
DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"   # group change applies after re-login

# The staging overlay uses !reset / !override, which older Compose versions reject with a confusing error.
COMPOSE_VERSION="$($DOCKER compose version --short | sed 's/^v//')"
if [ "$(printf '%s\n' "2.24.4" "$COMPOSE_VERSION" | sort -V | head -n1)" != "2.24.4" ]; then
  echo "Docker Compose $COMPOSE_VERSION is too old; 2.24.4 or newer is needed. Update Docker and re-run." >&2
  exit 1
fi

# 2. Code
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch origin && git -C "$APP_DIR" checkout "$BRANCH" && git -C "$APP_DIR" pull --ff-only
else
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi
cd "$APP_DIR"

# 3. .env (first run only): the public name, random secrets, and every integration switched off.
if [ ! -f .env ]; then
  if [ -z "${STAGING_DOMAIN:-}" ]; then
    PUBLIC_IP="$(curl -fsS --max-time 10 https://api.ipify.org || true)"
    if [ -z "$PUBLIC_IP" ]; then
      echo "Could not find this server's public IP. Set STAGING_DOMAIN yourself and re-run." >&2
      exit 1
    fi
    STAGING_DOMAIN="${PUBLIC_IP//./-}.sslip.io"
    echo ">> No STAGING_DOMAIN given; using ${STAGING_DOMAIN}"
  fi
  ADMIN_EMAIL="${FIRST_ADMIN_EMAIL:-admin@${STAGING_DOMAIN}}"
  ADMIN_PASSWORD="Gn-$(openssl rand -hex 9)!"
  cat > .env <<EOF
# GumaNext staging. Written once by scripts/staging-setup.sh; edit freely, then run: docker compose up -d
COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml:docker-compose.staging.yml

# --- Where this server answers ---------------------------------------------------------------
STAGING_DOMAIN=${STAGING_DOMAIN}
# Empty = real certificates from Let's Encrypt. "internal" = Caddy's own CA, for a LAN-only server.
STAGING_TLS=${STAGING_TLS:-}
ACME_EMAIL=${ACME_EMAIL:-}

# --- Secrets (random, generated on this server) ----------------------------------------------
POSTGRES_PASSWORD=$(openssl rand -hex 16)
JWT_SECRET_KEY=$(openssl rand -hex 48)
FIRST_ADMIN_EMAIL=${ADMIN_EMAIL}
FIRST_ADMIN_PASSWORD=${ADMIN_PASSWORD}

# --- Brand -----------------------------------------------------------------------------------
BRAND_NAME=GumaNext

# --- Email: everything lands in Mailpit (http://localhost:8025 through an SSH tunnel) ---------
# To send real email instead, uncomment and fill in. Outreach then reaches real inboxes.
#SMTP_HOST=
#SMTP_PORT=587
#SMTP_USE_TLS=true
#SMTP_USER=
#SMTP_PASSWORD=
#EMAIL_FROM=GumaNext <hello@${STAGING_DOMAIN}>

# --- SMS: "console" only logs the text. "http" sends through your gateway ---------------------
SMS_BACKEND=console
#SMS_GATEWAY_URL=
#SMS_GATEWAY_TOKEN=
#SMS_SENDER_ID=
# The gateway presents this as the X-Sms-Gateway-Token header when it forwards replies (STOP) to
#   https://api.${STAGING_DOMAIN}/api/v1/public/outreach/sms/inbound
SMS_INBOUND_TOKEN=$(openssl rand -hex 24)

# --- Payments: "manual" takes no money. "paymongo" with TEST keys (sk_test_...) only ----------
PAYMENT_PROVIDER=manual
#PAYMONGO_SECRET_KEY=
# Register this webhook in the PayMongo dashboard, then paste its signing secret (whsk_...):
#   https://api.${STAGING_DOMAIN}/api/v1/public/payments/paymongo/webhook
#PAYMONGO_WEBHOOK_SECRET=

# --- AI calls: none | vicidial | gumadial ------------------------------------------------------
DIALER_PROVIDER=none
# The dialer presents this when it reports a call to https://api.${STAGING_DOMAIN}/api/v1/public/dialer/outcomes
DIALER_INBOUND_TOKEN=$(openssl rand -hex 24)
#VICIDIAL_API_URL=
#VICIDIAL_USER=
#VICIDIAL_PASS=
#VICIDIAL_CAMPAIGN_ID=

# --- Automation: both off. Nothing is built or sent unattended until you turn these on ---------
AUTO_COMPILE_ENABLED=false
OUTBOUND_ENGINE_ENABLED=false
AI_ENABLED=false
EOF
  chmod 600 .env
  echo ">> Created $APP_DIR/.env (readable by you only). The staff login is in it: FIRST_ADMIN_EMAIL / FIRST_ADMIN_PASSWORD."
fi

# 4. Build and start (detached). Services come back by themselves after a reboot.
$DOCKER compose up -d --build

DOMAIN="$(grep '^STAGING_DOMAIN=' .env | cut -d= -f2)"
cat <<EOF

GumaNext staging is starting (the first build takes several minutes; certificates a minute more).
  Portal   https://${DOMAIN}
  API      https://api.${DOMAIN}/docs
  Sites    https://sites.${DOMAIN}/<subdomain>/
  Mailpit  ssh -L 8025:localhost:8025 <this server>, then http://localhost:8025

Check it:  cd $APP_DIR && bash scripts/staging-check.sh
Logs:      docker compose logs -f api worker edge
EOF
