#!/bin/sh
# shot.sh out.png "query"  -> headless chrome (swiftshader WebGL) screenshot of www/lineup.html?query (retries once)
S=/home/claude/droids
H=~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
W=$(echo "$2" | sed -n 's/.*w=\([0-9]*\).*/\1/p'); W=${W:-520}; HH=$(echo "$2" | sed -n 's/.*&h=\([0-9]*\).*/\1/p'); HH=${HH:-620}
rm -f "$1"
for k in 1 2 3; do
  LD_LIBRARY_PATH=$S/libs/usr/lib/x86_64-linux-gnu timeout 150 $H --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
    --hide-scrollbars --virtual-time-budget=30000 --window-size=$W,$HH --screenshot="$1" "http://127.0.0.1:8793/lineup.html?$2" >/dev/null 2>&1
  [ -s "$1" ] && break
done
