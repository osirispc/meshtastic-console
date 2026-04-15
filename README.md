# Meshtastic Cyberdeck Console

A Flask-based local web console for a Meshtastic node connected to the cyberdeck.

## Current features
- Live node table
- Cyberdeck terminal styling
- Broadcast/direct message form
- Rolling system event log
- Rolling in-memory recent message panel
- Serial connection to Meshtastic radio on `/dev/ttyUSB0`

## Project location
Built and run on the cyberdeck under:

`/home/osirisortiz/projects/meshtastic-console`

## Runtime
The app uses a Python virtual environment created outside the repo:

`/home/osirisortiz/meshtastic-web-venv`

## Start
```bash
/home/osirisortiz/projects/meshtastic-console/start-meshtastic-console.sh
