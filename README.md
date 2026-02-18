# con/serve lab-in-a-box

Local development stack for Center for Open Neuroscience self-hosted infrastructure,
using `podman-compose` (or `docker compose`).

## Services

| Service | Description | Internal port |
|---------|-------------|---------------|
| **Forgejo-aneksajo** | Git hosting with git-annex support | :3000 (behind go-away) |
| **go-away** | Bot/scraper protection reverse proxy | :8080 |
| **HedgeDoc** | Collaborative markdown editor | :8081 (mapped from :3000) |

## Architecture

```
Browser
  │
  ├─ :8080 ──→ go-away ──→ forgejo (:3000 internal)
  │              (bot protection, PoW challenges)
  │
  └─ :8081 ──→ hedgedoc (:3000 internal)
```

All three services share a `conserve-net` bridge network and communicate by container name.

## Mode 1: Host-direct (simple)

Run the stack directly on the host with podman or docker.

```bash
cd projects/liab-conserve

# Start all services
podman-compose up -d

# Wait for everything to be healthy
podman-compose ps

# Provision CON user accounts
./scripts/provision-users.sh

# Access services
#   Forgejo: http://localhost:8080  (may show go-away PoW challenge)
#   HedgeDoc: http://localhost:8081

# Stop
podman-compose down

# Stop and remove all data
podman-compose down -v
```

## Mode 2: DevContainer + Vagrant (secure, multi-OS)

For use with Claude Code or other AI-assisted development. Claude Code runs
in an unprivileged container; the service stack runs in Vagrant/libvirt VMs
on the host. The only bridge is SSH.

```
┌────────────────────────────────────────────────────────┐
│                     HOST MACHINE                        │
│                                                         │
│  ┌──────────────────────┐   ┌────────────────────────┐  │
│  │ Claude Code           │   │ Vagrant VMs (libvirt)  │  │
│  │ DevContainer          │   │                        │  │
│  │ (unprivileged)        │   │ ┌──────────────────┐   │  │
│  │                       │SSH│ │ debian-bookworm   │   │  │
│  │ - code editing        │──┼─│ :2222→:22         │   │  │
│  │ - ssh client          │   │ │ podman-compose    │   │  │
│  │ - pyinfra             │   │ └──────────────────┘   │  │
│  │                       │   │ ┌──────────────────┐   │  │
│  │                       │SSH│ │ ubuntu-noble      │   │  │
│  │                       │──┼─│ :2223→:22         │   │  │
│  └──────────────────────┘   │ └──────────────────┘   │  │
│                              │ ┌──────────────────┐   │  │
│                              │ │ rocky9            │   │  │
│                              │ │ :2224→:22         │   │  │
│                              │ └──────────────────┘   │  │
│                              └────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

### Available VMs

| Machine | Box | SSH port | go-away | HedgeDoc |
|---------|-----|----------|---------|----------|
| debian-bookworm | generic/debian12 | 2222 | :18080 | :18081 |
| ubuntu-noble | cloud-image/ubuntu-24.04 | 2223 | :28080 | :28081 |
| rocky9 | generic/rocky9 | 2224 | :38080 | :38081 |

### Host-side setup

```bash
cd projects/liab-conserve

# Start a VM (all are autostart: false)
vagrant up debian-bookworm

# Generate SSH config for DevContainer access
./scripts/vagrant-setup.sh

# Direct SSH from host also works
vagrant ssh debian-bookworm
```

### Container-side usage (Claude Code)

```bash
# Test connectivity
ssh -F .vagrant/ssh-config debian-bookworm hostname

# Full deploy: sync files, start services, provision users
./scripts/provision-vm.sh debian-bookworm

# Or deploy manually with pyinfra
pyinfra --ssh-config .vagrant/ssh-config debian-bookworm deploy.py

# Access services
curl http://host.containers.internal:18080  # Forgejo via go-away
curl http://host.containers.internal:18081  # HedgeDoc
```

### Teardown

```bash
# From host
vagrant destroy -f debian-bookworm   # remove one VM
vagrant destroy -f                    # remove all VMs
```

## Configuration

All config files are in `config/` and mounted read-only into containers.

| File | Purpose |
|------|---------|
| `config/forgejo/app.ini` | Forgejo server settings (SQLite, no SSH, registration disabled) |
| `config/go-away/policy.yml` | Bot protection rules (AI scrapers blocked, PoW for suspicious traffic) |
| `config/hedgedoc/config.json` | HedgeDoc settings (SQLite, local image uploads) |
| `config/con-users.tsv` | CON member accounts to provision |

The config files ship with dev-only secrets suitable for local testing.
For production, regenerate `SECRET_KEY`/`INTERNAL_TOKEN` in `app.ini` and
`sessionSecret` in `config.json`.

## User provisioning

`scripts/provision-users.sh` reads `config/con-users.tsv` and creates Forgejo accounts.

- Generates random initial passwords with `--must-change-password=true`
- `yarikoptic` is created as admin
- Skips users that already exist
- Emeriti are commented out in the TSV; uncomment to provision

## Hosts file (optional)

For domain-based access matching production, add to `/etc/hosts`:

```
127.0.0.1  forgejo.conserve.local hedgedoc.conserve.local
```

## Relation to liab-deployments

This compose setup reproduces the service patterns from
[liab-deployments](https://hub.psychoinformatics.de/lab-in-a-box/liab-deployments),
which uses pyinfra to deploy the same stack on bare Debian servers with rootless Podman
and systemd user units. See `../liab-deployments.CLAUDE.md` for the frozen frontier
reference.

## Security properties (Vagrant mode)

- **Container isolation**: Claude Code runs in unprivileged podman — no capabilities, no device access
- **SSH-only bridge**: Only connection to VMs is SSH with Vagrant-generated keys
- **VM ephemerality**: `vagrant destroy` resets to clean state
- **No host access**: Container cannot reach host filesystem beyond mounted project dir
- **No container management**: No podman socket, can't affect other host containers
