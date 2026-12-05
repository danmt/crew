#!/bin/sh
# stshot.sh out.png W H "hash/query" : screenshot of the station page served on 8773
S=$(cd "$(dirname "$0")" && pwd)
H=~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
LD_LIBRARY_PATH=$S/libs/usr/lib/x86_64-linux-gnu timeout ${TO:-120} $H --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
  --hide-scrollbars --virtual-time-budget=${VT:-30000} --window-size=$2,$3 --screenshot="$1" "http://127.0.0.1:8773/test.html$5$4" 2>&1 | grep -iE "error|uncaught" | head -5
