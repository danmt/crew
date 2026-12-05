# 08: Asset pipeline

This document explains how every 3D asset in the Fleet World prototype was made, how it was shipped to the browser, how it was checked, and how to rebuild it. It is written for an implementer who has never seen the prototype. Doc 04 covers what the droids look like and how they behave. Doc 05 covers the room layouts. This doc covers **how the files were produced**.

Conventions:

- **MUST / SHOULD / MAY** follow RFC 2119.
- "Reference" paths are relative to `fleet-world/reference/` on this branch.
- `pipeline/…` means `fleet-world/reference/pipeline/…`. That folder holds copies of the build scripts, made for this spec (section 12).
- **unverified** marks a claim taken from notes or transcripts that could not be re-run or checked against a file.
> **The shipped assets are final. Implementing Fleet World in crew does not require regenerating anything.**
>
> These are the finished runtime assets:
>
> - `fleet/m/` (including `v6/` and `host/`)
> - `gallery/m/`
> - `buildings/m/`
> - `room/ship6/` and `room/shipH/`
> - the room and building build scripts in `room/`, with their PNG and JSON inputs
>
> The implementation **MUST** use these files as they are (renamed by role, section 1). Regeneration is **optional**. It is needed only to change a model, a clip, a coat or a building. This document records how every source was made, so that such a change is possible. Appendix A lists every runtime file.

- The original working tree was `/home/claude/droids/` (called `$DROIDS` below). It is several GB of `.blend` files, renders and caches, and is **not** on this branch. Only the small scripts were copied into `pipeline/`. Many scripts hard-code that root (73 absolute paths across the copied scripts). Before running anything, either recreate that layout or replace the root with an environment variable (section 11.3).

---

## 1. Roles, not vendors: the legacy-names table

The product owner's rule: **a droid's model, paint and behaviour are chosen by its role alone.** The roles are triage, builder and reviewer (crew), plus planner, mechanic and sentinel (host). The vendor behind a box (claude, codex, grok, kimi) has **no visual effect**. There are no vendor variants.

The prototype's source folders and some shipped file names still use the vendor names they were first built under. Doc 04 has the main legacy-names table. This is the pipeline view of it:

| Legacy name (source dir / file) | Role | Shipped as (`reference/fleet/m/`) |
|---|---|---|
| `c7`, "Claude droid", `ClaudeDroid` mesh, `variants/simple2/` (tag `L11`), `anims4/`, `c7_*.webp`, `paint/recipes/c7*.json`, `runclips … c7` | **reviewer** | `reviewer.json`, `c7_basecolor.webp`, `c7_mr.webp`, `c7_emissive.webp` |
| `grok`, `GrokDroid` mesh, `grok/` (tag `G35`), `grok_*.webp`, `paint/recipes/grok*.json` | **triage** | `triage.json`, `grok_*.webp` |
| `codex`, `CodexDroid` mesh, the "spider", `codex/` (tag `C12`), `codex_*.webp`, `paint/recipes/codex*.json` | **builder** | `builder.json`, `codex_*.webp` |
| `leader`, `admiral`, "ADMIRAL LD-01", `leader/` (tag `C03`), `LeaderGlow` | **planner** | `leader.json`, `leader_*.webp` |
| `mechanic/` (tag `C01`) | **mechanic** | `mechanic.json`, `mechanic_*.webp` |
| `sentinel/` (tag `K15`), "SQUIDDY SN-100" | **sentinel** | `sentinel.json`, `sentinel_*_1.webp` |

The Droid Clip Gallery (`reference/gallery/m/`) ships the same bytes under the legacy names `c7.json`, `grok.json` and `codex.json`.

Requirements:

- The implementation **SHOULD** rename every shipped file to its role: `reviewer.json` + `reviewer_basecolor.webp`, and so on. When it does, it **MUST** rewrite the `images[].uri` entries inside each bundle to match. The textures are referenced by name from inside the glTF JSON.
- The implementation **SHOULD** also rename the source folders (`codex/` → `builder/` and so on) when it ports the pipeline into crew. The copies in `pipeline/` are already filed by role. The scripts inside them still use the legacy paths.
- The implementation **MUST NOT** add any vendor-dependent asset choice.

---

## 2. Pipeline overview

```
            concept art (crew repo shots / fal nano-banana)               ┐
                         │                                                │ reference only
            fal nano-banana 2.1 edit → orthographic turnaround views      │ (proportions,
                         │                                                │  silhouette,
            fal Tripo v2.5 multiview-to-3d → textured GLB                 ┘  details)
                         │  (overlaid against the build, never shipped)
                         ▼
  Blender 4.2.3 headless (bl.sh): PROCEDURAL hard-surface build per role
     closed primitives per bone · rigid skin · bevel + weighted normals · glow as authored geometry
                         │  <role>/<TAG>.blend
                         ▼
  Clips: hand-keyed procedural Python (riglib/clips), analytic IK, contact solved on the skinned mesh,
         baked every frame as quaternions (+ root translation), 30 fps        → <TAG>_a.blend
     + Sleep (hsleep.py / canim_sleep.py)                                     → <TAG>_s.blend
                         │
  QA in Blender: check.py (floor, slip, seams, interpenetration) · benchcheck · joint_test (magenta backfaces)
                         │
  export_glb.py → GLB ─► strip_static.py (host roles) ─► make_ship.mjs (glTF-Transform:
                    dedup · resample · prune · quantize · meshopt · webp)  → {gltf, bin64}.json + *.webp
                         │
  crew roles only: merge_run.mjs (adds the Run clip) → paint/ bake.py + pack.mjs (worn-paint atlas)
                         │
  copy (with role renames) → fleet/m/, gallery/m/
                         │
  Browser QA: headless chrome-headless-shell + SwiftShader screenshots, critical multi-angle review
```

**The key fact: every droid that ships is a procedural Blender build.** Image generation (fal) was used only for concept and turnaround sheets. Tripo was used only as a proportion and silhouette reference (overlays). An earlier pipeline cleaned and rigged the Tripo mesh itself, with "war-scar" texture loops (`scripts/`, `scars/`, `variants/baseline|dense`). The product owner judged it worse than a clean bevelled rebuild, and it is **not** what ships (section 4.4).

Rooms, buildings and the workbench are procedural Blender scripts too. Their textures are painted procedurally with numpy and PIL (section 8).

---

## 3. Toolchain and environment

| Tool | Version used | Purpose |
|---|---|---|
| Blender | 4.2.3 (`blender-4.2.3-linux-x64`, the official tarball) | every model, rig, clip, room and building; Cycles review renders |
| Node.js | v22.23.2 | `make_ship.mjs`, `merge_run.mjs`, `pack.mjs`, `dump.mjs`, `verify.mjs` |
| npm packages (`pipeline/nodetest/package.json`) | `@gltf-transform/core`, `extensions` and `functions` ^4.1.1; `meshoptimizer` ^0.21.0; `sharp` ^0.33.5; `three` ^0.160.0 (review pages); `draco3dgltf` (unused) | glTF optimisation and shipping |
| Python 3 (system) | 3.13 | layout, atlas painters (`mkext6.py`, `host_atlas.py`, `mkfloor5.py`), small tools |
| Python venv (`$DROIDS/paint/venv`) | numpy 2.x, Pillow, **xatlas 0.0.11** | the paint bake (UV unwrap + texture bake) |
| Playwright Chromium headless shell | `chromium_headless_shell-1255` in `~/.cache/ms-playwright/` | WebGL screenshots via SwiftShader |
| fal.ai | through the claude.ai Fal MCP connector (**no API key**) | concept and turnaround images, Tripo 3D |
| three.js (page) | r146 from jsDelivr (`fleet/index.html:530-533`): `three.min.js`, `GLTFLoader.js`, `SkeletonUtils.js`, `meshopt_decoder.js` | runtime |

### 3.1 Headless Blender in a box without X

The box has no sudo and no X libraries. Blender still links against X11, GL and xkb libraries, even with `-b`. The working recipe:

1. Download the Debian packages with `apt-get download <pkg>` (no root needed). One package, `libnss3`, returned 404 through apt; fetch that `.deb` directly from the debian-security pool.
2. Unpack each one into a scratch prefix with `dpkg -x <pkg>.deb $DROIDS/libs`.
3. Run Blender through the wrapper `pipeline/tools/bl.sh`:

```sh
#!/bin/sh
D=$(dirname "$(readlink -f "$0")")
export LD_LIBRARY_PATH="$D/libs/usr/lib/x86_64-linux-gnu:$D/libs/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
exec "$D/blender-4.2.3-linux-x64/blender" "$@"
```

These packages were in `$DROIDS/debs/` (Debian 13, amd64). The same set also serves Chromium (section 9):

`libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libavahi-client3 libavahi-common3 libbsd0 libcups2t64 libdbus-1-3 libdecor-0-0 libdrm2 libegl1 libgbm1 libgl1 libglvnd0 libglx0 libice6 libmd0 libnspr4 libnss3 libsm6 libwayland-client0 libwayland-server0 libx11-6 libx11-xcb1 libxau6 libxcb1 libxcomposite1 libxcursor1 libxdamage1 libxdmcp6 libxext6 libxfixes3 libxi6 libxinerama1 libxkbcommon0 libxrandr2 libxrender1 libxtst6 libxxf86vm1`

Reconstructed setup (unverified as a single script; each step was run by hand):

```sh
cd $DROIDS
curl -LO https://download.blender.org/release/Blender4.2/blender-4.2.3-linux-x64.tar.xz && tar xf blender-4.2.3-linux-x64.tar.xz
mkdir -p debs libs && cd debs
apt-get download libx11-6 libxext6 libxi6 libxrender1 libxfixes3 libxxf86vm1 libxkbcommon0 libsm6 libice6 libegl1 libgl1 libglx0 libglvnd0 \
  libdrm2 libgbm1 libxcb1 libxau6 libxdmcp6 libx11-xcb1 libwayland-client0 libwayland-server0 libdecor-0-0 libbsd0 libmd0 \
  libnspr4 libatk1.0-0t64 libatk-bridge2.0-0t64 libatspi2.0-0t64 libcups2t64 libavahi-client3 libavahi-common3 libdbus-1-3 \
  libxcomposite1 libxcursor1 libxdamage1 libxinerama1 libxrandr2 libxtst6 libasound2t64
# libnss3: download the .deb from the debian-security pool by hand (apt 404'd), save as libnss3.deb
for f in *.deb; do dpkg -x "$f" ../libs; done
```

### 3.2 Blender quirks that shaped the pipeline (MUST know)

| Quirk | Consequence / rule |
|---|---|
| Only **Cycles** renders headless. EEVEE and Workbench fail on EGL. | Review renders in Blender are Cycles CPU, and slow. Review in the browser instead (section 9). |
| Cycles renders of dark, glowing droids look **pale** compared with three.js ACES + bloom. They misled earlier look decisions. | Judge the look **only** in the browser. Use Blender renders for geometry checks such as joint tests. |
| The glTF exporter writes translation and scale channels for **every** bone, even when only rotations are keyed. | Run `strip_static.py` before shipping (section 6.2). |
| Clips key quaternions. | Pose bones **MUST** be in `QUATERNION` rotation mode, or the import and export round-trip breaks. |
| Clips are stored as **muted NLA tracks**, one per action. The exporter writes one glTF animation per track. | `export_glb.py … 1` exports every track. `exp_clips.py` exports a chosen subset. |
| three.js reads a 30 fps clip with N unique frames as running from 1/30 s to (N+1)/30 s. A cyclic clip repeats frame 1 as frame N+1. | Reported durations are about 1/30 s longer than N/30. A page that moves the root by clip duration must use the stride, not the duration (planner Run: 2.68 vs 2.8 m/s, `pipeline/planner/NOTES.md`). |
| An emissive *texture* on an atlas leaks glow across neighbouring islands in three.js. | Glow **MUST** live on dedicated glow geometry with its own material (`GlowKit`, `GrokGlow`, `CodexGlow`, `LeaderGlow`, `MechGlow`, `SentinelEye`/`SentinelGlow`). |
| Blender is Z-up with the droid facing −Y, and its left at +X. glTF is Y-up, facing +Z. | Every build script uses this frame. `export_yup=True`. |
| Running several Blender processes at once in the box is slow or runs out of memory (unverified). | Run one Blender at a time (the `variants/dense/NOTES.md` convention). |

---

## 4. Droid generation

### 4.1 What fal was used for

fal was reached **only** through the claude.ai Fal.ai MCP connector. There is no API key in the environment, and none **MUST** be stored. These endpoints were used:

| Endpoint | Use | Result |
|---|---|---|
| `google/nano-banana-2.1/edit` | Turn a concept crop (a still from the crew repo's existing droid art) into a clean turnaround sheet, then into separate orthographic front/left/back/right views | Worked. Separate side views sometimes returned `no_media_generated`; mirroring the opposite side worked instead. |
| `google/nano-banana-2.1` (text-to-image) | Mechanic concept, from scratch (no prior art) | Used as a style reference only |
| `tripo3d/tripo/v2.5/multiview-to-3d` | 4-view (or 3-view) to textured PBR GLB | **Chosen.** Front and back came out correct. |
| `tripo3d/h3.1/multiview-to-3d` | the same | **Rejected** (2026-12-02): it put the visor on the back of the head. |

Concept sources: the reviewer, triage and builder bodies started from the crew repo's existing pixel-droid art in `fleet-floor/dev/shots/` (`robot-claude`, `robot-grok`, `robot-codex`). The sentinel came from the crew prototype `fleet-floor/dev/prototypes/sentinel/proto-c-squiddy.html` (the "SQUIDDY SN-100"). It was rebuilt procedurally from that HTML prototype, with no fal step. The planner started from crops of an "Admiral" concept (`leader/ref/crop_idle|working|offline`). The exact source image is unverified.

Shared settings: `aspect_ratio` `16:9` (sheet), `21:9` (triage sheet) or `3:4` (single views); `resolution` `2K`; `thinking_level` `high`; Tripo `seed: 7`, `texture: "HD"` (planner: `"standard"`), `pbr: true`.

#### Prompts (verbatim from the session transcripts)

**Reviewer, turnaround sheet** (`claude-droid-sheet-v1-a`, `num_images: 2`):

> Create a clean 3D character turnaround model sheet of THIS exact robot from the reference images (same design, same proportions, same colors). Four full-body views side by side in one row, evenly spaced, same scale, same height, feet on the same ground line: 1) FRONT view, 2) LEFT side profile view, 3) BACK view, 4) RIGHT side profile view. Orthographic, no perspective. Pose: neutral A-pose, arms straight and angled about 45 degrees down away from the body, legs straight and slightly apart, hands open with fingers spread and visible, palms facing down/inward. Design details to keep: dark gunmetal blue-grey armored plates; rounded helmet head with a horizontal glowing amber visor slit and a grille mouth below; a thin antenna on the top-right of the head ending in a glowing orange-red bulb; chunky angular wide shoulder pauldrons; boxy chest with a large octagonal glowing orange core in the center; small orange indicator lights on the arms; segmented ribbed abdomen; hips with round ball joints and a small orange light strip; sturdy blocky legs and flat boxy feet; three-fingered mechanical hands plus thumb. Full body, entire robot visible from antenna tip to feet in every view, nothing cropped. Plain pure white background, soft even studio lighting, no shadows on background, no text, no labels, no props, no ground plane. Stylized game-ready hard-surface design, clean readable shapes.

**Reviewer, single front view** (`claude-droid-front-v1-a`, 3:4): the same design list, phrased as "a single full-body FRONT view … standing in a neutral A-pose … facing the camera directly, orthographic … Plain pure white background … Clean stylized game-ready hard-surface design."

**Side and back views** (the same template for every humanoid; inputs: image 1 = front view, image 2 = sheet):

> Image 1 is the FRONT view of a robot in A-pose. Image 2 is a turnaround sheet of the same robot for design reference. Generate the exact same robot from image 1, in the exact same A-pose (arms straight angled ~45 degrees down and out, hands open, legs straight slightly apart), viewed in a strict orthographic SIDE PROFILE from the robot's LEFT side: the camera is at the robot's left, so the robot faces toward the RIGHT edge of the image. Same scale, same framing, same canvas size, same vertical position as image 1, head-to-feet fully visible, antenna visible. Same colors, materials, lighting and rendering style as image 1. Plain pure white background, no text, no shadow, no props.

The back variant replaces the view sentence with "viewed strictly orthographic from directly BEHIND (back view; we see the back plate, spine, back of helmet, back of legs)". The right variant uses "RIGHT side … faces toward the LEFT edge".

**Triage, turnaround sheet** (`grok-sheet-v1-a`, 21:9):

> … Pose: neutral upright A-pose, standing straight (not crouched) … hands open with clawed fingers spread and visible. Design details to keep: dark gunmetal blue-grey armored plates, wiry predator build; a machined angular mask face with two glowing violet-purple eyes, a vertical grille mouth, a row of short spikes along the top of the crown; a mane of thick black armored cables (dreadlocks) slicked back over the crown and falling down the back and over the shoulders, each ending in a metal ferrule; big angular shoulder pauldrons; chest of two separate armor slabs with a vertical glowing violet spine-slit light in the center; ribbed abdomen over a bare spine; pelvis girdle with round ball hip joints and a pointed codpiece plate; long thin arms with round ball joints at shoulder and elbow and sharp metal claws on the fingers; legs with pointed knee guards, thin shins with exposed white piston rods; clawed three-toed feet. … Stylized game-ready hard-surface 3D render.

The first triage left view came out three-quarter. The fix prompt (`grok-left-v2`) forced it:

> … Draw the robot of image 1 as a pure 90-degree SIDE PROFILE seen from its LEFT: the face, visor eyes and chest point toward the RIGHT edge of the image; we see only one eye and the mask in profile; the mane of black cables hangs down BEHIND the head on the left side of the image; the spine is NOT visible from behind; the near arm … hangs down beside the torso angled slightly forward …

The final triage side views were cut from the sheet (`grok_left_sheet.png`, `grok_right_sheet.png`), not taken from the single-view generations.

**Planner ("Admiral") sheet** (`admiral-sheet-a1`, 16:9; front `admiral-front-a1`, 3:4):

> Character turnaround model sheet of THIS exact robot (the 'Admiral' leader droid), for a 3D modeller. Three full-body views side by side on a plain flat mid-grey background … 1) FRONT view, 2) LEFT SIDE profile view (facing left), 3) BACK view. Neutral standing pose: legs straight shoulder-width apart, arms hanging straight down slightly away from the body so the torso silhouette is clear (do NOT clasp hands). Keep the design exactly: armoured peaked officer cap with gold laurel-and-star crest and a glossy black bill with gold oak-leaf trim and a notch shot out of its edge; hard narrow slit optics glowing warm amber under the bill, a crack running from the bill notch across the visor to the cheek; grilled jaw plate; dark gunmetal slate greatcoat torso with a faceted raised centre chest slab, double row of brass studs, rows of small dulled service ribbons on the left breast, a brass name bar on the right; big trapezoid pauldrons draping down over the upper arms with stepped gold shoulder boards (four rank bars); exposed mechanical chassis at every joint … Antique brass and dark gunmetal palette only, no other accent colour. …

Tripo for the planner used front, left and back only (no right view).

**Mechanic concept** (text-to-image, 1:1, 1K):

> Original robot character concept art, three-quarter front view, full body, plain dark grey studio background. A squat, broad maintenance droid about 1.3 m tall: a wide barrel-shaped chest of scuffed gunmetal armour with yellow-black hazard stripes, two short thick piston legs with big flat stomping feet, a head sunk low between the shoulders with one wide horizontal glowing green work visor and a small lamp on top. One oversized heavy hydraulic right arm ending in a welding torch with a wrench jaw, a small thin left arm with a three-finger claw. Backpack with two gas cylinders, coiled hose and a rack of spare parts. Chunky, practical, worn, readable silhouette. Stylized game asset, clean hard-surface design.

To regenerate, an implementer **MAY** rerun these prompts through any fal account. The results will differ (models drift). They matter only as references. **The procedural build scripts are the source of truth**, and no generated image or mesh is needed to rebuild the shipped droids.

### 4.2 How Tripo was used: overlays

`grok/tripo/overlay.py` and `view_tripo.py` (in the original tree; not copied, because they depend on the Tripo GLB) render the Tripo mesh and the procedural build from the same cameras and blend them (`ov_mine_*.png`, `ov_tripo_*.png`, `ov_sheet.png`), to check proportions. `leader/tripo/` holds the same overlays for the planner. The Tripo GLBs (`models/tripo_v25.glb`, `models/tripo_h31.glb`, `grok/tripo/tripo_pbr.glb`) are binaries. They were not copied and are not needed.

### 4.3 The procedural build method (all six roles)

Every role's model is one Python script run in headless Blender. It writes a `.blend` with one skinned mesh and one armature. The method was set on the reviewer's "simple" variant (`pipeline/reviewer/simple/NOTES.md`) and reused by every later droid:

- **Closed primitives per bone.** These are chamfered prisms (a 2D profile extruded with 45° chamfer rings), rounded boxes, low-poly spheres and cylinders, and Bézier tubes for cables. Every part is one closed island, weighted 100% to one bone (rigid skin). Left limbs are built once and mirrored.
- **Soft edges.** Each part gets a Bevel modifier (angle limit 40°, 2.5–8 mm, 1–2 segments). Then edges above 50° are marked sharp, and a Weighted Normal modifier is applied (face area, keep sharp). The custom normals survive the GLB export.
- **Boolean cuts come *after* the bevel.** Cutting before the bevel folded narrow grooves into flipped faces, which showed up as magenta in the joint test.
- **Glow is authored geometry.** These are separate quads, rings and slots with their own material, which samples a tiny gradient texture (for example the builder's 128 × 64 band-and-dot gradient in `cbuild.py`). There are no emissive atlas regions.
- **Mesh check.** Every island must be closed, with outward normals (`check_mesh.py`). All materials use backface culling in the GLB. The page sets `DoubleSide` on clones anyway (gallery `instance()`).
- **Env-var debug switches** (planner and mechanic `build/abuild.py` / `mbuild.py`): `CAPCHK=1` lists head vertices outside the cap, `FLOAT=1` lists parts that touch nothing, and `TRIS=1` gives a triangle budget per part. The output lines start `STATS`, `TRI` and `FLOAT`.

Per role:

| Role | Build script (`pipeline/…`) | Skeleton | Final tag | Shipped tris | Notes |
|---|---|---|---|---|---|
| reviewer | `reviewer/simple2/build.py` (glow via `scripts/glowkit.py`, anchors `L11_anchors.json`) | 27 `mixamorig:` bones (the `J` table from `scripts/rig.py`) | `L11` → `L11_s` | 18,206 | 1.8 m (antenna 1.89). Scars kept as geometry: over-plated left pauldron, gold "C7 ///" text on the right pauldron, a bite out of the right pauldron, claw rakes on the right thigh, a strapped chest crack. |
| triage | `triage/build/gbuild.py` + `lib.py` (+ `edit11.py`, loop-11 face and dread edits) | the same 27 mixamorig bones | `G35` → `G35_s` | 16,614 | `lib.py` is the reviewer build's helper section without its `mat()` lines (`grep -v '^mat("'`). |
| builder | `builder/build/cbuild.py` + `crig.py` (needs `GB_DIR` = triage build dir for `lib.py`) | custom 8-leg spider, 55 joints | `C12` → `C12_s` | 13,094 | |
| planner | `planner/build/abuild.py` + `lib.py` | 27 mixamorig bones | `C03` | 17,790 (17,570 body + 176 cigar + 44 ember) | 1.904 m including the cap |
| mechanic | `mechanic/build/mbuild.py` + `lib.py` | 22 joints | `C01` | 14,158 | `mbuild_cohesion_B02.py` is the rejected dark-steel pass. Keep it only as history. |
| sentinel | `sentinel/build/kbuild.py` + `lib.py` | 64 joints (body, 8 tentacles as 5-bone chains, eye scale bones) | `K15` | 10,306 | `sbuild.py` (ARGUS), `qbuild.py` (SQUIDDY skull) and `hbuild.py` (hunter-octopus) are rejected predecessors. |

Shipped triangle and joint counts were measured from `reference/fleet/m/*.json` (index count ÷ 3; `skins[0].joints`).

### 4.4 The superseded Tripo-mesh pipeline (history; MUST NOT be revived without cause)

`pipeline/scripts/` holds the first pipeline. It took the Tripo v2.5 mesh all the way to a rigged, scarred droid:

| Step | Command |
|---|---|
| Clean, orient (+X → −Y, `ROT` −90), scale to 1.8 m, decimate, re-bake texture | `bl.sh -b --python scripts/cleanup.py -- models/tripo_v25.glb clean.blend <target_tris=8000> <tex_res=512> [-90]` |
| Mixamo-named skeleton, mesh split into rigid per-bone parts, caps on split seams, skin | `bl.sh -b --python scripts/rig.py -- clean.blend rigged.blend` |
| Bake texel-space maps (position, normal, AO, pointiness, coverage) for the scar painter | `bl.sh -b --python scripts/bake_maps.py -- rigged.blend maps/ 1024` |
| War-scar loops 1..N (texel painting + kit-bash geometry, `scarlib.py`, `loops.py`) | `bl.sh -b --python scripts/build.py -- 10 scarred.blend render/L10 700 520` |
| Authored glow shapes replacing decimated glow | `bl.sh -b in.blend --python scripts/glowkit.py -- out.blend` |
| Test clips | `bl.sh -b --python scripts/anims.py -- rigged.blend out.blend` |
| Export | `bl.sh -b in.blend --python scripts/export_glb.py -- out.glb 1` |

Why it lost: on 2026-12-02 the product owner compared it with a clean bevelled hard-surface rebuild. The rebuild had about 13k tris, no texture, and shipped at about 66 KB with meshopt. It beat both the decimated Tripo mesh and a 3× denser one (`variants/dense`, `pipeline/reviewer/dense/NOTES.md`). The scar maps (`scars/maps/*.npy`, `scars/L*.blend`) and `tint/*.png` are leftovers of this path. `scripts/export_glb.py`, `joint_test.py`, `shot.py`, `glowkit.py` and `render_views.py` are still used by the current pipeline.

---

## 5. Rigging and animation

### 5.1 Skeletons

- **Humanoids** (reviewer, triage, planner): 27 bones with Mixamo names (`mixamorig:Hips` … `mixamorig:LeftToeBase`), as in `scripts/rig.py`'s `J` table: Hips at z 0.88, Head 1.52–1.70, A-pose arms. The roll rule is the same in every build. One skeleton lets clips move between droids (`import_anim4_v2.py`). The planner's armour pauldrons are skinned 70% Shoulder / 30% Arm so they tilt on big reaches. Every other part is rigid.
- **Builder**: a custom spider rig in `crig.py`. It holds the rest skeleton, leg IK/FK and pose → bone deltas, and is exec'd by both `cbuild.py` and `canim.py`. Frame: Blender, front −Y, left +X.
- **Mechanic**: its own 22-joint skeleton (`mechanic/anims/riglib.py`).
- **Sentinel**: a body bone plus tentacle "whips" (5-bone chains with local parameters: `a_i` about bone X = curl, `b_i` about bone Z = sideways) and per-eye scale bones (`sentinel/anims/kclips.py` header).
- All pose bones **MUST** be in QUATERNION mode.

### 5.2 Where the clips came from

| Approach | Where | Status |
|---|---|---|
| CMU mocap BVH (`github.com/una-dinosauria/cmu-mocap`, cgspeed conversion), retargeted by rotation transfer | `pipeline/anims-cmu/retarget.py`, `rt.sh`, `build_all.sh`, `LICENSES.md` | **Rejected.** The product owner found the clips "rough". The licence is free for commercial use (credit line recommended). No CMU data ships. |
| **Hand-keyed procedural clips**, baked every frame | `pipeline/anims4/` (humanoid library), per-role `anims/clips.py` + `riglib.py` | **Shipped** for every role |

The hand-keyed method (`pipeline/anims4/NOTES.md` is the reference write-up):

- Clips are written in Python against a pose library (`riglib.py`). A pose is a per-bone **world** rotation delta D_b plus a Hips translation, converted to the pose-bone basis by `q_b = R_b⁻¹ · D_parent⁻¹ · D_b · R_b`.
- Analytic two-bone IK is used for legs (and the Working arms). Contact is solved against the **evaluated skinned mesh**: feet, knees, chest and hands are kept at z ≥ 0, and arms are pushed along the body instead of through it.
- Every frame is baked as `rotation_quaternion` on all bones, plus `location` on the root only, with linear interpolation, at **30 fps**.
- Cyclic clips repeat their first pose on the last frame (frame N+1 = frame 1).
- Walk and Run are **treadmill** (in place). The page moves the root. Stance-foot speed: Walk 0.735 m/s (24.5 mm/frame) on the humanoids. Each role's check speed is in the table in 5.3.
- Collision and optimisation helpers (planner): `anims/coll.py` builds per-bone BVHs. `opt_clasp.py` hill-climbs the parade-rest clasp, `opt_death.py` optimises the Death release path, and `opt_work.py` grid-searches the Working elbow poles.

Clip sets as shipped (seconds as three.js reads them; measured from `reference/fleet/m`). Doc 04 gives each clip's content:

| Role | Clips (duration s) | Source scripts |
|---|---|---|
| reviewer | Idle 3.63, Walk 1.17, Death 3.33, Working 4.03, Sleep 4.03, Run 0.67 | `anims4/` via `import_anim4_v2.py`; Sleep `sleep/hsleep.py`; Run `runclips/hrun.py` |
| triage | Idle 3.63, Walk 1.17, Death 3.33, Working 4.03, Sleep 4.03, Run 0.67 | `triage/anims/` (a fork of anims4: `build.py`, `clips.py`, `import_grok.py`); Sleep `hsleep.py`; Run `hrun.py` |
| builder | Idle 3.03, Walk 1.03, Death 3.50, Working 3.03, ClimbUp 3.23, ClimbDown 3.23, Sleep 4.03, Run 0.40 | `builder/build/canim_sleep.py` (the superset of `canim.py`, adding Sleep); Run `runclips/crun.py` |
| planner | Idle 4.03, Walk 1.17, Death 4.00, Working 5.03, Sleep 4.03, Run 0.77 | `planner/anims/build.py` + `clips.py` |
| mechanic | Idle 4.03, Walk 1.03, Run 0.47, Death 4.00, Working 5.03, Sleep 4.03 | `mechanic/anims/build.py` + `clips.py` |
| sentinel | Idle 4.00, Walk 2.00, Run 1.00, Working 5.00, Sleep 4.00, Death 4.00 | `sentinel/anims/kclips.py` (`CL=kclips ./anim.sh K15`) |

Commands:

```sh
# humanoid library (reviewer clips): generate, then append onto a built droid
bl.sh -b anims4/rig.blend --python anims4/build.py                    # -> anims4/anim4_library_v2.blend (unverified: v2 path)
bl.sh -b reviewer/L11_g.blend --python anims4/import_anim4_v2.py -- reviewer/L11_a.blend
# Sleep for a humanoid (a powered-down slump on Idle frame 1, 120 frames, breathing)
bl.sh -b L11_a.blend --python anims_sleep/hsleep.py -- L11_s.blend
# replace one action in a library from another blend
bl.sh -b library.blend --python swapclip.py -- src.blend Working
# role kits: bake every clip, then export
cd planner && ./anim.sh C03     # = bl.sh -b L/C03.blend --python anims/build.py -- L/C03_a.blend; export_glb.py ... 1
cd mechanic && ./anim.sh C01
cd sentinel && CL=kclips ./anim.sh K15
```

### 5.3 Animation QA (Blender, numeric)

| Check | Script | What it measures | Pass bar used |
|---|---|---|---|
| Floor, slip, seams, interpenetration | `anims4/check.py`, `runclips/check.py`, per-role `anims/check.py` | min z per frame on the skinned mesh; contact-vertex slip relative to the treadmill; first/last frame difference and second difference across the seam; BVH triangle overlap between non-adjacent parts against a rest baseline | min z ≥ 0 (Death kneel dip ≤ ~1 mm allowed); slip ≤ ~0.5 mm/frame in Walk/Run, 0 in Idle/Working/Sleep; seam diff 0; interpenetration only at known baseline pairs |
| Bench penetration | `tools/benchcheck.py`, `benchcheck2.py` | penetration of the standard bench (top 0.90 m, 1.20 × 0.60 m) and the floor, per clip, at a given standoff | 0 vertices in the slab; lowest point over the bench footprint ≥ 0.90 m |
| Pops | `tools/popcheck.py` (blend), `tools/popglb.py` (exported GLB, Working clips) | biggest frame-to-frame world rotation jump per bone | no outliers well above the clip's own motion |
| Clip seams between clips | `tools/seamcheck.py` | pose distance Idle→ClimbUp→Working→ClimbDown→Idle (builder, with a 0.8 m shift) | ~0 |
| Cigar | `planner/anims/cigcheck.py` | cigar clearance in every clip | 0 intersections (min clearance 64.9 mm) |

Usage lines:

```sh
bl.sh -b anim4_library.blend --python anims4/check.py -- Walk 0.02451      # treadmill m/frame
bl.sh -b C03_a.blend --python planner/anims/check.py -- Run 0.093333        # 2.8 m/s / 30
bl.sh -b M/C01_a.blend --python mechanic/anims/check.py -- Idle,Death,Working,Sleep
bl.sh -b M/C01_a.blend --python mechanic/anims/check.py -- Run 0.08145
bl.sh -b x_a.blend --python benchcheck.py -- 0.37 Working                    # EDGE = standoff (humanoids 0.37, builder 0.45)
bl.sh -b x_a.blend --python popcheck.py -- Working,Idle
python3 glbmat.py file.glb                                                    # list materials, emissive factor/texture, strength
```

Run treadmill speeds used in checks (m/frame at 30 fps): humanoids 0.1 (3.0 m/s), builder 0.0917 (2.75 m/s), planner 0.093333 (2.8 m/s), mechanic 0.08145 (2.44 m/s).

### 5.4 Joint-limit testing standard (MUST)

The standing rule from the product owner: **bend every joint to its limits, render each from several angles zoomed on the joint, with backfaces shaded magenta, and fix any tear before calling a rig done.** The first rigid-part rig tore open at the knee, hip, neck and feet, and only this test caught it.

- Humanoids: `bl.sh -b --python scripts/joint_test.py -- animated.blend outdir`, then `python3 scripts/joint_sheet.py outdir`. It runs 32 default tests (Neck ±40° X; Head 75° Z; Spine 40/−25° X; LeftArm −115/35° Y, −100/60° X, 80° Z; LeftForeArm −130° X; LeftUpLeg −100/45° X; LeftLeg 130° X; Foot and Toe ±40°; and so on; full list in `joint_test.py:53-62`). There are 3 views per test: front, left side and back-¾ (az −90/0/135°, el 0.15/0.15/0.35). `RES` (default 300) sets resolution, and `TESTS='[["Bone","X",deg],…]'` overrides the list. Materials are switched to no backface culling with a magenta backface shader.
- Builder: `builder/build/cjoint_test.py`. Planner and mechanic: `anims/jtest.py` bakes a `JT` action (one extreme pose per frame, both sides), viewed in the browser with `bf=1`.
- Pass: a pixel scan finds **0 magenta pixels**, apart from silhouette fringe and designed single-sided glow quads (the simple variant: "32 limit bends at RES=240, 0 magenta pixels").
- Fixes that work: cap split seams with fans whose winding follows the neighbouring faces (turn each cap to face away from its own part's centroid), and add ball-joint plugs at pivots.

---

## 6. Export and shipping

### 6.1 Formats

The artifact host will **not** serve `.glb`, nor binary data disguised as `.txt`. Every 3D asset therefore ships as a **glTF-in-JSON bundle**:

```json
{ "gltf": { …glTF 2.0 JSON, buffers[0] has no uri… }, "bin64": "<base64 of the single binary buffer>" }
```

Textures sit next to the bundle as `.webp` files and are referenced by relative `images[].uri`. The page rebuilds a GLB in memory: a 12-byte header, a JSON chunk padded with spaces, and a BIN chunk padded to 4 bytes (`fleet/index.html:792-799`; `gallery/index.html:153-170`). It then calls `GLTFLoader.parse` with `setMeshoptDecoder(MeshoptDecoder)` and the bundle's folder as the resource path.

Extensions in every shipped bundle: `EXT_meshopt_compression`, `KHR_mesh_quantization`, `EXT_texture_webp` and `KHR_materials_emissive_strength`. `crew_room.json` also uses `KHR_materials_specular`. The generator is glTF-Transform v4.1.1.

In crew, the implementation **SHOULD** serve real `.glb` files (with meshopt) from the crew server, if crew's static hosting allows it. That saves the ~33% base64 overhead and the JSON parse. If crew keeps the JSON bundle, the loader **MUST** keep the GLB-rebuild step above. Either way, the files **MUST** stay meshopt-compressed and quantized.

### 6.2 `make_ship.mjs` (the one shipping step)

`pipeline/nodetest/make_ship.mjs in.glb label outdir texSize(0=keep)` does the following:

1. Optional `TINT=rrggbb`. Every emissive texture becomes a grey intensity map (max channel, normalised). The material's `emissiveFactor` gets the linear colour, `baseColorFactor` becomes `[0.02,0.02,0.022,1]`, and `extras.slotTint: true` is set. **Today the planner (`ffb050`) and mechanic (`3cff64`) were shipped with TINT.** The sentinel and the crew roles were not. The page overrides the glow colour of any `slotTint` material at runtime (gallery `GLOW` table: crew `#ffd2a0`, planner `#ffb050`, mechanic `#3cff64`, sentinel `#ff3030`). The crew slot colour is **not** on droid bodies (doc 04).
2. `dedup()`, then `resample({tolerance: RTOL})`. RTOL defaults to 1e-4. The sentinel uses 1e-7, because its long tentacle chains visibly drift at 1e-4.
3. `prune()`, `quantize()`, `meshopt({level:'high'})`.
4. `textureCompress({targetFormat:'webp', quality:88})`, optionally resized.
5. It writes `<label>.glb` (for measuring bytes) and `<label>.json` + `<label>_<tex>.webp`, and prints `{glb, glb_br, gzip}` sizes.

Env switches: `RSONLY=1` (resample only, write GLB) and `RAW=1` (no optimisation).

Pre- and post-steps for the host roles (`planner/ship.sh`, `mechanic/ship.sh`, `sentinel/ship.sh`):

| Step | Script | Why |
|---|---|---|
| strip static channels | `planner/tools/strip_static.py in.glb out.glb` (planner, mechanic); `sentinel/tools/strip_static.py` (`SHARE=2 TOLR=1e-3`) | Blender exports T/S for every bone. On the planner this removed 265 of 405 channels and cut 277 KB to 241 KB. The sentinel version keeps a channel in **every** clip if it moves in **any** clip, so crossfades never inherit a stale value. |
| name nodes | `name_nodes.py ship/x.json ship/x.glb` | quantize creates unnamed mesh nodes when a mesh node has children (the planner's `Cigar`). This names them `<mesh>Mesh` so the page can find them. |
| compact JSON | `sentinel/tools/compact_json.py ship/sentinel.json` | drops default `normalized:false` and rounds node TRS and accessor min/max to 6 significant digits |

**Gap:** the crew roles (reviewer, triage, builder) were **not** stripped. They carry 428, 428 and 1,200 animation channels, against 168 (planner), 161 (mechanic) and 310 (sentinel). A rebuild **SHOULD** run the sentinel-style `strip_static.py` on them too. Expect roughly 10–20% smaller files (unverified estimate).

### 6.3 Crew roles: the extra merge and paint stages

The crew droids passed through three more stages after their model builds. These are the actual recorded commands:

```sh
# (a) Sleep-bearing source blends -> shipped bundles (no TINT)
for pair in variants/simple2/L11_s:c7 grok/L/G35_s:grok codex/L/C12_s:codex; do
  src=${pair%%:*}; n=${pair##*:}
  ./bl.sh -b $src.blend --python scripts/export_glb.py -- $PWD/anims_sleep/$n.glb 1
  (cd nodetest && node make_ship.mjs ../anims_sleep/$n.glb $n ../anims_sleep/ship 0)
done
# (b) add the Run clip without touching the rest of the bundle
cd runclips && ./hbuild.sh c7 && ./hbuild.sh grok && ./cbuild.sh      # -> runclips/work/<n>.json
#   hbuild.sh: hrun.py on the source blend -> exp_clips.py Run,Walk -> merge_run.mjs ../anims_sleep/ship/<n>.json -> check.py Run 0.1
#   (copy runclips/work/<n>.json -> runclips/ship/<n>.json once it passes review: unverified as a scripted step)
# (c) paint: worn-paint atlas bake (section 7)
cd paint && tools/build.sh c7 && tools/build.sh grok && tools/build.sh codex && tools/build.sh leader && tools/build.sh mechanic
#   -> www/after/<n>.json + <n>_basecolor.webp + <n>_mr.webp ; copied to paint/ship/ (manual step, unverified)
# (d) into the page, renamed by role
cp paint/ship/c7.json fleet/m/reviewer.json; cp paint/ship/grok.json fleet/m/triage.json; cp paint/ship/codex.json fleet/m/builder.json
cp paint/ship/leader.json paint/ship/mechanic.json fleet/m/; cp sentinel/ship/sentinel* fleet/m/
cp paint/ship/*_basecolor.webp paint/ship/*_mr.webp anims_sleep/ship/*_emissive.webp leader/ship/leader_emissive.webp mechanic/ship/mechanic_emissive.webp fleet/m/
```

Byte-identity was checked for this spec: `reference/fleet/m/reviewer.json` = `paint/ship/c7.json`, `triage.json` = `paint/ship/grok.json`, `builder.json` = `paint/ship/codex.json`, `leader.json` and `mechanic.json` = `paint/ship/*`, `sentinel.json` = `sentinel/ship/sentinel.json`, and `c7_emissive.webp` = `anims_sleep/ship/c7_emissive.webp`.

`merge_run.mjs shipped.json exported.glb out.json [CheckClip]` only **extends** the bundle: it adds a new bufferView, new accessors and a new animation, and maps nodes by name. Everything already there is kept byte for byte. The optional `CheckClip` (Walk) is compared against the copy in the bundle, to prove the export frames match.

### 6.4 Sizes (measured) and budgets

Shipped droid bundles (`reference/fleet/m/`):

| File | Bytes | bin64 chars | Tris | Joints | Textures (px, bytes) |
|---|---|---|---|---|---|
| `reviewer.json` | 341,686 | 218,752 | 18,206 | 27 | `c7_basecolor` 512² 32,602 · `c7_mr` 256² 8,668 · `c7_emissive` 256×128 3,128 |
| `triage.json` | 342,159 | 220,532 | 16,614 | 27 | `grok_basecolor` 512² 37,184 · `grok_mr` 256² 9,214 · `grok_emissive` 128×64 604 |
| `builder.json` | 595,282 | 299,224 | 13,094 | 55 | `codex_basecolor` 512² 31,076 · `codex_mr` 256² 10,894 · `codex_emissive` 128×64 730 |
| `leader.json` (planner) | 313,685 | 222,912 | 17,790 | 27 | `leader_basecolor` 512² 26,236 · `leader_mr` 256² 9,292 · `leader_emissive` 128×64 340 |
| `mechanic.json` | 243,744 | 167,556 | 14,158 | 22 | `mechanic_basecolor` 512² 39,710 · `mechanic_mr` 256² 6,128 · `mechanic_emissive` 128×64 504 |
| `sentinel.json` | 267,665 | 160,796 | 10,306 | 64 | `sentinel_baseColor_1` 256² 6,914 · `sentinel_emissive_1` 128×64 908 |

The builder's JSON is large compared with its binary because it has 1,200 animation channels, each with accessor and sampler entries in the JSON. Stripping and compacting (6.2) is the fix.

Environment assets:

| File | Bytes | Notes |
|---|---|---|
| `workbench.json` | 79,594 | + `workbench_baseColor_1` 128² 1,254, `workbench_emissive_1` 256×160 1,734 |
| `v6/crew_room.json` | 417,002 | interior; + baseColor 512² 35,090 and 128² 378 |
| `v6/crew_room_ext.json` | 126,287 | exterior; + 1024² 90,600, emissive 512² 3,274, MR 512² 10,166 |
| `host/planner_hq.json` / `_ext.json` | 123,117 / 129,983 | |
| `host/sentinel_watch.json` / `_ext.json` | 90,443 / 82,164 | |
| `host/mechanic_shop.json` / `_ext.json` | 60,439 / 96,659 | |
| `host/*_baseColor_3.webp`, `*_ext_baseColor_1.webp` | 86,446 each (6 copies of one image) | the shared host atlas, stored 6 times |
| `host/*_metallicRoughness_1.webp` | 6,120 each (6 copies) | the shared host MR atlas |
| `host/*_layout.json` | 2,286 / 3,252 / 11,473 | nav and spots data (doc 05) |
| `crew_room.json` (v5), `bridge.json` | 439,891 / 186,162 | **legacy, not loaded by the final page** (no `"m/crew_room.json"` or `"m/bridge.json"` reference in `fleet/index.html`) |

Totals: `reference/fleet/m/` = 4.91 MB, `gallery/m/` = 2.41 MB, `buildings/m/` = 4.29 MB (it also holds `.glb` copies the page does not need).

Budgets. These are not written down anywhere in the prototype; they are derived from what shipped and are **proposed**:

- A droid bundle **SHOULD** stay ≤ 350 KB JSON, ≤ 20k triangles and ≤ 90 KB of textures. The builder **SHOULD** come under 350 KB after channel stripping.
- Droid basecolor atlas: 512². MR: 256². Emissive gradient: ≤ 256 × 128. Atlases **MUST NOT** carry glow.
- A building interior or exterior **SHOULD** stay ≤ 450 KB JSON. Shared atlases **SHOULD** be shipped once and referenced by every building, not copied per building: **MUST** fix in crew, which saves about 430 KB on the host buildings.
- The whole first load (6 droids + workbench + v6 kit + 3 host buildings + exteriors) is about 3.9 MB today. It **SHOULD** stay under 4 MB uncompressed, and the server **SHOULD** serve the files with brotli or gzip. `make_ship` prints the brotli size of the GLB: brotli usually saves another ~10–20% on meshopt data (unverified for these files).

---

## 7. Paint, wear and textures (droids)

### 7.1 History: what the product owner decided

1. First pass: tint only (`paint/tools/paint.py` + `palette.json`). It changed only material factors, with no textures.
2. The product owner rejected bright, plastic coats and the oxide-red builder. Coats must be **muted and worn**: baked chips, grime and dust. Each role needs a mid-to-light coat colour that contrasts with the floor (#0b1018–#2a3340). The planner is **one** coat colour. The mechanic keeps its **original ochre/yellow** shell with the same visible wear (the dark-steel "cohesion" pass was a mistake).
3. Final: **procedural wear bake** onto a per-droid atlas, `paint/tools/bake.py`. It is driven by recipes in `paint/recipes/<n>.json` and `<n>_mats.json`.

### 7.2 The bake (`pipeline/paint/tools/`)

```
dump.mjs ship.json workdir mats      decode the listed primitives (POSITION/NORMAL/JOINTS/WEIGHTS, quantized, + indices, meta.json)
bake.py  workdir recipe.json         weld by position (2e-4), classify edges (convex sharp >32° → chips; concave → grime; open),
  (paint/venv python)                connected parts, dominant joint per face, role per material/part (recipe rules),
                                     xatlas unwrap (padding 3, bilinear) into ONE atlas, duplicate seam verts bit-exact,
                                     rasterise at 2× supersampling, then: chips showing dark steel on convex edges, grime in
                                     concave edges, dust on low parts (dustY), vertical scuff streaks, oil, fine noise,
                                     per-panel value jitter → out/basecolor.png (sRGB) + out/mr.png
PIL → webp                           basecolor q78 (Q env), mr q75, method 6
pack.mjs ship.json workdir out.json droid mats.json
                                     rebuild the bundle: untouched bufferViews keep their meshopt bytes VERBATIM;
                                     replaced attribute views + index view re-encoded (meshopt, lossless on quantized data);
                                     adds TEXCOORD_0 and <droid>_basecolor.webp / <droid>_mr.webp
verify.mjs orig.json new.json        proves the triangle multiset, node names, animation samplers and skin IBMs are unchanged
```

Command: `cd $DROIDS/paint && tools/build.sh <c7|grok|codex|leader|mechanic>`. Review commands: `tools/shot.sh`, `close.sh` (4 angles per droid on the crew floor), `zoom.sh` (torso close-ups), `meas.sh` + `measure.py` (body luminance against the floor behind it, the contrast rule) and `floorstudy.sh`.

Final recipes (base colour sRGB, metallic, roughness; wear parameters in the JSON):

| Role (recipe) | Slots | Seed |
|---|---|---|
| reviewer (`c7.json`) | paint `#a99b7d` 0.05/0.62 · trim `#3a3e43` 0.5/0.45 · accent `#4d5a68` 0.15/0.55 · steel `#3a3d41` 0.5/0.45 | 7 |
| triage (`grok.json`) | paint `#8a95a0` 0.08/0.6 · stripe `#bdb6a3` 0.05/0.6 | 11 |
| builder (`codex.json`) | paint `#8e7a5a` 0.08/0.62 · legs `#75654c` 0.1/0.6 · sand `#9a6238` 0.08/0.62 | 5 |
| planner (`leader.json`) | paint `#5a7350` 0.06/0.62 · steel `#5a5e64` 0.45/0.45 (+ curvGrime, scuff, oil) | 3 |
| mechanic (`mechanic.json`) | Paint `#bc9535` 0.30/0.52 · Hazard `#1d1d1e` 0.20/0.60 (under `#bc9535`) · PaintDk `#8e6f2c` · TankRed `#a6352c` · TankBlue `#45617c`; edgeWidth 0.019, flatChip 0.715, grimeWidth 0.04, dustY 0.45, smoothEdges 75, curvChip [26,0.8], curvGrime [8,1.0], scuff 2.0 | 9 |

Doc 04 is authoritative for the resulting look. `palette.json` holds the superseded factor-only palette (for example the rejected oxide-red builder `#bd4c2e`). **MUST NOT** be used.

The sentinel was not put through `paint/`. Its base colour and emissive come straight from the Blender build (`sentinel_baseColor_1.webp` 256², `sentinel_emissive_1.webp`).

### 7.3 Glow and emissive

- Glow geometry samples a small emissive gradient texture (128 × 64, or 256 × 128 for the reviewer). With TINT, the texture is greyscale and `emissiveFactor` carries the colour.
- The page sets the colour per role at runtime and dims it by state (doc 04). The build **MUST** keep glow materials separate and named, so the page can find them (`userData.slotTint`, or by name).
- `$DROIDS/tint/*_emissive.png` holds early emissive maps (`C07`, `G34`, `L10`) from the slot-tint experiment. **Obsolete.**

---

## 8. Rooms, buildings and exterior weathering

Doc 05 covers the layouts. Here is how the files are produced. Every script is in `reference/room/`, together with the inputs it loads from its own folder:

- `panel.png`: wall panel detail, 488 B. Its generator was not found.
- `floor5.png`: from `mkfloor5.py`.
- `floor.png`: the v2–v4 floor.
- `ext6.json` + `ext6_atlas.png`, `ext6_rough.png`, `ext6_emit.png`: from `mkext6.py`.
- `host_atlas.png` + `host_atlas_mr.png`: from `host_atlas.py`.

The built outputs are in `reference/room/ship6/` (v6 crew building) and `reference/room/shipH/` (host buildings). `pipeline/room/` holds the review shot scripts, plus a spare copy of `panel.png` and `ext6.json`.

| Asset | Generate textures | Build (Blender) | Ship |
|---|---|---|---|
| Workbench (standard crew bench, top 0.90 m, 1.20 × 0.60 m) | (`pegboard.png`, `screen.png`, tiny, copied to `pipeline/bench/`) | `bl.sh -b --python bench/build/wbench.py -- $PWD/bench/out` → `workbench.glb`, `.blend`, `workbench_boxes.json` (obstacle AABBs) | `node make_ship.mjs ../bench/out/workbench.glb workbench ../bench/ship 0` |
| Crew room v6 interior + exterior | `python3 room/build/mkfloor5.py` (floor5.png: carpet-tile detail, 512 px = 4 m); `python3 room/build/mkext6.py` (ext6_atlas 1024 sRGB, ext6_rough 512, ext6_emit 512, ext6.json) | `bl.sh -b --python room/build/room6.py -- $PWD/room/out6` → `crew_room.glb`, `crew_room_ext.glb` (via `exterior6.py`), `layout.json` (from `layout6.py`) | `node make_ship.mjs ../room/out6/crew_room.glb crew_room ../room/ship6 0`; the same for `crew_room_ext` → copy to `fleet/m/v6/` |
| Host buildings (planner_hq 20 × 14 m, sentinel_watch 14 × 10, mechanic_shop 14 × 10) | `python3 room/build/host_atlas.py` → `host_atlas.png` (1024 RGBA: facade tile 8 × 5 m, roof, 4 × 4 decal cells) + `host_atlas_mr.png` (512: G rough, B metal) | `bl.sh -b --python host_buildings.py -- ../outH <name>` (interior + `<name>_layout.json`) and `… -- ../outH <name> ext` (exterior) | `node make_ship.mjs ../room/outH/<name>.glb <name> ../room/shipH 0` and `<name>_ext` → copy to `fleet/m/host/` and `buildings/m/` |
| Bridge (legacy centre cluster) | — | `bl.sh -b --python room/build/bridge.py -- $PWD/room/outB` | `make_ship … bridge ../room/shipB 0` (unused by the final page) |
| Crew room v5 / v4 (legacy) | `mkfloor5.py` | `room5.py`, `room4.py` | `ship5`, `ship4` (unused) |

Byte-identity checked: `fleet/m/v6/crew_room*.json` = `room/ship6/`, `fleet/m/host/planner_hq.json` = `room/shipH/`, `planner_hq_layout.json` = `room/outH/`, `workbench.json` = `bench/ship/`.

Weathering approach (both atlas painters, MUST keep this spirit): **wear goes where water and hands put it**, not as uniform noise.

- Grime streaks run down from sills, joints and parapets.
- Rust bleeds from bolts and vents.
- Stress cracks start at window corners.
- Splash and damp stain the base.
- Scuffs sit at hand height.
- Panels are patched, and stencils are faded.
- Roofs are dirty around their units and along the walk pads.

Exteriors are split into the nodes `Base`, `FacadeUpper` and `Roof`, so the page can lift and fade everything above wall height. Materials the page recolours: `RoomTint`, `Seat0..9`, `Holo`, `SignTint` (emissive), `BandTint` (base colour multiplied; chips stay dark), `FleetPanel0..3`, `MechanicTint`, `SentinelTint` and `Instrument0..7`. Those values are deliberately distinct, so `dedup` does not merge them.

Room review: `mkview6.py` writes `room/view6/index.html` from the fleet page, with `?cam=px,py,pz,tx,ty,tz`, `?clean`, `?nobridge` and `?ext=lift,fade`. Shoot it with `room/build/shot6.sh out.png W H "?query"` (server on port 8812). `lstar6.py img.png px py pz tx ty tz` measures floor L* against droid L*, for the contrast rule. `navcheck5.py layout.json` checks navigation (doc 05).

---

## 9. Screenshot and QA tooling

### 9.1 Headless WebGL in the box (MUST be the look-judging tool)

- Browser: Playwright's cached `~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell`. Install it once with `npx playwright install chromium-headless-shell` (unverified command name for that revision; any Playwright that caches `chromium_headless_shell-*` works).
- Missing system libs: the same `libs/` prefix as Blender (3.1), with `LD_LIBRARY_PATH=$DROIDS/libs/usr/lib/x86_64-linux-gnu`.
- Flags: `--no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars --virtual-time-budget=30000 --window-size=W,H --screenshot=out.png`. Use `--dump-dom` to read page state.
- Serve with `python3 -m http.server <port> --bind 127.0.0.1` from the page directory.

```sh
# serve and shoot the Fleet World page
cd fleet-world/reference/fleet && python3 -m http.server 8773 --bind 127.0.0.1 &
LD_LIBRARY_PATH=$DROIDS/libs/usr/lib/x86_64-linux-gnu timeout 120 \
  ~/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell \
  --no-sandbox --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars \
  --virtual-time-budget=30000 --window-size=1600,900 --screenshot=/tmp/world.png "http://127.0.0.1:8773/index.html"
```

Wrappers in `pipeline/shots/`: `fshot.sh out W H query` (port 8773, `index.html`), `gshot.sh` (8772), `stshot.sh` (8771), and `tshot.sh` / `tshot6.sh` / `t2shot.sh` (`test.html` on 8773 / 8776). Each prints only console lines matching `error|uncaught`. Per-role review pages: `planner/view.html`, `mechanic/view.html`, `sentinel/view.html` (port 8791 in `shot.sh`), and `paint/www/lineup.html` (8831).

Review-page query parameters (`view.html`):

| Parameter | Meaning |
|---|---|
| `m` | model path |
| `view=front\|three\|side\|back\|head\|…` | preset camera |
| `cam=px,py,pz,tx,ty,tz,fov` | free camera |
| `clip`, `t` | animation clip and time |
| `st=0.37` | draw the 0.90 m bench at that standoff |
| `tint=rrggbb` | glow colour |
| `bf=1` | magenta backfaces |
| `bloom=0\|1` | bloom off/on |
| `w`, `h` | size |
| `disp` | display scale |

### 9.2 Fleet page simulation QA

- `fleet/build.sh` applies `patch.py` … `patch29.py` in order to `orig.html` (each patch asserts its anchor appears exactly once), runs `mktest.py`, then runs `node --check` on every inline script. The path is hard-coded to `$DROIDS/fleet`.
- `mktest.py` writes `test.html`, the page with:
  - `?sub=N&dt=s` for an accelerated sim;
  - `?hover=<box>` to force the hover glow;
  - an error overlay;
  - a measurement HUD: the worst pair-clearance ratio and who was involved, droids standing in someone else's cubicle (`BAD`), stuck droids (moved < 0.4 m in 3 s while walking, with a log of the nearest neighbour), and time spent at each spot kind.
- `index.html?stress=1` fills every room and reshuffles states. `?world=` picks a world.
- Typical run: `VT=60000 ./tshot.sh out.png 1600 900 "?stress=1&sub=4&dt=0.05"`, then read the HUD in the screenshot, or use `--dump-dom`.

### 9.3 Critical visual review (MUST)

On every look iteration:

- Render close-ups from **front, ¾, true profile, top, below and the animated pose**, at page distance and close range, with bloom on **and** off.
- List what still looks wrong. **Never declare a loop finished** just because the requested change landed.
- Check the exact feature the product owner complained about, at close range, and look for side-effects: what moved, and what it now exposes.
- Revert when the owner says a change was aimed at the wrong thing.

Tools that produce these sheets:

- `planner/loop.sh TAG` and `sentinel/kloop.sh TAG` write `rb/TAG_loopA.png` (every clip at page distance) and `rb/TAG_loopB.png` (close-ups with `bf=1&bloom=0`).
- `*/build.sh TAG` writes a 6-view sheet.
- `*/clipsheet.sh` writes clip strips. `builder/strip.sh TAG Clip N cam` writes an N-frame filmstrip at the standard bench.
- `builder/wtest.sh` re-tests Working at the bench.
- `sheet.py out.png cols imgs…` tiles images into a sheet.

---

## 10. Regeneration table

Assume `$DROIDS` is laid out like the original (section 11.3), with `bl.sh`, `libs/`, `blender-4.2.3-linux-x64/`, `nodetest/` (`npm ci`) and `paint/venv` (`python3 -m venv paint/venv && paint/venv/bin/pip install numpy pillow xatlas==0.0.11`).

| Asset | Commands (in order) | Output → page |
|---|---|---|
| **reviewer** | `variants/simple2/loop.sh 11` (build.py → glowkit with `L11_anchors.json` env → import_anim4_v2 → review → export → make_ship) · `bl.sh -b L11_a.blend --python anims_sleep/hsleep.py -- L11_s.blend` · export_glb + make_ship → `anims_sleep/ship/c7.json` · `runclips/hbuild.sh c7` · `paint/tools/build.sh c7` | `fleet/m/reviewer.json` + `c7_*.webp` |
| **triage** | `grok/loop.sh 35` (gbuild → import_grok → export → make_ship) · hsleep → `G35_s.blend` · export + make_ship → `anims_sleep/ship/grok.json` · `runclips/hbuild.sh grok` · `paint/tools/build.sh grok` | `fleet/m/triage.json` + `grok_*.webp` |
| **builder** | `GB_DIR=grok/build CB_DIR=codex/build bl.sh -b --python codex/build/cbuild.py -- codex/L/C12.blend` · `CB_DIR=… bl.sh -b codex/L/C12.blend --python codex/build/canim_sleep.py -- codex/L/C12_s.blend` · export + make_ship → `anims_sleep/ship/codex.json` · `runclips/cbuild.sh` · `paint/tools/build.sh codex` | `fleet/m/builder.json` + `codex_*.webp` |
| **planner** | `cd leader && ./build.sh C03 && ./anim.sh C03 && ./ship.sh C03` (TINT ffb050) · `paint/tools/build.sh leader` | `fleet/m/leader.json` + `leader_*.webp` |
| **mechanic** | `cd mechanic && ./build.sh C01 && ./anim.sh C01 && ./ship.sh C01` (TINT 3cff64) · `paint/tools/build.sh mechanic` | `fleet/m/mechanic.json` + `mechanic_*.webp` |
| **sentinel** | `cd sentinel && ./build.sh K15 && CL=kclips ./anim.sh K15 && ./ship.sh K15` (RTOL 1e-7, strip SHARE=2 TOLR=1e-3, compact_json) | `fleet/m/sentinel.json` + `sentinel_*_1.webp` |
| **workbench** | `bl.sh -b --python bench/build/wbench.py -- $PWD/bench/out` · `cd nodetest && node make_ship.mjs ../bench/out/workbench.glb workbench ../bench/ship 0` | `fleet/m/workbench.json` |
| **crew room v6** | `python3 room/build/mkfloor5.py` · `python3 room/build/mkext6.py` · `bl.sh -b --python room/build/room6.py -- $PWD/room/out6` · make_ship `crew_room` and `crew_room_ext` → `room/ship6` | `fleet/m/v6/` |
| **host buildings** | `python3 room/build/host_atlas.py` · for b in planner_hq sentinel_watch mechanic_shop: `bl.sh -b --python room/build/host_buildings.py -- room/outH $b` and `… $b ext` · make_ship `$b`, `${b}_ext` → `room/shipH` · copy `outH/${b}_layout.json` | `fleet/m/host/`, `buildings/m/` |
| **Fleet page** | `fleet/build.sh` | `fleet/index.html`, `test.html` |
| **Galleries** | copy the same bundles into `gallery/m/` (legacy names) and `buildings/m/` | `gallery/index.html`, `buildings/index.html` |

Notes:

- Tags were read from the newest files and the transcripts: reviewer L11, triage G35, builder C12, planner C03, mechanic C01, sentinel K15. Exact reproduction of the shipped bytes is **unverified**. Clip and noise seeds are fixed in the scripts, but Blender and xatlas versions can move vertices.
- `grok/loop.sh` and `codex/loop.sh` hard-code `GB_DIR` and `CB_DIR` relative to their own location. Keep the sibling layout.
- Rebuilding a droid's **geometry** invalidates its paint atlas. Always re-run `paint/tools/build.sh` afterwards. Rebuilding only **clips** can go through `merge_run.mjs`-style surgery instead.

---

## 11. Bringing the pipeline into crew

### 11.1 What crew needs at runtime

Only the shipped bundles and webp files (section 6.4), plus three.js with the GLTFLoader, meshopt decoder and SkeletonUtils. **No** build tool is a runtime dependency.

### 11.2 Where the pipeline should live

The implementation **SHOULD** put the scripts under a dev-only path in crew, for example `fleet-floor/dev/assets/`, filed by role, with a README that points here. Built assets **SHOULD** be committed (they are small), so that crew CI never needs Blender. CI **MAY** run cheap checks on committed bundles: JSON parses, every `images[].uri` exists, every clip name doc 04 requires is present, and the size budget holds.

### 11.3 Making the scripts portable

- Replace the hard-coded `/home/claude/droids` (73 occurrences across `pipeline/`) and the `/home/claude/tmp/claude-1000/.../scratchpad` paths (8 occurrences, from scripts first written in a session scratchpad) with `${DROIDS:?}` or with paths relative to each script.
- Replace `chromium_headless_shell-1255` with a glob (`paint/tools/shot.sh` already does this).
- Every tool that takes a `TAG` writes into per-role `L/`, `M/` or `S/` folders. Create them before running.

---

## 12. Files copied into `reference/pipeline/`

Scripts and small data only. No `.blend`, `.glb`, generated images or caches. Every file is under 1 MB (the folder totals about 1.9 MB). They were checked for credentials and personal data: none found.

| Folder | Original location | Contents |
|---|---|---|
| `tools/` | `$DROIDS/` | `bl.sh`, `swapclip.py`, `glbmat.py`, `popglb.py`, `seamcheck.py`, `benchcheck.py`, `benchcheck2.py`, `popcheck.py` |
| `shots/` | `$DROIDS/` | `fshot.sh`, `gshot.sh`, `stshot.sh`, `stshot.py`, `tshot.sh`, `tshot6.sh`, `t2shot.sh` |
| `scripts/` | `$DROIDS/scripts/` | the Tripo-mesh pipeline and shared tools: `cleanup.py`, `rig.py`, `bake_maps.py`, `build.py`, `scarlib.py`, `loops.py`, `glowkit.py`, `anims.py`, `export.py`, `export_glb.py`, `joint_test.py`, `joint_sheet.py`, `grid_render.py`, `render_views.py`, `shot.py`, `sprites.py`, `posesheet.sh`, `review.sh` |
| `nodetest/` | `$DROIDS/nodetest/` | `make_ship.mjs`, `analyze.mjs`, `package.json`, `package-lock.json` |
| `anims-cmu/` | `$DROIDS/anims/` | the rejected CMU retarget: `retarget.py`, `bvh_info.py`, `finalize.py`, `import_actions.py`, `stack.py`, `sheet.py`, `rt.sh`, `build_all.sh`, `LICENSES.md` |
| `anims4/` | `$DROIDS/anims4/` | the humanoid clip library: `build.py`, `clips.py`, `riglib.py`, `check.py`, `compose.py`, `render_sheet.py`, `import_anim4.py`, `import_anim4_v2.py`, `build_v2.sh`, `final_sheets*.sh`, `NOTES.md` |
| `sleep/` | `$DROIDS/anims_sleep/` | `hsleep.py` |
| `runclips/` | `$DROIDS/runclips/` | `hrun.py`, `crun.py`, `riglib.py`, `check.py`, `exp_clips.py`, `merge_run.mjs`, `hbuild.sh`, `cbuild.sh`, `shot.sh`, `www/*.html` |
| `reviewer/simple/` | `$DROIDS/variants/simple/` | `build_simple.py`, `check_mesh.py`, `dump_parts.py`, `export_glb.py`, `render3.py`, `NOTES.md` |
| `reviewer/simple2/` | `$DROIDS/variants/simple2/` | `build.py`, `review.py`, `sheet.py`, `loop.sh`, `L11_anchors.json` |
| `reviewer/dense/` | `$DROIDS/variants/dense/` | `NOTES.md` (the rejected dense variant) |
| `triage/` | `$DROIDS/grok/` | `build/` (`gbuild.py`, `lib.py`, `edit11.py`, `export_grok.py`, `review.py`, `q.py`), `anims/*.py`, `loop.sh`, `shot.sh`, `bsheet.sh`, `preview.html` |
| `builder/` | `$DROIDS/codex/` | `build/` (`cbuild.py`, `crig.py`, `canim.py`, `canim_sleep.py`, `cjoint_test.py`), `loop.sh`, `sheet.sh`, `shots.sh`, `strip.sh`, `wtest.sh`, `rp.py` |
| `planner/` | `$DROIDS/leader/` | `build/`, `anims/` (clips, riglib, check, jtest, cigcheck, coll, opt_*), `tools/` (strip_static, name_nodes), `build.sh`, `anim.sh`, `ship.sh`, `loop.sh`, `shot.sh`, `clipsheet.sh`, `sheet.py`, `view.html`, `NOTES.md` |
| `mechanic/` | `$DROIDS/mechanic/` | `build/` (`mbuild.py`, `lib.py`, `mbuild_cohesion_B02.py`), `anims/`, `tools/`, `*.sh`, `sheet.py`, `view.html`, `lineup.html` |
| `sentinel/` | `$DROIDS/sentinel/` | `build/` (`kbuild.py` final; `sbuild.py`, `qbuild.py`, `hbuild.py` history; `lib.py`), `anims/` (`kclips.py` final; `sclips.py`, `qclips.py`, `hclips.py` history), `tools/` (strip_static, compact_json, name_nodes, plus the penetration, IK and UV debug checks), `*.sh`, `sheet.py`, `view.html` |
| `paint/` | `$DROIDS/paint/` | `tools/` (`bake.py`, `dump.mjs`, `pack.mjs`, `verify.mjs`, `paint.py`, `palette.json`, `parts.py`, `measure.py`, `uvtest*.py`, `build.sh`, `shot.sh`, `close.sh`, `zoom.sh`, `meas.sh`, `mechcmp.sh`, `floorstudy.sh`), `recipes/*.json`, `www/lineup.html` |
| `bench/` | `$DROIDS/bench/build/` | `wbench.py`, `pegboard.png` (485 B), `screen.png` (756 B) |
| `room/` | `$DROIDS/room/build/` | `ext6.json` (atlas regions), `panel.png` (488 B), `shot5.sh`, `shot6.sh`. The room and building scripts themselves are already in `reference/room/`. |

Not copied, and not needed to rebuild: Blender, `libs/`, `debs/`, `node_modules/`, `paint/venv`, every `.blend`, `.glb` and render, the Tripo meshes, the fal outputs (`gen/`, `*/gen/`, `*/ref/`), the scar maps and the older `gbuild_g*.py` / `cbuild_c07.py` / `canim_c*.py` snapshots.

---

## 13. Known flaws and residual issues (pipeline side)

1. **Hard-coded absolute paths** throughout (11.3). No single script rebuilds everything.
2. **Manual copy steps.** `runclips/work → ship`, `paint/www/after → paint/ship` and `→ fleet/m` with renames were done by hand. `paint/tools/build.sh` documents a `SHIP=1` flag that it does not implement.
3. **Crew droids are not channel-stripped.** The builder is 595 KB mainly because of that (6.2).
4. **Duplicated textures.** Six copies of the 86 KB host atlas, six copies of the host MR map, and gallery and fleet copies of every droid.
5. **Legacy files ship but are unused:** `fleet/m/crew_room.json` (v5) and `fleet/m/bridge.json`, with their textures. `gallery/m/sentinel_emissive.webp` is an orphan. `buildings/m`, `room/ship6` and `room/shipH` carry `.glb` twins that no page loads (Appendix A).
6. **Vendor names linger** in file names, mesh names (`ClaudeDroid`, `GrokDroid`, `CodexDroid`) and gallery keys (section 1).
7. **Known mesh quirks.** Reviewer vertex 3620 is a loose, unweighted vertex inside the torso; it doesn't render. Two small accepted interpenetrations on humanoids: the upper arm against the chest side under the pauldron, and the crotch flaps. The planner's hands touch in the clasp (22–26 triangle pairs).
8. **Duration convention.** Clips report about 1/30 s longer than their stride (5.2 / 3.2). The page must not derive locomotion speed from clip duration.
9. **Blender render ≠ browser look.** Cycles review renders are pale. Only browser shots count.
10. **No automated reproducibility check.** There is no hash or diff of rebuilt bundles against the committed ones. `paint/tools/verify.mjs` covers only the paint step.
11. **Unverified provenance:** the exact concept images used as fal inputs, `panel.png`'s generator, and the anims4 v2 library path.

## 14. Open questions

1. Should crew serve real `.glb` (smaller, faster) rather than JSON + base64? That depends on crew's static file serving and any artifact constraints that remain (6.1).
2. Should the asset pipeline (Blender + venv + node) be containerised for reproducible rebuilds, or should committed assets be treated as source, with rebuilds as rare manual events?
3. Should KTX2 or Basis replace WebP, to save GPU memory, once many droids are on screen? It isn't needed at today's sizes.
4. Is a level-of-detail model needed for droids at world zoom (dozens of rooms × 10 droids)? The prototype was tested with the stress fill only.
5. Should vendor-named shipped files be renamed in place (breaking the old prototype pages) or aliased during migration?
6. Who owns paint recipes going forward? New roles need a recipe, a contrast check against the floor (`measure.py`) and product-owner review.

---

## Appendix A: Runtime asset inventory

This table was generated by a script from the files on this branch. **Belongs to** maps legacy vendor names to roles (`c7` = reviewer, `grok` = triage, `codex` = builder, `leader` = planner). For the Fleet World page, **Used by** comes from the page's preload manifest (`var ASSET` at `fleet/index.html:537`). For the galleries, it comes from the bundle references in their `index.html`. Every `.webp` is loaded through the bundle that names it in `images[].uri`. An implementation **MAY** drop the rows marked unused or orphan.

| File (under `reference/`) | Bytes | Belongs to | Used by |
|---|---|---|---|
| `fleet/m/bridge.json` | 186,162 | legacy centre bridge (v4) | unused by the final page (legacy) |
| `fleet/m/bridge_baseColor_1.webp` | 84 | legacy centre bridge (v4) | unused by the final page (legacy) |
| `fleet/m/bridge_baseColor_2.webp` | 116 | legacy centre bridge (v4) | unused by the final page (legacy) |
| `fleet/m/bridge_baseColor_3.webp` | 72 | legacy centre bridge (v4) | unused by the final page (legacy) |
| `fleet/m/bridge_baseColor_4.webp` | 378 | legacy centre bridge (v4) | unused by the final page (legacy) |
| `fleet/m/builder.json` | 595,282 | builder | Fleet World page |
| `fleet/m/c7_basecolor.webp` | 32,602 | reviewer (legacy name `c7`) | Fleet World page, via `reviewer.json` |
| `fleet/m/c7_emissive.webp` | 3,128 | reviewer (legacy name `c7`) | Fleet World page, via `reviewer.json` |
| `fleet/m/c7_mr.webp` | 8,668 | reviewer (legacy name `c7`) | Fleet World page, via `reviewer.json` |
| `fleet/m/codex_basecolor.webp` | 31,076 | builder (legacy name `codex`) | Fleet World page, via `builder.json` |
| `fleet/m/codex_emissive.webp` | 730 | builder (legacy name `codex`) | Fleet World page, via `builder.json` |
| `fleet/m/codex_mr.webp` | 10,894 | builder (legacy name `codex`) | Fleet World page, via `builder.json` |
| `fleet/m/crew_room.json` | 439,891 | crew building, v5 (legacy) | unused by the final page (legacy) |
| `fleet/m/crew_room_baseColor_1.webp` | 35,090 | crew building, v5 (legacy) | unused by the final page (legacy) |
| `fleet/m/crew_room_baseColor_2.webp` | 378 | crew building, v5 (legacy) | unused by the final page (legacy) |
| `fleet/m/grok_basecolor.webp` | 37,184 | triage (legacy name `grok`) | Fleet World page, via `triage.json` |
| `fleet/m/grok_emissive.webp` | 604 | triage (legacy name `grok`) | Fleet World page, via `triage.json` |
| `fleet/m/grok_mr.webp` | 9,214 | triage (legacy name `grok`) | Fleet World page, via `triage.json` |
| `fleet/m/host/mechanic_shop.json` | 60,439 | mechanic shop building | Fleet World page |
| `fleet/m/host/mechanic_shop_baseColor_1.webp` | 116 | mechanic shop building | Fleet World page, via `mechanic_shop.json` |
| `fleet/m/host/mechanic_shop_baseColor_2.webp` | 378 | mechanic shop building | Fleet World page, via `mechanic_shop.json` |
| `fleet/m/host/mechanic_shop_baseColor_3.webp` | 86,446 | mechanic shop building | Fleet World page, via `mechanic_shop.json` |
| `fleet/m/host/mechanic_shop_ext.json` | 96,659 | mechanic shop building | Fleet World page |
| `fleet/m/host/mechanic_shop_ext_baseColor_1.webp` | 86,446 | mechanic shop building | Fleet World page, via `mechanic_shop_ext.json` |
| `fleet/m/host/mechanic_shop_ext_metallicRoughness_1.webp` | 6,120 | mechanic shop building | Fleet World page, via `mechanic_shop_ext.json` |
| `fleet/m/host/mechanic_shop_layout.json` | 2,286 | mechanic shop building | Fleet World page (layout data) |
| `fleet/m/host/mechanic_shop_metallicRoughness_1.webp` | 6,120 | mechanic shop building | Fleet World page, via `mechanic_shop.json` |
| `fleet/m/host/planner_hq.json` | 123,117 | planner HQ building | Fleet World page |
| `fleet/m/host/planner_hq_baseColor_1.webp` | 84 | planner HQ building | Fleet World page, via `planner_hq.json` |
| `fleet/m/host/planner_hq_baseColor_2.webp` | 378 | planner HQ building | Fleet World page, via `planner_hq.json` |
| `fleet/m/host/planner_hq_baseColor_3.webp` | 86,446 | planner HQ building | Fleet World page, via `planner_hq.json` |
| `fleet/m/host/planner_hq_ext.json` | 129,983 | planner HQ building | Fleet World page |
| `fleet/m/host/planner_hq_ext_baseColor_1.webp` | 86,446 | planner HQ building | Fleet World page, via `planner_hq_ext.json` |
| `fleet/m/host/planner_hq_ext_metallicRoughness_1.webp` | 6,120 | planner HQ building | Fleet World page, via `planner_hq_ext.json` |
| `fleet/m/host/planner_hq_layout.json` | 3,252 | planner HQ building | Fleet World page (layout data) |
| `fleet/m/host/planner_hq_metallicRoughness_1.webp` | 6,120 | planner HQ building | Fleet World page, via `planner_hq.json` |
| `fleet/m/host/sentinel_watch.json` | 90,443 | sentinel watch building | Fleet World page |
| `fleet/m/host/sentinel_watch_baseColor_1.webp` | 72 | sentinel watch building | Fleet World page, via `sentinel_watch.json` |
| `fleet/m/host/sentinel_watch_baseColor_2.webp` | 378 | sentinel watch building | Fleet World page, via `sentinel_watch.json` |
| `fleet/m/host/sentinel_watch_baseColor_3.webp` | 86,446 | sentinel watch building | Fleet World page, via `sentinel_watch.json` |
| `fleet/m/host/sentinel_watch_ext.json` | 82,164 | sentinel watch building | Fleet World page |
| `fleet/m/host/sentinel_watch_ext_baseColor_1.webp` | 86,446 | sentinel watch building | Fleet World page, via `sentinel_watch_ext.json` |
| `fleet/m/host/sentinel_watch_ext_metallicRoughness_1.webp` | 6,120 | sentinel watch building | Fleet World page, via `sentinel_watch_ext.json` |
| `fleet/m/host/sentinel_watch_layout.json` | 11,473 | sentinel watch building | Fleet World page (layout data) |
| `fleet/m/host/sentinel_watch_metallicRoughness_1.webp` | 6,120 | sentinel watch building | Fleet World page, via `sentinel_watch.json` |
| `fleet/m/leader.json` | 313,685 | planner (legacy name `leader`) | Fleet World page |
| `fleet/m/leader_basecolor.webp` | 26,236 | planner (legacy name `leader`) | Fleet World page, via `leader.json` |
| `fleet/m/leader_emissive.webp` | 340 | planner (legacy name `leader`) | Fleet World page, via `leader.json` |
| `fleet/m/leader_mr.webp` | 9,292 | planner (legacy name `leader`) | Fleet World page, via `leader.json` |
| `fleet/m/mechanic.json` | 243,744 | mechanic | Fleet World page |
| `fleet/m/mechanic_basecolor.webp` | 39,710 | mechanic | Fleet World page, via `mechanic.json` |
| `fleet/m/mechanic_emissive.webp` | 504 | mechanic | Fleet World page, via `mechanic.json` |
| `fleet/m/mechanic_mr.webp` | 6,128 | mechanic | Fleet World page, via `mechanic.json` |
| `fleet/m/reviewer.json` | 341,686 | reviewer | Fleet World page |
| `fleet/m/sentinel.json` | 267,665 | sentinel | Fleet World page |
| `fleet/m/sentinel_baseColor_1.webp` | 6,914 | sentinel | Fleet World page, via `sentinel.json` |
| `fleet/m/sentinel_emissive_1.webp` | 908 | sentinel | Fleet World page, via `sentinel.json` |
| `fleet/m/triage.json` | 342,159 | triage | Fleet World page |
| `fleet/m/v6/crew_room.json` | 417,002 | crew building, v6 | Fleet World page |
| `fleet/m/v6/crew_room_baseColor_1.webp` | 35,090 | crew building, v6 | Fleet World page, via `crew_room.json` |
| `fleet/m/v6/crew_room_baseColor_2.webp` | 378 | crew building, v6 | Fleet World page, via `crew_room.json` |
| `fleet/m/v6/crew_room_ext.json` | 126,287 | crew building, v6 | Fleet World page |
| `fleet/m/v6/crew_room_ext_baseColor_1.webp` | 90,600 | crew building, v6 | Fleet World page, via `crew_room_ext.json` |
| `fleet/m/v6/crew_room_ext_emissive_1.webp` | 3,274 | crew building, v6 | Fleet World page, via `crew_room_ext.json` |
| `fleet/m/v6/crew_room_ext_metallicRoughness_1.webp` | 10,166 | crew building, v6 | Fleet World page, via `crew_room_ext.json` |
| `fleet/m/workbench.json` | 79,594 | crew workbench | Fleet World page |
| `fleet/m/workbench_baseColor_1.webp` | 1,254 | crew workbench | Fleet World page, via `workbench.json` |
| `fleet/m/workbench_emissive_1.webp` | 1,734 | crew workbench | Fleet World page, via `workbench.json` |
| `gallery/m/c7.json` | 341,686 | reviewer (legacy name `c7`) | Droid Clip Gallery |
| `gallery/m/c7_basecolor.webp` | 32,602 | reviewer (legacy name `c7`) | Droid Clip Gallery, via `c7.json` |
| `gallery/m/c7_emissive.webp` | 3,128 | reviewer (legacy name `c7`) | Droid Clip Gallery, via `c7.json` |
| `gallery/m/c7_mr.webp` | 8,668 | reviewer (legacy name `c7`) | Droid Clip Gallery, via `c7.json` |
| `gallery/m/codex.json` | 595,282 | builder (legacy name `codex`) | Droid Clip Gallery |
| `gallery/m/codex_basecolor.webp` | 31,076 | builder (legacy name `codex`) | Droid Clip Gallery, via `codex.json` |
| `gallery/m/codex_emissive.webp` | 730 | builder (legacy name `codex`) | Droid Clip Gallery, via `codex.json` |
| `gallery/m/codex_mr.webp` | 10,894 | builder (legacy name `codex`) | Droid Clip Gallery, via `codex.json` |
| `gallery/m/grok.json` | 342,159 | triage (legacy name `grok`) | Droid Clip Gallery |
| `gallery/m/grok_basecolor.webp` | 37,184 | triage (legacy name `grok`) | Droid Clip Gallery, via `grok.json` |
| `gallery/m/grok_emissive.webp` | 604 | triage (legacy name `grok`) | Droid Clip Gallery, via `grok.json` |
| `gallery/m/grok_mr.webp` | 9,214 | triage (legacy name `grok`) | Droid Clip Gallery, via `grok.json` |
| `gallery/m/leader.json` | 313,685 | planner (legacy name `leader`) | Droid Clip Gallery |
| `gallery/m/leader_basecolor.webp` | 26,236 | planner (legacy name `leader`) | Droid Clip Gallery, via `leader.json` |
| `gallery/m/leader_emissive.webp` | 340 | planner (legacy name `leader`) | Droid Clip Gallery, via `leader.json` |
| `gallery/m/leader_mr.webp` | 9,292 | planner (legacy name `leader`) | Droid Clip Gallery, via `leader.json` |
| `gallery/m/mechanic.json` | 243,744 | mechanic | Droid Clip Gallery |
| `gallery/m/mechanic_basecolor.webp` | 39,710 | mechanic | Droid Clip Gallery, via `mechanic.json` |
| `gallery/m/mechanic_emissive.webp` | 504 | mechanic | Droid Clip Gallery, via `mechanic.json` |
| `gallery/m/mechanic_mr.webp` | 6,128 | mechanic | Droid Clip Gallery, via `mechanic.json` |
| `gallery/m/sentinel.json` | 267,665 | sentinel | Droid Clip Gallery |
| `gallery/m/sentinel_baseColor_1.webp` | 6,914 | sentinel | Droid Clip Gallery, via `sentinel.json` |
| `gallery/m/sentinel_emissive.webp` | 854 | sentinel | unused (orphan) |
| `gallery/m/sentinel_emissive_1.webp` | 908 | sentinel | Droid Clip Gallery, via `sentinel.json` |
| `gallery/m/workbench.json` | 79,594 | crew workbench | Droid Clip Gallery |
| `gallery/m/workbench_baseColor_1.webp` | 1,254 | crew workbench | Droid Clip Gallery, via `workbench.json` |
| `gallery/m/workbench_emissive_1.webp` | 1,734 | crew workbench | Droid Clip Gallery, via `workbench.json` |
| `buildings/m/crew_room.json` | 439,891 | crew building, v5 (legacy) | Building Gallery |
| `buildings/m/crew_room_baseColor_1.webp` | 35,090 | crew building, v5 (legacy) | Building Gallery, via `crew_room.json` |
| `buildings/m/crew_room_baseColor_2.webp` | 378 | crew building, v5 (legacy) | Building Gallery, via `crew_room.json` |
| `buildings/m/leader.json` | 313,685 | planner (legacy name `leader`) | Building Gallery |
| `buildings/m/leader_basecolor.webp` | 26,236 | planner (legacy name `leader`) | Building Gallery, via `leader.json` |
| `buildings/m/leader_emissive.webp` | 340 | planner (legacy name `leader`) | Building Gallery, via `leader.json` |
| `buildings/m/leader_mr.webp` | 9,292 | planner (legacy name `leader`) | Building Gallery, via `leader.json` |
| `buildings/m/mechanic.json` | 243,744 | mechanic | Building Gallery |
| `buildings/m/mechanic_basecolor.webp` | 39,710 | mechanic | Building Gallery, via `mechanic.json` |
| `buildings/m/mechanic_emissive.webp` | 504 | mechanic | Building Gallery, via `mechanic.json` |
| `buildings/m/mechanic_mr.webp` | 6,128 | mechanic | Building Gallery, via `mechanic.json` |
| `buildings/m/mechanic_shop.glb` | 143,600 | mechanic shop building | GLB twin (byte measurement); no page loads it |
| `buildings/m/mechanic_shop.json` | 60,439 | mechanic shop building | Building Gallery |
| `buildings/m/mechanic_shop_baseColor_1.webp` | 116 | mechanic shop building | Building Gallery, via `mechanic_shop.json` |
| `buildings/m/mechanic_shop_baseColor_2.webp` | 378 | mechanic shop building | Building Gallery, via `mechanic_shop.json` |
| `buildings/m/mechanic_shop_baseColor_3.webp` | 86,446 | mechanic shop building | Building Gallery, via `mechanic_shop.json` |
| `buildings/m/mechanic_shop_ext.glb` | 177,332 | mechanic shop building | GLB twin (byte measurement); no page loads it |
| `buildings/m/mechanic_shop_ext.json` | 96,659 | mechanic shop building | Building Gallery |
| `buildings/m/mechanic_shop_ext_baseColor_1.webp` | 86,446 | mechanic shop building | Building Gallery, via `mechanic_shop_ext.json` |
| `buildings/m/mechanic_shop_ext_metallicRoughness_1.webp` | 6,120 | mechanic shop building | Building Gallery, via `mechanic_shop_ext.json` |
| `buildings/m/mechanic_shop_layout.json` | 2,286 | mechanic shop building | Building Gallery |
| `buildings/m/mechanic_shop_metallicRoughness_1.webp` | 6,120 | mechanic shop building | Building Gallery, via `mechanic_shop.json` |
| `buildings/m/planner_hq.glb` | 196,120 | planner HQ building | GLB twin (byte measurement); no page loads it |
| `buildings/m/planner_hq.json` | 123,117 | planner HQ building | Building Gallery |
| `buildings/m/planner_hq_baseColor_1.webp` | 84 | planner HQ building | Building Gallery, via `planner_hq.json` |
| `buildings/m/planner_hq_baseColor_2.webp` | 378 | planner HQ building | Building Gallery, via `planner_hq.json` |
| `buildings/m/planner_hq_baseColor_3.webp` | 86,446 | planner HQ building | Building Gallery, via `planner_hq.json` |
| `buildings/m/planner_hq_ext.glb` | 203,988 | planner HQ building | GLB twin (byte measurement); no page loads it |
| `buildings/m/planner_hq_ext.json` | 129,983 | planner HQ building | Building Gallery |
| `buildings/m/planner_hq_ext_baseColor_1.webp` | 86,446 | planner HQ building | Building Gallery, via `planner_hq_ext.json` |
| `buildings/m/planner_hq_ext_metallicRoughness_1.webp` | 6,120 | planner HQ building | Building Gallery, via `planner_hq_ext.json` |
| `buildings/m/planner_hq_layout.json` | 3,252 | planner HQ building | Building Gallery |
| `buildings/m/planner_hq_metallicRoughness_1.webp` | 6,120 | planner HQ building | Building Gallery, via `planner_hq.json` |
| `buildings/m/sentinel.json` | 267,665 | sentinel | Building Gallery |
| `buildings/m/sentinel_baseColor_1.webp` | 6,914 | sentinel | Building Gallery, via `sentinel.json` |
| `buildings/m/sentinel_emissive_1.webp` | 908 | sentinel | Building Gallery, via `sentinel.json` |
| `buildings/m/sentinel_watch.glb` | 169,584 | sentinel watch building | GLB twin (byte measurement); no page loads it |
| `buildings/m/sentinel_watch.json` | 90,443 | sentinel watch building | Building Gallery |
| `buildings/m/sentinel_watch_baseColor_1.webp` | 72 | sentinel watch building | Building Gallery, via `sentinel_watch.json` |
| `buildings/m/sentinel_watch_baseColor_2.webp` | 378 | sentinel watch building | Building Gallery, via `sentinel_watch.json` |
| `buildings/m/sentinel_watch_baseColor_3.webp` | 86,446 | sentinel watch building | Building Gallery, via `sentinel_watch.json` |
| `buildings/m/sentinel_watch_ext.glb` | 163,588 | sentinel watch building | GLB twin (byte measurement); no page loads it |
| `buildings/m/sentinel_watch_ext.json` | 82,164 | sentinel watch building | Building Gallery |
| `buildings/m/sentinel_watch_ext_baseColor_1.webp` | 86,446 | sentinel watch building | Building Gallery, via `sentinel_watch_ext.json` |
| `buildings/m/sentinel_watch_ext_metallicRoughness_1.webp` | 6,120 | sentinel watch building | Building Gallery, via `sentinel_watch_ext.json` |
| `buildings/m/sentinel_watch_layout.json` | 11,473 | sentinel watch building | Building Gallery |
| `buildings/m/sentinel_watch_metallicRoughness_1.webp` | 6,120 | sentinel watch building | Building Gallery, via `sentinel_watch.json` |
| `buildings/m/v6/crew_room.json` | 417,002 | crew building, v6 | Building Gallery |
| `buildings/m/v6/crew_room_baseColor_1.webp` | 35,090 | crew building, v6 | Building Gallery, via `crew_room.json` |
| `buildings/m/v6/crew_room_baseColor_2.webp` | 378 | crew building, v6 | Building Gallery, via `crew_room.json` |
| `buildings/m/v6/crew_room_ext.json` | 126,287 | crew building, v6 | Building Gallery |
| `buildings/m/v6/crew_room_ext_baseColor_1.webp` | 90,600 | crew building, v6 | Building Gallery, via `crew_room_ext.json` |
| `buildings/m/v6/crew_room_ext_emissive_1.webp` | 3,274 | crew building, v6 | Building Gallery, via `crew_room_ext.json` |
| `buildings/m/v6/crew_room_ext_metallicRoughness_1.webp` | 10,166 | crew building, v6 | Building Gallery, via `crew_room_ext.json` |
| `buildings/m/v6/crew_room_layout.json` | 7,884 | crew building, v6 | Building Gallery |
| `room/ship6/crew_room.glb` | 364,460 | crew building, v6 | GLB twin (byte measurement); no page loads it |
| `room/ship6/crew_room.json` | 417,002 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/ship6/crew_room_baseColor_1.webp` | 35,090 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/ship6/crew_room_baseColor_2.webp` | 378 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/ship6/crew_room_ext.glb` | 207,936 | crew building, v6 | GLB twin (byte measurement); no page loads it |
| `room/ship6/crew_room_ext.json` | 126,287 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/ship6/crew_room_ext_baseColor_1.webp` | 90,600 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/ship6/crew_room_ext_emissive_1.webp` | 3,274 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/ship6/crew_room_ext_metallicRoughness_1.webp` | 10,166 | crew building, v6 | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop.glb` | 143,600 | mechanic shop building | GLB twin (byte measurement); no page loads it |
| `room/shipH/mechanic_shop.json` | 60,439 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_baseColor_1.webp` | 116 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_baseColor_2.webp` | 378 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_baseColor_3.webp` | 86,446 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_ext.glb` | 177,332 | mechanic shop building | GLB twin (byte measurement); no page loads it |
| `room/shipH/mechanic_shop_ext.json` | 96,659 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_ext_baseColor_1.webp` | 86,446 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_ext_metallicRoughness_1.webp` | 6,120 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_layout.json` | 2,286 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/mechanic_shop_metallicRoughness_1.webp` | 6,120 | mechanic shop building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq.glb` | 196,120 | planner HQ building | GLB twin (byte measurement); no page loads it |
| `room/shipH/planner_hq.json` | 123,117 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_baseColor_1.webp` | 84 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_baseColor_2.webp` | 378 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_baseColor_3.webp` | 86,446 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_ext.glb` | 203,988 | planner HQ building | GLB twin (byte measurement); no page loads it |
| `room/shipH/planner_hq_ext.json` | 129,983 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_ext_baseColor_1.webp` | 86,446 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_ext_metallicRoughness_1.webp` | 6,120 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_layout.json` | 3,252 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/planner_hq_metallicRoughness_1.webp` | 6,120 | planner HQ building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch.glb` | 169,584 | sentinel watch building | GLB twin (byte measurement); no page loads it |
| `room/shipH/sentinel_watch.json` | 90,443 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_baseColor_1.webp` | 72 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_baseColor_2.webp` | 378 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_baseColor_3.webp` | 86,446 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_ext.glb` | 163,588 | sentinel watch building | GLB twin (byte measurement); no page loads it |
| `room/shipH/sentinel_watch_ext.json` | 82,164 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_ext_baseColor_1.webp` | 86,446 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_ext_metallicRoughness_1.webp` | 6,120 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_layout.json` | 11,473 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |
| `room/shipH/sentinel_watch_metallicRoughness_1.webp` | 6,120 | sentinel watch building | build output; source of the copies in `fleet/m` and `buildings/m` |

Totals: `fleet/m` 4,912,521 B; `gallery/m` 2,411,789 B; `buildings/m` 4,291,996 B; `room/ship6` 1,255,193 B; `room/shipH` 2,210,830 B.
