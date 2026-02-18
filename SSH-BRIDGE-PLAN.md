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
│                     HOST MACHINE                       │
│                                                        │
│  ┌───────────────────────┐   ┌────────────────────────┐│
│  │ Claude Code           │   │ Vagrant VMs (libvirt)  ││
│  │ DevContainer          │   │                        ││
│  │ (unprivileged)        │   │ ┌──────────────────┐   ││
│  │                       │SSH│ │ debian-bookworm  │   ││
│  │ - code editing        │───│ :2222→:22          │   ││
│  │ - ssh client          │   │ │ podman-compose   │   ││
│  │ - pyinfra             │   │ └──────────────────┘   ││
│  │ - project dir mounted │   │ ┌──────────────────┐   ││
│  │                       │SSH│ │ ubuntu-noble     │   ││
│  │                       │───│ :2223→:22          │   ││
│  └───────────────────────┘   │ └──────────────────┘   ││
│                              │ ┌──────────────────┐   ││
│   User manages VM lifecycle  │ │ rocky9           │   ││
│   from host terminal.        │ :2224→:22          │   ││
│                              │ └──────────────────┘   ││
│                              └────────────────────────┘│
└────────────────────────────────────────────────────────┘
```

**Key insight**: This mirrors production. In production you don't give CI/CD root on
the hypervisor — you give it SSH access to provisioned servers. Same here.

## Host prerequisites (lessons learned)

Getting Vagrant/libvirt working on a Debian trixie host required solving
several system-level issues. These are documented here so they don't have
to be rediscovered.

### 1. System dnsmasq conflicts with libvirt's per-network dnsmasq

**Symptom**: `vagrant up` fails with:
```
dnsmasq: failed to create listening socket for 192.168.121.1: Address already in use
```

**Cause**: Debian's system dnsmasq binds to `0.0.0.0:53` (wildcard), which
blocks libvirt from starting its own dnsmasq on `192.168.121.1:53` for the
`vagrant-libvirt` network. The `except-interface=virbr*` directive does NOT
help because system dnsmasq uses wildcard binding, not per-interface binding.

**Fix** (`/etc/dnsmasq.d/libvirt-ignore.conf`):
```ini
# Pin system dnsmasq to localhost only, so libvirt can run its own
# per-bridge dnsmasq instances on virbr* interfaces.
listen-address=127.0.0.1
bind-interfaces
```
Then `sudo systemctl restart dnsmasq`.

**Diagnostic**: `sudo ss -tlnp | grep dnsmasq` — should show `127.0.0.1:53`
not `0.0.0.0:53` after the fix.

### 2. AppArmor blocks libvirt domain creation

**Symptom**: `vagrant up` fails with:
```
cannot load AppArmor profile 'libvirt-<uuid>'
```

**Cause**: libvirt creates a dynamic AppArmor profile per VM (keyed by UUID).
The `virt-aa-helper` tool fails to generate/load these profiles. Using
`aa-complain` doesn't persist because each new VM gets a fresh UUID and
needs a new profile.

**Fix** (`/etc/libvirt/qemu.conf`):
```
security_driver = "none"
```
Then `sudo systemctl restart libvirtd`.

**Note**: `vagrant-libvirt 0.12.2` (Debian-packaged) does NOT support
`lv.security_model` or `lv.xml.customize` — there is no Vagrantfile-level
workaround. The fix must be in libvirt's config.

### 3. Vagrant box download bug (HCP migration)

**Symptom**: `vagrant box add debian/bookworm64` fails with:
```
The "metadata.json" file for the box 'debian/bookworm64' was not found.
```

**Cause**: HashiCorp migrated Vagrant Cloud to HCP (HashiCorp Cloud Platform).
Vagrant 2.3.7 (Debian-packaged, based on git snapshot from 2023-07) can't
properly handle the new download format. The box archive itself is valid
(contains `metadata.json`, `Vagrantfile`, `box.img`), but Vagrant's
extraction/validation fails.

**Workaround**: Download the box manually and extract into Vagrant's box
directory, bypassing the broken `vagrant box add`:
```bash
wget -O /tmp/debian-bookworm64.box \
  "https://vagrantcloud.com/debian/boxes/bookworm64/versions/12.20250126.1/providers/libvirt/amd64/vagrant.box"
mkdir -p ~/.vagrant.d/boxes/debian-VAGRANTSLASH-bookworm64/12.20250126.1/libvirt/
tar xzf /tmp/debian-bookworm64.box \
  -C ~/.vagrant.d/boxes/debian-VAGRANTSLASH-bookworm64/12.20250126.1/libvirt/
```
Verify with `vagrant box list`.

### 4. Box selection for libvirt

**`generic/debian12`** (robox/lavabit): Hangs at "Booting from Hard Disk..."
on Debian trixie with QEMU 10.x. Likely a SeaBIOS/QEMU compatibility issue.
The box itself is valid but does not boot under BIOS mode, and UEFI cannot
be used because vagrant-libvirt 0.12.2 passes `lv.loader` as `-bios` (ROM
type) instead of pflash — a known bug
([#1725](https://github.com/vagrant-libvirt/vagrant-libvirt/issues/1725)).

**`generic/ubuntu2404`**: Does not exist on Vagrant Cloud at all.

**`debian/bookworm64`**: Works. Official Debian box, actively maintained.
Requires the manual install workaround above on Vagrant 2.3.7.

**`cloud-image/ubuntu-24.04`**: Listed as alternative for Ubuntu Noble
(not yet tested).

### Summary of host config changes

| File | Change | Purpose |
|------|--------|---------|
| `/etc/dnsmasq.d/libvirt-ignore.conf` | `listen-address=127.0.0.1` + `bind-interfaces` | Free port 53 for libvirt dnsmasq |
| `/etc/libvirt/qemu.conf` | `security_driver = "none"` | Disable AppArmor for VMs |
| `~/.vagrant.d/boxes/` | Manual box extraction | Work around Vagrant 2.3.7 HCP bug |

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
| ubuntu-noble | cloud-image/ubuntu-24.04 | 2223 | 28080, 28081 |
| rocky9 | generic/rocky9 | 2224 | 38080, 38081 |

Each VM gets Phase 1 provisioning (podman, podman-compose, rsync) on first boot.
Project dir rsynced to `/vagrant` inside VM.

### 2. `scripts/vagrant-setup.sh` — one-command host-side setup

Single script run **on the host** that takes a machine name and does everything:

```bash
./scripts/vagrant-setup.sh debian-bookworm
```

Steps:
1. **Check prerequisites** — vagrant, vagrant-libvirt plugin, libvirtd running
2. **Add box if needed** — `vagrant box list` check, `vagrant box add` if missing
3. **Start VM** — `vagrant up <machine> --provider=libvirt`
4. **Wait for SSH** — poll until `vagrant ssh <machine> -c true` succeeds
5. **Generate SSH config** — run the ssh-config generation (built-in, not a
   separate script) producing `.vagrant/ssh-config` with:
   - `HostName` rewritten to `host.containers.internal`
   - `IdentityFile` rewritten to project-relative paths
   - `UserKnownHostsFile /dev/null` (VMs are ephemeral)
6. **Print summary** — show SSH command and service URLs for the container

Output example:
```
VM 'debian-bookworm' is ready.

From the DevContainer:
  ssh -F .vagrant/ssh-config debian-bookworm
  curl http://host.containers.internal:18080  # go-away → Forgejo
  curl http://host.containers.internal:18081  # HedgeDoc
```

Also supports:
- `./scripts/vagrant-setup.sh --status` — show state of all VMs
- `./scripts/vagrant-setup.sh --destroy <machine>` — tear down a VM
- `./scripts/vagrant-setup.sh --ssh-config` — regenerate SSH config only
  (e.g., after container restart when `host.containers.internal` may change)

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

### Host side (user) — single command
```bash
cd projects/liab-conserve
./scripts/vagrant-setup.sh debian-bookworm   # does everything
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

1. From host: `./scripts/vagrant-setup.sh debian-bookworm` boots VM and generates SSH config
3. From container: `ssh -F .vagrant/ssh-config debian-bookworm hostname` returns VM hostname
4. From container: `./scripts/provision-vm.sh debian-bookworm` deploys the full stack
5. From container: `curl http://host.containers.internal:18080` returns Forgejo page
6. From container: `curl http://host.containers.internal:18081` returns HedgeDoc page
7. From host: `vagrant destroy -f debian-bookworm` cleanly removes the VM

## Phased service exposure

### Phase 1: Individual service ports (current)

Each service is exposed on its own port — no reverse proxy needed:
- go-away → Forgejo: port 8080
- HedgeDoc: port 8081

From the DevContainer, access via `host.containers.internal:<port>`.
This is sufficient to validate all services work.

### Phase 2: Caddy reverse proxy with domain-based routing

Add Caddy to `podman-compose.yml` as the front door, matching the production
pattern from liab-deployments. Caddy listens on 80/443 and routes by domain:
- `forgejo.localhost` → go-away → Forgejo
- `hedgedoc.localhost` → HedgeDoc

Later, add apache2 support as an alternative to Caddy (matches the user's
existing infrastructure).

### Domain name options for dev/demo

| Option | How it works | Setup |
|--------|-------------|-------|
| **`*.localhost`** (recommended) | Modern browsers resolve `anything.localhost` to `127.0.0.1` per RFC 6761. Caddy auto-generates self-signed certs. | Zero config |
| `*.conserve.local` | Traditional local domains | `/etc/hosts` entries needed |
| `sslip.io` / `nip.io` | Wildcard DNS: `forgejo.192.168.121.5.sslip.io` → VM IP | Zero config, ugly names |
| Caddy local CA | Caddy generates a local CA for any domain and issues certs automatically | `caddy trust` to install CA |

**Recommendation: `*.localhost`** — works out of the box in browsers, Caddy
handles TLS automatically, no `/etc/hosts` editing, no external DNS dependency.

### Impact on existing scripts

- **`vagrant-setup.sh`**: No change — it handles SSH connectivity only,
  not HTTP domain routing.
- **`podman-compose.yml`**: Phase 2 adds a `caddy` service; existing services
  stop exposing ports directly (Caddy becomes the single entry point).
- **`config/caddy/Caddyfile`**: New file in Phase 2, defines domain → service mapping.
- **`CLAUDE.md`**: Update service access table when Phase 2 is implemented.

## Deferred: MCP server for VM lifecycle

An HTTP MCP server on the host could expose vagrant operations as Claude Code tools,
letting Claude start/stop VMs autonomously. Deferred because the manual approach is
simpler and more secure. Can be added later without changing the architecture.
