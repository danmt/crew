# Dense variant (about 3x the baseline triangles)

S = /home/claude/tmp/claude-1000/-home-claude/1ac8234d-74ed-4dd1-9e04-17517a31464c/scratchpad, D = $S/variants/dense.
The scripts are copies in D/scripts. The originals in $S/scripts were not touched.

## Commands (one Blender process at a time)
    $S/bl.sh -b --python D/scripts/cleanup.py   -- $S/models/tripo_v25.glb D/clean.blend 30000 2048 -90 -1
    $S/bl.sh -b --python D/scripts/rig.py       -- D/clean.blend D/rigged.blend
    $S/bl.sh -b --python D/scripts/bake_maps.py -- D/rigged.blend D/maps 2048
    $S/bl.sh -b --python D/scripts/build.py     -- 10 D/dense_scarred.blend D/render/D10 700 520
    $S/bl.sh -b --python D/scripts/export_dense.py -- D/dense_scarred.blend D/dense_noanim.blend D/dense.glb
    $S/bl.sh -b --python D/scripts/joint_test.py -- D/dense_scarred.blend D/render/jt ; python3 D/scripts/joint_sheet.py D/render/jt

## Changes to the copied scripts
- build.py opens D/rigged.blend, loads maps from D/maps, and reads src_Color.jpg from $S/scars/maps (read-only).
- loops.py: the stencil.npy path now resolves to $S/scars/maps.
- rig.py (DENSE FIX): after capping, each cap fan and each holes_fill face is turned to face away from its own part's
  centroid. At 30k, the fan-winding heuristic left a cap on the left foot facing inward. It showed as a magenta sliver
  across the foot top even at rest. 10 of 95 cap groups were flipped. The bones, the split and the skinning are unchanged.
- New scripts: export_dense.py (strips actions, resets the pose to quaternion identity, saves, exports GLB with skins
  and no animations), plus inspect.py, cmp_bones.py, probe.py and nonrigid.py for checks.
  fix_normals.py was tried and dropped (its per-island recalc was unstable).

## Triangle counts
| stage | dense | baseline |
|---|---|---|
| Tripo source | 339,138 | 339,138 |
| cleanup (decimate) | 30,000 | 8,000 |
| rig (feet, caps 3,335, 22 plugs) | 35,223 | 11,296 |
| final, scarred | **36,687** (18,533 verts) | 12,755 |
Ratio: 2.88x.

## Files
| file | dense | baseline |
|---|---|---|
| dense_noanim.blend | 11.2 MB | 8.6 MB (baseline_noanim.blend) |
| dense.glb | 12.07 MB (gzip -9: 8.0 MB) | 7.95 MB re-exported with the same exporter (gzip: 6.6 MB) |
| of which PNG texture | 6.16 MB | 6.07 MB |
| of which geometry + skin | 5.89 MB | 1.86 MB |
No Draco or meshopt compression is applied. Geometry would compress a lot with either.
(D/baseline_sameexport.glb is that baseline re-export, kept for comparison.)

## Checks
- The Armature has the same 27 mixamorig: bones as the baseline. Heads, tails and parents are identical (max diff 0.0).
  Z-up, 1.8 m, faces -Y, mesh "ClaudeDroid", 27 vertex groups, rigid weights (1.0 on one bone).
  One loose, unused vertex has no group. The baseline has the same one at the same spot.
- All ten scar loops applied with no ray misses. Notes: chip 4.8%, nick 0.9%, stencil 296 cells, bite vertex delta 57,
  core hot faces 21. Every closeup matches the baseline placement (render/cmp_c*.png shows baseline on the left, dense on the right).
  No placement fixes were needed.
- Joint test, all 32 tests x 3 views (jointtest/sheet_*.png): no new tears compared with render/jt5. The foot-top sliver
  is fixed. The remaining small magenta specks are interior backfaces of the Tripo shell that show in deep bends
  (under the pauldrons, wrist and palm at Hand X+-70, ankle at Foot X40). The baseline sheets show the same class, often larger.

## Visual verdict
- Full body at 700 px (render/cmp_v*.png): nearly indistinguishable. Silhouettes of the hands, visor and core ring are
  slightly cleaner. Nothing reads as better at normal viewing distance.
- Closeups (about 0.4 m frame): the dense mesh is somewhat crisper. The core rim is rounder, the neck rings are better
  defined, the head dome and grille are smoother, and the pauldron edges are less chunky. More small Glow-material
  triangles show around the pauldron edges and under the arm (texel-classified glow faces). The glow kit replaces those.
- In short, about 3.2x the geometry bytes (+4 MB raw GLB) buys a small closeup gain and almost nothing at full-body
  distance. The flat-shaded low-poly look is about the same, so the baseline is the better trade unless the camera gets close.
