# Fleet World: the implementer's choices (#932)

Every place the spec (fleet-world/spec, docs 01–10) left two ways open, or
where the product owner's decisions (doc 09 §11) needed a concrete shape, and
which way this implementation went. "A" is what was built.

## Build and structure

1. **Modules.** A: plain script fragments under `src/world/`, concatenated by
   `build.sh` in `MODULES` order inside one `"use strict"` closure, after
   app.js. B: ES modules with imports. A keeps the prototype's proven code
   paths (shared mutable state between the scene, the nav and the HUD) intact,
   needs no bundler, and builds byte-for-byte deterministically. Lint
   (no-undef over the concatenation) stands in for the import graph.
2. **One page, one HUD.** A: the world page is app.js's own HUD (`body.html`,
   `style.css`, `app.js`) with the 2D canvas swapped for the 3D world
   (`window.FLEETWORLD` before app.js is the flag, `WORLDPAGE`). B: the
   prototype's own console. A keeps main's HUD (RTS console, right dock,
   Messages, Host/Crew/Credentials/Repos/Jobs tabs, chairs, Needs you) as the
   one source of truth; the prototype's console, first-steps panel and host
   training panel were dropped, not ported.
3. **Vendor.** A: three r146 + GLTFLoader + SkeletonUtils served from
   `vendor/three/` beside the page (was `world/vendor/three/`, see 23). B: inlined into the page. A keeps the
   page at 1.4 MB and lets the browser cache the 730 KB of three.
4. **Assets.** A: real `.glb` + `.webp` in `assets/` (was `world/assets/`, see 23), role-named, listed
   in the page (`WORLD_MANIFEST`) and in `assets/manifest.json`
   (`{"ver", "assets": [{"name", "bytes", "sha256"}]}`, the collector's
   allowlist) with byte sizes and sha256. Fetched once at startup with a byte progress bar, kept in
   memory, stored in Cache Storage `fleetworld-<ver>` (ver = hash of the
   manifest). B: base64 JSON as the prototype shipped. Doc 08 §14 Q1.
5. **Fonts under the CSP.** The world page is served with `default-src
   'self'` (WORLD_API.md), which refuses index.html's `data:` @font-face. A:
   the same woff2 files inlined as base64 and registered with the FontFace API
   from bytes (`worldfonts` in build.sh): nothing is fetched, so no CSP rule
   applies. B: ask the collector for `font-src data:`. A needs no backend change.
5b. **Meshopt under the CSP.** The models were meshopt-compressed; the decoder
   is WASM, which the CSP refuses (no `'wasm-unsafe-eval'`). A: decode once at
   vendor time (`world/dev/demesh.cjs`), ship plain glTF buffers, drop the
   decoder: 2.8 MB → 5.4 MB of models, fetched once and kept in Cache Storage.
   B: the collector adds `'wasm-unsafe-eval'` to `script-src` and the page
   ships compressed. A works under the CSP as served; B halves the first load
   and is a one-word backend change (asked for in the report).

## Levels and selection

6. **Levels.** world → building → member. World = FLEET_ID "" with the HUD
   over every project fleet's members (`FLEETWORLD.hostSnapshot`); building =
   FLEET_ID the fleet (the Call HUD, locked view); member = `#/m/<box>` (the
   Cell HUD) with the live 3D portrait in the Cell's frame. Esc is one level
   up. A chair's building (planner HQ, sentinel, mechanic) is a selection kind
   of its own (`hostb`) so its chair member can be a member level too.
7. **Minimap.** A: the world's minimap draws into the Call's `#callmap`; the
   Call's 2D seat grid is not drawn on the world page. Click a building on the
   map to open it.
8. **Seat click.** A: an empty seat opens the building's Crew tab (crew's own
   add-member form trains into it) in LIVE; in the sandbox it is a simulated
   12 s training. B: a world-only train dialog. A keeps one place that writes
   rosters.

## Data

9. **Polling.** `/api/world/state` 15 s; the training queue 30 s; the
   sentinel's findings 60 s; the layout 60 s with its etag. Two failures in a
   row set STALE: droids hold their pose, the world desaturates, the badge says
   STALE. 401 shows "unauthorized".
10. **No world routes.** A: when `/api/world/state` answers 404 the state is
    built from `/api/fleets` + each fleet's `/api/fleet` (older collectors
    still draw a world, without chairs' extras or the layout). B: refuse to run.
11. **Behaviour mapping.** The collector's `behaviour` and `plate` when the
    unit carries them; otherwise doc 09 §3.3 in `behaviour(u)` (working / idle /
    asleep / silent / held / training) with the served reason as the plate. Vendor never changes a droid: role picks the body.
12. **Status.** A crew building is OPEN when it has a triage, a builder and a
    reviewer staffed (silent and held still count as staffed: the seat is
    filled, the plate says why it is not working); CLOSED with the missing
    roles named ("needs triage") otherwise, and CLOSED "needs one repository"
    when the fleet has 0 or 2+ repos. OPERATING when one is working. Chairs:
    CLOSED when the chair has no member. Doc 03 Q2: the plate names what is
    needed (A) rather than a bare CLOSED.
13. **Seats.** Fixed 10 (triage desk + 9 cubicles). The collector assigns
    them (WORLD_API.md decision 2): a unit's `seat` is where its droid sits,
    `null` is overflow; a layout PUT carries back exactly the seats it read.
    The sandbox assigns its own (`demoDecorate`, the collector's rule). Members past 10 are listed in the HUD but not drawn
    (the room plate says "N/10 seats"); a training member reserves its seat
    and shows its phase over it.
14. **Layout writes.** PUT only when the document changed, with If-Match; 409
    reloads and re-applies. Buildings whose fleet is gone are kept aside and
    written back unchanged (not dropped). Construction is presentational: a
    building whose `built_at` is under 8 s old is animated.
15. **Demolish / discharge.** Behind a typed-name prompt. Demolish = POST
    `/api/world/demolish` (every member discharged, then the fleet removed),
    then the demolish animation; host buildings demolish in reverse build
    order. Discharge = POST `/api/world/discharge` for one box (`K` in the
    Cell console).
16. **Host-wide commands.** At the world level Start / Stop / Wake go to
    POST `/api/world/command` (`start-all`, `stop-all`, `wake-silent`, chairs
    included; Stop asks first). Up / Down at the world level are the host's
    `up-all` / `down-all` jobs (superseded by 28).
17. **Chair training.** Superseded by 29: in LIVE it is the training queue's
    chair item, which runs the `chair-init` host job; the sandbox simulates it.

## Demo sandbox

18. **Sandbox, not a mode switch.** A: "Load demo host" (and `?demo=1`, and
    file://) swaps every same-origin `/api/*` GET for a bundled dataset
    (`demo.js`, seed 4106040100) through a fetch wrapper; every non-GET answers
    403 `{"error":"demo: nothing was sent"}` with a toast. The layout lives in
    localStorage `fleetworld.demo.v1` and is never PUT. "Leave demo" returns to
    the live world as it was. B: a separate demo build. Decided by the product
    owner (doc 02 Q5).

## Performance (doc 07)

19. Fixed light pool, programs warmed behind the loader (`bPrecompile` at 6 s
    and 16 s, and before the loader lifts), instanced scatter and seats, no
    shader recompiles on selection or construction. `FLEETWORLD.stats()`
    exposes frames, gaps, program count for the tests.
20. **Construction clock.** A: construction, demolition and the sandbox's
    training advance on wall time (built_at + 8 s; 12 s to train), droid motion
    on the capped frame delta. B: both on the capped delta
    (the prototype): on a slow GPU a building took minutes to finish and the
    layout said `build` long after the server's clock had passed it.
21. **Stress fill.** doc 07 §6 fills rooms with builder/reviewer; a room with
    no triage leaves its desk empty (only a triage sits there), so A: a free
    desk takes a triage and every room holds 10. Math.random runs on a fixed
    seed (`?seed=`, 932) so runs compare. Result on the demo host, 240+ s
    simulated: seed 932 gap 1.00 / 0 bay / 1 stall; seed 7 1.00 / 0 / 7 over
    495 s; seed 2026 0.995 / 0 / 2.
22. **The fixture's state sections.** The fixture's `/api/world/state` carries
    every section the demo serves (`capacity`, `pressure`, `spend`, `policy`,
    `sched`, `needs`, `seats`): world.sh's key-and-type check reads maps keyed
    by fleet id as maps and the seat as `"desk" | 1..9 | null`, and checks the
    fixture keeps every section non-null. (Until M10 they were null and the
    seats empty, which hid them from the check.)

## The world is the floor (M10, doc 09 §7)

23. **Layout.** A: the world moves to the floor's root: `index.html` is the
    world, `assets/` and `vendor/three/` sit beside it, `phone/index.html` is
    the phone app, the world's vendoring tools are `dev/world/`. The collector
    serves `/`, `/index.html`, `/assets/*` (the manifest's names only),
    `/vendor/three/*` and `/phone/`, nothing else of the tree. B: keep
    `world/` as a sub-page and point `/` at it, which leaves two addresses for
    one page and a `world/` folder holding the whole floor.
24. **One build.** A: `build.sh` builds both pages and the manifest from the
    one `src/` (style.css, body.html, app.js shared), deterministically, and
    checks `vendor/three/` against its SHA256SUMS. B: a second build script
    for the phone. CI's freshness check covers all three outputs.
25. **The phone app.** A: the same app.js with `window.FLOORPHONE` (PHONEPAGE):
    a fleets level (`/phone/`), a fleet (`/phone/?f=<id>`), a member
    (`#/m/<box>`), the fleet read once from the URL as the 2D page did, and
    its own CSS (`src/phone/phone.css`) on a body class rather than a media
    query, so the page is a list on any width (the world's no-WebGL notice
    links to it). B: a separate phone script; it would fork the HUD's data,
    actions and escaping, which is what the parity table depends on.
26. **Old addresses.** A: the front answers `/f/<id>/` (and `index.html`)
    with 302 `/?fleet=<id>` and no fragment, so the browser keeps the old
    hash; `route.js`, inlined first in the world's `<head>`, reads `?fleet=`,
    `#/b/<id>[/<tab>]`, `#/member/<box>` and the Call tabs and opens that
    building, tab or member once the world has it; a phone viewport (≤ 700 px)
    goes to `/phone/?f=<id>[#/m/<box>]`; `file://` shows a notice and stops.
    B: server-side 302s straight to `/#/b/<id>`: a server never sees the
    fragment, so `#/m/<box>` on an old bookmark would be lost.
27. **Retired with the 2D floor.** The canvas renderer, its rooms and robots,
    the grid, filters, focus and squads (the world's buildings are the
    grouping, Crew lists the rest), the seat minimap, the art previews, the
    2D `FLOORDEV` hooks (a read-only few stay for the walks: states, alerts,
    the restart plan and the action sentences), the dev whiteboard and its seed/GIF tools; app.js's
    placeholder fleet (`ROSTER` starts empty; the demo is the world's sandbox,
    18). The console, dock, tabs, Needs you, Messages and every action stay.
    B: keep the 2D page at another address; the spec retires it (§7.1).
28. **Host-wide Up and Down.** A: at the world level they start the host job
    `up-all` / `down-all` with `plan:true` (every fleet, chairs first), the
    job panel shows the plan and its Run button confirms, as a fleet's Up
    does. B: confirm() and run with no plan; refused by the spec (§4.3).
29. **Chair training.** A: an empty chair building, selected, shows "Train the
    planner (T)" in the top bar; it asks which agent and POSTs
    `/api/world/train {fleet: chair, role: chair, agent, size: "s"}`; the
    trainer runs `chair-init`, then hires. B: POST `/api/jobs {verb:
    "chair-init"}` directly; it skips the queue's phases and its retry.
30. **Role look.** A: the console's member art is the role's glyph and colour
    (triage ◇ violet, builder ⚒ amber, reviewer ◎ cyan, planner ◆, sentinel ◉,
    mechanic ⚙; "?" grey for no single role), in the party, the feed, the
    member card, the phone rows and the host map. The vendor is text only.
    B: vendor colours as main had; refused by doc 09 §2.1.
31. **Crew and Repos at the host level.** A: no single roster there, so both
    list every fleet (Crew with its members and their state, the chairs too)
    from the world's own state, each with "Open its Crew / Repos" that opens
    the building and its window; it answers in the sandbox as in LIVE. B: the
    home fleet's roster (main's front), which hid every other fleet. Vault,
    Host and Jobs stay host-wide.
32. **Meshopt.** A: the models stay decoded and the CSP compiles no
    WebAssembly (WORLD_API.md, decision 12); `'wasm-unsafe-eval'` is not
    added. B: restore meshopt and add it, for a 2.6 MB smaller first load.
33. **Arrange.** A: Arrange places the chairs in a row in front (Planner HQ in
    the middle, Sentinel on its left, Mechanic on its right) and the crew
    buildings two abreast behind, rows 49 m apart, every footprint 13 m clear
    of the next (the demo host's spacing); a taken lot falls back to the
    nearest free terrain at the same clearance. B: the spiral search at 12 m,
    which packed the chairs against each other.
34. **The overflow strip.** A: the building's label says "+N no seat", and at
    the building and member levels a strip under the top bar names each
    member past the ten seats; each opens its console (no droid, no bench).
    B: a row in the Rooms panel only; the label carries the count for that.
35. **Tooltip.** A: no hover tooltip over the building that is open, selected
    or locked: the console says it all and the tip sat over the cutaway.
36. **The fleet bar's conditions.** A: one row, each chip short ("2 stuck",
    "memory tight") and shrinking to an ellipsis, the whole line in its title.
    B: wrapping, which ran three chips over the MEM row.
37. **Seats come from what the collector served.** A: the world's seat map is
    built from the members each fleet's own collector served (so a roster
    override, `CREW_FLOOR_ROSTER`, is what gets seated), falling back to the
    fleet dir's `fleet.roster` when a fleet served nothing. B: re-reading
    `fleet.roster` from the fleet dir, which seated nobody on a home fleet
    whose roster is an override, and drew no droid.
38. **Disarmed is calm.** A: a member offline because the operator disarmed
    or paused it is drawn `held` (plate `DISARMED` / `PAUSED`), never
    `silent` (#203): an alarm is for what nobody chose. B: doc 09 §3.3's table
    as written, where any offline that is not stopped or off duty is silent.
39. **A tab nobody looks at draws nothing.** A: `FLEETWORLD.hold(on)` stops
    the frames (polls, the HUD and the DOM go on), the way a browser stops a
    background tab's. The page walks put the tab they drive in front and hold
    the rest: on software GL every tab shares one GPU process, and a second
    world drawing beside the first took a minute to start and starved its
    timers. B: one browser context per tab, which shares the same GPU process
    and changes nothing.
40. **Collision until clear.** A: up to 16 passes while any pair overlaps, then
    up to 12 straight passes with no slide, each walker giving way half
    (an idle one gives way most only while sliding), so no body ends a step
    inside another (doc 07 B10, worst gap >= 1.00). On this box the prototype's six
    passes left two walkers pinned in a corner at 0.96 in two runs of three.
    B: the six passes as ported, with a bar the stress walk missed half the
    time.
41. **A member that vanishes is named.** A: when the world's own state loses the
    member the console stands on, the world hands the HUD that snapshot, so
    the HUD says WHICH box left the fleet and drops it from the board, as its
    roster poll does (churn walk). B: the world going back to the building
    alone, before the HUD's poll, in silence, with the box still on the board.
42. **A step that cannot end clear is not taken.** A: after the separating
    passes, a walker still inside another goes back to where it last stood
    clear (the one that is not a builder first), and waits. The west aisle is
    one builder wide (3.16 m): a builder (2.5 m with its legs) and anyone else
    side by side there cannot be pushed apart, only into the walls, which push
    back. In a face-off the one that gives way may also back straight out
    (the aisle has no side to step to), or the two wait on each other for
    good (8 stalls in one run of 12). Stress after both: worst 0.998-1.00 in
    13 of 13 runs, stalls <= 3. B: more passes; the walls win every time (CI
    saw 0.966).
43. **Warm again when the world grows.** A: a droid made after the loader, or
    a building that finishes, plans another shader warm-up (debounced 1.2 s),
    so selecting it compiles nothing (doc 07). B: the fixed warm-ups at load,
    6 s and 16 s, which a slow runner's construction outlasted (78 -> 80).
44. **The world closes only the console it stood in (#969).** A: when the
    world's level drops from a member to the building while a console of
    ANOTHER box is open, the HUD moved on its own and the world follows it on
    its next frame; the console stays. B: any member -> building drop closes
    the open console, which closed a new console whenever a state poll landed
    before that frame, right after an overflow member's (the world kept that
    member as its level past its console's close).
