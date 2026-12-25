#!/bin/sh
# Start the local PW lecture player on http://localhost:8765
cd "$(dirname "$0")" || exit 1
exec python3 server.py --port 8765
