#!/bin/zsh
# Round2: check Kai after a guest session (30 Nov 2026). Reads only. Filters the recorder's log ON the TV (fixed-text search,
# fast), copies only the small result + raw remote presses to Kai's folder: session-<time>/.
cd ~/round2-tv || exit 1
DIR=tvs/Smart_TV_Pro-480870B80A8064087
STAMP=$(date +%Y%m%d-%H%M%S)
D="$DIR/session-$STAMP"; mkdir -p "$D"
pwsh ./round2tv.ps1 connect kai >/dev/null
T="$(head -1 tv_target | tr -cd '0-9.:')"
A=(./platform-tools/adb -s "$T")
R=/data/local/tmp/r2rec
$A shell 'for p in $(pidof grep); do kill $p; done; echo leftover searches stopped'
echo "$(date +%T) filtering..."
$A shell "cd $R; rm -f /data/local/tmp/r2filtered.txt; for f in \$(ls log.txt* | sort -r); do grep -F -e doFreeze -e 'is killing package record' -e sg.round2 -e am_anr -e 'ANR in' -e KeyEventDispatcher -e 'Timeout waiting' -e 'dispatching timed out' -e AccessibilityInputFilter -e '_down,' -e am_proc_died -e am_kill -e am_crash -e HidHost -e lowmemorykiller -e wm_set_resumed_activity \$f >> /data/local/tmp/r2filtered.txt; done; wc -l /data/local/tmp/r2filtered.txt"
echo "$(date +%T) copying..."
$A pull /data/local/tmp/r2filtered.txt "$D/filtered.txt"
$A pull $R/keys.txt "$D/keys.txt"
$A pull $R/sync.txt "$D/sync.txt"
$A shell "uptime; date; head -c 40 $R/\$(ls $R | grep log.txt | sort -r | head -1)" > "$D/now.txt"
ls -la "$D"
echo "$(date +%T) Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null
