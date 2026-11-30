#!/bin/zsh
# Round2: stop adb's background helper on this Mac (it keeps running after the TV scripts). Safe – it starts again when needed.
cd ~/round2-tv || exit 1
./platform-tools/adb kill-server 2>/dev/null
pkill -x adb 2>/dev/null
echo "adb stopped. You can now quit Terminal with Cmd+Q."
