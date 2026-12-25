#!/usr/bin/env bash
# Raspberry Pi OS setup: Mosquitto + the SmartRoom-Hub service.
# Usage: ./deploy/install.sh   (asks for sudo itself)
set -euo pipefail

if [[ $EUID -eq 0 ]]; then
  echo "Run this as a normal user; the script asks for sudo itself." >&2
  exit 1
fi

root="$(cd "$(dirname "$0")/.." && pwd)"
if [[ "$root" == *" "* ]]; then
  echo "The folder path must not contain spaces: $root" >&2
  exit 1
fi
config="$root/hub/config.json"

sudo apt-get update
sudo apt-get install -y mosquitto mosquitto-clients python3-venv
python3 -m venv "$root/.venv"
"$root/.venv/bin/pip" install -q -r "$root/hub/requirements.txt"

if [[ ! -f "$config" ]]; then
  password="$(python3 -c 'import secrets; print(secrets.token_urlsafe(12))')"
  (umask 077; sed "s/YOUR_MQTT_PASSWORD/$password/" "$root/hub/config.example.json" > "$config")
fi
password="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["mqtt_password"])' "$config")"
user="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["mqtt_user"])' "$config")"

sudo touch /etc/mosquitto/smartroom.passwd
sudo mosquitto_passwd -b /etc/mosquitto/smartroom.passwd "$user" "$password"
sudo chown mosquitto: /etc/mosquitto/smartroom.passwd
sudo chmod 600 /etc/mosquitto/smartroom.passwd
sudo cp "$root/deploy/smartroom.conf" /etc/mosquitto/conf.d/smartroom.conf
sudo systemctl enable mosquitto
sudo systemctl restart mosquitto

sudo tee /etc/systemd/system/smartroom-hub.service >/dev/null <<UNIT
[Unit]
Description=SmartRoom-Hub
After=network-online.target mosquitto.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$root/hub
ExecStart=$root/.venv/bin/python main.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable smartroom-hub
sudo systemctl restart smartroom-hub

address="$(hostname -I | awk '{print $1}')"
echo
echo "Dashboard:      http://$address:8080"
echo "For secrets.h:  MQTT_HOST $address | MQTT_USER $user | MQTT_PASSWORD $password"
