#!/usr/bin/env bash
# Persiapan server Oracle Cloud Always Free (Ubuntu 22.04/24.04)
# Jalankan sebagai user yang punya sudo (ubuntu):
#   bash setup-server.sh
set -euo pipefail

echo "== 1/4 Memperbarui paket =="
sudo apt-get update -y
sudo apt-get upgrade -y
sudo apt-get install -y ca-certificates curl ufw

echo "== 2/4 Memasang Docker (repo resmi) =="
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update -y
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"

echo "== 3/4 Firewall (ufw) =="
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP  (Caddy/domain, opsional)
sudo ufw allow 443/tcp   # HTTPS (Caddy/domain, opsional)
sudo ufw allow 8000/tcp  # Aplikasi Parkir AI langsung; hapus baris ini kalau sudah pakai Caddy
sudo ufw --force enable

echo "== 4/4 Selesai =="
echo "Jalankan 'newgrp group' atau logout-login agar grup docker aktif."
echo "Selanjutnya: buka http://IP-ANDA:8000 setelah 'docker compose up -d --build'."
