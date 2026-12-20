# Dev/test server on Proxmox

One Ubuntu VM runs the whole stack with Docker Compose (the same stack as local development), reachable from
any machine on your network. No domain, HTTPS or Kubernetes needed. For production see `DEPLOYMENT_GUIDE.md`.

## 1. Create the VM

1. Download the **Ubuntu Server 24.04 LTS** ISO and upload it to Proxmox (*local → ISO Images → Upload*).
2. *Create VM*:
   | Setting | Value |
   |---|---|
   | OS | the Ubuntu ISO |
   | System | Machine `q35`, check *Qemu Agent* |
   | Disk | 60 GB, VirtIO SCSI, check *Discard* if the storage is SSD/thin |
   | CPU | 4 cores, type `host` |
   | Memory | 8192 MB (16384 if you will turn on local AI) |
   | Network | bridge `vmbr0` (your LAN), model VirtIO |
3. Start it and install Ubuntu. Tick **Install OpenSSH server**; skip the optional snaps (Docker comes later).
4. In the VM: `sudo apt install -y qemu-guest-agent && sudo systemctl enable --now qemu-guest-agent`
5. Give the VM a **fixed IP** with a DHCP reservation in your router (or a static IP in netplan). The app's URLs
   are built from this address, so it must not change.

## 2. Install Gumazeus

SSH into the VM and run:

```bash
curl -fsSL https://raw.githubusercontent.com/samgamoza/gumazeus/main/scripts/proxmox-dev-setup.sh | bash
```

If the repository is private, `git clone` it first (with a GitHub token or deploy key), then run
`bash ~/gumazeus/scripts/proxmox-dev-setup.sh`.

The script installs Docker, clones the repo to `~/gumazeus`, writes `.env` (the VM's IP as `GZ_HOST`, random
database/JWT secrets and admin password), and starts the stack. It prints the admin login. The first build takes
several minutes; `docker compose ps` shows progress, and the `migrate` container exits once it has seeded.

Then, from your laptop:

| | URL |
|---|---|
| Portal | `http://<vm-ip>:3000` |
| API docs | `http://<vm-ip>:8000/docs` |
| Published sites | `http://<vm-ip>:8080/<subdomain>/` |
| Mailpit (all outgoing email) | `http://<vm-ip>:8025` |

Postgres and Redis listen only inside the VM. Use `docker compose exec postgres psql -U gumazeus` to reach the database.

## 3. Day to day

All commands run in `~/gumazeus` on the VM.

* **Deploy the latest `main`:** re-run `bash scripts/proxmox-dev-setup.sh` (it pulls and rebuilds, keeping `.env` and data).
  The API and worker mount `backend/app`, so a pull alone updates Python code; the API reloads it, and the worker
  needs `docker compose restart worker`.
* **Logs:** `docker compose logs -f api worker`
* **Reboots:** services restart automatically (`docker-compose.server.yml`, enabled through `COMPOSE_FILE` in `.env`).
* **Changed `GZ_HOST` or ports?** Run `docker compose up -d --build portal`, because the API URL is baked into the portal build.
* **Snapshots:** take a Proxmox snapshot before risky changes, since it is the quickest rollback.
* **Start over with empty data:** `docker compose down -v && docker compose up -d --build` (deletes the database).

## 4. Optional: local AI

Set `AI_ENABLED=true` in `.env`, then run `docker compose --profile ai up -d`. Ollama runs a small CPU model (`qwen2.5:1.5b`),
which is slow but works without a GPU. Give the VM 16 GB of RAM. To use a GPU, pass it through to the VM in Proxmox and
install the NVIDIA container toolkit.

## 5. Later: letting people outside your network in

Keep the VM private for now. When you need outside testers, the easiest options are Tailscale (invite-only, no
domain needed) or Cloudflare Tunnel (public HTTPS on your own domain, without opening router ports).
