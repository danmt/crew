#!/bin/sh
# v2 library: built against the simplified droid mesh (variants/simple2/L08_a.blend, copied to rig_v2.blend)
cd "$(dirname "$0")"
DEATH_HEADDROP=16,14 CLIPS=Idle,Walk,Death,Working OUT=anim4_library_v2.blend ../bl.sh -b rig_v2.blend --python build.py
