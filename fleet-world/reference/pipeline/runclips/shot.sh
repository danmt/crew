#!/bin/sh
# shot.sh out.png W H "query" : screenshot of runclips/www/review.html (server: python3 -m http.server 8797 in /home/claude/droids)
S=/home/claude/droids
H=~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
LD_LIBRARY_PATH=$S/libs/usr/lib/x86_64-linux-gnu timeout 180 $H --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
  --hide-scrollbars --virtual-time-budget=${VT:-40000} --window-size=$2,$3 --screenshot="$1" "http://127.0.0.1:8797/runclips/www/review.html?$4" 2>&1 | grep -iE "uncaught|error" | grep -v -i "gpu\|dbus\|sandbox" | head -5
