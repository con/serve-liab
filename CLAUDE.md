# con/serve lab-in-a-box — Claude Code instructions

## Purpose

This directory contains a local development/testing environment for
con/serve (Center for Open Neuroscience self-hosted infrastructure):

- **Forgejo-aneksajo** — git hosting with git-annex support (behind go-away proxy)
- **go-away** — bot/scraper protection reverse proxy with PoW challenges
- **HedgeDoc** — collaborative markdown editor

The service stack is defined in `podman-compose.yml` and deployed into
Vagrant VMs via SSH. This allows testing the same deployment patterns
used in production without touching production infrastructure.

## Architecture

Claude Code runs in an unprivileged DevContainer. VMs run on the host
via Vagrant/libvirt. The only bridge is SSH.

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
- Re-sync project files: `rsync -a --exclude=.vagrant/ --exclude=.git/ ./ <machine>:/vagrant/` (via SSH)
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
./scripts/vagrant-setup.sh
```

## Re-sync workflow

After editing files locally, re-deploy to a running VM:
```bash
# Quick: just re-sync files and restart services
ssh -F .vagrant/ssh-config debian-bookworm 'cd /vagrant && sudo podman-compose down && sudo podman-compose up -d'

# Full: re-sync + provision users
./scripts/provision-vm.sh debian-bookworm
```

## Key files

- `podman-compose.yml` — the service stack definition
- `config/` — service configuration files (mounted read-only into containers)
- `deploy.py` — pyinfra provisioning script
- `scripts/provision-users.sh` — creates Forgejo user accounts
- `scripts/vagrant-setup.sh` — host-side: generates `.vagrant/ssh-config`
- `scripts/provision-vm.sh` — container-side: convenience deploy wrapper
- `SSH-BRIDGE-PLAN.md` — full architecture plan and rationale
- `PODMAN-NESTED.md` — why podman-compose can't run inside this container
- `VAGRANT-NESTED.md` — why vagrant can't run inside this container
