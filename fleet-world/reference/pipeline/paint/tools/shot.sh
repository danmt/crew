#!/bin/sh
# shot.sh out.png "query" [page]  -> headless chrome (swiftshader) screenshot of paint/www/<page>?query
S=/home/claude/droids
H=$(ls -d ~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell | tail -1)
P=${3:-lineup.html}
W=$(echo "$2" | sed -n 's/.*w=\([0-9]*\).*/\1/p'); W=${W:-1600}; HH=$(echo "$2" | sed -n 's/.*&h=\([0-9]*\).*/\1/p'); HH=${HH:-900}
rm -f "$1"
for k in 1 2 3; do
  LD_LIBRARY_PATH=$S/libs/usr/lib/x86_64-linux-gnu timeout 200 $H --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader \
    --hide-scrollbars --virtual-time-budget=40000 --window-size=$W,$HH --screenshot="$1" "http://127.0.0.1:8831/$P?$2" >/dev/null 2>&1
  [ -s "$1" ] && break
done
