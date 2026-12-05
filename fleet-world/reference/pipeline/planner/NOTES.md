# LEADER / "planner" role (model: ADMIRAL LD-01) droid

## Deliverables
- `final/leader_droid.blend`: rigged and animated source.
  - Mesh `LeaderDroid`, armature `Armature` (mixamorig, 27 bones), QUATERNION bones, 30 fps, facing -Y.
  - The clips are stored as muted NLA tracks.
- `final/leader_droid.glb`: export from `scripts/export_glb.py -- out.glb 1`.
- `final/leader_droid_shipsrc.glb`: the same file after `tools/strip_static.py` (see Shipping), which is what make_ship receives.
- `ship/leader.json` (257,736 B), `ship/leader.glb` and `ship/leader_emissive.webp`.
  - The glow material `LeaderGlow` uses a grey emissive texture multiplied by `emissiveFactor` (ffb050) and carries `extras.slotTint: true`.
- `sheets/<Clip>.png`: 5 frames per clip in the browser, three-quarter view and side view, with the 0.90 m bench at a 0.37 m standoff.
- `sheets/turntable.png`: Idle from 8 angles.
- `sheets/loops/L{1,2,3}a_{page,closeups}.png`: the polish-loop review sheets.
- `sheets/stills/`: joint-limit sheets, clasp candidates, hand close-ups and Working shoulders (magenta backfaces).

## Shipping
```
./anim.sh TAG          # bake clips -> L/TAG_a.blend + L/TAG_a.glb
./ship.sh TAG          # tools/strip_static.py, make_ship (RTOL 1e-4, TINT ffb050), tools/name_nodes.py -> ship/leader.json
```

Blender exports translation and scale channels for every bone, even though only rotations (and the Hips translation) are keyed. `tools/strip_static.py` removes channels that equal the node's rest values: 265 of the 405. make_ship then prunes the orphaned accessors. This brought the json from 277 KB to 241 KB without dropping any animation, and also let the animation be resampled at the finer RTOL 1e-4.

## Stats
- 17,790 tris in the shipped file: 17,570 body + 176 cigar + 44 ember.
- Height 1.904 m including the cap.

## Clips (seconds, as three.js reads them)

| Clip | Duration | Type |
|---|---|---|
| Idle | 4.03 | loop |
| Walk | 1.17 | loop, 0.735 m/s |
| Death | 4.00 | one-shot |
| Working | 5.03 | loop |
| Sleep | 4.03 | loop |
| Run | 0.77 | loop, 2.8 m/s (the stride is 22 frames = 0.733 s; see the Run section) |

## Method
- **Model:** `build/abuild.py` (+ `lib.py`) builds a procedural rigid-part model. Env checks:
  - `CAPCHK=1` lists head geometry outside the cap.
  - `FLOAT=1` lists parts that don't touch anything.
  - `TRIS=1` gives a triangle budget per part.
- **Clips:** `anims/clips.py` on `anims/riglib.py`.
- **Collision search:** `anims/coll.py` builds fast per-bone BVHs on a riglib Pose. On top of it:
  - `anims/opt_clasp.py` hill-climbs the clasp parameters (CP).
  - `anims/opt_death.py` does the same for the Death release path and knee rest (DP).
  - `anims/opt_work.py` grid-searches the Working elbow poles (WP).
- **QA:** `anims/check.py` (floor, slip, loop seam, interpenetration, bench) and `anims/jtest.py` (joint limits).
- **Review:** `www/view.html`. `bf=1` turns on magenta backfaces and `st=0.37` adds the bench.

## Fix pass (coordinator list)
1. **Clasp:** the clasp parameters were optimised, and it is now a parade-rest clasp, both palms out with the left hand over the right.
   - The forearm-into-hand and forearm-into-back clipping is gone. Before, there were 345 pairs for LeftForeArm/RightHand fingers and 150 for RightForeArm/Spine.
   - What remains is 22–26 tri-pairs of hand-on-hand contact.
2. **Death:** the clasp now releases by IK, with the wrists sliding apart along the back before the arms swing down.
   - The forearms no longer pass through the hips or belt. Before, about 170 pairs each for Hips/ForeArm.
   - The knee-rest hand was re-solved. LeftHand/LeftLeg is now 0 pairs; LeftForeArm/LeftUpLeg grazes at 10 pairs.
3. **Pauldron follow:** pauldron parts are skinned 70% Shoulder / 30% Arm, so they tilt with the upper arm on big reaches. The Working elbow poles were re-searched.
4. **Cap star glow:** set to 0.22× the eye-slit level in the emissive texture.
5. **Size:** leader.json went from 277 KB to 241 KB.

## Polish loops (the user's direction)
Each loop rendered `loop.sh` sheets (page distance for every clip, plus head/cap, hands, shoulders and feet close-ups), followed by fixes and a re-check.

### Head through cap
The faceplate top (z 1.705) poked up through the dropped bill, and the skull corners sat on the band edge.
- Faceplate and brow lowered under the bill.
- Cap band widened to 0.124 × 0.131 and deepened.
- Crown and top enlarged.
- `CAPCHK` now reports 0 head vertices outside the cap.

Head and cap are both rigid on the Head bone, so this holds in every clip and at every head bow.

### Loop 1
**Before:**
- Thin bill.
- Crest small.
- Brass read black/brown, because the page has no env map and metal = 1 gives nothing but highlights.
- Collar tabs read as dark squares.
- Back plain.
- Elbow guard cones read as stray spikes.

**Fixes:**
- Bill thicker and longer, with a peak that drops less.
- Crest star, ring and laurels about 25% larger.
- Brass metalness 0.45, base lighter.
- Back: half-belt with two brass buttons, centre seam, plate rivets.
- Elbow cones removed.

### Loop 2
**Before:**
- `FLOAT` check found two floating chest rivets and two floating knee rods.
- The eye glow quads floated 3 mm off the slot floor and had flipped normals on one side.

**Fixes:**
- Rivets removed.
- Knee rods mounted with brackets.
- Optics moved to 1.5 mm and all faces turned forward.

### Loop 3
**Before:** the back-of-hand plate read as a loose lid on the fist.

**Fixes:** the plate is made flush and in the palm material. Its z-fighting seam, visible as magenta, was removed.

## QA (B06 = final)
- **Floor contact:** min z is 0 in every clip. The Death kneel dips 1.1 mm.
- **Slip:** 0.00 mm/frame in Idle, Working and Sleep. Walk is 0.42 mm/frame. Death is 2.6 mm/frame, from the planted left foot while the hips drop.
- **Loop seams:** clean in all loops.
- **Bench:** the lowest point over the bench footprint is 0.904 m, and 0 vertices go into the slab.
- **Joint limits:** 10 extreme poses × 3 views with magenta backfaces, with no holes or flipped faces. Only the usual silhouette fringe shows.

## Run (added for the duty-start dash)
### Cycle
- `clips.Run()` uses the same treadmill and in-place style as Walk.
- 2.8 m/s.
- Stride: 22 frames = 0.733 s for two steps, a cadence of 164 steps/min.
- Each step covers 1.03 m.
- Stance: each foot is on the ground for 34% of the stride. That leaves two flight phases of about 2.5 frames each, with both feet up to 5.8 cm off the floor.

### Body and arms
- Forward lean of 9° (hips 4°, spine 5°).
- Hips bob 3.4 cm: lowest at mid-stance, highest in flight.
- The pelvis turns and the chest counter-rotates.
- The head is held level in world space, so the cap and cigar stay steady, with a small nod on each landing.
- Elbows bent 88–102°, pumping +46° forward and −32° back against the legs, with fists closed.

### Feet
- Midfoot strike, then flat, then a roll over the toe to push off at 34°.
- In the swing the heel kicks up behind and the foot folds toes-down with the shin, so the toes never hit the shin.
- The contact point moves back at exactly 2.8 m/s.

### Timing on the page
- three.js reports the duration as 0.767 s, because every clip's keys run from 1/30 s to (N+1)/30 s. This is the same pipeline convention as the other clips.
- If the page moves the root by clip duration rather than by the 22-frame stride, the matching speed is 2.053 m / 0.767 s = 2.68 m/s.

### QA
- `check.py Run 0.093333` (treadmill at 2.8 m/s ÷ 30):
  - Floor min z is 0 at every contact.
  - Contact slip is at most 0.41 mm/frame.
  - The loop seam is clean.
  - Only the rest-baseline arm/pauldron pairs show.
- `cigcheck.py`: no cigar intersections in any clip, including Run; minimum clearance 64.9 mm.
- `jtest.py` was re-run on the final model with magenta backfaces: no holes.
- The only open edges in the body are the designed single-sided glow quads (eye slits and crest disc).

### Polish loop
**Before:**
- A blown-white specular flash on the raised thigh plate.
- The arm pump was too small to read behind the pauldrons.
- The toes passed through the shin in the high heel kick (34 tri-pairs).

**Fixes:**
- CoatLight roughness raised from 0.40 to 0.52, and PlateNew from 0.36 to 0.50.
- Arm swing raised to +46°/−32°, with the hand lifting on the forward pump.
- The foot now folds toes-down with the shin during the swing.

## Cigar (detachable)
### Geometry
- Clenched in the mouth grille, 2.2 cm to the droid's left of centre, angled 15° down and 20° out to its left.
- Length 0.14 m and radius 0.011 m (0.0118 m at the band).
- No longer part of the skinned body: `LeaderDroid` has 0 cigar triangles.

### Node chain in `ship/leader.json`
```
mixamorig:Head
  └ Cigar            transform only (pivot). Origin = cigar centre of mass, mid-length on the axis.
      │              Local +Y (glTF) points along the axis to the lit end.
      ├ CigarMesh    mesh "Cigar": primitives CigarLeaf / Brass (band) / CigarAsh. 176 tris.
      │              (make_ship's quantize step moves a mesh into a child node when that node has children;
      │              tools/name_nodes.py names that child)
      └ CigarTip     empty at the ember centre, local (0, 0.0695, 0) = 6.95 cm from the origin along +Y
          └ CigarEmberCap   mesh "CigarEmber": material CigarEmber (emissive #ff5a1a, strength 4, no slotTint)
```
- Detach or tumble `Cigar`; everything under it follows.
- Read `CigarTip`'s world position for smoke.
- The ember goes out by hiding `CigarEmberCap` or zeroing the CigarEmber emissive.

### Checks
- `anims/cigcheck.py` tests the Cigar and CigarEmberCap objects against every part of the body, every frame, in all 5 clips.
  - 0 intersections.
  - Minimum clearance: 64.9 mm in Idle, Walk and Sleep; 64.2 mm in Working; 62.8 mm in Death.

### Sheets
- `sheets/cigar_closeups.png`.
- `sheets/stills/cigar_in_clips_bf.png`.

## Remaining flaws (honest)
- **Run, arms:** the pump is partly hidden by the big pauldrons in side view.
- **Run, upper arm:** it sinks into the pauldron at full back-swing (the 30% follow is the same as in the other clips).
- **Run, thigh plate:** it still shows a bright grey plate when the thigh is raised toward the key light. This is softer than before but still noticeable.
- **Run, timing:** the 1/30 s key-start convention, if the page uses the clip duration.
- **Cigar at page distance:** it reads mainly as the orange ember dot. From the front three-quarter view the ember sits just under the bright eye slits and competes with them a little.
- **Cigar glow:** with bloom, the ember halo is large in close-ups (emissive strength 4; the build has an `EMBER` env var to change it).
- **Cigar mouth end:** it is simply buried in the solid jaw block. There is no modelled bite or lip.
- **Clasped hands:** 22–33 tri-pairs of hand-on-hand contact (stacked palms). It reads as a grip, but it is not exact contact.
- **Upper arm into the chest side under the pauldron in Working:** RightArm/Spine2 is 120 pairs against a rest baseline of 18. This is the shoulder ball and upper arm at the chest side, mostly hidden under the pauldron and forearm.
- **Death kneel:**
  - The heel of the kneeling right foot sinks into the back of the right thigh (40 pairs). This is visible only from a low rear angle.
  - The left upper arm touches the chest side while the hand rests on the knee (about 100 pairs).
- **Death shudder:** at frame 7 the head tilts back into the collar back (20 pairs).
- **Pauldrons:** still big flat slabs that dominate the side silhouette. With the 30% follow they now tilt on big reaches, which reads well but is not modelled as an articulated shoulder.
- **Hands:** blocky, two-segment fingers. They read as gauntlets but are not finely shaped.
- **Eye slits:** the emissive is the slot tint × 5. Without bloom they render nearly white; with the page bloom they read amber.
- **Coat:** still a single dark material. The back detail reads in close-up but is subtle at page distance under the page's front-weighted lighting.

## FAL usage
- 2 × nano-banana edit at 2K (3-view sheet and front view) and 1 × Tripo v2.5 multiview with PBR.
- No further FAL use in this pass.
- Cost was not queried; at list prices it is under $1.
