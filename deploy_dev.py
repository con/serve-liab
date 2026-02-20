"""
Deploy con/serve stack to a Vagrant VM using liab-deployments modules.

Uses the same deploy modules as production (forgejo_aneksajo, go_away,
hedgedoc), with dev-specific inventory flags (no Caddy, no firewall).

Usage with inventory (recommended)::

    pyinfra --ssh-config .vagrant/ssh-config inventories/dev_debian.py \\
        deploy_dev.py

Or with explicit deploy modules::

    pyinfra --ssh-config .vagrant/ssh-config inventories/dev_debian.py \\
        liab_deployments/deploy/forgejo_aneksajo.py \\
        liab_deployments/deploy/go_away.py \\
        liab_deployments/deploy/hedgedoc.py

Prerequisites:
    pip install -e ../liab-deployments   # or: pip install lab-in-a-box-deployments
    cp .env.template .env                # then fill in secrets and OAuth credentials
"""

import os
from pathlib import Path

from pyinfra import host
from pyinfra.operations import server

from liab_deployments.deploy.forgejo_aneksajo import deploy_sites as deploy_forgejo
from liab_deployments.deploy.go_away import deploy_sites as deploy_go_away
from liab_deployments.deploy.hedgedoc import deploy_sites as deploy_hedgedoc


# --- Phase 1: Deploy services via liab-deployments modules ---
# Each module reads its config from host.data (set by the inventory file).

deploy_forgejo()
deploy_go_away()
deploy_hedgedoc()


# --- Phase 2: Post-deploy provisioning ---

# Load .env if present (for OAuth credentials)
env_file = Path(__file__).parent / '.env'
env_vars = {}
if env_file.exists():
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, _, value = line.partition('=')
            env_vars[key.strip()] = value.strip()


# Provision Forgejo user accounts (if script is available on target)
server.shell(
    name="Provision Forgejo users",
    commands=[
        'test -x /vagrant/scripts/provision-users.sh '
        '&& /vagrant/scripts/provision-users.sh '
        '|| echo "SKIP: provision-users.sh not found on target"',
    ],
)


# Register GitHub OAuth in Forgejo (idempotent)
oauth_client_id = env_vars.get('GITHUB_OAUTH_CLIENT_ID_FORGEJO', '')
oauth_client_secret = env_vars.get('GITHUB_OAUTH_CLIENT_SECRET_FORGEJO', '')

if oauth_client_id and oauth_client_secret:
    # Find the forgejo container name from inventory
    forgejo_name = 'forgejo'
    if hasattr(host.data, 'forgejo_aneksajo'):
        sites = host.data.forgejo_aneksajo.get('sites', [])
        if sites:
            forgejo_name = sites[0].get('name', 'forgejo')

    # Find the forgejo user from inventory
    forgejo_user = 'git'
    if hasattr(host.data, 'forgejo_aneksajo'):
        sites = host.data.forgejo_aneksajo.get('sites', [])
        if sites:
            forgejo_user = sites[0].get('user', ('git',))[0]

    server.shell(
        name="Register GitHub OAuth in Forgejo (idempotent)",
        commands=[
            f'podman exec {forgejo_name} '
            f'gitea admin auth list 2>/dev/null | grep -q github '
            f'&& echo "GitHub OAuth source already registered" '
            f'|| podman exec {forgejo_name} gitea admin auth add-oauth '
            f'--name github --provider github '
            f'--key "{oauth_client_id}" '
            f'--secret "{oauth_client_secret}"',
        ],
        _sudo_user=forgejo_user,
    )
