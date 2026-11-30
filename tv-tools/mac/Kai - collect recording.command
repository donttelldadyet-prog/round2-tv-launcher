#!/bin/zsh
# Round2: copy Kai's recorder files (raw remote presses + TV log) to this Mac (30 Nov 2026). Changes nothing on the TV.
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null || exit 1
T="$(head -1 tv_target | tr -cd '0-9.:')"
D="tvs/Smart_TV_Pro-480870B80A8064087/recording-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$D"
./platform-tools/adb -s "$T" pull /data/local/tmp/r2rec/. "$D"
./platform-tools/adb -s "$T" shell 'date; cat /proc/uptime' > "$D/collected-at.txt"
./platform-tools/adb -s "$T" shell 'cd /data/local/tmp/r2rec; for f in *.pid; do p=$(cat $f); echo "$f $p $(cat /proc/$p/cmdline 2>/dev/null | tr "\\0" " ")"; done' >> "$D/collected-at.txt"
ls -la "$D"
echo "Saved in $D"
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
