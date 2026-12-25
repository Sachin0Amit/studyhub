PW Lecture Player
=================

This folder is a small helper used by PW-*.xlsx.

Start it once (leave the terminal open, or run it in the background):

    ./start.sh
    # or: python3 server.py --port 8765

Then open:

    http://localhost:8765/player.html?folder=<folder>&rendition=720

The workbook's "Player Link" column already points to this address.  If the
links say "connection refused", the player server is not running: run
./start.sh and reload the workbook link.

Why a local helper?
- PW's video files are HLS streams that need a short-lived guest token and a
  playlist rewrite.  The helper talks to PW's official signing API, renews the
  guest token automatically, and serves the stream on localhost so the browser
  can play it without CORS or mixed-content problems.
- No files are modified outside this folder.  No video data is stored.
