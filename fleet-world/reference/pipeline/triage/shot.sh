#!/bin/sh
# shot.sh out.png "query"   -> headless chromium screenshot of preview.html?query
S=$(cd "$(dirname "$0")/.." && pwd)
H=~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
W=$(echo "$2" | sed -n 's/.*w=\([0-9]*\).*/\1/p'); W=${W:-520}; HH=$(echo "$2" | sed -n 's/.*h=\([0-9]*\).*/\1/p'); HH=${HH:-620}
LD_LIBRARY_PATH=$S/libs/usr/lib/x86_64-linux-gnu timeout 60 $H --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
  --hide-scrollbars --virtual-time-budget=15000 --window-size=$W,$HH --screenshot="$1" "http://127.0.0.1:8765/preview.html?$2" >/dev/null 2>&1
