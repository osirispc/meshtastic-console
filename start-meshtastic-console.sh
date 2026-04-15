#!/usr/bin/env bash
set -e

pkill -f 'meshtastic.*ttyUSB0' || true
pkill -f '/home/osirisortiz/projects/meshtastic-console/app.py' || true

source /home/osirisortiz/meshtastic-web-venv/bin/activate
python /home/osirisortiz/projects/meshtastic-console/app.py