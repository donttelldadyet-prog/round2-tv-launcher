#!/bin/zsh
# Round2: try to switch off TCL's app freezer on Kai (30 Nov 2026, owner: "go ahead"). Undo: setprop persist.sys.freeze true
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null || exit 1
T="$(head -1 tv_target | tr -cd '0-9.:')"
A=(./platform-tools/adb -s "$T")
echo "before: persist.sys.freeze = $($A shell getprop persist.sys.freeze)"
$A shell 'setprop persist.sys.freeze false; echo "setprop exit code: $?"'
echo "after:  persist.sys.freeze = $($A shell getprop persist.sys.freeze)"
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
