# 07: Performance

## Scope

This document covers how Fleet World stays smooth:

- the budgets an implementation must meet;
- the techniques that make the prototype hitch-free: no shader recompiles after start-up, a fixed light pool, instancing, the locked single-building view, preloading and GPU warm-up, idle-time thumbnail rendering, throttled UI work;
- every number that was measured, with where and how;
- the pitfalls met while building the prototype and how each was solved;
- the navigation stress test (`stress.cjs`): its metrics and pass thresholds.

The behaviour these techniques serve is specified in [02-world.md](02-world.md) (camera, locked view, loader, portrait) and [03-buildings.md](03-buildings.md) (open, construct, demolish, status animations). The data they act on is in [06-data-model.md](06-data-model.md). Line references point into `reference/fleet/index.html` unless another file is named.

The product owner's rule, from [01-overview.md](01-overview.md): **interactions MUST NOT stall the frame.** Everything below serves that.

---

## 1. Where the numbers come from

Every number in this document was measured in a **headless Chromium with SwiftShader** (software WebGL, `--use-angle=swiftshader --enable-unsafe-swiftshader`). The box was a network-isolated VM with no GPU, the viewport 1600 × 1000, and the device pixel ratio 1. The prototype uses three r146.

- Software rendering runs the whole page at about **1–2 frames per second** (400–900 ms per frame). Per-frame times are therefore only useful **relative to each other** (before vs after a change, one view vs another). They say nothing about the frame rate on a real GPU.
- Render-only timings (`__WB().rt()`, section 7.2) call `gl.finish()` around a single `renderer.render`. They are the closest thing to a GPU cost available here.
- **No real-GPU numbers exist.** The implementation MUST measure on real hardware before claiming any budget in section 2 is met (open question Q1).
- Measurements taken while another headless run shared the CPU were contaminated and thrown away (pitfall P9). Repeat runs MUST be run one at a time.

---

## 2. Budgets

These budgets are requirements for the implementation. They were derived from the prototype's measurements and the product owner's "no hitches" rule. Where a number is a target rather than a measurement, it says so.

| # | Budget | Level | Basis |
|---|---|---|---|
| B1 | **No new shader programs after the loader closes.** `renderer.info.programs.length` MUST stay constant through opening and closing every building, selecting any droid, every status change, construction, demolition, placement ghosts, and a new planet seed. | MUST | The prototype reaches about 77–78 programs after warm-up and holds there (section 3). |
| B2 | **No frame longer than 100 ms** on the reference GPU during open, close, select, status change, place, construct or demolish. | MUST (target) | A 100 ms frame reads as a hitch. The prototype went from 9.9–13 s to 0.78 s worst frame on software GL (section 3.3). |
| B3 | **60 fps** in the home view and in any locked building on a mid-range laptop GPU at device pixel ratio ≤ 2. | SHOULD (target) | Not measured; see Q1. |
| B4 | **Draw calls**: home view (7 buildings, planet) ≤ 400; locked crew building ≤ 350. | SHOULD | Measured 345–353 and 325 (section 3.1). |
| B5 | **Triangles**: home view ≤ 100 k; locked crew building ≤ 250 k. | SHOULD | Measured 84.5 k and 214 k. |
| B6 | **Planet cost**: ≤ 10 draw calls and ≤ 20 k triangles on top of the world without it. | MUST | Measured +7 to +8 calls, +17 k triangles. |
| B7 | **Startup**: everything needed for any interaction downloaded and warmed before the start screen. Total load ≤ 3 s warm (cached) and ≤ 8 s cold on a normal connection and GPU. | SHOULD (target) | Measured 4.6 s warm / 6.5 s cold *on software GL*, dominated by the warm-up (section 3.4). |
| B8 | **Asset payload** ≤ 5 MB. | SHOULD | Currently 57 files, 4.04 MiB (4.23 MB). |
| B9 | **Status transitions** change only uniforms and material values (colour, intensity, opacity, scale, visibility). No material swaps, no `needsUpdate`, no new programs. | MUST | patch27. |
| B10 | **Navigation stress** (section 6): 0 steps in another droid's bay, stalls at or below the v5 baseline (about 7 per 210 s simulated), worst gap ratio ≥ 1.00. | MUST | The pass bar used for every room change. |

---

## 3. Measured numbers

### 3.1 Render cost per view (software GL, `rt` hook)

From the planet round (patch28). The `rt` hook returns `[ms with the shadow map, ms without the shadow-map update, draw calls, triangles, programs, pixel ratio, shadow type]`; three samples per row.

| View | ms (shadows) | ms (no shadow update) | Draw calls | Triangles | Programs |
|---|---|---|---|---|---|
| Home view, demo world, planet | 7–11 | 3–7 | 352–353 | 84,527–84,529 | 77–78 |
| Home view, demo world, planet hidden | 4–9 | 4–7 | 345–346 | 67,284–67,286 | 77–78 |
| Locked crew building | 10–13 | 7–11 | 325 | 214,156 | 77–78 |

An earlier sample of the same build (before the scatter was retuned) gave 338–339 calls and 83,190 triangles with the planet, and 330–331 calls and 67,116 triangles without. Pixel ratio was 1 and the shadow type `PCFSoftShadowMap` (2) throughout.

Earlier render-only figures from the patch24 report: the world view took 3–5 ms and the crew interior 4–10 ms. With the planet the world went to 5–8 ms (from 4–6 ms).

The planet itself (`__WB().planet(seed)` hook) for three seeds:

| Seed | Instances | Planet draw calls |
|---|---|---|
| 4106040100 (the demo seed) | 489 | 9 |
| 1234567 | 537 | 9 |
| 987654321 | 490 | 9 |

That is 7 instanced meshes (rock, crystal, stalk, bulb, frond, puff, moss) plus the landmarks. Around the demo buildings, 39–65 instances are hidden by clear zones, depending on the seed.

### 3.2 Frame times by interaction (software GL, `perf2.cjs`)

Each segment records `requestAnimationFrame` deltas for a few seconds after the action. Frames are few because software GL is slow; look at max and p95, not the average. The source files are `perf_final.txt` (after patch24) and `perf_28.txt` (after patch28), both in the prototype's test folder.

| Segment | perf_final: frames / avg / p95 / max (ms) | perf_28: frames / avg / p95 / max (ms) |
|---|---|---|
| world idle (4 s) | 6 / 411 / 1950 / 1950 | 15 / 253 / 2017 / 2017 |
| world zoom in (10 wheel steps) | 33 / 588 / 1467 / 1517 | 54 / 386 / 1567 / 2150 |
| world zoom out | 34 / 861 / 1783 / 1883 | 32 / 765 / 1533 / 1567 |
| open crew | 4 / 587 / 783 / 783 | 4 / 646 / 1233 / 1233 |
| inside crew | 3 / 661 / 700 / 700 | 5 / 500 / 683 / 683 |
| close crew | 3 / 783 / 1167 / 1167 | 3 / 678 / 933 / 933 |
| open planner | 4 / 596 / 1200 / 1200 | 1 / 1467 / 1467 / 1467 |
| inside planner | 1 / 1667 / 1667 / 1667 | 3 / 739 / 967 / 967 |
| close planner | 1 / 2333 / 2333 / 2333 | 7 / 243 / 1450 / 1450 |
| open sentinel | 3 / 778 / 800 / 800 | 3 / 472 / 633 / 633 |
| inside sentinel | 3 / 883 / 1133 / 1133 | 2 / 892 / 1150 / 1150 |
| close sentinel | 1 / 1267 / 1267 / 1267 | 2 / 1167 / 1300 / 1300 |
| open mechanic | 6 / 378 / 1133 / 1133 | 8 / 333 / 617 / 617 |
| inside mechanic | 3 / 528 / 683 / 683 | 2 / 1192 / 1733 / 1733 |
| close mechanic | 4 / 575 / 967 / 967 | 7 / 367 / 667 / 667 |

Reading: opening any building costs no more than an ordinary frame. The occasional 2 s frame at world idle is a software-GL outlier (shadow map re-render plus a background precompile pass, section 4.1); it appears in both runs.

### 3.3 The open-building stall, before and after (software GL)

| Build | Worst frame when opening the crew building | Other buildings |
|---|---|---|
| patch22–23 (precompile via `renderer.compile` only) | **9.9–13 s** | — |
| patch24 | **0.78 s** | planner, sentinel, mechanic: 0.8–1.2 s |

There were two causes (pitfalls P1 and P2): a canvas blur filter in the portrait backdrop, and member-card thumbnails rendered on first open.

### 3.4 Load times (software GL, `window.__LOADT`)

The asset manifest is 57 files, 4.23 MB (4.04 MiB).

| Run | Total | Fetch | Cache hits |
|---|---|---|---|
| Cold, with the stress test running at the same time | 2.0 s | 1.6 s | 0 |
| Warm, with the stress test running | 0.73 s | 0.34 s | 57 |
| Cold, no stress test, full warm-up | 6.5 s | 1.7 s | 0 |
| Warm, no stress test, full warm-up | 4.6 s | 0.33 s | 57 |

The gap between fetch and total is glTF parsing plus the GPU warm-up on software GL. The first two rows were shorter because the warm-up was cut short under load. They are not comparable with the last two.

### 3.5 Cost of the stage-27 status visuals and the stage-28 planet

- **Status visuals** (shutters, plates, steam, sparks, dish, window flicker): no new programs after the exterior loads. Frame times stayed in the same headless range in every building (`perf_28.txt`).
- **Planet**: +7 to +8 draw calls and +17 k triangles in the world view; 0 in the locked view (the whole planet group is hidden); render time 5–8 ms vs 4–6 ms before.

---

## 4. Techniques that matter

### 4.1 No shader recompiles after start-up

A new WebGL program costs tens to hundreds of milliseconds on a real GPU and seconds on software GL. Every hitch the prototype had was, at root, a program compile or a big synchronous upload at the wrong moment. Rules:

1. **Compile everything before the start screen** (`bPrecompile`, `index.html:1605`). For every placed building:
   - make the interior visible and turn off frustum culling on every interior mesh;
   - call `renderer.compile(scene, cam)`;
   - then **render one real frame into a 64 × 64 sRGB render target** (`PRE.rt`). This creates what `compile` alone misses: shadow-depth programs, skinning variants with the actual bone counts, and texture uploads;
   - switch every fade material (all exterior parts except `Base` and `FacadeLower`) to `transparent = true, depthWrite = false`, compile again, and switch back;
   - compile the portrait renderer's set (`PR.compile(scene, portraitCam)`) with its lights in place;
   - restore visibility and culling. `PRE.ms` and `PRE.progs` record the cost and the programs added.

   It runs after the loader (`loaderTick`), again 6 s and 16 s after boot, and 1.2 s after every world change (`prePlan`, called from `wDeco`). The implementation MUST warm every material variant it can show, and SHOULD re-warm only when the set of loaded models changes, not on every world edit.

2. **Never toggle `transparent` per frame.** The roof-lift fade (`bldFade`, `index.html:1674`) sets `transparent`/`depthWrite` only when the opacity crosses 0.999, so the switch happens once at the start and once at the end of the 0.5 s animation. In the prototype both variants are precompiled (rule 1). The implementation SHOULD go further: keep separate opaque and fade material instances per part and swap the mesh's material at the animation ends, or keep the fade materials permanently transparent with `depthWrite` handled per pass. Either way, no program change while animating.

3. **Shader patches compile once.** Every `onBeforeCompile` patch sets a constant `customProgramCacheKey`:
   - `"bldwin"`: the window flicker, `bldWinPatch`, `index.html:1732–1737`;
   - `"glow" + grow`: the droid hover shell, `index.html:852`;
   - `"sway" + amp`: planet flora, `index.html:1956`.
   Each animates through shared uniforms (`uST`, the time). A patch MUST NOT vary its source by per-instance data, or every instance gets its own program.

4. **Status is values, not materials** (B9). `bldStatus` lerps colours, emissive intensities, window colour, shutter `scale.y` and visibility. Materials are cloned per building once, in `extAttach` and `bldStatusMats`. It runs only when an eased value changed or the building is operating (`stTick`, `index.html:1923`).

5. **Fixed light count** (section 4.2). In three.js the number of lights of each kind is part of every lit program's key. Adding or removing a point light recompiles every `MeshStandardMaterial` in view.

6. **Colour space set once.** Textures made at run time (dust, plate, macro ground map, backdrops) get their colour space when created (`bldSRGB`). Flipping a texture's encoding later recompiles every material using it.

### 4.2 The fixed light pool

Interior models come with point lights (desk lamps, consoles). The prototype harvests them (`lightHarvest`, `index.html:1859`):

- every interior light is recorded in the building's local frame as `{position, colour, intensity, distance, decay}` and removed from the scene;
- a pool `LPOOL` of `PointLight`s is grown to the largest count any single building needs, added to the scene once, and never removed;
- every frame `lightTick` moves the pool onto the **locked, open** building's lights. Intensity is `i × min(1, k × 1.5)`, so the lights fade in with the roof lift. Unused pool lights get intensity 0 and stay in the scene, so the light count never changes;
- harvesting runs again every 1 s (`lockTick`) to catch interiors loaded later.

Requirements:

- The total number of point lights MUST be fixed after start-up.
- Only one building's interior is lit at a time (the locked view guarantees only one is visible).
- The pool size SHOULD be capped (for example 8). Interiors MUST be authored within the cap, or the extra lights merged into emissive surfaces. The prototype does not cap it (flaw F3).

Shadows: only the sun casts shadows (2048 × 2048 PCF soft map, `index.html:659`). Its orthographic frustum is refitted to the placed buildings' bounding box plus 8 m whenever the world changes (`wRefresh`). Pool lights MUST NOT cast shadows.

### 4.3 Instancing and shared geometry

| Element | Technique | Count |
|---|---|---|
| Planet scatter | One `InstancedMesh` per kind (rock, crystal, stalk, bulb, frond, puff, moss), per-instance colour, `frustumCulled = false` (instances span the terrain) | 7 meshes, about 430–540 instances |
| Clear zones | Hidden instances get a zero-scale matrix (`PZERO`); nothing is regenerated. Recomputed on world changes, and every 0.15 s while a ghost is held (`planetTick`) | — |
| Lamp posts | Two `InstancedMesh`es (pole, head), capacity 96, `count` set to the number used (`wDeco`) | 2 draw calls |
| Demolition rubble | `InstancedMesh` of one rubble geometry (`BLD_RUBG`) | 1 per demolition |
| Dust puffs | A fixed set of sprites per effect, sharing one canvas texture (`bldDustTex`) | — |
| Exteriors | One parse per model file (`EXTS[t]`), cloned per building; geometry shared, materials cloned (each building tints its own) | 4 parses |
| Droids | Role models parsed once (`ROLEM`), cloned per droid with `SkeletonUtils.clone` | 3 crew + 3 host models |

Rules:

- Repeated props MUST be instanced or merged.
- Hiding an instance MUST NOT rebuild the instanced mesh.
- A glTF file MUST be parsed once per page and cloned after that.

### 4.4 The locked single-building view

Opening a building (`lockApply`, `index.html:1853`) does the following:

- **hides** every other building's root, the roads, the lamp posts, every other label and the whole planet group;
- pulls the fog in to `near = 1.7 × span`, `far = 3.4 × span` (`span = max(building span, 30 m)`). The home view's fog is near 240 m, far 560 m;
- clamps the camera to the building.

What this buys:

- The GPU draws one building (325 calls for a crew building, section 3.1) instead of seven buildings plus terrain dressing.
- **Interiors of closed buildings are never drawn**: `applyOpen` sets `inner.visible = k > 0`, and every building is closed at every zoom in the world view.
- **Droids in closed or hidden buildings keep their simulation** (`updateDroid` runs for all), **but their animation mixers don't run**. `mixDt` (`index.html:1602`) banks the elapsed time while the building is closed and spends it in one step (capped at 30 s) when it opens. Poses are therefore correct the moment the roof lifts.
- The switch happens behind a 0.2 s fade to the backdrop and a 0.3 s fade back, so the cut is never seen ([02-world.md](02-world.md)). The fade runs on wall-clock time (`performance.now()`), not frame time.

The implementation MUST keep the closed-building rule (no interior rendering, no mixer updates) and MUST keep the simulation of hidden droids running.

### 4.5 Idle-time thumbnail rendering

Member cards show a small still of each role in each state (`snap(role, state)`, `index.html:889`): 3 roles × 5 states = 15 images of 72 × 72 px, rendered by a separate offscreen renderer (`SR`, `preserveDrawingBuffer: true`) and cached in `SNAP`.

- They used to render on first need, which was the first building open (pitfall P2).
- Now `snapWarm()` (`index.html:1880`) queues all 15 after the loader closes and renders **one per idle callback** (`requestIdleCallback` with `timeout: 300`, or `setTimeout` as a fallback).

The implementation MUST NOT render thumbnails, generate textures or parse models in response to a click. Precompute them in idle time, or as part of loading.

### 4.6 Loader, cache and memory

`reference/fleet/patch24.py`; `index.html:537–553`.

- **Manifest at build time**: every model JSON plus every texture it references, each with its byte size. The cache version is the first 10 hex digits of the SHA-1 of the file list (`ASSET.ver`, currently `cb9e187d64`).
- **All files fetched in parallel.** Bodies are streamed so the progress bar counts real bytes (it fills to 90 % on bytes, 92 % while models parse, 100 % after warm-up).
- **Kept in memory**: `window.fetch` is wrapped so the page's own later fetches of those URLs are served from memory as fresh `Response` objects.
- **Cache Storage** `fleetworld-<ver>`: every response is stored; the next visit reads from it (the loader shows "N from cache"); caches with another version are deleted at start. Every step is feature-detected and wrapped in try/catch, so a failure falls back to a plain fetch.
- **Then warm-up** (section 4.1), portrait backdrops for every crew colour and host colour (`pBackdrop`), and finally the thumbnails in idle time.
- `window.__LOADT = {ms, fetch, bytes, hits, files}` records the result.

Requirements:

- The implementation MUST fetch and warm everything an interaction can need before the operator can interact. Nothing may be fetched lazily on open or select.
- It SHOULD use content hashes in the cache key. The prototype hashes names and sizes only, so a same-size change is missed (flaw F4).
- It MAY replace the base64-in-JSON model packaging with binary `.glb`s. The prototype's format inflates each model by about 33 % and costs a base64 decode on the main thread (`glbFromJson0`, `index.html:793`).

### 4.7 Throttled UI and DOM work

The 3D frame is not the only cost. DOM work at 60 Hz adds up.

| Work | Rate | Where |
|---|---|---|
| Builder row progress and labels | every 0.25 s | `consTick` (`CTU`) |
| Info panel for a crew with a training queue; minimap redraw | every 0.25 s | `frame` (`uiAcc`) |
| Building labels | every frame, but `innerHTML` only written when the text changes (`B.lab._t`), opacity and position by style | `bldLabels` |
| Hover tooltip | hidden while the camera moves; recomputed once the camera rests for 0.15 s; refreshed every 0.5 s while shown | `hoverTick`, `lockTick` |
| Fade overlay opacity | written only when it changes (`fd._o`) | `lockTick` |
| Simulated state changes | every 4.5 s (demo only) | `simTick` |
| Scheduler | every 20 s (demo only) | `schedTick` |
| Status easing | only buildings whose eased values change, or that are operating | `stTick` |
| World save during progress | every 2 s | `consTick` |
| Platform db write | debounced 1.5 s, skipped if unchanged | `wSave` |

The implementation SHOULD keep these rates (or better: event-driven updates) and MUST NOT rebuild DOM lists every frame.

### 4.8 Time steps

- **The render loop** clamps `dt` to 0.05 s (`frame`, `index.html:2955`). Below 20 fps the world runs in slow motion rather than jumping.
- **Wall-clock animations**: the open/close fade and the 0.6 s status ease use `performance.now()` (`stTick` caps its own dt at 0.5 s), so they finish on time even at low frame rates (pitfall P6).
- **Construction and training progress** use the clamped frame `dt`: at very low frame rates they run slow. The implementation SHOULD drive progress from timestamps (start time + duration) so a backgrounded tab resumes correctly. Live progress comes from crew anyway ([06-data-model.md](06-data-model.md)).

### 4.9 Renderers and contexts

The prototype uses three WebGL renderers:

- `R`: the main view (`antialias`, PCF soft shadows, pixel ratio ≤ 2);
- `PR`: the portrait (`index.html:2924`, `alpha`, pixel ratio ≤ 2), drawn every frame while a droid is selected, rendering only layer 1 (the droid) with its own lights;
- `SR`: the 72 px thumbnails.

Each context compiles its own programs and uploads its own copies of textures and geometry. The implementation SHOULD render the portrait and the thumbnails with the main renderer into render targets (scissored viewport or `WebGLRenderTarget`). That shares programs and uploads, and drops two contexts (flaw F2).

A silent droid's portrait freezes once its death pose has been on screen for 1.2 s: from then on `pView` returns false and the portrait render is skipped altogether (patch25).

### 4.10 Phone widths

At widths ≤ 700 px (`PHONE`, `index.html:619`) the frame loop returns before any 3D update or render. Only the simulation and the DOM run. This is a prototype shortcut (flaw F5); [02-world.md](02-world.md) owns the decision on what a phone shows.

---

## 5. Pitfalls and their fixes

| # | Symptom | Cause | Fix | Rule for the implementation |
|---|---|---|---|---|
| P1 | Opening the crew building froze the page for 9.9–13 s (software GL) | The video-call backdrop was drawn on a 2D canvas with `ctx.filter = "blur(…)"`, then `toDataURL`. In software GL and canvas, that single conversion took **about 11 s** | The bokeh is drawn as radial-gradient discs; no canvas filters (`pBackdrop`, `index.html:1897`). Backdrops are generated during the loader, once per colour | MUST NOT use canvas `filter` (blur, drop-shadow) at run time. Bake such images at build time, or use gradients |
| P2 | A second stall on the first open, even with P1 fixed | Member-card thumbnails rendered on first need, which was the first open | Rendered one per idle callback after the loader (`snapWarm`) | Nothing expensive in a click handler |
| P3 | Frame-rate drops while zooming the world | The first design opened buildings by camera distance (an LOD crossfade: roof and facade lifting as you got close). Buildings crossed between closed and open as you zoomed, each crossing toggling transparency (a program change) and revealing an interior (compile, upload, many more draw calls). The distance measure was also wrong: from a framed crew building, far buildings opened (k = 0.99) while the nearby planner stayed closed, because camera height dominated the distance and small spans closed early | patch22 dropped distance-based opening entirely. **Buildings stay closed at every zoom; a click opens one**, with a 0.5 s roof lift; patch24 added the locked view | MUST NOT open or swap building detail by camera distance |
| P4 | Hitch at the start and end of every roof lift | `transparent` toggled on fade materials: the first toggle compiles the transparent variant | Toggle only at the animation ends, and precompile both variants (section 4.1, rules 1–2) | Prefer a material swap between two prewarmed materials |
| P5 | The first open stalled even after `renderer.compile` | `compile` skips what isn't visible or is culled, and doesn't create shadow programs or upload textures | Show every interior, disable culling, `compile`, **then render one frame into a small render target**, then restore | Warm with a real render, not just `compile` |
| P6 | Status changes and fades took many seconds in headless runs | Easing driven by the frame `dt`, which is clamped per frame; at 1–2 fps a 0.6 s ease took many seconds | Wall-clock easing for fades and status | UI transitions on wall-clock time |
| P7 | Interior lights appearing on open recompiled every lit material | Adding point lights changes every lit program's key | Fixed light pool (section 4.2) | Fixed light count |
| P8 | Finished buildings were invisible after construction | Exterior part nodes carry a native scale (10.665 on the crew exterior); the animation reset set scale to (1, 1, 1) | Store each part's original scale and multiply (`bldS`/`bldSY`) | Animations MUST be relative to authored transforms (the `parts` contract, [03-buildings.md](03-buildings.md)) |
| P9 | Contradictory timings between runs | Two headless runs at once on the same CPU | One measurement run at a time; repeat three times | Measure in isolation |
| P10 | Planner HQ helipad showed a checkerboard flicker | The window-flicker shader patch keyed on material and texture, so it hit horizontal surfaces sharing the window material | The flicker only applies to vertical surfaces (`vBV < 0.5`, from the view-space normal) | Scope shader effects geometrically, not by material alone |
| P11 | The planet darkened the whole ground | The macro tint texture was tagged sRGB, so its mid-grey (×2 in the shader) became darker than neutral | Macro map stored linear | Data textures are linear |
| P12 | Scatter colours looked washed out | sRGB hex colours fed as linear instance colours | `convertSRGBToLinear` on every hex (`pc()`) | Convert colour space once, at authoring |
| P13 | `texture.encoding` deprecation warnings under three r152+ (in the standalone `bldanim.js` checked against r160) | three replaced `encoding` with `colorSpace` | `bldSRGB(t)` sets `colorSpace` when present, else `encoding` | Target one three.js version and use its colour-space API |
| P14 | Tooltip showing the wrong building after the camera moved | Hover recomputed only on pointer move | Tooltip hidden while the camera moves; re-picked 0.15 s after it rests | Re-pick after camera motion, not every frame |

---

## 6. The navigation stress test

The stress test checks droid navigation and collision inside crew buildings under load. It does not measure rendering. Any change to room layouts (`room/out6/layout.json`, doc 05), navigation or collision MUST pass it.

### 6.1 How it runs

- `reference/fleet/mktest.py` builds `test.html` from `index.html`. It adds an error box, an accelerated simulation, forced hover, and the meters below.
- The driver (`stress.cjs`, kept with the prototype's test scripts, not in the reference copy):
  - launches Chromium with SwiftShader at 1600 × 1000;
  - opens `test.html?sub=200&dt=.033&stress=1#room-1`;
  - reads the `#dbg` meter every 20 s of wall time;
  - stops after 240 s of simulated time (or the time limit, default 600 s), then takes a screenshot. The screenshot may time out under load; that is not a failure.

URL parameters (from `mktest.py`):

| Parameter | Effect |
|---|---|
| `sub=N` | N simulation sub-steps per frame (200 in the stress run) |
| `dt=s` | Sub-step length in seconds (0.033), so each frame advances N × dt of simulated time |
| `stress=1` | Fills every room to 10 members (alternating builder and reviewer), then every 15 simulated seconds reshuffles all non-silent droids: working with p = 0.4, idle 0.35, asleep 0.25 |
| `allsleep=1` | Puts every non-silent droid to sleep on step 2 and disables the reshuffle (tests waking into pods) |
| `hover=<box>` | Forces the hover highlight on that droid |
| `#room-1` | Starts framed on the first room; with no save, loads the demo world |

The scripted silent droid (the demo crew's reviewer goes silent 6 s after load, on wall time) lies where it falls and becomes an obstacle. Where it lands depends on load speed. That is a large source of run-to-run variance.

### 6.2 Metrics (`measure()` in `test.html`)

| Metric | Definition | Pass |
|---|---|---|
| **Worst gap ratio** | Over all pairs of droids in the same room, min over time of `distance(body centres) / (radius a + radius b)`. Reset during the first 5 simulated seconds (spawn settling). Below 1.00 means two bodies overlapped | **≥ 1.00** (0.98–0.99 tolerated only with an explained harness artefact) |
| **Steps in another's bay** | Count of sub-steps in which a droid stands fully inside a cubicle (checked at ±0.5 m) that isn't its own. The meter logs the first event per droid | **0** |
| **Stalls** ("3 s windows walking without getting anywhere") | For each moving droid, every 3 simulated seconds: has it moved less than 0.4 m? The first 10 events are logged with the nearest neighbour | **≤ the v5 baseline: about 7 per 210 s simulated** |
| Seconds per activity | Time spent at each idle activity spot | Informational: checks the idle spots are reachable and used |

### 6.3 History

| Build | Simulated time | Bay steps | Stalls | Worst gap |
|---|---|---|---|---|
| v5 room (rectangular), baseline | about 211 s | 0 | 7 | — |
| first v6 room (narrower) | — | 26 (one event) | 4 | 1.00 |
| widened v6, before the fix | 304 s | 40 | 55 | 0.96 |
| widened v6, unpatched reruns | 257–323 s | 0–257 (single events) | 6–10 | 0.99–1.00 |
| v6 + `patch16b.py` (runs e1–e3) | 304 / 284 / 290 s | 0 / 0 / 0 | 3 / 1 / 5 | 1.00 |
| v6, the silent droid forced into the link aisle | 284 s | 0 | 1 | 0.98 (only at t = 7 s, a harness teleport) |
| world builder build (patch18–20), demo world | 304 s | 0 | 3 | 1.00 |
| patch24 | 350 s | 0 | 0 | 1.00 |

What the patch16b fix did (`reference/fleet/patch16b.py`):

- a fallen droid in a corridor is moved clear, because the v6 room is a tree of corridors and one body could cut it in two;
- a cubicle guard: steering, yielding and collision pushes never move a droid into another's cubicle or deeper into one it is already in; a blocked push slides along the contact instead;
- `pickSpot` skips idle spots the droid doesn't fit (13 of v6's 16 spots were too tight for a builder);
- `collide()` runs up to 6 passes until the deepest overlap is under 2 mm.

The remaining stalls are mostly two builders meeting head-on in an aisle.

The implementation MUST provide an equivalent headless check: accelerated simulation, full rooms, state reshuffles, a silent obstacle, the same three metrics and thresholds. It MUST run on every change to room layouts or navigation, and SHOULD use a fixed random seed and place the silent droid deterministically, so runs are comparable (the prototype's runs are not; flaw F6).

---

## 7. Measurement tools to rebuild

### 7.1 Frame-time segments (`perf2.cjs`)

- Waits for `window.__LOADT`, loads the demo, then records every `requestAnimationFrame` delta into `window.__FT`.
- Segments, each with its settle time: world idle (4 s); 10 wheel steps in (2.5 s); 10 out (2.5 s); then for crew, planner, sentinel and mechanic: open (3 s), inside (3 s), Esc twice (3 s).
- Prints `frames / avg / p95 / max` per segment.

### 7.2 Debug hooks used for measurement (`window.__WB()`)

| Hook | Returns |
|---|---|
| `rt()` | `[ms, ms without shadow update, calls, triangles, programs, pixel ratio, shadow type]` for one render with `gl.finish()` |
| `rinfo()` | `calls,triangles` of the last frame |
| `open(n)` | Opens a building by name (crew id or host type) |
| `planet(seed)` | Sets a seed; returns `{seed, biome, inst, hidden, calls}` |
| `stForce(n, state)` | Forces a building's status (closed / open / operating) |
| `cfast(n, p)`, `hold(v)` | Jumps construction or demolition progress; freezes progress |
| `sfxdbg(n)` | World positions and visibility of a building's status props |
| `lights()` | Every light in the scene by owner |

`window.__LOADT` (load timing) and `PRE.ms` / `PRE.progs` (warm-up cost and programs added) complete the set.

The implementation SHOULD ship equivalent developer hooks behind a debug flag, and SHOULD add a CI job that, at minimum:

- asserts `renderer.info.programs.length` is unchanged before and after an open/close cycle of every building type, a status change of each kind, and a construction (B1);
- records draw calls and triangles for the home and locked views (B4, B5);
- runs the stress test (B10).

---

## Known flaws

- **F1. No real-GPU measurements.** Every number is software GL. Frame-rate budgets (B3) are unverified.
- **F2. Three WebGL contexts.** Main, portrait and thumbnail renderers each compile and upload separately. The portrait adds a full scene traversal (layer-filtered) every frame while a droid is selected.
- **F3. Light pool not capped.** It grows to the largest interior's light count. A heavier interior would grow it, after which every program recompiles (once).
- **F4. Cache key ignores contents.** `ASSET.ver` hashes file names and sizes, not contents.
- **F5. Phone path renders nothing.** At ≤ 700 px the 3D view is not drawn at all.
- **F6. Stress runs aren't reproducible.** `Math.random` everywhere, and the silent droid falls wherever it happens to be at 6 s of wall time.
- **F7. Repeated precompiles.** `bPrecompile` also runs at 6 s and 16 s after boot and 1.2 s after every world change. Each run renders every interior once into the 64 px target, which is likely the 2 s idle outlier in section 3.2.
- **F8. Base64 model packaging.** About a third larger than binary glTF, and decoded on the main thread.
- **F9. Scatter is never culled.** The planet's instanced meshes have `frustumCulled = false`, so all 7 draw on every frame of the world view, even when looking at one corner.
- **F10. Progress tied to the frame clock.** Construction and training slow down at low frame rates and stop in background tabs (section 4.8).

## Open questions

- **Q1. Reference hardware.** Which GPU and browser define B2 and B3? (Proposal: a 2020-era integrated laptop GPU, Chrome stable, device pixel ratio 2.)
- **Q2. Shadow quality.** Is a 2048 PCF-soft sun shadow over the whole world needed, or would a smaller map fitted to the view (or baked contact shadows) do?
- **Q3. Portrait rate.** Must the video-call portrait render at the full frame rate, or is 15–30 fps acceptable (it reads as a webcam)?
- **Q4. Mobile.** Should phones get a reduced 3D view (no shadows, pixel ratio 1, no planet) or stay DOM-only?
- **Q5. Asset budget growth.** With more biomes and room variants, should assets load per world (only the biome in use) while keeping the "nothing fetched on interaction" rule?
