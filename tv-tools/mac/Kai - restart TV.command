#!/bin/zsh
# Round2: restart Kai's TV (30 Nov 2026 - so the switched-off TCL Safety Guard actually stops). Takes about a minute.
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai || exit 1
./platform-tools/adb -s "$(head -1 tv_target | tr -cd '0-9.:')" reboot
echo "Kai's TV is restarting - give it about a minute."
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
