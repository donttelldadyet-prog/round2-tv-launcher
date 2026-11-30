#!/bin/zsh
# Round2: update Kai to Round2 Home 1.0.290 (menu crash fix), restart the TV, start the recorder again (30 Nov 2026,
# owner: "do it for me as well as the restart"). Writes everything to update-<time>.txt in Kai's folder.
cd ~/round2-tv || exit 1
DIR=tvs/Smart_TV_Pro-480870B80A8064087
OUT="$DIR/update-$(date +%Y%m%d-%H%M%S).txt"
exec > >(tee "$OUT") 2>&1
URL=https://github.com/donttelldadyet-prog/round2-tv-launcher/releases/download/v1.0.290/round2-home.apk
SUM=d2a48972c4b74b8bf14d0afb17094864b030be83ee31f2ffdc0a683076deec7d
APK=apk/round2-home-1.0.290.apk
echo "== $(date) download"
[ -f "$APK" ] || curl -fsSL -o "$APK" "$URL" || { echo "DOWNLOAD FAILED"; exit 1; }
got=$(shasum -a 256 "$APK" | cut -d' ' -f1)
[ "$got" = "$SUM" ] || { echo "CHECKSUM MISMATCH $got"; exit 1; }
echo "checksum ok"
pwsh ./round2tv.ps1 connect kai >/dev/null || { echo "CONNECT FAILED"; exit 1; }
T="$(head -1 tv_target | tr -cd '0-9.:')"
A=(./platform-tools/adb -s "$T")
echo "== before: $($A shell dumpsys package sg.round2.tvhome | grep -m1 versionName)"
echo "== $(date) install"
$A install -r "$APK"
echo "== after: $($A shell dumpsys package sg.round2.tvhome | grep -m1 versionName)"
echo "== $(date) restart"
$A reboot
sleep 45
ok=""
for i in {1..40}; do
  ./platform-tools/adb connect "$T" >/dev/null 2>&1
  [ "$($A shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ] && { ok=1; break; }
  sleep 5
done
[ -n "$ok" ] || { echo "TV DID NOT COME BACK within ~4 min"; exit 1; }
echo "== $(date) TV is back; waiting 60 s for Round2 to start"
sleep 60
R=/data/local/tmp/r2rec
$A shell "mkdir -p $R"
$A shell "for f in $R/*.pid; do [ -f \$f ] && kill \$(cat \$f) 2>/dev/null; done; rm -f $R/*"
$A shell "nohup getevent -lt > $R/keys.txt 2>&1 < /dev/null & echo \$! > $R/keys.pid"
$A shell "nohup sh -c 'while true; do echo SYNC \$(date +%Y-%m-%d_%H:%M:%S) \$(cat /proc/uptime); sleep 30; done' > $R/sync.txt 2>&1 < /dev/null & echo \$! > $R/sync.pid"
$A shell "nohup logcat -v threadtime -f $R/log.txt -r 8192 -n 24 > /dev/null 2>&1 < /dev/null & echo \$! > $R/log.pid"
sleep 3
echo "== recorder:"; $A shell "for f in $R/*.pid; do p=\$(cat \$f); echo \$f \$p \$(cat /proc/\$p/cmdline | tr '\\0' ' '); done"
echo "== state:"
$A shell 'echo "uptime: $(uptime)"; echo "version: $(dumpsys package sg.round2.tvhome | grep -m1 versionName)"; echo "freezer prop: $(getprop persist.sys.freeze)"; echo "accessibility: $(settings get secure enabled_accessibility_services)"; dumpsys accessibility | grep -E "Bound services|Crashed services"; ps -A -o PID,NAME | grep -E "round2|tcl.guard"; pm list packages -d | grep -c . | sed "s/^/apps switched off: /"'
echo "== freezes since restart:"; $A shell 'logcat -d | grep -c "doFreeze [0-9]* pro"'
echo "== $(date) done"
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
