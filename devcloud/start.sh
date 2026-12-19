#!/bin/sh
# Live demo entry point (InterSystems Developer Cloud): start SCO, install Giftline into it
# with the same install.py as the local edition, then serve the control tower on $PORT.
# The control tower takes the public web port (52773); IRIS's own web server moves to 52774.
set -e
cd /app
iris start IRIS quietly
export PATH=/app/devcloud/bin:$PATH
export GIFTLINE_IRIS_HTTP=http://127.0.0.1:52774
echo "Installing Giftline Command into SCO..."
python3 install.py
set -a; . /app/.env; set +a
export IRIS_URL=http://127.0.0.1:52774 PORT="${PORT:-52773}"
exec python3 -B /app/service/control_tower.py
