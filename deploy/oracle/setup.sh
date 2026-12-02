#!/usr/bin/env bash
# One-time setup for a fresh Oracle Cloud Ubuntu VM (Ampere A1 / ARM).
# Copy it to the VM and run:  bash setup.sh
set -euo pipefail

echo "==> Installing Docker, rsync and firewall tools"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl rsync iptables-persistent
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker

echo "==> Opening ports 80 and 443"
# Oracle's Ubuntu images reject everything except SSH in iptables, on top of
# the VCN security list. Insert the rules before that final REJECT.
for port in 80 443; do
  if ! sudo iptables -C INPUT -m state --state NEW -p tcp --dport "$port" -j ACCEPT 2>/dev/null; then
    sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport "$port" -j ACCEPT
  fi
done
sudo netfilter-persistent save

echo "==> Adding 4 GB of swap as a safety net for image builds"
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo "/swapfile none swap sw 0 0" | sudo tee -a /etc/fstab >/dev/null
fi

mkdir -p ~/finsentix

echo
echo "Done. The server is ready for the Deploy API workflow."
echo "Public IP: $(curl -fsS https://ifconfig.me || echo 'see the Oracle console')"
