# Simple variant: clean, soft-edged Claude droid

## Method
This is a procedural hard-surface rebuild, not a remesh of Tripo. `build_simple.py` (one Blender run, about 20 s) builds
103 closed primitives on the baseline bone layout. It uses proportions from the baseline's per-bone bounding boxes and
details from the concept sheets (`gen/front_b.png`, `right.png`, `back.png`):

- **Chamfered prisms.** Most of the armour is a 2D profile extruded with 45-degree chamfer rings: the chest, the
  angular pauldrons, the thighs and shins, the feet and toes, the forearm gauntlets, the face mask, the belt and
  codpiece, and the waist ribs.
- **Rounded box** for the helmet dome. It uses a 4-segment bevel.
- **Low-poly spheres and cylinders** for the ball joints (hips, shoulders, elbows, wrists), knees, ankles, neck,
  bearing ring and antenna.
- **Bezier tubes** for the back cables.
- **Soft edges.** Each part gets a Bevel modifier (angle limit 40 degrees, 2.5–8 mm, 1 or 2 segments), then any
  boolean cuts, then edges above 50 degrees are marked sharp, then a Weighted Normal modifier (face area, keep sharp)
  is applied. Large planes shade dead flat and the bevels catch the light. The custom normals survive the GLB export:
  I checked by re-importing `simple.glb` and rendering it, and those are the final renders.
- **Boolean cuts are made after the bevel.** They are the visor slit, the grille slots, the back-of-head vents, the
  chest crack, the thigh rakes and the bite. Cutting before the bevel let the bevel fold narrow grooves into flipped
  faces, which showed magenta in the joint test.
- **Rigging is rigid by construction.** Every part is one closed island and 100% weighted to one bone. Left limbs are
  built once and mirrored to the right. The armature "Armature" is rig.py's `J` table copied verbatim (27
  `mixamorig:` bones, same roll rule) and its pose bones are in QUATERNION mode. The mesh "ClaudeDroid" is parented to
  it with an Armature modifier. Z-up, metres, 1.8 m tall (antenna to 1.89), faces −Y, A-pose, left is +X.
- **Mesh check.** `check_mesh.py` checks every island: all are closed, with outward normals and 0 bad islands. All
  materials use backface culling in the GLB.

## Budget
- **12,774 triangles** (6,593 vertices). The GLB is 500 KB and the blend 1.7 MB.
- **No textures.** There are 10 flat PBR materials (10 draw calls): Body (slate gunmetal), Dark (joints and core),
  Rubber (ribs and cables), GlowSlot (dark-amber non-emissive paint), Gold (stencil), PlateNew (chest straps),
  PlateCrude (welded over-plate), Bolt, Torn (gouge and bite interiors) and Chrome (piston rods). You could collapse
  them into one 64 px palette texture with UVs to get a single draw call, but I didn't need to.

## Scars kept (simplified)
- **Over-plated LEFT pauldron.** A crude dark plate with a front lip and 3 fat hex bolts.
- **C7 /// on the RIGHT pauldron.** Real text geometry in gold, 1.5 mm proud of the front face.
- **Bite out of the RIGHT pauldron.** The outer-front crown is cut with one rough blob plus 4 tooth scallops; the
  interior is the Torn material.
- **Claw rakes on the RIGHT thigh.** Three diagonal boolean grooves.
- **Strapped chest crack.** A zig-zag groove on the left pec beside the reactor, with two bluer steel straps and 4 bolts.
- **Neck bearing ring and bent two-piece antenna.**
- **Dropped:** grime and edge-wear texture, the patch plate, the visor crack and the arm indicator slots. They're too
  small to read in a browser, or they're glow geometry.

## Glow anchors (for the shared glow pass)
None of these is emissive.

| Glow | Position | Size |
|---|---|---|
| Reactor | octagon centre (0, −0.198, 1.268) | flat-to-flat radius ≈ 0.074, frame front at y −0.21 |
| Visor slot | x ±0.074, z 1.646–1.684 | recess floor at y −0.084, shell front at about −0.102 |
| Antenna tip | sphere at (0.108, 0.014, 1.883), r 0.008 | — |

The antenna tip is owned by Head. The reactor and visor recess faces use the GlowSlot material.

## Joint test
I ran `scripts/joint_test.py` on `simple_noanim.blend` with all 32 limit bends at RES=240, and scanned the frames
with a pixel scan: there are 0 magenta pixels. The sheets are `simple_joint_sheet_{0,1,2}.png`.

Interpenetration at extreme bends is the normal rigid-robot clipping: the forearm folds into the upper arm at −130°,
and the thigh swings past the hip ball. No part opens a hole.

## What I tried that didn't work
- **Booleans before the bevel.** Narrow grooves and the reactor recess got over-bevelled into inverted strips, which
  showed magenta. Fixed by deferring the cuts until after the bevel, and by making the reactor a separate inset disc
  inside a raised frame instead of a cut.
- **A self-intersecting thigh profile.** The chamfer offset of a thin hip tab crossed itself and the exact boolean
  returned an empty mesh, so the right thigh vanished. Fixed by widening the tab.
- **A single icosphere for the bite.** Placed off the corner it only nicked the chamfer, and the big facets read as a
  smooth scoop. Moved inward and added tooth scallops.
- **Palm orientation.** At first the palms faced the body, so the hands read as claws from the front. Rotated them
  so the palms face forward like the baseline and concept.
- **Bevel cost.** The first pass was 17.7k tris. Dropping to 1-segment bevels on mid and small parts, lower sphere
  counts, and plain (non-chamfered) finger boxes brought it to 12.7k.

## Still weak
- It's much cleaner and more "toy-like" than the baseline. Some of the concept's armour layering is gone: chest panel
  seams, the lighter pauldron top panels and the arm fins.
- The upper arm is a slim strut hidden under the pauldron, as in the concept, so in the 3/4 view the shoulders look
  less beefy than the baseline.
- The neck reads a little long, because the head stays on rig.py's Neck/Head bone positions.
- Flat colour only. With no AO the image relies on the viewer's lighting and environment map to separate parts.

## Files
- `build_simple.py` builds `simple_noanim.blend`; `export_glb.py` writes `simple.glb`; `render3.py` makes the
  front / 3-4 / back renders; `check_mesh.py` checks closed islands and normal direction.
- `simple_front.png`, `simple_34.png`, `simple_back.png` are 700 px renders of the exported GLB.
- `compare_baseline_vs_simple.png` puts baseline L10_v0 next to the three new views.
- `iter/` holds the iteration renders: r1–r4 are the passes, c1–c4 the close-ups.
