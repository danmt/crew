# Animation sources and licenses

All clips are retargeted (rotation transfer, `retarget.py`) from the **CMU Graphics Lab Motion Capture Database**
(http://mocap.cs.cmu.edu), using Bruce Hahne's Motionbuilder-friendly BVH conversion (cgspeed, 2010 release),
fetched from the GitHub mirror https://github.com/una-dinosauria/cmu-mocap (`data/<subject>/<subject>_<take>.bvh`).

License: CMU's terms are "This data is free for use in research and commercial projects worldwide" (the database
credits: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.").
The cgspeed BVH conversion is likewise released for free use (see `src/cmu_index/READMEFIRST.txt`). Commercial use OK; no
attribution legally required, but the credit line above is recommended.

Source frame numbers are 0-based BVH frame indices at 120 fps (BVH frame time 0.008333 s); output is 30 fps.

| Action | Source file (CMU take) | Description in CMU index | Source frames | Output | Notes |
|---|---|---|---|---|---|
| Run | 16_35.bvh | run/jog | 12-108 (one full L+R stride, looped, x2) | 48 f / 1.6 s, cyclic | loop crossfade 6 frames, root drift removed |
| Jump | 13_39.bvh | jump | 16-288 | 69 f / 2.3 s | in place (XY zeroed), vertical kept |
| Punch | 13_17.bvh | boxing | 320-470 (jab + cross), speed 0.8x | 48 f / 1.6 s | XY zeroed |
| Kick | 75_16.bvh | jump kick | 168-312, speed 0.9x | 41 f / 1.4 s | flying kick, run-up travel removed (XY zeroed) |
| CombatIdle | 13_17.bvh | boxing | 30-210 (guard stance sway) | 45 f / 1.5 s, cyclic | loop crossfade 10 frames |
| HitReact | 77_09.bvh | duck to avoid flying object | 215-500, speed 1.5x | 48 f / 1.6 s | flinch/duck-away reaction used as hit reaction |
| Death | 90_18.bvh | RugPullFall | 60-220, speed 0.8x (+8 hold frames) | 59 f / 2.0 s | falls backwards, ends lying on back |
| ChickenDance | 20_01.bvh | chicken dance (2 subjects - subject A) | 220-580, speed 1.1x | 83 f / 2.8 s | the squat-and-wiggle part; XY zeroed |

Other candidates were downloaded for evaluation and rejected (unused): 02_04, 02_05, 09_01, 14_01, 16_01, 16_03, 17_10, 18_15, 22_12,
56_03, 74_03, 74_04, 77_01, 77_03, 77_19, 79_08, 79_69, 79_73, 79_88, 79_94, 79_96, 85_07, 86_01, 90_05, 90_16, 90_17, 91_59, 13_26, 15_04 (all CMU, same license).

Nothing from non-commercial sets (e.g. Bandai Namco) was used. Quaternius / Mixamo were not used.
