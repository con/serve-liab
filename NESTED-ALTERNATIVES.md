# Alternatives to nested containers/VMs in a DevContainer

## Background

Running a multi-service stack (Forgejo + HedgeDoc + go-away) inside a
DevContainer has proven difficult:

- **Rootless podman-compose**: Kernel blocks `newuidmap` in nested user
  namespaces, even with `--privileged`. See `PODMAN-NESTED.md`.
- **Root podman**: Works for pulling images, but Forgejo refuses to run as
  root and HedgeDoc can't switch UIDs in single-mapping mode.
- **Vagrant/libvirt**: `/dev/kvm` exists but device node ownership can't be
  changed inside a container (`chgrp` → "Operation not permitted"), so
  libvirtd never sees KVM capability. See `VAGRANT-NESTED.md`.

The core lesson: **stop fighting nested containers/VMs**.

## Evaluated: agent-zero (github.com/agent0ai/agent-zero)

Agent-zero is an AI agent framework, not a container orchestration tool. It
sidesteps nesting problems entirely by:

- Running everything as root in a single fat container (supervisord manages
  SSH, nginx, SearXNG, the UI)
- Using SSH (Paramiko) as the execution bridge instead of nesting containers
- Talking to the **host's** Docker daemon via socket — containers are siblings,
  not children

It has no Podman support, no DevContainer config, no /dev/kvm usage, no nested
virtualization. But its architectural patterns are instructive (see below).

## Recommended approaches

### 1. Host-side execution — simplest, zero overhead

Run `podman-compose up -d` directly on the **host machine** in the
`liab-conserve/` directory. The DevContainer is for editing; the host runs
services. No nesting at all.

```bash
# On the host:
cd projects/liab-conserve
podman-compose up -d
./scripts/provision-users.sh
```

**Pros**: Zero setup, matches how liab-deployments targets real Debian servers,
full rootless podman works natively on the host.
**Cons**: Services not managed from inside the DevContainer.

### 2. Podman socket passthrough — control from inside DevContainer

Mount the host's podman socket into the DevContainer. `podman --remote`
manages **sibling** containers on the host from inside the DevContainer.

```jsonc
// In devcontainer.json:
"runArgs": [
  "--volume", "/run/user/1000/podman/podman.sock:/run/podman.sock"
]
```

```bash
# Inside DevContainer:
export CONTAINER_HOST=unix:///run/podman.sock
podman compose up -d
```

**Pros**: Manage services from inside DevContainer, no nesting, full rootless
podman on host.
**Cons**: Requires podman running on host with user socket active
(`systemctl --user enable --now podman.socket`), socket path varies by host UID.

### 3. Sysbox runtime — true nesting without privilege

[Sysbox](https://github.com/nestybox/sysbox) is a container runtime that
enables Docker/Podman-in-Docker without `--privileged` and without the UID
mapping kernel restrictions. It provides each container with a dedicated
user namespace that supports nested user namespaces.

```bash
# On the host (one-time):
# Install sysbox, then:
podman run --runtime=sysbox-runc ...
```

**Pros**: Solves the kernel UID mapping problem at the runtime level, full
nested container support.
**Cons**: Requires sysbox installed on the host, less mature with Podman
(primarily Docker-focused), additional dependency.

### 4. Fat container with supervisord — a la agent-zero

Bundle Forgejo + HedgeDoc + go-away into a single container managed by
supervisord. No composition needed.

```ini
# supervisord.conf
[program:forgejo]
command=/usr/local/bin/gitea web
user=git

[program:hedgedoc]
command=node /hedgedoc/app.js
user=hedgedoc

[program:go-away]
command=/usr/local/bin/go-away --bind=:8080 ...
```

**Pros**: No nesting, single image to build and run, works anywhere.
**Cons**: Sacrifices service isolation, custom image to maintain, diverges from
the podman-compose workflow that liab-deployments targets.

## Recommendation

**Option 1 (host-side)** for immediate use — it works today with zero setup.

**Option 2 (socket passthrough)** if DevContainer integration is important —
add to `devcontainer.json` for a seamless experience.

Options 3 and 4 are worth revisiting if the project needs reproducible
CI/CD or single-image distribution.
