# 05: Rooms: building interiors, seats, spots and navigation

This document specifies the **inside** of every Fleet World building: the crew building (v6) where triage, builder and reviewer droids work, and the three host buildings (Planner HQ, Sentinel watch, Mechanic shop) where the planner, the sentinel and the mechanic live. It covers the layout data the page reads, how droids find their way through it, and the checks that keep it walkable.

Out of scope, documented elsewhere:
- droid models, clips, radii and behaviour states: `04-droids.md`. Droids are named **by role only** in this document. Vendor names have no visual effect; see the legacy-names table in `04-droids.md`.
- building exteriors, roofs, placement in the world, open and close animation, status lighting: the world and buildings docs.
- asset regeneration commands (Blender, export, atlases): `08-asset-pipeline.md`.

Wording: **MUST**, **SHOULD** and **MAY** are used as in RFC 2119. "Unverified" marks claims I could not check against a run or a file.

All paths are relative to `fleet-world/reference/` unless stated. Line numbers refer to `fleet/index.html` (the built page, 412 996 bytes) as copied into this branch.

---

## 1. Coordinate conventions (all interiors)

| Item | Convention |
|---|---|
| Axes | three.js room/building-local: **x** across, **z** toward the door (+z = front), **y** up. Blender scripts write (x, −z, y). |
| Origin | Centre of the bounding box, at ground level. |
| Floor top | `F = 0.2` m. Droids stand at y = 0.2. |
| Facing | `rotation.y = 0` faces +z (toward the door), `π` faces the back wall. A spot's facing is a `rotation.y` value. |
| Rects | Axis-aligned `[x0, x1, z0, z1]` in metres. |
| Polygons | Lists of `[x, z]`; `inner`/`interior` = the floor outline, `footprint` = that outline pushed out by the 0.35 m outer wall. |
| Building transform | Each building is a group that is placed anywhere on the terrain at a quarter turn (patch18). Droids keep working in **building-local** coordinates; the group carries position and rotation. |

---

## 2. The crew station standard (requirements from the product owner)

These were decided with the product owner (saved design memory, 2026-12-03 and 2026-12-04). They are requirements, not suggestions.

### 2.1 Roles and seats
- A crew building MUST hold exactly **10 seats**: seat index `i = 0..9`, shown to people as numbers **1..10**.
- Seat 0 (shown "1") is the **fleet manager's office**, a glass office for the crew's **one triage**. There MUST be at most one triage per crew building. A triage MUST NOT take a cubicle, and a non-triage MUST NOT take the office (`pickSeat`, `fleet/index.html:2606`; the refusal messages at line 2610).
- Seats 1..9 are **cubicles** for builders and reviewers (any mix).
- Every seat has a fixed **slot colour** (`SLOTS`, line 563):

| i | shown | name | hex |
|---|---|---|---|
| 0 | 1 | Red | `#ff4646` |
| 1 | 2 | Orange | `#ff8f1f` |
| 2 | 3 | Yellow | `#ffd400` |
| 3 | 4 | Lime | `#95f53a` |
| 4 | 5 | Mint | `#2cf5a6` |
| 5 | 6 | Cyan | `#27d4ff` |
| 6 | 7 | Blue | `#3e6bff` |
| 7 | 8 | Violet | `#9a5cff` |
| 8 | 9 | Magenta | `#ff40c8` |
| 9 | 10 | White | `#f2f4ff` |

- The slot colour MUST NOT appear on droid bodies or droid lights. It appears only on: the droid's name label, its floor ring/halo, the cubicle trim (`Seat0..Seat9` materials), the cubicle floor wash, the pod coil and head ring, the workbench lamp, and the floor seat number. Droids have their own fixed lights (see `04-droids.md`).

### 2.2 The standard workbench
- Every cubicle has the **standard workbench**: top at **0.90 m** above the floor, **1.20 × 0.60 m**, work point **0.14 m** in from the front edge. The model is `fleet/m/workbench.json` (+ `workbench_baseColor_1.webp`, `workbench_emissive_1.webp`).
- Asset origin: the **centre of its front edge on the floor**; the bench extends away from the droid and backs onto a wall.
- Bench clutter MUST keep clear of the top's centre, the back corners (where the builder hooks its feet) and the space over the shelf ends.
- Every role's Working clip MUST fit this bench with no penetration. Each role keeps its own **bench-edge standoff**: humanoids 0.37 m, builder 0.45 m (`ROLES[*].edge`, line 565). The builder also has an approach offset of 0.8 m (it climbs onto the bench; see `04-droids.md`).
- The page places the bench at `seat.bench`, `rotation.y = atan2(−n.x, −n.z)`, y = 0.2 (`deskFor`, lines 764–779). The office has no workbench: its desk is part of the room kit.
- The generator script is `bench/build/wbench.py` in the original working tree. It is not in `reference/room/`; see `08-asset-pipeline.md` for whether it was copied to `reference/pipeline/`. It also writes `workbench_boxes.json`, the obstacle boxes used by the bench penetration check.

### 2.3 Room rules
- All crew buildings MUST share **one layout**. Rooms are told apart by **colour** (`RoomTint`, a deep saturated room colour; pastels wash out) and by the **name sign** (back-left console and the exterior sign tower). Small prop variations per room come from **variants** (§3.9).
- Office/cubicle layout, so that neighbouring workers read as distinct.
- **Every cubicle has its own charging pod** (floor coil plus one mast at the back holding the charging head), where its droid sleeps. There are no shared pads. The product owner rejected 4 shared pads for 10 seats.
- Inside a cubicle the **bench is on the open side, by the aisle, and the pod is at the back**, so no droid walks through a sleep area to reach a desk.
- **Idle droids never idle in pods.** Idle spots MUST be outside every cubicle and the office, and at least 1.42 m from every pod centre (navcheck threshold `1.0 + 0.42`).
- A droid MUST NOT enter another droid's cubicle or the office. It enters only its own.
- Aisles MUST let **two builders pass side by side** without interleaving: 5.4 m clear between kerbs. A **0.3 m kerb** surrounds each cubicle.
- Droids MUST collide and route around each other. The builder's collision radius covers its legs: **1.25 m** (2.6 m across with margin). Humanoids use 0.42 m (`droidR`, line 2332).
- **At-a-glance status** from the far view:
  - a working droid's cubicle lights up: bright seat-colour trim plus a solid floor wash;
  - an occupied cubicle whose droid is not working glows faintly;
  - an empty cubicle is unlit;
  - the droid also gets a floor halo.

  See §3.10.
- Floors MUST read as a normal **office floor** (matte carpet tile or linoleum, dark neutral or warm), not steel. **Contrast with the droids matters most**: the droid paint is mid-to-light against floors of about `#0b1018`–`#2a3340`.
- Fleet World runs on **landscape** screens. Buildings SHOULD be landscape, about 1.25 wide-to-deep.
- v6 requirement: designed, non-rectangular footprints that use space better than v5's empty aisles.

### 2.4 Host chairs
- The planner, the sentinel and the mechanic are host-wide roles. Originally (patch16) they lived "in the centre", in a crew-room footprint split three ways: planner across the back half, mechanic front-left, sentinel front-right (`room/bridge.py`, "Flag bridge v4").
- That arrangement is **superseded** by patch18. Each chair now has **its own building**, sized to need rather than to crew-room size: Planner HQ, Sentinel watch, Mechanic shop (§4).
- Each host building holds exactly one droid. It comes empty, and its droid is trained in place (patch23).
- An implementer MUST build the patch18+ model (three separate host buildings). `bridge.py` and its layout are history only.

---

## 3. The v6 crew building

Source of truth: `room/layout6.py` (generator, 20 kB) → `room/out6/layout.json` (7.9 kB). The page embeds the same object as `var LAYOUT=` at `fleet/index.html:570`. An identical copy is at `buildings/m/v6/crew_room_layout.json` (verified equal). The models are `fleet/m/v6/crew_room.json` (interior) and `crew_room_ext.json` (exterior), built by `room/room6.py` and `room/exterior6.py`.

### 3.1 Key dimensions

| Quantity | Value | Source |
|---|---|---|
| Inner half extents `W`, `D` | 18.85 × 14.9 m (inner box 37.7 × 29.8) | layout.json |
| Page `ROOM` (incl. 0.35 m walls) | 38.4 × 30.5 m | patch18 line ~36 |
| Floor area inside `inner` | **919.7 m²** (28% less than v5's 1280 m²) | `floorArea` |
| Floor top `F` | 0.2 m | |
| Cubicle (inside walls) | `CW × CD` = 5.2 × 4.6 m | layout6.py |
| Kerb | 0.3 m, top at F+0.06, hazard lip | `KERB` |
| Row aisle clear width | 5.4 m between kerbs (`AISLE`); 6.0 m wall to wall | |
| Back aisle A0 | `WALLS_GAP + 0.3` = 6.3 m wall to wall (extra 0.3 m keeps watch spots clear of the facing cubicle mouths) | `A0_GAP` |
| Front aisle A1 | `WALLS_GAP + 0.9` = 6.9 m (props stand along the front wall; two builders must still pass with ≥ 5.2 m clear) | `A1_GAP` |
| Cubicle pitch | `CW + 0.8` = 6.0 m (0.8 m gap between neighbours, a column in each gap) | `PITCH` |
| Cubicle off a room wall | 0.2 m | `WALL_GAP` |
| Left column (apse, console, office) | `LCOL` = 8.0 m | |
| Apse projection behind the back wall | 1.6 m | `APSE` |
| Office depth | 6.6 m; office width = `LCOL − LOOP_W` = 4.8 m | |
| Loop corridor (office ↔ front row) | `LOOP_W` = 3.2 m | |
| Entrance pavilion | 14.0 × 5.6 m | `PAV_W`, `PAV_D` |
| Main door | centre x = 4.05, in the pavilion front wall z = 14.9, width 3.2 m | `doorX/doorZ/doorW` |
| Outer wall | 0.35 m thick | `EXT_T` |
| Interior wall heights | back walls 2.7 m, side walls 1.9 m, front walls 0.9 m (low, so the camera sees in) | `room6.py:102` |
| Cubicle partitions | back 1.25 m (+0.04 slot-colour cap), sides 1.05 m, front stub 1.05 m; thickness 0.08 m | `room6.py:194–220` |
| Columns | 6 square (half-size 0.2, height 2.3) in the cubicle gaps; 2 round (r 0.28, height 2.9) framing the pavilion | `columns` |

### 3.2 Plan

The ASCII plan below was generated from `out6/layout.json` at 0.5 m per character. Legend: `#` = a blocked `walls` rect; `,` = cubicle floor; `:` = office; `.` = open floor; blank = outside the building; `B` = workbench origin; `T` = triage stand; `P` = pod centre; digits = seat number as shown (0 = seat 10); `c/d/h/l` = console/desk/holo/look spots; `C` = console; `H` = holo table; `o` = holo dais (blocked only in variant mid A); `D` = door.

```
z\x  -18.85 ................................................................. +18.85
-14.7 ############....                          (apse: console bay, 8 x 1.6 m)
-13.7 ...####C####....
-13.2 ...............############################################################  back wall z=-13.3
-12.2 ....c..c.c.....##,,,,,,,,,###,,,,,,,,,###,,,,,,,,,###,,,,,,,,,###,,,,,,,,,#
-11.7 ...............##,,,,,,,P,###,,,,,,,P,###,,,,,,,P,###,,,,,,,P,###,,,,,,,P,#  back row: seats 2..6
-10.7 ...............##B,,,2,,,,###B,,,3,,,,###B,,,4,,,,###B,,,5,,,,###B,,,6,,,,#
 -8.7 ###............##,,,,,,,#####,,,,,,,#####,,,,,,,#####,,,,,,,#####,,,,,,,###  (stub walls in front of the pods)
 -8.2 ###............##.......#####.......#####.......#####.......#####.......###
 -7.7 ###.....l..................................................................  A0 back aisle (centre z=-5.35)
 -5.2 ..d......................................................................##
 -4.2 ........................l...................................l......l.....##
 -3.7 ..d........................................................................
 -2.7 ................########################............#######################
 -2.2 ######::##.....#########################...........########################  office back partition + door
 -1.2 ::::T::::#.....##,,,,,,,,,###,,,,,,,,,##...........##,,,,,,,,,###,,,,,,,,,#
 -0.7 :::::::::#.....##,,,,,,,P,###,,,,,,,P,##...........##,,,,,,,P,###,,,,,,,P,#  front row: seats 7,8 | link | 9,10
  0.3 ::#####::#.....##B,,,7,,,,###B,,,8,,,,##...........##B,,,9,,,,###B,,,0,,,,#
  0.8 ::###1#::#.....##,,,,,,,,,###,,,,,,,,,##...........##,,,,,,,,,###,,,,,,,,,#
  2.8 ##:::P:::#.....##.......#####.......####...........##.......#####.......###
  3.3 ####:::::#.................................................................  A1 front aisle (centre z=5.85)
  4.3 ##########...............................................................##
  6.8           ..........................................................l....##
  7.3           ..................l............................................##
  8.8           #.................###.##..........................##...####....###  front wall z=9.3
  9.8                                 ..................h........#               pavilion (commons)
 11.3                                 ##..............oooo......##
 12.3                                 ##..l...........ooHo..hl..##
 14.8                                 ###..#####...D....#.....####               main door x=4.05
          ^office x -18.85..-14.05      ^loop corridor x -14.05..-10.85   ^link aisle x 0.65..7.45
```

A schematic of the same plan:

```
 +-- APSE: console + fleet name sign --+
 | forecourt (open floor, desk spots)  |[ 2 ][ 3 ][ 4 ][ 5 ][ 6 ]   back row, open toward +z
 |                                     +------ A0 back aisle (6.3 m) -------------------+
 +-[office door]-+  loop  [ 7 ][ 8 ]   link aisle   [ 9 ][10 ]   front row, open toward +z
 | OFFICE (seat 1)| corr. |                (6.8 m)                                       |
 | triage, pod    | 3.2 m +------------- A1 front aisle (6.9 m) ------------------------+
 +----------------+       |         +--- PAVILION / commons 14 x 5.6 ---+
                          +---------+  holo table (variant A) on dais   +-----
                                    +-------------[ DOOR 3.2 m ]--------+
```

### 3.3 Polygons

`inner` (floor outline, clockwise as seen from above with +z down the screen):
```
(-18.85,-14.9) (-10.85,-14.9) (-10.85,-13.3) (18.85,-13.3) (18.85,9.3) (11.05,9.3)
(11.05,14.9) (-2.95,14.9) (-2.95,9.3) (-14.05,9.3) (-14.05,4.4) (-18.85,4.4)
```
`footprint` is the same outline pushed out by 0.35 m, for example `(-19.2,-15.25) … (-19.2,4.75)`. The exterior shell, the minimap and placement spacing all use it.

`FLOOR_RECTS` (floor meshes) and `OUTSIDE` (the parts of the bounding box outside the building, added to `walls`) come from `layout6.py:76–77`.

### 3.4 Cubicles

`cubes[k]` is the rect inside the cubicle walls, and `k + 1` is the cube id. Every cubicle **opens toward +z**. The page's watch spot assumes this.

| cube | seat i (shown) | centre (cx, cz) | rect |
|---|---|---|---|
| 1 | 1 (2) | −7.95, −10.8 | [−10.55, −5.35, −13.1, −8.5] |
| 2 | 2 (3) | −1.95, −10.8 | [−4.55, 0.65, …] |
| 3 | 3 (4) | 4.05, −10.8 | [1.45, 6.65, …] |
| 4 | 4 (5) | 10.05, −10.8 | [7.45, 12.65, …] |
| 5 | 5 (6) | 16.05, −10.8 | [13.45, 18.65, …] |
| 6 | 6 (7) | −7.95, 0.1 | [−10.55, −5.35, −2.2, 2.4] |
| 7 | 7 (8) | −1.95, 0.1 | [−4.55, 0.65, …] |
| 8 | 8 (9) | 10.05, 0.1 | [7.45, 12.65, …] |
| 9 | 9 (10) | 16.05, 0.1 | [13.45, 18.65, …] |

**Internals** (unchanged since v4), relative to the cubicle centre (cx, cz). Source: `cube_local`, `layout6.py:126`.

| Element | Position / size |
|---|---|
| Bench origin (`bench`) | (cx − 1.94, cz + 0.35). Front half, by the opening, backed onto the **left** wall. |
| Bench normal `n` | (1, 0). The droid stands at `bench + n·edge` and faces `atan2(−n.x, −n.z)` = −π/2 (toward −x). |
| Pod centre (`pod`) | (cx + 1.2, cz − 0.95), back right. `podFace = 0` (sleeps facing the door). |
| Pod geometry | plate r 1.0, coil rings 0.86–0.94 and 0.52–0.56 in the slot colour, 8 ticks at r 0.72 |
| Mast (`mast`) | (cx + 2.2, cz − 1.95), back-right corner. 2.35 m high, arm at 2.3 m to the head over the pod. The head ring is in the slot colour, with an LED strip on the mast. |
| Door point (`door`) | (cx − 0.4, cz + HCD + KERB + AISLE/2) = (cx − 0.4, cz + 5.3). The aisle point a droid aims for before entering. |
| Opening | x from cx − 2.6 to cx + 1.5 (4.1 m). A stub wall from cx + 1.5 to cx + 2.6 screens the pod alcove, with its end post LED in the slot colour. |
| Parts shelf | back-left corner, (cx − 2.52 … cx − 1.6) × (cz − 2.22 … cz − 1.75), 3 shelves |
| Pod alcove floor | a darker inset, x cx − 0.05 … cx + 2.56, z cz − 2.26 … cz + 0.2 |
| Threshold | a slot-colour strip across the opening |
| Floor seat number | the slot-colour digit at (cx − 1.95, cz + 1.75), 0.55 m (`deskFor`) |
| Blocked rects (`cube_rects`) | back wall + kerb, left wall + kerb, right wall + kerb, front stub + kerb (from cx + 1.5) |

### 3.5 The office (seat 0, triage)

| Element | Value |
|---|---|
| Rect (`deskZone`) | [−18.85, −14.05, −2.2, 4.4], 4.8 × 6.6 m; `cubeAt` returns −1 inside |
| Door (`officeDoor`) | [x −15.45, z −2.2, width 1.4], in the **back partition on A0** |
| Triage stand (`seats[0].bench`) | (−16.65, −1.14), `n = (0, −1)`. The work point is 0.37 m toward −z, and the triage faces +z toward the desk. |
| Desk | centre x −16.65, z −0.26 (`deskZ`), half-width 1.1. Monitors on the far side look back at the triage. Visitor chairs on the door side. |
| Triage board | on the back partition, left of the door, x −18.45 … −16.35. Cards readable through the front glass. |
| Pod / mast | (−15.95, 2.9) / (−15.95, 4.1), on the pod's axis by the front wall: a short straight arm |
| Other | low cabinet on the side wall, a plant at (−17.4, 3.85), a rug. Glass side against cube 6; a low front wall with a glass band. |
| Number label | `officeNum` (−15.45, 3.5) |
| Front band | `bandZ` 4.4. The building's front steps back in front of the office. |

### 3.6 Back-left: apse, console, sign

- The console centre is (`consoleX` −15.2, `consoleZ` −13.4). Its blocked rect is [−17.35, −13.05, −14.9, −13.4] (console plus side screens).
- The page puts the screen and the name sign at x = consoleX on the apse's back wall z = −D. The sign is a sprite at (0, 5.6, −D + 2.4) (line 730). The screen shows repo, seats, ready and PRs (`paintScreen`).
- A hazard apron runs along the console, plus corner variant racks/shelves at [−18.85, −17.35, −14.9, −14.0].

### 3.7 Pavilion (commons)

- Rect: x −2.95 … 11.05, z 9.3 … 14.9, centred on the link aisle. Main door at x 4.05, z 14.9.
- **Holo table** at (6.25, 12.1) on a dais of radius 0.95 and height 0.12. Its blocked rect (`holoWall`) is [5.3, 7.2, 11.15, 13.05]. It exists only in **variant mid A**; mid B shows a floor emblem on the dais instead.
- Props: vending row on the left wall, lounge on the right, a waiting bench left of the door, a bench facing the holo table, planters, and extinguishers at x = doorX ± 2.4.
- Spawn point for new or trained droids: (doorX, doorZ − 2.6) = (4.05, 12.3) (line 834).

### 3.8 Hall props

From `props()`, `layout6.py:177`. Format: `[kind, ox, oz, ux, uz, nx, nz, w, d]`, where o = the middle of the back on the wall line, u = along the wall, n = out into the room. Each prop rect is added to `walls`.

| Where | Props |
|---|---|
| Front row's back walls, facing A0 | lockers + vending, parts + planter, crates + cooler, kiosk + seat |
| Link aisle walls | info panel, extinguisher |
| Right ends of A0 / A1 | storage, maintenance (2.6 × 0.8) |
| A1 front wall | planter (west end), charger, planter |
| Pavilion | vendrow, lounge, seat, planter, seat |

Sizes are in the `SIZES` table: lockers 1.1×0.55, vending 0.9×0.55, parts 1.3×0.4, planter 1.4×0.5, crates 1.2×0.55, cooler 0.45×0.45, kiosk 0.6×0.5, seat 1.6×0.5, charger 0.8×0.45, extinguisher 0.42×0.3, infopanel 0.9×0.3.

### 3.9 Variants (per-room prop differences)

The page picks one variant per place from an FNV-1a hash `h` of the zone id (`fitRoom`, lines 746–755):

```
variant = { back:"AB"[h%2], side:"ABC"[(h>>>3)%3], front:"ABC"[(h>>>6)%3], mid:"AB"[(h>>>9)%2] }
```

Nodes named `v_<place>_<X>` that are direct children of the kit are shown only when they match.

| Place | A | B | C |
|---|---|---|---|
| side (forecourt side wall, centred at `SIDE_Z` −7.75) | coolant tanks | generator | planters |
| back (apse left corner) | racks | shelving with boxes | — |
| front (right end of A1 and the pavilion's right front corner) | crates | lockers | maintenance arm |
| mid (commons dais) | **holo table** (+ the `Holo` beam node) | floor emblem | — |

All variant footprints are blocked in `walls` **except** the holo table, which is blocked only in variant A. For that reason the nav field is cached **per variant key** (`NAVS.A` / `NAVS.B`, `navFor`, line 575), and holo spots are filtered out in variant B (`roomSpots`, line 2414).

### 3.10 Seat lighting, washes and pods (page side)

| Effect | Rule | Code |
|---|---|---|
| Cubicle trim (`Seat<i>` material) | emissive intensity target: working 3.2 + 0.5·sin(3.2t + i); occupied but not working 0.22; empty 0. Eased at rate 2.5/s. | `seatLight`, line 2474 |
| Floor wash | a plane over the cubicle rect (the office uses `deskZone`) at F + 0.012, soft-edged texture, slot colour. Opacity eases to 1 while working (×(0.5 + 0.08 sin)), else 0. | same |
| Droid halo | radius `droidR + 0.35`, slot colour, additive. Level: working 1 (pulsing), asleep 0.32, silent 0.25, else 0.45. | `workHalo`, line 2463 |
| Pod effect | slot-colour ring (0.5–0.98) plus beam (cyl. 0.18→0.8, 2.1 m). Visible only when **asleep, arrived, and within 0.3 m of the pod centre**. Pulses at 1.6 rad/s. | `podFx`, line 2549 |
| Bench lamp | the workbench `Lamp` material takes the slot colour, emissive 3 | `fitBench`, line 781 |
| Bench screen | `Screen` material: working and at the mark → 0.9 + 0.12·sin(13t) with random flicker, else 0.12 | `finishDroid` |
| Empty seat marker | green ring (`#5fce9b`), faint beam and "+" sprite at the stand point. Amber `#f7bd4e` when reserved. Clicking it trains a member. | `deskFor` |
| Room light | point light in the room colour (1.0, 40 m) at (0, 7, −5), plus a cool fill `#dfe8ff` (0.6) at (0, 8, 8) | line 732 |

### 3.11 Floors and materials (interior)

- The floor is `Floor`: carpet tile texture `floor5.png` (made by `room/mkfloor5.py`: 512 px = 4 m, 0.5 m tiles, 4 m seams) multiplied by `FLOOR_TINT` (0.0113, 0.0113, 0.0075), a warm charcoal (hue of `#1c1c16`) that renders at L* ≤ 12. The office uses `OfficeCarpet`, slightly warmer. Cubicle floors use `FloorFlat`.
- Page-recoloured materials: `RoomTint` → the room colour (trims, base strips, column bands, dais edge), `Seat0..9` → slot colours, `Holo` → additive room colour at 0.3 opacity.
- Floor contrast is measured by `room/lstar6.py`: the L* of the floor at fixed open-floor points in a review screenshot taken with `?cam=`. Target: floors around L* 12, droids clearly above. The exact acceptance threshold was not recorded (unverified).

---

## 4. Host building interiors

Generator: `room/host_buildings.py` (136 kB). Usage:
```
bl.sh -b --python host_buildings.py -- out_dir planner_hq|sentinel_watch|mechanic_shop [ext]
```
It writes `<name>.glb`, `<name>.blend` and `<name>_layout.json`. Passing `ext` builds the exterior instead. The shipped files are `fleet/m/host/<name>.json`, `<name>_ext.json`, `<name>_layout.json`. The page embeds the three layouts as `var HL={planner:…, sentinel:…, mechanic:…}` (line 1027). `BRIDGE` is an alias of `HL.planner`.

Common to all three:
- The interior outline is a polygon. Walls are 0.35 m thick outside it, with one door on the +z front (`DOOR_HW` 1.6). The page shows a roofless top-down cutaway when the building is open.
- Wall heights follow the outward normal: front 0.9, back 2.7, sides 1.9 (`wall_h`).
- Floors are generated in-script, dark and matte (`floor_tex`). Planner: navy-charcoal command carpet, base sRGB (32, 35, 47), 0.8 m tiles. Shop: dark sealed concrete (35, 33, 31), 1.0 m bays. Watch: dark matte charcoal tile (31, 33, 36), 0.8 m.
- Page-recoloured materials: `RoomTint`, `Seat0`, `Holo`, `FleetPanel0..3`, `MechanicTint` (`#3cff64`), `SentinelTint` (`#ff3030`), `Instrument0..7`.
- Each has a **charging pod** like the crew pod (`pod()`, line 767), with brass ticks and a 2.45 m mast.
- **Self-check** (`run_checks`, line 730) on a 0.1 m grid flood-filled from 1 m inside the door. Every stand point (work, pod, spots) MUST be:
  1. clear of the blocked rects at the droid's radius (with per-point skips: the bench rect for `work`, the dock for the sentinel's `pod`);
  2. reachable within ±3 cells of the flood;
  3. inside the outline;
  4. for the sentinel only: the point 1.3 m **behind** it (the trailing tentacles) MUST also be clear and inside.

  The script prints `CHECK <who> <point> ok|FAIL …` and `CHECKS FAILED n`. The review logs that survive (`room/outH/review/log*.txt` in the original tree) contain no CHECK lines, so the pass state of the shipped builds is **unverified** from the logs. I re-measured the clearances from the shipped layout JSON (§4.4).

### 4.1 Planner HQ (`planner_hq`): a T, 20 × 14 m, 217 m²

```
z=-7 +------------------- window band (night sky, far ships) ---------------------+
     | FLEET  FLEET   helm  telegraph  FLAG-1 sign  telegraph   FLEET   FLEET      |   command hall
     | STATUS STATUS (-1.6,-4.6)                                 STATUS  STATUS     |   20 x 7 m
     |  (-7.9) (-5.0)                                              (5.0)  (7.9)    |
     | comms  POD(-7.2,-2.0)                                   chart bench(7.6,-1.8)| <- planner works here
z= 0 +-----------+                                            +---------------------+
                 |     liaison consoles   WAR TABLE (0,3) r2.2|   war-room stem 11 x 7 m
                 |  drawers           sweep arm, Holo beam    | flags
z=+7             +------------------[ DOOR x=0 ]---------------+
```

| Field | Value |
|---|---|
| Interior | [(−10,−7),(10,−7),(10,0),(5.5,0),(5.5,7),(−5.5,7),(−5.5,0),(−10,0)] |
| door / doorIn | (0, 7) / (0, 5.8) |
| radius | 0.42 (the planner) |
| bench | {x 7.3, z −1.8, n (−1, 0), topY 1.1 (= F + 0.90), size 1.2 × 0.6}. Chart bench 0.60 (x) × 1.20 (z), its front edge lit in `Seat0` (brass), a navy standing mat. |
| workMark | (6.93, −1.8, rot π/2): 0.37 m standoff, facing +x into the bench |
| podMark / pod / mast | (−7.2, −2.0, rot 0) / (−7.2, −0.3) |
| spots (kind, x, z, rot, clip, [min, max] s) | window (1.4, −5.9, π, 8–16); helm (−1.6, −3.55, π, 6–12); telegraph (4.0, −3.6, π, 5–10); fleetStatus (−4.8, −5.8, π, 6–12); tableE (2.9, 1.0, −0.967, 6–12); tableSW (−2.5, 5.7, 2.395, 6–12); comms (−8.3, −2.4, −π/2, 5–10); liaison (1.9, 0.0, π, 5–10). All use clip `Idle`. |
| sweepAxis / tableR | (0, 3) / 2.2. The war table's sweep arm (node group `Sweep`) turns on this axis. The `Holo` group is the light column. |
| fleetPanels | 4 × [x, y 1.75, z −6.67, nx 0, nz 1] at x −7.9, −5.0, 5.0, 7.9. Each panel glows in the colour of one crew fleet (`fleetPanelMat`, line 1124, fleets in `ZONES` order). |
| walls | 32 rects |

Props that matter: the **window band** with leaning dark glass, a ledge console and a brass rail; the **FLAG-1 / FLEET COMMAND** sign box (brass and amber); the four **FLEET STATUS** panels; the helm and twin telegraphs; the **war table**, lit from inside, with 4 brass fleet markers at N/W/E/S, 8 hand-grips, a sweep arm and four **liaison consoles** (NW, W, E, NE); the chart bench; brass searchlights on pedestals aimed at the window; on the side walls a fire station, comms console, chart drawers, signal-flag locker, chart lockers and a lifebuoy; ensign poles by the door; deep red rugs with navy borders.

Page tints: `RoomTint` → brass emissive 0.8; `Seat0` → brass 1.2; `Holo` → brass additive 0.25. Code is at `buildBridge`, line ~1094. Brass is `BRASS` (planner lights `#ffb050` per `BT.planner`).

### 4.2 Sentinel watch (`sentinel_watch`): a hexagon, 12.7 × 11 m, 104.8 m²

```
              ___ instrument apse (3 back facets): 4 screens over 4 gauges ___
            /  Instrument0      Instrument1   Instrument2      Instrument3   \
           /           WORK (0,-3.7) hovering, facing the apse                \
  mast (-5.6,0)                                      DOCK (3.3,-0.9) r1.3, faces +x  mast (5.6,0)
           \  log printer + rack        sensor plot (0,0.9)    sensor cabinets  /
            \ (front-left facet)   survey spot (0,3.2)        (front-right)    /
             \___________________________[ DOOR (0,5.5) ]____________________/
```

| Field | Value |
|---|---|
| Interior | regular hexagon, apothem 5.5, side 6.351: [(−3.175,−5.5),(3.175,−5.5),(6.351,0),(3.175,5.5),(−3.175,5.5),(−6.351,0)] |
| door / doorIn | (0, 5.5) / (0, 3.7) |
| radius / clearR / trail / dockR | 1.3 / 1.4 / 1.3 / 1.3. The sentinel is a head-first squid hunter about 2.6 m long, tentacles trailing behind. It needs clearance 1.3 at its centre **and** 1.3 m behind it; 1.4 m is kept clear round the work spot and the dock. |
| hoverY | [1.4, 1.7], the hover height band |
| workMark | (0, −3.7, π): about 1.3 m out from the back facet, facing it |
| podMark | (3.3, −0.9, π/2), over the raised **hover dock** (2.6 m across, `SentinelTint` rim, dished centre, tentacle rests). It settles facing +x with the tentacles coiled behind. |
| spots | survey (0, 3.2, rot 0, 6–12 s); logs (−1.891, 2.925, −π/3, 5–10); sensors (1.761, 2.85, π/3, 5–10). All `Idle`. |
| instruments | 8 × [x, y, z, nx, nz]: screens 0..3 at y 2.0, gauges 4..7 at y 1.35, on facets 5, 0, 0, 1 |
| walls | 203 rects (the slanted facets are approximated by strips of small rects, `wall_rects_along`, step 0.25) |

Props: the **instrument wall** (cabinets 0.45 deep on the three back facets, screens with a trace grid, brass-bezelled gauges, lamps); sensor cabinets on the front-right facet; a **log printer** feeding paper strips on the front-left facet; a low sensor rack and cable trays (all low, so the floor stays clear for the tentacles); a floor hatch at (−3.1, 1.9); the **sensor plot**, a lit grid inlaid in the deck at (0, 0.9) with findings marked; listening masts at the side corners.

Page behaviour: `Instrument0..7` breathe in their base green (×(0.85 + 0.15 sin)). While **any critical finding is open** they turn red `rgb(1, .12, .1)` and pulse (×(1.1 + 0.9·max(0, sin(5t + 0.8i)))). Code: `chTick`, line 1137. The instruments are the "gauges and screens" that stand for the code-only sustainment instruments (crew roles brief).

### 4.3 Mechanic shop (`mechanic_shop`): an L, 14 × 12 m, 138 m²

```
z=-6 +--- pigeonholes(-4.6..-1.4)  BENCH(0,-5.7) top .90   tool wall(1.4..4.6) ---+
     |      orders spot                 WORK(0,-4.98)          toolWall spot      | crates
     | parts racks(-6.6..-4.0)                                                    |
     |           layout table(-2.4,-2.3)              droid lift(3.3,-2.0)        |   workshop 14 x 8 m
     | POD(-5.2,-0.3)    cart                                                     |
z= 2 +-----[ DOOR x=-3.75 ]------------------+   vehicle bay: gantry over chassis  |   bay wing 6.5 x 4 m
                                             |   drums                             |
z= 6                                         +---- roll-up shutter x 1.5..6.0 -----+
```

| Field | Value |
|---|---|
| Interior | [(−7,−6),(7,−6),(7,6),(0.5,6),(0.5,2),(−7,2)] |
| door / doorIn | (−3.75, 2.0) / (−3.75, 0.8). The door is on the workshop's front wall, **not** at x = 0. |
| bayDoor | {x0 1.5, x1 6.0, z 6.0}: the roll-up shutter on the bay wing. Status sparks are thrown here (patch27). |
| radius | 0.55. The mechanic is squat: 1.45 m tall, 1.1 m wide. |
| bench | {x 0, z −5.4, n (0, 1), topY 1.1, size 1.2 × 0.6, workIn 0.14}. The **standard bench** (top 0.90) on the back wall. |
| workMark | (0, −4.98, π): 0.42 m standoff, facing −z |
| podMark / mast | (−5.2, −0.3, 0) / (−6.45, 0.95) |
| spots | orders (−3.0, −4.9, π, 5–10); toolWall (3.0, −4.9, π, 4–8); parts (−5.3, −2.15, π, 4–8); layoutTable (−2.4, −1.0, π, 5–10); lift (3.3, −0.4, π, 5–10); gantry (3.75, 2.2, 0, 5–10). All `Idle`. |
| walls | 22 rects |

Props: the **workbench** with its top centre kept clear; **work-order pigeonholes**; a **tool wall** (pegboard, hung tools, tool chest); free-standing **parts racks** facing +z (3 shelves of boxes, a tinted kick); the **layout table** (a droid opened up, parts laid out); the **droid lift** platform with tinted corner posts; the **engine gantry** over a chassis stand inside a dashed hazard bay; crates, drums and a parts cart. `MechanicTint` (`#3cff64`) is on lips and edges.

### 4.4 Measured clearances (from the shipped layout JSON)

Measured with a small re-implementation of the clearance test against `walls`, run on `buildings/m/*_layout.json`.

| Building | Point | Clearance (m) | Needed |
|---|---|---|---|
| Planner HQ (r 0.42) | work | 0.37 | bench skipped |
| | pod | 1.50 | 0.42 |
| | spots | 0.58 – 0.90 | 0.42 |
| Mechanic shop (r 0.55) | work | 0.42 | bench skipped |
| | pod | 1.48 | 0.55 |
| | spots | 0.65 – 0.95 | 0.55 |
| Sentinel watch (r 1.3) | work | 1.35 | 1.3 |
| | pod | 0.00 | the dock is skipped; it hovers over it |
| | survey / logs / sensors | 2.51 / 1.59 / 1.59 | 1.3 |

All points lie inside their interior polygons.

### 4.5 Chair-droid routine inside a host building

Detail is in `04-droids.md`; only the room-facing parts are summarised here. The code is `chTick` (line 1137) for the mechanic and the sentinel, and `ldPlan` (line 1326) for the planner.

| State | Goal |
|---|---|
| working | `workMark` (the planner and the mechanic **run** there) |
| asleep | `podMark` |
| silent | stays where it is, plays Death (`mode "dead"`) |
| idle | a uniformly random spot from `spots`; waits `t[0] + rand·(t[1] − t[0])` s there, facing `rot`, then picks another |

- Paths come from `bridgePath(a, b, L)` (§5.3). Host buildings have one droid each, so there is **no inter-droid collision** inside them.
- Halo: a white `#eef3fa` circle under every chair droid. Its floor height is found by a downward raycast against the building kit every 0.3 s, so it sits on pod plates or the sentinel's dock.

---

## 5. Navigation

### 5.1 Data formats

**Crew building `layout.json`** (`room/out6/layout.json`; embedded as `LAYOUT`).

| Key | Type | Meaning |
|---|---|---|
| `W`, `D` | number | inner half extents; the nav grid spans −W..W × −D..D |
| `F` | number | floor top |
| `aisle`, `kerb` | number | 5.4, 0.3 |
| `seats[10]` | object | `i`, `kind` (`"desk"` / `"cube"`), `cube` (−1 = office, else 1..9), `cx`, `cz` (cubes only), `bench` [x, z], `n` [nx, nz], `pod` [x, z], `podFace`, `door` [x, z] (the aisle point in front), `mast` [x, z] |
| `cubes[9]` | rect | cubicle inside rects; index + 1 = cube id |
| `walls[83]` | rect | everything a droid's centre must keep its radius from: outside-the-building areas, cubicle walls + kerbs, columns, console, office partitions, desk, board, cabinet, plant, extinguishers, variant corners, hall props |
| `holo`, `holoWall` | [x, z], rect | holo table and its rect; blocked only in variant mid A |
| `spots[16]` | array | `[kind, x, z, face (rotation.y or null = any), clip ("work" / "idle"), weights {triage, reviewer, builder}, [tmin, tmax] s]` |
| `deskZone` | rect | the office (`cubeAt = −1`) |
| `deskZ`, `officeNum`, `bandZ` | | desk z, office number position, front of the office band |
| `consoleX`, `consoleZ` | | console centre |
| `aisleZ` | [−5.35, 5.85] | centres of A0 and A1 |
| `aisleX` | [4.05] | centre of the link aisle |
| `doorX`, `doorZ`, `doorW` | 4.05, 14.9, 3.2 | main door |
| `officeDoor` | [x, z, w] | [−15.45, −2.2, 1.4] |
| `colX`, `backZ`, `frontZ` | | −10.85, −13.3, 9.3 |
| `footprint`, `inner` | polygon | outer and inner wall lines |
| `floorArea` | m² | 919.7 |
| `columns` | [x, z, halfsize] | 8 columns (also present in walls) |
| `roofSign` | [cx, cy, z, w, h] | the exterior sign face (exterior doc) |

**Host building `<name>_layout.json`**.

| Key | Type | Meaning |
|---|---|---|
| `name`, `W`, `D`, `F` | | |
| `footprint`, `interior` | polygon | |
| `door`, `doorIn` | [x, z] | door on the wall line; a point 1.2–1.8 m inside |
| `radius` | number | the resident droid's clearance radius |
| `bench` | {x, z, n, topY, size, workIn?} | |
| `workMark`, `podMark` | [x, z, rotY] | |
| `pod`, `mast` | [x, z] | |
| `spots` | `[kind, x, z, rotY, clip, [tmin, tmax]]` | no weights: one droid per building |
| `walls` | rect[] | |
| Planner extras | `sweepAxis`, `tableR`, `fleetPanels` | |
| Sentinel extras | `dockR`, `clearR`, `trail`, `hoverY`, `instruments` | |
| Mechanic extras | `bayDoor` | |

### 5.2 Crew building: clearance field and A*

There is **no explicit node graph**. Navigation is a **grid field** plus A*, and the corridor structure is implicit in the walls.

```
          forecourt ── A0 back aisle (5 cubicle mouths on its north side) ──┐
              │            │                      │                         │
           office door   loop corridor 3.2 m   link aisle ~6.8 m       (A0 east end)
              │            │                      │
           OFFICE          └──── A1 front aisle (4 cubicle mouths on its north side)
                                                  │
                                              PAVILION ── DOOR
```

1. **Field** (`navFor`, line 575). The cell size is `NAVC = 0.25` m, giving 151 × 119 cells. For each cell centre it stores:
   - `clr`: the distance to the nearest `walls` rect (plus `holoWall` in variant A), capped by the distance to the bounding box;
   - `cube`: the value of `cubeAt` (0 floor, 1..9 cube, −1 office).

   The field is cached per variant key, `NAVS.A` / `NAVS.B`.
2. **Planner** (`navPlan(d, goal, hard)`, line 583). A* with 8 neighbours, diagonal cost 1.414, no corner cutting, and an octile heuristic. The cap is 20 000 expansions.
   - **Passable** cell: `clr ≥ droidR + 0.04`. Within 0.9 m of the start or goal, `clr > 0.12` is enough (so a droid can reach a bench or a pod).
   - **Cubicle rule**: a cell in another droid's cubicle (or the office, unless it is the droid's own seat) costs **1e5**. Such a cell is usable only to get out of a cubicle the droid is already in, because the start cell's cube is exempt. The in-code comment says "8x", but the code uses 1e5.
   - **Droids as obstacles**: discs of radius `pairR − 0.05` are blocked around other droids that are anchored, acting at a spot, or not moving. With `hard = 1`, moving droids within 3 m are also blocked. Cells within 0.7 m of the planner's own position are never blocked. A droid standing on the goal is ignored.
   - **Fallback**: if no path is found, plan again with `hard = 2` (ignore droids); the stall logic sorts out the rest.
   - **String-pulling**: from the current point, jump to the furthest cell reachable by a straight line sampled every 0.12 m through passable, non-foreign cells. The last waypoint is replaced by the exact goal.
3. **Radii**: `droidR` = 1.25 for the builder (only when role models are loaded) and 0.42 for the others. A fallen humanoid's body is a disc of r 0.95 centred 0.95 m ahead of its feet (`bodyC`, line 2353).

### 5.3 Host buildings: `bridgeNav` / `bridgePath`

Code: lines 1067–1090, added by patch18. The grid is 0.25 m over the bounding box.
- `clr` = 0 outside the `interior` polygon (`pinPoly`). Inside, it is the distance to the nearest polygon edge (`segD`) and to the `walls` rects.
- Cell cost:
  - 1 if `clr ≥ radius`;
  - 2 if tight but within 0.9 m of the start or goal (by a bench or a pod);
  - 25 if `clr > 0.18`;
  - impassable otherwise.
- A* with a cap of 60 000 expansions, then the same string-pulling, which accepts only cost-1 and cost-2 cells.
- If no path is found, the droid walks straight to the goal.

### 5.4 Seats, spots and idle choice (crew building)

**Stations** (`Z.stations`, line 735) mirror `LAYOUT.seats` and add `used` and `reserved`.

**Seat points** (`seatPts`, line 2486):
- `work` = bench + n·edge;
- `app` = bench + n·(edge + approach). The builder approaches 0.8 m further back, then climbs on;
- face = atan2(−n.x, −n.z).

**Goals by state** (`updateDroid`, line 2490 onward):

| State | Goal |
|---|---|
| working | `app`, then the bench phases |
| asleep | the pod, facing `podFace` |
| idle | a picked spot |
| silent | the death plan (§5.6) |
| held | no movement |

**Idle spot pick** (`pickSpot`, line 2419). These candidates are weighted by role:

| Candidate | Weight | Excluded when |
|---|---|---|
| Layout spots | `w[role]` (table below) | already taken (`by`); the spot the droid just left (`d.avoid`); the droid does not fit there (`fitsAt`: `clr ≥ droidR − 0.08`); a `desk` spot when the office's triage is absent, asleep or silent |
| **watch**: look in on a working teammate in a cubicle, from the aisle just outside its opening (never inside) | reviewer → builder 5, reviewer → other 2, triage 4, others 1 | the teammate already has a watcher |
| **own**: wait at its own bench's stand point | builder 5, triage 4, reviewer 2 | the droid just left it |

The watch spot is at x = cx − 0.6, z = cube front + kerb + 0.75 (1.45 for the builder), facing the teammate's work point. It is released if the teammate stops working.

The droid stays at the spot for `rand(t)` s, then waits 0.8–2.5 s and picks again.

Layout spots and their weights:

| kind | count | x, z | face | clip | triage / reviewer / builder | time (s) |
|---|---|---|---|---|---|---|
| console | 3 | (−16.5 / −15.2 / −13.9, −12.15) | π | work | 6 / 2 / 1 | 5–10 |
| desk | 2 | (−17.55, −3.5), (−17.55, −5.3): west of the office door, looking in over the partition | 0 | idle | 0 / 3 / 2 | 4–8 |
| holo (variant A only) | 2 | (8.5, 12.1), (6.25, 9.85) | −π/2, 0 | idle | 2 / 3 / 2 | 5–9 |
| look (at vending/cooler/lounge/vendrow/kiosk, 1.3 m off the prop) | 5 | (−6.75, −4.09), (11.25, −3.99), (14.8, −4.04), (−0.85, 12.1), (8.95, 12.1) | toward the prop | idle | 1 / 2 / 1 | 3–6 |
| look (free) | 4 | (−14.85, −7.75), (−4.75, 7.3), (0.65, 10.7), (15.45, 6.7) | any | idle | 1 / 1 / 1 | 2–4 |

Spot rules (layout6.py):
- no spot in a cubicle or the office, nor within 1.42 m of a pod;
- holo spots stand 1.3 m off the dais (2.25 m from the table centre), so a builder can stand there and others can pass.

### 5.5 Collision, steering and stall avoidance

**Steering** (`steer`, line 2341). Other droids within `pairR + 1.4` that are ahead of the droid (dot product > 0.15) bend its velocity sideways. Within `pairR + 0.15` and dead ahead (> 0.7), it slows to 0.3. It is marked `follow` when the droid in front moves the same way; following does not count as stalling.

**No swerving into foreign cubicles** (patch16b §2):
- `offCube(d, x, z)` is true if (x, z) is in a cubicle or office that is not the droid's own, **and** it is either a different one from the one the droid is in, or deeper into it.
- Steps, yield sidesteps and collision pushes that would make `offCube` true are refused.
- Inside a foreign cubicle, a droid may only move out of it.

**Stall watch** (lines 2519–2531):
1. No progress (≥ 0.1 m closer) toward the current waypoint for **1.6 s** (except while following) counts as a stall.
2. An idle droid that stalls twice gives up the spot and waits 0.4–1.2 s.
3. Otherwise:
   - **shoo**: idle droids within `rA + rB + 0.9` ahead drop their spots;
   - **face-off**: if another stalled, unanchored droid is within `rA + rB + 0.8`, the one with **lower priority** yields. Priority is idle 0 < asleep 1 < working 2; on a tie, the later droid in `DROIDS` yields. The yielding droid sidesteps perpendicular (whichever side has more free wall-free steps) at 0.8 m/s for 1 s and waits 0.6 s;
   - **re-plan** with `hard = 1`.

**Collision resolution** (`collide`, line 2438):
- Up to **6 relaxation passes**, stopping after pass 3 once the deepest non-anchored overlap is under **2 mm** (`COLPEN`).
- Pairs: two anchored droids never push each other. Anchored means on the bench, silent, held, or arrived at a work or sleep mark.
- Push shares:
  - an anchored droid takes 0, so the other takes all;
  - idle vs non-idle is 0.85 / 0.15 (the idle droid gives way);
  - otherwise 0.5 / 0.5.
- If one side's push fails `pushOk` (wall or foreign cubicle), the other takes the whole push.
- A lone mover that cannot go straight back slides along the contact: it tries rotated directions (1, ±1) and (0, ±1.5).
- **Walls**: each non-anchored droid's circle (`droidR − 0.08`) is pushed out of every rect and clamped to the box.

### 5.6 Death placement (patch16b §1, `deathPlan`, line 2359)

The v6 room's corridors are narrow enough that a fallen body can cut it in two:
- a fallen reviewer is about 1.9 m long, and a dead builder about 2.5 m across;
- builders are 2.6 m across.

So a droid that goes **silent** on the floor first stumbles (at 0.7 m/s, up to 2 m) to a spot and facing that keep every corridor passable.

1. **Base**: the cells where a builder fits (`clr ≥ 1.35`), excluding the dying droid's own cubicle and the floor within `r + 1.35` of other fallen bodies.
2. **good(c)**: a 3 × 3 block of base cells not under the body footprint. A way through MUST be three cells wide, so no squeeze through a single strip of the 25 cm grid counts.
3. Flood-fill the good cells and record the largest region and the total. For each candidate, mark the body footprint (radius `body + 1.35`) and flood again. The **cut** is the floor lost beyond the footprint itself.
4. **Candidates**:
   - positions: rings at 0, 0.5, 1, 1.5 and 2 m (16 per ring), each reachable by a straight stumble over open floor not into a foreign cubicle, and clear of anchored droids;
   - for humanoids, 24 facings in 15° steps from the current one, and the 2.2 m ray ahead (where the body will lie) MUST be open floor, clear of other cubicles and droids;
   - score = stumble distance × 2 + 0.04 per facing step, + 100 if the cut is more than 6 cells.
5. The first candidate with a cut of ≤ 6 cells wins. At most 2000 are evaluated. If none is acceptable, the droid falls in place with `deathFacing`.

The builder falls in place (no facing). A humanoid turns to the chosen facing, then plays Death. Afterwards, `bodyC` puts its collision disc where the body lies.

> Observation (inferred, not tested): the 3.2 m loop corridor has builder-passable centre cells (`clr ≥ 1.35`) only about 0.5 m wide. That is fewer than 3 cells, so `good()` treats it as impassable. `deathPlan` therefore sees the room as a **tree**, which matches patch16b's "tree of corridors" wording, while `navcheck5.py` (r 1.29) and `navPlan` (r 1.29) do route builders through the loop.

### 5.7 Lessons learned (each MUST be kept)

| Lesson | Symptom before the fix | Rule | Where |
|---|---|---|---|
| **Death placement** | A droid fell where it stood and blocked a corridor for every builder | Plan the fall so the body cuts nothing off (§5.6) | patch16b §1 |
| **Cubicle guard** | A builder hugging A0's south edge swerved into an open cubicle mouth and slid inside until the front stub pinned it ("own N in N−2" at z −9.0) | Steering, sidesteps and pushes MUST NOT enter a foreign cubicle; inside one, only move out | patch16b §2, `offCube` |
| **Spot filter** | Builders walked at spots they could not fit (console spots 0.6 m from the console, look spots 0.75–0.95 m from props) until the stall logic gave up. This was most of the remaining stalls; v5 had the same flaw at 14 of its 21 spots. | Offer a spot only if `clr ≥ droidR − 0.08` at it, the same radius as the wall push | patch16b §3, `fitsAt` |
| **Collide passes** | 3 fixed passes left about 1 cm of overlap at wall corners (gap ratio 0.99) | Up to 6 passes with early exit below 2 mm | patch16b §4 |
| Holo per variant | Droids avoided a table that was not there, or walked into one that was | Nav field per variant key; holo spots only in variant A | `navFor`, `roomSpots` |
| Never through sleep areas | — | Bench by the opening, pod at the back; no idle spots near pods | v4 rule |
| Pods not shared | — | One pod per seat | v3 rule (patch5) |
| Watch from outside | Watchers stepped into the cubicle | The watch spot sits in the aisle, kerb + 0.75 (builder 1.45) in front of the opening; A0 got +0.3 m for it | `pickSpot`, `A0_GAP` |
| Builder radius covers legs | Legs clipped through walls and other droids | `droidR = 1.25` everywhere (nav, collide, spots, aisles ≥ 2 × 2.6 m) | `droidR` |

---

## 6. Checks

### 6.1 Static layout check: `room/navcheck5.py`

```
python3 room/navcheck5.py room/out6/layout.json [doorX ...]
```

It mirrors the page's field (0.25 m cells, the walls plus `holoWall`, i.e. the stricter variant A) and runs Dijkstra. For each seat it measures:
- entry (doorX, D − 0.4) → the seat's door point, for r 0.46 and for a builder at r 1.29;
- the seat door → the work point (bench + 0.55·n) inside its own cube;
- the seat door → the pod.

For each spot it checks reachability at both radii, clearance (≥ 0.42), that the spot is not in a cube or the office, and its distance to the nearest pod (≥ 1.42).

Extra `doorX` arguments compare candidate door positions.

Result on the shipped `out6/layout.json` (run for this spec): **`problems: 0`**.

| Seat (shown) | entry → door, r 0.46 / r 1.29 (m) | door → bench | door → pod |
|---|---|---|---|
| 1 (office) | 29.1 / 31.5 | 1.9 | 6.6 |
| 2 | 29.3 / 30.1 | 5.4 | 6.9 |
| 3 | 23.3 / 24.1 | 5.4 | 6.9 |
| 4 | 20.1 / 20.1 | 5.4 | 6.9 |
| 5 | 22.8 / 23.6 | 5.4 | 6.9 |
| 6 | 28.8 / 29.6 | 5.4 | 6.9 |
| 7 | 16.0 / 16.6 | 5.4 | 6.9 |
| 8 | 11.6 / 11.6 | 5.4 | 6.9 |
| 9 | 11.4 / 12.2 | 5.4 | 6.9 |
| 10 | 17.2 / 18.2 | 5.4 | 6.9 |

Spot clearances range from 1.18 m (holo north) to 3.02 m. The nearest pod is 3.14 m away (a look spot at A0).

**Caveat**: navcheck's spot clearance threshold (0.42) is the humanoid one. A builder needs 1.17 (`1.25 − 0.08`). The page's `fitsAt` handles this per droid, so some spots, such as holo north at 1.18, are only just builder-legal.

The implementer SHOULD port this check to CI against whatever layout file crew ships.

### 6.2 Host building self-check

See §4 (`run_checks`, at build time inside Blender). A new or changed host building MUST print `CHECKS FAILED 0`.

### 6.3 Live simulation and stress check: `fleet/mktest.py`

```
cd fleet && python3 mktest.py                       # writes test.html from index.html
python3 -m http.server --bind 127.0.0.1 8776         # then open test.html with the query below
```

| Query | Effect |
|---|---|
| `?sub=N&dt=s` | N fixed sim steps of `dt` s per frame (default 1 × 0.05): accelerated simulation |
| `?stress=1` | fills every crew room to 10 (extra members alternate builder / reviewer) and reshuffles every non-silent droid's state every 15 simulated s: 40% working, 35% idle, 25% asleep |
| `?stress=1&allsleep=1` | on step 2, puts everyone to sleep (tests pod routing) |
| `?hover=<box>` | forces the hover glow on that droid |

The green overlay (updated every 50 steps) reports:
- **worst gap ratio**: the minimum over pairs of centre distance ÷ `pairR`, after the first 5 s. 1.00 means no overlap; the failure before patch16b was 0.99;
- **steps in another's bay**: a droid's centre and four ±0.5 m probes all in a cube that is not its own. Target 0;
- **3 s windows walking without getting anywhere**: moved under 0.4 m in 3 s while moving. Logs up to 10 with the nearest droid;
- **seconds spent per activity** (spot kinds).

There is also a JS error box.

Acceptance targets used during the prototype (from the patch notes; the exact final numbers were **not recorded**, so they are unverified):
- gap ratio ≥ 0.995;
- 0 bay intrusions;
- stalls rare and transient.

Screenshots: headless Chrome with SwiftShader (see `08-asset-pipeline.md`), e.g. `--virtual-time-budget=30000 --screenshot=… "http://127.0.0.1:8776/test.html?stress=1&sub=4"`.

### 6.4 Visual review of interiors

- `room/mkview6.py` builds `room/view6/index.html`: the page with the v6 layout and kit, plus `?cam=px,py,pz,tx,ty,tz` (room-relative), `?clean`, `?nobridge`, `?probe=x,z` (lists the meshes at a point) and `?ext=lift,fade`.
- `room/lstar6.py img.png px py pz tx ty tz [boxes]` prints the floor L* at fixed points and the L* of droid pixels.
- Every review loop MUST follow the critical-visual-review standard: several angles and close-ups, list the remaining flaws, never declare it done.

---

## 7. History (why v6 looks like this)

| Version | Script | Shape | Change |
|---|---|---|---|
| v1 | `room_v1.py` | 10 seats, 5 per side wall | first standard room |
| v2 | `room_v2.py` | 15 × 24 m, cubicles | cubicles, variants |
| v3 | `room.py` | 18 × 24 m | cubicles 1.5 m deeper, a pod per seat |
| v4 | `room4.py`, `layout.py` | front desk + 3 × 3 grid | triage desk, grid A* nav, Sleep |
| v5 | `room5.py`, `layout5.py` | landscape 40 × 32 m, 1280 m² | left column (console, office, commons), three vertical aisles |
| **v6** | `room6.py`, `layout6.py` | designed L/T building, 919.7 m² | apse, 5 + 4 cubicles, link aisle, loop corridor, glass office, pavilion |

The original layouts were drawn as a 3 × 3 grid (v4/v5). Two cubicles were removed from v6's front row to make the **link aisle**, and the entrance moved into the **pavilion** on the link's axis.

---

## 8. Known flaws and open questions

1. **Stale comment**: `navPlan` says foreign cubicles "cost 8x", but the code is 1e5 (effectively forbidden). Keep the code's behaviour.
2. **Dead code**: `POD_X`, `laneX`, `frontZ`, `route` and `legalX` (lines 2334–2340) are v3/v4 leftovers, superseded by `navPlan`. An implementer SHOULD NOT port them. `Z.obs` is always empty.
3. **navcheck mismatch**: navcheck5 checks spot clearance at humanoid radius only, and always includes the holo rect. It SHOULD gain a builder-radius spot column and a per-variant run.
4. **Loop corridor vs deathPlan**: see the observation in §5.6. Decide whether the loop SHOULD count as builder-passable for death placement (a wider `LOOP_W`, or a 2-cell `good()`).
5. **Office reachable only from A0**: seat 1 is the second-farthest seat from the door (29.1 m). Acceptable, but noted.
6. **Host self-check logs not kept**: the pass state of the shipped host builds is unverified (§4). Re-run on regeneration.
7. **Stress numbers not recorded**: the final gap ratio and stall counts for v6 under `?stress=1` are unverified. Run them and record a baseline in CI.
8. **Sentinel walls**: 203 small rects. The nav cost is fine at 0.25 m cells, but a polygon-based wall representation MAY be cleaner.
9. **Host buildings have no collision between droids** (one each). If crew ever puts visitors in host buildings, they need the crew-room collision code.
10. **Open question**: should a crew building hold more than one triage, or more than 10 seats? The current product-owner standard says no (both MUST stay fixed).
11. **Open question**: where should the slot colours, `RoomTint` and room colours live in crew's data model (per fleet, per seat)? See the crew-integration docs.
12. **Open question**: should layouts be data files served by crew (`layout.json` per building type) or embedded in the page, as the prototype does? Recommendation: ship them as static JSON next to the models, versioned with them.
