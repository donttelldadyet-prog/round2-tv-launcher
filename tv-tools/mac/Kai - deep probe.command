#!/bin/zsh
# Round2: deep probe of Kai's remote/Home-button problem (30 Nov 2026).
# Part 1 reads the TV's state into probe-<time>.txt (changes nothing).
# Part 2 starts a quiet recorder ON the TV (raw remote presses + the TV's log) that runs until the TV restarts,
# so the next time the remote jumps it is caught as it happens. Collect it with "Kai - collect recording".
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null || exit 1
T="$(head -1 tv_target | tr -cd '0-9.:')"
A=(./platform-tools/adb -s "$T")
DIR=tvs/Smart_TV_Pro-480870B80A8064087
OUT="$DIR/probe-$(date +%Y%m%d-%H%M%S).txt"
echo "Reading Kai (about a minute)..."
{
echo "=== time"; date; $A shell 'date; cat /proc/uptime; uptime'
echo "=== build"; $A shell 'getprop ro.product.model; getprop ro.build.fingerprint; getprop ro.build.version.incremental'
echo "=== round2 processes"; $A shell 'ps -A -o PID,USER,S,PRI,NI,PCY,WCHAN,NAME | grep -E "round2|tcl.guard|PID"'
for p in $($A shell 'pidof sg.round2.tvhome sg.round2.tvhome:guard' | tr -d '\r'); do
  echo "--- pid $p status/cgroup"; $A shell "grep -E 'Name|State|VmRSS|voluntary' /proc/$p/status; cat /proc/$p/cgroup; cat /proc/$p/oom_score_adj"
done
echo "=== freezer cgroups"; $A shell 'ls /sys/fs/cgroup/ 2>&1; ls /dev/freezer 2>&1; cat /sys/fs/cgroup/freezer/*/tasks 2>/dev/null | head; find /sys/fs/cgroup /dev -maxdepth 3 -iname "*freez*" 2>/dev/null | head -20'
echo "=== activity: round2 process records"; $A shell 'dumpsys activity processes sg.round2.tvhome' | head -80
echo "=== accessibility"; $A shell 'dumpsys accessibility' | head -80
echo "=== input (devices, repeat, dispatcher)"; $A shell 'dumpsys input' | head -250
echo "=== bluetooth"; $A shell 'dumpsys bluetooth_manager' | grep -iE "name|address|connected|state|rssi|hid|remote|profile" | head -60
echo "=== TCL / freezer / kill properties"; $A shell 'getprop' | grep -iE "freez|kill|guard|lmk|memory|tcl\.(perf|mem|boost|opt)|tguard|whitelist" | head -80
echo "=== TCL / freezer settings"; $A shell 'settings list global; settings list system; settings list secure' | grep -iE "freez|kill|guard|tcl|boost|clean|auto_start|autostart|memory" | head -80
echo "=== system services with tcl/freeze/guard"; $A shell 'dumpsys -l' | grep -iE "tcl|freez|guard|rtk|realtek" 
echo "=== key settings"; $A shell 'settings get secure long_press_timeout; settings get secure multi_press_timeout; settings get secure accessibility_enabled; settings get secure enabled_accessibility_services'
echo "=== log: key/accessibility/freezer/kill lines since restart"
$A shell 'logcat -b all -d -v threadtime' | grep -iE "KeyEventDispatcher|AccessibilityInputFilter|InputDispatcher|key ?event|onKeyEvent|Timeout|freez|AppRecordListener|TclActivityManager|Killing|lowmemory|lmkd|HomeGuard|sg\.round2|restart_service|tguard|BluetoothHid|hidraw|ANR|Not responding|slow" | tail -400
} > "$OUT" 2>&1
echo "Saved: $OUT"

echo "Starting the recorder on Kai..."
$A shell 'cd /data/local/tmp/r2rec 2>/dev/null && for f in *.pid; do [ -f "$f" ] && kill $(cat "$f") 2>/dev/null; done; mkdir -p /data/local/tmp/r2rec; rm -f /data/local/tmp/r2rec/*'
$A shell 'cd /data/local/tmp/r2rec; nohup getevent -lt > keys.txt 2>&1 < /dev/null & echo $! > keys.pid'
$A shell 'cd /data/local/tmp/r2rec; nohup sh -c "while true; do echo \"SYNC \$(date +%Y-%m-%d_%H:%M:%S) \$(cat /proc/uptime)\"; sleep 30; done" > sync.txt 2>&1 < /dev/null & echo $! > sync.pid'
$A shell 'cd /data/local/tmp/r2rec; nohup logcat -v threadtime -f /data/local/tmp/r2rec/log.txt -r 4096 -n 9 > /dev/null 2>&1 < /dev/null & echo $! > log.pid'
sleep 3
echo "--- recorder running:"; $A shell 'cd /data/local/tmp/r2rec; for f in *.pid; do p=$(cat $f); echo "$f $p $(cat /proc/$p/cmdline 2>/dev/null | tr "\\0" " ")"; done; ls -la'
echo
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
