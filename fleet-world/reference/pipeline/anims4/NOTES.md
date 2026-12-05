# anims4: Idle, Walk, Death, Working for the Claude droid

All four clips are **hand-keyed procedurally** in Python (`clips.py` + `riglib.py`), with analytic two-bone IK for legs
(and the Working arms), solved against the real skinned mesh where contact matters. Every frame is baked as
`rotation_quaternion` on all 27 bones plus `location` on `mixamorig:Hips` only, with linear interpolation. No mocap was used,
so there is no third-party data or license involved. The CMU data and the old retargeter were not used.

30 fps. Cyclic clips repeat their first pose on their last frame (frame N+1 == frame 1), the convention used for glTF/game loops.

| Action | Frames | Duration | Type |
|---|---|---|---|
| Idle | 1–109 | 3.6 s loop (108 unique) | cyclic |
| Walk | 1–35 | 1.13 s loop (34 unique), in place | cyclic |
| Death | 1–100 | 3.33 s, last 18 frames (0.6 s) held | one-shot |
| Working | 1–109 | 3.6 s loop (108 unique) | cyclic |

## Method per clip
- **Idle**: feet planted with IK (slight stagger and toe-out), knees soft. One slow weight shift per loop, with hips sway,
  pelvis roll and yaw, and the spine following a little later. Two breaths per loop drive chest pitch and clavicle lift, and
  the pauldrons ride with them. The head turns about 25° to the right around 1.3–2.3 s, then glances down-left. Arms hang
  relaxed at the sides: abducted 15° so they clear the hips, elbows 22°, wrists rolled palm-in, fingers lightly curled,
  with a small lagging sway.
- **Walk**: a treadmill walk. The stance foot moves backward at a constant 0.735 m/s (24.5 mm/frame), with duty 0.6 and
  stance length 0.50 m. Stance has three parts: a heel rocker (rotating about the heel's real back-bottom edge), flat, and a
  toe rocker (rotating about the foot's real front-bottom edge). The droid's foot is one rigid block, so the toe bone stays
  aligned with it. Swing is a Hermite curve matched to the stance velocity at both ends, with a 10.5 cm lift that peaks early.
  A per-frame contact solve keeps the sole from going through the floor. The rest of the body: hips bob 16 mm (lowest just
  after each heel strike), 20 mm lateral sway, ±5° pelvis yaw, ±2.6° pelvis roll, and counter-rotating shoulders. The head
  is stabilised in world space, with a small nod on each heel impact. Arms counter-swing ±17° forward, with a smaller
  backswing and a short lag. Feet sit at x = ±0.135 m.
- **Death**: a power-down collapse.
  - f3–12: an electrical jolt (chest and head snap back, arms flare), then a twitch at f13.
  - f10–26: systems fail. The head drops, arms go limp and the clavicles sag.
  - f24–44: the knees buckle with gravity ease-in. The heels roll up over the toe tips, which stay planted, and the droid
    lands kneeling on tucked toes at f44. The kneel height is solved so the knee plates just touch z = 0.
  - f44–70: the droid teeters, then topples forward about the planted knees with accelerating rotation. The topple angle is
    solved so the chest and pauldrons land exactly on the floor. The limp arms trail back along the body; if they touch the
    floor early, a per-frame solve pushes them along the body instead of letting them pass through it.
  - f70–82: impact bounce and settle. The head turns to rest on its side.
  - f82–100: the final prone pose is held.
- **Working**: a reference workbench with its top at z = 0.95 and its front edge at y = −0.36 (not in the file; drawn only
  in the side and 3/4 sheets). The droid stands with feet wide and knees bent, hips back and the torso leaning about 15°,
  looking down at its hands.
  - Left hand: steadies the workpiece, palm down, fingers curled onto it.
  - Right hand: holds a tool in a fist and does 4 short strokes of 9 cm, 13 frames each (fast push, slower return), with
    the clavicle, chest yaw and hips reacting to each push.
  - About f55–94: a pause. The droid leans in closer with a head tilt and turn, and the tool hand lifts slightly. Then it
    settles back into the loop.
  - Forearm roll is split between the forearm and the wrist (the robot's pronation).
  - Nothing goes below the bench top over the bench footprint: the lowest point is 0.952.

## QA, measured on the evaluated skinned mesh (`check.py`)
- Floor: min z over all frames is ≥ −0.0000 for all clips. Nothing goes below the floor, and the contact solves keep the
  feet, knees, chest and arms at z = 0.
- Foot slip: 0.00 mm/frame (Idle, Working). Walk measures 0.24 mm/frame max (0.04 mean) relative to the treadmill. In
  Death the floor-contact vertices move at most 1.8 mm/frame.
- Loop seams: first and last frames are identical (difference 0.00000). The second difference across the seam is below the
  clip's own interior maximum, so there is no pop.
- Legs: max leg reach is 0.97 of full length, and knees always stay bent at least 21–28°, so there is no hyperextension.
  The gap between the left and right knees and ankles never drops below 0.27 m, so the legs don't cross.
- Interpenetration (BVH triangle overlap between non-adjacent parts, against a rest baseline of 0) has two small remaining
  sources, both checked visually in close-up renders:
  1. Upper arm against the chest side (6–45 triangle pairs). This happens under the pauldron whenever the arms are down or
     forward, and is not visible.
  2. The two small crotch flaps on the thighs touching each other (18–53 pairs), just under the pelvis. These read as one
     plate.

## Files
- `anim4_library.blend`: rig with the 4 actions (fake user), each also a muted NLA track; bones in QUATERNION mode.
- `import_anim4.py`: appends the 4 actions into another blend with the same skeleton. It removes the Armature's other
  actions and NLA tracks, sets QUATERNION mode and pushes muted NLA tracks.
  `bl.sh -b target.blend --python anims4/import_anim4.py -- [out.blend]`
- `build.py`, `clips.py`, `riglib.py`: generator (`bl.sh -b anims4/rig.blend --python anims4/build.py`). `rig.blend` is an
  unmodified copy of `variants/baseline/baseline_noanim.blend`.
- `check.py`: numeric QA (`bl.sh -b anim4_library.blend --python check.py -- Walk 0.02451`).
- `render_sheet.py`, `compose.py`, `final_sheets.sh`: contact sheets in `sheets/<Clip>_{front,side,34}.png`, plus `_all`
  (the three views stacked).

Known quirk of the source mesh (not caused by these clips): vertex 3620 in `ClaudeDroid` has no weights (a loose vertex
with two edges and no faces, inside the torso). It does not render.

---
# v2: simplified droid (variants/simple2/L08_a.blend)
Files: `anim4_library_v2.blend`, `import_anim4_v2.py` (same interface, reads the v2 library), `sheets_v2/`, `build_v2.sh`,
`final_sheets_v2.sh`, `rig_v2.blend` (an unmodified copy of L08_a.blend). The v1 files above are untouched.
The skeleton rest matrices are identical to the baseline (max difference 0.0). Every contact solve (feet, kneel, chest and
arm landings, hand-on-bench) was re-run against the new mesh, so all clips are rebaked for it.

| Action | Frames | Change from v1 |
|---|---|---|
| Idle | 1–109 (3.6 s loop) | same motion, rebaked |
| Walk | 1–35 (1.13 s loop) | same motion, rebaked (foot pivots re-solved on the new feet) |
| Death | 1–100 (3.33 s) | head drop reduced (neck 16°, head 14° instead of 20°/24°) so the lowered head no longer sinks into the chest |
| Working | 1–121 (4.0 s loop) | **new** (see below). The v1 version is kept as `clips.Working_v1` |

**Working v2** uses a reference bench with its top at z = 0.84 and its front edge at y = −0.37 (drawn in the sheets, not in
the file).
- Body: hips back and down, hinging about 15° at the hips plus 16° through the spine, so the chest is about 35° forward.
  Knees bent, feet wide, right foot back.
- Left hand: braces the piece, palm flat. Its height is solved so the hand sits 2.5 cm above the bench top (a 2.5 cm workpiece).
- Right hand: a fist on a short hammer or press handle, 4 strokes of 18 frames each:
  - 7-frame wind-up, with the wrist cocking back and the elbow lifting out-back;
  - 3-frame hang at the top;
  - 3-frame accelerating strike;
  - impact at stroke frame 13: the hips and chest dip and the clavicles drop;
  - 5-frame rebound and settle.
- f73–110: pause. The droid leans in and the head tilts and turns to look closer; then it settles back into the loop.
- Elbows stay low, so the forearms angle down to the work, and the reactor stays visible from the front between the arms.
  The raised elbow is kept low and out, so it never comes through the front of the pauldron.

QA (v2, on the new mesh):
- Floor: min z ≥ 0 in all clips.
- Foot slip: 0 (Idle, Working). Walk 0.26 mm/frame against the treadmill. Death contacts 1.9 mm/frame max.
- Loop seams: exact.
- Bench: nothing goes below the bench top over the bench footprint (lowest point 0.850).
- Interpenetration:
  - Idle and Walk: no new overlaps, including upper arm vs pauldron.
  - Working: upper arm vs pauldron reaches 86–94 triangle pairs (rest baseline 50), and upper arm vs chest side 36–63.
    In close-ups from front, both 3/4s and side, this is all hidden inside the pauldron shell. Head vs chest: 6 pairs, at
    the chin.
  - Death: arm vs pauldron/chest overlaps while the limp arms hang during the topple, also hidden under the pauldrons.
