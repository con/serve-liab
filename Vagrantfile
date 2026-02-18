# Multi-machine Vagrantfile for con/serve lab-in-a-box
#
# Usage (from host):
#   vagrant up debian-bookworm    # start one VM
#   vagrant up                    # start all VMs
#   vagrant ssh debian-bookworm   # shell into a VM
#   vagrant destroy -f            # tear down all VMs
#
# After starting a VM, generate SSH config for DevContainer access:
#   ./scripts/vagrant-setup.sh

# Per-machine settings: [box, ssh_port, service_port_base]
MACHINES = {
  "debian-bookworm" => {
    box: "debian/bookworm64",
    ssh_port: 2222,
    ports: { 18080 => 8080, 18081 => 8081, 13000 => 3000 },
  },
  "ubuntu-noble" => {
    box: "cloud-image/ubuntu-24.04",
    ssh_port: 2223,
    ports: { 28080 => 8080, 28081 => 8081, 23000 => 3000 },
  },
  "rocky9" => {
    box: "generic/rocky9",
    ssh_port: 2224,
    ports: { 38080 => 8080, 38081 => 8081, 33000 => 3000 },
  },
}

# Phase 1 provisioning: install podman + podman-compose
PROVISION_DEBIAN = <<-SHELL
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq podman podman-compose curl rsync
SHELL

PROVISION_RHEL = <<-SHELL
  dnf install -y podman podman-compose curl rsync
SHELL

Vagrant.configure("2") do |config|
  MACHINES.each do |name, cfg|
    config.vm.define name, autostart: false do |machine|
      machine.vm.box = cfg[:box]
      machine.vm.hostname = name

      machine.vm.provider :libvirt do |lv|
        lv.memory = 2048
        lv.cpus = 2
        lv.driver = "kvm"
        lv.qemu_use_session = false
      end

      # Deterministic SSH port on host
      machine.vm.network "forwarded_port",
        guest: 22, host: cfg[:ssh_port], id: "ssh", auto_correct: false

      # Service ports forwarded to host
      cfg[:ports].each do |host_port, guest_port|
        machine.vm.network "forwarded_port",
          guest: guest_port, host: host_port
      end

      # Sync project dir into VM via rsync
      machine.vm.synced_folder ".", "/vagrant", type: "rsync",
        rsync__exclude: [".vagrant/", ".git/"]

      # Phase 1: install container runtime
      if name.start_with?("rocky")
        machine.vm.provision "shell", inline: PROVISION_RHEL
      else
        machine.vm.provision "shell", inline: PROVISION_DEBIAN
      end
    end
  end
end
