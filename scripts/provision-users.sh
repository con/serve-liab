#!/bin/bash
# Provision CON user accounts in Forgejo
# Usage: ./scripts/provision-users.sh [path/to/users.tsv]

set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TSV_FILE="${1:-$SCRIPT_DIR/../config/con-users.tsv}"
CONTAINER="forgejo"
ADMIN_USER="yarikoptic"

# Detect container runtime
if command -v podman &>/dev/null; then
    RUNTIME=podman
elif command -v docker &>/dev/null; then
    RUNTIME=docker
else
    echo "Error: neither podman nor docker found" >&2
    exit 1
fi

echo "Using container runtime: $RUNTIME"
echo "Users file: $TSV_FILE"

# Wait for Forgejo to be healthy
echo "Waiting for Forgejo to be ready..."
for i in $(seq 1 60); do
    if $RUNTIME exec "$CONTAINER" curl -fsSo /dev/null http://localhost:3000/api/v1/version 2>/dev/null; then
        echo "Forgejo is ready."
        break
    fi
    if [ "$i" -eq 60 ]; then
        echo "Error: Forgejo did not become ready within 60 seconds" >&2
        exit 1
    fi
    sleep 2
done

# Get existing usernames
existing=$($RUNTIME exec "$CONTAINER" forgejo admin user list --admin 2>/dev/null || true)
existing="$existing"$'\n'$($RUNTIME exec "$CONTAINER" forgejo admin user list 2>/dev/null || true)

echo ""
echo "Provisioning users..."

while IFS=$'\t' read -r name username email; do
    # Skip comments and blank lines
    [[ "$name" =~ ^#.*$ ]] && continue
    [[ -z "$username" ]] && continue

    # Check if user already exists
    if echo "$existing" | grep -qw "$username"; then
        echo "  [exists] $username ($name)"
        continue
    fi

    # Generate a random initial password (user must change it)
    password=$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)

    # Determine if this user should be admin
    admin_flag=""
    if [ "$username" = "$ADMIN_USER" ]; then
        admin_flag="--admin"
    fi

    echo "  [create] $username ($name) <$email> ${admin_flag:+(admin)}"

    $RUNTIME exec "$CONTAINER" forgejo admin user create \
        --username "$username" \
        --email "$email" \
        --fullname "$name" \
        --password "$password" \
        --must-change-password=true \
        $admin_flag \
    || echo "  [FAILED] Could not create $username" >&2

done < "$TSV_FILE"

echo ""
echo "Done. Users with must-change-password will set their own passwords on first login."
