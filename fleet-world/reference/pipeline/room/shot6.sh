#!/bin/sh
# shot5.sh out.png W H "?query#hash" : screenshot of the v6 review page served on 8812
H=~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
LD_LIBRARY_PATH=/home/claude/droids/libs/usr/lib/x86_64-linux-gnu timeout ${TO:-150} $H --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
  --hide-scrollbars --virtual-time-budget=${VT:-25000} --window-size=$2,$3 --screenshot="$1" "http://127.0.0.1:8812/index.html$4" 2>&1 | grep -iE "error|uncaught" | head -5
