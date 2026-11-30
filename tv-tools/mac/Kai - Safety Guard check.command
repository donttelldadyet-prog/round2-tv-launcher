#!/bin/zsh
# Round2: show whether TCL Safety Guard is off on Kai's TV and whether it is still closing apps (30 Nov 2026).
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai
T="$(head -1 tv_target | tr -cd '0-9.:')"
pwsh ./round2tv.ps1 tguard
echo "--- TV up since:"; ./platform-tools/adb -s "$T" shell 'uptime'
echo "--- apps Safety Guard closed since the restart (count):"
./platform-tools/adb -s "$T" shell 'logcat -d -v time | grep -c "is killing package record"'
echo "--- last ones:"
./platform-tools/adb -s "$T" shell 'logcat -d -v time | grep -E "is killing package record|KillHandler.*prepare to kill" | tail -8'
echo "--- Round2 helper / guard processes:"
./platform-tools/adb -s "$T" shell 'ps -A -o PID,USER,NAME | grep -E "guard"'
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
