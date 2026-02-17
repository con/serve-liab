#!/bin/bash
# Convenience wrapper for deploying the service stack to a Vagrant VM.
#
# Runs from inside the DevContainer. Checks prerequisites, tests SSH
# connectivity, then runs pyinfra deploy.
#
# Usage:
#   ./scripts/provision-vm.sh debian-bookworm
#   ./scripts/provision-vm.sh ubuntu-noble
#   ./scripts/provision-vm.sh rocky9

set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SSH_CONFIG="$PROJECT_DIR/.vagrant/ssh-config"

MACHINE="${1:-}"
if [ -z "$MACHINE" ]; then
    echo "Usage: $0 <machine-name>" >&2
    echo "  Available: debian-bookworm, ubuntu-noble, rocky9" >&2
    exit 1
fi

# Check SSH config exists
if [ ! -f "$SSH_CONFIG" ]; then
    echo "Error: $SSH_CONFIG not found." >&2
    echo "" >&2
    echo "Ask the user to run on the host:" >&2
    echo "  cd projects/liab-conserve" >&2
    echo "  vagrant up $MACHINE" >&2
    echo "  ./scripts/vagrant-setup.sh" >&2
    exit 1
fi

# Check machine is in SSH config
if ! grep -q "^Host $MACHINE\$" "$SSH_CONFIG"; then
    echo "Error: machine '$MACHINE' not found in $SSH_CONFIG" >&2
    echo "Available machines:" >&2
    grep "^Host " "$SSH_CONFIG" | grep -v '^\*' | sed 's/^Host /  /' >&2
    exit 1
fi

# Ensure pyinfra is available
if ! command -v pyinfra &>/dev/null; then
    echo "pyinfra not found, installing..."
    pip install pyinfra
fi

# Test SSH connectivity
echo "Testing SSH connectivity to $MACHINE..."
if ! ssh -F "$SSH_CONFIG" "$MACHINE" -o ConnectTimeout=5 hostname; then
    echo "Error: cannot SSH to $MACHINE." >&2
    echo "Is the VM running? Ask the user to run on the host:" >&2
    echo "  vagrant up $MACHINE" >&2
    echo "  ./scripts/vagrant-setup.sh" >&2
    exit 1
fi

echo ""
echo "Deploying to $MACHINE..."
cd "$PROJECT_DIR"
pyinfra --ssh-config "$SSH_CONFIG" "$MACHINE" deploy.py
