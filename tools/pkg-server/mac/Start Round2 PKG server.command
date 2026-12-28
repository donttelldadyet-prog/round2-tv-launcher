#!/bin/bash
# Round2 PKG server (Mac) - double-click to start. Keep this Terminal window open while PS4s install games.
cd "$(dirname "$0")"
if [ ! -d /Volumes/share/sda1 ]; then
  echo "Connecting the router drive (smb://192.168.0.1/share) ..."
  open "smb://192.168.0.1/share"
  for i in $(seq 1 30); do [ -d /Volumes/share/sda1 ] && break; sleep 2; done
  [ -d /Volumes/share/sda1 ] || echo "The router drive isn't connected yet - connect it in Finder (Cmd+K, smb://192.168.0.1), then press Scan again on the page."
fi
if ! command -v python3 >/dev/null 2>&1; then echo "python3 is missing: run  xcode-select --install  once, then start this again."; read -r; exit 1; fi
exec python3 Round2-PKG-Server.py
