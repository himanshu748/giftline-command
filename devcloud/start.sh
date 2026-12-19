#!/bin/sh
# Live demo entry point (InterSystems Developer Cloud): start SCO, install Giftline into it
# with the same install.py as the local edition, then serve the control tower on $PORT.
set -e
cd /app
iris start IRIS quietly
export PATH=/app/devcloud/bin:$PATH
echo "Installing Giftline Command into SCO..."
python3 install.py
set -a; . /app/.env; set +a
export IRIS_URL=http://127.0.0.1:52773 PORT="${PORT:-8080}"
exec python3 -B /app/service/control_tower.py
