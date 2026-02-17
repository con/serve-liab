# Plan: Secure SSH-bridge architecture for Claude Code + Vagrant VMs

## Context

We've been trying to run the con/serve service stack (Forgejo + go-away + HedgeDoc)
inside this DevContainer, but hit fundamental walls:

- **Rootless podman**: Kernel blocks `newuidmap` in nested user namespaces (see `PODMAN-NESTED.md`)
- **Root podman**: Forgejo refuses to run as root, HedgeDoc can't switch UIDs
- **Vagrant/libvirt**: `/dev/kvm` device node ownership can't be changed inside containers (see `VAGRANT-NESTED.md`)

The user wants a **secure, scalable architecture** where:
1. Claude Code runs in unprivileged podman — no filesystem escape, no privilege escalation
2. Claude Code can provision full service stacks in VMs via SSH
3. Different base OSes testable via Vagrant (Debian, Ubuntu, Rocky)
4. No podman socket passthrough (could affect other host containers)

## Architecture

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
│  │ - project dir mounted │   │ ┌──────────────────┐   │  │
│  │                       │SSH│ │ ubuntu-noble      │   │  │
│  │                       │──┼─│ :2223→:22         │   │  │
│  └──────────────────────┘   │ └──────────────────┘   │  │
│                              │ ┌──────────────────┐   │  │
│   User manages VM lifecycle  │ │ rocky9            │   │  │
│   from host terminal.        │ │ :2224→:22         │   │  │
│                              │ └──────────────────┘   │  │
│                              └────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

**Key insight**: This mirrors production. In production you don't give CI/CD root on
the hypervisor — you give it SSH access to provisioned servers. Same here.

## What already exists (from prior session)

These files are already created and committed:
- `podman-compose.yml` — 3-service stack (Forgejo + go-away + HedgeDoc)
- `config/` — forgejo/app.ini, go-away/policy.yml, hedgedoc/config.json, con-users.tsv
- `scripts/provision-users.sh` — Forgejo user creation
- `README.md`
- `PODMAN-NESTED.md`, `VAGRANT-NESTED.md`, `NESTED-ALTERNATIVES.md`
- `Vagrantfile` — single-machine (to be replaced with multi-machine)

## Deliverables

### 1. Replace `Vagrantfile` — multi-machine with deterministic ports

Multi-machine Vagrantfile with `autostart: false` (user starts specific VMs):

| Machine | Box | SSH port | Service ports |
|---------|-----|----------|---------------|
| debian-bookworm | debian/bookworm64 | 2222 | 18080, 18081 |
| ubuntu-noble | generic/ubuntu2404 | 2223 | 28080, 28081 |
| rocky9 | generic/rocky9 | 2224 | 38080, 38081 |

Each VM gets Phase 1 provisioning (podman, podman-compose, rsync) on first boot.
Project dir rsynced to `/vagrant` inside VM.

### 2. `scripts/vagrant-ssh-config.sh` — SSH config bridge generator

Runs **on the host** after `vagrant up`. Generates `.vagrant/ssh-config` that:
- Replaces `HostName` with `host.containers.internal` (reachable from container)
- Rewrites `IdentityFile` to project-relative paths (accessible via mount)
- Sets `UserKnownHostsFile /dev/null` (VMs are ephemeral)

### 3. `deploy.py` — pyinfra provisioning script

Phase 2 provisioning from inside the container:
- `files.rsync` to sync project files into VM
- `server.shell` to run `podman-compose up -d`
- Health check wait loop
- Run `provision-users.sh`

Usage: `pyinfra --ssh-config .vagrant/ssh-config debian-bookworm deploy.py`

### 4. `scripts/provision-vm.sh` — convenience wrapper

Checks SSH config exists, installs pyinfra if needed, tests connectivity, runs deploy.

### 5. Update `README.md` — two-mode usage

Host-direct mode (simple) and DevContainer+Vagrant mode (secure, multi-OS).

## Workflow

### Host side (user)
```bash
cd projects/liab-conserve
vagrant up debian-bookworm          # start a VM
./scripts/vagrant-ssh-config.sh     # generate SSH config for container
```

### Container side (Claude Code)
```bash
# Test connectivity
ssh -F .vagrant/ssh-config debian-bookworm hostname

# Full provision
./scripts/provision-vm.sh debian-bookworm

# Or manual SSH
ssh -F .vagrant/ssh-config debian-bookworm 'cd /vagrant && sudo podman-compose up -d'

# Access services
curl http://host.containers.internal:18080  # Forgejo via go-away
curl http://host.containers.internal:18081  # HedgeDoc
```

## Security properties

- **Container isolation**: Unprivileged podman, no capabilities, no device access
- **SSH-only bridge**: Only connection to VMs is SSH with Vagrant-generated keys
- **VM ephemerality**: `vagrant destroy` resets to clean state
- **No host access**: Container cannot reach host filesystem beyond mounted project dir
- **No container management**: No podman socket, can't affect other containers
- **Malicious code containment**: Even if malicious code runs in container, it can only SSH to disposable VMs sandboxed by KVM

## Verification

1. From host: `vagrant up debian-bookworm` boots VM successfully
2. From host: `./scripts/vagrant-ssh-config.sh` generates `.vagrant/ssh-config`
3. From container: `ssh -F .vagrant/ssh-config debian-bookworm hostname` returns VM hostname
4. From container: `./scripts/provision-vm.sh debian-bookworm` deploys the full stack
5. From container: `curl http://host.containers.internal:18080` returns Forgejo page
6. From container: `curl http://host.containers.internal:18081` returns HedgeDoc page
7. From host: `vagrant destroy -f debian-bookworm` cleanly removes the VM

## Deferred: MCP server for VM lifecycle

An HTTP MCP server on the host could expose vagrant operations as Claude Code tools,
letting Claude start/stop VMs autonomously. Deferred because the manual approach is
simpler and more secure. Can be added later without changing the architecture.
