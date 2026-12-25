#!/bin/sh
# StudyHub launcher: PW-Player proxy (:8765) + StudyHub (:8899)
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import socket;socket.create_connection(('127.0.0.1',8765),timeout=1)" 2>/dev/null; then
  echo "Starting PW-Player helper on :8765 ..."
  nohup python3 ~/Downloads/PW-Player/server.py --port 8765 > /tmp/studyhub-pw8765.log 2>&1 &
  sleep 1
fi
echo "StudyHub: http://localhost:8899/   (Ctrl+C to stop)"
if [ "$1" = "--bg" ]; then
  nohup python3 server.py --port 8899 > /tmp/studyhub.log 2>&1 &
  echo "Started in background (log: /tmp/studyhub.log). PID $!"
  sleep 1
  xdg-open http://localhost:8899/ 2>/dev/null || true
else
  exec python3 server.py --port 8899
fi
