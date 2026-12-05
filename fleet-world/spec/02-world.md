# 02: World

## Scope

This document covers everything about Fleet World that is not a single building or a single droid:

- the planet the buildings stand on (terrain, the "dust" biome, the per-world seed, scatter, clear zones, landmarks, fog and sky);
- the camera, its controls and every key binding;
- the start screen and the demo world;
- the World ▾ menu, the builder panel, ghost placement, moving and demolishing;
- hovering and clicking;
- the locked single-building view and its fade;
- the minimap, labels, tooltips, HUD panels, First steps and toasts;
- the startup loader, the asset cache and GPU warm-up, the build order (unlocks) and persistence;
- the video-call portrait of the selected droid.

Buildings themselves (models, status, animations, construction, training) are in `03-buildings.md`. The saved JSON and the state machines are in `06-data-model.md`. Budgets and measured numbers are in `07-performance.md`. Droid models, rooms and navigation are in the rooms/droids docs.

References such as `reference/fleet/index.html:1933` point into the prototype copy shipped next to this spec (line numbers of that copy). The prototype is one HTML page on three.js r146, a global `THREE`. It was produced by a chain of patch scripts (see `reference/fleet/PATCHES.md`). Treat it as a behavioural reference, not as code to port.

Requirement keywords: **MUST**, **SHOULD**, **MAY**.

Units: metres, seconds, and radians unless stated otherwise. World axes: +x is east (screen right), +z is south (toward the viewer at the default camera), and y is up. "North" means −z, at the top of the screen and the minimap.

Droids are identified by **role** only: triage, builder, reviewer, planner, mechanic, sentinel. The role alone selects a droid's model and paint. Demo member ids such as `claude-builder` or `codex-reviewer` are placeholder box names. They are not model selectors. A vendor, if shown at all, is optional text on a member.

---

## 1. Coordinate frame and world extent

| Quantity | Value | Reference |
|---|---|---|
| Buildable half-extent `TER` | 150 m: buildings MUST lie within x, z ∈ [−150, 150] | `index.html:673`, `:691` |
| Ground plane | 640 × 640 m (`GSZ`), 128 × 128 segments, flat at y = 0 | `index.html:673-680` |
| Scatter radius `RMAX` | 290 m from the origin | `index.html:1975` |
| Landmarks | 215–265 m from the origin | `index.html:1999-2004` |
| Main camera | perspective, vertical FOV 38°, near 0.1, far 700 | `index.html:655` |

- The terrain is flat. Buildings, droids and roads all sit at y = 0. There is no height field.
  - An implementation MAY add relief later, but the clear zones (§2.6) and the build rules (§5) assume a flat buildable area.
- Buildings are placed at integer metre positions, with rotation in quarter turns (`rot` ∈ {0, 90, 180, 270} in saves; `B.r` ∈ {0..3} at runtime).
- A building's root group carries its position and rotation. Its interior is a child group, and droids work in building-local coordinates (see the rooms/droids docs).

---

## 2. The planet: terrain, biome, seed, scatter

The product owner's direction is "a bit of an alien planet… restrained… when in doubt, use less". The dirt stays the base, and **the buildings stay the stars**. Every requirement below serves that.

### 2.1 Base ground (seed-independent)

The base ground MUST look like dusty, low-contrast soil.

- **Detail texture** (`groundTex`, `index.html:664`):
  - Canvas: 512 × 512, tileable, tiled every **12 m**, so it repeats `640/12` times. Anisotropy 8; sRGB.
  - Content: six value-noise octaves (cell sizes 4, 8, 16, 32, 64, 128 px with weights .30, .24, .17, .12, .09, .08) plus per-pixel grain of ±5 %.
  - Base colour: rgb(58, 53, 45) × k, where k = .74 + .5·noise + grain.
  - Pebbles: 900 soft discs, radius 0.6–2.2 px. Half are light (`rgba(120,112,98,.22)`) and half are dark pits (`rgba(14,13,11,.25)`).
- **Low-frequency vertex colour wash** (`index.html:675-678`): per vertex of the 128² grid, m = .82 + .3·n1 + .08·n2, with a warm/cool shift of ±8 % red and ±10 % blue.
- **Material**: `MeshStandardMaterial`, roughness 1, metalness 0, vertex colours on. The ground receives shadows.
- **Macro map** (§2.3): multiplied in by an `onBeforeCompile` patch as `diffuseColor.rgb *= texture2D(uMac, uv).rgb * 2.0`.
  - The macro texture is **linear**, not sRGB-tagged: 128 means "unchanged".
  - It is bound through a shared uniform object (`GMAC`), so changing the seed swaps a texture and never recompiles the program.

### 2.2 The `BIOMES` table (single biome: `dust`)

There is exactly **one** biome. The product owner explicitly rejected random palettes.

- The world stores `{seed, biome}`.
  - The **seed varies placement only**: rocks, plants, crystals, crater rings, channels and mottling.
  - The **biome fixes everything else**: tint, colours, sky, fog and counts.
- A new biome is a new table entry. A future admin might pick one at host bootstrap; there is no picker UI and none MUST be added now.
- An unknown biome id MUST fall back to `BIOME0 = "dust"` (`planetSet`, `index.html:2006`).

`BIOMES.dust` (`index.html:1933`):

| Field | Value | Use |
|---|---|---|
| `name` | `"dust"` | display (toast) |
| `tint` | `[1.04, .97, 1.02]` | per-channel macro tint: ochre soil with a faint violet-grey shift |
| `bg` | `#06050b` | `scene.background` |
| `fog` | `#08070d` | `scene.fog.color` |
| `acc` | `#6fdccb` | crystal colour and emissive (teal), pod bulbs |
| `flora` | `#6f8a70`, `#8a6f7e`, `#9a8f66` | three plant tints (sage, mauve, olive) |
| `rock` | `#635550` | rock base colour |
| `moss` | `#434a3c` | moss patches |
| `craters` | 9 | crater rings in the macro map |
| `channels` | 12 | dry channels in the macro map |
| `scatter.rockFields` | 18 | rock clusters |
| `scatter.rocks` | 30 | lone rocks |
| `scatter.crystals` | 6 | crystal outcrops |
| `scatter.flora` | 26 | flora patches |

- All palette hex values MUST be converted sRGB→linear before use as material or instance colours (`pc(h)` = `new THREE.Color(h).convertSRGBToLinear()`). The prototype first used them raw, and the scatter looked washed out.
- Before the planet stage the scene used background and fog `#03060c` (`index.html:654`, `:683`). The biome overrides both at `planetSet`.

### 2.3 The seed and the macro map

- **Seed**: an unsigned 32-bit integer.
  - A new world MUST get a random seed (`planetRandom()`: `floor(random·4294967295)>>>0`).
  - The demo world MUST use the fixed seed `PLANET_DEMO = bldSeed("fleet-world-demo")>>>0`.
  - A save without a seed MUST derive one deterministically: `bldSeed("world:" + (o.id || JSON.stringify(o.buildings)))` (`wLoad`, `index.html:2140`). Old saves therefore keep a stable planet.
  - `bldSeed` is a string hash, and `bldRand(seed)` a seeded PRNG. Both live in the building-animation block, so they are shared with `bldanim.js` (`03-buildings.md`).
- **World ▾ → New planet seed** rolls a new random seed, keeps the biome, saves, and toasts "A new planet seed · the dust biome, new places for its rocks and plants".
- `planetSet(seed, biome)` (`index.html:2006`) is idempotent: the same seed and biome means no work. On a change it:
  1. disposes the previous scatter `InstancedMesh`es and the landmark geometry and materials;
  2. disposes the old macro texture and builds a new one (`planetMacro`);
  3. sets the background and fog colour, and the crystal emissive;
  4. scatters (`planetScatter`) and applies the clear zones with `force`.
- **Macro map** (`planetMacro`, `index.html:1940`): a 1024² canvas covering the whole 640 m plane (0.625 m/px) on the ground's own UV.
  - **Mottling**: m = 1 + .11·(2·n1 − 1) + .05·(2·n2 − 1), where n1 and n2 are value noise at 8 and 16 cells across the plane.
  - **Tint weight**: k = .55 + .45·n3. Channel value = 128·m·(1 + (tint_c − 1)·k).
  - **Crater rings** (`craters` = 9):
    - centres at polar radius 45–275 m; ring radius Rc = 4–15 m; strength s = .7–1.3;
    - darkening by 15 %·s on the rim (Gaussian width .16·Rc), plus 5 %·s inside the bowl;
    - a faint +4 %·s raised lip at 1.25·Rc.
  - **Dry channels** (`channels` = 12): random walks starting at 40–280 m, of 14–39 steps of 2.2 m, with a heading jitter of ±.45 rad per step. Stroked `rgba(40,30,24,.28)`, line width 1–2.4 px, round caps.
- The effect MUST stay subtle. At the home view the ground reads as one soil with gentle variation, not as a pattern.

### 2.4 Scatter

Everything is **instanced**: one `InstancedMesh` per kind, so seven scatter draws plus two landmark groups, about ten draw calls in all. Geometry and materials are made once (`planetGeo`, `index.html:1955`) and shared by every seed, so a seed change MUST NOT compile shaders.

| Kind | Geometry | Material | Shadows |
|---|---|---|---|
| `rock` | icosahedron r = 1 with per-corner jitter ×(.78–1.18), y squashed ×.7, flat-shaded, lifted .25 | `mRock`: roughness .92, metalness .02, flat | cast + receive |
| `cry` (crystal) | octahedron r = .5, scaled (.55, 2.6, .55), base at y≈0 | `mCry`: roughness .25, emissive = `acc`, emissiveIntensity .45, flat | receive off |
| `stalk` | cylinder r .05→.11, h 1, 5 sides | `mFlora` (sway .07), double-sided | receive |
| `bulb` | sphere .5 squashed y×.8 | `mPuff` (sway .03), flat | receive |
| `frond` | 3-blade fan: three 43°-wide circle sectors, curled (z = y²·.35), splayed ±.75 rad | `mFlora` | receive |
| `puff` | icosahedron r .55, detail 1 | `mPuff` | receive |
| `moss` | 14-segment disc with jittered rim (.7–1.15), flat at y = .03 | `mMoss`: polygonOffset −1/−1 | receive |

- **Sway**: flora and puff materials are patched in the vertex shader. The displacement grows with the vertex height above the base:
  - x += sin(t·1.1 + ph)·amp·h; z += cos(t·.8 + ph·1.3)·amp·.7·h;
  - ph is derived from the instance translation.
  - The shared uniform `uST` is set to the page clock every frame (`planetTick`).
  - `customProgramCacheKey` is `"sway"+amp`, so the two amplitudes give two programs, compiled once.
- **Placement** (`planetScatter`, `index.html:1975`). The seeded PRNG is `bldRand(seed ^ 0x9e3779b9)`.
  - **Density** grows toward the edges: dens(x, z) = 0 for r < 44 m, then min(1, ((r − 44)/140)^1.25), where r = hypot(x, 1.15·z) (slightly elliptical).
  - **Spot picking**: 45 % of draws land in the **near ring**, from max(minR, 52) to 115 m. That ring is what the home view shows; without it the scatter was invisible at the default view. The rest land in the **far field**, 115–290 m, accepted with probability dens. Up to 40 tries per spot.
  - **Rock fields** (18, minR 60):
    - one boulder, scale 1.6–3.2, clear radius 3;
    - 3–5 medium rocks, .5–1.2, within ±4.5 m;
    - 6 pebbles, .12–.30, within ±6 m;
    - colours = rock × .85–1.25.
  - **Lone rocks** (30, minR 55): scale .35–.95.
  - **Crystal outcrops** (6, minR 80): 3–5 crystals within ±1.2 m, scale .5–1.2, height ×.8–1.5, tilt ±.35 rad, colour `acc` × .7–1.0.
  - **Flora patches** (26, minR 58):
    - a moss disc (1.2–2.6 m) under 3–7 plants within ±3 m, each a random kind of stalk, bulb, frond or puff;
    - a stalk is a clump of 3 stalks, 1.2–2.8 m tall, with a bulb pod (acc lerped 55 % toward the plant tint);
    - the patch tint is one of the three `flora` colours × .8–1.15.
  - Every instance has a random yaw, a small tilt of ±.125 rad (crystals ±.35), and a stored clear radius `r` used by the clear zones.
  - `frustumCulled = false` on the instanced meshes: the instances span the whole plane.
- **Count**: about 600–700 instances in total for `dust` (it varies with the seed). This is about +17k triangles and +8 draw calls over the pre-planet scene (`07-performance.md`).

### 2.5 Landmarks

Two landmarks stand far out, **north of the plaza** so they sit on the horizon of the default oblique view. Seeded.

- **Mesa**:
  - a 7-sided truncated cylinder: top radius 20–26 m, bottom 28–34 m, height 12–18 m;
  - colour = rock × .8, flat-shaded (`mLand` clone);
  - at polar angle −90° ± 34° and radius 235–265 m.
- **Coral spire**:
  - five stacked 6-sided cones (heights 10, 8.6, 7.2, 5.8 and 4.4 m; radii 2.4 down to 1.0), stepped 3.2 m up, each with a ±2.5 m jitter and a ±.25 rad tilt;
  - colour = flora[1] (mauve) × .7;
  - at the mesa's angle ± (.55–.85) rad and radius 215–245 m.

### 2.6 Clear zones

`planetClear(force, extra)` (`index.html:2011`). Instances inside a clear zone are **hidden** by writing a zero-scale matrix (`PZERO`). They are never regenerated, so placement stays stable when buildings come and go.

Clear zones are:

- every placed building's footprint pushed out by **7.5 m** (the road band, §2.7, is 6 m), using `polyOff` (a mitred offset);
- when two or more buildings stand, the **plaza**: the whole world bounding box (`worldBox`) + 2 m;
- the construction ghost's footprint + **3 m** while placing. The ghost is re-cleared every **0.15 s** while it moves (`planetTick`).

Rules:

- An instance is hidden if its centre lies inside a zone, or if its clear-radius square touches the zone polygon.
- Clearing MUST run when buildings are placed, moved or demolished (`wRefresh` calls `planetClear()`), and with `force` after a seed change.
- The whole planet group MUST be hidden in the locked single-building view (`PLANET.g.visible = !LOCK.B`, §8).

### 2.7 Roads and lamp posts

`wDeco()` (`index.html:1630`) is rebuilt whenever the world changes.

- **Road band** round every placed building, from **1.2 m to 6 m** outside its footprint (`bandGeo`).
  - It uses the ground texture with colour `#9c958a`, roughness 1, and polygonOffset −1/−1 at y = .012.
  - It receives shadows.
- **Lamp posts** (instanced, at most **96**):
  - candidate points are the corners of the footprint pushed out by 1.6 m;
  - a corner is kept only if both adjacent edges are ≥ 5 m long, it is ≥ 1.2 m from any other building and ≥ 6 m from another lamp.
  - Post: cylinder radius .07→.10, 3.2 m tall, 6 sides, colour `#3a4049`, metalness .5.
  - Head: box .42 × .10 × .22 at 3.22 m, colour `#262a30`, emissive `#ffd9a0` × 1.4.
  - Lamps are emissive only: they add **no** lights.
- After a rebuild, `prePlan()` schedules a shader precompile 1.2 s later (`07-performance.md`).

### 2.8 Lighting, sky and fog

| Light | Setting | Reference |
|---|---|---|
| Hemisphere | sky `#8fa8c8`, ground `#0a0f18`, intensity .7 | `index.html:657` |
| Sun (directional) | `#cfe2ff`, .85, casts shadows, 2048² map, normalBias .03, bias −.0005 | `index.html:658-659` |

- The sun follows the world. `wRefresh` (`index.html:2093`) aims it at the world-box centre from offset (+22, 46, +18).
  - Its shadow frustum is a square of half-size r = half the world-box diagonal + 8 m, with far 260.
  - The bias values MUST be kept: without them, concentric shadow acne showed on floors.
- **Background** = biome `bg`.
- **Fog** (linear) = biome `fog`.
  - Default near/far: **240 / 560 m**, so the planet rim dissolves.
  - In the locked view: near = 1.7·span and far = 3.4·span, with span = max(building span, 30 m). The far terrain is lost in a close fog (§8).
- Interior point lights belong to buildings. They are handled by a fixed **light pool** (`LPOOL`, `lightHarvest` / `lightTick`, `index.html:1859-1865`): only the open building's lights are lit, and the light count never changes. See `07-performance.md`.

### 2.9 Build grid

- Shown **only while the builder is open** (`WB.on`). The grid is a full-plane shader quad (`index.html:685`), transparent, with no depth write, at y = .03.
- **1 m lines** near a centre point `uC`: full strength within 16 m, fading to nothing at 46 m (`uR` = 46).
  - `uC` follows the ghost while placing, and the camera target otherwise.
- **10 m lines** everywhere inside ±TER: alpha .07 + .16 near the centre.
- Line colour `#d8c8a8`. Lines are antialiased with `fwidth`. Nothing is drawn outside ±TER, which marks the buildable edge.

---

## 3. Camera and controls

### 3.1 The camera model

The camera is a **fixed-orientation oblique** view: no yaw and no free orbit. State: `CAM = {target, dist, goal, follow}` (`index.html:656`).

- **Position**: (tx, 0.8·dist, tz + 0.6·dist + off). It looks at (tx, 0, tz + off − 1), with off = 0.1·dist (`camUpdate`, `index.html:2928`).
  - The pitch is therefore about 53° down, with north at the top of the screen.
  - `off` aims a little low, so the target sits above the 190 px console.
- `CAM.goal`: the target eases toward it with factor min(1, 4·dt) per frame, and is dropped within 5 cm.
- `CAM.follow`: a droid whose world position becomes the goal every frame.
- **Target clamp**:
  - normally the world box ± 10 m (+4 m extra to the south);
  - in the builder, ±TER;
  - in the locked view, the building's box ± 2 m (+4 m south).
- **Zoom limits**:
  - dist ≥ **9 m**;
  - dist ≤ max(120, 1.45 · fitDist(world box));
  - in the locked view, dist ≤ max(30, 1.3 · fitDist(building box)).
- The camera starts at dist 190 and target (0, 0, 2), then the boot calls the home view.

### 3.2 Framing (`fitDist`, `frameBox`)

`fitDist(w, d)` (`index.html:2252`) returns the distance at which a w × d box fills the **usable** part of the screen, between the panels.

- The usable fractions are ux = max(.45, (innerWidth − 680)/innerWidth) and uy = max(.5, (innerHeight − 260)/innerHeight).
  - 680 px is the side panel plus the First-steps/builder column; 260 px is the top bar plus the console.
- Result: 1.04 · max(w / (2·tan(hfov)·ux), .8·d / (2·tan(vfov/2)·uy)) + .3·d.
- `frameBox(x, z, w, d)` sets the goal to (x, 0, z + .5), clears follow, and sets dist = fitDist(w, d).
- An implementation SHOULD derive the usable rect from the actual panel layout instead of the constants 680 and 260 (see Known flaws).

### 3.3 Home view

`homeView(now)` (`index.html:2092`) frames the world box + 6 m on each axis.

- It closes any open building (`OPENB = null`).
- If the locked view is on, it sets `LOCK.home` so that the unlock lands on the home view instead of the saved camera.
- With `now`, it snaps instead of easing. Loading a world uses `homeView(true)`.
- Triggers: key `0` or `Home`, World ▾ → Home view, after any `wLoad`, and leaving the locked view by Esc/back when `LOCK.home` is set.
- The world box is the union of the placed footprints. With nothing placed it is [−36, 36] × [−30, 30].

### 3.4 Mouse

| Input | Effect |
|---|---|
| Left click on a droid | select it; Shift toggles it in a multi-selection |
| Left click on a building (closed exterior) | open it (§8); its zone, host droid or planner becomes the selection |
| Left click on an empty seat (green ring with +) | select the seat, to train into it |
| Left click on empty terrain | select nothing; closes the open building. **Not** inside the locked view: there a click on empty floor does nothing |
| Left drag (> 5 px) | box select (`#boxsel`): every droid of an open building whose projected point (+0.8 m) lies in the rectangle; Shift adds. An empty box selects nothing (again, not in the locked view) |
| Right or middle drag | pan: target −= (dx, dy·1.25) · dist · 0.0018; cancels follow and goal |
| Wheel | dist ×(1 ± 0.1) per notch, clamped (§3.1) |
| Double-click a droid | select every droid of that role in its room (toast "Every <role> in <room>") |
| Double-click a zone | focus that zone (frame its building) |
| Double-click a host droid | select it, follow it, dist ≤ 16 |
| Context menu | suppressed on the canvas |

The picking order is in §9.1.

### 3.5 Keyboard

Global handler: `index.html:2304`.

- Keys are ignored while focus is in a text field. Esc blurs the field.
- The builder's keys take precedence (`wbKey`).
- With the help overlay open, only Esc or `?` (to close it) are handled.
- On the phone layout (§13) the world does not take keys.

| Key | Effect |
|---|---|
| `?` | toggle the controls-and-legend overlay (`#help`) |
| `Esc` | close the top floating window if any; else go one level up: member → its room → nothing. Selecting nothing closes the open building (leaves the locked view). In the builder: cancels placing, closes the World menu |
| `0`, `Home` | home view |
| `1`–`9` | focus and select crew zone N (in `ZONES` order) if its building is placed; else toast "<id> has no building yet: place it from World › Builder" |
| `Space` | jump to the last alert (dist ≤ 30) and select the first silent droid |
| `.` / `,` | cycle through idle / silent droids in placed buildings (selects and focuses); toast if none |
| `Alt` | held: show every droid's name label |
| Arrow keys | pan at 0.9·dist m/s; cancel follow and goal |
| `R` (placing) | turn the ghost 90°; `Shift+R` turns back |
| Any other letter | the button with that `data-key` on the current command card (`#card`) is clicked. A disabled button toasts its reason (`data-why`) instead |

Command-card letters depend on the selection: for example `B`/`V`/`T` train a builder, reviewer or triage into a room; `M` message; `P` pause; `R` restart; `F` follow; `T` trains a host droid. They are specified with the crew integration. The world MUST route unmatched letters to the card.

### 3.6 Deep links and URL parameters

All of these MAY be kept for testing and support links.

- `?world=demo` loads the demo; `?world=empty` loads an empty terrain; `?world=reset` ignores the save.
  - `?stress` / `?sub` with no save also load the demo.
- `#room-N[@dist][:dx,dz]`: select crew zone N and centre on it.
- `#planner` or `#lead[@dist]`: centre on and follow the planner.
- `#mechanic` / `#sentinel[@dist]`: select that host droid and centre on it (dist default 18).

---

## 4. Start screen and the demo world

### 4.1 Boot decision (`worldBoot`, `index.html:2147`)

1. Start loading all four exterior models (`extLoad`).
2. If `?world=demo`, or there is no save and a test parameter or deep link is present: load the demo, quietly.
3. Else if `?world=empty`: an empty terrain with a random seed.
4. Else if a valid local save with at least one building exists: load it, quietly. No start screen.
5. Else: an empty terrain, keeping the saved seed and biome if an empty save had them, and show the **start screen**.
6. Then `wPlatform()` (§11.2) may replace the world with the per-user copy from the platform database.

### 4.2 Start screen (`#wstart`, `index.html:524`)

- A centred dialog (max 640 px wide) over a radial dim. It appears after the loader (the loader is z 60, the start screen z 40).
- Title "Fleet World". The text explains the build order: Planner HQ first (the planner moves in), then the Sentinel watch, the Mechanic shop, then a crew building per crew, anywhere.
- Buttons:
  - **Load demo host** (`#wsdemo`, primary): "every building placed, every crew at work". Loads `DEMO`.
  - **Build your own** (`#wsown`): "an empty terrain and the builder". Loads an empty world with a random seed, opens the builder, and toasts "Place the Planner HQ first: the planner comes with it".
  - Link: "or import a saved world (JSON)" (`#wsimp`). Opens the file picker (§11.3).
- Closing the start screen folds the First-steps panel (§10.4).

### 4.3 The demo world (`DEMO`, `index.html:2111`)

Seven buildings, all at rot 0. The demo is fully built and staffed (no construction, `staff` = 1 for all hosts). Seed `PLANET_DEMO`.

| Building | Type | Centre (x, z) | Footprint extent (x × z) |
|---|---|---|---|
| Planner HQ | planner | (0, 32) | −10.35…10.35 × 24.65…39.35 |
| Sentinel watch | sentinel | (−33, 32) | −39.76…−26.24 × 26.15…37.85 |
| Mechanic shop | mechanic | (34, 32) | 26.65…41.35 × 25.65…38.35 |
| crew | crew, zone `crew` | (−26, −8) | −45.2…−6.8 × −23.25…7.25 |
| box | crew, zone `box` | (26, −8) | 6.8…45.2 × −23.25…7.25 |
| site | crew, zone `site` | (−26, −57) | −45.2…−6.8 × −72.25…−41.75 |
| ceremony | crew, zone `ceremony` | (26, −57) | 6.8…45.2 × −72.25…−41.75 |

```
             north (−z), top of screen
   x: -45            -7  7             45
z -72  +-------------+   +-------------+
       |    site     |   |  ceremony   |      crew row 2
z -42  +-------------+   +-------------+
                (street ~18.5 m)
z -23  +-------------+   +-------------+
       |    crew     |   |     box     |      crew row 1
z   7  +-------------+   +-------------+
                (wide street ~17 m)
z  25   +--------+  +----------+  +--------+
        |SENTINEL|  | PLANNER  |  |MECHANIC|  host plaza (front)
z  39   +--------+  +----------+  +--------+
      x -40    -26  -10       10   27     41
             south (+z), toward the viewer
```

Spacing rules:

- The demo MUST keep a clear **12–14 m** between every pair of buildings, **measured on the models' visible extents, not on the footprints**. The footprint gaps are larger: 13.6 m between the crew columns, about 16 m between host buildings, 17.4 m between the host row and crew row 1, and 18.5 m between the crew rows.
- The crew rows sit further apart in depth than across, because in the oblique view a tall building hides the street behind it.
- The three host buildings form a **plaza in front**, nearest the camera. The four crew buildings are set back behind a wide street.
- User-built worlds use a **1 m** minimum gap (`WGAP = 1`, §5.4). The demo's generous spacing is a layout choice, not a rule enforced on users.

Demo data:

- The members, repos, feed and policy are **placeholder data** (the top bar shows the tag "concept · placeholder data").
- In the demo, the `box` crew has no triage, so its building shows **closed** (status rules in `03-buildings.md`). This is deliberate, as a visible example of the closed state.
- The zone colours are `crew` `#2f6bff`, `site` `#ff7a00`, `box` `#a23cff`, `ceremony` `#00c46a` (`index.html:623`).

---

## 5. World ▾ menu, builder panel, ghost placement, move and demolish

### 5.1 World ▾ menu (`#wmenu`, `wMenu`, `index.html:2212`)

The menu is a button in the top bar. It closes on an outside click or Esc. Items, in order:

| Item | Action |
|---|---|
| Open the builder / Close the builder | toggle the builder panel (§5.2) |
| Home view `0` | home view |
| — | |
| New empty terrain | two-click confirm when buildings exist: the first click relabels it "Clear all N buildings? Click again" (warn style), the second loads an empty world with a random seed and opens the builder |
| Load demo host | load `DEMO` |
| New planet seed | §2.3 |
| — | |
| Export JSON | §11.3 |
| Import JSON… | §11.3 |

### 5.2 Builder panel (`#wb`, `wbPaint`, `index.html:2156-2177`)

- Position: left, 14 px from the edge and 54 px from the top, 300 px wide, max height 100vh − 262 px, scrolls. It hides the First-steps panel while open.
- Opening the builder shows the build grid (§2.9), widens the camera clamp to ±TER, and puts the hint line into builder mode.
- Header: "World builder · N placed", with a **Done** button.
- Section **Host**: one row each for Planner HQ, Sentinel watch and Mechanic shop.
- Section **Crew buildings · placed/total**: one row per crew zone.
- Row layout (`wbRow`):
  - a colour chip (with glow), the name, and a state tag;
  - a sub-line: footprint size and "the planner/sentinel/mechanic" for hosts, or repo and members/10 for crews;
  - buttons on the right.
- State tags:

| State | Tag | Style | Buttons |
|---|---|---|---|
| `locked` | locked | dim, row at 55 % opacity | none; sub-line "build the <previous> first" |
| `next` | next | amber border | **Place** (primary) |
| `avail` (other unplaced crews) | ready | cyan | **Place** |
| `placed` | placed | green | **Move**, **Demolish** (disabled with the reason when protected) |
| under construction | building NN % | amber tag + 150 px progress bar | **Cancel** (stop building and clear the site) |
| demolishing | demolishing | red | none |
| being placed or moved | moving | cyan border | **Cancel** |

- Clicking a placed row opens that building (`openBld`).
- Footer hint:
  - while placing: "Placing <name>: click to place · R turns it 90° · Esc cancels · right-drag pans, the wheel zooms";
  - otherwise: "Buildings snap to a 1 m grid and keep 1 m apart. Click a building to open it; Move picks it up again."

### 5.3 Build order (unlocks)

These rules MUST hold (`wbState`, `hostOk`):

1. The **Planner HQ** can always be placed.
2. The **Sentinel watch** unlocks when the Planner HQ is placed **and finished** (not under construction, not being demolished).
3. The **Mechanic shop** unlocks when the Sentinel watch is placed and finished.
4. **Crew buildings** unlock when the Mechanic shop is placed and finished. Any crew may then be placed in any order. The first unplaced crew is tagged "next", the rest "ready".

- Unlocks depend on the previous building being **finished**, not on its droid being trained (host training: `03-buildings.md`).
- Saves MUST respect the order: `wCheck` rejects a sentinel without a planner, a mechanic without a sentinel, and any crew without a mechanic.
- **Demolish protection** (`wbProt`): a host building cannot be demolished while a building that depends on it stands.
  - "the Sentinel watch depends on it: demolish that first" (planner);
  - "the Mechanic shop depends on it…" (sentinel);
  - "crew buildings stand: demolish them first" (mechanic).

### 5.4 Ghost placement (`wbStartPlace` / `wbUpdate` / `wbPlace`, `index.html:2178-2198`)

- **Place** starts placing:
  - the ghost appears at the camera target rounded to 1 m, rotation 0;
  - it is the building's exterior model with every mesh replaced by one translucent material (opacity .5, building colour, emissive .25, no depth write, no shadows);
  - plus a footprint fill (opacity .18) at y .05 and a **1 m clearance band** round the footprint (`bandGeo(fp, 0, WGAP)`), green `#5fce9b` at .16.
- The ghost follows the cursor's ground-plane hit, **snapped to 1 m** (`Math.round`).
- `R` turns it 90° (`Shift+R` turns the other way).
- **Validity** (re-checked on every move):
  - the rotated footprint MUST lie within ±TER, else "off the edge of the terrain";
  - the polygon distance to every placed footprint MUST be ≥ **1 m** (`WGAP`), else "overlaps <name>" or "too close to <name>: keep 1 m".
- **Invalid** turns the ghost, fill and band red (`#ff3b30`; band opacity .3).
- A **tag** (`#gtag`) floats 8 m above the ghost:
  - "**<name>** · click to place · R turn · Esc cancel";
  - or "✕ <reason>" in red.
- The minimap shows the ghost as a dashed outline, green or red (§9.3).
- While placing:
  - hover and picking are off (`hit` returns null);
  - building labels hide;
  - scatter clears round the ghost (§2.6);
  - left drag does not box-select; right drag still pans.
- **Click** (without dragging) places:
  - on an invalid spot it toasts "Can't place it here: <reason>";
  - on success it places the building, **starts construction** at 0 % (8 s; `03-buildings.md`), saves, selects the row, and toasts "Building the <name> · about 8 s".
- **Esc** or **Cancel** abandons placing.

### 5.5 Move

- **Move** picks a placed building up: it is unplaced and the ghost starts at its position and rotation.
- Placing again puts it at the new spot **without** re-running construction (toast "<name> moved").
- Cancel puts it back exactly where it was.
- Droids inside keep working in building-local coordinates. They move with it.

### 5.6 Demolish

- **Demolish** asks inline: the row swaps its buttons for "Demolish · discharge N?" (or "Demolish?" when nobody would be discharged) and **Keep**.
  - N = the crew's member count, or 1 for a staffed host building.
- Confirming:
  - discharges the members: crew members are set to held ("discharged · its building is coming down"); a host droid floats "discharged" and its building becomes empty;
  - closes the building if it was open;
  - plays the 4 s demolition (`03-buildings.md`);
  - removes the building, saves, and toasts.
  - A demolished crew waits, unhoused and stopped, until its building is placed again.
- A building under construction is removed with **Cancel** instead ("Stopped building <name> · the site is clear").

---

## 6. Hover and click on buildings

- Each building has an invisible extruded pick mesh (footprint × building height). Hover and click go through it while the building is closed.
- **Hover** (`bHover`, `bldTick`, `index.html:2064-2085`):
  - a ground glow band from .2 to 1.6 m round the footprint appears (additive), opacity .6 + .3·pulse, where pulse = .5 + .5·sin(4t);
  - its tint materials brighten to ×(1.6 + .4·pulse) and the shell gets a faint emissive (.1 + .06·pulse) in the building colour;
  - the cursor becomes a pointer.
  - A **selected or open** building keeps the band at opacity .45 and tints ×1.3.
- **Tooltip** (`#btip`): fixed position, 16 px right and 14 px below the cursor (clamped to the window), max 250 px wide. It shows:
  - the name in the building colour;
  - the status line: "CLOSED · needs triage · reviewer" (red `#ff8a7a`), "● operating" (green `#5fce9b`), or "open · nobody working" (`#9fb4cc`);
  - the detail line:
    - under construction: "under construction · NN % · N s";
    - "being demolished";
    - an empty host: "empty · open it to train its <droid>", or "training its <droid> · N s";
    - a crew: "<repo> · m/10 seats · w working · s silent";
    - a host: "<the droid> · <state>";
  - a hint: "click to open it" / "open" / "click to open · Move or Demolish in the builder".
- The tooltip MUST never be stale:
  - it hides as soon as the camera moves (`hoverTick`);
  - the hover is recomputed 0.15 s after the camera rests;
  - while the tooltip is shown its text is refreshed every 0.5 s;
  - it hides when the pointer leaves the canvas or moves over any HUD element.
- An **open building's shell stops the pointer**: only its own interior, or what stands in front of the shell, can be hovered or clicked (`hit`, `index.html:2269`).
- **Click** on a building calls `openBld(B)`:
  - under construction: toast "<name> is still being built · NN %";
  - being demolished: toast "<name> is being demolished";
  - otherwise: select its zone (crew), its host droid (sentinel/mechanic) or the planner, frame the building, and open it (§8).
- Selecting anything inside a building (its zone in the Rooms list, a droid, a host droid via the HUD) also opens that building.

---

## 7. Selection model

`SEL.kind` ∈ `none` | `zone` | `seat` | `droids` | `lead` (the planner) | `chair` (sentinel or mechanic) | `lot` (legacy, unused) (`select`, `index.html:2233`).

- `select(...)` sets `OPENB` to the selection's building (`selB()`), so the building opens.
- Selecting `none` clears `OPENB`, so the building closes.
- **Esc / back**: one member → its zone; several droids or a seat → its zone; anything else → none.
- Card button "World" (key Esc) = back to nothing.
- Selecting a single droid MAY focus the camera on it. Follow (`F`) keeps the camera on it.

---

## 8. The locked single-building view

An open building is shown **alone**. This keeps the frame cost bounded and the view uncluttered.

### 8.1 Entering and leaving

- `OPENB` is the building that should be open. `lockTick` (`index.html:1866`) compares the wanted building with the current `LOCK.B`.
  - The wanted building is `OPENB`, if placed, not under construction or demolition, and not while placing; else null.
- Every change runs this sequence on the **wall clock**, so it takes the same time at any frame rate:

```
 phase 1: fade OUT  0.0 → 0.2 s   #wfade opacity 0 → 1, text "Opening <name>…" (empty when leaving)
 cut:     lockApply(target)        at full black
 phase 2: fade IN   0.0 → 0.3 s   opacity 1 → 0; the timer starts on the first frame AFTER the cut
 then:    roof lift 0.5 s          B.k 0 → 1 (linear), only once phase 1 is over
```

- **`lockApply(B)`** (`index.html:1854`), entering:
  - every other building root is hidden; roads, lamps and the planet group are hidden;
  - the fog closes in to near = 1.7·span, far = 3.4·span (span = max(building span, 30 m));
  - the camera snaps to frame the building's box;
  - the camera before entering (target and dist) is saved.
- `lockApply(null)`, leaving:
  - everything is shown again and the fog is restored to 240 / 560;
  - the camera returns either to the **home view** (if `homeView` was requested) or to the **saved camera**.
- Switching from one building to another goes out, cuts and comes back in a single fade.
- **Triggers to leave**:
  - Esc back to nothing;
  - the home view;
  - selecting something in another building from the HUD (that building is entered instead);
  - a building click on the minimap;
  - demolishing it.
- A click on empty floor inside does **not** leave.
- **Opening state** `B.k` ∈ [0, 1] (the roof lift) moves at 1/0.5 s toward 1 for the locked open building, and toward 0 for all others.
  - The interior group is visible only while k > 0.
  - Labels of droids in a building with k ≤ .5 are hidden.
  - What the lift animation does to Roof, Upper and FacadeUpper is in `03-buildings.md`.
- While locked:
  - zoom is limited to max(30, 1.3·fitDist(building));
  - the target is clamped to the building box ± 2 m;
  - building labels are hidden;
  - the fixed interior light pool (`LPOOL`) is positioned on this building's lights, with intensity × min(1, 1.5·k).
- Other buildings' droids **keep their simulation**. Their meshes are hidden and their animation mixers do not step. Their accumulated time (capped at 30 s) is spent in one step when the building opens again (`mixDt`, `index.html:1602`).

### 8.2 `#wfade`

- A full-window layer, z-index 3, colour `#03060c`, `pointer-events: none`.
- It sits **under** the HUD (side panel 4, console 5, top bar 6), so the panels stay visible through the fade.
- The centred caption uses 12 px display type in the accent colour (`#5fd6ff`), letter-spacing .24 em, uppercase.
- Fade times MUST be measured with a real clock, not summed frame deltas. Headless and slow frames otherwise ate the fade.

---

## 9. Labels, minimap, tooltips

### 9.1 Picking priority

`hit(x, y)`. With `PLACE` active, nothing is picked. Otherwise, in order:

1. droids and host droids;
2. free seats (an unused crew seat);
3. anything else (a building, a zone).

Only objects that are visible up their whole parent chain are pickable. The open-shell rule is in §6.

### 9.2 Labels (`labels`, `bldLabels`; DOM layer `#labels`)

- **Building label** (class `lab room bl`), in the building colour:
  - Shown only when: the building is placed; k < .55; not placing; not locked; on screen with |x| < 1.1 NDC; and more than 78 px from the top (under the top bar).
  - Anchored at (x, h + 1.2 m, z).
  - Opacity min(1, (.55 − k)·6), so it fades as the roof lifts.
  - Content: the name, uppercase at 10.5 px, plus a small line:
    - "closed · needs …";
    - "m/10 · w working · s silent";
    - "planner · <state>";
    - "training · N s";
    - "empty";
    - or "under construction · NN %" with a 120 × 6 px progress bar;
    - or "demolishing".
  - **Operating** adds a pulsing green dot (`.opdot`).
  - **Closed** greys the label (`filter: saturate(.2) brightness(.85)`, colour `#8a929c`).
- **Droid name label**:
  - Shown when its building is open and any of these holds: the droid is selected, it is hovered, the camera dist < 40 m, or Alt is held.
  - Anchored above the head (a per-role height, +.55 m when on a bench).
  - Text: "<box id> · seat N · <state word>", with the crew slot colour on the left border.
  - State words: working, idle, asleep, silent, **paused** (for held).
- **Speech line** under the name, shown when near (or always for silent and busy droids):
  - "✉ answering you" while a message is in flight;
  - "held · #pos <reason>" (amber);
  - the current `doing` text while working;
  - "no signal" (red) when silent;
  - "paused".
- Host droids have the same name labels with fixed names (the planner "ADMIRAL LD-01", the sentinel "SN-100", the mechanic). They show on Alt as well.

### 9.3 Minimap (`#mini`, `drawMini`, `index.html:2856`)

- Lives in the console's left wing, labelled "map · <host name>". Redrawn every 0.25 s.
- Extent: the world box + 12 m (+ the ghost while placing), fitted and centred, north up.
- **Grid**: with the builder open, 10 m lines `rgba(200,184,154,.08)`.
- **Buildings** are drawn as their real rotated footprints.
  - Fill: the building colour at alpha `22` hex (`33` when hovered, `44` when selected or open).
  - Stroke: amber `#f7bd4e` 2 px when selected or open, else the colour.
  - **Closed** buildings use grey `#6b7380`.
  - Crew buildings show their zone id at 9 px bold if it fits, else a **badge**: a 6.5 px disc with the first letter.
  - Host buildings always show a badge: P, S or M.
  - **Operating** adds a pulsing green dot at the top-right corner of the box. Radius 2.6 + 1.6·pz, where pz = .5 + .5·sin(t/260 ms); fill `rgba(125,255,184,.6–1.0)`; dark stroke.
- **Droids**: 3 px squares in their state colour (white and 4 px when selected), only for placed buildings.
  - State colours: working `#f7bd4e`, idle `#5fce9b`, asleep `#7f97b0`, silent `#ff5147`, held `#8aa0b8`.
- **Host droids**: 2.4 px discs in their colour, when staffed.
- **Alert pings**: expanding red rings (4 → 18 px, 1 s period, 5 s life).
- **View footprint**: the ground quad seen by the main camera, from the screen corners (top y = 42 px, bottom y = innerHeight − 190 px), as a thin light outline.
- **Ghost**: a dashed outline, green or red.
- With nothing placed: the text "empty terrain".
- **Input**:
  - pointer-down on a building opens it (not while placing);
  - otherwise press or drag pans the camera target to that point.
- Under the minimap are three buttons:
  - **idle N** (`.`) and **silent N** (`,`): cycle through those droids;
  - **alert** (Space).

### 9.4 Builder tooltip text

Hover titles on the canvas, for non-building picks:

- empty seat: "Empty seat: click to train a member into it";
- zone: "<id>: click to see its crew";
- host droids: "planner · ADMIRAL LD-01 · click to open it" and so on.

---

## 10. HUD panels, First steps, toasts

### 10.1 Screen layout (desktop)

```
+------------------------------------------------------------------------------------------+
| FLEET FLOOR  crumb › …   [concept · placeholder data]  [World ▾]   cpu mem seats pool  ? |  top bar 42 px (z 6)
+---------------+                    toasts (top 54, centred)               +-------------+
| First steps   |                                                           | side panel  |
|  or           |                                                           | 300 px      |
| World builder |                 3D world canvas (#world)                  | Needs you   |
| 240-300 px    |                                                           | Rooms 1-n   |
| (left 14,     |                                                           | Activity    |
|  top 54)      |              hint pill (bottom 196, centred)              | (top 54)    |
+---------------+-----------------------------------------------------------+-------------+
| [ map wing: minimap | idle silent alert ] [ centre: selection info + portrait ] [ commands card ] |  console 190 px (z 5)
+------------------------------------------------------------------------------------------+
```

- **Top bar** (`.top`, 42 px):
  - the brand "Fleet Floor";
  - a breadcrumb (`#crumb`): "<host> › <room> <repo> › seat N", "<host> › <room> › <member>", "<host> › host › sentinel SN-100 · diagnoses", "<host> › planner fleet command", or "<host> · N rooms · M members";
  - the tag "concept · placeholder data";
  - World ▾;
  - host resources (`#res`): cpu, memory GiB, seats, pool GiB as used/total, shown red when low;
  - a `?` help button.
- **Side panel** (`#side`, right, 300 px, top 54, max height 100vh − 262 px). Its content follows the selection:
  - **none**: Needs you (approvals; crew-integration docs), **Rooms** (one row per zone: colour square, id, repo, m/10 seats, silent count, and its number key; clicking selects the zone), **Activity** (the feed across every room);
  - **zone**: that room's queue, board and Activity;
  - **member**: tabs Overview / Message;
  - **planner, sentinel, mechanic**: their own panels;
  - **an empty host building**: "no <droid> yet · press T to train one", or the training countdown.
- **Console** (bottom, 190 px, three framed screens):
  - **left wing**: the minimap and the idle/silent/alert buttons;
  - **centre**: the selection info ("selection" / name, `#info`). The selected member's info includes the **portrait** (§12) at the left in a 112 px gradient frame;
  - **right wing**: "commands", the **command card** (`#card`), a grid of key-lettered buttons.
- **Hint pill** (`#hint`): centred, 196 px from the bottom, max width 100vw − 680 px with an ellipsis. It shows context keys, for example:
  - "<member> · M message · F follow · Esc back to <room>";
  - "<room> · click a member below to open it · B V T train into a free seat";
  - in the builder, the placement hint.
- **Floating windows** (Host, Scheduler, Policy, Plans, …) are draggable. Several can be open at once, and Esc closes the top one. Their content is in the crew-integration docs.
- **Help overlay** (`#help`, `index.html:496`): sections Mouse, Keys, and "What a droid is doing" (the legend of working, idle, asleep, paused, silent). Esc or `?` closes it.

### 10.2 Colours and type

| Token | Value |
|---|---|
| `--bg` | `#03060c` |
| `--ink` | `#dbe6f2` |
| `--soft` | `#b5c5d8` |
| `--muted` | `#6f8299` |
| `--dim` | `#46566a` |
| `--edge` | `#2a4862` |
| `--line` | `#17293a` |
| `--acc` / `--cyan` | `#5fd6ff` |
| `--ok` | `#5fce9b` |
| `--amber` | `#f7bd4e` |
| `--warn` | `#f0a23b` |
| `--bad` | `#ff5147` |
| `--violet` | `#c98bff` |
| `--metal` | `#33506e` |

- Fonts: a display face (uppercase, letter-spaced), a body face, and IBM Plex Mono for numbers and ids. An implementation SHOULD reuse the crew app's tokens where they exist.
- Building colours:
  - Planner HQ `#ffb050`;
  - Sentinel watch `#ff3030`; the start-screen text uses `#ff5a4a` (see Known flaws);
  - Mechanic shop `#3cff64`;
  - crew buildings take their zone colour.

### 10.3 Toasts

- `toast(msg, kind)` (`index.html:2599`) adds a line to `#toasts`: fixed, top 54 px, centred, stacked with 6 px gaps, z 7, not clickable.
- Each toast lives **4.1 s** with a 4 s fade animation.
- Kinds:
  - `ok`: green text, border `#1f5c43`;
  - `warn`: amber, border `#6a4818`;
  - `bad`: `#ffb3ad`, border `#5a2230`;
  - none: ink.
- Toasts are for outcomes and refusals:
  - placed, moved, finished, demolished;
  - "can't place it here: …";
  - loaded world, export or import results, seed rolled;
  - disabled card buttons (their reason);
  - First-steps completions ("✓ …", not on the phone).
- Messages SHOULD name the thing and the next step, for example "The Planner HQ is finished · open it and train its planner · next: the Sentinel watch".

### 10.4 First steps (`#steps`, `STEPS`, `index.html:2260`)

- A left panel (240 px, top 54) with a checklist and a counter "n / 6". Steps, in order:
  1. `room`: Click a building to open it and see its crew.
  2. `member`: Open a member from the room's list, or click a droid.
  3. `message`: Send it a message (M).
  4. `alert`: Jump to the alert (Space) and restart the silent member (R).
  5. `train`: Train a member into an empty seat (B V T).
  6. `found`: Place a crew building (World › Builder).
- Each completion ticks the step (green check), toasts it, and moves the "next" highlight (amber ring).
- The panel **folds** to its header once the start screen closes, or at boot when no start screen is shown (`stepsFold`); the ▾/▸ button reopens it.
- It is hidden while the builder is open.
- The panel also carries a developer button, "Load a droid model (.glb)". It MAY be dropped.
- Step completion is not persisted in the prototype. It SHOULD be persisted per user (see Open questions).

---

## 11. Startup loader, cache, persistence

### 11.1 Loader and cache (`index.html:537-560`, `loaderTick` `:1874`)

- **Manifest**: generated at build time (`patch24.py`). It lists every model wrapper JSON and every texture those models reference.
  - Each entry is `[path, bytes]`, and a version `ver` = the first 10 hex characters of the SHA-1 of the list.
  - The prototype has **57 files, 4,233,339 bytes**:
    - the six droid models (by role) and the workbench, each with base-colour, metal-roughness and emissive WebP textures;
    - the v6 crew room interior and exterior;
    - the three host buildings' interiors and exteriors.
  - Models are glTF JSON wrappers `{gltf, bin64}` with meshopt compression, quantisation and WebP textures (rooms/droids docs).
- **Ordering**: the loader MUST be installed **before** any other fetch.
  - All manifest files are fetched **in parallel** at once.
  - The page's own later `fetch()` calls for those URLs are served from memory: the prototype wraps `window.fetch`.
  - An implementation MAY instead hand the loaded buffers straight to its glTF loader.
- **Cache Storage**: cache name `fleetworld-<ver>`.
  - Each file is matched in the cache first. On a miss it is fetched and `put` into the cache.
  - Caches with other `fleetworld-*` names are deleted at startup.
  - All cache use MUST be feature-detected and MUST NOT block or fail the load. Any error falls back to the network.
  - The loader reports "from cache" per file and counts the hits.
- **Progress bar** (`#wload`, z 60, full-window radial background `#0b1522` → `#03060c`):
  - Title "Fleet World", an 8 px bar, a line with "Loading <file>[ · from cache]" on the left and "x.x / 4.0 MB · N from cache" on the right.
  - Bar mapping:
    - 0–90 % = bytes received / total, read from the response streams;
    - 92 % when every fetch has finished;
    - while glTF parsing is pending (`GLBP` > 0): "Preparing models…";
    - then "Warming up the GPU…";
    - 100 % when the warm-up is done.
- **GPU warm-up** (`bPrecompile`, `index.html:1605`; details in `07-performance.md`):
  - every interior is made visible and unculled;
  - `renderer.compile(scene, cam)` runs, then one frame is rendered into a 64² sRGB render target, which uploads textures, shadow programs and bone data;
  - the fade (transparent) variants of the upper-shell materials are compiled;
  - the portrait renderer compiles its own set;
  - then everything is restored.
  - The portrait backdrops for every zone and host colour are also generated here.
- **Then**:
  - 120 ms later the loader fades out (opacity .35 s) and reveals either the start screen or the restored world;
  - `snapWarm()` renders the member-card thumbnails (3 roles × 5 states) one per idle callback (`requestIdleCallback`, 300 ms timeout).
  - Extra precompiles run at 6 s and 16 s after boot, and 1.2 s after any world change.
- Test hook: `window.__LOADT = {ms, fetch, bytes, hits, files}`.
  - In headless software GL, cold loads measured 6.5–12.6 s in total (fetch 1.6–2.3 s); cache hits 0.7–7.5 s (fetch 0.33–0.49 s).
  - These numbers are dominated by software-GL compile time. See `07-performance.md` for the meaningful ones.

### 11.2 Persistence

- **What is saved**: the world JSON (`wData`, `index.html:2115`). Schema and migrations are in `06-data-model.md`. In brief:
  - `version: 1`;
  - `buildings` in build order (planner, sentinel, mechanic, crews), each `{type, zone?, x, z, rot (degrees), build? (0–1 while constructing)}`;
  - `seed`, `biome`;
  - `staff: {planner, sentinel, mechanic}`: 1 when staffed, 0 when empty, a 0.001–0.999 training fraction.
  - Buildings being demolished are omitted.
- **When**:
  - `wSave()` runs on every world change: place, move, demolish, construction finished, seed, load, training start/cancel/finish;
  - every **2 s** during construction and during host training, so a reload resumes them.
- **Local**: `localStorage["fleetworld.v1"]`, plus an in-memory copy for when storage throws.
- **Platform** (`wPlatform`, `index.html:2120`): when the page runs inside the artifact viewer (`window.claude.use` exists), it uses the `db` and `user` capabilities.
  - The per-user doc is `data/users/<user id>/world`, holding `{json, at}`.
  - Writes are debounced **1.5 s** and skipped when unchanged.
  - On start, if the platform copy differs from what loaded locally, is valid, and no `?world=` override is present, it is loaded quietly and the start screen is closed.
  - If the platform has nothing, the local world is written up.
  - Outside the viewer everything degrades to localStorage only.
  - In crew, the equivalent MUST be the crew server's per-host world record (`<data dir>/world/world.json`, doc 09 §6). The world belongs to the **host**, not the browser. The artifact platform path (`wPlatform`) MUST NOT be ported. `localStorage` is used only by the in-app demo host.
- **Validation** (`wCheck`, `index.html:2131`). A world MUST be validated before loading:
  - a `buildings` array;
  - known types;
  - finite positions within ±TER;
  - crew zones that exist;
  - no duplicate building per type or zone;
  - footprints ≥ 1 m apart (`WGAP`);
  - the build order.
  - A failure toasts "That world can't load: <reason>" (bad) and changes nothing.
- **Load** (`wLoad`, `index.html:2140`):
  1. cancel placing and unplace everything;
  2. place the buildings in build order;
  3. set the planet (stored seed, the demo seed, or a derived seed);
  4. clear stale construction, and resume construction for entries with `build` < 1;
  5. load the staff;
  6. select nothing and snap to the home view;
  7. save; toast "World loaded · N buildings" or "An empty terrain: open the builder to place the Planner HQ".
  - Loaded buildings appear **built at once**, except saves made mid-construction.

### 11.3 Export and import

- **Export JSON**: pretty-printed (2-space) world JSON named `fleet-world.json`.
  - Inside the viewer it goes through the `downloads` capability ("World exported", or "Export cancelled").
  - Otherwise it uses a Blob link download.
- **Import JSON…**: a hidden file input (`#wimport`). It parses the file ("That file is not JSON" on failure), then `wLoad`s it, closing the start screen on success.

---

## 12. The selected-droid video-call portrait

The selected droid's miniature in the console reads as a **live video call**: only that droid, face-on, at eye level, playing its live clip. Code: `pView` (`index.html:1241`), `PFR`, `pSubject`, `pLights`, `pBackdrop`, `pOverlay` (`index.html:1884-1913`).

### 12.1 Rendering

- A **second renderer** (`PR`, `index.html:2924`): its own canvas, antialias, alpha, pixel ratio ≤ 2, sRGB output, transparent clear. It is sized to the `#portrait` element (inside the 112 px `.pframe`) and draws every frame after the main view.
- It renders the **same scene** with `portraitCam` restricted to **layer 1**.
  - `pSubject(root)` enables layer 1 on the selected droid's meshes only. It excludes sprites, additive or transparent basic materials, and glow shells (the hover glow, floor rings, labels).
  - It disables layer 1 on the previous subject.
  - Nothing else (room, bench, other droids) is drawn.
  - This replaced an earlier clipping-plane approach. The `PCLIP` remnants in the prototype are vestigial.
- **Lights** on layer 1 only, positioned from the camera C and the look point L every frame:
  - **key** `#fff4e6` 2.4·g, to the side and 1.6 m up;
  - **fill** `#a9c8ff` 0.9·g, from the other side;
  - **rim** white lerped 35 % toward the droid's colour, 1.6·√g, from behind and 1.4 m up;
  - **hemisphere** `#dfe9ff` / `#1a1f28` at 0.75·g.
  - Per-role gain g (`PLG`): triage 1.9 (a dark-skinned model needed more key, fill and sky), reviewer 1.1, others 1.
- **Backdrop** (`pBackdrop`): the CSS background of `#portrait`, not 3D. It is an 80 × 100 canvas per colour, cached as a data URL:
  - base `#0a111c`;
  - a radial glow of the droid colour (alpha .42 → .12 → 0);
  - nine soft "bokeh" discs, drawn as radial gradients and seeded by the colour; every third disc is warm white (`rgb(255,236,200)`);
  - a bottom vignette.
  - It MUST NOT use a canvas `filter: blur()`. In software GL that cost about 11 s (`07-performance.md`).
- The droid colour is its crew zone colour, or the host droid's colour (planner `#ffb050`, …), or `#5fd6ff` by default.

### 12.2 Framing per role

The camera is in front of the droid along its facing, with near plane .05.

- **Humanoids** (every role except builder and sentinel, when a `Head` bone exists; mixamo prefixes are stripped):
  - hu = the hips-to-head bone distance, clamped to [.25, 1.2].
  - The look point is the Head bone + .14·hu up.
  - The camera is at distance 2.1·hu in front, .12·hu above the look point, FOV 28°.
  - **Triage**: the camera is .22·hu **below** the look point and .3·hu to the side, and the look point is lowered .12·hu. Its working clip bows the head and its hair falls over the face, so the camera looks up into the face.
- **Non-humanoids and fallbacks** (`PFR`):

| Role | Look height | Forward offset fw | Distance d | Camera rise cy | FOV |
|---|---|---|---|---|---|
| builder (spider) | .62 × body height | .30 | 2.5 | .55 | 30 |
| reviewer / triage (fallback) | .84 × h | 0 | 1.55 | .06 | 28 |
| planner (from the chair top) | top − .32 | .05 | 1.6 | .04 | 28 |
| mechanic (from the chair top) | top − .38 | .05 | 1.8 | .05 | 28 |
| sentinel (hovering, from its top node) | top − .10 | 0 | 2.6 | .25 | 30 |

- **Webcam sway**: a lateral ±1.8 cm at 1.1 rad/s and a vertical ±1.2 cm at .83 rad/s, with a per-droid phase. Asleep: amplitude ×.4 and speed ×.45. Silent: none.
- The camera MUST always see the face. Furniture is never drawn, because only layer 1 is rendered.

### 12.3 Overlays (`#pcall`)

Text is 8.5 px monospace; nothing on it is clickable.

| Element | Position | Content |
|---|---|---|
| `.pl` | top-left 6/5 px | pulsing red dot (`#ff4a3d`, 1.4 s), "LIVE", the call timer mm:ss since this droid was selected |
| `.sig` | top-right 6/6 px | four signal bars, 3/5/7/9 px tall: working and idle 4, held 3, asleep 2, silent 0 lit |
| `.pst` | top-right, 19 px from the top (under the bars) | state pill in the state colour: working, idle, asleep, **paused**, silent |
| `.pnm` | bottom-left 5 px, full width − 10 px, ellipsis | name chip: "<box id> · <role>" for crew members (the box id is a placeholder demo name, not a model selector); "planner · ADMIRAL LD-01 · host planner" style for host droids |
| `.pzz` | centre | "asleep" when asleep |
| `.plost` | centre | "SIGNAL LOST" in `#ff8a7a` with a red glow when silent |

- The overlays MUST NOT collide at the smallest card size. That is why the state pill moved from the bottom-right to the top-right, and the name chip owns the bottom line.
- The CRT scanline overlay of the older miniature is removed (`#portrait::after { display: none }`).

### 12.4 States

| State | Picture | Overlay |
|---|---|---|
| working / idle | live clip, full sway | 4 bars, LIVE timer |
| held (paused) | live (frozen pose by the sim) | 3 bars, "paused" pill |
| asleep | live, slow sway; canvas `brightness(.5) saturate(.6)` | 2 bars, "asleep" |
| silent | keeps rendering until the droid has been **visible on screen for 1.2 s** (its building open and the death clip at its end pose), then **freezes** that frame (no further renders); canvas `grayscale(1) brightness(.55) contrast(.9)`; the camera rises to 1.1·hu above the head and looks down at the body on the floor; hu is the last value from before death | 0 bars, SIGNAL LOST |

- A droid that is **already dead when selected** MUST still show its death pose. The freeze timer only counts while the droid is visible (`pVis`), so it never freezes a blank or mid-fall frame.
- The portrait follows `one()`, the single selected member, or the selected host droid (`chairPD()`). With nothing selected, it is not drawn.

---

## 13. Phone layout

- Below a 700 px viewport width (`PHONE`, `index.html:619`) the prototype runs a separate phone app. The world is not rendered and the frame loop skips everything after the simulation.
- The phone app is outside this document. An implementation MAY treat Fleet World as desktop-only and show the crew app's normal mobile views on phones.

---

## 14. Test hooks (prototype)

The prototype exposes hooks for headless screenshots. An implementation MAY keep equivalents behind a developer flag. They MUST NOT ship enabled.

- `window.__WB()` returns helpers:
  - `scr`, `w2s`, `k`, `selD`, `st`, `close`, `boxes`;
  - `stForce`, `look`, `sfxdbg`, `stOf`, `discharge`;
  - `planet`, `pspots`, `pvis`, `pclr`, `plate`, `geodump`;
  - `pre`, `rt`, `open`, and others.
- `window.__CAMO = [x, y, z, tx, ty, tz]` overrides the camera.
- `window.__FCLK` drives the fade clock; `window.__HOLD` pauses construction and demolition.
- `window.__LOADT` holds the loader timings.
- `window.__FZ(i)` focuses zone i; `window.__CAMX()` returns the camera state.

---

## Known flaws

1. **Fixed camera yaw.** The view cannot be rotated. Buildings turned away from the camera show their back. The product owner has not asked for rotation, but placing buildings at 180° makes their doors invisible.
2. **Hard-coded panel sizes.** `fitDist` (680 px, 260 px), the minimap view quad (42 px, 190 px) and the hint width (680 px) assume the desktop panel sizes. They break if the panels change.
3. **The plaza clear zone is the whole world box.** With buildings far apart, the clear zone (world box + 2 m) empties a large rectangle, including areas that are not plaza. A convex hull, or the union of the road bands, would be better.
4. **Scatter is never re-placed.** Instances hidden under a building stay hidden; the scatter is not re-distributed. Over a world with many buildings in the near ring, the near ring can look bare.
5. **Flat terrain.** There is no relief or height field. The landmarks are the only vertical interest.
6. **Lamp cap.** At most 96 lamp posts, with no warning past that. Lamps are emissive only, so at night the roads have no pooled light.
7. **Demo staffing.** The demo `box` crew lacks a triage and shows closed. This is intended as an example, but it can read as a bug.
8. **Persistence race.** The local world appears first, then the platform copy may replace it a moment later without a fade.
9. **First steps is not persisted** and resets every visit.
10. **No undo** for demolish or "New empty terrain", beyond the inline two-click confirmations.
11. **The "lot" selection and the "Found a room" panel** are legacy code from before free placement. The legacy `RX`/`RZ` and `ROOM` constants still size the initial sun frustum.
12. **Colour mismatch.** The start-screen text colour for the Sentinel watch (`#ff5a4a`) differs from the building colour (`#ff3030`).
13. **Export filename** is always `fleet-world.json`; it does not include the host name.
14. **Test hooks** are always on in the prototype.
15. **Headless loader timings** are dominated by software-GL compile times and are not representative of real GPUs.

## Open questions

Questions 2, 3, 5 and 8 were decided by the product owner on 2026-12-05 (doc 09 §11). The answers are noted inline.

1. **Biome selection.** Who picks the biome, and when? The current plan is an admin at host bootstrap, later. Is the seed per host or per world, if a host could ever have several worlds?
2. **World ownership.** In crew, is the world one per host (shared by everyone who views that host) or per user? The prototype stores it per user. The product intent suggests per host, with only admins able to edit. **Decided 2026-12-05:** one world per host, and every operator login may edit it, with every change journalled (doc 09 §6, Q13).
3. **Edit permissions.** Should non-admin viewers see World ▾ → builder, New empty terrain and Import at all? **Decided 2026-12-05:** every operator login is an editor (Q13). There is no separate viewer role.
4. **Camera rotation.** Should rotation in quarter turns (Q/E) be added, so that rotated buildings can be seen from their door side?
5. **Demo in production.** Should "Load demo host" exist against a live fleet at all, or only in a sandbox or onboarding mode? Loading it would replace the real layout. **Decided 2026-12-05:** it stays in the app, and against a live host it opens a sandbox that never writes to crew or to the host's world (doc 09 §9, Q12). There is no standalone demo build.
6. **First steps.** Persist the step completion per user, and retire the panel after completion?
7. **Deep links.** Which deep links (`#room-N`, `#sentinel`) should become stable crew URLs?
8. **Phone.** A simplified world map on phones, or none? **Decided 2026-12-05:** none. Phones get the floor's own simple phone app (#932; doc 09 §7.4, Q2).
