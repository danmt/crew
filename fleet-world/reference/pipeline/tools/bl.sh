#!/bin/sh
D=$(dirname "$(readlink -f "$0")")
export LD_LIBRARY_PATH="$D/libs/usr/lib/x86_64-linux-gnu:$D/libs/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
exec "$D/blender-4.2.3-linux-x64/blender" "$@"
