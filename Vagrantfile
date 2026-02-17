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
