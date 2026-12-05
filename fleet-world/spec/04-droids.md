# 04: Droids

Every droid in Fleet World: what it looks like, how it is rigged and animated, how it behaves on the floor, how it
appears in the selected-droid video call and in the Droid Clip Gallery, and what is still wrong with it.

Read with: `05-rooms.md` (the crew room, the host interiors, the nav data the droids walk on) and `08-asset-pipeline.md`
(how each model, clip and texture was made, and how to regenerate it).

Line references `index.html:NNN` point into `fleet-world/reference/fleet/index.html` (the built prototype page).
`gallery:NNN` points into `fleet-world/reference/gallery/index.html`. Patch files are in `fleet-world/reference/fleet/`.

Wording: MUST / SHOULD / MAY as in RFC 2119. "Unverified" marks a claim we could not confirm from the files.

---

## 1. The rule: droids are role-based

A droid is a **role**. The role alone picks the model, the paint, the lights, the clips and the behaviour.

| Role | Where it lives | Count | Model |
|---|---|---|---|
| Triage | crew building, the fleet manager's office (seat 1) | at most 1 per crew room | triage droid (humanoid, dreadlocked head) |
| Builder | crew building, a cubicle (seats 2-10) | 0-9 per room | builder droid (eight-legged spider) |
| Reviewer | crew building, a cubicle (seats 2-10) | 0-9 per room | reviewer droid (humanoid, visor face) |
| Planner | Planner HQ (host building) | exactly 0 or 1 per host | planner droid, design "ADMIRAL LD-01" |
| Mechanic | Mechanic shop (host building) | 0 or 1 per host | mechanic droid, design "MX-07 Wrench" (unverified as a shown name; the page shows no tag) |
| Sentinel | Sentinel watch (host building) | 0 or 1 per host | sentinel droid, design "SN-100", a flying squid hunter |

Requirements:

- The vendor of the agent in the box (claude, codex, grok, kimi, ...) MUST NOT change the model, paint, lights or
  behaviour. It MAY appear as a small text detail on the member card or tooltip when the data carries it.
- Two droids of the same role in one room MUST be told apart by their **crew slot colour**, which appears only on the
  name label, the floor halo/selection ring and the cubicle floor wash (section 6.8). It MUST NOT tint the droid's body
  or its lights.
- Docs, code and asset names SHOULD use role names only.

### 1.1 Legacy names in the prototype

The prototype started with one droid per AI vendor and was remapped to roles on 2026-12-03. Several files still carry
the old names. Map them once, then rename them to role names in the implementation (SHOULD).

| Prototype name | Where | Is the role | Rename to (recommended) |
|---|---|---|---|
| `c7.json`, `c7_basecolor.webp`, `c7_mr.webp`, `c7_emissive.webp` | `gallery/m/`, `fleet/m/` textures | reviewer | `reviewer.json`, `reviewer_basecolor.webp`, ... |
| "C7", "Claude droid", mesh node `ClaudeDroid`, `variants/simple2` (L08/L11) | source blends, `anims4/` | reviewer | `ReviewerDroid` |
| `grok.json`, `grok_*.webp`, material `GrokGlow`, mesh `GrokDroid`, `grok/` dir, builds G34/G35 | gallery, textures, sources | triage | `triage*`, `TriageGlow`, `TriageDroid` |
| `codex.json`, `codex_*.webp`, materials `CodexGlow` / `CodexEdge`, mesh `CodexDroid`, `codex/` dir, builds C11/C12 | gallery, textures, sources | builder | `builder*`, `BuilderGlow`, `BuilderEdge`, `BuilderDroid` |
| `leader.json`, `leader_*.webp`, `LeaderDroid`, `LeaderGlow`, JS `LEAD`, `LD`, `ldPlan`, chair key `lead` | everywhere | planner | `planner*` (the crew renamed lead → planner in crew#940) |
| `m/reviewer.json`, `m/triage.json`, `m/builder.json` | `fleet/m/` | already role-named (byte-identical to `gallery/m/c7.json`, `grok.json`, `codex.json`) | keep |
| JS `VC` / `VCS` vendor colours `claude #f6a04d`, `codex #4fd1a5`, `grok #b78cff`, `kimi #ff6fa0` (`index.html:558-559`) | placeholder body visor, some card name text | none: a vendor leftover | MUST NOT drive any droid visual; MAY stay as a text chip colour, better removed |
| `AGENTS=["claude","codex","grok","kimi"]` used when training (`index.html:2623`) | sim data only | none | data, not visuals |
| "ARGUS" (the bell-shaped first sentinel), "SQUIDDY" (the skull sentinel) | `sentinel/build/sbuild.py`, `qbuild.py` | rejected sentinel designs | do not ship |

The shipped sentinel files already use role names (`sentinel.json`, `sentinel_baseColor_1.webp`).

---

## 2. Shared conventions

### 2.1 Asset format

- Every droid ships as one **glTF-in-JSON** file `{ "gltf": <glTF JSON>, "bin64": <base64 of buffer 0> }` plus webp
  textures beside it. The page rebuilds a GLB in memory and hands it to `GLTFLoader.parse` with the meshopt decoder
  (`index.html:792-799`, `gallery:155-170`). Reason: the artifact host would not serve `.glb` files. An implementation
  inside crew MAY serve plain `.glb` instead; it MUST keep the meshopt + quantization extensions or budget the extra size.
- Extensions used by every droid: `EXT_meshopt_compression`, `EXT_texture_webp`, `KHR_materials_emissive_strength`,
  `KHR_mesh_quantization`.
- glTF axes: Y up, the droid faces **+Z**. Blender sources are Z up, facing -Y. Units are metres. The root sits on the
  floor (y = 0) at the droid's feet / body centre.
- 30 fps sources. Clip times in three.js run from 1/30 s to (N+1)/30 s, so a 108-frame loop reads as 3.63 s
  (a pipeline convention, kept for every clip; see the planner Run note in 4.4).
- Every bone is in **QUATERNION** rotation mode; clips key rotations on every frame, linear interpolation, plus root
  (Hips / Body) translation. Static channels were stripped before shipping.

### 2.2 The glow ("tint") slot

- Light-emitting parts are **dedicated glow geometry** (eye slits, reactor, lamps, crests), never an emissive map over
  the body atlas. An emissive texture across the atlas leaked orange onto the body in three.js and was rejected.
- A glow material = a small **grey** emissive texture × `emissiveFactor`, with `KHR_materials_emissive_strength`.
- The material that takes the droid's own light colour carries `extras.slotTint: true` (three.js puts it in
  `material.userData.slotTint`). The page sets its `emissive` colour at load:
  - crew droids (triage, builder, reviewer): warm work light **`#ffd2a0`** (`index.html:864-866`, patch15);
  - planner: command brass **`#ffb050`** (`index.html:1105`);
  - mechanic: service green **`#3cff64`** (`CHDEF`, `index.html:1126`);
  - sentinel: red **`#ff3030`** (`CHDEF`); its eye textures are baked red already (no slotTint).
- Name history: the glow was once the slot colour ("slotTint" name). The product owner moved the slot colour off the body
  on 2026-12-04. The implementation SHOULD rename the flag to `extras.roleGlow` (or similar) and MUST NOT set it to the
  slot colour.
- Every emissive material is cloned per droid and its base intensity remembered, so the page can scale all of them by one
  factor `emk` per state (section 6.6).

### 2.3 Paint, wear and contrast (product-owner rules)

- Every droid MUST have a painted, **mid-to-light role colour** that contrasts with the room floor (floors run
  `#0b1018`–`#2a3340`) and is distinct from the slot glow. Dark droids hid their detail; grey-metal droids blended into
  blue-grey floors.
- Coats MUST be **muted and worn**: baked edge chips showing primer/metal, grime in creases, dust rising from the feet.
  Not bright, not plastic. The owner disliked an oxide-red builder and liked the worn muted coats.
- The planner MUST be **one coat colour** (not two-tone).
- The mechanic MUST keep its original all-yellow/ochre painted shell with the same visible wear.
- The crew droids' coats were free for us to choose; the values below are the shipped choice.
- Paint is baked into one `*_basecolor.webp` and one `*_mr.webp` (metal/rough) per droid from a recipe
  (`paint/recipes/<old>.json`; see 08). Non-textured materials keep flat factors.

### 2.4 Scale and the standard bench

- Standard crew workbench: top **0.90 m**, **1.20 × 0.60 m**, work point **0.14 m** in from the front edge. Origin at the
  centre of its front edge on the floor; it backs onto a wall (pegboard and lamp to 1.62 m). Asset `fleet/m/workbench.json`
  (4,254 tris).
- Every Working clip MUST fit that bench with nothing passing below the top over the bench footprint.
- **Bench-edge standoff** (distance from the droid's root, the "work mark", to the bench front edge), `ROLES` at
  `index.html:565`: humanoids **0.37 m**, builder **0.45 m** (+ a 0.80 m approach mark further back), mechanic **0.42 m**
  (gallery), sentinel instrument wall **1.30 m** (gallery).

### 2.5 Summary table

| Role | File (prototype) | Size (B) | Tris | Height | Bones | Clips | Own light |
|---|---|---|---|---|---|---|---|
| Reviewer | `m/reviewer.json` | 341,686 | 18,206 | 1.87 m | 27 (mixamorig) | 6 | `#ffd2a0` |
| Triage | `m/triage.json` | 342,159 | 16,614 | 1.78 m (1.35 m arm span) | 27 (mixamorig) | 6 | `#ffd2a0` |
| Builder | `m/builder.json` | 595,282 | 13,094 | 0.84 m hull, 2.6 m leg sprawl | 55 | 8 | `#ffd2a0` |
| Planner | `m/leader.json` | 313,685 | 17,790 (17,570 body + 176 cigar + 44 ember) | 1.904 m with cap | 27 (mixamorig) + cigar nodes | 6 | `#ffb050` |
| Mechanic | `m/mechanic.json` | 243,744 | 14,158 | 1.45 m | 22 | 6 | `#3cff64` |
| Sentinel | `m/sentinel.json` | 267,665 | 10,306 | hovers, head pod ~1.4-1.8 m up | 64 | 6 | `#ff3030` |

Heights and tri counts come from the gallery facts (`gallery:122-127`) and the leader notes; tri counts were re-measured
from the shipped files. Textures: see each role.

---

## 3. Crew roles

### 3.1 Reviewer

**Look.** A slim armoured humanoid, the "Claude droid" lineage simplified (variant `simple2`): a helmet with a dark visor
band and light bars, pauldrons on both shoulders, a gold/amber reactor in the chest, plated limbs, rubber joints, blocky
gauntlet hands. Reads as a careful inspector.

| Material | Use | Value |
|---|---|---|
| `Body` (textured) | main coat | recipe `paint` **`#a99b7d`** (warm khaki-grey), metal 0.05, rough 0.62, full wear |
| `BodyLight` (textured) | trim | recipe `trim` **`#3a3e43`**, metal 0.5, rough 0.45, wear 0.4 |
| `PlateNew` (textured) | accent plates | recipe `accent` **`#4d5a68`** (slate blue), metal 0.15, rough 0.55 |
| hands (Body on hand bones) | rule → `steel` | **`#3a3d41`**, metal 0.5, rough 0.45, wear 0.3 |
| `Dark` | recesses | `#25282c` (shipped factor 0.0185/0.0212/0.0252 linear), metal 0.55, rough 0.5 |
| `Gold` | reactor surround | `#a8843f`, metal 0.25, rough 0.55 |
| `Torn`, `Rubber`, `Chrome`, `Bolt`, `PlateCrude`, `LensHousing` | detail | flat factors (see the file) |
| `GlowKit` (emissive tex, strength 2) | light bars, visor glow, reactor | emissive colour set to `#ffd2a0` at load |

Textures: `c7_basecolor.webp` (32,602 B), `c7_mr.webp` (8,668 B), `c7_emissive.webp` (3,128 B).
Recipe parameters: edge width 0.013, dust height 0.35 m, chip seed 7, flatChip 0.745, grime width 0.03.

**Wear and scars.** Baked: convex-edge chips (to primer/metal), concave grime, dust from the floor up to 0.35 m, plus
the earlier "war-scar" pass (dents and torn plates kit-bashed and rigidly skinned to single bones, material `Torn`).

### 3.2 Triage

**Look.** A broad humanoid with a dark visor face, cable "dreadlocks" hanging from the head, claw hands and amber detail.
It sits behind a desk in the room's glass office. Its working clip bows the head, so the dreadlocks fall over the face
(matters for the portrait, 7.2).

| Material | Use | Value |
|---|---|---|
| `Body` (textured) | main coat | recipe `paint` **`#8a95a0`** (blue-grey), metal 0.08, rough 0.6, full wear |
| `BodyLight` (textured) | stripe | recipe `stripe` **`#bdb6a3`** (bone), metal 0.05, rough 0.6 |
| `Dark` | recesses | `#232629`, metal 0.55, rough 0.5 |
| `Claw` | claws | `#4a4e53`, metal 0.55, rough 0.45 |
| `Amber` | details | `#a8843f`, metal 0.25, rough 0.55 |
| `Visor`, `Cable`, `Chrome`, `Bolt`, `Torn`, `Scorch` | detail | flat factors |
| `GrokGlow` (legacy name; emissive tex, strength 5) | eye and accent lights | emissive colour `#ffd2a0` at load |

Textures: `grok_basecolor.webp` (37,184 B), `grok_mr.webp` (9,214 B), `grok_emissive.webp` (604 B). Recipe seed 11.
The triage body is dark-skinned overall, so the portrait gives it 1.9× light (7.2).

### 3.3 Builder

**Look.** A tarantula-like eight-legged spider: **low body, wide Goliath leg sprawl** (owner requirement). Hull 0.84 m high,
legs reach 2.6 m across. Abdomen, a face plate with eye cluster, fangs, two pairs of palps, a spinning rotor and a core
glow; a `Spark` node is the welding tip. It climbs onto its bench to work.

| Material | Use | Value |
|---|---|---|
| `Hull` (textured) | body coat | recipe `paint` **`#8e7a5a`** (sand-khaki); on `Body`/`Face` bones the rule `sand` **`#9a6238`** (rust-sand) |
| `HullLight` (textured) | legs | recipe `legs` **`#75654c`**; on `Abdomen` the rule `sand` `#9a6238` |
| `Dark` | recesses | `#3b3d3c`, metal 0.35, rough 0.55 |
| `Claw` | tarsus tips | `#4a4d50`, metal 0.55, rough 0.45 |
| `Amber` | details | `#a8843f` |
| `Chrome` | joints | flat factor |
| `CodexGlow` (legacy; strength 5) | eyes, core | emissive `#ffd2a0` at load |
| `CodexEdge` (legacy; strength 2.2) | edge light strips | emissive `#ffd2a0` at load |

Textures: `codex_basecolor.webp` (31,076 B), `codex_mr.webp` (10,894 B), `codex_emissive.webp` (730 B). Recipe edge
width 0.015, dust height 0.25 m, seed 5. The earlier oxide-red coat (`#bd4c2e`) was rejected by the owner.

### 3.4 Crew rig and clips

**Humanoid rig (reviewer, triage).** Mixamo-named skeleton, 27 joints: `Hips > Spine > Spine1 > Spine2 > Neck > Head >
HeadTop_End`, both `Shoulder > Arm > ForeArm > Hand > HandMiddle1`, both `UpLeg > Leg > Foot > ToeBase > Toe_End`
(prefix `mixamorig:`; three.js strips the colon, so nodes read `mixamorigHead`). One skinned mesh (`ClaudeDroid` /
`GrokDroid`), rigid-part skinning. The two humanoids share the rest pose exactly (rest matrices identical to the
baseline, max difference 0.0), so clips are portable between them.

**Builder rig.** 55 joints: `Body` (root of the hull), `Abdomen`, `Face`, `Eyes`, `Fang_L/R`, `Rotor`, `CoreGlow`, `Spark`,
`Palp1..3_L/R`, and per leg `Leg{1..4}_{L,R}_{Coxa,Femur,Tibia,Metatarsus,Tarsus}`. `Spark`, `Eyes` and `CoreGlow` key
scale too (blink / spark flash).

**Clip table (as three.js reads the shipped files).**

| Clip | Reviewer | Triage | Builder | Loop | Notes |
|---|---|---|---|---|---|
| Idle | 3.63 s | 3.63 s | 3.03 s | repeat | feet planted, weight shift, two breaths, head look-around |
| Walk | 1.17 s | 1.17 s | 1.03 s | repeat | in place (treadmill); humanoid stance speed 0.735 m/s |
| Run | 0.67 s | 0.67 s | 0.40 s | repeat | added later (`runclips/`); humanoid Run keys only 23 channels (moving bones) |
| Working | 4.03 s | 4.03 s | 3.03 s | repeat | at the 0.90 m bench; builder works on top of the bench |
| Sleep | 4.03 s | 4.03 s | 4.03 s | repeat | in the charging pod |
| Death | 3.33 s | 3.33 s | 3.50 s | **once, clamp** | power-down collapse; last 0.6 s held |
| ClimbUp | – | – | 3.23 s | **once, clamp** | approach mark → on the bench |
| ClimbDown | – | – | 3.23 s | **once, clamp** | reverse; ends on Idle frame 0 at the approach mark |

`roleBody` (`index.html:863-869`) sets Death, ClimbUp and ClimbDown to `LoopOnce` with `clampWhenFinished`. Everything
else loops.

**Clip details (humanoid; all hand-keyed procedurally, no mocap; `anims4/NOTES.md` in the original workspace):**
- *Idle*: feet planted by IK with slight stagger and toe-out, knees soft; one slow weight shift per loop; two breaths
  (chest pitch, clavicle lift, pauldrons ride); head turns ~25° right at 1.3-2.3 s then glances down-left; arms hang
  abducted 15°, elbows 22°, palms in.
- *Walk*: treadmill, stance foot moves back at 0.735 m/s (24.5 mm/frame), duty 0.6, stance 0.50 m, heel and toe
  rockers about the foot's real edges, 10.5 cm swing lift; hips bob 16 mm, sway 20 mm, pelvis yaw ±5°, roll ±2.6°,
  head stabilised in world space; arms counter-swing ±17°; feet at x = ±0.135 m.
- *Run*: same style; hips bob, forward lean, pumping arms (see `runclips/hrun.py`).
- *Working* (v2, retuned to the 0.90 m bench by `bench09.sh`): hips back and down, ~35° chest lean, feet wide, right
  foot back; left hand braces the piece 2.5 cm above the top; right fist on a short hammer, 4 strokes of 18 frames
  (7-frame wind-up, 3 hang, 3 strike, impact at stroke frame 13 with a hip/chest dip, 5 rebound), then a lean-in pause
  (f73-110) with a head tilt. Elbows low so the chest reactor stays visible. 121 frames.
- *Death*: f3-12 electrical jolt, f13 twitch; f10-26 systems fail (head drops, arms limp); f24-44 knees buckle onto
  tucked toes; f44-70 topple forward about the knees onto chest and pauldrons (solved to land exactly on the floor,
  arms trail along the body); f70-82 bounce and settle, head turns to rest on its side; f82-100 hold. The fallen body
  lies **ahead of the feet**: the page models it as a 0.95 m-radius circle centred 0.95 m in front of the root
  (`bodyC`, `index.html:2353`).
- *Sleep*: a standing power-down in the pod (`anims_sleep/`); head and shoulders drop, the page dims the lights.

**Builder clip details** (`codex/build/canim.py`, `runclips/crun.py`): body transform + per-leg IK for planted feet each
frame; hull points kept above the floor.
- *Walk/Run*: alternating-tetrapod gait, body low and level; Run is a fast scuttle.
- *Working*: on the bench top, front feet **hooked onto the bench's far corners**; the `Spark` node scales up on each
  weld (the gallery emits sparks from it). Worst leg move 2.3°/frame after the hook fix (was 13° in one frame).
- *ClimbUp* (3.2 s): played with the root **on the work mark**; frame 0 equals Idle frame 0 at the approach mark 0.8 m
  behind, so the engine teleports the root to the work mark and starts the clip with no visible jump. Legs step in two
  alternating groups; the body rears while still behind the edge; front legs go up and over and hook the far corners.
  Toe tips rest on the top within 2 mm; seams match within 1 mm; fastest joint ~10°/frame.
- *ClimbDown*: the same motion reversed, ends on Idle frame 0 at the approach mark; then the engine moves the root back.
- *Death*: the body drops and the legs fold (exact choreography unverified; review the gallery cell `#builder-death`). The builder's dead body stays centred on its root
  (radius 1.25 m).

### 3.5 Crew bench numbers (`ROLES`, `index.html:565`)

| Role | `edge` (work mark → bench edge) | `approach` | Label height `lab` | Collision radius `droidR` |
|---|---|---|---|---|
| builder | 0.45 m | 0.80 m (approach mark = edge 1.25 m away) | 0.95 m above root (+0.55 m while on the bench) | **1.25 m** (covers the legs) |
| reviewer | 0.37 m | – | 2.05 m | 0.42 m |
| triage | 0.37 m | – | 1.95 m | 0.42 m |

Pick proxies (invisible): builder a cylinder r 1.05 m × 1.0 m high; humanoids r 0.5 m × 2.0 m (`index.html:831`).

---

## 4. Host chairs

The three host chairs are single members of a reserved host-level fleet (`host`), each with its own building and its own
seat. They are admitted first and never stopped by the scheduler (`keptFor`, `index.html:986`). See the crew roles brief
(crew#940): the planner writes intent only; the sentinel diagnoses findings and never acts; the mechanic proposes one
remedy per needs-action diagnosis (hold / restart / restage / drain) for the operator to approve.

Chair registry `CHC` (`index.html:1157-1159`):

| Key | Role | Label name | Tag | Label colour `col` | Glow | Halo size `ha` | Head node `top` | Portrait geo `pc` |
|---|---|---|---|---|---|---|---|---|
| `lead` | planner | planner | ADMIRAL LD-01 | `#ffb050` | `#ffb050` | 1.7 m | `mixamorigHeadTop_End` | [2.8, 1, 0.8, 0.6] |
| `mechanic` | mechanic | mechanic | (none) | `#6fe08a` | `#3cff64` | 1.8 m | `Head` | [2.7, 0.9, 0.62, 0.55] |
| `sentinel` | sentinel | sentinel | SN-100 | `#ff6b5e` | `#ff3030` | 1.6 m | `MainEye` | [3.4, 1.08, 1.04, 0.15] |

Other per-chair numbers: hover-proxy radius `hr` 0.85/0.9/0.9; working-halo gain `hk` 1/1/0.55; sentinel label offset
`lo` 1.15 m (others 0.42 m). Needs-you source icons: planner ✎ `#ffb050`, mechanic ⚒ `#7fe3ff`, sentinel ◉ `#ff4a4a`
(`NSRC`, `index.html:1444`).

### 4.1 Planner (ADMIRAL LD-01)

**Look.** A tall, upright naval officer droid, 1.904 m including a peaked officer's cap with a bill, a brass crest star
with ring and laurels, eye slits under the bill, a mouth grille holding a **cigar**, big flat pauldrons, a long coat with a
half-belt and two brass buttons on the back, blocky two-segment gauntlet hands. Idles with a parade-rest clasp (palms out,
left over right). One coat colour, brass trim, no slot colour, ever.

| Material | Value |
|---|---|
| `Coat`, `CoatLight` (textured) | recipe `paint` **`#5a7350`** (muted olive), metal 0.06, rough 0.62, full wear; head/neck parts above 1.69 m → `steel` |
| `PlateNew` (textured) | `steel` **`#5a5e64`**, metal 0.45, rough 0.45, wear 0.3 |
| `Dark` | `#24262a`, metal 0.55, rough 0.48 |
| `Brass` | `#b08a4a`, metal 0.2, rough 0.5 |
| `BrassDull` | `#7a6036`, metal 0.2, rough 0.6 |
| `Bill`, `Torn`, `Bolt`, `Chrome`, `Hose`, `Scorch`, `Weld`, `RibA/B/C` (medal ribbons) | flat factors |
| `LeaderGlow` (slotTint, strength 5) | eye slits; the cap star at 0.22× the slit level; emissive **`#ffb050`** |
| `CigarEmber` (strength 4, **no** slotTint) | emissive `#ff1a03`-ish (factor 1, 0.102, 0.01; notes say `#ff5a1a`), base `#1f0501` |
| `CigarLeaf`, `CigarAsh` | flat |

Recipe extras: edge 0.016, dust 0.3 m, seed 3, curvature grime [10, 0.8], scuff 1.4, oil [0.7, 0.35].
Textures `leader_basecolor.webp` 26,236 B, `leader_mr.webp` 9,292 B, `leader_emissive.webp` 340 B.

**Cigar node chain** (detachable, `ship/leader.json`):

```
mixamorig:Head
  └ Cigar            pivot only; origin = cigar centre of mass; local +Y runs to the lit end
      ├ CigarMesh    176 tris: CigarLeaf / Brass band / CigarAsh
      └ CigarTip     empty at the ember centre, local (0, 0.0695, 0)
          └ CigarEmberCap   mesh, material CigarEmber
```

Cigar: 0.14 m long, r 0.011 m (0.0118 at the band), 2.2 cm left of centre in the grille, 15° down, 20° out.
Minimum clearance to the body in every clip ≥ 62.8 mm.

**Rig.** Mixamo 27 joints like the crew humanoids. Pauldrons skinned 70 % Shoulder / 30 % Arm so they tilt on big
reaches.

**Clips.**

| Clip | Duration | Loop | Notes |
|---|---|---|---|
| Idle | 4.03 s | repeat | parade-rest clasp |
| Walk | 1.17 s | repeat | 0.735 m/s treadmill |
| Run | 0.77 s | repeat | 2.8 m/s stride, 22 frames = 0.733 s; 9° forward lean, hips bob 3.4 cm, head level, elbows 88-102°, arm pump +46°/−32° |
| Working | 5.03 s | repeat | at its chart bench (top 1.1 m in the HQ, see 05) |
| Sleep | 4.03 s | repeat | **stands at attention** in its pod, optics dark |
| Death | 4.00 s | once, clamp | the clasp releases by IK, kneels, topples |

Page speed: walk 1.15 m/s, run 2.68 m/s (= 2.053 m stride ÷ 0.767 s clip duration) when a Run clip exists, else walk ×2.2
with the clip at 1.9× and a 0.12 rad lean (`leadTick`, `index.html:1350-1371`).

**Cigar and smoke** (`index.html:1335-1390`; gallery has a copy):
- Smoke: sprites (`#c4c8d0`, radial-gradient texture, pool ≤ 70) emitted from `CigarTip` at 4.5/s; life 2.6-4.2 s; rise
  0.28-0.40 m/s, drift +x, grow to `0.1k + 0.8k·t`; opacity fades in over 0.2 s, out with age (0.45, puffs 0.6).
- Every 7-14 s a **drag**: for 1.2 s the ember flares (+1.4), then a puff of 12 bigger sprites (k = 1.7).
- Ember flicker: `max(.15, base + .18 sin(11t) + .1 sin(23.7t))`, base 0.85 awake, 0.35 asleep; asleep the ember eases to
  0 and no smoke comes, except a thin thread is described but the code emits none (rate 0 asleep).
- **Death**: 1.1 s into Death the cigar detaches (`cigDrop`), falls under gravity (9.8 m/s²) with spin, bounces (×−0.28),
  rolls flat on the deck (y = 0.2 + r) and its ember goes out over 4 s while smoke thins with it. Restart (`cigHome`) puts
  it back.
- Smoke is hidden while the Planner HQ is closed.

### 4.2 Mechanic (MX-07 "Wrench")

**Look.** A squat, barrel-chested stomper, 1.45 m, on short piston legs: one oversized hydraulic **tool arm** on the right
(welding torch + open-end wrench jaw, node `R_Tool`, tip `ToolTip`), a small **pincer arm** on the left (`L_Claw1/2`)
holding a handheld tablet, a sunk head with a wide work visor and a lamp, a **backpack with two gas cylinders** (red and
blue), a hose coil, a spares crate and a beacon. A work-order **card** (`Card`, stowed at `CardStow`) with a remedy
**mark** (`Mark`) that lights when stamped.

| Material | Value |
|---|---|
| `Paint` (textured) | **`#bc9535`** ochre-yellow, metal 0.30, rough 0.52, full wear |
| `Hazard` (textured) | black stripes `#1d1d1e` over ochre `#bc9535` |
| `PaintDk` (textured) | **`#8e6f2c`** darker ochre |
| `TankRed` (textured) | `#a6352c` |
| `TankBlue` (textured) | `#45617c` |
| `Bare`, `Gun`, `Dark`, `Bolt`, `Rubber`, `Glass`, `Torn`, `Lens`, `Copper`, `Chrome`, `Paper` | flat factors |
| `MechGlow` (slotTint, strength 2) | visor, lamp, beacon, mark; emissive **`#3cff64`** service green |

Recipe: edge 0.019, flatChip 0.715, grime 0.04, dust 0.45 m, seed 9, smooth edges 75°, curvature chips [26, 0.8],
curvature grime [8, 1.0], scuff 2.0, oil [0.66, 0.45]: the heaviest wear of any droid. Textures `mechanic_basecolor.webp`
39,710 B, `mechanic_mr.webp` 6,128 B, `mechanic_emissive.webp` 504 B.

History: a dark-steel "cohesion" coat was tried and reverted; the owner wants the original yellow (MUST).

**Rig.** 22 joints, custom names: `Hips > Spine > Chest > Head`; `R_Arm > R_ForeArm > R_Tool > ToolTip`;
`L_Arm > L_ForeArm > L_Hand > L_Claw1, L_Claw2`; `L/R_Thigh > Shin > Foot`; `CardStow`, `Card`, `Mark`.

**Clips** (`mechanic/anims/clips.py`, hand-keyed procedurally, contacts solved on the real mesh):

| Clip | Duration | Loop | Notes |
|---|---|---|---|
| Idle | 4.03 s | repeat | stands with the tablet in the pincer (unverified detail; see `#mechanic-idle` in the gallery) |
| Walk | 1.03 s | repeat | heavy stomp |
| Run | 0.47 s | repeat | high-cadence hustle, barrel pitched forward, tool arm pumping, tablet tucked to the chest |
| Working | 5.03 s | repeat | at its shop bench (0.90 m): reads the diagnosis on the tablet, checks the card on the bench at the work point, **stamps** the card (the `Mark` lights green), checks again, a second lighter confirming stamp; the mark clears at the loop end |
| Sleep | 4.03 s | repeat | powered down standing in its pod |
| Death | 4.00 s | once, clamp | MUST fall **forward or sideways, never onto its back tanks** (owner) |

Page speeds: walk 0.6 m/s, run 2.44 m/s (`CHDEF`, `index.html:1126`).

### 4.3 Sentinel (SN-100)

**Look.** A head-first, **horizontal flying squid hunter**: a rounded armoured head pod, a dense cluster of **red eyes**
at the front (one big `MainEye` iris + 12 small eyes `Eye01..09, Eye11..13`; there is no Eye10), and **8 armoured
tentacles streaming behind** (two slightly larger front work arms with claws). Like the Matrix sentinels in spirit, not a
copy. It hovers; it has no legs.

Rejected (MUST NOT come back): the ARGUS bell, a squat skull ("butt head"), a splayed-leg version ("cockroach"),
tentacles hanging down like legs.

| Material | Value |
|---|---|
| `Hull` (textured, 256² atlas) | worn coat, sampled ≈ **`#938879`** grey-tan over gunmetal; chips at the rear lip and side edges, grime where it tucks under |
| `HullLight` (textured) | worn plate edges and keels, sampled ≈ `#bdbab4` |
| `Whip` (textured) | tentacle armour bands and gunmetal hoses, sampled ≈ `#aea79a` |
| `Dark` | bowl, seams, sockets, linear (0.011, 0.012, 0.016) |
| `Bezel` | chrome sockets and ball joints, (0.30, 0.31, 0.34), metal 0.8 |
| `DeadGlass` | unlit lenses |
| `SentinelEye` (strength 1.3), `SentinelGlow` (strength 1.2) | eye lenses / master iris, tip and belly lamps; the 128×64 texture is baked **red** (left half: lens with a hot core; right half: the master iris rings) |

Textures `sentinel_baseColor_1.webp` 6,914 B, `sentinel_emissive_1.webp` 908 B. The paint was built procedurally in the
model script (`sentinel/build/kbuild.py`), not by the shared paint baker. Sampled colours are approximate (unverified as
design values).

**Rig.** 64 joints: `Root` (floor) > `Body` (head pod and hub; carries the hover) > `Belly`, `MainEye`, `Eye*` (scale =
blink / scan), and 8 chains `Arm{k}_0..4` + `Tip{k}` (k = 0..7). Each tentacle is solved per frame by damped
Gauss-Newton: near a procedural prior, optional tip target, kept out of the head (BVH) and above the floor (or lying on
it), then temporally smoothed (`sentinel/anims/kclips.py`).

**Clips.**

| Clip | Duration | Loop | Notes |
|---|---|---|---|
| Idle | 4.00 s | repeat | hover bob (Body ±2.5/3/4 cm), slow trailing fan of tentacles, blinks |
| Walk | 2.00 s | repeat | glide; tentacles trail back |
| Run | 1.00 s | repeat | fast glide, body dipped 5 cm, tentacles stream |
| Working | 5.00 s | repeat | at its instrument wall: hovers 1.3 m off the wall (gallery `edge`); the two front work arms work the screens (arm detail unverified) |
| Sleep | 4.00 s | repeat | settles onto its dock, tentacles in a loose tangle on the floor |
| Death | 4.00 s | once, clamp | eyes flicker then go out one by one (from 0.5 s), tip and belly lamps out (from 0.9 s), drops to the floor, tentacles fall limp |

Page speeds: walk 1.0 m/s, run 3.0 m/s. The hover is baked into the clips (Body translation); the page places the root
on the floor. The watch layout carries `hoverY: [1.4, 1.7]` and `dockR 1.3` (see 05); the page does not read `hoverY`
(unverified whether intended).

### 4.4 Host-chair behaviour notes

- The planner, mechanic and sentinel use their building's own nav (`bridgePath` on the host layout, `index.html:1067-1092`),
  a simpler walker than the crew's: follow the path, turn at 6-7 rad/s, cross-fade clips 0.3 s.
- A host building comes **empty**. Its droid exists only after **host training** (`hTrain`, 12 s, `index.html:1653`);
  until then the droid's root is hidden (`index.html:1848`) and the building shows CLOSED. One droid per host building;
  the Train command disables once it has one. Demolishing discharges it ("discharged" float, `index.html:1833`).

---

## 5. Rigs and the joint-limit testing standard

Every rig MUST pass the joint-limit test before it ships (owner requirement, 2026-12-02):

1. Bake a "JT" action with one extreme pose per joint (per 3 frames), every joint bent to **both limits**.
2. Render each extreme from **3 views**, zoomed on the joint, with **backfaces shaded magenta** so holes and flipped
   faces show.
3. Fix tears by capping split seams with fans oriented from the neighbouring face winding, and add **ball-joint plugs** at
   pivots. Re-run until clean.
4. Also run the numeric QA on the evaluated skinned mesh (`check.py` per droid): floor (min z ≥ 0 every frame), foot
   slip (mm/frame against the treadmill speed), loop seams (first = last pose), interpenetration (BVH triangle pairs
   between non-adjacent parts against the rest baseline), and the bench (nothing below the 0.90 m top over its footprint).

Known accepted residues: upper arm vs chest side under the pauldrons (hidden), crotch flaps touching (reviewer),
hand-on-hand contact in the planner's clasp (22-33 pairs).

Tools per droid (originals in `/home/claude/droids/`, copies in `fleet-world/reference/pipeline/` where the 08 doc lists
them): `jtest.py` / `cjoint_test.py` / `scripts/joint_test.py`, `joint_sheet.py`, `check.py`, `www/view.html?bf=1`
(magenta backfaces), `st=0.37` (adds the bench).

---

## 6. Behaviour in the world

### 6.1 States

Member state strings (`SC`, `SWORD`, `index.html:560-561`):

| State | Shown word | State colour | Meaning |
|---|---|---|---|
| `working` | working | `#f7bd4e` amber | has a claim; goes to its bench and works |
| `idle` | idle | `#5fce9b` green | awake, nothing claimed |
| `asleep` | asleep | `#7f97b0` | box stopped by the scheduler; sleeps in its pod; wakes on work |
| `silent` | silent | `#ff5147` red | awake but stopped ticking: dead until restarted |
| `held` | paused | `#8aa0b8` | held by the operator / demolition; frozen in place |
| training | (queue) | – | not a droid yet: a queue entry with a reserved seat |

### 6.2 State → behaviour (crew)

`updateDroid` (`index.html:2487-2538`) and `finishDroid` (`index.html:2555-2578`):

| State | Goal | Clip | Lights `emk` | Halo | Other |
|---|---|---|---|---|---|
| working | its seat's approach/work mark, facing the bench (`seatPts`, `index.html:2484`) | Run while far (if it has Run), Walk, then **Working** on the mark; builder: ClimbUp → Working on the bench → ClimbDown when it stops | 1.7 + 0.35 sin(3.2t) | on, pulsing | cubicle wash and seat trim light up (6.8); bench monitor flickers |
| idle | an idle spot, a "watch" spot, or its own desk (6.4) | Walk / Idle; at a spot with clip `work` (humanoids only) plays Working | 1 | 0.45 | strolls (never runs) |
| asleep | its own **pod** (`st.pod`, facing `podFace`) | Walk there, then **Sleep** (0.9 s cross-fade) | 0.14 + 0.08 sin(1.57t), eased slowly (rate 1.2) | 0.32 | pod ring + beam in the slot colour pulse (`podFx`, `index.html:2547`) |
| silent | a death spot chosen by `deathPlan` (6.7) | stumbles there (0.7 m/s, Walk), turns, then **Death** (clamped) | 1 (lights stay; Death clip itself does not dim) | 0.25 | red alarm ring pulses outwards (r 0.5-0.62, ×1→1.8 per 0.83 s); say "no signal"; a silent finding opens |
| held | none | mixer time scale **0** (frozen mid-pose) | 1 | 0.45 | say "paused" |

Wake: a sleeping crew member wakes (asleep → idle) on work; the sim does it with probability 0.3 per sim tick
(`simTick`, `index.html:2580`). The scheduler (`schedTick`) also moves boxes between asleep and awake.

On a sim tick (every 4.5 s, one random non-asleep non-silent non-held droid): a working droid finishes with p = 0.6 ("+1
PR" for builder, "+1 merged" for reviewer, "+1 ready" for triage, floated over the droid in green-blue text for 1.9 s)
and goes idle; an idle droid claims work with p = 0.7 if the board has ready items. This is demo simulation only; crew
MUST drive states from real data (see the integration docs).

Run on duty start (patch13): a droid whose state just turned `working` and is away from its bench runs: builder
1.25 → **2.75 m/s**, humanoids 1.4 → **3.0 m/s** with a Run clip; without a Run clip the Walk clip plays at 1.9× with a
forward lean (0.12 rad humanoid, 0.05 rad builder) at 2.2× speed. Idle droids always walk (builder 1.25 m/s, humanoids
1.4 m/s).

### 6.3 Crossfades

| Transition | Fade |
|---|---|
| default `playClip` | 0.25 s fade in/out |
| into Sleep | 0.9 s |
| builder bench phases (Working ↔ ClimbDown) | 0.2 s |
| into ClimbUp, out of ClimbDown to Idle | 0 (hard cut: the clips are built to match Idle frame 0) |
| host chairs (`chClip`, `ldClip`) | 0.3 s |

### 6.4 Idle spots and routines (crew)

`pickSpot` (`index.html:2419-2432`), spots from the room layout (`LAYOUT.spots`, schema in 05):
`[kind, x, z, face|null, clip, {triage, reviewer, builder: weight}, [tMin, tMax]]`.

| Spot kind | Clip | Weights T/R/B | Stay | Notes |
|---|---|---|---|---|
| console (3) | work | 6 / 2 / 1 | 5-10 s | the room's console screen |
| desk (2) | idle | 0 / 3 / 2 | 4-8 s | in front of the triage office desk; **only while the triage is awake** (`deskBusy`) |
| holo (2) | idle | 2 / 3 / 2 | 5-9 s | only in room variant A (holo table) |
| look (5 faced, 4 free) | idle | 1-2 / 1-2 / 1 | 2-6 s | windows and props |
| **watch** (dynamic) | idle | reviewer 5 at a working builder, 2 at others; triage 4; builder 1 | 5-9 s | stand just **outside** a working teammate's cubicle opening, never inside, looking at its bench; one watcher per worker; leaves when the mate stops working |
| **own** desk | idle | builder 5, triage 4, reviewer 2 | 6-12 s | at its own work mark |

Rules:
- A spot is reserved (`sp.by`); nobody else takes it. On leaving, the droid avoids picking the same spot next.
- A spot the droid **does not fit** (nav clearance < `droidR − 0.08`) is never picked (patch16b fix 3). Builders were
  walking at console spots 0.6 m from the console until the stall logic gave up.
- Idle droids never idle in pods (owner rule).
- Wait between spots: 0.8-2.5 s; if no spot fits, retry after 2 s.
- If blocked twice (two stalls) on the way, an idle droid gives up the spot and picks another after 0.4-1.2 s.

### 6.5 Navigation, collision and stall avoidance (crew)

Data structures and the A* are specified in 05. In short (`index.html:574-611`, `2331-2460`):

- **Clearance field**: 25 cm cells over the room floor; each knows its distance to the nearest wall rectangle and which
  cubicle it is in (`cube`: 0 aisle, −1 the triage office, 1-9 cubicles).
- **A\***: 8-connected, cells where `clr ≥ droidR + 0.04` (near the start or goal, down to 0.12 m within 0.9 m).
  **Another droid's cubicle or the office costs 1e5** (a way out only if the droid is already inside). Parked droids
  (anchored, acting or not moving) block their discs; a goal occupied by someone is planned anyway. If no path exists
  around parked droids, plan through them (`hard=2`) and let the stall logic sort it out. Then the path is pulled
  straight with a 0.12 m line-of-sight test that also refuses foreign cubicles.
- **Waypoints**: advance when within 0.4 m; arrive within 0.08 m.
- **Steering** (`steer`): local avoidance of other droids' body circles within `rr + 1.4 m` and of room props (`Z.obs`)
  within `rr + 1.2 m`, by turning sideways; slow to 0.3× when nearly touching head-on; following a droid going the same
  way does not count as stalling.
- **Cubicle guard** (patch16b fix 2): a step, a yield sidestep or a collision push that would put the droid's centre into
  someone else's cubicle (or deeper into one it is in) is refused (`offCube`, `pushOk`); inside a foreign cubicle the
  droid may only move out along its path.
- **Stall watch**: no progress (> 0.1 m closer) to the current waypoint for **1.6 s** → `tries++`; idle droids give up
  after 2; others **shoo** idle droids ahead (they release their spot and move on), then a **face-off** rule: if a
  stalled rival within `rA + rB + 0.8 m` is more urgent (working > asleep > idle; ties by list order), this droid backs
  off sideways at 0.8 m/s for 1.0 s of a 1.6 s yield, then replans.
- **Collision** (`collide`, `index.html:2438-2460`): pairwise circle separation with `rA + rB`, up to **6 relaxation
  passes**, stopping after pass 3 once the deepest overlap is < 2 mm (patch16b fix 4). Anchored droids (on the bench,
  silent, held, or at their mark working/asleep) never move; between two free droids the idle one takes 85 % of the
  push. If one is pinned against a wall or a foreign cubicle the other takes it all; if neither can go straight back the
  mover slides along the contact. Then walls push every free droid's circle (radius `droidR − 0.08`) out of the wall
  rectangles and inside the room.
- **Body circles** (`bodyC`): builder r 1.25 m at the root; humanoid r 0.42 m; a **dead humanoid** r 0.95 m centred
  0.95 m ahead of the root (where it lies).

### 6.6 Seats, bays and the builder's bench phases

- Seat 1 (`kind:"desk"`) is the triage's office; seats 2-10 (`kind:"cube"`) are cubicles. `pickSeat` gives a triage only
  the desk and others only cubicles; a room has at most one triage (`trainWhy`, `index.html:2608-2612`).
- Work mark = `bench + n·edge`; approach mark = `bench + n·(edge + approach)` (builder only, when it has ClimbUp); facing
  `atan2(−n.x, −n.z)` (`seatPts`).
- Builder sequence: walk to the approach mark → turn to face (< 0.04 rad) → root jumps to the work mark, phase `up`,
  ClimbUp (no fade) → phase `bench`, Working → when no longer working (and not frozen) phase `down`, ClimbDown → phase
  `floor`, root back to the approach mark, Idle (no fade) (`benchPhase`, `index.html:2540`). While on the bench the droid
  is anchored and its label rises 0.55 m.
- A silent or held builder on the bench freezes (time scale 0) where it is.

### 6.7 Death placement (patch16b fix 1)

The v6 room is a tree of corridors; a fallen reviewer (1.9 m long) or dead builder (2.5 m) in a corridor would cut the
room off for builders (2.6 m across). `deathPlan` (`index.html:2359-2402`):

1. Candidate spots: the current spot and rings at 0.5/1/1.5/2 m (16 each), reachable in a straight stumble over open
   floor not in someone else's cubicle; for humanoids 24 facings each (15° steps alternating around the current facing).
2. Humanoid facings must have 0.45-2.2 m of open floor ahead (no wall < 0.35 m clearance, no foreign cubicle, no droid).
3. Score = 2 × stumble distance + 0.04 per facing step; a candidate whose body **cuts off** more than 6 cells of
   builder-passable floor (flood fill of 3×3-cell-wide passages with `clr ≥ 1.35 m`, other bodies removed) gets +100.
4. The droid stumbles to the chosen spot at 0.7 m/s, turns (7 rad/s) to the facing, then plays Death.
5. Fallback: stay and use `deathFacing` (first facing with 2.2 m clear ahead).

Its own cubicle does not count (nobody else needs it).

### 6.8 Halos, rings, labels and slot colour

Slot colours (`SLOTS`, `index.html:563`; seat i → slot i mod 10):

| Slot | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Name | Red | Orange | Yellow | Lime | Mint | Cyan | Blue | Violet | Magenta | White |
| Hex | `#ff4646` | `#ff8f1f` | `#ffd400` | `#95f53a` | `#2cf5a6` | `#27d4ff` | `#3e6bff` | `#9a5cff` | `#ff40c8` | `#f2f4ff` |

Where the slot colour appears (and nowhere else):
- **Floor halo** (`workHalo`, `index.html:2464`): an additive plane of size `2 × (droidR + 0.35)` under the droid, radial
  texture with a bright ring at 78 %. Level eases at 3/s to: working 1, idle 0.45, asleep 0.32, silent 0.25. Opacity
  `level × (0.55 + 0.35 p)`, p = 0.5 + 0.5 sin(3.2t) while working (else 0.5); scale pulses +6 % while working. It stays
  on the floor while the builder is on the bench, and only shows on the bench if working.
- **Cubicle floor wash and seat trim** (`seatLight`, `index.html:2473`): the room kit's `Seat0..9` materials glow
  3.2 + 0.5 sin(3.2t + i) while their droid works, 0.22 while occupied but not working, 0 when empty; a soft-edged floor
  wash over the cubicle (or office) fades in (rate 2.5/s) to opacity 0.5 ± 0.08 only while working. This is the
  far-view at-a-glance status the owner asked for.
- **Name label** (`labels`, `index.html:2941`; CSS `index.html:63-69`): a dark pill with a 3 px left border and a 7 px
  glowing dot in the slot colour; text `box · seat N · state`. Shown when the camera is near (< 40 m), on hover, when
  selected, or while Alt is held. A second "say" bubble shows the current work (`doing`) when near, "no signal" when
  silent (always), "paused" when held, "held · #N reason" when the scheduler holds it, "✉ answering you" when busy.
- **Pod effect** while asleep: ring r 0.5-0.98 m on the floor and a 2.1 m tapered beam, both additive slot colour,
  pulsing at 1.6 rad/s.

Not slot-coloured:
- **Selection ring**: amber `#f7bd4e` (green `#5fce9b` in a multi-select, cyan `#5fd6ff` when highlighted from the HUD),
  r 0.55-0.66 m (`index.html:832`).
- **Alarm ring** when silent: red `#ff5147`.
- **Hover glow** (`glowMats`/`setGlow`, `index.html:849-862`): a two-layer additive shell over every mesh (back-face
  inflated 0.035 m at 0.55 opacity, front inflated 0.004 m at 0.22), skinned so it follows the clip. Prototype colour:
  the slot colour (crew) or white `#eef3fa` (chairs). The implementation SHOULD keep the slot colour for crew hover since
  it marks the member, not the body paint (open question 10.3).
- **Spawn effect** when a trained droid arrives: at the room door (doorX, doorZ − 2.6), a ring expanding 6× and a 3 m
  column fading over 1.2 s in the **room** colour.

Chairs: a **static white** floor circle `#eef3fa` (size `ha`) for all three; working halo pulses like the crew's (times
`hk`); asleep 0.32, silent 0.25, idle 0.45. The circle is raycast onto whatever floor is under the droid (pod pads, the
sentinel's dock) every 0.3 s; when dead it moves under the body's mid bone (planner `mixamorigSpine`, mechanic `Spine`,
sentinel `Body`; patch20). Selection ring amber r 1-1.18 scaled by `ha × 0.44`, pulsing ±3 %.

### 6.9 Emissive by state (all roles)

| Role | Working | Idle | Asleep | Silent / dead |
|---|---|---|---|---|
| crew | ×(1.7 ± 0.35 at 3.2 rad/s) | ×1 | ×(0.14 ± 0.08), only once the Sleep clip plays | ×1 (prototype). SHOULD dim with Death like the gallery does (to 0.06 over 1.2 s from 0.7 s) |
| planner | ×(1.5 ± 0.3) | ×1 | ×0.04 (crest dies, optics dark) | ×1 (cigar goes out) |
| mechanic, sentinel | ×1.4 | ×1 | ×0.05 | ×0.03 |
| planner HQ brass trim | ×0.8 (+0.5 pulse on building hover) | | ×0.45 | |

Eases: crew rate 3/s (1.2/s into sleep), chairs 2/s.

The sentinel watch's instrument screens (`Instrument0..7` materials) breathe ×(0.85 ± 0.15) and turn **red, pulsing
1.1 ± 0.9 at 5 rad/s** while any critical finding is open (`chTick`, `index.html:1139`).

### 6.10 Chair-droid routines

`chTick` (`index.html:1139-1153`) for mechanic and sentinel; `ldPlan` + `leadTick` (`index.html:1327, 1350`) for the planner.

| State | Planner | Mechanic | Sentinel |
|---|---|---|---|
| working | run to `workMark` (chart bench, x 6.93, z −1.8, facing +x) → Working | run to `workMark` (shop bench, 0, −4.98) → Working (stamps a card) | glide to `workMark` (0, −3.7, facing the instrument wall) → Working |
| idle | walk between 8 spots (window, helm, telegraph, fleetStatus, tableE, tableSW, comms, liaison), 5-16 s each, Idle | 6 spots (orders, toolWall, parts, layoutTable, lift, gantry), 4-10 s | 3 spots (survey, logs, sensors), 5-12 s |
| asleep | walk to its pod (`podMark` −7.2, −2.0), Sleep at attention | pod (−5.2, −0.3) | dock (3.3, −0.9) |
| silent | stop, Death (cigar drops at 1.1 s) | Death | Death |

Spot coordinates are building-local, in the host layouts (see 05). Halo on only while working at the mark.

Planner demo cycle (prototype only): every 35-55 s it re-rolls: 5 % silent (90 s, toast "The planner went silent ·
restart it"), 52 % working, 29 % idle, 14 % asleep (22 s). Restart brings a silent chair back to idle with a "↻
restarted" float. Mechanic and sentinel states follow the sustainment sim (a working state while a diagnosis or remedy
is being written).

### 6.11 Training and arrival

- Crew training (`train`, `trainTick`, `index.html:2614-2627`): costs 2 CPU + 4 GiB on the host meter, reserves the seat
  (its "+" marker hides), runs **12 s** (`TRAIN_S`) in a per-room queue; then the member is created idle and the droid
  spawns at the door with the spawn effect and a "+1 role" float.
- A room's crew can only be trained when its building is finished and not being demolished.

### 6.12 Building open / closed and mixers

While a building is closed, its interior is hidden and its droids' **mixers are not stepped** (their simulation keeps
running): `mixDt` (`index.html:1602`). With the locked single-building view, other buildings' droids are hidden and their
mixers wait. Labels show only for droids in an open building.

---

## 7. The selected-droid video-call portrait

When exactly one droid (crew or chair) is selected, the side panel shows a small **live video call** of it
(patch24, refined by 20/22/25/26). Implementation: `pSubject`, `pLights`, `pBackdrop`, `pOverlay`, `pView`
(`index.html:1884-1911`, `1241-1257`); drawn by a second WebGLRenderer each frame (`frame`, `index.html:2975-2981`).

### 7.1 What is rendered

- Only the droid: its meshes are put on **layer 1** and the portrait camera sees layer 1 only. Additive, transparent
  basic, sprite and glow-shell meshes are excluded (no halos, rings or labels in the call).
- Three directional lights + one hemisphere of its own, also on layer 1 (so the world is unaffected):
  key `#fff4e6` 2.4 (camera-right, +1.6 m up), fill `#a9c8ff` 0.9 (camera-left), rim 1.6·√g from behind and above,
  coloured toward the droid's accent (`col` lerped 35 % to white), hemisphere `#dfe9ff`/`#1a1f28` 0.75. Gain `g`
  (`PLG`): triage **1.9** (dark body), reviewer 1.1, others 1.
- Accent colour `col`: crew → the **room** colour; chairs → their `CHC.col`.
- Backdrop (CSS background of the tile): an 80 × 100 canvas, `#0a111c` with a radial glow of `col` (0.42 → 0.12 → 0),
  nine soft bokeh discs (every third warm `rgba(255,236,200)`), seeded by the colour, and a dark gradient at the bottom.
  Generated once per colour, prewarmed after loading.
- Camera: perspective, near 0.05; aspect from the tile.

### 7.2 Framing per role (`PFR`, `index.html:1884-1885`)

`ly` = look-point height factor, `fw` = look point moved forward, `d` = camera distance, `cy` = camera height offset,
`fov` in degrees.

| Role | Framing |
|---|---|
| reviewer, triage, planner, mechanic (humanoid with a `Head` bone) | look at the **Head bone** + 0.14·hu, where hu = hips-to-head length clamped 0.25-1.2 m (kept from life when silent); camera 2.1·hu in front of the face, height +0.12·hu, fov 28 |
| triage (special) | look point −0.12·hu, camera **below eye level** (−0.22·hu) and 0.3·hu to the side: its Working clip bows the head and the dreadlocks would hide the face (patch26) |
| builder | look 0.62 × body height, 0.3 m forward; camera 2.5 m out, +0.55 m, fov 30 |
| sentinel | look −0.1 below the `MainEye` world position; camera 2.6 m out, +0.25 m, fov 30 |
| chairs (geometry `pc`) | look at `top` node; `[dist, camHeightFactor, lookHeightFactor, camLift]` × head height |
| silent humanoid | camera height +1.1·hu: **looks down a little at the body on the floor** (patch25) |

- The camera always stands **in front of the droid's face**, along the root's facing, whatever is in between. Its near
  plane is pushed just past the nearest obstruction (bench, monitor, partition) found by 6 rays from the camera to the
  face and chest (`pNear`), so the face is never hidden and the view never swings to a cluttered ¾ angle (patch20).
- Webcam sway: ±1.8 cm sideways at 1.1 rad/s, ±1.2 cm up at 0.83 rad/s, random phase per droid; slowed to 0.45× speed
  and 0.4× amplitude when asleep; none when silent.

### 7.3 Overlays (`#pcall`, CSS `index.html:15-33`)

```
+------------------------------------------+
| ● LIVE 01:23                      ▂▄▆█   |   red pulsing dot, call timer mm:ss since selected; 4 signal bars
|                                  WORKING |   state pill (state colour), top-right under the bars
|                                          |
|              (the droid, live)           |
|                                          |
| claude-builder · builder                 |   name chip: box name · role ("host planner" for chairs)
+------------------------------------------+
```

- Signal bars lit by state (`PSIG`): working 4, idle 4, held 3, asleep 2, silent 0.
- Fonts: display face for LIVE and the pill (8 / 7.5 px), mono for the timer and chip (8.5 px).
- The name chip takes the whole bottom line with an ellipsis; the pill sits top-right (patch26: they never collide).
- The tile's earlier scanline overlay (`#portrait::after`) is turned off.

### 7.4 Asleep and silent treatment

- **Asleep**: the canvas is dimmed with `filter: brightness(.5) saturate(.6)` and a centred "asleep" in mono letter-spaced
  `#cfe0ff` at 0.8 opacity; the live Sleep clip keeps playing slowly; the sway slows.
- **Silent**: the call keeps rendering until the droid has been visible on screen for **1.2 s** (its building open, the
  Death clip reaching its end pose), then **freezes that frame**: `filter: grayscale(1) brightness(.55) contrast(.9)` and
  a centred "SIGNAL LOST" in `#ff8a7a` with a red glow. The signal bars go empty. If the droid is already dead when
  selected, the same rule applies (patch25).
- Member-card thumbnails (cards in the room crew list, group, training queue) are **stills**: one 72 × 72 render per
  role × state (Idle at 0.4 s for idle/asleep/held, Working at 0.4 s for working, the last Death frame for silent),
  cached, rendered in idle time after loading (`snap`, `snapWarm`, `index.html:888-915, 1880`). Only the one-member
  portrait is live.

### 7.5 Requirements

- The portrait MUST be live (the droid's current clip), face-on, head-and-shoulders, the droid only.
- It MUST NOT show the world behind the droid; the coloured bokeh backdrop stands in for it.
- It SHOULD cost one extra small render per frame only while a single droid is selected.

---

## 8. The Droid Clip Gallery

`fleet-world/reference/gallery/index.html` (+ `gallery/m/`): a standalone page, three.js 0.160 (import map, ACES tone
mapping, exposure 1.05, sRGB), "a workshop contact sheet; every droid and every clip at once".

- **Monitor**: one large view with OrbitControls (1-14 m), UnrealBloom (strength 0.65, radius 0.45, threshold 0.82,
  toggle), a 3.2 m floor disk `#1d2128`, a 6 m grid, a white floor ring r 0.66-0.69 tinted with the chosen slot.
  Controls: droid buttons, clip buttons (disabled when the droid lacks the clip), "Station sequence" (builder only:
  Idle ×2 at the approach mark → ClimbUp → Working ×2 → ClimbDown, looping), crew slot swatches (10 slots + command brass
  `#ffb050`, service green `#3cff64`, sentinel red `#ff3030`), Bloom, Sparks, Half speed. A HUD line `Name · Clip ·
  duration`; facts per droid (`gallery:122-127`).
- **Board**: one row per droid (Reviewer, Triage, Builder, Planner, Mechanic, Sentinel) × columns Idle, Walk, Run,
  Working, Sleep, Death, ClimbUp, ClimbDown: 38 live cells rendered by **one** renderer with scissor viewports; cells
  without the clip say "No step-in clip yet". One-shots hold the last frame 1.2 s then replay (Death 4 s for the
  planner so the cigar can settle). Loops start at staggered times.
- Benches show in Working and climb cells: the standard workbench at each droid's `edge`; for the sentinel an
  **instrument wall** stand-in (2.4 × 1.5 m frame, three screens: centre red `#ff3030`, sides `#3fa9ff`, brass gauges).
- Lights: hemisphere `#b8c4d8`/`#1a1c22` 1.0, key `#f2f4ff` 2.2 from front-left-above, rim `#8fa6d0` 1.4 from behind.
- Effects: sparks (300 points `#ffc070`, bounce off the bench top and floor) at each humanoid hammer impact (right hand
  bottoming out below 1.08 m) and from the builder's `Spark` node while it is scaled up; the planner's cigar smoke and
  cigar drop on Death; all emissives fade on Death.
- Droid lights in the gallery: crew `#ffd2a0`, planner `#ffb050`, mechanic `#3cff64`, sentinel `#ff3030` (`GLOW`,
  `gallery:143`). Materials are made double-sided in the gallery only.
- Deep links: `#<role>-<clip>` (e.g. `#builder-sequence`, `#sentinel-death`); legacy keys `c7`, `grok`, `codex`, `leader`
  also accepted.
- Prose sections: the workbench (asset, clearances, cost) and how the builder's climb fits the station.

The implementation SHOULD keep a gallery (dev route or Storybook-like page) as the review surface for every model and
clip change, using **role names** in its rows and links.

---

## 9. Known residual flaws

Crew:
1. Humanoids have **no step-in clip**: they walk onto the work mark and cut to Working (0.25 s fade).
2. Crew lights **do not dim on Death** in the page (they do in the gallery).
3. The placeholder body (`makeBody`, shown until models load) still tints its visor with the **vendor colour**; MUST be
   removed or made role-neutral.
4. Reviewer Working: upper arm vs pauldron 86-94 triangle pairs (hidden in the shell); head vs chest 6 pairs at the chin.
5. Reviewer source mesh has one loose unweighted vertex (3620) inside the torso; harmless.
6. The humanoid Run clips key only the moving bones (23 channels); any rig change MUST re-merge them.
7. Silent builders on the bench freeze mid-pose rather than dying (no on-bench Death).
8. Stalls still happen in dense rooms (`?stress=1`): the yield/shoo logic resolves them within seconds but they are
   visible. See 05 for the stress check.

Planner:
9. Run arm pump partly hidden by the pauldrons; upper arm sinks into the pauldron at full back-swing; a bright thigh
   plate flash when the thigh is raised toward the key light.
10. Cigar reads mainly as the orange ember dot at page distance; the ember halo is large under bloom; no modelled bite.
11. Clasped hands: stacked palms, 22-33 contact pairs. Death kneel: right heel sinks into the thigh (40 pairs, low rear
    view only); left upper arm touches the chest (≈100 pairs); head into collar at frame 7 (20 pairs).
12. Pauldrons are big flat slabs; hands blocky; eye slits nearly white without bloom.
13. The page's asleep smoke "thin thread" is not emitted (rate 0 asleep).

Mechanic / sentinel:
14. The mechanic has no tag in its label (`CHC.mechanic.tag` empty) while the others show one.
15. Sentinel coat colours are only sampled from the texture (no recipe); `hoverY` is unused by the page.
16. Chair droids use the simpler host walker: no collision with each other (each building has one droid, so moot).

Portrait:
17. Triage framing is a special case (below eye level) to dodge the dreadlocks in Working.
18. The software-GL path (headless review) is slow with canvas filters; backdrops avoid filters for that reason.

---

## 10. Open questions

1. Should crew lights dim to near zero on Death (as in the gallery) or stay lit? Recommend dim (consistent with chairs).
2. Should the mechanic get a visible tag ("MX-07")? The model notes call it "MX-07 Wrench" but the page shows none.
3. Hover glow colour for crew: slot colour (prototype) or white like the chairs? The owner's rule limits slot colour to
   label, floor ring and wash; the hover shell is an overlay, not the body, so it was left in slot colour. Confirm.
4. Should humanoids get a step-in clip (like the builder's climb) so they do not cut into Working?
5. Rename the `slotTint` glTF extra (it now means "role glow"): requires re-exporting or a load-time alias.
6. Should more than one droid of the same host role ever exist (e.g. several mechanics)? The prototype allows one per
   host building.
7. Which death behaviour for a builder on its bench (freeze, or ClimbDown then Death)?
