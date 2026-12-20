# Staging server

One Ubuntu VM that runs the whole stack the way production will: built images, PostgreSQL, HTTPS, and a real
public address that PayMongo, an SMS gateway and a dialer can call back. It exists to answer the questions the
test suite cannot: do the migrations run on PostgreSQL, does a real text arrive, does a real test payment
upgrade a plan.

It is not production. It is seeded with fictional demo businesses, it tells search engines not to index it, and
by default it cannot email, text or charge anyone.

For a LAN-only development box see `PROXMOX_DEV_SERVER.md`; for production see `DEPLOYMENT_GUIDE.md`.

## 1. What you need

| | |
|---|---|
| A VM | Ubuntu Server 24.04, 4 CPU, 8 GB RAM, 60 GB disk, with a **public IP** |
| Open ports | 22 (SSH), 80 and 443 (web). Nothing else. |
| A name | Either a domain you control, or none (see below) |
| Access to the code | The repository is cloned over HTTPS; if it is private, clone it yourself first (step 2) |

**The name.** The server answers on three names: `NAME`, `api.NAME` and `sites.NAME`.

* With your own domain: create three DNS `A` records pointing at the VM, for example `staging.example.com`,
  `api.staging.example.com` and `sites.staging.example.com` (or one wildcard `*.staging` plus `staging`).
* Without one: do nothing. The setup script uses `<the-vm's-ip>.sslip.io`, a free public DNS service that
  resolves that name, and every name under it, to the IP. Good enough for staging; never for production.

The product's real domain is not decided yet, and staging does not depend on it.

## 2. Install

SSH into the VM and run:

```bash
git clone https://github.com/samgamoza/GumaNext.git ~/gumanext      # private repo: use a token or deploy key
cd ~/gumanext
STAGING_DOMAIN=staging.example.com bash scripts/staging-setup.sh     # or omit STAGING_DOMAIN for sslip.io
```

The script installs Docker, writes `.env` (random database password, signing key and staff password; every
integration switched off), builds the images and starts the stack. The first build takes several minutes.

| | Address |
|---|---|
| Portal: landing page, claim flow, owner portal, staff console | `https://NAME` |
| API and its docs | `https://api.NAME/docs` |
| Generated sites | `https://sites.NAME/<subdomain>/` |
| Mailpit: every email the app sends | `ssh -L 8025:localhost:8025 <vm>`, then `http://localhost:8025` |

The staff login is `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` in `~/gumanext/.env`. Change the password
after the first sign-in.

## 3. Check it

```bash
bash scripts/staging-check.sh                  # containers, migrations, the three addresses, nothing extra exposed
bash scripts/staging-check.sh --migrations     # plus: newest migrations roll back and reapply on PostgreSQL
bash scripts/staging-check.sh --smoke          # plus: create a business, publish its site, archive it
```

`--migrations` works in a scratch database that it creates and drops; the staging data is not touched. Run it
once on a fresh server: it is the first time migrations 0017 to 0022 meet PostgreSQL.

## 4. What to test here, in order

Each step turns on one real integration. Edit `~/gumanext/.env`, then `docker compose up -d` to apply.

1. **The claim flow on a real phone.** The demo businesses are private drafts. In the staff console open
   Websites and note a draft's address. On a phone, open `https://NAME`, type that address into "Find my
   website" and claim it. Choose "email me a link" and read the email in Mailpit, or choose the text code and
   read it in `docker compose logs api` (SMS is in console mode). To test the private link an owner would
   receive, send an email campaign from the staff console and open the link from Mailpit.
2. **Real SMS.** Set `SMS_BACKEND=http`, `SMS_GATEWAY_URL`, `SMS_GATEWAY_TOKEN` and `SMS_SENDER_ID`. Claim a
   draft with your own mobile number and confirm the code arrives. Then point the gateway's inbound webhook at
   `https://api.NAME/api/v1/public/outreach/sms/inbound` with header `X-Sms-Gateway-Token: <SMS_INBOUND_TOKEN>`,
   reply `STOP` from that phone, and confirm the number appears under Do-not-contact.
3. **A test payment.** Set `PAYMENT_PROVIDER=paymongo` and `PAYMONGO_SECRET_KEY` to a **test** key
   (`sk_test_...`). In the PayMongo dashboard register the webhook
   `https://api.NAME/api/v1/public/payments/paymongo/webhook` for `checkout_session.payment.paid`, and put its
   signing secret in `PAYMONGO_WEBHOOK_SECRET`. Sign in as a claimed owner, upgrade a plan, pay with a PayMongo
   test card, and confirm the plan changes.
4. **AI calls** (when a dialer is ready). Set `DIALER_PROVIDER` and its settings; the dialer reports results to
   `https://api.NAME/api/v1/public/dialer/outcomes` with `DIALER_INBOUND_TOKEN`.
5. **The outbound engine.** Only after the steps above, and only against contacts you own: set
   `OUTBOUND_ENGINE_ENABLED=true`. With real SMS switched on, the engine texts whoever is in the database.

## 5. Guard rails

* **Email cannot leave the server** until you set `SMTP_HOST` to a real mail server. Until then every message,
  including outreach, stops in Mailpit.
* **The demo businesses are fictional.** Do not import a real business list into staging while real SMS or
  real email is switched on, unless you intend to contact those businesses.
* **PayMongo test keys only.** A live key (`sk_live_...`) on staging takes real money.
* **Only ports 80 and 443 are public.** PostgreSQL, Redis and Mailpit listen on the VM's loopback. Mailpit holds
  claim links and sign-in codes, which is why it is not on the internet.
* **`.env` holds every secret** and is readable only by the user who ran the script. It is never committed.

## 6. Day to day

All commands run in `~/gumanext` on the VM.

* **Deploy the latest `main`:** `bash scripts/staging-setup.sh` (pulls, rebuilds, keeps `.env` and data), then
  `bash scripts/staging-check.sh`.
* **Deploy a branch:** `BRANCH=my-branch bash scripts/staging-setup.sh`.
* **Logs:** `docker compose logs -f api worker edge`
* **Changed `STAGING_DOMAIN` or `BRAND_NAME`?** `docker compose up -d --build portal`: both are baked into the
  portal when it is built.
* **Back up before a risky change:** take a VM snapshot, or
  `docker compose exec -T postgres pg_dump -U gumazeus --format=custom gumazeus > backup.dump`.
* **Start over with empty data:** `docker compose down -v && docker compose up -d --build` (deletes the database).

## 7. Troubleshooting

* **Browser shows a certificate error.** DNS for one of the three names does not reach the VM yet, or port 80 is
  closed. `docker compose logs edge` shows the reason. Let's Encrypt limits repeated failures, so fix the cause
  before restarting several times.
* **`migrate` failed.** `docker compose logs migrate`. A migration that fails on PostgreSQL is exactly what
  staging is for: note the error, fix it on a branch, redeploy that branch.
* **No public IP (a VM on your LAN only).** Set `STAGING_TLS=internal` and point the three names at the VM in
  your router or hosts file. Browsers will warn about the certificate, and PayMongo, the SMS gateway and the
  dialer cannot call back, so steps 2 to 4 above cannot be completed.

## 8. How it is put together

`docker-compose.staging.yml` is an overlay on the development stack, switched on through `COMPOSE_FILE` in
`.env`. It sets `ENVIRONMENT=staging`, removes the source-code mounts and auto-reload, closes every published
port, passes all of `.env` to the API and worker, and adds Caddy (`infrastructure/caddy/Caddyfile.staging`) as
the single HTTPS front door. The container, database and Docker project names still say `gumazeus`: that is the
internal name and is unchanged.
