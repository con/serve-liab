"""
pyinfra deploy script for con/serve lab-in-a-box.

Provisions a Vagrant VM with the full service stack:
  1. Syncs project files to /vagrant on the VM (if rsync available)
  2. Runs podman-compose up -d
  3. Waits for services to be healthy
  4. Provisions Forgejo user accounts

Usage:
    pyinfra --ssh-user vagrant --ssh-key .vagrant/machines/debian-bookworm/libvirt/private_key \\
        --sudo <VM-IP> deploy.py

    # Re-sync files first (if vagrant rsync is available on host):
    #   vagrant rsync debian-bookworm
"""

import shutil

from pyinfra.operations import files, server

# Step 1: Sync project files into VM (only if rsync is available locally)
if shutil.which("rsync"):
    files.rsync(
        name="Sync project files to /vagrant",
        src="./",
        dest="/vagrant",
        flags=["-a", "--delete",
               "--exclude=.vagrant/",
               "--exclude=.git/"],
    )
else:
    # Vagrant already rsynced on 'vagrant up'; re-sync from host with:
    #   vagrant rsync debian-bookworm
    pass

# Step 2: Bring up the service stack
server.shell(
    name="Start services with podman-compose",
    commands=["cd /vagrant && sudo podman-compose up -d"],
)

# Step 3: Wait for Forgejo to be healthy
server.shell(
    name="Wait for Forgejo health check",
    commands=[
        """
        for i in $(seq 1 60); do
            if sudo podman exec forgejo \
                curl -fsSo /dev/null http://localhost:3000/api/v1/version 2>/dev/null; then
                echo "Forgejo is healthy"
                exit 0
            fi
            echo "Waiting for Forgejo... ($i/60)"
            sleep 3
        done
        echo "ERROR: Forgejo did not become healthy" >&2
        exit 1
        """,
    ],
)

# Step 4: Wait for HedgeDoc to be healthy
server.shell(
    name="Wait for HedgeDoc health check",
    commands=[
        """
        for i in $(seq 1 30); do
            if curl -fsSo /dev/null http://localhost:8081/status 2>/dev/null; then
                echo "HedgeDoc is healthy"
                exit 0
            fi
            echo "Waiting for HedgeDoc... ($i/30)"
            sleep 3
        done
        echo "ERROR: HedgeDoc did not become healthy" >&2
        exit 1
        """,
    ],
)

# Step 5: Provision Forgejo user accounts
server.shell(
    name="Provision Forgejo users",
    commands=["sudo /vagrant/scripts/provision-users.sh"],
)
