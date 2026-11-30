#!/bin/zsh
# Round2: deep probe part 2 on Kai (30 Nov 2026). Reads only, changes nothing.
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null || exit 1
T="$(head -1 tv_target | tr -cd '0-9.:')"
A=(./platform-tools/adb -s "$T")
OUT="tvs/Smart_TV_Pro-480870B80A8064087/probe2-$(date +%Y%m%d-%H%M%S).txt"
echo "Reading Kai..."
{
echo "=== log 17:46:30-17:47:20 (the menu crash)"; $A shell 'logcat -b all -d -v threadtime' | awk '$2>="17:46:30" && $2<="17:47:20"' | grep -vE "HWC_VIDEO|Looper|TGuardMemoryManagerEventReceiver" | head -600
echo "=== crash reports"; $A shell 'dumpsys dropbox --print data_app_crash' | head -150
echo "=== tguard service"; $A shell 'dumpsys tguard' | head -200
echo "=== freezer: every freeze/unfreeze since restart"; $A shell 'logcat -b all -d -v threadtime' | grep -E "FreezeManager|doFreeze|unFreeze|thaw|sikp freeze|skip freeze" | tail -150
echo "=== tmp folder test"; $A shell 'id; ls -ld /data/local /data/local/tmp; mkdir /data/local/tmp/r2test && echo MKDIR_OK; ls -ld /data/local/tmp/r2test; rmdir /data/local/tmp/r2test; df -h /data/local/tmp'
} > "$OUT" 2>&1
echo "Saved: $OUT"
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
