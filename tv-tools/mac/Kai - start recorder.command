#!/bin/zsh
# Round2: start a quiet recorder ON Kai's TV (30 Nov 2026): raw remote presses + the TV's own log, until the TV restarts.
# Nothing else changes. Collect with "Kai - collect recording". Run again to start a fresh recording.
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null || exit 1
T="$(head -1 tv_target | tr -cd '0-9.:')"
A=(./platform-tools/adb -s "$T")
R=/data/local/tmp/r2rec
$A shell "mkdir -p $R"
$A shell "for f in $R/*.pid; do [ -f \$f ] && kill \$(cat \$f); done; rm -f $R/*"
$A shell "nohup getevent -lt > $R/keys.txt 2>&1 < /dev/null & echo \$! > $R/keys.pid"
$A shell "nohup sh -c 'while true; do echo SYNC \$(date +%Y-%m-%d_%H:%M:%S) \$(cat /proc/uptime); sleep 30; done' > $R/sync.txt 2>&1 < /dev/null & echo \$! > $R/sync.pid"
$A shell "nohup logcat -v threadtime -f $R/log.txt -r 8192 -n 24 > /dev/null 2>&1 < /dev/null & echo \$! > $R/log.pid"
sleep 4
echo "--- recorder:"
$A shell "for f in $R/*.pid; do p=\$(cat \$f); echo \$f \$p \$(cat /proc/\$p/cmdline | tr '\\0' ' '); done; ls -la $R"
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
