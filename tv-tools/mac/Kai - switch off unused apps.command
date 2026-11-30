#!/bin/zsh
# Round2: switch off unused background apps on Kai (30 Nov 2026). Undo: pwsh ~/round2-tv/round2tv.ps1 undo
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai || exit 1
pwsh ./round2tv.ps1 backup
pwsh ./round2tv.ps1 cleanup ./cleanup-tcl-kai-2.txt
T="$(head -1 tv_target | tr -cd '0-9.:')"
echo "--- switched off now:"; ./platform-tools/adb -s "$T" shell 'pm list packages -d'
echo "--- memory free:"; ./platform-tools/adb -s "$T" shell 'grep MemAvailable /proc/meminfo'
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
