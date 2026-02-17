# con/serve lab-in-a-box

## Purpose

This directory contains a **local development and testing environment** for
con/serve (Center for Open Neuroscience self-hosted infrastructure):

- **Forgejo-aneksajo** — git hosting with git-annex support (behind go-away proxy)
- **go-away** — bot/scraper protection reverse proxy with PoW challenges
- **HedgeDoc** — collaborative markdown editor

The service stack is defined as a `podman-compose.yml` and deployed into
Vagrant VMs for testing. This allows testing the same deployment patterns
used in production (via [liab-deployments](https://hub.psychoinformatics.de/lab-in-a-box/liab-deployments))
without touching production infrastructure.

## Architecture

Claude Code runs in an unprivileged DevContainer. VMs run on the host via
Vagrant/libvirt. The only bridge is SSH.

```
DevContainer (you are here)          Host VMs (Vagrant/libvirt)
┌─────────────────────┐              ┌──────────────────┐
│ - edit code          │     SSH      │ debian-bookworm  │
│ - ssh client         │─────────────│ podman-compose   │
│ - pyinfra            │              │ Forgejo+go-away  │
│ - project dir        │              │ HedgeDoc         │
└─────────────────────┘              └──────────────────┘
```

## What you CAN do

- Edit all project files (Vagrantfile, compose, configs, deploy scripts)
- SSH into running VMs: `ssh -F .vagrant/ssh-config <machine-name>`
- Provision VMs with pyinfra: `pyinfra --ssh-config .vagrant/ssh-config <machine> deploy.py`
- Run the convenience wrapper: `./scripts/provision-vm.sh <machine>`
- Access services via `host.containers.internal:<port>`

## What you CANNOT do

- Run `vagrant up/halt/destroy` (no libvirtd in this container)
- Run `podman` or `podman-compose` locally (no nesting support)
- Start or stop VMs — ask the user to do this from the host

## Connecting to VMs

VMs are accessed via SSH through `.vagrant/ssh-config` (generated on host):

| VM | SSH command | go-away | HedgeDoc |
|----|-------------|---------|----------|
| debian-bookworm | `ssh -F .vagrant/ssh-config debian-bookworm` | host.containers.internal:18080 | host.containers.internal:18081 |
| ubuntu-noble | `ssh -F .vagrant/ssh-config ubuntu-noble` | host.containers.internal:28080 | host.containers.internal:28081 |
| rocky9 | `ssh -F .vagrant/ssh-config rocky9` | host.containers.internal:38080 | host.containers.internal:38081 |

If `.vagrant/ssh-config` does not exist, ask the user to run on the host:
```bash
cd projects/liab-conserve
vagrant up <vm-name>
./scripts/vagrant-ssh-config.sh
```

## Key references

- `podman-compose.yml` — the service stack definition
- `config/` — service configuration files
- `deploy.py` — pyinfra provisioning script
- `scripts/provision-users.sh` — creates Forgejo user accounts
- `SSH-BRIDGE-PLAN.md` — full architecture plan and rationale
- `PODMAN-NESTED.md` — why podman-compose can't run inside this container
- `VAGRANT-NESTED.md` — why vagrant can't run inside this container
- `NESTED-ALTERNATIVES.md` — evaluated alternatives
- Production go-away policy: https://hub.datalad.org/hub/go-away/src/branch/main/forgejo.yml
