"""pyinfra inventory for Vagrant debian-bookworm VM.

Usage::

    pyinfra --ssh-config .vagrant/ssh-config inventories/dev_debian.py \\
        liab_deployments/deploy/forgejo_aneksajo.py \\
        liab_deployments/deploy/go_away.py \\
        liab_deployments/deploy/hedgedoc.py
"""

hosts = [('debian-bookworm', {})]

# --- Deployment flags ---
# No Caddy or firewall in dev VMs — services are accessed directly via
# forwarded ports.
enable_caddy = False
enable_firewall = False

# --- Service configurations ---

forgejo_aneksajo = {
    'sites': [{
        'serve_address': 'forgejo.conserve.local',
        'container_tag':
            'hub.datalad.org/forgejo/forgejo-aneksajo:12-rootless-amd64',
        'app_ini_asset': 'config/forgejo/app.ini',
        'user': ('git', 1100),
        'host_port': 3000,
    }],
}

go_away = {
    'sites': [{
        'serve_address': 'forgejo.conserve.local',
        'container_tag': 'git.gammaspectra.live/git/go-away:latest',
        'user': ('goaway', 1101),
        'host_port': 8080,
        'policy_file_asset': 'config/go-away/policy.yml',
        'backend_port': 3000,
    }],
}

hedgedoc = {
    'sites': [{
        'serve_address': 'hedgedoc.conserve.local',
        'container_tag': 'quay.io/hedgedoc/hedgedoc:alpine',
        'config_file': 'config/hedgedoc/config.json',
        'user': ('hedgedoc', 1102),
        'host_port': 8081,
    }],
}
