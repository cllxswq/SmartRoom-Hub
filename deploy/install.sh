#!/usr/bin/env bash
# Raspberry Pi OS kurulumu: Mosquitto + SmartRoom-Hub servisi.
# Kullanım: ./deploy/install.sh   (sudo'yu kendisi ister)
set -euo pipefail

if [[ $EUID -eq 0 ]]; then
  echo "Normal kullanıcıyla çalıştır, sudo'yu betik kendisi ister." >&2
  exit 1
fi

root="$(cd "$(dirname "$0")/.." && pwd)"
if [[ "$root" == *" "* ]]; then
  echo "Klasör yolunda boşluk olmasın: $root" >&2
  exit 1
fi
config="$root/hub/config.json"

sudo apt-get update
sudo apt-get install -y mosquitto mosquitto-clients python3-venv
python3 -m venv "$root/.venv"
"$root/.venv/bin/pip" install -q -r "$root/hub/requirements.txt"

if [[ ! -f "$config" ]]; then
  password="$(python3 -c 'import secrets; print(secrets.token_urlsafe(12))')"
  (umask 077; sed "s/BURAYA_MQTT_SIFRESI/$password/" "$root/hub/config.example.json" > "$config")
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
echo "Panel:            http://$address:8080"
echo "secrets.h için:   MQTT_HOST $address | MQTT_USER $user | MQTT_PASSWORD $password"
