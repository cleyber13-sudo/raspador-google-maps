#!/usr/bin/env bash
# Instala ou atualiza o raspador numa VPS Ubuntu/Debian. Rodar como root, de qualquer pasta:
#   bash SDR_Bot/deploy/instalar_vps.sh
# Não mexe no nginx nem no banco: veja DEPLOY.md para esses passos.
set -euo pipefail
cd "$(dirname "$0")/.."   # pasta SDR_Bot

echo "== Pacotes do sistema (Xvfb e Google Chrome)"
if ! command -v Xvfb >/dev/null || ! command -v google-chrome >/dev/null; then
    apt-get update -qq
    apt-get install -y -qq xvfb wget python3-venv fonts-liberation >/dev/null
    if ! command -v google-chrome >/dev/null; then
        wget -q -O /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
        apt-get install -y -qq /tmp/chrome.deb >/dev/null
        rm -f /tmp/chrome.deb
    fi
fi
google-chrome --version

echo "== Python (venv)"
[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q --upgrade pip
venv/bin/pip install -q -r requirements.txt

echo "== Front-end"
(cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build)

[ -f .env ] || { cp .env.example .env; chmod 600 .env; echo "!! Criei o .env a partir do exemplo: preencha as chaves."; }

echo "== PM2"
if pm2 describe raspador >/dev/null 2>&1; then
    pm2 restart deploy/ecosystem.config.cjs --update-env
else
    pm2 start deploy/ecosystem.config.cjs
fi
pm2 save
echo "Pronto."
