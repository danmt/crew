# 03: Buildings

## Scope

This document specifies the buildings of Fleet World: the four building kinds, their massing, footprints and exterior model conventions, their interiors (summary only), the closed / open / operating status read from the outside, every building animation (construct, demolish, open, close, status) with its exact timings and curves, the standalone `bldanim.js` module and its `parts` contract, and the construction, training and demolition flows that drive them. The sentinel watch's radar dish (split out of the roof mesh at load) is covered in section 9.

Related documents:

- `02-world.md`: the terrain, camera, builder panel and ghost placement UI, the locked single-building view and its fade, labels, tooltips and the minimap as UI elements, the loader.
- `06-data-model.md`: the world JSON (`build`, `staff`, positions), runtime state machines, events, placeholder vs live data.
- `07-performance.md`: the no-recompile rule, the light pool, precompilation of fade variants, frame budgets.
- The rooms doc (written separately): interior layouts, nav grids, seats, idle spots and the Blender build scripts in detail.

Reference implementation (a prototype; rebuild cleanly, do not port it line by line):

| What | Where |
|---|---|
| Building animations and status, pure functions | `reference/fleet/index.html:1664-1819` (the `BUILDING ANIMATIONS` block) |
| The same, standalone | `reference/fleet/bldanim.js` (generated from the block; do not edit) |
| Building kinds, colours, model files | `reference/fleet/index.html:693` (`BT`) |
| Crew layout (`LAYOUT`) | `reference/fleet/index.html:570` |
| Host layouts (`HL`) | `reference/fleet/index.html:1027` |
| Construction, demolition, host training | `reference/fleet/index.html:1646-1850` |
| Building status glue (`bState`, `stFx`, `stTick`) | `reference/fleet/index.html:1912-1930` |
| Building object, exterior attach, open, hover, labels | `reference/fleet/index.html:2039-2100` |
| Placement, save/load, build order | `reference/fleet/index.html:2105-2200` |
| Crew training | `reference/fleet/index.html:2605-2630` |
| Building Gallery (looping clips of every animation) | `reference/buildings/index.html` |
| Host building generator (Blender) | `reference/room/host_buildings.py` |
| Crew building v6 generator (Blender) | `reference/room/room6.py`, `layout6.py`, `exterior6.py`, `mkext6.py` |
| Crew v6 layout | `reference/room/out6/layout.json` |

Coordinates throughout: metres, three.js axes. Each building has its own frame: `x` across, `z` toward the main door (`+z`), `y` up, origin at the interior centre on the ground. A building is placed at world `(x, z)` with a quarter-turn rotation `r ∈ {0,1,2,3}` (`rotation.y = r·π/2`).

---

## 1. Building kinds

There are exactly four kinds. Three are **host buildings**, one per world, each housing one host droid. The fourth, the **crew building**, is instanced once per crew (one per configured crew / repository).

| Kind key | Display name | Role colour | Houses | Model files (reference) | Sign text |
|---|---|---|---|---|---|
| `planner` | Planner HQ | `#ffb050` | the planner (host chair `lead`) | `m/host/planner_hq.json` (interior), `m/host/planner_hq_ext.json` (exterior) | `FLAG-1` |
| `sentinel` | Sentinel watch | `#ff3030` | the sentinel | `m/host/sentinel_watch.json`, `m/host/sentinel_watch_ext.json` | `WATCH` |
| `mechanic` | Mechanic shop | `#3cff64` | the mechanic | `m/host/mechanic_shop.json`, `m/host/mechanic_shop_ext.json` | `SHOP` |
| `crew` | Crew building (v6) | the crew's own colour (`Z.color`) | one crew: up to 10 members | `m/v6/crew_room.json`, `m/v6/crew_room_ext.json` | vertical `CREW` sign on the apse tower |

Requirements:

- The world MUST support exactly these four kinds. Host buildings MUST be singletons. A crew building MUST be bound to exactly one crew; a crew MUST have at most one building.
- Each building MUST carry its role colour (crew: the crew's colour) into its tinted materials (section 3.3), its ground lip, its hover glow, its label and its minimap glyph.
- **Legacy v5 crew room.** The previous crew room (v5: a rectangular room of 1280 m² floor, no exterior model) MAY be kept in the Building Gallery's viewer for comparison only. It has no exterior and therefore no animations or status. It MUST NOT be used in the world.

---

## 2. Massing, footprints and dimensions

### 2.1 Footprints

Each kind has a footprint polygon (`footprint`, building frame, `[x, z]` pairs) used for placement, picking, the ground lip and hover glow, the minimap, the construction slab and scaffold, rubble, vents and door lookup. It is the interior outline offset outward by the wall thickness (0.35 m). The values below are authoritative (also baked into `bldanim.js` as `KINDS`).

| Kind | Footprint vertices | Bounding size (2W+0.7 × 2D+0.7) | Main door `[x, z]` | Other doors |
|---|---|---|---|---|
| planner | `(-10.35,-7.35) (10.35,-7.35) (10.35,0.35) (5.85,0.35) (5.85,7.35) (-5.85,7.35) (-5.85,0.35) (-10.35,0.35)` | 20.7 × 14.7 m | `[0, 7.0]` | — |
| sentinel | regular hexagon: `(-3.377,-5.85) (3.377,-5.85) (6.755,0) (3.377,5.85) (-3.377,5.85) (-6.755,0)` | 13.4 × 11.7 m | `[0, 5.5]` | — |
| mechanic | `(-7.35,-6.35) (7.35,-6.35) (7.35,6.35) (0.15,6.35) (0.15,2.35) (-7.35,2.35)` | 14.7 × 12.7 m | `[-3.75, 2.0]` | bay door: `x0 1.5, x1 6.0, z 6.0` (4.5 m opening) |
| crew v6 | `(-19.2,-15.25) (-10.5,-15.25) (-10.5,-13.65) (19.2,-13.65) (19.2,9.65) (11.4,9.65) (11.4,15.25) (-3.3,15.25) (-3.3,9.65) (-14.4,9.65) (-14.4,4.75) (-19.2,4.75)` | 38.4 × 30.5 m | `doorX 4.05, doorZ 14.9`, width `doorW 3.2` | — |

```
Planner HQ (T-shaped hall)            Sentinel watch (hexagon)        Mechanic shop (L: shop + bay wing)
 z=-7.35 +-------------------+         ____________                  z=-6.35 +-------------+
         |   command hall    |        /            \                         |   shop      |
 z=0.35  +----+         +----+       /   tower at   \                        |             |
              |  stem   |           <   centre (0,0) >               z=2.35  +--D--+       |
              | (war    |            \              /                 door  (-3.75,2)|  bay  |
              |  room)  |             \____D_______/                               |  wing |
 z=7.35       +----D----+              door (0,5.5)                  z=6.35        +==BAY==+
             door (0,7)                                                       bay door x 1.5..6.0

Crew building v6 (seen from above, door toward +z)
 z=-15.25  +-------+  apse (sign tower)
           |       +---------------------------------+ z=-13.65
           |  back row: 5 cubicles                   |
 z=4.75 +--+  link aisle   front row 2+2             |
        |glass office|                               |
 z=9.65 +------------+---+                 +---------+
                         |  entrance       |
 z=15.25                 +------D----------+   door x=4.05, 3.2 m wide
```

### 2.2 Heights and massing

Measured bounding-box heights of the exteriors as loaded (`B.h`, used for the scaffold, dust and the pick volume):

| Kind | Measured height | Massing |
|---|---|---|
| planner | 17.39 m | A one-storey T-shaped hall (ground storey 4.2 m) with a column-fronted entrance canopy (`canopy="columns"`), a roof terrace with a railing, benches and a skylight over the war-room stem, HVAC units; a stepped command tower over the back of the command hall (tier 2 to 7.9 m with brise-soleil fins and a brass band, tier 3 to 10.3 m with a tower sign), topped by a slanted-glass bridge with a cantilevered observation deck (node `Upper`, about 10.9 m up). Pale roof. |
| sentinel | 12.75 m | A squat armoured hexagonal bunker (ground storey 3.9 m), a battered glacis skirt (top 2.4 m, 1.1 m out) with red-lit slits, raking buttresses at each corner with `SentinelTint` lines, searchlights on four parapet corners, an armoured portal (`canopy="portal"`), a red hex ring on the dark roof; a slim sensor tower from the roof centre (plinth, shaft, three red rings, a railed collar, a head with a red slit) carrying a radar dish and a red beacon on its own mast. Dark palette. |
| mechanic | 9.03 m | An industrial hangar (ground storey 4.0 m) with a four-tooth sawtooth north-light roof (glazed faces looking west, skylights on the slopes), a taller bay wing (to 6.7 m) with a big roll-up door, an outdoor gantry over a hazard-painted apron, two sooty exhaust stacks, fuel tanks, a lean-to shed and a pipe rack at the back. Tar-black roof. |
| crew v6 | 23.43 m | A designed, non-rectangular building: an apse at the back left carrying the sign tower (storeys of solid panels, a lit stair slit, a vertical `CREW` sign, a tinted crown band, a cap, an antenna cluster), two cubicle rows, a glass office front left, and an entrance pavilion projecting at the front on the link axis with a canopy (`canopy` 2.62–2.74 m, fascia 2.56–2.80 m) over the door. Roof: patched membrane, skylights, HVAC with heat-sink fins, cable runs, solar panels. |

Requirements:

- Footprints MUST be exact: placement overlap tests, picking and all effects use them. A building model MUST NOT extend beyond its footprint at ground level by more than its canopy, steps or buttresses (the sentinel's buttresses reach about 2.1 m beyond the wall; they are visual only and MAY overlap the 1 m spacing band).
- The main door MUST be on the `+z` side of the building frame for every kind (the status shutters, the CLOSED plate and the interior's entrance logic assume it).

---

## 3. Exterior model conventions

### 3.1 Files and loading

- Each kind has an interior model (`<name>.json`) and an exterior model (`<name>_ext.json`). In the reference both are glTF packed as JSON (`{gltf, bin64}`) with meshopt compression, quantised positions, WebP textures and `KHR_materials_emissive_strength`. Any glTF delivery is acceptable; the node and material names below are the contract.
- Exteriors MUST be loaded once per kind and cloned per building (`extLoad(t)`, `index.html:2020`, cached in `EXTS`). Materials MUST be cloned per building at attach time (`extAttach`, `index.html:2049`) so each building's tint and status are independent.
- The exterior and interior share one root (`B.root`); the interior lives in `B.inner` and is only visible while the building is open (`B.inner.visible = B.k > 0 || !B.ext`, `applyOpen`, `index.html:2059`).

### 3.2 Node names (the `parts` contract)

The exterior's top-level nodes MUST use these names. Every animation addresses them by name; a node that is absent is simply skipped.

| Node | Contents | Open (click) | Construct | Demolish |
|---|---|---|---|---|
| `Base` (crew) / `FacadeLower` (hosts) | plinth, lower facade band (lower 0.9 m of wall), canopy, door, buttresses (sentinel) | stays | grows first | sinks last (`Base`) / mid (`FacadeLower`) |
| `FacadeUpper` | wall above the ground band, windows, sign, bands, trims, clerestory, pipes, wear | fades out | grows third | sinks early |
| `Upper` | exterior-only upper storeys (planner tower bridge, mechanic bay wing, crew upper massing) | lifts 3 m and fades | grows third (with `FacadeUpper`) | sinks early |
| `Roof` | roof slab, parapet, rooftop plant, sign tower (sentinel: the sensor tower and dish) | lifts 6 m and fades | drops in last | caves in first |

Observed node sets in the reference exteriors:

| Model | Nodes (translation y, uniform scale) |
|---|---|
| `crew_room_ext` | `Base` (1.25, ×19.38), `FacadeUpper` (2.84, ×19.32), `Roof` (0, ×1) with children `Upper` (13.19, ×19.41) and an unnamed mesh node |
| `planner_hq_ext` | `FacadeLower` (1.60, ×10.66), `FacadeUpper` (2.70, ×10.53), `Roof` (5.47, ×10.41), `Upper` (10.88, ×6.50) |
| `sentinel_watch_ext` | `FacadeLower` (1.47, ×8.93), `FacadeUpper` (2.31, ×6.85), `Roof` (8.41, ×7.02) — no `Upper` |
| `mechanic_shop_ext` | `FacadeLower` (1.48, ×9.64), `FacadeUpper` (2.45, ×7.53), `Roof` (6.57, ×7.50), `Upper` (3.81, ×4.48) |

Notes:

- The nodes carry **non-unit scales** (a side effect of position quantisation). Every animation that scales a node MUST multiply its rest scale, not overwrite it (`bldS`/`bldSY`).
- When `Upper` is a child of `Roof` (crew v6), the open animation MUST NOT move it separately (it rides with the roof); `bldAnimOpen` checks `p.o.parent.name === "Roof"`.
- Children of the exterior root that are not one of the five named parts are **props** (signs, lamps added by the page). `bldProps` shows them only while the building is fully standing (construct `p > 0.9`, demolish `p < 0.25`).
- Each node is a merged mesh with one primitive per material; there are no per-object nodes inside (this keeps draw calls low, see `07-performance.md`). Consequence: anything that must move on its own (the sentinel's dish) is either exported as its own node or split out at load (section 9).
- A new exterior SHOULD export the dish (and any other independently animated part) as its own named node (for example `Dish`) under `Roof`. The split in section 9 is the fallback for models that do not.

### 3.3 Material names and tinting

Material names are the contract between the models and the page. At attach time (`extAttach`, `index.html:2049`) each material is cloned and, by name:

| Material name | Treatment at attach (hx = role colour) | Status group |
|---|---|---|
| `SignTint` | `emissive = hx lerp white 0.3`, `emissiveIntensity = 1.5` | tint |
| `BandTint` (crew) | `color *= hx` (a white chipped-paint texture, chips stay dark), `emissive = hx`, intensity 0.35 | tint |
| `TrimLine` (hosts), `ExtTrim` (crew) | `color = hx lerp #30363e 0.35`, `emissive = hx`, intensity 0.55 | tint |
| any other `*Tint` (`RoomTint` planner, `SentinelTint`, `MechanicTint`) | `color = hx × 0.35`, `emissive = hx`, intensity 0.8 | tint |
| `ExtWin` (crew), `Window` (hosts) | unchanged; `ExtWin` emissive multiplied once by warm `(1, 0.84, 0.6)` | window |
| `Lamp`, `LampA`, `LampR` (hosts), `WarnLamp` (crew) | unchanged | lamp |
| every other material with black emissive and no emissive map | `emissive = hx`, intensity 0 (used by the hover glow) | shell |
| `WindowDark`, `SignInk`, `Facade*`, `WallDark`, `Pillar`, `Metal`, `SteelLo`, `Plinth`, `Decal`, `RoofTop`, `Hazard`, `Cable`, `Brass*`, … | unchanged | — |

Each tinted material is also recorded with its rest intensity in `B.tints` (`[material, base]`) for hover emphasis.

Full material lists in the reference:

- crew ext: `ExtWall, ExtWin, ExtTrim, Plinth, WarnLamp, BandTint, ExtMetal, RoofMat, Solar, SkyGlass, SignTint, SignInk, Cable, Crate, Leaf, Pot, Soil, Leaf2, Leaf3`
- planner ext: `WallDark, Pillar, Metal, SteelLo, Brass, RoomTint, FacadeLow, Plinth, Decal, ExtInner, TrimLine, Black, LampA, Hazard, Cable, Window, WindowDark, SignTint, Facade, BrassDk, LampR, RoofTop, Seat0, RoofPale, Paint`
- sentinel ext: `WallDark, Pillar, SentinelTint, FacadeLow, Plinth, Decal, ExtInner, TrimLine, Metal, SteelLo, Black, LampA, SignTint, Facade, LampR, Lamp, Hazard, Cable, RoofTop`
- mechanic ext: `WallDark, Pillar, Metal, SteelLo, LampA, Red, Hazard, MechanicTint, FacadeLow, Plinth, Decal, ExtInner, TrimLine, Black, Cable, Window, WindowDark, SignTint, Facade, RoofTop`

Requirements:

- Tinted materials MUST be named `SignTint`, `BandTint`, `TrimLine`/`ExtTrim` or end in `Tint`. Status windows MUST be `ExtWin` or `Window`; windows that stay dark MUST be `WindowDark`. Status lamps MUST be `Lamp`, `LampA`, `LampR` or `WarnLamp`.
- The page has no environment map, so metals render near-black. Exterior metals SHOULD be mostly dielectric and lighter (the generator's `matte_metals()`); this is a model-side rule.

### 3.4 Signage

- Host buildings carry a lit sign over the entrance (`SignTint` face, dark lettering): `FLAG-1` (planner; also a tower sign 5.0 × 1.4 m on tier 3), `WATCH` (sentinel; sign top at 4.52 m, 2.85 m wide), `SHOP` (mechanic).
- The crew building carries a vertical `CREW` sign on the apse tower (`tsign_face`, `SignTint`, letters in `SignInk`) and painted stencils on the facade.
- Signs SHOULD read from the default home view. They MUST go grey when the building is closed (section 5).

### 3.5 Wear

Wear is baked into the texture atlases (crew: `mkext6.py` paints `ext6_atlas.png` 1024², `ext6_rough.png` and `ext6_emit.png` 512²; hosts: `host_atlas.py`), placed where water and hands put it: grime streaks down from sills and parapets, rust runs from bolts and vents, stress cracks from window corners, splash staining at the base, patched panels, faded stencils, a stained roof membrane around rooftop units and along walk pads, dented panels. Host buildings share one weathered atlas, darkened per use by the glTF base-colour factor (`tone(...)`). Wear is model-side; the page MUST NOT add runtime decals for it.

---

## 4. Interiors (summary)

The rooms doc specifies interiors fully. What the buildings layer needs to know:

| Kind | Interior | Notes |
|---|---|---|
| planner | 20 × 14 m T-shaped command hall and war-room stem: window band, `FLAG-1` sign, FLEET STATUS panels (`FleetPanel0..3`), helm, telegraphs, bell, war table (`Holo` + `Sweep` groups), liaison consoles, chart bench and pod; navy-charcoal carpet. Inside door `doorIn [0, 5.8]`. 8 idle spots. |
| sentinel | Hexagon 12.7 × 11 m interior: instrument wall (`Instrument0..7`), hover dock with a `SentinelTint` rim, sensor cabinets, sensor plot, log printer, listening masts; dark matte tile. The sentinel hovers at 1.4–1.7 m. 3 idle spots. |
| mechanic | L-shaped 14 × 12 m: bench, work-order pigeonholes, tool wall, engine gantry over a chassis stand, layout table, parts racks, crates, pod; sealed concrete. 6 idle spots. |
| crew v6 | 920 m² floor: apse with the console and the crew's name sign, back row of 5 cubicles, front row of 2 + 2 with a 6 m link aisle, the manager's glass office (the triage's desk) front left, an entrance pavilion with a holo table on a 0.12 m dais. 10 seats: seat 0 is the office desk (triage only), seats 1–9 are cubicles. |

Requirements:

- An interior MUST be hidden while its building is closed (not open), and its droids' animation mixers MUST NOT be stepped then (their simulation continues). See `07-performance.md`.
- Interior models share the building frame with the exterior; the exterior sits over the interior exactly.

---

## 5. Status from the outside: closed, open, operating

A placed, finished building always shows one of three states, readable from the default home view without opening it.

### 5.1 Staffing rules (exact)

Implemented in `bState(B)`, `index.html:1915`.

```
bState(B):
  if not placed, under construction, being demolished, or exterior not loaded:  null (no status; status props hidden)
  if a forced state is set (debug):                                             that state
  crew building:
     present = members whose state != "silent"
     need    = [r for r in ("triage", "builder", "reviewer") if no present member has role r]
     if need non-empty:                    closed, needs = need
     else if any present member "working": operating
     else:                                 open
  host building (planner / sentinel / mechanic):
     who = "planner" | "sentinel" | "mechanic"
     if the building has no trained droid: closed, needs = [who]
     if the droid's state is "silent":     closed, needs = [who + " (no signal)"]
     if the droid's state is "working":    operating
     else:                                 open
```

- A droid **still in training** does not count: it is in the training queue, not yet a member.
- A **silent** droid (no signal) does not count.
- A **held** droid (stopped, for example after its building was demolished and rebuilt) counts as present: the building is staffed but not working, so it is open, not closed.
- Roles alone define staffing. Member names in the demo data (box ids such as `crew-reviewer` or vendor-like ids) are placeholder labels; they never select a model or affect staffing.
- These rules MUST be implemented exactly. The `needs` list MUST be surfaced in the label, the tooltip and (as grey) the minimap.

In the reference demo, the crew `box` shows **closed** (it has no triage); this is expected, not a bug.

### 5.2 Visual elements per state

| Element | closed | open | operating |
|---|---|---|---|
| Windows (`ExtWin`, `Window`) | dark: emissive 0, base colour × 0.3 | lit warm and steady | lit, flickering per window |
| Sign, bands, trims, `*Tint` | dim grey: emissive → `#7d848e`, base colour 85 % toward `#4a4f57`, intensity × 0.08 | lit in the role colour | lit, pulsing gently |
| Lamps (`Lamp*`, `WarnLamp`) | dark: emissive 0, base colour × 0.25 (the sentinel's red beacon included) | steady | blinking |
| Shutters over every door | down, with a red CLOSED plate on the main door | up (hidden) | up |
| Ground lip | colour 100 % toward `#6b7380` | role colour | role colour |
| Roof steam (2 vents; none on the sentinel) | none | none | rising |
| Sparks at the mechanic's bay door | none | none | bursts |
| Sentinel radar dish | still | still | turning |
| Label | grey (`#8a929c`, desaturated), text `closed · needs triage · reviewer` | name and occupancy | green pulsing dot before the name |
| Tooltip line | `CLOSED · needs …` in `#ff8a7a` bold | `open · nobody working` in `#9fb4cc` | `● operating` in `#5fce9b` bold |
| Minimap footprint | drawn in `#6b7380` | role colour | role colour plus a pulsing green dot |

### 5.3 The status blend

State is applied as a blend of four channels, so transitions are continuous:

```
BLD_ST = { closed:    {lit: 0, act: 0, shut: 1},
           open:      {lit: 1, act: 0, shut: 0},
           operating: {lit: 1, act: 1, shut: 0} }
blend  = {lit, act, shut ∈ [0,1], spin: radians, hi: hover emphasis (default 1)}
```

- Each channel moves linearly toward its target at `1 / 0.6 s` (`stStep`, `index.html:1921`): a full transition takes 0.6 s.
- The page MUST drive transitions from the real clock (`performance.now()`), with the step capped at 0.5 s, not from the render loop's (capped) frame delta, so a transition takes 0.6 s at any frame rate (`stTick`, `index.html:1923`).
- `spin` accumulates `dt · 1.5 · act` rad (the page; about 4.2 s per revolution when operating). `bldanim.js` without an explicit spin uses `t · 1.4 · act`.
- `hi` is the hover emphasis (section 7.4): it multiplies tint intensity.

### 5.4 Exact per-material formulas (`bldStatus`, `index.html:1805`)

Each driven material remembers its rest values once: `e` = rest emissive intensity, `c` = rest emissive colour, `k` = rest base colour (`bldStatusMats`, `index.html:1739`, stored in `material.userData.bs`).

```
windows:  emissiveIntensity = e · lit
          color             = k · (0.3 + 0.7·lit)
          per-window flicker (shader), amount uBF = act

tints:    emissive          = c lerp #7d848e by (1 − lit)
          color             = k lerp #4a4f57 by 0.85·(1 − lit)
          emissiveIntensity = e · hi · (0.08 + 0.92·lit) · (1 + act·(0.3 + 0.4·sin(2.3·t)))

lamps:    bl                = sin(3.4·t + 1.9·i) > 0.35 ? 1 : 0        (i = lamp material index)
          emissiveIntensity = e · lit · ((1 − act) + act·(0.15 + 1.7·bl))
          color             = k · (0.25 + 0.75·lit)

shutters: scale.y = max(0.001, shut); visible = shut > 0.01
plate:    visible = shut > 0.85
steam, sparks: opacity scales with act (5.6)
dish:     rotation.y = spin
```

`t` is a free-running time in seconds (`t mod 997` is fed to the shader to keep float precision).

### 5.5 The window flicker shader

Compiled into the window materials once, at attach (`bldWinPatch`, `index.html:1732`), with `customProgramCacheKey = "bldwin"` so all buildings share one program:

```glsl
// vertex: world position and how vertical the surface is
vBW = (modelMatrix * vec4(transformed, 1.0)).xyz;
vBV = abs(normalize(mat3(modelMatrix) * objectNormal).y);
// fragment, after emissivemap_fragment:
if (uBF > 0.001 && vBV < 0.5) {                       // vertical faces only
  vec3  bc = floor(vBW * vec3(.55, .42, .55));        // cells about 1.8 m wide, 2.4 m tall
  float bh = hash(bc);                                // each cell's own rhythm
  float bf = hash(bc + floor(uBT * (.6 + bh * 1.4))); // changes 0.6..2.0 times a second
  totalEmissiveRadiance *= mix(1., .35 + .9*bf + .1*sin(uBT*(4. + bh*6.)), uBF);
}
```

- The flicker MUST be limited to vertical surfaces: on horizontal glazing (the planner's skylight and helipad-like roof glass) world cells produce a checkerboard.
- Uniforms `uBT` (time) and `uBF` (amount = act) are per building (shared by that building's window materials).

### 5.6 Status props (`bldStatusFx`, `index.html:1782`)

Built once per building, the first time it has a status and is closed (not open), into a group `StatusFx` added to the building root (same parent as the exterior). Hidden while the building is open (`B.k ≥ 0.01`) or has no status. Options per kind come from `bldStatusOpts(kind, L, seed)` (`index.html:1760`), seeded by `bldSeed(building name)`.

**Doors** (`[x, z, width, height]`, building frame):

| Kind | Doors |
|---|---|
| crew | `[4.05, 14.9, 3.6, 3.0]` (doorW + 0.4) |
| planner | `[0, 7.0, 2.4, 2.7]` |
| sentinel | `[0, 5.5, 2.4, 2.7]` |
| mechanic | `[-3.75, 2.0, 2.4, 2.7]` and the bay door `[3.75, 6.0, 4.8, 3.2]` |

For each door, `bldDoorAt(fp, x, z)` finds the nearest footprint edge, the foot point, the edge direction and the outward normal `n`.

**Shutter** (one per door): a box `width × height × 0.18 m`, translated so its origin is its top edge, placed at `foot + n·0.14`, `y = height + 0.06`, facing out; it rolls down by `scale.y = shut`. A housing box `(width + 0.2) × 0.34 × 0.36 m` at `foot + n·0.2`, `y = height + 0.2`. Shared material: a canvas texture 8 × 64 px (base `#b4bcc6`, a dark slat line `#646c76` 2 px and a highlight `#dbe2e9` 1 px every 8 px, repeat 1 × 5), `MeshStandardMaterial` colour `#a9b1bb`, metalness 0.45, roughness 0.5. Shutters cast shadows.

**CLOSED plate** (main door only):

- Texture: canvas 128 × 44 px, fill `#b3261e`, a 3 px white border inset 4 px, `CLOSED` in white bold 24 px sans-serif, centred. `MeshBasicMaterial`, `toneMapped: false` (it must read as signage at any exposure).
- Size: `pw = min(2.7, 0.85·doorWidth)`, `ph = 0.36·pw` (crew 2.70 × 0.97 m, hosts 2.04 × 0.73 m).
- Position: on the shutter face, `foot + n·0.26`, centred at `py = 0.5·doorHeight`.
- **Below any canopy**: cast a ray down at `foot + n·0.55`; if it hits at `cy` with `1.2 < cy < doorHeight + 0.6` (a canopy over the door), `py = min(py, cy − 0.45 − ph/2)`. Then `py = max(py, ph/2 + 0.35)`.
- The plate MUST NOT be hidden by a canopy (the planner's column canopy hid an earlier version placed at 0.62 × height) and MUST be large enough to read in a door close-up and recognisable at the home view.

**Roof steam** (`vents`: 2 on crew, planner and mechanic, 0 on the sentinel): sample up to 60 random points inside the footprint inset by 2.2 m, keep up to 10 that hit the roof (raycast), sort by height, take candidates at index `floor(n·(0.45 + 0.3·v))` for vent `v`. Each vent has 7 sprites (the dust texture, tint `#e9eef4`, render order 3, no depth write), phase offset `k/7 + 0.37·v`, life 2.6–3.2 s. Per frame: `ph = (t/life + offset) mod 1`, opacity `act · 0.7 · sin(π·ph)`, rise `0.3 + 2.8·ph` m, drift `+0.6·ph` m in x plus a small wobble (±0.25 m), scale `0.9 + 2.4·ph`.

**Sparks** (mechanic only, at the bay door centre `[3.75, 6.0]`): 14 additive sprites (a radial gradient white → `rgba(255,190,90,.9)` → transparent, tint `#ffa640`), origin `foot + n·0.7`, `y = 1.1`. Bursts every 0.75 s; a burst fires when `hash(k) > 0.3` (about 70 % of periods). Within a burst, `u ∈ [0,1)`, `tt = 0.75·u`; each spark has angle `±1.1 rad` about the normal, speed 2.4–5.0 m/s, upward speed 1.2–3.8 m/s, gravity `4.9·tt²` (g = 9.8), floor at y 0.05; opacity `act·(1 − u)`, scale `0.22 + 0.2·(1 − u)`. Everything is a function of `t` (hashes of the burst index), so it is deterministic.

**Radar dish** (sentinel only): see section 9.

### 5.7 Update policy

- `bldStatus` MUST be called only when a channel changed, the hover emphasis changed, or `act > 0` (operating buildings animate every frame; idle closed/open buildings cost nothing).
- Status MUST change only emissive intensities and colours, base colours, two uniforms, transforms and visibility. No material swaps, no `needsUpdate`, no shader recompiles after attach (`07-performance.md`).
- Because materials are per building, two buildings of the same kind MUST be able to show different states.

---

## 6. Animations

All building animations are **pure, deterministic functions** of a normalised time `t01 ∈ [0,1]` (construct, demolish, open) or of `(state, t)` (status): the same input always gives the same frame. This lets the world drive them from progress values, lets the Building Gallery loop and scrub them, and lets them run backwards (close = open reversed). They live in one block shared by the world and the gallery (`index.html:1664-1819`, exported as `bldanim.js`).

Notation: `clamp(x) = max(0, min(1, x))`; `smooth(k) = k²(3 − 2k)`; `easeOut(f) = 1 − (1 − f)²`.

### 6.1 Construct (`bldAnimBuild`, `index.html:1703`; effects `bldFxBuild`, `index.html:1695`)

Duration in the world: **8 s** (`CONS_S`). `p = t01`.

```
p:      0     .12 .14         .44  .48           .76 .78   .90   .96 .98  1
Base    [grow==]                                                         (0 → .14)
FacadeLower [grow===============]                                         (.12 → .48)
FacadeUpper/Upper            [grow==============]                          (.44 → .76)
Roof                                              [drop====]              (.78 → .96)
props                                                       [show-------] (p > .9)
scaffold  [rises ahead: scale.y = .05 + 1.5p (full at .63)----------][fade] (gone ~1)
lamps     [blink 1.25 Hz on every second scaffold corner------------]
slab      [visible------------------------------------------------]   (p < .98)
dust      [34 puffs released evenly 0 → .88; each lives 1.5 s]
```

Exact curves:

- `Base`: `f = clamp(p/0.14)`; `FacadeLower`: `f = clamp((p − 0.12)/0.36)`; `FacadeUpper` and `Upper`: `f = clamp((p − 0.44)/0.32)`. Each: `visible = f > 0`, `scale.y = rest.y · max(0.001, easeOut(f))`, position at rest (grows up from its own origin).
- `Roof`: `r = clamp((p − 0.78)/0.18)`; `visible = r > 0`; `y = rest + (1 − r²)·4` m (drops 4 m into place, accelerating).
- Props (non-part children): visible when `p > 0.9`.
- All parts opaque throughout.

Effects (`fx`, added to the building root next to the exterior):

- **Slab**: the footprint offset outward by 0.25 m, flat at y 0.02, `#6f6a63`, roughness 0.95, receives shadows; visible while `p < 0.98`.
- **Scaffold**: line segments on the footprint offset outward by 0.7 m, height `H = h + 1.2`; vertical posts every ~3 m along each edge (`n = max(1, round(len/3))`), horizontal ledgers every 1.6 m; colour `#ffb43a`, opacity 0.85. `scale.y = min(1, 0.05 + 1.5p)`; visible while `so > 0.001` where `so = 1` until `p = 0.9`, then `1 − (p − 0.9)/0.1`.
- **Lamps**: 0.28 m cubes, `#ffa020` (unlit), on every second scaffold corner at `H + 0.2`; lamp `i` visible when `so > 0` and `floor(p·dur·2.5 + i)` is even (dur = 8 s: toggles 2.5 times a second).
- **Dust**: 34 sprites (64 px radial gradient, `rgba(196,184,162,.9)` → `rgba(160,150,132,.45)` → transparent), on random points of the footprint edge, start heights 0.3 to `0.3 + h/2`, sizes 1.2–2.6 m, start times evenly from `p = 0` to `0.88`, life 1.5 s. Per puff: `age = (p − start)·dur`, `f = age/life`; visible for `0 ≤ f < 1`; position drifts ±0.3 m/s horizontally and rises 0.7 m/s; scale `size·(1 + 1.6f)`; opacity `0.85·sin(π·min(1, 1.3f))`.

### 6.2 Demolish (`bldAnimDemolish`, `index.html:1717`; effects `bldFxDemolish`, `index.html:1712`)

Duration in the world: **4 s** (`DEMO_S`). Seed `bldSeed(name) + 1`.

```
p:       0    .12 .2  .28 .32 .38  .48 .5    .64   .72 .8 .86 .88 .9    1
Roof     [cave in: drops 6 m, tilts][fade .2→.38]  hidden from .38
FacadeUp/Upper [sink======================](.12 → .48), fade in its last 40 %
FacadeLower        [sink======================](.28 → .64), fade in its last 40 %
Base                                 [sink=========](.5 → .8)
props    [visible] hidden from .25
rubble                 [shown .3 → .9; opaque to .72, then fades and sinks by .88]
dust     [40 puffs released .02 → .72; each lives 2.2 s, inward]
lip (world)                                              [fades .86 → 1]
```

Exact curves:

- `Roof`: `f = min(1, p/0.32)`; `y = rest − 6·f²`; `rotation.z = 0.12·f` rad; opacity `max(0.001, 1 − clamp((p − 0.2)/0.18))` (once `p > 0`); visible while `p < 0.38`.
- `FacadeUpper`/`Upper` (start `a = 0.12`) and `FacadeLower` (start `a = 0.28`): `f = clamp((p − a)/0.36)`; `scale.y = rest.y · max(0.001, 1 − f²)`; opacity `max(0.001, 1 − max(0, f − 0.6)/0.4)`; visible while `f < 1`.
- `Base`: `f = clamp((p − 0.5)/0.3)`; `scale.y = rest.y · max(0.001, 1 − f)`; opaque; visible while `f < 1`.
- Props: visible while `p < 0.25`.
- **Rubble**: one `InstancedMesh` of unit boxes, up to 48 instances placed by rejection sampling inside the footprint (up to 400 tries), size `s ∈ [0.4, 1.7]` with scale `(s, 0.6s, 0.8s)`, random rotation, `y = 0.25s`; colour `#5d5852`, roughness 1, casts shadows. Visible for `0.3 < p < 0.9`; opacity 1 until `p = 0.72`, then `1 − (p − 0.72)/0.16`; sinks `−(p − 0.72)·1.2` m after 0.72.
- **Dust**: 40 puffs, released from `p = 0.02` to `0.72`, sizes 2.2–4.6 m, life 2.2 s, start points pulled up to 60 % toward the centroid (inward), heights up to `0.3 + h/2`.
- The ground lip (world, not part of the module) fades over the last 14 %: `opacity = 0.6 · (p < 0.86 ? 1 : 1 − (p − 0.86)/0.14)`. The outline goes last.

### 6.3 Open and close (`bldAnimOpen`, `index.html:1678`)

The click-open reveals the interior as a top-down cutaway. `k = clamp(t01)`, `e = smooth(k)`.

| Part | Progress `f` | Motion | Visibility / opacity |
|---|---|---|---|
| `Roof` | `min(1, 1.25e)` | `y = rest + 6f` (lifts 6 m) | visible while `f < 0.999`; opacity `1 − f` while `0 < k < 1` |
| `Upper` (not under `Roof`) | `min(1, 1.1e)` | `y = rest + 3f` (lifts 3 m) | as above |
| `FacadeUpper` | `clamp((e − 0.15)·1.6)` | none | fades |
| `Base`, `FacadeLower` | — | stay | stay |

- In the world, a building's open amount `B.k` moves toward its target at `1/0.5 s` (**0.5 s**, linear in `k`, eased by `smooth` inside) (`bldTick`, `index.html:2064`). Close is the same function run back to 0.
- A building opens only when it is the one shown in the locked single-building view (`B === OPENB === LOCK.B`, the lock's fade not in its "out" phase, and not under construction or demolition). Only one building is open at a time. See `02-world.md` for the locked view and its fade.
- Transparency MUST be toggled only at the ends of the animation: `bldFade` sets `transparent = true, depthWrite = false` only when opacity drops below 0.999, and back at 1. During the move, opacity changes alone (no recompile, because the transparent variant is precompiled, `07-performance.md`).
- The Building Gallery plays Open and Close as 2 s clips; the world uses 0.5 s.

### 6.4 Status

Covered in section 5. In the gallery, the Status clip cycles closed → open → operating (each a hold plus a blend segment). The world blends over 0.6 s.

### 6.5 Reset

`bldAnimReset(ext, parts)`: every part visible, rest scale and position, `rotation.z = 0`, opaque; props visible. Called when construction or demolition ends or is cancelled.

### 6.6 Determinism and randomness

- Randomness MUST come from a seeded LCG (`bldRand(seed)`: `s = s·1664525 + 1013904223 mod 2³²`) and string seeds from `bldSeed(str)` (`h = h·31 + charCode`, starting at 7, unsigned 32-bit). Seeds are derived from the building's name, so the same building always builds the same scaffold, dust and rubble.
- The effect state at `t01` MUST NOT depend on previous frames.

---

## 7. World behaviour around buildings

### 7.1 The building object

Created by `newB(t, L, Z, inner)` (`index.html:2039`). Fields an implementation needs (see `06-data-model.md` for the full runtime model):

| Field | Meaning |
|---|---|
| `t`, `L`, `Z` | kind, layout (`LAYOUT` or `HL[t]`), crew (or null) |
| `x, z, r`, `placed` | placement (1 m grid, quarter turns) |
| `root`, `inner`, `ext`, `parts` | scene graph: root group, interior group, exterior clone, part list |
| `pick` | invisible extruded footprint, height `h`, for picking |
| `glow` | additive band `0.2…1.6 m` outside the footprint, y 0.04, hover/selection glow |
| `lip` | band `0.08…0.42 m` outside the footprint, y 0.035, role colour, opacity 0.6 |
| `lab` | DOM label |
| `tints`, `shell` | tinted materials with rest intensities; shell materials for the hover glow |
| `k` | open amount 0…1 |
| `cons`, `demo` | `{p, sv}` construction / `{p}` demolition progress, or null |
| `fx`, `sfx` | construction/demolition effects; status props |
| `st`, `need`, `sv`, `ti`, `stF` | status, needs list, status blend, hover emphasis, forced state (debug) |
| `h`, `span` | measured height; `max(2W, 2D) + 0.7` |

### 7.2 Placement rules (summary; UI in `02-world.md`)

- Positions snap to a **1 m grid**; rotation is in quarter turns (`R` turns 90°, `Shift+R` turns back).
- In user-built worlds two footprints MUST keep at least **1 m** apart (`WGAP = 1`); the polygon distance is checked (`polyDist`). The whole footprint MUST lie within the terrain (`|x|, |z| ≤ 150`).
- The demo world is laid out with 12–14 m clear between every pair of buildings (measured on the models, not the footprints). Demo positions: planner `(0, 32)`, sentinel `(−33, 32)`, mechanic `(34, 32)`, crews `crew (−26, −8)`, `box (26, −8)`, `site (−26, −57)`, `ceremony (26, −57)`, all at rotation 0.

### 7.3 Build order and unlocks

The builder's rows (`wbState`, `index.html:2156`):

| Kind | Unlocked when | Row state |
|---|---|---|
| planner | always | `next` until placed |
| sentinel | the Planner HQ is placed **and finished** (not under construction or demolition) | `locked` (sub-line "build the Planner HQ first") / `next` |
| mechanic | the Sentinel watch is placed and finished | `locked` / `next` |
| crew (each) | the Mechanic shop is placed and finished | `locked`; then the first unplaced crew is `next`, the rest `ready` |

- Unlocks MUST gate on the previous building being **finished**, not on its droid being trained.
- A loaded world MUST respect the order (`wCheck`, `index.html:2131`): `sentinel` requires `planner`, `mechanic` requires `sentinel`, any crew requires `mechanic`; otherwise it refuses to load with "the build order is planner, sentinel, mechanic, then crews".
- **Demolish protection** (`wbProt`, `index.html:2159`): the Planner HQ cannot be demolished while the Sentinel watch stands, the Sentinel watch while the Mechanic shop stands, the Mechanic shop while any crew building stands. The Demolish button is disabled with that reason as its tooltip.

### 7.4 Hover, selection and click

Per frame (`bldTick`, `index.html:2064`), with `pu = 0.5 + 0.5·sin(4·t)`:

| State | Glow band opacity | Tint emphasis `ti` (`hi`) | Shell emissive |
|---|---|---|---|
| hovered (not placing) | `0.6 + 0.3·pu` | `1.6 + 0.4·pu` | `0.1 + 0.06·pu` in the role colour |
| selected, open, or selected in the builder | 0.45 | 1.3 | 0 |
| neither | hidden | 1 | 0 |

- A click on a building (or selecting its crew, a seat, a droid in it, or its host chair) opens it in the locked view (`openBld`, `index.html:2088`). A building under construction or demolition MUST NOT open; a click toasts "<name> is still being built · NN%" or "<name> is being demolished".
- The hover tooltip (`bHover`, `index.html:2082`) shows the name in the role colour, the status line (5.2), a status sentence (`bStatus`: occupancy and work, construction percent and seconds left, training seconds left, or "empty · open it to train its planner"), and a hint ("click to open it").

### 7.5 Labels and the minimap (building content)

- A label floats at `(x, h + 1.2, z)`, shown when the building is placed, `k < 0.55`, not placing, not in the locked view, and on screen (more than 78 px below the top). Its opacity is `min(1, (0.55 − k)·6)`.
- Content: under construction `<name> · under construction · NN%` with a progress bar; demolishing `<name> · demolishing`; otherwise `[●] <name> · <short>` where short is `closed · needs …`, crew `members/seats · N working [· M silent]`, host `training · N s` / `empty` / `planner · <state>`.
- Minimap: real footprints; host buildings as a disc with `P`/`S`/`M`; crews by id (or initial if it does not fit); closed in `#6b7380`; operating adds a green dot `rgba(125,255,184, 0.6–1.0)` of radius `2.6 + 1.6·pz` at the footprint's top-right inset 4 px, `pz = 0.5 + 0.5·sin(ms/260)`.

---

## 8. Construction, training and demolition flows

### 8.1 Construction

```
 builder "Place" ─► ghost ─► click (valid) ─► placeB + consStart(B, 0)
                                               │  B.cons = {p: 0}
                                               │  fx = bldFxBuild(fp, h, seed(name), 8)
                                               ▼
                         every frame: p += dt / 8  ─► bldAnimBuild(ext, parts, p, fx)
                         every 2 s: save (build: p)
                         every 0.25 s: builder row bar "building NN%"
                                               │ p ≥ 1
                                               ▼
                                    consDone: clear fx, reset parts, toast, save
```

- Placing a new building MUST start construction (8 s). Moving an existing building MUST NOT.
- While under construction the building MUST NOT open, its crew MUST NOT be trained ("The room is still being built"), the host droid MUST NOT be trained ("The Planner HQ is still being built"), and it has no status (status props hidden).
- Progress MUST be visible in three places: the builder row (bar plus "building NN%"), the floating label (bar plus percent), and the tooltip ("under construction · NN% · S s").
- The builder row offers **Cancel** while under construction: it clears the effects, unplaces the building and toasts "Stopped building <name> · the site is clear".
- The world save records `build: p` (3 decimals) for a building under construction, saved at least every 2 s; loading resumes construction at that progress (`06-data-model.md`). Buildings in a loaded world without `build` (the demo, older saves) appear finished at once.
- Only real time drives construction; a debug flag MAY freeze it (`window.__HOLD`).
- For a crew building, the crew's `rise` follows `p` (clamped to `[0.02, 0.999]`) and becomes 1 when done; crew training is paused while `rise < 1`.
- Completion toasts guide the next step: crew "<id>'s building is finished · its crew moves in"; host "The <name> is finished · open it and train its <droid> · next: the Sentinel watch" (then "the Mechanic shop", then "the crew buildings").

### 8.2 Host training (one droid per host building)

Host buildings come **empty** when built by the user. The host droid is trained inside its building with the same look as crew member training.

- Training takes **12 s** (`TRAIN_S`). Command: **Train** (`T`) on the host's card when the building (or its chair) is selected.
- Train MUST be disabled (with the reason as tooltip, and a toast if invoked) when (`hWhy`, `index.html:1650`):
  - the building is not placed: "Build the <name> first";
  - it is under construction / being demolished;
  - **it already has its droid: "The <name> already has its <droid>: one per building"** (a host building holds a single droid; the button stays disabled while it is present);
  - its droid is already in training.
- The info panel shows a one-slot queue with the droid's icon (`★` planner, `◉` sentinel, `⚒` mechanic), seconds left and a progress bar; clicking the slot cancels ("Cancelled: the <name> stays empty").
- The host droid's model is visible only while trained. On completion: the droid appears with a floating "+1 <droid>" in `#5fd6ff`, toast "The <droid> is on duty in the <name>", and the building's status updates (open or operating).
- Saved as `staff[kind]`: 1 = trained, 0 = empty, a fraction in (0, 1) = training progress (saved at least every 2 s, resumed on load). Worlds without `staff` (the demo, older saves) load fully staffed for every placed host building.

### 8.3 Crew training (summary)

Crew members are trained in their crew building (the rooms and droids docs cover seats and roles): 12 s per member, one queue per crew, one seat reserved per queued member, CPU and memory reserved from the host's budget. The triage MUST take the office desk (seat 0); other roles take cubicles. Training is refused while the building is unplaced, under construction or being demolished, when no seat is free, when the role is triage and the crew already has one (member or queued), or when CPU/memory are insufficient. Member ids in the demo are placeholder box ids, not model or vendor selectors: the role alone selects a droid's model and paint.

### 8.4 Demolition with discharge

```
 builder "Demolish" ─► confirm button "Demolish · discharge N?" + "Keep"
        │ (N = crew member count, or 1 if the host droid is trained, else plain "Demolish?")
        ▼
 demoStart: discharge, close/deselect, B.demo = {p: 0}, fx = bldFxDemolish(fp, h, seed+1, 4)
        ▼
 every frame: p += dt / 4 ─► bldAnimDemolish(...) and the lip fade
        ▼ p ≥ 1
 demoDone: clear fx, unplace, save, toast "The <name> is gone[ · its crew waits, stopped, for a new building]"
```

- Demolish MUST ask for confirmation in place, stating how many droids it discharges.
- **Decided (product owner, 2026-12-05): in the product, discharge deletes each member's box and everything belonging to it, and demolish deletes the fleet.** The prototype only holds (stops) crew members, which is a placeholder. Demolish is normally used on an empty building, typically one still under construction, and needs no discharge. Discharge is the escape hatch for a building that still has droids, so its confirmation MUST say the boxes will be deleted. See doc 09 §11 Q6.
- **Crew building**: every member not silent becomes `held` (stopped), its activity text "discharged · its building is coming down"; the crew log records "building demolished · N members discharged and stopped". The crew and its members persist, unhoused; placing the building again rehouses them (held members count as present for status, 5.1).
- **Host building**: the droid leaves: a floating "discharged" in `#ff8a7a` over it, its trained flag and any training in progress are cleared (`staff[kind] = 0`).
- Demolition removes the building from the saved world immediately (a building being demolished is not written to the save).
- Only one building SHOULD be under construction or demolition at a time per user action; the reference allows several concurrently and each runs independently.

### 8.5 Building lifecycle (summary; formal state machine in `06-data-model.md`)

```
 unplaced ──place──► constructing ──8 s──► standing ──demolish──► demolishing ──4 s──► unplaced
    ▲                    │ cancel                │  ▲ move (ghost; no rebuild)
    └────────────────────┘                       └──┘
 standing: status ∈ {closed, open, operating};  open/closed view: k 0..1 (0.5 s), only in the locked view
```

---

## 9. The sentinel watch's radar dish

The sentinel watch's tower carries a radar dish modelled into the merged `Roof` mesh (no separate node). When operating, the dish MUST turn. It MUST be the model's own dish that turns: adding a second dish next to it is wrong (two dishes show).

### 9.1 What the model contains

In the sentinel exterior (building frame, measured at load): the tower head's cap is at y 10.48 m (`WallDark`, `tw_head`); the dish mast (`Metal`) runs 10.48–11.08 m; the dish bowl (`Pillar`, a cone of radius 1.25 m tilted back) and its feed (`Metal`) reach about 12.7 m; a separate beacon mast (`Metal`) at `(−0.5, 0.3)` carries the red beacon sphere (`LampR`, about 12.4–12.8 m). The tower's axis is the footprint centroid `(0, 0)`.

### 9.2 The split (`bldDishSplit`, `index.html:1765`)

At the first status build (the exterior already placed in its parent):

1. Compute the footprint centroid `(cx, cz)` (vertex average).
2. For every indexed mesh in the exterior, transform its vertices into the exterior's parent frame. Mark a vertex if `y > y0` and its horizontal distance from `(cx, cz)` is `< 3.5 m`. `y0 = 10.55` for the sentinel (`bldStatusOpts`: `dish: {y: 10.55}`), 7 cm above the tower head cap.
3. Triangles whose three vertices are all marked are **taken**; the rest are kept.
4. Keep only hits whose meshes share the first hit's parent node (`Roof`).
5. Create a group `StatusDish` under that node, positioned at the centroid (at y 0 of the parent frame), so its `rotation.y` turns about the tower axis.
6. For each mesh with taken triangles, build a new non-indexed geometry from the taken triangles (positions transformed by the mesh's local matrix, then minus the pivot; normals by the normal matrix; UVs copied), with the **same material** (so tint and status still drive it), copying shadow flags; add it to `StatusDish`. Replace the source mesh's geometry with a clone indexed by the kept triangles.
7. Return the group. Status then uses `fx.dish = {g: group, head: group, tip: null}` and sets `head.rotation.y = spin`.

What turns: the dish bowl, the feed, the upper part of the dish mast, the beacon mast and the red beacon. The tower head and the lower mast stay.

- The red beacon is a `LampR` material, so the lamp rule (5.4) darkens it when closed (emissive 0, base colour × 0.25) and blinks it when operating. A closed sentinel MUST NOT show a lit red tip.
- **Fallback**: if no triangle qualifies (a model without its own dish), build a dish: a mast (cylinder r 0.07–0.10, 1.3 m), a head 1.35 m up holding an open cone (r 1.05, depth 0.42, 22 segments) tilted back 0.35 rad, a feed rod and a red tip sphere (r 0.09, `#ff3b30`); metal `#c9d0d8` (metalness 0.55, roughness 0.35, double-sided); placed at the roof height found by a ray at the centroid. Its tip is visible when `lit > 0.5` and (`act < 0.5` or `sin(5t) > 0`). In the reference this fallback runs in the standalone Node test (no model), not in the world.
- A clean implementation SHOULD export the dish assembly as its own node (for example `Roof/Dish`, pivot on the tower axis) and rotate that node; the geometric split then becomes unnecessary. If the split is kept, it MUST run once per building, before the first render of the status, and MUST NOT allocate per frame.

---

## 10. The `bldanim.js` module

`reference/fleet/bldanim.js` (≈29 KB) is generated from the page's animation block plus the footprint helpers (`polyBox`, `polyOff`, `shapeOf`, `pinPoly`) and a `KINDS` table (footprints and doors from `LAYOUT`/`HL`). It is used by the Building Gallery and is the portable form of sections 5, 6 and 9. It MUST stay a pure function library: no world state, the only dependency is the `THREE` passed in (tested on three r146 and r160; colour space set via `colorSpace` on r152+, `encoding` before, so no deprecation warning).

It works as a classic `<script>` (`window.BldAnim`) or a CommonJS module. A kit is built once per `THREE` instance.

### 10.1 API (every call takes `THREE` first)

| Call | Returns / effect |
|---|---|
| `BldAnim.parts(THREE, group)` | the `parts` array (10.2) |
| `BldAnim.build(THREE, group, parts, t01, fx?)` | construction frame |
| `BldAnim.demolish(THREE, group, parts, t01, fx?)` | demolition frame |
| `BldAnim.open(THREE, group, parts, t01)` | open frame (close = decreasing t01) |
| `BldAnim.reset(THREE, group, parts)` | back to the built rest state |
| `BldAnim.fxBuild(THREE, fp, h, seed, dur)` | construction effects `{g, scaf, lamps, slab, dust, dur}`; add `fx.g` to `group`'s parent |
| `BldAnim.fxDemolish(THREE, fp, h, seed, dur)` | demolition effects `{g, rub, dust, dur}` |
| `BldAnim.fxDispose(THREE, fx)` | removes `fx.g` and disposes its sprite materials |
| `BldAnim.statusFx(THREE, group, kind, opts?)` | status props `sfx` for `"crew" | "planner" | "sentinel" | "mechanic"`; `group` MUST already sit in its parent (vents and the dish use rays); add `sfx.g` to the parent. `opts` may override `{fp, doors: [[x, z, w, h]], vents, sparks: [x, z], dish, seed}` |
| `BldAnim.status(THREE, group, parts, state, t, sfx?)` | applies `"closed" | "open" | "operating"` or a blend `{lit, act, shut, spin}`; call once before the first render (it compiles the window flicker in and records rest values) |
| `BldAnim.kinds` | the `KINDS` table |

Plain names `bldAnimBuild`, `bldAnimDemolish`, `bldAnimOpen` are exported too.

### 10.2 The `parts` contract

```
parts = [{ n:    "Base" | "FacadeLower" | "FacadeUpper" | "Upper" | "Roof",   // the exterior node's name
           o:    THREE.Object3D,   // the node
           y:    number,           // its rest position.y
           s:    THREE.Vector3,    // its rest scale (non-unit in the reference models)
           mats: [THREE.Material] }]  // every material under it (opacity fades act on these)
```

- Order: `Roof, Upper, FacadeUpper, FacadeLower, Base` (as found).
- `group` is the exterior root; its non-part children are props.
- Footprints are `[[x, z], …]` in `group`'s own frame.
- Materials MUST be per building (cloned) for independent states; the module mutates them.

---

## 11. Requirements checklist

| # | Requirement | Level |
|---|---|---|
| B1 | Four kinds; three singleton hosts; one building per crew | MUST |
| B2 | Exact footprints and doors as in 2.1; main door on `+z` | MUST |
| B3 | Exterior node names `Base`/`FacadeLower`, `FacadeUpper`, `Upper`, `Roof`; materials named per 3.3 | MUST |
| B4 | Materials cloned per building; tints from the role colour | MUST |
| B5 | Status rules exactly as 5.1; needs surfaced in label, tooltip, minimap | MUST |
| B6 | Status visuals as 5.2–5.6; 0.6 s real-clock transitions | MUST |
| B7 | No material swap or recompile for status, open, construct or demolish | MUST |
| B8 | Window flicker on vertical faces only | MUST |
| B9 | CLOSED plate on the shutter face, below any canopy, sized per 5.6 | MUST |
| B10 | Animations pure functions of `t01` with seeded randomness | MUST |
| B11 | Construct 8 s, demolish 4 s, open/close 0.5 s, curves per section 6 | MUST |
| B12 | Build order and demolish protection per 7.3 | MUST |
| B13 | Construction progress saved and resumed; host staff saved and resumed | MUST |
| B14 | One droid per host building; Train disabled while it is present or training | MUST |
| B15 | Demolish confirms with the discharge count; crew members held, host droid removed | MUST |
| B16 | Sentinel: the model's own dish turns; no second dish; beacon dark when closed | MUST |
| B17 | Dish exported as its own node in new models | SHOULD |
| B18 | Interiors hidden and their mixers paused while closed | MUST |
| B19 | `bldanim.js`-equivalent module shared by the world and the gallery | SHOULD |
| B20 | Legacy v5 crew room only in the gallery viewer | MAY |

---

## 12. Known flaws

1. **Dish split is geometric.** It relies on a height threshold (10.55 m, 7 cm above the tower head) and a 3.5 m radius; a remodelled sentinel can silently take the wrong triangles or none (then the fallback dish appears, possibly next to the model's own). The dish should be its own node.
2. **The dish turns its beacon mast with it.** The beacon sits on its own mast next to the dish; both are inside the split region, so the beacon orbits the tower axis. Acceptable visually, but not modelled intent.
3. **Plate texture is low resolution** (128 × 44 px canvas). At close range on a 2.7 m plate it is soft.
4. **The page and `bldanim.js` spin rates differ**: 1.5 rad/s (page accumulator) vs 1.4 rad/s (module default).
5. **Construction scaffold fades by visibility, not opacity**: between `p = 0.9` and 1 the `so` factor only gates visibility (`so > 0.001`), so the scaffold disappears at about `p = 1` rather than fading out.
6. **Concurrent construction/demolition** is not limited; several buildings can build at once.
7. **Crew training queue is not saved** in the world JSON (host training is); crew members come from placeholder data in the prototype.
8. **Steam vents can land on rooftop plant** rather than on a vent (random roof samples); there are no vent markers in the models.
9. **Status props are created lazily** the first time a building is closed-view and has a status; the first creation does a few raycasts and the dish split on the main thread (a few ms).
10. **Demo `box` crew is closed** because the placeholder data has no triage for it; this is correct behaviour but can look like a bug in demos.
11. **The sentinel's buttresses extend about 2.1 m past the footprint**, so two buildings at the 1 m minimum can visually touch.

## 13. Open questions

1. Should a building with an operating droid in a **held** state read as open (current) or show a distinct "stopped" look?
2. Should the CLOSED plate list what is needed (for example `NEEDS TRIAGE`) instead of a generic `CLOSED`?
3. Should host buildings in user worlds start staffed once the live fleet has a running host droid (live data) rather than empty?
4. Should demolishing a crew building also offer to remove the crew's members from the live fleet, or only stop them (current)?
5. Should construction time scale with building size (crew 38 × 30 m vs sentinel 13 × 12 m) rather than a flat 8 s?
6. Is a sound layer wanted for construct, demolish, sparks and the dish?
7. Should the v5 crew room be dropped from the gallery entirely?
