#!/bin/zsh
# Round2: switch TCL Safety Guard off on Kai's TV (30 Nov 2026). Undo: pwsh ~/round2-tv/round2tv.ps1 tguard on
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai && pwsh ./round2tv.ps1 tguard off
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
