# Running Vagrant VMs inside a DevContainer (nested virtualization)

## Goal

Run a full Debian VM via Vagrant inside this DevContainer, then deploy
services (Forgejo, HedgeDoc, go-away) with podman-compose inside the VM.
This avoids the rootless-podman-in-nested-container UID mapping issues
documented in `PODMAN-NESTED.md`.

## /dev/kvm is available

This DevContainer has KVM access:
```
/dev/kvm exists (crw-rw----+ nobody:nogroup)
40 CPU cores with vmx
Nested virtualization: Y
```

This means **true nested virtualization works** — no need for socket mounting
or other workarounds.

## Approaches evaluated

### 1. vagrant-libvirt with true nested virtualization — RECOMMENDED

Run the full libvirt/QEMU stack inside the DevContainer. Vagrant creates a
real KVM-accelerated VM. podman-compose runs natively inside the VM with no
UID mapping issues.

**Pros**: Full VM isolation, standard Vagrant workflow, native podman inside VM
**Cons**: Needs libvirtd running inside the DevContainer, heavier setup

### 2. vagrant-libvirt with socket mounting

Mount the host's `/var/run/libvirt/libvirt-sock` into the DevContainer.
VMs actually run on the host, managed from inside the container.

**Pros**: Simpler setup, reliable
**Cons**: VMs visible on host, requires libvirt on host, not fully isolated

### 3. crun-vm (Podman-native VMs)

An OCI runtime that makes Podman run VM images as if they were containers.
`podman run --runtime crun-vm debian-cloud-image`.

**Pros**: No Vagrant needed, native Podman integration, modern
**Cons**: Different workflow, requires VM images in OCI format, still needs
`/dev/kvm`, less mature

### 4. vagrant-qemu (QEMU without libvirt)

Direct QEMU provider plugin, no libvirt dependency.

**Pros**: Simpler than libvirt, no daemon needed
**Cons**: Less mature, networking caveats, still needs `/dev/kvm`

### 5. vagrant-podman / vagrant docker provider — NOT SUITABLE

These manage **containers**, not VMs. They don't solve the UID mapping problem.

## Setup being tested: vagrant-libvirt (no sudo)

### Principle

- **No sudo** inside the DevContainer
- `libvirt` group membership gives yoh access to the libvirt socket
- Root-only actions (install packages, start daemons) done from the host
  via `podman exec -u 0`

### From the host (one-time setup)

```bash
CTNR=doc_papers.withothers_2026-data-hoarder-XXXXXXX
podman exec -u 0 $CTNR bash -c '
  apt install -y vagrant libvirt-daemon-system libvirt-clients \
    qemu-system-x86 qemu-utils dnsmasq-base ebtables &&
  usermod -aG libvirt yoh &&
  mkdir -p /run/libvirt &&
  libvirtd --daemon &&
  virtlogd --daemon
'
```

This gives yoh:
- `libvirt` group → read/write `/var/run/libvirt/libvirt-sock`
  (create/destroy VMs, networks, volumes through the libvirt API)
- `/dev/kvm` is already writable via ACL in this DevContainer

No new file or command access beyond the libvirt socket.

### After container restart

The daemons don't persist. Re-run from the host:

```bash
podman exec -u 0 $CTNR bash -c '
  mkdir -p /run/libvirt &&
  libvirtd --daemon &&
  virtlogd --daemon
'
```

### Inside the DevContainer (as yoh)

```bash
# One-time: install vagrant-libvirt plugin
vagrant plugin install vagrant-libvirt

# Then:
cd projects/liab-conserve
vagrant up --provider=libvirt
```

### /dev/kvm permissions

The device has an ACL (`+`) granting access. Verify:

```bash
test -w /dev/kvm && echo "OK" || echo "need permissions"
```

If not writable, from the host: `podman exec -u 0 $CTNR chmod 666 /dev/kvm`

## Vagrantfile

```ruby
Vagrant.configure("2") do |config|
  config.vm.box = "debian/bookworm64"
  config.vm.hostname = "conserve"

  config.vm.provider :libvirt do |lv|
    lv.memory = 2048
    lv.cpus = 2
    lv.driver = "kvm"
    lv.qemu_use_session = false
  end

  # Forward service ports
  config.vm.network "forwarded_port", guest: 8080, host: 8080  # go-away
  config.vm.network "forwarded_port", guest: 8081, host: 8081  # hedgedoc

  # Sync the compose project into the VM
  config.vm.synced_folder ".", "/vagrant", type: "rsync"

  # Provision: install podman-compose and bring up services
  config.vm.provision "shell", inline: <<-SHELL
    apt-get update
    apt-get install -y podman podman-compose curl
    cd /vagrant
    podman-compose up -d
    /vagrant/scripts/provision-users.sh
  SHELL
end
```

## Usage

```bash
cd projects/liab-conserve

# Start the VM and deploy services
vagrant up --provider=libvirt

# SSH into the VM
vagrant ssh

# Inside VM: check services
sudo podman-compose ps

# Access from DevContainer host:
#   http://localhost:8080  (Forgejo via go-away)
#   http://localhost:8081  (HedgeDoc)

# Tear down
vagrant destroy -f
```

## Known gotchas

### crun version matters

Podman issue #24609: crun 1.18.1 has a regression that prevents `/dev/kvm`
access inside containers. Need crun 1.18.2+.

```bash
crun --version   # check
```

### libvirtd default network

libvirt's default NAT network needs `dnsmasq` and `ebtables`. If `vagrant up`
fails with network errors:

```bash
virsh net-start default
```

### AppArmor / SELinux

May interfere with nested QEMU. If VMs fail to start:

```bash
# Check if AppArmor blocks QEMU
aa-status
# Disable for testing — from host:
podman exec -u 0 $CTNR bash -c \
  'echo "security_driver = \"none\"" >> /etc/libvirt/qemu.conf && kill -HUP $(cat /run/libvirtd.pid)'
```

### Vagrant box format

`debian/bookworm64` provides both VirtualBox and libvirt boxes. Vagrant
auto-selects the right format when `--provider=libvirt` is specified.

### Rootless vs root podman inside the VM

Inside the Vagrant VM, podman runs natively on a real Debian system — no
nested container issues. Both rootless and root podman work normally since
the VM has its own kernel and full UID range.

## Why this is better than podman-compose directly

The entire `PODMAN-NESTED.md` saga exists because rootless podman inside a
container cannot do UID remapping (newuidmap blocked by kernel). A Vagrant VM
gives us a **real kernel** with full UID support, making podman-compose work
exactly as it would on a bare-metal server. The VM approach matches what
liab-deployments actually targets: a Debian server with rootless Podman.
