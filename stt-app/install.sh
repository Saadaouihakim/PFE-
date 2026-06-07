#!/bin/bash
set -e
APP="/opt/stt-app"
echo "=== Installation STT App ==="

sudo apt-get install -q -y python3-venv python3-dev gcc

sudo mkdir -p "$APP"
sudo rsync -a --exclude='.git' --exclude='__pycache__' . "$APP/"
sudo chown -R asterisk:asterisk "$APP"

sudo -u asterisk python3 -m venv "$APP/venv"
sudo -u asterisk "$APP/venv/bin/pip" install -q -r "$APP/requirements.txt"

BACKUP="/etc/asterisk/backup_$(date +%Y%m%d_%H%M%S)"
sudo mkdir -p "$BACKUP"
for f in pjsip.conf extensions.conf http.conf ari.conf rtp.conf; do
    [ -f /etc/asterisk/$f ] && sudo cp /etc/asterisk/$f "$BACKUP/" || true
done
sudo cp asterisk_config/*.conf /etc/asterisk/

[ ! -f "$APP/.env" ] && sudo cp "$APP/.env.example" "$APP/.env" && sudo chown asterisk:asterisk "$APP/.env"

sudo tee /etc/systemd/system/stt-app.service > /dev/null << UNIT
[Unit]
Description=STT App — Asterisk ARI + Vosk
After=network.target asterisk.service

[Service]
Type=simple
User=asterisk
WorkingDirectory=$APP
EnvironmentFile=$APP/.env
ExecStart=$APP/venv/bin/python main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload

echo ""
echo "=== Terminé ==="
echo "1. Colab → exécuter les 5 cellules → copier l'URL ngrok"
echo "2. sudo nano $APP/.env       ← coller VOSK_WS_URL + ARI_PASSWORD"
echo "3. sudo asterisk -rx 'core reload'"
echo "4. sudo systemctl enable --now stt-app"
echo "5. sudo journalctl -fu stt-app"
echo "6. Appeler le 100 depuis Zoiper"
