#!/bin/bash
# Generate SSH config for DevContainer access to Vagrant VMs.
#
# Runs on the HOST after 'vagrant up'. Produces .vagrant/ssh-config
# that rewrites HostName to host.containers.internal so SSH works
# from inside a DevContainer.
#
# Usage:
#   cd projects/liab-conserve
#   vagrant up debian-bookworm
#   ./scripts/vagrant-setup.sh

set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SSH_CONFIG="$PROJECT_DIR/.vagrant/ssh-config"

cd "$PROJECT_DIR"

# Ensure vagrant is available
if ! command -v vagrant &>/dev/null; then
    echo "Error: vagrant not found. Run this script on the host." >&2
    exit 1
fi

# Check that at least one VM is running
running=$(vagrant status --machine-readable 2>/dev/null \
    | grep ',state,' | grep -c 'running' || true)
if [ "$running" -eq 0 ]; then
    echo "Error: no Vagrant VMs are running. Start one first:" >&2
    echo "  vagrant up debian-bookworm" >&2
    exit 1
fi

echo "Generating SSH config for DevContainer access..."

# Get ssh-config only for running VMs (vagrant ssh-config errors on stopped ones)
running_machines=$(vagrant status --machine-readable 2>/dev/null \
    | grep ',state,running' | cut -d, -f2)
raw_config=""
for machine in $running_machines; do
    raw_config+=$(vagrant ssh-config "$machine" 2>/dev/null)
    raw_config+=$'\n'
done

# Rewrite for container access:
# - HostName → host.containers.internal (reachable from containers)
# - IdentityFile → project-relative path (accessible via mount)
# - Disable host key checking (VMs are ephemeral)
echo "$raw_config" \
    | sed 's/^  HostName .*/  HostName host.containers.internal/' \
    | sed "s|$PROJECT_DIR/|./|g" \
    > "$SSH_CONFIG"

# Append global options for ephemeral VMs
cat >> "$SSH_CONFIG" <<'EOF'

Host *
  UserKnownHostsFile /dev/null
  StrictHostKeyChecking no
  LogLevel ERROR
EOF

echo "Written: $SSH_CONFIG"
echo ""
echo "From DevContainer, test with:"
echo "  ssh -F .vagrant/ssh-config debian-bookworm hostname"
