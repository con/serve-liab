# Running podman-compose inside a DevContainer (nested containers)

## The problem

Rootless podman inside a container (e.g., Claude Code DevContainer) requires
**user namespace remapping** (`newuidmap`/`newgidmap`) to run images that use
multiple UIDs. Most images do (any with `/etc/shadow` owned by group 42, any
that switch from root to a service user, etc.).

## What fails and why

### `newuidmap: write to uid_map failed: Operation not permitted`

Even with `--privileged` on the outer container, `newuidmap` (a setuid binary)
cannot write to `/proc/PID/uid_map` because the outer container runs in its
own user namespace. The kernel blocks nested UID map writes regardless of
capabilities.

### Single-mapping mode (no subuid entries)

Without subuid/subgid entries, podman falls back to **single-mapping mode**:
only UID 0 inside the container maps to the host user. This means:

- Images that run as non-root (forgejo rootless = UID 1000) → **crash** or
  permission denied
- Entrypoints that `su-exec`/`gosu` to a service user → **"operation not
  permitted"**
- Forgejo explicitly refuses to run as root: *"Forgejo is not supposed to be
  run as root"*
- HedgeDoc: *"failed switching to hedgedoc: operation not permitted"*
- Volume `:U` flag triggers `lchown` which fails: *"invalid argument"*

### Image pull errors with `ignore_chown_errors`

`fuse-overlayfs` with `ignore_chown_errors = "true"` in `storage.conf` allows
**pulling** images, but runtime UID switching still fails.

## Required packages

```bash
# Install as root inside the container
apt install -y podman podman-compose curl slirp4netns fuse-overlayfs uidmap sudo
```

| Package | Why |
|---------|-----|
| `podman` | Container runtime |
| `podman-compose` | 1.0.3 in Debian 12, reads docker-compose/podman-compose YAML |
| `curl` | Healthchecks in forgejo container |
| `slirp4netns` | Rootless networking (without it: *"executable file not found"*) |
| `fuse-overlayfs` | Overlay storage that can ignore chown errors during pulls |
| `uidmap` | Provides `newuidmap`/`newgidmap` (needed for multi-UID mapping) |
| `sudo` | So the dev user can run `sudo podman-compose` |

## The solution: run podman as root

Since `newuidmap` cannot work inside a nested container (regardless of
`--privileged`), the only reliable approach is **root podman**:

```bash
# From the host, set up the DevContainer:
podman exec -u 0 <container> bash -c '
  apt install -y podman podman-compose curl slirp4netns fuse-overlayfs sudo
  echo "yoh ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/yoh
'

# Then inside the DevContainer:
cd projects/liab-conserve
sudo podman-compose up -d
sudo ./scripts/provision-users.sh
```

Root podman does **not** need:
- subuid/subgid entries
- newuidmap/newgidmap (uidmap package still useful for completeness)
- fuse-overlayfs or special storage.conf
- XDG_RUNTIME_DIR workarounds

## Other gotchas discovered

### XDG_RUNTIME_DIR

DevContainers often lack `/run/user/<UID>`. Rootless podman needs
`XDG_RUNTIME_DIR` set to a writable directory:

```bash
export XDG_RUNTIME_DIR=/tmp/podman-run-$(id -u)
```

Not needed when running as root.

### Stale netns directory

After container restart, `/tmp/podman-run-*/netns/` can contain stale entries
causing *"failed to mount runtime directory for rootless netns"*. Fix:

```bash
rm -rf /tmp/podman-run-*/netns
```

### storage.conf conflicts

If you switch storage drivers (overlay ↔ vfs), podman keeps the old state and
errors with *"graph driver overwritten by database"*. Fix:

```bash
rm -rf ~/.local/share/containers
podman system migrate
```

### Healthcheck systemd warnings

Without systemd running inside the DevContainer, healthchecks produce harmless
warnings about missing systemd socket. Healthchecks still work via the
polling fallback.

### go-away policy reference

The psychoinformatics lab's production policy is at:
https://hub.datalad.org/hub/go-away/src/branch/main/forgejo.yml
— use it as the authoritative reference for CEL rules and YAML structure.

### go-away policy YAML format

- `conditions:` values must be **YAML sequences** (lists), not scalars:
  ```yaml
  # WRONG
  is-foo: >-
    expr1 || expr2

  # RIGHT
  is-foo:
    - >-
      expr1 || expr2
  ```

- `action:` in rules is a **string** (`PASS`, `DENY`, `CHALLENGE`), not a
  nested object:
  ```yaml
  # WRONG
  action:
    action: DENY
    status: 403

  # RIGHT
  action: DENY
  ```

- `challenge:` is a **sibling** of `action:`, not nested inside it:
  ```yaml
  # RIGHT
  - conditions:
      - is-heavy
    action: CHALLENGE
    challenge:
      - js-pow
  ```

## Quick reference: one-liner DevContainer setup

```bash
# From the HOST, targeting the DevContainer:
CTNR=doc_papers.withothers_2026-data-hoarder-XXXXXXX
podman exec -u 0 $CTNR bash -c '
  apt install -y podman podman-compose curl slirp4netns fuse-overlayfs sudo &&
  echo "yoh ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/yoh
'
```
