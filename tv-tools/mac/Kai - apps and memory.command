#!/bin/zsh
# Round2: list Kai's apps and how much memory each uses (30 Nov 2026). Reads only, changes nothing.
cd ~/round2-tv || exit 1
pwsh ./round2tv.ps1 connect kai >/dev/null
T="$(head -1 tv_target | tr -cd '0-9.:')"
OUT="tvs/Smart_TV_Pro-480870B80A8064087/apps-$(date +%Y%m%d-%H%M%S).txt"
A=./platform-tools/adb
{
echo "=== memory by app"; $A -s "$T" shell 'dumpsys meminfo' | sed -n '/Total PSS by process/,/Total PSS by OOM/p' | head -60
echo "=== memory"; $A -s "$T" shell 'grep -E "MemTotal|MemAvailable|SwapTotal|SwapFree" /proc/meminfo'
echo "=== animations"; $A -s "$T" shell 'settings get global window_animation_scale; settings get global transition_animation_scale; settings get global animator_duration_scale'
echo "=== screensaver"; $A -s "$T" shell 'settings get secure screensaver_enabled; settings get secure screensaver_components; settings get system screen_off_timeout'
echo "=== disabled apps"; $A -s "$T" shell 'pm list packages -d' | sort
echo "=== enabled third-party apps"; $A -s "$T" shell 'pm list packages -e -3' | sort
echo "=== enabled system apps"; $A -s "$T" shell 'pm list packages -e -s' | sort
} > "$OUT" 2>&1
echo "Saved: $OUT"
echo "Done - you can close this window."
./platform-tools/adb kill-server 2>/dev/null   # stop adb in the background so Terminal can quit
