#!/bin/zsh
# Round2: snapshot of what keeps Kai's TV busy (30 Nov 2026). Reads only, changes nothing.
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null
T="$(head -1 tv_target | tr -cd '0-9.:')"
OUT="tvs/Smart_TV_Pro-480870B80A8064087/busy-$(date +%Y%m%d-%H%M%S).txt"
{
echo "=== uptime"; ./platform-tools/adb -s "$T" shell 'uptime; nproc; cat /proc/loadavg'
echo "=== top (3 rounds, 2 s apart)"; ./platform-tools/adb -s "$T" shell 'top -b -n 3 -d 2 -m 25 -o PID,USER,S,%CPU,%MEM,TIME+,ARGS'
echo "=== threads top"; ./platform-tools/adb -s "$T" shell 'top -H -b -n 1 -m 25 -o PID,TID,S,%CPU,NAME,CMD'
echo "=== waiting (D state) tasks"; ./platform-tools/adb -s "$T" shell 'ps -A -T -o PID,TID,S,WCHAN,NAME | grep " D " | head -40'
echo "=== memory"; ./platform-tools/adb -s "$T" shell 'cat /proc/meminfo | head -8; dumpsys meminfo | grep -A 30 "Total PSS by process" | head -32'
echo "=== storage"; ./platform-tools/adb -s "$T" shell 'df -h /data; cat /proc/pressure/io 2>/dev/null; cat /proc/pressure/cpu 2>/dev/null'
echo "=== cpu freq / temp"; ./platform-tools/adb -s "$T" shell 'for c in /sys/devices/system/cpu/cpu[0-9]*; do echo $c $(cat $c/cpufreq/scaling_cur_freq 2>/dev/null); done; cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null'
} > "$OUT" 2>&1
echo "Saved: $OUT"
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
