# con/serve lab-in-a-box

Local development stack for Center for Open Neuroscience self-hosted infrastructure,
using `podman-compose` (or `docker compose`).

## Services

| Service | Description | Local URL |
|---------|-------------|-----------|
| **Forgejo-aneksajo** | Git hosting with git-annex support | http://localhost:8080 (via go-away) |
| **go-away** | Bot/scraper protection reverse proxy | fronts Forgejo |
| **HedgeDoc** | Collaborative markdown editor | http://localhost:8081 |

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

## Quick start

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
